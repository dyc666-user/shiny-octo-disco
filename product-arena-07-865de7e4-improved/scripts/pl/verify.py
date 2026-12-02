"""Active-source verification, provenance checks and truthful run status."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import json
import os
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Set

from .logparse import errors, warnings
from .template_fill import _balanced_command


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            return fh.read().lstrip("\ufeff")
    except OSError:
        return ""


def _strip_comments(text: str) -> str:
    """Remove comments and common inactive/literal regions before structural checks."""
    text = re.sub(r"(?<!\\)%[^\n]*", "", text)
    text = re.sub(r"\\iffalse\b.*?\\fi\b", "", text, flags=re.S)
    text = re.sub(
        r"\\begin\s*\{(verbatim\*?|lstlisting|minted|Verbatim)\}.*?\\end\s*\{\1\}",
        "", text, flags=re.S,
    )
    return re.sub(r"\\verb\*?(.)[^\n]*?\1", "", text)


def _input_candidate(project_dir: str, source_rel: str, arg: str) -> Optional[str]:
    arg = arg.strip().strip('"')
    if not arg or os.path.isabs(arg):
        return None
    bases = [os.path.join(project_dir, os.path.dirname(source_rel)), project_dir]
    for base in bases:
        for name in (arg, arg + ".tex", arg + ".ltx"):
            p = os.path.normpath(os.path.join(base, name))
            try:
                if os.path.commonpath([os.path.abspath(p), os.path.abspath(project_dir)]) != os.path.abspath(project_dir):
                    continue
            except ValueError:
                continue
            if os.path.isfile(p):
                return p
    return None


def _tex_sources(project_dir: str, main_rel: str) -> Dict[str, str]:
    """Return reachable sources, honoring includeonly and primitive input syntax."""
    out: Dict[str, str] = {}
    queue = [main_rel]
    main_text = _strip_comments(_read(os.path.join(project_dir, main_rel)))
    only_match = re.search(r"\\includeonly\s*\{([^}]*)\}", main_text)
    includeonly = ({x.strip() for x in only_match.group(1).split(",") if x.strip()}
                   if only_match else None)
    while queue:
        rel = os.path.normpath(queue.pop(0)).replace("\\", "/")
        if rel in out:
            continue
        text = _read(os.path.join(project_dir, rel))
        out[rel] = text
        active = _strip_comments(text)
        args = []
        for match in re.finditer(r"\\(input|include|subfile)\s*(?:\{([^}]+)\}|([^\s%{}]+))", active):
            command = match.group(1)
            arg = (match.group(2) or match.group(3) or "").strip()
            normalized = arg[:-4] if arg.endswith(".tex") else arg
            if command == "include" and includeonly is not None and normalized not in includeonly:
                continue
            if arg:
                args.append((arg, ""))
        for match in re.finditer(r"\\(?:sub)?import\s*\{([^}]*)\}\s*\{([^}]+)\}", active):
            args.append((match.group(2), match.group(1)))
        for arg, prefix in args:
            candidate = _input_candidate(project_dir, rel, os.path.join(prefix, arg))
            if candidate:
                child = os.path.relpath(candidate, project_dir).replace("\\", "/")
                if child not in out:
                    queue.append(child)
    return out


def _labels_and_refs(text: str) -> Dict[str, Set[str]]:
    text = _strip_comments(text)
    label_values = [value.strip() for value in re.findall(r"\\label\s*\{([^}]+)\}", text) if value.strip()]
    labels = set(label_values)
    duplicates = sorted({value for value in label_values if label_values.count(value) > 1})
    refs: Set[str] = set()
    for cmd in ("ref", "eqref", "autoref", "cref", "Cref", "pageref", "nameref"):
        for value in re.findall(r"\\" + cmd + r"\s*\{([^}]+)\}", text):
            if cmd in {"cref", "Cref"}:
                refs.update(key.strip() for key in value.split(",") if key.strip())
            elif value.strip():
                refs.add(value.strip())
    return {"labels": labels, "refs": refs, "duplicates": set(duplicates)}


def _cite_keys(text: str) -> Set[str]:
    text = _strip_comments(text)
    keys: Set[str] = set()
    pattern = r"\\(?P<command>[A-Za-z]*cite[A-Za-z]*)\*?\s*(?:\[[^\]]*\])?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"
    for m in re.finditer(pattern, text):
        for key in m.group(2).split(","):
            key = key.strip()
            if key and not (m.group("command").lower() == "nocite" and key == "*"):
                keys.add(key)
    return keys


def _bib_keys(text: str) -> Set[str]:
    entries = set()
    for match in re.finditer(r"@(\w+)\s*[{(]\s*([^,\s]+)\s*,", text):
        if match.group(1).lower() not in {"comment", "string", "preamble"}:
            entries.add(match.group(2))
    entries |= set(re.findall(r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", text))
    entries |= set(re.findall(r"\\entry\s*\{([^}]+)\}", text))
    return entries


def _graphics(text: str) -> List[str]:
    return [m.group(1).strip() for m in re.finditer(
        r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", _strip_comments(text))]


def _find_file(project_dir: str, name: str, source_rel: str = "",
               extra_dirs: Optional[List[str]] = None) -> Optional[str]:
    name = name.strip().strip('"')
    candidates = [name]
    if not os.path.splitext(name)[1]:
        candidates += [name + ext for ext in (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg")]
    roots = [project_dir]
    if source_rel:
        roots.insert(0, os.path.join(project_dir, os.path.dirname(source_rel)))
    for directory in extra_dirs or []:
        roots.append(os.path.join(project_dir, directory))
        if source_rel:
            roots.append(os.path.join(project_dir, os.path.dirname(source_rel), directory))
    for candidate in candidates:
        for root in roots:
            path = os.path.join(root, candidate)
            if os.path.isfile(path):
                return path
    return None


def _has_text_value(value: str) -> bool:
    value = value.strip()
    return bool(value) and not bool(re.fullmatch(
        r"(?i)(todo|tbd|xxx+|\{\{.*?\}\}|<.*?>|\\?ldots|title|title here|paper title|"
        r"your title|author|authors|author name|your name|name|abstract|keywords?|affiliations?|"
        r"your affiliation|待填|待补充|题目|作者|摘要|关键词|单位)", value))


def _has_template_value(main: str, command: str) -> bool:
    span = _balanced_command(main, command)
    if not span:
        return False
    return _has_text_value(main[span[2]:span[3]])


def _local_class(project_dir: str, cls: str) -> bool:
    for base, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        if cls + ".cls" in files:
            return True
    return False


def template_checks(project_dir: str, main_rel: str, sources: Dict[str, str],
                    compiled: bool = False) -> List[Dict[str, Any]]:
    checks: List[Dict[str, Any]] = []
    main = _strip_comments(sources.get(main_rel.replace("\\", "/"), ""))
    checks.append({"name": "documentclass", "ok": bool(re.search(r"\\documentclass", main)),
                   "detail": "main file declares a class"})
    checks.append({"name": "document_env", "ok": bool(re.search(r"\\begin\s*\{document\}", main)
                                                        and re.search(r"\\end\s*\{document\}", main)),
                   "detail": "document environment is complete"})
    m = re.search(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", main)
    if m:
        cls = m.group(1).strip()
        local = _local_class(project_dir, cls)
        known = cls in ("article", "report", "book", "letter", "beamer", "ctexart", "ctexrep",
                        "ctexbook", "IEEEtran", "acmart", "elsarticle", "revtex4-2")
        checks.append({"name": "class_file", "ok": bool(local) or compiled or known,
                       "detail": f"class {cls}" + (" found in project" if local else
                       " compiled; supplied by the TeX distribution" if compiled else
                       " not found in project; may be provided by the TeX distribution")})
    title = _has_template_value(main, "title")
    author = _has_template_value(main, "author")
    maketitle = bool(re.search(r"\\maketitle", main))
    checks.append({"name": "title", "ok": title or not maketitle,
                   "detail": "\\title present" if title else "missing or placeholder \\title"})
    checks.append({"name": "author", "ok": author or not maketitle,
                   "detail": "\\author present" if author else "missing or placeholder \\author"})
    checks.append({"name": "maketitle", "ok": maketitle or not (title and author),
                   "detail": "\\maketitle present when title/author are set"})
    abstract = re.search(r"\\begin\s*\{abstract\}(.*?)\\end\s*\{abstract\}", main, re.S)
    if abstract:
        checks.append({"name": "abstract", "ok": _has_text_value(abstract.group(1)),
                       "detail": "abstract environment is nonempty and not a placeholder"})
    for field in ("keywords", "keyword", "affiliation", "affil"):
        span = _balanced_command(main, field)
        if span:
            value = main[span[2]:span[3]]
            checks.append({"name": field, "ok": _has_text_value(value),
                           "detail": f"active \\{field} is nonempty and not a placeholder"})
    return checks


def _task_mentions(task: str, pattern: str) -> bool:
    for match in re.finditer(pattern, task, re.I):
        prefix = task[max(0, match.start() - 35):match.start()].lower()
        if not re.search(r"do not|don't|without|no need|不要|无需|不需要|不得添加|不添加|remove|delete|删除|移除", prefix):
            return True
    return False


def task_checks(task: str, sources: Dict[str, str]) -> List[Dict[str, Any]]:
    if not task:
        return []
    text = "\n".join(_strip_comments(v) for name, v in sources.items() if name.endswith((".tex", ".ltx")))
    rules = [
        ("table", r"表格|\btables?\b", r"\\begin\s*\{(tabular|tabularx|longtable|threeparttable|array)"),
        ("equation", r"公式|\bequations?\b|\bmath\b", r"\\begin\s*\{(equation|align|gather|multline)|(?<!\\)\$[^$\n]+?(?<!\\)\$|\\\s*\[|\$\$"),
        ("citation", r"文献引用|参考文献|bibliograph|\bcitations?\b", r"\\[A-Za-z]*cite[A-Za-z]*\s*"),
        ("figure", r"图|\bfigures?\b", r"\\begin\s*\{figure\}|\\includegraphics"),
        ("template", r"模板|\btemplate\b|\.cls", r"\\documentclass"),
    ]
    checks = []
    for name, task_pat, tex_pat in rules:
        if _task_mentions(task, task_pat):
            checks.append({"name": f"task_{name}", "ok": bool(re.search(tex_pat, text, re.I)),
                           "detail": f"task mentions {name}; heuristic presence check only"})
    if (_task_mentions(task, r"公式|\bequations?\b") and
            _task_mentions(task, r"编号|\bnumbered\b|\bnumbering\b|\bnumber\s+(?:the\s+)?equations?\b")):
        numbered = bool(re.search(r"\\begin\s*\{(equation|align|gather|multline)\}|\\tag\s*\{", text))
        checks.append({"name": "task_equation_numbering", "ok": numbered,
                       "detail": "task requests numbered equations; a numbered environment or explicit tag is required"})
    for name, pattern, commands in (
            ("keywords", r"关键词|\bkeywords?\b", ("keywords", "keyword")),
            ("affiliation", r"单位|机构|affiliations?", ("affiliation", "affil"))):
        if _task_mentions(task, pattern):
            present = any((span := _balanced_command(text, command)) and
                          _has_text_value(text[span[2]:span[3]]) for command in commands)
            checks.append({"name": f"task_{name}", "ok": bool(present),
                           "detail": f"task requests {name}; a non-placeholder active value is required"})
    return checks


NUMBER_RE = re.compile(r"(?<![A-Za-z])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?%?")


def _norm_number(raw: str) -> str:
    value = raw.rstrip("%").replace(",", "")
    try:
        dec = Decimal(value)
        if dec == 0:
            return "0"
        return format(dec.normalize(), "f").rstrip("0").rstrip(".") if "." in format(dec.normalize(), "f") else format(dec.normalize(), "f")
    except InvalidOperation:
        return value


def _numeric_set(text: str) -> Set[str]:
    return {_norm_number(m.group(0)) for m in NUMBER_RE.finditer(text)}


def _strip_table_preamble(environment: str, name: str) -> str:
    """Remove balanced width/column arguments without treating p{2cm} as data."""
    if name == "threeparttable":
        return ""  # nested tabular environments are matched separately
    match = re.match(r"\\begin\s*\{[^}]+\}", environment)
    if not match:
        return environment
    position = match.end()
    required = 2 if name == "tabularx" else 1
    for _ in range(required):
        while position < len(environment) and environment[position].isspace():
            position += 1
        if position >= len(environment) or environment[position] != "{":
            break
        depth = 0
        while position < len(environment):
            char = environment[position]
            if char == "{" and (position == 0 or environment[position - 1] != "\\"):
                depth += 1
            elif char == "}" and (position == 0 or environment[position - 1] != "\\"):
                depth -= 1
                if depth == 0:
                    position += 1
                    break
            position += 1
    return environment[position:]


def number_audit(project_dir: str, main_rel: str, manuscript_text: str = "") -> Dict[str, Any]:
    sources = _tex_sources(project_dir, main_rel)
    all_tex = "\n".join(sources.values())
    table_numbers: Set[str] = set()
    env_re = re.compile(r"\\begin\s*\{(tabular|tabularx|longtable|array)\}.*?"
                        r"\\end\s*\{\1\}", re.S)
    for match in env_re.finditer(all_tex):
        env = match.group(0)
        body = _strip_table_preamble(env, match.group(1))
        body = re.sub(r"\\(?:label|caption)\s*\{[^{}]*\}", " ", body)
        body = re.sub(r"\\(?:multicolumn|multirow)\s*\{[^{}]*\}\s*\{[^{}]*\}", " ", body)
        body = re.sub(r"\\cmidrule\s*(?:\([^)]*\))?\s*\{[^{}]*\}", " ", body)
        body = re.sub(r"\\\\\s*\[[^\]]*\]", " ", body)
        body = re.sub(r"\\(?:toprule|midrule|bottomrule|hline|centering)\b", " ", body)
        table_numbers |= _numeric_set(body)
    if not table_numbers:
        return {"checked": [], "missing": [], "skipped": "no numeric table cells"}
    corpus = manuscript_text + "\n"
    for base, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in files:
            if name.endswith((".md", ".txt", ".csv", ".tsv")):
                corpus += _read(os.path.join(base, name)) + "\n"
    available = _numeric_set(corpus)
    if not available:
        return {"checked": sorted(table_numbers), "missing": [],
                "skipped": "no machine-readable numeric source; table provenance requires Agent task review"}
    missing = sorted(table_numbers - available)
    return {"checked": sorted(table_numbers), "missing": missing[:50], "skipped": ""}


def _review_source_path(project_dir: str, relative: str) -> str:
    if relative.startswith("project/"):
        return os.path.join(os.path.dirname(project_dir), relative)
    if relative == "main_fixed.tex":
        return os.path.join(project_dir, "main.tex")
    return os.path.join(project_dir, relative)


def _valid_line_locator(path: str, line_spec: str) -> bool:
    if not os.path.isfile(path):
        return False
    if not line_spec:
        return True
    try:
        bounds = [int(value) for value in line_spec.split("-", 1)]
        first = bounds[0]
        last = bounds[-1]
        return 1 <= first <= last <= len(_read(path).splitlines())
    except (ValueError, TypeError):
        return False


def _task_review(project_dir: str, task: str) -> Dict[str, Any]:
    if not task:
        return {"name": "task_review", "ok": True, "detail": "no task.md supplied"}
    path = os.path.join(os.path.dirname(project_dir), "task_review.json")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        requirements = data.get("requirements", []) if isinstance(data, dict) else []
        if not requirements:
            raise ValueError("requirements is empty")
        incomplete = []
        invalid_evidence = []
        for index, item in enumerate(requirements, 1):
            if not isinstance(item, dict):
                incomplete.append(f"requirement-{index}")
                continue
            label = str(item.get("id") or item.get("requirement") or f"requirement-{index}")
            sources = item.get("sources")
            if (not item.get("id") or not str(item.get("requirement") or "").strip()
                    or item.get("status") not in ("met", "not_applicable")
                    or not str(item.get("evidence") or "").strip()
                    or not sources or not isinstance(sources, (list, str))):
                incomplete.append(label)
                continue
            evidence = str(item.get("evidence"))
            for tex_ref in re.findall(r"(?:project/)?[A-Za-z0-9_./-]+\.(?:tex|ltx)(?::[0-9-]+)?", evidence):
                relative, _, line_spec = tex_ref.partition(":")
                candidate = _review_source_path(project_dir, relative)
                if not _valid_line_locator(candidate, line_spec):
                    invalid_evidence.append(label + ":" + tex_ref)
            source_items = [sources] if isinstance(sources, str) else sources
            source_pattern = re.compile(
                r"(?P<path>(?:project/)?[A-Za-z0-9_./-]+\.(?:tex|ltx|bib|pdf|md|txt|csv|tsv|json))"
                r"(?::(?P<lines>\d+(?:-\d+)?)|\s+page\s+(?P<page>\d+))?", re.I)
            for source_item in source_items:
                for source_ref in source_pattern.finditer(str(source_item)):
                    relative = source_ref.group("path")
                    candidate = _review_source_path(project_dir, relative)
                    valid = _valid_line_locator(candidate, source_ref.group("lines") or "")
                    page = source_ref.group("page")
                    if valid and page and relative.lower().endswith(".pdf"):
                        from .compile import pdf_pages
                        valid = 1 <= int(page) <= pdf_pages(candidate)
                    if not valid:
                        invalid_evidence.append(label + ":source:" + source_ref.group(0))
        ok = not incomplete and not invalid_evidence
        detail = "requirements have identifiers, meanings, statuses, sources and auditable evidence" if ok else ""
        if incomplete:
            detail += "incomplete requirements: " + ", ".join(incomplete[:12])
        if invalid_evidence:
            detail += " nonexistent source evidence: " + ", ".join(invalid_evidence[:8])
        return {"name": "task_review", "ok": ok, "detail": detail.strip()}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"name": "task_review", "ok": False,
                "detail": "write /app/work/task_review.json with requirement id, requirement, status, evidence and sources: " + str(exc)[:160]}


def _cjk_pdf_check(pdf_path: str, source_text: str) -> Dict[str, Any]:
    expected_list = list(dict.fromkeys(re.findall(r"[\u3400-\u9fff]", _strip_comments(source_text))))
    expected = set(expected_list)
    if not expected:
        return {"name": "cjk_pdf_text", "ok": True, "detail": "no CJK source text"}
    exe = shutil.which("pdftotext")
    if not exe or not pdf_path or not os.path.isfile(pdf_path):
        return {"name": "cjk_pdf_text", "ok": False,
                "detail": "CJK extraction unavailable; source-to-PDF glyph coverage is unverified and requires Agent preview inspection"}
    try:
        proc = subprocess.run([exe, pdf_path, "-"], capture_output=True, timeout=25)
        text = proc.stdout.decode("utf-8", "replace")
        found = set(re.findall(r"[\u3400-\u9fff]", text))
        missing = expected - found
        coverage = (len(expected) - len(missing)) / len(expected)
        ok = not missing
        return {"name": "cjk_pdf_text", "ok": ok, "coverage": round(coverage, 4),
                "missing_glyphs": sorted(missing)[:50],
                "detail": "all distinct CJK source glyphs found in extracted PDF text" if ok else
                f"CJK source/PDF glyph mismatch: coverage={coverage:.2%}, missing={len(missing)}; inspect fonts and rendered preview"}
    except Exception as exc:
        return {"name": "cjk_pdf_text", "ok": False,
                "detail": "CJK PDF extraction failed: " + str(exc)[:160]}


def check(project_dir: str, main_rel: str, diags: List[Dict[str, Any]], pdf_path: str,
          pages: int, task: str, patches: List[Dict[str, Any]], engine: str,
          manuscript_text: str = "") -> Dict[str, Any]:
    sources = _tex_sources(project_dir, main_rel)
    all_tex = "\n".join(_strip_comments(text) for name, text in sources.items()
                        if name.endswith((".tex", ".ltx", ".cls", ".sty")))
    errs = errors(diags)
    warns = warnings(diags)
    compiled = bool(pdf_path and os.path.isfile(pdf_path) and pages >= 1)
    checks = template_checks(project_dir, main_rel, sources, compiled=compiled)
    checks += task_checks(task, sources)
    checks.append(_task_review(project_dir, task))

    labels = _labels_and_refs(all_tex)
    missing_refs = sorted(labels["refs"] - labels["labels"])
    duplicate_labels = sorted(labels.get("duplicates", set()))
    cites = _cite_keys(all_tex)
    bib_text = ""
    # Only declared bibliographies plus the selected main .bbl count. Orphan .bib
    # files must not make an actually unresolved citation appear valid.
    for name, text in sources.items():
        for group in re.findall(r"\\bibliography\s*\{([^}]+)\}", text):
            for stem in group.split(","):
                for base in (os.path.join(project_dir, os.path.dirname(name)), project_dir):
                    path = os.path.join(base, stem.strip() + ".bib")
                    if os.path.isfile(path):
                        bib_text += _read(path) + "\n"
        for resource in re.findall(r"\\addbibresource\s*(?:\[[^]]*\])?\s*\{([^}]+)\}", text):
            for base in (os.path.join(project_dir, os.path.dirname(name)), project_dir):
                path = os.path.join(base, resource.strip())
                if os.path.isfile(path):
                    bib_text += _read(path) + "\n"
    main_bbl = os.path.join(project_dir, os.path.splitext(main_rel)[0] + ".bbl")
    if os.path.isfile(main_bbl):
        bib_text += _read(main_bbl)
    if re.search(r"\\begin\s*\{thebibliography\}", all_tex):
        bib_text += "\n" + all_tex
    missing_cites = sorted(cites - _bib_keys(bib_text)) if cites else []
    graphic_dirs = [d.strip() for group in re.findall(
        r"\\graphicspath\s*\{((?:\s*\{[^}]*\})+)\}", all_tex)
        for d in re.findall(r"\{([^}]*)\}", group)]
    fig_missing = sorted({g for name, text in sources.items() for g in _graphics(text)
                          if not _find_file(project_dir, g, name, graphic_dirs)})
    unresolved_log = [d for d in warns if d.get("kind") in
                      ("undefined_citation", "undefined_reference", "undefined_reference_summary",
                       "bibliography_rerun", "rerun_required", "multiply_defined_label")]
    layout_warns = [d for d in warns if d.get("kind") == "overfull"]
    layout_requested = _task_mentions(task, r"版式|排版|列宽|溢出|裁切|超出页面|layout|overfull|overflow|column width|clipping")

    checks += [
        {"name": "references", "ok": not missing_refs,
         "detail": "missing labels: " + ", ".join(missing_refs[:8]) if missing_refs else "all active referenced labels exist"},
        {"name": "unique_labels", "ok": not duplicate_labels,
         "detail": "multiply defined labels: " + ", ".join(duplicate_labels[:8]) if duplicate_labels else "all active labels are unique"},
        {"name": "citations", "ok": not missing_cites,
         "detail": "missing declared bib keys: " + ", ".join(missing_cites[:8]) if missing_cites else "all cited keys exist in declared bibliographies"},
        {"name": "figures", "ok": not fig_missing,
         "detail": "missing graphics: " + ", ".join(fig_missing[:8]) if fig_missing else "all active graphics resolve"},
        {"name": "pdf", "ok": bool(pdf_path and os.path.isfile(pdf_path)
                                   and os.path.getsize(pdf_path) > 800 and pages >= 1),
         "detail": f"{pages} fresh page(s)" if pages else "no readable fresh PDF"},
        {"name": "diagnostics", "ok": not errs,
         "detail": f"{len(errs)} error(s), {len(warns)} warning(s)"},
        {"name": "final_log_resolution", "ok": not unresolved_log,
         "detail": "final log has unresolved citations/references" if unresolved_log else "no unresolved citation/reference warning"},
        {"name": "layout", "ok": not (layout_warns and layout_requested),
         "detail": f"{len(layout_warns)} overfull warning(s)" + ("; task requires layout correction" if layout_requested else "; manual visual review")}
    ]
    checks.append(_cjk_pdf_check(pdf_path, all_tex))
    audit = number_audit(project_dir, main_rel, manuscript_text)
    checks.append({"name": "numbers_traceable", "ok": not audit.get("missing"),
                   "detail": ("table numbers not found in supplied text: " + ", ".join(audit["missing"][:8]))
                   if audit.get("missing") else (audit.get("skipped") or "table numbers found in supplied text")})

    failed = [c for c in checks if not c["ok"]]
    if not pdf_path or pages < 1:
        status = "blocked"
    elif failed:
        status = "partial"
    else:
        status = "success"

    actual = (15 if pdf_path and pages >= 1 else 0) + (15 if not errs else max(0, 15 - 3 * len(errs)))
    actual += 5 if not [c for c in checks if c["name"] in
                        ("documentclass", "document_env", "title", "author") and not c["ok"]] else 2
    actual += 5 if patches or not errs else 0
    use = 25 if status == "success" else (18 if status == "partial" else 8)
    innovation = 15 if errs or patches else 10
    reliability = 10 if engine else 3
    ecosystem = 8
    total = min(100, actual + use + innovation + reliability + ecosystem)
    if status == "success" and not warns and not failed:
        total = 100
    if status == "blocked":
        total = min(total, 40)

    manual = []
    for c in failed:
        if c["name"] in ("title", "author", "maketitle", "abstract", "keywords", "keyword", "affiliation", "affil"):
            manual.append(f"模板必填项未检出：{c['name']}（{c['detail']}）")
        elif c["name"] == "class_file":
            manual.append("提供模板类文件：" + c["detail"])
        elif c["name"] == "task_review":
            manual.append(c["detail"])
        elif c["name"] == "cjk_pdf_text":
            manual.append("中文 PDF 字形核验失败：检查 CJK 字体、嵌入和渲染预览，不能仅以编译返回码判定成功")
    if missing_refs:
        manual.append("补充或修正缺失的 \\label：" + ", ".join(missing_refs[:8]))
    if duplicate_labels:
        manual.append("保证每个 \\label 唯一：" + ", ".join(duplicate_labels[:8]))
    if missing_cites:
        manual.append("补充 .bib 条目或修正引用键：" + ", ".join(missing_cites[:8]))
    if unresolved_log:
        manual.append("最终编译日志仍有未解析引用；检查 BibTeX/Biber 与编译轮次")
    if fig_missing:
        manual.append("补充缺失的图文件或修正路径：" + ", ".join(fig_missing[:8]))
    if audit.get("missing"):
        manual.append("表格数值未在材料文本中找到，请确认来源：" + ", ".join(audit["missing"][:8]))
    if audit.get("skipped") and audit.get("checked"):
        manual.append(audit["skipped"])
    for d in errs:
        if d["kind"] == "missing_package":
            manual.append("安装缺失宏包或提供 .sty：" + d.get("package", ""))
        elif d["kind"] == "missing_class":
            manual.append("提供模板类文件：" + d.get("package", ""))
        elif d["kind"] in ("undefined_command", "undefined_environment") and not d.get("package"):
            manual.append("未自动修复的命令/环境：" + (d.get("command") or d["message"][:80]))
    for d in layout_warns:
        manual.append("检查 overfull box：" + d["message"][:120])
    for d in warns:
        if d["kind"] == "font":
            manual.append("安装或替换字体：" + d["message"][:120])
    if any(c["name"] in {"task_table", "task_equation", "task_equation_numbering", "task_citation",
                         "task_figure", "task_template", "task_keywords", "task_affiliation"}
           for c in failed):
        manual.append("任务书要求的内容或格式项未在源码中检出，请对照任务书补齐")

    return {"status": status, "checks": checks, "failed": [c["name"] for c in failed],
            "errors": errs, "warnings": warns, "missing_refs": missing_refs,
            "duplicate_labels": duplicate_labels, "missing_cites": missing_cites, "missing_figures": fig_missing,
            "manual_checks": list(dict.fromkeys(manual)), "number_audit": audit,
            "score": {"total": total, "actual": actual, "use_gain": use,
                      "innovation": innovation, "reliability": reliability, "ecosystem": ecosystem}}
