# Minimal example

The example is **synthetic**: a short article with a `booktabs` table, an `align` equation and
a citation. It is not an organiser case and carries no platform score.

## Run

The bundled input uses `.tex.txt` / `.bib.txt` because Skill resources must pass the text-only
preflight. Stage it first, restoring the runtime extensions:

```bash
mkdir -p /tmp/latex-input
cp /skills/weekly-skill/examples/minimal/input/case.json /skills/weekly-skill/examples/minimal/input/task.md /tmp/latex-input/
cp /skills/weekly-skill/examples/minimal/input/main.tex.txt /tmp/latex-input/main.tex
cp /skills/weekly-skill/examples/minimal/input/refs.bib.txt /tmp/latex-input/refs.bib
python3 /skills/weekly-skill/scripts/latex.py prepare \
  --case /tmp/latex-input/case.json --input /tmp/latex-input --work /tmp/latex-work
cp /skills/weekly-skill/examples/minimal/expected/task_review.json /tmp/latex-work/task_review.json
python3 /skills/weekly-skill/scripts/latex.py run \
  --case /tmp/latex-input/case.json --input /tmp/latex-input \
  --work /tmp/latex-work --out /tmp/latex-out
python3 /skills/weekly-skill/scripts/latex.py check --out /tmp/latex-out
```

On Windows use `%TEMP%` paths. If Tectonic is not on `PATH`, set `TECTONIC_BIN` to the executable
and `TECTONIC_CACHE_DIR` to a writable cache directory.

## Input

| File | Content |
|---|---|
| `main.tex.txt` | article with `\toprule`/`\bottomrule`, `align`, `\eqref`, `\cite{smith2020}` |
| `refs.bib.txt` | one matching entry |
| `task.md` | compile; table booktabs, equation numbered, citation resolved |
| `case.json` | `case_id=example-latex`, `output_contract` |

The main file deliberately omits `booktabs` and `amsmath`.

## Observed output

```
status=success  pdf=main.pdf  pages=1  diagnostics=0  changes=2  score=100
```

Actual run:

1. Attempt 1: `! Undefined control sequence` at `main.tex:13` (`\eqref`) plus citation/reference
   warnings from the aborted pass.
2. Patch: insert `\usepackage{amsmath}` after the preamble.
3. Attempt 2: `! Undefined control sequence` at `main.tex:26` (`\toprule`).
4. Patch: insert `\usepackage{booktabs}`.
5. Attempt 3: PDF built, bibliography resolved, 1 page.

`expected/` contains text artifacts retained from an actual historical v1.0 Tectonic run. Its schema is
historical; v2.0.0 adds persistent editing, requirement review, build manifest, semantic contract mapping
and the static/adversarial/real-release regression suites:

| File | Content |
|---|---|
| `result.json` | canonical result; PDF/preview are runtime artifacts and are not bundled |
| `main_fixed.tex.txt` | patched source (runtime writes `main_fixed.tex`) |
| `changes.json` | two package insertions with file/line/reason |
| `initial_diagnostics.json` | first-attempt error and warnings |
| `qa_report.json` | checks and local estimate |
| `build_report.md` | build/repair record |
| `build/main.log.txt` | final log (renamed `.txt` to stay text-only) |

## Result excerpt

```json
{"status": "success", "pdf_pages": 1,
 "initial_diagnostics": [
   {"kind": "undefined_command", "file": "main.tex", "line": 13,
    "command": "\\eqref", "package": "amsmath"}],
 "changes": [
   {"file": "main.tex", "line": 4, "action": "insert_package", "package": "amsmath"},
   {"file": "main.tex", "line": 5, "action": "insert_package", "package": "booktabs"}],
 "checks": [{"name": "pdf", "ok": true, "detail": "1 page(s)"},
            {"name": "citations", "ok": true}]}
```

## What the example demonstrates

- A real compiler invocation, not a simulated success.
- Error location at file/line/command, not just the first log line.
- Minimal evidence-backed patches, with before/after and reason.
- A compiled PDF and a rendered preview when the renderer is available.
- Honest limits: the expected directory omits binary PDF/PNG; a run regenerates them.
