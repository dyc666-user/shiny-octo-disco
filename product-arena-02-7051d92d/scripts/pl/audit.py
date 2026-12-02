"""Meaning-preservation audit: numbers, citations, references, hedging, negation."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Tuple

NUMBER = re.compile(r"\d+(?:[.,]\d+)?(?:\s*[×x]\s*10\s*\^?\s*-?\d+)?")
RANGE = re.compile(r"\d+\s*[-–—]\s*\d+")
CITATION = re.compile(r"\[[\d,\s\-–]+\]|\([A-Z][A-Za-z\-]+ et al\.,?\s*\d{4}[a-z]?\)")
LATEX_CITE = re.compile(r"\\(?:cite|citep|citet|parencite|textcite)\*?\{[^{}]*\}")
REF = re.compile(r"\b(Fig(?:ure)?\.?|Table|Eq\.?|Equation|Section|Sec\.?|Supplementary|Appendix)\s*\(?\d+[A-Za-z]?\)?", re.I)
UNIT = re.compile(r"\d+(?:\.\d+)?\s*(?:%|mL|µL|μL|L|mg|µg|μg|ng|kg|nm|µm|μm|mm|cm|km|ms|min|h|s|mol|mmol|"
                  r"kPa|MPa|Pa|kHz|MHz|Hz|mV|kV|V|mA|kA|A|kDa|Da|°C|rpm)\b")

HEDGES = ["may", "might", "could", "would", "suggest", "suggests", "suggested", "suggesting",
          "indicate", "indicates", "indicated", "indicating", "likely", "probably", "possibly",
          "appear", "appears", "appeared", "seem", "seems", "seemed", "tend", "tends", "tended",
          "assume", "assumes", "assumed", "approximately", "about", "roughly", "potentially",
          "presumably", "arguably", "relatively"]
HEDGE_LEMMA = {"suggests": "suggest", "suggested": "suggest", "suggesting": "suggest",
               "indicates": "indicate", "indicated": "indicate", "indicating": "indicate",
               "appears": "appear", "appeared": "appear", "seems": "seem", "seemed": "seem",
               "tends": "tend", "tended": "tend", "assumes": "assume", "assumed": "assume"}
STRONG = ["prove", "proves", "proved", "proven", "confirm", "confirms", "confirmed",
          "demonstrate", "demonstrates", "demonstrated", "establish", "establishes", "established",
          "cause", "causes", "caused", "always", "never", "completely", "entirely"]
INTENS = ["significantly", "substantially", "markedly", "dramatically", "greatly",
          "considerably", "notably", "particularly", "highly", "strongly", "clearly",
          "slightly", "moderately", "extremely", "very"]
NEGATION = ["not", "no", "never", "none", "neither", "nor", "cannot", "can't", "don't", "doesn't",
            "didn't", "isn't", "aren't", "wasn't", "weren't", "without", "lack", "lacks"]
MODAL = ["can", "may", "might", "must", "should", "will", "would", "could"]
QUANT = ["all", "every", "each", "none", "some", "most", "few", "several",
         "majority", "minority", "any"]


def _nums(text: str) -> Counter:
    text = re.sub(r"\s+", " ", text)
    vals = [m.group(0).replace(" ", "") for m in NUMBER.finditer(text)]
    return Counter(vals)


def _cites(text: str) -> Counter:
    vals = [re.sub(r"\s+", "", m.group(0)) for m in CITATION.finditer(text)]
    vals += [re.sub(r"\s+", "", m.group(0)) for m in LATEX_CITE.finditer(text)]
    return Counter(vals)


def _refs(text: str) -> Counter:
    canon = []
    for m in REF.finditer(text):
        kind = m.group(1).lower().replace(".", "")
        kind = {"figure": "fig", "fig": "fig", "equation": "eq", "eq": "eq",
                "section": "sec", "sec": "sec"}.get(kind, kind)
        num = re.search(r"\d+[A-Za-z]?", m.group(0)).group(0)
        canon.append(f"{kind}:{num.lower()}")
    return Counter(canon)


def _words(text: str, vocab: List[str]) -> Counter:
    low = text.lower()
    out = Counter()
    for w in vocab:
        for m in re.finditer(rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])", low):
            key = HEDGE_LEMMA.get(w, w)
            out[key] += 1
    return out


def extract_tokens(text: str) -> List[Dict[str, Any]]:
    """Token anchors used by the source map: facts, citations and cross-references."""
    text = text or ""
    occupied: List[Tuple[int, int]] = []
    out: List[Dict[str, Any]] = []

    def add(kind: str, token: str, start: int, end: int) -> None:
        out.append({"kind": kind, "token": token, "start": start, "end": end})
        occupied.append((start, end))

    for m in CITATION.finditer(text):
        add("citation", re.sub(r"\s+", "", m.group(0)), m.start(), m.end())
    for m in LATEX_CITE.finditer(text):
        add("citation", re.sub(r"\s+", "", m.group(0)), m.start(), m.end())
    for m in REF.finditer(text):
        kind = m.group(1).lower().replace(".", "")
        kind = {"figure": "fig", "fig": "fig", "equation": "eq", "eq": "eq",
                "section": "sec", "sec": "sec"}.get(kind, kind)
        num = re.search(r"\d+[A-Za-z]?", m.group(0))
        if num:
            add("reference", f"{kind}:{num.group(0).lower()}", m.start(), m.end())
    for m in NUMBER.finditer(text):
        if any(m.start() < end and m.end() > start for start, end in occupied):
            continue
        add("number", m.group(0).replace(" ", ""), m.start(), m.end())
    return sorted(out, key=lambda x: (x["start"], x["end"]))


def check(original: str, revised: str) -> Dict[str, Any]:
    violations: List[Dict[str, Any]] = []
    details: Dict[str, Any] = {}

    for label, fn in (("number", _nums), ("citation", _cites), ("reference", _refs)):
        a, b = fn(original), fn(revised)
        if a != b:
            missing = list((a - b).elements())
            added = list((b - a).elements())
            violations.append({"code": f"{label}_mismatch", "missing": missing, "added": added,
                               "detail": f"{label} tokens changed during editing"})
            details[label] = {"missing": missing, "added": added}

    a, b = _words(original, HEDGES), _words(revised, HEDGES)
    if a != b:
        violations.append({"code": "hedge_shift", "missing": list((a - b).elements()),
                           "added": list((b - a).elements()),
                           "detail": "hedging strength changed"})

    a, b = _words(original, NEGATION), _words(revised, NEGATION)
    if a != b:
        violations.append({"code": "negation_shift", "missing": list((a - b).elements()),
                           "added": list((b - a).elements()),
                           "detail": "negation scope or polarity changed"})

    a, b = _words(original, MODAL), _words(revised, MODAL)
    if a != b:
        violations.append({"code": "modal_shift", "missing": list((a - b).elements()),
                           "added": list((b - a).elements()),
                           "detail": "modal strength changed"})

    a, b = _words(original, QUANT), _words(revised, QUANT)
    if a != b:
        violations.append({"code": "quantifier_shift", "missing": list((a - b).elements()),
                           "added": list((b - a).elements()),
                           "detail": "quantifier scope changed"})

    a, b = _words(original, INTENS), _words(revised, INTENS)
    if a != b:
        violations.append({"code": "intensity_shift", "missing": list((a - b).elements()),
                           "added": list((b - a).elements()),
                           "detail": "degree or intensity changed"})

    a, b = _words(original, STRONG), _words(revised, STRONG)
    if sum(b.values()) > sum(a.values()):
        violations.append({"code": "claim_strengthened", "missing": [],
                           "added": list((b - a).elements()),
                           "detail": "a stronger claim appeared without new evidence"})
    return {"violations": violations, "details": details,
            "preserved": {"numbers": _nums(original) == _nums(revised),
                          "citations": _cites(original) == _cites(revised),
                          "references": _refs(original) == _refs(revised),
                          "hedges": _words(original, HEDGES) == _words(revised, HEDGES),
                          "quantifiers": _words(original, QUANT) == _words(revised, QUANT),
                          "intensities": _words(original, INTENS) == _words(revised, INTENS),
                          "negation": _words(original, NEGATION) == _words(revised, NEGATION)}}
