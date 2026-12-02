import re
from platform_tools import pdf_pages
from runtime import dump, issue, load, main, material, source, write_csv

TOKENS = re.compile(r"\\(?:cite\w*|ref)\{[^}]+\}|\$\$[\s\S]+?\$\$|\$[^$\n]+\$|(?:Fig\.?|Table|图|表)\s*\d+(?:\.\d+)?|[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:[ \t]*(?:%|kg|ms|mm|cm|GB|Hz|°C)\b|%)?")
PLACEHOLDER = re.compile(r"⟦T\d+⟧")
NEGATION = re.compile(r"\b(?:not|never|no|without)\b|并非|没有|未|不|无",re.I)
HEDGE = re.compile(r"\b(?:may|might|possibly|only|likely)\b|可能|或许|仅",re.I)

def process(args, case):
    path = material(args.input,{".txt",".md",".pdf"},("source.txt","source.md"))
    if not path:
        raise ValueError("source missing")
    problems, evidence = [], []
    backend = "text"
    if path.suffix.lower()==".pdf":
        try:
            pages, backend, notes = pdf_pages(path)
        except LookupError as exc:
            raise ValueError("PDF text unavailable: " + str(exc))
        for note in notes:
            problems.append(issue(path.name, "backend probe: " + note))
        if backend != "PyMuPDF":
            problems.append(issue(path.name, f"used {backend} text layer; column and paragraph boundaries need review"))
    else:
        pages = path.read_text(encoding="utf-8-sig").split("\f")
    path_key = path.relative_to(args.input).as_posix()
    glossary_path = args.input / "glossary.json"
    glossary = load(glossary_path) if glossary_path.is_file() else []
    terms = {r["src"].casefold():r for r in glossary}
    if args.fill:
        proposals = load(args.fill)
    elif (args.work / "fill.json").is_file():
        proposals = load(args.work / "fill.json")
    else:
        proposals = {}
    rows, hits, good = [], 0, 0
    for page,text in enumerate(pages,1):
        if not text.strip():
            problems.append(issue(path_key,"page has no text layer",f"p{page}"))
        for match in re.finditer(r"\S[\s\S]*?(?=\n[ \t]*\n|\s*\Z)",text):
            raw = match[0]
            ident = f"p{page:03d}-s{1+sum(r['page']==page for r in rows):03d}"
            locator = f"{path_key}#{ident}"
            evidence.append(source(locator,raw))
            values = []
            def mask(m):
                values.append(m[0])
                return f"⟦T{len(values)}⟧"
            protected = TOKENS.sub(mask,raw)
            for long, short in re.findall(r"([A-Za-z][A-Za-z -]{3,80})\s*\(([A-Z]{2,8})\)",raw):
                terms.setdefault(short.casefold(),{"src":short,"tgt":"","lock":"soft","source":locator,"definition":long})
            proposed = proposals.get(ident,"")
            expected = [f"⟦T{i}⟧" for i in range(1,len(values)+1)]
            if not proposed or PLACEHOLDER.findall(proposed) != expected or TOKENS.search(PLACEHOLDER.sub("",proposed)):
                translated = None
                problems.append(issue(ident,"missing translation or changed protected tokens",locator))
            else:
                translated = PLACEHOLDER.sub(lambda m: values[int(m[0][2:-1])-1],proposed)
                for guard in (NEGATION,HEDGE):
                    if bool(guard.search(raw)) != bool(guard.search(translated)):
                        problems.append(issue(ident,"negation or qualifier requires semantic review",locator))
                for term in glossary:
                    if term.get("lock")=="hard" and term["src"].casefold() in raw.casefold():
                        hits += 1
                        if term.get("tgt") and term["tgt"].casefold() in translated.casefold():
                            good += 1
                        else:
                            problems.append(issue(term["src"],"locked terminology missing",locator))
            rows.append({"id":ident,"page":page,"source":raw,"protected":protected,"protected_tokens":values,"translation":translated,"src_span":locator,"basis":"supplied paragraph translation with protected-token check" if translated else "untranslated"})
    unused = set(proposals) - {r["id"] for r in rows}
    for ident in sorted(unused):
        problems.append(issue(ident,"translation has no matching source segment"))
    if not proposals:
        dump(args.work/"fill_template.json", {r["id"]: "" for r in rows})
        (args.work/"next_steps.md").write_text(
            "# 待译段落（逐段填写 fill.json 后重跑）\n\n"
            "把每段译文写入 `/app/work/fill.json`，键为下面的段 ID，值为译文；"
            "译文必须原样保留 ⟦T1⟧ ⟦T2⟧ 等令牌（顺序与数量一致）。\n\n"
            + "\n".join("## " + r["id"] + "\n\n原文：" + r["source"] + "\n\n受保护文本：" + r["protected"]
                       + "\n\n术语：" + ", ".join(f"{t['src']}→{t['tgt']}" for t in glossary if t.get("tgt")) + "\n"
                       for r in rows),
            encoding="utf-8")
    def cell(text):
        return (text or "待译").replace("|",r"\|").replace("\n","<br>")
    bilingual = "| 段落 | 原文 | 译文 |\n| --- | --- | --- |\n" + "\n".join("| "+r["id"]+" | "+cell(r["source"])+" | "+cell(r["translation"])+" |" for r in rows)
    report = {"segments":len(rows),"translated":sum(r["translation"] is not None for r in rows),"hard_term_pass_rate":good/hits if hits else None,"issues":problems}
    dump(args.out/"translation.json",rows)
    write_csv(args.out/"glossary.csv",["src","tgt","lock","source","definition"],terms.values())
    (args.out/"bilingual.md").write_text(bilingual+"\n",encoding="utf-8")
    (args.out/"qc_report.md").write_text(f"Translated: {report['translated']} / {len(rows)}\nHard term pass rate: {report['hard_term_pass_rate']}\n"+"\n".join("- "+p["item"]+" "+p["reason"] for p in problems),encoding="utf-8")
    return {"status":("partial" if problems else "success") if rows else "unable","product":{"translation":rows,"segments":rows,"bilingual_markdown":bilingual,"glossary":list(terms.values()),"qc_report":report},"runtime":{"backend":backend,"ocr":"none","elapsed_s":None,"model_calls":0},"evidence":evidence,"uncertainty":problems,"artifacts":["translation.json","bilingual.md","glossary.csv","qc_report.md"]}

if __name__ == "__main__":
    main(process)
