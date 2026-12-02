"""PDF text extraction with provenance, column reconstruction and OCR fallback.

Backends, in order of preference:

1. ``pdftotext`` (poppler) - default and ``-layout`` modes, plus a crop-based
   two-column reconstruction using ``-bbox`` geometry.
2. ``pymupdf`` / ``pdfplumber`` / ``pypdf`` if poppler is absent.
3. ``pdftoppm`` + ``tesseract`` for pages that carry no extractable text.

Every page records which mode produced its text, so an anchor can always be
re-checked against exactly the text that was used to build the note.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from .textio import cohesion, dehyphenate, normalize_keep_case

POPPLER_HINT = "pdftotext (poppler-utils)"


def _run(cmd: List[str], timeout: int = 240) -> Tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        return proc.returncode, out, err
    except FileNotFoundError:
        return 127, "", f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s: {' '.join(cmd[:3])}"


def _version(binary: str) -> str:
    rc, out, err = _run([binary, "-v"], timeout=30)
    text = (out + err).strip().splitlines()
    return text[0].strip() if text else "unknown"


def _split_pages(text: str) -> List[str]:
    if not text:
        return []
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# Geometry: page size and two-column split points
# --------------------------------------------------------------------------- #


def _bbox_geometry(pdf: str, max_pages: int = 200) -> Dict[int, Dict[str, Any]]:
    """Return page geometry from ``pdftotext -bbox-layout``.

    Each entry holds the page size, the inferred column split, and every text
    line with its bounding box.  Line height is the only typographic signal that
    survives in poppler's XML, and it is what makes heading detection reliable:
    headings are set larger than body text, table rows are not.
    """
    rc, out, err = _run(["pdftotext", "-q", "-bbox-layout", "-enc", "UTF-8", pdf, "-"], timeout=300)
    if rc != 0 or not out:
        return {}

    geo: Dict[int, Dict[str, Any]] = {}
    for page_no, chunk in enumerate(re.split(r"<page\b", out)[1:], start=1):
        if page_no > max_pages:
            break
        m = re.match(r'[^>]*width="([\d\.]+)"\s+height="([\d\.]+)"', chunk)
        if not m:
            continue
        width, height = float(m.group(1)), float(m.group(2))
        lines: List[Dict[str, Any]] = []
        xs: List[float] = []
        for lm in re.finditer(r'<line\b([^>]*)>(.*?)</line>', chunk, re.S):
            attrs, body = lm.group(1), lm.group(2)
            a = dict(re.findall(r'(\w+)="([\d\.]+)"', attrs))
            words = re.findall(r"<word\b[^>]*>(.*?)</word>", body, re.S)
            if not words:
                continue
            text = _unescape(" ".join(w.strip() for w in words))
            try:
                y0, y1 = float(a.get("yMin", 0)), float(a.get("yMax", 0))
                x0, x1 = float(a.get("xMin", 0)), float(a.get("xMax", 0))
            except ValueError:
                continue
            lines.append(
                {
                    "text": text,
                    "x": round(x0, 1),
                    "x2": round(x1, 1),
                    "y": round(y0, 1),
                    "h": round(y1 - y0, 1),
                }
            )
            xs.extend(float(v) for v in re.findall(r'<word\b[^>]*xMin="([\d\.]+)"', body))
        entry: Dict[str, Any] = {"width": width, "height": height, "lines": lines, "split": None, "columns": 1}
        split = _column_split(lines, width, height)
        if split:
            entry["columns"] = 2
            entry["split"] = split
        geo[page_no] = entry
    return geo


def _column_split(lines: List[Dict[str, Any]], width: float, height: float) -> Optional[float]:
    """Detect a two-column body and return the x coordinate that separates them.

    Only body-size lines are considered: figure labels, table fragments and
    captions are short and would blur the vote.  Candidate separators are scored
    by how many lines fall entirely left or right of them minus twice the lines
    that straddle the boundary, so a full-width abstract is never split.
    """
    usable = [l for l in lines if l.get("h") and l["h"] < height * 0.1 and len(l.get("text", "")) >= 20]
    if len(usable) < 12:
        return None
    weight: Dict[float, int] = {}
    for l in usable:
        key = round(l["h"], 1)
        weight[key] = weight.get(key, 0) + len(l["text"])
    body = max(weight.items(), key=lambda kv: kv[1])[0]
    body_lines = [
        l
        for l in lines
        if abs(l.get("h", 0) - body) <= max(0.35, 0.08 * body) and len(l.get("text", "")) >= 25
    ]
    if len(body_lines) < 12:
        return None

    n = len(body_lines)
    best_score, best_split = -1, None
    for split in range(int(width * 0.3), int(width * 0.66), 2):
        left = sum(1 for l in body_lines if l["x2"] <= split)
        right = sum(1 for l in body_lines if l["x"] >= split)
        cross = n - left - right
        score = left + right - 2 * cross
        if score > best_score:
            best_score, best_split = score, split
    if best_split is None:
        return None
    left = sum(1 for l in body_lines if l["x2"] <= best_split)
    right = sum(1 for l in body_lines if l["x"] >= best_split)
    if left < 0.3 * n or right < 0.3 * n:
        return None
    return float(best_split)


def _unescape(text: str) -> str:
    return (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&apos;", "'")
    )


def _crop_page(pdf: str, page: int, x: float, w: float, h: float) -> str:
    rc, out, err = _run(
        [
            "pdftotext",
            "-q",
            "-enc",
            "UTF-8",
            "-f",
            str(page),
            "-l",
            str(page),
            "-x",
            str(int(max(0, x))),
            "-y",
            "0",
            "-W",
            str(int(max(10, w))),
            "-H",
            str(int(max(10, h))),
            pdf,
            "-",
        ],
        timeout=90,
    )
    if rc != 0:
        return ""
    return out.replace("\f", "").strip("\n")


# --------------------------------------------------------------------------- #
# OCR fallback
# --------------------------------------------------------------------------- #


def _ocr_languages() -> str:
    if not shutil.which("tesseract"):
        return ""
    rc, out, err = _run(["tesseract", "--list-langs"], timeout=30)
    langs = [l.strip() for l in out.splitlines()[1:] if l.strip()]
    if not langs:
        langs = [l.strip() for l in err.splitlines()[1:] if l.strip()]
    pick = [l for l in ("eng", "chi_sim", "chi_tra") if l in langs]
    return "+".join(pick) if pick else (langs[0] if langs else "")


def _ocr_page(pdf: str, page: int, workdir: str, langs: str) -> str:
    if not (shutil.which("pdftoppm") and shutil.which("tesseract")):
        return ""
    tmp = tempfile.mkdtemp(prefix="ocr_", dir=workdir)
    base = os.path.join(tmp, "page")
    rc, out, err = _run(
        ["pdftoppm", "-r", "220", "-f", str(page), "-l", str(page), "-png", "-singlefile", pdf, base],
        timeout=180,
    )
    png = base + ".png"
    if rc != 0 or not os.path.exists(png):
        return ""
    cmd = ["tesseract", png, "stdout"]
    if langs:
        cmd += ["-l", langs]
    rc, out, err = _run(cmd, timeout=240)
    return out.strip() if rc == 0 else ""


# --------------------------------------------------------------------------- #
# Python-library fallbacks
# --------------------------------------------------------------------------- #


def _extract_with_library(pdf: str) -> Optional[List[str]]:
    try:
        import fitz  # pymupdf

        doc = fitz.open(pdf)
        return [page.get_text("text") for page in doc]
    except Exception:
        pass
    try:
        import pdfplumber

        with pdfplumber.open(pdf) as doc:
            return [(p.extract_text() or "") for p in doc.pages]
    except Exception:
        pass
    try:
        from pypdf import PdfReader

        return [(p.extract_text() or "") for p in PdfReader(pdf).pages]
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# Main entry point
# --------------------------------------------------------------------------- #


def extract_pdf(pdf_path: str, workdir: str, do_ocr: bool = True) -> Dict[str, Any]:
    os.makedirs(workdir, exist_ok=True)
    warnings: List[str] = []
    meta: Dict[str, Any] = {
        "path": os.path.abspath(pdf_path),
        "sha256": _sha256(pdf_path),
        "bytes": os.path.getsize(pdf_path),
        "backend": None,
        "backend_version": None,
    }

    has_poppler = bool(shutil.which("pdftotext"))
    pages_text: List[str] = []
    layout_pages: List[str] = []
    modes: List[str] = []

    if has_poppler:
        meta["backend"] = "pdftotext"
        meta["backend_version"] = _version("pdftotext")
        rc, out, err = _run(["pdftotext", "-q", "-enc", "UTF-8", pdf_path, "-"])
        if rc != 0:
            low = (err or "").lower()
            if "password" in low or "encrypted" in low:
                return {
                    "meta": dict(meta, encrypted=True, page_count=0),
                    "pages": [],
                    "warnings": ["PDF is encrypted or password-protected: " + err.strip()[:300]],
                    "blocked": True,
                    "layout": {},
                }
            warnings.append(f"pdftotext failed ({rc}): {err.strip()[:200]}")
        pages_text = _split_pages(out)
        rc2, out2, _ = _run(["pdftotext", "-q", "-layout", "-enc", "UTF-8", pdf_path, "-"])
        layout_pages = _split_pages(out2) if rc2 == 0 else []

    if not pages_text:
        lib_pages = _extract_with_library(pdf_path)
        if lib_pages:
            pages_text = lib_pages
            layout_pages = []
            meta["backend"] = "python-pdf-library"
            meta["backend_version"] = _lib_version()
            warnings.append("poppler unavailable or produced no text; used a Python PDF library.")
        elif has_poppler:
            warnings.append("No extractable text found with pdftotext.")
            pages_text = []
        else:
            return {
                "meta": dict(meta, encrypted=False, page_count=0),
                "pages": [],
                "warnings": warnings
                + ["No PDF text backend available (need pdftotext or pymupdf/pdfplumber/pypdf)."],
                "blocked": True,
                "layout": {},
            }

    geo = _bbox_geometry(pdf_path) if has_poppler else {}
    ocr_langs = _ocr_languages() if do_ocr else ""
    pages: List[Dict[str, Any]] = []

    for idx, raw in enumerate(pages_text, start=1):
        text = raw.strip("\n")
        mode = "default"
        page_warn: List[str] = []

        if layout_pages and idx - 1 < len(layout_pages):
            alt = layout_pages[idx - 1].strip("\n")
            if alt and cohesion(alt) > cohesion(text) + 0.05:
                text, mode = alt, "layout"

        g = geo.get(idx, {})
        if g.get("columns") == 2 and g.get("split"):
            left = _crop_page(pdf_path, idx, 0, g["split"], g["height"])
            right = _crop_page(pdf_path, idx, g["split"], g["width"] - g["split"], g["height"])
            crop = (left + "\n" + right).strip("\n")
            # Keep the column-ordered reading iff it preserves (almost) all text.
            if crop and len(normalize_keep_case(crop)) >= 0.85 * max(1, len(normalize_keep_case(text))):
                text, mode = crop, "columns"
            page_warn.append("two-column layout detected; columns read left then right")

        ocr_used = False
        if do_ocr and len(normalize_keep_case(text)) < 60:
            ocr_text = _ocr_page(pdf_path, idx, workdir, ocr_langs)
            if ocr_text and len(normalize_keep_case(ocr_text)) > len(normalize_keep_case(text)):
                text, mode, ocr_used = ocr_text, "ocr", True
                page_warn.append("page has little embedded text; OCR applied (lower confidence)")
            elif not ocr_langs:
                page_warn.append("page has little embedded text and OCR is unavailable")

        lines = text.split("\n")
        pages.append(
            {
                "page": idx,
                "text": text,
                "chars": len(normalize_keep_case(text)),
                "line_count": len(lines),
                "mode": mode,
                "ocr": ocr_used,
                "columns": g.get("columns", 1),
                "cohesion": cohesion(text),
                "warnings": page_warn,
            }
        )

    empty = [p["page"] for p in pages if p["chars"] < 40]
    if empty:
        warnings.append(
            "pages with (almost) no extractable text: "
            + ", ".join(str(p) for p in empty[:25])
            + (" ..." if len(empty) > 25 else "")
        )

    meta["page_count"] = len(pages)
    meta["encrypted"] = False
    meta["modes"] = {m: sum(1 for p in pages if p["mode"] == m) for m in set(p["mode"] for p in pages)}
    meta["vector_lines"] = sum(len(g.get("lines", [])) for g in geo.values())
    return {"meta": meta, "pages": pages, "warnings": warnings, "blocked": False, "layout": geo}


def _lib_version() -> str:
    for mod in ("fitz", "pdfplumber", "pypdf"):
        try:
            m = __import__(mod)
            return f"{mod} {getattr(m, '__version__', 'unknown')}"
        except Exception:
            continue
    return "unknown"


def page_lines(page: Dict[str, Any]) -> List[str]:
    """Line list of a page, de-hyphenated but otherwise verbatim."""
    return dehyphenate(page["text"]).split("\n")
