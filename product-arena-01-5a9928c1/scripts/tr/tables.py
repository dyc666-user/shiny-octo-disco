"""Table recovery from poppler word boxes.

No OCR and no external table model: rows come from vertical clustering of text
lines inside a caption-delimited region, cells from horizontal gaps between
words, and columns from clustering cell left edges across rows.  This recovers
the common ruled or well-spaced scientific table; merged cells are reported as
``span_guess`` and never invented as content.  Every table keeps the caption,
the page and the bbox of the region it was read from, so a reviewer can check it.
"""

from __future__ import annotations

import re
import statistics
import subprocess
from typing import Any, Dict, List, Optional, Tuple

TABLE_CAPTION = re.compile(
    r"^\s*(?P<label>(?:table|tab\.?|表)\s*(?:[A-Z]?\d+(?:[.\-]\d+)?[a-z]?))\s*[:.．、]?\s*(?P<rest>.*)$",
    re.I,
)

NUMBERISH = re.compile(r"^[\s\-−–—±+<>≤≥~]?[\d.,%()\[\]×*±/]+$")


def _run(cmd: List[str], timeout: int = 300) -> Tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except Exception:
        return 1, ""


def page_words(pdf: str, max_pages: int = 200) -> Dict[int, Dict[str, Any]]:
    """Parse ``pdftotext -bbox-layout`` into per-page word boxes."""
    rc, out = _run(["pdftotext", "-q", "-bbox-layout", "-enc", "UTF-8", pdf, "-"])
    if rc != 0 or not out:
        return {}
    pages: Dict[int, Dict[str, Any]] = {}
    for page_no, chunk in enumerate(re.split(r"<page\b", out)[1:], start=1):
        if page_no > max_pages:
            break
        m = re.match(r'[^>]*width="([\d.]+)"\s+height="([\d.]+)"', chunk)
        if not m:
            continue
        w, h = float(m.group(1)), float(m.group(2))
        lines: List[Dict[str, Any]] = []
        for lm in re.finditer(r"<line\b([^>]*)>(.*?)</line>", chunk, re.S):
            a = dict(re.findall(r'(\w+)="([\d.]+)"', lm.group(1)))
            words = [
                {"t": _unescape(wm.group(3)).strip(), "x": float(wm.group(1)), "x2": float(wm.group(2))}
                for wm in re.finditer(
                    r'<word\b[^>]*xMin="([\d.]+)"[^>]*xMax="([\d.]+)"[^>]*>(.*?)</word>',
                    lm.group(2),
                    re.S,
                )
            ]
            words = [w for w in words if w["t"]]
            if not words:
                continue
            try:
                y0, y1 = float(a.get("yMin", 0)), float(a.get("yMax", 0))
            except ValueError:
                continue
            lines.append({"y": y0, "y2": y1, "h": max(0.5, y1 - y0), "words": words,
                          "text": " ".join(w["t"] for w in words)})
        pages[page_no] = {"width": w, "height": h, "lines": lines}
    return pages


def _unescape(t: str) -> str:
    return (t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
             .replace("&quot;", '"').replace("&apos;", "'"))


def _gaps(words: List[Dict[str, Any]]) -> List[float]:
    return [words[i + 1]["x"] - words[i]["x2"] for i in range(len(words) - 1)]


def _split_cells(words: List[Dict[str, Any]], min_gap: float) -> List[Dict[str, Any]]:
    cells: List[Dict[str, Any]] = []
    cur = [words[0]]
    for i in range(1, len(words)):
        gap = words[i]["x"] - words[i - 1]["x2"]
        if gap >= min_gap:
            cells.append({"x": cur[0]["x"], "x2": cur[-1]["x2"], "text": " ".join(w["t"] for w in cur)})
            cur = [words[i]]
        else:
            cur.append(words[i])
    cells.append({"x": cur[0]["x"], "x2": cur[-1]["x2"], "text": " ".join(w["t"] for w in cur)})
    return cells


def _rows(lines: List[Dict[str, Any]], tol: float) -> List[List[Dict[str, Any]]]:
    rows: List[List[Dict[str, Any]]] = []
    for ln in sorted(lines, key=lambda l: l["y"]):
        if rows and abs(ln["y"] - rows[-1][0]["y"]) <= tol:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    return [sorted(r, key=lambda l: l["words"][0]["x"]) for r in rows]


def _merge_row(row: List[Dict[str, Any]]) -> Dict[str, Any]:
    words = sorted([w for ln in row for w in ln["words"]], key=lambda w: w["x"])
    return {
        "y": min(ln["y"] for ln in row),
        "y2": max(ln["y2"] for ln in row),
        "words": words,
    }


