#!/usr/bin/env python3
"""paper-nanopub: split paper claims into assertions with bound evidence.

    python3 scripts/paper_nanopub.py run --case /input/case.json --input /input --work /app/work --out /app/output
    python3 scripts/paper_nanopub.py verify --out /app/output --work /app/work
    python3 scripts/paper_nanopub.py doctor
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

from npub import assemble, claims as claims_mod, contract, deck as deck_mod, extract, nanopub, render, segment, verify  # noqa: E402
from npub.textio import read_json, write_json, write_text  # noqa: E402

SKILL_VERSION = "1.1.0"
DOI = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")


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


def doi_of(pages: List[Dict[str, Any]]) -> str:
    text = "\n".join((p.get("text") or "")[:4000] for p in pages[:2])
    m = DOI.search(text)
    return m.group(1).rstrip(".,;") if m else ""


def run(args: argparse.Namespace) -> int:
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    case = contract.load_case(args.case)
    spec = contract.discover_contract(case)
    task = contract.task_text([os.path.join(args.input, "task.md"), os.path.join(args.input, "README.md")]) or str(case.get("task") or "")
    case_id = case.get("case_id") or "unknown"

    pdf = find_pdf(contract.discover_inputs(case, [args.input]), args.input)
    if not pdf:
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case_id, "status": "blocked",
            "status_reasons": ["no PDF under the input directory"],
            "uncertainty": ["input material missing"]})
        print(json.dumps({"status": "blocked", "reason": "no PDF"}, ensure_ascii=False))
        return 2

    doc = extract.extract_pdf(pdf, os.path.join(args.work, "extract"))
    warnings = list(doc.get("warnings") or [])
    if doc.get("blocked"):
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case_id, "status": "blocked",
            "status_reasons": warnings or ["no text layer"],
            "uncertainty": ["PDF has no usable text layer"]})
        print(json.dumps({"status": "blocked", "reason": "no text layer"}, ensure_ascii=False))
        return 2

    outline = segment.build_outline(doc["pages"], doc.get("layout"))
    full = outline.get("full_sections") or []
    sections = assemble.build_sections(full, doc.get("layout"))
    for s in sections:
        s["text"] = next((f.get("text", "") for f in full if f["id"] == s["id"]), "")

    claims = claims_mod.make_claims(sections, limit=args.limit, paper_title=outline.get("title") or "")
    pages_index = verify.page_index(doc["pages"])
    for c in claims:
        c["evidence"] = claims_mod.bind_evidence(c, pages_index)

    issues = claims_mod.quality_checks(claims)
    summary = claims_mod.summarize(claims, issues)

    paper = assemble.paper_metadata(doc["pages"], outline.get("title") or "",
                                    doc["pages"][0].get("text", "") if doc["pages"] else "")
    paper["source_file"] = os.path.basename(pdf)
    paper["sha256"] = sha256(pdf)
    paper["pages"] = len(doc["pages"])
    paper["doi"] = doi_of(doc["pages"])

    extraction = {"method": "pdftotext-bbox + section reflow + rule-based atomic split",
                  "version": SKILL_VERSION,
                  "parser": doc.get("meta", {}).get("backend", "poppler")}
    records = nanopub.build_records(claims, paper, extraction)

    trig = nanopub.to_trig(records, paper)
    jsonld = nanopub.to_jsonld(records, paper)
    write_text(os.path.join(args.out, "nanopubs.trig"), trig)
    write_json(os.path.join(args.out, "nanopubs.jsonld"), jsonld)
    write_json_array(os.path.join(args.out, "claims.json"), claims)
    write_json_array(os.path.join(args.out, "evidence.json"),
                     [{"claim": c["id"], **(c.get("evidence") or {})} for c in claims])
    write_json(os.path.join(args.out, "qa_report.json"), {"summary": summary, "issues": issues})
    write_text(os.path.join(args.out, "claims.md"), render_md(paper, claims, summary, issues, extraction))

    status = "success"
    if summary["errors"] or len(claims) < 3 or summary["evidence_verified"] < len(claims):
        status = "partial"
    if not claims:
        status = "blocked"

    uncertainty = list(warnings)
    no_subject = [c["id"] for c in claims if not c.get("subject")]
    if no_subject:
        uncertainty.append(f"{len(no_subject)} 条断言未抽到主语槽位：{', '.join(no_subject[:8])}")
    ind = [c["id"] for c in claims if (c.get("evidence") or {}).get("support") == "indirect"]
    if ind:
        uncertainty.append(f"{len(ind)} 条证据为间接支撑（含片段但关系线索不同）：{', '.join(ind[:8])}")
    if not paper["doi"]:
        uncertainty.append("未在首页检出 DOI，来源元数据缺 DOI 字段")
    if summary["errors"]:
        uncertainty.append(f"{summary['errors']} 个错误级质量问题，见 qa_report.json")
    if not claims:
        uncertainty.append("未识别出可判断的断言句")

    slides_info: Dict[str, Any] = {}
    result_for_deck = {"paper": paper, "claims": claims, "quality": {"summary": summary, "issues": issues},
                       "nanopubs": records, "uncertainty": uncertainty}
    wants = args.deck == "1" or (args.deck == "auto" and contract.wants_deck({"output_contract": spec}, task, spec))
    if wants:
        built = deck_mod.build(result_for_deck, args.out)
        preview = ({"preview_status": "skipped", "preview_reason": "--no-render", "pdf": None, "png": []}
                   if args.no_render else render.render(built["pptx"], args.out))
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

    canonical = {
        "case_id": case_id,
        "status": status,
        "task": task,
        "paper": paper,
        "document": {"page_count": len(doc["pages"]),
                     "sections": [{"id": s["id"], "title": s["title"], "page_start": s["page_start"],
                                   "page_end": s["page_end"], "paragraphs": len(s.get("paragraphs") or [])}
                                  for s in sections]},
        "claims": claims,
        "nanopubs": records,
        "evidence": [{"claim": c["id"], **(c.get("evidence") or {})} for c in claims],
        "quality": {"summary": summary, "issues": issues},
        "formats": {"trig": "nanopubs.trig", "jsonld": "nanopubs.jsonld", "claims": "claims.json",
                    "evidence": "evidence.json", "qa": "qa_report.json", "markdown": "claims.md"},
        "sources": [{"file": os.path.basename(pdf), "sha256": paper["sha256"], "pages": len(doc["pages"])}],
        "uncertainty": uncertainty,
        "change_log": [{"step": "extract", "pages": len(doc["pages"]), "sections": len(sections)},
                       {"step": "claims", "claims": len(claims), "with_frame": summary["with_frame"],
                        "resolved_subjects": summary.get("resolved_subjects", 0)},
                       {"step": "bind", "verified": summary["evidence_verified"],
                        "direct": summary["direct_support"], "partial": summary.get("partial_support", 0)},
                       {"step": "serialize", "nanopubs": len(records), "trig_bytes": len(trig)}],
    }
    if slides_info:
        canonical["slides"] = slides_info
        canonical["speaker_notes"] = slides_info["speaker_notes"]
        canonical["slide_evidence"] = [{"slide": m["slide"], "kind": m.get("kind"), "title": m.get("title"),
                                        "refs": m.get("refs") or []} for m in slides_info["slides"]]
    mapped, cmap = contract.apply_contract(canonical, spec)
    result = dict(canonical)
    for key, value in mapped.items():
        if value in (None, "", [], {}) and key in canonical and canonical[key] not in (None, "", [], {}):
            continue
        result[key] = value
    result["contract_map"] = cmap
    write_json(os.path.join(args.out, "result.json"), result)
    write_json(os.path.join(args.work, "pages.json"), {"pages": [{"page": p["page"], "text": p["text"]} for p in doc["pages"]]})

    print(json.dumps({"status": status, "case_id": case_id, "pages": len(doc["pages"]),
                      "claims": len(claims), "with_frame": summary["with_frame"],
                      "verified": summary["evidence_verified"], "direct": summary["direct_support"],
                      "partial": summary.get("partial_support", 0),
                      "resolved_subjects": summary.get("resolved_subjects", 0),
                      "issues": summary["issues"], "errors": summary["errors"],
                      "deck": slides_info.get("preview_status"), "out": args.out}, ensure_ascii=False))
    return 0


def render_md(paper, claims, summary, issues, extraction) -> str:
    lines = [f"# {paper.get('title') or '未命名论文'}：断言与证据\n"]
    lines.append(f"- 源文件：`{paper.get('source_file')}`（{paper.get('pages')} 页，sha256 `{(paper.get('sha256') or '')[:16]}…`）")
    lines.append(f"- DOI：{paper.get('doi') or '未检出'}")
    lines.append(f"- 断言 {summary['claims']} 条；证据核验 {summary['evidence_verified']}/{summary['claims']}；直接支撑 {summary['direct_support']}")
    lines.append(f"- 质量问题 {summary['issues']} 条（错误 {summary['errors']}）")
    lines.append(f"- 抽取规则：{extraction['method']}（v{extraction['version']}）\n")
    lines.append("> 断言是原文句（或其中一个分句），未改写；证据是原文逐字片段，附页码与段号。槽位空缺表示规则未能抽取，不是原文没有。\n")
    lines.append("## 断言与证据\n")
    for c in claims:
        ev = c.get("evidence") or {}
        val = (c.get("value") or {}).get("raw")
        frame = " | ".join(x for x in [c.get("subject") or "", c.get("relation") or "", c.get("object") or "",
                                       val or "", c.get("condition") or ""] if x)
        lines.append(f"### {c['id']}（p.{c['page']} · {c.get('para') or ''}）\n")
        lines.append(f"**断言**：{c['text']}\n")
        lines.append(f"**框架**：{frame or '—'}\n")
        lines.append(f"**证据**：{ev.get('quote') or '—'}\n")
        lines.append(f"**状态**：verified={ev.get('verified')} · support={ev.get('support')} · mode={ev.get('verify_mode')}\n")
    if issues:
        lines.append("## 质量问题\n")
        for i in issues:
            lines.append(f"- `{i['claim']}` {i['code']}（{i['severity']}）：{i['detail']}")
        lines.append("")
    return "\n".join(lines)


def write_json_array(path: str, rows: List[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def verify_cmd(args: argparse.Namespace) -> int:
    out, work = args.out, args.work
    ev_path = os.path.join(out, "evidence.json")
    pages_path = os.path.join(work, "pages.json")
    if not (os.path.exists(ev_path) and os.path.exists(pages_path)):
        print("verify: missing evidence.json or work/pages.json")
        return 2
    idx = verify.page_index(read_json(pages_path)["pages"])
    bad = total = 0
    for e in read_json(ev_path):
        total += 1
        res = verify.verify_anchor({"page": e.get("page"), "quote": e.get("quote") or ""}, idx)
        if res.get("status") != "verified":
            bad += 1
            print(f" - unverified {e.get('claim')} p.{e.get('page')} {str(e.get('quote'))[:60]}")
    print(f"checked={total} unverified={bad}")
    return 0 if bad == 0 else 1


def doctor() -> int:
    import shutil
    print(json.dumps({"pdftotext": shutil.which("pdftotext"), "pdftoppm": shutil.which("pdftoppm"),
                      "tesseract": shutil.which("tesseract"),
                      "soffice": shutil.which("soffice") or shutil.which("libreoffice"),
                      "skill_version": SKILL_VERSION}, ensure_ascii=False, indent=2))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="paper_nanopub")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--case", default="/input/case.json")
    r.add_argument("--input", default="/input")
    r.add_argument("--work", default="/app/work")
    r.add_argument("--out", default="/app/output")
    r.add_argument("--deck", default="auto", choices=["auto", "0", "1"])
    r.add_argument("--limit", type=int, default=40)
    r.add_argument("--no-render", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("--out", default="/app/output")
    v.add_argument("--work", default="/app/work")
    sub.add_parser("doctor")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        return run(a)
    if a.cmd == "verify":
        return verify_cmd(a)
    return doctor()


if __name__ == "__main__":
    sys.exit(main())
