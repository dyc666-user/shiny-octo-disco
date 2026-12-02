"""Structured reading notes: paper card, section notes, knowledge points, anchors.

Notes are extractive on purpose.  Every field and every key point is a verbatim
sentence from a known page, so a reader can jump back and check it.  Fields the
paper does not report are marked ``not reported`` instead of being filled in.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .textio import normalize_keep_case, sentence_split

CUE_QUESTION = re.compile(r"\b(we (?:propose|present|study|investigate|address|introduce|describe)|this (?:paper|work)|our (?:goal|aim)|research question)\b", re.I)
CUE_METHOD = re.compile(r"\b(we (?:train|use|apply|adopt|build|design|segment|extract|construct|introduce|propose|fine-tune)|model architecture|architecture|algorithm|framework|method)\b", re.I)
CUE_RESULT = re.compile(r"\b(achiev|improv|outperform|reach|obtain|report|score|reduce|increase|surpass)\w*\b", re.I)
CUE_LIMIT = re.compile(r"\b(limitation|future work|however|only|restricted|remain|cannot|not (?:yet|able)|drawback|do not (?:transfer|generalize)|small|synthetic)\b", re.I)
CUE_DATA = re.compile(r"\b(datasets?|corpus|corpora|benchmarks?)\b", re.I)
CUE_CONDITION = re.compile(r"\b(learning rate|batch size|epochs?|optimizer|dropout|warmup|label smoothing|beam size)\b", re.I)
CUE_CONTRIB = re.compile(r"\b(we (?:contribute|propose|introduce)|our contributions?)\b", re.I)
METRIC = re.compile(r"\b(BLEU|accuracy|F1|perplexity|mAP|IoU|error rate|top-1|top-5|ROUGE|METEOR|precision|recall|coverage|success rate|pass@\d+)\b", re.I)
NUMBER = re.compile(r"\d")
DEFINITION = re.compile(r"^(?:the\s+)?([A-Z][A-Za-z0-9\- ]{1,50}?)\s+(?:is|are|refers to|denotes|means)\s+(.{20,240})$")
ACRONYM = re.compile(r"\b([A-Za-z][A-Za-z\-]*(?:\s+[A-Za-z][A-Za-z\-]*){0,4})\s*\(([A-Z]{2,6})\)")

STOP_SECTION = re.compile(r"^(abstract|references|bibliography|acknowledg|appendix)", re.I)


def sentence_pool(sections: List[Dict[str, Any]], include_abstract: bool = False) -> List[Dict[str, Any]]:
    pool: List[Dict[str, Any]] = []
    for sec in sections:
        title = sec.get("title") or ""
        if STOP_SECTION.match(title) and not (include_abstract and re.match(r"^abstract", title, re.I)):
            continue
        for para in sec.get("paragraphs", []):
            for s in sentence_split(para.get("text") or ""):
                text = normalize_keep_case(s).strip()
                if len(text) < 30:
                    continue
                # cross-page fragments start mid-sentence; captions are handled as objects
                if text[:1].islower() or re.match(r"^(?:Table|Figure|Fig\.?)\s*\d+\s*[:.．、]", text):
                    continue
                # table regions and caption footnotes leak in as pseudo-paragraphs
                if "†" in text or "|" in text or text.count("/") >= 2:
                    continue
                digits = len(re.findall(r"\d", text))
                if digits >= 4 and digits / max(len(text), 1) > 0.08:
                    continue
                pool.append({
                    "text": text,
                    "page": int(para.get("page") or sec.get("page_start") or 1),
                    "section": sec["id"],
                    "section_title": sec.get("title") or "",
                    "para": para.get("id"),
                    "level": sec.get("level"),
                })
    return pool


def _score(item: Dict[str, Any], cues: List[re.Pattern], need_number: bool = False) -> int:
    text = item["text"]
    base = sum(3 for cue in cues if cue.search(text))
    if not base:
        return 0
    score = base
    if need_number and NUMBER.search(text):
        score += 4
        if METRIC.search(text) or "%" in text:
            score += 3
    if METRIC.search(text):
        score += 2
    if 60 <= len(text) <= 320:
        score += 1
    if item["section_title"].lower().startswith(("abstract", "introduction", "conclusion")):
        score += 1
    return score


def _entry(field: str, item: Dict[str, Any], why: str) -> Dict[str, Any]:
    return {
        "field": field,
        "text": item["text"],
        "page": item["page"],
        "section": item["section"],
        "section_title": item["section_title"],
        "para": item["para"],
        "why": why,
    }


def _best(pool: List[Dict[str, Any]], cues: List[re.Pattern], field: str, why: str,
          need_number: bool = False, used: Optional[set] = None) -> Optional[Dict[str, Any]]:
    ranked = sorted(pool, key=lambda it: -_score(it, cues, need_number))
    for item in ranked:
        if used is not None and item["text"] in used:
            continue
        if _score(item, cues, need_number) <= 0:
            continue
        if used is not None:
            used.add(item["text"])
        return _entry(field, item, why)
    return None


def build_card(sections: List[Dict[str, Any]], pool: List[Dict[str, Any]]) -> Dict[str, Any]:
    used: set = set()
    card: Dict[str, Any] = {}
    specs = [
        ("research_question", [CUE_QUESTION], "研究问题", "cue: we propose/study/this paper", False),
        ("contributions", [CUE_CONTRIB], "主要贡献", "cue: contribution", False),
        ("data", [CUE_DATA], "数据与评测集", "cue: dataset/benchmark", False),
        ("method", [CUE_METHOD], "方法与模型", "cue: we train/model/algorithm", False),
        ("conditions", [CUE_CONDITION], "训练与实验条件", "cue: hyperparameter/GPU/time", False),
        ("findings", [CUE_RESULT], "主要发现", "cue: improve/achieve + number", True),
        ("metrics", [METRIC], "指标", "cue: metric name", False),
    ]
    method_pool = [it for it in pool
                   if re.search(r"(method|approach|architecture|model|framework|方法|模型|架构)", it["section_title"], re.I)]
    data_pool = [it for it in pool
                 if CUE_DATA.search(it["text"]) and re.search(r"\bwe (?:train|trained|evaluate|evaluated|use|used|experiment|assess)\b", it["text"], re.I)]
    for key, cues, label, why, need_num in specs:
        source = method_pool if key == "method" and method_pool else pool
        if key == "data" and data_pool:
            source = data_pool
        if key == "method":
            source = [it for it in source if not re.search(r"\btable\b", it["text"], re.I)]
        entry = _best(source, cues, key, why, need_num, used)
        if entry is None and key == "method" and source is not pool:
            entry = _best(pool, cues, key, why, need_num, used)
        card[key] = {"label": label, "entry": entry}

    metrics: List[str] = []
    metric_pages: List[int] = []
    for item in pool:
        for m in METRIC.finditer(item["text"]):
            name = m.group(1)
            key = name.lower()
            if key in {x.lower() for x in metrics}:
                continue
            metrics.append(name)
            metric_pages.append(item["page"])
    metrics = metrics[:8]
    card["metrics"] = {"label": "指标", "values": metrics, "pages": metric_pages,
                       "entry": None}

    if not card["contributions"].get("entry"):
        alt = _best(pool, [CUE_QUESTION], "contributions", "cue: we propose (second sentence)", False, used)
        if alt:
            card["contributions"]["entry"] = alt

    limits = _limitations(sections, pool, used)
    card["limitations"] = {"label": "局限与前提", "entries": limits}
    def _reported(v: Any) -> bool:
        return isinstance(v, dict) and bool(v.get("entry") or v.get("values"))

    fields = [k for k in card if k != "limitations"]
    card["reported_fields"] = [k for k in fields if _reported(card[k])]
    card["missing_fields"] = [k for k in fields if not _reported(card[k])]
    return card


def _limitations(sections: List[Dict[str, Any]], pool: List[Dict[str, Any]], used: set) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for item in pool:
        if len(out) >= 3:
            break
        title = item["section_title"].lower()
        if re.search(r"(limitation|discussion|future work|局限|讨论)", title):
            if item["text"] in used:
                continue
            used.add(item["text"])
            out.append(_entry("limitations", item, "section: limitations/discussion"))
    for item in pool:
        if len(out) >= 3:
            break
        if item["text"] in used:
            continue
        title = item["section_title"].lower()
        if re.search(r"(conclusion|结论)", title) and CUE_LIMIT.search(item["text"]):
            used.add(item["text"])
            out.append(_entry("limitations", item, "section: conclusion"))
    if not out:
        for item in pool:
            if CUE_LIMIT.search(item["text"]) and re.search(r"\blimitation|\bfuture work", item["text"], re.I):
                used.add(item["text"])
                out.append(_entry("limitations", item, "cue: limitation/future work"))
                break
    return out


def build_section_notes(sections: List[Dict[str, Any]], pool: List[Dict[str, Any]],
                        tables: List[Dict[str, Any]], figures: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for sec in sections:
        if STOP_SECTION.match(sec.get("title") or ""):
            continue
        items = [it for it in pool if it["section"] == sec["id"]]
        if not items:
            continue
        purpose = items[0]
        ranked = sorted(items, key=lambda it: -_score(it, [CUE_RESULT, CUE_METHOD, CUE_CONDITION], True))
        key_points = []
        for it in ranked:
            if it["text"] == purpose["text"]:
                continue
            key_points.append(_entry("key_point", it, "top sentence by cue/number score"))
            if len(key_points) >= 3:
                break
        in_range = [t for t in tables if sec["page_start"] <= int(t.get("page") or 0) <= sec["page_end"]]
        figs = [f for f in figures if sec["page_start"] <= int(f.get("page") or 0) <= sec["page_end"]]
        out.append({
            "id": sec["id"], "title": sec.get("title") or "",
            "level": sec.get("level"), "page_start": sec["page_start"], "page_end": sec["page_end"],
            "paragraphs": len(sec.get("paragraphs") or []), "chars": sec.get("chars"),
            "purpose": _entry("purpose", purpose, "first sentence of the section"),
            "key_points": key_points,
            "tables": [t.get("label") or t.get("id") for t in in_range],
            "figures": [f.get("label") or f.get("id") for f in figs],
        })
    return out


def build_knowledge(pool: List[Dict[str, Any]], limit: int = 24) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set = set()

    def add(concept: str, item: Dict[str, Any], kind: str, definition: str) -> None:
        key = re.sub(r"[^a-z0-9]+", "", concept.lower())
        if not key or key in seen:
            return
        seen.add(key)
        out.append({
            "id": f"K{len(out) + 1}", "concept": concept.strip(),
            "definition": definition.strip(), "kind": kind,
            "page": item["page"], "section": item["section"], "para": item["para"],
        })

    for item in pool:
        text = item["text"]
        m = DEFINITION.match(text)
        if m and not re.match(r"^(it|this|that|there|they|we)\b", m.group(1), re.I):
            add(m.group(1), item, "definition", text)
        for m2 in ACRONYM.finditer(text):
            expansion, acr = m2.group(1), m2.group(2)
            if len(expansion.split()) >= 2:
                add(acr, item, "acronym", f"{expansion} ({acr})")
        if len(out) >= limit:
            break
    return out[:limit]


def entries_of(card: Dict[str, Any], section_notes: List[Dict[str, Any]],
               knowledge: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for key, val in card.items():
        if not isinstance(val, dict):
            continue
        if val.get("entry"):
            out.append(val["entry"])
        for e in val.get("entries") or []:
            out.append(e)
    for sec in section_notes:
        out.append(sec["purpose"])
        out.extend(sec["key_points"])
    for k in knowledge:
        out.append({"field": "knowledge", "text": k["definition"], "page": k["page"],
                    "section": k["section"], "section_title": "", "para": k["para"],
                    "why": k["kind"]})
    return out


def build_evidence(entries: List[Dict[str, Any]], pages_index: Dict[int, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    from .verify import verify_anchor

    evidence: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    for i, e in enumerate(entries, 1):
        res = verify_anchor({"page": e["page"], "quote": e["text"]}, pages_index)
        row = {
            "eid": f"E{i}", "page": e["page"], "quote": e["text"][:300],
            "role": e.get("field"), "ref": e.get("para"),
            "section": e.get("section"), "section_title": e.get("section_title"),
            "verified": res.get("status") == "verified",
            "verify_mode": res.get("how") or res.get("reason"),
        }
        evidence.append(row)
        if not row["verified"]:
            failures.append(row)
    stats = {
        "checked": len(evidence),
        "unverified": len(failures),
        "failures": failures[:20],
        "by_role": {role: sum(1 for e in evidence if e["role"] == role)
                    for role in sorted({e["role"] for e in evidence})},
    }
    return evidence, stats


def uncertainty(card: Dict[str, Any], verification: Dict[str, Any],
                tables: List[Dict[str, Any]], pages: int, extras: List[str]) -> List[str]:
    out = list(extras)
    for key in card.get("missing_fields") or []:
        label = (card.get(key) or {}).get("label", key)
        out.append(f"{label}：原文未明确报告，未填写")
    if not (card.get("limitations") or {}).get("entries"):
        out.append("局限与前提：未找到作者明示的局限段落，需人工确认")
    if verification.get("unverified"):
        out.append(f"{verification['unverified']} 条引文未通过逐字校验，见 verification.failures")
    if tables:
        low = [t.get("label") for t in tables if t.get("confidence") == "low"]
        if low:
            out.append(f"低置信表格：{', '.join(str(x) for x in low[:5])}")
    return out
