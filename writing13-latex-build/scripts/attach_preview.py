"""在没有本地 TeX 引擎时，把平台 latex-compiler 产出的 PDF 接进交付目录。

用法：
    python -B attach_preview.py --pdf /app/work/engine-output.pdf --out /app/output
"""
import argparse
import json
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if not args.pdf.is_file():
        raise SystemExit(f"pdf not found: {args.pdf}")
    head = args.pdf.read_bytes()[:1024]
    if b"%PDF-" not in head:
        raise SystemExit("not a PDF: missing %PDF- header")

    args.out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.pdf, args.out / "preview.pdf")

    manifest_path = args.out / "build_manifest.json"
    manifest = {}
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["pdf_verified"] = True
    manifest["preview_source"] = "platform latex-compiler"
    manifest["preview_bytes"] = (args.out / "preview.pdf").stat().st_size
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result_path = args.out / "result.json"
    if result_path.is_file():
        result = json.loads(result_path.read_text(encoding="utf-8"))
        product = result.setdefault("product", {})
        product["pdf"] = "preview.pdf"
        artifacts = result.setdefault("artifacts", [])
        if "preview.pdf" not in artifacts:
            artifacts.append("preview.pdf")
        uncertainty = result.setdefault("uncertainty", [])
        uncertainty.append({"item": "compile", "reason": "local TeX engine unavailable; preview produced by platform latex-compiler",
                            "where": "preview.pdf", "action": "需人工确认版式"})
        if result.get("status") == "success":
            result["status"] = "partial"
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"preview": str(args.out / "preview.pdf"), "verified": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()
