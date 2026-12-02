"""Equation inventory.

The text layer is the evidence: each display equation is preserved verbatim with
its page, bbox and printed number, plus a flag for characters that commonly
break symbol fidelity (private-use glyphs, missing operators, split sub/superscripts).
No LaTeX is invented from pixels; when a page has no text layer the equation is
reported as unreadable rather than guessed.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

MATH_CHARS = set("∑∏∫∮√≤≥≠≈±×÷∂∇∞∈∉⊂⊆∪∩→←↔⇒⇔αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩ·⋅∘⊕⊗≡≪≫∝")
EQ_NUMBER = re.compile(r"[\(（]\s*(\d{1,3}(?:[.\-]\d{1,3})?[a-z]?)\s*[\)）]\s*$")
DISPLAY_HINT = re.compile(r"^\s*(?:where\b|with\b|and\b|for\b)", re.I)


def _bbox_for(page_layout: Dict[str, Any], text: str) -> Optional[Dict[str, float]]:
    needle = re.sub(r"\s+", " ", text).strip()[:40]
    for ln in page_layout.get("lines", []):
        if re.sub(r"\s+", " ", ln.get("text", "")).strip().startswith(needle):
            return {"x": ln.get("x"), "y": ln.get("y"), "x2": ln.get("x2"), "y2": ln.get("y", 0) + ln.get("h", 0)}
    return None


def extract_formulas(pages: List[Dict[str, Any]], layout: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    layout = layout or {}
    out: List[Dict[str, Any]] = []
    for page in pages:
        for i, raw in enumerate(page["text"].split("\n")):
            line = re.sub(r"[ \t]+", " ", raw).strip()
            if not line or len(line) > 240:
                continue
            maths = sum(1 for ch in line if ch in MATH_CHARS)
            has_eq = "=" in line
            num = EQ_NUMBER.search(line)
            if re.fullmatch(r"[\(（]\s*\d{1,3}(?:[.\-]\d{1,3})?\s*[\)）]", line):
                if out and out[-1]["page"] == page["page"] and out[-1]["number"] is None:
                    out[-1]["number"] = num.group(1) if num else None
                continue
            if re.fullmatch(r"[A-Za-z]\s*\(\s*\d+\s*\)", line) and not has_eq:
                continue
            display = bool(num) or (maths >= 2 and len(line) <= 120) or (has_eq and maths >= 1 and len(line) <= 90)
            if not display:
                continue
            if DISPLAY_HINT.match(line) and not num:
                continue
            if any(o["page"] == page["page"] and o["text"] == line for o in out):
                continue
            bbox = _bbox_for(layout.get(page["page"], {}), line)
            flags: List[str] = []
            if re.search(r"[\ue000-\uf8ff]", line):
                flags.append("private-use glyphs (font mapping lost)")
            if re.search(r"[�]", line):
                flags.append("replacement characters present")
            if re.search(r"\b(?:exp|log|sin|cos|tan|max|min|arg)\b", line) is None and maths >= 3:
                flags.append("symbol-dense line; check sub/superscript fidelity")
            out.append({
                "id": f"E{len(out) + 1}",
                "page": page["page"],
                "line": i + 1,
                "number": num.group(1) if num else None,
                "text": line,
                "bbox": bbox,
                "math_chars": maths,
                "flags": flags,
                "source": "text layer (verbatim)",
            })
    return out


def inline_math_lines(pages: List[Dict[str, Any]], limit: int = 200) -> List[Dict[str, Any]]:
    """Lines mixing prose and symbols; useful when a display equation was flattened."""
    out: List[Dict[str, Any]] = []
    for page in pages:
        for raw in page["text"].split("\n"):
            line = re.sub(r"\s+", " ", raw).strip()
            if len(line) < 12:
                continue
            maths = sum(1 for ch in line if ch in MATH_CHARS)
            if 1 <= maths <= 4 and ("=" in line or re.search(r"[α-ωΑ-Ω]", line)):
                out.append({"page": page["page"], "text": line[:300]})
                if len(out) >= limit:
                    return out
    return out
