import difflib
import hashlib
import re
import shlex
import shutil
import subprocess
from platform_tools import find_tool, latex_compile
from runtime import dump, issue, main, source

ASSETS = {".tex",".bib",".cls",".sty",".bst",".png",".jpg",".jpeg",".pdf",".eps"}
REF = re.compile(r"\\(?:ref|eqref|autoref|cref)\{([^}]+)\}")

def normalise(label):
    return re.sub(r"[-_ ]+", "-", label.strip().casefold())

def repair(editable, problems):
    """只做可逆、可解释的修复：标签写法归一、补 \\end{document}。不做缩放掩盖，不改数值。"""
    fixes, diffs = [], []
    for path in sorted(editable.rglob("*.tex")):
        original = path.read_text(encoding="utf-8-sig")
        name = path.relative_to(editable).as_posix()
        text = original
        labels = set(re.findall(r"\\label\{([^}]+)\}", text))
        variants = {}
        for label in labels:
            variants.setdefault(normalise(label), label)
        def fix_ref(match):
            target = match.group(1)
            if target in labels:
                return match.group(0)
            resolved = variants.get(normalise(target))
            if not resolved:
                return match.group(0)
            fixes.append({"file": name, "rule": "label-name-normalised",
                          "before": match.group(0), "after": "\\ref{" + resolved + "}"})
            return "\\ref{" + resolved + "}"
        text = re.sub(r"\\ref\{([^}]+)\}", fix_ref, text)
        if re.search(r"\\begin\{document\}", text) and not re.search(r"\\end\{document\}", text):
            text = text.rstrip() + "\n\\end{document}\n"
            fixes.append({"file": name, "rule": "append-end-document",
                          "before": "", "after": "\\end{document}"})
        if text != original:
            path.write_text(text, encoding="utf-8")
            diffs.append("".join(difflib.unified_diff(
                original.splitlines(True), text.splitlines(True),
                fromfile="a/" + name, tofile="b/" + name)))
    return fixes, diffs

