#!/usr/bin/env python3
"""Invariant checks for an output directory produced by paper_parse.py.

    python3 scripts/selftest.py --out /app/output
Exit code 0 when every check passes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import zipfile


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def check(out: str):
    problems = []
    rp = os.path.join(out, "result.json")
    dp = os.path.join(out, "document.json")
    qp = os.path.join(out, "qa_report.json")
    for p in (rp, dp, qp):
        if not os.path.exists(p):
            return [f"{os.path.basename(p)} missing"]
    try:
        r, doc, qa = load(rp), load(dp), load(qp)
    except Exception as exc:
        return [f"output JSON does not parse: {exc}"]

    if not r.get("case_id"):
        problems.append("case_id empty")
    if r.get("status") not in ("success", "partial", "blocked"):
        problems.append("status not in enum")

    # section/paragraph id integrity
    sec_ids = [s.get("id") for s in doc.get("sections") or []]
    if len(sec_ids) != len(set(sec_ids)):
        problems.append("duplicate section ids")
    para_ids = []
    for s in doc.get("sections") or []:
        for para in s.get("paragraphs") or []:
            para_ids.append(para.get("id"))
            if para.get("page") is None:
                problems.append(f"paragraph {para.get('id')} has no page")
                break
    if len(para_ids) != len(set(para_ids)):
        problems.append("duplicate paragraph ids")

    # object inventories carry positions
    for coll, name in ((doc.get("tables") or [], "table"), (doc.get("figures") or [], "figure"),
                       (doc.get("formulas") or [], "formula"), (doc.get("references") or [], "reference")):
        for item in coll:
            if item.get("page") is None:
                problems.append(f"{name} {item.get('id')} has no page")
                break

    # qa counters consistent with document
    comp = qa.get("completeness") or {}
    if not (0.0 <= (comp.get("coverage") or 0) <= 1.0):
        problems.append("line coverage out of range")
    if (qa.get("references") or {}).get("entries") != len(doc.get("references") or []):
        problems.append("qa references count != document references")
    if (qa.get("formulas") or {}).get("count") != len(doc.get("formulas") or []):
        problems.append("qa formulas count != document formulas")

    # verification block mirrors qa
    ver = r.get("verification") or {}
    if ver.get("errors") != qa.get("errors"):
        problems.append("verification.errors != qa.errors")

    # deliverable text files exist
    for name in ("full_text.md", "tables.md", "formulas.md", "references.md"):
        if not os.path.exists(os.path.join(out, name)):
            problems.append(f"{name} missing")

    # docx integrity when written
    dinfo = (r.get("document") or {}).get("docx") or {}
    if dinfo.get("status") == "written" and dinfo.get("docx"):
        dp2 = os.path.join(out, dinfo["docx"])
        if not os.path.exists(dp2):
            problems.append("parsed_document.docx missing")
        else:
            try:
                with zipfile.ZipFile(dp2) as z:
                    if "word/document.xml" not in z.namelist():
                        problems.append("docx has no word/document.xml")
            except Exception as exc:
                problems.append(f"docx unreadable: {exc}")

    # slides consistency when present
    slides = r.get("slides") or {}
    if slides.get("slide_count"):
        if slides.get("preview_status") == "ok":
            if len(slides.get("previews") or []) != slides.get("slide_count"):
                problems.append("slide previews != slide_count")
        if len(slides.get("speaker_notes") or []) != slides.get("slide_count"):
            problems.append("speaker notes != slide_count")

    # contract coverage
    cm = r.get("contract_map") or {}
    for key in (cm.get("fields") or {}):
        if key not in r:
            problems.append(f"contract field '{key}' missing at top level")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/app/output")
    a = ap.parse_args()
    problems = check(a.out)
    if problems:
        print("SELFTEST FAILED")
        for p in problems:
            print(" -", p)
        return 1
    print("SELFTEST OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
