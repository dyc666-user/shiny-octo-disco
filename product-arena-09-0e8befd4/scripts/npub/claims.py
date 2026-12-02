"""Claim splitting and assertion frames.

A claim is one sentence (or one clause of a compound sentence) that can be
judged true or false on its own.  Frames are heuristic: when a slot cannot be
filled, it stays empty instead of being invented, and the claim is marked
accordingly in the QA report.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .textio import normalize_keep_case, sentence_split

NUM = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|percent|BLEU|F1|mAP|IoU|dB|ms|s|x|×)?(?![a-zA-Z])", re.I)
METRIC = re.compile(r"\b(BLEU|accuracy|F1|perplexity|mAP|IoU|error rate|top-1|top-5|ROUGE|METEOR|precision|recall|speedup|coverage|score)\b", re.I)
CAUSAL = re.compile(r"\b(cause[sd]?|lead(?:s)? to|result(?:s)? in|due to|because)\b", re.I)
COMPARE = re.compile(r"\b(outperform\w*|surpass\w*|better than|worse than|compared (?:with|to)|than)\b", re.I)
CLAIMY = re.compile(r"\b(achiev\w*|improv\w*|reduc\w*|increas\w*|outperform\w*|surpass\w*|reach\w*|obtain\w*|report\w*|show\w*|demonstrat\w*|find\w*|propose\w*|introduc\w*|cause[sd]?|correlat\w*)\b", re.I)
NEGATION = re.compile(r"\b(not|no|never|cannot|without|lack\w*|fail\w*)\b", re.I)
CONDITION = re.compile(r"\b(on|with|for|in|under|using|across|over)\s+([^,;.]{3,80})", re.I)
DATASET = re.compile(r"\b(datasets?|corpus|corpora|benchmarks?|WMT|ImageNet|CIFAR|CoNLL|SQuAD|GLUE|WSJ)\b", re.I)

RELATIONS = [
    ("OUTPERFORMS", re.compile(r"\b(outperform\w*|surpass\w*|beat\w*|better than|exceed\w*|outpace\w*)\b", re.I)),
    ("SHOWS", re.compile(r"\b(show\w*|find\w*|demonstrat\w*|reveal\w*|observ\w*|indicate\w*|suggest\w*|confirm\w*)\b", re.I)),
    ("IMPROVES", re.compile(r"\b(improv\w*|enhanc\w*|boost\w*|ameliorat\w*)\b", re.I)),
    ("REDUCES", re.compile(r"\b(reduc\w*|decreas\w*|lower\w*|drop\w*|mitigat\w*|alleviat\w*|shorten\w*)\b", re.I)),
    ("INCREASES", re.compile(r"\b(increas\w*|rais\w*|grow\w*|augment\w*|amplif\w*)\b", re.I)),
    ("ACHIEVES", re.compile(r"\b(achiev\w*|reach\w*|obtain\w*|report\w*|score\w*|establish\w*|attain\w*)\b", re.I)),
    ("CAUSES", re.compile(r"\b(cause[sd]?|lead(?:s)? to|(?<!our )(?<!the )(?<!these )(?<!their )(?<!its )(?<!his )(?<!her )result(?:s)? in|give rise to|induc\w*|trigger\w*)\b", re.I)),
    ("EVALUATES", re.compile(r"\b(evaluat\w*|measur\w*|assess\w*|benchmark\w*|test\w*)\b", re.I)),
    ("HAS", re.compile(r"\b(have|has|had|contain\w*|include\w*|consist\w*|comprise\w*)\b", re.I)),
    ("CORRELATES_WITH", re.compile(r"\b(correlat\w*|associated with|associat\w* with)\b", re.I)),
    ("USES", re.compile(r"\b(us(?:e|es|ed|ing)|employ\w*|adopt\w*|fine-tun\w*|leverag\w*|utiliz\w*|rely on|depend\w* on|build\w* on)\b", re.I)),
    ("PROPOSES", re.compile(r"\b(propos\w*|introduc\w*|present\w*|develop\w*|design\w*|build\w*|construct\w*|describ\w*)\b", re.I)),
    ("IS_A", re.compile(r"\b(refers to|denotes|is defined as|are defined as|is an?|are an?|is known as|is termed)\b", re.I)),
    ("COMPARED_WITH", re.compile(r"\b(compar\w*)\b", re.I)),
    ("PREDICTS", re.compile(r"\b(predict\w*|forecast\w*|infer\w*|estimates?|estimated)\b", re.I)),
    ("LEARNS", re.compile(r"\b(learn\w*|train\w*|optimiz\w*|fit\w*|fine-tun\w*)\b", re.I)),
    ("GENERATES", re.compile(r"\b(generat\w*|produce\w*|yield\w*|synthesiz\w*|creat\w*)\b", re.I)),
    ("ENABLES", re.compile(r"\b(enabl\w*|allow\w*|facilitat\w*|permit\w*|support\w*)\b", re.I)),
    ("GENERALIZES", re.compile(r"\b(generaliz\w*|transfer\w*|extrapolat\w*|adapt\w*)\b", re.I)),
    ("ENCODES", re.compile(r"\b(encode[sd]|encoding|represents?|represented|representing|embeds|embedded|embedding|captures?|captured|capturing|extracts?|extracted|extracting|compute[sd]|computing)\b", re.I)),
]

STOP = set("""a an the this that these those we our it its their they he she of to in on for with by as at from and or but than which who whose
is are was were be been being has have had do does did can could may might will would should not no also such more most less least very
than then thus therefore however using used use show shows shown find finds found report reports reported""".split())


def relation_of(text: str) -> str:
    return relation_hit(text)[0]


def relation_hit(text: str) -> Tuple[str, str, int]:
    """Earliest finite relation verb; participial -ing forms are ranked last."""
    best: Tuple[str, str, int] = ("UNKNOWN", "", -1)
    best_rank = 10 ** 6
    for name, pat in RELATIONS:
        for m in pat.finditer(text):
            verb = m.group(0)
            rank = m.start()
            if verb.lower().endswith("ing") and not re.match(r"^[A-Z]", verb):
                rank += 5000  # "..., reducing X" is a subordinate clause, not the main verb
            if rank < best_rank:
                best, best_rank = (name, verb, m.start()), rank
            break  # first occurrence per relation is enough
    return best


def value_of(text: str) -> Optional[Dict[str, str]]:
    for m in NUM.finditer(text):
        unit = (m.group(2) or "").strip()
        tail = text[m.end():m.end() + 26]
        head = text[max(0, m.start() - 26):m.start()]
        if re.search(r"(?:Table|Figure|Fig\.?|Section|Sec\.?|Equation|Eq\.?|page|pp?\.|Chapter)\s*$",
                     head, re.I):
            continue  # "Table 4" / "Fig. 2" are locators, not measurements
        # unit attached, metric word after, or metric phrase before ("BLEU score of 41.0")
        metric_before = re.search(r"(?:BLEU|accuracy|F1|perplexity|mAP|IoU|ROUGE|METEOR|precision|"
                                  r"recall|error rate|top-\d|score|speedup)[\w\- ]{0,14}(?:of|=|:)\s*$",
                                  head, re.I)
        if unit or METRIC.search(tail) or metric_before:
            raw = f"{m.group(1)} {unit}".strip()
            return {"raw": raw, "number": m.group(1), "unit": unit}
    return None


EXTRA_COND = [
    re.compile(r"(after training for [\w\s.\-]{2,30})", re.I),
    re.compile(r"(on (?:one|two|three|four|eight|\d+)\s+(?:GPUs?|TPUs?|machines?))", re.I),
    re.compile(r"(for (?:up to )?\d+\s+epochs?)", re.I),
    re.compile(r"(with \d+\s+(?:layers?|heads?|dimensions?))", re.I),
]


def condition_of(text: str) -> str:
    m = CONDITION.search(text)
    if m:
        phrase = f"{m.group(1)} {m.group(2)}".strip(" ,;.")
        if DATASET.search(phrase) or re.search(r"(setting|condition|split|epoch|layer|resolution)", phrase, re.I):
            return phrase
    for pat in EXTRA_COND:
        m2 = pat.search(text)
        if m2:
            return m2.group(1).strip(" ,;.")
    return ""


def tokens(text: str) -> List[str]:
    return [w for w in re.findall(r"[A-Za-z][A-Za-z\-]+|\d+(?:\.\d+)?", text.lower()) if w not in STOP]


def _subject(text: str, verb: str) -> str:
    idx = text.lower().find(verb.lower())
    if idx <= 0:
        return ""
    head = text[:idx]
    for _ in range(3):  # nested parentheses: "(Transformer (big) in Table 2)"
        head = re.sub(r"\([^()]*\)", "", head)
    head = re.sub(r"\[[^\]]*\]", "", head).strip(" ,;:")
    head = re.sub(r"[()]+$", "", head).strip(" ,;:")
    # "In the Transformer, this is reduced ...": the PP carries the referent
    m_pass = re.match(r"^(?:in|inside|within)\s+(the\s+[\w\-\s]{2,30}),?\s+this"
                      r"(?:\s+(?:is|are|was|were|has|have|can|could|may|might|will|would|should))?$",
                      head, re.I)
    if m_pass:
        return m_pass.group(1).strip()
    head = re.sub(r"^(?:in|on|for|with|under|across|over)\s+(?:the\s+)?(?:former|latter|this|that|these)?\s*\w*\s*(?:task|work|paper|section|setting)\s+", "", head, flags=re.I)
    if "," in head:
        head = head.rsplit(",", 1)[1].strip()
    words = [w for w in head.split() if not re.fullmatch(r"[\d.,%]+", w)]
    if not words:
        return "this work" if re.search(r"\b(we|our)\b", text, re.I) else ""
    keep = words[-8:]
    had_our = bool(keep and keep[0].lower() in ("we", "our"))
    while keep and keep[0].lower() in ("we", "our", "this", "these", "the", "a", "an"):
        keep = keep[1:]
    while keep and keep[0].lower() in ("in", "on", "at", "by", "with", "from", "after",
                                       "before", "under", "over", "across", "using"):
        keep = keep[1:]  # leading preposition words left by clause splits
    # stop the subject at the first finite verb or coordinator: subjects are noun phrases
    fin = {"is", "are", "was", "were", "has", "have", "had", "does", "do", "did",
           "can", "could", "may", "might", "will", "would", "should", "must", "and", "or", "but",
           "that", "which", "showing", "to", "being"}
    cut = len(keep)
    for i, w in enumerate(keep):
        if w.lower() in fin:
            cut = i
            break
    keep = keep[:cut] if cut else keep
    while keep and keep[-1].lower() in ("of", "in", "on", "for", "with", "by", "to", "at", "from"):
        keep = keep[:-1]
    subj = " ".join(keep).strip(" ,;:")
    if re.fullmatch(r"(?i)(all|each|both|some|many|few|most|none|several)", subj):
        subj = ""  # quantifier fragments are not subjects
    # a bare generic noun ("model", "approach") keeps its possessive: "our model"
    if had_our and re.fullmatch(r"(model|models|method|approach|network|networks|system|"
                                r"framework|architecture|results?|work|study|baseline|"
                                r"best model|big model|base model|proposed \w+)", subj, re.I):
        subj = "our " + subj
    if not subj and re.search(r"\b(we|our)\b", text, re.I):
        return "this work"
    return subj if 1 <= len(subj.split()) <= 8 else ""


def _object(text: str, verb: str) -> str:
    idx = text.lower().find(verb.lower())
    if idx < 0:
        return ""
    rest = re.sub(r"^(?:even|only|also|just|still|then)\s+", "", text[idx + len(verb):].strip(" ,;:"), flags=re.I)
    rest = re.split(r"(?:,|;|\bwhich\b|\bthat\b|\bbecause\b|\bwhile\b|\bby\b|\bover\b|\bcompared\b|\bafter\b|\bbefore\b)", rest, maxsplit=1)[0]
    rest2 = re.split(r"\d", rest, maxsplit=1)[0].strip(" ,;:.")
    rest = rest2 if len(rest2.split()) >= 2 else " ".join(rest.split()[:8])
    obj = rest.strip(" ,;:.")
    return obj if 1 <= len(obj.split()) <= 14 else ""


PRONOUN_SUBJ = re.compile(
    r"^(it|this|that|these|those|the(?:se)?\s+(?:model|method|approach|network|system|framework|work|paper|study)|"
    r"our\s+(?:model|method|approach|network|system|framework|work|study)|this\s+(?:work|paper|study))$",
    re.I)


def resolve_subject(text: str, subj: str, recent: List[str],
                    section_title: str, paper_title: str) -> Tuple[str, bool]:
    """Resolve a pronoun or back-reference subject to the most recent concrete subject.

    The candidate is only used when the original slot is empty or is an explicit
    pronoun/back-reference; the claim text itself is never rewritten.
    """
    if subj and not PRONOUN_SUBJ.search(subj.strip()):
        return subj, False
    # a first-person sentence owns its subject: never inherit a previous claim's
    if re.search(r"\b(we|our)\b", text, re.I):
        if subj.strip():
            return subj, False
        if re.search(r"\bour\s+(model|method|approach|system|framework|architecture)\b", text, re.I):
            m = re.search(r"\bour\s+(model|method|approach|system|framework|architecture)\b", text, re.I)
            return "our " + m.group(1), True
        return "this work", True
    for cand in reversed(recent[-6:]):
        cand = cand.strip()
        if cand and not PRONOUN_SUBJ.search(cand):
            # avoid resolving to a section heading or generic label
            if re.search(r"\b(this work|paper|study)\b$", cand, re.I) and paper_title:
                continue
            return cand, True
    if subj.strip():
        return subj, False
    if paper_title:
        return paper_title, True
    if section_title:
        return section_title, True
    return "this work" if re.search(r"\b(we|our)\b", text, re.I) else subj, False


def split_atomic(sentence: str) -> List[str]:
    """Split compounds only where both sides stay self-contained."""
    parts = [sentence.strip()]
    for sep in (r";\s+", r",?\s+whereas\s+", r",?\s+while\s+", r",\s+but\s+"):
        nxt: List[str] = []
        for p in parts:
            chunks = re.split(sep, p)
            if len(chunks) > 1 and all(len(c.split()) >= 5 for c in chunks):
                nxt.extend(c.strip() for c in chunks if c.strip())
            else:
                nxt.append(p)
        parts = nxt
    # "and" only when both sides carry a number or metric, to avoid noun coordination
    nxt = []
    for p in parts:
        chunks = re.split(r",?\s+and\s+", p)
        if len(chunks) == 2 and all(len(c.split()) >= 6 for c in chunks) and \
                all(NUM.search(c) or METRIC.search(c) for c in chunks):
            nxt.extend(c.strip() for c in chunks)
        else:
            nxt.append(p)
    bad_start = ("being", "also", "which", "that", "while", "whereas", "and", "but", "however", "thus", "then")
    out = []
    for p in nxt:
        p = p.strip(" ,;:")
        if len(p.split()) < 6 or p[:1].islower() or p.split()[0].lower().strip(",") in bad_start:
            continue
        out.append(p)
    return out


def candidates(sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for sec in sections:
        title = (sec.get("title") or "")
        if re.match(r"^(references|bibliography|acknowledg|appendix)", title, re.I):
            continue
        weight = 2 if re.search(r"(result|experiment|conclusion|discussion|abstract|结果|实验|结论|讨论|摘要)", title, re.I) else 1
        for para in sec.get("paragraphs", []):
            text = normalize_keep_case(para.get("text") or "")
            if len(text) < 40:
                continue
            for sent in sentence_split(text):
                s = sent.strip()
                if len(s) < 40 or len(s) > 420:
                    continue
                if s[:1].islower() or re.match(r"^(?:Table|Figure|Fig\.?)\s*\d+", s):
                    continue
                if re.match(r"^[\d(\[]", s) or re.match(r"^[A-Z]\s*[\d,]", s) or re.match(r"^\d+\s*\)", s):
                    continue
                if "†" in s or "|" in s or s.count("/") >= 2:
                    continue
                digits = len(re.findall(r"\d", s))
                if digits >= 4 and digits / max(len(s), 1) > 0.08:
                    continue
                result_section = bool(re.search(r"(result|experiment|conclusion|discussion|abstract|结果|实验|结论|讨论|摘要)", title, re.I))
                if not ((NUM.search(s) and METRIC.search(s)) or (result_section and CLAIMY.search(s))
                        or (NUM.search(s) and CLAIMY.search(s))):
                    continue
                if not re.search(r"\b(is|are|was|were|has|have|had|can|could|will|would|should|does|do|"
                                 r"show\w*|achiev\w*|improv\w*|reduc\w*|increas\w*|outperform\w*|use[sd]?|"
                                 r"propos\w*|evaluat\w*|measur\w*|contain\w*|include\w*|lead\w*|cause[sd]?|"
                                 r"establish\w*|reach\w*|obtain\w*|report\w*|find\w*|demonstrat\w*)\b", s, re.I):
                    continue
                if re.match(r"^(we|our)\b", s, re.I) and re.search(r"\b(propose|present|introduce|describe)\b", s, re.I) \
                        and not NUM.search(s):
                    continue
                out.append({"text": s, "page": int(para.get("page") or sec.get("page_start") or 1),
                            "section": sec["id"], "section_title": title, "para": para.get("id"),
                            "weight": weight, "para_text": text})
    return out


def make_claims(sections: List[Dict[str, Any]], limit: int = 40,
                paper_title: str = "") -> List[Dict[str, Any]]:
    pool = candidates(sections)
    pool.sort(key=lambda c: (-c["weight"], c["page"]))
    claims: List[Dict[str, Any]] = []
    seen: set = set()
    recent_subjects: List[str] = []
    for cand in pool:
        for atomic in split_atomic(cand["text"]):
            key = re.sub(r"[^a-z0-9]+", "", atomic.lower())[:160]
            if key in seen:
                continue
            seen.add(key)
            rel, verb, _pos = relation_hit(atomic)
            if rel == "UNKNOWN":
                aux = re.search(r"\b(is|are|was|were|has|have|can|will|would|should)\b", atomic, re.I)
                verb = aux.group(0) if aux else ""
            subj = _subject(atomic, verb) if verb else ""
            subj, resolved = resolve_subject(atomic, subj, recent_subjects,
                                             cand["section_title"], paper_title)
            if subj:
                recent_subjects.append(subj)
            obj = _object(atomic, verb) if verb else ""
            claims.append({
                "id": f"C{len(claims) + 1}",
                "text": atomic,
                "page": cand["page"], "section": cand["section"], "section_title": cand["section_title"],
                "para": cand["para"], "paragraph": cand["para_text"],
                "subject": subj, "relation": rel, "object": obj,
                "value": value_of(atomic), "condition": condition_of(atomic),
                "polarity": "negative" if NEGATION.search(atomic) else "positive",
                "comparison": _comparison(atomic),
                "frame_confidence": _confidence(subj, obj, rel, value_of(atomic)),
                "subject_resolved": resolved,
                "split_from": cand["text"] if atomic != cand["text"] else "",
            })
            if len(claims) >= limit:
                return claims
    return claims


def _comparison(text: str) -> str:
    m = re.search(r"\bthan\s+([^,;.]{3,80})", text)
    return m.group(1).strip() if m else ""


def _verb_of(text: str, relation: str) -> str:
    pat = dict(RELATIONS).get(relation)
    if not pat:
        return ""
    m = pat.search(text)
    return m.group(0) if m else ""


def _confidence(subj: str, obj: str, rel: str, value: Optional[Dict[str, str]]) -> float:
    score = 0.35
    if rel != "UNKNOWN":
        score += 0.2
    if subj:
        score += 0.15
    if obj:
        score += 0.15
    if value:
        score += 0.1
    return round(min(score, 0.95), 2)


def bind_evidence(claim: Dict[str, Any], pages_index: Dict[int, Any]) -> Dict[str, Any]:
    """Pick the smallest sentence window from the claim's paragraph that covers it."""
    from .verify import verify_anchor

    para = claim.get("paragraph") or claim["text"]
    sents = [s.strip() for s in sentence_split(para) if s.strip()] or [para]
    ctok = set(tokens(claim["text"]))
    best_i, best_score = 0, -1.0
    for i, s in enumerate(sents):
        st = set(tokens(s))
        overlap = len(ctok & st) / max(len(ctok), 1)
        if claim.get("value") and claim["value"]["number"] not in s:
            overlap -= 0.3
        if relation_of(s) == claim.get("relation") and claim.get("relation") != "UNKNOWN":
            overlap += 0.15
        if overlap > best_score:
            best_i, best_score = i, overlap
    nums0 = re.findall(r"\d+(?:\.\d+)?", claim["text"])
    if claim.get("relation") not in (None, "UNKNOWN") and relation_of(sents[best_i]) != claim["relation"]:
        for j in (best_i - 1, best_i + 1, best_i - 2, best_i + 2):
            if 0 <= j < len(sents) and relation_of(sents[j]) == claim["relation"] \
                    and all(n in sents[j] for n in nums0):
                best_i = j
                break
    lo = hi = best_i
    # extend until every number of the claim is inside the window
    def window() -> str:
        return " ".join(sents[lo:hi + 1])

    nums = re.findall(r"\d+(?:\.\d+)?", claim["text"])
    for _ in range(3):
        missing = [n for n in nums if n not in window()]
        if not missing:
            break
        if hi + 1 < len(sents):
            hi += 1
        elif lo > 0:
            lo -= 1
        else:
            break
    quote = window()
    if len(quote) > 700:
        quote = sents[best_i]
    res = verify_anchor({"page": claim["page"], "quote": quote}, pages_index)
    nums = re.findall(r"\d+(?:\.\d+)?", claim["text"])
    num_ok = all(n in quote for n in nums)
    rel_match = (claim.get("relation") in (None, "UNKNOWN")
                 or relation_of(quote) in (claim["relation"], "UNKNOWN"))
    neg_ok = (not NEGATION.search(claim["text"])) or bool(NEGATION.search(quote))
    subject_hit = None
    if claim.get("subject"):
        st = {t for t in tokens(claim["subject"]) if t not in ("model", "method", "work", "paper", "study")}
        qt = set(tokens(quote))
        subject_hit = bool(st & qt) if st else None
    verified = res.get("status") == "verified"

    reasons = []
    if verified:
        reasons.append("quote matches page text verbatim")
    else:
        reasons.append(f"quote not verified: {res.get('how') or res.get('reason') or 'page mismatch'}")
    reasons.append(f"numbers_in_window={'yes' if num_ok else 'no'}")
    reasons.append(f"relation_cue={'match' if rel_match else 'differs'}")
    if subject_hit is not None:
        reasons.append(f"subject_cue={'match' if subject_hit else 'absent'}")
    if not neg_ok:
        reasons.append("polarity_cue=differs")

    if verified and num_ok and rel_match and neg_ok and best_score >= 0.5:
        support = "direct"
    elif verified and num_ok and neg_ok:
        support = "partial"
    else:
        support = "indirect"
    confidence = round(min(0.95, 0.35 + 0.25 * int(verified) + 0.2 * int(num_ok)
                           + 0.15 * int(rel_match) + 0.1 * int(neg_ok)), 2)
    if not claim.get("relation") or claim["relation"] == "UNKNOWN":
        confidence = min(confidence, 0.75)
    return {
        "quote": quote,
        "page": claim["page"],
        "para": claim.get("para"),
        "section": claim.get("section"),
        "verified": verified,
        "verify_mode": res.get("how") or res.get("reason"),
        "support": support,
        "support_confidence": confidence,
        "support_reasons": reasons,
        "overlap": round(best_score, 3),
        "contains_all_numbers": num_ok,
        "relation_match": rel_match,
        "subject_hit": subject_hit,
        "polarity_match": neg_ok,
    }


