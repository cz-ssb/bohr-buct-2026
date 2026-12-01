import argparse
import csv
import hashlib
import json
from pathlib import Path

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value for key, value in row.items()})

def issue(item, reason, where=""):
    return {"item": item, "reason": reason, "where": where, "action": "需人工确认"}

def source(ref, quote, kind="para"):
    digest = hashlib.sha256((ref + "\n" + quote).encode()).hexdigest()
    return {"kind": kind, "ref": ref, "quote": quote, "locator_hash": digest}

def material(root, suffixes, preferred=()):
    for name in preferred:
        path = root / name
        if path.is_file():
            return path
    return next((p for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink() and p.name not in {"task.md", "case.json"} and p.suffix.lower() in suffixes), None)

def main(process):
    parser = argparse.ArgumentParser()
    for option in ("input", "work", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--fill", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = {"case_id": None, "status": "unable", "product": {}, "evidence": [], "uncertainty": [],
              "changes": [], "artifacts": [], "runtime": {"backend": "local", "ocr": "none", "elapsed_s": None, "model_calls": 0}}
    contract = {}
    try:
        args.work.mkdir(parents=True, exist_ok=True)
        case = load(args.input / "case.json")
        result["case_id"] = case["case_id"]
        contract = case.get("output_contract", {})
        if not isinstance(contract, (dict, list)):
            raise ValueError("output_contract must be an object or a list")
        result.update(process(args, case))
    except Exception as exc:
        result["uncertainty"].append(issue("runtime", f"{type(exc).__name__}: {exc}"))
    outputs = result["product"]
    for field in contract:
        if isinstance(field, str) and field not in result:
            result[field] = outputs.get(field)
            if field not in outputs:
                result["uncertainty"].append(issue(field, "output_contract field unresolved"))
    if result["status"] == "success" and result["uncertainty"]:
        result["status"] = "partial"
    dump(args.out / "result.json", result)
    print(json.dumps({"case_id": result["case_id"], "status": result["status"], "artifacts": len(result["artifacts"])}, ensure_ascii=True))
