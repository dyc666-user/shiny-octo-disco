#!/usr/bin/env python3
"""paper-latex CLI: prepare, edit/record, bounded compile, verify and report."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import traceback
from typing import Any, Dict, List

SKILL_VERSION = "3.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pl import compile as buildmod  # noqa: E402
from pl import contract, fix, logparse, project, report, template_fill, texgen, verify  # noqa: E402

STATE_NAME = "paper-latex-state.json"
OUTPUT_OWNER = ".paper-latex-output.json"


def _load_case(case_path: str) -> Dict[str, Any]:
    if not case_path or not os.path.isfile(case_path):
        return {}
    with open(case_path, "r", encoding="utf-8-sig", errors="strict") as fh:
        case = json.load(fh)
    if not isinstance(case, dict):
        raise ValueError("case.json must contain a JSON object")
    return case


def _is_within(path: str, parent: str) -> bool:
    try:
        resolved_path = os.path.realpath(os.path.abspath(path))
        resolved_parent = os.path.realpath(os.path.abspath(parent))
        return os.path.commonpath([resolved_path, resolved_parent]) == resolved_parent
    except ValueError:
        return False


def _validate_paths(input_dir: str, work_dir: str, out_dir: str = "") -> None:
    if not os.path.isdir(input_dir):
        raise ValueError("input directory does not exist: " + input_dir)
    paths = [os.path.abspath(input_dir), os.path.abspath(work_dir)]
    if out_dir:
        paths.append(os.path.abspath(out_dir))
    for idx, left in enumerate(paths):
        for right in paths[idx + 1:]:
            if _is_within(left, right) or _is_within(right, left):
                raise ValueError("input, work and output directories must be separate and non-nested: "
                                 + left + " <-> " + right)


def _clean_output(out_dir: str, preserve_build_logs: bool = True) -> None:
    os.makedirs(out_dir, exist_ok=True)
    for name in ("preview",):
        path = os.path.join(out_dir, name)
        if os.path.isdir(path):
            shutil.rmtree(path)
    build_dir = os.path.join(out_dir, "build")
    if not preserve_build_logs and os.path.isdir(build_dir):
        shutil.rmtree(build_dir)
    for name in ("main.pdf", "result.json", "diagnostics.json", "changes.json",
                 "initial_diagnostics.json", "qa_report.json", "build_report.md", "source_diff.txt",
                 "build_manifest.json", "task_outputs.json", "task_review.json", "build/main.log", OUTPUT_OWNER):
        path = os.path.join(out_dir, name)
        if os.path.isfile(path):
            os.remove(path)


def _safe_existing_project_file(project_root: str, candidate: str) -> str:
    """Return a contained existing file, never following absolute/parent escape paths."""
    candidate = str(candidate or "").strip()
    if (not candidate or os.path.isabs(candidate) or re.match(r"^[A-Za-z]:[\\/]", candidate)
            or candidate.startswith("\\\\")):
        return ""
    path = os.path.normpath(os.path.join(project_root, candidate))
    if not _is_within(path, project_root) or not os.path.isfile(path):
        return ""
    return path


def _deliverable_source(project_root: str, case: Dict[str, Any]) -> str:
    requested = str(case.get("target_tex") or case.get("template_tex") or case.get("main_tex")
                    or case.get("tex_file") or "main.tex")
    for candidate in (requested, "main.tex"):
        path = _safe_existing_project_file(project_root, candidate)
        if path:
            return path
    return ""


def _stage_editable(out_dir: str, work_dir: str, case: Dict[str, Any]) -> str:
    """Keep a complete current source deliverable even if compilation is interrupted."""
    source = os.path.join(work_dir, "project")
    if not os.path.isdir(source):
        return ""
    os.makedirs(out_dir, exist_ok=True)
    staged = os.path.join(out_dir, ".project-next")
    previous = os.path.join(out_dir, ".project-previous")
    if os.path.isdir(staged):
        shutil.rmtree(staged)
    shutil.copytree(source, staged, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    target = os.path.join(out_dir, "project")
    if os.path.isdir(previous):
        shutil.rmtree(previous)
    if os.path.isdir(target):
        os.rename(target, previous)
    os.rename(staged, target)
    if os.path.isdir(previous):
        shutil.rmtree(previous)
    selected = _deliverable_source(target, case)
    if selected:
        # The editable tree must not carry an old main PDF/log when this run has
        # not produced replacements. Unrelated figure PDFs remain untouched.
        for extension in (".pdf", ".log"):
            stale = os.path.splitext(selected)[0] + extension
            if os.path.isfile(stale):
                os.remove(stale)
    convenience = os.path.join(out_dir, "main_fixed.tex")
    if selected:
        shutil.copy2(selected, convenience)
        return "project/" + os.path.relpath(selected, target).replace("\\", "/")
    if os.path.isfile(convenience):
        os.remove(convenience)
    return ""


def _copy_input(src: str, dst: str) -> None:
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
        "__pycache__", ".git", ".tectonic-cache", "*.aux", "*.out", "*.toc"))


def _fingerprint(input_dir: str) -> str:
    digest = hashlib.sha256()
    for base, dirs, files in os.walk(input_dir):
        dirs[:] = sorted(d for d in dirs if d not in project.SKIP_DIRS and not d.startswith("."))
        for name in sorted(files):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, input_dir).replace("\\", "/")
            digest.update(rel.encode("utf-8") + b"\0")
            with open(path, "rb") as fh:
                for block in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(block)
    return digest.hexdigest()


def _read_json(path: str, default: Any) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, json.JSONDecodeError):
        return default


def _write_json(path: str, value: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(value, fh, ensure_ascii=False, indent=2)


def _snapshot(project_dir: str, snapshot_dir: str) -> None:
    for base, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in files:
            if name.lower().endswith(report.DIFF_EXT):
                src = os.path.join(base, name)
                rel = os.path.relpath(src, project_dir)
                dst = os.path.join(snapshot_dir, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)


def prepare(case_path: str, input_dir: str, work_dir: str, discover: bool = True) -> dict:
    case = _load_case(case_path)
    input_dir = os.path.abspath(input_dir)
    work_dir = os.path.abspath(work_dir)
    _validate_paths(input_dir, work_dir)
    os.makedirs(work_dir, exist_ok=True)
    fingerprint = _fingerprint(input_dir)
    case_id = case.get("case_id") or case.get("id") or "case"
    state_path = os.path.join(work_dir, STATE_NAME)
    state = _read_json(state_path, {})
    work_project = os.path.join(work_dir, "project")
    if state:
        if state.get("input_sha256") != fingerprint or state.get("case_id") != case_id:
            raise RuntimeError("work directory belongs to a different case/input; choose a new empty work directory")
        if not os.path.isdir(work_project):
            raise RuntimeError("work state exists but work/project is missing; choose a new empty work directory")
        if not os.path.isdir(os.path.join(work_dir, "snapshot")):
            raise RuntimeError("work snapshot is missing; original-source provenance cannot be verified")
    else:
        if os.path.isdir(work_project) and os.listdir(work_project):
            raise RuntimeError("refusing to reuse unregistered nonempty work/project; choose a new empty work directory")
        _copy_input(input_dir, work_project)
        snapshot_dir = os.path.join(work_dir, "snapshot")
        if os.path.isdir(snapshot_dir):
            shutil.rmtree(snapshot_dir)
        os.makedirs(snapshot_dir, exist_ok=True)
        _snapshot(work_project, snapshot_dir)
        state = {"case_id": case_id, "input_sha256": fingerprint, "generated": False}
        _write_json(state_path, state)
    if not discover:
        return {"case_id": case_id, "work_project": work_project, "resumed": bool(state.get("runs"))}
    data = project.load(input_dir, case)
    main_rel = data["main"]["rel"] if data["main"] else ""
    if not main_rel and os.path.isfile(os.path.join(work_project, "main.tex")):
        main_rel = "main.tex"
    return {"case_id": case_id, "main_tex": main_rel, "work_project": work_project,
            "tex_files": len(data["tex_files"]), "manuscript": bool(data.get("manuscript")),
            "resumed": bool(state.get("runs"))}


def _change_key(item: Dict[str, Any]) -> str:
    fields = [item.get(k, "") for k in ("file", "line", "action", "before", "after", "reason", "source", "package", "field")]
    return json.dumps(fields, ensure_ascii=False, sort_keys=True)


def _read_ledger(work_dir: str) -> list:
    items = []
    seen = set()
    path = os.path.join(work_dir, "changes.ledger.jsonl")
    if not os.path.isfile(path):
        return items
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict) and item.get("file"):
                item.setdefault("action", "edit")
                item.setdefault("safe", False)
                item.setdefault("line", 0)
                key = _change_key(item)
                if key not in seen:
                    seen.add(key)
                    items.append(item)
    return items


def record_change(work_dir: str, file: str, line: int, action: str, before: str,
                  after: str, reason: str, source: str) -> dict:
    work_dir = os.path.abspath(work_dir)
    project_dir = os.path.join(work_dir, "project")
    target = os.path.abspath(os.path.join(project_dir, file))
    if not _is_within(target, project_dir):
        raise ValueError("recorded file must be inside work/project")
    item = {"file": file.replace("\\", "/"), "line": int(line), "action": action or "edit",
            "before": before, "after": after, "reason": reason, "source": source, "safe": False}
    existing = _read_ledger(work_dir)
    if _change_key(item) in {_change_key(x) for x in existing}:
        return item
    path = os.path.join(work_dir, "changes.ledger.jsonl")
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return item


def _checkpoint(out_dir: str, case: Dict[str, Any]) -> None:
    result = {"case_id": case.get("case_id") or case.get("id") or "case", "status": "blocked",
              "tex_source": "", "pdf_path": "", "pdf_pages": 0, "compile_attempts": [],
              "diagnostics": [{"kind": "run_in_progress", "severity": "error",
                               "message": "run started; this checkpoint is replaced by the final verified result"}],
              "changes": [], "checks": [], "summary": "run in progress", "sources": [],
              "formats": {}, "questions": [], "manual_checks": [], "status_reasons": ["run_in_progress"]}
    result = contract.apply_contract(result, case.get("output_contract") or {})
    _write_json(os.path.join(out_dir, "result.json"), result)


def _localize_diagnostics(project_dir: str, main_rel: str, diags: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Use a unique active-source token to refine incomplete TeX file-stack locations."""
    if not main_rel:
        return diags
    sources = verify._tex_sources(project_dir, main_rel)
    active = {name: verify._strip_comments(text) for name, text in sources.items()}
    for diagnostic in diags:
        if diagnostic.get("kind") not in {"undefined_command", "undefined_environment"}:
            continue
        command = diagnostic.get("command") or ""
        if diagnostic["kind"] == "undefined_command" and command.startswith("\\"):
            pattern = re.compile(re.escape(command) + r"(?![A-Za-z@])")
        elif diagnostic["kind"] == "undefined_environment" and command:
            pattern = re.compile(r"\\begin\s*\{" + re.escape(command) + r"\}")
        else:
            continue
        matches = []
        for name, text in active.items():
            for match in pattern.finditer(text):
                matches.append((name, text.count("\n", 0, match.start()) + 1))
        if len(matches) == 1:
            name, line = matches[0]
            if name != diagnostic.get("file") or line != diagnostic.get("line"):
                diagnostic["reported_file"] = diagnostic.get("file", "")
                diagnostic["reported_line"] = diagnostic.get("line", 0)
                diagnostic["file"] = name
                diagnostic["line"] = line
                diagnostic["localization"] = "unique active-source token; verify against raw log"
    return diags


