"""PDF / OCR / LaTeX capability probing.

The skill has to work in two very different places:

* a normal research box where PyMuPDF (or pypdf) is installed, and
* the official play.bohrium.com image, where the platform exposes
  ``pdf-text-tool`` / ``pdf-render-tool`` / ``ocr-tool`` / ``latex-compiler``
  as CLIs and the Python PDF stack may be missing.

Every capability is probed in a fixed order and the one that actually answered
is reported back, so the run can never silently degrade into "one long blob of
text" without saying so.  Set ``PG_DISABLE_<NAME>=1`` to simulate a missing
backend while testing the fallback chain.
"""

import os
import shutil
import subprocess


def _off(name):
    value = os.environ.get("PG_DISABLE_" + name.upper().replace("-", "_"), "")
    return value.strip().lower() not in {"", "0", "false", "no"}


def find_tool(*names):
    for name in names:
        if _off(name):
            continue
        path = shutil.which(name)
        if path:
            return path
    return None


def fitz_module():
    """Return the PyMuPDF module, or None when it is absent/disabled."""
    if _off("PyMuPDF") or _off("fitz"):
        return None
    try:
        import fitz
        return fitz
    except Exception:
        return None


def run(cmd, timeout=240, stdin=None):
    cmd = [str(part) for part in cmd]
    if os.name == "nt" and cmd and cmd[0].lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c"] + cmd
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, input=stdin)
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except Exception as exc:  # missing binary, timeout, decode error
        return 126, "", f"{type(exc).__name__}: {exc}"


def _clean(text):
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def pdf_pages(path):
    """Return (pages, backend, notes).

    ``pages`` is a list of plain-text page strings; ``backend`` names the probe
    that answered; ``notes`` lists probes that failed, for the uncertainty log.
    Raises LookupError when no backend produced text at all.
    """
    notes = []

    def module(name, reader):
        if _off(name):
            notes.append(f"{name} disabled by PG_DISABLE_{name.upper()}")
            return None
        try:
            return reader()
        except Exception as exc:
            notes.append(f"{name}: {type(exc).__name__}: {exc}")
            return None

    def via_fitz():
        import fitz
        with fitz.open(str(path)) as doc:
            if doc.needs_pass:
                raise ValueError("encrypted PDF requires a password")
            return [_clean(page.get_text("text", sort=True)) for page in doc]

    def via_pymupdf():
        import pymupdf
        with pymupdf.open(str(path)) as doc:
            return [_clean(page.get_text("text", sort=True)) for page in doc]

    def via_pdfplumber():
        import pdfplumber
        with pdfplumber.open(str(path)) as doc:
            return [_clean(page.extract_text() or "") for page in doc.pages]

    def via_pypdf():
        from pypdf import PdfReader
        return [_clean(page.extract_text() or "") for page in PdfReader(str(path)).pages]

    for name, reader in (("PyMuPDF", via_fitz), ("pymupdf", via_pymupdf),
                         ("pdfplumber", via_pdfplumber), ("pypdf", via_pypdf)):
        pages = module(name, reader)
        if pages is not None and any(page.strip() for page in pages):
            return pages, name, notes

    text_tool = find_tool("pdftotext", "pdf-text-tool", "mutool")
    if text_tool:
        base = os.path.splitext(os.path.basename(text_tool))[0].lower()
        commands = {
            "pdftotext": [[text_tool, "-layout", "-enc", "UTF-8", str(path), "-"]],
            "mutool": [[text_tool, "draw", "-F", "txt", "-o", "-", str(path)]],
            "pdf-text-tool": [[text_tool, str(path)], [text_tool, "extract", str(path)],
                              [text_tool, "pdf-to-text", str(path)],
                              [text_tool, "--input", str(path), "--format", "text"]],
        }[base]
        for cmd in commands:
            code, out, err = run(cmd, timeout=180)
            if code == 0 and out.strip():
                return _clean(out).split("\f"), base, notes
            notes.append(f"{base} {' '.join(cmd[1:3])}: rc={code} {err.strip()[:160]}")

    raise LookupError("; ".join(notes) or "no PDF text backend available")


def render_page(path, page_number, out_png, dpi=200):
    """Render one 1-based page to PNG. Returns the path or None."""
    out_png = str(out_png)
    if not _off("PyMuPDF"):
        try:
            import fitz
            with fitz.open(str(path)) as doc:
                page = doc[page_number - 1]
                pix = page.get_pixmap(dpi=dpi)
                pix.save(out_png)
            return out_png
        except Exception:
            pass
    poppler = find_tool("pdftoppm")
    if poppler:
        prefix = out_png[:-4] if out_png.lower().endswith(".png") else out_png
        code, _, _ = run([poppler, "-f", str(page_number), "-l", str(page_number),
                          "-r", str(dpi), "-png", str(path), prefix], timeout=180)
        if code == 0 and os.path.isfile(prefix + ".png"):
            return prefix + ".png"
    render_tool = find_tool("pdf-render-tool")
    if render_tool:
        for cmd in ([render_tool, str(path), "--page", str(page_number), "--out", out_png],
                    [render_tool, str(path), "--page", str(page_number), "--dpi", str(dpi),
                     "--output", out_png],
                    [render_tool, str(path), str(page_number), out_png]):
            code, _, _ = run(cmd, timeout=180)
            if code == 0 and os.path.isfile(out_png):
                return out_png
    return None


def ocr_image(png):
    """OCR a page image. Returns (text, backend)."""
    tesseract = find_tool("tesseract")
    if tesseract:
        for langs in ("eng+chi_sim", "eng"):
            code, out, _ = run([tesseract, str(png), "stdout", "-l", langs, "--psm", "3"],
                               timeout=240)
            if code == 0 and out.strip():
                return out, f"tesseract/{langs}"
    ocr_tool = find_tool("ocr-tool")
    if ocr_tool:
        for cmd in ([ocr_tool, str(png)], [ocr_tool, "ocr", str(png)],
                    [ocr_tool, "--image", str(png)]):
            code, out, _ = run(cmd, timeout=240)
            if code == 0 and out.strip():
                return out, "ocr-tool"
    return "", "none"


def latex_compile(main_tex, work_dir, engine=None):
    """Compile a .tex file. Returns (pdf_path or None, backend, log)."""
    main_tex = os.path.abspath(str(main_tex))
    work_dir = os.path.abspath(str(work_dir))
    stem = os.path.basename(main_tex)[:-4]
    candidates = ([engine] if engine else []) + \
                 ["latex-compiler", "xelatex", "lualatex", "pdflatex"]
    for name in candidates:
        if not name:
            continue
        tool = find_tool(name)
        if not tool:
            continue
        compiler_like = "compiler" in name or "compiler" in os.path.basename(tool).lower()
        if compiler_like:
            commands = [[tool, main_tex, "--outdir", work_dir],
                        [tool, "--file", main_tex, "--outdir", work_dir],
                        [tool, "--input", main_tex, "--output-dir", work_dir],
                        [tool, main_tex]]
        else:
            commands = [[tool, "-interaction=nonstopmode", "-halt-on-error",
                         "-output-directory=" + work_dir, os.path.basename(main_tex)]]
        for cmd in commands:
            code, out, err = run(cmd, timeout=300)
            for pdf in (os.path.join(work_dir, stem + ".pdf"),
                        os.path.join(os.path.dirname(main_tex), stem + ".pdf")):
                if code == 0 and os.path.isfile(pdf):
                    return pdf, name, (out + err)[-4000:]
    return None, "none", "no TeX engine or latex-compiler CLI produced a PDF"
