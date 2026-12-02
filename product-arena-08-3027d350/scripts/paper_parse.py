#!/usr/bin/env python3
"""paper-parse: structured parsing of a scholarly PDF with auditable evidence.

    python3 scripts/paper_parse.py run     --case /input/case.json --input /input --work /app/work --out /app/output
    python3 scripts/paper_parse.py parse   (same stages, explicit)
    python3 scripts/paper_parse.py verify  --out /app/output
    python3 scripts/paper_parse.py query   --out /app/output --section S2 | --page 3 | --table T1 | --formula E2 | --text "..."
    python3 scripts/paper_parse.py doctor
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pp import assemble, contract, extract, formulas as formulas_mod  # noqa: E402
from pp import hf as hf_mod, segment, tables as tables_mod  # noqa: E402
from pp import verify_parse  # noqa: E402
from pp.textio import read_json, write_json  # noqa: E402

SKILL_VERSION = "1.0.0"


def find_pdf(input_dir: str, case: Dict[str, Any]) -> Optional[str]:
    for s in contract._iter_strings(case):
        s2 = s.strip()
        if s2.lower().endswith(".pdf"):
            cand = s2 if os.path.isabs(s2) else os.path.join(input_dir, s2)
            if os.path.exists(cand):
                return os.path.abspath(cand)
    for p in sorted(glob.glob(os.path.join(input_dir, "**", "*.pdf"), recursive=True)):
        return os.path.abspath(p)
    return None


def parse(args: argparse.Namespace) -> Dict[str, Any]:
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    case = contract.load_case(args.case)
    contract_spec = contract.discover_contract(case)
    task = contract.task_text([os.path.join(args.input, "task.md"),
                               os.path.join(args.input, "README.md")]) or str(case.get("task") or "")

    pdf = find_pdf(args.input, case)
    if not pdf:
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case.get("case_id") or "unknown", "status": "blocked",
            "status_reasons": ["no PDF found under the input directory"],
            "uncertainty": ["input material missing"], "contract_map": {}})
        print(json.dumps({"status": "blocked", "reason": "no PDF"}))
        return {"status": "blocked"}

    doc = extract.extract_pdf(pdf, os.path.join(args.work, "extract"),
                              do_ocr=not getattr(args, "no_ocr", False))
    if doc.get("blocked"):
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case.get("case_id") or "unknown", "status": "blocked",
            "status_reasons": doc.get("warnings") or ["no text layer and OCR unavailable"],
            "uncertainty": ["PDF has no usable text layer"],
            "sources": [{"file": os.path.basename(pdf), "sha256": doc.get("meta", {}).get("sha256")}],
            "contract_map": {}})
        print(json.dumps({"status": "blocked", "reason": "no text layer / encrypted"}))
        return {"status": "blocked"}

    if not doc.get("pages"):
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case.get("case_id") or "unknown", "status": "blocked",
            "status_reasons": (doc.get("warnings") or []) +
                ["0 pages with extractable text: the file may be encrypted, corrupt, "
                 "or image-only without an available OCR backend (tesseract not found)"],
            "uncertainty": ["no usable page content"],
            "sources": [{"file": os.path.basename(pdf),
                         "sha256": (doc.get("meta") or {}).get("sha256"),
                         "backend": (doc.get("meta") or {}).get("backend")}],
            "contract_map": {}})
        print(json.dumps({"status": "blocked", "reason": "0 extractable pages"}))
        return {"status": "blocked"}

    pages = doc["pages"]
    layout = doc.get("layout") or {}
    from pp.textio import normalize_keep_case as _nkc
    low_text_pages = [p["page"] for p in pages if len(_nkc(p.get("text") or "")) < 60]
    ocr_pages = [p["page"] for p in pages if p.get("ocr")]
    outline = segment.build_outline(pages, layout)
    tbls = [] if args.no_tables else tables_mod.extract_tables(pdf, pages)
    if tbls:
        assemble.extend_table_captions(tbls, layout)
    figs = assemble.find_figures(pages, layout)
    forms = [] if args.no_formulas else formulas_mod.extract_formulas(pages, layout)
    hf = hf_mod.detect_furniture(layout)
    sections = outline.get("full_sections") or []
    for s in sections:
        for p in s.get("paragraphs") or []:
            p["section"] = s["id"]
    ref_paras = [p for s in sections if s.get("is_references") for p in (s.get("paragraphs") or [])]
    if not ref_paras:
        for s in sections:
            if s.get("is_references"):
                ref_paras.append({"text": s.get("text") or "", "page": s.get("page_start")})
    references = [] if args.no_references else verify_parse.split_references(ref_paras)

    meta = {
        "title": outline.get("title") or os.path.splitext(os.path.basename(pdf))[0],
        "pages": len(pages),
        "source_file": os.path.basename(pdf),
        "sha256": (doc.get("meta") or {}).get("sha256"),
        "backend": (doc.get("meta") or {}).get("backend"),
        "backend_version": (doc.get("meta") or {}).get("backend_version"),
    }
    guess = assemble.guess_authors(pages, meta["title"], furniture=hf_mod.furniture_texts(hf))
    meta["authors"] = guess["authors"]
    meta["affiliations"] = guess["affiliations"]
    meta["emails"] = guess["emails"]
    meta["authors_basis"] = guess["basis"]

    ctx = {
        "case_id": case.get("case_id") or meta["source_file"],
        "task": task,
        "case": case,
        "contract": contract_spec,
        "degraded": bool(low_text_pages) and not ocr_pages,
        "warnings": list(doc.get("warnings") or []) + list(outline.get("warnings") or []),
        "extract_meta": doc.get("meta") or {},
        "sources": [{"file": meta["source_file"], "sha256": meta["sha256"], "pages": len(pages),
                     "backend": meta["backend"], "backend_version": meta["backend_version"]}],
        "change_log": [{"step": "extract", "pages": len(pages),
                        "modes": {m: sum(1 for p in pages if (p.get("mode") or "default") == m)
                                  for m in {p.get("mode") or "default" for p in pages}}},
                       {"step": "structure", "sections": len(sections),
                        "heading_candidates": (outline.get("stats") or {}).get("candidates"),
                        "heading_rejected": (outline.get("stats") or {}).get("rejected")},
                       {"step": "objects", "tables": len(tbls), "figures": len(figs),
                        "formulas": len(forms), "references": len(references)}],
    }
    parts = {"meta": meta, "sections": sections, "tables": tbls, "figures": figs,
             "formulas": forms, "references": references, "headers_footers": hf,
             "pages": pages, "layout": layout,
             "rejected_headings": outline.get("rejected") or []}
    write_json(os.path.join(args.work, "context.json"),
               {k: v for k, v in ctx.items() if k != "case"})
    write_json(os.path.join(args.work, "parts_stats.json"),
               {"sections": len(sections), "tables": len(tbls), "figures": len(figs),
                "formulas": len(forms), "references": len(references),
                "paragraphs": sum(len(s.get("paragraphs") or []) for s in sections)})

    deck_builder = None
    deck_mode = getattr(args, "deck", "auto") or "auto"
    wants = deck_mode == "1" or (deck_mode == "auto" and contract.wants_deck(
        {"output_contract": contract_spec}, task, contract_spec))
    if wants:
        def _build(view: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
            from pp import deck as deck_mod
            from pp import render as render_mod
            built = deck_mod.build(view, out_dir)
            r = render_mod.render(built["pptx"], out_dir)
            built.update({
                "preview_status": r.get("preview_status"),
                "preview_reason": r.get("preview_reason"),
                "pdf": r.get("pdf"),
                "previews": r.get("png") or [],
                "speaker_notes": [{"slide": m["slide"], "lines": m["notes"]} for m in built["slides"]],
            })
            return built
        deck_builder = _build

    result = assemble.assemble(case, ctx, parts, args.out, contract_spec,
                               contract.apply_contract, make_docx=not args.no_docx,
                               deck_builder=deck_builder)
    summary = {
        "status": result["status"], "case_id": result["case_id"],
        "pages": meta["pages"], "sections": len(sections),
        "paragraphs": len(result.get("paragraphs") or []),
        "tables": len(tbls), "figures": len(figs), "formulas": len(forms),
        "references": len(references),
        "line_coverage": result["verification"]["line_coverage"],
        "errors": result["verification"]["errors"], "out": args.out,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return summary


def verify(args: argparse.Namespace) -> int:
    qa_path = os.path.join(args.out, "qa_report.json")
    if not os.path.exists(qa_path):
        print("verify: qa_report.json missing (run parse first)")
        return 2
    qa = read_json(qa_path)
    comp = qa.get("completeness") or {}
    print(f"coverage={comp.get('coverage')} integrity_fail={qa.get('integrity', {}).get('not_in_page')} "
          f"formula_breaks={len(qa.get('formulas', {}).get('numbering_breaks') or [])} "
          f"refs={qa.get('references', {}).get('entries')} errors={qa.get('errors')}")
    for issue in (qa.get("issues") or [])[:10]:
        print(f" - {issue.get('severity')}: {issue.get('kind')} {issue.get('detail')}")
    return 0 if qa.get("errors") == 0 and comp.get("coverage", 0) >= 0.9 else 1


def query(args: argparse.Namespace) -> int:
    doc_path = os.path.join(args.out, "document.json")
    if not os.path.exists(doc_path):
        print("query: document.json missing (run parse first)")
        return 2
    doc = read_json(doc_path)
    out: Dict[str, Any] = {}
    if args.section:
        out["section"] = [s for s in doc.get("sections") or []
                          if s.get("id") == args.section or args.section.lower() in (s.get("title") or "").lower()]
    if args.page:
        pno = args.page
        out["page"] = {
            "sections": [s["id"] for s in doc.get("sections") or []
                         if s.get("page_start") <= pno <= s.get("page_end")],
            "tables": [t["id"] for t in doc.get("tables") or [] if t.get("page") == pno],
            "figures": [f["id"] for f in doc.get("figures") or [] if f.get("page") == pno],
            "formulas": [f["id"] for f in doc.get("formulas") or [] if f.get("page") == pno],
        }
    if args.table:
        out["table"] = [t for t in doc.get("tables") or []
                        if t.get("id") == args.table or t.get("label") == args.table]
    if args.formula:
        out["formula"] = [f for f in doc.get("formulas") or [] if f.get("id") == args.formula]
    if args.text:
        needle = args.text.lower()
        hits = []
        for s in doc.get("sections") or []:
            for para in s.get("paragraphs") or []:
                if needle in (para.get("text") or "").lower():
                    hits.append({"section": s["id"], "page": para.get("page"),
                                 "excerpt": (para.get("text") or "")[:220]})
        out["text_hits"] = hits[:10]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out else 1


def doctor() -> int:
    import shutil
    info = {
        "pdftotext": shutil.which("pdftotext"),
        "pdftoppm": shutil.which("pdftoppm"),
        "tesseract": shutil.which("tesseract"),
        "soffice": shutil.which("soffice") or shutil.which("libreoffice"),
        "skill_version": SKILL_VERSION,
    }
    print(json.dumps(info, ensure_ascii=False, indent=1))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="paper_parse")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_io(p):
        p.add_argument("--case", default="/input/case.json")
        p.add_argument("--input", default="/input")
        p.add_argument("--work", default="/app/work")
        p.add_argument("--out", default="/app/output")
        p.add_argument("--deck", default="auto", choices=["auto", "0", "1"])
        p.add_argument("--no-docx", action="store_true")
        p.add_argument("--no-ocr", action="store_true")
        p.add_argument("--no-tables", action="store_true")
        p.add_argument("--no-formulas", action="store_true")
        p.add_argument("--no-references", action="store_true")

    p = sub.add_parser("parse")
    add_io(p)
    r = sub.add_parser("run")
    add_io(r)
    v = sub.add_parser("verify")
    v.add_argument("--out", default="/app/output")
    q = sub.add_parser("query")
    q.add_argument("--out", default="/app/output")
    q.add_argument("--section", default="")
    q.add_argument("--page", type=int, default=0)
    q.add_argument("--table", default="")
    q.add_argument("--formula", default="")
    q.add_argument("--text", default="")
    sub.add_parser("doctor")

    args = ap.parse_args(argv)
    if args.cmd in ("parse", "run"):
        res = parse(args)
        return 2 if res.get("status") == "blocked" else 0
    if args.cmd == "verify":
        return verify(args)
    if args.cmd == "query":
        return query(args)
    if args.cmd == "doctor":
        return doctor()
    return 1


if __name__ == "__main__":
    sys.exit(main())
