"""Translation quality checks.

Everything here is mechanical and explainable: coverage of segment ids, survival
of protected spans, glossary compliance, language/length sanity, and a negation
heuristic that only ever asks for human review.  Nothing is scored as "fluent";
the report says what can be verified and what cannot.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

from . import glossary as gl
from . import protect

CJK = re.compile(r"[\u3400-\u9fff]")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z\-']+")
MARKER = re.compile(r"⟦T\d+⟧")


def cjk_ratio(text: str) -> float:
    t = re.sub(r"\s+", "", text or "")
    if not t:
        return 0.0
    return len(CJK.findall(t)) / len(t)


def check(segments: List[Dict[str, Any]], translations: List[Dict[str, Any]],
          locked: List[Dict[str, str]], target_lang: str = "zh") -> Dict[str, Any]:
    by_id: Dict[str, Dict[str, Any]] = {}
    duplicates: List[str] = []
    for t in translations:
        tid = str(t.get("id") or "")
        if not tid:
            continue
        if tid in by_id:
            duplicates.append(tid)
            continue
        by_id[tid] = t

    seg_ids = {s["id"] for s in segments}
    missing_ids = sorted(seg_ids - set(by_id))
    extra_ids = sorted(set(by_id) - seg_ids)

    issues: List[Dict[str, Any]] = []
    per: List[Dict[str, Any]] = []
    translated = 0
    placeholder_fail = 0
    glossary_fail = 0
    number_fail = 0
    citation_fail = 0
    term_occurrences = 0
    term_missing = 0

    for seg in segments:
        t = by_id.get(seg["id"])
        row: Dict[str, Any] = {"id": seg["id"], "page": seg["page"], "section": seg["section_title"]}
        if not t or not str(t.get("zh") or "").strip():
            row["status"] = "missing"
            per.append(row)
            continue
        zh_raw = str(t["zh"]).strip()
        if zh_raw.upper().startswith("UNTRANSLATED") or zh_raw == seg["source"]:
            row["status"] = "untranslated"
            per.append(row)
            continue
        translated += 1
        zh, token_report = protect.unmask(zh_raw, seg["tokens"])
        row["status"] = "ok"

        if not token_report["ok"]:
            placeholder_fail += 1
            row["placeholder"] = token_report
            issues.append({"id": seg["id"], "page": seg["page"], "kind": "placeholder",
                           "severity": "error",
                           "detail": f"missing={token_report['missing']} duplicated={token_report['duplicated']}"})
        if MARKER.search(zh):
            issues.append({"id": seg["id"], "page": seg["page"], "kind": "placeholder_left",
                           "severity": "error", "detail": "译文残留 ⟦Tn⟧ 标记"})

        src_tokens = {t2["kind"] for t2 in seg["tokens"]}
        for kind, counter in (("number", "number"), ("citation", "citation")):
            if kind in src_tokens:
                a = protect.signature(seg["source"], kind)
                b = protect.signature(zh, kind)
                if a != b:
                    if kind == "number":
                        number_fail += 1
                    else:
                        citation_fail += 1
                    row[kind] = {"source": a[:12], "target": b[:12]}
                    issues.append({"id": seg["id"], "page": seg["page"], "kind": f"{kind}_mismatch",
                                   "severity": "error",
                                   "detail": f"source={a[:6]} target={b[:6]}"})

        g = gl.enforce(seg["source"], zh, locked)
        row["glossary"] = g
        term_occurrences += len(g["terms_in_source"])
        term_missing += len(g["missing"])
        if g["missing"]:
            glossary_fail += 1
            issues.append({"id": seg["id"], "page": seg["page"], "kind": "glossary",
                           "severity": "error",
                           "detail": "; ".join(f"{m['term']}→{m['zh']}" for m in g["missing"][:6])})

        ratio = cjk_ratio(zh)
        row["cjk_ratio"] = round(ratio, 3)
        if target_lang == "zh" and ratio < 0.25 and len(zh) > 20:
            issues.append({"id": seg["id"], "page": seg["page"], "kind": "not_chinese",
                           "severity": "warn", "detail": f"CJK 占比 {ratio:.2f}"})

        src_neg = protect.negation_cues(seg["source"], "en")
        zh_neg = protect.negation_cues(zh, "zh")
        if src_neg and not zh_neg:
            issues.append({"id": seg["id"], "page": seg["page"], "kind": "negation",
                           "severity": "review", "detail": "原文有否定，译文未见否定词"})
        if src_neg and zh_neg and zh_neg > src_neg * 2 + 1:
            issues.append({"id": seg["id"], "page": seg["page"], "kind": "negation",
                           "severity": "review", "detail": f"否定词数量异常 原文 {src_neg} / 译文 {zh_neg}"})
        per.append(row)

    n = len(segments)
    return {
        "segments": n,
        "translated": translated,
        "coverage": round(translated / n, 3) if n else 0.0,
        "missing_ids": missing_ids[:50],
        "missing_count": len(missing_ids),
        "extra_ids": extra_ids[:50],
        "duplicate_ids": duplicates[:50],
        "placeholder_fail": placeholder_fail,
        "number_fail": number_fail,
        "citation_fail": citation_fail,
        "glossary_fail_segments": glossary_fail,
        "glossary_term_occurrences": term_occurrences,
        "glossary_term_missing": term_missing,
        "glossary_compliance": round(1 - term_missing / term_occurrences, 3) if term_occurrences else None,
        "errors": len([i for i in issues if i["severity"] == "error"]),
        "warnings": len([i for i in issues if i["severity"] == "warn"]),
        "review": len([i for i in issues if i["severity"] == "review"]),
        "issues": issues[:200],
        "per_segment": per,
    }
