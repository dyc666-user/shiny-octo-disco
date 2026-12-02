"""Protect untranslatable spans with placeholders.

Numbers, units, citations, equations, figure/table references and URLs must
survive translation unchanged.  They are replaced by ``⟦Tn⟧`` markers before
the text reaches a translator and restored afterwards, so a translation that
drops or duplicates a marker is detectable instead of silent.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

MARKER_RE = re.compile(r"⟦T(\d+)⟧")

# order matters: longer, more specific patterns first
PATTERNS: List[Tuple[str, str]] = [
    ("url", r"https?://[^\s)\]>]+|www\.[^\s)\]>]+|doi:\s*10\.\d{4,9}/[^\s,;]+"),
    ("citation", r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]|\(\s*[A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s*\d{4}[a-z]?\s*\)"),
    ("equation", r"\$[^$]{1,120}\$|\b[A-Za-z]\s*=\s*[^.;]{2,60}"),
    ("ref", r"\b(?:Fig(?:ure)?s?|Tab(?:le)?s?|Eq(?:uation)?s?|Sec(?:tion)?s?|Appendix)\.?\s*[A-Z]?\d+[A-Za-z]?\b"),
    ("number", r"(?<![A-Za-z])\d+(?:[.,]\d+)*(?:\s*[%×±~])?(?:\s*(?:B|M|K|k|G|ms|s|GB|TB|FLOPS|FLOPs|parameters|layers|heads|epochs|steps|tokens|GPU|GPUs)\b)?"),
    ("greek", r"[α-ωΑ-Ωμσϵ]"),
]


def mask(text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Return (masked_text, tokens)."""
    tokens: List[Dict[str, Any]] = []
    masked = text
    for kind, pattern in PATTERNS:
        def repl(m: "re.Match[str]") -> str:
            value = m.group(0)
            if not value.strip():
                return value
            idx = len(tokens) + 1
            tokens.append({"id": idx, "kind": kind, "text": value})
            return f"⟦T{idx}⟧"
        masked = re.sub(pattern, repl, masked)
    return masked, tokens


def unmask(text: str, tokens: List[Dict[str, Any]]) -> Tuple[str, Dict[str, Any]]:
    """Restore markers; report missing, duplicated and unknown markers."""
    expected = {t["id"]: t for t in tokens}
    seen: Dict[int, int] = {}
    for m in MARKER_RE.finditer(text or ""):
        idx = int(m.group(1))
        seen[idx] = seen.get(idx, 0) + 1
    missing = sorted(i for i in expected if i not in seen)
    duplicated = sorted(i for i, c in seen.items() if c > 1)
    unknown = sorted(i for i in seen if i not in expected)
    restored = text or ""
    for idx, tok in expected.items():
        restored = restored.replace(f"⟦T{idx}⟧", tok["text"])
    return restored, {
        "missing": missing,
        "duplicated": duplicated,
        "unknown": unknown,
        "ok": not missing and not duplicated and not unknown,
    }


def signature(text: str, kind: str) -> List[str]:
    """Sorted values of one placeholder kind, for source/target comparison."""
    out = []
    for k, pattern in PATTERNS:
        if k != kind:
            continue
        for m in re.finditer(pattern, text or ""):
            out.append(re.sub(r"\s+", "", m.group(0)))
    return sorted(out)


NEGATION_EN = re.compile(r"\b(?:not|no|never|none|neither|nor|without|cannot|can't|fail(?:s|ed)?|unable|unlikely)\b", re.I)
NEGATION_ZH = re.compile(r"不|未|无|没有|无法|非|否|从未")


def negation_cues(text: str, lang: str = "en") -> int:
    return len((NEGATION_EN if lang == "en" else NEGATION_ZH).findall(text or ""))
