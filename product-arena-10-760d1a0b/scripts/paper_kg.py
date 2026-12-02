#!/usr/bin/env python3
"""paper-kg: build an evidence-bound knowledge graph from a batch of papers.

    python3 scripts/paper_kg.py prepare   --case /input/case.json --input /input --work /app/work --out /app/output
    python3 scripts/paper_kg.py worksheet --work /app/work --start 0 --count 12
    python3 scripts/paper_kg.py apply     --work /app/work --out /app/output
    python3 scripts/paper_kg.py verify    --out /app/output
    python3 scripts/paper_kg.py fixlist   --work /app/work --out /app/output
    python3 scripts/paper_kg.py query     --out /app/output --text "…" [--subject X --relation R --object Y]
    python3 scripts/paper_kg.py update    --case ... --input /new-input --work /app/work2 --out /app/output2 --existing /app/output
    python3 scripts/paper_kg.py run       --case ... --input ... --work ... --out ...
    python3 scripts/paper_kg.py doctor
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from kg import candidates as cand  # noqa: E402
from kg import contract, export, graph as graph_mod, material, query as query_mod  # noqa: E402
from kg import worksheet as ws_mod  # noqa: E402
from kg.textio import read_json, write_json  # noqa: E402

SKILL_VERSION = "1.2.2"


def _read_jsonl(path: str) -> List[Dict[str, Any]]:
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8-sig") as fh:  # tolerate a BOM from editors
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _write_jsonl(path: str, rows: List[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def prepare(args: argparse.Namespace) -> Dict[str, Any]:
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    case = contract.load_case(args.case)
    contract_spec = contract.discover_contract(case)
    task = contract.task_text([os.path.join(args.input, "task.md"),
                               os.path.join(args.input, "README.md")]) or str(case.get("task") or "")

    materials = material.discover_materials(args.input)
    if not materials:
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case.get("case_id") or "unknown", "status": "blocked",
            "status_reasons": ["no material files found under the input directory"],
            "uncertainty": ["input material missing"], "contract_map": {}})
        print(json.dumps({"status": "blocked", "reason": "no materials"}))
        return {"status": "blocked"}

    manifest_path = os.path.join(args.input, "corpus-manifest.json")
    manifest = material.load_manifest(manifest_path if os.path.exists(manifest_path) else "")
    titles = material.manifest_titles(manifest)
    paragraphs, warnings = material.load_paragraphs(materials, args.work, titles=titles)
    if not paragraphs:
        write_json(os.path.join(args.out, "result.json"), {
            "case_id": case.get("case_id") or "unknown", "status": "blocked",
            "status_reasons": warnings or ["materials parsed to zero paragraphs"],
            "uncertainty": ["no usable text in materials"], "contract_map": {}})
        print(json.dumps({"status": "blocked", "reason": "zero paragraphs"}))
        return {"status": "blocked"}

    pairs = cand.acronym_pairs(paragraphs)
    sources = []
    for m in materials:
        row = {"source_id": m["source_id"], "file": m["file"], "sha256": m["sha256"],
               "kind": m["kind"], "paragraphs": sum(1 for p in paragraphs if p["source_id"] == m["source_id"])}
        for ext in manifest:
            if ext.get("file") and os.path.basename(str(ext["file"])) == m["file"]:
                row.update({k: ext.get(k) for k in ("doi", "title", "authors", "license")})
        sources.append(row)
    if manifest:
        unmatched = [r for r in manifest if not any(
            r.get("file") and os.path.basename(str(r["file"])) == s["file"] for s in sources)]
        for r in unmatched:
            sources.append({"source_id": r.get("source_id"), "doi": r.get("doi"),
                            "title": r.get("title"), "authors": r.get("authors"),
                            "license": r.get("license"), "sha256": r.get("sha256"),
                            "file": r.get("file"), "kind": "manifest-only"})

    _write_jsonl(os.path.join(args.work, "paragraphs.jsonl"), paragraphs)
    stats = {
        "materials": len(materials),
        "paragraphs": len(paragraphs),
        "per_source": {s["source_id"]: s.get("paragraphs", 0) for s in sources},
        "acronym_pairs": len(pairs),
        "position_kinds": sorted({p.get("position_kind", "?") for p in paragraphs}),
    }
    # deterministic auto-draft: every drafted op still needs verbatim evidence
    draft_stats: Dict[str, Any] = {}
    if not getattr(args, "no_autodraft", False):
        from kg import autodraft
        titles = {s["source_id"]: s.get("title") for s in sources if s.get("title")}
        auto_ops, draft_stats = autodraft.draft_ops(paragraphs, pairs, titles)
        _write_jsonl(os.path.join(args.work, "graph_edits.auto.jsonl"), auto_ops)
        stats["auto_draft"] = draft_stats
    ctx = {
        "case_id": case.get("case_id") or "unknown",
        "task": task,
        "case": case,
        "contract": contract_spec,
        "sources": sources,
        "acronym_pairs": pairs,
        "warnings": warnings,
        "stats": stats,
        "paragraphs": len(paragraphs),
        "change_log": [{"step": "prepare", **{k: v for k, v in stats.items() if k != "auto_draft"}},
                        {"step": "autodraft", **draft_stats}] if draft_stats else
                       [{"step": "prepare", **stats}],
    }
    write_json(os.path.join(args.work, "context.json"), ctx)
    write_json(os.path.join(args.work, "prepare_stats.json"), stats)
    print(json.dumps({"status": "prepared", **stats}, ensure_ascii=False))
    return {"status": "prepared", "context": ctx}


def _load_context(work: str) -> Dict[str, Any]:
    return read_json(os.path.join(work, "context.json"))


def _para_index(paragraphs: List[Dict[str, Any]]):
    return {(p["source_id"], str(p["paragraph_id"])): p for p in paragraphs}


def _deck_builder_if_wanted(args: argparse.Namespace, ctx: Dict[str, Any]):
    deck_mode = getattr(args, "deck", "auto") or "auto"
    wants = deck_mode == "1" or (deck_mode == "auto" and contract.wants_deck(
        {"output_contract": ctx.get("contract") or {}}, ctx.get("task") or "", ctx.get("contract") or {}))
    if not wants:
        return None

    def _build(view: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
        from kg import deck as deck_mod
        from kg import render as render_mod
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

    return _build


def _canon_key(name: str) -> str:
    import re as _re
    t = _re.sub(r"\s+", " ", (name or "").strip().lower())
    t = _re.sub(r"[\-_/]", " ", t)
    t = _re.sub(r"[^\w ]", "", t)
    t = _re.sub(r"\s+", " ", t).strip()
    if t.endswith("s") and len(t) > 3 and not t.endswith("ss"):
        t = t[:-1]
    return t


def _build_graph(work: str, existing_graph: Optional[Dict[str, Any]] = None,
                 acronym_pairs: Optional[Dict[str, str]] = None):
    paragraphs = _read_jsonl(os.path.join(work, "paragraphs.jsonl"))
    pindex = _para_index(paragraphs)
    g = graph_mod.Graph(existing_graph)
    g.register_acronyms(acronym_pairs or {})
    agent_edits = _read_jsonl(os.path.join(work, "graph_edits.jsonl"))
    auto_edits = _read_jsonl(os.path.join(work, "graph_edits.auto.jsonl"))

    # agent ``drop`` ops remove matching auto ops (subject/relation/object, canon)
    drops = [e for e in agent_edits if str(e.get("op") or "").lower() == "drop"]
    drop_keys = set()
    for d in drops:
        drop_keys.add((_canon_key(str(d.get("subject") or "")),
                       str(d.get("relation") or "").upper(),
                       _canon_key(str(d.get("object") or ""))))
    agent_rel_keys = {(_canon_key(str(e.get("subject") or "")),
                       str(e.get("relation") or "").upper(),
                       _canon_key(str(e.get("object") or "")))
                      for e in agent_edits
                      if str(e.get("op") or "").lower() == "relation"}
    kept_auto = []
    dropped = 0
    for e in auto_edits:
        if str(e.get("op") or "").lower() == "relation":
            key = (_canon_key(str(e.get("subject") or "")),
                   str(e.get("relation") or "").upper(),
                   _canon_key(str(e.get("object") or "")))
            if key in drop_keys or key in agent_rel_keys:
                dropped += 1
                continue
        kept_auto.append(e)

    edits = [(e, "agent") for e in agent_edits if str(e.get("op") or "").lower() != "drop"] \
        + [(e, "auto") for e in kept_auto]
    applied = {"entity": 0, "relation": 0, "merge": 0, "no_merge": 0, "skipped": 0,
               "agent_ops": len(agent_edits), "auto_ops": len(kept_auto),
               "auto_dropped": len(auto_edits) - len(kept_auto)}
    for edit, origin in edits:
        op = str(edit.get("op") or "").lower()
        if op == "entity":
            if g.add_entity(edit, pindex, origin=edit.get("origin") or origin):
                applied["entity"] += 1
            else:
                applied["skipped"] += 1
        elif op == "relation":
            if g.add_relation(edit, pindex, origin=edit.get("origin") or origin):
                applied["relation"] += 1
            else:
                applied["skipped"] += 1
        elif op == "merge":
            if g.apply_merge(edit):
                applied["merge"] += 1
            else:
                applied["skipped"] += 1
        elif op == "no_merge":
            g.apply_no_merge(edit)
            applied["no_merge"] += 1
        else:
            applied["skipped"] += 1
            g.issues.append({"kind": "unknown_op", "severity": "warn",
                             "detail": str(edit)[:120]})
    return g, applied, len(edits)


def apply(args: argparse.Namespace) -> Dict[str, Any]:
    ctx = _load_context(args.work)
    existing = None
    update_report = None
    if getattr(args, "existing", ""):
        eg_path = os.path.join(args.existing, "graph.json")
        if os.path.exists(eg_path):
            existing = read_json(eg_path)
        eq_path = os.path.join(args.existing, "qa_report.json")
        if os.path.exists(eq_path):
            prev_qa = read_json(eq_path)
            ctx["_prev_paragraphs_total"] = int(prev_qa.get("paragraphs_total") or 0)
    g, applied, total_edits = _build_graph(args.work, existing_graph=existing,
                                           acronym_pairs=ctx.get("acronym_pairs") or {})
    if existing is not None:
        update_report = {
            "existing_nodes": len(existing.get("nodes") or []),
            "existing_edges": len(existing.get("edges") or []),
            "ids_preserved": True,
            "applied_edits": applied,
            "new_nodes": len(g.nodes) - len(existing.get("nodes") or []),
            "new_edges": len(g.edges) - len(existing.get("edges") or []),
            "note": "既有节点编号全部保留；新增节点续编；合并与冲突记录于 merge_log/conflicts",
        }
    ctx["change_log"] = (ctx.get("change_log") or []) + [
        {"step": "apply", "edits": total_edits, "applied": applied}]
    deck_builder = _deck_builder_if_wanted(args, ctx)
    result = export.assemble(ctx.get("case") or {}, ctx, g, args.out,
                             ctx.get("contract") or {}, contract.apply_contract,
                             deck_builder=deck_builder, update_report=update_report)
    summary = {
        "status": result["status"], "case_id": result["case_id"],
        "nodes": result["graph"]["nodes"], "edges": result["graph"]["edges"],
        "cross_source": result["graph"]["cross_source_nodes"],
        "conflicts": result["graph"]["conflicts"],
        "evidence": f"{result['qa']['evidence_verified']}/{result['qa']['evidence_total']}",
        "node_origins": result["qa"].get("node_origins"),
        "edge_origins": result["qa"].get("edge_origins"),
        "coverage": result["qa"].get("paragraph_coverage"),
        "queries": result["qa"]["queries_executed"],
        "errors": result["qa"]["errors"], "out": args.out,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return summary


def verify(args: argparse.Namespace) -> int:
    qa_path = os.path.join(args.out, "qa_report.json")
    g_path = os.path.join(args.out, "graph.json")
    if not (os.path.exists(qa_path) and os.path.exists(g_path)):
        print("verify: missing graph.json or qa_report.json")
        return 2
    qa = read_json(qa_path)
    g = read_json(g_path)
    st = g.get("stats") or {}
    print(f"nodes={st.get('nodes')} edges={st.get('edges')} cross_source={st.get('cross_source_nodes')} "
          f"evidence={qa.get('evidence_verified')}/{qa.get('evidence_total')} "
          f"queries={qa.get('queries_executed')} errors={qa.get('errors')}")
    for issue in (qa.get("issues") or [])[:10]:
        print(f" - {issue.get('severity')}: {issue.get('kind')} {issue.get('name') or ''} {issue.get('detail')}")
    ok = (qa.get("errors") == 0 and st.get("nodes", 0) > 0 and st.get("edges", 0) > 0
          and qa.get("queries_executed", 0) >= 3)
    return 0 if ok else 1


def fixlist(args: argparse.Namespace) -> int:
    qa_path = os.path.join(args.out, "qa_report.json")
    if not os.path.exists(qa_path):
        print("fixlist: run apply first")
        return 2
    qa = read_json(qa_path)
    paragraphs = _read_jsonl(os.path.join(args.work, "paragraphs.jsonl"))
    pindex = _para_index(paragraphs)
    errors = [i for i in qa.get("issues") or [] if i.get("severity") == "error"]
    if not errors:
        print(json.dumps({"fixlist": 0, "note": "无错误级问题"}, ensure_ascii=False))
        return 0
    lines = [f"# 修复工作单：{len(errors)} 条错误级问题\n",
             "逐条修正 graph_edits.jsonl 中对应的行（或删除），重跑 apply 与 verify。\n"]
    for i, issue in enumerate(errors[:30], 1):
        lines.append(f"## {i}. {issue.get('kind')} · {issue.get('name') or ''}")
        lines.append(f"原因：{issue.get('detail')}")
        if issue.get("kind") == "evidence_unverified":
            detail = str(issue.get("detail") or "")
            sid_pid = detail.split(":")[0]
            if "/" in sid_pid:
                sid, pid = sid_pid.split("/", 1)
                para = pindex.get((sid.strip(), pid.strip()))
                if para:
                    lines.append("该段落原文（quote 必须逐字出自这里）：")
                    lines.append("```text")
                    lines.append(para["text"][:1200])
                    lines.append("```")
        lines.append("")
    print("\n".join(lines))
    return 0


def query(args: argparse.Namespace) -> int:
    g_path = os.path.join(args.out, "graph.json")
    if not os.path.exists(g_path):
        print("query: graph.json not found (run apply first)")
        return 2
    g = read_json(g_path)
    q = query_mod.Querier(g)
    path = None
    if args.path:
        parts = args.path.split("->") if "->" in args.path else args.path.split(",")
        if len(parts) == 2:
            path = [parts[0].strip(), parts[1].strip()]
    res = q.run(subject=args.subject or "", relation=args.relation or "",
                object_=args.object or "", ntype=args.type or "",
                source=args.source or "", neighbors_of=args.neighbors or "",
                path=path, text=args.text or "")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res.get("determined") else 1


def doctor() -> int:
    import shutil
    info = {
        "pdftotext": shutil.which("pdftotext"),
        "soffice": shutil.which("soffice") or shutil.which("libreoffice"),
        "skill_version": SKILL_VERSION,
    }
    print(json.dumps(info, ensure_ascii=False, indent=1))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="paper_kg")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_io(p, existing=False):
        p.add_argument("--case", default="/input/case.json")
        p.add_argument("--input", default="/input")
        p.add_argument("--work", default="/app/work")
        p.add_argument("--out", default="/app/output")
        p.add_argument("--batch-size", type=int, default=12)
        p.add_argument("--deck", default="auto", choices=["auto", "0", "1"])
        p.add_argument("--no-render", action="store_true")
        p.add_argument("--no-autodraft", action="store_true")
        if existing:
            p.add_argument("--existing", default="")

    p = sub.add_parser("prepare")
    add_io(p)
    a = sub.add_parser("apply")
    a.add_argument("--work", default="/app/work")
    a.add_argument("--out", default="/app/output")
    a.add_argument("--deck", default="auto", choices=["auto", "0", "1"])
    a.add_argument("--no-render", action="store_true")
    a.add_argument("--existing", default="")
    r = sub.add_parser("run")
    add_io(r)
    u = sub.add_parser("update")
    add_io(u, existing=True)
    v = sub.add_parser("verify")
    v.add_argument("--out", default="/app/output")
    f = sub.add_parser("fixlist")
    f.add_argument("--work", default="/app/work")
    f.add_argument("--out", default="/app/output")
    w = sub.add_parser("worksheet")
    w.add_argument("--work", default="/app/work")
    w.add_argument("--start", type=int, default=0)
    w.add_argument("--count", type=int, default=12)
    q = sub.add_parser("query")
    q.add_argument("--out", default="/app/output")
    q.add_argument("--text", default="")
    q.add_argument("--subject", default="")
    q.add_argument("--relation", default="")
    q.add_argument("--object", default="")
    q.add_argument("--type", default="")
    q.add_argument("--source", default="")
    q.add_argument("--neighbors", default="")
    q.add_argument("--path", default="")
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
        apply(args)
        return 0
    if args.cmd == "update":
        if not args.existing:
            print("update: --existing OUT_DIR of a previous run is required")
            return 2
        prep = prepare(args)
        if prep.get("status") == "blocked":
            return 2
        print(json.dumps({
            "next": "增量构建：按 worksheet 翻译新材料的图操作写入 graph_edits.jsonl，然后运行：",
            "command": f"python3 scripts/paper_kg.py apply --work {args.work} --out {args.out} --existing {args.existing}",
            "note": "既有节点编号全部保留，新节点续编；合并与冲突自动记录",
        }, ensure_ascii=False))
        return 0
    if args.cmd == "verify":
        return verify(args)
    if args.cmd == "fixlist":
        return fixlist(args)
    if args.cmd == "worksheet":
        paragraphs = _read_jsonl(os.path.join(args.work, "paragraphs.jsonl"))
        print(ws_mod.worksheet(paragraphs, args.start, args.count,
                               graph_mod.NODE_TYPES, list(graph_mod.RELATION_VOCAB)))
        return 0
    if args.cmd == "query":
        return query(args)
    if args.cmd == "doctor":
        return doctor()
    return 1


if __name__ == "__main__":
    sys.exit(main())