def _phase(run_context: Dict[str, Any] | None, name: str) -> None:
    if run_context is not None:
        run_context["phase"] = name


def run(case_path: str, input_dir: str, work_dir: str, out_dir: str,
        run_context: Dict[str, Any] | None = None) -> dict:
    _phase(run_context, "load_case")
    case = _load_case(case_path)
    input_dir = os.path.abspath(input_dir)
    work_dir = os.path.abspath(work_dir)
    out_dir = os.path.abspath(out_dir)
    _phase(run_context, "validate_paths")
    _validate_paths(input_dir, work_dir, out_dir)
    run_deadline = time.monotonic() + int(os.environ.get("PAPER_TEX_TOTAL_BUDGET", "780"))
    _phase(run_context, "prepare")
    prepare(case_path, input_dir, work_dir, discover=False)
    state_path = os.path.join(work_dir, STATE_NAME)
    state = _read_json(state_path, {})
    owner = {"case_id": case.get("case_id") or case.get("id") or "case",
             "input_sha256": state.get("input_sha256", "")}
    previous_owner = _read_json(os.path.join(out_dir, OUTPUT_OWNER), {})
    _clean_output(out_dir, preserve_build_logs=previous_owner == owner)
    _write_json(os.path.join(out_dir, OUTPUT_OWNER), owner)
    _phase(run_context, "stage_editable")
    _stage_editable(out_dir, work_dir, case)
    if run_context is not None:
        run_context["staged"] = True
    _checkpoint(out_dir, case)
    work_project = os.path.join(work_dir, "project")
    _phase(run_context, "discover")
    data = project.load(input_dir, case, deadline=run_deadline)
    data["work_project"] = work_project
    run_index = len(_read_json(os.path.join(work_dir, "run_history.json"), [])) + 1
    main_rel = data["main"]["rel"] if data.get("main") else ""
    if main_rel and not os.path.isfile(os.path.join(work_project, main_rel)):
        main_rel = ""
    if not main_rel and os.path.isfile(os.path.join(work_project, "main.tex")):
        main_rel = "main.tex"
        data["generated"] = bool(state.get("generated"))
    if not main_rel and data.get("manuscript") and not data.get("blockers"):
        manuscript = data["manuscript"]["path"]
        copy_man = os.path.join(work_project, os.path.basename(manuscript))
        if not os.path.isfile(copy_man):
            copy_man = manuscript
        work_bibs = [os.path.join(work_project, os.path.relpath(path, input_dir))
                     for path in data["bib_files"]]
        main_path = texgen.generate(copy_man, work_project, work_bibs,
                                    text_override=data["manuscript"]["text"])
        main_rel = os.path.relpath(main_path, work_project)
        data["generated"] = True
        state["generated"] = True
        _write_json(state_path, state)

    patches = _read_ledger(work_dir) + _read_json(os.path.join(work_dir, "changes.state.json"), [])
    engines = buildmod.find_engines()
    engine_label = buildmod.engine_summary(engines)
    attempts: List[Dict[str, Any]] = []
    first_diags: List[Dict[str, Any]] = []
    diags: List[Dict[str, Any]] = []
    build = {"ok": False, "pdf_path": "", "log_path": "", "log_text": "", "returncode": 127,
             "stderr": "no TeX engine" if not engines else "", "engine": {}, "cmd": [], "seconds": 0}
    if main_rel and data.get("manuscript"):
        patches.extend(template_fill.fill(os.path.join(work_project, main_rel),
                                          data["manuscript"]["text"], case, project_dir=work_project))
    _phase(run_context, "compile")
    if data.get("blockers"):
        diags = list(data["blockers"])
    elif not main_rel:
        diags = [{"kind": "no_tex", "severity": "error",
                  "message": "no .tex project or machine-readable manuscript to compile", "file": "", "line": 0,
                  "suggestion": "provide a .tex main file or extract/OCR the manuscript with page provenance"}]
    elif not engines:
        diags = [{"kind": "no_engine", "severity": "error",
                  "message": "no TeX engine found (latexmk/xelatex/lualatex/pdflatex/tectonic)",
                  "file": "", "line": 0,
                  "suggestion": "install TeX Live/TinyTeX or set PAPER_TEX_ENGINE/TECTONIC_BIN"}]
    else:
        main_path = os.path.join(work_project, main_rel)
        engine = buildmod.select_engine(work_project, main_rel, engines)
        if engine is None:
            diags = [{"kind": "no_suitable_engine", "severity": "error",
                      "message": "the explicit engine or required XeLaTeX/LuaLaTeX backend is unavailable",
                      "file": main_rel, "line": 0,
                      "suggestion": "install the required engine or explicitly permit a compatible alternative"}]
            build["engine"] = {}
        else:
            build["engine"] = engine
        deadline = min(run_deadline, time.monotonic() + int(os.environ.get("PAPER_TEX_BUILD_BUDGET", "600")))
        previous_signature = ""
        for attempt in range(1, 6) if engine is not None else []:
            res = buildmod.build_once(work_project, main_rel, engine, os.path.join(work_dir, "cache"),
                                      timeout=int(os.environ.get("PAPER_TEX_TIMEOUT", "120")), deadline=deadline)
            source_log = res.get("log_path") or ""
            if source_log and os.path.isfile(source_log):
                snapshot_dir = os.path.join(work_dir, "build")
                os.makedirs(snapshot_dir, exist_ok=True)
                log_name = f"attempt-{attempt}.log" if run_index == 1 else f"run-{run_index:02d}-attempt-{attempt}.log"
                snapshot = os.path.join(snapshot_dir, log_name)
                shutil.copy2(source_log, snapshot)
                res["log_path"] = snapshot
            res["diagnostics"] = logparse.parse_log(res.get("log_text", ""), main_rel.replace("\\", "/"))
            res["diagnostics"] = _localize_diagnostics(work_project, main_rel, res["diagnostics"])
            for process in res.get("runs", []):
                command = os.path.basename(str((process.get("cmd") or [""])[0])).lower()
                if command.startswith(("bibtex", "biber")) and process.get("returncode") != 0:
                    res["diagnostics"].append({"kind": "bibliography_failed", "severity": "error",
                        "message": f"{command} returned {process.get('returncode')}", "file": main_rel,
                        "line": 0, "command": command, "package": "",
                        "suggestion": "inspect bibliography tool errors before declaring references resolved", "raw": ""})
            if not res.get("ok") and not logparse.errors(res["diagnostics"]):
                msg = (res.get("stderr") or res.get("stdout") or "compile failed without a parseable error log")[-800:]
                failure_kind = ("compile_timeout" if res.get("timeout") else
                                "permission_denied" if re.search(r"permission denied|拒绝访问|os error 5|access denied", msg, re.I)
                                else "compile_failed")
                res["diagnostics"].append({"kind": failure_kind, "severity": "error", "message": msg,
                                       "file": main_rel.replace("\\", "/"), "line": 0,
                                       "suggestion": "check output/cache permissions" if failure_kind == "permission_denied"
                                       else "inspect captured stdout/stderr and the final build status"})
            if not attempts:
                first_diags = list(res["diagnostics"])
            attempts.append(res)
            build = res
            diags = res["diagnostics"]
            if res["ok"] and not logparse.errors(diags):
                break
            if res.get("timeout") or attempt == 5:
                break
            signature = json.dumps([(d.get("kind"), d.get("file"), d.get("line"), d.get("command"), d.get("message"))
                                    for d in diags], ensure_ascii=False)
            new_patches = fix.apply(main_path, diags, project_dir=work_project)
            if not new_patches or signature == previous_signature:
                break
            previous_signature = signature
            patches.extend(new_patches)

    # Preserve the first diagnostics ever observed for this work directory while
    # allowing later Agent edits and reruns to retain their own final diagnostics.
    initial_path = os.path.join(work_dir, "initial_diagnostics.json")
    initial_diags = _read_json(initial_path, [])
    if attempts and not state.get("initial_compile_recorded", False):
        initial_diags = list(first_diags)
        _write_json(initial_path, initial_diags)
        state["initial_compile_recorded"] = True
    elif not os.path.isfile(initial_path):
        # Run-level blockers such as no_engine are not compile-attempt diagnostics.
        _write_json(initial_path, [])
    unique_patches = []
    seen_changes = set()
    for patch in patches:
        key = _change_key(patch)
        if key not in seen_changes:
            seen_changes.add(key)
            unique_patches.append(patch)
    _write_json(os.path.join(work_dir, "changes.state.json"), unique_patches)
    _phase(run_context, "verify")
    pages = buildmod.pdf_pages(build["pdf_path"]) if build.get("pdf_path") else 0
    check = verify.check(work_project if main_rel else input_dir, main_rel or "main.tex",
                         diags, build.get("pdf_path", ""), pages, data.get("task", ""), unique_patches,
                         engine_label, (data.get("manuscript") or {}).get("text", ""))
    history = _read_json(os.path.join(work_dir, "run_history.json"), [])
    history.append({"run": len(history) + 1, "status": check["status"], "attempts": len(attempts),
                    "diagnostics": len(diags), "changes": len(unique_patches)})
    if run_context is not None:
        run_context["history_run"] = len(history)
    _write_json(os.path.join(work_dir, "run_history.json"), history)
    state["runs"] = len(history)
    _write_json(state_path, state)
    data["run_history"] = history
    task_outputs_path = os.path.join(work_dir, "task_outputs.json")
    task_outputs = _read_json(task_outputs_path, {})
    if os.path.isfile(task_outputs_path) and not isinstance(task_outputs, dict):
        data.setdefault("warnings", []).append("task_outputs.json must contain an object; ignoring it")
        task_outputs = {}
    data["task_outputs"] = task_outputs
    _phase(run_context, "report")
    result = report.write_all(out_dir, data, build, diags, unique_patches, check, attempts,
                              main_rel or "main.tex", engine_label, initial_diags, deadline=run_deadline)
    if history:
        history[-1]["status"] = result["status"]
        _write_json(os.path.join(work_dir, "run_history.json"), history)
        result["run_history"] = history
        _write_json(os.path.join(out_dir, "result.json"), result)
    _phase(run_context, "complete")
    return result


