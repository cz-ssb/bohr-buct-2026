#!/usr/bin/env python3
"""Turn non-plain-text material into addressable segments.

Why this exists: a methods chapter is only as good as what it can read, and real
case material arrives as DOCX, XLSX, PDF or a notebook far more often than as a
clean YAML. Skipping those files silently would leave the parameter table empty
for the exact cases where it matters most, so each format gets a real extractor
with a declared fallback chain, and a failure is reported instead of guessed.

A PDF is never decoded as raw bytes and filtered for printable characters: that
produces a word soup that looks like text and poisons every downstream check.

Addresses:
  PDF        -> page   `path#p3`
  DOCX/HTML  -> line   `path#L12-L20`  (lines are the extracted paragraphs)
  XLSX       -> row    `path#Book1!r4`
  IPYNB      -> cell   `path#c12`

Usage (as a module; no CLI needed):
  from doc_extract import extract
  got = extract(Path("materials/paper.pdf"))
  got["segments"], got["addr_kind"], got["extractor"], got["reason"]
"""
from __future__ import annotations

import json
import re
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

MAX_BYTES = 40 * 1024 * 1024
ADDR_KIND_BY_EXT = {".pdf": "page", ".docx": "line", ".html": "line", ".htm": "line",
                    ".ipynb": "cell", ".xlsx": "row", ".xlsm": "row"}
EXTRACTABLE = set(ADDR_KIND_BY_EXT)


def _tag(elem: ET.Element, local: str) -> bool:
    return elem.tag.rsplit("}", 1)[-1] == local


def _docx_via_python_docx(path: Path) -> str | None:
    try:
        import docx  # type: ignore
    except Exception:
        return None
    try:
        doc = docx.Document(str(path))
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    except Exception:
        return None


