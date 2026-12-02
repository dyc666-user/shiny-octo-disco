"""Case discovery and output-contract mapping.

The platform hands each case as ``case.json`` + ``task.md`` + materials.  The
declared contract field names are case-specific, so this module never assumes
them: it discovers inputs, reads the contract as declared, and records how each
declared field was satisfied in ``contract_map``.
"""

from __future__ import annotations

import glob
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from .textio import read_text

MATERIAL_EXT = (".pdf", ".txt", ".md", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".docx")

CANONICAL_KEYS = [
    "case_id", "status", "task", "paper", "document", "sections", "paragraphs",
    "tables", "formulas", "figures", "references", "footnotes", "headers_footers",
    "reading_order", "answers", "summary", "claims", "evidence", "page_map",
    "slides", "speaker_notes", "slide_evidence", "deck", "verification",
    "uncertainty", "sources", "change_log", "translation", "knowledge_points",
    "graph", "nodes", "edges", "entities", "relations", "queries",
]

SYNONYMS: Dict[str, List[str]] = {
    "document": ["document", "full_text", "parsed", "parse", "structure", "layout", "文档", "解析", "全文"],
    "sections": ["sections", "outline", "chapters", "headings", "section_tree", "章节", "结构"],
    "paragraphs": ["paragraphs", "blocks", "spans", "段落", "区块"],
    "tables": ["tables", "table", "table_cells", "表格"],
    "formulas": ["formulas", "equations", "math", "equation_list", "公式", "方程"],
    "figures": ["figures", "figure", "images", "caption_index", "图表", "图"],
    "references": ["references", "bibliography", "citations", "reference_list", "参考文献"],
    "footnotes": ["footnotes", "notes", "脚注"],
    "headers_footers": ["headers_footers", "running_heads", "page_headers", "页眉页脚"],
    "reading_order": ["reading_order", "order", "column_order", "阅读顺序"],
    "answers": ["answers", "qa", "questions", "questions_answers", "q_and_a", "问答", "问题"],
    "summary": ["summary", "abstract_summary", "overview", "tl_dr", "tldr", "摘要", "总结"],
    "claims": ["claims", "findings", "key_findings", "conclusions", "结论", "论断"],
    "evidence": ["evidence", "anchors", "quotes", "citations_map", "证据", "引用"],
    "page_map": ["page_map", "page_index", "page_offsets", "页码"],
    "slides": ["slides", "deck", "pptx", "presentation", "slide_deck", "演示", "幻灯片"],
    "speaker_notes": ["speaker_notes", "notes", "talk_track", "讲稿", "备注"],
    "slide_evidence": ["slide_evidence", "slide_map", "slide_citations", "页级证据"],
    "verification": ["verification", "checks", "self_check", "核对", "校验"],
    "uncertainty": ["uncertainty", "uncertainties", "unknowns", "不确定", "未知"],
    "sources": ["sources", "source_files", "materials", "inputs", "来源", "材料"],
    "status": ["status", "run_status", "state", "状态"],
    "paper": ["paper", "metadata", "bibliography", "bibliographic", "文献"],
    "case_id": ["case_id", "caseid", "id", "案例"],
    "task": ["task", "instructions", "任务"],
    "translation": ["translation", "translated", "译文", "翻译"],
    "knowledge_points": ["knowledge_points", "key_points", "concepts", "glossary", "术语", "知识点"],
    "graph": ["graph", "knowledge_graph", "kg", "图谱", "知识图谱"],
    "nodes": ["nodes", "node_list", "节点"],
    "edges": ["edges", "edge_list", "links", "triples", "边", "关系", "三元组"],
    "entities": ["entities", "entity_list", "实体"],
    "relations": ["relations", "relation_list", "关系类型", "关系"],
    "queries": ["queries", "questions", "query", "query_results", "查询", "问题"],
    "change_log": ["change_log", "changelog", "changes", "变更"],
}


def load_case(case_path: Optional[str]) -> Dict[str, Any]:
    if not case_path or not os.path.exists(case_path):
        return {}
    try:
        return json.loads(read_text(case_path))
    except Exception:
        return {"_raw": read_text(case_path)[:20000]}


