from collections import defaultdict
from runtime import dump, issue, load, main, source, write_csv

PAPER_FIELDS = ["paper_id", "group", "question", "method", "dataset", "evaluation", "finding", "conditions", "limitation", "ref"]

def process(args, case):
    problems, evidence = [], []
    if args.fill:
        fill = args.fill
    elif (args.work / "fill.json").is_file():
        fill = args.work / "fill.json"
    else:
        fill = args.input / "analysis.json"
    data = load(fill) if fill.is_file() else {}
    def check(ref):
        file = (args.input / ref["file"]).resolve()
        if not file.is_relative_to(args.input.resolve()) or not file.is_file():
            return None
        content = file.read_text(encoding="utf-8-sig")
        quote = ref["quote"]
        index = content.find(quote) if quote.strip() else -1
        if index < 0:
            return None
        record = source(ref["file"] + "#L" + str(content.count("\n", 0, index) + 1), quote, "line")
        evidence.append(record)
        return record
    matrix, groups = [], defaultdict(list)
    for row in data.get("papers", []):
        if row.get("relevant") is False:
            continue
        ref = check(row["evidence"])
        if not ref:
            problems.append(issue(row["paper_id"], "paper evidence not found"))
            continue
        entry = {key: row.get(key) for key in PAPER_FIELDS}
        entry["ref"] = ref["ref"]
        matrix.append(entry)
        groups[row.get("group") or "未分组"].append(entry)
        if any(not entry[key] for key in PAPER_FIELDS):
            problems.append(issue(row["paper_id"], "evidence matrix fields need review", ref["ref"]))
    claims = {}
    known_ids = {row["paper_id"] for row in matrix}
    for section in ("gaps", "contributions", "background"):
        claims[section] = []
        for item in data.get(section, []):
            refs = [check(ref) for ref in item.get("evidence", [])]
            if not refs or not all(refs) or (section == "gaps" and not (set(item.get("papers", [])) <= known_ids and item.get("papers"))):
                problems.append(issue(section, "claim lacks verifiable evidence", item["claim"]))
                continue
            claims[section].append({**item, "evidence": refs})
    for name in ("papers", "background", "gaps", "contributions"):
        if not data.get(name):
            problems.append(issue(name, "材料未提供结构化证据，建议补"))
    if not data:
        dump(args.work / "fill_template.json",
             {"papers": [], "background": [], "gaps": [], "contributions": []})
        (args.work / "next_steps.md").write_text(
            "# 先建证据矩阵，再成文\n\n"
            "把 `/app/work/fill_template.json` 填成 analysis 结构后重跑。每条 evidence 为 "
            "{\"file\": 材料相对路径, \"quote\": 逐字原文}，quote 必须能在该文件中原样找到，否则该条会被拒收。\n\n"
            "papers 每条字段：" + ", ".join(PAPER_FIELDS) + "。gaps 每条必须给 papers（已纳入的 paper_id）与 evidence；"
            "contributions 每条给 claim 与 evidence，并在 kind 标注 evidence 还是 author-judgement。\n\n"
            "可用材料：\n" + "\n".join("- " + p.relative_to(args.input).as_posix()
                                      for p in sorted(args.input.rglob("*")) if p.is_file() and p.name not in {"task.md", "case.json"}),
            encoding="utf-8")
    def cite(record):
        return "".join("[" + e["ref"] + "]" for e in record["evidence"])

    def prose(records, empty="材料未提供可核验内容。"):
        return "".join(record["claim"].rstrip("。.") + "。" + cite(record) for record in records) or empty

    related = []
    for group, rows in sorted(groups.items()):
        pieces = []
        for row in rows:
            parts = []
            if row["method"]:
                parts.append("采用" + row["method"])
            if row["dataset"]:
                parts.append("在" + row["dataset"] + "上")
            if row["evaluation"]:
                parts.append("以" + row["evaluation"] + "评价")
            if row["finding"]:
                parts.append("发现" + row["finding"])
            if row["conditions"]:
                parts.append("该结论成立于" + row["conditions"])
            if row["limitation"]:
                parts.append("其局限是" + row["limitation"])
            pieces.append(row["paper_id"] + " " + "，".join(parts) + " [" + row["ref"] + "]")
        related.append("在" + group + "这一维度上，" + "；".join(pieces) + "。")
    intro = (
        "# 研究背景\n\n" + prose(claims["background"])
        + "\n\n# 相关工作\n\n" + ("".join(related) or "材料未提供。")
        + "\n\n# 研究空白\n\n" + prose(claims["gaps"])
        + "\n\n# 本文贡献\n\n" + ("\n".join(str(i) + ". " + r["claim"].rstrip("。.") + "。" + cite(r)
                                        for i, r in enumerate(claims["contributions"], 1))
                                    or "材料未提供可核验内容。") + "\n")
    (args.out / "intro.md").write_text(intro, encoding="utf-8")
    write_csv(args.out / "evidence_matrix.csv", PAPER_FIELDS, matrix)
    write_csv(args.out / "contribution_map.csv", ["claim", "evidence", "kind"], claims["contributions"])
    dump(args.out / "gap_evidence.json", claims["gaps"])
    (args.out / "citation_coverage.md").write_text("已纳入：" + ", ".join(sorted(known_ids)) + "\n\n仅检查提供的材料。关键工作与近期进展的覆盖范围需复核。\n", encoding="utf-8")
    (args.out / "review_notes.md").write_text("\n".join(p["item"] + " — " + p["reason"] for p in problems) or "未发现缺失的引文。逐条复核语义蕴含。", encoding="utf-8")
    return {"status": "partial" if problems else "success", "product": {"intro": intro, "intro_markdown": intro, "evidence_matrix": matrix, "gap_evidence": claims["gaps"], "contribution_map": claims["contributions"]}, "uncertainty": problems, "evidence": evidence, "artifacts": ["intro.md","evidence_matrix.csv","gap_evidence.json","contribution_map.csv","citation_coverage.md","review_notes.md"]}

if __name__ == "__main__":
    main(process)
