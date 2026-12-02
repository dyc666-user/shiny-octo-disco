"""Write editable artifacts, provenance, reproducibility manifest and result.json."""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import shutil
from typing import Any, Dict, List

from .compile import pdf_pages, render_preview
from .contract import apply_contract, sync_aliases

IGNORE = shutil.ignore_patterns("__pycache__", ".git", ".tectonic-cache", "*.aux", "*.out",
                                "*.toc", "*.lof", "*.lot", "*.fls", "*.fdb_latexmk",
                                "*.synctex.gz", "*.bcf", "*.run.xml")
DIFF_EXT = (".tex", ".ltx", ".cls", ".sty", ".bib", ".bst", ".bbx", ".cbx", ".cfg", ".def",
            ".clo", ".tikz", ".pgf")


def _json(path: str, obj: Any) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            return fh.read().lstrip("\ufeff")
    except OSError:
        return ""


def _sha256(path: str) -> str:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(block)
        return h.hexdigest()
    except OSError:
        return ""


def _copy_project(src: str, dst: str) -> None:
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=IGNORE)


def _write_source_diff(out_dir: str, work_project: str, snapshot_dir: str) -> str:
    paths: Dict[str, str] = {}
    for root, prefix in ((snapshot_dir, "before"), (work_project, "after")):
        if not os.path.isdir(root):
            continue
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for name in files:
                if name.lower().endswith(DIFF_EXT):
                    rel = os.path.relpath(os.path.join(base, name), root).replace("\\", "/")
                    paths.setdefault(rel, "")
    chunks = []
    for rel in sorted(paths):
        before = _read(os.path.join(snapshot_dir, rel))
        after = _read(os.path.join(work_project, rel))
        if before == after:
            continue
        chunks.extend(difflib.unified_diff(before.splitlines(), after.splitlines(),
                                           fromfile="before/" + rel, tofile="after/" + rel,
                                           lineterm=""))
        chunks.append("")
    text = "\n".join(chunks).rstrip()
    if not text:
        return ""
    path = os.path.join(out_dir, "source_diff.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    return "source_diff.txt"


def _package_versions(log_text: str) -> Dict[str, str]:
    packages: Dict[str, str] = {}
    for match in re.finditer(r"^Package:\s+(\S+)\s+([^\r\n]+)", log_text, re.M):
        packages[match.group(1)] = match.group(2).strip()[:180]
    return packages


def _build_manifest(out_dir: str, data: Dict[str, Any], build: Dict[str, Any],
                    attempts: List[Dict[str, Any]], main_rel: str) -> Dict[str, Any]:
    work_project = data["work_project"]
    local_templates = {}
    for base, dirs, files in os.walk(work_project):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for name in files:
            if name.endswith((".cls", ".sty", ".bst")):
                path = os.path.join(base, name)
                rel = os.path.relpath(path, work_project).replace("\\", "/")
                local_templates[rel] = _sha256(path)
    source_hashes = {}
    for rel in (main_rel,):
        path = os.path.join(work_project, rel)
        if os.path.isfile(path):
            source_hashes[rel] = _sha256(path)
    manifest = {
        "engine": build.get("engine") or {},
        "engine_version": build.get("engine_version") or "",
        "commands": [{"attempt": idx + 1, "command": a.get("cmd", []),
                      "runs": [r.get("cmd", []) for r in a.get("runs", [])]}
                     for idx, a in enumerate(attempts)],
        "package_versions_from_log": _package_versions(build.get("log_text", "")),
        "local_template_sha256": local_templates,
        "delivered_source_sha256": source_hashes,
        "input_sha256": {os.path.relpath(p, data["input_dir"]).replace("\\", "/"): _sha256(p)
                         for p in data.get("files", [])[:300]},
        "notes": [
            "PDF bytes may contain engine timestamps; source hashes, page count and rendered previews are the reproducibility evidence.",
            "Font availability is engine/system dependent; unresolved font diagnostics remain in result.json.",
        ],
    }
    _json(os.path.join(out_dir, "build_manifest.json"), manifest)
    return manifest


def write_all(out_dir: str, data: Dict[str, Any], build: Dict[str, Any],
              diags: List[Dict[str, Any]], patches: List[Dict[str, Any]],
              check: Dict[str, Any], attempts: List[Dict[str, Any]],
              main_rel: str, engine_label: str,
              initial_diags: List[Dict[str, Any]] | None = None,
              deadline: float | None = None) -> Dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    main_rel = main_rel.replace("\\", "/")
    for sub in ("build", "preview"):
        os.makedirs(os.path.join(out_dir, sub), exist_ok=True)

    src_project = data["work_project"]
    dst_project = os.path.join(out_dir, "project")
    _copy_project(src_project, dst_project)
    for extension, evidence_key in ((".pdf", "pdf_path"), (".log", "log_path")):
        if not build.get(evidence_key):
            stale = os.path.join(dst_project, os.path.splitext(main_rel)[0] + extension)
            if os.path.isfile(stale):
                os.remove(stale)
    final_tex = os.path.join(dst_project, main_rel)
    tex_available = os.path.isfile(final_tex)
    if tex_available:
        shutil.copy2(final_tex, os.path.join(out_dir, "main_fixed.tex"))
    snapshot_dir = os.path.join(os.path.dirname(src_project), "snapshot")
    source_diff = _write_source_diff(out_dir, src_project, snapshot_dir)

    pdf_src = build.get("pdf_path") or ""
    pdf_dst = os.path.join(out_dir, "main.pdf")
    if pdf_src and os.path.isfile(pdf_src):
        shutil.copy2(pdf_src, pdf_dst)
    log_src = build.get("log_path") or ""
    if log_src and os.path.isfile(log_src):
        shutil.copy2(log_src, os.path.join(out_dir, "build", "main.log"))
    for idx, attempt in enumerate(attempts, 1):
        path = attempt.get("log_path") or ""
        if path and os.path.isfile(path):
            log_name = os.path.basename(path)
            if not re.fullmatch(r"(?:run-\d+-)?attempt-\d+\.log", log_name):
                log_name = f"attempt-{idx}.log"
            shutil.copy2(path, os.path.join(out_dir, "build", log_name))

    previews: List[str] = []
    if os.path.isfile(pdf_dst):
        previews = render_preview(pdf_dst, os.path.join(out_dir, "preview"), deadline=deadline)
    pages = pdf_pages(pdf_dst) if os.path.isfile(pdf_dst) else 0
    _build_manifest(out_dir, data, build, attempts, main_rel)

    task_outputs = data.get("task_outputs") if isinstance(data.get("task_outputs"), dict) else {}
    work_dir = os.path.dirname(src_project)
    for name in ("task_outputs.json", "task_review.json"):
        path = os.path.join(work_dir, name)
        if os.path.isfile(path):
            shutil.copy2(path, os.path.join(out_dir, name))

    questions = [{"id": f"Q-{idx + 1}", "blocking": "medium", "question": q}
                 for idx, q in enumerate(check["manual_checks"])]
    if not data.get("task"):
        questions.append({"id": "Q-task", "blocking": "medium",
                          "question": "task.md 未找到；仅完成编译与模板结构检查，未核对任务书改动点。"})
    used_engine = build.get("engine") or {}
    actual_engine = (f"{used_engine.get('name')}={used_engine.get('path')}"
                     if used_engine.get("name") else engine_label)
    sources = [os.path.relpath(p, data["input_dir"]).replace("\\", "/")
               for p in data["files"][:300]]
    log_value = "build/main.log" if os.path.isfile(os.path.join(out_dir, "build", "main.log")) else ""
    build_logs = ["build/" + name for name in sorted(os.listdir(os.path.join(out_dir, "build")))
                  if re.fullmatch(r"(?:run-\d+-)?attempt-\d+\.log", name)]
    formats = {
        **({"tex": f"project/{main_rel}"} if tex_available else {}),
        **({"tex_copy": "main_fixed.tex"} if tex_available else {}),
        **({"pdf": "main.pdf"} if os.path.isfile(pdf_dst) else {}),
        **({"log": log_value} if log_value else {}),
        **({"source_diff": source_diff} if source_diff else {}),
        "diagnostics": "diagnostics.json", "changes": "changes.json", "qa": "qa_report.json",
        "manifest": "build_manifest.json", **({"preview": "preview/"} if previews else {}),
        **({"task_outputs": "task_outputs.json"} if task_outputs else {}),
    }
    source_mapping = {
        "sources": sources, "changes": patches, "diagnostics": "diagnostics.json",
        "build_logs": build_logs, **({"source_diff": source_diff} if source_diff else {}),
        **({"task_review": "task_review.json"} if os.path.isfile(os.path.join(out_dir, "task_review.json")) else {}),
    }
    deliverable = {"status": check["status"], "tex": f"project/{main_rel}" if tex_available else "",
                   "pdf": "main.pdf" if os.path.isfile(pdf_dst) else "", "main_tex": main_rel if tex_available else ""}
    result: Dict[str, Any] = {
        "case_id": data["case"].get("case_id") or data["case"].get("id") or "case",
        "status": check["status"], "language": data["case"].get("language") or "auto",
        "generated": bool(data.get("generated")), "main_tex": main_rel if tex_available else "",
        "tex_source": f"project/{main_rel}" if tex_available else "",
        "pdf_path": "main.pdf" if os.path.isfile(pdf_dst) else "", "pdf_pages": pages,
        "previews": [os.path.relpath(p, out_dir).replace("\\", "/") for p in previews],
        "engine": actual_engine, "engine_version": build.get("engine_version") or "",
        "log": log_value, "source_diff": source_diff,
        "compile_attempts": [
            {"attempt": idx + 1, "engine": a.get("engine", {}).get("name", ""),
             "returncode": a.get("returncode"), "seconds": a.get("seconds"),
             "timeout": a.get("timeout", False), "command": a.get("cmd", []),
             "runs": [{"command": r.get("cmd", []), "returncode": r.get("returncode"),
                       "seconds": r.get("seconds"), "timeout": r.get("timeout", False)}
                      for r in a.get("runs", [])], "ok": a.get("ok"),
             "log": "build/" + os.path.basename(a.get("log_path")) if a.get("log_path") and os.path.isfile(a.get("log_path")) else ""}
            for idx, a in enumerate(attempts)],
        "run_history": data.get("run_history", []),
        "diagnostics": diags, "initial_diagnostics": initial_diags or [], "changes": patches,
        "checks": check["checks"], "qa": {"status": check["status"], "checks": check["checks"],
                                           "failed": check["failed"], "score": check["score"]},
        "number_audit": check.get("number_audit", {}),
        "summary": f"{check['status']}; pdf={formats.get('pdf', 'none')}; diagnostics={len(diags)}; changes={len(patches)}",
        "evidence": {"diagnostics": "diagnostics.json", "changes": "changes.json",
                     "build_logs": build_logs, "manifest": "build_manifest.json",
                     **({"pdf": "main.pdf"} if os.path.isfile(pdf_dst) else {}),
                     **({"previews": formats["preview"]} if previews else {}),
                     **({"source_diff": source_diff} if source_diff else {})},
        "source_mapping": source_mapping, "deliverable": deliverable,
        "questions": questions, "manual_checks": check["manual_checks"],
        "status_reasons": check["failed"], "warnings": [d for d in diags if d.get("severity") != "error"],
        "discovery_warnings": data.get("warnings", []),
        "uncertainty": [
            "本 Skill 不执行无 Skill 基线对照；本地估计不是平台增益或平台得分。",
            "模板结构检查不能替代任务逐条核对；task_review.json 记录 Agent 的实际要求—证据映射。",
            "发行版提供的类、宏包和字体以实际编译日志为准；未解析项不会被标记为成功。",
        ],
        "sources": sources, "formats": formats,
        "change_log": [{"step": "discover", "detail": f"{len(data['tex_files'])} tex file(s), main={main_rel}"},
                       {"step": "edit", "detail": f"{len(patches)} recorded source change(s)"},
                       {"step": "compile", "detail": f"{len(attempts)} attempt(s), engine={actual_engine}"},
                       {"step": "verify", "detail": f"status={check['status']}"}],
    }
    contract = data["case"].get("output_contract") or {}
    result = apply_contract(result, contract, task_outputs)
    if result["status"] != check["status"]:
        check["status"] = result["status"]
        check["failed"] = list(result["status_reasons"])
        check["score"]["total"] = min(check["score"]["total"], 85)
        result["qa"].update({"status": result["status"], "failed": check["failed"], "score": check["score"]})
        result["deliverable"]["status"] = result["status"]
        result["summary"] = f"{result['status']}; pdf={formats.get('pdf', 'none')}; diagnostics={len(diags)}; changes={len(patches)}"
    result = sync_aliases(result)

    _json(os.path.join(out_dir, "diagnostics.json"), diags)
    _json(os.path.join(out_dir, "initial_diagnostics.json"), initial_diags or [])
    _json(os.path.join(out_dir, "changes.json"), patches)
    _json(os.path.join(out_dir, "qa_report.json"), {
        "status": result["status"], "checks": result["checks"], "score": check["score"],
        "failed": result["status_reasons"], "missing_refs": check["missing_refs"],
        "missing_cites": check["missing_cites"], "missing_figures": check["missing_figures"],
        "number_audit": check.get("number_audit", {}), "manual_checks": result["manual_checks"],
    })
    _json(os.path.join(out_dir, "result.json"), result)

    lines = ["# Build report", "", f"- Status: **{result['status']}**", f"- Engine: `{actual_engine}`",
             f"- Engine version: `{result['engine_version']}`", f"- PDF: `{result['pdf_path']}` ({pages} page(s))",
             f"- Attempts: {len(attempts)}", f"- Recorded changes: {len(patches)}",
             f"- Local estimate: {check['score']['total']}/100 (not a platform score)", ""]
    if result["status_reasons"]:
        lines += ["## Failed checks", ""] + [f"- {x}" for x in result["status_reasons"]] + [""]
    if patches:
        lines += ["## Source changes", ""]
        for patch in patches:
            lines.append(f"- `{patch.get('file', '')}` line {patch.get('line', 0)}: {patch.get('action', 'edit')} — "
                         f"{patch.get('reason', '')}; source: {patch.get('source', 'compiler log')}")
        lines.append("")
    if initial_diags and initial_diags != diags:
        lines += ["## Initial diagnostics", ""]
        for diag in initial_diags[:40]:
            lines.append(f"- [{diag['severity']}] {diag['kind']} {diag.get('file', '')}:{diag.get('line', 0)} — {diag['message'][:180]}")
        lines.append("")
    if diags:
        lines += ["## Final diagnostics", ""]
        for diag in diags[:40]:
            lines.append(f"- [{diag['severity']}] {diag['kind']} {diag.get('file', '')}:{diag.get('line', 0)} — {diag['message'][:180]}")
        lines.append("")
    if result["manual_checks"]:
        lines += ["## Manual checks", ""] + [f"- {x}" for x in result["manual_checks"]] + [""]
    with open(os.path.join(out_dir, "build_report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    return result
