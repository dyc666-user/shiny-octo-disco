"""Text IO and normalisation helpers shared by the paper-notes pipeline.

All functions are pure (no global state) so that they can be unit tested and so
that the verifier and the extractor apply exactly the same normalisation.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Any, Dict, Iterable, List

# Ligatures and typographic variants that pdftotext / OCR emit inconsistently.
_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}

# Hyphen / dash variants are collapsed to ASCII "-" for matching only.
_DASHES = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u00ad": "",  # soft hyphen
}

_QUOTES = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u00b4": "'",
    "\u0060": "'",
}

_SPACE = re.compile(r"[\s\u00a0\u2007\u202f]+")
_SENT_END = re.compile(r"[\.\;\:\!\?。；：！？]$")


def read_text(path: str) -> str:
    """Read a UTF-8 text file, tolerating a BOM and stray CRLF."""
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_json(path: str) -> Any:
    return json.loads(read_text(path))


def write_json(path: str, obj: Any) -> None:
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def dehyphenate(text: str) -> str:
    """Join words broken by a line-final hyphen (``atten-\\ntion`` -> ``attention``)."""
    return re.sub(r"(?<=[A-Za-z\u00c0-\u024f])-\n(?=[a-z\u00e0-\u00ff])", "", text)


def unmangle(text: str) -> str:
    """Map ligatures, dash and quote variants to plain ASCII where it is lossless."""
    out = []
    for ch in text:
        if ch in _LIGATURES:
            out.append(_LIGATURES[ch])
        elif ch in _DASHES:
            out.append(_DASHES[ch])
        elif ch in _QUOTES:
            out.append(_QUOTES[ch])
        else:
            out.append(ch)
    return "".join(out)


def normalize(text: str) -> str:
    """Normalisation used for *matching* only.

    Differences that are pure typography (whitespace runs, ligatures, hyphen and
    quote variants, full-width versus half-width punctuation) are removed so a
    quote transcribed by the model still matches the page text.  Case is folded
    as well: the verifier only claims that a string occurs on the anchored page,
    and a case-only mismatch is not a wrong anchor.
    """
    t = unicodedata.normalize("NFKC", unmangle(text or ""))
    t = dehyphenate(t)
    t = t.replace("\n", " ")
    t = _SPACE.sub(" ", t)
    return t.strip().lower()


def normalize_keep_case(text: str) -> str:
    t = unicodedata.normalize("NFKC", unmangle(text or ""))
    t = dehyphenate(t)
    t = t.replace("\n", " ")
    return _SPACE.sub(" ", t).strip()


def sentence_split(text: str) -> List[str]:
    """Split running text into sentences without breaking decimals or abbreviations.

    Deliberately conservative: it is used for digests and for quoting the first
    sentences of a section, not for grammatical analysis.
    """
    t = normalize_keep_case(text)
    if not t:
        return []
    parts = re.split(r"(?<=[\.\!\?。！？])\s+(?=[A-Z0-9\u4e00-\u9fff\(\[\"'])", t)
    out = []
    for part in parts:
        part = part.strip()
        if len(part) < 2:
            continue
        if re.fullmatch(r"[\d\.\-]+", part):
            continue
        out.append(part)
    return out


def first_sentences(text: str, n: int = 2, max_chars: int = 420) -> str:
    sents = sentence_split(text)
    picked: List[str] = []
    total = 0
    for s in sents:
        if total + len(s) > max_chars and picked:
            break
        picked.append(s)
        total += len(s)
        if len(picked) >= n:
            break
    return " ".join(picked)


def clip(text: str, limit: int) -> str:
    t = normalize_keep_case(text)
    if len(t) <= limit:
        return t
    cut = t[:limit]
    # Prefer a sentence or word boundary so quotes stay readable.
    for sep in (". ", "; ", ", "):
        idx = cut.rfind(sep)
        if idx > limit * 0.6:
            return cut[: idx + 1].strip()
    return cut.rsplit(" ", 1)[0].strip() + " ..."


def cohesion(text: str) -> float:
    """Heuristic reading-order score for one page of extracted text.

    A page extracted in the wrong reading order (columns interleaved) returns
    many lines that start mid-sentence and few that end with punctuation.
    """
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if len(lines) < 4:
        return 0.0
    long_lines = [l for l in lines if len(l) >= 45]
    if not long_lines:
        return 0.0
    ends = sum(1 for l in long_lines if _SENT_END.search(l))
    frag = sum(
        1
        for l in long_lines
        if re.match(r"^[a-z0-9,;\)\]\u00e0-\u00ff]", l) and not re.match(r"^\d+[\.\)]", l)
    )
    return round(ends / len(long_lines) - 0.5 * frag / len(long_lines), 4)


def is_cjk(text: str) -> bool:
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    letters = sum(1 for ch in text if ch.isalpha() or "\u4e00" <= ch <= "\u9fff")
    return bool(letters) and cjk / letters > 0.15


def chunk(seq: Iterable, size: int) -> List[List]:
    out: List[List] = []
    cur: List = []
    for item in seq:
        cur.append(item)
        if len(cur) >= size:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def digest_stats(text: str, limit: int = 1500) -> Dict[str, Any]:
    t = normalize_keep_case(text)
    return {
        "chars": len(t),
        "sentences": len(sentence_split(t)),
        "excerpt": clip(t, limit),
    }
