#!/usr/bin/env python3
"""Engine-independent regression tests for paper-latex v2.0.0."""
from __future__ import annotations

import json
import os
import shutil
import sys
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import latex  # noqa: E402
from pl import fix, logparse, project, report, template_fill, texgen, verify  # noqa: E402

MAIN = r"""\documentclass{article}
\begin{document}
See \ref{eq:loss} and \cite{smith2020}.
\input{chapters/results}
\bibliography{bib/refs}
\end{document}
"""


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _pdf(path: str) -> None:
    _write(path, "%PDF-1.4\n" + "x" * 1000)


def main() -> int:
    root = os.path.join(os.getcwd(), "_paper_latex_static")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root, exist_ok=True)
    failures = []

    def check(cond: bool, name: str, detail: str = "") -> None:
        print(("OK   " if cond else "FAIL ") + name + ((" | " + detail) if detail else ""))
        if not cond:
            failures.append(name)

    try:
        d = logparse.parse_log(
            "main.tex:4: LaTeX Error: Environment algorithm2e undefined.\nl.4 \\begin{algorithm2e}\n",
            "main.tex")
        check(bool(d) and d[0].get("command") == "algorithm2e" and d[0].get("package") == "algorithm2e",
              "algorithm2e environment parsed", json.dumps(d, ensure_ascii=False))

        packages = fix.plan([{"kind": "undefined_command", "severity": "error",
                              "command": r"\eqref", "file": "main.tex", "line": 4,
                              "message": "Undefined control sequence"}],
                            "\\documentclass{article}\n% \\usepackage{amsmath}\n\\begin{document}\n")
        check([p["package"] for p in packages] == ["amsmath"], "commented package does not block repair")

        tex = os.path.join(root, "fill.tex")
        _write(tex, "\\documentclass{article}\n\\title{Title Here}\n\\author{Author Name}\n"
                    "\\begin{document}\n\\begin{abstract}\n\\end{abstract}\n\\end{document}\n")
        patches = template_fill.fill(tex, "# H2O & CO2: 100% Efficient\nAuthor: A_B\n\n"
                                            "## Abstract\nCost is $5 & 100%.\n", {})
        filled = open(tex, encoding="utf-8").read()
        check(len(patches) == 3 and r"H2O \& CO2: 100\% Efficient" in filled and r"A\_B" in filled
              and r"\$5 \& 100\%" in filled, "template metadata escaped", filled)

        generated = texgen.generate(os.path.join(root, "binary.pdf"), root, [],
                                    text_override="# Real Title\n\n## Abstract\nReal text with 100%.\n")
        generated_text = open(generated, encoding="utf-8").read()
        check("Real Title" in generated_text and r"100\%" in generated_text and "%PDF" not in generated_text,
              "PDF fallback uses extracted text")

        multi = os.path.join(root, "multi")
        _write(os.path.join(multi, "main.tex"), MAIN)
        _write(os.path.join(multi, "chapters", "results.tex"), r"Loss \label{eq:loss}")
        _write(os.path.join(multi, "bib", "refs.bib"),
               "@article{smith2020,title={T},author={A},year={2020}}")
        pdf = os.path.join(multi, "main.pdf")
        _pdf(pdf)
        vr = verify.check(multi, "main.tex", [], pdf, 1, "", [], "test")
        check(not vr["missing_refs"] and not vr["missing_cites"] and vr["status"] == "success",
              "multi-file refs and nested bib resolve", json.dumps(vr["failed"], ensure_ascii=False))

        bbl = os.path.join(root, "bbl")
        _write(os.path.join(bbl, "main.tex"),
               "\\documentclass{article}\n\\begin{document}\nX \\cite{smith2020}.\n"
               "\\begin{thebibliography}{1}\\bibitem{smith2020} Smith.\\end{thebibliography}\n\\end{document}\n")
        _pdf(os.path.join(bbl, "main.pdf"))
        vr = verify.check(bbl, "main.tex", [], os.path.join(bbl, "main.pdf"), 1, "", [], "test")
        check(not vr["missing_cites"], "thebibliography resolves citation")

        comments = os.path.join(root, "comments")
        _write(os.path.join(comments, "main.tex"),
               "\\documentclass{article}\n\\begin{document}\nSee \\ref{eq:missing}.\n"
               "% \\label{eq:missing}\n% \\cite{notreal}\n\\end{document}\n")
        _pdf(os.path.join(comments, "main.pdf"))
        vr = verify.check(comments, "main.tex", [], os.path.join(comments, "main.pdf"), 1, "", [], "test")
        check(vr["missing_refs"] == ["eq:missing"] and not vr["missing_cites"],
              "comment-aware reference and citation checks")

        graphics = os.path.join(root, "graphics")
        _write(os.path.join(graphics, "main.tex"),
               "\\documentclass{article}\n\\begin{document}\n\\includegraphics{figures/a.pdf}\n\\end{document}\n")
        _write(os.path.join(graphics, "other", "a.pdf"), "unrelated")
        _pdf(os.path.join(graphics, "main.pdf"))
        vr = verify.check(graphics, "main.tex", [], os.path.join(graphics, "main.pdf"), 1, "", [], "test")
        check(vr["missing_figures"] == ["figures/a.pdf"], "wrong basename fallback rejected")

        incomplete = os.path.join(root, "incomplete")
        _write(os.path.join(incomplete, "main.tex"),
               "\\documentclass{article}\n\\begin{document}\n\\maketitle\nNo table.\n\\end{document}\n")
        _pdf(os.path.join(incomplete, "main.pdf"))
        vr = verify.check(incomplete, "main.tex", [], os.path.join(incomplete, "main.pdf"), 1,
                          "Add a table", [], "test")
        check(vr["status"] == "partial" and "task_table" in vr["failed"] and "title" in vr["failed"],
              "task and template failures cannot report success")

        _write(os.path.join(incomplete, "main.tex"),
               "\\documentclass{newjournal}\n\\title{}\n\\author{Your Name}\n"
               "\\begin{document}\n\\maketitle\nText.\n\\end{document}\n")
        vr = verify.check(incomplete, "main.tex", [], os.path.join(incomplete, "main.pdf"), 1, "", [], "test")
        check("title" in vr["failed"] and "author" in vr["failed"] and "class_file" not in vr["failed"],
              "empty metadata fails but compiled distribution class passes", json.dumps(vr["failed"]))

        discovery = os.path.join(root, "discovery")
        _write(os.path.join(discovery, "main.tex"),
               "% \\documentclass{article}\n% \\begin{document}\n% archived\n% \\end{document}\n")
        _write(os.path.join(discovery, "real.tex"),
               "\\documentclass{article}\n\\begin{document}\nReal.\n\\end{document}\n")
        data = project.load(discovery, {"case_id": "d"})
        check(data["main"] and data["main"]["rel"] == "real.tex", "commented main not selected")

        contract_in = os.path.join(root, "contract-input")
        _write(os.path.join(contract_in, "main.tex"),
               "\\documentclass{article}\n\\begin{document}\nText.\n\\end{document}\n")
        _write(os.path.join(contract_in, "case.json"), json.dumps({
            "case_id": "contract", "output_contract": {"answer": "main answer",
                                                        "source_mapping": "fact sources"}}))
        with mock.patch("pl.compile.find_engines", return_value=[]):
            rr = latex.run(os.path.join(contract_in, "case.json"), contract_in,
                           os.path.join(root, "contract-work"), os.path.join(root, "contract-out"))
        check(rr["answer"]["tex"] == "project/main.tex" and isinstance(rr["source_mapping"]["sources"], list)
              and rr["answer"] != rr["checks"] and "pdf" not in rr["evidence"] and "pdf" not in rr["formats"]
              and rr["generated"] is False,
              "contract fields and absent-file evidence are truthful")

        empty_in = os.path.join(root, "empty-input")
        os.makedirs(empty_in, exist_ok=True)
        _write(os.path.join(empty_in, "case.json"), json.dumps({"case_id": "empty"}))
        with mock.patch("pl.compile.find_engines", return_value=[]):
            empty_result = latex.run(os.path.join(empty_in, "case.json"), empty_in,
                                     os.path.join(root, "empty-work"), os.path.join(root, "empty-out"))
        check(empty_result["status"] == "blocked" and empty_result["tex_source"] == ""
              and "tex" not in empty_result["formats"] and empty_result["pdf_path"] == "",
              "no-input result names no nonexistent source or PDF")

        seq_in = os.path.join(root, "sequence-input")
        _write(os.path.join(seq_in, "main.tex"), "\\documentclass{article}\n\\begin{document}\nText.\n\\end{document}\n")
        _write(os.path.join(seq_in, "case.json"), json.dumps({"case_id": "sequence"}))
        commands = [r"\eqref", r"\toprule", r"\SI", r"\textcolor"]
        calls = {"n": 0}
        shared_log = os.path.join(root, "shared-main.log")

        def fake_build(*args, **kwargs):
            idx = calls["n"]
            calls["n"] += 1
            diags = []
            log_text = ""
            if idx < len(commands):
                cmd = commands[idx]
                log_text = f"main.tex:3: Undefined control sequence.\nl.3 {cmd}\n"
            _write(shared_log, f"unique attempt {idx + 1}\n" + log_text)
            return {"ok": False, "returncode": 1, "engine": {"name": "fake", "path": "fake"},
                    "cmd": ["fake"], "stdout": "", "stderr": "", "seconds": 0.1,
                    "timeout": False, "pdf_path": "", "log_path": shared_log, "log_text": log_text,
                    "runs": []}

        with mock.patch("pl.compile.find_engines", return_value=[{"name": "fake", "path": "fake"}]), \
                mock.patch("pl.compile.build_once", side_effect=fake_build):
            rr = latex.run(os.path.join(seq_in, "case.json"), seq_in,
                           os.path.join(root, "sequence-work"), os.path.join(root, "sequence-out"))
        names = [p.get("package") for p in rr["changes"]]
        check(len(rr["compile_attempts"]) >= 5 and names == ["amsmath", "booktabs", "siunitx", "xcolor"],
              "four sequential package fixes all applied", json.dumps(names))
        log1 = open(os.path.join(root, "sequence-out", "build", "attempt-1.log"), encoding="utf-8").read()
        log2 = open(os.path.join(root, "sequence-out", "build", "attempt-2.log"), encoding="utf-8").read()
        check("unique attempt 1" in log1 and "unique attempt 2" in log2 and log1 != log2,
              "per-attempt logs are snapshotted before overwrite")

        problems = latex.check_output(os.path.join(root, "contract-out"))
        check(any("answer" in p for p in problems) is False and "result.json missing" not in problems,
              "output check handles contract result")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    if failures:
        print("STATIC SELFTEST FAILED: " + ", ".join(failures))
        return 1
    print("STATIC SELFTEST OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
