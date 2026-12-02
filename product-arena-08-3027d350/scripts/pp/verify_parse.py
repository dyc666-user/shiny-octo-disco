"""Parse verification: completeness accounting, integrity, order, formulas,
references, tables.  Every metric is recomputed from the geometry lines and
the assembled document, so a dropped line or a spliced paragraph shows up as a
number, not as an impression.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .hf import furniture_texts
from .textio import normalize_keep_case

REF_START = re.compile(r"^\s*(?:\[\s*\d{1,3}\s*\]|\d{1,3}\s*[.\)])\s*")
CITATION = re.compile(r"\[\s*(\d{1,3})(?:\s*[,–\-]\s*\d{1,3})*\s*\]")


def split_references(paragraphs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Split reference-section paragraphs into entries.

    Entries may begin mid-line when a paragraph joined two entries with a
    space, so an embedded ``[n]`` marker also starts a new entry.
    """
    entries: List[Dict[str, Any]] = []
    buf: Optional[Dict[str, Any]] = None
    for para in paragraphs:
        page = para.get("page")
        text = para.get("raw_text") or para.get("text") or ""
        # cut at embedded [n] markers that start a new entry; the first
        # author letter may be a non-ASCII letter (Łukasz, Émile, …)
        chunks: List[str] = []
        for raw in re.split(r"\n", text):
            parts = re.split(r"(?=\[\s*\d{1,3}\s*\]\s*(?:[^\W\d_]|[(\"']))", raw)
            chunks.extend(parts)
        for raw in chunks:
            line = re.sub(r"\s+", " ", raw).strip()
            if not line:
                continue
            if REF_START.match(line):
                if buf:
                    entries.append(buf)
                m = REF_START.match(line)
                label = re.sub(r"[\[\]\s\.\)]", "", m.group(0))
                buf = {"id": f"ref-{label}", "label": label, "text": line, "page": page}
            elif buf:
                buf["text"] += " " + line
            elif len(line) > 40:
                buf = {"id": f"ref-u{len(entries) + 1}", "label": "", "text": line, "page": page}
    if buf:
        entries.append(buf)
    for i, e in enumerate(entries, 1):
        e["index"] = i
        e["text"] = e["text"].strip()
    return entries


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _squash(text: str) -> str:
    """Whitespace- and hyphen-free normal form (line-end hyphenation must not decide matching)."""
    t = (text or "").lower()
    for dash in ("−", "–", "—"):
        t = t.replace(dash, "-")
    for lig, rep in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("ﬃ", "ffi"), ("ﬄ", "ffl")):
        t = t.replace(lig, rep)
    t = t.replace("\u00ad", "").replace("-", "")
    return re.sub(r"\s+", "", t)


