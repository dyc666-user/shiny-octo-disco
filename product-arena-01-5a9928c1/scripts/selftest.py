#!/usr/bin/env python3
"""Invariant checks for an output directory produced by paper_translate.py.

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
    if not os.path.exists(rp):
        return ["result.json missing"]
    try:
        r = load(rp)
    except Exception as exc:
        return [f"result.json does not parse: {exc}"]

    if not r.get("case_id"):
        problems.append("case_id empty")
    if r.get("status") not in ("success", "partial", "blocked"):
        problems.append("status not in enum")

    tr = r.get("translation") or {}
    segs = r.get("segments") or []
    if tr.get("segments") != len(segs):
        problems.append(f"translation.segments={tr.get('segments')} but segments list={len(segs)}")
    if segs:
        cov = round(sum(1 for s in segs if s.get("status") == "ok") / len(segs), 3)
        if abs(cov - (tr.get("coverage") or 0)) > 0.01:
            problems.append(f"coverage mismatch: stored {tr.get('coverage')} computed {cov}")
    ids = [s.get("id") for s in segs]
    if len(ids) != len(set(ids)):
        problems.append("duplicate segment ids")

    qa = r.get("qa") or {}
    ver = r.get("verification") or {}
    if qa.get("errors") != ver.get("errors"):
        problems.append("qa.errors != verification.errors")
    if (qa.get("translated") or 0) > (qa.get("segments") or 0):
        problems.append("translated > segments")
    comp = qa.get("glossary_compliance")
    if comp is not None and not (0 <= comp <= 1):
        problems.append("glossary_compliance out of range")

    for s in segs:
        if s.get("status") == "ok" and not str(s.get("translation") or "").strip():
            problems.append(f"{s.get('id')}: status ok but translation empty")
            break
        if "⟦T" in str(s.get("translation") or ""):
            problems.append(f"{s.get('id')}: unrestored placeholder in translation")
            break

    docx = (tr.get("docx") or {})
    if docx.get("status") in ("written", "ok") and docx.get("docx"):
        dp = os.path.join(out, docx["docx"])
        if not os.path.exists(dp):
            problems.append("bilingual.docx missing")
        else:
            try:
                with zipfile.ZipFile(dp) as z:
                    if "word/document.xml" not in z.namelist():
                        problems.append("docx has no word/document.xml")
            except Exception as exc:
                problems.append(f"docx unreadable: {exc}")

    slides = r.get("slides") or {}
    if slides.get("pptx"):
        sp = os.path.join(out, slides["pptx"])
        if not os.path.exists(sp):
            problems.append("slides pptx missing")
        if slides.get("preview_status") == "ok":
            if len(slides.get("previews") or []) != slides.get("slide_count"):
                problems.append("slide previews != slide_count")
        if len(slides.get("speaker_notes") or []) != slides.get("slide_count"):
            problems.append("speaker notes != slide_count")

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
