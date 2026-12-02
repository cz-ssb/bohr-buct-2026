"""Reading-01: 文献/文档解析 (literature & document parsing).

Structural extraction with a documented fallback ladder:

    PyMuPDF dict geometry  ->  text-only backend (pdfplumber/pypdf/pdftotext/
    platform pdf-text-tool)  ->  render + OCR for textless pages.

Nothing is silently flattened: whatever backend answered is written to
``runtime.backend`` and every degradation lands in ``uncertainty``.
"""

import html
import re
from collections import Counter
from pathlib import Path

from platform_tools import fitz_module, ocr_image, pdf_pages, render_page
from runtime import dump, issue, main, source

MD_HEADING = re.compile(r"^(#{1,6})\s+(.+)")
NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)[.)、]?\s*([^\n]{1,118})$")
KNOWN_HEADING = re.compile(
    r"^(?:abstract|introduction|background|related work|methods?|materials and methods|"
    r"results?|results and discussion|discussion|conclusions?|references|"
    r"acknowledg(?:e)?ments?|appendix(?: [A-Z])?|摘要|引言|前言|背景|相关工作|"
    r"方法|材料与方法|结果|讨论|结论|参考文献|致谢)\.?\s*$",
    re.I)
CAPTION = re.compile(r"^(?:figure|fig\.|table|图|表)\s*\d+", re.I)
FORMULA_MARK = re.compile(r"[=∑∫√±≤≥^_]|\\(?:frac|sum|int|sqrt|alpha|beta|gamma|delta)")
FORMULA_NUMBER = re.compile(r"\((\d+(?:\.\d+)*)\)\s*$")


def span_size(block):
    return max((span.get("size", 0) for line in block["lines"] for span in line["spans"]), default=0)


def is_bold(block):
    for line in block["lines"]:
        for span in line["spans"]:
            if span.get("flags", 0) & 16 or span.get("font", "").lower().find("bold") >= 0:
                return True
    return False


def order_blocks(blocks, width):
    """Column-aware reading order: two columns are read left column first."""
    middle = width / 2
    left = [b for b in blocks if b["bbox"][2] <= middle + 5]
    right = [b for b in blocks if b["bbox"][0] >= middle - 5 and b not in left]
    if not left or not right:
        return sorted(blocks, key=lambda b: (round(b["bbox"][1], 1), b["bbox"][0]))

    def key(block):
        spanning = [b for b in blocks if b not in left and b not in right
                    and b["bbox"][1] <= block["bbox"][1] + 2
                    and b["bbox"][3] >= block["bbox"][3] - 2]
        band = max((b["bbox"][3] for b in spanning), default=-1)
        return (round(band, 1), 0 if block in left else 1, round(block["bbox"][1], 1), block["bbox"][0])

    return sorted(blocks, key=key)


# ---------------------------------------------------------------- table rebuild

def _word_rows(words, y_tolerance=3.0):
    rows = []
    for item in sorted(words, key=lambda w: (round(w[1], 1), w[0])):
        x0, y0, x1, y1, token = item[0], item[1], item[2], item[3], item[4]
        for row in rows:
            if abs(row["y"] - y0) <= y_tolerance:
                row["words"].append((x0, x1, token))
                break
        else:
            rows.append({"y": y0, "words": [(x0, x1, token)]})
    for row in rows:
        row["words"].sort()
    return rows


def _split_cells(row, gap=14.0):
    cells, current = [], None
    for x0, x1, token in row["words"]:
        if current is not None and x0 - current["x1"] > gap:
            cells.append(current)
            current = None
        if current is None:
            current = {"x0": x0, "x1": x1, "text": token}
        else:
            current["text"] = current["text"] + " " + token
            current["x1"] = max(current["x1"], x1)
    if current is not None:
        cells.append(current)
    return cells


