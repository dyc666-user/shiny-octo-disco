#!/usr/bin/env python3
"""paper-polish: conservative academic language polishing with a change log.

    python3 scripts/polish.py run --case /input/case.json --input /input --work /app/work --out /app/output
    python3 scripts/polish.py prepare --case /input/case.json --input /input --work /app/work
    python3 scripts/polish.py run ... --proposals /app/work/proposals.json
    python3 scripts/polish.py check --out /app/output
    python3 scripts/polish.py doctor
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pl import audit, contract, ingest, pipeline, report  # noqa: E402

SKILL_VERSION = "1.1.0"
# DOCX/PDF are read-only inputs: the polished manuscript is delivered as editable text,
# never as a text payload renamed to .docx (which would be an invalid Office file).
EXT = {"md": ".md", "markdown": ".md", "txt": ".txt", "text": ".txt", "tex": ".tex",
       "latex": ".tex", "rst": ".rst", "docx": ".md", "pdf": ".md"}


def load_proposals(path: Optional[str]) -> Dict[str, str]:
    if not path:
        return {}
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict) and isinstance(data.get("proposals"), dict):
        data = data["proposals"]
    if isinstance(data, list):
        data = {str(x.get("id")): x.get("revised") or x.get("text") or ""
                for x in data if isinstance(x, dict) and x.get("id")}
    if not isinstance(data, dict):
        raise ValueError("proposals must be an object {sentence_id: revised_text} or an array")
    out = {}
    for key, value in data.items():
        if isinstance(value, str):
            out[str(key)] = value
        elif isinstance(value, dict):
            out[str(key)] = str(value.get("revised") or value.get("text") or "")
    return out


def prepare(args: argparse.Namespace) -> int:
    os.makedirs(args.work, exist_ok=True)
    case = contract.load_case(args.case)
    data = ingest.load(args.input, case, args.work)
    doc = data.get("doc")
    if not doc or not (doc.get("text") or "").strip():
        print(json.dumps({"status": "blocked", "reason": "no manuscript"}, ensure_ascii=False))
        return 2
    rows = pipeline.worksheet(doc["text"], data["language"])
    payload = {
        "case_id": case.get("case_id") or "unknown",
        "language": data["language"],
        "manuscript": doc.get("name"),
        "usage": "Fill revised for the sentence ids you want the model to rewrite; leave others empty.",
        "sentences": rows,
    }
    path = os.path.join(args.work, "worksheet.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(json.dumps({"status": "prepared", "sentences": len(rows), "worksheet": path}, ensure_ascii=False))
    return 0


def run(args: argparse.Namespace) -> int:
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    proposals: Dict[str, str] = {}
    proposal_error = ""
    try:
        proposals = load_proposals(getattr(args, "proposals", None))
    except Exception as exc:
        proposal_error = f"proposal file unreadable: {exc}"
    # remove stale deliverables from an earlier run so the directory reflects this run only
    for name in ("result.json", "polished.md", "polished.txt", "polished.tex", "polished.rst",
                 "polished.docx", "changes.json", "changes.jsonl", "changes.csv", "glossary.json",
                 "qa_report.json", "sentence_ledger.json", "source_map.json", "polish_report.md"):
        fp = os.path.join(args.out, name)
        if os.path.exists(fp):
            os.remove(fp)
    case = contract.load_case(args.case)
    spec = contract.discover_contract(case)
    task = contract.task_text([os.path.join(args.input, "task.md"), os.path.join(args.input, "README.md")]) \
        or str(case.get("task") or "")
    case_id = case.get("case_id") or "unknown"

    data = ingest.load(args.input, case, args.work)
    doc = data.get("doc")
    if not doc or not (doc.get("text") or "").strip():
        result = {"case_id": case_id, "status": "blocked",
                  "status_reasons": ["no readable manuscript under the input directory"],
                  "uncertainty": data.get("warnings") or [], "task": task}
        with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print(json.dumps({"status": "blocked", "reason": "no manuscript"}, ensure_ascii=False))
        return 2

    language = data["language"]
    style_context = "\n".join(x for x in (data.get("style") or "", task) if x)
    pol = pipeline.polish(doc["text"], data.get("glossary") or [], language,
                          style_context, proposals, doc.get("name") or "")

    formatter = EXT.get(doc.get("format", ""), ".md")
    polished_name = f"polished{formatter}"
    with open(os.path.join(args.out, polished_name), "w", encoding="utf-8") as fh:
        fh.write(pol["polished"])
    change_files = report.write_changes(args.out, pol["changes"])
    ledger_file = report.write_ledger(args.out, pol["ledger"])
    source_map_file = report.write_source_map(args.out, pol["source_map"])
    glossary_file = report.write_glossary(args.out, pol["glossary"])

    global_qa = audit.check(doc["text"], pol["polished"])
    qa = {
        "numbers_preserved": global_qa["preserved"]["numbers"],
        "citations_preserved": global_qa["preserved"]["citations"],
        "references_preserved": global_qa["preserved"]["references"],
        "hedges_preserved": global_qa["preserved"]["hedges"],
        "quantifiers_preserved": global_qa["preserved"]["quantifiers"],
        "intensities_preserved": global_qa["preserved"]["intensities"],
        "negation_preserved": global_qa["preserved"]["negation"],
        "global_violations": global_qa["violations"],
        "reverted_sentences": [c["id"] for c in pol["changes"] if c["status"] == "reverted"],
        "stability_second_pass_edits": pol["summary"].get("stability_second_pass_edits", 0),
    }
    qa_file = report.write_qa(args.out, qa)

    uncertainty = list(data.get("warnings") or [])
    if not (data.get("glossary") or []):
        uncertainty.append("未提供术语表：术语一致性只处理稿件内可判定的拼写/连字符变体")
    for c in (pol["glossary"].get("conflicts") or []):
        uncertainty.append(f"术语表冲突：{c['source']} → {c['targets']}，该源全部跳过")
    if pol["summary"].get("reverted"):
        uncertainty.append(f"{pol['summary']['reverted']} 句因数字/引用/量词/强度/限定词/否定变化被整句回退，"
                           "保留原文，见 changes.csv 的 reverted 行")
    if pol["summary"].get("stability_second_pass_edits"):
        uncertainty.append("二次回读仍会产生修改，可能存在规则叠加，请复核 changes.csv")
    if any(f["type"].endswith("_flag") for f in pol["flags"]):
        uncertainty.append(f"{len(pol['flags'])} 处语气/断言需人工确认，未自动改写")
    acronyms = (pol.get("glossary") or {}).get("acronyms") or []
    early = [a["acronym"] for a in acronyms if a.get("status") == "used_before_definition"]
    if early:
        uncertainty.append(f"{len(early)} 个缩写在定义前已使用：{', '.join(early[:8])}；仅标记，未自动改写")
    if doc.get("format") in ("docx", "pdf"):
        uncertainty.append(f"{doc.get('format').upper()} 输入以可编辑 Markdown 文本交付（未生成 Office 文件，避免二进制无预览）")
    if doc.get("format") == "pdf":
        uncertainty.append("PDF 输入：文本来自可提取层，段落位置为页面派生，不是原刊页码")
    if not (data.get("style") or "").strip() and not task.strip():
        uncertainty.append("未提供目标文体/受众说明：按通用学术语域处理")
    if proposal_error:
        uncertainty.append(proposal_error + "；已退回规则通道")
    if pol.get("proposal_ids_ignored"):
        uncertainty.append(f"proposals 中 {len(pol['proposal_ids_ignored'])} 个句子 ID 未匹配，已忽略")
    if proposals and not pol["summary"].get("manual_proposals"):
        uncertainty.append("已提供 proposals，但没有非空改写句被采用")

    status = "success"
    if not pol["polished"].strip() or qa["global_violations"] or not qa["quantifiers_preserved"] \
            or not qa["intensities_preserved"]:
        status = "partial"
    if pol["summary"].get("stability_second_pass_edits"):
        status = "partial"

    canonical = {
        "case_id": case_id, "status": status, "task": task, "language": language,
        "manuscript": {"name": doc.get("name"), "format": doc.get("format"),
                       "path": os.path.relpath(doc.get("path", ""), args.input) if doc.get("path") else "",
                       "sentences": pol["sentences"]},
        "polished_text": pol["polished"], "polished_path": polished_name,
        "changes": pol["changes"], "change_files": change_files,
        "sentence_ledger_path": ledger_file,
        "sentence_ledger": pol["ledger"],
        "source_map_path": source_map_file,
        "evidence": pol["source_map"],
        "proposal_file": os.path.basename(args.proposals) if getattr(args, "proposals", None) else "",
        "glossary": pol["glossary"], "glossary_path": glossary_file,
        "flags": pol["flags"], "style_notes": pol["style_notes"],
        "qa": qa, "qa_path": qa_file,
        "summary": pol["summary"], "uncertainty": uncertainty,
        "sources": [{"file": f} for f in data.get("files") or []],
        "formats": {"polished": polished_name, "changes_json": change_files["json"],
                    "changes_csv": change_files["csv"], "ledger": ledger_file,
                    "source_map": source_map_file,
                    "glossary": glossary_file, "qa": qa_file, "report": "polish_report.md"},
        "change_log": [{"step": "ingest", "files": len(data.get("files") or []), "sentences": pol["sentences"]},
                       {"step": "prepare" if proposals else "polish",
                        "changed": pol["summary"]["changed"], "edits": pol["summary"]["edits"],
                        "manual_proposals": pol["summary"].get("manual_proposals", 0)},
                       {"step": "audit", "reverted": pol["summary"]["reverted"], "violations": len(qa["global_violations"])}],
    }
    report_file = report.write_report(args.out, canonical)
    canonical["formats"]["report"] = report_file

    mapped, cmap = contract.apply_contract(canonical, spec)
    result = dict(canonical)
    for k, v in mapped.items():
        if k in canonical and canonical[k] not in (None, "", [], {}):
            continue
        if v in (None, "", [], {}) and k in canonical:
            continue
        result[k] = v
    result["contract_map"] = cmap
    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    print(json.dumps({"status": status, "case_id": case_id, "language": language,
                      "sentences": pol["sentences"], "changed": pol["summary"]["changed"],
                      "reverted": pol["summary"]["reverted"], "edits": pol["summary"]["edits"],
                      "stability": pol["summary"]["stability_second_pass_edits"],
                      "out": args.out}, ensure_ascii=False))
    return 0


def check(args: argparse.Namespace) -> int:
    problems = []
    rp = os.path.join(args.out, "result.json")
    if not os.path.exists(rp):
        print("CHECK FAILED: result.json missing")
        return 1
    r = json.load(open(rp, encoding="utf-8"))
    for name in (r.get("formats") or {}).values():
        if name and not os.path.exists(os.path.join(args.out, name)):
            problems.append(f"{name} missing")
    if r.get("status") not in ("success", "partial", "blocked"):
        problems.append("status not in enum")
    if not r.get("case_id"):
        problems.append("case_id empty")
    qa = r.get("qa") or {}
    for key in ("numbers_preserved", "citations_preserved", "references_preserved",
                "hedges_preserved", "quantifiers_preserved", "intensities_preserved"):
        if qa.get(key) is False:
            problems.append(f"{key} is false")
    if qa.get("global_violations"):
        problems.append(f"{len(qa['global_violations'])} global audit violations")
    if qa.get("stability_second_pass_edits") and r.get("status") == "success":
        problems.append("success status but second pass still edits text")
    if r.get("polished_text") is None:
        problems.append("polished_text missing")
    if not r.get("changes") and r.get("polished_text"):
        pass  # a clean manuscript legitimately has no edits
    for c in r.get("changes") or []:
        if not c.get("original") or c.get("revised") is None:
            problems.append(f"change {c.get('id')} lacks original/revised")
            break
    cm = r.get("contract_map") or {}
    for key in (cm.get("fields") or {}):
        if key not in r:
            problems.append(f"contract field '{key}' missing")
    if problems:
        print("CHECK FAILED")
        for p in problems:
            print(" -", p)
        return 1
    print("CHECK OK")
    return 0


def doctor() -> int:
    import shutil
    print(json.dumps({"pdftotext": shutil.which("pdftotext"),
                      "skill_version": SKILL_VERSION,
                      "python": sys.version.split()[0]}, ensure_ascii=False, indent=2))
    return 0


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(prog="paper-polish")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--case", default="/input/case.json")
    r.add_argument("--input", default="/input")
    r.add_argument("--work", default="/app/work")
    r.add_argument("--out", default="/app/output")
    r.add_argument("--proposals", default="",
                   help="optional JSON object {sentence_id: revised_text}")
    p = sub.add_parser("prepare")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--input", default="/input")
    p.add_argument("--work", default="/app/work")
    c = sub.add_parser("check")
    c.add_argument("--out", default="/app/output")
    sub.add_parser("doctor")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        return run(a)
    if a.cmd == "prepare":
        return prepare(a)
    if a.cmd == "check":
        return check(a)
    return doctor()


if __name__ == "__main__":
    sys.exit(main())
