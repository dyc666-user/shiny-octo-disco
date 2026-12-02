"""Headers, footers, page numbers and footnotes from page geometry.

A running head is a line that repeats (normalized) near the top or bottom of
many pages; a page number is a short numeric line in an edge zone; a footnote
is a small-height line in the bottom zone, often opened by a marker
(†, *, digits) and set smaller than body text.  Detection is geometric and
frequency-based only — nothing is removed silently: every line classified as
header/footer/footnote is reported with its pages, so the separation between
page furniture and body is auditable.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

_NUM = re.compile(r"^\d{1,4}$")
_MARKER = re.compile(r"^[†‡*§¶∗]|^\d{1,2}\s+[A-Z(]")
# page-1 stamps and legal lines are furniture wherever they sit on the page;
# kept narrow so reference entries containing "arXiv preprint" or DOIs stay references
_STAMP = re.compile(r"(^\s*arxiv\s*:\s*\d|©|copyright|issn|creative commons|"
                    r"all rights reserved|^\s*doi\s*:\s*10\.|hereby grants permission|"
                    r"permission to reproduce)", re.I)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def detect_furniture(layout: Dict[int, Dict[str, Any]], body_min_frac: float = 0.30) -> Dict[str, Any]:
    """Classify edge-zone lines across pages.

    ``layout`` maps page number to ``{width, height, lines[{text,x,y,h}]}``.
    """
    pages = sorted(layout)
    n_pages = len(pages)
    running: Dict[str, Dict[str, Any]] = {}
    page_numbers: List[Dict[str, Any]] = []
    footnotes: List[Dict[str, Any]] = []
    heights: List[float] = []
    for p in pages:
        for ln in layout[p].get("lines", []):
            if ln.get("h"):
                heights.append(ln["h"])
    med_h = sorted(heights)[len(heights) // 2] if heights else 10.0

    for p in pages:
        geo = layout[p]
        h_page = geo.get("height") or 792.0
        top_zone = h_page * 0.09
        bot_zone = h_page * 0.93
        for ln in geo.get("lines", []):
            text = ln.get("text") or ""
            t = _norm(text)
            if not t:
                continue
            y, h = ln.get("y", 0), ln.get("h", med_h)
            in_top, in_bot = y <= top_zone, y >= bot_zone
            if _STAMP.search(text):
                ent = running.setdefault(t, {"text": text.strip(), "pages": [], "zone": "stamp"})
                ent["pages"].append(p)
                continue
            if (in_top or in_bot) and _NUM.match(t):
                page_numbers.append({"page": p, "text": text.strip(), "y": y,
                                     "zone": "top" if in_top else "bottom"})
                continue
            if in_top or in_bot:
                ent = running.setdefault(t, {"text": text.strip(), "pages": [], "zone": "top" if in_top else "bottom"})
                ent["pages"].append(p)
                continue
            # footnote zone: bottom 30%, set smaller than body or marker-opened
            if y >= h_page * 0.70 and (h <= med_h * 0.92 or _MARKER.match(text.strip())):
                footnotes.append({"page": p, "text": text.strip(), "y": y,
                                  "kind": "footnote-candidate"})

    threshold = max(3, int(n_pages * body_min_frac))
    headers = []
    footers = []
    stamps = []
    for t, ent in running.items():
        uniq = sorted(set(ent["pages"]))
        if ent["zone"] == "stamp":
            stamps.append({"text": ent["text"], "pages": uniq,
                           "basis": "arXiv/DOI/copyright stamp pattern"})
            continue
        if len(uniq) >= threshold and len(t) >= 3:
            row = {"text": ent["text"], "pages": uniq, "occurrences": len(ent["pages"]),
                   "basis": f"repeated on {len(uniq)}/{n_pages} pages in {ent['zone']} zone"}
            (headers if ent["zone"] == "top" else footers).append(row)
    # single-page edge lines are furniture too, but only when short and non-prose
    return {
        "headers": sorted(headers, key=lambda r: -len(r["pages"])),
        "footers": sorted(footers, key=lambda r: -len(r["pages"])),
        "stamps": stamps,
        "page_numbers": page_numbers,
        "footnotes": footnotes,
        "threshold_pages": threshold,
        "median_line_height": med_h,
    }


def furniture_texts(hf: Dict[str, Any]) -> set:
    """Normalized texts classified as running heads/footers (for accounting)."""
    out = set()
    for row in (hf.get("headers") or []) + (hf.get("footers") or []) + (hf.get("stamps") or []):
        out.add(_norm(row.get("text") or ""))
    for row in hf.get("page_numbers") or []:
        out.add(_norm(row.get("text") or ""))
    return out
