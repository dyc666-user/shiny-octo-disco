"""Translation units: paragraph-level segments with stable ids and sentence splits.

Every segment keeps the paragraph id assigned by the layout parser (``S2-P1``),
the physical page it starts on, its section, and the protected source text.  The
id is the contract: the translation file must answer each id exactly once, so a
dropped or duplicated paragraph is detectable.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional

from . import protect
from .textio import normalize_keep_case, sentence_split

MAX_SEGMENT_CHARS = 1400


def page_end_of(section: Dict[str, Any], para: Dict[str, Any]) -> int:
    start = int(para.get("page") or section.get("page_start") or 1)
    end = int(section.get("page_end") or start)
    return max(start, end)


def build(sections: List[Dict[str, Any]], include_references: bool = False) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for sec in sections:
        if sec.get("is_references") and not include_references:
            continue
        for para in sec.get("paragraphs", []):
            text = normalize_keep_case(para.get("text") or "")
            if len(text) < 40:
                continue
            # a caption already becomes its own T*/F* segment; do not translate it twice
            if len(text) < 300 and re.match(r"^(?:Table|Figure|Fig\.?)\s*\d+[:.．、]", text):
                continue
            masked, tokens = protect.mask(text)
            sents = sentence_split(masked)
            if not sents:
                sents = [masked]
            out.append({
                "id": para["id"],
                "section": sec["id"],
                "section_title": sec.get("title") or "",
                "level": sec.get("level"),
                "is_references": bool(sec.get("is_references")),
                "page": int(para.get("page") or sec.get("page_start") or 1),
                "page_end": page_end_of(sec, para),
                "line": para.get("line"),
                "chars": len(text),
                "source": text,
                "source_masked": masked,
                "tokens": tokens,
                "sentences": [{"id": f"{para['id']}-S{i + 1}", "text": s} for i, s in enumerate(sents)],
            })
    return out


def split_long(segments: List[Dict[str, Any]], limit: int = MAX_SEGMENT_CHARS) -> List[Dict[str, Any]]:
    """Split over-long paragraphs at sentence boundaries, keeping the parent id."""
    out: List[Dict[str, Any]] = []
    for seg in segments:
        if seg["chars"] <= limit:
            out.append(seg)
            continue
        buf: List[Dict[str, str]] = []
        size = 0
        part = 1
        chunks: List[List[Dict[str, str]]] = []
        for s in seg["sentences"]:
            if size + len(s["text"]) > limit and buf:
                chunks.append(buf)
                buf, size = [], 0
            buf.append(s)
            size += len(s["text"])
        if buf:
            chunks.append(buf)
        for ch in chunks:
            text = " ".join(s["text"] for s in ch)
            # the sentences are already masked: keep only the parent tokens they use
            tokens = [t for t in seg.get("tokens", []) if f"⟦T{t['id']}⟧" in text]
            new = dict(seg)
            new.update({
                "id": f"{seg['id']}.{part}" if len(chunks) > 1 else seg["id"],
                "parent": seg["id"],
                "source": protect.unmask(text, tokens)[0],
                "source_masked": text,
                "tokens": tokens,
                "chars": len(text),
                "sentences": [{"id": f"{seg['id']}.{part}-S{i + 1}", "text": s["text"]} for i, s in enumerate(ch)],
            })
            out.append(new)
            part += 1
    return out


def priority(seg: Dict[str, Any]) -> int:
    kind = seg.get("kind") or "paragraph"
    if kind in ("table_caption", "figure_caption"):
        return 2
    if kind == "table_row":
        return 6
    title = (seg.get("section_title") or "").lower()
    if re.search(r"abstract|摘要", title):
        return 0
    if re.search(r"introduction|引言|前言", title):
        return 1
    if re.search(r"conclusion|discussion|结论|讨论", title):
        return 2
    if re.search(r"method|approach|model|方法|模型", title):
        return 3
    if re.search(r"result|experiment|结果|实验", title):
        return 4
    if seg.get("is_references"):
        return 9
    return 5


def order(segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(segments, key=lambda s: (priority(s), s["page"], s["id"]))


def write_jsonl(path: str, rows: Iterable[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_jsonl(path: str) -> List[Dict[str, Any]]:
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def build_tables(tables: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Captions, header rows and text-bearing body rows of recovered tables."""
    out: List[Dict[str, Any]] = []
    for t in tables or []:
        page = int(t.get("page") or 1)
        cap = (t.get("caption") or "").strip()
        if cap:
            masked, tokens = protect.mask(cap)
            out.append({
                "id": f"{t['id']}-CAP", "kind": "table_caption", "table": t["id"],
                "section": "T", "section_title": f"表 {t.get('label', t['id'])}",
                "page": page, "page_end": page, "chars": len(cap),
                "source": cap, "source_masked": masked, "tokens": tokens,
                "sentences": [{"id": f"{t['id']}-CAP-S1", "text": masked}],
            })
        cells = t.get("cells") or []
        for ri, row in enumerate(cells):
            text = " | ".join(c for c in row if str(c).strip())
            if not text or len(re.findall(r"[A-Za-z]{2,}", text)) < 2:
                continue
            masked, tokens = protect.mask(text)
            out.append({
                "id": f"{t['id']}-{'HEAD' if ri == 0 else f'R{ri}'}",
                "kind": "table_row", "table": t["id"], "row": ri,
                "section": "T", "section_title": f"表 {t.get('label', t['id'])} 第 {ri + 1} 行",
                "page": page, "page_end": page, "chars": len(text),
                "source": text, "source_masked": masked, "tokens": tokens,
                "sentences": [{"id": f"{t['id']}-R{ri}-S1", "text": masked}],
            })
    return out


