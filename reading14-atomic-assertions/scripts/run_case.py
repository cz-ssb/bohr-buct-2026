#!/usr/bin/env python3
"""One-command runtime: a paper in, an assertion export out.

The evaluator installs the skill under a fixed path and runs one case against a
bounded budget. This entry point makes one command enough, and makes every
failure produce an honest partial deliverable instead of a traceback:

  python scripts/run_case.py --input /input --work /app/work --out /app/output

Exit status is 0 whenever result.json was written, including `partial` and
`unable`; the status field carries the meaning. Without a semantic layer the
export is annotated heuristically and every record is flagged needs_review —
an empty assertions.json is not an acceptable outcome.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
PAPER_EXT = {".pdf", ".txt", ".md", ".text", ".docx", ".html", ".htm", ".ipynb"}


def pick_paper(input_dir: Path) -> Path | None:
    found = [p for p in sorted(input_dir.rglob("*"))
             if p.is_file() and p.suffix.lower() in PAPER_EXT
             and p.name not in {"task.md"}]
    return found[0] if found else None


def call(script: str, argv: list[str], timeout: float = 420) -> dict:
    cmd = [sys.executable, str(SCRIPT_DIR / f"{script}.py")] + argv
    try:
        got = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                             encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "timeout", "stderr": "step exceeded its time budget"}
    except Exception as exc:
        return {"ok": False, "reason": f"spawn_failed: {type(exc).__name__}", "stderr": str(exc)}
    return {"ok": got.returncode == 0, "code": got.returncode,
            "stdout": (got.stdout or "").strip()[-2000:],
            "stderr": (got.stderr or "").strip()[-2000:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--paper", help="defaults to the first readable paper in --input")
    ap.add_argument("--fill", help="optional semantic layer")
    ap.add_argument("--case-json", help="defaults to <input>/case.json")
    ap.add_argument("--no-validate", action="store_true")
    args = ap.parse_args()

    inp, work, out = Path(args.input), Path(args.work), Path(args.out)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    case_json = Path(args.case_json) if args.case_json else inp / "case.json"
    case: dict = {}
    if case_json.exists():
        try:
            case = json.loads(case_json.read_text(encoding="utf-8"))
        except Exception as exc:
            print(json.dumps({"warn": "case_json_unreadable", "detail": str(exc)}), file=sys.stderr)
    case_id = case.get("case_id") or case.get("id") or "case"

    paper = Path(args.paper) if args.paper else pick_paper(inp)
    fill = Path(args.fill) if args.fill else out / "semantic_fill.json"
    fill_arg = str(fill) if fill.exists() else ""

    timeline: list[dict] = []
    started = time.time()
    failure: dict | None = None

    if paper is None:
        failure = {"step": "select_paper", "reason": "no_paper_file_in_input",
                   "stderr": f"looked for {sorted(PAPER_EXT)} under {inp}"}
    else:
        steps = [
            ("paper_to_sentences", ["--input", str(paper), "--out", f"{work}/sentences.json"]),
            ("split_claims", ["--sentences", f"{work}/sentences.json", "--out", f"{work}/candidates.json"]),
            ("bind_evidence", ["--sentences", f"{work}/sentences.json",
                               "--candidates", f"{work}/candidates.json",
                               "--out", f"{work}/bound.json", "--evidence-csv", f"{work}/evidence.csv"]),
        ]
        for name, argv in steps:
            r = call(name, argv)
            timeline.append({"step": name, "ok": r["ok"], "code": r.get("code")})
            if not r["ok"]:
                failure = {"step": name, "reason": r.get("reason") or f"exit {r.get('code')}",
                           "stderr": r.get("stderr")}
                break
        if not failure:
            argv = ["--sentences", f"{work}/sentences.json", "--bound", f"{work}/bound.json",
                    "--out", str(out), "--case-json", str(case_json),
                    "--relations", str(SKILL_DIR / "references" / "relations.json")]
            if fill_arg:
                argv += ["--fill", fill_arg]
            r = call("build_nanopub", argv)
            timeline.append({"step": "build_nanopub", "ok": r["ok"], "code": r.get("code")})
            if not r["ok"]:
                failure = {"step": "build_nanopub", "reason": r.get("reason") or f"exit {r.get('code')}",
                           "stderr": r.get("stderr")}

    validation: dict = {"skipped": True}
    if not failure and not args.no_validate:
        r = call("validate_nanopub", ["--dir", str(out), "--sentences", f"{work}/sentences.json",
                                      "--strict", "--skill-root", str(SKILL_DIR),
                                      "--relations", str(SKILL_DIR / "references" / "relations.json")])
        validation = {"skipped": False, "ok": r["ok"], "code": r.get("code"),
                      "stdout": r.get("stdout"), "stderr": r.get("stderr")}

    result_path = out / "result.json"
    if result_path.exists():
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except Exception:
            result = {"case_id": case_id, "status": "unable", "reason": "result_json_unreadable"}
    else:
        result = {"case_id": case_id, "status": "unable",
                  "reason": (failure or {}).get("reason", "no_step_produced_result"),
                  "status_reasons": ["pipeline produced no result.json"],
                  "assertions": [], "sources": [],
                  "uncertainty": [{"kind": "pipeline_failure", "detail": failure or {"reason": "unknown"}}],
                  "change_log": timeline}

    result["runtime"] = {"entry": "scripts/run_case.py", "paper": str(paper) if paper else None,
                         "steps": timeline, "seconds": round(time.time() - started, 1),
                         "validation": validation}
    if failure:
        result["status"] = "partial" if result.get("status") == "success" else result.get("status", "partial")
        reasons = result.get("status_reasons") or []
        if not isinstance(reasons, list):
            reasons = [str(reasons)]
        reasons.append(f"step_failed: {failure['step']} ({failure['reason']})")
        result["status_reasons"] = reasons
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    doc = json.loads((out / "assertions.json").read_text(encoding="utf-8")) if (out / "assertions.json").exists() else {}
    summary = {
        "case_id": case_id,
        "status": result.get("status"),
        "paper": paper.name if paper else None,
        "assertions": len(doc.get("assertions", [])),
        "contract_fields": len(result.get("output_contract", {}) or {}),
        "failed_step": (failure or {}).get("step"),
        "validation": "ok" if validation.get("ok") else ("skipped" if validation.get("skipped") else "violations"),
        "seconds": round(time.time() - started, 1),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