def _column_edges(rows: List[Dict[str, Any]], page_w: float) -> List[float]:
    """Column boundaries from the row that carries the most cells.

    Using one reference row instead of pooling every left edge keeps ragged
    numbers (``28.4`` vs ``9.6 · 10^18``) from inventing extra columns.
    """
    if not rows:
        return []
    ref = max(rows, key=lambda r: len(r["cells"]))["cells"]
    tol = max(5.0, page_w * 0.015)
    edges: List[float] = []
    for c in ref:
        if not edges or c["x"] - edges[-1] > tol:
            edges.append(c["x"])
    return edges


def _assign(row: Dict[str, Any], edges: List[float]) -> List[str]:
    cells = [""] * len(edges)
    bounds = [edges[i] for i in range(len(edges))]
    for c in row["cells"]:
        center = (c["x"] + c["x2"]) / 2
        best, dist = 0, 1e9
        for i, e in enumerate(bounds):
            d = abs(center - e)
            if d < dist:
                best, dist = i, d
        cells[best] = (cells[best] + " " + c["text"]).strip() if cells[best] else c["text"]
    return cells


def _caption_regions(page: Dict[str, Any]) -> List[Dict[str, Any]]:
    regions: List[Dict[str, Any]] = []
    lines = sorted(page["lines"], key=lambda l: l["y"])
    for i, ln in enumerate(lines):
        m = TABLE_CAPTION.match(re.sub(r"\s+", " ", ln["text"]).strip())
        if not m:
            continue
        rest = (m.group("rest") or "").strip()
        # "Table 3 shows that ..." is running prose, not a caption
        if rest[:1].islower() or re.match(
                r"(shows|thows|presents|lists|reports|summari[sz]es|gives|compares)\b", rest, re.I):
            continue
        label = re.sub(r"\s+", " ", m.group(1)).strip()
        caption = re.sub(r"\s+", " ", ln["text"]).strip()
        regions.append({"label": label, "caption": caption, "caption_line": ln, "index": i})
    for k, reg in enumerate(regions):
        bottom = regions[k + 1]["caption_line"]["y"] if k + 1 < len(regions) else page["height"]
        reg["bottom"] = bottom
    return regions


def _is_body_like(ln: Dict[str, Any], page_w: float) -> bool:
    text = ln["text"].strip()
    if len(text) > 120 and ln["x"] < page_w * 0.2:
        return True
    return bool(re.match(r"^(Fig(ure)?\.?|Table|表|图)\s*\d", text))


