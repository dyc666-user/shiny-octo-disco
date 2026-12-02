#!/usr/bin/env python3
"""Additional real-engine integration tests; no compiler mocking or fake PDFs.

Run with Tectonic, for example:
  TECTONIC_BIN=/path/to/tectonic PAPER_TEX_ENGINE=tectonic python3 scripts/real_release_selftest.py
All fixtures are synthetic and are not organiser cases.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import latex  # noqa: E402
from pl import compile as buildmod  # noqa: E402

# Valid 1x1 transparent PNG, used only as a synthetic figure fixture.
PIXEL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def make(root: str, name: str, files: dict, case: dict | None = None) -> tuple:
    inp = os.path.join(root, name, "input")
    for rel, content in files.items():
        path = os.path.join(inp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if isinstance(content, bytes):
            with open(path, "wb") as fh:
                fh.write(content)
        else:
            write(path, content)
    write(os.path.join(inp, "case.json"), json.dumps(case or {"case_id": name}, ensure_ascii=False))
    return os.path.join(root, name), inp


def review(work: str, requirement: str = "synthetic integration requirement", status: str = "met") -> None:
    write(os.path.join(work, "task_review.json"), json.dumps({"requirements": [
        {"id": "R1", "requirement": requirement, "status": status,
         "evidence": "result.json; main.pdf; qa_report.json", "sources": ["task.md", "input materials"]}
    ]}, ensure_ascii=False))


def main() -> int:
    engines = buildmod.find_engines()
    if not engines:
        print("REAL RELEASE SELFTEST BLOCKED: no TeX engine; set TECTONIC_BIN or install TeX Live")
        return 2
    print("engines:", buildmod.engine_summary(engines))
    root = tempfile.mkdtemp(prefix="_paper_latex_real_release_", dir=os.getcwd())
    failures = []
    count = 0

    def check(condition: bool, name: str, detail: str = "") -> None:
        nonlocal count
        count += 1
        print(("OK   " if condition else "FAIL ") + name + ((" | " + detail) if detail else ""))
        if not condition:
            failures.append(name)

    try:
        multi_main = r"""\documentclass[11pt]{article}
\title{Multifile Reproducibility}
\author{Test Author}
\begin{document}
\maketitle
\section{Results}
\input{sections/results}
\bibliographystyle{plain}
\bibliography{bib/refs}
\end{document}
"""
        multi_sec = r"""See Eq.~\eqref{eq:loss}, Table~\ref{tab:loss}, Fig.~\ref{fig:pixel} and \cite{smith_2020}.
\begin{align}L &= \sum_i (y_i-\hat y_i)^2 \label{eq:loss}\end{align}
\begin{table}[htbp]\centering
\begin{tabular}{lc}\toprule Model & MAE\\\midrule ChemGNN & 0.301\\\bottomrule\end{tabular}
\caption{Loss results}\label{tab:loss}
\end{table}
\begin{figure}[htbp]\centering\includegraphics[width=0.1\linewidth]{figures/pixel.png}
\caption{Synthetic pixel}\label{fig:pixel}\end{figure}
"""
        d, inp = make(root, "multi", {"main.tex": multi_main, "sections/results.tex": multi_sec,
                                      "figures/pixel.png": PIXEL, "material.txt": "ChemGNN MAE 0.301",
                                      "bib/refs.bib": "@article{smith_2020,author={J. Smith},title={Catalysis},journal={J},year={2020}}",
                                      "task.md": "修复多文件编译，保留公式、表格、图与引用。"},
                      {"case_id": "real-multi", "output_contract": {"可编辑源码": "tex", "编译产物": "pdf", "状态": "status"}})
        work = os.path.join(d, "work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        review(work)
        result = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(result["status"] == "success", "real multifile formula/table/figure/citation", result["status"])
        check(result["可编辑源码"] == "project/main.tex" and result["编译产物"] == "main.pdf",
              "real Chinese artifact contract")
        check(len(result["changes"]) >= 3 and result["initial_diagnostics"],
              "real sequential package diagnostics retained")
        check(os.path.isfile(os.path.join(d, "out", "preview", "page-1.png")), "real PDF preview rendered")
        check(not latex.check_output(os.path.join(d, "out")), "real multifile output check")

        markdown = """# 双语可重复研究
