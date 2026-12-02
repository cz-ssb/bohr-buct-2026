import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = json.loads((ROOT/"examples/fixture.json").read_text(encoding="utf-8"))
with tempfile.TemporaryDirectory() as temp:
    tar = Path(temp)
    inputs, work, out = (tar / name for name in ("input","work","out"))
    inputs.mkdir()
    (inputs/"case.json").write_text(json.dumps(spec["case"],ensure_ascii=False),encoding="utf-8")
    for name,value in spec["files"].items():
        text = value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)
        if name == "scan.pdf":
            try:
                from pypdf import PdfWriter
            except ImportError:
                (inputs/name).write_text(text,encoding="utf-8")
            else:
                writer = PdfWriter()
                writer.add_blank_page(width=300, height=400)
                writer.write(inputs/name)
        else:
            (inputs/name).write_text(text,encoding="utf-8")
    args = [sys.executable,"-B",str(ROOT/"scripts/run_case.py"),"--input",str(inputs),"--work",str(work),"--out",str(out)]
    if "fill" in spec:
        fill = tar / "fill.json"
        fill.write_text(json.dumps(spec["fill"],ensure_ascii=False),encoding="utf-8")
        args.extend(("--fill",str(fill)))
    run = subprocess.run(args,cwd=tar,capture_output=True,encoding="utf-8",check=True,timeout=90)
    raw = (out/"result.json").read_bytes()
    result = json.loads(raw)
    assert json.loads(run.stdout)["case_id"] == spec["case"]["case_id"]
    assert set(spec["case"]["output_contract"]) <= result.keys()
    assert all((out/path).is_file() for path in result["artifacts"])
    product = result["product"]
    assert result["status"] == "partial"
    assert len(product["blocks"]) == 4
    assert [x["reading_order"] for x in product["blocks"]] == [1, 2, 3, 4]
    assert product["sections"][1]["parent"] == product["sections"][0]["ref"]
    assert product["formulas"][0]["number"] == "1"
    assert all(x["page"] is None and x["bbox"] is None for x in product["blocks"])
    subprocess.run(args,cwd=tar,capture_output=True,check=True,timeout=90)
    assert (out/"result.json").read_bytes() == raw
files = [p for p in ROOT.rglob("*") if p.is_file()]

# preflight guard: the platform rejects unsupported Skill resources (e.g. *.log)
ALLOWED = {".md", ".py", ".json", ".txt", ".csv", ".sh", ".html", ".css", ".js",
           ".tex", ".bib", ".cls", ".sty", ".bst", ".png", ".jpg", ".jpeg", ".pdf", ".eps"}
bad = [p for p in files if p.suffix.lower() not in ALLOWED]
assert not bad, "unsupported resource types: " + ", ".join(str(p) for p in bad)
assert len(files) <= 50 and sum(p.stat().st_size for p in files) <= 2_000_000
assert not any(p.is_symlink() for p in ROOT.rglob("*"))
for path in files:
    assert path.stat().st_size <= 500_000
    path.read_text(encoding="utf-8")
print(ROOT.name + ": fixture, contract, artifacts, determinism, package limits passed")
