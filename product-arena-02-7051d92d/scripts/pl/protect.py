"""Mask spans that must never be edited: math, code, citations, urls, commands."""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

PH_OPEN, PH_CLOSE = "\uE000", "\uE001"

PATTERNS: List[Tuple[str, str]] = [
    ("code_fence", r"```.*?```|~~~.*?~~~"),
    ("display_math", r"\$\$.*?\$\$"),
    ("bracket_math", r"\\\[.*?\\\]"),
    ("latex_env", r"\\begin\{[a-zA-Z*]+\}.*?\\end\{[a-zA-Z*]+\}"),
    ("inline_math", r"\$[^$\n]{1,200}\$"),
    ("paren_math", r"\\\(.*?\\\)"),
    ("cite", r"\\(?:cite|citep|citet|parencite|textcite|ref|eqref|label|autoref|cref|Cref)\*?\{[^{}]*\}"),
    ("url_cmd", r"\\(?:url|href)\{[^{}]*\}(?:\{[^{}]*\})?"),
    ("command", r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})?"),
    ("image", r"!\[[^\]]*\]\([^)]*\)"),
    ("link_url", r"\((?:https?://|www\.)[^)\s]+\)"),
    ("url", r"https?://[^\s)>\]]+|www\.[^\s)>\]]+"),
    ("email", r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    ("inline_code", r"`[^`\n]+`"),
    ("html", r"</?[a-zA-Z][^>]*>"),
]


def mask(text: str) -> Tuple[str, List[Dict[str, str]]]:
    store: List[Dict[str, str]] = []

    def put(kind: str, value: str) -> str:
        idx = len(store)
        store.append({"kind": kind, "text": value})
        return f"{PH_OPEN}{idx}{PH_CLOSE}"

    out = text
    for kind, pattern in PATTERNS:
        out = re.sub(pattern, lambda m, k=kind: put(k, m.group(0)), out, flags=re.DOTALL)
    return out, store


def restore(text: str, store: List[Dict[str, str]]) -> str:
    def sub(m):
        try:
            return store[int(m.group(1))]["text"]
        except (IndexError, ValueError):
            return m.group(0)
    return re.sub(rf"{PH_OPEN}(\d+){PH_CLOSE}", sub, text)