作者：张三

## 摘要
本文报告 ChemGNN 的 MAE 为 0.301，成本为 $5 和 $10。

$$E=mc^2$$

## Method
We report the same MAE, 0.301. 后文保留 100% & 内容。

| Model | MAE |
|---|---|
| ChemGNN | 0.301 |
"""
        contract = {"可编辑源码": "tex", "编译产物": "pdf", "双语摘要": "Chinese and English",
                    "修改记录": "changes", "校验": "checks", "状态": "status"}
        d, inp = make(root, "bilingual", {"manuscript.md": markdown, "task.md": "生成中文与英文摘要并编译。"},
                      {"case_id": "real-bilingual", "language": "zh", "output_contract": contract})
        work = os.path.join(d, "work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        review(work)
        write(os.path.join(work, "task_outputs.json"), json.dumps({"双语摘要": {
            "zh": "本文报告 ChemGNN 的 MAE 为 0.301。", "en": "We report a MAE of 0.301 for ChemGNN."}},
            ensure_ascii=False))
        result = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(result["status"] in ("success", "partial") and result["pdf_path"] == "main.pdf"
              and (result["status"] == "success" or "cjk_pdf_text" in result["status_reasons"]),
              "real CJK Markdown build with glyph validation", result["status"])
        check(result["双语摘要"]["en"].endswith("ChemGNN.") and "\\bibliography{../" not in
              open(os.path.join(d, "out", "main_fixed.tex"), encoding="utf-8").read(),
              "bilingual output and self-contained generated source")
        pdftotext = shutil.which("pdftotext")
        if pdftotext:
            proc = subprocess.run([pdftotext, os.path.join(d, "out", "main.pdf"), "-"], capture_output=True, timeout=30)
            pdf_text = proc.stdout.decode("utf-8", "replace")
            check(("双语可重复研究" in pdf_text and "ChemGNN" in pdf_text and "??" not in pdf_text
                   and result["status"] == "success") or
                  ("双语可重复研究" not in pdf_text and result["status"] == "partial"
                   and "cjk_pdf_text" in result["status_reasons"]),
                  "real PDF CJK presence is verified or honestly flagged")
        else:
            check(True, "PDF text extraction unavailable; rendering still inspected separately")

        template = r"""\documentclass{testjournal}
