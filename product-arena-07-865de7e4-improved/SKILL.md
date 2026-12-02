---
name: paper-latex
description: Complete source-grounded LaTeX writing/editing, template migration and compile repair; verify formulas, tables, citations, required fields and layout; deliver an editable project with fresh PDF, previews, diagnostics, source diffs and fact-level change evidence. Use for LaTeX 写作、编译、模板适配、报错修复、公式/表格/引用/版式核对、双语/结构化写作、可重复构建. Do not use for ordinary prose polishing with no LaTeX/structured artifact requirement.
---

# paper-latex

Complete the **actual task in `task.md`**, not merely a compilation. The supplied material is the
only truth source. Deliver maintainable `.tex`, a freshly compiled PDF when an engine is available,
and evidence that lets another person reproduce and audit every substantive change.

## Operating sequence

The evaluator installs this Skill at `/skills/weekly-skill`. Use absolute script paths, never modify
`/input`, keep work in `/app/work`, and deliver to `/app/output`.

### 1. Discover once and prepare a persistent editable copy

```bash
python3 /skills/weekly-skill/scripts/latex.py doctor
python3 /skills/weekly-skill/scripts/latex.py prepare --case /input/case.json --input /input --work /app/work
```

Read `case.json`, `task.md`, the selected main file, reachable subfiles, template/class/style,
bibliographies and research material in batches. `case.main_tex`/`tex_file` selects the original main file;
`target_tex`/`template_tex` selects an explicit migration target and takes precedence when both are present.
A missing explicit root/target is a blocker, never a reason to compile another manuscript. If several candidates remain,
choose from the task's target rather than filename alone. PDF text contains `[PDF page N]` markers;
use those page locators in evidence. Use OCR for an image-only PDF, or report the extraction limit.

`prepare` registers an input fingerprint and immutable source snapshots. Reuse the **same**
`/app/work` for every later run. A different case/input fingerprint is rejected to prevent
cross-case contamination. Input/work/output separation is checked after resolving filesystem aliases.
An output owner marker preserves attempt logs only for the same case/input; reusing the directory for a
different case purges previous logs, previews and task evidence. Each run stages the current editable
project before compilation; an interrupted/failed rerun must not leave a stale PDF or delete the
current source deliverable.

### 2. Convert the task into a requirement/evidence matrix before editing

Create `/app/work/task_review.json` with one entry for **every** requested action, required template
field and `output_contract` field:

```json
{"requirements": [
  {"id": "R1", "requirement": "Rewrite the methods section in Chinese",
   "status": "met", "evidence": "project/main.tex:18-42",
   "sources": ["material.pdf page 4", "task.md:Requirement 2"]},
  {"id": "R2", "requirement": "Resolve citation keys", "status": "met",
   "evidence": "build/main.log; qa_report.json:citations", "sources": ["refs.bib"]}
]}
```

Use `met`, `partial`, `blocked`, or `not_applicable`; `met` requires concrete output evidence. Do not
mark an item met merely because a similar command exists. Explicit source filenames must exist, and
TeX line ranges/PDF page locators must be within the referenced artifact. Preserve this file when
requirements are incomplete. The verifier rejects `success` if this review is absent, incomplete or
has invalid source locators when `task.md` exists.

### 3. Perform the requested writing and minimal evidence-backed repairs

Edit only `/app/work/project`. Cover generation, rewriting, proofreading, bilingual/structured content,
template migration, formula/table/citation corrections and required metadata as requested.

- **Facts and numbers:** transcribe only supplied facts. Record exact file/page/line/row/BibTeX-entry
  locations. Conflicts and missing values remain named questions; never invent scientific content.
- **Formulas:** preserve symbols, signs, indices, units and intended numbering. Use `amsmath`
  environments and resolve `\ref/\eqref` links. A compilable but materially wrong formula is a failure.
- **Tables:** preserve each value and its row/column meaning. Use the template's table machinery;
  `booktabs`, `tabularx`, `longtable` or `threeparttable` where appropriate. Do not hide overflow by
  deleting digits, reducing content or indiscriminate `\resizebox`.
- **Citations:** map every key to a declared `.bib`, `.bbl` or `\bibitem`. Add bibliographic metadata
  only from supplied references. Run BibTeX/Biber and enough TeX passes to remove final warnings.
