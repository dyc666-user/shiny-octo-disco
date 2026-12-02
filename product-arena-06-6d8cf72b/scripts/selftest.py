#!/usr/bin/env python3
"""Invariant checks for an output directory produced by paper_notes.py.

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

    card = r.get("card") or {}
    secs = r.get("section_notes") or []
    kps = r.get("knowledge_points") or []
    ev = r.get("evidence") or []
    if secs and not card:
        problems.append("sections present but card empty")
    if card:
        rep = card.get("reported_fields") or []
        miss = card.get("missing_fields") or []
        if set(rep) & set(miss):
            problems.append("field both reported and missing")
    ids = [k.get("id") for k in kps]
    if len(ids) != len(set(ids)):
        problems.append("duplicate knowledge point ids")
    eids = [e.get("eid") for e in ev]
    if len(eids) != len(set(eids)):
        problems.append("duplicate evidence ids")

    ver = r.get("verification") or {}
    if ver.get("checked") != len(ev):
        problems.append(f"verification.checked={ver.get('checked')} but evidence={len(ev)}")
    bad = sum(1 for e in ev if not e.get("verified"))
    if bad != (ver.get("unverified") or 0):
        problems.append(f"unverified mismatch: rows {bad} vs verification {ver.get('unverified')}")

    for sec in secs:
        p = sec.get("purpose") or {}
        if not p.get("text") or not p.get("page"):
            problems.append(f"{sec.get('id')}: purpose without text/page")
            break

    for name in ("notes.md", "notes.json", "card.json", "evidence.json", "knowledge_points.csv"):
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
        if slides.get("preview_status") == "ok":
            if len(slides.get("previews") or []) != slides.get("slide_count"):
                problems.append("previews != slide_count")
        ev_map = r.get("slide_evidence") or []
        if slides.get("slide_count") and len(ev_map) != slides.get("slide_count"):
            problems.append("slide_evidence blocks != slide_count")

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
