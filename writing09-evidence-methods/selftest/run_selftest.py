#!/usr/bin/env python3
"""One command that proves the pipeline works and that its checks actually fire.

A validator nobody has seen fail is a validator nobody should trust, so this
script runs the happy path and then breaks things on purpose: an invented
parameter reference, a number with no table entry, a parameter whose address
points at nothing, and a gap with an illegal kind.

Usage:  python selftest/run_selftest.py
Exit:   0 all checks behaved as expected, 1 at least one expectation failed.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Everything the test writes lives outside the skill directory, so a run never
# leaves artefacts that would then be packaged as resources.
WORK = Path(tempfile.mkdtemp(prefix="methods-chapter-selftest-"))


def run(script: str, *args: str) -> tuple[int, str, str]:
    cmd = [sys.executable, str(ROOT / "scripts" / script), *args]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_fill(blocks_doc: dict, params_doc: dict) -> dict:
    pid = {p["name"]: p["param_id"] for p in params_doc["params"]}
    blocks_by_path: dict[str, str] = {}
    for b in blocks_doc["blocks"]:
        blocks_by_path.setdefault(b["path"], b["block_id"])

    def refs(*names: str) -> list[str]:
        return [pid[n] for n in names if n in pid]

    def ev(*paths: str) -> list[str]:
        return [blocks_by_path[p] for p in paths if p in blocks_by_path]

    return {
        "steps": [
            {"name": "Preprocess CIFAR-10 v2 into fixed index splits",
             "input": "raw CIFAR-10 archive and the stored split index files",
             "operation": "random crop to 224 with 16 px padding, horizontal flip, "
                          "per-channel normalisation, then read the split from the index file instead of re-splitting",
             "output": "model-ready shards for the training, validation and test partitions",
             "decision": "if the index file is missing, abort rather than re-splitting, because a fresh split "
                         "changes the partitions and invalidates the comparison",
             "param_refs": refs("image_size", "train_split", "val_split", "test_split"),
             "evidence": ev("data/README.md", "configs/train.yaml")},
            {"name": "Train the sparse router",
             "input": "configs/train.yaml, seed, batch size",
             "operation": "build the 12-block router with two of six experts active per token, optimise with the "
                          "configured optimiser and schedule",
             "output": "checkpoints/best.ckpt chosen by validation accuracy",
             "decision": "stop after the configured epoch budget or when the early-stopping patience elapses",
             "param_refs": refs("learning_rate", "batch_size", "epochs", "optimizer", "scheduler",
                                "warmup_steps", "dropout", "num_gpus", "precision", "seed", "weight_decay"),
             "evidence": ev("configs/train.yaml", "code/train.py", "code/model.py", "logs/train.log")},
            {"name": "Select the checkpoint and report the test number once",
             "input": "validation accuracy per epoch from the training log",
             "operation": "keep the best validation checkpoint, evaluate it a single time on the test partition",
             "output": "the reported test accuracy",
             "decision": "the test partition is never used for selection; if it is needed twice, treat the second "
                         "number as invalid",
             "param_refs": refs("batch_size"),
             "evidence": ev("configs/eval.yaml", "logs/train.log", "data/README.md")},
        ],
        "settings": [
            {"aspect": "hardware", "text": "4 GPUs in one node, fp16 mixed precision",
             "source": "configs/train.yaml", "param_refs": refs("num_gpus", "precision")},
            {"aspect": "software", "text": "torch 2.1.0, torchvision 0.16.0, numpy 1.26.2",
             "source": "env/requirements.txt"},
            {"aspect": "seeds", "text": "python/torch seed fixed at 42, split index files generated with the same seed",
             "source": "configs/train.yaml, run.sh", "param_refs": refs("seed")},
            {"aspect": "repetitions", "text": "not reported — the log contains a single run",
             "source": "logs/train.log"},
        ],
        "datasets": [
            {"name": "CIFAR-10", "version": "cifar10-v2 (second revision of this project's preprocessing)",
             "scale": "50,000 train / 10,000 test, 32x32 upsampled to 224",
             "preprocess": "random crop 224 with padding 16, horizontal flip, mean/std normalisation",
             "split": "training 0.8/0.9 (conflicting between config and log), validation 0.1, test 0.1, "
                      "drawn once with seed 42 and stored as index files",
             "uses": "train partition fits parameters; validation partition selects the checkpoint; "
                     "test partition is evaluated once",
             "param_refs": refs("dataset_version", "train_split", "val_split", "test_split", "seed"),
             "evidence": ev("data/README.md", "configs/train.yaml", "logs/train.log")},
        ],
        "controls": [
            {"baseline": "no external baseline is reported in the materials",
             "baseline_version": "not reported",
             "budget_parity": "not applicable — there is no second condition to compare against",
             "metric": "top-1 accuracy on the test partition, single evaluation",
             "statistics": "single run, so no variance or significance statement is possible",
             "evidence": ev("logs/train.log")},
        ],
        "repro": [
            {"item": "code version", "value": "not reported (no commit hash in the materials)", "evidence": "derived"},
            {"item": "environment", "value": "torch 2.1.0 / torchvision 0.16.0 / numpy 1.26.2", "evidence": "env/requirements.txt"},
            {"item": "command", "value": "python train.py --config configs/train.yaml --seed 42 --batch-size 64",
             "evidence": "run.sh"},
            {"item": "data access", "value": "CIFAR-10 with the stored cifar10-v2 split index files", "evidence": "data/README.md"},
            {"item": "seed", "value": "42 for torch seeding and for the split index generation", "evidence": "configs/train.yaml"},
        ],
        "limitations": [
            {"claim": "the accuracy number describes this single run",
             "failure_scenario": "a second run with a different seed can move the number by more than one point, "
                                 "so any comparison against published numbers is unsafe",
             "scope": "one seed, one run, no repetition count in the materials",
             "evidence": "logs/train.log"},
            {"claim": "the split is reproducible only if the index files survive",
             "failure_scenario": "re-splitting from the raw archive produces different partitions and silently "
                                 "changes the evaluation",
             "scope": "anything that regenerates the split instead of reading the index files",
             "evidence": ["data/README.md", "configs/train.yaml"]},
            {"claim": "the router's expert activation is fixed at two per token",
             "failure_scenario": "changing top_k changes the compute budget, so throughput or accuracy claims "
                                 "from a different top_k do not transfer",
             "scope": "top_k = 2 as set in the model code",
             "evidence": "code/model.py"},
        ],
        "gaps": [
            {"kind": "missing", "item": "repetition count of the reported runs",
             "question": "How many seeds or runs back the reported accuracy, and should the chapter report mean ± sd?",
             "evidence": "logs/train.log holds one run"},
            {"kind": "conflict", "item": "training split ratio",
             "question": "config/train.yaml says 0.8 while the training log records 0.9 — which one produced the "
                         "reported number?",
             "evidence": "configs/train.yaml#L14 vs logs/train.log"},
            {"kind": "missing", "item": "code commit or release tag",
             "question": "Which commit produced best.ckpt? Without it the chapter cannot be reproduced exactly.",
             "evidence": "no version file in materials"},
            {"kind": "needs_confirmation", "item": "GPU model of the 4-GPU node",
             "question": "The materials say 4 GPUs but not which model — confirm before stating hardware.",
             "evidence": "configs/train.yaml"},
        ],
        "result": {"chapter": "methods.md", "parameter_table": "parameters.csv",
                   "evidence_table": "evidence.csv", "gaps": "gaps.json", "status": "see result.json"},
    }


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)

    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))

    # 0. fixture
    fixture = WORK / "fixture"
    p = subprocess.run([sys.executable, str(ROOT / "selftest" / "make_fixture.py"),
                        "--root", str(fixture)],
                       capture_output=True, text=True, encoding="utf-8")
    check("fixture built", p.returncode == 0, p.stderr.strip()[:200])
    blocks = WORK / "blocks.json"
    params = WORK / "params.json"

    # 1. collect
    rc, so, se = run("collect_materials.py", "--materials", str(fixture / "materials"), "--out", str(blocks))
    doc = load(blocks) if blocks.exists() else {}
    stats = doc.get("stats", {})
    check("collect: ok", rc == 0 and stats.get("files_read", 0) >= 5,
          f"rc={rc} files={stats.get('files_read')} blocks={stats.get('blocks')}")
    skipped = [s["path"] for s in doc.get("skipped", [])]
    check("collect: binary PDF skipped not faked", any(s.endswith(".pdf") for s in skipped), str(skipped))

    # 2. extract
    rc, so, se = run("extract_params.py", "--blocks", str(blocks), "--out", str(params))
    pdoc = load(params) if params.exists() else {}
    pstats = pdoc.get("stats", {})
    check("extract: ok", rc == 0 and pstats.get("params", 0) >= 8,
          f"rc={rc} params={pstats.get('params')} confirmed={pstats.get('confirmed')}")
    check("extract: conflict detected", pstats.get("conflicts", 0) >= 1,
          json.dumps([c["name"] for c in pdoc.get("conflicts", [])], ensure_ascii=False))
    srcs = {p["source"] for p in pdoc.get("params", [])}
    check("extract: every param carries an address", all("#L" in s for s in srcs) and bool(srcs), f"{len(srcs)} sources")

    # 3. build with the good fill
    fill_good = WORK / "fill_good.json"
    fill_good.write_text(json.dumps(build_fill(doc, pdoc), ensure_ascii=False, indent=2), encoding="utf-8")
    out_good = WORK / "out_good"
    rc, so, se = run("build_methods.py", "--blocks", str(blocks), "--params", str(params),
                     "--out", str(out_good), "--case-json", str(fixture / "case.json"),
                     "--fill", str(fill_good))
    summary = json.loads(so) if so.strip().startswith("{") else {}
    check("build: ran", rc == 0, se.strip()[:200])
    check("build: six element groups covered",
          all(summary.get("coverage", {}).get(k, 0) > 0 for k in
              ("steps", "settings", "datasets", "controls", "repro", "limitations")),
          json.dumps(summary.get("coverage", {}), ensure_ascii=False))
    check("build: conflict forces partial, not silent success",
          summary.get("status") == "partial" and any("material_conflicts" in r for r in summary.get("reasons", [])),
          f"status={summary.get('status')} reasons={summary.get('reasons')}")
    check("build: chapter table carries addresses",
          "#L" in (out_good / "methods.md").read_text(encoding="utf-8"),
          "source column present")

    # 4. validate the good run
    rc, so, se = run("validate_submission.py", "--dir", str(out_good), "--strict", "--skill-root", str(ROOT))
    v = json.loads(so) if so.strip().startswith("{") else {}
    check("validate: clean run has no violations", rc == 0 and v.get("status") == "ok",
          json.dumps(v.get("violations", [])[:3], ensure_ascii=False))

    # 5. injected fault A: invented parameter reference
    bad = json.loads(fill_good.read_text(encoding="utf-8"))
    bad["steps"][1]["param_refs"].append("P999")
    fill_bad = WORK / "fill_bad_ref.json"
    fill_bad.write_text(json.dumps(bad, ensure_ascii=False, indent=2), encoding="utf-8")
    rc, so, se = run("build_methods.py", "--blocks", str(blocks), "--params", str(params),
                     "--out", str(WORK / "out_bad_ref"), "--case-json", str(fixture / "case.json"),
                     "--fill", str(fill_bad))
    check("fault A: invented param ref rejected with exit 4", rc == 4, f"rc={rc} {se.strip()[:120]}")

    # 6. injected fault B: a number the table cannot support
    num = json.loads(fill_good.read_text(encoding="utf-8"))
    num["limitations"].append({
        "claim": "converges quickly",
        "failure_scenario": "with learning rate 0.0009 the run diverges within 3 epochs",
        "scope": "untested variants",
        "evidence": "logs/train.log",
    })
    fill_num = WORK / "fill_bad_number.json"
    fill_num.write_text(json.dumps(num, ensure_ascii=False, indent=2), encoding="utf-8")
    rc, so, se = run("build_methods.py", "--blocks", str(blocks), "--params", str(params),
                     "--out", str(WORK / "out_bad_number"), "--case-json", str(fixture / "case.json"),
                     "--fill", str(fill_num))
    s2 = json.loads(so) if so.strip().startswith("{") else {}
    check("fault B: unsourced number caught", rc == 0 and s2.get("unsupported_numbers", 0) >= 1,
          f"unsupported={s2.get('unsupported_numbers')} status={s2.get('status')}")
    r2 = load(WORK / "out_bad_number" / "result.json")
    check("fault B: surfaced in uncertainty",
          any(u.get("kind") == "unsupported_number" for u in r2.get("uncertainty", [])),
          json.dumps(r2.get("uncertainty", [])[:2], ensure_ascii=False)[:160])

    # 7. injected fault C: parameter address that points nowhere
    tamper = WORK / "out_tamper_src"
    shutil.copytree(out_good, tamper)
    rows = (tamper / "parameters.csv").read_text(encoding="utf-8").splitlines()
    for i in range(1, len(rows)):
        if "configs/train.yaml" in rows[i]:
            rows[i] = rows[i].replace("configs/train.yaml", "nonexistent/file.yaml")
            break
    (tamper / "parameters.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    rc, so, se = run("validate_submission.py", "--dir", str(tamper), "--strict", "--skill-root", str(ROOT))
    v3 = json.loads(so) if so.strip().startswith("{") else {}
    types3 = {x["type"] for x in v3.get("violations", [])}
    check("fault C: dangling parameter address rejected",
          rc == 1 and "param_source_not_in_evidence" in types3,
          str(sorted(types3)))

    # 8. injected fault D: illegal gap kind
    tamper2 = WORK / "out_tamper_gap"
    shutil.copytree(out_good, tamper2)
    g = load(tamper2 / "gaps.json")
    g["gaps"][0]["kind"] = "probably_fine"
    (tamper2 / "gaps.json").write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
    rc, so, se = run("validate_submission.py", "--dir", str(tamper2), "--strict", "--skill-root", str(ROOT))
    v4 = json.loads(so) if so.strip().startswith("{") else {}
    types4 = {x["type"] for x in v4.get("violations", [])}
    check("fault D: illegal gap kind rejected", rc == 1 and "bad_gap_kind" in types4, str(sorted(types4)))

    # 9. runtime path: no semantic layer at all, one command
    out_auto = WORK / "out_auto"
    rc, so, se = run("run_case.py", "--input", str(fixture), "--work", str(WORK / "work_auto"),
                     "--out", str(out_auto))
    auto = json.loads(so) if so.strip().startswith("{") else {}
    md_auto = (out_auto / "methods.md").read_text(encoding="utf-8") if (out_auto / "methods.md").exists() else ""
    headed = [ln for ln in md_auto.splitlines() if ln.startswith("## ")]
    # a section counts as filled when it carries a line that is not the placeholder
    # marker; splitting on the heading is the only reliable way to bound a section
    parts = re.split(r"^## ", md_auto, flags=re.M)[1:]
    filled_sections = sum(1 for p in parts
                          if any(ln.strip() and not ln.strip().startswith("_")
                                 for ln in p.splitlines()[1:]))
    check("auto: one command, no fill, exit 0", rc == 0 and auto.get("status") in {"partial", "success"},
          f"rc={rc} summary={auto}")
    check("auto: eight sections and none left blank", len(headed) == 8 and filled_sections == 8,
          f"headings={len(headed)} filled={filled_sections}")
    r_auto = load(out_auto / "result.json") if (out_auto / "result.json").exists() else {}
    check("auto: degraded render declared, not hidden",
          any(u.get("kind") == "degraded_render" for u in r_auto.get("uncertainty", []))
          and r_auto.get("status") == "partial",
          f"status={r_auto.get('status')}")

    # 10. contract fields with unfamiliar names still get real content
    extra = WORK / "fixture_extra"
    shutil.copytree(fixture, extra)
    case = load(extra / "case.json")
    case["output_contract"] = {"draft_text": "the chapter", "param_table": "the register",
                               "x_unmapped_field": "something else"}
    (extra / "case.json").write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")

    # a DOCX and a Chinese config live in the same material tree: both must be read
    import zipfile
    docx_path = extra / "materials" / "notes.docx"
    body = ("<?xml version=\"1.0\"?><w:document xmlns:w=\"http://schemas.openxmlformats.org/"
            "wordprocessingml/2006/main\"><w:body>" +
            "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in
                    ["Training notes", "batch_size: 48", "epochs: 30"]) +
            "</w:body></w:document>")
    with zipfile.ZipFile(docx_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   "<?xml version=\"1.0\"?><Types xmlns=\"http://schemas.openxmlformats.org/"
                   "package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/"
                   "vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" "
                   "ContentType=\"application/xml\"/><Override PartName=\"/word/document.xml\" "
                   "ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml."
                   "document.main+xml\"/></Types>")
        z.writestr("_rels/.rels",
                   "<?xml version=\"1.0\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/"
                   "package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas."
                   "openxmlformats.org/officeDocument/2006/relationships/officeDocument\" "
                   "Target=\"word/document.xml\"/></Relationships>")
        z.writestr("word/document.xml", body)
    (extra / "materials" / "configs" / "zh.yaml").write_text(
        "训练设置\n学习率：0.002\n批大小=16\n随机种子：7\n显卡数：2 张\n", encoding="utf-8")

    out_extra = WORK / "out_extra"
    rc, so, se = run("run_case.py", "--input", str(extra), "--work", str(WORK / "work_extra"),
                     "--out", str(out_extra))
    r_extra = load(out_extra / "result.json") if (out_extra / "result.json").exists() else {}
    contract = r_extra.get("output_contract", {}) or {}
    check("contract: unknown names map to real content",
          bool(contract.get("draft_text")) and bool(contract.get("param_table")),
          f"draft={str(contract.get('draft_text'))[:40]} params={bool(contract.get('param_table'))}")
    check("contract: unmapped field reported, not silently blank",
          any(u.get("kind") == "contract_field_unmapped" for u in r_extra.get("uncertainty", [])
              if isinstance(u, dict)),
          json.dumps([u.get("field") for u in r_extra.get("uncertainty", []) if isinstance(u, dict)])[:120])

    rows_extra: list[dict] = []
    if (out_extra / "parameters.csv").exists():
        with open(out_extra / "parameters.csv", encoding="utf-8") as f:
            rows_extra = list(csv.DictReader(f))
    names_extra = {r["name"] for r in rows_extra}
    check("docx: paragraphs read, not skipped",
          any("notes.docx" in r["source"] for r in rows_extra), str(sorted(names_extra))[:120])
    check("chinese config: 学习率 / 批大小 / 随机种子 recognised",
          {"learning_rate", "batch_size", "seed"} <= names_extra,
          str(sorted(n for n in names_extra if "learning" in n or "batch" in n or "seed" in n)))
    check("values: no operator or bracket residue in the register",
          not any(any(ch in r["value_raw"] for ch in "()[]{}") for r in rows_extra),
          str([r["value_raw"] for r in rows_extra if any(ch in r["value_raw"] for ch in "()[]{}")])[:120])


    width = max(len(c[0]) for c in checks)
    passed = 0
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name.ljust(width)}  {detail if not ok else ''}")
        passed += 1 if ok else 0
    print(f"\n{passed}/{len(checks)} checks behaved as expected")
    print(f"artefacts kept for inspection: {WORK}")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
