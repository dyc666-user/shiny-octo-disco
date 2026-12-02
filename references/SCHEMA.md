# Output schema

## result.json

```json
{
  "case_id": "example-academic-polish",
  "status": "success|partial|blocked",
  "task": "...",
  "language": "en|zh",
  "manuscript": {"name": "manuscript.md", "format": "md", "path": "manuscript.md", "sentences": 12},
  "polished_text": "# Abstract\n\nThe results show that ...",
  "polished_path": "polished.md",
  "changes": [ ... ],
  "change_files": {"json": "changes.json", "csv": "changes.csv"},
  "sentence_ledger_path": "sentence_ledger.json",
  "source_map_path": "source_map.json",
  "evidence": [{"kind": "number", "token": "92.5", "sentence": "S4", "status": "preserved"}],
  "proposal_file": "proposals.json or empty",
  "glossary": {"terms": [ ... ], "conflicts": [ ... ], "acronyms": [ ... ], "summary": {...}},
  "glossary_path": "glossary.json",
  "flags": [{"sentence": "S2", "section": "Abstract", "id": "F05", "type": "claim_flag",
             "text": "significantly", "reason": "check whether statistical significance is reported"}],
  "style_notes": [],
  "qa": {"numbers_preserved": true, "citations_preserved": true, "references_preserved": true,
         "hedges_preserved": true, "quantifiers_preserved": true, "intensities_preserved": true,
         "negation_preserved": true,
         "global_violations": [], "reverted_sentences": [], "stability_second_pass_edits": 0},
  "qa_path": "qa_report.json",
  "summary": {"sentences": 12, "ledger": 12, "changed": 10, "reverted": 0, "unchanged": 2,
              "checked": 10, "edits": 13, "by_type": {"grammar": 6, "typography": 2, "terminology": 2},
              "flags": 2, "stability_second_pass_edits": 0, "manual_proposals": 0,
              "source_tokens": 9},
  "uncertainty": ["..."],
  "sources": [{"file": "manuscript.md"}],
  "formats": {"polished": "polished.md", "changes_json": "changes.json", "changes_csv": "changes.csv",
              "ledger": "sentence_ledger.json", "source_map": "source_map.json",
              "glossary": "glossary.json", "qa": "qa_report.json", "report": "polish_report.md"},
  "change_log": [{"step": "ingest", "files": 2, "sentences": 12}],
  "contract_map": {"fields": {"polished_text": {"from": "polished_text", "description": "润色全文"}}}
}
```

A contract field with the same name as a canonical field keeps the canonical value; only
new names are added from the mapping. All contract keys are guaranteed non-empty.

## Change record

```json
{
  "id": "C1",
  "section": "Abstract",
  "status": "applied|reverted",
  "original": "The results shows that the proposed method significantly improve the accuracy.",
  "revised": "The results show that the proposed method significantly improves the accuracy.",
  "candidate": "only present when status=reverted: the rejected text",
  "edits": [
    {"rule": "E11", "type": "grammar", "from": "results shows", "to": "results show",
     "reason": "subject-verb agreement"},
    {"rule": "E32", "type": "grammar", "from": "method significantly improve", "to": "method significantly improves",
     "reason": "subject-verb agreement; adverb preserved"}
  ],
  "violations": [],
  "reason": "empty for applied; violation codes for reverted"
}
```

`status=reverted` means the candidate would have changed a protected token; `original`
is kept in the polished text and `candidate` documents what was refused.

## Optional proposals

```json
{"S1": "The results show that the model improves accuracy by 2.5% [3].",
 "S2": "We use many samples to evaluate 30 models."}
```

`run --proposals proposals.json` substitutes these by stable id, then audits them. `S2`
above is reverted because `20` became `30`; the change record keeps the candidate and
`reason=number_mismatch`. A proposal equal to the original explicitly suppresses rule
edits for that sentence. Unknown ids are listed in `uncertainty`.

## Sentence ledger

`sentence_ledger.json` is a JSON array with one entry for every sentence, including
unchanged ones. This is the audit trail that makes “逐句” checkable without diffing the
whole manuscript:

```json
{"id": "S4", "section": "Abstract", "status": "applied", "change_id": "C4",
 "original": "... 92.5 % ... (Fig. 2).", "revised": "... 92.5% ... (Fig. 2).",
 "candidate": null, "edit_types": ["typography"], "rule_ids": ["E08"],
 "violations": [], "flags": []}
```

`status` is `applied`, `reverted` or `unchanged`; unchanged entries have
`change_id: null` and identical `original`/`revised`. The ledger count equals
`summary.ledger` and `summary.sentences`.

## Source map

`source_map.json` gives one row per distinct protected token per sentence:

```json
{"kind": "number|citation|reference", "token": "92.5", "count": 1,
 "sentence": "S4", "section": "Abstract", "source": "manuscript.md",
 "change_id": "C4", "status": "preserved|changed"}
```

It is built from the same regexes as the audit, so a reviewer can trace each number,
citation and figure/table pointer back to its sentence. `status=changed` should be empty
for a successful run; if it is not, the global audit reports the sentence.

## Glossary

```json
{
  "terms": [{"source": "multi head attention", "target": "multi-head attention", "count": 3,
             "status": "applied|not_found", "origin": "glossary|majority_spelling|majority_hyphenation|acronym_case",
             "applied_occurrences": 3}],
  "conflicts": [{"source": "model", "targets": ["model", "models"], "reason": "all entries skipped"}],
  "acronyms": [{"acronym": "GNN", "definition": "Graph Neural Network", "uses": 4,
                 "status": "defined|used_before_definition"}],
  "summary": {"planned": 0, "applied": 1, "not_found": 0, "conflicts": 0,
              "acronyms_defined": 1, "acronyms_used_before_definition": 0}
}
```

## Audit codes

| Code | Meaning |
|---|---|
| `number_mismatch` | a numeric token disappeared, appeared or changed |
| `citation_mismatch` | a citation token changed |
| `reference_mismatch` | a figure/table/equation/section pointer changed |
| `hedge_shift` | hedging words changed in count |
| `quantifier_shift` | `some`/`all`/`most`/`none` scope changed |
| `intensity_shift` | degree/intensity words changed in count |
| `negation_shift` | negation words changed |
| `modal_shift` | modal verbs changed (`can`/`may`/`must`/…) |
| `claim_strengthened` | a stronger claim verb or absolute appeared |

Any code in `violations` forces the sentence back to its original text.
