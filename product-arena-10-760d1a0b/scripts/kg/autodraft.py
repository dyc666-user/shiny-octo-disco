"""Auto-draft graph ops from deterministic candidate extraction.

Every drafted op carries a verbatim evidence quote (the exact sentence it was
derived from), so the same builder verification applies: no verified evidence,
no graph entry.  Auto-drafting keeps a minimal useful graph even when the
agent's budget runs out; the agent then reviews worksheets, removes wrong
drafts with ``drop`` ops, and adds what the patterns missed.

Precision policy:
* only high-precision relation cues are drafted (OUTPERFORMS / IMPROVES /
  ACHIEVES / EVALUATES_ON / PROPOSES / USES / BASED_ON / COMPARES_WITH);
* a negated cue ("does not outperform") is never drafted as the relation;
* "We propose X" recovers the paper node as subject — only for PROPOSES;
* single capitalized words that only ever appear sentence-initially are
  treated as discourse words, not entities;
* ACHIEVES prefers a metric object ("accuracy", "BLEU") when one is named.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .candidates import ENTITY_HINTS, RELATION_RES, spot_entities

# IS_A stays agent-only: a bare "is" matches far more often than it defines.
AUTO_RELS = {"OUTPERFORMS", "IMPROVES", "ACHIEVES", "EVALUATES_ON",
             "PROPOSES", "USES", "BASED_ON", "COMPARES_WITH", "REPORTS"}
TYPE_UNIFY_RELS = {"OUTPERFORMS", "COMPARES_WITH", "IMPROVES"}

# endpoint type constraints from assets/relation_types.csv; "other" entries are
# admitted only when the surface form looks like a real proper noun (_SOLID)
_REL_ENDPOINTS: Dict[str, Tuple[set, set]] = {
    "PROPOSES": ({"paper", "method", "researcher"}, {"method", "material", "task", "dataset"}),
    "USES": ({"paper", "method"}, {"method", "material", "dataset", "metric"}),
    "EVALUATES_ON": ({"paper", "method"}, {"dataset", "task", "material"}),
    "OUTPERFORMS": ({"method", "material"}, {"method", "material"}),
    "IMPROVES": ({"method", "material"}, {"method", "metric", "material", "task"}),
    "COMPARES_WITH": ({"method", "material", "paper"}, {"method", "material", "paper"}),
    "ACHIEVES": ({"method", "material", "paper"}, {"metric", "task", "conclusion", "dataset"}),
    "BASED_ON": ({"method"}, {"method", "material"}),
    "REPORTS": ({"paper"}, {"conclusion", "metric", "method", "material"}),
    "IS_A": ({"method", "material", "dataset", "task"},
             {"method", "material", "dataset", "task", "other"}),
}
_SOLID = re.compile(r"[a-z][A-Z]|[A-Z]{2}|\d")
_CJK = re.compile(r"[一-鿿]")
_WE_ANY = re.compile(r"\b(?:we|our(?:\s+[\w\-]+){0,3})\s+(?:also\s+|first\s+|then\s+|further\s+)?"
                     r"(evaluat\w+|test\w+|benchmark\w*|train\w+|us\w+|adopt\w+|employ\w+|"
                     r"report\w+|show|achiev\w*|reach\w*|obtain\w+|attain\w*|"
                     r"propos\w+|introduc\w+|present\w*)\b|"
                     r"(?:本文|本工作|本研究|我们)(?:提出|引入|使用|采用|评测|评估|报告|表明|复现|达到|取得)", re.I)


def _solid(name: str) -> bool:
    """Proper-noun-looking surface: camelCase, acronym shape, digits, or CJK."""
    return bool(_SOLID.search(name) or _CJK.search(name))

# CJK full-width stops split without a following space; Latin stops need one
_SENT_SPLIT = re.compile(r"(?<=[。！？；])|(?<=[.!?;])\s+|\n+")
_VALUE = re.compile(r"(\d+(?:\.\d+)?)\s*(%|percent|percentage points?|points?|×|"
                    r"GFLOPs?|gflops?|ms|s\b|seconds?|hours?|epochs?|GB|MB|M\b|B\b|K\b)?")
_ON_PHRASE = re.compile(r"\b(on|under|with|for|using)\s+(?:the\s+|a\s+|an\s+)?"
                        r"([A-Z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,2})")
_WE_START = re.compile(r"^\s*(we|this paper|this work|this study|here|in this paper|in this work)\b", re.I)
_NEG = re.compile(r"(?:do(?:es)?\s+not|did\s+not|not|never|no|cannot|can\'t|"
                  r"fail(?:s|ed)?\s+to|without|rather than|instead of)\s+$", re.I)
_JUNK = re.compile(r"^(et al|i\.e|e\.g|cf|aka|resp|vs|etc|ibid)$", re.I)
_FUNC_BEFORE = re.compile(r"(?:^|[^A-Za-z])(?:the|a|an|of|with|as|by|on|in|using|use|used|via|"
                          r"over|than|from|between|against|to|for|and|or|both)\s+$", re.I)

STOP_EXTRA = set("""Compared Under Prior Training Using When While After Before During Following Given
Note Here Overall Finally First Second Third Next Then Recently Currently Specifically Notably Importantly
Additionally Furthermore Moreover Meanwhile Concretely Intuitively Formally Generally Typically Empirically
Theoretically Practically Experimentally Results Discussion Conclusion Abstract Introduction Related""".split())


def _canon(name: str) -> str:
    t = re.sub(r"\s+", " ", (name or "").strip().lower())
    t = re.sub(r"[\-_/]", " ", t)
    t = re.sub(r"[^\w ]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if t.endswith("s") and len(t) > 3 and not t.endswith("ss"):
        t = t[:-1]
    return t


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text or "") if len(s.strip()) >= 12]


_VERB_AFTER = re.compile(
    r"^\s*(?:is|are|was|were|be|been|has|have|had|do|does|did|uses?|used|using|"
    r"reach(?:es|ed)?|achiev(?:es|ed|e)|improv(?:es|ed|e)|outperform\w*|beats?|"
    r"show(?:s|ed)?|report(?:s|ed)?|propos(?:es|ed|e)|introduc(?:es|ed|e)|"
    r"evaluat(?:es|ed|e)|train(?:s|ed)?|test(?:s|ed)?|yield(?:s|ed)?|attains?|"
    r"obtain(?:s|ed)?|gives|gave|provid(?:es|ed)|offers?|maintains?|keeps?|kept|"
    r"reduc(?:es|ed|e)|increas(?:es|ed|e)|lowers?|boosts?|enhanc(?:es|ed|e)|"
    r"surpass(?:es|ed)?|exceeds?|presents?(?:ed)?|develops?(?:ed)?|designs?(?:ed)?|"
    r"constructs?(?:ed)?|stacks?(?:ed)?|adds?(?:ed)?|takes|took|makes|made|gets?|"
    r"runs?|performs?(?:ed)?|produces?(?:d)?|requires?(?:d)?|needs?(?:ed)?|"
    r"follows?(?:ed)?|contains?(?:ed)?|includ(?:es|ed)|drops?(?:ed)?|stays?(?:ed)?|"
    r"remains?(?:ed)?|eases?(?:d)?|helps?(?:ed)?|allows?(?:ed)?|enables?(?:d)?|"
    r"works?(?:ed)?|falls?|fell|grows?|scales?(?:d)?|leads?|led|caus(?:es|ed)|"
    r"measur(?:es|ed|e)|compar(?:es|ed|e)|supports?(?:ed)?|contradicts?(?:ed)?|"
    r"extends?(?:ed)?|builds?|built|adopts?(?:ed)?|employs?(?:ed)?|leverages?(?:d)?|"
    r"utilizes?(?:d)?|applies|applied|relies|rely|relied|derives?(?:d)?|"
    r"generalizes?(?:d)?|consists?(?:ed)?|comprises?(?:d)?|sits?|exceeds?)\b", re.I)
_APPOS_OPEN = {"a", "an", "the", "our", "this", "that", "new", "novel", "these", "such"}


def _type_for(name: str, sentence: str, hint: str, acr_pairs: Dict[str, str]) -> str:
    for typ, rx in ENTITY_HINTS.items():
        if rx.search(name):
            return typ
    if "formula?" in hint:
        return "material"
    for expansion, acr in acr_pairs.items():
        if name == acr or name == expansion:
            for typ, rx in ENTITY_HINTS.items():
                if rx.search(expansion):
                    return typ
            return "method"
    # following context only: "X, a residual module" (apposition) or
    # "TinyVision-10 dataset" (category noun).  A verb right after the name
    # means the following words are the predicate, never the type.
    m = re.search(re.escape(name) + r"\b[,\s]+([\w\-]+(?:[\s,]+[\w\-]+){0,3})", sentence)
    if m:
        ctx = m.group(1)
        first = re.split(r"[\s,]+", ctx.strip())[0].lower()
        if not _VERB_AFTER.match(ctx):
            for typ, rx in ENTITY_HINTS.items():
                if rx.search(ctx) and (first in _APPOS_OPEN or rx.search(ctx.split()[0])):
                    return typ
    if "type:" in hint:
        m3 = re.search(r"type:(\w+)", hint)
        if m3:
            return m3.group(1)
    return "other"


def _mid_sentence_ok(name: str, paragraphs: List[Dict[str, Any]]) -> bool:
    """A single capitalized word is kept only with proper-noun evidence:
    camelCase/all-caps shape, a mid-sentence occurrence after a function word,
    or capitalized occurrences in at least two paragraphs.  Sentence-initial
    discourse words ("Training", "Compared", "Prior") fail all three."""
    if _CJK.search(name):
        return True  # CJK terms have no case/position signal at all
    if " " in name or not re.fullmatch(r"[A-Z][A-Za-z\-]*", name):
        return True
    if re.search(r"[a-z][A-Z]|[A-Z]{2}", name):
        return True  # EchoBlock, ResNet, BLEU-shaped names are proper nouns
    rx = re.compile(r".{0,40}\b" + re.escape(name) + r"\b")
    caps_hits = 0
    for p in paragraphs:
        text = p.get("text") or ""
        for m in rx.finditer(text):
            prefix = m.group(0)[: m.group(0).rfind(name)]
            if _FUNC_BEFORE.search(prefix + " "):
                return True
            # count only mid-sentence occurrences: sentence-initial caps are not evidence
            abs_start = m.end() - len(name)
            prev = text[:abs_start].rstrip()
            if prev and prev[-1] not in ".?!:;" and not prev.endswith("("):
                caps_hits += 1
    return caps_hits >= 2


def draft_ops(paragraphs: List[Dict[str, Any]],
              acr_pairs: Dict[str, str],
              titles: Optional[Dict[str, str]] = None,
              max_entities: int = 120,
              max_relations: int = 200) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    titles = titles or {}
    sents_by_key: Dict[Tuple[str, str], List[str]] = {}
    ents_by_key: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    ent_info: Dict[str, Dict[str, Any]] = {}

    for p in paragraphs:
        key = (p["source_id"], str(p["paragraph_id"]))
        sents = _sentences(p.get("text") or "")
        sents_by_key[key] = sents
        cands = spot_entities(p.get("text") or "")
        kept: List[Dict[str, Any]] = []
        for c in cands:
            name = c["name"].strip()
            if len(name) < 2 or len(name.split()) > 5 or _JUNK.match(name):
                continue
            if re.match(r"^\d", name) or re.search(r"\d\s+\d", name):
                continue  # table-cell fragments like "3x3", "ResNet 56 0"
            if name.split()[0] in STOP_EXTRA:
                continue
            k = _canon(name)
            if len(k) < 2:
                continue
            sent = next((s for s in sents if name in s), "")
            if not sent:
                continue
            if name not in acr_pairs and name not in acr_pairs.values() \
                    and not _mid_sentence_ok(name, paragraphs):
                continue
            typ = _type_for(name, sent, c.get("hint") or "", acr_pairs)
            kept.append({"name": name, "key": k, "type": typ, "sent": sent})
        # prefix-dedup inside a paragraph: "Residual" absorbed by "Residual Network"
        names = [e["name"] for e in kept]
        kept = [e for e in kept if not any(
            other != e["name"] and other.startswith(e["name"] + " ") for other in names)]
        for e in kept:
            info = ent_info.setdefault(e["key"], {
                "name": e["name"], "types": {}, "mentions": 0,
                "sources": set(), "per_source": {}, "occurrences": [],
                "first": (p["source_id"], str(p["paragraph_id"]), e["sent"])})
            info["mentions"] += 1
            info["sources"].add(p["source_id"])
            info["types"][e["type"]] = info["types"].get(e["type"], 0) + 1
            info["occurrences"].append({"type": e["type"], "sid": p["source_id"],
                                        "pid": str(p["paragraph_id"]), "sent": e["sent"]})
            if p["source_id"] not in info["per_source"]:
                info["per_source"][p["source_id"]] = (str(p["paragraph_id"]), e["sent"])
        ents_by_key[key] = kept

    # ---- relation drafts first (needed for type unification) ----
    def _gtype(e: Optional[Dict[str, Any]]) -> str:
        """Global (dominant) type beats the occurrence-level guess."""
        if not e:
            return ""
        gi = ent_info.get(e["key"])
        if gi:
            non_other = [t for t in (gi.get("types") or {}) if t != "other"]
            if non_other:
                return max(non_other, key=lambda t: gi["types"][t])
            return gi.get("forced_type") or "other"
        return e.get("type") or ""

    def _etype(e: Optional[Dict[str, Any]]) -> str:
        """Occurrence-level type wins when known; else the global dominant type."""
        if not e:
            return ""
        occ = e.get("type") or ""
        return occ if occ != "other" else _gtype(e)

    def _admits(e: Optional[Dict[str, Any]], allowed: set, solid_ok: bool = False) -> bool:
        if not e:
            return False
        et = _etype(e)
        if et in allowed:
            return True
        # untyped proper nouns only fill comparison-object slots
        return (solid_ok and et == "other" and _solid(e["name"])
                and bool(allowed & {"method", "material", "dataset", "task"}))

    # ---- pass A: collect sentence-level relation candidates (no filtering) ----
    raw: List[Dict[str, Any]] = []
    proposed: Dict[str, Dict[str, Any]] = {}  # sid -> first proposed method entity
    for p in paragraphs:
        key = (p["source_id"], str(p["paragraph_id"]))
        sid = p["source_id"]
        ents = ents_by_key.get(key) or []
        for sent in sents_by_key.get(key) or []:
            if "@" in sent or sum(sent.count(ch) for ch in "∗†‡") >= 2:
                continue  # author/affiliation blocks
            if len(re.findall(r"\d+(?:\.\d+)?", sent)) >= 6:
                continue  # column-spliced table rows are not prose
            if re.search(r"[A-Za-z]- [A-Za-z]", sent):
                continue  # pdftotext line-break splice ("regular- ization"); never in clean text
            sent_ents = [e for e in ents if e["name"] in sent]
            sent_ents.sort(key=lambda e: sent.find(e["name"]))  # positional order
            drafted_in_sent = 0
            for rel, rx in RELATION_RES:
                if drafted_in_sent >= 2:
                    break  # at most two relation candidates per sentence
                if rel not in AUTO_RELS:
                    continue
                m = rx.search(sent)
                if not m:
                    continue
                if _NEG.search(sent[: m.start()]):
                    continue  # "does not outperform" is not OUTPERFORMS
                before = [e for e in sent_ents if sent.find(e["name"]) < m.start()]
                after = [e for e in sent_ents if sent.find(e["name"]) >= m.end()]
                subj = before[-1] if before else None
                obj = after[0] if after else None
                we_hit = bool(_WE_START.match(sent) or _WE_ANY.search(sent))
                # the proposed-method registry must not depend on manifest titles:
                # "We propose X" marks X as this source's method even without a paper node
                if rel == "PROPOSES" and we_hit and obj is not None:
                    ot0 = obj.get("type") or ""
                    gt0 = _gtype(obj)
                    # positive method evidence required: "We present experiments on X"
                    # must not register a dataset as the proposed method
                    if ot0 in ("method", "material") or gt0 in ("method", "material"):
                        proposed.setdefault(sid, obj)
                # value first: ACHIEVES needs it to accept a dataset object
                # numbers inside an entity name ("WMT 2014 English-French") are not values
                ent_spans = []
                for e in sent_ents:
                    start = 0
                    while True:
                        j = sent.find(e["name"], start)
                        if j < 0:
                            break
                        ent_spans.append((j, j + len(e["name"])))
                        start = j + 1
                value = ""
                for vm in _VALUE.finditer(sent, m.end()):
                    if vm.start() - m.end() >= 80:
                        break
                    prev = sent[vm.start() - 1] if vm.start() > 0 else " "
                    if prev.isalnum() or prev in "-_.[(":
                        continue  # identifier part (TinyVision-10, v1.2) or [n] citation / (1) eq
                    if any(s0 <= vm.start() < e0 for s0, e0 in ent_spans):
                        continue  # number belongs to a named entity, not a measurement
                    value = vm.group(0).strip()
                    break
                # ACHIEVES/IMPROVES prefer a metric object named in the sentence
                if rel in ("ACHIEVES", "IMPROVES"):
                    mm = ENTITY_HINTS["metric"].search(sent, m.end())
                    if mm:
                        metric_word = mm.group(0)
                        mk = _canon(metric_word)
                        obj = {"name": metric_word, "key": mk, "type": "metric"}
                        ent_info.setdefault(mk, {"name": metric_word, "types": {"metric": 1},
                                                 "mentions": 0, "sources": {sid},
                                                 "per_source": {sid: (str(p["paragraph_id"]), sent)},
                                                 "occurrences": [],
                                                 "first": (sid, str(p["paragraph_id"]), sent)})
                condition = ""
                om = _ON_PHRASE.search(sent, m.end())
                if om:
                    phrase = om.group(2).strip()
                    if any(e["name"] == phrase or _canon(e["name"]) == _canon(phrase)
                           for e in sent_ents):
                        condition = f"{om.group(1)} {phrase}"
                raw.append({"rel": rel, "subj": subj, "obj": obj, "after": after,
                            "we_hit": we_hit, "value": value, "condition": condition,
                            "sid": sid, "pid": str(p["paragraph_id"]), "sent": sent})
                drafted_in_sent += 1

    # ---- pass B: cross-relation type inference, then endpoint enforcement ----
    # an untyped entity compared with (or achieving against) a typed one inherits
    # the comparison peer type: PlainNet in "EchoBlock outperforms PlainNet" is a method
    for r in raw:
        if r["rel"] in TYPE_UNIFY_RELS:
            for a, b in ((r["subj"], r["obj"]), (r["obj"], r["subj"])):
                if a and b and _etype(a) in ("method", "material") and _etype(b) == "other":
                    gi = ent_info.get(b["key"])
                    if gi is not None:
                        t = _etype(a)
                        gi["types"][t] = gi.get("types", {}).get(t, 0) + 2
        if r["rel"] in ("ACHIEVES", "IMPROVES") and r["subj"] and r["obj"] \
                and _etype(r["subj"]) == "other" and _etype(r["obj"]) in ("metric", "dataset", "task"):
            gi = ent_info.get(r["subj"]["key"])
            if gi is not None:
                gi["types"]["method"] = gi.get("types", {}).get("method", 0) + 2

    rel_ops: List[Dict[str, Any]] = []
    seen_rel = set()
    per_para: Dict[Any, int] = {}
    for r in raw:
        if len(rel_ops) >= max_relations or per_para.get((r["sid"], r["pid"]), 0) >= 4:
            continue
        rel, subj, obj = r["rel"], r["subj"], r["obj"]
        sid, sent = r["sid"], r["sent"]
        we_hit = r["we_hit"]
        if rel in ("PROPOSES", "REPORTS") and we_hit and titles.get(sid) and obj is not None:
            # "We propose/report X": the paper itself is the subject
            subj = {"name": titles[sid], "key": _canon(titles[sid]), "type": "paper"}
        elif subj is None and we_hit and rel in ("EVALUATES_ON", "USES", "ACHIEVES") \
                and proposed.get(sid):
            subj = proposed[sid]
        s_ok, o_ok = _REL_ENDPOINTS.get(rel, (set(), set()))
        obj_solid_ok = rel in ("OUTPERFORMS", "COMPARES_WITH", "IMPROVES")
        if subj is not None and s_ok and not _admits(subj, s_ok):
            subj = None
        if obj is not None and o_ok and not _admits(obj, o_ok, obj_solid_ok):
            alt = next((e for e in r["after"] if e is not obj
                        and _admits(e, o_ok, obj_solid_ok)
                        and e["key"] != (subj or {}).get("key")), None)
            obj = alt
        if obj is not None and o_ok and not _admits(obj, o_ok, obj_solid_ok):
            obj = None
        if rel == "PROPOSES" and subj is not None and _etype(subj) not in ("paper", "researcher"):
            continue  # only the paper or a named person proposes in auto-draft
        if rel == "PROPOSES" and obj is not None and _etype(obj) not in ("method", "material"):
            continue  # "We present experiments on X" proposes no dataset; the object is the method
        if rel == "REPORTS" and (subj is None or _etype(subj) != "paper"):
            continue
        # a rejected sentence-neighbor subject falls back to the proposed method
        if subj is None and we_hit and rel in ("EVALUATES_ON", "USES", "ACHIEVES") \
                and proposed.get(sid):
            subj = proposed[sid]
        if rel == "ACHIEVES" and obj is not None and _etype(obj) not in ("metric", "conclusion") \
                and not (_etype(obj) in ("dataset", "task") and r["value"]):
            continue  # "achieves 86.2% on TinyVision-10" is fine; "achieves X" vague is not
        if subj is None or obj is None or subj["key"] == obj["key"]:
            continue
        rkey = (subj["key"], rel, obj["key"], sid)
        if rkey in seen_rel:
            continue
        seen_rel.add(rkey)
        rel_ops.append({"op": "relation", "subject": subj["name"], "relation": rel,
                        "object": obj["name"], "value": r["value"], "condition": r["condition"],
                        "subject_type": _etype(subj), "object_type": _etype(obj),
                        "origin": "auto",
                        "evidence": [{"source_id": sid, "paragraph_id": r["pid"],
                                      "quote": sent[:400]}]})
        per_para[(sid, r["pid"])] = per_para.get((sid, r["pid"]), 0) + 1

    # ---- dominant type + unification for compared peers ----
    def _dominant(e: Dict[str, Any]) -> str:
        non_other = {t: c for t, c in (e.get("types") or {}).items() if t != "other"}
        if non_other:
            return max(non_other, key=non_other.get)
        return "other"

    for o in rel_ops:
        if o["relation"] not in TYPE_UNIFY_RELS:
            continue
        si, oi = ent_info.get(_canon(o["subject"])), ent_info.get(_canon(o["object"]))
        if not si or not oi:
            continue
        sd, od = _dominant(si), _dominant(oi)
        if sd == "other" and od in ("method", "dataset", "material") and not si.get("forced_type"):
            si["forced_type"] = od
        elif od == "other" and sd in ("method", "dataset", "material") and not oi.get("forced_type"):
            oi["forced_type"] = sd

    # ---- entity ops (ranked by mention count, then document order) ----
    # conflicting types across occurrences (Delta the dataset vs Delta the
    # augmentation) are emitted as separate entities — the builder records the
    # non-merge; same-name same-type evidence spans sources for cross-paper
    # alignment.
    ops: List[Dict[str, Any]] = []
    ranked = sorted(ent_info.values(), key=lambda e: (-e["mentions"], e["first"][1]))
    budget = max_entities
    for e in ranked:
        if budget <= 0:
            break
        non_other = sorted({t for t in (e.get("types") or {}) if t != "other"})
        if len(non_other) > 1:
            for typ in non_other:
                occ = [o2 for o2 in e["occurrences"] if o2["type"] == typ]
                evs = [{"source_id": o2["sid"], "paragraph_id": o2["pid"], "quote": o2["sent"][:400]}
                       for o2 in occ[:3]]
                ops.append({"op": "entity", "name": e["name"], "type": typ, "aliases": [],
                            "origin": "auto", "evidence": evs})
                budget -= 1
            continue
        typ = e.get("forced_type") or (non_other[0] if non_other else "other")
        evs = [{"source_id": sid2, "paragraph_id": pid2, "quote": sent2[:400]}
               for sid2, (pid2, sent2) in list(e["per_source"].items())[:3]]
        ops.append({"op": "entity", "name": e["name"], "type": typ, "aliases": [],
                    "origin": "auto", "evidence": evs})
        budget -= 1
    # paper nodes (one per source with a title) so PROPOSES has a subject
    for sid, title in titles.items():
        if not title:
            continue
        sent, pid0 = "", ""
        for p in paragraphs:
            if p["source_id"] == sid:
                sent = (_sentences(p.get("text") or "") or [""])[0]
                pid0 = str(p["paragraph_id"])
                break
        if not pid0:
            continue
        ops.append({"op": "entity", "name": title, "type": "paper", "aliases": [], "origin": "auto",
                    "evidence": [{"source_id": sid, "paragraph_id": pid0, "quote": sent[:400]}]})
    ops.extend(rel_ops)
    stats = {"auto_entities": len([o for o in ops if o["op"] == "entity"]),
             "auto_relations": len(rel_ops),
             "candidate_pool": len(ent_info),
             "by_relation": {r: sum(1 for o in rel_ops if o["relation"] == r) for r in AUTO_RELS}}
    stats["by_relation"] = {k: v for k, v in stats["by_relation"].items() if v}
    return ops, stats
