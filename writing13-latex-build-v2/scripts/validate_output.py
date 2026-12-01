import json
import re
import sys
from pathlib import Path

RESULT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/app/output/result.json")
REQUIRED = ["case_id", "status", "product", "evidence", "uncertainty", "artifacts"]
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))


def collect_refs(value, out):
    if isinstance(value, dict):
        for key in ("ref", "block", "table", "row_ref"):
            if isinstance(value.get(key), str):
                out.add(value[key])
        for item in value.values():
            collect_refs(item, out)
    elif isinstance(value, list):
        for item in value:
            collect_refs(item, out)


result = json.loads(RESULT.read_text(encoding="utf-8-sig"))
product = result.get("product") or {}

check("顶层字段齐全", all(key in result for key in REQUIRED),
      "缺少: " + ", ".join(k for k in REQUIRED if k not in result))
check("status 合法", result.get("status") in {"success", "partial", "unable", "refused"}, result.get("status"))
check("case_id 非空", bool(result.get("case_id")))
check("product 非空", bool(product))
check("partial/unable 必有不确定项",
      result.get("status") in {"success"} or result.get("uncertainty"),
      f"status={result.get('status')} uncertainty={len(result.get('uncertainty') or [])}")

refs = set()
collect_refs(product, refs)
source_files = set(product.get("source_files") or [])


def evidence_resolves(evidence):
    ref = evidence.get("ref")
    if ref in refs:
        return True
    match = re.fullmatch(r"(.+):(\d+)", ref or "")
    if not match or match.group(1) not in source_files:
        return False
    relative = Path(match.group(1))
    if relative.is_absolute() or ".." in relative.parts:
        return False
    source_path = RESULT.parent / "source" / relative
    if not source_path.is_file():
        return False
    lines = source_path.read_text(encoding="utf-8-sig").splitlines()
    line_number = int(match.group(2))
    return 1 <= line_number <= len(lines) and lines[line_number - 1] == evidence.get("quote")


dangling = [e.get("ref") for e in result.get("evidence") or [] if not evidence_resolves(e)]
check("证据均可回链", not dangling, "悬空: " + ", ".join(dangling[:5]))

missing_artifacts = [p for p in result.get("artifacts") or []
                     if not (RESULT.parent / p).is_file() and not (RESULT.parent.parent / p).is_file()]
check("产物文件存在", not missing_artifacts, "缺失: " + ", ".join(missing_artifacts[:5]))

dupes = len(result.get("artifacts") or []) - len(set(result.get("artifacts") or []))
check("产物无重复登记", dupes == 0, f"重复 {dupes} 条")

runtime = result.get("runtime") or {}
check("runtime 说明后端", bool(runtime.get("backend")), str(runtime.get("backend")))

failed = [name for name, ok, _ in CHECKS if not ok]
for name, ok, detail in CHECKS:
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""))
print(f"validator: {len(CHECKS) - len(failed)}/{len(CHECKS)} passed")
sys.exit(1 if failed else 0)
