# Build report

- Status: **success**
- Engine: `tectonic`
- PDF: `main.pdf` (1 page(s))
- Attempts: 3
- Safe patches: 2
- Local estimate: 100/100 (not a platform score)

## Source changes

- `main.tex` line 3: `\usepackage{amsmath}` — undefined_command at main.tex:8 (\eqref): Undefined control sequence.
- `main.tex` line 4: `\usepackage{booktabs}` — undefined_command at main.tex:16 (\toprule): Undefined control sequence.

## Initial diagnostics (fixed or carried forward)

- [warning] undefined_citation main.tex:0 — LaTeX Warning: Citation `smith2020' on page 1 undefined on input line 8.
- [warning] undefined_reference main.tex:0 — LaTeX Warning: Reference `tab:r' on page 1 undefined on input line 8.
- [error] undefined_command main.tex:8 — Undefined control sequence.
