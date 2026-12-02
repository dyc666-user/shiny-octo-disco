"""Assemble the document model and the graded result.

Everything here is extractive: a claim only exists if a sentence on a named page
carries it.  The model keeps three parallel views of the same parse -- human
markdown, machine JSON, and an evidence ledger -- so a reviewer can move from a
bullet in the deck back to a page and a quote without re-reading the paper.
"""

from __future__ import annotations

import csv
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from . import digest as digest_mod
from . import formulas as formula_mod
from . import segment
from . import tables as table_mod
from .textio import normalize_keep_case, read_text
from .verify import check_numbers, page_index, verify_anchor

STOP = set("""a an the of and or in on for to with by from as at is are was were be been being this that these those
we our it its their they them which what how why when where than then such can could may might not no more most
""".split())

CJK = re.compile(r"[\u4e00-\u9fff]")
DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _sentence_split(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?。！？；;])\s+", _norm(text))
    return [p.strip() for p in parts if len(p.strip()) > 25]


def _find_bbox(layout_page: Dict[str, Any], text: str) -> Optional[Dict[str, float]]:
    needle = _norm(text)[:50]
    if not needle:
        return None
    for ln in layout_page.get("lines", []):
        if _norm(ln.get("text", "")).startswith(needle[:25]):
            return {"x": ln.get("x"), "y": ln.get("y"), "x2": ln.get("x2"),
                    "y2": round(ln.get("y", 0) + ln.get("h", 0), 1)}
    return None


def _page_text(pages: List[Dict[str, Any]], page: int) -> str:
    for p in pages:
        if p["page"] == page:
            return p["text"]
    return ""


def paper_metadata(pages: List[Dict[str, Any]], title: str, pdf_path: str) -> Dict[str, Any]:
    first = pages[0]["text"].replace("\r", "") if pages else ""
    lines = [l.strip() for l in first.split("\n") if l.strip()]
    authors: List[str] = []
    affiliations: List[str] = []
    venue = None
    arxiv = None
    boiler = re.compile(
        r"(provided proper attribution|hereby grants|reproduce the tables|scholarly works|"
        r"copyright|©|all rights reserved|under review|preprint|arxiv:)", re.I)
    affil = re.compile(r"(University|Institute|Department|Laborator|College|Academy|Research|"
                       r"Google|Microsoft|Meta|IBM|DeepMind|大学|学院|研究所|实验室)", re.I)
    name_re = re.compile(r"^(?:[A-Z]\.|[A-Z][A-Za-z.\-'’]+)(?:\s+(?:[A-Z]\.|[A-Z][A-Za-z.\-'’]+)){1,4}$")
    tindex = next((i for i, l in enumerate(lines) if _norm(l) == _norm(title)), 0)
    m = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})(v\d+)?", first, re.I)
    if m:
        arxiv = m.group(1)
    for ln in lines[tindex + 1: tindex + 45]:
        if re.match(r"^(abstract|摘要)\b", ln, re.I):
            break
        if boiler.search(ln) or EMAIL.search(ln) or re.search(r"\d{4}", ln):
            m = re.match(r"arXiv:\s*(\d{4}\.\d{4,5})", ln, re.I)
            if m:
                arxiv = m.group(1)
            continue
        if affil.search(ln) and len(ln) < 160:
            affiliations.append(_norm(ln))
            continue
        cleaned = re.sub(r"[∗*†‡§¶#]", "", ln).strip(" ,;")
        parts = [p.strip() for p in re.split(r",| and ", cleaned) if p.strip()]
        if len(parts) >= 2 and all(name_re.match(p) for p in parts) and len(cleaned) < 220:
            authors.extend(parts)
            continue
        if name_re.match(cleaned) and len(cleaned) <= 70:
            authors.append(cleaned)
            continue
        if venue is None and re.search(
            r"(Proceedings|Conference|Journal|NeurIPS|NIPS|CVPR|ICCV|ICML|ICLR|ACL|EMNLP|AAAI|Preprint)", ln, re.I):
            venue = _norm(ln)[:200]
    doi = DOI.search(first[:6000]) or (DOI.search("\n".join(p["text"][:400] for p in pages[:2])) if pages else None)
    if venue is None and arxiv:
        venue = f"arXiv:{arxiv}"
    return {
        "title": _norm(title),
        "authors": list(dict.fromkeys(authors))[:12],
        "affiliations": list(dict.fromkeys(affiliations))[:6],
        "doi": doi.group(0) if doi else None,
        "arxiv": arxiv,
        "venue": venue,
        "pages": len(pages),
        "source_file": os.path.basename(pdf_path),
    }