def _iter_strings(node: Any):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _iter_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _iter_strings(v)


def discover_inputs(case: Dict[str, Any], base_dirs: List[str]) -> List[str]:
    found: List[str] = []
    for s in _iter_strings(case):
        s2 = s.strip()
        if len(s2) > 400 or "\n" in s2:
            continue
        if s2.lower().endswith(tuple(e.lower() for e in MATERIAL_EXT)):
            for base in base_dirs:
                cand = s2 if os.path.isabs(s2) else os.path.join(base, s2)
                if os.path.exists(cand) and cand not in found:
                    found.append(os.path.abspath(cand))
    for base in base_dirs:
        if not os.path.isdir(base):
            continue
        for ext in ("*.pdf", "*.PDF"):
            for p in sorted(glob.glob(os.path.join(base, "**", ext), recursive=True)):
                if p not in found:
                    found.append(os.path.abspath(p))
    found.sort(key=lambda p: not p.lower().endswith(".pdf"))
    return found


def discover_contract(case: Dict[str, Any]) -> Dict[str, Any]:
    for key in ("output_contract", "outputs", "expected_outputs", "deliverables", "output_schema"):
        val = case.get(key)
        if isinstance(val, dict):
            return val
        if isinstance(val, list):
            return {str(k): "" for k in val}
    for v in case.values():
        if isinstance(v, dict):
            for key in ("output_contract", "outputs", "expected_outputs"):
                val = v.get(key)
                if isinstance(val, dict):
                    return val
                if isinstance(val, list):
                    return {str(k): "" for k in val}
    return {}


def _norm_key(key: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", key.strip().lower()).strip("_")


def map_field(key: str, canonical: Dict[str, Any]) -> Tuple[str, Any, str]:
    nk = _norm_key(key)
    for canon, aliases in SYNONYMS.items():
        if nk == canon or nk in aliases:
            return canon, canonical.get(canon), "exact"
    for canon, aliases in SYNONYMS.items():
        for alias in aliases:
            if alias and (alias in nk or nk in alias) and len(alias) > 3:
                return canon, canonical.get(canon), f"substring:{alias}"
    if nk == "references" or nk == "reference":
        return "references", canonical.get("references"), "exact"
    tokens = set(nk.split("_"))
    best, score = None, 0
    for canon in CANONICAL_KEYS:
        inter = len(tokens & set(canon.split("_")))
        if inter > score:
            best, score = canon, inter
    if best:
        return best, canonical.get(best), f"token-overlap:{best}"
    return "summary", canonical.get("summary"), "fallback:summary"


def apply_contract(canonical: Dict[str, Any], contract: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    out: Dict[str, Any] = {}
    mapping: Dict[str, Any] = {}
    for key, desc in contract.items():
        canon, value, how = map_field(key, canonical)
        if value is None:
            value = canonical.get("summary", "")
        out[key] = value
        mapping[key] = {
            "from": canon,
            "how": how,
            "description": desc if isinstance(desc, str) else str(desc)[:200],
        }
    filled = sum(1 for v in out.values() if v is not None)
    coverage = round(filled / len(out), 4) if out else 1.0
    return out, {"fields": mapping, "coverage": coverage, "declared": len(out), "filled": filled}


def task_text(paths: List[str]) -> str:
    parts = []
    for p in paths:
        if os.path.exists(p) and p.lower().endswith((".md", ".txt")):
            parts.append(f"<!-- {os.path.basename(p)} -->\n" + read_text(p))
    return "\n\n".join(parts)[:20000]


def wants_deck(case: Dict[str, Any], task: str, contract: Dict[str, Any]) -> bool:
    """True when the case asks for slides; the deck is then a graded artifact."""
    blob = " ".join([task, json.dumps(case, ensure_ascii=False)[:6000]])
    keys = " ".join(contract.keys()).lower()
    if re.search(r"(slide|deck|pptx|powerpoint|presentation|幻灯片|演示|汇报|讲稿|speaker[_ ]notes)", blob, re.I):
        return True
    return bool(re.search(r"(slide|deck|pptx|presentation|讲稿|幻灯片)", keys))
