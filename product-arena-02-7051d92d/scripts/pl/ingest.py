"""Locate and read the manuscript, glossary and style instructions."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple

from . import extract
from .textio import read_text

TEXT_EXT = (".md", ".markdown", ".txt", ".tex", ".latex", ".text", ".rst", ".csv", ".tsv")
SKIP_NAMES = ("task.md", "readme.md", "readme.txt", "case.json", "challenge.json", "config.json")
GLOSSARY_HINTS = ("glossary", "termbase", "terminology", "term", "lexicon", "术语")
STYLE_HINTS = ("style", "guide", "instruction", "风格", "规范")


def detect_language(text: str) -> str:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    letters = len(re.findall(r"[A-Za-z]", text))
    return "zh" if cjk >= 20 and cjk * 3 >= letters else "en"


def read_docx(path: str) -> str:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    import html
    return html.unescape(text)


def read_pdf(path: str, work: str) -> Tuple[str, List[str]]:
    doc = extract.extract_pdf(path, os.path.join(work, "extract"))
    if doc.get("blocked"):
        return "", doc.get("warnings") or ["no text layer"]
    pages = [(p.get("text") or "").strip() for p in doc["pages"]]
    return "\n\n".join(pages), []


def _candidate_files(input_dir: str) -> List[str]:
    out = []
    for root, _, files in os.walk(input_dir):
        for f in sorted(files):
            low = f.lower()
            if low in SKIP_NAMES:
                continue
            if low.endswith(TEXT_EXT) or low.endswith(".docx") or low.endswith(".pdf"):
                out.append(os.path.join(root, f))
    return out


def _hint(name: str, hints) -> bool:
    low = name.lower()
    return any(h in low for h in hints)


def _read_any(path: str, work: str) -> Tuple[str, List[str]]:
    low = path.lower()
    if low.endswith(".docx"):
        try:
            return read_docx(path), []
        except Exception as exc:
            return "", [f"{os.path.basename(path)}: docx unreadable ({exc})"]
    if low.endswith(".pdf"):
        return read_pdf(path, work)
    try:
        return read_text(path), []
    except Exception as exc:
        return "", [f"{os.path.basename(path)}: unreadable ({exc})"]


def parse_glossary(text: str) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    stripped = text.strip()
    if not stripped:
        return rows
    if stripped[0] in "[{":
        try:
            data = json.loads(stripped)
            items = data if isinstance(data, list) else (
                data.get("terms") or data.get("glossary") or data.get("entries") or [])
            for it in items:
                if isinstance(it, dict):
                    src = it.get("source") or it.get("term") or it.get("from") or it.get("原文") or ""
                    tgt = it.get("target") or it.get("preferred") or it.get("to") or it.get("译名") or ""
                    if src:
                        rows.append({"source": str(src).strip(), "target": str(tgt).strip() or str(src).strip(),
                                     "note": str(it.get("note") or "")})
            return rows
        except Exception:
            pass
    # markdown table or CSV
    lines = [l for l in stripped.splitlines() if l.strip()]
    if lines and "|" in lines[0]:
        for line in lines:
            if set(line.replace("|", "").strip()) <= set("-: "):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and cells[0].lower() not in ("source", "term", "原文", "术语"):
                rows.append({"source": cells[0], "target": cells[1], "note": cells[2] if len(cells) > 2 else ""})
        return rows
    reader = csv.reader(io.StringIO(stripped))
    for i, cells in enumerate(reader):
        if not cells:
            continue
        if i == 0 and cells[0].strip().lower() in ("source", "term", "原文", "术语"):
            continue
        if len(cells) >= 2:
            rows.append({"source": cells[0].strip(), "target": cells[1].strip(),
                         "note": cells[2].strip() if len(cells) > 2 else ""})
    return rows


def load(input_dir: str, case: Dict[str, Any], work: str) -> Dict[str, Any]:
    warnings: List[str] = []
    files = _candidate_files(input_dir)

    explicit = []
    for key in ("manuscript", "manuscript_path", "document", "source_file", "files", "input_files"):
        val = case.get(key)
        if isinstance(val, str):
            explicit.append(val)
        elif isinstance(val, list):
            explicit.extend(str(x) for x in val)
    picked: Optional[str] = None
    for name in explicit:
        cand = name if os.path.isabs(name) else os.path.join(input_dir, os.path.basename(name))
        if os.path.exists(cand):
            picked = cand
            break

    if not picked:
        docs = [f for f in files if not _hint(os.path.basename(f), GLOSSARY_HINTS + STYLE_HINTS)]
        if not docs:
            return {"doc": None, "glossary": [], "style": "", "language": "en",
                    "files": [os.path.basename(f) for f in files], "warnings": ["no manuscript file found"]}
        def size(f: str) -> int:
            try:
                return os.path.getsize(f)
            except OSError:
                return 0
        docs.sort(key=lambda f: (-size(f), f))
        picked = docs[0]

    text, errs = _read_any(picked, work)
    warnings.extend(errs)
    glossary: List[Dict[str, str]] = []
    style_parts: List[str] = []
    for f in files:
        base = os.path.basename(f)
        if os.path.abspath(f) == os.path.abspath(picked):
            continue
        if _hint(base, GLOSSARY_HINTS):
            body, e = _read_any(f, work)
            warnings.extend(e)
            glossary.extend(parse_glossary(body))
        elif _hint(base, STYLE_HINTS):
            body, e = _read_any(f, work)
            warnings.extend(e)
            style_parts.append(body.strip())

    for key in ("glossary", "terms"):
        val = case.get(key)
        if isinstance(val, list):
            for it in val:
                if isinstance(it, dict) and (it.get("source") or it.get("term")):
                    src = it.get("source") or it.get("term")
                    glossary.append({"source": str(src), "target": str(it.get("target") or it.get("preferred") or src),
                                     "note": str(it.get("note") or "")})
    if isinstance(case.get("style_guide"), str):
        style_parts.append(case["style_guide"])

    if not text.strip():
        warnings.append(f"{os.path.basename(picked)}: no extractable text")
    language = detect_language(text)
    return {"doc": {"path": picked, "name": os.path.basename(picked), "text": text,
                    "format": os.path.splitext(picked)[1].lower().lstrip(".")},
            "glossary": glossary, "style": "\n\n".join(style_parts), "language": language,
            "files": [os.path.basename(f) for f in files], "warnings": warnings,
            "task": str(case.get("task") or case.get("instructions") or case.get("prompt") or "")}
