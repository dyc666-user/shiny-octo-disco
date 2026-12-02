# Workflow and implementation contract

## 1. Persistent editing model

`prepare` copies `/input` to `/app/work/project`, records case identity and a SHA-256 input fingerprint,
and snapshots all editable source types. Repeated `prepare`/`run` calls reuse the same project without
restoring original input over Agent edits. A changed fingerprint, missing snapshot, unregistered
nonempty project or cross-case reuse is rejected rather than risking contamination.

The Agent edits the work project and calls `record` for each logical content change. The ledger stores
file, line, before/after, reason and exact source locator. Exact duplicate records are ignored.
Automatic changes are retained in `changes.state.json`, so a later no-op compile does not erase the
history of earlier package repairs. `run_history.json` retains each execution summary.

Input, work and output must be separate, non-nested directories after resolving symlinks/junctions.
Unsafe paths are rejected before cleanup, and the exception handler never writes failure artifacts into
an unsafe input/output path. Output ownership is bound to case identity and input fingerprint: same-case
reruns retain prior attempt logs, while different-case reuse purges old logs, previews and task evidence.

## 2. Requirement and contract closure

Before editing, the Agent writes `/app/work/task_review.json` with every task requirement and original
`output_contract` field. Each item has an id, requirement, `met/partial/blocked/not_applicable` status,
evidence and sources. `met` without concrete evidence is not accepted as complete.

Case-specific scientific content is written to `/app/work/task_outputs.json` under exact contract keys.
Canonical identity, status, artifacts, measured pages, engine/version, diagnostics, run history and QA
remain script-owned and cannot be overridden by task outputs. Unknown scientific fields remain empty
and produce `partial`; generic artifacts or operational status/summary strings are not substituted for
bilingual abstracts, claims, conclusions or compound scientific result fields. Explicit task-review
source files must exist and declared TeX line/PDF page locators must be in range.

## 3. Discovery and active sources

Explicit `main_tex`/`tex_file` and `target_tex`/`template_tex` take precedence. Otherwise main scoring
uses active `\documentclass` and `document` structure, common filenames and size. Comments do not count.
`case.manuscript`/`manuscript_file` selects the source manuscript explicitly. Ambiguous automatic
selection is recorded as a warning.

Verification follows reachable `\input` (braced or primitive), `\include`, `\subfile`, `\import` and
`\subimport`. `\includeonly` is honored. Unused backup files cannot resolve active labels/citations and
cannot introduce irrelevant missing figures. Bibliography checks use declared `\bibliography` and
`\addbibresource` resources plus the selected main `.bbl`/`thebibliography`, not arbitrary orphan files.

Searchable PDFs are extracted with `pdftotext -layout` and page markers. Extraction has a deadline.
Image-only PDFs need OCR or an explicit limitation; binary PDF bytes are never decoded as manuscript text.

## 4. Bounded compilation

Engine syntax detection scans project classes/styles and grouped packages. CJK/fontspec/ctex/xeCJK
selects XeLaTeX or `latexmk -pdfxe`; Lua constructs select LuaLaTeX or `-pdflua`. Both automatic and
explicit latexmk selection require a discovered compatible direct backend; plain documents are never
forced through an undiscovered pdfLaTeX. Tectonic is preferred over pdfLaTeX as a CJK fallback when
Xe/Lua/latexmk are unavailable. `PAPER_TEX_ENGINE` is an explicit override.

Only the selected main target's previous PDF/log are removed before an attempt; cleanup failure aborts
the attempt and withholds old evidence. A fresh PDF must exist and exceed the minimal size check; a
stale input PDF is never returned as a new build. Direct engines stop after a failed/timed-out first
pass, run BibTeX/Biber when required, and rerun only when needed. A stale `.bcf` without active biblatex
evidence does not trigger Biber. A bibliography-tool failure or a nonzero/timed-out final compile becomes
an error diagnostic even when unrelated warnings were parsed. Wrapped final warning continuations are
reassembled before classification.

The total script budget defaults to 780 seconds (`PAPER_TEX_TOTAL_BUDGET`), with a 600-second build
sub-budget and 120-second process timeout. At most five repair attempts are made. Repeated diagnostics
without a new safe patch stop the loop. Discovery, PDF extraction and preview rendering share the total
deadline. This script budget leaves the Agent time for reading, writing and visual review within the
platform's 900-second limit.

## 5. Safe changes

Automatic edits are limited to known packages for identified undefined commands/environments and active
empty template metadata. Comment masking preserves source offsets. Source reads use strict UTF-8/BOM,
GB18030 or Latin-1 detection and writes preserve that encoding; no replacement-character corruption is
allowed. A missing `.sty` is an installation/resource issue, not a reason to insert the same dependency.

Formula syntax, table structure, citation keys, labels, figures, fonts and scientific prose require Agent
review and direct material/log evidence. The original template class is never replaced merely to make
compilation succeed.

## 6. Verification

Checks cover:

- fresh readable PDF, page count and up to two rendered previews;
- final compile return state plus unresolved citation/reference/rerun/multiply-defined warnings;
- active unique labels, comma-separated cleveref references, citations (including `\nocite{*}`), declared bibliographies and figure paths;
- template class, nonempty active metadata and abstract/keyword/affiliation fields present in the template;
- task-element heuristics plus the explicit requirement/evidence matrix;
- table numbers across `tabular`, `tabularx`, `longtable`, `threeparttable` and `array`, including
  scientific notation, thousands separators, `\num`, `\SI`, and exclusion of structural command counts;
- CJK PDF text against source glyphs when `pdftotext` is available; missing glyphs force `partial`;
- overfull boxes, which force `partial` when layout/overflow correction is requested;
- exact contract fields and referenced artifact existence.

`success` requires all applicable checks to pass. A fresh PDF with unresolved checks is `partial`; no
fresh readable PDF is `blocked`. The local numeric estimate is not a platform score.

## 7. Evidence and reproducibility

`source_diff.txt` contains unified diffs for every changed `.tex/.ltx/.cls/.sty/.bib/.bst/.bbx/.cbx/
.cfg/.def/.clo/.tikz/.pgf` file. `build_manifest.json` records actual engine/version, commands, package
versions observed in the final log, input hashes, local template hashes and delivered main-source hash.
PDF bytes may contain timestamps; reproducibility review uses source hashes, page count, PDF content and
rendered previews rather than claiming byte-identical PDFs.
