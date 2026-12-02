import difflib
import re
from runtime import dump, issue, load, main, material, source, write_csv

FACTS = re.compile(r"\\(?:cite\w*|ref)\{[^}]+\}|\$[^$\n]+\$|(?:Fig\.|Table|图|表)\s*\d+|[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:[ \t]*(?:%|mm|cm|kg|ms|mg|Hz|°C|GB)\b|%)?", re.I)
HEDGES = re.compile(r"\b(?:may|might|could|likely|possibly|significant(?:ly)?|strongly|clearly|not|only|never|causes?|associated with)\b|可能|或许|显著|仅|不|未|导致|相关", re.I)
REGISTERS = {"journal":"Avoid promotional emphasis.", "thesis":"Define abbreviations at first use.", "grant":"Preserve the distinction between plans and completed work.", "review-reply":"Keep responses specific and courteous.", "abstract":"Preserve compact scope and stated limitations."}
TYPES = {"grammar", "article", "tense", "collocation", "terminology", "register", "concision", "hedging"}

# Deterministic typography fixes: no language model involved, each one is
# reversible and cannot touch numbers, citations or hedge strength.
MECHANICAL = [
    (re.compile(r"(\b[\w\-]+)[ \t]+\1\b", re.I), r"\1", "grammar", "duplicated word"),
    (re.compile(r"[ \t]+([,.;:!?])"), r"\1", "grammar", "space before punctuation"),
    (re.compile(r"([^\s])[ \t]{2,}"), r"\1 ", "grammar", "repeated spaces inside a sentence"),
    (re.compile(r"\([ \t]+"), "(", "grammar", "space after opening parenthesis"),
    (re.compile(r"\bet[ \t]+al[ \t]*\."), "et al.", "grammar", "spacing inside 'et al.'"),
    (re.compile(r",([A-Za-z])"), r", \1", "grammar", "missing space after comma"),
]


def apply_mechanical(text):
    """Apply safe typography fixes; returns (text, edits)."""
    edits = []
    for pattern, repl, kind, why in MECHANICAL:
        def substitute(match):
            before = match.group(0)
            after = match.expand(repl)
            if before == after or signature(before) != signature(after):
                return before
            edits.append({"start": match.start(), "end": match.end(), "before": before,
                          "after": after, "type": kind, "why": why,
                          "decision": "必改", "scope": "mechanical"})
            return after
        text = pattern.sub(substitute, text)
    return text, edits


def signature(text):
    facts = [re.sub(r"\s+", " ", match.group()).strip() for match in FACTS.finditer(text)]
    return [facts, [m.group().casefold() for m in HEDGES.finditer(text)]]

def process(args, case):
    path = material(args.input, {".txt", ".md"}, ("manuscript.md",))
    if not path:
        raise ValueError("manuscript missing")
    text = path.read_text(encoding="utf-8-sig")
    protected = [(m.start(), m.end()) for m in FACTS.finditer(text)]
    boundaries = {0, len(text)}
    for match in re.finditer(r"[.!?。！？](?=\s|$)|[。！？]|\n", text):
        if not any(a <= match.start() < b for a, b in protected):
            boundaries.add(match.end())
    edits, problems = [], []
    offset = 0
    fragments = []
    if args.fill:
        proposals = load(args.fill)
    elif (args.work / "fill.json").is_file():
        proposals = load(args.work / "fill.json")
    else:
        proposals = []
    for proposal in sorted(proposals, key=lambda row: row["start"]):
        start, end, after = (proposal[key] for key in ("start", "end", "after"))
        before = text[start:end]
        tags = proposal.get("type")
        reason = None
        if start < offset or not 0 <= start < end <= len(text) or any(start < x < end for x in boundaries):
            reason = "edit crosses a sentence boundary or overlaps an accepted edit"
        elif signature(before) != signature(after):
            reason = "fact or hedge fingerprint changed"
        elif tags not in TYPES or not proposal.get("why") or (len(before) > 25 and difflib.SequenceMatcher(None, before, after, autojunk=False).ratio() < 0.65):
            reason = "edit requires a valid type, justification and minimal change"
        if reason:
            problems.append(issue("edit", reason, str(start)))
            continue
        fragments.extend((text[offset:start], after))
        offset = end
        edits.append({**proposal, "before": before, "decision": "建议改", "diff": list(difflib.SequenceMatcher(None, before, after).get_opcodes())})
    revised = "".join(fragments) + text[offset:]
    revised, mechanical = apply_mechanical(revised)
    edits.extend(mechanical)
    if signature(text) != signature(revised):
        problems.append(issue("document", "whole-document fingerprint failed; edits reverted"))
        revised, edits = text, []
    term_file = args.input / "terminology.json"
    terms = load(term_file) if term_file.is_file() else []
    for term in terms:
        for variant in term.get("variants", []):
            if variant != term["canonical"] and variant in revised:
                problems.append(issue(term["canonical"], f"variant remains: {variant}", path.name))
    register = case.get("register", "journal")
    if not proposals:
        problems.append(issue("editing", f"sentence-level language review pending; {len(mechanical)} mechanical typography fixes applied", path.name))
        dump(args.work / "fill_template.json", [])
        lines = sorted(boundaries)
        (args.work / "next_steps.md").write_text(
            "# 待润色句段（按偏移填写 fill.json 后重跑）\n\n"
            "fill.json 是一个数组，每条 {\"start\": 起始字符偏移, \"end\": 结束偏移, \"after\": 改后文本, "
            "\"type\": grammar|article|tense|collocation|terminology|register|concision|hedging, \"why\": 理由}。"
            "只做句内最小编辑，不得改动数字、引用、图号与 hedge 强度，否则脚本会拒收该条。\n\n"
            + "\n".join(f"- [{a}:{b}] {text[a:b]}" for a, b in zip(lines, lines[1:]) if b > a and text[a:b].strip()),
            encoding="utf-8")
        (args.work / "sentence_offsets.json").write_text(
            __import__("json").dumps([{"start": a, "end": b, "text": text[a:b]} for a, b in zip(lines, lines[1:]) if b > a],
                                    ensure_ascii=False, indent=2), encoding="utf-8")
    for edit in edits:
        edit.setdefault("ref", f"{path.name}#{edit['start']}")
    report = {"facts_unchanged": signature(text)[0] == signature(revised)[0],
              "hedges_unchanged": signature(text)[1] == signature(revised)[1],
              "register": register, "issues": problems,
              "mechanical_fixes": len(mechanical)}
    (args.out / "revised.md").write_text(revised, encoding="utf-8")
    write_csv(args.out / "edits.csv", ["start", "end", "before", "after", "type", "why", "decision", "diff"], edits)
    write_csv(args.out / "term_table.csv", ["term", "canonical", "variants", "first_use_definition", "section"], terms)
    dump(args.out / "integrity_report.json", report)
    (args.out / "manual_check.md").write_text(REGISTERS.get(register, REGISTERS["journal"]) + "\n\n" + "\n".join("- " + p["reason"] for p in problems), encoding="utf-8")
    return {"status": "partial" if problems else "success", "product": {"revised_text": revised, "revised_markdown": revised, "edits": edits, "term_table": terms, "integrity_report": report}, "evidence": [source(path.name + "#" + str(e["start"]), e["before"], "line") for e in edits], "changes": edits, "uncertainty": problems, "artifacts": ["revised.md","edits.csv","term_table.csv","integrity_report.json","manual_check.md"]}

if __name__ == "__main__":
    main(process)
