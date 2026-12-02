"""Safe source fixes: only add packages that a diagnostic proves are missing."""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Set

from .logparse import package_for_command, package_for_env
from .textio import read_text, write_text

KNOWN = {
    "amsmath", "amssymb", "booktabs", "multirow", "makecell", "graphicx", "xcolor",
    "hyperref", "cleveref", "siunitx", "bm", "nicefrac", "cancel", "tikz", "pgfplots", "listings",
    "subcaption", "caption", "algorithm", "algorithmic", "algorithm2e", "placeins",
    "tabularx", "longtable", "threeparttable", "geometry", "microtype", "float",
    "array", "dcolumn", "booktabs", "ulem", "enumitem", "natbib", "biblatex",
}


def _without_comments(text: str) -> str:
    """Mask comment tails with spaces while preserving offsets and newlines."""
    return re.sub(r"(?<!\\)%[^\n]*", lambda m: " " * (m.end() - m.start()), text)


def _has_package(text: str, package: str) -> bool:
    # A commented-out \usepackage does not provide the command.
    active = _without_comments(text)
    return bool(re.search(r"\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\])?\s*\{[^}]*\b" + re.escape(package) + r"\b[^}]*\}",
                          active))


def _insert_package(text: str, package: str, reason: str) -> str:
    line = f"\\usepackage{{{package}}}  % added by paper-latex: {reason}"
    active = _without_comments(text)
    begin = re.search(r"\\begin\s*\{document\}", active)
    head_end = begin.start() if begin else len(active)
    head = active[:head_end]
    uses = list(re.finditer(r"^[ \t]*\\usepackage\s*(?:\[[^\]]*\])?\s*\{[^}]*\}[^\n]*$", head, re.M))
    if uses:
        pos = uses[-1].end()
        return text[:pos] + "\n" + line + text[pos:]
    dc = re.search(r"^[ \t]*\\documentclass\s*(?:\[[^\]]*\])?\s*\{[^}]*\}[^\n]*$", head, re.M)
    if dc:
        pos = dc.end()
        return text[:pos] + "\n" + line + text[pos:]
    return line + "\n" + text


def plan(diags: List[Dict[str, Any]], text: str) -> List[Dict[str, str]]:
    packages: List[Dict[str, str]] = []
    seen: Set[str] = set()
    for d in diags:
        if d.get("severity") != "error":
            continue
        if d.get("kind") not in ("undefined_command", "undefined_environment"):
            continue
        pkg = d.get("package") or ""
        if d.get("kind") == "undefined_command" and d.get("command"):
            pkg = pkg or package_for_command(d["command"].lstrip("\\"))
        if d.get("kind") == "undefined_environment" and d.get("command"):
            pkg = pkg or package_for_env(d["command"])
        if not pkg or pkg not in KNOWN or pkg in seen:
            continue
        if _has_package(text, pkg):
            continue
        seen.add(pkg)
        where = f"{d.get('file','')}:{d.get('line',0)}"
        cmd = d.get("command") or ""
        packages.append({"package": pkg,
                         "reason": f"{d['kind']} at {where}" + (f" ({cmd})" if cmd else "") + f": {d['message'][:100]}"})
    return packages


def apply(tex_path: str, diags: List[Dict[str, Any]], project_dir: str = "") -> List[Dict[str, Any]]:
    text, encoding = read_text(tex_path)
    packages = plan(diags, text)
    patches: List[Dict[str, Any]] = []
    for item in packages:
        before = text
        text = _insert_package(text, item["package"], item["reason"])
        # line number of the inserted line
        line_no = 0
        for i, line in enumerate(text.splitlines(), 1):
            if f"\\usepackage{{{item['package']}}}" in line and line not in before.splitlines():
                line_no = i
                break
        patches.append({
            "file": os.path.relpath(tex_path, project_dir).replace("\\", "/") if project_dir else os.path.basename(tex_path),
            "line": line_no,
            "action": "insert_package",
            "package": item["package"],
            "reason": item["reason"],
            "before": "",
            "after": f"\\usepackage{{{item['package']}}}",
            "safe": True,
        })
    if patches:
        write_text(tex_path, text, encoding)
    return patches
