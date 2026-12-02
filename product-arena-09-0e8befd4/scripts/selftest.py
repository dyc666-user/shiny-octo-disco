#!/usr/bin/env python3
"""Invariant checks for an output directory produced by paper_nanopub.py.

    python3 scripts/selftest.py --out /app/output
Exit code 0 when every check passes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from validate_trig import validate  # noqa: E402


def check(out: str):
    problems = []
    rp = os.path.join(out, "result.json")
    if not os.path.exists(rp):
        return ["result.json missing"]
    try:
        r = json.load(open(rp, encoding="utf-8"))
    except Exception as exc:
        return [f"result.json does not parse: {exc}"]

    if not r.get("case_id"):
        problems.append("case_id empty")
    if r.get("status") not in ("success", "partial", "blocked"):
        problems.append("status not in enum")

    claims = r.get("claims") or []
    records = r.get("nanopubs") or []
    ev = r.get("evidence") or []
    q = (r.get("quality") or {}).get("summary") or {}
    issues = (r.get("quality") or {}).get("issues") or []

    if len(records) != len(claims):
        problems.append(f"nanopubs={len(records)} but claims={len(claims)}")
    if len(ev) != len(claims):
        problems.append(f"evidence rows={len(ev)} but claims={len(claims)}")
    if q.get("claims") != len(claims):
        problems.append("quality.summary.claims mismatch")
    if q.get("errors") != sum(1 for i in issues if i.get("severity") == "error"):
        problems.append("quality.summary.errors mismatch")

    for c in claims:
        e = c.get("evidence") or {}
        if not e.get("quote"):
            problems.append(f"{c.get('id')}: no evidence quote")
            break
        if e.get("page") != c.get("page"):
            problems.append(f"{c.get('id')}: evidence page differs from claim page")
            break
    if len([c for c in claims if (c.get("evidence") or {}).get("verified")]) != q.get("evidence_verified"):
        problems.append("evidence_verified count mismatch")

    trig_path = next((os.path.join(out, n) for n in ("nanopubs.trig", "nanopubs.trig.txt")
                      if os.path.exists(os.path.join(out, n))), os.path.join(out, "nanopubs.trig"))
    if not os.path.exists(trig_path):
        problems.append("nanopubs.trig missing")
    else:
        rep = validate(open(trig_path, encoding="utf-8").read())
        if rep["errors"]:
            problems.append("trig errors: " + "; ".join(rep["errors"][:3]))
        if rep.get("nanopubs") != len(records):
            problems.append(f"trig nanopubs={rep.get('nanopubs')} but records={len(records)}")

    jl_path = next((os.path.join(out, n) for n in ("nanopubs.jsonld", "nanopubs.jsonld.txt")
                    if os.path.exists(os.path.join(out, n))), os.path.join(out, "nanopubs.jsonld"))
    if os.path.exists(jl_path):
        try:
            d = json.load(open(jl_path, encoding="utf-8"))
            if len(d.get("@graph") or []) != len(records):
                problems.append("jsonld graph size mismatch")
        except Exception as exc:
            problems.append(f"jsonld unreadable: {exc}")
    else:
        problems.append("nanopubs.jsonld missing")

    for name in ("claims.json", "evidence.json", "qa_report.json", "claims.md"):
        if not os.path.exists(os.path.join(out, name)):
            problems.append(f"{name} missing")

    slides = r.get("slides") or {}
    if slides.get("pptx"):
        sp = os.path.join(out, slides["pptx"])
        if not os.path.exists(sp):
            problems.append("pptx missing")
        else:
            try:
                with zipfile.ZipFile(sp) as z:
                    if not any(n.startswith("ppt/slides/slide") for n in z.namelist()):
                        problems.append("pptx has no slides")
            except Exception as exc:
                problems.append(f"pptx unreadable: {exc}")
        if len(slides.get("speaker_notes") or []) != slides.get("slide_count"):
            problems.append("speaker notes != slide_count")
        if slides.get("preview_status") == "ok" and len(slides.get("previews") or []) != slides.get("slide_count"):
            problems.append("previews != slide_count")
        if slides.get("slide_count") and len(r.get("slide_evidence") or []) != slides.get("slide_count"):
            problems.append("slide_evidence blocks != slide_count")

    cm = r.get("contract_map") or {}
    for key in (cm.get("fields") or {}):
        if key not in r:
            problems.append(f"contract field '{key}' missing at top level")

    if r.get("status") == "success" and q.get("errors"):
        problems.append("success with error-level quality issues")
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