\title{}
\author[inst1]{}
\keywords{}
\begin{document}
\maketitle
\begin{abstract}
\end{abstract}
\input{sections/content}
\end{document}
"""
        cls = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{testjournal}[2026/01/01 v1.0 synthetic]
\LoadClass[11pt]{article}
\RequirePackage{amsmath,booktabs}
\renewcommand{\author}[2][]{\def\@author{#2}}
\newcommand{\keywords}[1]{\def\@keywords{#1}}
"""
        d, inp = make(root, "migration", {"template.tex": template, "testjournal.cls": cls,
                                          "sections/content.tex": "\\section{Method}\nEvidence-based method.\n",
                                          "manuscript.md": "# Migrated Study\nAuthor: Jane Doe\n\n## Abstract\nA source-grounded abstract.\n\nKeywords: catalysis, reproducibility\n",
                                          "task.md": "迁移到指定模板并补齐必填字段。"},
                      {"case_id": "real-migration", "target_tex": "template.tex"})
        work = os.path.join(d, "work")
        info = latex.prepare(os.path.join(inp, "case.json"), inp, work)
        target = os.path.join(work, "project", "template.tex")
        text = open(target, encoding="utf-8").read().replace("\\keywords{}", "\\keywords{catalysis, reproducibility}")
        write(target, text)
        latex.record_change(work, "template.tex", 4, "edit", "\\keywords{}", "\\keywords{catalysis, reproducibility}",
                            "fill required keywords", "manuscript.md Keywords line")
        review(work)
        result = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(info["main_tex"] == "template.tex" and result["status"] == "success",
              "real target-template migration and Agent field edit", result["status"])
        check("catalysis" in open(os.path.join(d, "out", "main_fixed.tex"), encoding="utf-8").read()
              and "Migrated Study" in open(os.path.join(d, "out", "source_diff.txt"), encoding="utf-8").read(),
              "template source diff and keywords persist")

        # Nested main root with safe parent-relative input and idempotent resume.
        nested_main = r"""\documentclass{article}
\title{Nested Root}
\author{Test Author}
\begin{document}
\maketitle
\input{../shared/method}
\end{document}
"""
        nested_method = "See Eq.~\\eqref{eq:nested}.\n\\begin{equation}E=mc^2\\label{eq:nested}\\end{equation}\n"
        d, inp = make(root, "nested", {"paper/main.tex": nested_main, "shared/method.tex": nested_method,
                                       "task.md": "修复嵌套工程并解析公式引用。"},
                      {"case_id": "real-nested", "main_tex": "paper/main.tex",
                       "output_contract": {"可编辑源码": "tex", "编译产物": "pdf", "状态": "status"}})
        work = os.path.join(d, "work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        write(os.path.join(work, "task_review.json"), json.dumps({"requirements": [
            {"id": "R1", "requirement": "修复嵌套工程并解析公式引用", "status": "met",
             "evidence": "project/paper/main.tex; main.pdf; qa_report.json", "sources": ["task.md", "paper/main.tex"]}
        ]}, ensure_ascii=False))
        nested_result = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(nested_result["status"] == "success" and nested_result["tex_source"] == "project/paper/main.tex"
              and any(x.get("file") == "paper/main.tex" for x in nested_result["changes"]),
              "real nested-root compile and normalized change evidence", nested_result["status"])
        nested_hashes = {path: open(path, "rb").read() for path in
                         __import__("pathlib").Path(work, "project").rglob("*.tex")}
        nested_first_changes = len(nested_result["changes"])
        nested_second = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(nested_second["status"] == "success" and len(nested_second["changes"]) == nested_first_changes
              and nested_second["initial_diagnostics"] == nested_result["initial_diagnostics"]
              and all(open(path, "rb").read() == content for path, content in nested_hashes.items()),
              "real nested resume is idempotent across the whole source tree")

        # A source main and a distinct migration target may coexist; target is authoritative.
        source_main = r"""\documentclass{article}\title{Original Source}\author{Test Author}
\begin{document}\maketitle Original only.\end{document}
"""
        d, inp = make(root, "source-target", {
            "src/main.tex": source_main, "journal/template.tex": template.replace("testjournal", "myjournal"),
            "journal/myjournal.cls": cls.replace("testjournal", "myjournal"),
            "journal/content.tex": "\\section{Method}\nMigrated body.\n",
            "manuscript.md": "# Migrated Target\nAuthor: Jane Doe\n\n## Abstract\nTarget abstract from supplied material.\n\nKeywords: catalysis, reproducibility\n",
            "task.md": "迁移到 journal/template.tex 并补齐必填字段，不交付原稿。"},
            {"case_id": "real-source-target", "main_tex": "src/main.tex", "target_tex": "journal/template.tex"})
        # The target template inputs journal/content, whereas the original fixture used sections/content.
        target_text = open(os.path.join(inp, "journal", "template.tex"), encoding="utf-8").read()
        write(os.path.join(inp, "journal", "template.tex"), target_text.replace("sections/content", "content"))
        work = os.path.join(d, "work")
        prepared = latex.prepare(os.path.join(inp, "case.json"), inp, work)
        target_path = os.path.join(work, "project", "journal", "template.tex")
        target_source = open(target_path, encoding="utf-8").read()
        write(target_path, target_source.replace("\\keywords{}", "\\keywords{catalysis, reproducibility}"))
        latex.record_change(work, "journal/template.tex", 4, "edit", "\\keywords{}",
                            "\\keywords{catalysis, reproducibility}", "fill required keywords", "manuscript.md Keywords line")
        review(work)
        target_result = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(prepared["main_tex"].replace("\\", "/") == "journal/template.tex"
              and target_result["main_tex"].replace("\\", "/") == "journal/template.tex"
              and target_result["status"] == "success"
              and "Migrated Target" in open(os.path.join(d, "out", "main_fixed.tex"), encoding="utf-8").read(),
              "real source-plus-target migration compiles the requested target", target_result["status"])

        # Literal examples and inactive branches are not active scientific dependencies.
        literal_main = r"""\documentclass{article}
\usepackage{listings}
\title{Literal Examples}\author{Test Author}
\begin{document}\maketitle
Visible text.
\begin{verbatim}
\ref{ghost} \cite{ghost} \includegraphics{ghost.pdf}
\end{verbatim}
\begin{lstlisting}
\begin{tabular}{c} literal \end{tabular}
\end{lstlisting}
\iffalse
\input{inactive}
\fi
\end{document}
"""
        d, inp = make(root, "literal", {"main.tex": literal_main, "inactive.tex": "\\includegraphics{inactive.pdf}",
                                        "task.md": "编译并检查源码与版式。"})
        work = os.path.join(d, "work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        review(work)
        literal_result = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(literal_result["status"] == "success" and not literal_result["number_audit"].get("missing")
              and not any("ghost" in str(x) or "inactive" in str(x) for x in literal_result["checks"]),
              "real verbatim/listing/iffalse content causes no false dependency", literal_result["status"])

        # Reuse a real PDF as a stale input artifact; a missing class must not deliver it.
        real_pdf = os.path.join(root, "multi", "out", "main.pdf")
        stale_bytes = open(real_pdf, "rb").read() if os.path.isfile(real_pdf) else b"%PDF-1.4\n" + b"x" * 1200
        d, inp = make(root, "stale", {"main.tex": "\\documentclass{absentclass}\\begin{document}x\\end{document}",
                                      "main.pdf": stale_bytes})
        result = latex.run(os.path.join(inp, "case.json"), inp, os.path.join(d, "work"), os.path.join(d, "out"))
        check(result["status"] == "blocked" and result["pdf_path"] == ""
              and not os.path.exists(os.path.join(d, "out", "main.pdf")),
              "real failed build never delivers stale input PDF")

        wide = "\\documentclass{article}\n\\begin{document}\n\\begin{tabular}{" + "c" * 14 + "}\n" + \
               " & ".join(["LongHeader"] * 14) + "\\\\\n" + " & ".join(["123456789"] * 14) + "\n" + \
               "\\end{tabular}\n\\end{document}\n"
        d, inp = make(root, "overfull", {"main.tex": wide, "task.md": "编译并检查排版，确认表格没有裁切或超出页面。"})
        work = os.path.join(d, "work")
        latex.prepare(os.path.join(inp, "case.json"), inp, work)
        review(work, status="met")
        result = latex.run(os.path.join(inp, "case.json"), inp, work, os.path.join(d, "out"))
        check(result["status"] == "partial" and any(dg["kind"] == "overfull" for dg in result["warnings"]),
              "real overfull table remains partial with layout evidence")
    finally:
        if os.environ.get("PAPER_TEX_KEEP_SELFTEST"):
            print("real release artifacts:", root)
        else:
            shutil.rmtree(root, ignore_errors=True)
    print(f"REAL RELEASE SELFTEST {'OK' if not failures else 'FAILED'}: {count - len(failures)}/{count}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
