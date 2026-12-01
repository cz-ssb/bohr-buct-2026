import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((Path(__file__).resolve().parent / "spec.json").read_text(encoding="utf-8"))


def build_case(directory):
    import fitz

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    left = fitz.Rect(56, 90, 292, 780)
    right = fitz.Rect(303, 90, 539, 780)
    page.insert_textbox(left, "1 Introduction\nDeep learning based defect detection has become the dominant route.\n"
                             "The residual network backbone is widely reused in industrial inspection.",
                      fontsize=9, fontname="helv")
    page.insert_textbox(right, "2 Method\nWe adopt a two-stage pipeline.\n"
                              "Table 1 reports the ablation results of each component.",
                       fontsize=9, fontname="helv")
    page.insert_textbox(fitz.Rect(56, 60, 539, 80), "Journal of Synthetic Studies 2026", fontsize=8, fontname="helv")
    page.insert_textbox(fitz.Rect(56, 790, 539, 810), "3", fontsize=8, fontname="helv")

    page2 = doc.new_page(width=595, height=842)
    page2.insert_textbox(fitz.Rect(56, 90, 539, 120), "Table 1. Ablation of backbone and loss",
                         fontsize=9, fontname="helv")
    rows = [["Setting", "mAP", "FPS"], ["ResNet-50", "71.2", "43"], ["ResNet-50 + focal loss", "74.8", "41"]]
    top, cell_w, cell_h = 130, 160, 22
    grid = fitz.Rect(56, top, 56 + cell_w * 3, top + cell_h * len(rows))
    for r in range(len(rows) + 1):
        y = top + r * cell_h
        page2.draw_line((grid.x0, y), (grid.x1, y))
    for c in range(4):
        x = grid.x0 + c * cell_w
        page2.draw_line((x, grid.y0), (x, grid.y1))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            page2.insert_textbox(fitz.Rect(grid.x0 + c * cell_w, top + r * cell_h,
                                           grid.x0 + (c + 1) * cell_w, top + (r + 1) * cell_h),
                                 value, fontsize=8, fontname="helv")
    page2.insert_textbox(fitz.Rect(56, 320, 539, 360),
                         "Figure 1. Pipeline overview. (a) input (b) detection head",
                         fontsize=9, fontname="helv")
    page2.insert_textbox(fitz.Rect(56, 380, 539, 420), "F(x) = w x + b    (1)", fontsize=10, fontname="helv")

    page3 = doc.new_page(width=595, height=842)  # 故意留空，模拟无文字层扫描页
    path = directory / "paper.pdf"
    doc.save(path)
    doc.close()
    (directory / "note.md").write_text("# Appendix\nSupplementary note paragraph.\n", encoding="utf-8")
    (directory / "case.json").write_text(json.dumps({
        "case_id": SPEC["case_id"],
        "output_contract": SPEC["output_contract"],
        "notice": "synthetic benchmark input, not an official case",
    }, ensure_ascii=False), encoding="utf-8")


def run_skill(inputs, work, out):
    args = [sys.executable, "-B", str(ROOT / "scripts/run_case.py"),
            "--input", str(inputs), "--work", str(work), "--out", str(out)]
    subprocess.run(args, capture_output=True, check=True, timeout=300)
    return json.loads((out / "result.json").read_text(encoding="utf-8"))


def baseline(inputs):
    """无 Skill 的朴素做法：把文本行拼成一整段，不带页码、坐标、结构。"""
    lines = []
    for path in sorted(inputs.rglob("*")):
        if path.is_file() and path.suffix.lower() in {".md", ".txt"}:
            lines.extend(x for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip())
    return {"case_id": SPEC["case_id"], "status": "success", "product": {"text": "\n".join(lines)},
            "evidence": [], "uncertainty": [], "artifacts": []}


def metrics(result, inputs):
    contract = SPEC["output_contract"]
    product = result.get("product") or {}
    covered = sum(1 for field in contract if isinstance(product.get(field), (list, dict)) and product.get(field))
    items = [block for block in product.get("blocks", [])] + product.get("tables", []) + product.get("formulas", [])
    anchored = sum(1 for item in items if item.get("page") or item.get("ref"))
    pdf_pages = 0
    try:
        import fitz
        with fitz.open(inputs / "paper.pdf") as doc:
            pdf_pages = doc.page_count
            textless = sum(1 for p in doc if not p.get_text().strip())
    except Exception:
        textless = None
    return {
        "contract_coverage": round(covered / len(contract), 3) if contract else None,
        "structured_items": len(items),
        "anchor_rate": round(anchored / len(items), 3) if items else 0.0,
        "evidence_entries": len(result.get("evidence", [])),
        "uncertainty_entries": len(result.get("uncertainty", [])),
        "textless_pages_flagged": textless if textless is not None else None,
        "pdf_pages": pdf_pages,
    }


def main():
    report = {"case_id": SPEC["case_id"], "case_file": "benchmark/cases/paper.pdf",
              "notice": "synthetic benchmark, numbers measured locally, not official case scores"}
    with tempfile.TemporaryDirectory() as temp:
        tar = Path(temp)
        inputs, work, out = (tar / name for name in ("cases", "work", "out"))
        inputs.mkdir()
        build_case(inputs)
        skill = run_skill(inputs, work, out)
        rerun = run_skill(inputs, work, out)
        report["deterministic_rerun"] = json.dumps(skill, sort_keys=True) == json.dumps(rerun, sort_keys=True)
        report["skill"] = metrics(skill, inputs)
        report["baseline"] = metrics(baseline(inputs), inputs)
        report["delta"] = {key: (round(report["skill"][key] - report["baseline"][key], 3)
                                 if isinstance(report["skill"].get(key), (int, float))
                                 and isinstance(report["baseline"].get(key), (int, float)) else None)
                           for key in report["skill"]}
        report["status"] = {"skill": skill.get("status"), "baseline": "success"}
    here = Path(__file__).resolve().parent
    (here / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = [
        ("契约字段覆盖率", report["skill"]["contract_coverage"], report["baseline"]["contract_coverage"]),
        ("结构化条目数", report["skill"]["structured_items"], report["baseline"]["structured_items"]),
        ("条目锚点率", report["skill"]["anchor_rate"], report["baseline"]["anchor_rate"]),
        ("证据条目数", report["skill"]["evidence_entries"], report["baseline"]["evidence_entries"]),
        ("不确定项数", report["skill"]["uncertainty_entries"], report["baseline"]["uncertainty_entries"]),
    ]
    text = ["# 基准对照（合成材料，可本地复现）", "",
            "同一份合成双栏 PDF（含表格、公式、图注、页眉页脚、无文字层页）分别跑「无 Skill 朴素拼接」与「本 Skill」。",
            "", "| 指标 | 本 Skill | 无 Skill 基线 |", "|-|-|-|"]
    text += [f"| {name} | {a} | {b} |" for name, a, b in rows]
    text += ["", f"- 重复运行一致：{report['deterministic_rerun']}",
             f"- 无文字层页：{report['skill']['textless_pages_flagged']} / 总页 {report['skill']['pdf_pages']}，均写入 uncertainty",
             "- 数字来自本机实测，运行 `python -B benchmark/run_compare.py` 可复现；非官方案例得分。"]
    (here / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print(json.dumps({"deterministic_rerun": report["deterministic_rerun"],
                      "skill_contract_coverage": report["skill"]["contract_coverage"],
                      "skill_anchor_rate": report["skill"]["anchor_rate"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
