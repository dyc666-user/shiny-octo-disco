# Error taxonomy and handling

| kind | Evidence/root cause | Action and resulting state |
|---|---|---|
| `undefined_command` | Undefined `\eqref`, `\toprule`, `\cref`, etc. | Insert a known provider only when the identified token proves it; rerun, otherwise `blocked` without fresh PDF |
| `undefined_environment` | `align`, `tabularx`, `longtable`, etc. undefined | Insert the known environment package and rerun |
| `missing_package` | `File 'siunitx.sty' not found` | Install/provide the package; never insert a redundant `\usepackage`; `partial/blocked` |
| `missing_class` | Required `.cls` absent | Report exact class/line; never substitute `article`; normally `blocked` |
| `missing_file` | Figure/input path absent | Report path/line; no placeholder artifact |
| `undefined_citation` | Final log has unresolved key | Check declared bibliography and BibTeX/Biber; persistent warning forces `partial` |
| `undefined_reference` / summary | Final log has unresolved label/rerun | Rerun or repair an evidenced label; persistent warning forces `partial` |
| `math_syntax` | Missing delimiter/brace | Agent repairs only from log/source evidence and records the change |
| `table_alignment` | Extra alignment tab | Align cells only when column meaning is evidenced; otherwise report |
| `overfull` | Content exceeds text block | Manual preview; forces `partial` for layout/overflow tasks |
| `font` / `cjk_pdf_text` | Font load failure or source CJK glyphs absent from PDF text | `partial/blocked`; inspect embedded fonts and preview, never rely on return code alone |
| `bibliography_failed` | BibTeX/Biber returns nonzero | Error diagnostic; inspect its output before further success claims |
| `compile_failed` | Nonzero/timeout without parseable log | Preserve stdout/stderr, timeout and commands; `blocked` without fresh PDF |
| `no_engine` | No supported engine | Install guidance; no PDF fabrication |
| `no_tex` | No TeX or machine-readable manuscript | Provide TeX or extract/OCR with page evidence |
| `invalid_input` | Malformed JSON, unsafe path, missing input | Structured `blocked` result only when the output path is safe |
| `run_failed` | Internal exception after editable staging | Preserve current source, remove stale PDF, record phase/type and `build/error.log`; `blocked` |

## Process and result semantics

`run` returns 0 after writing a complete `success`, `partial` or expected `blocked` result. Thus `no_engine`,
`no_tex` and missing required class remain honest task blockers without being mislabeled as executor crashes.
Invalid invocation and internal exceptions return 2. Internal exception results include `error.phase`,
`error.exception_type`, diagnostic `phase/exception_type/error_log`, and a traceback capped at 12,000 characters
in `build/error.log`; the build manifest repeats the phase and type. `check` returns 1 for inconsistent output.

## Root-cause location

`-file-line-error` supplies file and line. Classic `!` blocks use `l.N`; the parser prefers the token
following `<to be read again>`/`<recently read>` and uses the source line only as fallback. Raw excerpts
are retained. Per-attempt logs are copied immediately before a later engine run can overwrite them.

## Repair-loop boundary

At most five attempts are made. Timeout, repeated diagnostics without a new patch, or no safe patch stops
the loop. Automatic source edits preserve offsets and original encoding. Content repairs are performed by
the Agent only with direct evidence and are recorded with before/after/source, followed by a fresh compile.