- **Templates:** retain the required class/options and supplied local files. Fill title, authors,
  affiliations, abstract, keywords and other mandatory fields from material. Never replace a missing
  custom class with `article`; report `missing_class` instead.
- **Bilingual output:** keep numbers, technical terms and claims consistent across languages. Return
  both language strings in the exact fields requested by the case.

Record every substantive content edit immediately (one ledger entry per logical edit, not per compile):

```bash
python3 /skills/weekly-skill/scripts/latex.py record \
  --work /app/work --file sections/method.tex --line 12 --action edit \
  --before "old text" --after "new text" \
  --reason "correct the loss expression" --source "material.pdf page 3, Eq. 2"
```

For case-specific fields such as bilingual abstracts, structured claims or fact-source maps, write
**actual runtime content** to `/app/work/task_outputs.json` using the exact original
`output_contract` key, for example `{"双语摘要": {"zh": "…", "en": "…"}}`. Do not submit
prewritten official-case answers. Empty strings, empty objects, or incomplete bilingual/structured values
force `partial`. Agent values cannot override verified identity/status, source/PDF paths, measured page
count, selected engine/version, diagnostics, change ledger, run history or other build evidence.
Compound scientific fields never inherit operational status/summary values through fuzzy name matches.
Unknown fields are otherwise left empty and force `partial`, never filled with a generic artifact or
status sentence.

### 4. Compile, diagnose and repair in a bounded closed loop

```bash
python3 /skills/weekly-skill/scripts/latex.py run --case /input/case.json --input /input --work /app/work --out /app/output
```

The command preserves Agent edits, merges the change ledger, compiles, snapshots each attempt log,
applies only log-proven package fixes, verifies and writes a complete result. It does **not** reset the
project from `/input` on resume. If status is `partial`/`blocked`, read `result.json`, `diagnostics.json`,
`build_report.md` and the relevant exact source lines; make an evidenced edit, `record` it, then rerun
with the same work directory.

Automatic fixes are restricted to known packages for an identified undefined command/environment
(`\eqref`→`amsmath`, `\toprule`→`booktabs`, `\cref`→`cleveref`, `align`→`amsmath`, etc.). Missing
`.sty` means install/provide the file, not insert another copy of the dependency. Math syntax, column
counts, citation keys, figure paths and fonts require source/log evidence and Agent review.

The script uses a 780-second total budget (`PAPER_TEX_TOTAL_BUDGET`), a 600-second build sub-budget
(`PAPER_TEX_BUILD_BUDGET`) and 120-second per-process limit (`PAPER_TEX_TIMEOUT`), stops dependent runs
after failure/timeout, and performs at most five repair attempts. The Agent should batch reads/edits, target at most three manual repair
rounds and 12–16 model requests, and finish verification before 780 seconds. Save honest outputs early;
do not spend the entire budget error by error.

### 5. Verify content, rendering and contract before returning

```bash
python3 /skills/weekly-skill/scripts/latex.py check --out /app/output
```

Inspect the final `.tex`, `result.json`, `qa_report.json`, `build_report.md`, `source_diff.txt`,
`build_manifest.json`, and the rendered `preview/page-*.png`. Compare every task requirement with the
artifact, not just command presence. Check PDF text/glyphs, equation numbering, table clipping,
`??`/unresolved citations and template fields. For CJK text, all distinct active-source glyphs must be
found by extraction; otherwise inspect the preview and keep the result partial. Literal environments,
comments and `\iffalse` branches are not active dependencies. Update `task_review.json`, make any final
evidenced edit, and rerun until all checks pass or the remaining limitation is explicitly documented.

`check` validates canonical and original contract fields, artifact existence, fresh PDF/log paths,
preview paths, final compile return state, result/QA/run-history synchronization and success consistency.
It does not replace visual or scientific review.

## Engine selection and reproducibility

