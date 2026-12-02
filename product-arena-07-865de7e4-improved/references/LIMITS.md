# Measured behaviour and limits

## v3.1.0 reliability verification (2026-12-02)

- `static_selftest.py`: **16/16 passed** after the reliability patch.
- `release_selftest.py`: **85/85 passed**, including persistent edits, output ownership, path safety,
  contract protection, engine selection and interrupted-run source retention.
- `deep_regression_selftest.py`: **47/47 passed**. Three new assertions cover normal no-engine blocked
  exit semantics, pre-staging JSON failure observability, and compile-phase `RuntimeError` type/phase/
  traceback evidence without introducing unrelated output inconsistencies.
- Expected `blocked` deliveries now exit 0 after a complete result is written; invalid invocation and
  internal exceptions still exit 2. Internal errors retain `build/error.log` with at most 12,000 characters.
- The two real-engine suites were invoked with an explicit local Tectonic executable, but each exceeded
  its 600-second command limit on this host. **No v3.1.0 real-engine pass is claimed.** The v2.0.0 real-engine
  results below are historical evidence for that earlier version, not validation of this reliability patch.

## v2.0.0 verification (2026-12-01)

All fixtures are **synthetic development cases**, not organiser cases. Local estimates are not platform
scores and no controlled no-Skill gain has been measured.

- `static_selftest.py`: **16/16 passed** for parser/fixer/comment handling, nested bibliography,
  active references/figures, template placeholders, no-input evidence, sequential repairs, log snapshots
  and output checking.
- `release_selftest.py`: **57/57 passed** for persistent edits, ledger deduplication, multi-file diffs,
  Chinese/custom contracts, status ownership, stale-PDF cleanup, deadline short-circuiting, CJK/Lua
  selection, active graph/`includeonly`, numeric provenance, Markdown math/citations, GB18030 preservation,
  path safety, snapshot validation and structured malformed-input failure. Workflow tests replace only the
  compiler boundary; their fake PDFs are not claimed as real compile evidence.
- `selftest.py`: all **16 checks passed** with actual **Tectonic 0.17.0** on Windows. Real PDFs were produced
  for the repairable article, unresolved citation, custom class, template fill, Chinese and Markdown cases.
  Expected incomplete/blocked cases remained so. The local Chinese PDF was correctly downgraded to `partial`
  because its CJK glyphs were absent from extracted text and visual preview.
- `real_release_selftest.py`: **12/12 passed** with actual Tectonic, covering multi-file
  formula/table/figure/citation repair, Chinese contract keys, real previews, bilingual Markdown,
  target-template migration with Agent edits, stale input PDF rejection and real overfull-table detection.
  The multilingual and custom-template projects compiled successfully; the Chinese project's local font
  rendering limitation remained explicitly `partial`.

## Observed real-engine behavior

- The repairable article produced one page after three attempts; `amsmath` and `booktabs` insertions,
  first-attempt diagnostics and all three logs were retained. A repeated run was source-idempotent and
  retained cumulative changes.
- The multi-file project resolved an aligned equation, three-line table, figure and underscored BibTeX key;
  its editable project was self-contained and its first PDF page rendered to PNG.
- The custom-template migration preserved the target class, filled title/author/abstract/keywords and
  produced a real PDF with a multi-file source diff.
- Missing citation, missing class, stale PDF and overfull layout cases did not report false success.

## Limits

- **Local CJK rendering:** the measured Windows/Tectonic/Poppler combination omitted Chinese glyphs despite
  a zero final compiler status. The Skill therefore checks PDF text and requires preview inspection. This is
  a local observed limitation, not a prediction about the pinned evaluation image.
- **No universal template semantics:** journal-specific macros beyond detected fields require Agent reading
  of the actual class/style and task. Missing custom classes are never replaced with built-in classes.
- **Heuristic task checks:** command-presence checks are only aids. Actual completion relies on the explicit
  requirement/evidence matrix and Agent content/render review.
- **Numeric provenance:** normalized lexical comparison supports common table syntax and numeric commands,
  but values available only in images require OCR/manual source mapping. Structural table command counts are
  excluded from scientific values.
- **Generated source:** the fallback handles headings, paragraphs, lists, pipe tables, inline/display math,
  images and validated citation keys. Complex layouts and ambiguous Markdown remain subject to Agent review.
- **Runtime dependencies:** a real TeX engine is required for PDF output. Poppler improves PDF extraction,
  text verification and previews. Tectonic may need a populated cache or network access on first run.
- **Resource scope:** submission resources are UTF-8 text only; PDFs/PNGs and caches are runtime artifacts.
- **No baseline claim:** quality/efficiency gain relative to a no-Skill Agent must come from the platform's
  controlled comparison, not from the local rubric-shaped estimate.
