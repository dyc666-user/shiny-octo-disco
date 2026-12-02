"""Classify LaTeX log output into actionable diagnostics."""
from __future__ import annotations

import re
from typing import Any, Dict, List

COMMAND_PACKAGES = {
    "eqref": "amsmath", "autoref": "hyperref", "cref": "cleveref", "Cref": "cleveref",
    "toprule": "booktabs", "midrule": "booktabs", "bottomrule": "booktabs",
    "cmidrule": "booktabs", "addlinespace": "booktabs",
    "multirow": "multirow", "multicolumn": "", "makecell": "makecell",
    "includegraphics": "graphicx", "graphicspath": "graphicx", "rotatebox": "graphicx",
    "textcolor": "xcolor", "color": "xcolor", "colorbox": "xcolor", "fcolorbox": "xcolor",
    "href": "hyperref", "url": "hyperref", "hypersetup": "hyperref",
    "SI": "siunitx", "si": "siunitx", "num": "siunitx", "qty": "siunitx",
    "mathbb": "amssymb", "mathfrak": "amssymb", "text": "amsmath",
    "bm": "bm", "nicefrac": "nicefrac", "cancel": "cancel",
    "tikz": "tikz", "usetikzlibrary": "tikz", "pgfplotsset": "pgfplots",
    "lstlisting": "listings", "lstinline": "listings",
    "subcaption": "subcaption", "subfigure": "subcaption",
    "captionof": "caption",
    "algorithm": "algorithm", "algorithmic": "algorithmic",
    "FloatBarrier": "placeins", "raggedright": "",
    "siunitx": "siunitx",
}

ENV_PACKAGES = {
    "align": "amsmath", "align*": "amsmath", "gather": "amsmath", "gather*": "amsmath",
    "split": "amsmath", "cases": "amsmath", "matrix": "amsmath", "pmatrix": "amsmath",
    "bmatrix": "amsmath", "vmatrix": "amsmath", "eqnarray": "amsmath",
    "tabularx": "tabularx", "longtable": "longtable", "threeparttable": "threeparttable",
    "algorithm": "algorithm", "algorithmic": "algorithmic", "algorithm2e": "algorithm2e",
    "lstlisting": "listings", "tikzpicture": "tikz", "axis": "pgfplots",
    "subfigure": "subcaption", "subtable": "subcaption",
}


def package_for_command(cmd: str) -> str:
    return COMMAND_PACKAGES.get(cmd.strip("\\"), "")


def package_for_env(env: str) -> str:
    return ENV_PACKAGES.get(env.strip(), "")


def _error_command(msg: str, ctx: str) -> str:
    # TeX identifies the offending token after these markers; the source line
    # can contain later, unrelated commands and is only a fallback.
    lines = ctx.splitlines()
    for idx, line in enumerate(lines):
        if re.search(r"<to be read again>|<recently read>|\\recently read", line):
            for candidate in lines[idx + 1:idx + 4]:
                m = re.search(r"\\([A-Za-z@]+)", candidate)
                if m:
                    return "\\" + m.group(1)
            m = re.search(r"\\([A-Za-z@]+)", line)
            if m:
                return "\\" + m.group(1)
    for line in lines:
        if re.match(r"\s*l\.\d+", line):
            cmds = re.findall(r"\\([A-Za-z@]+)", line)
            if cmds:
                return "\\" + cmds[-1]
    cmds = re.findall(r"\\([A-Za-z@]+)", msg + "\n" + ctx)
    return ("\\" + cmds[-1]) if cmds else ""


def _mk(kind: str, message: str, file: str = "", line: int = 0, command: str = "",
        package: str = "", severity: str = "error", suggestion: str = "", raw: str = "") -> Dict[str, Any]:
    return {"kind": kind, "severity": severity, "message": message.strip()[:500],
            "file": file, "line": line, "command": command, "package": package,
            "suggestion": suggestion, "raw": raw.strip()[:500]}


def _logical_lines(text: str) -> List[str]:
    """Join only wrapped warning continuations; preserve TeX error/file-line records."""
    physical = text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    logical: List[str] = []
    index = 0
    while index < len(physical):
        line = physical[index]
        if re.search(r"\b(?:LaTeX|Package|Class)\b.*Warning\s*:", line, re.I):
            while index + 1 < len(physical) and not line.rstrip().endswith("."):
                following = physical[index + 1]
                if (not following.strip() or following.lstrip().startswith("!")
                        or re.match(r"\s*(?:l\.\d+|[()\[\]<>*]|Overfull|Underfull)", following)
                        or re.search(r"\b(?:LaTeX|Package|Class)\b.*Warning\s*:", following, re.I)
                        or re.match(r"\s*[^:\n]+\.(?:tex|sty|cls|bib|bbl):\d+:", following)):
                    break
                line += " " + following.strip()
                index += 1
        logical.append(line)
        index += 1
    return logical


