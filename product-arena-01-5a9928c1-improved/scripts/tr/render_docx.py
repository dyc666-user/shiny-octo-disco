"""Render a DOCX to PDF and page PNGs, honestly reporting what worked."""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any, Dict, List, Optional

LAST_ERROR = ""


def _which(name: str) -> Optional[str]:
    return shutil.which(name)


def _word_pids() -> set:
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-Process WINWORD -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
                           capture_output=True, timeout=30)
        text = r.stdout.decode("utf-8", "replace")
        return {int(x) for x in text.split() if x.strip().isdigit()}
    except Exception:
        return set()


def _word_com(docx: str, pdf: str, timeout: int = 90) -> Optional[str]:
    global LAST_ERROR
    if os.name != "nt":
        return None
    ps = f"""
$ErrorActionPreference = "Stop"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
$word.AutomationSecurity = 3
$doc = $word.Documents.Open("{docx}", $false, $true, $false)
$doc.SaveAs([ref]"{pdf}", [ref]17)
$doc.Close($false)
$word.Quit()
"""
    script = os.path.join(os.path.dirname(pdf), "_docx2pdf.ps1")
    with open(script, "w", encoding="utf-8-sig") as fh:
        fh.write(ps)
    before = _word_pids()
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script],
                           capture_output=True, timeout=timeout)
        if r.returncode == 0 and os.path.exists(pdf) and os.path.getsize(pdf) > 1000:
            return "word-com"
        err = r.stderr.decode("utf-8", "replace")[-600:]
        LAST_ERROR = err.strip() or "Word COM returned non-zero"
        return None
    except Exception:
        return None
    finally:
        # only clean up Word instances this call started; never touch the user's own windows
        for pid in _word_pids() - before:
            try:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=20)
            except Exception:
                pass
        try:
            os.remove(script)
        except OSError:
            pass


def _soffice(docx: str, out_dir: str) -> Optional[str]:
    exe = _which("soffice") or _which("libreoffice")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", out_dir, docx],
                           capture_output=True, text=True, timeout=240)
        pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(docx))[0] + ".pdf")
        return pdf if r.returncode == 0 and os.path.exists(pdf) else None
    except Exception:
        return None


def _pngs(pdf: str, preview_dir: str, limit: int = 12) -> List[str]:
    os.makedirs(preview_dir, exist_ok=True)
    stem = os.path.join(preview_dir, "docx")
    exe = _which("pdftoppm")
    if exe:
        try:
            subprocess.run([exe, "-r", "110", "-png", "-f", "1", "-l", str(limit), pdf, stem],
                           capture_output=True, timeout=180)
        except Exception:
            pass
    else:
        try:
            import fitz  # type: ignore
            doc = fitz.open(pdf)
            for i in range(min(limit, doc.page_count)):
                pix = doc[i].get_pixmap(dpi=110)
                pix.save(f"{stem}-{i + 1}.png")
        except Exception:
            pass
    files = sorted(f for f in os.listdir(preview_dir) if f.startswith("docx") and f.endswith(".png"))
    return [os.path.join(preview_dir, f) for f in files]


def render(docx_path: str, out_dir: str, limit: int = 12) -> Dict[str, Any]:
    pdf = os.path.join(out_dir, "bilingual.pdf")
    renderer = _word_com(docx_path, pdf)
    if not renderer:
        pdf_try = _soffice(docx_path, out_dir)
        if pdf_try:
            pdf = pdf_try
            renderer = "libreoffice"
    if not renderer or not os.path.exists(pdf):
        return {"status": "unavailable", "reason": LAST_ERROR or "no Word COM and no LibreOffice", "renderer": None}
    previews = _pngs(pdf, os.path.join(out_dir, "preview"), limit=limit)
    return {
        "status": "ok" if previews else "partial",
        "pdf": os.path.relpath(pdf, out_dir),
        "previews": [os.path.relpath(p, out_dir) for p in previews],
        "renderer": renderer,
        "pages_rendered": len(previews),
    }
