import html
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from runtime import dump, issue, main, source

HEADING = re.compile(r"^(?:#\s*)?(?:(\d+(?:\.\d+)*)[\s、.]+\D|(?:Abstract|Introduction|Methods|Results|Discussion|Conclusion|References|摘要|引言|方法|结果|讨论|结论|参考文献)$)", re.I)
MD_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")

def fallback_pdf(path, name, blocks, problems):
    """Use pypdf, then the optional platform tool when geometry extraction fails."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        for i, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            if not text.strip():
                problems.append(issue(name, "该页无文字层、需上层用 ocr-tool", f"p{i}"))
            for j, line in enumerate(text.splitlines(), 1):
                if line.strip():
                    blocks.append({"ref": f"{name}#p{i}.L{j}", "text": line, "page": i,
                                   "bbox": None, "lines": [{"spans": [{"text": line}]}]})
        return "pypdf"
    except Exception as pypdf_exc:
        tool = shutil.which("pdf-text-tool")
        if not tool:
            problems.append(issue(name, f"PDF unavailable: {type(pypdf_exc).__name__}; pdf-text-tool unavailable"))
            return None
        try:
            completed = subprocess.run([tool, str(path)], capture_output=True, text=True, timeout=60, check=True)
            for i, line in enumerate(completed.stdout.splitlines(), 1):
                if line.strip():
                    blocks.append({"ref": f"{name}#L{i}", "text": line, "page": None,
                                   "bbox": None, "lines": [{"spans": [{"text": line}]}]})
            return "pdf-text-tool"
        except (OSError, subprocess.SubprocessError) as tool_exc:
            problems.append(issue(name, f"PDF unavailable: {type(pypdf_exc).__name__}; pdf-text-tool failed: {type(tool_exc).__name__}"))
            return None

def order(blocks, width):
    middle = width / 2
    spanning = [b for b in blocks if b["bbox"][0] < middle - 5 and b["bbox"][2] > middle + 5]
    left = [b for b in blocks if b not in spanning and b["bbox"][2] <= middle + 5]
    right = [b for b in blocks if b not in spanning and b["bbox"][0] >= middle - 5]
    if not left or not right:
        return sorted(blocks, key=lambda b: (b["bbox"][1], b["bbox"][0]))
    bands = {}
    for b in blocks:
        overlap = [s for s in spanning if s["bbox"][1] <= b["bbox"][3] and s["bbox"][3] >= b["bbox"][1]]
        key = (min((s["bbox"][1] for s in overlap), default=b["bbox"][1]), 0 if b in spanning else 1)
        bands.setdefault(key, []).append(b)
    ordered = []
    for _, band in sorted(bands.items()):
        ordered.extend(sorted(band, key=lambda b: (b not in spanning, b["bbox"][0], b["bbox"][1])))
    return ordered

def table_continuation(previous, current):
    if current["page"] != previous["page"] + 1:
        return False, "中间隔页"
    if current["col_count"] != previous["col_count"]:
        return False, "列数不符"
    previous_header = [cell["text"] for cell in previous["cells"] if cell["row"] == 1]
    current_header = [cell["text"] for cell in current["cells"] if cell["row"] == 1]
    if current_header != previous_header:
        return False, "表头不符"
    return True, "页码相邻、列数相同、首行列名一致"

def group_bands(blocks, left, right):
    spanning = sorted((b for b in blocks if b not in left and b not in right), key=lambda b: b["bbox"][1])
    bands = {}
    for b in blocks:
        position = next((2*i+1 for i, x in enumerate(spanning) if x is b), None)
        if position is None:
            position = 2 * sum(x["bbox"][1] <= b["bbox"][1] for x in spanning)
        bands.setdefault(position, []).append(b)
    return bands

def process(args, case):
    blocks, sections, tables, formulas, problems, evidence, dropped = [], [], [], [], [], [], []
    backends = set()
    ocr_used = False
    original = 0
    for path in sorted(args.input.rglob("*")):
        if not path.is_file() or path.is_symlink() or path.name == "task.md":
            continue
        name = path.relative_to(args.input).as_posix()
        if path.suffix.lower() in {".md", ".txt"}:
            backends.add("text")
            for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                if line.strip():
                    blocks.append({"ref":f"{name}#L{i}","text":line,"page":None,"bbox":None,"lines":[{"spans":[{"text":line}]}]})
                    original += 1
        if path.suffix.lower() != ".pdf":
            continue
        try:
            import fitz
        except ImportError:
            backend = fallback_pdf(path, name, blocks, problems)
            if backend:
                backends.add(backend)
                original += sum(1 for block in blocks if block["ref"].startswith(name + "#"))
            continue
        backends.add("PyMuPDF")
        try:
            document = fitz.open(path)
            if document.needs_pass:
                document.close()
                raise ValueError("encrypted PDF requires a password")
        except (OSError, RuntimeError, ValueError) as exc:
            backend = fallback_pdf(path, name, blocks, problems)
            if backend:
                backends.add(backend)
                original += sum(1 for block in blocks if block["ref"].startswith(name + "#"))
            else:
                problems.append(issue(name, str(exc)))
            continue
        with document as doc:
            pages = []
            for i, page in enumerate(doc, 1):
                raw = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
                original += len(raw)
                page_blocks = []
                for j, block in enumerate(raw, 1):
                    if not block.get("lines"):
                        dropped.append({"ref": f"{name}#p{i}.b{j}", "reason": "empty block"})
                        continue
                    text = "\n".join("".join(s["text"] for s in line["spans"]) for line in block["lines"])
                    page_blocks.append({"ref":f"{name}#p{i}.b{j}","text":text,"page":i,"bbox":block["bbox"],"lines":block["lines"],"margin":block["bbox"][1] < 0.08*page.rect.height or block["bbox"][3] > 0.92*page.rect.height})
                pages.append(order(page_blocks,page.rect.width))
                if not page_blocks:
                    ocr_blocks = []
                    try:
                        import pytesseract
                        from PIL import Image
                        pix = page.get_pixmap(dpi=200, alpha=False)
                        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
                        scale = 72 / 200
                        for k, text in enumerate(data.get("text", [])):
                            text = (text or "").strip()
                            if not text:
                                continue
                            confidence = data.get("conf", [""])[k]
                            try:
                                confidence = float(confidence)
                            except (TypeError, ValueError):
                                confidence = None
                            x, y = data["left"][k] * scale, data["top"][k] * scale
                            w, h = data["width"][k] * scale, data["height"][k] * scale
                            ocr_blocks.append({"ref": f"{name}#p{i}.ocr{k+1}", "text": text,
                                "page": i, "bbox": [x, y, x + w, y + h],
                                "lines": [{"spans": [{"text": text, "ocr": True, "ocr_confidence": confidence}]}],
                                "ocr": True, "ocr_confidence": confidence})
                    except (ImportError, OSError, RuntimeError, ValueError):
                        ocr_blocks = []
                    if ocr_blocks:
                        ocr_used = True
                        page_blocks.extend(ocr_blocks)
                    else:
                        problems.append(issue(name, "该页无文字层、需上层用 ocr-tool", f"p{i}"))
                if hasattr(page, "find_tables") and page_blocks:
                    try:
                        for table in page.find_tables().tables:
                            extracted = table.extract()
                            cells = []
                            for r, (row, values) in enumerate(zip(table.rows, extracted), 1):
                                for c, (bbox, value) in enumerate(zip(row.cells, values), 1):
                                    cells.append({"row": r, "col": c,
                                                  "rowspan": None, "colspan": None,
                                                  "bbox": bbox, "text": value})
                            if any(cell["bbox"] is None or cell["text"] is None for cell in cells):
                                problems.append(issue(name, "merged or missing cell geometry needs review", f"p{i}.t{len(tables)+1}"))
                            tables.append({"page": i, "file": name, "bbox": table.bbox,
                                           "row_count": len(extracted),
                                           "col_count": max((len(v) for v in extracted), default=0),
                                           "merged_cell_geometry": "unresolved",
                                           "cells": cells})
                    except (ValueError, RuntimeError) as exc:
                        problems.append(issue(name,"table extraction: "+str(exc),f"p{i}"))
            repeated = Counter(b["text"].strip() for page in pages for b in page if b["margin"])
            for page in pages:
                for b in page:
                    margin = b.pop("margin")
                    if margin and (repeated[b["text"].strip()] > 1 or b["text"].strip().isdigit()):
                        dropped.append({"ref": b["ref"], "reason": "repeated margin or page number"})
                    else:
                        blocks.append(b)
    # Cross-page continuation is conservative. Only adjacent pages with matching
    # column counts and identical first-row headers are merged.
    for index, table in enumerate(tables):
        previous = tables[index - 1] if index else None
        if previous:
            merged, reason = table_continuation(previous, table)
            if merged:
                table["merged_from"] = [previous["page"], table["page"]]
                table["merge_basis"] = reason
                previous["merged_into"] = table["page"]
            else:
                table["not_merged"] = reason
        else:
            table["not_merged"] = "无相邻上一页表格"
    ancestry, stack = {}, []
    for index, b in enumerate(blocks, 1):
        b["reading_order"] = index
        raw = b["text"].strip()
        md = MD_HEADING.match(raw)
        heading = HEADING.match(raw)
        b["type"] = "section" if (md or heading) else "caption" if re.match(r"^(?:Figure|Fig\.|Table|图|表)\s*\d+", raw, re.I) else "para"
        if md:
            level, title = len(md[1]), md[2].strip()
            while stack and stack[-1]["level"] >= level:
                stack.pop()
            parent = stack[-1]["ref"] if stack else None
            sections.append({"title": title, "number": None, "level": level, "ref": b["ref"], "parent": parent})
            stack.append({"level": level, "ref": b["ref"]})
        elif heading:
            number = heading[1]
            parent = ancestry.get(number.rpartition(".")[0]) if number else None
            sections.append({"title":raw,"number":number,"ref":b["ref"],"parent":parent})
            if number:
                ancestry[number] = b["ref"]
        formula = re.search(r"\((\d+(?:\.\d+)*)\)\s*$", raw)
        if formula and re.search(r"[=∑∫]", raw):
            formulas.append({"number":formula[1],"ref":b["ref"],"bbox":b["bbox"],"linearized":True})
        evidence.append(source(b["ref"],b["text"],"block" if b["bbox"] else "line"))
    coverage = {"original_blocks":original,"retained_blocks":len(blocks),"discarded":dropped}
    table_dir = args.out / "tables"
    table_dir.mkdir(exist_ok=True)
    for name, data in (("blocks.json",blocks),("sections.json",sections),("formulas.json",formulas),("tables/cells.json",tables)):
        dump(args.out / name, data)
    (table_dir / "tables.html").write_text("\n".join("<table>" + "".join("<tr>" + "".join("<td>"+html.escape(cell["text"] or "")+"</td>" for cell in t["cells"] if cell["row"] == r)+"</tr>" for r in sorted({cell["row"] for cell in t["cells"]}))+"</table>" for t in tables),encoding="utf-8")
    (args.out / "coverage.md").write_text(f"Original blocks: {original}\nRetained blocks: {len(blocks)}\nDiscarded blocks: {len(dropped)}\n"+"\n".join("- "+d["ref"]+" "+d["reason"] for d in dropped+[{**p,"ref":p["where"] or p["item"]} for p in problems]),encoding="utf-8")
    if not backends and shutil.which("pdf-text-tool"):
        backends.add("pdf-text-tool")
    runtime = {"backend":"+".join(sorted(backends)) or "unavailable","ocr":"pytesseract" if ocr_used else "none","elapsed_s":None,"model_calls":0}
    return {"status":("partial" if problems else "success") if blocks else "unable","product":{"blocks":blocks,"sections":sections,"tables":tables,"formulas":formulas,"coverage":coverage},"evidence":evidence,"uncertainty":problems,"runtime":runtime,"artifacts":["blocks.json","sections.json","formulas.json","tables/cells.json","tables/tables.html","coverage.md"]}

if __name__ == "__main__":
    main(process)
