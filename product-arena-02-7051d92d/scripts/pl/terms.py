"""Glossary-driven terminology consistency.

Three sources of canonical forms, in priority order:
1. the supplied glossary (source -> preferred target);
2. the majority spelling of a variant pair found in the manuscript;
3. an established acronym definition ("Full Name (ACR)") for its own casing.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Tuple

US_UK = [
    ("color", "colour"), ("behavior", "behaviour"), ("modeling", "modelling"),
    ("analyze", "analyse"), ("analyzed", "analysed"), ("analyzing", "analysing"),
    ("center", "centre"), ("focused", "focussed"), ("labeled", "labelled"),
    ("organize", "organise"), ("characterize", "characterise"),
]


def _count(text: str, term: str) -> int:
    if re.search(r"[\u4e00-\u9fff]", term):
        return text.count(term)
    return len(re.findall(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", text, flags=re.I))


def _replace(text: str, old: str, new: str) -> Tuple[str, int]:
    if old == new:
        return text, 0
    if re.search(r"[\u4e00-\u9fff]", old):
        n = text.count(old)
        return text.replace(old, new), n
    pattern = rf"(?<![A-Za-z]){re.escape(old)}(?![A-Za-z])"
    return re.subn(pattern, new, text, flags=re.I)


def plan(glossary: List[Dict[str, str]], text: str) -> Dict[str, Any]:
    mapping: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, str]] = []
    conflict_keys = set()
    seen: Dict[str, str] = {}
    for row in glossary:
        src = (row.get("source") or "").strip()
        tgt = (row.get("target") or "").strip()
        if not src or not tgt or src.lower() == tgt.lower():
            continue
        key = src.lower()
        if key in seen and seen[key].lower() != tgt.lower():
            conflict_keys.add(key)
            conflicts.append({"source": src, "targets": [seen[key], tgt],
                              "reason": "glossary maps one source to two targets; all entries skipped"})
            continue
        seen[key] = tgt
        count = _count(text, src)
        mapping.append({"source": src, "target": tgt, "count": count,
                        "status": "planned" if count else "not_found", "origin": "glossary"})

    # A conflicted source must not be rewritten by its first-seen target either.
    if conflict_keys:
        mapping = [m for m in mapping if m["source"].lower() not in conflict_keys]

    # spelling variants: keep the majority form
    lowered = text.lower()
    for a, b in US_UK:
        ca, cb = _count(text, a), _count(text, b)
        if ca and cb and ca != cb:
            keep, drop = (a, b) if ca > cb else (b, a)
            mapping.append({"source": drop, "target": keep, "count": min(ca, cb),
                            "status": "planned", "origin": "majority_spelling"})

    # hyphen vs space variants of the same compound
    hyphen = Counter(re.findall(r"\b([a-z]{3,})[- ]([a-z]{3,})\b", lowered))
    for (w1, w2), _ in hyphen.items():
        joined = f"{w1}-{w2}"
        spaced = f"{w1} {w2}"
        cj = len(re.findall(rf"\b{re.escape(joined)}\b", lowered))
        cs = len(re.findall(rf"\b{re.escape(spaced)}\b", lowered))
        if cj and cs and cj != cs:
            keep, drop = (joined, spaced) if cj > cs else (spaced, joined)
            mapping.append({"source": drop, "target": keep, "count": min(cj, cs),
                            "status": "planned", "origin": "majority_hyphenation"})

    # acronym casing: "BERT" defined, "Bert" used
    for m in re.finditer(r"\(([A-Z]{2,6})\)", text):
        acr = m.group(1)
        variants = set(re.findall(rf"\b({acr[0]}{acr[1:].lower()})\b", text))
        for v in variants:
            if v != acr:
                mapping.append({"source": v, "target": acr, "count": _count(text, v),
                                "status": "planned", "origin": "acronym_case"})
    return {"mapping": mapping, "conflicts": conflicts}


def apply(text: str, mapping: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, str]], Dict[str, int]]:
    edits: List[Dict[str, str]] = []
    applied = 0
    for item in mapping:
        if item.get("status") not in ("planned",):
            continue
        new, n = _replace(text, item["source"], item["target"])
        if n:
            text = new
            applied += n
            item["applied_occurrences"] = item.get("applied_occurrences", 0) + n
            edits.append({"rule": "T01", "type": "terminology", "from": item["source"],
                          "to": item["target"],
                          "reason": f"{item['origin']}: keep one canonical form"})
    return text, edits, {"applied_occurrences": applied}


def report(mapping: List[Dict[str, Any]], conflicts: List[Dict[str, str]],
           text: str = "") -> Dict[str, Any]:
    acronyms = audit_acronyms(text)
    return {"terms": mapping, "conflicts": conflicts, "acronyms": acronyms,
            "summary": {"planned": sum(1 for m in mapping if m["status"] == "planned"),
                        "applied": sum(1 for m in mapping if m["status"] == "applied"),
                        "not_found": sum(1 for m in mapping if m["status"] == "not_found"),
                        "conflicts": len(conflicts),
                        "acronyms_defined": sum(1 for a in acronyms if a["status"] == "defined"),
                        "acronyms_used_before_definition": sum(
                            1 for a in acronyms if a["status"] == "used_before_definition")}}


DEFINED_ACRONYM = re.compile(
    r"\b([A-Z][A-Za-z0-9]*(?:[ -][A-Za-z0-9]+){0,6})\s*\(([A-Z]{2,8})\)")


def audit_acronyms(text: str) -> List[Dict[str, Any]]:
    """Report acronym first-use order; advisory only, never rewrites text."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for m in DEFINED_ACRONYM.finditer(text or ""):
        acr = m.group(2)
        if acr in seen:
            continue
        seen.add(acr)
        uses = [x.start() for x in re.finditer(rf"\b{re.escape(acr)}\b", text)]
        before = any(pos < m.start(2) for pos in uses)
        out.append({
            "acronym": acr,
            "definition": " ".join(m.group(1).split()),
            "definition_position": m.start(),
            "first_use_position": min(uses) if uses else m.start(2),
            "uses": len(uses),
            "status": "used_before_definition" if before else "defined",
        })
    return sorted(out, key=lambda a: a["definition_position"])
