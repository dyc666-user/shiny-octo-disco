"""Conservative Markdown/plain-text to LaTeX fallback when no .tex exists."""
from __future__ import annotations

import os
import re
from typing import List

SPECIAL = {"&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
           "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "$": r"\$"}
INLINE_TOKEN = re.compile(r"(?<!\\)\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)|\[@([^\]]+)\]")


def _escape_plain(text: str) -> str:
    for ch, rep in SPECIAL.items():
        text = text.replace(ch, rep)
    text = re.sub(r"`([^`]+)`", r"\\texttt{\1}", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\\textbf{\1}", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\\emph{\1}", text)
    return text


def _escape(text: str) -> str:
    """Escape prose while preserving math and validated citation keys."""
    out = []
    pos = 0
    for match in INLINE_TOKEN.finditer(text):
        out.append(_escape_plain(text[pos:match.start()]))
        if match.group(1) is not None:
            out.append("$" + match.group(1) + "$")
        else:
            keys = [x.strip().lstrip("@") for x in re.split(r"[;,]", match.group(2)) if x.strip()]
            if keys and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:+/-]*", key) for key in keys):
                out.append("\\cite{" + ",".join(keys) + "}")
            else:
                out.append(_escape_plain(match.group(0)))
        pos = match.end()
    out.append(_escape_plain(text[pos:]))
    return "".join(out)


def _cell(text: str) -> str:
    return _escape(text.strip())


def _table(rows: List[List[str]]) -> List[str]:
    if not rows:
        return []
    ncol = max(len(r) for r in rows)
    # X columns keep fallback tables inside the text block without scaling or
    # deleting digits. Complex scientific tables still require Agent review.
    lines = [r"\begin{table}[htbp]", r"\centering",
             r"\begin{tabularx}{\linewidth}{@{}" + r">{\raggedright\arraybackslash}X" * ncol + r"@{}}",
             r"\toprule"]
    for idx, row in enumerate(rows):
        cells = [_cell(c) for c in row] + [""] * (ncol - len(row))
        lines.append(" & ".join(cells) + r" \\")
        if idx == 0:
            lines.append(r"\midrule")
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{table}"]
    return lines


def convert(markdown: str, title: str = "", author: str = "", bib_stem: str = "") -> str:
    markdown = markdown.lstrip("\ufeff").replace("\f", "\n")
    # Page locators are evidence metadata, not manuscript prose.
    markdown = re.sub(r"^\s*\[PDF page \d+\]\s*$", "", markdown, flags=re.M | re.I)
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    body: List[str] = []
    i = 0
    in_list = None
    in_math = False
    abstract: List[str] = []
    in_abstract = False

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            body.append(r"\end{" + in_list + "}")
            in_list = None

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("$$"):
            close_list()
            if len(stripped) >= 4 and stripped.endswith("$$") and stripped.count("$$") >= 2:
                body += [r"\[", stripped[2:-2].strip(), r"\]"]
                in_math = False
            else:
                body.append(stripped)
                in_math = not in_math
            i += 1
            continue
        if in_math:
            body.append(line)
            if stripped.endswith("$$"):
                in_math = False
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:|-]+\|", lines[i + 1]):
            close_list()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                if not re.match(r"^[\s:|-]+$", raw):
                    rows.append([c for c in raw.split("|")])
                i += 1
            body += _table(rows)
            continue
        if re.match(r"^(?:author|作者)\s*[:：]", stripped, re.I):
            if not author:
                author = re.split(r"[:：]", stripped, 1)[1].strip()
            i += 1
            continue
        if re.match(r"^#{1,6}\s+", stripped):
            close_list()
            level = len(stripped) - len(stripped.lstrip("#"))
            text = stripped[level:].strip()
            if level == 1 and not title:
                title = text
                i += 1
                continue
            if level == 1 and text.strip() == title.strip():
                i += 1
                continue
            if re.match(r"^abstract$|^摘要$", text, re.I):
                in_abstract = True
            else:
                in_abstract = False
                cmd = {1: "section", 2: "section", 3: "subsection", 4: "subsubsection"}.get(level, "paragraph")
                body.append("\\" + cmd + "{" + _escape(text) + "}")
            i += 1
            continue
        if re.match(r"^\s*[-*+]\s+", line):
            if in_list != "itemize":
                close_list()
                body.append(r"\begin{itemize}")
                in_list = "itemize"
            body.append(r"\item " + _escape(re.sub(r"^\s*[-*+]\s+", "", line)))
            i += 1
            continue
        if re.match(r"^\s*\d+[.)]\s+", line):
            if in_list != "enumerate":
                close_list()
                body.append(r"\begin{enumerate}")
                in_list = "enumerate"
            body.append(r"\item " + _escape(re.sub(r"^\s*\d+[.)]\s+", "", line)))
            i += 1
            continue
        img = re.match(r"^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$", line)
        if img:
            close_list()
            body += [r"\begin{figure}[htbp]", r"\centering",
                     r"\includegraphics[width=0.9\linewidth]{" + img.group(2).strip() + "}",
                     r"\caption{" + _escape(img.group(1)) + "}", r"\end{figure}"]
            i += 1
            continue
        if not stripped:
            close_list()
            if body and body[-1] != "":
                body.append("")
            i += 1
            continue
        if in_abstract:
            abstract.append(_escape(stripped))
        else:
            close_list()
            body.append(_escape(stripped))
        i += 1

    close_list()
    has_cjk = bool(re.search(r"[\u3400-\u9fff]", markdown + title + author))
    if has_cjk:
        head = [r"\documentclass[UTF8,11pt]{ctexart}"]
    else:
        head = [r"\documentclass[11pt]{article}", r"\usepackage[T1]{fontenc}", r"\usepackage[utf8]{inputenc}"]
    head += [r"\usepackage{amsmath,amssymb,booktabs,graphicx,hyperref,geometry,tabularx}",
             r"\geometry{margin=1in}",
             r"\title{" + _escape(title) + "}",
             r"\author{" + _escape(author) + "}",
             r"\date{}", r"\begin{document}", r"\maketitle"]
    if abstract:
        head += [r"\begin{abstract}"] + abstract + [r"\end{abstract}"]
    tail = []
    if bib_stem:
        tail += [r"\bibliographystyle{plain}", r"\bibliography{" + bib_stem + "}"]
    tail.append(r"\end{document}")
    return "\n".join(head + body + tail) + "\n"


def generate(manuscript_path: str, project_dir: str, bib_files: List[str],
             text_override: str | None = None) -> str:
    if text_override is not None:
        text = text_override
    else:
        with open(manuscript_path, "r", encoding="utf-8-sig", errors="replace") as fh:
            text = fh.read().lstrip("\ufeff")
    title = ""
    author = ""
    m = re.search(r"^#\s+(.+)$", text, re.M)
    if m:
        title = m.group(1).strip()
    m = re.search(r"(?im)^(?:author|作者)\s*[:：]\s*(.+)$", text)
    if m:
        author = m.group(1).strip()
    stems = []
    for path in bib_files:
        rel = os.path.relpath(path, project_dir).replace("\\", "/")
        stems.append(os.path.splitext(rel)[0])
    tex = convert(text, title, author, ",".join(stems))
    out = os.path.join(project_dir, "main.tex")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(tex)
    return out
