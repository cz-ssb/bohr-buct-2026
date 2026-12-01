import hashlib
import re
import unicodedata
from collections import defaultdict
from runtime import dump, issue, load, main, source, write_csv

TYPES = {"Researcher", "Material", "Method", "Task", "Metric", "Conclusion"}
PREDICATES = {"uses", "evaluates_on", "measures", "compares_with", "outperforms", "supports", "limits", "reports"}
STRENGTH = {"direct", "indirect", "review-relayed"}

def key(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def records(obj):
    if isinstance(obj, list):
        for child in obj:
            yield from records(child)
    if isinstance(obj, dict):
        pid = obj.get("para_id") or obj.get("paragraph_id") or obj.get("id")
        text = obj.get("text") or obj.get("content")
        if isinstance(pid, str) and isinstance(text, str):
            yield pid, text
        for child in obj.values():
            if isinstance(child, (dict, list)):
                yield from records(child)

def process(args, case):
    corpus = load(args.input / "corpus-manifest.json")
    index = load(args.input / "material.json")
    manifest = corpus if isinstance(corpus, list) else corpus.get("papers") or corpus.get("sources") or []
    if isinstance(manifest, dict):
        manifest = list(manifest.values())
    papers, paragraphs, problems = [], {}, []
    for position, role in enumerate(("primary", "secondary")):
        doc = load(args.input / (role + "-material.json"))
        info = {**(manifest[position] if position < len(manifest) else {}), **{k: doc[k] for k in ("paper_id", "title", "doi", "authors") if k in doc}}
        paper_id = info.get("paper_id") or info.get("id") or role
        if paper_id in paragraphs:
            raise ValueError("duplicate paper_id")
        info["paper_id"] = paper_id
        papers.append(info)
        role_index = index.get(role, []) if isinstance(index, dict) else []
        paragraphs[paper_id] = dict(records(role_index))
        paragraphs[paper_id].update(records(doc))
        if not paragraphs[paper_id]:
            problems.append(issue(paper_id, "no JATS paragraph records found"))
    nodes, edges, evidence, decisions = {}, [], [], []
    if papers and len(papers) > 1:
        identities = {str(p.get("doi") or p.get("paper_id")) for p in papers}
        if len(identities) < len(papers):
            problems.append(issue("corpus", "two material roles resolve to the same paper identity; "
                                            "cross-paper graph would be contaminated"))
    if args.fill:
        fill = load(args.fill)
    elif (args.work / "fill.json").is_file():
        fill = load(args.work / "fill.json")
    else:
        fill = {"relations": []}
    for row in fill.get("relations", []):
        paper_id, para_id = row["paper_id"], row["para_id"]
        if paper_id not in paragraphs:
            problems.append(issue("edge", "unknown paper_id in fill", str(paper_id)))
            continue
        if para_id not in paragraphs[paper_id]:
            problems.append(issue("edge", "paragraph id is not part of the declared paper",
                                  f"{paper_id}#{para_id}"))
            continue
        text = paragraphs.get(paper_id, {}).get(para_id, "")
        quote, pred, cue = row["quote"], row["pred"], row.get("cue", "")
        endpoints = [row["subject"], row["object"]]
        if not quote or quote not in text or pred not in PREDICATES or not cue.strip() or cue not in quote or any(not n.get("surface") or n["surface"] not in quote or n.get("type") not in TYPES for n in endpoints):
            problems.append(issue("edge", "missing exact source span, predicate cue, or entity", f"{paper_id}#{para_id}"))
            continue
        strength = row.get("strength", "indirect")
        if strength not in STRENGTH:
            problems.append(issue("edge", "unknown evidence strength", para_id))
            continue
        if re.search(r"\b(?:prior work|previously reported|according to)\b|已有研究|前人报道", quote, re.I):
            strength = "review-relayed"
        ev = source(f"{paper_id}#{para_id}", quote)
        evidence.append(ev)
        ids = []
        for n in endpoints:
            ident = "n-" + hashlib.sha256(repr((paper_id, para_id, n["type"], n["surface"])).encode()).hexdigest()[:16]
            nodes[ident] = {**n, "id": ident, "paper_id": paper_id, "para_id": para_id, "quote": quote, "normalized_key": key(n["surface"]), "aliases": n.get("aliases", [])}
            ids.append(ident)
        condition = row.get("condition")
        if condition and condition not in quote:
            problems.append(issue("edge", "condition not verbatim in evidence", ev["ref"]))
            continue
        ident = "e-" + hashlib.sha256(repr((ids, pred, quote, condition)).encode()).hexdigest()[:16]
        if any(e["id"] == ident for e in edges):
            continue
        edges.append({"id": ident, "subj": ids[0], "pred": pred, "obj": ids[1], "condition": condition, "polarity": row.get("polarity", "unresolved"), "evidence": ev, "strength": strength, "status": "candidate"})
    by_name = defaultdict(list)
    for node in nodes.values():
        by_name[node["normalized_key"]].append(node)
    for same in by_name.values():
        for i, left in enumerate(same):
            for right in same[i+1:]:
                if left["paper_id"] == right["paper_id"]:
                    continue
                definition = left.get("definition")
                merge = bool(left["type"] == right["type"] and definition and definition == right.get("definition") and definition in left["quote"] and definition in right["quote"])
                decisions.append({"left": left["id"], "right": right["id"], "decision": "merge" if merge else "negative", "reason": "matching type and verbatim definition" if merge else "distinct types or insufficient shared definition"})
    queries = []
    direct_metrics = {e["obj"] for e in edges if e["strength"] == "direct"}
    for name, matches in (
        ("comparisons", [e for e in edges if e["pred"] in {"compares_with", "outperforms"}]),
        ("direct", [e for e in edges if e["strength"] == "direct"]),
        ("metrics_with_only_indirect_evidence", [e for e in edges if e["obj"] not in direct_metrics and nodes[e["obj"]]["type"] == "Metric" and e["strength"] != "direct"]),
    ):
        queries.append({"query": name, "status": "found" if matches else "insufficient_evidence", "edges": matches, "nodes": [nodes[n] for n in sorted({e[k] for e in matches for k in ("subj", "obj")})], "evidence": [e["evidence"] for e in matches]})
    if not edges:
        problems.append(issue("graph", "no evidence-bound relations provided"))
    if not fill.get("relations"):
        dump(args.work/"fill_template.json", {"relations": []})
        (args.work/"relation_schema.md").write_text(
            "# 关系填写约定\n\n每条关系必须能通过脚本校验：quote 必须逐字出现在指定段落的文本里，"
            "cue 必须是 quote 中的原文谓词，subject.surface 与 object.surface 也必须出现在 quote 中，"
            "condition 若填写则同样要逐字出现。type 取 Researcher/Material/Method/Task/Metric/Conclusion；"
            "pred 取 " + ", ".join(sorted(PREDICATES)) + "；strength 取 direct/indirect/review-relayed。\n\n"
            "示例（非正式结果）：\n```json\n{\"relations\": [{\"paper_id\": \"P1\", \"para_id\": \"PARA-1\", \"quote\": \"…\", "
            "\"pred\": \"uses\", \"cue\": \"uses\", \"subject\": {\"surface\": \"…\", \"type\": \"Method\"}, "
            "\"object\": {\"surface\": \"…\", \"type\": \"Material\"}, \"condition\": null, \"strength\": \"direct\"}]}\n```\n",
            encoding="utf-8")
        (args.work/"paragraphs.md").write_text(
            "# 可引用段落清单（JATS 段落 ID，不用页码）\n\n"
            + "\n".join(f"## {paper_id} / {para_id}\n\n{text[:1200]}\n"
                       for paper_id, body in paragraphs.items() for para_id, text in body.items() if text.strip()),
            encoding="utf-8")
    graph = {"papers": papers, "nodes": list(nodes.values()), "edges": edges, "alignments": decisions, "queries": queries}
    dump(args.out / "graph.json", graph)
    dump(args.out / "alignment_log.json", decisions)
    write_csv(args.out / "nodes.csv", ["id","type","surface","paper_id","para_id","quote","normalized_key","aliases"], nodes.values())
    write_csv(args.out / "edges.csv", ["id","subj","pred","obj","condition","polarity","strength","status","evidence"], edges)
    (args.out / "queries.md").write_text("\n\n".join("## " + q["query"] + "\n\n" + q["status"] + "\n" + "\n".join("- " + e["ref"] + " " + e["quote"] for e in q["evidence"]) for q in queries) + "\n", encoding="utf-8")
    return {"status": "partial" if problems else "success", "product": {"graph": graph, "nodes": list(nodes.values()), "edges": edges, "alignment_log": decisions, "queries": queries}, "evidence": evidence, "uncertainty": problems, "artifacts": ["graph.json","alignment_log.json","nodes.csv","edges.csv","queries.md"]}

if __name__ == "__main__":
    main(process)