FIG_RE = re.compile(r"^(?:Figure|Fig\.?)\s*(\d+)[:.．、]\s*(.+)$")


def build_figures(page_texts: List[str]) -> List[Dict[str, Any]]:
    """Figure captions found at line starts (one line per caption)."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for pno, text in enumerate(page_texts, 1):
        for line in (text or "").splitlines():
            m = FIG_RE.match(line.strip())
            if not m:
                continue
            label, cap = m.group(1), m.group(2).strip()
            if len(cap) < 12 or (pno, label) in seen:
                continue
            seen.add((pno, label))
            masked, tokens = protect.mask(cap)
            out.append({
                "id": f"F{label}-CAP", "kind": "figure_caption",
                "section": "F", "section_title": f"图 {label}",
                "page": pno, "page_end": pno, "chars": len(cap),
                "source": cap, "source_masked": masked, "tokens": tokens,
                "sentences": [{"id": f"F{label}-CAP-S1", "text": masked}],
            })
            if len(out) >= 40:
                return out
    return out


def translation_zh(row: Dict[str, Any]) -> str:
    """Return full target text, deriving it from sentence_zh when omitted."""
    zh = str(row.get("zh") or "").strip()
    if zh:
        return zh
    sentence_zh = row.get("sentence_zh")
    if isinstance(sentence_zh, list):
        return "".join(str(part) for part in sentence_zh).strip()
    return ""


def pending_segments(segments: List[Dict[str, Any]],
                     translations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return only segments without a substantive translation."""
    done = set()
    for row in translations:
        tid = str(row.get("id") or "")
        zh = translation_zh(row)
        if tid and zh and not zh.upper().startswith("UNTRANSLATED"):
            done.add(tid)
    return [s for s in segments if s["id"] not in done]


def next_batch(segments: List[Dict[str, Any]], translations: List[Dict[str, Any]],
               count: int = 20, max_chars: int = 7000) -> tuple:
    """Build a bounded adaptive batch and report the remaining segment count.

    Short table rows share a request, while long paragraphs cannot exceed the
    character budget.  The first segment is always admitted so progress cannot
    deadlock on an unusually long unit.
    """
    pending = pending_segments(segments, translations)
    batch: List[Dict[str, Any]] = []
    chars = 0
    for seg in pending:
        if batch and (len(batch) >= count or chars + int(seg.get("chars") or 0) > max_chars):
            break
        batch.append(seg)
        chars += int(seg.get("chars") or 0)
    return batch, len(pending)


def worksheet(segments: List[Dict[str, Any]], glossary: List[Dict[str, str]],
              start: int = 0, count: int = 10) -> str:
    """Render a translation batch for the model: source + protected markers + terms."""
    batch = segments[start:start + count]
    lines = []
    if start == 0:
        lines.append("# 翻译工作单\n")
        lines.append("把每段的译文写入 `translations.jsonl`，一行一段；多句段用 sentence_zh 按源句顺序给出译文：")
        lines.append('`{"id":"S2-P1","sentence_zh":["第一句译文。","第二句译文。"],"rationale":"术语与限定关系处理依据","uncertainty":[]}`\n')
        if glossary:
            lines.append("## 已锁定术语（必须逐条照用）\n")
            for g in glossary[:60]:
                lines.append(f"- {g['term']} → {g['zh']}")
            lines.append("")
    lines.append(f"## 本批 {len(batch)} 段（原序列 {start + 1}–{start + len(batch)}）\n")
    for seg in batch:
        page_span = f"p.{seg['page']}" if seg.get("page_end", seg["page"]) == seg["page"] else f"p.{seg['page']}–{seg['page_end']}"
        lines.append(f"### {seg['id']} · {page_span} · {seg['section_title']}")
        lines.append("```text")
        lines.append(seg["source_masked"])
        lines.append("```")
        if len(seg.get("sentences") or []) > 1:
            lines.append("源句 ID：" + "、".join(s["id"] for s in seg["sentences"]))
        if seg.get("tokens"):
            pairs = "; ".join(f"⟦T{t['id']}⟧={t['text']}" for t in seg["tokens"][:12])
            lines.append(f"占位符：{pairs}")
        lines.append("")
    return "\n".join(lines)


def stats(segments: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_page: Dict[int, int] = {}
    for s in segments:
        by_page[s["page"]] = by_page.get(s["page"], 0) + 1
    return {
        "segments": len(segments),
        "chars": sum(s["chars"] for s in segments),
        "pages": len(by_page),
        "tokens": sum(len(s["tokens"]) for s in segments),
        "per_priority": {p: sum(1 for s in segments if priority(s) == p) for p in range(10)},
    }
