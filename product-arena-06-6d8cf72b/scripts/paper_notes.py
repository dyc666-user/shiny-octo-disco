#!/usr/bin/env python3
"""paper-notes: turn a research PDF into section-aligned structured notes.

    python3 scripts/paper_notes.py run --case /input/case.json --input /input --work /app/work --out /app/output
    python3 scripts/paper_notes.py verify --out /app/output --work /app/work
    python3 scripts/paper_notes.py doctor
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pn import assemble, contract, deck as deck_mod, extract, notes as notes_mod, render, segment, tables as tables_mod, verify  # noqa: E402
from pn.textio import read_json, read_text, write_json, write_text  # noqa: E402

SKILL_VERSION = "1.0.0"
FIG_RE = re.compile(r"^(?:Figure|Fig\.?)\s*(\d+)[:.．、]\s*(.+)$")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def find_pdf(inputs: List[str], base: str) -> Optional[str]:
    for p in inputs:
        if p.lower().endswith(".pdf") and os.path.exists(p):
            return p
    if os.path.isdir(base):
        for f in sorted(os.listdir(base)):
            if f.lower().endswith(".pdf"):
                return os.path.join(base, f)
    return None


def figures_from_pages(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    seen = set()
    for pno, page in enumerate(pages, 1):
        for line in (page.get("text") or "").splitlines():
            m = FIG_RE.match(line.strip())
            if not m:
                continue
            label, cap = m.group(1), m.group(2).strip()
            if len(cap) < 12 or (pno, label) in seen:
                continue
            seen.add((pno, label))
            out.append({"id": f"F{label}", "label": f"Figure {label}", "page": pno,
                        "caption": cap, "bbox": None})
            if len(out) >= 40:
                return out
    return out


def run(args: argparse.Namespace) -> int:
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    case = contract.load_case(args.case)
    contract_spec = contract.discover_contract(case)
    task = contract.task_text([os.path.join(args.input, "task.md"), os.path.join(args.input, "README.md")])
    if not task:
        task = str(case.get("task") or "")
    case_id = case.get("case_id") or "unknown"

    pdf = find_pdf(contract.discover_inputs(case, [args.input]), args.input)
    if not pdf:
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case_id, "status": "blocked",
            "status_reasons": ["no PDF under the input directory"],
            "uncertainty": ["input material missing"], "contract_map": {}})
        print(json.dumps({"status": "blocked", "reason": "no PDF"}, ensure_ascii=False))
        return 2

    doc = extract.extract_pdf(pdf, os.path.join(args.work, "extract"))
    warnings = list(doc.get("warnings") or [])
    if doc.get("blocked"):
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case_id, "status": "blocked",
            "status_reasons": warnings or ["no text layer and OCR unavailable"],
            "uncertainty": ["PDF has no usable text layer"], "contract_map": {}})
        print(json.dumps({"status": "blocked", "reason": "no text layer"}, ensure_ascii=False))
        return 2

    outline = segment.build_outline(doc["pages"], doc.get("layout"))
    full = outline.get("full_sections") or []
    sections = assemble.build_sections(full, doc.get("layout"))
    for s in sections:
        s["text"] = next((f.get("text", "") for f in full if f["id"] == s["id"]), s.get("excerpt", ""))

    tables: List[Dict[str, Any]] = []
    if not args.no_tables:
        try:
            tables = tables_mod.extract_tables(pdf, doc["pages"])
        except Exception as exc:
            warnings.append(f"table extraction failed: {exc}")
    figures = [] if args.no_figures else figures_from_pages(doc["pages"])

    pool = notes_mod.sentence_pool(sections)
    pool_all = notes_mod.sentence_pool(sections, include_abstract=True)
    card = notes_mod.build_card(sections, pool_all)
    section_notes = notes_mod.build_section_notes(sections, pool, tables, figures)
    knowledge = notes_mod.build_knowledge(pool_all, limit=args.knowledge_limit)
    entries = notes_mod.entries_of(card, section_notes, knowledge)

    pages_index = verify.page_index(doc["pages"])
    evidence, ver_stats = notes_mod.build_evidence(entries, pages_index)

    paper = assemble.paper_metadata(doc["pages"], outline.get("title") or "",
                                    doc["pages"][0].get("text", "") if doc.get("pages") else "")
    paper["source_file"] = os.path.basename(pdf)
    paper["pages"] = len(doc["pages"])

    uncertainty = notes_mod.uncertainty(card, ver_stats, tables, len(doc["pages"]), warnings)
    REQUIRED = {"research_question", "method", "findings", "data", "conditions"}
    critical_missing = [f for f in (card.get("missing_fields") or []) if f in REQUIRED]
    status = "success"
    if ver_stats["unverified"] or critical_missing or not section_notes:
        status = "partial"
    if not section_notes:
        status = "blocked"

    # markdown notes
    md = render_notes_md(paper, card, section_notes, knowledge, evidence, ver_stats, uncertainty, status)
    write_text(os.path.join(args.out, "notes.md"), md)
    write_text(os.path.join(args.out, "speaker_notes.md"), "")  # filled by deck if built

    notes_json = {
        "case_id": case_id,
        "paper": paper,
        "card": card,
        "section_notes": section_notes,
        "knowledge_points": knowledge,
        "verification": ver_stats,
    }
    write_json(os.path.join(args.out, "notes.json"), notes_json)
    write_json(os.path.join(args.out, "card.json"), {"case_id": case_id, "paper": paper, "card": card})
    write_evidence_json(os.path.join(args.out, "evidence.json"), evidence)
    write_knowledge_csv(os.path.join(args.out, "knowledge_points.csv"), knowledge)

    slides_info: Dict[str, Any] = {}
    wants_deck = args.deck == "1" or (args.deck == "auto" and contract.wants_deck(
        {"output_contract": contract_spec}, task, contract_spec))
    if wants_deck:
        built = deck_mod.build({
            "paper": paper, "card": card, "section_notes": section_notes,
            "knowledge_points": knowledge, "evidence": evidence,
            "verification": ver_stats, "uncertainty": uncertainty,
        }, args.out)
        if args.no_render:
            preview = {"preview_status": "skipped", "preview_reason": "--no-render", "pdf": None, "png": []}
        else:
            preview = render.render(built["pptx"], args.out)
        slides_info = {
            "pptx": os.path.relpath(built["pptx"], args.out),
            "slide_count": built["slide_count"],
            "slides": built["slides"],
            "speaker_notes": [{"slide": m["slide"], "lines": m["notes"]} for m in built["slides"]],
            "preview_status": preview.get("preview_status"),
            "preview_reason": preview.get("preview_reason"),
            "pdf": preview.get("pdf"),
            "previews": preview.get("png") or [],
        }
        write_text(os.path.join(args.out, "speaker_notes.md"),
                   "\n".join(f"## Slide {m['slide']} · {m.get('title') or m['kind']}\n"
                             + "\n".join(f"- {l}" for l in m["notes"]) + "\n" for m in built["slides"]))
        if slides_info["preview_status"] not in ("ok", "skipped"):
            uncertainty.append(f"幻灯片预览不可用：{slides_info.get('preview_reason')}")

    reasons: List[str] = []
    if status == "blocked":
        reasons = ["no usable text layer or no section headings detected"]
        uncertainty.append(reasons[0])
    canonical = {
        "case_id": case_id,
        "status": status,
        "task": task,
        "paper": paper,
        "document": {
            "page_count": len(doc["pages"]),
            "sections": [{"id": s["id"], "title": s["title"], "page_start": s["page_start"],
                          "page_end": s["page_end"], "paragraphs": len(s.get("paragraphs") or [])}
                         for s in sections],
        },
        "card": card,
        "section_notes": section_notes,
        "knowledge_points": knowledge,
        "evidence": evidence,
        "verification": ver_stats,
        "uncertainty": uncertainty,
        "sources": [{"file": os.path.basename(pdf), "sha256": sha256(pdf), "pages": len(doc["pages"]),
                     "backend": doc.get("meta", {}).get("backend", "poppler")}],
        "change_log": [{"step": "extract", "pages": len(doc["pages"]), "sections": len(sections)},
                       {"step": "notes", "fields": len(card.get("reported_fields") or []),
                        "section_notes": len(section_notes), "knowledge_points": len(knowledge)},
                       {"step": "verify", "checked": ver_stats["checked"], "unverified": ver_stats["unverified"]}],
    }
    if reasons:
        canonical["status_reasons"] = reasons
    if slides_info:
        canonical["slides"] = slides_info
        canonical["speaker_notes"] = slides_info["speaker_notes"]
        canonical["slide_evidence"] = [
            {"slide": m["slide"], "kind": m.get("kind"), "title": m.get("title"), "refs": m.get("refs") or []}
            for m in slides_info["slides"]]

    mapped, cmap = contract.apply_contract(canonical, contract_spec)
    result = dict(canonical)
    for key, value in mapped.items():
        if value in (None, "", [], {}) and key in canonical and canonical[key] not in (None, "", [], {}):
            continue
        result[key] = value
    result["contract_map"] = cmap
    write_json(os.path.join(args.out, "result.json"), result)
    write_json(os.path.join(args.work, "pages.json"), {"pages": [{"page": p["page"], "text": p["text"]} for p in doc["pages"]]})

    print(json.dumps({
        "status": status, "case_id": case_id, "pages": len(doc["pages"]),
        "sections": len(section_notes), "card_fields": len(card.get("reported_fields") or []),
        "knowledge_points": len(knowledge), "evidence": ver_stats["checked"],
        "unverified": ver_stats["unverified"], "deck": slides_info.get("preview_status"),
        "contract_coverage": cmap.get("coverage"), "out": args.out,
    }, ensure_ascii=False))
    return 0


def render_notes_md(paper, card, section_notes, knowledge, evidence, ver, uncertainty, status) -> str:
    lines = [f"# {paper.get('title') or '未命名论文'}：结构化阅读笔记\n"]
    lines.append(f"- 源文件：`{paper.get('source_file', '')}`（{paper.get('pages', 0)} 页）")
    lines.append(f"- 章节：{len(section_notes)}；知识点：{len(knowledge)}；证据：{ver['checked']} 条（未通过 {ver['unverified']}）")
    lines.append(f"- 运行状态：`{status}`\n")
    lines.append("> 每个字段与要点都是原文逐字句，后附页码与段号；未报告项标 `未报告`，不补写。\n")

    lines.append("## 论文卡片\n")
    lines.append("| 字段 | 内容 | 位置 |")
    lines.append("|---|---|---|")
    for key in ("research_question", "contributions", "data", "method", "conditions", "findings", "metrics"):
        val = card.get(key) or {}
        e = val.get("entry")
        if e:
            text, loc = e["text"], f"p.{e['page']} · {e['section']}"
        elif val.get("values"):
            text, loc = "、".join(val["values"]), "、".join(f"p.{x}" for x in val.get("pages", [])[:4])
        else:
            text, loc = "未报告", "—"
        lines.append(f"| {val.get('label', key)} | {text.replace('|', chr(92) + '|')} | {loc} |")
    lims = (card.get("limitations") or {}).get("entries") or []
    for e in lims:
        lines.append(f"| 局限 | {e['text'].replace('|', chr(92) + '|')} | p.{e['page']} · {e['section']} |")
    lines.append("")

    lines.append("## 章节笔记\n")
    for sec in section_notes:
        lines.append(f"### {sec['id']} {sec['title']}（p.{sec['page_start']}–{sec['page_end']}，{sec['paragraphs']} 段）\n")
        lines.append(f"**目的**：{sec['purpose']['text']}  \n<sub>p.{sec['purpose']['page']} · {sec['purpose']['para']}</sub>\n")
        if sec["key_points"]:
            lines.append("**要点**：")
            for k in sec["key_points"]:
                lines.append(f"- {k['text']}  \n  <sub>p.{k['page']} · {k['para']}</sub>")
            lines.append("")
        if sec["tables"] or sec["figures"]:
            lines.append(f"图表：{'、'.join(sec['tables'] + sec['figures'])}\n")

    if knowledge:
        lines.append("## 知识点\n")
        lines.append("| 概念 | 定义（原文） | 位置 |")
        lines.append("|---|---|---|")
        for k in knowledge:
            lines.append(f"| {k['concept']} | {k['definition'].replace('|', chr(92) + '|')[:200]} | p.{k['page']} · {k['section']} |")
        lines.append("")

    if uncertainty:
        lines.append("## 未报告与不确定\n")
        for u in uncertainty:
            lines.append(f"- {u}")
        lines.append("")
    return "\n".join(lines)


def write_evidence_json(path: str, evidence: List[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(evidence, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def write_knowledge_csv(path: str, knowledge: List[Dict[str, Any]]) -> None:
    import csv
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "concept", "definition", "kind", "page", "section", "para"])
        for k in knowledge:
            w.writerow([k["id"], k["concept"], k["definition"], k["kind"], k["page"], k["section"], k["para"]])


def verify_cmd(args: argparse.Namespace) -> int:
    out = args.out
    ev_path = os.path.join(out, "evidence.json")
    pages_path = os.path.join(args.work, "pages.json")
    if not (os.path.exists(ev_path) and os.path.exists(pages_path)):
        print("verify: missing evidence.json or work/pages.json")
        return 2
    pages = read_json(pages_path)["pages"]
    idx = verify.page_index(pages)
    bad = 0
    total = 0
    for e in read_json(ev_path):
        total += 1
        res = verify.verify_anchor({"page": e["page"], "quote": e["quote"]}, idx)
        if res.get("status") != "verified":
            bad += 1
            print(f" - unverified {e['eid']} p.{e['page']} {e['role']} {e['quote'][:60]}")
    print(f"checked={total} unverified={bad}")
    return 0 if bad == 0 else 1


def doctor() -> int:
    import shutil
    info = {"pdftotext": shutil.which("pdftotext"), "pdftoppm": shutil.which("pdftoppm"),
            "tesseract": shutil.which("tesseract"),
            "soffice": shutil.which("soffice") or shutil.which("libreoffice"),
            "skill_version": SKILL_VERSION}
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="paper_notes")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--case", default="/input/case.json")
    r.add_argument("--input", default="/input")
    r.add_argument("--work", default="/app/work")
    r.add_argument("--out", default="/app/output")
    r.add_argument("--deck", default="auto", choices=["auto", "0", "1"])
    r.add_argument("--knowledge-limit", type=int, default=24)
    r.add_argument("--no-tables", action="store_true")
    r.add_argument("--no-figures", action="store_true")
    r.add_argument("--no-render", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("--out", default="/app/output")
    v.add_argument("--work", default="/app/work")
    sub.add_parser("doctor")
    args = ap.parse_args(argv)
    if args.cmd == "run":
        return run(args)
    if args.cmd == "verify":
        return verify_cmd(args)
    return doctor()


if __name__ == "__main__":
    sys.exit(main())
