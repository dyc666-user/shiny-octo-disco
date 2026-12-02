"""PDF fallback: extract a text layer and split it into paragraphs.

Paragraph ids are synthetic (``<src>.pNNNN``) and the recorded ``page`` is the
*extractor* page index.  It must never be reported as the original print page
number; JATS inputs carry their own paragraph ids and take precedence.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import Any, Dict, List, Tuple


def _pdftotext_pages(pdf: str, work_dir: str) -> Tuple[List[str], List[str]]:
    warnings: List[str] = []
    exe = shutil.which("pdftotext")
    if not exe:
        warnings.append("pdftotext not found; PDF skipped")
        return [], warnings
    os.makedirs(work_dir, exist_ok=True)
    out = os.path.join(work_dir, "dump.txt")
    try:
        subprocess.run([exe, "-layout", pdf, out], check=True, timeout=300,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as exc:
        warnings.append(f"pdftotext failed: {exc}")
        return [], warnings
    with open(out, encoding="utf-8", errors="ignore") as fh:
        raw = fh.read()
    return raw.split("\f"), warnings


def parse_pdf(pdf: str, work_dir: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    pages, warnings = _pdftotext_pages(pdf, work_dir)
    paras: List[Dict[str, Any]] = []
    n = 0
    for pno, text in enumerate(pages, 1):
        for chunk in re.split(r"\n\s*\n", text or ""):
            t = re.sub(r"\s+", " ", chunk).strip()
            if len(t) < 60:
                continue
            n += 1
            paras.append({"paragraph_id": f"p{n:04d}", "section": "", "text": t, "page": pno})
    if not paras and pages:
        warnings.append("PDF has no usable text layer (scanned or empty)")
    return paras, warnings
