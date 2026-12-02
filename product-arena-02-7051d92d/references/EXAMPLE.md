# Minimal example

The example is **synthetic**: a short manuscript written for this Skill. It is not an
organiser case and carries no evaluation result.

## Run

```bash
python3 scripts/polish.py run \
  --case examples/minimal/input/case.json \
  --input examples/minimal/input \
  --work /tmp/polish-work --out /tmp/polish-out
python3 scripts/polish.py check --out /tmp/polish-out
```

On Windows use `%TEMP%` paths.

## Observed output (example run)

```
status=success  sentences=12  changed=10  reverted=0  edits=13  stability=0
numbers_preserved=true  citations_preserved=true  references_preserved=true
hedges_preserved=true  quantifiers_preserved=true  intensities_preserved=true  negation_preserved=true
source_map=9 tokens (6 numbers, 2 citations, 1 reference), all preserved
```

`expected/` contains the files from this run:

| File | Content |
|---|---|
| `result.json` | canonical result, `case_id=example-academic-polish` |
| `polished.md` | the edited manuscript |
| `changes.csv` / `changes.json` / `sentence_ledger.json` | sentence-level change table and full ledger |
| `source_map.json` | token anchors for numbers, citations and references |
| `glossary.json` | `multi head attention → multi-head attention`, applied count 2 |
| `qa_report.json` | preservation checks and stability |
| `polish_report.md` | readable summary |

## Representative changes

| Original | Revised | Type | Reason |
|---|---|---|---|
| The results shows | The results show | grammar | subject–verb agreement |
| method significantly improve | method significantly improves | grammar | subject–verb agreement, adverb preserved |
| utilize | use | register | plain academic verb |
| a large number of | many | wordiness | concise phrasing |
| in order to | to | wordiness | concise phrasing |
| 20 epoch | 20 epochs | grammar | countable noun after a number |
| 92.5 % | 92.5% | typography | no space before percent |
| 5mL | 5 mL | typography | space between number and unit |
| A hour | An hour | grammar | silent h |
| multi head attention | multi-head attention | terminology | glossary target |

## What the audit refuses

Input `The model may possibly improve the accuracy by 2.5% [4].` produces:

```json
{"status": "reverted", "reason": "hedge_shift",
 "original": "The model may possibly improve the accuracy by 2.5% [4].",
 "candidate": "The model may improve the accuracy by 2.5% [4]."}
```

The polished text keeps the original; the rejected candidate stays visible for review.

## Flags, not edits

`significantly` and `very` are reported in `flags` but not changed, because deciding
whether they are supported is the author's call:

```json
{"sentence": "S2", "text": "significantly", "type": "claim_flag",
 "reason": "check whether statistical significance is reported"}
```