def cluster_tables(words, page_number):
    """Rebuild borderless (three-line) tables from word geometry.

    Conservative on purpose: at least 3 rows and 3 columns, short cells, tight
    vertical spacing.  Anything weaker stays as body text instead of being
    forced into a fake table.
    """
    if len(words) < 30:
        return []
    rows = _word_rows(words)
    for row in rows:
        row["cells"] = _split_cells(row)
        row["table_like"] = (len(row["cells"]) >= 3
                             and all(len(cell["text"]) <= 48 for cell in row["cells"])
                             and sum(len(cell["text"]) for cell in row["cells"]) < 240)
    groups, current = [], []
    gaps = [rows[i + 1]["y"] - rows[i]["y"] for i in range(len(rows) - 1)]
    line_height = sorted(gaps)[len(gaps) // 2] if gaps else 12.0
    for row in rows:
        if not row["table_like"]:
            if current:
                groups.append(current)
                current = []
            continue
        if current and (row["y"] - current[-1]["y"] > max(2.4 * line_height, 26)
                        or abs(len(row["cells"]) - len(current[0]["cells"])) > 1):
            groups.append(current)
            current = []
        current.append(row)
    if current:
        groups.append(current)
    tables = []
    for group in groups:
        if len(group) < 3:
            continue
        starts = sorted(cell["x0"] for row in group for cell in row["cells"])
        columns = []
        for x in starts:
            if columns and x - columns[-1] < 18:
                continue
            columns.append(x)
        if len(columns) < 3:
            continue
        cells = []
        for r, row in enumerate(group, 1):
            used = set()
            for cell in row["cells"]:
                col = min(range(len(columns)), key=lambda i: abs(columns[i] - cell["x0"])) + 1
                while col in used and col < len(columns):
                    col += 1
                used.add(col)
                cells.append({"row": r, "col": col, "rowspan": None, "colspan": None,
                              "bbox": [cell["x0"], row["y"], cell["x1"], row["y"]],
                              "text": cell["text"]})
        tables.append({"page": page_number, "bbox": None, "source": "text-cluster",
                       "row_count": len(group), "col_count": len(columns),
                       "merged_cell_geometry": "unknown", "cells": cells})
    return tables


def cluster_flat_tables(text, page_number):
    """Table rebuild for layout-preserving flat text (pdftotext -layout)."""
    lines = [line.rstrip() for line in text.splitlines()]
    groups, current = [], []
    for line in lines:
        fields = [field.strip() for field in re.split(r"\s{2,}", line.strip()) if field.strip()]
        if len(fields) >= 3 and all(len(field) <= 48 for field in fields):
            current.append(fields)
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    tables = []
    for group in groups:
        if len(group) < 3:
            continue
        col_count = Counter(len(fields) for fields in group).most_common(1)[0][0]
        if col_count < 3:
            continue
        cells = [{"row": r, "col": c, "rowspan": None, "colspan": None, "bbox": None, "text": value}
                 for r, fields in enumerate(group, 1) for c, value in enumerate(fields, 1)]
        tables.append({"page": page_number, "bbox": None, "source": "text-cluster",
                       "row_count": len(group), "col_count": col_count,
                       "merged_cell_geometry": "unknown", "cells": cells})
    return tables


# ------------------------------------------------------------------- structure

def _heading_kind(text, block, body_size, previous_text):
    raw = text.strip()
    md = MD_HEADING.match(raw)
    if md:
        return {"title": md[2].strip(), "number": None, "level": len(md[1]), "source": "markdown"}
    numbered = NUMBERED.match(raw)
    if (numbered and len(raw) <= 120
            and not raw.endswith(('.', '。', ',', '，', ';', '；'))):
        return {"title": numbered[2].strip(), "number": numbered[1],
                "level": numbered[1].count(".") + 1, "source": "numbering"}
    if KNOWN_HEADING.match(raw):
        return {"title": raw.rstrip('.'), "number": None, "level": 1, "source": "known-name"}
    if body_size and len(raw) <= 120 and not raw.endswith(('.', '。', '?', '!')):
        size = span_size(block)
        bold = is_bold(block)
        paragraph_break = previous_text is None or previous_text.rstrip().endswith(('.', '。', '?', '!', '»', '"'))
        if (size >= body_size * 1.12 and paragraph_break) or (bold and len(raw) <= 80 and paragraph_break):
            return {"title": raw, "number": None, "level": None, "source": "font-style"}
    return None


def finalize(blocks, backends):
    """Type the blocks, build the section tree, formulas and evidence."""
    sizes = Counter()
    for block in blocks:
        for line in block["lines"]:
            for span in line["spans"]:
                sizes[round(span.get("size", 0), 1)] += len(span.get("text", ""))
    body_size = sizes.most_common(1)[0][0] if sizes else 0
    headings, previous = [], None
    for block in blocks:
        block["type"] = "para"
        raw = block["text"].strip()
        if CAPTION.match(raw):
            block["type"] = "caption"
        else:
            kind = _heading_kind(raw, block, body_size, previous)
            if kind:
                block["type"] = "section"
                block["heading"] = kind
                headings.append((block, kind))
        if raw:
            previous = raw
    for block, kind in headings:
        if kind["level"] is None:
            kind["level"] = 2
    sections, stack, by_number = [], [], {}
    for block, kind in headings:
        number, level = kind["number"], min(kind["level"], 4)
        parent = None
        if number:
            prefix = number.rpartition(".")[0]
            parent = by_number.get(prefix)
            while parent is None and prefix:
                prefix = prefix.rpartition(".")[0]
                parent = by_number.get(prefix)
            by_number[number] = block["ref"]
        else:
            while stack and stack[-1][0] >= level:
                stack.pop()
            parent = stack[-1][1] if stack else None
        stack.append((level, block["ref"]))
        sections.append({"title": kind["title"], "number": number, "level": level,
                         "ref": block["ref"], "parent": parent, "source": kind["source"]})
    formulas, evidence = [], []
    for index, block in enumerate(blocks, 1):
        block["reading_order"] = index
        raw = block["text"].strip()
        number = FORMULA_NUMBER.search(raw)
        if number and FORMULA_MARK.search(raw) and len(raw) < 320:
            formulas.append({"number": number[1], "ref": block["ref"],
                             "bbox": block["bbox"], "linearized": True, "text": raw})
        evidence.append(source(block["ref"], block["text"], "block" if block["bbox"] else "line"))
    return sections, formulas, evidence, body_size


# ------------------------------------------------------------------- ingestion

def ingest_text_file(path, name, blocks):
    count = 0
    for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.strip():
            blocks.append({"ref": f"{name}#L{i}", "text": line, "page": None, "bbox": None,
                           "lines": [{"spans": [{"text": line}]}], "ocr": False})
            count += 1
    return count


def ingest_pdf(path, name, args, blocks, tables, problems, dropped, backends, counts):
    fitz = fitz_module()
    structured = False
    if fitz is not None:
        try:
            with fitz.open(str(path)) as probe:
                if probe.needs_pass:
                    raise ValueError("encrypted PDF requires a password")
            structured = True
        except Exception as exc:
            if isinstance(exc, ValueError):
                problems.append(issue(name, str(exc)))
                return
            structured = False

    if structured:
        backends.add("PyMuPDF")
        with fitz.open(str(path)) as doc:
            for i, page in enumerate(doc, 1):
                counts["pages"] += 1
                raw = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
                counts["original"] += len(raw)
                page_blocks = []
                for j, block in enumerate(raw, 1):
                    if not block.get("lines"):
                        dropped.append({"ref": f"{name}#p{i}.b{j}", "reason": "empty block"})
                        continue
                    text = "\n".join("".join(s["text"] for s in line["spans"]) for line in block["lines"])
                    page_blocks.append({"ref": f"{name}#p{i}.b{j}", "text": text, "page": i,
                                        "bbox": block["bbox"], "lines": block["lines"], "ocr": False,
                                        "margin": (block["bbox"][1] < 0.08 * page.rect.height
                                                   or block["bbox"][3] > 0.92 * page.rect.height)})
                if page_blocks:
                    page_blocks = order_blocks(page_blocks, page.rect.width)
                else:
                    ocr_text = recover_textless(page, path, i, name, args, problems, counts, backends)
                    if ocr_text:
                        page_blocks = ocr_text
                    else:
                        problems.append(issue(name, "page has no text layer and OCR produced nothing", f"p{i}"))
                ruled = 0
                if hasattr(page, "find_tables") and page_blocks:
                    try:
                        for table in page.find_tables().tables:
                            extracted = table.extract()
                            cells = []
                            for r, (row, values) in enumerate(zip(table.rows, extracted), 1):
                                for c, (bbox, value) in enumerate(zip(row.cells, values), 1):
                                    cells.append({"row": r, "col": c, "rowspan": None, "colspan": None,
                                                  "bbox": bbox, "text": value})
                            if any(cell["bbox"] is None or cell["text"] is None for cell in cells):
                                problems.append(issue(name, "merged or missing cell geometry needs review",
                                                      f"p{i}.t{ruled + 1}"))
                            tables.append({"page": i, "file": name, "bbox": table.bbox, "source": "ruled",
                                           "row_count": len(extracted),
                                           "col_count": max((len(v) for v in extracted), default=0),
                                           "merged_cell_geometry": "unresolved", "cells": cells})
                            ruled += 1
                        if ruled:
                            backends.add("ruled-tables")
                    except (ValueError, RuntimeError) as exc:
                        problems.append(issue(name, "table extraction: " + str(exc), f"p{i}"))
                if page_blocks and not ruled:
                    clustered = cluster_tables(page.get_text("words", sort=True), i)
                    if clustered:
                        for table in clustered:
                            table["file"] = name
                        tables.extend(clustered)
                        backends.add("text-cluster-tables")
                repeated = Counter(b["text"].strip() for b in page_blocks if b.get("margin"))
                for b in page_blocks:
                    margin = b.pop("margin", False)
                    if margin and (repeated[b["text"].strip()] > 1 or b["text"].strip().isdigit()):
                        dropped.append({"ref": b["ref"], "reason": "repeated margin or page number"})
                    else:
                        blocks.append(b)
        return

    try:
        pages, backend, notes = pdf_pages(path)
    except LookupError as exc:
        problems.append(issue(name, "PDF text unavailable: " + str(exc)))
        return
    backends.add(backend)
    for note in notes:
        problems.append(issue(name, "backend probe: " + note))
    problems.append(issue(name, f"structured PDF (PyMuPDF) unavailable; used {backend} text layer, "
                               "block geometry and ruled tables unavailable"))
    for i, text in enumerate(pages, 1):
        counts["pages"] += 1
        if not text.strip():
            counts["textless"] += 1
            png = args.out / "ocr" / f"{path.stem}-p{i}.png"
            png.parent.mkdir(parents=True, exist_ok=True)
            if render_page(path, i, png):
                line_text, engine = ocr_image(png)
                counts["ocr_files"].append(png.relative_to(args.out).as_posix())
                if line_text.strip():
                    counts["ocr"] += 1
                    backends.add("OCR:" + engine)
                    for j, line in enumerate(line_text.splitlines(), 1):
                        if line.strip():
                            blocks.append({"ref": f"{name}#p{i}.ocr.L{j}", "text": line.strip(),
                                           "page": i, "bbox": None, "ocr": True,
                                           "lines": [{"spans": [{"text": line.strip()}]}]})
                            counts["original"] += 1
                    continue
            problems.append(issue(name, "page has no text layer and OCR produced nothing", f"p{i}"))
        for j, line in enumerate(text.splitlines(), 1):
            if line.strip():
                blocks.append({"ref": f"{name}#p{i}.L{j}", "text": line.strip(), "page": i,
                               "bbox": None, "ocr": False,
                               "lines": [{"spans": [{"text": line.strip()}]}]})
                counts["original"] += 1
        for table in cluster_flat_tables(text, i):
            table["file"] = name
            tables.append(table)
            backends.add("text-cluster-tables")


def recover_textless(page, path, page_number, name, args, problems, counts, backends):
    """Render + OCR one textless page; returns blocks for it (possibly empty)."""
    counts["textless"] += 1
    png = args.out / "ocr" / f"{path.stem}-p{page_number}.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not png.exists():
            png.write_bytes(page.get_pixmap(dpi=200).tobytes("png"))
    except Exception:
        if not render_page(path, page_number, png):
            return []
    text, engine = ocr_image(png)
    counts["ocr_files"].append(png.relative_to(args.out).as_posix())
    if not text.strip():
        problems.append(issue(name, "textless page kept as image; OCR backend unavailable",
                              f"p{page_number} -> {png.as_posix()}"))
        return []
    counts["ocr"] += 1
    backends.add("OCR:" + engine)
    blocks = []
    for j, line in enumerate(text.splitlines(), 1):
        if line.strip():
            blocks.append({"ref": f"{name}#p{page_number}.ocr.L{j}", "text": line.strip(),
                           "page": page_number, "bbox": None, "ocr": True,
                           "lines": [{"spans": [{"text": line.strip()}]}]})
            counts["original"] += 1
    return blocks


def process(args, case):
    blocks, tables, formulas, problems, dropped = [], [], [], [], []
    backends = set()
    counts = {"original": 0, "pages": 0, "textless": 0, "ocr": 0, "ocr_files": []}
    for path in sorted(args.input.rglob("*")):
        if not path.is_file() or path.is_symlink() or path.name in {"task.md", "case.json"}:
            continue
        name = path.relative_to(args.input).as_posix()
        if path.suffix.lower() in {".md", ".txt"}:
            backends.add("text")
            counts["original"] += ingest_text_file(path, name, blocks)
        elif path.suffix.lower() == ".pdf":
            ingest_pdf(path, name, args, blocks, tables, problems, dropped, backends, counts)
    sections, formulas, evidence, body_size = finalize(blocks, backends)
    coverage = {"original_blocks": counts["original"], "retained_blocks": len(blocks),
                "discarded": dropped, "pages": counts["pages"], "textless_pages": counts["textless"],
                "ocr_pages": counts["ocr"], "backends": sorted(backends),
                "body_font_size": body_size, "tables": len(tables), "sections": len(sections)}
    table_dir = args.out / "tables"
    table_dir.mkdir(exist_ok=True)
    for name, data in (("blocks.json", blocks), ("sections.json", sections),
                       ("formulas.json", formulas), ("tables/cells.json", tables)):
        dump(args.out / name, data)
    (table_dir / "tables.html").write_text(
        "\n".join(
            "<table data-page=\"" + str(t["page"]) + "\" data-source=\"" + t["source"] + "\">" +
            "".join("<tr>" + "".join("<td>" + html.escape(cell["text"] or "") + "</td>"
                                     for cell in t["cells"] if cell["row"] == r) + "</tr>"
                    for r in sorted({cell["row"] for cell in t["cells"]})) + "</table>"
            for t in tables), encoding="utf-8")
    (args.out / "coverage.md").write_text(
        f"Pages: {counts['pages']} (textless: {counts['textless']}, OCR: {counts['ocr']})\n"
        f"Backends: {', '.join(sorted(backends)) or 'unavailable'}\n"
        f"Original blocks: {counts['original']}\nRetained blocks: {len(blocks)}\n"
        f"Sections: {len(sections)}  Tables: {len(tables)}  Formulas: {len(formulas)}\n"
        f"Discarded blocks: {len(dropped)}\n"
        + "\n".join("- " + d["ref"] + " " + d["reason"] for d in dropped)
        + "\n" + "\n".join("- " + (p["where"] or p["item"]) + " " + p["reason"] for p in problems),
        encoding="utf-8")
    runtime = {"backend": "+".join(sorted(backends)) or "unavailable",
               "ocr": ("tesseract" if any(b.startswith("OCR:") for b in backends) else "none"),
               "elapsed_s": None, "model_calls": 0}
    artifacts = ["blocks.json", "sections.json", "formulas.json", "tables/cells.json",
                 "tables/tables.html", "coverage.md"]
    if counts["ocr_files"]:
        artifacts.extend(counts["ocr_files"])
    status = "unable" if not blocks else ("partial" if problems or counts["ocr"] else "success")
    return {"status": status,
            "product": {"blocks": blocks, "sections": sections, "tables": tables,
                        "formulas": formulas, "coverage": coverage},
            "evidence": evidence, "uncertainty": problems, "runtime": runtime,
            "artifacts": artifacts}


if __name__ == "__main__":
    main(process)

