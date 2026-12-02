# Result and evidence schema

## Canonical `result.json` fields

| Field | Type | Meaning |
|---|---|---|
| `case_id` | string | original `case_id`/`id`, never overridden by task outputs |
| `status` | `success/partial/blocked` | verified run state |
| `language`, `generated` | string/boolean | case language and manuscript-fallback state |
| `main_tex`, `tex_source` | string | project-relative main and editable output path; empty if unavailable |
| `pdf_path`, `pdf_pages` | string/integer | fresh PDF and measured pages; empty/zero if unavailable |
| `previews` | array | existing rendered PNG paths |
| `engine`, `engine_version` | string | actual selected executable and observed version |
| `log`, `source_diff` | string | existing final log and all-file unified diff; empty if absent/no change |
| `compile_attempts` | array | engine, return code, seconds, timeout, exact commands/runs, per-attempt logs |
| `run_history` | array | repeated/resumed execution summaries |
| `diagnostics` | array | final log diagnostics; exception entries also carry `phase/exception_type/error_log` |
| `error`, `error_log` | object/string | internal exception phase/type/message and bounded traceback path; absent for ordinary blocked results |
| `initial_diagnostics` | array | first actual compile-attempt diagnostics; run-level `no_engine` is not a compile attempt |
| `changes` | array | cumulative logical Agent edits, template fills and package insertions |
| `checks`, `qa` | array/object | verification details and failed checks |
| `number_audit` | object | checked/missing normalized table values and explicit skipped reason |
| `summary` | string | concise truthful state, not a substitute for an unknown scientific field |
| `evidence`, `source_mapping` | object | existing evidence paths, sources, changes and task-review linkage |
| `questions`, `manual_checks` | array | unresolved author actions and material gaps |
| `status_reasons`, `warnings` | array | failed check names and non-error diagnostics |
| `discovery_warnings` | array | ambiguous selection, missing task or unreadable manuscript |
| `uncertainty` | array | applicable method/runtime limits |
| `sources` | array | input-relative material inventory |
| `formats` | object | only existing output formats; no nonexistent PDF/log claims |
| `contract_map` | object | per-original-field source, mapping method, filled state, coverage and unmapped names |

Every original `output_contract` key is present. Exact runtime `task_outputs.json` values satisfy
case-specific scientific keys; canonical identity/status, artifacts, measured page count, engine/version,
diagnostics, run history and evidence remain script-owned. Unmapped fields remain empty and preclude
`success`; compound scientific fields cannot borrow operational status or summary text through fuzzy
name matching.

## Diagnostic

```json
{"kind": "undefined_command", "severity": "error", "file": "sections/method.tex", "line": 13,
 "command": "\\eqref", "package": "amsmath", "message": "Undefined control sequence.",
 "suggestion": "add the package providing the command", "raw": "log excerpt"}
```

The parser prefers the token after `<to be read again>`/`<recently read>` over unrelated later commands
on the source line. Diagnostics retain file/line/root-cause evidence where available.

## Change

```json
{"file": "sections/method.tex", "line": 12, "action": "edit", "before": "old", "after": "new",
 "reason": "correct the loss expression", "source": "material.pdf page 3, Eq. 2", "safe": false}
```

`insert_package` and `fill_template` changes include package/field and compiler/template evidence.
`source_diff.txt` is a separate file, not a pseudo-change entry.

## Requirement review

```json
{"requirements": [{"id": "R1", "requirement": "requested action", "status": "met",
 "evidence": "project/main.tex:18-42; preview/page-1.png", "sources": ["task.md:2", "material.pdf page 3"]}]}
```

Allowed statuses are `met`, `partial`, `blocked`, `not_applicable`. `met` and `not_applicable` require
evidence. Explicit source filenames must exist, and TeX line ranges/PDF page locators must be within
those files. Missing/incomplete review or invalid source locators when `task.md` exists prevent `success`.

## Output files

`project/`, `main_fixed.tex`, fresh `main.pdf`, `preview/page-*.png`, `build/main.log`,
`build/attempt-N.log`, `diagnostics.json`, `initial_diagnostics.json`, `changes.json`, `source_diff.txt`,
`task_review.json`, optional `task_outputs.json`, `qa_report.json`, `build_report.md`,
`build_manifest.json`, `result.json`, and on internal exception `build/error.log`. Binary PDF/PNG files are runtime artifacts, not Skill resources.
