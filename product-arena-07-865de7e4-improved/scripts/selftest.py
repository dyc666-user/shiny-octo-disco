#!/usr/bin/env python3
"""Compile-level self-test for paper-latex. Prints SELFTEST OK on success."""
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
from pl.compile import pdf_pages  # noqa: E402

BROKEN = r"""\documentclass[11pt]{article}
\usepackage{graphicx}
\title{A Reproducible Study}
\author{Test Author}
\begin{document}
\maketitle
\section{Introduction}
Catalysis is important \cite{smith2020}. See Table~\ref{tab:r} and Eq.~\eqref{eq:m}.
\section{Method}
\begin{align}
E &= f(x) \label{eq:m}
\end{align}
\begin{table}[htbp]\centering
\begin{tabular}{lcc}
\toprule
Model & MAE & R2\\
\midrule
A & 0.301 & 0.874\\
\bottomrule
\end{tabular}
\caption{Results}\label{tab:r}
\end{table}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""

BIB = """@article{smith2020,author={J. Smith},title={Catalysis},journal={J},year={2020}}
"""

WARNING = r"""\documentclass{article}
\begin{document}
\section{Results}
As shown in \cite{known2020,missing2021}, the model works.
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""

TEMPLATE = r"""\documentclass{myjournal}
\title{Template Submission}
\author{B. Author}
\begin{document}
\maketitle
\begin{abstract}An abstract.\end{abstract}
\section{Introduction}
Text \cite{ref1}.
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""

CLS = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{myjournal}[2026/01/01 v1.0 test]
\LoadClass[11pt]{article}
\RequirePackage{booktabs}
\RequirePackage{amsmath}
"""

ZH = r"""\documentclass[UTF8]{ctexart}
\title{中文测试}
\author{张三}
\begin{document}
\maketitle
\section{引言}
中文测试：公式 $E=mc^2$，表格见表~\ref{tab:x}。
\begin{table}[h]\centering
\begin{tabular}{lc}\toprule 模型 & MAE\\\midrule A & 0.3\\\bottomrule\end{tabular}
\caption{结果}\label{tab:x}
\end{table}
\end{document}
"""

MD = """# Graph Models for Adsorption

Author: Test Author

## Abstract

We predict adsorption energies with a graph model.

## Introduction

Catalysis is important [@smith2020].

## Method

The loss is $L = \\sum_i (y_i - \\hat y_i)^2$.

| Model | MAE |
|---|---|
| ChemGNN | 0.301 |
| GCN | 0.355 |
"""

EMPTY_TEMPLATE = r"""\documentclass{article}
\title{}
\author{}
\begin{document}
\maketitle
\begin{abstract}
\end{abstract}
\section{Introduction}
Text.
\end{document}
"""


def make(root: str, name: str, files: dict, case: dict) -> tuple:
    d = os.path.join(root, name)
    inp = os.path.join(d, "input")
    os.makedirs(inp, exist_ok=True)
    for fname, text in files.items():
        open(os.path.join(inp, fname), "w", encoding="utf-8").write(text)
    json.dump(case, open(os.path.join(inp, "case.json"), "w", encoding="utf-8"))
    return d, inp


def run_case(d: str, inp: str) -> dict:
    return latex.run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"),
                     os.path.join(d, "out"))


