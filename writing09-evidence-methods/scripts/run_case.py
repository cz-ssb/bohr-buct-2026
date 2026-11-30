#!/usr/bin/env python3
"""One-command runtime for this skill: case directory in, contract-shaped output out.

The evaluator loads the skill under a fixed directory and runs one case at a time
with a bounded budget. This entry point exists so that a single command produces
the full deliverable, and so that a failure produces an honest partial instead of
a traceback and an empty output directory.

  python scripts/run_case.py --input /input --work /app/work --out /app/output

Exit status is 0 whenever a result.json was written, including partial and unable
results: the deliverable exists, and its status field says what it is. Only a
crash before any result could be written returns non-zero.

Steps are run as subprocesses of the same interpreter, so the pipeline stays the
single source of truth and no step can silently change another step's contract.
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
STEPS = (
    ("collect_materials", ["--materials", "{input}", "--out", "{work}/blocks.json"]),
    ("extract_params", ["--blocks", "{work}/blocks.json", "--out", "{work}/params.json"]),
    ("build_methods", ["--blocks", "{work}/blocks.json", "--params", "{work}/params.json",
                       "--out", "{out}", "--case-json", "{case_json}", "--fill", "{fill}"]),
)


def call(script: str, argv: list[str], timeout: float = 420) -> dict:
    """Run one pipeline step and never let it kill the whole case."""
    cmd = [sys.executable, str(SCRIPT_DIR / f"{script}.py")] + argv
    try:
        got = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                             encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "timeout", "stderr": "step exceeded its time budget"}
    except Exception as exc:  # missing interpreter, permission, anything
        return {"ok": False, "reason": f"spawn_failed: {type(exc).__name__}", "stderr": str(exc)}
    ok = got.returncode == 0
    return {"ok": ok, "code": got.returncode,
            "stdout": (got.stdout or "").strip()[-2000:],
            "stderr": (got.stderr or "").strip()[-2000:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--fill", help="optional semantic layer; without it the chapter is auto-rendered")
    ap.add_argument("--case-json", help="defaults to <input>/case.json")
    ap.add_argument("--no-validate", action="store_true")
    args = ap.parse_args()

    inp = Path(args.input)
    work = Path(args.work)
    out = Path(args.out)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    case_json = Path(args.case_json) if args.case_json else inp / "case.json"
    case: dict = {}
    if case_json.exists():
        try:
            case = json.loads(case_json.read_text(encoding="utf-8"))
        except Exception as exc:
            case = {}
            print(json.dumps({"warn": "case_json_unreadable", "detail": str(exc)}), file=sys.stderr)
    case_id = case.get("case_id") or case.get("id") or "case"

    fill = Path(args.fill) if args.fill else out / "semantic_fill.json"
    fill_arg = str(fill) if fill.exists() else ""

    timeline = []
    started = time.time()
    failure: dict | None = None

    for name, tmpl in STEPS:
        argv = [t.format(input=str(inp), work=str(work), out=str(out),
                         case_json=str(case_json), fill=fill_arg) for t in tmpl]
        if argv and argv[-1] == "":
            argv = argv[:-2]  # drop an empty --fill so the step falls back to auto-render
        r = call(name, argv)
        timeline.append({"step": name, "ok": r["ok"], "code": r.get("code")})
        if not r["ok"]:
            failure = {"step": name, "reason": r.get("reason") or f"exit {r.get('code')}",
                       "stderr": r.get("stderr")}
            break

    validation: dict = {"skipped": True}
    if not failure and not args.no_validate:
        r = call("validate_submission", ["--dir", str(out), "--strict", "--skill-root", str(SKILL_DIR)])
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
                  "sources": [], "uncertainty": [{"kind": "pipeline_failure",
                                                  "detail": failure or {"reason": "unknown"}}],
                  "change_log": timeline}

    result["runtime"] = {"entry": "scripts/run_case.py", "steps": timeline,
                         "seconds": round(time.time() - started, 1),
                         "validation": validation}
    if failure:
        result["status"] = "partial" if result.get("status") == "success" else result.get("status", "partial")
        reasons = result.get("status_reasons") or []
        if not isinstance(reasons, list):
            reasons = [str(reasons)]
        reasons.append(f"step_failed: {failure['step']} ({failure['reason']})")
        result["status_reasons"] = reasons
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "case_id": case_id,
        "status": result.get("status"),
        "files": len([p for p in out.iterdir() if p.is_file()]),
        "contract_fields": len(result.get("output_contract", {}) or {}),
        "steps": [t["step"] for t in timeline if t["ok"]],
        "failed_step": (failure or {}).get("step"),
        "validation": "ok" if validation.get("ok") else ("skipped" if validation.get("skipped") else "violations"),
        "seconds": round(time.time() - started, 1),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