def _existing_file(out_dir: str, value: str) -> bool:
    if not value or os.path.isabs(value) or ".." in value.replace("\\", "/").split("/"):
        return False
    return os.path.isfile(os.path.join(out_dir, value))


def check_output(out_dir: str) -> list:
    problems = []
    path = os.path.join(out_dir, "result.json")
    if not os.path.isfile(path):
        return ["result.json missing"]
    result = _read_json(path, {})
    if not result:
        return ["result.json is not a valid nonempty object"]
    for key in ("case_id", "status", "tex_source", "pdf_path", "compile_attempts",
                "diagnostics", "changes", "checks", "sources"):
        if key not in result:
            problems.append(f"{key} missing")
    fields = result.get("contract_map", {}).get("fields", {})
    for key, info in fields.items():
        if key not in result:
            problems.append(f"contract field missing: {key}")
        if info.get("how") == "unmapped":
            problems.append(f"contract field unmapped: {key}")
        if not info.get("complete", True):
            problems.append(f"contract field incomplete: {key}")
        if info.get("from") == "status" and result.get(key) != result.get("status"):
            problems.append(f"contract status alias inconsistent: {key}")
        if info.get("from") == "summary" and info.get("how") != "agent_exact" and result.get(key) != result.get("summary"):
            problems.append(f"contract summary alias inconsistent: {key}")
    for name in ("diagnostics.json", "changes.json", "qa_report.json", "build_manifest.json"):
        if not os.path.isfile(os.path.join(out_dir, name)):
            problems.append(name + " missing")
    if result.get("tex_source") and not _existing_file(out_dir, result["tex_source"]):
        problems.append("editable tex_source missing")
    for key in ("pdf_path", "log", "source_diff", "error_log"):
        if result.get(key) and not _existing_file(out_dir, result[key]):
            problems.append(key + " names a missing file")
    for preview in result.get("previews", []):
        if not _existing_file(out_dir, preview):
            problems.append("preview missing: " + preview)
    if result.get("status") != "blocked" and not _existing_file(out_dir, result.get("pdf_path", "")):
        problems.append("fresh pdf missing")
    qa = _read_json(os.path.join(out_dir, "qa_report.json"), {})
    if result.get("status") == "success" and qa.get("failed"):
        problems.append("success status contradicts failed QA checks")
    if result.get("status") == "success" and any(d.get("kind") in
            ("undefined_citation", "undefined_reference", "undefined_reference_summary", "bibliography_rerun",
             "rerun_required", "multiply_defined_label")
            for d in result.get("warnings", [])):
        problems.append("success status has unresolved final-log references")
    attempts = result.get("compile_attempts") or []
    if result.get("status") == "success" and attempts:
        final = attempts[-1]
        if not final.get("ok") or final.get("returncode") != 0 or final.get("timeout"):
            problems.append("success status contradicts failed final compile attempt")
    if qa and qa.get("status") != result.get("status"):
        problems.append("result and qa_report statuses disagree")
    embedded_qa = result.get("qa") or {}
    if embedded_qa and embedded_qa.get("status") != result.get("status"):
        problems.append("result and embedded QA statuses disagree")
    history = result.get("run_history") or []
    if history and history[-1].get("status") != result.get("status"):
        problems.append("final run_history status disagrees with result")
    return problems


