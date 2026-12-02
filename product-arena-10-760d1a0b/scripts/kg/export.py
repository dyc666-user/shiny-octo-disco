"""Assemble deliverables: graph.json, flat CSVs, executed queries, QA, result.json."""
from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, List, Optional

from . import query as query_mod
from .textio import write_json, write_text


def write_csvs(graph: Dict[str, Any], out_dir: str) -> None:
    with open(os.path.join(out_dir, "nodes.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "name", "type", "aliases", "sources", "evidence_count", "note"])
        for n in graph.get("nodes") or []:
            w.writerow([n["id"], n["name"], n["type"], "; ".join(n.get("aliases") or []),
                        "; ".join(f"{s['source_id']}/{s['paragraph_id']}" for s in n.get("sources") or []),
                        len(n.get("evidence") or []), n.get("note") or ""])
    with open(os.path.join(out_dir, "edges.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "subject", "relation", "object", "value", "condition",
                    "attribution", "support", "conflict_group", "evidence"])
        for e in graph.get("edges") or []:
            w.writerow([e["id"], e["subject_name"], e["relation"], e["object_name"],
                        e.get("value") or "", e.get("condition") or "",
                        e.get("attribution") or "", e.get("support") or "",
                        e.get("conflict_group") or "",
                        "; ".join(f"{ev['source_id']}/{ev['paragraph_id']}"
                                  for ev in e.get("evidence") or [])])


def run_queries(graph: Dict[str, Any], case: Dict[str, Any], limit: int = 6) -> List[Dict[str, Any]]:
    """Execute case-provided questions, then top up with defaults to >= 3."""
    executed: List[Dict[str, Any]] = []
    q = query_mod.Querier(graph)
    questions: List[str] = []
    for key in ("questions", "queries", "query_questions"):
        val = case.get(key)
        if isinstance(val, list):
            questions.extend(str(v) for v in val if str(v).strip())
        elif isinstance(val, str) and val.strip():
            questions.append(val.strip())
    for text in questions[:limit]:
        executed.append({"label": f"case: {text}", "origin": "case", "result": q.run(text=text)})
    if len(executed) < 3:
        for d in query_mod.default_queries(graph):
            d["origin"] = "auto"
            executed.append(d)
            if len(executed) >= 3:
                break
    return executed


def render_queries_md(executed: List[Dict[str, Any]]) -> str:
    lines = ["# 已执行查询与证据\n"]
    for i, item in enumerate(executed, 1):
        res = item["result"]
        lines.append(f"## Q{i}（{item.get('origin', 'case')}）{item['label']}\n")
        if not res.get("determined"):
            lines.append(f"**无法确定**：{res.get('undetermined_note')}\n")
            continue
        lines.append(f"命中边 {res.get('edge_count', len(res.get('edges') or []))} 条\n")
        if res.get("node"):
            n = res["node"]
            lines.append(f"节点 [{n['id']}] {n['name']}（{n['type']}）")
            for ev in res.get("evidence") or []:
                lines.append(f"- 证据 {ev['source_id']}/{ev['paragraph_id']}"
                             f"（verified={ev['verified']}）：{ev['quote']}")
            lines.append("")
        for e in (res.get("edges") or [])[:10]:
            s, o = e["subject"], e["object"]
            val = f"，值 {e['value']}" if e.get("value") else ""
            cond = f"，条件 {e['condition']}" if e.get("condition") else ""
            cg = f"，冲突组 {e['conflict_group']}" if e.get("conflict_group") else ""
            lines.append(f"- [{e['edge']}] {s['name']} —{e['relation']}→ {o['name']}{val}{cond}{cg}")
            for ev in e.get("evidence") or []:
                lines.append(f"  - 证据 {ev['source_id']}/{ev['paragraph_id']}"
                             f"（verified={ev['verified']}）：{ev['quote']}")
        lines.append("")
    return "\n".join(lines)


def render_report_md(graph: Dict[str, Any], qa: Dict[str, Any],
                     executed: List[Dict[str, Any]]) -> str:
    st = graph.get("stats") or {}
    lines = ["# 知识图谱构建报告\n"]
    lines.append(f"- 节点 {st.get('nodes', 0)}，边 {st.get('edges', 0)}，"
                 f"跨篇对齐节点 {st.get('cross_source_nodes', 0)}")
    lines.append(f"- 类型分布：" + "，".join(f"{k}={v}" for k, v in (st.get("by_type") or {}).items() if v))
    lines.append(f"- 合并记录 {st.get('merges', 0)} 条；不得合并 {st.get('non_merges', 0)} 条；"
                 f"跨篇冲突 {st.get('conflicts', 0)} 组")
    ver = qa.get("evidence_verified", 0)
    tot = qa.get("evidence_total", 0)
    lines.append(f"- 证据核验 {ver}/{tot} 通过；错误级问题 {qa.get('errors', 0)} 条")
    no, eo = qa.get("node_origins") or {}, qa.get("edge_origins") or {}
    if no or eo:
        lines.append(f"- 来源构成：节点 agent={no.get('agent', 0)}/auto={no.get('auto', 0)}，"
                     f"边 agent={eo.get('agent', 0)}/auto={eo.get('auto', 0)}")
    if qa.get("paragraph_coverage") is not None:
        lines.append(f"- 段落覆盖：{qa.get('paragraphs_cited')}/{qa.get('paragraphs_total')}"
                     f"（{qa['paragraph_coverage']:.0%}）段落被图谱证据引用\n")
    if graph.get("merge_log"):
        lines.append("## 合并依据（节选）\n")
        for m in graph["merge_log"][:10]:
            lines.append(f"- {m.get('merged_name') or m.get('merged')} → {m.get('into')}：{m.get('reason')}")
        lines.append("")
    if graph.get("non_merges"):
        lines.append("## 不得合并（同名异物 / 仅共享通用术语）\n")
        for m in graph["non_merges"][:10]:
            lines.append(f"- {m.get('a')} × {m.get('b')}：{m.get('reason')}")
        lines.append("")
    if graph.get("conflicts"):
        lines.append("## 跨篇冲突（双方保留，不合成一个结论）\n")
        for c in graph["conflicts"][:10]:
            lines.append(f"- [{c['group']}] {c['subject']} —{c['relation']}→ {c['object']}：")
            for v in c.get("variants") or []:
                lines.append(f"  - {v['edge']}：值 {v.get('value') or '—'}，"
                             f"条件 {v.get('condition') or '—'}，来源 {'/'.join(v.get('sources') or [])}")
        lines.append("")
    lines.append(f"## 查询\n\n已执行 {len(executed)} 个查询，详见 `queries.md`。")
    return "\n".join(lines)


def build_qa(graph_obj, executed: List[Dict[str, Any]],
             total_paragraphs: int = 0) -> Dict[str, Any]:
    issues = list(graph_obj.issues)
    g = graph_obj.to_dict()
    ev_total = 0
    ev_verified = 0
    cited_paras = set()
    for n in g["nodes"]:
        for e in n.get("evidence") or []:
            ev_total += 1
            ev_verified += 1 if e.get("verified") else 0
            if e.get("verified"):
                cited_paras.add((e.get("source_id"), e.get("paragraph_id")))
    for e in g["edges"]:
        for ev in e.get("evidence") or []:
            ev_total += 1
            ev_verified += 1 if ev.get("verified") else 0
            if ev.get("verified"):
                cited_paras.add((ev.get("source_id"), ev.get("paragraph_id")))
    node_ids = {n["id"] for n in g["nodes"]}
    for e in g["edges"]:
        if e["subject"] not in node_ids or e["object"] not in node_ids:
            issues.append({"kind": "orphan_edge", "severity": "error",
                           "detail": f"{e['id']} references missing node"})
    errors = sum(1 for i in issues if i.get("severity") == "error")
    warns = sum(1 for i in issues if i.get("severity") == "warn")
    node_origins: Dict[str, int] = {}
    for n in g["nodes"]:
        node_origins[n.get("origin") or "agent"] = node_origins.get(n.get("origin") or "agent", 0) + 1
    edge_origins: Dict[str, int] = {}
    for e in g["edges"]:
        edge_origins[e.get("origin") or "agent"] = edge_origins.get(e.get("origin") or "agent", 0) + 1
    coverage = round(len(cited_paras) / total_paragraphs, 4) if total_paragraphs else None
    return {
        "evidence_total": ev_total,
        "evidence_verified": ev_verified,
        "queries_executed": len(executed),
        "queries_determined": sum(1 for x in executed if x["result"].get("determined")),
        "node_origins": node_origins,
        "edge_origins": edge_origins,
        "paragraph_coverage": coverage,
        "paragraphs_cited": len(cited_paras),
        "paragraphs_total": total_paragraphs,
        "errors": errors,
        "warnings": warns,
        "issues": issues[:200],
    }


def assemble(case: Dict[str, Any], ctx: Dict[str, Any], graph_obj, out_dir: str,
             contract_spec: Dict[str, Any], apply_contract,
             deck_builder=None, update_report: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    g = graph_obj.to_dict()
    executed = run_queries(g, ctx.get("case") or {})
    total_paras = int(ctx.get("paragraphs") or 0) + int(ctx.get("_prev_paragraphs_total") or 0)
    qa = build_qa(graph_obj, executed, total_paragraphs=total_paras)

    write_json(os.path.join(out_dir, "graph.json"), g)
    write_csvs(g, out_dir)
    write_json(os.path.join(out_dir, "queries.json"), executed)
    write_text(os.path.join(out_dir, "queries.md"), render_queries_md(executed))
    write_text(os.path.join(out_dir, "kg_report.md"), render_report_md(g, qa, executed))
    write_json(os.path.join(out_dir, "qa_report.json"), qa)

    uncertainty: List[str] = list(ctx.get("warnings") or [])
    if qa["errors"]:
        uncertainty.append(f"{qa['errors']} 条错误级问题未解决（见 qa_report.json）")
    if not g["nodes"]:
        uncertainty.append("未构建任何节点（graph_edits.jsonl 为空或全部未通过核验）")
    undetermined = [x for x in executed if not x["result"].get("determined")]
    if undetermined:
        uncertainty.append(f"{len(undetermined)} 个查询无图中证据支持，已如实标注无法确定")

    status = "success"
    if not g["nodes"] or not g["edges"]:
        status = "partial"
    if qa["errors"] or qa["evidence_verified"] < qa["evidence_total"]:
        status = "partial"
    if not ctx.get("paragraphs"):
        status = "blocked"

    result: Dict[str, Any] = {
        "case_id": ctx.get("case_id") or "unknown",
        "status": status,
        "task": ctx.get("task") or "",
        "graph": {
            "nodes": g["stats"]["nodes"], "edges": g["stats"]["edges"],
            "by_type": g["stats"]["by_type"],
            "cross_source_nodes": g["stats"]["cross_source_nodes"],
            "merges": g["stats"]["merges"], "non_merges": g["stats"]["non_merges"],
            "conflicts": g["stats"]["conflicts"],
            "graph_json": "graph.json", "nodes_csv": "nodes.csv", "edges_csv": "edges.csv",
        },
        "nodes": g["nodes"],
        "edges": g["edges"],
        "queries": executed,
        "merge_log": g["merge_log"],
        "non_merges": g["non_merges"],
        "conflicts": g["conflicts"],
        "qa": qa,
        "verification": {
            "evidence_total": qa["evidence_total"],
            "evidence_verified": qa["evidence_verified"],
            "queries_executed": qa["queries_executed"],
            "errors": qa["errors"], "warnings": qa["warnings"],
        },
        "sources": ctx.get("sources") or [],
        "uncertainty": uncertainty,
        "change_log": ctx.get("change_log") or [],
        "position_note": "位置为来源材料的段落 ID（JATS/材料 JSON）；PDF 回退路径标记为抽取页索引，不声称是印刷页码。",
    }
    if update_report:
        result["update"] = update_report
    if deck_builder is not None:
        view = {"case_id": result["case_id"], "graph": result["graph"], "qa": qa,
                "queries": executed, "nodes": g["nodes"], "edges": g["edges"],
                "conflicts": g["conflicts"], "merge_log": g["merge_log"],
                "sources": result["sources"], "uncertainty": uncertainty}
        built = deck_builder(view, out_dir)
        result["slides"] = built

    mapped, cmap = apply_contract(result, contract_spec)
    for key, value in mapped.items():
        if value in (None, "", [], {}) and key in result and result[key] not in (None, "", [], {}):
            continue
        result[key] = value
    result["contract_map"] = cmap
    write_json(os.path.join(out_dir, "result.json"), result)
    return result