def check(pages: List[Dict[str, Any]], layout: Dict[int, Dict[str, Any]],
          paragraphs: List[Dict[str, Any]], tables: List[Dict[str, Any]],
          figures: List[Dict[str, Any]], formulas: List[Dict[str, Any]],
          references: List[Dict[str, Any]], hf: Dict[str, Any],
          front_matter: Optional[List[str]] = None,
          headings: Optional[List[str]] = None,
          section_bodies: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    issues: List[Dict[str, Any]] = []

    # ---- 1. integrity: each paragraph is verbatim in its page text ----
    page_text_norm = {p["page"]: _norm(p.get("text") or "") for p in pages}
    bad_para = 0
    for para in paragraphs:
        t = _norm(para.get("text") or "")
        if not t:
            continue
        hay = page_text_norm.get(para.get("page"), "")
        probe = t[:120]
        if probe and probe not in hay:
            # paragraphs are joined across lines: try a looser probe
            words = t.split()
            probe2 = " ".join(words[:12])
            if probe2 and probe2 not in hay:
                bad_para += 1
                if bad_para <= 5:
                    issues.append({"severity": "error", "kind": "paragraph_not_in_page",
                                   "detail": f"{para.get('id')} p.{para.get('page')}: 首句未在页面文本中找到"})
    if bad_para:
        issues.append({"severity": "error", "kind": "paragraph_integrity",
                       "detail": f"{bad_para} 段未通过逐字一致性检查"})

    # ---- 2. completeness: every geometry line accounted for ----
    furniture = {_squash(x) for x in furniture_texts(hf)}
    accounted_kinds = ["body", "table", "figure", "formula", "reference",
                       "header_footer", "footnote", "front_matter", "heading"]
    front_set = {_squash(t) for t in (front_matter or []) if t}
    heading_set = {_squash(t) for t in (headings or []) if t}
    body_text_by_page: Dict[int, str] = {}
    for para in paragraphs:
        body_text_by_page[para.get("page") or 0] = \
            body_text_by_page.get(para.get("page") or 0, "") + _squash(para.get("text") or "")
    # section bodies keep short-section text that never became a paragraph
    for sb in section_bodies or []:
        body = _squash(sb.get("text") or "")
        for pno in range(int(sb.get("page_start") or 0), int(sb.get("page_end") or 0) + 1):
            body_text_by_page[pno] = body_text_by_page.get(pno, "") + body
    front_emails = [s for s in front_set if "@" in s]
    table_text_by_page: Dict[int, str] = {}
    for t in tables:
        cells = " ".join(str(c) for row in (t.get("cells") or []) for c in row)
        table_text_by_page[t.get("page") or 0] = \
            table_text_by_page.get(t.get("page") or 0, "") + _squash((t.get("caption") or "") + " " + cells)
    fig_text_by_page: Dict[int, str] = {}
    for f in figures:
        fig_text_by_page[f.get("page") or 0] = \
            fig_text_by_page.get(f.get("page") or 0, "") + _squash(f.get("caption") or "")
    formula_text_by_page: Dict[int, str] = {}
    for f in formulas:
        formula_text_by_page[f.get("page") or 0] = \
            formula_text_by_page.get(f.get("page") or 0, "") + _squash(f.get("text") or "")
    ref_text_by_page: Dict[int, str] = {}
    for r in references:
        ref_text_by_page[r.get("page") or 0] = \
            ref_text_by_page.get(r.get("page") or 0, "") + _squash(r.get("text") or "")
    foot_text_by_page: Dict[int, str] = {}
    for f in hf.get("footnotes") or []:
        foot_text_by_page[f.get("page") or 0] = \
            foot_text_by_page.get(f.get("page") or 0, "") + _squash(f.get("text") or "")

    per_page: List[Dict[str, Any]] = []
    total_chars = 0
    accounted_chars = 0
    unaccounted_samples: List[Dict[str, Any]] = []
    for pno in sorted(layout):
        geo = layout[pno]
        counts = {k: 0 for k in accounted_kinds + ["noise", "unaccounted"]}
        for ln in geo.get("lines", []):
            t = _squash(ln.get("text") or "")
            if not t:
                continue
            total_chars += len(t)
            kind = None
            if t in furniture:
                kind = "header_footer"
            elif t in front_set or any(e and e in t for e in front_emails):
                kind = "front_matter"
            elif t in heading_set:
                kind = "heading"
            elif t in foot_text_by_page.get(pno, ""):
                kind = "footnote"
            elif t in body_text_by_page.get(pno, ""):
                kind = "body"
            elif t in table_text_by_page.get(pno, ""):
                kind = "table"
            elif t in fig_text_by_page.get(pno, ""):
                kind = "figure"
            elif t in formula_text_by_page.get(pno, ""):
                kind = "formula"
            elif t in ref_text_by_page.get(pno, ""):
                kind = "reference"
            elif len(t) < 18 or re.fullmatch(r"[\W\d]+", t):
                kind = "noise"
            else:
                kind = "unaccounted"
                if len(unaccounted_samples) < 20:
                    unaccounted_samples.append({"page": pno, "text": (ln.get("text") or "")[:140]})
            counts[kind] += 1
            if kind != "unaccounted":
                accounted_chars += len(t)
        per_page.append({"page": pno, "lines": counts})
    coverage = round(accounted_chars / total_chars, 4) if total_chars else 1.0
    if unaccounted_samples:
        issues.append({"severity": "warn", "kind": "unaccounted_lines",
                       "detail": f"{len(unaccounted_samples)}+ 行未归类（示例见 unaccounted_samples）"})

    # ---- 3. reading order evidence ----
    modes: Dict[str, int] = {}
    for p in pages:
        modes[p.get("mode") or "default"] = modes.get(p.get("mode") or "default", 0) + 1
    col_pages = [p["page"] for p in pages if p.get("mode") == "columns"]

    # ---- 4. formulas: numbering monotonic, duplicates, flags ----
    nums = [f.get("number") for f in formulas if f.get("number")]
    seq_breaks = []
    seen_num = set()
    prev = 0.0
    for f in formulas:
        n = f.get("number")
        if not n:
            continue
        try:
            v = float(str(n).replace("-", "."))
        except ValueError:
            continue
        if n in seen_num:
            seq_breaks.append(f"duplicate number {n} p.{f.get('page')}")
        if v < prev:
            seq_breaks.append(f"number {n} after {prev} (p.{f.get('page')})")
        seen_num.add(n)
        prev = max(prev, v)
    if seq_breaks:
        issues.append({"severity": "warn", "kind": "formula_numbering",
                       "detail": "; ".join(seq_breaks[:6])})
    flagged = sum(1 for f in formulas if f.get("flags"))

    # ---- 5. references vs in-text citations ----
    # Only single-number brackets count: [256, 480] is a numeric range, not a
    # citation list.  Compare against the largest numeric reference label.
    ref_labels = [int(r["label"]) for r in references if str(r.get("label") or "").isdigit()]
    ref_bound = max(ref_labels) if ref_labels else len(references)
    max_cite = 0
    for para in paragraphs:
        if para.get("is_references"):
            continue
        for m in CITATION.finditer(para.get("text") or ""):
            inner = m.group(0).strip("[] ")
            if re.search(r"[,–-]", inner):
                continue
            max_cite = max(max_cite, int(m.group(1)))
    missing_labels = [n for n in range(1, ref_bound + 1) if ref_labels and n not in set(ref_labels)]
    if missing_labels:
        issues.append({"severity": "warn", "kind": "reference_label_gaps",
                       "detail": f"参考文献编号缺失：{missing_labels[:10]}（可能并入相邻条目）"})
    if references and max_cite > ref_bound:
        issues.append({"severity": "warn", "kind": "dangling_citations",
                       "detail": f"正文最大单号引用 [{max_cite}] 超过参考文献最大编号 {ref_bound}"})

    # ---- 6. tables accounting ----
    tbl_rows = 0
    tbl_cells = 0
    tbl_empty = 0
    low_conf = 0
    for t in tables:
        for row in t.get("cells") or []:
            tbl_rows += 1
            for c in row:
                tbl_cells += 1
                if not str(c).strip():
                        tbl_empty += 1
        if t.get("confidence") == "low":
            low_conf += 1
    if low_conf:
        issues.append({"severity": "warn", "kind": "low_confidence_tables",
                       "detail": f"{low_conf} 张表置信度 low，建议人工复核"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "integrity": {"paragraphs": len(paragraphs), "not_in_page": bad_para},
        "completeness": {
            "coverage": coverage,
            "total_line_chars": total_chars,
            "accounted_line_chars": accounted_chars,
            "per_page": per_page,
            "unaccounted_samples": unaccounted_samples,
        },
        "reading_order": {
            "modes": modes,
            "column_pages": col_pages,
            "note": "columns=按左栏再右栏重建阅读顺序；layout/default=poppler 顺序；ocr=文字识别",
        },
        "formulas": {"count": len(formulas), "numbered": len(nums),
                     "numbering_breaks": seq_breaks, "fidelity_flagged": flagged},
        "references": {"entries": len(references), "max_intext_citation": max_cite,
                       "max_label": ref_bound, "missing_labels": missing_labels},
        "tables": {"count": len(tables), "rows": tbl_rows, "cells": tbl_cells,
                   "empty_cells": tbl_empty, "low_confidence": low_conf},
        "figures": {"count": len(figures)},
        "errors": errors,
        "warnings": sum(1 for i in issues if i["severity"] == "warn"),
        "issues": issues[:200],
    }
