#!/usr/bin/env python3
"""Invariant checks for an output directory produced by paper_kg.py.

    python3 scripts/selftest.py --out /app/output
Exit code 0 when every check passes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def check(out: str):
    problems = []
    rp = os.path.join(out, "result.json")
    gp = os.path.join(out, "graph.json")
    qp = os.path.join(out, "qa_report.json")
    for p in (rp, gp, qp):
        if not os.path.exists(p):
            return [f"{os.path.basename(p)} missing"]
    try:
        r, g, qa = load(rp), load(gp), load(qp)
    except Exception as exc:
        return [f"output JSON does not parse: {exc}"]

    if not r.get("case_id"):
        problems.append("case_id empty")
    if r.get("status") not in ("success", "partial", "blocked"):
        problems.append("status not in enum")

    nodes = {n.get("id"): n for n in g.get("nodes") or []}
    edges = g.get("edges") or []
    if len(nodes) != len(g.get("nodes") or []):
        problems.append("duplicate node ids")
    ids = [e.get("id") for e in edges]
    if len(ids) != len(set(ids)):
        problems.append("duplicate edge ids")
    for e in edges:
        if e.get("subject") not in nodes or e.get("object") not in nodes:
            problems.append(f"orphan edge {e.get('id')}")
            break

    # every node/edge carries at least one evidence item, and at least one verified
    for n in list(nodes.values())[: len(nodes)]:
        if not (n.get("evidence") or []):
            problems.append(f"node {n.get('id')} has no evidence")
            break
        if not any(ev.get("verified") for ev in n.get("evidence") or []):
            problems.append(f"node {n.get('id')} has no verified evidence")
            break
    for e in edges:
        if not (e.get("evidence") or []):
            problems.append(f"edge {e.get('id')} has no evidence")
            break
        if not any(ev.get("verified") for ev in e.get("evidence") or []):
            problems.append(f"edge {e.get('id')} has no verified evidence")
            break

    # evidence counters consistent
    total = sum(len(n.get("evidence") or []) for n in nodes.values()) + \
        sum(len(e.get("evidence") or []) for e in edges)
    if qa.get("evidence_total") != total:
        problems.append(f"evidence_total mismatch: qa={qa.get('evidence_total')} computed={total}")
    if (qa.get("evidence_verified") or 0) > total:
        problems.append("evidence_verified > evidence_total")

    # queries executed and referencing real nodes
    queries = r.get("queries") or []
    if len(queries) < 3:
        problems.append(f"queries executed {len(queries)} < 3")
    for item in queries:
        res = item.get("result") or {}
        for e in res.get("edges") or []:
            if (e.get("subject") or {}).get("id") not in nodes or \
               (e.get("object") or {}).get("id") not in nodes:
                problems.append("query result references node missing from graph")
                break

    # merge log targets exist (or were merged away and recorded)
    for m in g.get("merge_log") or []:
        if m.get("into") not in nodes:
            problems.append(f"merge_log target {m.get('into')} missing")
            break

    # stats consistency
    st = g.get("stats") or {}
    if st.get("nodes") != len(nodes) or st.get("edges") != len(edges):
        problems.append("graph stats do not match node/edge counts")

    # contract coverage
    cm = r.get("contract_map") or {}
    for key in (cm.get("fields") or {}):
        if key not in r:
            problems.append(f"contract field '{key}' missing at top level")

    # flat exports exist
    for name in ("nodes.csv", "edges.csv", "queries.md", "kg_report.md"):
        if not os.path.exists(os.path.join(out, name)):
            problems.append(f"{name} missing")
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
