"""Assemble the structured document and all deliverables.

Outputs: document.json (full structured parse), full_text.md (reading order,
page markers), tables.md, formulas.md, references.md, qa_report.json,
result.json (contract-mapped), optional editable DOCX and report deck.
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional

from . import verify_parse
from .textio import write_json, write_text

FIG_RE = re.compile(r"^(?:Figure|Fig\.?)\s*(\d+)[:.．、]\s*(.+)$")
AFFIL = re.compile(r"(university|institute|institut|college|department|dept\.|laboratory|lab\.|labs\b|"
                   r"academy|school|center|centre|hospital|research|corporation|corp\.|inc\.|ltd\.|gmbh|"
                   r"公司|大学|研究所|学院|研究院)", re.I)
EMAIL = re.compile(r"[@a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")


def _squash_local(text: str) -> str:
    t = (text or "").lower()
    for dash in ("−", "–", "—"):
        t = t.replace(dash, "-")
    return re.sub(r"[\s\-­]+", "", t)


def _join_continuations(lines: List[Dict[str, Any]], idx: int, x_band: float = 90.0,
                        max_extra: int = 3) -> str:
    """Join caption continuation lines: same column band, increasing y,
    stop when the accumulated text ends with a sentence period."""
    out = [lines[idx]["text"]]
    x0 = lines[idx].get("x", 0)
    y_prev = lines[idx].get("y", 0)
    for j in range(idx + 1, min(len(lines), idx + 1 + max_extra)):
        ln = lines[j]
        if not (ln.get("text") or "").strip():
            break
        if abs(ln.get("x", 0) - x0) > x_band:
            break
        if ln.get("y", 0) < y_prev:
            break
        if FIG_RE.match(ln["text"].strip()) or re.match(r"^(Table|表)\s*\d", ln["text"].strip()):
            break
        out.append(ln["text"])
        y_prev = ln.get("y", y_prev)
        if out[-2].rstrip().endswith((".", "。", ":", "：")):
            break
    return " ".join(s.strip() for s in out).strip()


def find_figures(pages: List[Dict[str, Any]],
                 layout: Optional[Dict[int, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Figure captions from geometry lines when available (keeps the full
    line including the 'Figure N.' prefix and joins continuation lines)."""
    out: List[Dict[str, Any]] = []
    seen = set()
    if layout:
        for pno in sorted(layout):
            lines = layout[pno].get("lines") or []
            for i, ln in enumerate(lines):
                m = FIG_RE.match((ln.get("text") or "").strip())
                if not m:
                    continue
                label = m.group(1)
                if (pno, label) in seen:
                    continue
                seen.add((pno, label))
                full = _join_continuations(lines, i)
                out.append({"id": f"F{label}", "page": pno,
                            "bbox": {"x": ln.get("x"), "y": ln.get("y"),
                                     "x2": ln.get("x2"), "y2": (ln.get("y") or 0) + (ln.get("h") or 0)},
                            "caption": full, "kind": "figure_caption"})
        return out
    for p in pages:
        for i, raw in enumerate((p.get("text") or "").split("\n")):
            m = FIG_RE.match(raw.strip())
            if not m:
                continue
            label, cap = m.group(1), m.group(0).strip()
            if len(cap) < 12 or (p["page"], label) in seen:
                continue
            seen.add((p["page"], label))
            out.append({"id": f"F{label}", "page": p["page"], "line": i + 1,
                        "caption": cap, "kind": "figure_caption"})
    return out


def extend_table_captions(tables: List[Dict[str, Any]],
                          layout: Dict[int, Dict[str, Any]]) -> None:
    """Join caption continuation lines onto stored table captions (in place)."""
    for t in tables:
        cap = t.get("caption") or ""
        if not cap or cap.rstrip().endswith((".", "。", ":", "：")):
            continue
        pno = t.get("page")
        lines = (layout.get(pno) or {}).get("lines") or []
        probe = _squash_local(cap)[:40]
        for i, ln in enumerate(lines):
            if probe and _squash_local(ln.get("text") or "").startswith(probe[:24]):
                t["caption"] = _join_continuations(lines, i)
                break


_NAME_PART = re.compile(r"^[^\W\d_][\w\-]*\.?(?:\s+[^\W\d_∗*†‡§¶][\w\-*.†‡∗§¶]*\.?){0,3}$")


