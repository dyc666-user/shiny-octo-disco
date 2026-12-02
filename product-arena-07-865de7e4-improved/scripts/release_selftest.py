#!/usr/bin/env python3
"""Release adversarial tests. Fake engines are used only at the compiler boundary.

These are synthetic fixtures, not organiser cases or platform scores. No test claims
that a fake PDF proves compatibility with a real TeX distribution.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import latex  # noqa: E402
from pl import compile as buildmod  # noqa: E402
from pl import contract, fix, logparse, report, template_fill, texgen, verify  # noqa: E402

MAIN = "\\documentclass{article}\n\\begin{document}\nText.\n\\end{document}\n"


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def make(root: str, name: str, files: dict, case: dict | None = None) -> tuple:
    inp = os.path.join(root, name, "input")
    os.makedirs(inp, exist_ok=True)
    for rel, text in files.items():
        write(os.path.join(inp, rel), text)
    case = case or {"case_id": name}
    write(os.path.join(inp, "case.json"), json.dumps(case, ensure_ascii=False))
    return os.path.join(root, name), inp


def fake_success(project_dir: str, main_rel: str, engine: dict, cache_dir: str,
                 timeout: int = 120, deadline=None) -> dict:
    stem = os.path.splitext(main_rel)[0]
    pdf = os.path.join(project_dir, stem + ".pdf")
    log = os.path.join(project_dir, stem + ".log")
    os.makedirs(os.path.dirname(pdf), exist_ok=True)
    with open(pdf, "wb") as fh:
        fh.write(b"%PDF-1.4\n" + b"x" * 1200)
    write(log, "")
    return {"ok": True, "returncode": 0, "engine": engine, "engine_version": "fake-test-boundary",
            "cmd": ["fake"], "stdout": "", "stderr": "", "seconds": 0.01, "timeout": False,
            "pdf_path": pdf, "log_path": log, "log_text": "",
            "runs": [{"cmd": ["fake"], "returncode": 0, "seconds": 0.01, "timeout": False}]}


def fake_run(case_path: str, inp: str, work: str, out: str) -> dict:
    with mock.patch.object(buildmod, "find_engines", return_value=[{"name": "fake", "path": "fake"}]), \
            mock.patch.object(buildmod, "build_once", side_effect=fake_success), \
            mock.patch.object(buildmod, "pdf_pages", return_value=1), \
            mock.patch.object(report, "pdf_pages", return_value=1), \
            mock.patch.object(report, "render_preview", return_value=[]):
        return latex.run(case_path, inp, work, out)


def main() -> int:
    root = tempfile.mkdtemp(prefix="paper-latex-release-")
    failures = []
    count = 0

    def check(condition: bool, name: str, detail: str = "") -> None:
        nonlocal count
        count += 1
        print(("OK   " if condition else "FAIL ") + name + ((" | " + detail) if detail else ""))
        if not condition:
            failures.append(name)

    try:
        # 1. Agent edits survive repeated runs; all changed files and sources are audited.
        d, inp = make(root, "resume", {"main.tex": "\\documentclass{article}\n\\begin{document}\nIntro.\n\\input{sections/method}\n\\end{document}\n",
                                      "sections/method.tex": "Old method.\n"})
        work = os.path.join(d, "work")
        info = latex.prepare(os.path.join(inp, "case.json"), inp, work)
        main_path = os.path.join(work, "project", "main.tex")
        write(main_path, open(main_path, encoding="utf-8").read().replace("Intro.", "Intro.\n\\section{Results}\nValue 0.301."))
        sec_path = os.path.join(work, "project", "sections", "method.tex")
        write(sec_path, "New method from material.\n")
        latex.record_change(work, "main.tex", 4, "edit", "Intro.", "Intro.; Results 0.301", "add requested result", "material.txt:10")
        latex.record_change(work, "sections/method.tex", 1, "edit", "Old method.", "New method from material.", "revise method", "material.txt:4")
        latex.record_change(work, "sections/method.tex", 1, "edit", "Old method.", "New method from material.", "revise method", "material.txt:4")
        result = fake_run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(result["status"] == "success", "resumed Agent edits compile", result["status"])
        check("\\section{Results}" in open(os.path.join(d, "out", "main_fixed.tex"), encoding="utf-8").read(),
              "Agent main edit survives run")
        check("New method" in open(os.path.join(d, "out", "project", "sections", "method.tex"), encoding="utf-8").read(),
              "Agent subfile edit survives run")
        diff = open(os.path.join(d, "out", "source_diff.txt"), encoding="utf-8").read()
        check("main.tex" in diff and "sections/method.tex" in diff, "diff covers main and subfile")
        check(len(result["changes"]) == 2 and all(x.get("source") for x in result["changes"]),
              "ledger deduplicated with source locators")
        first = open(os.path.join(d, "out", "main_fixed.tex"), "rb").read()
        result2 = fake_run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(first == open(os.path.join(d, "out", "main_fixed.tex"), "rb").read() and len(result2["changes"]) == 2,
              "repeat run byte-identical without duplicate changes")
        check(len(result2["run_history"]) == 2, "resume history retained")
        check(os.path.isfile(os.path.join(d, "out", "build", "attempt-1.log"))
              and os.path.isfile(os.path.join(d, "out", "build", "run-02-attempt-1.log"))
              and len(result2["source_mapping"]["build_logs"]) == 2,
              "cross-run attempt logs remain independently auditable")
        check(not latex.check_output(os.path.join(d, "out")), "resumed output passes semantic check",
              str(latex.check_output(os.path.join(d, "out"))))

        # 2. Chinese and custom scientific output contracts retain their meaning.
        keys = {"可编辑源码": "editable TeX", "编译产物": "PDF", "修改记录": "changes",
                "诊断": "diagnostics", "校验": "checks", "状态": "status", "source_diff": "diff",
                "双语摘要": "Chinese and English abstracts"}
        d, inp = make(root, "contract", {"main.tex": MAIN}, {"case_id": "zh", "output_contract": keys})
        write(os.path.join(d, "work", "task_outputs.json"), "")  # prepare creates the actual directory below
        shutil.rmtree(os.path.join(d, "work"))
        latex.prepare(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"))
        write(os.path.join(d, "work", "task_outputs.json"), json.dumps({"双语摘要": {"zh": "摘要", "en": "Abstract"}}, ensure_ascii=False))
        result = fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(result["可编辑源码"] == "project/main.tex" and result["编译产物"] == "main.pdf",
              "Chinese source/PDF contract mapping")
        check(result["修改记录"] == result["changes"] and result["诊断"] == result["diagnostics"]
              and result["校验"] == result["checks"] and result["状态"] == result["status"],
              "Chinese evidence/status contract mapping")
        check(result["source_diff"] == "" and result["双语摘要"] == {"zh": "摘要", "en": "Abstract"},
              "custom task output takes precedence without fabricated diff")
        check(result["contract_map"]["coverage"] == 1.0 and result["contract_map"]["unmapped"] == [],
              "contract coverage counts valid empty evidence as complete")

        d, inp = make(root, "unknown-contract", {"main.tex": MAIN},
                      {"case_id": "unknown", "output_contract": {"bilingual_abstract": "required bilingual text"}})
        result = fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(result["status"] == "partial" and result["bilingual_abstract"] == ""
              and "bilingual_abstract" in result["contract_map"]["unmapped"],
              "unknown contract remains honest and blocks success")

        # 3. A stale PDF cannot leak through a failed real compiler boundary.
        stale = os.path.join(root, "stale")
        write(os.path.join(stale, "main.tex"), MAIN)
        write(os.path.join(stale, "main.pdf"), "%PDF-1.4\n" + "x" * 1200)
        write(os.path.join(stale, "figure.pdf"), "figure must survive")
        write(os.path.join(stale, "main.log"), "stale log")
        timeout_run = {"cmd": ["fake"], "returncode": 1, "stdout": "", "stderr": "failed",
                       "seconds": 0.1, "timeout": False}
        with mock.patch.object(buildmod, "_run", return_value=timeout_run), \
                mock.patch.object(buildmod, "engine_version", return_value=""):
            built = buildmod.build_once(stale, "main.tex", {"name": "pdflatex", "path": "fake"},
                                        os.path.join(stale, "cache"))
        check(not built["ok"] and built["pdf_path"] == "" and not os.path.exists(os.path.join(stale, "main.pdf")),
              "stale main PDF rejected")
        check(os.path.isfile(os.path.join(stale, "figure.pdf")), "unrelated figure PDF preserved")

        hung = dict(timeout_run, returncode=124, timeout=True)
        with mock.patch.object(buildmod, "_run", return_value=hung) as runner, \
                mock.patch.object(buildmod, "engine_version", return_value=""):
            built = buildmod.build_once(stale, "main.tex", {"name": "xelatex", "path": "fake"},
                                        os.path.join(stale, "cache"))
        check(len(built["runs"]) == 1 and runner.call_count == 1, "timeout stops bib and rerun cascade")

        # 4. CJK/Lua detection includes classes, grouped packages and local styles.
        engines = [{"name": "latexmk", "path": "lm"}, {"name": "xelatex", "path": "xe"},
                   {"name": "lualatex", "path": "lua"}, {"name": "pdflatex", "path": "pdf"}]
        for name, source, flag in (
                ("ctexart", "\\documentclass{ctexart}\n\\begin{document}中文\\end{document}", "-pdfxe"),
                ("fontspec", "\\documentclass{article}\n\\usepackage{amsmath,fontspec}\n\\begin{document}x\\end{document}", "-pdfxe"),
                ("luacode", "\\documentclass{article}\n\\usepackage{luacode}\n\\begin{document}x\\end{document}", "-pdflua")):
            p = os.path.join(root, "engine-" + name)
            write(os.path.join(p, "main.tex"), source)
            selected = buildmod.select_engine(p, "main.tex", engines)
            command = buildmod.engine_command(p, "main.tex", selected)
            check(selected["name"] == "latexmk" and flag in command, "engine selection " + name, str(command))
        p = os.path.join(root, "engine-local")
        write(os.path.join(p, "main.tex"), "\\documentclass{custom}\n\\begin{document}x\\end{document}")
        write(os.path.join(p, "custom.cls"), "\\RequirePackage{xeCJK}")
        check("-pdfxe" in buildmod.engine_command(p, "main.tex", buildmod.select_engine(p, "main.tex", engines)),
              "local class xeCJK detected")

        # 5. Final-log warnings and active dependency graph cannot produce false success.
        active = os.path.join(root, "active")
        write(os.path.join(active, "main.tex"), "\\documentclass{article}\n\\begin{document}\n\\ref{eq:x} \\cite{x}\n\\label{eq:x}\n\\bibliography{refs}\n\\end{document}")
        write(os.path.join(active, "orphan.tex"), "\\label{eq:x}\\includegraphics{missing}")
        write(os.path.join(active, "orphan.bib"), "@article{x,title={T}}")
        write(os.path.join(active, "refs.bib"), "@article{x,title={T}}")
        write(os.path.join(active, "main.pdf"), "%PDF-1.4\n" + "x" * 1200)
        vr = verify.check(active, "main.tex", [], os.path.join(active, "main.pdf"), 1, "", [], "test")
        check(vr["status"] == "success" and not vr["missing_figures"], "unused orphan files do not fail active project")
        write(os.path.join(active, "main.tex"), "\\documentclass{article}\n\\begin{document}\n\\ref{eq:x} \\cite{x}\n\\bibliography{refs}\n\\end{document}")
        write(os.path.join(active, "refs.bib"), "")
        vr = verify.check(active, "main.tex", [], os.path.join(active, "main.pdf"), 1, "", [], "test")
        check(vr["missing_refs"] == ["eq:x"] and vr["missing_cites"] == ["x"],
              "orphan label/bib do not mask active missing keys")
        write(os.path.join(active, "main.tex"), "\\documentclass{article}\n\\begin{document}\n\\ref{eq:x} \\cite{x}\n\\label{eq:x}\\bibliography{refs}\n\\end{document}")
        write(os.path.join(active, "refs.bib"), "@article{x,title={T}}")
        diags = logparse.parse_log("LaTeX Warning: Citation 'x' on page 1 undefined on input line 3.\nThere were undefined references.\n", "main.tex")
        vr = verify.check(active, "main.tex", diags, os.path.join(active, "main.pdf"), 1, "", [], "test")
        check(vr["status"] == "partial" and "final_log_resolution" in vr["failed"],
              "final unresolved warnings prevent success")
        check(any(d["kind"] == "undefined_reference_summary" for d in diags)
              and not any(d["kind"] == "undefined_reference" and not d.get("command") for d in diags),
              "undefined-reference summary classified correctly")

        # 6. Task heuristics and explicit requirement review.
        checks = verify.task_checks("Use a suitable template. Do not add a table.", {"main.tex": MAIN})
        check(not any(c["name"] == "task_table" for c in checks), "suitable/negated table is not a requirement")
        checks = verify.task_checks("Add an equation", {"main.tex": "\\documentclass{article}\\begin{document}\\[E=mc^2\\]\\end{document}"})
        check(checks and checks[0]["ok"], "display equation recognized")
        d, inp = make(root, "task-review", {"main.tex": MAIN, "task.md": "Add a results section."})
        result = fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(result["status"] == "partial" and "task_review" in result["status_reasons"],
              "missing task requirement review prevents success")
        check(not any("表格/公式/引用/图未在源码中检出" in item for item in result["manual_checks"]),
              "task_review failure does not invent unrelated missing-content warnings")
        write(os.path.join(d, "work", "task_review.json"), json.dumps({"requirements": [
            {"id": "R1", "requirement": "Add results", "status": "met", "evidence": "project/main.tex:4", "sources": ["task.md"]}]}))
        result = fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check("task_review" not in result["status_reasons"], "explicit requirement evidence accepted")

        # 7. Numeric provenance handles nested tabularx, scientific notation and numeric commands.
        nums = os.path.join(root, "numbers")
        write(os.path.join(nums, "main.tex"), "\\documentclass{article}\n\\begin{document}\n\\input{tab}\n\\end{document}")
        table = "\\begin{tabularx}{\\linewidth}{lX}\\toprule A & \\num{0.301}\\\\ B & 1.2e-3\\\\ C & \\SI{2.5}{mm}\\\\\\bottomrule\\end{tabularx}"
        write(os.path.join(nums, "tab.tex"), table)
        audit = verify.number_audit(nums, "main.tex", "0.301 1.2e-3 2.5")
        check(not audit["missing"] and len(audit["checked"]) >= 3, "scientific and command-wrapped numbers traced", str(audit))
        audit = verify.number_audit(nums, "main.tex", "0.302 0.0012 2.5")
        check("0.301" in audit["missing"], "mismatched nested tabularx value flagged", str(audit))

        # 8. Markdown fallback preserves currency/math/CJK and nested bibliographies.
        md = "# 中文标题\n作者：张三\n\n## 摘要\n成本 $5 和 $10。\n\n$$E=mc^2$$\n\n后文 100% & 内容。\n"
        converted = texgen.convert(md)
        check("ctexart" in converted and "张三" in converted and "Manuscript" not in converted and "Author}" not in converted,
              "CJK metadata without invented defaults")
        check("\\[ \n" not in converted and "E=mc^2" in converted and "后文 100\\% \\& 内容" in converted,
              "one-line display math does not swallow following prose")
        check("\\$5" in converted and "\\$10" in converted, "currency dollars escaped")
        p = os.path.join(root, "markdown-bib")
        os.makedirs(p, exist_ok=True)
        write(os.path.join(p, "manuscript.md"), "# T\nAuthor: A\n\nText [@x].\n")
        write(os.path.join(p, "bib", "refs.bib"), "@article{x,title={T}}")
        generated = texgen.generate(os.path.join(p, "manuscript.md"), p, [os.path.join(p, "bib", "refs.bib")])
        check("\\bibliography{bib/refs}" in open(generated, encoding="utf-8").read(), "nested bibliography path preserved")

        # 9. Log/root-cause fixes avoid unrelated or impossible package patches.
        parsed = logparse.parse_log("main.tex:3: Undefined control sequence.\n<to be read again>\n\\foo\nl.3 \\foo and \\SI{2}{m}\n", "main.tex")
        check(parsed[0]["command"] == "\\foo" and not fix.plan(parsed, MAIN), "actual offending token preferred over later command")
        missing = logparse.parse_log("main.tex:2: LaTeX Error: File `siunitx.sty' not found.\n", "main.tex")
        check(not fix.plan(missing, MAIN), "missing sty does not trigger useless dependency insertion")
        cref = [{"kind": "undefined_command", "severity": "error", "command": "\\cref", "package": "cleveref",
                 "file": "main.tex", "line": 3, "message": "Undefined control sequence"}]
        check([p["package"] for p in fix.plan(cref, MAIN)] == ["cleveref"], "cleveref safe repair available")

        # 10. Template edits ignore comments and support optional arguments/nested values.
        p = os.path.join(root, "template.tex")
        write(p, "\\documentclass{article}\n% \\title{}\n\\title{Real \\textbf{Title}}\n\\author[inst1]{}\n\\begin{document}\n% \\begin{abstract}\\end{abstract}\n\\begin{abstract}\n\\end{abstract}\n\\end{document}\n")
        patches = template_fill.fill(p, "# Wrong Comment Title\nAuthor: Jane Doe\n\n## Abstract\nReal abstract.\n", {})
        filled = open(p, encoding="utf-8").read()
        check("Real \\textbf{Title}" in filled and "\\author[inst1]{Jane Doe}" in filled and "% \\title{}" in filled,
              "active nested/optional template fields only")
        sources = {"main.tex": filled}
        tchecks = verify.template_checks(root, "main.tex", sources, compiled=True)
        check(not any(c["name"] == "title" and not c["ok"] for c in tchecks), "nested-brace title passes verification")

        # 11. Unsafe paths and cross-case reuse are rejected without modifying input.
        d, inp = make(root, "overlap", {"main.tex": MAIN})
        before = open(os.path.join(inp, "main.tex"), encoding="utf-8").read()
        try:
            latex.run(os.path.join(inp, "case.json"), inp, inp, os.path.join(d, "out"))
            overlap_raised = False
        except ValueError:
            overlap_raised = True
        check(overlap_raised and open(os.path.join(inp, "main.tex"), encoding="utf-8").read() == before,
              "overlap rejected without input deletion")
        work = os.path.join(d, "safe-work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        other = os.path.join(root, "other-case")
        os.makedirs(other, exist_ok=True)
        write(os.path.join(other, "case.json"), json.dumps({"case_id": "different"}))
        write(os.path.join(other, "main.tex"), MAIN)
        try:
            latex.prepare(os.path.join(other, "case.json"), other, work)
            cross_raised = False
        except RuntimeError:
            cross_raised = True
        check(cross_raised, "cross-case work contamination rejected")

        # 12. Independent-audit regressions: offsets, containment, ownership and syntax.
        commented = os.path.join(root, "commented-fix.tex")
        original = "% a long license header before the class\n\\documentclass{article}\n\\usepackage{graphicx} % trailing comment\n\\begin{document}\n\\toprule\n\\end{document}\n"
        write(commented, original)
        fix.apply(commented, [{"kind": "undefined_command", "severity": "error", "command": "\\toprule",
                               "package": "booktabs", "file": "commented-fix.tex", "line": 4,
                               "message": "Undefined control sequence"}])
        fixed = open(commented, encoding="utf-8").read()
        check("\\documentclass{article}" in fixed and "\\usepackage{graphicx} % trailing comment" in fixed
              and "\\usepackage{booktabs}" in fixed and "\\usepackage{graph\n" not in fixed,
              "comment masking preserves package insertion offsets")

        d, inp = make(root, "self-contained-markdown", {
            "manuscript.md": "# T\nAuthor: A\n\nText [@smith_2020].\n",
            "bib/refs.bib": "@article{smith_2020,title={T},author={A},year={2020}}"})
        result = fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        generated = open(os.path.join(d, "out", "main_fixed.tex"), encoding="utf-8").read()
        check("\\bibliography{bib/refs}" in generated and ".." not in generated
              and os.path.isfile(os.path.join(d, "out", "project", "bib", "refs.bib")),
              "generated bibliography stays inside delivered project")
        check("\\cite{smith_2020}" in generated and "smith\\_2020" not in generated,
              "Markdown citation underscores remain valid keys")

        d, inp = make(root, "unsafe-output", {"main.tex": MAIN})
        argv = ["latex.py", "run", "--case", os.path.join(inp, "case.json"), "--input", inp,
                "--work", os.path.join(d, "work"), "--out", inp]
        with mock.patch.object(sys, "argv", argv):
            rc = latex.main()
        check(rc == 2 and not os.path.exists(os.path.join(inp, "result.json")),
              "unsafe output rejection never writes into input")

        d, inp = make(root, "status-override", {"main.tex": MAIN},
                      {"case_id": "owned", "output_contract": {"status": "verified status", "case_id": "id", "状态": "status"}})
        write(os.path.join(d, "work", "task_outputs.json"), "")  # replaced after registered prepare
        shutil.rmtree(os.path.join(d, "work"))
        latex.prepare(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"))
        write(os.path.join(d, "work", "task_outputs.json"), json.dumps({"status": "success", "case_id": "forged", "状态": "success"}))
        with mock.patch.object(buildmod, "find_engines", return_value=[]):
            result = latex.run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(result["status"] == "blocked" and result["case_id"] == "owned" and result["状态"] == "blocked",
              "task outputs cannot override verified status or identity")
        canon, value, how = contract.map_field("scientific_result", result)
        check(how == "unmapped" and value == "", "compound scientific result is not generic deliverable")

        included = os.path.join(root, "includeonly")
        write(os.path.join(included, "main.tex"), "\\documentclass{article}\n\\includeonly{active}\n\\begin{document}\n\\input chapters/method\n\\include{active}\n\\include{inactive}\n\\ref{eq:x}\n\\end{document}")
        write(os.path.join(included, "chapters", "method.tex"), "\\label{eq:x}")
        write(os.path.join(included, "active.tex"), "Active")
        write(os.path.join(included, "inactive.tex"), "\\includegraphics{missing}")
        active_sources = verify._tex_sources(included, "main.tex")
        check("chapters/method.tex" in active_sources and "active.tex" in active_sources
              and "inactive.tex" not in active_sources, "includeonly and unbraced input active graph")

        cjk_project = os.path.join(root, "cjk-fallback")
        write(os.path.join(cjk_project, "main.tex"), "\\documentclass{ctexart}\\begin{document}中文\\end{document}")
        selected = buildmod.select_engine(cjk_project, "main.tex", [{"name": "pdflatex", "path": "p"},
                                                                      {"name": "tectonic", "path": "t"}])
        check(selected["name"] == "tectonic", "CJK fallback prefers XeTeX-based Tectonic")
        lua_project = os.path.join(root, "luaescape")
        write(os.path.join(lua_project, "main.tex"), "\\documentclass{article}\\begin{document}\\luaescapestring{x}\\end{document}")
        check("-pdflua" in buildmod.engine_command(lua_project, "main.tex", engines[0]),
              "luaescapestring selects latexmk Lua mode")

        structural = os.path.join(root, "structural-numbers")
        write(os.path.join(structural, "main.tex"), "\\documentclass{article}\\begin{document}\\begin{tabular}{cc}\\multicolumn{2}{c}{Group}\\\\ A & 0.301\\\\\\bottomrule\\end{tabular}\\end{document}")
        audit = verify.number_audit(structural, "main.tex", "0.301")
        check(audit["missing"] == [] and "2" not in audit["checked"], "multicolumn structural counts excluded")

        encoded = os.path.join(root, "gb18030.tex")
        gb_text = "\\documentclass{ctexart}\n\\title{中文标题}\n\\begin{document}\\toprule\\end{document}\n"
        with open(encoded, "wb") as fh:
            fh.write(gb_text.encode("gb18030"))
        fix.apply(encoded, [{"kind": "undefined_command", "severity": "error", "command": "\\toprule",
                             "package": "booktabs", "file": "gb18030.tex", "line": 3,
                             "message": "Undefined control sequence"}])
        with open(encoded, "rb") as fh:
            decoded = fh.read().decode("gb18030")
        check("中文标题" in decoded and "\\usepackage{booktabs}" in decoded and "\\ufffd" not in ascii(decoded),
              "GB18030 source edited without replacement corruption", ascii(decoded))

        d, inp = make(root, "snapshot-missing", {"main.tex": MAIN})
        work = os.path.join(d, "work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        shutil.rmtree(os.path.join(work, "snapshot"))
        try:
            latex.prepare(os.path.join(inp, "case.json"), inp, work)
            snapshot_raised = False
        except RuntimeError:
            snapshot_raised = True
        check(snapshot_raised, "missing immutable snapshot rejected on resume")

        d, inp = make(root, "first-compile", {"main.tex": "\\documentclass{article}\\begin{document}\\eqref{x}\\end{document}"})
        work = os.path.join(d, "work")
        with mock.patch.object(buildmod, "find_engines", return_value=[]):
            first = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(first["initial_diagnostics"] == [], "no-engine blocker is not compile diagnostics")
        def fail_eqref(project_dir, main_rel, engine, cache_dir, timeout=120, deadline=None):
            log = os.path.join(project_dir, "main.log")
            text = "main.tex:1: Undefined control sequence.\n<to be read again>\n\\eqref\nl.1 \\eqref"
            write(log, text)
            return {"ok": False, "returncode": 1, "engine": engine, "cmd": ["fake"], "stdout": "",
                    "stderr": "", "seconds": 0.1, "timeout": False, "pdf_path": "", "log_path": log,
                    "log_text": text, "runs": []}
        with mock.patch.object(buildmod, "find_engines", return_value=[{"name": "fake", "path": "fake"}]), \
                mock.patch.object(buildmod, "build_once", side_effect=fail_eqref), \
                mock.patch.object(buildmod, "pdf_pages", return_value=0), \
                mock.patch.object(report, "pdf_pages", return_value=0), \
                mock.patch.object(report, "render_preview", return_value=[]):
            second = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(any(x.get("command") == "\\eqref" for x in second["initial_diagnostics"]),
              "first actual compile replaces empty pre-engine diagnostics")

        d, inp = make(root, "explicit-manuscript", {"manuscript.md": "# Preferred", "notes.txt": "Explicit notes"},
                      {"case_id": "explicit", "manuscript_file": "notes.txt"})
        from pl import project as projectmod
        loaded = projectmod.load(inp, {"case_id": "explicit", "manuscript_file": "notes.txt"})
        check(os.path.basename(loaded["manuscript"]["path"]) == "notes.txt", "explicit manuscript selection honored")

        # 13. Second independent review: delivery safety and hidden-case-shaped regressions.
        exact = {"case_id": "exact", "status": "success", "summary": "generic", "status_reasons": [],
                 "manual_checks": [], "questions": []}
        contracted = contract.apply_contract(exact, {"双语摘要": "required bilingual", "summary": "scientific summary"},
                                             {"双语摘要": {"zh": "完整摘要", "en": ""}, "summary": "实际科学摘要"})
        check(contracted["status"] == "partial" and "双语摘要" in contracted["contract_map"]["incomplete"]
              and contracted["summary"] == "实际科学摘要",
              "empty exact nested output blocks success and exact summary wins")

        d, inp = make(root, "alias-downgrade", {"main.tex": MAIN},
                      {"case_id": "alias", "output_contract": {"状态": "status", "结果摘要": "summary", "未知科学字段": "required"}})
        result = fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(result["status"] == "partial" and result["状态"] == "partial"
              and result["结果摘要"] == result["summary"] and "partial" in result["结果摘要"],
              "status and summary aliases follow final contract downgrade")
        check(not any("inconsistent" in p for p in latex.check_output(os.path.join(d, "out"))),
              "downgraded alias output remains machine-checkable")

        from pl import project as projectmod
        both = os.path.join(root, "source-target")
        write(os.path.join(both, "src", "main.tex"), MAIN)
        write(os.path.join(both, "journal", "template.tex"), MAIN.replace("article", "custom"))
        selected = projectmod.load(both, {"main_tex": "src/main.tex", "target_tex": "journal/template.tex"})
        check(selected["main"]["rel"].replace("\\", "/") == "journal/template.tex",
              "explicit migration target outranks original main")
        missing_target = projectmod.load(both, {"main_tex": "src/main.tex", "target_tex": "journal/missing.tex"})
        check(missing_target["main"] is None and missing_target["blockers"]
              and missing_target["blockers"][0]["kind"] == "missing_requested_target",
              "missing explicit target never falls back to original")

        biber_warning = "Package biblatex Warning: Please (re)run Biber on the file: main and rerun LaTeX afterwards."
        parsed_biber = logparse.parse_log(biber_warning, "main.tex")
        check(any(x["kind"] == "bibliography_rerun" for x in parsed_biber),
              "biblatex Biber rerun warning blocks final resolution")
        bbl_error = logparse.parse_log("./main.bbl:12: LaTeX Error: broken entry.", "main.tex")
        check(bbl_error and bbl_error[0]["file"] == "./main.bbl" and bbl_error[0]["line"] == 12,
              "bbl file-line diagnostic retained")
        check(not logparse.package_for_command("caption"), "core caption misuse does not trigger caption package patch")

        cjk_dir = os.path.join(root, "cjk-coverage")
        os.makedirs(cjk_dir, exist_ok=True)
        fake_pdf = os.path.join(cjk_dir, "main.pdf")
        with open(fake_pdf, "wb") as fh:
            fh.write(b"%PDF-1.4\n" + b"x" * 1200)
        class Extraction:
            stdout = "中文测".encode("utf-8")
            returncode = 0
        with mock.patch.object(verify.shutil, "which", return_value="pdftotext"), \
                mock.patch.object(verify.subprocess, "run", return_value=Extraction()):
            cjk_check = verify._cjk_pdf_check(fake_pdf, "中文测试标题作者摘要方法结果结论")
        check(not cjk_check["ok"] and cjk_check["coverage"] < 0.5,
              "three incidental CJK glyphs cannot certify a PDF")
        with mock.patch.object(verify.shutil, "which", return_value=None):
            unavailable_cjk = verify._cjk_pdf_check(fake_pdf, "中文测试")
        check(not unavailable_cjk["ok"], "unavailable CJK extraction remains explicitly unverified")

        review_dir = os.path.join(root, "review-evidence")
        write(os.path.join(review_dir, "work", "project", "main.tex"), MAIN)
        write(os.path.join(review_dir, "work", "task_review.json"), json.dumps({"requirements": [
            {"status": "met", "evidence": "nonexistent/file.tex:999"}]}))
        review_check = verify._task_review(os.path.join(review_dir, "work", "project"), "Rewrite the method")
        check(not review_check["ok"], "task review rejects unnamed unsourced nonexistent evidence")

        viable = buildmod.select_engine(cjk_project, "main.tex", [{"name": "latexmk", "path": "lm"},
                                                                  {"name": "lualatex", "path": "lua"}])
        check(viable and viable["name"] == "latexmk" and viable.get("mode") == "lualatex"
              and "-pdflua" in buildmod.engine_command(cjk_project, "main.tex", viable),
              "CJK latexmk uses an actually installed LuaLaTeX backend")
        check(buildmod.select_engine(cjk_project, "main.tex", [{"name": "latexmk", "path": "lm"}]) is None,
              "CJK never invokes absent XeLaTeX through latexmk")

        nested = os.path.join(root, "nested-root")
        write(os.path.join(nested, "paper", "main.tex"), "\\documentclass{article}\\begin{document}\\input{../shared/method}\\end{document}")
        write(os.path.join(nested, "shared", "method.tex"), "\\label{eq:n}Eq.\\ref{eq:n}")
        nested_sources = verify._tex_sources(nested, os.path.join("paper", "main.tex"))
        nested_checks = verify.template_checks(nested, os.path.join("paper", "main.tex"), nested_sources)
        check("shared/method.tex" in nested_sources
              and all(x["ok"] for x in nested_checks if x["name"] in ("documentclass", "document_env")),
              "nested root and safe parent-relative input retain normalized paths")

        literal = os.path.join(root, "literal-inactive")
        write(os.path.join(literal, "main.tex"), "\\documentclass{article}\\begin{document}\\iffalse\\input{inactive}\\fi\n"
              "\\begin{verbatim}\\ref{ghost} \\cite{ghost} \\includegraphics{ghost.pdf}\\end{verbatim}\\end{document}")
        write(os.path.join(literal, "inactive.tex"), "\\includegraphics{inactive.pdf}")
        write(os.path.join(literal, "main.pdf"), "%PDF-1.4\n" + "x" * 1200)
        literal_sources = verify._tex_sources(literal, "main.tex")
        literal_check = verify.check(literal, "main.tex", [], os.path.join(literal, "main.pdf"), 1, "", [], "test")
        literal_ok = not literal_check["missing_refs"] and not literal_check["missing_cites"] and not literal_check["missing_figures"]
        check("inactive.tex" not in literal_sources and literal_ok,
              "verbatim and iffalse content do not create active dependencies")
        check(not verify.task_checks("Remove the draft table. 删除草稿中的图。", {"main.tex": MAIN}),
              "removal wording does not require deleted elements")

        widths = os.path.join(root, "column-widths")
        write(os.path.join(widths, "main.tex"), "\\documentclass{article}\\begin{document}\\begin{tabular}{>{\\raggedright}p{2cm}l} A & 0.301\\\\\\end{tabular}\\end{document}")
        width_audit = verify.number_audit(widths, "main.tex", "0.301")
        check(width_audit["missing"] == [] and "2" not in width_audit["checked"],
              "nested p-column widths are not scientific table values")

        # Missing Biber and backend=bibtex are exercised at the direct-engine boundary.
        def direct_first(cmd, cwd, timeout, env, deadline=None):
            stem = "main"
            write(os.path.join(cwd, stem + ".aux"), "\\abx@aux@cite{x}\\bibdata{refs}")
            write(os.path.join(cwd, stem + ".log"), biber_warning)
            with open(os.path.join(cwd, stem + ".pdf"), "wb") as fh:
                fh.write(b"%PDF-1.4\n" + b"x" * 1200)
            return {"cmd": cmd, "returncode": 0, "stdout": "", "stderr": "", "seconds": 0.1, "timeout": False}
        direct = os.path.join(root, "direct-biber")
        write(os.path.join(direct, "main.tex"), "\\usepackage{biblatex}\\addbibresource{refs.bib}\\autocite{x}")
        write(os.path.join(direct, "refs.bib"), "@article{x,title={T}}")
        with mock.patch.object(buildmod, "_run", side_effect=direct_first), \
                mock.patch.object(buildmod.shutil, "which", side_effect=lambda name: None if name == "biber" else None), \
                mock.patch.object(buildmod, "engine_version", return_value=""):
            direct_build = buildmod.build_once(direct, "main.tex", {"name": "pdflatex", "path": "fake"},
                                               os.path.join(direct, "cache"))
        check(direct_build["runs"][-1]["cmd"][0] == "biber" and direct_build["runs"][-1]["returncode"] == 127
              and not direct_build["ok"], "missing required Biber is an explicit failed build step")

        backend_dir = os.path.join(root, "backend-bibtex")
        write(os.path.join(backend_dir, "main.tex"), "\\usepackage[backend=bibtex]{biblatex}\\addbibresource{refs.bib}\\autocite{x}")
        write(os.path.join(backend_dir, "refs.bib"), "@article(x,title={T})")
        with mock.patch.object(buildmod, "_run", side_effect=direct_first), \
                mock.patch.object(buildmod.shutil, "which", side_effect=lambda name: "/fake/" + name if name in ("biber", "bibtex") else None), \
                mock.patch.object(buildmod, "engine_version", return_value=""):
            backend_build = buildmod.build_once(backend_dir, "main.tex", {"name": "pdflatex", "path": "fake"},
                                                os.path.join(backend_dir, "cache"))
        check(backend_build["runs"][1]["cmd"][0] == "/fake/bibtex"
              and not any(os.path.basename(str(x["cmd"][0])) == "biber" for x in backend_build["runs"]),
              "biblatex backend=bibtex routes to BibTeX, never Biber")

        supplied = os.path.join(root, "supplied-bbl")
        write(os.path.join(supplied, "main.tex"), "\\documentclass{article}\\begin{document}\\cite{x}\\bibliography{refs}\\end{document}")
        write(os.path.join(supplied, "main.bbl"), "\\begin{thebibliography}{1}\\bibitem{x} Supplied.\\end{thebibliography}")
        def classic_first(cmd, cwd, timeout, env, deadline=None):
            write(os.path.join(cwd, "main.aux"), "\\citation{x}\\bibdata{refs}")
            write(os.path.join(cwd, "main.log"), "")
            with open(os.path.join(cwd, "main.pdf"), "wb") as fh:
                fh.write(b"%PDF-1.4\n" + b"x" * 1200)
            return {"cmd": cmd, "returncode": 0, "stdout": "", "stderr": "", "seconds": 0.1, "timeout": False}
        with mock.patch.object(buildmod, "_run", side_effect=classic_first), \
                mock.patch.object(buildmod.shutil, "which", side_effect=lambda name: "/fake/bibtex" if name == "bibtex" else None), \
                mock.patch.object(buildmod, "engine_version", return_value=""):
            supplied_build = buildmod.build_once(supplied, "main.tex", {"name": "pdflatex", "path": "fake"},
                                                 os.path.join(supplied, "cache"))
        check(len(supplied_build["runs"]) == 1 and "x" in verify._bib_keys(verify._read(os.path.join(supplied, "main.bbl"))),
              "valid supplied bbl does not trigger a spurious BibTeX failure")

        # Final audit: containment, cross-case failure isolation and qualified local classes.
        safe_stage = os.path.join(root, "safe-stage")
        write(os.path.join(safe_stage, "work", "project", "main.tex"), MAIN)
        external = os.path.join(safe_stage, "secret.txt")
        write(external, "DO-NOT-COPY")
        staged_source = latex._stage_editable(os.path.join(safe_stage, "out"), os.path.join(safe_stage, "work"),
                                              {"target_tex": os.path.abspath(external)})
        staged_copy = open(os.path.join(safe_stage, "out", "main_fixed.tex"), encoding="utf-8").read()
        check(staged_source == "project/main.tex" and "DO-NOT-COPY" not in staged_copy,
              "absolute staging target cannot disclose an external file")
        latex._stage_editable(os.path.join(safe_stage, "out"), os.path.join(safe_stage, "work"),
                              {"target_tex": "../secret.txt"})
        check("DO-NOT-COPY" not in open(os.path.join(safe_stage, "out", "main_fixed.tex"), encoding="utf-8").read(),
              "parent traversal staging target is contained")

        case_a = os.path.join(root, "case-a")
        case_b = os.path.join(root, "case-b")
        _, inp_a = make(case_a, "input-a", {"main.tex": MAIN.replace("Text.", "CASE-A-SECRET")})
        _, inp_b = make(case_b, "input-b", {"main.tex": MAIN.replace("Text.", "CASE-B")})
        shared_work = os.path.join(case_a, "registered-work")
        latex.prepare(os.path.join(inp_a, "case.json"), inp_a, shared_work)
        argv = ["latex.py", "run", "--case", os.path.join(inp_b, "case.json"), "--input", inp_b,
                "--work", shared_work, "--out", os.path.join(case_b, "out")]
        with mock.patch.object(sys, "argv", argv):
            cross_cli_rc = latex.main()
        leaked = os.path.exists(os.path.join(case_b, "out", "project", "main.tex")) and \
                 "CASE-A-SECRET" in open(os.path.join(case_b, "out", "project", "main.tex"), encoding="utf-8").read()
        check(cross_cli_rc == 2 and not leaked, "failure handling cannot copy a rejected cross-case work tree")

        qualified = os.path.join(root, "qualified-class")
        write(os.path.join(qualified, "main.tex"), "\\documentclass{classes/myjournal}\\begin{document}x\\end{document}")
        write(os.path.join(qualified, "classes", "myjournal.cls"), "\\RequirePackage{xeCJK}")
        qualified_engine = buildmod.select_engine(qualified, "main.tex", [{"name": "latexmk", "path": "lm"},
                                                                          {"name": "xelatex", "path": "xe"}])
        check(qualified_engine and qualified_engine.get("mode") == "xelatex",
              "path-qualified local class participates in engine detection")

        localized = os.path.join(root, "localized-diagnostic")
        write(os.path.join(localized, "main.tex"), "\\documentclass{article}\\begin{document}\\input{content}\\end{document}")
        write(os.path.join(localized, "content.tex"), "Before\n\\toprule\nAfter")
        localized_diags = latex._localize_diagnostics(localized, "main.tex", [
            {"kind": "undefined_command", "file": "main.tex", "line": 0, "command": "\\toprule"}])
        check(localized_diags[0]["file"] == "content.tex" and localized_diags[0]["line"] == 2,
              "unique active-source token refines diagnostic file and line")

        # A build exception after a prior success still leaves current editable sources and no stale PDF.
        d, inp = make(root, "interrupted-rerun", {"main.tex": MAIN})
        first = fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        argv = ["latex.py", "run", "--case", os.path.join(inp, "case.json"), "--input", inp,
                "--work", os.path.join(d, "work"), "--out", os.path.join(d, "out")]
        with mock.patch.object(buildmod, "find_engines", return_value=[{"name": "fake", "path": "fake"}]), \
                mock.patch.object(buildmod, "build_once", side_effect=RuntimeError("synthetic interruption")), \
                mock.patch.object(sys, "argv", argv):
            interrupted_rc = latex.main()
        interrupted = json.load(open(os.path.join(d, "out", "result.json"), encoding="utf-8"))
        check(first["status"] == "success" and interrupted_rc == 2 and interrupted["status"] == "blocked"
              and interrupted["tex_source"] and os.path.isfile(os.path.join(d, "out", interrupted["tex_source"]))
              and os.path.isfile(os.path.join(d, "out", "main_fixed.tex"))
              and not os.path.exists(os.path.join(d, "out", "main.pdf")),
              "interrupted rerun retains honest partial editable delivery")

        # 14. Malformed JSON produces a structured CLI failure, not traceback-only output.
        bad = os.path.join(root, "bad-json")
        os.makedirs(bad, exist_ok=True)
        write(os.path.join(bad, "case.json"), "{bad")
        argv = ["latex.py", "run", "--case", os.path.join(bad, "case.json"), "--input", bad,
                "--work", os.path.join(root, "bad-work"), "--out", os.path.join(root, "bad-out")]
        with mock.patch.object(sys, "argv", argv):
            rc = latex.main()
        failure = json.load(open(os.path.join(root, "bad-out", "result.json"), encoding="utf-8"))
        check(rc == 2 and failure["status"] == "blocked" and failure["diagnostics"][0]["kind"] == "invalid_input",
              "malformed case yields structured blocked result")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print(f"RELEASE SELFTEST {'OK' if not failures else 'FAILED'}: {count - len(failures)}/{count}")
    if failures:
        print("Failures: " + ", ".join(failures))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
