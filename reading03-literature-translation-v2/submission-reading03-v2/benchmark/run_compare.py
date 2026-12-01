"""合成材料上的对照基准：同一输入分别跑「无 Skill 朴素做法」与「本 Skill」，输出可复现的实测数字。

不是官方案例，也不是预先写好的答案；输入取自 examples/fixture.json 的合成样例。
运行：python -B benchmark/run_compare.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "examples/fixture.json").read_text(encoding="utf-8"))
CONTRACT = SPEC["case"]["output_contract"]
LOCATORS = ("ref", "where", "page", "start", "offset", "path", "line", "para", "para_id", "paragraph", "sid", "source", "file", "evidence")


def build_case(directory):
    (directory / "case.json").write_text(json.dumps(SPEC["case"], ensure_ascii=False), encoding="utf-8")
    for name, value in SPEC["files"].items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
        if name.endswith(".pdf"):
            try:
                from pypdf import PdfWriter
            except ImportError:
                (directory / name).write_bytes(b"%PDF-1.4\n")
            else:
                writer = PdfWriter()
                writer.add_blank_page(width=300, height=400)
                writer.write(directory / name)
        else:
            (directory / name).write_text(text, encoding="utf-8")


def run_skill(directory, work, out):
    args = [sys.executable, "-B", str(ROOT / "scripts/run_case.py"),
            "--input", str(directory), "--work", str(work), "--out", str(out)]
    if "fill" in SPEC:
        fill = work.parent / "fill.json"
        fill.write_text(json.dumps(SPEC["fill"], ensure_ascii=False), encoding="utf-8")
        args.extend(("--fill", str(fill)))
    subprocess.run(args, cwd=work.parent, capture_output=True, check=True, timeout=300)
    return json.loads((out / "result.json").read_text(encoding="utf-8"))


def baseline(directory):
    """无 Skill 基线：把材料原文直接当成结果，不做检查、不给定位。"""
    body = "\n".join(v for k, v in SPEC["files"].items() if isinstance(v, str))
    return {"case_id": SPEC["case"]["case_id"], "status": "success", "product": {"text": body},
            "evidence": [], "uncertainty": [], "artifacts": []}


def walk(value, out):
    if isinstance(value, dict):
        out.append(value)
        for item in value.values():
            walk(item, out)
    elif isinstance(value, list):
        for item in value:
            walk(item, out)


def metrics(result):
    product = result.get("product") or {}
    present = sum(1 for field in CONTRACT if field in product)
    filled = sum(1 for field in CONTRACT if product.get(field) not in (None, {}, [], ""))
    records = [x for x in product.values() if x]
    items = []
    walk(product, items)
    issues = result.get("uncertainty") or []
    anchored = sum(1 for item in items if any(item.get(key) for key in LOCATORS))
    return {
        "contract_fields_present": round(present / len(CONTRACT), 3) if CONTRACT else None,
        "contract_fields_filled": round(filled / len(CONTRACT), 3) if CONTRACT else None,
        "structured_items": len(items) + len(issues),
        "anchor_rate": round((anchored + sum(1 for i in issues if i.get("where"))) / (len(items) + len(issues)), 3) if (items or issues) else 0.0,
        "evidence_entries": len(result.get("evidence") or []),
        "reported_issues": len(result.get("uncertainty") or []),
    }


def main():
    report = {"case_id": SPEC["case"]["case_id"],
              "notice": "synthetic benchmark, numbers measured locally, not official case scores"}
    with tempfile.TemporaryDirectory() as temp:
        tar = Path(temp)
        inputs, work, out = (tar / "input", tar / "work", tar / "out")
        inputs.mkdir()
        work.mkdir()
        build_case(inputs)
        first = run_skill(inputs, work, out)
        second = run_skill(inputs, work, out)
        report["deterministic_rerun"] = json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
        report["skill"] = metrics(first)
        report["baseline"] = metrics(baseline(inputs))
        report["status"] = {"skill": first.get("status"), "baseline": "success"}
        validator = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/validate_output.py"),
                                    str(out / "result.json")], capture_output=True, encoding="utf-8")
        report["self_check"] = {"exit_code": validator.returncode,
                                "summary": [line for line in (validator.stdout or "").splitlines() if line.startswith("validator")]}
    here = Path(__file__).resolve().parent
    (here / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = [("契约字段存在率", "contract_fields_present"), ("契约字段非空率", "contract_fields_filled"),
            ("结构化条目数", "structured_items"), ("条目锚点率", "anchor_rate"),
            ("证据条目数", "evidence_entries"), ("上报的不确定项", "reported_issues")]
    text = ["# 基准对照（合成材料，可本地复现）", "",
            "同一份合成输入分别跑「无 Skill 朴素做法」与「本 Skill」，指标由 `benchmark/run_compare.py` 实测。", "",
            "| 指标 | 本 Skill | 无 Skill 基线 |", "|-|-|-|"]
    text += [f"| {name} | {report['skill'][key]} | {report['baseline'][key]} |" for name, key in rows]
    text += ["", f"- 重复运行一致：{report['deterministic_rerun']}",
             f"- 独立自查（scripts/validate_output.py）：exit={report['self_check']['exit_code']} "
             f"{report['self_check']['summary'][0] if report['self_check']['summary'] else ''}",
             f"- 运行状态：Skill={report['status']['skill']}，基线={report['status']['baseline']}",
             "- 数字来自本机实测；非官方案例得分，也不替代正式评测。"]
    (here / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print(json.dumps({k: report["skill"][k] for k in ("contract_fields_filled", "anchor_rate", "reported_issues")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()


