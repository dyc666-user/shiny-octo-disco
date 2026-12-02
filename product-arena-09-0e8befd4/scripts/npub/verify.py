"""Anchor verification and automatic repair.

Every note item carries an anchor: a page number plus a verbatim quote.  This
module checks the quote against the page text that the extractor produced and
classifies the anchor as

``verified``   the quote occurs on the claimed page (whitespace/case folded);
``repaired``   the quote was found on another page or as a near match, and was
               rewritten to the verbatim span that was found;
``unverified`` nothing close enough was found; the item must be rewritten or
               downgraded to ``uncertain``.

The report is what makes the result auditable: it states how many of the note
items survived a mechanical check, and lists every item that did not.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .textio import normalize

NUM = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])")
SHINGLE = 6


def page_index(pages: List[Dict[str, Any]]) -> Dict[int, Tuple[str, str]]:
    return {p["page"]: (p["text"], normalize(p["text"])) for p in pages}


def _shingles(tokens: List[str]) -> List[Tuple[str, ...]]:
    if len(tokens) < SHINGLE:
        return [tuple(tokens)]
    return [tuple(tokens[i : i + SHINGLE]) for i in range(0, len(tokens) - SHINGLE + 1, 2)]


def _near_match(norm_text: str, quote: str) -> Optional[str]:
    """Return a verbatim (normalised) span of ``norm_text`` that resembles ``quote``."""
    tokens = normalize(quote).split()
    if len(tokens) < SHINGLE:
        return None
    shingles = _shingles(tokens)
    hits = [s for s in shingles if " ".join(s) in norm_text]
    if len(hits) < max(1, int(0.6 * len(shingles))):
        return None
    anchor = " ".join(hits[0])
    idx = norm_text.find(anchor)
    if idx < 0:
        return None
    approx_chars = int(len(" ".join(tokens)) * 1.15) + 20
    return norm_text[max(0, idx - 20) : idx + approx_chars].strip()


def verify_anchor(
    anchor: Any, index: Dict[int, Tuple[str, str]]
) -> Dict[str, Any]:
    if not isinstance(anchor, dict):
        return {"status": "unverified", "reason": "anchor is not an object", "page": None, "quote": ""}

    quote = str(anchor.get("quote") or "").strip()
    page = anchor.get("page")
    try:
        page = int(page)
    except Exception:
        page = None

    if not quote:
        return {"status": "unverified", "reason": "anchor has no quote", "page": page, "quote": ""}
    if page is None or page not in index:
        return {"status": "unverified", "reason": "page not in document", "page": page, "quote": quote}

    _raw, norm = index[page]
    q = normalize(quote)
    if len(q) >= 12 and q in norm:
        return {"status": "verified", "page": page, "quote": quote, "how": "exact"}
    if 0 < len(q) < 12 and q in norm:
        return {"status": "verified", "page": page, "quote": quote, "how": "exact-short"}

    snippet = _near_match(norm, quote)
    if snippet:
        return {
            "status": "repaired",
            "page": page,
            "quote": snippet,
            "original_quote": quote,
            "how": "near-match on claimed page",
        }

    for delta in (1, -1, 2, -2):
        other = page + delta
        if other in index and len(q) >= 12 and q in index[other][1]:
            return {
                "status": "repaired",
                "page": other,
                "quote": quote,
                "original_page": page,
                "how": f"found on page {other}",
            }

    for pno, (_raw, norm_other) in index.items():
        if len(q) >= 20 and q in norm_other:
            return {
                "status": "repaired",
                "page": pno,
                "quote": quote,
                "original_page": page,
                "how": f"found on page {pno}",
            }
    return {"status": "unverified", "page": page, "quote": quote, "reason": "quote not found in document"}


def numbers_in(text: str) -> List[str]:
    out = []
    for tok in NUM.findall(text or ""):
        tok = tok.replace(",", ".")
        if len(tok) >= 2:
            out.append(tok)
    return out


def check_numbers(text: str, page_text: str) -> Dict[str, Any]:
    wanted = numbers_in(text)
    norm_page = normalize(page_text)
    missing = [n for n in wanted if n not in norm_page]
    return {"checked": len(wanted), "missing": missing, "ok": not missing}


def verify_items(
    items: List[Dict[str, Any]],
    pages: List[Dict[str, Any]],
    outline: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify every flattened note item; repairs are written back into ``items``."""
    index = page_index(pages)
    results: List[Dict[str, Any]] = []
    numbers_checked = numbers_ok = 0
    number_issues: List[Dict[str, Any]] = []

    for item in items:
        anchor = item.get("anchor")
        res = verify_anchor(anchor, index)
        text = str(item.get("text") or "")
        if res["status"] in ("verified", "repaired") and text:
            page_text = index[res["page"]][0] if res.get("page") in index else ""
            nres = check_numbers(text, page_text)
            numbers_checked += nres["checked"]
            if nres["ok"]:
                numbers_ok += nres["checked"]
            else:
                number_issues.append(
                    {"evidence_id": item.get("evidence_id"), "missing_on_page": nres["missing"], "page": res["page"]}
                )
        if res["status"] == "repaired" and isinstance(anchor, dict):
            anchor["page"] = res["page"]
            anchor["quote"] = res["quote"]
            anchor["repaired"] = True
        results.append(
            {
                "evidence_id": item.get("evidence_id"),
                "kind": item.get("kind"),
                "status": res["status"],
                "page": res.get("page"),
                "how": res.get("how"),
                "reason": res.get("reason"),
                "quote": res.get("quote"),
                "original_quote": res.get("original_quote"),
                "original_page": res.get("original_page"),
            }
        )

    total = len(results)
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("verified", "repaired", "unverified")}

    note_sections = {i.get("section_id") for i in items if i.get("section_id")}
    expected = [
        s["id"]
        for s in outline.get("sections", [])
        if not s.get("is_references") and s.get("chars", 0) > 200
    ]
    missing_sections = [s for s in expected if s not in note_sections]
    known = {s["id"] for s in outline.get("sections", [])}
    unknown_sections = [s for s in note_sections if s not in known]

    return {
        "anchors_total": total,
        "verified": counts["verified"],
        "repaired": counts["repaired"],
        "unverified": counts["unverified"],
        "anchor_validity": round((counts["verified"] + counts["repaired"]) / total, 4) if total else None,
        "numbers_checked": numbers_checked,
        "numbers_ok": numbers_ok,
        "number_issues": number_issues[:20],
        "sections_expected": len(expected),
        "sections_missing": missing_sections,
        "sections_unknown": unknown_sections,
        "items": results,
    }