Discovery covers `latexmk`, XeLaTeX, LuaLaTeX, pdfLaTeX and Tectonic. `PAPER_TEX_ENGINE` overrides
selection, but an explicit `latexmk` wrapper still requires a discovered compatible direct backend.
CJK/`ctex`/`fontspec`/`xeCJK` in the active root, reachable sources or referenced local macros
selects XeLaTeX (`latexmk -pdfxe`) when that backend exists; Lua-specific sources select LuaLaTeX
(`-pdflua`). Plain documents never default to an undiscovered pdfLaTeX merely because latexmk exists.
Tectonic is the XeTeX-based fallback for CJK. An unavailable explicit/required engine is a
blocker, not a silent substitution. Direct engines distinguish BibTeX, BibLaTeX/Biber and
`biblatex[backend=bibtex]` (including a local class's `\RequirePackage`), accept valid supplied `.bbl`,
and run only the necessary reruns. Missing required bibliography tools and final Biber/rerun/
multiply-defined/unresolved-reference warnings prevent success. No engine produces `blocked/no_engine`,
never a fake PDF.

Before each attempt, only the selected main target's old `.pdf/.log` is removed; figure PDFs remain.
A supplied stale `main.pdf` is therefore never delivered as a new build. `build_manifest.json` records
actual engine/version, all commands, package versions found in the final log, input hashes, local
template hashes and delivered source hash. PDF bytes may contain timestamps; use source hashes, page
count and rendered previews for reproducibility review.

## Status semantics

| Status | Required meaning |
|---|---|
| `success` | Fresh readable PDF; no errors or unresolved final citation/reference warnings; all structural, active-source, task-review and contract checks pass |
| `partial` | A fresh PDF exists but a required task/template/reference/citation/figure/number/layout/contract check remains unresolved |
| `blocked` | No readable fresh PDF, no usable input, no engine, missing required class, or unrecoverable compile failure |

Overfull boxes always remain manual visual checks. They force `partial` when the task requests layout,
column-width or overflow correction. Empty but truthful PDF/source paths remain empty when unavailable.

## Deliverables

| Path | Content |
|---|---|
| `project/`, `main_fixed.tex` | complete editable project and convenient main-source copy |
| `main.pdf`, `preview/page-*.png` | fresh compiled PDF and up to two rendered pages when tools permit |
| `build/main.log`, `build/attempt-N.log` | actual final and per-attempt logs |
| `build/error.log` | bounded traceback with failure phase and exception type when an internal exception occurs |
| `diagnostics.json`, `initial_diagnostics.json` | final and first observed file/line/root-cause diagnostics |
| `changes.json`, `source_diff.txt` | sourced logical edits and unified diffs for every changed project text file |
| `task_review.json`, optional `task_outputs.json` | requirement/evidence matrix and exact case-specific outputs |
| `qa_report.json`, `build_report.md` | machine and human verification records |
| `build_manifest.json` | engine, commands, versions and hashes actually observed |
| `result.json` | `case_id`, honest status, all original `output_contract` keys, sources, uncertainties and changes |

## Failure handling

- Missing material and conflicting material are different: identify the exact missing item or both
  conflicting locators; do not silently choose a convenient value.
- Missing class/package/font/figure, permission failure, malformed JSON and timeout receive distinct
  diagnostics. The CLI writes a structured `blocked` result on invalid input when output is writable.
- `run` exits **0** after writing any complete `success`, `partial` or expected `blocked` result (including
  `no_engine`/`no_tex`); a blocked scientific task is not an executor crash. Invalid invocation and internal
  exceptions exit **2**. `check` exits **1** when delivered evidence is inconsistent or incomplete.
- Internal exceptions add `error.phase`, `error.exception_type`, diagnostic metadata and a bounded
  `build/error.log`; stderr carries the same structured type/phase. Do not replace this evidence with a
  generic `RuntimeError` message.
- A partial result must name its limits and retain all usable editable artifacts. Never fabricate a
  compile state, benchmark score, source, OCR result or scientific value.

## Self-tests and limits

```bash
python3 /skills/weekly-skill/scripts/static_selftest.py
python3 /skills/weekly-skill/scripts/release_selftest.py
python3 /skills/weekly-skill/scripts/deep_regression_selftest.py
python3 /skills/weekly-skill/scripts/selftest.py  # requires a real TeX engine
python3 /skills/weekly-skill/scripts/real_release_selftest.py  # additional real integration cases
```

Static/release suites use synthetic fixtures. The release suite replaces only the compiler boundary
for workflow tests and separately exercises real stale-file cleanup and process control; fake PDFs are
not evidence of TeX-distribution compatibility. `selftest.py` performs real compilation when an engine
exists. The local rubric-shaped estimate is not a platform score and no no-Skill gain is claimed.

See `references/WORKFLOW.md`, `ERRORS.md`, `SCHEMA.md`, `LIMITS.md` and `EXAMPLE.md` for focused detail.
