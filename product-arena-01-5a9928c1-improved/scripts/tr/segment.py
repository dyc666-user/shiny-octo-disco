"""Section segmentation: align the note skeleton with the paper's own headings.

The detector combines three kinds of evidence:

* **numbering** - ``3.2 Title``, ``3`` / ``Title`` on two lines, ``IV. RESULTS``;
* **typography** - line height from ``pdftotext -bbox-layout``: headings are set
  larger than body text, table rows are not, which removes most false positives;
* **context** - isolation by blank lines, repetition across pages (running
  headers), monotonic section numbers and the length of the section that follows.

Every decision is recorded with a reason in ``outline.rejected`` /
``outline.warnings``, so a reviewer can see why a heading was accepted or not.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from .extract import page_lines
from .textio import normalize, normalize_keep_case, sentence_split

NUM_ONLY = re.compile(r"^(\d{1,2})(\.\d{1,2}){0,2}\.?$")
NUM_TITLE = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,2})\.?\s+(\S.{0,88})$")
ROMAN = re.compile(r"^([IVX]{1,5})\.\s+(\S.{0,88})$")
LETTER = re.compile(r"^([A-Z])\.\s+(\S.{0,86})$")
CAPTION = re.compile(r"^((?:figure|fig\.|table|scheme|algorithm|listing|图|表)\s*\d+[a-z]?)[\.\:\s]", re.I)
BULLET = re.compile(r"^([\-\u2022\*\u00b7]|\d+\)|[a-z]\))\s+")
MATHY = re.compile(r"[=<>≤≥±∑∏√≈·×÷∈∀∃∂∫∞]|\bO\(|\^\d|\d\s*/\s*\d")
UNNUMBERED = {
    "abstract",
    "摘要",
    "introduction",
    "引言",
    "前言",
    "related work",
    "background",
    "background and related work",
    "methods",
    "method",
    "materials and methods",
    "methodology",
    "approach",
    "results",
    "result",
    "results and discussion",
    "discussion",
    "conclusion",
    "conclusions",
    "conclusions and future work",
    "limitations",
    "references",
    "bibliography",
    "参考文献",
    "acknowledgement",
    "acknowledgements",
    "acknowledgment",
    "acknowledgments",
    "致谢",
    "appendix",
    "supplementary material",
    "supplementary information",
    "author contributions",
    "data availability",
    "funding",
    "conflict of interest",
    "declaration of competing interest",
    "关键词",
    "关键字",
}


def _clean(line: str) -> str:
    return re.sub(r"\s+", " ", line.replace("\u00a0", " ")).strip()


def _looks_like_title(text: str) -> bool:
    t = _clean(text)
    if not (2 <= len(t) <= 90):
        return False
    if CAPTION.match(t) or BULLET.match(t) or MATHY.search(t):
        return False
    if re.search(r"\bet al\.|\[\d", t):
        return False
    if t.endswith((",", ";", "，", "；", "and", "of", "the", "in", "for", "with")):
        return False
    if re.match(r"^[\.,;:\)\]\}]", t):
        return False
    words = t.split()
    if len(words) > 14:
        return False
    alpha = sum(c.isalpha() or "\u4e00" <= c <= "\u9fff" for c in t)
    if alpha < 0.55 * len(t):
        return False
    lower = t.lower()
    if lower in UNNUMBERED:
        return True
    if re.match(r"^(appendix|附录)\b", lower):
        return True
    if t.isupper() and 3 <= len(t) <= 70:
        return True
    if re.match(r"^[A-Z\u4e00-\u9fff]", t) and not t.endswith("."):
        if sum(1 for w in words if w[:1].isupper()) >= max(1, len(words) // 2):
            return True
        if re.match(r"^[A-Z][a-z]+(\s+[a-z]+){1,4}$", t):
            return True
        if re.search(r"[\u4e00-\u9fff]", t):
            return True
    return False


def _mark_toc(stream: List[Dict[str, Any]]) -> None:
    """Flag pages that are a table of contents (dotted leaders, dense headings)."""
    by_page: Dict[int, List[Dict[str, Any]]] = {}
    for rec in stream:
        if rec["clean"]:
            by_page.setdefault(rec["page"], []).append(rec)
    for page, recs in by_page.items():
        leaders = sum(1 for r in recs if re.search(r"\.\s?\.\s?\.|\.{4,}", r["clean"]))
        first = recs[0]["clean"].lower().rstrip(":")
        toc_like = leaders >= 5 or first in ("contents", "table of contents", "目录", "目 录")
        if toc_like:
            for r in recs:
                r["toc"] = True
                r["skip"] = True


def _line_stream(pages: List[Dict[str, Any]], hidx: Optional[Dict[int, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    stream: List[Dict[str, Any]] = []
    for page in pages:
        lines = page_lines(page)
        heights = (hidx or {}).get(page["page"], {})
        body = heights.get("body") if isinstance(heights, dict) else None
        for i, raw in enumerate(lines, start=1):
            clean = _clean(raw)
            ratio = None
            if body and len(clean) >= 18:
                h = _height_of(page["page"], clean, hidx or {})
                if h:
                    ratio = round(h / body, 3)
            stream.append(
                {
                    "page": page["page"],
                    "ln": i,
                    "text": raw,
                    "clean": clean,
                    "ratio": ratio,
                }
            )
    _mark_running(stream)
    _mark_toc(stream)
    return stream


def _mark_running(stream: List[Dict[str, Any]]) -> None:
    """Flag page folios, repeated running heads and footnote-size lines."""
    by_page: Dict[int, List[Dict[str, Any]]] = {}
    for rec in stream:
        by_page.setdefault(rec["page"], []).append(rec)

    # folios: a bare number equal to the page number at the page edge
    for page, recs in by_page.items():
        nonempty = [r for r in recs if r["clean"]]
        for pos, rec in enumerate(nonempty):
            if rec["clean"].strip(".") == str(page) and (pos <= 1 or pos >= len(nonempty) - 2):
                rec["folio"] = True
                rec["skip"] = True

    # running heads: the same line at the top or bottom of >= 40% of pages
    edge_count: Dict[str, int] = {}
    for page, recs in by_page.items():
        nonempty = [r for r in recs if r["clean"]]
        for rec in nonempty[:2] + nonempty[-2:]:
            key = normalize(rec["clean"])
            if 8 <= len(key) <= 120:
                edge_count[key] = edge_count.get(key, 0) + 1
    threshold = max(3, int(0.4 * len(by_page)))
    running = {k for k, v in edge_count.items() if v >= threshold}
    for rec in stream:
        if normalize(rec["clean"]) in running:
            rec["running_head"] = True
            rec["skip"] = True

    # footnote / caption-size lines are not body text
    for rec in stream:
        ratio = rec.get("ratio")
        if ratio is not None and ratio < 0.82 and not rec.get("skip"):
            rec["small_text"] = True
            rec["skip"] = True


def _height_index(layout: Optional[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """Per page: body line height and a lookup from normalised line text to height."""
    out: Dict[int, Dict[str, Any]] = {}
    if not layout:
        return out
    for page, g in layout.items():
        lines = g.get("lines") or []
        page_h = float(g.get("height") or 792)
        usable = [
            l
            for l in lines
            if l.get("h") and l.get("h", 0) < page_h * 0.1 and len(l.get("text", "")) >= 20
        ]
        if not usable:
            continue
        # Body height = the height that carries the most characters on the page,
        # not the median line (a page of author names would otherwise win).
        weight: Dict[float, int] = {}
        for l in usable:
            key = round(l["h"], 1)
            weight[key] = weight.get(key, 0) + len(l["text"])
        body = max(weight.items(), key=lambda kv: kv[1])[0]
        lookup = []
        for l in lines:
            t = normalize(l.get("text", ""))
            if t:
                lookup.append((t, l["h"]))
        out[int(page)] = {"body": body, "lines": lookup, "height": g.get("height"), "width": g.get("width")}
    return out


def _height_of(page: int, text: str, hidx: Dict[int, Dict[str, Any]]) -> Optional[float]:
    entry = hidx.get(page)
    if not entry:
        return None
    key = normalize(text)[:48]
    if not key:
        return None
    best = []
    for t, h in entry["lines"]:
        if t.startswith(key) or key in t:
            best.append(h)
    if not best:
        return None
    return max(best)


def _candidates(stream: List[Dict[str, Any]], hidx: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    cands: List[Dict[str, Any]] = []
    n = len(stream)

    # Positions of non-empty lines per page, used to recognise page folios.
    page_lines_map: Dict[int, List[int]] = {}
    for idx, rec in enumerate(stream):
        if rec["clean"]:
            page_lines_map.setdefault(rec["page"], []).append(idx)

    for i, rec in enumerate(stream):
        t = rec["clean"]
        if not t or len(t) > 100:
            continue
        if rec.get("toc") or CAPTION.match(t) or BULLET.match(t):
            continue

        number: Optional[str] = None
        title: Optional[str] = None
        kind = None
        skip = 1

        m = NUM_TITLE.match(t)
        if m and _looks_like_title(m.group(2)):
            number, title, kind = m.group(1), m.group(2).strip(), "numbered"
        elif NUM_ONLY.match(t):
            # A bare numeral is a heading number only if the title follows on the
            # same page; a numeral at the page edge is a folio, not a heading.
            positions = page_lines_map.get(rec["page"], [])
            pos = positions.index(i) if i in positions else 10**6
            is_folio = (
                t.rstrip(".") == str(rec["page"])
                and (pos >= len(positions) - 2 or pos <= 1)
            ) or (pos >= len(positions) - 1)
            if is_folio:
                continue
            j, seen = i + 1, 0
            while j < n and seen < 2:
                nxt = stream[j]["clean"]
                if nxt:
                    if (
                        stream[j]["page"] == rec["page"]
                        and _looks_like_title(nxt)
                        and len(nxt.split()) <= 14
                    ):
                        number, title, kind, skip = t.rstrip("."), nxt, "split-number", 2
                    break
                seen += 1
                j += 1
        elif ROMAN.match(t) and _looks_like_title(ROMAN.match(t).group(2)):
            number, title, kind = ROMAN.match(t).group(1), ROMAN.match(t).group(2).strip(), "roman"
        elif LETTER.match(t) and _looks_like_title(LETTER.match(t).group(2)):
            number, title, kind = LETTER.match(t).group(1), LETTER.match(t).group(2).strip(), "letter"
        elif t.lower().rstrip(":") in UNNUMBERED and not t[:1].islower():
            title, kind = t.rstrip(":"), "unnumbered"
        elif t.isupper() and 3 <= len(t) <= 70 and sum(c.isalpha() for c in t) > 6:
            if not re.search(r"\d{2,}", t) and not t.startswith(("THE ", "AND ", "FOR ")):
                title, kind = t, "caps"

        if not title:
            continue

        prev_blank = i == 0 or not stream[i - 1]["clean"]
        nxt_blank = i + skip >= n or not stream[i + skip]["clean"]
        isolated = prev_blank or nxt_blank
        height = _height_of(rec["page"], t, hidx)
        body = (hidx.get(rec["page"]) or {}).get("body")
        ratio = round(height / body, 3) if height and body else None

        level = 1
        if number and number[0].isdigit():
            level = number.count(".") + 1

        cands.append(
            {
                "index": i,
                "page": rec["page"],
                "ln": rec["ln"],
                "number": number,
                "title": _clean(title),
                "kind": kind,
                "isolated": isolated,
                "level": level,
                "height": height,
                "ratio": ratio,
                "skip": skip,
            }
        )
    return cands


def _number_tuple(number: Optional[str]) -> Tuple[int, ...]:
    if not number:
        return tuple()
    return tuple(int(p) for p in number.split(".") if p.isdigit())


def _filter(
    cands: List[Dict[str, Any]], stream: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    warnings: List[str] = []
    rejected: List[Dict[str, Any]] = []

    def reject(c: Dict[str, Any], reason: str) -> None:
        rejected.append({"page": c["page"], "line": c["ln"], "title": c["title"], "reason": reason})

    counts: Dict[str, int] = {}
    for c in cands:
        counts[c["title"].lower()] = counts.get(c["title"].lower(), 0) + 1
    running = {k for k, v in counts.items() if v >= 3}

    # A numbered heading and the bare title line right after it describe the same
    # heading; keep the numbered one.
    by_pos: Dict[Tuple[int, str], Dict[str, Any]] = {}
    kept: List[Dict[str, Any]] = []
    for c in cands:
        key = (c["page"], c["title"].lower())
        prev = by_pos.get(key)
        if prev and abs(c["index"] - prev["index"]) <= 2:
            if prev["number"] is None and c["number"] is not None:
                kept.remove(prev)
                kept.append(c)
                by_pos[key] = c
            continue
        by_pos[key] = c
        kept.append(c)

    last_top = 0
    in_back_matter = False
    last_letter = -1
    letter_seq = [ord(c["number"]) for c in kept if c["kind"] == "letter" and c["isolated"]]
    allow_letters = len(letter_seq) >= 3 and letter_seq == sorted(letter_seq) and len(set(letter_seq)) >= 3
    stage2: List[Dict[str, Any]] = []
    for c in kept:
        key = c["title"].lower()
        if key in running and not c["isolated"] and c["kind"] not in ("numbered", "split-number", "letter"):
            reject(c, "repeated running header")
            continue
        if c["kind"] == "letter":
            if not (in_back_matter or allow_letters):
                reject(c, "lettered heading outside appendix/back matter")
                continue
            idx_letter = ord(c["number"]) - ord("A")
            if idx_letter not in (0, last_letter + 1):
                reject(c, f"out-of-sequence appendix letter {c['number']}")
                continue
            last_letter = idx_letter
        if c["kind"] in ("numbered", "split-number"):
            nums = _number_tuple(c["number"])
            if nums:
                top = nums[0]
                if top > 30 or any(p > 30 for p in nums):
                    reject(c, f"number {c['number']} is out of range for a section (table value?)")
                    continue
                if top < last_top or top > last_top + 3:
                    if top == 1:
                        last_top = 1  # a new numbering sequence starts (body after front matter)
                    else:
                        reject(c, f"out-of-sequence number {c['number']} (previous {last_top})")
                        continue
                if len(nums) == 1:
                    last_top = top
        ratio = c.get("ratio")
        canonical = key in UNNUMBERED
        if (
            ratio is not None
            and ratio < 0.95
            and c["kind"] not in ("numbered", "split-number")
            and not canonical
        ):
            reject(c, f"line height {c['height']} is body size (ratio {ratio}); not a heading")
            continue
        if c["kind"] == "caps" and not c["isolated"] and not canonical:
            reject(c, "all-caps line inside a paragraph (table cell?)")
            continue
        if re.match(r"^(references|bibliography|参考文献|appendix|附录)\b", key):
            in_back_matter = True
        stage2.append(c)

    final: List[Dict[str, Any]] = []
    for i, c in enumerate(stage2):
        nxt = stage2[i + 1]["index"] if i + 1 < len(stage2) else len(stream)
        span = sum(len(stream[k]["clean"]) for k in range(c["index"], nxt))
        has_child = i + 1 < len(stage2) and stage2[i + 1]["level"] > c["level"]
        if has_child:
            final.append(c)
            continue
        if span < 120 and c["level"] >= 2:
            reject(c, f"section body only {span} chars")
            continue
        if span < 30 and c["kind"] != "unnumbered":
            reject(c, f"empty section ({span} chars)")
            continue
        final.append(c)

    dedup: List[Dict[str, Any]] = []
    seen: Dict[str, int] = {}
    for c in final:
        key = c["title"].lower()
        if key in seen and c["kind"] != "numbered":
            reject(c, "duplicate title")
            continue
        seen[key] = seen.get(key, 0) + 1
        dedup.append(c)

    if running:
        warnings.append("dropped repeated running headers: " + ", ".join(sorted(running)[:6]))
    return dedup, rejected, warnings


def _paragraphs(stream: List[Dict[str, Any]], start: int, end: int, section_id: str) -> List[Dict[str, Any]]:
    paras: List[Dict[str, Any]] = []
    cur: List[Dict[str, Any]] = []

    def flush() -> None:
        if not cur:
            return
        text = " ".join(r["clean"] for r in cur if r["clean"])
        if len(text) < 40:
            cur.clear()
            return
        paras.append(
            {
                "id": f"{section_id}-P{len(paras) + 1}",
                "page": cur[0]["page"],
                "line": cur[0]["ln"],
                "line_end": cur[-1]["ln"],
                "text": text,
                "chars": len(text),
            }
        )
        cur.clear()

    for k in range(start, end):
        rec = stream[k]
        if not rec["clean"] or rec.get("skip"):
            flush()
            continue
        cur.append(rec)
        if len(" ".join(r["clean"] for r in cur)) > 1800:
            flush()
    flush()

    if len(paras) == 1 or (paras and max(p["chars"] for p in paras) > 2600):
        text = " ".join(p["text"] for p in paras)
        sents = sentence_split(text)
        rebuilt: List[str] = []
        buf = ""
        for s in sents:
            buf = (buf + " " + s).strip()
            if len(buf) > 700:
                rebuilt.append(buf)
                buf = ""
        if buf:
            rebuilt.append(buf)
        first_page = paras[0]["page"] if paras else 1
        paras = [
            {
                "id": f"{section_id}-P{i + 1}",
                "page": first_page,
                "line": None,
                "line_end": None,
                "text": t,
                "chars": len(t),
                "synthetic": True,
            }
            for i, t in enumerate(rebuilt)
            if len(t) > 60
        ]
    return paras


def detect_title(pages: List[Dict[str, Any]], layout: Optional[Dict[str, Any]] = None) -> str:
    """Title from the largest type on page 1, with a text-only fallback."""
    if layout and (layout.get(1) or layout.get("1")):
        page1 = layout.get(1) or layout.get("1")
        page_h = float(page1.get("height") or 792)
        page_w = float(page1.get("width") or 612)
        all_lines = [
            l
            for l in page1.get("lines", [])
            if l.get("text", "").strip() and l.get("h", 0) < page_h * 0.1
        ]
        if all_lines:
            weight: Dict[float, int] = {}
            for l in all_lines:
                if len(l.get("text", "")) >= 20:
                    key = round(l["h"], 1)
                    weight[key] = weight.get(key, 0) + len(l["text"])
            body_h = max(weight.items(), key=lambda kv: kv[1])[0] if weight else 10.0
            # Rotated margin stamps produce absurd boxes; figure axis labels are
            # tall but only a few points wide, so width and vertical zone matter.
            big = [
                l
                for l in all_lines
                if l["h"] >= max(body_h * 1.2, body_h + 1.2)
                and (l.get("x2") is None or (l["x2"] - l.get("x", 0)) > 0.15 * page_w)
                and l.get("y", 0) < page_h * 0.35
                and not re.search(r"@|\{|\}", l.get("text", ""))
                and len(l.get("text", "").split()) >= 2
            ]
            if big:
                top = max(l["h"] for l in big)
                chosen = sorted([l for l in big if l["h"] >= top * 0.99], key=lambda l: l["y"])
                # Stop at a vertical gap: author lines sit below the title block.
                kept = [chosen[0]]
                for prev, cur in zip(chosen, chosen[1:]):
                    if cur["y"] - (prev["y"] + prev["h"]) > top * 0.9:
                        break
                    if re.search(r"[\u2217\*†‡§¶\u2020\u2021@]", cur["text"]):
                        break  # author line with a footnote marker
                    kept.append(cur)
                text = _clean(" ".join(l["text"] for l in kept))
                text = re.split(r"[\u2217\*†‡§¶\u2020\u2021]", text)[0]
                text = _clean(text)
                if 6 <= len(text) <= 220:
                    return text
    if not pages:
        return ""
    lines = [l.strip() for l in page_lines(pages[0])[:40] if l.strip()]
    skip = re.compile(
        r"@|arxiv|http|doi|university|institut|department|laborator|inc\.|ltd|research|"
        r"college|school|faculty|academy|press|conference|proceedings|preprint|"
        r"attribution|copyright|permission|licen[cs]e|provided|accepted|published",
        re.I,
    )
    cand: List[str] = []
    for line in lines:
        if skip.search(line):
            if cand:
                break
            continue
        if 12 <= len(line) <= 160 and not line[0].islower():
            cand.append(line)
            if len(cand) == 2:
                break
        elif cand:
            break
    return " ".join(cand).strip()[:200]


def build_outline(pages: List[Dict[str, Any]], layout: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    hidx = _height_index(layout)
    stream = _line_stream(pages, hidx)
    cands = _candidates(stream, hidx)
    headings, rejected, warnings = _filter(cands, stream)

    sections: List[Dict[str, Any]] = []
    for i, h in enumerate(headings):
        start = h["index"]
        end = headings[i + 1]["index"] if i + 1 < len(headings) else len(stream)
        skip = h.get("skip", 1)
        if h["title"].strip().lower() in ("abstract", "摘要"):
            for k in range(start + skip, end):
                line = stream[k]["clean"]
                if not line:
                    continue
                if re.match(r"^[\u2217\*†‡§¶]\s*$", line) or re.match(
                    r"^[\u2217\*†‡§¶]\s+\w", line
                ):
                    end = k
                    break
                if re.search(
                    r"(conference on|proceedings of|preprint|under review|copyright|\u00a9|"
                    r"accepted (at|for)|published in)",
                    line,
                    re.I,
                ) and k > start + 3:
                    end = k
                    break
        body = "\n".join(
            stream[k]["clean"] for k in range(start + skip, end) if not stream[k].get("skip")
        ).strip("\n")
        span_pages = sorted({stream[k]["page"] for k in range(start, min(end, len(stream)))})
        sid = f"S{i + 1}"
        sections.append(
            {
                "id": sid,
                "level": h["level"],
                "number": h["number"],
                "title": h["title"],
                "heading_line": h["ln"],
                "heading_ratio": h.get("ratio"),
                "page_start": h["page"],
                "page_end": span_pages[-1] if span_pages else h["page"],
                "chars": len(body),
                "text": body,
                "paragraphs": _paragraphs(stream, start + skip, end, sid),
                "is_references": bool(
                    re.match(r"^(references|bibliography|参考文献)$", h["title"].strip().lower())
                ),
            }
        )

    if not sections:
        warnings.append("no headings detected; fell back to fixed 2000-character windows")
        full = [{"page": r["page"], "ln": r["ln"], "clean": r["clean"]} for r in stream]
        buf: List[Dict[str, Any]] = []
        idx = 0
        for rec in full:
            buf.append(rec)
            if sum(len(r["clean"]) for r in buf) >= 2000:
                idx += 1
                sections.append(_window_section(buf, idx))
                buf = []
        if buf:
            idx += 1
            sections.append(_window_section(buf, idx))
        for s in sections:
            s["paragraphs"] = _paragraphs(full, 0, len(full), s["id"])[:4]

    slim = []
    for s in sections:
        t = {k: v for k, v in s.items() if k not in ("text", "paragraphs")}
        t["excerpt"] = " ".join(s["text"].split())[:400]
        t["paragraph_count"] = len(s["paragraphs"])
        t["paragraphs"] = [
            {"id": p["id"], "page": p["page"], "line": p["line"], "chars": p["chars"]}
            for p in s["paragraphs"]
        ]
        slim.append(t)

    return {
        "title": detect_title(pages, layout),
        "sections": slim,
        "rejected": rejected[:60],
        "warnings": warnings,
        "full_sections": sections,
        "stats": {
            "lines": len(stream),
            "candidates": len(cands),
            "accepted": len(sections),
            "rejected": len(rejected),
        },
    }


def _window_section(buf: List[Dict[str, Any]], idx: int) -> Dict[str, Any]:
    body = "\n".join(r["clean"] for r in buf)
    return {
        "id": f"S{idx}",
        "level": 1,
        "number": None,
        "title": f"窗口 {idx}（自动分块，非原文标题）",
        "heading_line": buf[0]["ln"],
        "heading_ratio": None,
        "page_start": buf[0]["page"],
        "page_end": buf[-1]["page"],
        "chars": len(body),
        "text": body,
        "paragraphs": [],
        "is_references": False,
        "fallback": True,
    }