def guess_authors(pages: List[Dict[str, Any]], title: str,
                  furniture: Optional[set] = None) -> Dict[str, Any]:
    """First-page heuristics for authors/affiliations. Marked heuristic.

    Only the zone above the first heading (Abstract / 摘要 / 1 …) is scanned,
    and detected running heads are excluded.
    """
    if not pages:
        return {"authors": [], "affiliations": [], "emails": [], "basis": "no pages"}
    lines = [re.sub(r"\s+", " ", l).strip() for l in (pages[0].get("text") or "").split("\n")[:40]]
    lines = [l for l in lines if l]
    zone: List[str] = []
    for l in lines:
        if re.match(r"^(abstract|摘要)\s*$", l, re.I) or re.match(r"^\d+(\.\d+)*\s+\S", l):
            break
        zone.append(l)
    furn = {re.sub(r"\s+", " ", (t or "").strip().lower()) for t in (furniture or set())}
    emails = sorted({e for l in zone for e in EMAIL.findall(l)})
    affils = [l for l in zone if AFFIL.search(l) and len(l) < 160][:6]
    authors: List[str] = []
    tnorm = re.sub(r"\s+", " ", (title or "").strip().lower())
    for l in zone:
        low = l.lower()
        if low in furn:
            continue
        if tnorm and (low in tnorm or tnorm in low):
            continue
        if EMAIL.search(l) or AFFIL.search(l):
            continue
        if not (3 <= len(l) <= 140) or l.endswith("."):
            continue
        if re.search(r"\b(abstract|keywords|index terms|arxiv|conference|journal|vol\.|pp\.|doi|preprint|copyright)\b", l, re.I):
            continue
        parts = re.split(r",|;|\s+and\s+", l)
        parts = [p.strip() for p in parts if p.strip()]
        if parts and all(_NAME_PART.match(p) for p in parts):
            authors.append(l)
        if len(authors) >= 2:
            break
    return {"authors": authors, "affiliations": affils, "emails": emails,
            "basis": "first-page heuristic; verify before citing"}


def render_full_text(doc: Dict[str, Any]) -> str:
    lines = [f"# {doc['meta'].get('title') or '未命名文档'}\n"]
    au = doc["meta"].get("authors") or []
    if au:
        lines.append(f"作者（启发式）：{'、'.join(au)}\n")
    lines.append(f"- 源文件：`{doc['meta'].get('source_file')}`（{doc['meta'].get('pages')} 页）")
    lines.append(f"- 阅读顺序：{doc['reading_order']['note']}\n")
    lines.append("> 段落按版面阅读顺序排列；`[p.N]` 为页面标记，`§` 为章节。页眉页脚与脚注单列在文末，未混入正文。\n")
    if doc.get("abstract"):
        lines.append("## 摘要\n")
        lines.append(doc["abstract"]["text"] + "\n")
    for sec in doc["sections"]:
        num = f"{sec['number']} " if sec.get("number") else ""
        lines.append(f"## §{sec['id']} {num}{sec['title']}（p.{sec['page_start']}–{sec['page_end']}）\n")
        for para in sec.get("paragraphs") or []:
            lines.append(f"[p.{para['page']}] {para['text']}\n")
    if doc.get("headers_footers", {}).get("headers") or doc.get("headers_footers", {}).get("footers"):
        lines.append("## 页眉页脚（已从正文分离）\n")
        for row in doc["headers_footers"]["headers"] + doc["headers_footers"]["footers"]:
            lines.append(f"- {row['text']}（{row['basis']}）")
        lines.append("")
    if doc.get("footnotes"):
        lines.append("## 脚注候选\n")
        for f in doc["footnotes"][:30]:
            lines.append(f"- [p.{f['page']}] {f['text']}")
        lines.append("")
    return "\n".join(lines)


def render_tables_md(tables: List[Dict[str, Any]]) -> str:
    lines = ["# 表格（结构化）\n"]
    for t in tables:
        lines.append(f"## {t.get('label') or t['id']} · p.{t.get('page')} · 置信度 {t.get('confidence')}")
        lines.append(f"题注：{t.get('caption') or '—'}\n")
        cells = t.get("cells") or []
        if cells:
            head = cells[0]
            lines.append("| " + " | ".join(str(c) for c in head) + " |")
            lines.append("|" + "---|" * len(head))
            for row in cells[1:24]:
                lines.append("| " + " | ".join(str(c) for c in row) + " |")
        if t.get("limits"):
            lines.append(f"\n限制：{t['limits']}")
        lines.append("")
    return "\n".join(lines)


def render_formulas_md(formulas: List[Dict[str, Any]]) -> str:
    lines = ["# 公式清单（文本层逐字，不做 LaTeX 转换）\n"]
    for f in formulas:
        num = f"（编号 {f['number']}）" if f.get("number") else "（无编号）"
        flag = f" ⚠ {'; '.join(f['flags'])}" if f.get("flags") else ""
        lines.append(f"- [{f['id']} · p.{f['page']}]{num} `{f['text']}`{flag}")
    return "\n".join(lines)