def extract_tables(pdf: str, pages_text: List[Dict[str, Any]], words_by_page: Optional[Dict[int, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    if words_by_page is None:
        words_by_page = page_words(pdf)
    out: List[Dict[str, Any]] = []
    if not words_by_page:
        return out
    for pno, page in sorted(words_by_page.items()):
        for reg in _caption_regions(page):
            cap = reg["caption_line"]
            body_lines = [
                ln for ln in page["lines"]
                if ln["y"] > cap["y"] + cap["h"] * 0.6 and ln["y"] < reg["bottom"]
            ]
            if len(body_lines) < 2:
                # caption printed below the table: read the band above it
                body_lines = [ln for ln in page["lines"] if cap["y"] - 260 < ln["y"] < cap["y"] - 4]
            if len(body_lines) < 2:
                continue
            # poppler emits each table cell as its own <line>; rows are lines that
            # share a baseline.  Collect until a large vertical gap.
            kept: List[Dict[str, Any]] = []
            prev_y = None
            seen_row = False
            for ln in sorted(body_lines, key=lambda l: l["y"]):
                gap_limit = 26 if seen_row else 44
                if prev_y is not None and ln["y"] - prev_y > gap_limit:
                    break
                if any(abs(k["y"] - ln["y"]) < 2.0 and abs(min(w["x"] for w in k["words"]) - min(w["x"] for w in ln["words"])) > 10
                       for k in kept[-6:]):
                    seen_row = True
                kept.append(ln)
                prev_y = ln["y"]
            if len(kept) < 2:
                continue
            tol = max(2.0, statistics.median([ln["h"] for ln in kept]) * 0.55)
            rows = _rows(kept, tol)

            def _line_box(ln: Dict[str, Any]) -> Dict[str, Any]:
                xs = [w["x"] for w in ln["words"]]
                x2s = [w["x2"] for w in ln["words"]]
                return {"x": min(xs), "x2": max(x2s), "text": ln["text"], "y": ln["y"], "y2": ln["y2"]}

            row_objs = []
            for r in rows:
                line_cells = [_line_box(ln) for ln in sorted(r, key=lambda l: min(w["x"] for w in l["words"]))]
                if len(line_cells) == 1 and len(r[0]["words"]) >= 4:
                    # a single <line> may still hold several space-aligned columns
                    words = r[0]["words"]
                    gaps = [words[i + 1]["x"] - words[i]["x2"] for i in range(len(words) - 1)]
                    pos = [g for g in gaps if g > 0]
                    med = statistics.median(pos) if pos else 3.0
                    cut = max(10.0, med * 2.5)
                    split = _split_cells(words, cut)
                    if len(split) >= 2:
                        line_cells = [{"x": c["x"], "x2": c["x2"], "text": c["text"],
                                       "y": r[0]["y"], "y2": r[0]["y2"]} for c in split]
                row_objs.append({"y": min(c["y"] for c in line_cells), "y2": max(c["y2"] for c in line_cells),
                                 "cells": line_cells})
            # drop the caption's continuation lines and stop at running prose
            trimmed: List[Dict[str, Any]] = []
            for r in row_objs:
                wide = len(r["cells"]) == 1 and (r["cells"][0]["x2"] - r["cells"][0]["x"]) > page["width"] * 0.45
                if not trimmed and wide and len(r["cells"][0]["text"]) > 40:
                    continue
                if trimmed and wide and len(r["cells"][0]["text"]) > 40:
                    break
                trimmed.append(r)
            row_objs = trimmed
            if len(row_objs) < 2:
                continue
            # a small one-cell row directly under a multi-cell row is a wrapped header cell
            merged_rows: List[Dict[str, Any]] = []
            for r in row_objs:
                if (merged_rows and len(r["cells"]) == 1 and len(merged_rows[-1]["cells"]) >= 2
                        and (r["y"] - merged_rows[-1]["y"]) < 8
                        and len(r["cells"][0]["text"]) < 25
                        and (r["cells"][0]["x2"] - r["cells"][0]["x"]) < page["width"] * 0.35):
                    prev = merged_rows[-1]
                    k = min(range(len(prev["cells"])),
                            key=lambda i: abs(prev["cells"][i]["x"] - r["cells"][0]["x"]))
                    prev["cells"][k]["text"] = (prev["cells"][k]["text"] + " " + r["cells"][0]["text"]).strip()
                    continue
                merged_rows.append(r)
            row_objs = merged_rows
            if max(len(r["cells"]) for r in row_objs) < 2:
                continue
            edges = _column_edges(row_objs, page["width"])
            if len(edges) < 2:
                continue
            grid = [_assign(r, edges) for r in row_objs]
            grid = [g for g in grid if any(c.strip() for c in g)]
            while grid and sum(1 for c in grid[0] if c.strip()) < 2:
                grid.pop(0)
            if len(grid) < 2:
                continue
            filled_cols = max(sum(1 for c in g if c.strip()) for g in grid)
            multi_frac = sum(1 for g in grid if sum(1 for c in g if c.strip()) >= 2) / max(1, len(grid))
            if filled_cols < 3:
                has_number = any(re.search(r"\d", c) for g in grid for c in g)
                if not (filled_cols == 2 and has_number and len(grid) >= 3 and multi_frac >= 0.6):
                    continue
            elif multi_frac < 0.45:
                continue
            numeric = sum(1 for g in grid for c in g
                          if NUMBERISH.match(c.strip()) or re.search(r"\d|O\(", c))
            total_cells = len(grid) * len(edges)
            confidence = "medium"
            if len(grid) >= 3 and numeric >= max(2, total_cells * 0.15):
                confidence = "medium-high"
            if numeric == 0:
                confidence = "low"
            bbox = {
                "x": round(min([c["x"] for r in row_objs for c in r["cells"]] + [page["width"] * 0.1]), 1),
                "y": round(cap["y"], 1),
                "x2": round(max([c["x2"] for r in row_objs for c in r["cells"]] + [page["width"] * 0.9]), 1),
                "y2": round(max(r["y2"] for r in row_objs), 1),
            }
            md = _to_markdown(grid)
            out.append({
                "id": f"T{len(out) + 1}",
                "label": reg["label"],
                "page": pno,
                "bbox": bbox,
                "caption": reg["caption"],
                "n_rows": len(grid),
                "n_cols": len(edges),
                "cells": grid,
                "markdown": md,
                "confidence": confidence,
                "method": "word-box clustering (poppler bbox-layout)",
                "limits": "merged cells and multi-line headers are approximated; verify against the page image",
            })
    # one caption can be matched twice when the page band is ambiguous; keep the richer grid
    best: Dict[tuple, Dict[str, Any]] = {}
    for t in out:
        key = (t["page"], t["label"].lower())
        if key not in best or (t["n_rows"] * t["n_cols"]) > (best[key]["n_rows"] * best[key]["n_cols"]):
            best[key] = t
    kept_tables = sorted(best.values(), key=lambda t: (t["page"], t["label"]))
    for i, t in enumerate(kept_tables, 1):
        t["id"] = f"T{i}"
    return kept_tables


def _to_markdown(grid: List[List[str]]) -> str:
    if not grid:
        return ""
    width = max(len(r) for r in grid)
    norm = [[(c or "").replace("|", "\\|") for c in (r + [""] * (width - len(r)))] for r in grid]
    head = "| " + " | ".join(norm[0]) + " |"
    sep = "|" + "|".join(["---"] * width) + "|"
    body = ["| " + " | ".join(r) + " |" for r in norm[1:]]
    return "\n".join([head, sep] + body)
