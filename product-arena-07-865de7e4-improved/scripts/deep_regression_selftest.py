#!/usr/bin/env python3
"""Deep correctness regressions found after the v2 release; synthetic fixtures only."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import latex  # noqa: E402
import release_selftest as base  # noqa: E402
from pl import compile as buildmod  # noqa: E402
from pl import contract, logparse, report, texgen, verify  # noqa: E402


def main() -> int:
    root = tempfile.mkdtemp(prefix="paper-latex-deep-v3-")
    failures = []
    count = 0

    def check(condition, name, detail=""):
        nonlocal count
        count += 1
        print(("OK   " if condition else "FAIL ") + name + ((" | " + str(detail)) if detail else ""))
        if not condition:
            failures.append(name)

    def project(name, tex):
        path = os.path.join(root, name)
        base.write(os.path.join(path, "main.tex"), tex)
        with open(os.path.join(path, "main.pdf"), "wb") as handle:
            handle.write(b"%PDF-1.4\n" + b"x" * 1200)
        return path

    def verified(path, log="", task=""):
        diags = logparse.parse_log(log, "main.tex")
        return verify.check(path, "main.tex", diags, os.path.join(path, "main.pdf"), 1,
                            task, [], "fake", "")

    try:
        rerun = "LaTeX Warning: Label(s) may have changed. Rerun to get cross-references right."
        rerun_diags = logparse.parse_log(rerun, "main.tex")
        check([d["kind"] for d in rerun_diags] == ["rerun_required"],
              "final cross-reference rerun request is parsed")
        rerun_project = project("rerun", "\\documentclass{article}\\begin{document}x\\end{document}")
        check(verified(rerun_project, rerun)["status"] == "partial",
              "final rerun request prevents success")

        duplicate = "LaTeX Warning: Label `x' multiply defined.\nThere were multiply-defined labels."
        duplicate_diags = logparse.parse_log(duplicate, "main.tex")
        check(duplicate_diags and all(d["kind"] == "multiply_defined_label" for d in duplicate_diags),
              "multiply-defined label warnings are classified")
        duplicate_project = project("duplicate", "\\documentclass{article}\\begin{document}\\label{x}a\\label{x}b\\end{document}")
        duplicate_result = verified(duplicate_project)
        check(duplicate_result["status"] == "partial" and duplicate_result["duplicate_labels"] == ["x"],
              "duplicate active labels prevent success even without a log warning")

        cref_project = project("cref", "\\documentclass{article}\\begin{document}\\label{a}\\label{b}\\cref{a,b}\\end{document}")
        check(verified(cref_project)["status"] == "success", "valid multi-key cleveref reference passes")
        cref_missing = project("cref-missing", "\\documentclass{article}\\begin{document}\\label{a}\\cref{a,missing}\\end{document}")
        check(verified(cref_missing)["missing_refs"] == ["missing"], "partially missing cleveref list still fails")

        nocite_project = project("nocite", "\\documentclass{article}\\begin{document}\\nocite{*}\\bibliography{refs}\\end{document}")
        base.write(os.path.join(nocite_project, "refs.bib"), "@article{actual, title={Actual}}")
        check(verified(nocite_project)["status"] == "success", "nocite wildcard is not a literal missing key")
        cite_star = project("cite-star", "\\documentclass{article}\\begin{document}\\cite{*}\\bibliography{refs}\\end{document}")
        base.write(os.path.join(cite_star, "refs.bib"), "@article{actual, title={Actual}}")
        check(verified(cite_star)["missing_cites"] == ["*"], "ordinary cite wildcard is not whitelisted")

        stale = project("undeletable", base.MAIN)
        base.write(os.path.join(stale, "main.log"), "OLD LOG")
        with mock.patch.object(buildmod.os, "remove", side_effect=PermissionError("read-only")), \
                mock.patch.object(buildmod, "engine_version", return_value=""):
            stale_result = buildmod.build_once(stale, "main.tex", {"name": "pdflatex", "path": "fake"},
                                               os.path.join(stale, "cache"))
        check(stale_result["returncode"] == 125 and not stale_result["pdf_path"] and not stale_result["log_path"],
              "failed stale cleanup withholds old PDF and log")

        plain = project("plain", base.MAIN)
        xe = buildmod.select_engine(plain, "main.tex", [{"name": "latexmk", "path": "lm"},
                                                       {"name": "xelatex", "path": "xe"}])
        check(xe and xe["name"] == "latexmk" and xe.get("mode") == "xelatex" and
              "-pdfxe" in buildmod.engine_command(plain, "main.tex", xe),
              "plain latexmk uses discovered XeLaTeX instead of absent pdfLaTeX")
        lua = buildmod.select_engine(plain, "main.tex", [{"name": "latexmk", "path": "lm"},
                                                        {"name": "lualatex", "path": "lua"}])
        check(lua and lua.get("mode") == "lualatex", "plain latexmk can use discovered LuaLaTeX")
        tectonic = buildmod.select_engine(plain, "main.tex", [{"name": "latexmk", "path": "lm"},
                                                             {"name": "tectonic", "path": "tec"}])
        check(tectonic and tectonic["name"] == "tectonic", "latexmk without a direct backend is not forced to pdfLaTeX")

        class_backend = project("class-backend", "\\documentclass{local}\\begin{document}x\\end{document}")
        base.write(os.path.join(class_backend, "local.cls"), "\\RequirePackage[backend=bibtex]{biblatex}")
        base.write(os.path.join(class_backend, "main.aux"), "\\abx@aux@cite{0}{x}\n\\bibdata{refs}")
        base.write(os.path.join(class_backend, "refs.bib"), "@article{x,title={X}}")
        completed = {"returncode": 0, "stdout": "", "stderr": "", "seconds": 0.01, "timeout": False}
        with mock.patch.object(buildmod, "_run", side_effect=lambda cmd, *args, **kwargs: {**completed, "cmd": cmd}), \
                mock.patch.object(buildmod, "engine_version", return_value=""), \
                mock.patch.object(buildmod.shutil, "which", side_effect=lambda name: "/" + name):
            class_result = buildmod.build_once(class_backend, "main.tex", {"name": "pdflatex", "path": "fake"},
                                               os.path.join(class_backend, "cache"))
        backend_commands = [os.path.basename(str(run["cmd"][0])).lower() for run in class_result["runs"]]
        check("bibtex" in backend_commands and "biber" not in backend_commands,
              "local-class RequirePackage backend=bibtex routes to BibTeX", backend_commands)

        operational = {"status": "success", "summary": "success; pdf=main.pdf", "previews": []}
        fuzzy = contract.apply_contract(dict(operational), {"state_of_the_art": "required scientific section"})
        check(fuzzy["status"] == "partial" and fuzzy["state_of_the_art"] == "" and
              fuzzy["contract_map"]["unmapped"] == ["state_of_the_art"],
              "compound scientific field cannot inherit run status")
        exact = contract.apply_contract(dict(operational), {"state_of_the_art": "required scientific section"},
                                        {"state_of_the_art": "Actual sourced related-work discussion."})
        check(exact["state_of_the_art"] == "Actual sourced related-work discussion." and exact["status"] == "success",
              "exact scientific task output is retained")
        conclusion = contract.apply_contract(dict(operational), {"结论": "required scientific conclusion"})
        check(conclusion["结论"] == "" and conclusion["status"] == "partial",
              "scientific conclusion cannot be replaced by build summary")
        scientific_zh_summary = contract.apply_contract(dict(operational), {"结果摘要": "required source-grounded scientific findings"})
        check(scientific_zh_summary["结果摘要"] == "" and scientific_zh_summary["status"] == "partial",
              "ambiguous Chinese summary requires operational description before fallback")
        preview_contract = contract.apply_contract(dict(operational), {"previews": "required rendered previews"})
        check(preview_contract["status"] == "partial" and
              preview_contract["contract_map"]["incomplete"] == ["previews"],
              "explicitly contracted previews cannot be empty and complete")

        generated = texgen.convert("[PDF page 1]\nReal text.\n[PDF page 2]\nMore text.")
        check("[PDF page" not in generated and "Real text." in generated and "More text." in generated,
              "PDF evidence locators do not leak into editable TeX")

        placeholder_project = project("placeholders", "\\documentclass{article}\\title{T}\\author{A}\\keywords{TODO}\\affiliation{TODO}\\begin{document}\\begin{abstract}TODO\\end{abstract}\\maketitle x\\end{document}")
        placeholder_checks = verify.template_checks(placeholder_project, "main.tex", {"main.tex": open(os.path.join(placeholder_project, "main.tex"), encoding="utf-8").read()}, compiled=True)
        check(all(not next(c for c in placeholder_checks if c["name"] == name)["ok"]
                  for name in ("abstract", "keywords", "affiliation")),
              "TODO abstract, keywords and affiliation fail template checks")
        missing_keyword_task = verify.task_checks("Fill the template keywords and affiliation.",
                                                   {"main.tex": "\\documentclass{article}\\begin{document}x\\end{document}"})
        required_fields = [c for c in missing_keyword_task if c["name"] in {"task_keywords", "task_affiliation"}]
        check(len(required_fields) == 2 and all(not c["ok"] for c in required_fields),
              "task-requested keywords and affiliation must exist")
        equation_task = verify.task_checks("The equation must be numbered.",
                                            {"main.tex": "\\[E=mc^2\\]"})
        check(any(c["name"] == "task_equation_numbering" and not c["ok"] for c in equation_task),
              "unnumbered display math does not satisfy equation-numbering request")
        numbered_task = verify.task_checks("The equation must be numbered.",
                                            {"main.tex": "\\begin{equation}E=mc^2\\end{equation}"})
        check(any(c["name"] == "task_equation_numbering" and c["ok"] for c in numbered_task),
              "numbered equation environment satisfies explicit numbering request")

        d, inp = base.make(root, "history-contract", {"main.tex": base.MAIN},
                           {"case_id": "history", "output_contract": {"scientific_conclusion": "required sourced text"}})
        history_result = base.fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(history_result["status"] == "partial" and history_result["run_history"][-1]["status"] == "partial",
              "run history records final post-contract status")

        d, inp = base.make(root, "project-stale", {"main.tex": base.MAIN, "main.pdf": "%PDF old"})
        with mock.patch.object(buildmod, "find_engines", return_value=[]):
            no_engine = latex.run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(no_engine["status"] == "blocked" and not os.path.exists(os.path.join(d, "out", "project", "main.pdf")),
              "no-engine delivery cannot retain stale PDF inside editable project")

        reused = os.path.join(root, "reused-out")
        base.write(os.path.join(reused, "project", "main.tex"), "PREVIOUS-CASE-SECRET")
        base.write(os.path.join(reused, "main_fixed.tex"), "PREVIOUS-CASE-SECRET")
        base.write(os.path.join(reused, "preview", "page-1.png"), "OLD PREVIEW")
        base.write(os.path.join(reused, "source_diff.txt"), "OLD DIFF")
        base.write(os.path.join(reused, "task_review.json"), "OLD REVIEW")
        base.write(os.path.join(reused, "build", "run-02-attempt-1.log"), "OLD LOG")
        bad_input = os.path.join(root, "bad-input")
        os.makedirs(bad_input, exist_ok=True)
        base.write(os.path.join(bad_input, "case.json"), "{bad")
        argv = ["latex.py", "run", "--case", os.path.join(bad_input, "case.json"), "--input", bad_input,
                "--work", os.path.join(root, "bad-work"), "--out", reused]
        with mock.patch.object(sys, "argv", argv):
            rc = latex.main()
        failure = json.load(open(os.path.join(reused, "result.json"), encoding="utf-8"))
        check(rc == 2 and not failure["tex_source"] and
              not os.path.exists(os.path.join(reused, "project", "main.tex")) and
              not os.path.exists(os.path.join(reused, "main_fixed.tex")) and
              not os.path.exists(os.path.join(reused, "preview", "page-1.png")) and
              not os.path.exists(os.path.join(reused, "source_diff.txt")) and
              not os.path.exists(os.path.join(reused, "task_review.json")) and
              not os.path.exists(os.path.join(reused, "build", "run-02-attempt-1.log")),
              "pre-staging malformed case purges all previous output evidence")
        malformed_log = os.path.join(reused, "build", "error.log")
        check(failure["error"]["phase"] == "load_case" and
              failure["error"]["exception_type"] == "JSONDecodeError" and
              os.path.isfile(malformed_log) and "JSONDecodeError" in open(malformed_log, encoding="utf-8").read(),
              "pre-staging exception records type, phase and bounded traceback")

        # Existing successful output gains a warning manually to isolate check_output's guard.
        d, inp = base.make(root, "checker-warning", {"main.tex": base.MAIN})
        checker_result = base.fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        checker_result["warnings"] = rerun_diags
        with open(os.path.join(d, "out", "result.json"), "w", encoding="utf-8") as handle:
            json.dump(checker_result, handle)
        check("success status has unresolved final-log references" in latex.check_output(os.path.join(d, "out")),
              "output checker rejects success with final rerun warning")

        # Second audit: compiler failure cannot be masked by an unrelated warning.
        d, inp = base.make(root, "failed-with-warning", {"main.tex": base.MAIN})
        def failed_with_warning(project_dir, main_rel, engine, cache_dir, timeout=120, deadline=None):
            pdf = os.path.join(project_dir, os.path.splitext(main_rel)[0] + ".pdf")
            log = os.path.join(project_dir, os.path.splitext(main_rel)[0] + ".log")
            with open(pdf, "wb") as handle:
                handle.write(b"%PDF-1.4\n" + b"x" * 1200)
            base.write(log, "Overfull \\hbox (2.0pt too wide) in paragraph at lines 1--2\n")
            return {"ok": False, "returncode": 1, "engine": engine, "engine_version": "fake",
                    "cmd": ["fake"], "stdout": "", "stderr": "compiler returned 1", "seconds": 0.01,
                    "timeout": False, "pdf_path": pdf, "log_path": log,
                    "log_text": "Overfull \\hbox (2.0pt too wide) in paragraph at lines 1--2\n",
                    "runs": [{"cmd": ["fake"], "returncode": 1, "seconds": 0.01, "timeout": False}]}
        with mock.patch.object(buildmod, "find_engines", return_value=[{"name": "pdflatex", "path": "fake"}]), \
                mock.patch.object(buildmod, "build_once", side_effect=failed_with_warning), \
                mock.patch.object(buildmod, "pdf_pages", return_value=1), \
                mock.patch.object(report, "pdf_pages", return_value=1), \
                mock.patch.object(report, "render_preview", return_value=[]):
            failed_result = latex.run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(failed_result["status"] == "partial" and
              any(item["kind"] == "compile_failed" for item in failed_result["diagnostics"]),
              "failed compile with only layout warnings cannot report success")
        failed_result["status"] = "success"
        with open(os.path.join(d, "out", "result.json"), "w", encoding="utf-8") as handle:
            json.dump(failed_result, handle)
        check("success status contradicts failed final compile attempt" in latex.check_output(os.path.join(d, "out")),
              "output checker rejects success with failed final attempt")

        long_key = "a" * 40
        wrapped = f"LaTeX Warning: Citation `{long_key}' on page 1\nundefined on input line 3."
        wrapped_diags = logparse.parse_log(wrapped, "main.tex")
        check(any(item["kind"] == "undefined_citation" and item["command"] == long_key for item in wrapped_diags),
              "wrapped final citation warning is parsed as one logical warning")
        wrapped_project = project("wrapped-citation", "\\documentclass{article}\\begin{document}\\cite{" + long_key + "}\\bibliography{refs}\\end{document}")
        base.write(os.path.join(wrapped_project, "refs.bib"), "@article{" + long_key + ",title={T}}")
        check(verified(wrapped_project, wrapped)["status"] == "partial",
              "wrapped unresolved citation prevents success even when Bib key exists")

        with mock.patch.dict(os.environ, {"PAPER_TEX_ENGINE": "latexmk"}):
            explicit_mk = buildmod.select_engine(plain, "main.tex", [{"name": "latexmk", "path": "lm"},
                                                                    {"name": "xelatex", "path": "xe"}])
            explicit_command = buildmod.engine_command(plain, "main.tex", explicit_mk) if explicit_mk else []
        check(explicit_mk and explicit_mk.get("mode") == "xelatex" and "-pdfxe" in explicit_command,
              "explicit latexmk still chooses a discovered backend")

        stale_bcf = project("stale-bcf", base.MAIN)
        base.write(os.path.join(stale_bcf, "main.aux"), "")
        base.write(os.path.join(stale_bcf, "main.bcf"), "STALE BCF")
        with mock.patch.object(buildmod, "_run", side_effect=lambda cmd, *args, **kwargs: {**completed, "cmd": cmd}), \
                mock.patch.object(buildmod, "engine_version", return_value=""), \
                mock.patch.object(buildmod.shutil, "which", side_effect=lambda name: "/" + name):
            stale_bcf_result = buildmod.build_once(stale_bcf, "main.tex", {"name": "pdflatex", "path": "fake"},
                                                   os.path.join(stale_bcf, "cache"))
        stale_bcf_commands = [os.path.basename(str(run["cmd"][0])).lower() for run in stale_bcf_result["runs"]]
        check("biber" not in stale_bcf_commands and "bibtex" not in stale_bcf_commands,
              "stale BCF does not force bibliography tools on a plain project")

        scientific_summary = contract.apply_contract(dict(operational),
                                                     {"scientific_summary": "required sourced scientific findings"})
        check(scientific_summary["status"] == "partial" and scientific_summary["scientific_summary"] == "",
              "compound scientific summary cannot inherit operational build summary")

        d, inp = base.make(root, "metadata-protection", {"main.tex": base.MAIN},
                           {"case_id": "metadata", "output_contract": {"pdf_pages": "measured pages", "engine": "selected engine"}})
        latex.prepare(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"))
        base.write(os.path.join(d, "work", "task_outputs.json"),
                   json.dumps({"pdf_pages": 999, "engine": "FORGED-ENGINE"}))
        metadata_result = base.fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(metadata_result["pdf_pages"] == 1 and metadata_result["engine"] != "FORGED-ENGINE",
              "exact task outputs cannot override measured pages or engine")

        wrapped_table = project("threeparttable-numbers", "\\documentclass{article}\\begin{document}\\begin{threeparttable}\\begin{tabular}{c}0.301\\\\\\end{tabular}\\end{threeparttable}\\end{document}")
        wrapped_audit = verify.number_audit(wrapped_table, "main.tex", "0.302")
        check(wrapped_audit["checked"] == ["0.301"] and wrapped_audit["missing"] == ["0.301"],
              "numeric provenance reaches tables nested in threeparttable")

        inline = texgen.convert("质能方程$E=mc^2$成立\n\n成本 $5 和 $10。")
        check("$E=mc^2$" in inline and "\\$E" not in inline,
              "CJK-adjacent inline math remains mathematics")
        check("\\$5" in inline and "\\$10" in inline, "inline-math fix preserves currency escaping")
        literal_math_task = verify.task_checks("Add an equation", {"main.tex": "\\$E=mc^2\\$"})
        check(any(c["name"] == "task_equation" and not c["ok"] for c in literal_math_task),
              "escaped literal dollars do not satisfy equation presence")

        review_project = os.path.join(root, "review-validation", "work", "project")
        base.write(os.path.join(review_project, "main.tex"), base.MAIN)
        base.write(os.path.join(os.path.dirname(review_project), "task_review.json"), json.dumps({"requirements": [
            {"id": "R1", "requirement": "Add results", "status": "met",
             "evidence": "project/main.tex:99999", "sources": ["invented.pdf page 900"]}]}))
        check(not verify._task_review(review_project, "Add results")["ok"],
              "task review rejects nonexistent sources and impossible evidence lines")

        # Different cases may share an output path only after old evidence is purged.
        da, inpa = base.make(root, "owner-a", {"main.tex": base.MAIN})
        shared_out = os.path.join(root, "shared-output")
        base.fake_run(os.path.join(inpa, "case.json"), inpa, os.path.join(da, "work"), shared_out)
        base.fake_run(os.path.join(inpa, "case.json"), inpa, os.path.join(da, "work"), shared_out)
        db, inpb = base.make(root, "owner-b", {"main.tex": base.MAIN.replace("Text.", "CASE-B")})
        owner_b = base.fake_run(os.path.join(inpb, "case.json"), inpb, os.path.join(db, "work"), shared_out)
        check(owner_b["source_mapping"]["build_logs"] == ["build/attempt-1.log"] and
              not os.path.exists(os.path.join(shared_out, "build", "run-02-attempt-1.log")),
              "different-case output reuse removes previous-case attempt logs")

        d, inp = base.make(root, "failed-history", {"main.tex": base.MAIN},
                           {"case_id": "failed-history", "output_contract": {"unknown_science": "required sourced value"}})
        base.fake_run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        argv = ["latex.py", "run", "--case", os.path.join(inp, "case.json"), "--input", inp,
                "--work", os.path.join(d, "work"), "--out", os.path.join(d, "out")]
        with mock.patch.object(buildmod, "find_engines", return_value=[{"name": "fake", "path": "fake"}]), \
                mock.patch.object(buildmod, "build_once", side_effect=RuntimeError("second audit interruption")), \
                mock.patch.object(sys, "argv", argv):
            failed_history_rc = latex.main()
        failed_history = json.load(open(os.path.join(d, "out", "result.json"), encoding="utf-8"))
        failed_qa = json.load(open(os.path.join(d, "out", "qa_report.json"), encoding="utf-8"))
        check(failed_history_rc == 2 and len(failed_history["run_history"]) == 2 and
              failed_history["run_history"][-1]["status"] == "blocked" and
              failed_history["qa"]["status"] == "blocked" and
              failed_qa["failed"] == failed_history["status_reasons"],
              "exception output synchronizes history, embedded QA and qa_report")
        compile_error_log = os.path.join(d, "out", "build", "error.log")
        unexpected_output_problems = [p for p in latex.check_output(os.path.join(d, "out"))
                                      if not p.startswith("contract field")]
        check(failed_history["error"]["phase"] == "compile" and
              failed_history["error"]["exception_type"] == "RuntimeError" and
              failed_history["diagnostics"][0]["error_log"] == "build/error.log" and
              "second audit interruption" in open(compile_error_log, encoding="utf-8").read() and
              not unexpected_output_problems,
              "compile exception is observable and output remains machine-checkable", unexpected_output_problems)

        d, inp = base.make(root, "normal-blocked-exit", {"main.tex": base.MAIN})
        argv = ["latex.py", "run", "--case", os.path.join(inp, "case.json"), "--input", inp,
                "--work", os.path.join(d, "work"), "--out", os.path.join(d, "out")]
        with mock.patch.object(buildmod, "find_engines", return_value=[]), \
                mock.patch.object(sys, "argv", argv):
            normal_blocked_rc = latex.main()
        normal_blocked = json.load(open(os.path.join(d, "out", "result.json"), encoding="utf-8"))
        check(normal_blocked_rc == 0 and normal_blocked["status"] == "blocked" and
              normal_blocked["diagnostics"][0]["kind"] == "no_engine" and
              "error" not in normal_blocked,
              "expected blocked delivery exits successfully without fake exception evidence")

        qa_path = os.path.join(shared_out, "qa_report.json")
        mismatched_qa = json.load(open(qa_path, encoding="utf-8"))
        mismatched_qa["status"] = "blocked"
        with open(qa_path, "w", encoding="utf-8") as handle:
            json.dump(mismatched_qa, handle)
        check("result and qa_report statuses disagree" in latex.check_output(shared_out),
              "output checker rejects result and qa_report status disagreement")

        if os.name == "nt":
            d, inp = base.make(root, "junction-input", {"main.tex": base.MAIN})
            alias = os.path.join(root, "junction-output")
            created = subprocess.run(["cmd", "/c", "mklink", "/J", alias, inp],
                                     capture_output=True, timeout=20).returncode == 0
            if created:
                try:
                    try:
                        latex.run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), alias)
                        junction_rejected = False
                    except ValueError:
                        junction_rejected = True
                    check(junction_rejected and not os.path.exists(os.path.join(inp, "result.json")),
                          "filesystem junction cannot bypass input/output separation")
                finally:
                    if os.path.isdir(alias):
                        os.rmdir(alias)
            else:
                print("SKIP junction validation (mklink unavailable)")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print(f"DEEP REGRESSION {'OK' if not failures else 'FAILED'}: {count - len(failures)}/{count}")
    if failures:
        print("Failures: " + ", ".join(failures))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
