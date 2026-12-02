"""Query engine over the built graph.

Every query returns: matched edges/nodes, the evidence behind them (source_id,
paragraph_id, short quote), and an explicit ``determined`` flag.  A query with
no supporting edge is answered as *undetermined* — never guessed.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

REL_KEYWORDS = [
    ("OUTPERFORMS", r"优于|超过|胜过|outperform|surpass|better than"),
    ("IMPROVES", r"改进|提升|improv|enhanc|boost"),
    ("COMPARES_WITH", r"比较|对比|compar|versus|vs"),
    ("CONTRADICTS", r"矛盾|冲突|不一致|contradict|inconsistent"),
    ("SUPPORTS", r"支持|证实|support|confirm"),
    ("USES", r"使用|用了|利用|基于.*(?:方法|材料|数据)|use[sd]?|employ|adopt"),
    ("PROPOSES", r"提出|引入|propos|introduc|present"),
    ("EVALUATES_ON", r"评测|评估|测试|evaluat|benchmark|test"),
    ("ACHIEVES", r"达到|取得|achiev|reach|attain"),
    ("REPORTS", r"报告|表明|发现|report|show|find|observ"),
    ("BASED_ON", r"基于|扩展自|based on|extend"),
    ("CAUSES", r"导致|引起|cause|lead to|result in"),
    ("MEASURES", r"测量|量化|measur|quantif"),
    ("IS_A", r"是什么|属于|is a|is an"),
]

_SUPERLATIVE = re.compile(r"(最高|最好|最佳|最大|最强|最低|最差|最小|best|highest|largest|top|lowest|worst)", re.I)
_NUMVAL = re.compile(r"(\d+(?:\.\d+)?)")


class Querier:
    def __init__(self, graph: Dict[str, Any]):
        self.nodes = {n["id"]: n for n in graph.get("nodes") or []}
        self.edges = graph.get("edges") or []
        self.by_name: Dict[str, str] = {}
        for n in self.nodes.values():
            self.by_name[n["name"].lower()] = n["id"]
            for a in n.get("aliases") or []:
                self.by_name.setdefault(str(a).lower(), n["id"])

    def _node_ref(self, nid: str) -> Dict[str, Any]:
        n = self.nodes.get(nid) or {}
        return {"id": nid, "name": n.get("name"), "type": n.get("type")}

    @staticmethod
    def _numval(value: str) -> Optional[float]:
        m = _NUMVAL.search(value or "")
        return float(m.group(1)) if m else None

    @staticmethod
    def _ev_ref(ev: Dict[str, Any]) -> Dict[str, Any]:
        return {"source_id": ev.get("source_id"), "paragraph_id": ev.get("paragraph_id"),
                "quote": (ev.get("quote") or "")[:160], "verified": ev.get("verified"),
                "section": ev.get("section") or ""}

    def _edge_out(self, e: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "edge": e["id"], "subject": self._node_ref(e["subject"]),
            "relation": e["relation"], "object": self._node_ref(e["object"]),
            "value": e.get("value") or "", "condition": e.get("condition") or "",
            "attribution": e.get("attribution"), "support": e.get("support"),
            "conflict_group": e.get("conflict_group"),
            "evidence": [self._ev_ref(ev) for ev in e.get("evidence") or []],
        }

    def find_entity(self, name: str) -> Optional[str]:
        low = name.strip().lower()
        if low in self.by_name:
            return self.by_name[low]
        best = None
        for n in self.nodes.values():
            names = [n["name"]] + [str(a) for a in n.get("aliases") or []]
            for nm in names:
                nl = nm.lower()
                if low and (low in nl or nl in low) and len(low) >= 3:
                    if best is None or len(nm) < len(self.nodes[best]["name"]):
                        best = n["id"]
        return best

    def run(self, subject: str = "", relation: str = "", object_: str = "",
            ntype: str = "", source: str = "", neighbors_of: str = "",
            path: Optional[List[str]] = None, text: str = "") -> Dict[str, Any]:
        if text:
            return self._run_text(text)
        if path and len(path) == 2:
            return self._run_path(path[0], path[1])
        sid = self.find_entity(subject) if subject else None
        oid = self.find_entity(object_) if object_ else None
        if subject and not sid:
            return self._undetermined(f"entity '{subject}' not in graph", locals())
        if object_ and not oid:
            return self._undetermined(f"entity '{object_}' not in graph", locals())
        nid = self.find_entity(neighbors_of) if neighbors_of else None
        if neighbors_of and not nid:
            return self._undetermined(f"entity '{neighbors_of}' not in graph", locals())
        edges = []
        for e in self.edges:
            if sid and e["subject"] != sid and e["object"] != sid:
                continue
            if oid and e["object"] != oid and e["subject"] != oid:
                continue
            if nid and e["subject"] != nid and e["object"] != nid:
                continue
            if relation and e["relation"] != relation.upper():
                continue
            if source and source not in (e.get("sources") or []):
                continue
            if ntype:
                sn = self.nodes.get(e["subject"], {})
                on = self.nodes.get(e["object"], {})
                if sn.get("type") != ntype and on.get("type") != ntype:
                    continue
            edges.append(e)
        if not edges:
            return self._undetermined("no edge matches the filters", locals())
        nodes = sorted({e["subject"] for e in edges} | {e["object"] for e in edges})
        return {
            "determined": True,
            "query": {k: v for k, v in (("subject", subject), ("relation", relation),
                                        ("object", object_), ("type", ntype),
                                        ("source", source), ("neighbors_of", neighbors_of)) if v},
            "edges": [self._edge_out(e) for e in edges[:25]],
            "subgraph_nodes": [self._node_ref(n) for n in nodes[:40]],
            "edge_count": len(edges),
        }

    def _run_text(self, text: str) -> Dict[str, Any]:
        mentioned = []
        low = text.lower()
        for name, nid in sorted(self.by_name.items(), key=lambda kv: -len(kv[0])):
            if len(name) >= 3 and name in low and nid not in mentioned:
                mentioned.append(nid)
        relation = ""
        for rel, pat in REL_KEYWORDS:
            if re.search(pat, text, re.I):
                relation = rel
                break
        if _SUPERLATIVE.search(text) and relation not in ("ACHIEVES", "OUTPERFORMS"):
            relation = "ACHIEVES"  # 最高/最低 questions compare achieved values
        edges = []
        for e in self.edges:
            if mentioned and e["subject"] not in mentioned and e["object"] not in mentioned:
                continue
            if relation and e["relation"] != relation:
                continue
            edges.append(e)
        if not edges:
            return {"determined": False, "query": {"text": text},
                    "matched_entities": [self._node_ref(n) for n in mentioned[:10]],
                    "relation_guess": relation or None,
                    "undetermined_note": "图中没有支持该问题的边；如实报告无法确定，不猜测",
                    "edges": [], "subgraph_nodes": []}
        aggregate = None
        sup = _SUPERLATIVE.search(text)
        if sup:
            want_max = sup.group(1).lower() not in ("lowest", "worst", "min")
            if re.search(r"最低|最差|最小", text):
                want_max = False
            valued = [(self._numval(e.get("value")), e) for e in edges]
            valued = [(v, e) for v, e in valued if v is not None]
            if valued:
                v0, e0 = (max if want_max else min)(valued, key=lambda t: t[0])
                aggregate = {"kind": "max_value" if want_max else "min_value",
                             "answer_edge": self._edge_out(e0),
                             "candidates_compared": len(valued),
                             "note": "按边 value 的数值比较；冲突组双方均参与比较，未融合"}
        nodes = sorted({e["subject"] for e in edges} | {e["object"] for e in edges})
        return {
            "determined": True, "query": {"text": text},
            "matched_entities": [self._node_ref(n) for n in mentioned[:10]],
            "relation_guess": relation or None,
            "aggregate": aggregate,
            "edges": [self._edge_out(e) for e in edges[:25]],
            "subgraph_nodes": [self._node_ref(n) for n in nodes[:40]],
            "edge_count": len(edges),
        }

    def _run_path(self, a: str, b: str, max_depth: int = 3) -> Dict[str, Any]:
        a_id, b_id = self.find_entity(a), self.find_entity(b)
        if not a_id or not b_id:
            return self._undetermined(f"path endpoint missing ('{a}' or '{b}')", {"path": [a, b]})
        adj: Dict[str, List[Dict[str, Any]]] = {}
        for e in self.edges:
            adj.setdefault(e["subject"], []).append(e)
            adj.setdefault(e["object"], []).append(e)
        frontier = [(a_id, [])]
        seen = {a_id}
        found = None
        while frontier and not found:
            nxt = []
            for nid, trail in frontier:
                if len(trail) >= max_depth:
                    continue
                for e in adj.get(nid, []):
                    other = e["object"] if e["subject"] == nid else e["subject"]
                    if other in seen:
                        continue
                    t2 = trail + [e]
                    if other == b_id:
                        found = t2
                        break
                    seen.add(other)
                    nxt.append((other, t2))
                if found:
                    break
            frontier = nxt
        if not found:
            return self._undetermined(f"no path within depth {max_depth}", {"path": [a, b]})
        return {
            "determined": True, "query": {"path": [a, b]},
            "edges": [self._edge_out(e) for e in found],
            "subgraph_nodes": [self._node_ref(n) for n in
                               sorted({e["subject"] for e in found} | {e["object"] for e in found})],
            "path_length": len(found),
        }

    def _undetermined(self, note: str, query: Dict[str, Any]) -> Dict[str, Any]:
        q = {k: v for k, v in (("subject", query.get("subject")), ("relation", query.get("relation")),
                               ("object", query.get("object_")), ("neighbors_of", query.get("neighbors_of")),
                               ("path", query.get("path")), ("text", query.get("text"))) if v}
        return {"determined": False, "query": q, "undetermined_note": note,
                "edges": [], "subgraph_nodes": []}


def default_queries(graph: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Three fallback queries when the case provides no explicit questions.

    Later fallbacks are generic enough to always run; a query without support
    is still a real executed query and reports *undetermined* honestly.
    """
    q = Querier(graph)
    out: List[Dict[str, Any]] = []
    deg: Dict[str, int] = {}
    for e in graph.get("edges") or []:
        deg[e["subject"]] = deg.get(e["subject"], 0) + 1
        deg[e["object"]] = deg.get(e["object"], 0) + 1
    if deg:
        top = max(deg, key=deg.get)
        name = q.nodes[top]["name"]
        out.append({"label": "auto: neighbors of the highest-degree node",
                    "result": q.run(neighbors_of=name)})
    rel_edges = [e for e in graph.get("edges") or [] if e["relation"] in ("OUTPERFORMS", "IMPROVES")]
    if rel_edges:
        out.append({"label": "auto: all OUTPERFORMS/IMPROVES edges with evidence",
                    "result": q.run(relation="OUTPERFORMS")})
    cross = [n for n in graph.get("nodes") or []
             if len({s.get("source_id") for s in n.get("sources", [])}) > 1]
    if cross:
        n0 = cross[0]
        out.append({"label": "auto: a cross-paper aligned node and its per-paper evidence",
                    "result": {
                        "determined": True,
                        "query": {"cross_source_node": n0["name"]},
                        "node": {"id": n0["id"], "name": n0["name"], "type": n0["type"],
                                 "aliases": n0.get("aliases") or []},
                        "evidence": [{"source_id": ev.get("source_id"),
                                      "paragraph_id": ev.get("paragraph_id"),
                                      "quote": (ev.get("quote") or "")[:160],
                                      "verified": ev.get("verified")}
                                     for ev in n0.get("evidence") or []][:8],
                        "edges": [], "subgraph_nodes": [],
                    }})
    if len(out) < 3:
        by_type: Dict[str, int] = {}
        for n in graph.get("nodes") or []:
            by_type[n.get("type", "other")] = by_type.get(n.get("type", "other"), 0) + 1
        if by_type:
            common = max(by_type, key=by_type.get)
            out.append({"label": f"auto: all relations involving a '{common}' node",
                        "result": q.run(ntype=common)})
    if len(out) < 3 and graph.get("edges"):
        rel_counts: Dict[str, int] = {}
        for e in graph["edges"]:
            rel_counts[e["relation"]] = rel_counts.get(e["relation"], 0) + 1
        top_rel = max(rel_counts, key=rel_counts.get)
        out.append({"label": f"auto: all {top_rel} edges with evidence",
                    "result": q.run(relation=top_rel)})
    if len(out) < 3 and graph.get("nodes"):
        n0 = graph["nodes"][0]
        out.append({"label": f"auto: relations of node {n0['name']} (may be undetermined)",
                    "result": q.run(neighbors_of=n0["name"])})
    return out[:3]