def _docx_via_zip(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    paras = []
    for p in root.iter():
        if _tag(p, "p"):
            paras.append("".join(t.text or "" for t in p.iter() if _tag(t, "t")))
    return "\n".join(paras)


def _xlsx_via_openpyxl(path: Path) -> list[tuple[str, list[str]]] | None:
    try:
        import openpyxl  # type: ignore
    except Exception:
        return None
    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets[:6]:
            lines = []
            for row in ws.iter_rows(values_only=True):
                cells = [str(v) for v in row if v is not None]
                if cells:
                    lines.append(" | ".join(cells))
            out.append((ws.title, lines))
        return out
    except Exception:
        return None


def _xlsx_via_zip(path: Path) -> list[tuple[str, list[str]]]:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root:
                if _tag(si, "si"):
                    shared.append("".join(t.text or "" for t in si.iter() if _tag(t, "t")))
        sheets = [n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml", n)]
        out = []
        for idx, sheet in enumerate(sorted(sheets)[:6], 1):
            root = ET.fromstring(z.read(sheet))
            lines = []
            for row in root.iter():
                if not _tag(row, "row"):
                    continue
                vals = []
                for cell in row:
                    if not _tag(cell, "c"):
                        continue
                    kind = next((x.text for x in cell if _tag(x, "t")), None)
                    raw = next((x.text or "" for x in cell if _tag(x, "v")), "")
                    if kind == "s" and raw.isdigit() and int(raw) < len(shared):
                        raw = shared[int(raw)]
                    if raw:
                        vals.append(raw)
                if vals:
                    lines.append(" | ".join(vals))
            out.append((f"Sheet{idx}", lines))
        return out


def _pdf_via_fitz(path: Path) -> list[tuple[int, str]] | None:
    try:
        import fitz  # type: ignore
    except Exception:
        return None
    try:
        doc = fitz.open(str(path))
        return [(i + 1, page.get_text()) for i, page in enumerate(doc)]
    except Exception:
        return None


def _pdf_via_pdfplumber(path: Path) -> list[tuple[int, str]] | None:
    try:
        import pdfplumber  # type: ignore
    except Exception:
        return None
    try:
        with pdfplumber.open(str(path)) as doc:
            return [(i + 1, p.extract_text() or "") for i, p in enumerate(doc.pages)]
    except Exception:
        return None


def _pdf_via_pypdf(path: Path) -> list[tuple[int, str]] | None:
    try:
        from pypdf import PdfReader  # type: ignore
    except Exception:
        return None
    try:
        reader = PdfReader(str(path))
        return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
    except Exception:
        return None


def _pdf_via_pdftotext(path: Path) -> list[tuple[int, str]] | None:
    try:
        raw = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                             capture_output=True, timeout=120)
    except Exception:
        return None
    if raw.returncode != 0:
        return None
    text = raw.stdout.decode("utf-8", errors="replace")
    return [(i + 1, chunk) for i, chunk in enumerate(text.split("\f"))]


def _html_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    import html as _html
    raw = _html.unescape(raw)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _ipynb_cells(path: Path) -> list[tuple[str, str]]:
    doc = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    out = []
    for i, cell in enumerate(doc.get("cells", []), 1):
        src = cell.get("source", "")
        body = "".join(src) if isinstance(src, list) else str(src)
        if body.strip():
            out.append((f"c{i}", body))
    return out


def extract(path: Path) -> dict:
    """Return {"segments", "addr_kind", "extractor", "reason"}.

    `segments` is a list of {"addr", "text"}; `reason` is set only when nothing
    usable came out, and then `segments` is empty. Never returns invented text.
    """
    ext = path.suffix.lower()
    base = {"segments": [], "addr_kind": ADDR_KIND_BY_EXT.get(ext, "line"),
            "extractor": None, "reason": None}
    if ext not in EXTRACTABLE:
        base["reason"] = "unsupported_extension"
        return base
    try:
        if path.stat().st_size > MAX_BYTES:
            base["reason"] = f"too_large: {path.stat().st_size} bytes"
            return base
    except OSError as exc:
        base["reason"] = f"unreadable: {exc}"
        return base

    if ext in {".docx"}:
        text = _docx_via_python_docx(path)
        if text is not None:
            base["extractor"] = "python-docx"
        else:
            try:
                text = _docx_via_zip(path)
                base["extractor"] = "zip-xml"
            except Exception as exc:
                base["reason"] = f"docx_parse_failed: {type(exc).__name__}"
                return base
        if not text.strip():
            base["reason"] = "docx_no_text"
            return base
        base["segments"] = [{"addr": "L", "text": text}]
        return base

    if ext in {".html", ".htm"}:
        try:
            text = _html_text(path)
        except Exception as exc:
            base["reason"] = f"html_parse_failed: {type(exc).__name__}"
            return base
        if not text.strip():
            base["reason"] = "html_no_text"
            return base
        base["segments"] = [{"addr": "L", "text": text}]
        base["extractor"] = "html-strip"
        return base

    if ext == ".ipynb":
        try:
            cells = _ipynb_cells(path)
        except Exception as exc:
            base["reason"] = f"ipynb_parse_failed: {type(exc).__name__}"
            return base
        if not cells:
            base["reason"] = "ipynb_no_cells"
            return base
        base["segments"] = [{"addr": a, "text": t} for a, t in cells]
        base["extractor"] = "notebook-json"
        return base

    if ext in {".xlsx", ".xlsm"}:
        sheets = _xlsx_via_openpyxl(path)
        if sheets is not None:
            base["extractor"] = "openpyxl"
        else:
            try:
                sheets = _xlsx_via_zip(path)
                base["extractor"] = "zip-xml"
            except Exception as exc:
                base["reason"] = f"xlsx_parse_failed: {type(exc).__name__}"
                return base
        segs = []
        for title, lines in sheets:
            for i, line in enumerate(lines, 1):
                segs.append({"addr": f"{title}!r{i}", "text": line})
        if not segs:
            base["reason"] = "xlsx_no_cells"
            return base
        base["segments"] = segs
        return base

    # PDF: a real extractor chain, never a byte filter
    parts = None
    for name, fn in (("pymupdf", _pdf_via_fitz), ("pdfplumber", _pdf_via_pdfplumber),
                     ("pypdf", _pdf_via_pypdf), ("pdftotext", _pdf_via_pdftotext)):
        parts = fn(path)
        if parts:
            base["extractor"] = name
            break
        parts = None
    if not parts:
        base["reason"] = "no_pdf_extractor"
        return base
    usable = [(n, t) for n, t in parts if (t or "").strip()]
    if not usable:
        base["reason"] = "no_text_layer"
        return base
    total_chars = sum(len(t) for _, t in usable)
    if total_chars < 200 and len(usable) <= 1:
        base["reason"] = "text_layer_too_sparse"
        return base
    base["segments"] = [{"addr": f"p{n}", "text": t} for n, t in usable]
    return base