def _failure_output(out_dir: str, exc: Exception, case: Dict[str, Any] | None = None,
                    allow_staged: bool = False, work_dir: str = "",
                    run_context: Dict[str, Any] | None = None) -> None:
    case = case or {}
    os.makedirs(out_dir, exist_ok=True)
    phase = str((run_context or {}).get("phase") or ("run" if allow_staged else "input"))
    exception_type = type(exc).__name__
    trace_text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-12000:]
    error_log = "build/error.log"
    if allow_staged:
        selected = _deliverable_source(os.path.join(out_dir, "project"), case)
    else:
        # A pre-staging failure belongs to the new case; purge all prior evidence.
        selected = ""
        _clean_output(out_dir, preserve_build_logs=False)
        old_project = os.path.join(out_dir, "project")
        if os.path.isdir(old_project):
            shutil.rmtree(old_project)
        old_copy = os.path.join(out_dir, "main_fixed.tex")
        if os.path.isfile(old_copy):
            os.remove(old_copy)
    error_log_path = os.path.join(out_dir, error_log)
    os.makedirs(os.path.dirname(error_log_path), exist_ok=True)
    with open(error_log_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"phase={phase}\nexception_type={exception_type}\n{trace_text}")
    history = []
    if allow_staged and work_dir:
        history_path = os.path.join(work_dir, "run_history.json")
        history = _read_json(history_path, [])
        history_run = int((run_context or {}).get("history_run", 0) or 0)
        if history and 1 <= history_run <= len(history):
            history[history_run - 1]["status"] = "blocked"
        else:
            history.append({"run": len(history) + 1, "status": "blocked", "attempts": 0,
                            "diagnostics": 1, "changes": 0})
        _write_json(history_path, history)
    tex_source = "project/" + os.path.relpath(selected, os.path.join(out_dir, "project")).replace("\\", "/") if selected else ""
    stale_pdf = os.path.join(out_dir, "main.pdf")
    if os.path.isfile(stale_pdf):
        os.remove(stale_pdf)
    failure_kind = "run_failed" if allow_staged else "invalid_input"
    diagnostic = {"kind": failure_kind, "severity": "error", "message": str(exc)[:1000],
                  "phase": phase, "exception_type": exception_type, "error_log": error_log}
    result = {"case_id": case.get("case_id") or case.get("id") or "case", "status": "blocked",
              "tex_source": tex_source, "pdf_path": "", "pdf_pages": 0, "compile_attempts": [],
              "changes": [], "checks": [], "sources": [], "diagnostics": [diagnostic],
              "error": {"phase": phase, "exception_type": exception_type, "message": str(exc)[:1000]},
              "error_log": error_log,
              "initial_diagnostics": [], "log": "", "source_diff": "", "previews": [],
              "run_history": history,
              "questions": [{"id": "Q-input", "blocking": "high", "question": str(exc)[:1000]}],
              "manual_checks": [str(exc)[:1000]], "status_reasons": [failure_kind],
              "formats": {"tex": tex_source, "tex_copy": "main_fixed.tex"} if tex_source else {}, "summary": "blocked: " + str(exc)[:500]}
    result = contract.apply_contract(result, case.get("output_contract") or {})
    result["status"] = "blocked"
    result = contract.sync_aliases(result)
    qa = {"status": "blocked", "checks": [], "failed": list(result["status_reasons"]),
          "score": {"total": 0}, "manual_checks": result["manual_checks"]}
    result["qa"] = qa
    _write_json(os.path.join(out_dir, "result.json"), result)
    _write_json(os.path.join(out_dir, "diagnostics.json"), result["diagnostics"])
    _write_json(os.path.join(out_dir, "initial_diagnostics.json"), [])
    _write_json(os.path.join(out_dir, "changes.json"), [])
    _write_json(os.path.join(out_dir, "qa_report.json"), qa)
    _write_json(os.path.join(out_dir, "build_manifest.json"), {
        "engine": {}, "commands": [], "error": str(exc)[:1000],
        "exception_type": exception_type, "phase": phase, "error_log": error_log})
    with open(os.path.join(out_dir, "build_report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Build report\n\n- Status: **blocked**\n- Phase: " + phase +
                 "\n- Exception type: " + exception_type +
                 "\n- Error: " + str(exc)[:1000] + "\n- Traceback: `build/error.log`\n")


def main() -> int:
    parser = argparse.ArgumentParser(prog="paper-latex")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("run", "prepare"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--case", required=True)
        cmd.add_argument("--input", required=True)
        cmd.add_argument("--work", required=True)
        if name == "run":
            cmd.add_argument("--out", required=True)
    rec = sub.add_parser("record")
    rec.add_argument("--work", required=True)
    rec.add_argument("--file", required=True)
    rec.add_argument("--line", type=int, default=0)
    rec.add_argument("--action", default="edit")
    rec.add_argument("--before", default="")
    rec.add_argument("--after", required=True)
    rec.add_argument("--reason", required=True)
    rec.add_argument("--source", default="")
    check_cmd = sub.add_parser("check")
    check_cmd.add_argument("--out", required=True)
    sub.add_parser("doctor")
    args = parser.parse_args()
    run_context: Dict[str, Any] = {"staged": False, "phase": "init", "skill_version": SKILL_VERSION}
    try:
        if args.cmd == "doctor":
            print(json.dumps({"skill_version": SKILL_VERSION, "python": sys.version.split()[0],
                              "engines": buildmod.find_engines(),
                              "tectonic_cache": os.environ.get("TECTONIC_CACHE_DIR", ""),
                              "tectonic_bin": os.environ.get("TECTONIC_BIN", "")}, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "check":
            problems = check_output(args.out)
            if problems:
                print("CHECK FAILED")
                for problem in problems:
                    print(" - " + problem)
                return 1
            print("CHECK OK")
            return 0
        if args.cmd == "prepare":
            print(json.dumps(prepare(args.case, args.input, args.work), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "record":
            print(json.dumps(record_change(args.work, args.file, args.line, args.action,
                                           args.before, args.after, args.reason, args.source), ensure_ascii=False))
            return 0
        result = run(args.case, args.input, args.work, args.out, run_context=run_context)
        print(json.dumps({"status": result["status"], "case_id": result["case_id"],
                          "pdf": result["pdf_path"], "pages": result["pdf_pages"],
                          "diagnostics": len(result["diagnostics"]), "changes": len(result["changes"]),
                          "score": _read_json(os.path.join(args.out, "qa_report.json"), {}).get("score", {}).get("total", 0)},
                         ensure_ascii=False))
        # A truthful blocked deliverable is a completed workflow, not an executor crash.
        # Reserve nonzero for invalid invocation or an internal exception.
        return 0
    except Exception as exc:
        if args.cmd == "run":
            try:
                _validate_paths(os.path.abspath(args.input), os.path.abspath(args.work), os.path.abspath(args.out))
            except Exception:
                # Validation failure must never turn into a write under /input.
                pass
            else:
                try:
                    failed_case = _load_case(args.case)
                except Exception:
                    failed_case = {}
                _failure_output(args.out, exc, failed_case, allow_staged=bool(run_context.get("staged")),
                                work_dir=args.work, run_context=run_context)
        print(json.dumps({"status": "blocked", "error": str(exc),
                          "exception_type": type(exc).__name__,
                          "phase": run_context.get("phase", "init")}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