def process(args, case):
    files = [p for p in sorted(args.input.rglob("*")) if p.is_file() and not p.is_symlink() and p.suffix.lower() in ASSETS]
    docs = {p:p.read_text(encoding="utf-8-sig") for p in files if p.suffix.lower()==".tex"}
    mains = [p for p, text in docs.items() if re.search(r"(?m)^\s*\\documentclass\b",text)]
    requested = case.get("main_file")
    if requested:
        mains = [p for p in mains if p.relative_to(args.input).as_posix() == requested]
    tex = mains[0] if len(mains)==1 else None
    problems, refs = [], []
    engine = next((p for name in ("xelatex","pdflatex","lualatex") if (p:=shutil.which(name))), None)
    compiler = None if engine else find_tool("latex-compiler")
    labels = {label for text in docs.values() for label in re.findall(r"\\label\{([^}]+)\}",text)}
    nums = {}
    for p,text in docs.items():
        name = p.relative_to(args.input).as_posix()
        nums[name] = re.findall(r"(?<!\w)\d+(?:\.\d+)?%?",text)
        for line_no,line in enumerate(text.splitlines(),1):
            for ref in REF.findall(line):
                if ref not in labels:
                    problems.append(issue(ref,"undefined reference",f"{name}:{line_no}"))
                    refs.append(source(f"{name}:{line_no}",line,"line"))
            for dep in re.findall(r"\\(?:input|include)\{([^}]+)\}", line):
                if not any(candidate in docs for candidate in (p.parent / dep, p.parent / (dep+".tex"), args.input / dep, args.input / (dep+".tex"))):
                    problems.append(issue(dep,"missing include",f"{name}:{line_no}"))
    editable = args.out / "source"
    for p in files:
        dst = editable / p.relative_to(args.input)
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,dst)
    fixes, diffs = repair(editable, problems)
    (args.out/"diff.patch").write_text("\n".join(diffs),encoding="utf-8")
    (args.out/"changes.json").write_text(__import__("json").dumps(fixes, ensure_ascii=False, indent=2), encoding="utf-8")
    passes, command, distribution = [], [], None
    preview = args.out / "preview.pdf"
    preview.unlink(missing_ok=True)
    if not tex or not (engine or compiler):
        problems.append(issue("compile","main file missing or ambiguous" if not tex else "TeX engine unavailable"))
    elif not engine:
        rel = tex.relative_to(args.input)
        build = args.work.resolve() / "tex-build"
        build.mkdir(exist_ok=True)
        jobs = build / hashlib.sha256(rel.as_posix().encode()).hexdigest()[:12]
        jobs.mkdir(exist_ok=True)
        pdf, used, log = latex_compile(editable / rel, jobs, engine="latex-compiler")
        command, distribution = [used, rel.as_posix()], used
        if pdf:
            shutil.copyfile(pdf, preview)
            passes.append({"pass":1,"returncode":0,"errors":[],"warnings":[log.strip()[-200:]]})
        else:
            problems.append(issue("compile","latex-compiler produced no PDF: "+log.strip()[-300:]))
    else:
        rel = tex.relative_to(args.input)
        build = args.work.resolve() / "tex-build"
        build.mkdir(exist_ok=True)
        engine_name = engine.replace("\\","/").rsplit("/",1)[-1]
        jobs = build / hashlib.sha256(rel.as_posix().encode()).hexdigest()[:12]
        jobs.mkdir(exist_ok=True)
        for ext in (".aux",".log",".bbl",".pdf",".toc",".out"):
            (jobs / (rel.stem+ext)).unlink(missing_ok=True)
        command = [engine_name,"-no-shell-escape","-interaction=nonstopmode","-halt-on-error","-file-line-error"]
        root = (editable / rel.parent).resolve()
        try:
            version = subprocess.run([engine,"--version"],capture_output=True,text=True,errors="replace",timeout=8)
            distribution = next(iter(version.stdout.splitlines()),None)
            previous = None
            for step in range(1,5):
                run = subprocess.run([engine,*command[1:],"-output-directory="+str(jobs),rel.name],cwd=root,capture_output=True,text=True,errors="replace",timeout=55)
                log = jobs / (rel.stem+".log")
                message = log.read_text(encoding="utf-8",errors="replace") if log.is_file() else run.stdout + run.stderr
                errors = re.findall(r"(?m)^.*(?:^!|:\d+: ).*$",message)
                warnings = [line for line in message.splitlines() if re.search(r"Warning:|Overfull|Underfull",line,re.I)]
                passes.append({"pass":step,"returncode":run.returncode,"errors":errors,"warnings":warnings})
                signature = tuple((jobs/(rel.stem+ext)).read_bytes() if (jobs/(rel.stem+ext)).is_file() else b"" for ext in (".aux",".bbl",".toc"))
                if run.returncode:
                    problems.append(issue("compile","TeX reported a root error",errors[0] if errors else rel.as_posix()))
                    break
                if signature == previous:
                    pdf = jobs / (rel.stem+".pdf")
                    if pdf.is_file() and not any(re.search(r"undefined|rerun",line,re.I) for line in warnings):
                        shutil.copyfile(pdf,preview)
                    else:
                        problems.append(issue("compile","PDF missing or unresolved references remain"))
                    break
                previous = signature
            else:
                problems.append(issue("compile","auxiliary files did not converge in four passes"))
        except (OSError,subprocess.TimeoutExpired) as exc:
            problems.append(issue("compile",str(exc)))
    packages = sorted({package.strip() for text in docs.values() for group in re.findall(r"\\usepackage(?:\[[^]]*\])?\{([^}]+)\}",text) for package in group.split(",")})
    fonts = sorted({font for text in docs.values() for font in re.findall(r"\\set(?:main|sans|mono|CJKmain)font(?:\[[^]]*\])?\{([^}]+)\}",text)})
    manifest = {"main_file":tex.relative_to(args.input).as_posix() if tex else None,"command":command,"distribution":distribution,"packages":packages,"fonts":fonts,"rounds":passes,"numeric_fingerprint":nums,"pdf_verified":preview.is_file()}
    dump(args.out/"build_manifest.json",manifest)
    (args.out/"errors_triage.md").write_text("\n".join(p["where"]+" "+p["reason"] for p in problems)+"\n"+"\n".join(line for row in passes for line in row["errors"]+row["warnings"]),encoding="utf-8")
    build_script = "#!/bin/sh\nset -eu\ncd \"$(dirname \"$0\")\"\n"
    if tex:
        entry = tex.relative_to(args.input)
        build_script += "cd "+shlex.quote((args.out/"source"/entry.parent).relative_to(args.out).as_posix())+"\n"
        command_line = shlex.join(command or ["xelatex","-no-shell-escape","-interaction=nonstopmode","-halt-on-error"])+" "+shlex.quote(entry.name)
        build_script += "for pass in 1 2 3 4; do\n  "+command_line+"\ndone\n"
    else:
        build_script += "exit 1\n"
    (args.out/"build.sh").write_text(build_script,encoding="utf-8")
    artifacts = ["build_manifest.json","errors_triage.md","changes.json","diff.patch","build.sh"]
    artifacts += ["source/"+p.relative_to(args.input).as_posix() for p in files]
    if preview.is_file():
        artifacts.append("preview.pdf")
    return {"status":"success" if preview.is_file() and not problems else "partial" if docs else "unable","product":{"build_manifest":manifest,"source_files":[p.relative_to(args.input).as_posix() for p in files],"pdf":"preview.pdf" if preview.is_file() else None},"evidence":refs,"changes":fixes,"uncertainty":problems,"artifacts":artifacts}

if __name__ == "__main__":
    main(process)