def running_heads(pages: List[Dict[str, Any]], layout: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Lines repeated in the top/bottom band of several pages are running heads."""
    if not layout:
        return []
    counter: Dict[str, List[int]] = {}
    for pno, g in layout.items():
        h = g.get("height") or 1
        for ln in g.get("lines", []):
            if ln["y"] < h * 0.08 or ln["y"] > h * 0.92:
                key = re.sub(r"\d+", "#", _norm(ln.get("text", "")).lower())
                if len(key) < 6:
                    continue
                counter.setdefault(key, []).append(pno)
    out = []
    for key, pgs in counter.items():
        if len(set(pgs)) >= 3:
            out.append({"text": key, "pages": sorted(set(pgs))[:20], "kind": "running_head_or_footer"})
    return out


def build_sections(full_sections: List[Dict[str, Any]], layout: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    layout = layout or {}
    out = []
    for s in full_sections:
        paras = []
        for p in s.get("paragraphs", []):
            quote = _norm(p["text"])
            bbox = _find_bbox(layout.get(p["page"], {}), quote) if layout else None
            paras.append({
                "id": p["id"],
                "page": p["page"],
                "line": p.get("line"),
                "line_end": p.get("line_end"),
                "text": quote,
                "chars": p.get("chars", len(quote)),
                "bbox": bbox,
            })
        out.append({
            "id": s["id"],
            "level": s["level"],
            "number": s.get("number"),
            "title": s["title"],
            "page_start": s["page_start"],
            "page_end": s["page_end"],
            "chars": s["chars"],
            "is_references": s.get("is_references", False),
            "paragraphs": paras,
            "excerpt": _norm(s.get("text", ""))[:400],
        })
    return out


def parse_references(sections: List[Dict[str, Any]]) -> Dict[str, Any]:
    ref = next((s for s in sections if s["is_references"]), None)
    if not ref:
        return {"count": 0, "items": [], "page_start": None, "note": "no reference section detected"}
    text = " \n".join(p["text"] for p in ref["paragraphs"])
    items: List[Dict[str, Any]] = []
    for m in re.finditer(r"(?:^|\s)\[(\d{1,3})\]\s*(.{20,600}?)(?=\s\[\d{1,3}\]|$)", text):
        items.append({"n": int(m.group(1)), "text": _norm(m.group(2))[:400]})
    if not items:
        for m in re.finditer(r"(?:^|\n)\s*(\d{1,3})\.\s+(.{20,600}?)(?=\n\s*\d{1,3}\.\s|$)", text):
            items.append({"n": int(m.group(1)), "text": _norm(m.group(2))[:400]})
    return {"count": len(items), "items": items[:200], "page_start": ref["page_start"],
            "page_end": ref["page_end"]}


def extract_questions(task: str, case: Dict[str, Any]) -> List[str]:
    qs: List[str] = []
    for key in ("questions", "question", "asks", "queries"):
        val = case.get(key)
        if isinstance(val, str):
            qs.append(val)
        elif isinstance(val, list):
            qs.extend(str(v) for v in val if isinstance(v, (str, int)))
    if not qs and task:
        for line in task.split("\n"):
            s = line.strip()
            m = re.match(r"^(?:[-*]|\d+[.)、])\s+(.{8,300})$", s)
            if m and (m.group(1).endswith(("?", "？")) or re.search(r"(什么|如何|为什么|多少|哪|是否|请|compare|what|how|why|which)", m.group(1), re.I)):
                qs.append(m.group(1).strip())
    seen, uniq = set(), []
    for q in qs:
        k = _norm(q).lower()
        if k and k not in seen:
            seen.add(k)
            uniq.append(q)
    return uniq[:12]


def _tokens(text: str) -> set:
    if CJK.search(text):
        chars = set(re.findall(r"[\u4e00-\u9fff]{2}", text))
        return chars | {w.lower() for w in re.findall(r"[A-Za-z]{3,}", text) if w.lower() not in STOP}
    return {w.lower() for w in re.findall(r"[A-Za-z]{3,}", text) if w.lower() not in STOP}


def answer_questions(questions: List[str], sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    pool: List[Dict[str, Any]] = []
    for s in sections:
        if s["is_references"]:
            continue
        weight = 1.0
        if re.search(r"(abstract|摘要|introduction|引言)", s["title"], re.I):
            weight = 1.25
        if re.search(r"(result|结果|conclusion|结论|discussion|讨论)", s["title"], re.I):
            weight = 1.2
        for p in s["paragraphs"]:
            for sent in _sentence_split(p["text"]):
                pool.append({"sentence": sent, "page": p["page"], "section": s["id"],
                             "section_title": s["title"], "weight": weight})
    out = []
    for q in questions:
        qt = _tokens(q)
        wants_number = bool(re.search(r"(多少|几个|比例|分数|准确率|how (many|much)|number|score|percentage|accuracy|BLEU|%)", q, re.I))
        wants_limit = bool(re.search(r"(limitation|限制|局限|不足|drawback|future work|cost|代价|成本)", q, re.I))
        wants_method = bool(re.search(r"(architecture|method|approach|how does|如何|方法|结构|机制)", q, re.I))
        best, best_score = None, -1.0
        limit_pool = pool
        if wants_limit:
            cued = [c for c in pool if re.search(
                r"(limitation|future work|we plan|we do not|however|only|restrict|"
                r"局限|限制|不足|未来)", c["sentence"], re.I)]
            if cued:
                limit_pool = cued
        for cand in limit_pool:
            st = _tokens(cand["sentence"])
            if not st:
                continue
            overlap = len(qt & st) / (len(qt) + 1e-6)
            score = overlap * cand["weight"]
            if wants_number and re.search(r"\d", cand["sentence"]):
                score += 0.25
            if wants_limit:
                if re.search(r"(limitation|future work|we plan|we do not|however|only|restrict|cost|expensive|"
                             r"局限|限制|不足|未来)", cand["sentence"], re.I):
                    score += 0.3
                if re.search(r"(conclusion|discussion|结论|讨论)", cand["section_title"], re.I):
                    score += 0.1
            if wants_method and re.search(r"(architecture|model|method|approach|结构|方法)", cand["section_title"], re.I):
                score += 0.15
            if score > best_score:
                best, best_score = cand, score
        if best is None or best_score <= 0:
            opening = next((c for c in pool if re.search(r"(abstract|摘要)", c["section_title"], re.I)), None)
            if opening is None and pool:
                opening = pool[0]
            if opening is not None:
                out.append({"question": q, "answer": opening["sentence"], "page": opening["page"],
                            "quote": opening["sentence"][:300], "section": opening["section"],
                            "section_title": opening["section_title"], "confidence": "low",
                            "method": "fallback: abstract opening; question terms were not found verbatim",
                            "verified": None})
                continue
            out.append({"question": q, "answer": None, "page": None, "quote": None,
                        "confidence": "none", "note": "no sentence in the text layer matched the question"})
            continue
        conf = "low"
        if best_score >= 0.55:
            conf = "medium"
        if best_score >= 0.8 and best["weight"] >= 1.2:
            conf = "medium-high"
        out.append({
            "question": q,
            "answer": best["sentence"],
            "page": best["page"],
            "quote": best["sentence"][:300],
            "section": best["section"],
            "section_title": best["section_title"],
            "confidence": conf,
            "method": "extractive sentence selection by question-term overlap; verify or rewrite in the editor step",
        })
    return out


def build_evidence(sections: List[Dict[str, Any]], tables: List[Dict[str, Any]],
                   equations: List[Dict[str, Any]], pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ev: List[Dict[str, Any]] = []
    for s in sections:
        if s["is_references"] or not s["paragraphs"]:
            continue
        for p in s["paragraphs"][:6]:
            q = p["text"][:220]
            ev.append({
                "eid": f"E{len(ev) + 1}",
                "page": p["page"],
                "quote": q,
                "bbox": p["bbox"],
                "role": "section_paragraph",
                "ref": p["id"],
                "section": s["id"],
            })
    for t in tables:
        ev.append({"eid": f"E{len(ev) + 1}", "page": t["page"], "quote": t["caption"],
                   "bbox": t["bbox"], "role": "table_caption", "ref": t["id"]})
    for e in equations:
        ev.append({"eid": f"E{len(ev) + 1}", "page": e["page"], "quote": e["text"][:220],
                   "bbox": e["bbox"], "role": "equation", "ref": e["id"]})
    return ev


def verify_evidence(evidence: List[Dict[str, Any]], pages: List[Dict[str, Any]]) -> Dict[str, Any]:
    index = page_index(pages)
    unverified = []
    checked = 0
    for item in evidence:
        checked += 1
        res = verify_anchor({"page": item["page"], "quote": item["quote"]}, index)
        ok = res.get("status") in ("verified", "repaired")
        item["verified"] = ok
        item["verify_mode"] = res.get("how") or res.get("status")
        if not ok:
            unverified.append({"eid": item["eid"], "page": item["page"], "quote": item["quote"][:120]})
    return {"checked": checked, "unverified": len(unverified), "failures": unverified[:20]}


def build_document(pages: List[Dict[str, Any]], sections: List[Dict[str, Any]],
                   tables: List[Dict[str, Any]], equations: List[Dict[str, Any]],
                   figures: List[Dict[str, Any]], layout: Optional[Dict[str, Any]],
                   heads: List[Dict[str, Any]]) -> Dict[str, Any]:
    page_entries = []
    for p in pages:
        page_entries.append({
            "page": p["page"],
            "chars": p["chars"],
            "mode": p["mode"],
            "columns": p.get("columns", 1),
            "ocr": p.get("ocr", False),
            "warnings": p.get("warnings", []),
            "text": p["text"],
        })
    return {
        "page_count": len(pages),
        "pages": page_entries,
        "sections": [{"id": s["id"], "level": s["level"], "number": s["number"], "title": s["title"],
                      "page_start": s["page_start"], "page_end": s["page_end"], "chars": s["chars"],
                      "paragraphs": len(s["paragraphs"])} for s in sections],
        "tables": len(tables),
        "equations": len(equations),
        "figures": len(figures),
        "running_heads": heads,
        "reading_order": [{"page": p["page"], "mode": p["mode"], "columns": p.get("columns", 1)} for p in pages],
        "layout_available": bool(layout),
    }


def build_figures(captions: List[Dict[str, Any]], pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for c in captions:
        if re.match(r"^(table|表)", c["label"], re.I):
            continue
        out.append({
            "id": f"F{len(out) + 1}",
            "label": c["label"],
            "page": c["page"],
            "line": c["line"],
            "caption": c["caption"],
            "bbox": None,
            "note": "caption anchored; graphic region not segmented in this build",
        })
    return out


def build_markdown(result: Dict[str, Any]) -> str:
    lines = [f"# {result['paper'].get('title') or 'Untitled'}", ""]
    p = result["paper"]
    if p.get("authors"):
        lines.append("Authors: " + "; ".join(p["authors"]))
    if p.get("venue"):
        lines.append("Venue: " + p["venue"])
    lines += ["", f"Status: **{result['status']}**", ""]
    lines.append("## Sections")
    for s in result["sections"]:
        lines.append(f"- {s['id']} L{s['level']} {s['title']} (p.{s['page_start']}–{s['page_end']}, {s['chars']} chars)")
    if result["tables"]:
        lines += ["", "## Tables"]
        for t in result["tables"]:
            lines.append(f"### {t['label']} (p.{t['page']}, confidence {t['confidence']})")
            lines.append(t["caption"])
            lines.append("")
            lines.append(t["markdown"])
            lines.append("")
    if result["formulas"]:
        lines += ["## Equations"]
        for e in result["formulas"][:40]:
            num = f" ({e['number']})" if e["number"] else ""
            lines.append(f"- p.{e['page']}{num}: `{e['text'][:160]}`")
    if result["answers"]:
        lines += ["", "## Answers"]
        for a in result["answers"]:
            lines.append(f"**Q:** {a['question']}")
            lines.append(f"**A:** {a.get('answer') or '未在文中找到'}")
            if a.get("page"):
                lines.append(f"> p.{a['page']}: {a.get('quote','')[:220]}")
            lines.append("")
    return "\n".join(lines)