def main() -> int:
    root = os.path.join(os.getcwd(), "_paper_latex_selftest")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root, exist_ok=True)
    engines = buildmod.find_engines()
    print("engines:", buildmod.engine_summary(engines))
    ok = True

    def check(cond: bool, label: str, detail: str = "") -> None:
        nonlocal ok
        print(("OK   " if cond else "FAIL ") + label + ((" | " + detail) if detail else ""))
        ok = ok and cond

    try:
        d, inp = make(root, "broken", {"main.tex": BROKEN, "refs.bib": BIB,
                                       "task.md": "Fix compile errors; table, equation and citation must render."},
                      {"case_id": "broken", "language": "en"})
        work = os.path.join(d, "work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        with open(os.path.join(work, "task_review.json"), "w", encoding="utf-8") as fh:
            json.dump({"requirements": [{"id": "R1", "requirement": "Compile with table, equation and citation",
                                          "status": "met", "evidence": "main.pdf; qa_report.json",
                                          "sources": ["main.tex", "refs.bib", "task.md"]}]}, fh)
        r = run_case(d, inp)
        check(r["status"] == "success", "broken status", r["status"])
        check(r["pdf_pages"] >= 1, "broken pdf pages", str(r["pdf_pages"]))
        check(len(r["changes"]) >= 2, "broken patches", str(len(r["changes"])))
        check(any(x["kind"] == "undefined_command" and x.get("command") for x in r.get("initial_diagnostics", [])),
              "initial diagnostic has command/line")

        d, inp = make(root, "warning", {"main.tex": WARNING, "refs.bib": BIB},
                      {"case_id": "warning", "language": "en"})
        r = run_case(d, inp)
        check(r["status"] == "partial", "missing citation partial", r["status"])
        check(any(c["name"] == "citations" and not c["ok"] for c in r["checks"]),
              "missing citation recorded")

        d, inp = make(root, "missing-class", {"main.tex": "\\documentclass{missingjournal}\\begin{document}x\\end{document}"},
                      {"case_id": "missing-class", "language": "en"})
        r = run_case(d, inp)
        check(r["status"] == "blocked", "missing class blocked", r["status"])
        check(any(x["kind"] in ("missing_class", "latex_error") for x in r["diagnostics"]),
              "missing class diagnostic", str([x["kind"] for x in r["diagnostics"]]))

        d, inp = make(root, "template", {"main.tex": TEMPLATE, "myjournal.cls": CLS,
                                         "refs.bib": "@article{ref1,author={B. Author},title={Ref},journal={J},year={2021}}"},
                      {"case_id": "template", "language": "en"})
        r = run_case(d, inp)
        check(r["status"] == "success", "custom class status", r["status"])
        check(any(c["name"] == "class_file" and c["ok"] for c in r["checks"]), "local class found")

        d, inp = make(root, "template-empty", {"main.tex": EMPTY_TEMPLATE,
                                               "manuscript.md": "# A Study\n\nAuthor: Jane Doe\n\n## Abstract\n\nA reproducible abstract."},
                      {"case_id": "template-empty", "language": "en"})
        r = run_case(d, inp)
        check(r["status"] == "success", "template fill status", r["status"])
        check(len([p for p in r["changes"] if p["action"] == "fill_template"]) >= 3, "template fields filled")

        d, inp = make(root, "zh", {"main.tex": ZH}, {"case_id": "zh", "language": "zh"})
        r = run_case(d, inp)
        check(r["status"] == "success" or (r["status"] == "partial" and "cjk_pdf_text" in r["status_reasons"]),
              "Chinese build succeeds or missing PDF glyphs are detected", r["status"])

        d, inp = make(root, "markdown", {"manuscript.md": MD, "refs.bib": BIB},
                      {"case_id": "markdown", "language": "en"})
        r = run_case(d, inp)
        check(r["status"] == "success", "markdown generated status", r["status"])
        check(os.path.isfile(os.path.join(d, "out", "main_fixed.tex")), "generated tex exists")

        # deterministic source after two runs
        d = os.path.join(root, "broken")
        first = open(os.path.join(d, "out", "main_fixed.tex"), "rb").read()
        run_case(d, os.path.join(d, "input"))
        second = open(os.path.join(d, "out", "main_fixed.tex"), "rb").read()
        check(first == second, "source idempotent")

        # no engine
        d, inp = make(root, "no-engine", {"main.tex": BROKEN, "refs.bib": BIB},
                      {"case_id": "no-engine", "language": "en"})
        with mock.patch.object(latex.buildmod, "find_engines", return_value=[]):
            r = run_case(d, inp)
        check(r["status"] == "blocked" and any(x["kind"] == "no_engine" for x in r["diagnostics"]),
              "no engine blocked")

        print("SELFTEST OK" if ok else "SELFTEST FAILED")
        return 0 if ok else 1
    finally:
        if os.environ.get("PAPER_TEX_KEEP_SELFTEST"):
            print("selftest artifacts:", root)
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