def parse_log(text: str, main_name: str = "") -> List[Dict[str, Any]]:
    lines = _logical_lines(text)
    out: List[Dict[str, Any]] = []
    file_line = re.compile(r"^(?P<file>[^:\n]+\.(?:tex|sty|cls|bib|bbl|bbx|cbx|bst|ltx|def)):(?P<line>\d+):\s*(?P<msg>.+)$")
    i = 0
    while i < len(lines):
        raw = lines[i]
        m = file_line.match(raw.strip())
        if m:
            msg = m.group("msg").strip()
            ctx = "\n".join(lines[i + 1:i + 8])
            cmd_s = _error_command(msg, ctx)
            cmd = re.match(r"\\([A-Za-z@]+)", cmd_s) if cmd_s else None
            line_no = int(m.group("line"))
            if "Undefined control sequence" in msg:
                out.append(_mk("undefined_command", msg, m.group("file"), line_no,
                               command=cmd.group(0) if cmd else "", package=package_for_command(cmd.group(1)) if cmd else "",
                               suggestion="add the package providing the command" if cmd else "check spelling/package",
                               raw=raw + "\n" + ctx))
            elif "not found" in msg.lower():
                pkg = re.search(r"File [`']([^'`]+)\.(sty|cls)['`] not found", msg, re.I)
                if pkg:
                    kind = "missing_class" if pkg.group(2).lower() == "cls" else "missing_package"
                    out.append(_mk(kind, msg, m.group("file"), line_no, package=pkg.group(1),
                                   suggestion="install/provide the template file" if kind == "missing_class"
                                   else "install the missing package or provide its .sty; do not insert a duplicate dependency", raw=raw + "\n" + ctx))
                else:
                    out.append(_mk("missing_file", msg, m.group("file"), line_no,
                                   suggestion="add the referenced file or fix the path", raw=raw + "\n" + ctx))
            elif "Environment" in msg and "undefined" in msg:
                env = re.search(r"Environment\s+([A-Za-z0-9*]+)\s+undefined", msg)
                out.append(_mk("undefined_environment", msg, m.group("file"), line_no,
                               command=env.group(1) if env else "",
                               package=package_for_env(env.group(1)) if env else "",
                               suggestion="add the package providing the environment", raw=raw + "\n" + ctx))
            elif "Missing $ inserted" in msg or "Missing } inserted" in msg or "Extra }" in msg:
                out.append(_mk("math_syntax", msg, m.group("file"), line_no,
                               suggestion="inspect math delimiters/braces at this line", raw=raw + "\n" + ctx))
            elif "Extra alignment tab" in msg:
                out.append(_mk("table_alignment", msg, m.group("file"), line_no,
                               suggestion="column count does not match the tabular preamble", raw=raw + "\n" + ctx))
            else:
                out.append(_mk("latex_error", msg, m.group("file"), line_no,
                               suggestion="inspect the source at this line", raw=raw + "\n" + ctx))
            i += 1
            continue
        if raw.startswith("!"):
            msg = raw[1:].strip()
            ctx = "\n".join(lines[i + 1:i + 9])
            line_m = re.search(r"l\.(\d+)", ctx)
            cmd_s = _error_command(msg, ctx)
            cmd = re.match(r"\\([A-Za-z@]+)", cmd_s) if cmd_s else None
            f = ""
            for j in range(i - 1, max(i - 5, -1), -1):
                fm = re.match(r"\(([^()]+\.tex)", lines[j])
                if fm:
                    f = fm.group(1)
                    break
            if "Undefined control sequence" in msg:
                out.append(_mk("undefined_command", msg, f, int(line_m.group(1)) if line_m else 0,
                               command=cmd.group(0) if cmd else "",
                               package=package_for_command(cmd.group(1)) if cmd else "",
                               suggestion="add the package providing the command" if cmd else "check spelling/package",
                               raw=raw + "\n" + ctx))
            elif "File" in msg and "not found" in msg:
                pkg = re.search(r"File [`']([^'`]+)\.(sty|cls)['`] not found", msg, re.I)
                if pkg:
                    kind = "missing_class" if pkg.group(2).lower() == "cls" else "missing_package"
                    out.append(_mk(kind, msg, f, int(line_m.group(1)) if line_m else 0,
                                   package=pkg.group(1),
                                   suggestion="install/provide the template file" if kind == "missing_class"
                                   else "install the missing package or provide its .sty; do not insert a duplicate dependency", raw=raw + "\n" + ctx))
                else:
                    out.append(_mk("missing_file", msg, f, int(line_m.group(1)) if line_m else 0,
                                   suggestion="add the referenced file or fix the path", raw=raw + "\n" + ctx))
            elif "Environment" in msg and "undefined" in msg:
                env = re.search(r"Environment\s+([A-Za-z0-9*]+)\s+undefined", msg)
                out.append(_mk("undefined_environment", msg, f, int(line_m.group(1)) if line_m else 0,
                               command=env.group(1) if env else "",
                               package=package_for_env(env.group(1)) if env else "",
                               suggestion="add the package providing the environment", raw=raw + "\n" + ctx))
            elif "Missing $ inserted" in msg or "Missing } inserted" in msg or "Extra }" in msg:
                out.append(_mk("math_syntax", msg, f, int(line_m.group(1)) if line_m else 0,
                               suggestion="inspect math delimiters/braces at this line", raw=raw + "\n" + ctx))
            elif "Extra alignment tab" in msg:
                out.append(_mk("table_alignment", msg, f, int(line_m.group(1)) if line_m else 0,
                               suggestion="column count does not match the tabular preamble", raw=raw + "\n" + ctx))
            elif "Emergency stop" in msg or "Fatal error" in msg:
                out.append(_mk("fatal", msg, f, int(line_m.group(1)) if line_m else 0,
                               suggestion="fix the preceding error", raw=raw + "\n" + ctx))
            else:
                out.append(_mk("latex_error", msg, f, int(line_m.group(1)) if line_m else 0,
                               suggestion="inspect the source at this line", raw=raw + "\n" + ctx))
            i += 1
            continue

        low = raw.lower()
        if "biblatex" in low and "biber" in low and ("rerun" in low or "(re)run" in low):
            out.append(_mk("bibliography_rerun", raw.strip(), main_name, 0, severity="warning",
                           suggestion="run Biber and then rerun LaTeX until the final warning disappears", raw=raw))
        elif "label" in low and ("multiply defined" in low or "multiply-defined" in low):
            out.append(_mk("multiply_defined_label", raw.strip(), main_name, 0, severity="warning",
                           suggestion="make every active \\label unique and rerun LaTeX", raw=raw))
        elif "label(s) may have changed" in low or ("rerun" in low and "cross-reference" in low):
            out.append(_mk("rerun_required", raw.strip(), main_name, 0, severity="warning",
                           suggestion="rerun LaTeX until cross-references converge; a final request prevents success", raw=raw))
        elif "citation" in low and "undefined" in low:
            key = re.search(r"Citation [`']([^'`]+)['`]", raw)
            out.append(_mk("undefined_citation", raw.strip(), main_name, 0, command=key.group(1) if key else "",
                           severity="warning", suggestion="add the key to the .bib or run bibtex/biber",
                           raw=raw))
        elif "reference" in low and "undefined" in low and "there were undefined references" not in low:
            key = re.search(r"Reference [`']([^'`]+)['`]", raw)
            out.append(_mk("undefined_reference", raw.strip(), main_name, 0,
                           command=key.group(1) if key else "", severity="warning",
                           suggestion="add the label or rerun LaTeX", raw=raw))
        elif "overfull \\hbox" in low or "overfull \\vbox" in low:
            m2 = re.search(r"\(([\d.]+)pt too (?:wide|high)\)", raw)
            out.append(_mk("overfull", raw.strip(), main_name, 0, severity="warning",
                           suggestion=f"content exceeds the text block by {m2.group(1)}pt; adjust table/line width"
                           if m2 else "content exceeds the text block; adjust width", raw=raw))
        elif "font" in low and ("not found" in low or "not loadable" in low or "cannot find" in low):
            out.append(_mk("font", raw.strip(), main_name, 0, severity="error",
                           suggestion="install the font or use a font available in the TeX distribution", raw=raw))
        elif "there were undefined references" in low:
            out.append(_mk("undefined_reference_summary", raw.strip(), main_name, 0, severity="warning",
                           suggestion="rerun until references converge or add missing labels", raw=raw))
        i += 1

    for d in out:
        if not d.get("file"):
            d["file"] = main_name
    # dedupe
    seen = set()
    uniq = []
    for d in out:
        key = (d["kind"], d["file"], d["line"], d["message"][:90])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(d)
    return uniq


def errors(diags: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [d for d in diags if d.get("severity") == "error"]


def warnings(diags: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [d for d in diags if d.get("severity") != "error"]