def quality_checks(claims: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    seen: Dict[str, str] = {}
    for c in claims:
        cid = c["id"]
        if len(c["text"].split()) > 45:
            issues.append({"claim": cid, "code": "too_broad", "severity": "warn",
                           "detail": f"{len(c['text'].split())} words; split further or cite as background"})
        if not c.get("subject"):
            issues.append({"claim": cid, "code": "subject_missing", "severity": "warn",
                           "detail": "subject slot empty; assertion stays text-only"})
        if c["relation"] == "UNKNOWN":
            issues.append({"claim": cid, "code": "relation_unknown", "severity": "warn",
                           "detail": "verb not in controlled vocabulary; mapped to UNKNOWN"})
        ev = c.get("evidence") or {}
        if not ev.get("quote"):
            issues.append({"claim": cid, "code": "no_evidence", "severity": "error", "detail": "no span bound"})
        else:
            if not ev.get("verified"):
                issues.append({"claim": cid, "code": "evidence_unverified", "severity": "error",
                               "detail": ev.get("verify_mode") or "quote not found on page"})
            if c.get("value") and not ev.get("contains_all_numbers"):
                issues.append({"claim": cid, "code": "evidence_number_mismatch", "severity": "error",
                               "detail": "claim number absent from evidence span"})
            q = ev["quote"]
            if NEGATION.search(c["text"]) and not NEGATION.search(q):
                issues.append({"claim": cid, "code": "polarity_mismatch", "severity": "error",
                               "detail": "claim negated, evidence not"})
            if len(q.split()) < 6:
                issues.append({"claim": cid, "code": "evidence_too_short", "severity": "warn",
                               "detail": f"{len(q.split())} words"})
            if ev.get("support") == "indirect":
                issues.append({"claim": cid, "code": "indirect_support", "severity": "warn",
                               "detail": "evidence does not contain enough cue overlap to support the claim"})
            elif ev.get("support") == "partial":
                issues.append({"claim": cid, "code": "partial_support", "severity": "warn",
                               "detail": "numbers present but relation/subject cue differs; needs manual check"})
        key = re.sub(r"[^a-z0-9 ]+", "", c["text"].lower())
        ct = set(tokens(c["text"]))
        dup = None
        for other, prev in seen.items():
            pt = set(other.split())
            if ct and pt and len(ct & pt) / len(ct | pt) >= 0.85:
                dup = prev
                break
        if key in seen or dup:
            issues.append({"claim": cid, "code": "duplicate", "severity": "warn",
                           "detail": f"near-duplicate of {seen.get(key) or dup}"})
        else:
            seen[key] = cid
            seen[" ".join(sorted(ct))] = cid
    return issues


def summarize(claims: List[Dict[str, Any]], issues: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_rel: Dict[str, int] = {}
    for c in claims:
        by_rel[c["relation"]] = by_rel.get(c["relation"], 0) + 1
    by_code: Dict[str, int] = {}
    for i in issues:
        by_code[i["code"]] = by_code.get(i["code"], 0) + 1
    return {
        "claims": len(claims),
        "with_frame": sum(1 for c in claims if c.get("subject") and c.get("relation") != "UNKNOWN"),
        "with_value": sum(1 for c in claims if c.get("value")),
        "with_condition": sum(1 for c in claims if c.get("condition")),
        "evidence_bound": sum(1 for c in claims if (c.get("evidence") or {}).get("quote")),
        "evidence_verified": sum(1 for c in claims if (c.get("evidence") or {}).get("verified")),
        "direct_support": sum(1 for c in claims if (c.get("evidence") or {}).get("support") == "direct"),
        "partial_support": sum(1 for c in claims if (c.get("evidence") or {}).get("support") == "partial"),
        "resolved_subjects": sum(1 for c in claims if c.get("subject_resolved")),
        "issues": len(issues),
        "errors": sum(1 for i in issues if i["severity"] == "error"),
        "by_relation": by_rel,
        "by_issue": by_code,
    }
