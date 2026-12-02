"""Build a compact, evidence-preserving digest of a paper for the note writer.

The digest is the *only* thing the language model reads.  It keeps the paper's
own section order and, for each section, quotes the first sentences of each
paragraph together with page and line numbers, so a note sentence can later be
anchored to a page and verified verbatim against the PDF text.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .textio import clip, first_sentences, normalize_keep_case, sentence_split

CAPTION = re.compile(r"^((?:figure|fig\.|table|scheme|algorithm|图|表)\s*[0-9]+[a-z]?)[\.\:\s]", re.I)
NUM_TOKEN = re.compile(
    r"(?<![\w.])("
    r"\d+(?:[.,]\d+)?\s*(?:%|‰|percent|倍|×)"
    r"|\d+(?:[.,]\d+)?\s*(?:BLEU|F1|ROUGE(?:-L)?|accuracy|precision|recall|AUC|AUROC|IoU|mAP|PSNR|SSIM|RMSE|MAE|MAPE|R2|R²)"
    r"|p\s*[<>=]\s*0?\.\d+"
    r"|\d+(?:[.,]\d+)?\s*(?:B|M|K|G|T)\s*(?:parameters|params|tokens|examples|images|samples)?"
    r"|\d+(?:[.,]\d+)?\s*(?:GB|TB|MB|hours|hrs|days|epochs|steps|seconds|ms)"
    r")",
    re.I,
)
METRIC_WORDS = re.compile(
    r"\b(bleu|accuracy|f1|precision|recall|auc|auroc|iou|map|psnr|ssim|rmse|mae|"
    r"perplexity|exact match|em|rouge|correlation|r2|r²|error rate)\b",
    re.I,
)

SECTION_PRIORITY = {
    "abstract": 3.0,
    "摘要": 3.0,
    "introduction": 1.6,
    "引言": 1.6,
    "related work": 0.6,
    "background": 0.8,
    "method": 2.0,
    "methods": 2.0,
    "approach": 2.0,
    "methodology": 2.0,
    "materials and methods": 2.0,
    "experiment": 2.0,
    "experiments": 2.0,
    "results": 2.2,
    "results and discussion": 2.2,
    "discussion": 1.8,
    "conclusion": 1.8,
    "conclusions": 1.8,
    "limitations": 2.0,
    "appendix": 0.3,
}


def _is_ref_caption(line: str) -> bool:
    return bool(re.match(r"^\[\d+\]", line.strip()))


def captions(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for page in pages:
        lines = page["text"].split("\n")
        for i, raw in enumerate(lines):
            line = re.sub(r"\s+", " ", raw).strip()
            m = CAPTION.match(line)
            if not m or _is_ref_caption(line):
                continue
            label = re.sub(r"\s+", " ", m.group(1)).strip()
            key = (page["page"], label.lower())
            if key in seen:
                continue
            seen.add(key)
            body = [line]
            for nxt in lines[i + 1 : i + 4]:
                n = re.sub(r"\s+", " ", nxt).strip()
                if not n or CAPTION.match(n):
                    break
                body.append(n)
                if len(" ".join(body)) > 260 or n.endswith("."):
                    break
            out.append(
                {
                    "label": label,
                    "page": page["page"],
                    "line": i + 1,
                    "caption": clip(" ".join(body), 300),
                }
            )
    return out


def numbers(pages: List[Dict[str, Any]], limit: int = 60) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for page in pages:
        text = page["text"]
        for sent in sentence_split(text):
            if not NUM_TOKEN.search(sent):
                continue
            for m in NUM_TOKEN.finditer(sent):
                value = re.sub(r"\s+", " ", m.group(1)).strip()
                key = (value.lower(), page["page"])
                if key in seen:
                    continue
                seen.add(key)
                metric = bool(METRIC_WORDS.search(sent))
                out.append(
                    {
                        "value": value,
                        "page": page["page"],
                        "metric": metric,
                        "context": clip(sent, 200),
                    }
                )
    out.sort(key=lambda r: (not r["metric"], len(r["context"])))
    return out[:limit]


def section_text_by_id(pages: List[Dict[str, Any]], sections: List[Dict[str, Any]]) -> Dict[str, str]:
    """Re-attach the body text of each section (outline stores excerpts only)."""
    full: Dict[str, str] = {}
    pos = 0
    for sec in sections:
        body = sec.get("text", "")
        if body:
            full[sec["id"]] = body
            continue
        # fall back to the excerpt when the outline was slimmed
        full[sec["id"]] = sec.get("excerpt", "")
    return full


def _priority(sec: Dict[str, Any]) -> float:
    title = (sec.get("title") or "").strip().lower()
    for key, w in SECTION_PRIORITY.items():
        if title == key or title.startswith(key + " ") or title.startswith(key + ":"):
            return w
    for key, w in SECTION_PRIORITY.items():
        if key in title:
            return w * 0.8
    return 1.0 if sec.get("level", 1) == 1 else 0.5


def build_digest(
    pages: List[Dict[str, Any]],
    outline: Dict[str, Any],
    meta: Dict[str, Any],
    budget: int = 26000,
) -> Dict[str, Any]:
    sections = outline["sections"]
    full = outline.get("full_sections", [])

    entries: List[Dict[str, Any]] = []
    for sec in full:
        title = sec["title"]
        body = sec["text"]
        paras = sec.get("paragraphs", [])
        quoted: List[Dict[str, Any]] = []
        for p in paras[:8]:
            quoted.append(
                {
                    "paragraph": p["id"],
                    "page": p["page"],
                    "text": first_sentences(p["text"], n=2, max_chars=320),
                }
            )
        nums = [
            {"value": m.group(1), "page": sec["page_start"]}
            for m in NUM_TOKEN.finditer(body)
        ][:8]
        entries.append(
            {
                "id": sec["id"],
                "level": sec["level"],
                "title": title,
                "page_start": sec["page_start"],
                "page_end": sec["page_end"],
                "chars": sec["chars"],
                "is_references": sec["is_references"],
                "priority": _priority(sec),
                "topic_sentences": quoted,
                "numbers": nums,
                "excerpt_head": clip(body, 600),
                "excerpt_tail": clip(body[-800:], 400),
            }
        )

    content = [e for e in entries if not e["is_references"]]
    if not content:
        content = entries

    # Reserve room for abstract, captions and the numeric inventory.
    caps = captions(pages)[:40]
    nums = numbers(pages)[:40]
    reserved = 1200 + 120 * len(caps) + 90 * len(nums)
    body_budget = max(4000, budget - reserved)

    weights = [e["priority"] * max(0.2, min(1.0, e["chars"] / 2500.0)) for e in content]
    total_w = sum(weights) or 1.0
    for e, w in zip(content, weights):
        e["budget"] = int(body_budget * w / total_w)
        e["budget"] = max(400, min(e["budget"], 3000))

    used = 0
    emitted = 0
    for e in content:
        if used > body_budget:
            e["md"] = ""
            continue
        parts = [f"### {e['id']} {e['title']} (p.{e['page_start']}-{e['page_end']}, {e['chars']} chars)"]
        room = max(300, e["budget"])
        for q in e["topic_sentences"][:3]:
            line = f"- [{q['paragraph']} p.{q['page']}] {q['text']}"
            if used + len(line) > body_budget or room <= 0:
                break
            parts.append(line)
            used += len(line)
            room -= len(line)
        if e["numbers"]:
            vals = ", ".join(dict.fromkeys(n["value"] for n in e["numbers"]))
            parts.append(f"- 数值: {vals}")
        e["md"] = "\n".join(parts)
        emitted += 1
        e.pop("budget", None)

    lines: List[str] = []
    lines.append(f"# 证据摘要 / evidence digest — {outline.get('title') or meta.get('path')}")
    lines.append(
        f"- source: `{meta.get('path')}` | pages: {meta.get('page_count')} | "
        f"extractor: {meta.get('backend')} {meta.get('backend_version')} | sha256: {str(meta.get('sha256'))[:16]}"
    )
    lines.append("\n## 文档结构 / document map")
    for e in entries:
        flag = " (references)" if e["is_references"] else ""
        lines.append(
            f"- {e['id']} | {e['level']} | {e['title']} | p.{e['page_start']}-{e['page_end']} | {e['chars']} chars{flag}"
        )
    lines.append("\n## 章节证据 / section evidence")
    omitted = []
    for e in content:
        if not e.get("md"):
            omitted.append(e["id"])
            continue
        lines.append(e.pop("md"))
    if omitted:
        lines.append(
            "\n_以下章节因篇幅预算未展开，可在需要时用 `paper_notes.py digest --budget` 增大预算或读取 pages.json："
            + ", ".join(omitted)
            + "_"
        )

    if caps:
        lines.append("\n## 图表清单 / figures & tables (caption is verbatim)")
        for c in caps:
            lines.append(f"- {c['label']} (p.{c['page']}, L{c['line']}): {c['caption']}")

    if nums:
        lines.append("\n## 数值清单 / numeric claims (page, context)")
        for n in nums:
            mark = "*" if n["metric"] else "-"
            lines.append(f"{mark} {n['value']} — p.{n['page']} — {n['context']}")

    if outline.get("warnings"):
        lines.append("\n## 解析警告 / extraction warnings")
        for w in outline["warnings"]:
            lines.append(f"- {w}")

    md = "\n".join(lines)
    if len(md) > budget:
        head = lines[: lines.index("\n## 章节证据 / section evidence") + 1] if "\n## 章节证据 / section evidence" in lines else []
        blocks = [ln for ln in lines if ln.startswith("### ")]
        tail_start = lines.index("\n## 图表清单 / figures & tables (caption is verbatim)") if "\n## 图表清单 / figures & tables (caption is verbatim)" in lines else len(lines)
        tail = lines[tail_start:]
        dropped: List[str] = []
        while blocks and len("\n".join(head + blocks + tail)) > budget:
            removed = blocks.pop()
            dropped.append(removed.split()[1] if len(removed.split()) > 1 else removed[:6])
        note = (
            ["\n_以下章节因篇幅预算未展开：" + ", ".join(reversed(dropped)) + "_"] if dropped else []
        )
        md = "\n".join(head + blocks + note + tail)
    return {
        "markdown": md,
        "entries": entries,
        "captions": caps,
        "numbers": nums,
        "budget": budget,
        "chars": len(md),
    }


def digest_for_section(
    pages: List[Dict[str, Any]], outline: Dict[str, Any], section_id: str, limit: int = 6000
) -> Optional[Dict[str, Any]]:
    for sec in outline.get("full_sections", []):
        if sec["id"] != section_id:
            continue
        paras = [
            {"paragraph": p["id"], "page": p["page"], "line": p["line"], "text": clip(p["text"], 900)}
            for p in sec.get("paragraphs", [])
        ]
        return {
            "id": sec["id"],
            "title": sec["title"],
            "page_start": sec["page_start"],
            "page_end": sec["page_end"],
            "chars": sec["chars"],
            "paragraphs": paras,
            "text_clipped": clip(sec["text"], limit),
        }
    return None
