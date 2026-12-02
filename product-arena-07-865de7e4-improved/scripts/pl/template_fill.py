"""Fill only active, empty template metadata from supplied manuscript text."""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

from .texgen import _escape
from .textio import read_text, write_text


def _mask_comments(text: str) -> str:
    """Mask comments while preserving every offset and newline."""
    chars = list(text)
    for m in re.finditer(r"(?<!\\)%[^\n]*", text):
        for idx in range(m.start(), m.end()):
            chars[idx] = " "
    return "".join(chars)


def _balanced_command(text: str, command: str) -> Optional[Tuple[int, int, int, int]]:
    masked = _mask_comments(text)
    m = re.search(r"\\" + re.escape(command) + r"\s*(?:\[[^\]]*\])?\s*\{", masked)
    if not m:
        return None
    open_pos = m.end() - 1
    depth = 0
    for idx in range(open_pos, len(masked)):
        if masked[idx] == "{" and (idx == 0 or masked[idx - 1] != "\\"):
            depth += 1
        elif masked[idx] == "}" and (idx == 0 or masked[idx - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return m.start(), idx + 1, open_pos + 1, idx
    return None


def _abstract_span(text: str) -> Optional[Tuple[int, int, int, int]]:
    masked = _mask_comments(text)
    m = re.search(r"\\begin\s*\{abstract\}", masked)
    if not m:
        return None
    end = re.search(r"\\end\s*\{abstract\}", masked[m.end():])
    if not end:
        return None
    return m.start(), m.end() + end.end(), m.end(), m.end() + end.start()


def _title(text: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.M)
    if m:
        return m.group(1).strip()
    m = re.search(r"(?im)^title\s*[:：]\s*(.+)$", text)
    return m.group(1).strip() if m else ""


def _author(text: str) -> str:
    m = re.search(r"(?im)^(?:author|authors|作者)\s*[:：]\s*(.+)$", text)
    return m.group(1).strip() if m else ""


def _abstract(text: str) -> str:
    m = re.search(r"(?ims)^#{2,4}\s*(?:abstract|摘要)\s*$\s*(.+?)(?=^#{1,4}\s|^keywords?\s*[:：]|\Z)", text)
    if not m:
        m = re.search(r"(?is)\babstract\b\s*[:：]\s*(.+?)(?=\n\s*\n|$)", text)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def _is_placeholder(value: str) -> bool:
    v = value.strip()
    return (not v) or bool(re.fullmatch(
        r"(?i)(todo|tbd|xxx+|\{\{.*?\}\}|<.*?>|\\?ldots|title|title here|paper title|"
        r"your title|author|authors|author name|your name|name|待填|待补充|题目|作者)", v))


def fill(tex_path: str, manuscript: str, case: Dict[str, Any], project_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    if not manuscript:
        return []
    text, encoding = read_text(tex_path)
    patches: List[Dict[str, Any]] = []
    values = {
        "title": str(case.get("title") or "").strip() or _title(manuscript),
        "author": _author(manuscript),
        "abstract": _abstract(manuscript),
    }
    for field in ("title", "author", "abstract"):
        value = values[field]
        if not value:
            continue
        span = _abstract_span(text) if field == "abstract" else _balanced_command(text, field)
        if not span:
            continue
        start, end, content_start, content_end = span
        old_value = text[content_start:content_end]
        if not _is_placeholder(old_value):
            continue
        escaped = _escape(value)
        old = text[start:end]
        new = text[start:content_start] + escaped + text[content_end:end]
        line = text.count("\n", 0, start) + 1
        text = text[:start] + new + text[end:]
        patches.append({
            "file": os.path.relpath(tex_path, project_dir).replace("\\", "/") if project_dir else os.path.basename(tex_path), "line": line, "action": "fill_template",
            "field": field, "before": old, "after": new,
            "reason": f"active template {field} was empty/placeholder; filled from supplied manuscript",
            "source": "manuscript metadata/Abstract section", "safe": True,
        })
    if patches:
        write_text(tex_path, text, encoding)
    return patches
