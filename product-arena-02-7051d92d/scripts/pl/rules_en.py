"""Conservative English editing rules.

Each rule is a literal pattern with a stated reason.  Rules never rewrite a whole
sentence; they only touch the span they match.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

A_EXCEPTIONS = ("one", "once", "uniform", "university", "unique", "useful", "user", "usual",
                "union", "unit", "universal", "european", "ewe", "u-turn", "ubiquitous")
AN_EXCEPTIONS = ("hour", "honest", "honor", "honour", "heir", "herb")


def _article_a(m: re.Match) -> str:
    word = m.group(2)
    if word.lower().startswith(A_EXCEPTIONS):
        return m.group(0)
    article = "An" if m.group(1)[0].isupper() else "an"
    return f"{m.group(1).replace('a', article, 1)} {word}"


def _article_an(m: re.Match) -> str:
    word = m.group(2)
    if word.lower().startswith(AN_EXCEPTIONS):
        return m.group(0)
    article = "A" if m.group(1)[0].isupper() else "a"
    return f"{m.group(1).replace('an', article, 1)} {word}"


def _a_silent_h(m: re.Match) -> str:
    art = "An" if m.group(1)[0].isupper() else "an"
    return f"{art}{m.group(2)}{m.group(3)}"


def _plural_verb(m: re.Match) -> str:
    subj, verb = m.group(1), m.group(2)
    if subj.lower() == "data":
        return m.group(0)
    mapping = {"shows": "show", "suggests": "suggest", "indicates": "indicate",
               "demonstrates": "demonstrate", "reveals": "reveal", "implies": "imply"}
    return f"{subj} {mapping.get(verb.lower(), verb)}"


def _singular_verb(m: re.Match) -> str:
    verb = m.group(3)
    mapping = {"show": "shows", "suggest": "suggests", "indicate": "indicates",
               "demonstrate": "demonstrates", "report": "reports", "reveal": "reveals"}
    return f"{m.group(1)} {m.group(2)} {mapping.get(verb.lower(), verb)}"


def _plural_noun(m: re.Match) -> str:
    num = m.group(1)
    try:
        if float(num) == 1:
            return m.group(0)
    except ValueError:
        pass
    return f"{num} {m.group(2)}s"


def _singular_subject_verb(m: re.Match) -> str:
    subj, adverb, verb = m.group(1), m.group(2) or "", m.group(3)
    mapping = {"improve": "improves", "reduce": "reduces", "increase": "increases",
               "outperform": "outperforms", "achieve": "achieves", "provide": "provides",
               "show": "shows", "reach": "reaches", "yield": "yields"}
    return f"{subj} {adverb}{mapping.get(verb.lower(), verb)}"


RULES: List[Dict[str, Any]] = [
    {"id": "E01", "type": "typography", "pattern": r"(?<=\S) {2,}", "repl": " ",
     "reason": "collapse repeated spaces"},
    {"id": "E02", "type": "punctuation", "pattern": r"\s+([,.;:!?])", "repl": r"\1",
     "reason": "remove space before punctuation"},
    {"id": "E03", "type": "punctuation", "pattern": r"([,;:])([A-Za-z])", "repl": r"\1 \2",
     "reason": "add space after punctuation"},
    {"id": "E04", "type": "grammar", "pattern": r"\b(\w+)(\s+)\1\b", "repl": r"\1",
     "reason": "remove duplicated word", "flags": re.I},
    {"id": "E05", "type": "grammar", "pattern": r"\b(a)(\s+)([aeiouAEIOU]\w*)", "repl": _article_a,
     "reason": "use 'an' before a vowel sound"},
    {"id": "E06", "type": "grammar", "pattern": r"\b(an)(\s+)([bcdfgjklmnpqrstvwxyzBCDFGJKLMNPQRSTVWXYZ]\w*)",
     "repl": _article_an, "reason": "use 'a' before a consonant sound"},
    {"id": "E07", "type": "format", "pattern": r"\bet al\b(?!\.)", "repl": "et al.",
     "reason": "standard 'et al.' abbreviation"},
    {"id": "E08", "type": "typography", "pattern": r"(\d)\s+%", "repl": r"\1%",
     "reason": "no space between number and percent sign"},
    {"id": "E09", "type": "typography",
     "pattern": r"(\d)\s*(mL|µL|μL|L|mg|µg|μg|ng|kg|nm|µm|μm|mm|cm|km|ms|min|mol|mmol|kPa|MPa|Pa|kHz|MHz|Hz|mV|kV|V|mA|kA|A|kDa|Da|°C)\b",
     "repl": r"\1 \2", "reason": "space between number and unit"},
    {"id": "E10", "type": "format", "pattern": r"\[\s*(\d+(?:\s*[,\-–]\s*\d+)*)\s*\]", "repl": r"[\1]",
     "reason": "normalise citation brackets"},
    {"id": "E11", "type": "grammar",
     "pattern": r"\b(results?|findings?|analyses|studies)\s+(shows|suggests|indicates|demonstrates|reveals|implies)\b",
     "repl": _plural_verb, "reason": "subject-verb agreement", "flags": re.I},
    {"id": "E12", "type": "grammar", "pattern": r"\b(this|the present)\s+(study|paper|work|analysis)\s+(show|suggest|indicate|demonstrate|report|reveal)\b",
     "repl": _singular_verb, "reason": "subject-verb agreement", "flags": re.I},
    {"id": "E13", "type": "grammar", "pattern": r"\b(we|they|these)\s+was\b", "repl": r"\1 were",
     "reason": "subject-verb agreement", "flags": re.I},
    {"id": "E14", "type": "grammar", "pattern": r"\b(is|was|are|were)\s+consisted of\b", "repl": "consists of",
     "reason": "fix passive 'consisted of'"},
    {"id": "E15", "type": "grammar", "pattern": r"\bcan be able to\b", "repl": "can",
     "reason": "remove redundant modal"},
    {"id": "E16", "type": "grammar", "pattern": r"\bmay possibly\b", "repl": "may",
     "reason": "remove redundant modal"},
    {"id": "E17", "type": "grammar", "pattern": r"\bis able to\b", "repl": "can",
     "reason": "prefer the modal 'can'"},
    {"id": "E18", "type": "grammar", "pattern": r"\bdifferent than\b", "repl": "different from",
     "reason": "standard comparative"},
    {"id": "E19", "type": "grammar", "pattern": r"\birregardless\b", "repl": "regardless",
     "reason": "non-standard word"},
    {"id": "E20", "type": "grammar", "pattern": r"\balot\b", "repl": "a lot", "reason": "spelling"},
    {"id": "E21", "type": "wordiness", "pattern": r"\bin order to\b", "repl": "to",
     "reason": "concise phrasing", "flags": re.I},
    {"id": "E22", "type": "wordiness", "pattern": r"\bdue to the fact that\b", "repl": "because",
     "reason": "concise phrasing", "flags": re.I},
    {"id": "E23", "type": "wordiness", "pattern": r"\ba large number of\b", "repl": "many",
     "reason": "concise phrasing", "flags": re.I},
    {"id": "E24", "type": "wordiness", "pattern": r"\bin spite of the fact that\b", "repl": "although",
     "reason": "concise phrasing", "flags": re.I},
    {"id": "E25", "type": "register", "pattern": r"\butiliz(e|es|ed|ing)\b", "repl": r"us\1",
     "reason": "plain academic verb 'use'", "flags": re.I},
    {"id": "E26", "type": "register", "pattern": r"\bprior to\b", "repl": "before",
     "reason": "plain academic preposition", "flags": re.I},
    {"id": "E27", "type": "register", "pattern": r"\bsubsequent to\b", "repl": "after",
     "reason": "plain academic preposition", "flags": re.I},
    {"id": "E28", "type": "wordiness", "pattern": r"\bin the event that\b", "repl": "if",
     "reason": "concise phrasing", "flags": re.I},
    {"id": "E29", "type": "wordiness", "pattern": r"\bmake use of\b", "repl": "use",
     "reason": "concise phrasing", "flags": re.I},
    {"id": "E30", "type": "register", "pattern": r"\ba lot of\b", "repl": "many",
     "reason": "academic register", "flags": re.I},
    {"id": "E31", "type": "register", "pattern": r"\bhuge\b", "repl": "large",
     "reason": "academic register", "flags": re.I},
    {"id": "E32", "type": "grammar",
     "pattern": r"\b(method|model|approach|framework|system|algorithm|classifier|network)\s+((?:\w+ly\s+)?)(improve|reduce|increase|outperform|achieve|provide|show|reach|yield)\b",
     "repl": _singular_subject_verb, "reason": "subject-verb agreement", "flags": re.I},
    {"id": "E34", "type": "grammar", "pattern": r"\b(a)(\s+)(hour|honest|honor|honour|heir|herb)\b",
     "repl": _a_silent_h, "reason": "use 'an' before a silent h", "flags": re.I},
    {"id": "E33", "type": "grammar",
     "pattern": r"\b(\d+(?:\.\d+)?)\s+(epoch|sample|image|batch|layer|head|parameter|participant|subject|trial|fold|class)\b",
     "repl": _plural_noun, "reason": "countable noun after a number > 1"},
]

FLAGS = [
    {"id": "F01", "type": "register_flag",
     "pattern": r"\b(novel|unprecedented|revolutionary|groundbreaking|remarkable|dramatic|dramatically)\b",
     "reason": "promotional wording: confirm it is supported before keeping it", "flags": re.I},
    {"id": "F02", "type": "claim_flag",
     "pattern": r"\b(prove[sd]?|confirm(s|ed)?|demonstrate[sd]?|establish(es|ed)?)\b",
     "reason": "strong evidential claim: check the evidence strength", "flags": re.I},
    {"id": "F03", "type": "claim_flag", "pattern": r"\b(always|never|completely|entirely|all|none)\b",
     "reason": "absolute quantifier: check scope", "flags": re.I},
    {"id": "F04", "type": "register_flag", "pattern": r"\b(really|basically|actually|a bit|kind of|sort of)\b",
     "reason": "colloquial wording", "flags": re.I},
    {"id": "F06", "type": "register_flag", "pattern": r"\bvery\b",
     "reason": "intensifier: check whether the strength is intended", "flags": re.I},
    {"id": "F05", "type": "claim_flag", "pattern": r"\bsignificant(ly)?\b",
     "reason": "check whether statistical significance is reported", "flags": re.I},
]


def apply(text: str) -> tuple[str, List[Dict[str, str]]]:
    edits: List[Dict[str, str]] = []
    for rule in RULES:
        flags = rule.get("flags", 0)
        pattern = rule["pattern"]

        def sub(m, rule=rule):
            try:
                new = rule["repl"](m) if callable(rule["repl"]) else m.expand(rule["repl"])
            except Exception:
                return m.group(0)
            if new != m.group(0):
                edits.append({"rule": rule["id"], "type": rule["type"], "from": m.group(0),
                              "to": new, "reason": rule["reason"]})
            return new

        text = re.sub(pattern, sub, text, flags=flags)
    return text, edits


def flags(text: str) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for f in FLAGS:
        for m in re.finditer(f["pattern"], text, flags=f.get("flags", 0)):
            out.append({"id": f["id"], "type": f["type"], "text": m.group(0), "reason": f["reason"]})
    return out
