"""Assemble bilingual deliverables: Markdown, DOCX, glossaries, QA and result.json."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import docx_lite, glossary as gl, protect, qa as qa_mod, segments as seg_mod
from .textio import normalize, write_json

CJK = re.compile(r"[\u3400-\u9fff]")


def translation_map(translations: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for t in translations:
        tid = str(t.get("id") or "")
        if tid and tid not in out:
            out[tid] = {**t, "zh": seg_mod.translation_zh(t)}
    return out


def _target(seg: Dict[str, Any], tmap: Dict[str, Dict[str, Any]]) -> Tuple[str, str]:
    """Return (displayed target, status)."""
    t = tmap.get(seg["id"])
    if not t or not str(t.get("zh") or "").strip():
        return "", "missing"
    zh = str(t["zh"]).strip()
    if zh.upper().startswith("UNTRANSLATED"):
        return "", "untranslated"
    restored, _ = protect.unmask(zh, seg["tokens"])
    return restored, "ok"


def _segment_detail(seg: Dict[str, Any], translation: Dict[str, Any], displayed: str) -> Dict[str, Any]:
    """Build auditable source sentences, target alignment and translation rationale."""
    source_sentences = [
        {"id": s["id"], "text": protect.unmask(s.get("text") or "", seg.get("tokens") or [])[0]}
        for s in (seg.get("sentences") or [])
    ]
    raw_pairs, _ = qa_mod.sentence_alignment(seg, translation or {})
    pairs = [
        {"source_sentence_id": p["source_sentence_id"],
         "zh": protect.unmask(p.get("zh") or "", seg.get("tokens") or [])[0]}
        for p in raw_pairs
    ]
    expected = len(source_sentences)
    return {
        "source_sentences": source_sentences,
        "sentence_alignment": pairs,
        "alignment_status": "complete" if expected and len(pairs) == expected else ("partial" if pairs else "not_provided"),
        "translation_basis": str((translation or {}).get("rationale") or (translation or {}).get("notes") or ""),
        "translation_uncertainty": (translation or {}).get("uncertainty") or [],
    }


def _terms_line(seg: Dict[str, Any], locked: List[Dict[str, str]]) -> str:
    hits = [t for t in locked if gl._occurrences(seg["source"], t["term"])]
    # drop a term when a longer term already covers it (machine translation vs translation)
    hits.sort(key=lambda t: -len(t["term"]))
    kept: List[Dict[str, str]] = []
    for t in hits:
        if any(t["term"].lower() in k["term"].lower() for k in kept):
            continue
        kept.append(t)
    return "；".join(f"{t['term']}→{t['zh']}" for t in kept[:6])


def render_markdown(ctx: Dict[str, Any], segments: List[Dict[str, Any]],
                    tmap: Dict[str, Dict[str, Any]], glossary_rows: List[Dict[str, Any]],
                    locked: List[Dict[str, str]], qa: Dict[str, Any]) -> str:
    paper = ctx.get("paper") or {}
    lines: List[str] = []
    lines.append(f"# {paper.get('title') or '未命名论文'}：双语对照译稿\n")
    lines.append(f"- 源文件：`{paper.get('source_file', '')}`（{paper.get('pages', 0)} 页）")
    lines.append(f"- 段落：{qa['segments']} 段，已译 {qa['translated']} 段，覆盖率 {qa['coverage']:.0%}")
    if qa.get("glossary_compliance") is not None:
        lines.append(f"- 术语一致率：{qa['glossary_compliance']:.0%}（锁定 {len(locked)} 条）")
    lines.append(f"- 占位符失败 {qa['placeholder_fail']} 段；数字不一致 {qa['number_fail']} 段；引用不一致 {qa['citation_fail']} 段")
    lines.append("\n> 每段先原文、后译文；段号与页码可回查。未译段落标为 `[未译]`，不省略。\n")

    if locked:
        lines.append("## 术语表（锁定）\n")
        lines.append("| 原文 | 译名 | 出现次数 |")
        lines.append("|---|---|---|")
        for g in glossary_rows:
            if str(g.get("status")) in ("locked", "confirmed") and g.get("zh"):
                lines.append(f"| {g['term']} | {g['zh']} | {g.get('count', '')} |")
        lines.append("")

    current = None
    for seg in segments:
        if seg.get("kind") not in (None, "paragraph"):
            continue
        if seg["section"] != current:
            current = seg["section"]
            lines.append(f"## {seg['section_title']}（{seg['section']} · p.{seg['page']}）\n")
        target, status = _target(seg, tmap)
        lines.append(f"**[{seg['id']} · p.{seg['page']}]**")
        lines.append(f"> {seg['source']}\n")
        if status == "ok":
            lines.append(f"{target}\n")
        else:
            lines.append("[未译]\n")
        terms = _terms_line(seg, locked)
        if terms:
            lines.append(f"<sub>术语：{terms}</sub>")
        detail = _segment_detail(seg, tmap.get(seg["id"]) or {}, target)
        lines.append(f"<sub>句级对齐：{len(detail['sentence_alignment'])}/{len(detail['source_sentences'])}；"
                     f"页码：{seg['page']}–{seg.get('page_end', seg['page'])}</sub>")
        if detail["translation_basis"]:
            lines.append(f"<sub>译法依据：{detail['translation_basis']}</sub>")
        if detail["translation_uncertainty"]:
            lines.append(f"<sub>译法不确定项：{detail['translation_uncertainty']}</sub>")
        lines.append("")

    others = [s for s in segments if s.get("kind") in ("table_caption", "table_row", "figure_caption")]
    if others:
        lines.append("## 图表题注与表头\n")
        for seg in others:
            target, status = _target(seg, tmap)
            lines.append(f"**[{seg['id']} · p.{seg['page']}]**  ")
            lines.append(f"原文：{seg['source']}  ")
            lines.append(f"译文：{target if status == 'ok' else '[未译]'}  ")
            detail = _segment_detail(seg, tmap.get(seg["id"]) or {}, target)
            lines.append(f"句级对齐：{len(detail['sentence_alignment'])}/{len(detail['source_sentences'])}；"
                         f"译法依据：{detail['translation_basis'] or '未提供'}\n")
    return "\n".join(lines)


def render_docx(path: str, ctx: Dict[str, Any], segments: List[Dict[str, Any]],
                tmap: Dict[str, Dict[str, Any]], glossary_rows: List[Dict[str, Any]],
                locked: List[Dict[str, str]], qa: Dict[str, Any],
                tables: List[Dict[str, Any]]) -> str:
    paper = ctx.get("paper") or {}
    d = docx_lite.Docx()
    d.para(paper.get("title") or "未命名论文", "Title", bold=True, size=44)
    d.para("双语对照译稿（原文 → 中文）", "Meta")
    meta = [f"源文件：{paper.get('source_file', '')}",
            f"页数：{paper.get('pages', 0)}",
            f"段落：{qa['segments']}（已译 {qa['translated']}，覆盖率 {qa['coverage']:.0%}）"]
    if qa.get("glossary_compliance") is not None:
        meta.append(f"术语一致率：{qa['glossary_compliance']:.0%}")
    d.para("　|　".join(meta), "Meta")

    d.heading("使用说明", 1)
    d.para("每段先给出原文（灰底），再给出译文；段号 [S2-P1] 与页码与原文一一对应。"
           "未译段落保留 [未译] 标记，不省略；数字、引用、公式与图表编号由占位符保护，译文中保持原样。", "Normal")

    if locked:
        d.heading("术语表（锁定）", 1)
        rows = [["原文", "译名", "出现次数", "状态"]]
        for g in glossary_rows:
            if g.get("zh"):
                rows.append([str(g["term"]), str(g["zh"]), str(g.get("count", "")), str(g.get("status", ""))])
        d.table(rows[:61], widths=[3200, 2600, 1600, 1600])

    current = None
    for seg in segments:
        if seg.get("kind") not in (None, "paragraph"):
            continue
        if seg["section"] != current:
            current = seg["section"]
            d.heading(f"{seg['section_title']}（{seg['section']} · p.{seg['page']}）", 1)
        target, status = _target(seg, tmap)
        terms = _terms_line(seg, locked)
        detail = _segment_detail(seg, tmap.get(seg["id"]) or {}, target)
        meta_line = (f"[{seg['id']} · p.{seg['page']}–{seg.get('page_end', seg['page'])}]"
                     f"　句级对齐：{len(detail['sentence_alignment'])}/{len(detail['source_sentences'])}"
                     + (f"　术语：{terms}" if terms else ""))
        d.para(meta_line, "Meta")
        d.para(seg["source"], "Source", italic=False, color="4A4A4A", size=19)
        d.para(target if status == "ok" else "[未译]", "Target", size=22)
        if detail["translation_basis"]:
            d.para(f"译法依据：{detail['translation_basis']}", "Meta")
        if detail["translation_uncertainty"]:
            d.para(f"译法不确定项：{detail['translation_uncertainty']}", "Meta")

    if tables:
        d.page_break()
        d.heading("表格与题注（双语）", 1)
        for t in tables:
            cells = t.get("cells") or []
            if not cells:
                continue
            d.para(f"{t.get('label', t['id'])} · p.{t.get('page', '')} · {t.get('confidence', '')}", "Meta")
            head_seg = f"{t['id']}-HEAD"
            head_tr = tmap.get(head_seg, {}).get("zh", "")
            head_cells = [c for c in (head_tr.split("|") if head_tr else [])]
            rows = []
            for ri, row in enumerate(cells):
                if ri == 0 and len(head_cells) == len(row):
                    rows.append([c.strip() for c in head_cells])
                else:
                    rows.append([str(c) for c in row])
            d.table(rows[:24], widths=[int(9200 / max(1, len(rows[0])))] * len(rows[0]))
            d.para("", "Normal")

    d.save(path)
    return path


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def assemble(ctx: Dict[str, Any], segments: List[Dict[str, Any]], translations: List[Dict[str, Any]],
             glossary_rows: List[Dict[str, Any]], locked: List[Dict[str, str]],
             out_dir: str, task: str, contract: Dict[str, Any], apply_contract,
             make_docx: bool = True, renderer=None, deck_builder=None) -> Dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    tmap = translation_map(translations)
    report = qa_mod.check(segments, translations, locked)

    md = render_markdown(ctx, segments, tmap, glossary_rows, locked, report)
    md_path = os.path.join(out_dir, "bilingual.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(md)

    gl.write_csv(os.path.join(out_dir, "glossary.csv"), glossary_rows)

    rows = []
    for seg in segments:
        target, status = _target(seg, tmap)
        detail = _segment_detail(seg, tmap.get(seg["id"]) or {}, target)
        rows.append({
            "id": seg["id"], "kind": seg.get("kind") or "paragraph",
            "parent": seg.get("parent"),
            "page": seg["page"], "page_end": seg.get("page_end", seg["page"]),
            "section": seg["section_title"],
            "source": seg["source"], "translation": target,
            "status": status,
            "terms": [f"{t['term']}→{t['zh']}" for t in locked if gl._occurrences(seg["source"], t["term"])],
            **detail,
        })
    seg_path = os.path.join(out_dir, "segments.json")
    write_json(seg_path, rows)

    docx_info: Dict[str, Any] = {"status": "skipped"}
    if make_docx:
        docx_path = os.path.join(out_dir, "bilingual.docx")
        render_docx(docx_path, ctx, segments, tmap, glossary_rows, locked, report, ctx.get("tables") or [])
        docx_info = {"status": "written", "docx": "bilingual.docx", "bytes": os.path.getsize(docx_path)}
        if renderer is not None:
            rendered = renderer(docx_path, out_dir)
            docx_info.update(rendered)

    issues = report.get("issues") or []
    uncertainty: List[str] = list(ctx.get("uncertainty") or [])
    if report["missing_count"]:
        uncertainty.append(f"{report['missing_count']} 段未提供译文（见 result.json.translation.missing_ids）")
    if report["placeholder_fail"]:
        uncertainty.append(f"{report['placeholder_fail']} 段占位符未完整回填，数字/引用可能失真")
    if report.get("glossary_compliance") is not None and report["glossary_compliance"] < 1:
        uncertainty.append(f"术语一致率 {report['glossary_compliance']:.0%}，未达标段落已列出")
    if report["review"]:
        uncertainty.append(f"{report['review']} 处否定/限定/逻辑关系需要人工复核（heuristic，不作结论）")
    if report["translated"] and report.get("alignment_coverage", 0) < 1:
        uncertainty.append(f"句级对齐覆盖率 {report.get('alignment_coverage', 0):.0%}，未对齐段落需补充 sentence_zh")
    if report["translated"] and report.get("rationale_coverage", 0) < 1:
        uncertainty.append(f"译法依据覆盖率 {report.get('rationale_coverage', 0):.0%}，未说明段落需补充 rationale")
    if docx_info.get("status") not in ("ok", "written"):
        uncertainty.append(f"DOCX 渲染预览不可用：{docx_info.get('reason', docx_info.get('status'))}")

    status = "success"
    if report["coverage"] < 1 or report["errors"]:
        status = "partial"
    if report["translated"] == 0:
        status = "blocked"

    deck_info: Dict[str, Any] = {}
    if deck_builder is not None:
        view = {
            "case_id": ctx["case_id"], "paper": ctx.get("paper"),
            "translation": {"segments": report["segments"], "translated": report["translated"],
                            "coverage": report["coverage"]},
            "qa": {k: v for k, v in report.items() if k != "per_segment"},
            "glossary": glossary_rows, "segments": rows, "uncertainty": uncertainty,
        }
        built = deck_builder(view, out_dir)
        deck_info = {
            "pptx": os.path.relpath(built["pptx"], out_dir),
            "slides": built["slides"],
            "slide_count": built["slide_count"],
            "speaker_notes": built.get("speaker_notes") or [
                {"slide": m["slide"], "lines": m["notes"]} for m in built["slides"]],
            "preview_status": built.get("preview_status", "skipped"),
            "preview_reason": built.get("preview_reason"),
            "pdf": built.get("pdf"),
            "previews": built.get("previews") or [],
        }

    change_log = list(ctx.get("change_log") or [])
    change_log.append({"step": "apply", "segments": report["segments"],
                       "translated": report["translated"], "errors": report["errors"],
                       "alignment_coverage": report.get("alignment_coverage", 0),
                       "rationale_coverage": report.get("rationale_coverage", 0)})
    canonical = {
        "case_id": ctx["case_id"],
        "status": status,
        "task": task,
        "paper": ctx.get("paper"),
        "document": {
            "page_count": (ctx.get("paper") or {}).get("pages"),
            "sections": [{"id": s["id"], "title": s["title"], "page_start": s["page_start"],
                          "page_end": s["page_end"], "paragraphs": len(s.get("paragraphs", []))}
                         for s in ctx.get("sections") or []],
        },
        "translation": {
            "source_lang": "en",
            "target_lang": "zh",
            "segments": report["segments"],
            "translated": report["translated"],
            "coverage": report["coverage"],
            "bilingual_md": "bilingual.md",
            "docx": docx_info,
            "missing_ids": report["missing_ids"],
            "alignment_coverage": report.get("alignment_coverage", 0),
            "rationale_coverage": report.get("rationale_coverage", 0),
        },
        "segments": rows,
        "glossary": glossary_rows[:200],
        "qa": {k: v for k, v in report.items() if k not in ("per_segment",)},
        "verification": {
            "checked": report["translated"],
            "errors": report["errors"],
            "warnings": report["warnings"],
            "review": report["review"],
            "placeholder_fail": report["placeholder_fail"],
            "number_fail": report["number_fail"],
            "citation_fail": report["citation_fail"],
            "alignment_coverage": report.get("alignment_coverage", 0),
            "rationale_coverage": report.get("rationale_coverage", 0),
        },
        "uncertainty": uncertainty,
        "sources": ctx.get("sources") or [],
        "change_log": change_log,
    }
    if deck_info:
        canonical["slides"] = deck_info
        canonical["speaker_notes"] = deck_info["speaker_notes"]
        canonical["slide_evidence"] = [
            {"slide": m["slide"], "kind": m.get("kind"), "title": m.get("title"), "refs": m.get("refs") or []}
            for m in deck_info["slides"]
        ]
        if deck_info.get("preview_status") not in ("ok", "skipped"):
            uncertainty.append(f"幻灯片预览不可用：{deck_info.get('preview_reason') or deck_info.get('preview_status')}")
            canonical["uncertainty"] = uncertainty
    mapped, cmap = apply_contract(canonical, contract)
    result = dict(canonical)
    for key, value in mapped.items():
        if value in (None, "", [], {}) and key in canonical and canonical[key] not in (None, "", [], {}):
            continue  # keep the richer canonical value instead of an empty mapping
        result[key] = value
    result["contract_map"] = cmap
    write_json(os.path.join(out_dir, "result.json"), result)
    write_json(os.path.join(out_dir, "qa_report.json"), report)
    return result
