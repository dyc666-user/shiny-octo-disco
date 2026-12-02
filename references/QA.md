# QA and repair

## Commands

```bash
python3 scripts/polish.py check --out out
python3 scripts/selftest.py --skill .
python3 scripts/polish.py doctor
# optional proposal channel
python3 scripts/polish.py prepare --case /input/case.json --input /input --work work
python3 scripts/polish.py run --case /input/case.json --input /input --work work --out out \
  --proposals work/proposals.json
```

`check` verifies: result parses, status in enum, `case_id` present, every file listed in
`formats` exists, no global audit violation, a `success` run has no second-pass edit, every
change has `original` and `revised`, and all contract fields exist.

## Status rules

| Status | Condition |
|---|---|
| `success` | manuscript polished, all preservation flags true, no global violation, stable second pass |
| `partial` | a global audit violation remains, the second pass would edit again, or the polished text is empty |
| `blocked` | no readable manuscript (exit 2) |

A `reverted` sentence does **not** make the run partial by itself: reverting is the
correct conservative outcome and is listed in `uncertainty`.

## Violation codes

| Code | Typical cause | What to do |
|---|---|---|
| `number_mismatch` | a rule ate a digit, a range or a unit | inspect the candidate in `changes.json`; fix the rule, not the text |
| `citation_mismatch` | a bracket or `\cite{}` was altered | confirm `protect.py` masks that citation form |
| `reference_mismatch` | `Fig. 2`/`Table 3` pointer changed | check the sentence for a renumbered pointer |
| `hedge_shift` | `may possibly` → `may`, `suggest` → `show` | keep the original; only the author can strengthen |
| `negation_shift` | `not` dropped or added | keep the original |
| `modal_shift` | `can` → `may`, `must` → `should` | keep the original |
| `quantifier_shift` | `some`/`all`/`most`/`none` scope changed | keep the original |
| `intensity_shift` | `significantly`/`very`/`slightly` dropped or changed | keep the original |
| `claim_strengthened` | `prove`/`always` appeared | keep the original |
| `stability_second_pass_edits` | two rules overlap | report as partial; inspect the repeated rule |

## Failure handling

| Symptom | Likely cause | Fix |
|---|---|---|
| `no manuscript` | only `task.md`/`case.json` in `/input` | check that the material file was mounted |
| empty `polished_text` | unreadable DOCX/PDF text layer | run `doctor`; try another format if supplied |
| glossary not applied | `glossary.csv` not recognised | the file name must contain `glossary`/`term`/`术语` |
| term replaced everywhere | short ambiguous source term | remove it from the glossary or make the source form specific |
| Chinese spacing looks wrong | mixed full-width punctuation | adjust `rules_zh.py`; spacing only touches CJK↔Latin |
| DOCX output missing | DOCX input is delivered as Markdown | expected; `polished.md` is the editable deliverable |
| proposal ignored | the S-id does not exist in the current worksheet | re-run `prepare`; do not reuse ids from another manuscript |
| proposal reverted | it changed a protected token | read `violations`; edit the proposal, not the audit |

## Manual review order

1. Open `changes.csv` or `changes.json`, filter `status=reverted`, read `reason`.
2. Filter `status=applied`, check that each `original`→`revised` keeps the claim.
3. Read `flags` (promotional/absolute/intensifier) and decide as the author.
4. Check `source_map.json` for every number/citation/reference anchor; check `glossary.json` conflicts before trusting terminology.
5. Re-run `check` after any manual edit of the output.
