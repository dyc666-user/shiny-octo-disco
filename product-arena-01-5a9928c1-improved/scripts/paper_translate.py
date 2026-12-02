#!/usr/bin/env python3
"""paper-translate: prepare, apply, verify a bilingual translation of a PDF.

    python3 scripts/paper_translate.py prepare --case /input/case.json --input /input --work /app/work --out /app/output
    python3 scripts/paper_translate.py apply   --work /app/work --out /app/output
    python3 scripts/paper_translate.py run     --case ... --input ... --work ... --out ...
    python3 scripts/paper_translate.py verify  --out /app/output
    python3 scripts/paper_translate.py doctor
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

from tr import bilingual, contract, extract, glossary as gl, qa as qa_mod, render_docx, segment, segments as seg_mod, tables as tables_mod  # noqa: E402
from tr.textio import read_json, read_text, write_json, write_text  # noqa: E402

SKILL_VERSION = "1.1.0"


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
    for root in (base, os.path.join(base, "input")):
        if os.path.isdir(root):
            for f in sorted(os.listdir(root)):
                if f.lower().endswith(".pdf"):
                    return os.path.join(root, f)
    return None


def paper_meta(pdf: str, title: str, pages: int, head: str = "") -> Dict[str, Any]:
    doi = re.search(r"10\.\d{4,9}/[^\s,;]+", head or "")
    arx = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})", head or "", re.I)
    return {
        "title": title or os.path.splitext(os.path.basename(pdf))[0],
        "authors": [],
        "affiliations": [],
        "doi": doi.group(0) if doi else None,
        "arxiv": arx.group(1) if arx else None,
        "venue": None,
        "pages": pages,
        "source_file": os.path.basename(pdf),
    }


def prepare(args: argparse.Namespace) -> Dict[str, Any]:
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    case = contract.load_case(args.case)
    contract_spec = contract.discover_contract(case)
    task = contract.task_text([os.path.join(args.input, "task.md"), os.path.join(args.input, "README.md")])
    if not task:
        task = str(case.get("task") or "")

    inputs = contract.discover_inputs(case, [args.input])
    pdf = find_pdf(inputs, args.input)
    if not pdf:
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case.get("case_id") or "unknown", "status": "blocked",
            "status_reasons": ["no PDF found under the input directory"],
            "uncertainty": ["input material missing"], "contract_map": {},
        })
        print(json.dumps({"status": "blocked", "reason": "no PDF"}))
        return {"status": "blocked"}

    doc = extract.extract_pdf(pdf, os.path.join(args.work, "extract"))
    if doc.get("blocked"):
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case.get("case_id") or "unknown", "status": "blocked",
            "status_reasons": doc.get("warnings") or ["no text layer and OCR unavailable"],
            "uncertainty": ["PDF has no usable text layer"],
            "contract_map": {},
        })
        print(json.dumps({"status": "blocked", "reason": "no text layer"}))
        return {"status": "blocked"}

    outline = segment.build_outline(doc["pages"], doc.get("layout"))
    secs = []
    for s in outline.get("full_sections") or []:
        secs.append({
            "id": s["id"], "level": s["level"], "number": s.get("number"), "title": s["title"],
            "page_start": s["page_start"], "page_end": s["page_end"], "is_references": s.get("is_references", False),
            "paragraphs": s.get("paragraphs") or [],
        })

    para_segments = seg_mod.build(secs, include_references=getattr(args, 'include_references', False))
    para_segments = seg_mod.split_long(para_segments, args.max_segment_chars)

    tbls: List[Dict[str, Any]] = []
    if not args.no_tables:
        try:
            tbls = tables_mod.extract_tables(pdf, doc["pages"])
        except Exception as exc:
            doc.setdefault("warnings", []).append(f"table extraction failed: {exc}")
    table_segments = seg_mod.build_tables(tbls)
    figure_segments = [] if args.no_figures else seg_mod.build_figures([p.get("text", "") for p in doc["pages"]])

    all_segments = seg_mod.order(para_segments + table_segments + figure_segments)
    if args.limit:
        all_segments = all_segments[: args.limit]

    corpus = "\n".join(s["source"] for s in (para_segments + table_segments + figure_segments)
                       if (s.get("kind") or "paragraph") != "table_row")
    cand = gl.candidates(corpus, min_count=args.min_term_count)
    existing = []
    gl_path = os.path.join(args.work, "glossary.csv")
    if os.path.exists(gl_path):
        existing = gl.read_csv(gl_path)
    user_rows = []
    seed_csv = args.glossary or os.path.join(os.path.dirname(HERE), "assets", "glossary_seed.csv")
    if os.path.exists(seed_csv):
        for row in gl.read_csv(seed_csv):
            if str(row.get("status", "")).lower() in ("locked", "confirmed") and str(row.get("zh", "")).strip():
                if gl._occurrences(corpus, row["term"]):
                    row["count"] = gl._occurrences(corpus, row["term"])
                    user_rows.append(row)
    rows = gl.merge(cand, existing + user_rows)
    gl.write_csv(gl_path, rows)
    locked = gl.locked(rows)

    seg_mod.write_jsonl(os.path.join(args.work, "segments.jsonl"), all_segments)
    write_text(os.path.join(args.work, "worksheet.md"), seg_mod.worksheet(all_segments, locked, 0, args.batch_size))

    meta = paper_meta(pdf, outline.get("title") or "", len(doc["pages"]),
                      (doc["pages"][0].get("text", "") if doc.get("pages") else "")[:3000])
    ctx = {
        "case_id": case.get("case_id") or meta["source_file"],
        "paper": meta,
        "sections": secs,
        "tables": tbls,
        "sources": [{"file": meta["source_file"], "sha256": sha256(pdf), "pages": len(doc["pages"]),
                     "backend": doc.get("meta", {}).get("backend", "poppler")}],
        "uncertainty": list(doc.get("warnings") or []),
        "change_log": [{"step": "extract", "pages": len(doc["pages"]), "sections": len(secs),
                        "segments": len(all_segments), "tables": len(tbls)}],
        "task": task,
        "contract": contract_spec,
    }
    write_json(os.path.join(args.work, "context.json"), ctx)
    stats = seg_mod.stats(all_segments)
    write_json(os.path.join(args.work, "prepare_stats.json"), stats)
    return {"status": "prepared", "stats": stats, "context": ctx, "segments": all_segments,
            "glossary": rows, "locked": locked}


def apply(args: argparse.Namespace) -> Dict[str, Any]:
    ctx = read_json(os.path.join(args.work, "context.json"))
    segments = seg_mod.read_jsonl(os.path.join(args.work, "segments.jsonl"))
    rows = gl.read_csv(os.path.join(args.work, "glossary.csv")) if os.path.exists(os.path.join(args.work, "glossary.csv")) else []
    locked = gl.locked(rows)
    tpath = getattr(args, "translations", "") or os.path.join(args.work, "translations.jsonl")
    translations = seg_mod.read_jsonl(tpath) if os.path.exists(tpath) else []
    renderer = None if args.no_render else render_docx.render

    deck_builder = None
    deck_mode = getattr(args, "deck", "auto") or "auto"
    wants = deck_mode == "1" or (deck_mode == "auto" and contract.wants_deck(
        {"output_contract": (ctx.get("contract") or {}).get("output_contract") or ctx.get("contract") or {}},
        ctx.get("task") or "", ctx.get("contract") or {}))
    if wants:
        from tr import deck as deck_mod
        from tr import render as pptx_render

        def _build(view: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
            built = deck_mod.build(view, out_dir)
            r = pptx_render.render(built["pptx"], out_dir)
            built.update({
                "preview_status": r.get("preview_status"),
                "preview_reason": r.get("preview_reason"),
                "pdf": r.get("pdf"),
                "previews": r.get("png") or [],
                "speaker_notes": [{"slide": m["slide"], "lines": m["notes"]} for m in built["slides"]],
            })
            return built

        deck_builder = _build

    result = bilingual.assemble(ctx, segments, translations, rows, locked, args.out,
                                ctx.get("task") or "", ctx.get("contract") or {}, contract.apply_contract,
                                make_docx=not args.no_docx, renderer=renderer, deck_builder=deck_builder)
    qa_path = os.path.join(args.out, "qa_report.json")
    qa = read_json(qa_path) if os.path.exists(qa_path) else {}
    summary = {
        "status": result["status"],
        "case_id": result["case_id"],
        "segments": result["translation"]["segments"],
        "translated": result["translation"]["translated"],
        "coverage": result["translation"]["coverage"],
        "glossary": len(locked),
        "glossary_compliance": qa.get("glossary_compliance"),
        "docx": (result["translation"].get("docx") or {}).get("status"),
        "deck": (result.get("slides") or {}).get("preview_status"),
        "out": args.out,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return summary


def verify(args: argparse.Namespace) -> int:
    seg_path = os.path.join(args.out, "segments.json")
    qa_path = os.path.join(args.out, "qa_report.json")
    if not (os.path.exists(seg_path) and os.path.exists(qa_path)):
        print("verify: missing segments.json or qa_report.json")
        return 2
    report = read_json(qa_path)
    missing = report.get("missing_count") or 0
    errors = report.get("errors") or 0
    print(f"coverage={report.get('coverage')} translated={report.get('translated')}/{report.get('segments')} "
          f"missing={missing} errors={errors} glossary={report.get('glossary_compliance')}")
    for issue in (report.get("issues") or [])[:10]:
        print(f" - {issue['severity']}: {issue['id']} p.{issue['page']} {issue['kind']} {issue['detail']}")
    return 0 if not errors and not missing else 1


def doctor() -> int:
    import shutil
    info = {
        "pdftotext": shutil.which("pdftotext"),
        "pdftoppm": shutil.which("pdftoppm"),
        "tesseract": shutil.which("tesseract"),
        "soffice": shutil.which("soffice") or shutil.which("libreoffice"),
        "skill_version": SKILL_VERSION,
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="paper_translate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("prepare")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--input", default="/input")
    p.add_argument("--work", default="/app/work")
    p.add_argument("--out", default="/app/output")
    p.add_argument("--glossary", default="")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--batch-size", type=int, default=10)
    p.add_argument("--min-term-count", type=int, default=3)
    p.add_argument("--max-segment-chars", type=int, default=1400)
    p.add_argument("--no-tables", action="store_true")
    p.add_argument("--no-figures", action="store_true")
    p.add_argument("--include-references", action="store_true")

    a = sub.add_parser("apply")
    a.add_argument("--work", default="/app/work")
    a.add_argument("--out", default="/app/output")
    a.add_argument("--translations", default="")
    a.add_argument("--no-docx", action="store_true")
    a.add_argument("--no-render", action="store_true")
    a.add_argument("--deck", default="auto", choices=["auto", "0", "1"])

    r = sub.add_parser("run")
    r.add_argument("--case", default="/input/case.json")
    r.add_argument("--input", default="/input")
    r.add_argument("--work", default="/app/work")
    r.add_argument("--out", default="/app/output")
    r.add_argument("--glossary", default="")
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--batch-size", type=int, default=10)
    r.add_argument("--min-term-count", type=int, default=3)
    r.add_argument("--max-segment-chars", type=int, default=1400)
    r.add_argument("--no-tables", action="store_true")
    r.add_argument("--no-figures", action="store_true")
    r.add_argument("--include-references", action="store_true")
    r.add_argument("--no-docx", action="store_true")
    r.add_argument("--no-render", action="store_true")
    r.add_argument("--deck", default="auto", choices=["auto", "0", "1"])

    v = sub.add_parser("verify")
    v.add_argument("--out", default="/app/output")

    w = sub.add_parser("worksheet")
    w.add_argument("--work", default="/app/work")
    w.add_argument("--start", type=int, default=0)
    w.add_argument("--count", type=int, default=10)

    n = sub.add_parser("next", help="print only the next untranslated adaptive batch")
    n.add_argument("--work", default="/app/work")
    n.add_argument("--count", type=int, default=20)
    n.add_argument("--max-chars", type=int, default=7000)

    sub.add_parser("doctor")

    args = ap.parse_args(argv)
    if args.cmd == "prepare":
        prepare(args)
        return 0
    if args.cmd == "apply":
        apply(args)
        return 0
    if args.cmd == "run":
        prep = prepare(args)
        if prep.get("status") == "blocked":
            return 2
        return 0 if apply(args) else 0
    if args.cmd == "verify":
        return verify(args)
    if args.cmd == "worksheet":
        segments = seg_mod.read_jsonl(os.path.join(args.work, "segments.jsonl"))
        rows = gl.read_csv(os.path.join(args.work, "glossary.csv")) if os.path.exists(os.path.join(args.work, "glossary.csv")) else []
        print(seg_mod.worksheet(segments, gl.locked(rows), args.start, args.count))
        return 0
    if args.cmd == "next":
        segments = seg_mod.read_jsonl(os.path.join(args.work, "segments.jsonl"))
        translations_path = os.path.join(args.work, "translations.jsonl")
        translations = seg_mod.read_jsonl(translations_path) if os.path.exists(translations_path) else []
        rows = gl.read_csv(os.path.join(args.work, "glossary.csv")) if os.path.exists(os.path.join(args.work, "glossary.csv")) else []
        batch, remaining = seg_mod.next_batch(segments, translations, args.count, args.max_chars)
        print(f"NEXT_BATCH segments={len(batch)} remaining={remaining} translated={len(segments) - remaining}")
        if not batch:
            print("COMPLETE: no untranslated segments")
            return 0
        print(seg_mod.worksheet(batch, gl.locked(rows), 0, len(batch)))
        return 0
    if args.cmd == "doctor":
        return doctor()
    return 1


if __name__ == "__main__":
    sys.exit(main())
