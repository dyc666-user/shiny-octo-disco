#!/usr/bin/env python3
"""Structural validator for the TriG subset that paper-nanopub emits.

Not a general TriG parser: it checks prefixes, graph blocks, statement
termination and that every graph holds at least one triple.  Used by selftest
and by `verify` so downstream parsers do not get malformed output.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

PREFIX_RE = re.compile(r"^@prefix\s+([A-Za-z][\w-]*):\s*<([^>]+)>\s*\.\s*$")
GRAPH_RE = re.compile(r"^(\S+)\s*\{\s*$")
PRED_RE = re.compile(r"([A-Za-z][\w-]*:[A-Za-z0-9_\-]+)\s+")


def validate(text: str):
    errors = []
    prefixes = set()
    lines = [l.rstrip("\n") for l in text.splitlines()]
    graph = None
    graphs = 0
    triples = 0
    buf = []
    has_stmt = False
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if not s:
            continue
        m = PREFIX_RE.match(s)
        if m:
            prefixes.add(m.group(1))
            continue
        g = GRAPH_RE.match(s)
        if g:
            if graph is not None:
                errors.append(f"line {n}: nested graph")
            graph = g.group(1)
            graphs += 1
            buf = []
            has_stmt = False
            continue
        if s == "}":
            if graph is None:
                errors.append(f"line {n}: closing brace without graph")
            elif not has_stmt:
                errors.append(f"line {n}: empty graph {graph}")
            graph = None
            buf = []
            has_stmt = False
            continue
        if graph is None:
            errors.append(f"line {n}: statement outside graph")
            continue
        buf.append(s)
        if s.endswith("."):
            joined = " ".join(buf)
            if not PRED_RE.search(joined):
                errors.append(f"line {n}: no prefixed predicate in statement")
            if not joined.startswith(":") and " " not in joined:
                errors.append(f"line {n}: malformed triple")
            triples += 1
            has_stmt = True
            buf = []
        elif not s.endswith(";"):
            errors.append(f"line {n}: statement not terminated by '.' or ';'")
    if graph is not None:
        errors.append("unclosed graph at end of file")
    if not prefixes:
        errors.append("no @prefix declarations")
    if graphs == 0:
        errors.append("no graph blocks")
    used = set(re.findall(r"(?<![\w/])([A-Za-z][\w-]*):[A-Za-z0-9_\-]", text))
    used.discard("http")
    used.discard("https")
    missing = used - prefixes
    if missing:
        errors.append("undeclared prefixes: " + ", ".join(sorted(missing)))
    nanopubs = len(re.findall(r"a\s+np:Nanopublication", text))
    return {"graphs": graphs, "triples": triples, "nanopubs": nanopubs,
            "prefixes": sorted(prefixes), "errors": errors}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trig", required=True)
    ap.add_argument("--jsonld")
    a = ap.parse_args()
    rep = validate(open(a.trig, encoding="utf-8").read())
    print(json.dumps(rep, ensure_ascii=False))
    ok = not rep["errors"]
    if a.jsonld:
        try:
            d = json.load(open(a.jsonld, encoding="utf-8"))
            n = len(d.get("@graph") or [])
            print(json.dumps({"jsonld_nodes": n}))
            ok = ok and n == rep.get("nanopubs")
        except Exception as exc:
            print("jsonld error:", exc)
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