def render_references_md(references: List[Dict[str, Any]]) -> str:
    lines = ["# 参考文献\n"]
    for r in references:
        label = f"[{r['label']}]" if r.get("label") else f"({r['index']})"
        lines.append(f"- {label} {r['text']}（p.{r['page']}）")
    return "\n".join(lines)


def assemble(case: Dict[str, Any], ctx: Dict[str, Any], doc_parts: Dict[str, Any],
             out_dir: str, contract_spec: Dict[str, Any], apply_contract,
             make_docx: bool = True, deck_builder=None) -> Dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    meta = doc_parts["meta"]
    sections = doc_parts["sections"]
    paragraphs = [p for s in sections for p in (s.get("paragraphs") or [])]
    tables = doc_parts["tables"]
    figures = doc_parts["figures"]
    formulas = doc_parts["formulas"]
    references = doc_parts["references"]
    hf = doc_parts["headers_footers"]
    pages = doc_parts["pages"]
    layout = doc_parts["layout"]

    front_matter = [meta.get("title") or ""] + list(meta.get("authors") or []) \
        + list(meta.get("affiliations") or []) + list(meta.get("emails") or [])
    heading_texts: List[str] = []
    for s in sections:
        if s.get("number"):
            heading_texts.append(f"{s['number']} {s['title']}")
            heading_texts.append(f"{s['number']}. {s['title']}")
        heading_texts.append(s["title"])
    section_bodies = [{"page_start": s.get("page_start"), "page_end": s.get("page_end"),
                       "text": s.get("text") or ""} for s in sections]
    qa = verify_parse.check(pages, layout, paragraphs, tables, figures, formulas,
                            references, hf, front_matter=front_matter,
                            headings=heading_texts, section_bodies=section_bodies)

    abstract = None
    for s in sections:
        if re.match(r"^(abstract|摘要)$", (s.get("title") or "").strip().lower()):
            abstract = {"text": s.get("text") or "", "page": s.get("page_start"),
                        "basis": f"section {s['id']} titled '{s['title']}'"}
            break

    reading_modes = {}
    for p in pages:
        reading_modes[p.get("mode") or "default"] = reading_modes.get(p.get("mode") or "default", 0) + 1
    reading_order = {
        "modes": reading_modes,
        "column_pages": qa["reading_order"]["column_pages"],
        "note": "columns 页按左栏→右栏重建；其余为 poppler 文本层顺序；每段带页码与行号可回查",
    }

    doc_sections = []
    for s in sections:
        row = {k: v for k, v in s.items() if k != "text"}
        row["text"] = s.get("text") or ""
        doc_sections.append(row)

    document = {
        "meta": meta,
        "abstract": abstract,
        "sections": doc_sections,
        "paragraphs_index": [{"id": p["id"], "page": p["page"], "line": p.get("line"),
                              "section": p.get("section")} for p in paragraphs],
        "tables": tables,
        "figures": figures,
        "formulas": formulas,
        "references": references,
        "headers_footers": hf,
        "footnotes": hf.get("footnotes") or [],
        "reading_order": reading_order,
        "page_map": qa["completeness"]["per_page"],
        "rejected_headings": doc_parts.get("rejected_headings") or [],
    }

    write_json(os.path.join(out_dir, "document.json"), document)
    write_text(os.path.join(out_dir, "full_text.md"), render_full_text(document))
    write_text(os.path.join(out_dir, "tables.md"), render_tables_md(tables))
    write_text(os.path.join(out_dir, "formulas.md"), render_formulas_md(formulas))
    write_text(os.path.join(out_dir, "references.md"), render_references_md(references))
    write_json(os.path.join(out_dir, "qa_report.json"), qa)

    uncertainty: List[str] = list(ctx.get("warnings") or [])
    if qa["completeness"]["unaccounted_samples"]:
        uncertainty.append(f"{len(qa['completeness']['unaccounted_samples'])}+ 行无法归类（见 qa_report.completeness.unaccounted_samples）")
    if qa["formulas"]["fidelity_flagged"]:
        uncertainty.append(f"{qa['formulas']['fidelity_flagged']} 条公式带符号保真标记，需人工抽查")
    if qa["tables"]["low_confidence"]:
        uncertainty.append(f"{qa['tables']['low_confidence']} 张表置信度 low（合并单元格为近似）")
    if meta.get("authors_basis"):
        uncertainty.append("作者与单位为首页启发式识别，引用前需人工确认")
    ocr_pages = [p["page"] for p in pages if p.get("ocr")]
    if ocr_pages:
        uncertainty.append(f"以下页使用 OCR，字符误差可能存在：{ocr_pages[:10]}")

    status = "success"
    if qa["errors"]:
        status = "partial"
    if qa["completeness"]["coverage"] < 0.9:
        status = "partial"
        uncertainty.append(f"行归类覆盖率 {qa['completeness']['coverage']:.1%} 低于 90%")
    if ctx.get("degraded") and status == "success":
        status = "partial"
        uncertainty.append("部分页面几乎无可提取文本且 OCR 后端不可用（tesseract 缺失），"
                           "这些页面的内容未恢复")

    result: Dict[str, Any] = {
        "case_id": ctx.get("case_id") or "unknown",
        "status": status,
        "task": ctx.get("task") or "",
        "document": {
            "page_count": meta.get("pages"),
            "title": meta.get("title"),
            "authors": meta.get("authors") or [],
            "affiliations": meta.get("affiliations") or [],
            "abstract": abstract,
            "sections": [{"id": s["id"], "level": s.get("level"), "number": s.get("number"),
                          "title": s["title"], "page_start": s["page_start"],
                          "page_end": s["page_end"], "paragraphs": len(s.get("paragraphs") or [])}
                         for s in sections],
            "document_json": "document.json",
            "full_text_md": "full_text.md",
        },
        "sections": [{"id": s["id"], "level": s.get("level"), "number": s.get("number"),
                      "title": s["title"], "page_start": s["page_start"], "page_end": s["page_end"],
                      "heading_line": s.get("heading_line"), "heading_ratio": s.get("heading_ratio"),
                      "basis": "numbering+typography evidence, rejected headings listed in document.json.rejected"}
                     for s in sections],
        "paragraphs": [{"id": p["id"], "page": p["page"], "line": p.get("line"),
                        "chars": p.get("chars"), "text": p.get("text")} for p in paragraphs],
        "tables": tables,
        "figures": figures,
        "formulas": formulas,
        "references": references,
        "headers_footers": hf,
        "footnotes": hf.get("footnotes") or [],
        "reading_order": reading_order,
        "page_map": qa["completeness"]["per_page"],
        "verification": {
            "line_coverage": qa["completeness"]["coverage"],
            "paragraph_integrity_fail": qa["integrity"]["not_in_page"],
            "formula_numbering_breaks": len(qa["formulas"]["numbering_breaks"]),
            "references_entries": qa["references"]["entries"],
            "errors": qa["errors"], "warnings": qa["warnings"],
        },
        "qa": qa,
        "evidence": {
            "note": "每个段落/表格/公式/题注均带页码与行号或 bbox；行级归类账见 qa.completeness.per_page",
            "geometry_backend": (ctx.get("extract_meta") or {}).get("backend"),
        },
        "uncertainty": uncertainty,
        "sources": ctx.get("sources") or [],
        "change_log": ctx.get("change_log") or [],
    }
    if deck_builder is not None:
        view = {"case_id": result["case_id"], "meta": meta, "qa": qa, "sections": sections,
                "tables": tables, "figures": figures, "formulas": formulas,
                "references": references, "reading_order": reading_order,
                "headers_footers": hf, "pages": pages,
                "uncertainty": uncertainty, "sources": result["sources"]}
        built = deck_builder(view, out_dir)
        result["slides"] = built

    if make_docx:
        try:
            from . import docx_lite
            d = docx_lite.Docx()
            d.para(meta.get("title") or "未命名文档", "Title", bold=True, size=44)
            d.para(f"结构化全文（阅读顺序）· {meta.get('pages')} 页 · 行归类覆盖率 "
                   f"{qa['completeness']['coverage']:.0%}", "Meta")
            for sec in sections:
                num = f"{sec['number']} " if sec.get("number") else ""
                d.heading(f"{num}{sec['title']}（§{sec['id']} · p.{sec['page_start']}）", 1)
                for para in (sec.get("paragraphs") or []):
                    d.para(f"[p.{para['page']}] {para['text']}", "Normal", size=21)
            docx_path = os.path.join(out_dir, "parsed_document.docx")
            d.save(docx_path)
            result["document"]["docx"] = {"status": "written", "docx": "parsed_document.docx",
                                          "bytes": os.path.getsize(docx_path)}
        except Exception as exc:
            result["document"]["docx"] = {"status": "failed", "reason": str(exc)[:200]}
            uncertainty.append(f"DOCX 生成失败：{str(exc)[:120]}")
            result["uncertainty"] = uncertainty

    mapped, cmap = apply_contract(result, contract_spec)
    for key, value in mapped.items():
        if value in (None, "", [], {}) and key in result and result[key] not in (None, "", [], {}):
            continue
        result[key] = value
    result["contract_map"] = cmap
    write_json(os.path.join(out_dir, "result.json"), result)
    return result
