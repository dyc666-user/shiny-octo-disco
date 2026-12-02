"""Graph store: nodes, edges, normalization, merge, conflicts, evidence QA.

Hard rules enforced here (they encode the task's honesty requirements):

- every node and edge must carry at least one evidence item whose quote is a
  verbatim (or whitespace/hyphen-normalized) substring of the referenced
  paragraph; unverifiable evidence is an error, never silently accepted;
- merges only happen on an exact normalized-name match with a compatible type,
  or on an explicit agent ``merge`` op with a recorded reason; look-alike
  pairs the agent rejects are recorded in ``non_merges``;
- the same (subject, relation, object) with different values or conditions
  from different papers is a ``conflict``: both edges stay, values are never
  averaged or fused, and each keeps its own source;
- node ids are stable: incremental updates continue the id sequence and never
  renumber existing nodes.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

NODE_TYPES = ["paper", "researcher", "material", "method", "task", "metric",
              "dataset", "conclusion", "other"]

RELATION_VOCAB: Dict[str, Dict[str, Any]] = {
    "PROPOSES": {"direction": "subject->object", "subjects": ["paper", "method", "researcher"],
                 "objects": ["method", "material", "task", "dataset"],
                 "description": "提出/引入（论文或作者提出某方法、材料、任务）"},
    "USES": {"direction": "subject->object", "subjects": ["paper", "method"],
             "objects": ["method", "material", "dataset", "metric"],
             "description": "使用了某方法/材料/数据/指标"},
    "EVALUATES_ON": {"direction": "subject->object", "subjects": ["paper", "method"],
                     "objects": ["dataset", "task", "material"],
                     "description": "在某数据集/任务/材料上评测"},
    "OUTPERFORMS": {"direction": "subject->object", "subjects": ["method", "material"],
                    "objects": ["method", "material"],
                    "description": "性能优于（方向：主体优于客体）"},
    "IMPROVES": {"direction": "subject->object", "subjects": ["method", "material"],
                 "objects": ["method", "metric", "material", "task"],
                 "description": "改进了某指标/方法"},
    "COMPARES_WITH": {"direction": "symmetric", "subjects": ["method", "material", "paper"],
                      "objects": ["method", "material", "paper"],
                      "description": "与……比较（不含优劣结论）"},
    "SUPPORTS": {"direction": "subject->object", "subjects": ["paper", "conclusion", "method"],
                 "objects": ["conclusion", "method", "paper"],
                 "description": "证据支持某结论"},
    "CONTRADICTS": {"direction": "subject->object", "subjects": ["paper", "conclusion", "method"],
                    "objects": ["conclusion", "method", "paper"],
                    "description": "与某结论/结果矛盾"},
    "REPORTS": {"direction": "subject->object", "subjects": ["paper"],
                "objects": ["conclusion", "metric", "method", "material"],
                "description": "论文报告了某结果/对象（含转述他人时需标注）"},
    "ACHIEVES": {"direction": "subject->object", "subjects": ["method", "material", "paper"],
                 "objects": ["metric", "task", "conclusion"],
                 "description": "达到某数值/状态"},
    "BASED_ON": {"direction": "subject->object", "subjects": ["method"],
                 "objects": ["method", "material"],
                 "description": "基于/扩展自"},
    "CAUSES": {"direction": "subject->object", "subjects": ["method", "material", "condition"],
               "objects": ["conclusion", "metric"],
               "description": "导致某结果"},
    "MEASURES": {"direction": "subject->object", "subjects": ["metric", "method", "paper"],
                 "objects": ["material", "method", "task"],
                 "description": "测量/量化"},
    "IS_A": {"direction": "subject->object", "subjects": ["method", "material", "dataset", "task"],
             "objects": ["method", "material", "dataset", "task", "other"],
             "description": "类别/定义"},
}

_WS = re.compile(r"\s+")
_NONALNUM = re.compile(r"[^a-z0-9 一-鿿]+")  # keep CJK: Chinese names must not collide at ""
_DASHES = str.maketrans({"‐": "-", "‑": "-", "–": "-", "—": "-", "−": "-"})
_CITE = re.compile(r"\[[\d,\s\-–]+\]|\([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s*\d{4}[a-z]?\)")
_SELF = re.compile(r"\b(we|our|us)\b", re.I)
REL_CUES = {rel: re.compile(pat, re.I) for rel, pat in [
    ("OUTPERFORMS", r"outperform|surpass|better than|exceed|superior"),
    ("IMPROVES", r"improv|enhanc|boost|increas|raise"),
    ("COMPARES_WITH", r"compar|versus|vs\."),
    ("CONTRADICTS", r"contradict|in contrast|contrary|inconsistent|unlike"),
    ("SUPPORTS", r"support|confirm|consistent|corroborat|demonstrat"),
    ("USES", r"us(e|es|ed|ing)|employ|adopt|leverag|utiliz|appl|based on"),
    ("PROPOSES", r"propos|introduc|present|develop|design"),
    ("EVALUATES_ON", r"evaluat|benchmark|test.*on|assess"),
    ("ACHIEVES", r"achiev|reach|obtain|attain|yield"),
    ("REPORTS", r"report|show|find|found|observ|reveal|indicat|suggest"),
    ("BASED_ON", r"based on|deriv|extend|inspired|built upon"),
    ("CAUSES", r"cause|lead.*to|result.*in|induc|trigger|attribut"),
    ("MEASURES", r"measur|quantif|estimat|determin"),
    ("IS_A", r"\bis\b|\bare\b|denote|refer|known as|termed|called"),
]}


def normalize_quote(text: str) -> str:
    t = (text or "").translate(_DASHES)
    return _WS.sub(" ", t).strip()


def canon(name: str) -> str:
    t = normalize_quote(name).lower().translate(_DASHES).replace("-", " ")
    t = _NONALNUM.sub(" ", t)
    t = _WS.sub(" ", t).strip()
    words = t.split()
    if words and len(words[-1]) > 3 and words[-1].endswith("s") and not words[-1].endswith("ss"):
        words[-1] = words[-1][:-1]
    return " ".join(words)


def attribution(quote: str) -> str:
    if _SELF.search(quote or ""):
        return "self"
    if _CITE.search(quote or ""):
        return "reported"
    return "unknown"


class Graph:
    def __init__(self, existing: Optional[Dict[str, Any]] = None):
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self.merge_log: List[Dict[str, Any]] = []
        self.non_merges: List[Dict[str, Any]] = []
        self.conflicts: List[Dict[str, Any]] = []
        self.by_canon: Dict[str, str] = {}
        self.by_canon_all: Dict[str, List[str]] = {}
        self.alias_map: Dict[str, str] = {}
        self.issues: List[Dict[str, Any]] = []
        self._n_counter = 0
        self._r_counter = 0
        if existing:
            self._load(existing)

    def register_acronyms(self, pairs: Dict[str, str]) -> None:
        """Link expansion ↔ acronym so either form resolves to the same node.

        The link only fires when the corpus itself defines the pair, e.g.
        "Residual Network (ResNet)"; it never invents equivalences.
        """
        for expansion, acr in (pairs or {}).items():
            a, b = canon(expansion), canon(acr)
            if a and b and a != b:
                self.alias_map.setdefault(a, b)
                self.alias_map.setdefault(b, a)

    def _canon_variants(self, name: str) -> List[str]:
        c = canon(name)
        out = [c]
        alt = self.alias_map.get(c)
        if alt:
            out.append(alt)
        return out

    # ---------- persistence / incremental ----------
    def _load(self, data: Dict[str, Any]) -> None:
        for n in data.get("nodes") or []:
            self.nodes[n["id"]] = n
            c = n.get("canon") or canon(n.get("name", ""))
            self.by_canon.setdefault(c, n["id"])
            self.by_canon_all.setdefault(c, []).append(n["id"])
            m = re.match(r"N(\d+)$", n["id"])
            if m:
                self._n_counter = max(self._n_counter, int(m.group(1)))
        self.edges = list(data.get("edges") or [])
        for e in self.edges:
            m = re.match(r"R(\d+)$", e.get("id", ""))
            if m:
                self._r_counter = max(self._r_counter, int(m.group(1)))
        self.merge_log = list(data.get("merge_log") or [])
        self.non_merges = list(data.get("non_merges") or [])
        self.conflicts = list(data.get("conflicts") or [])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": [self.nodes[k] for k in sorted(self.nodes)],
            "edges": self.edges,
            "merge_log": self.merge_log,
            "non_merges": self.non_merges,
            "conflicts": self.conflicts,
            "stats": {
                "nodes": len(self.nodes),
                "edges": len(self.edges),
                "by_type": {t: sum(1 for n in self.nodes.values() if n.get("type") == t)
                            for t in NODE_TYPES},
                "merges": len(self.merge_log),
                "non_merges": len(self.non_merges),
                "conflicts": len(self.conflicts),
                "cross_source_nodes": sum(1 for n in self.nodes.values()
                                          if len({s.get("source_id") for s in n.get("sources", [])}) > 1),
            },
        }

    # ---------- evidence ----------
    def _verify_evidence(self, ev: Dict[str, Any], para_index: Dict[Tuple[str, str], Dict[str, Any]],
                         relation: Optional[str] = None) -> Dict[str, Any]:
        sid = str(ev.get("source_id") or "")
        pid = str(ev.get("paragraph_id") or "")
        quote = str(ev.get("quote") or "")
        para = para_index.get((sid, pid))
        out = {"source_id": sid, "paragraph_id": pid, "quote": quote,
               "verified": False, "match": "none", "support": "none"}
        if not para:
            out["error"] = "paragraph not found"
            return out
        hay = normalize_quote(para["text"]).lower()
        needle = normalize_quote(quote).lower()
        if not needle:
            out["error"] = "empty quote"
            return out
        if needle in hay:
            out["verified"] = True
            out["match"] = "normalized" if normalize_quote(quote) not in para["text"] else "exact"
        else:
            out["error"] = "quote not found in paragraph"
            return out
        if relation and relation in REL_CUES:
            out["support"] = "direct" if REL_CUES[relation].search(quote) else "indirect"
        elif relation:
            out["support"] = "indirect"
        else:
            out["support"] = "direct"
        out["attribution"] = attribution(quote)
        out["section"] = para.get("section") or ""
        if para.get("page"):
            out["extractor_page"] = para["page"]
        return out

    # ---------- nodes ----------
    def _new_node_id(self) -> str:
        self._n_counter += 1
        return f"N{self._n_counter:04d}"

    def add_entity(self, edit: Dict[str, Any], para_index: Dict[Tuple[str, str], Dict[str, Any]],
                   origin: str = "agent") -> str:
        name = str(edit.get("name") or "").strip()
        ntype = str(edit.get("type") or "other").strip().lower()
        if not name:
            self.issues.append({"kind": "entity_no_name", "severity": "error",
                                "detail": str(edit)[:120]})
            return ""
        if ntype not in NODE_TYPES:
            self.issues.append({"kind": "entity_type_unknown", "severity": "warn", "name": name,
                                "detail": f"type '{ntype}' not in vocabulary, kept as 'other'"})
            ntype = "other"
        c = canon(name)
        ev_in = edit.get("evidence") or []
        evs = [self._verify_evidence(e, para_index) for e in ev_in if isinstance(e, dict)]
        if not evs:
            self.issues.append({"kind": "entity_no_evidence", "severity": "error", "name": name,
                                "detail": "entity without evidence is not accepted"})
            return ""
        bad = [e for e in evs if not e["verified"]]
        for e in bad:
            self.issues.append({"kind": "evidence_unverified", "severity": "error", "name": name,
                                "detail": f"{e['source_id']}/{e['paragraph_id']}: {e.get('error')}"})
        if not any(e["verified"] for e in evs):
            # an entity whose only evidence cannot be verified is not admitted:
            # admitting it would let a fabricated quote mint a node
            self.issues.append({"kind": "entity_rejected", "severity": "error", "name": name,
                                "detail": "no verified evidence; entity not admitted to the graph"})
            return ""

        existing_id = None
        matched_variant = None
        for v in self._canon_variants(name):
            if v in self.by_canon:
                existing_id = self.by_canon[v]
                matched_variant = v
                break
        if existing_id:
            node = self.nodes[existing_id]
            if node["type"] == ntype or ntype == "other" or node["type"] == "other":
                if node["type"] == "other" and ntype != "other":
                    node["type"] = ntype
                for a in edit.get("aliases") or []:
                    if a and a not in node["aliases"] and canon(a) != c:
                        node["aliases"].append(a)
                if name != node["name"] and name not in node["aliases"]:
                    node["aliases"].append(name)
                node["evidence"].extend(evs)
                for e in evs:
                    src = {"source_id": e["source_id"], "paragraph_id": e["paragraph_id"]}
                    if src not in node["sources"]:
                        node["sources"].append(src)
                reason = "normalized name match"
                if matched_variant and matched_variant != c:
                    reason = "acronym pair defined in corpus"
                self.merge_log.append({"action": "auto_merge", "into": existing_id,
                                       "merged_name": name, "reason": reason,
                                       "origin": origin})
                return existing_id
            new_id = self._new_node_id()
            self.non_merges.append({"a": existing_id, "b": new_id, "name": name,
                                    "reason": f"same normalized name, different types "
                                              f"({self.nodes[existing_id]['type']} vs {ntype})",
                                    "origin": origin})
        else:
            new_id = self._new_node_id()

        node = {
            "id": new_id, "name": name, "canon": c, "type": ntype,
            "aliases": [a for a in (edit.get("aliases") or []) if a and canon(a) != c],
            "evidence": evs,
            "sources": [],
            "note": str(edit.get("note") or ""),
            "origin": origin,
        }
        seen_src = set()
        for e in evs:
            key = (e["source_id"], e["paragraph_id"])
            if key not in seen_src:
                seen_src.add(key)
                node["sources"].append({"source_id": e["source_id"], "paragraph_id": e["paragraph_id"]})
        self.nodes[new_id] = node
        self.by_canon[c] = new_id if c not in self.by_canon else self.by_canon[c]
        self.by_canon_all.setdefault(c, []).append(new_id)
        return new_id

    def resolve_name(self, name: str, para_index: Dict[Tuple[str, str], Dict[str, Any]],
                     evidence: List[Dict[str, Any]], type_hint: str = "") -> Tuple[str, bool]:
        """Resolve a relation endpoint to a node id.

        Same-name nodes (e.g. Delta the dataset vs Delta the method) are
        disambiguated by an optional ``type_hint`` from the relation edit;
        without a hint the first-created node wins and a warn is recorded.
        """
        cands: List[str] = []
        for v in self._canon_variants(name):
            for nid in self.by_canon_all.get(v, []):
                if nid not in cands:
                    cands.append(nid)
        if cands:
            if len(cands) > 1:
                if type_hint:
                    typed = [nid for nid in cands if self.nodes[nid].get("type") == type_hint]
                    if typed:
                        return typed[0], False
                self.issues.append({"kind": "ambiguous_name", "severity": "warn", "name": name,
                                    "detail": f"{len(cands)} nodes share this name; used {cands[0]}. "
                                              f"Add subject_type/object_type to the relation edit to disambiguate."})
            return cands[0], False
        nid = self.add_entity({"name": name, "type": type_hint or "other", "evidence": evidence},
                              para_index, origin="auto")
        if nid:
            self.issues.append({"kind": "auto_node", "severity": "warn", "name": name,
                                "detail": "relation endpoint had no explicit entity; created type=other"})
        return nid, True

    # ---------- edges ----------
    def add_relation(self, edit: Dict[str, Any], para_index: Dict[Tuple[str, str], Dict[str, Any]],
                     origin: str = "agent") -> str:
        rel = str(edit.get("relation") or "").strip().upper()
        subj = str(edit.get("subject") or "").strip()
        obj = str(edit.get("object") or "").strip()
        if not subj or not obj or not rel:
            self.issues.append({"kind": "relation_incomplete", "severity": "error",
                                "detail": str(edit)[:120]})
            return ""
        spec = RELATION_VOCAB.get(rel)
        if not spec:
            self.issues.append({"kind": "relation_type_unknown", "severity": "warn", "name": rel,
                                "detail": "relation not in controlled vocabulary, kept"})
        ev_in = edit.get("evidence") or []
        if not ev_in:
            self.issues.append({"kind": "relation_no_evidence", "severity": "error",
                                "name": f"{subj}-{rel}->{obj}",
                                "detail": "relation without evidence is not accepted"})
            return ""
        evs = [self._verify_evidence(e, para_index, relation=rel) for e in ev_in if isinstance(e, dict)]
        for e in evs:
            if not e["verified"]:
                self.issues.append({"kind": "evidence_unverified", "severity": "error",
                                    "name": f"{subj}-{rel}->{obj}",
                                    "detail": f"{e['source_id']}/{e['paragraph_id']}: {e.get('error')}"})
        if not any(e["verified"] for e in evs):
            self.issues.append({"kind": "relation_rejected", "severity": "error",
                                "name": f"{subj}-{rel}->{obj}",
                                "detail": "no verified evidence; relation not admitted to the graph"})
            return ""
        s_id, _ = self.resolve_name(subj, para_index, ev_in, str(edit.get("subject_type") or ""))
        o_id, _ = self.resolve_name(obj, para_index, ev_in, str(edit.get("object_type") or ""))
        if not s_id or not o_id:
            return ""
        value = str(edit.get("value") or "")
        condition = str(edit.get("condition") or "")
        src_ids = sorted({e["source_id"] for e in ev_in})
        for e in self.edges:
            if (e["subject"] == s_id and e["relation"] == rel and e["object"] == o_id
                    and e.get("value") == value and e.get("condition") == condition
                    and sorted({ev["source_id"] for ev in e["evidence"]}) == src_ids):
                return e["id"]  # exact duplicate
        self._r_counter += 1
        rid = f"R{self._r_counter:04d}"
        edge = {
            "id": rid, "subject": s_id, "subject_name": subj, "relation": rel,
            "object": o_id, "object_name": obj,
            "direction": (spec or {}).get("direction", "subject->object"),
            "value": value, "condition": condition,
            "qualifier": str(edit.get("qualifier") or ""),
            "evidence": evs,
            "sources": src_ids,
            "attribution": "self" if any(e.get("attribution") == "self" for e in evs)
                           else ("reported" if any(e.get("attribution") == "reported" for e in evs) else "unknown"),
            "support": "direct" if any(e.get("support") == "direct" for e in evs) else "indirect",
            "origin": origin,
        }
        for other in self.edges:
            if (other["subject"] == s_id and other["relation"] == rel and other["object"] == o_id
                    and (other.get("value") != value or other.get("condition") != condition)
                    and other["sources"] != src_ids):
                group = other.get("conflict_group") or f"CF{len(self.conflicts) + 1:03d}"
                other["conflict_group"] = group
                edge["conflict_group"] = group
                self.conflicts.append({
                    "group": group, "subject": subj, "relation": rel, "object": obj,
                    "variants": [
                        {"edge": other["id"], "value": other.get("value"),
                         "condition": other.get("condition"), "sources": other["sources"]},
                        {"edge": rid, "value": value, "condition": condition, "sources": src_ids},
                    ],
                    "resolution": "kept both; values from different papers are never fused",
                })
                break
        self.edges.append(edge)
        return rid

    # ---------- explicit merge / no-merge ops ----------
    def apply_merge(self, edit: Dict[str, Any], origin: str = "agent") -> bool:
        frm = canon(str(edit.get("from") or ""))
        into = canon(str(edit.get("into") or ""))
        if not frm or not into or frm not in self.by_canon or into not in self.by_canon:
            self.issues.append({"kind": "merge_unresolvable", "severity": "error",
                                "detail": str(edit)[:160]})
            return False
        a_id, b_id = self.by_canon[frm], self.by_canon[into]
        if a_id == b_id:
            return True
        node, alias_node = self.nodes[b_id], self.nodes[a_id]
        if node["type"] != alias_node["type"] and "other" not in (node["type"], alias_node["type"]):
            self.non_merges.append({"a": into, "b": a_id, "name": alias_node["name"],
                                    "reason": f"merge rejected: different types "
                                              f"({node['type']} vs {alias_node['type']})",
                                    "origin": origin})
            self.issues.append({"kind": "merge_rejected", "severity": "error",
                                "detail": f"{alias_node['name']} -> {node['name']}: type mismatch"})
            return False
        if alias_node["name"] not in node["aliases"]:
            node["aliases"].append(alias_node["name"])
        node["aliases"].extend(a for a in alias_node["aliases"] if a not in node["aliases"])
        node["evidence"].extend(alias_node["evidence"])
        for s in alias_node["sources"]:
            if s not in node["sources"]:
                node["sources"].append(s)
        for e in self.edges:
            if e["subject"] == a_id:
                e["subject"] = b_id
            if e["object"] == a_id:
                e["object"] = b_id
        del self.nodes[a_id]
        self.by_canon[frm] = b_id
        if frm in self.by_canon_all:
            rest = [x for x in self.by_canon_all[frm] if x != a_id]
            self.by_canon_all[frm] = rest if rest else [b_id]
        self.merge_log.append({"action": "agent_merge", "into": b_id, "merged": a_id,
                               "reason": str(edit.get("reason") or ""), "origin": origin})
        return True

    def apply_no_merge(self, edit: Dict[str, Any], origin: str = "agent") -> None:
        self.non_merges.append({
            "a": str(edit.get("a") or ""), "b": str(edit.get("b") or ""),
            "reason": str(edit.get("reason") or ""), "origin": origin,
        })
