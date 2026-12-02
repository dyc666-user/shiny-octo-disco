"""Project discovery for paper-latex."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional

TEXT_EXT = {".tex", ".cls", ".sty", ".bib", ".bst", ".bbx", ".cbx", ".cfg", ".def",
            ".clo", ".ltx", ".tikz", ".pgf", ".csv", ".tsv", ".md", ".txt", ".json",
            ".yaml", ".yml", ".toml", ".ini", ".py", ".sh", ".bbl"}
IMAGE_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".gif", ".tif", ".tiff"}
SKIP_DIRS = {"__pycache__", ".git", ".svn", "node_modules", ".venv", "venv"}


def _read(path: str, limit: int = 4_000_000) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            with open(path, "r", encoding=enc, errors="strict") as fh:
                return fh.read(limit)
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError:
            return ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _walk(root: str) -> List[str]:
    out: List[str] = []
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            out.append(os.path.join(base, name))
    return out


def _active(text: str) -> str:
    return re.sub(r"(?<!\\)%[^\n]*", "", text)


def _is_main_tex(text: str) -> bool:
    active = _active(text)
    return bool(re.search(r"\\documentclass", active) and re.search(r"\\begin\s*\{document\}", active))


def _score_main(path: str, text: str) -> int:
    name = os.path.basename(path).lower()
    active = _active(text)
    score = 0
    if name == "main.tex":
        score += 100
    if name in ("paper.tex", "manuscript.tex", "article.tex"):
        score += 60
    if "\\documentclass" in active:
        score += 30
    if "\\begin{document}" in active:
        score += 30
    score += min(len(text) // 2000, 20)
    return score


def _pdf_text(path: str, deadline: Optional[float] = None) -> str:
    exe = shutil.which("pdftotext")
    if exe:
        try:
            timeout = 45 if deadline is None else max(1, min(45, int(deadline - time.monotonic())))
            if deadline is not None and deadline <= time.monotonic():
                return ""
            p = subprocess.run([exe, "-layout", path, "-"], capture_output=True, timeout=timeout)
            if p.returncode == 0 and p.stdout.strip():
                text = p.stdout.decode("utf-8", "replace")
                return "\n".join(f"\n[PDF page {idx}]\n{page}" for idx, page in enumerate(text.split("\f"), 1)
                                 if page.strip())
        except Exception:
            pass
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(path)
        return "\n".join(f"\n[PDF page {idx}]\n{pg.extract_text() or ''}"
                         for idx, pg in enumerate(reader.pages[:40], 1))
    except Exception:
        return ""


def _find_task(input_dir: str, case: Dict[str, Any]) -> str:
    for name in ("task.md", "TASK.md", "README.md", "readme.md"):
        p = os.path.join(input_dir, name)
        if os.path.isfile(p):
            return _read(p)
    parent = os.path.dirname(os.path.abspath(input_dir))
    p = os.path.join(parent, "task.md")
    if os.path.isfile(p):
        return _read(p)
    return str(case.get("task") or case.get("instruction") or "")


def load(input_dir: str, case: Dict[str, Any], deadline: Optional[float] = None) -> Dict[str, Any]:
    files = _walk(input_dir)
    tex_files: List[Dict[str, Any]] = []
    class_files: List[str] = []
    sty_files: List[str] = []
    bib_files: List[str] = []
    images: List[str] = []
    other_text: List[str] = []
    warnings: List[str] = []

    for p in files:
        low = p.lower()
        name = os.path.basename(low)
        ext = os.path.splitext(low)[1]
        if name in ("case.json", "challenge.json"):
            continue
        if ext == ".tex":
            text = _read(p)
            tex_files.append({"path": p, "rel": os.path.relpath(p, input_dir), "text": text,
                              "is_main": _is_main_tex(text), "size": len(text)})
        elif ext == ".cls":
            class_files.append(p)
        elif ext in (".sty", ".bst", ".bbx", ".cbx", ".def", ".clo"):
            sty_files.append(p)
        elif ext == ".bib":
            bib_files.append(p)
        elif ext in IMAGE_EXT:
            images.append(p)
        elif ext in TEXT_EXT:
            other_text.append(p)

    requested_kind = "target_tex" if str(case.get("target_tex") or case.get("template_tex") or "").strip() else "main_tex"
    requested = str(case.get("target_tex") or case.get("template_tex") or case.get("main_tex")
                    or case.get("tex_file") or "").strip()
    blockers: List[Dict[str, Any]] = []
    main: Optional[Dict[str, Any]] = None
    if requested:
        candidate = os.path.abspath(os.path.join(input_dir, requested))
        for t in tex_files:
            if os.path.abspath(t["path"]) == candidate:
                main = t
                break
        if main is None:
            message = f"requested {requested_kind} not found or not readable: {requested}"
            warnings.append(message)
            blockers.append({"kind": "missing_requested_target" if requested_kind == "target_tex" else "missing_requested_main",
                             "severity": "error", "message": message, "file": requested, "line": 0,
                             "suggestion": "provide the exact requested file; no alternative root was selected"})
    if main is None and not blockers:
        candidates = [t for t in tex_files if t["is_main"]]
        if not candidates:
            candidates = tex_files
        if candidates:
            candidates.sort(key=lambda t: _score_main(t["path"], t["text"]), reverse=True)
            main = candidates[0]
            if len(candidates) > 1:
                warnings.append(f"multiple TeX candidates; selected {main['rel']}")
    if main and not main["is_main"]:
        warnings.append("selected .tex has no \\documentclass or \\begin{document}")

    manuscript = None
    explicit_manuscript = str(case.get("manuscript") or case.get("manuscript_file") or "").strip()
    if explicit_manuscript:
        candidate = os.path.abspath(os.path.join(input_dir, explicit_manuscript))
        if os.path.isfile(candidate) and os.path.commonpath([candidate, os.path.abspath(input_dir)]) == os.path.abspath(input_dir):
            text = _pdf_text(candidate, deadline) if candidate.lower().endswith(".pdf") else _read(candidate)
            if text.strip():
                manuscript = {"path": candidate, "text": text, "from_pdf": candidate.lower().endswith(".pdf")}
            else:
                warnings.append("explicit manuscript has no machine-readable text: " + explicit_manuscript)
        else:
            warnings.append("explicit manuscript not found or outside input: " + explicit_manuscript)
    md_candidates = [p for p in other_text if p.lower().endswith((".md", ".txt"))
                     and os.path.basename(p).lower() not in ("task.md", "readme.md", "challenge.md")]
    preferred_names = {"manuscript.md", "manuscript.txt", "paper.md", "paper.txt"}
    md_candidates.sort(key=lambda p: (os.path.basename(p).lower() not in preferred_names,
                                      -os.path.getsize(p)))
    if manuscript is None and md_candidates:
        manuscript = {"path": md_candidates[0], "text": _read(md_candidates[0])}
        if len(md_candidates) > 1:
            warnings.append("multiple manuscript text candidates; selected " +
                            os.path.relpath(md_candidates[0], input_dir) + "; set case.manuscript to override")
    if manuscript is None:
        pdfs = [p for p in files if p.lower().endswith(".pdf")]
        pdfs.sort(key=lambda p: (os.path.basename(p).lower() not in ("manuscript.pdf", "paper.pdf"),
                                 -os.path.getsize(p)))
        for p in pdfs:
            text = _pdf_text(p, deadline)
            if len(text.strip()) > 200:
                manuscript = {"path": p, "text": text, "from_pdf": True}
                break

    task = _find_task(input_dir, case)
    if not task:
        warnings.append("task.md not found; only compile/template checks are available")
    return {
        "input_dir": os.path.abspath(input_dir),
        "files": files,
        "tex_files": tex_files,
        "main": main,
        "class_files": class_files,
        "sty_files": sty_files,
        "bib_files": bib_files,
        "images": images,
        "other_text": other_text,
        "manuscript": manuscript,
        "task": task,
        "case": case,
        "warnings": warnings,
        "blockers": blockers,
    }
