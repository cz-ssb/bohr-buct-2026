import difflib
import re
from runtime import dump, issue, load, main, material, source, write_csv

CITES = re.compile(r"\[(?P<number>\d+(?:\s*[,–-]\s*\d+)*)\]|(?P<sup>[⁰¹²³⁴⁵⁶⁷⁸⁹]+)|\\cite\w*\{(?P<keys>[^}]+)\}|\((?P<author>[\w-]+)(?: et al\.)?,\s*(?P<year>\d{4}[a-z]?)\)")
SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
DOI = re.compile(r"10\.\d{4,9}/\S+", re.I)

def library(path):
    if path.suffix.lower() == ".json":
        data = load(path)
        return data if isinstance(data, list) else data["items"]
    text = path.read_text(encoding="utf-8-sig")
    entries = []
    if path.suffix.lower() == ".bib":
        for rec in re.split(r"(?m)(?=^\s*@)", text):
            header = re.match(r"\s*@(\w+)[{(]\s*([^,]+),", rec)
            if header:
                fields = {k.lower(): v.strip('{}" ') for k, v in re.findall(r"(?im)(\w+)\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"[^\"]*\"|\d+)", rec[header.end():])}
                entries.append({"id": header[2], "type": header[1], "title": fields.get("title"), "author": [{"literal": a} for a in fields.get("author","").split(" and ") if a], "year": fields.get("year"), "DOI": fields.get("doi"), "container-title": fields.get("journal") or fields.get("booktitle"), "volume": fields.get("volume"), "issue": fields.get("number"), "page": fields.get("pages")})
    else:
        for index, rec in enumerate(re.split(r"(?m)^ER\s*-.*$", text), 1):
            fields = {}
            for tag, value in re.findall(r"(?m)^([A-Z0-9]{2})\s*-\s*(.+)$", rec):
                fields.setdefault(tag, []).append(value.strip())
            if fields:
                def first(*keys):
                    return next((fields[k][0] for k in keys if k in fields), None)
                entries.append({"id": first("ID") or str(index), "type": first("TY"), "title": first("TI","T1"), "author": [{"literal": a} for a in fields.get("AU",[])], "year": first("PY","Y1"), "DOI": first("DO"), "container-title": first("JO","T2"), "volume": first("VL"), "issue": first("IS"), "page": "-".join(filter(None, (first("SP"),first("EP")))) or None})
    return entries

def author(row):
    return ", ".join(a.get("literal") or " ".join(filter(None, (a.get("family"), a.get("given")))) for a in row.get("author", []))

def year(row):
    return str(row.get("year") or next((p[0] for p in row.get("issued", {}).get("date-parts", []) if p), ""))[:4]

def norm(value):
    return " ".join(re.findall(r"\w+", (value or "").casefold()))

def process(args, case):
    manuscript = material(args.input, {".md",".txt",".tex"}, ("manuscript.md",))
    refs = material(args.input, {".bib",".ris",".json"}, ("references.csl.json","references.json"))
    if not manuscript or not refs:
        raise ValueError("manuscript or reference library missing")
    text = manuscript.read_text(encoding="utf-8-sig")
    rows = library(refs)
    canonical, decisions, problems, mapping = {}, [], [], {}
    for i, row in enumerate(rows, 1):
        row.setdefault("id", str(i))
        for field in ("title","DOI","volume","issue","page","container-title","type"):
            row.setdefault(field, None)
        doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", row["DOI"] or "", flags=re.I).strip()
        row["DOI"] = doi or None
        if doi and not DOI.fullmatch(doi):
            problems.append(issue(row["id"], "DOI syntax invalid"))
        chosen = row
        for old in canonical.values():
            match_doi = bool(doi and DOI.fullmatch(doi) and old["DOI"] and old["DOI"].casefold() == doi.casefold())
            same_context = bool(author(row) and norm(author(old)) == norm(author(row)) and year(old) and year(old) == year(row))
            title_score = difflib.SequenceMatcher(None, norm(old["title"]), norm(row["title"])).ratio() if old["title"] and row["title"] else 0
            compatible = all(not old[k] or not row[k] or old[k] == row[k] for k in ("volume","issue","page")) and (not old["DOI"] or not doi or old["DOI"].casefold() == doi.casefold())
            if (match_doi and compatible and (not old["title"] or not row["title"] or title_score >= .85)) or (same_context and title_score == 1 and compatible):
                chosen = old
                decisions.append({"key": row["id"], "target": old["id"], "decision": "merge", "confidence": 1 if match_doi else .95, "basis": "DOI" if match_doi else "title, author, year and compatible publication fields"})
                for field, value in row.items():
                    if not old.get(field) and value:
                        old[field] = value
                break
            if match_doi:
                problems.append(issue(row["id"], "same DOI with conflicting publication metadata"))
            if same_context or match_doi or title_score >= .9:
                decisions.append({"key": row["id"], "target": old["id"], "decision": "keep separate", "confidence": None, "basis": "insufficient matching metadata or conflicting fields"})
        canonical[chosen["id"]] = chosen
        mapping[str(row["id"])] = chosen["id"]
        mapping.setdefault(str(i), chosen["id"])
    heading = re.search(r"(?im)^#{1,6}\s*(?:References|Bibliography|参考文献)\s*$", text)
    body = text[:heading.start()] if heading else text
    apa = str(case.get("style","")).lower().startswith("apa")
    number_map, citation_rows, chunks = {}, [], []
    previous = 0
    for m in CITES.finditer(body):
        if m["author"]:
            found = [r["id"] for r in canonical.values() if m["author"].casefold() in norm(author(r)).split() and year(r) == m["year"]]
            keys = found if len(found) == 1 else [m[0]]
        else:
            raw = m["number"] or (m["sup"] or "").translate(SUPER) or m["keys"]
            keys = []
            for part in re.split(r"\s*,\s*", raw):
                span = re.fullmatch(r"(\d+)\s*[–-]\s*(\d+)", part)
                if span and 0 <= int(span[2])-int(span[1]) <= 500:
                    keys.extend(str(a) for a in range(int(span[1]), int(span[2])+1))
                else:
                    keys.append(part.strip())
        linked = [mapping.get(k, k if k in canonical else None) for k in keys]
        for ident in linked:
            if ident is not None:
                number_map.setdefault(ident, len(number_map)+1)
        unresolved = None in linked
        if unresolved:
            problems.append(issue(m[0], "missing or ambiguous reference", str(m.start())))
        changed = m[0]
        if not unresolved and apa and not m["author"]:
            labels = []
            for ident in linked:
                entry = canonical[ident]
                authors = entry.get("author", [])
                if not authors or not year(entry):
                    break
                names = [a.get("family") or a.get("literal") for a in authors]
                if any(not name for name in names):
                    break
                short = " & ".join(names) if len(names) <= 2 else names[0] + " et al."
                labels.append(short + ", " + year(entry))
            if len(labels) == len(linked):
                changed = "(" + "; ".join(labels) + ")"
            else:
                unresolved = True
                problems.append(issue(m[0], "author or year missing for APA conversion", str(m.start())))
        elif not unresolved and not m["keys"] and not m["author"]:
            changed = "[" + ",".join(str(number_map[k]) for k in linked) + "]"
        chunks.extend((body[previous:m.start()], changed))
        previous = m.end()
        citation_rows.append({"ref": manuscript.name+"#"+str(m.start()), "offset":m.start(),"paragraph":body.count("\n\n",0,m.start())+1,"marker":m[0],"revised":changed,"keys":linked,"status":"unresolved" if unresolved else "resolved", "context":body[body.rfind("\n",0,m.start())+1:body.find("\n",m.end()) if "\n" in body[m.end():] else len(body)]})
    ordered = list(number_map) + [k for k in canonical if k not in number_map]
    if apa:
        ordered.sort(key=lambda k: (norm(author(canonical[k])), year(canonical[k]), norm(canonical[k]["title"])))
    formatted = []
    for k in ordered:
        row = canonical[k]
        publication = " ".join(filter(None, (row["container-title"], str(row["volume"] or ""), ("("+str(row["issue"])+")") if row["issue"] else "", row["page"])))
        doi = " https://doi.org/" + row["DOI"] if row["DOI"] and DOI.fullmatch(row["DOI"]) else ""
        parts = [author(row), "(" + year(row) + ")" if year(row) else "", row["title"], publication] if apa else [author(row), row["title"], publication, year(row)]
        prefix = ("[" + str(number_map[k]) + "] ") if k in number_map and not apa else ""
        formatted.append(prefix + ". ".join(filter(None, parts)) + "." + doi)
    reference_text = "\n\n".join(formatted)
    revised = "".join(chunks) + body[previous:] + "\n\n## References\n\n" + reference_text + "\n"
    (args.out/"manuscript_revised.md").write_text(revised,encoding="utf-8")
    (args.out/"references_formatted.md").write_text(reference_text,encoding="utf-8")
    (args.out/"dedupe_report.md").write_text("\n".join(str(d) for d in decisions) or "No duplicates matched.",encoding="utf-8")
    (args.out/"unresolved.md").write_text("\n".join(p["item"]+" — "+p["reason"] for p in problems) or "No unresolved markers.",encoding="utf-8")
    dump(args.out/"references.csl.json", [canonical[k] for k in ordered])
    write_csv(args.out/"citation_map.csv",["ref","offset","paragraph","marker","revised","keys","status","context"],citation_rows)
    return {"status":"partial" if problems else "success","product":{"manuscript_revised":revised,"references":[canonical[k] for k in ordered],"citation_map":citation_rows,"number_map":number_map,"dedupe_report":decisions,"unresolved":problems},"evidence":[source(manuscript.name+"#"+str(r["offset"]),r["marker"],"line") for r in citation_rows],"changes":decisions,"uncertainty":problems,"artifacts":["manuscript_revised.md","references.csl.json","references_formatted.md","citation_map.csv","dedupe_report.md","unresolved.md"]}

if __name__ == "__main__":
    main(process)
