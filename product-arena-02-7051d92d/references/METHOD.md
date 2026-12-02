# Method and rationale

## Minimal-edit principle

The skill edits spans, not sentences-as-wholes. Every rule has a literal pattern, a
replacement, a type and a reason; no rule paraphrases for style alone. A sentence is
accepted only when the meaning-preservation audit finds no change to numbers, citations,
references, hedging, modals, negation or claim strength.

## Two-channel editing

The default channel is deterministic: terminology map then rule set. An optional second
channel lets the agent make sentence-level stylistic edits that rules cannot enumerate:

1. `prepare` writes `work/worksheet.json` with stable ids (`S1...`), section, original,
   flags and an empty `revised` field.
2. The agent fills only the sentences it wants to rewrite and saves
   `work/proposals.json` as `{"S3": "..."}`.
3. `run --proposals ...` substitutes each proposal, then applies the same audit. A
   proposal with a changed number, citation, reference, hedge, modal, quantifier,
   negation or stronger claim is rejected as a whole; the original stays and the
   candidate is recorded with `status=reverted`.

This is deliberately a proposal channel, not an auto-accept channel: the model can improve
style, but only the audit decides whether the sentence enters the deliverable.

## Pipeline

1. **Ingest** (`pl/ingest.py`): choose the manuscript (explicit `manuscript` field, else
   the longest readable document, excluding `task.md`, glossary and style files), read
   MD/TXT/TeX/DOCX/PDF, parse the glossary (CSV, JSON, Markdown table) and style guide,
   detect the language from CJK/Latin ratios.
2. **Mask** (`pl/protect.py`): code fences, inline code, `$...$`, `$$...$$`, `\(...\)`,
   LaTeX environments, `\cite/\ref/\label/\url/\href`, other commands, URLs, emails,
   Markdown links and HTML are replaced by placeholders. Rules never see them; they are
   restored verbatim.
3. **Segment** (`pl/pipeline.py`): split into sentences, preserving the exact separators
   and blank lines so markup and paragraph breaks survive. Abbreviations (`et al.`,
   `Fig.`, `e.g.`) and decimals do not split.
4. **Polish**: apply the terminology map, then the English or Chinese rule set; if a
   proposal exists for that sentence, use the proposal instead of rule edits.
5. **Audit** (`pl/audit.py`): compare original vs candidate token multisets. Any violation
   reverts the sentence and records the candidate.
6. **Stability**: run the same rules and audit over the polished text; a second pass must
   propose no accepted edit. The count is reported as `stability_second_pass_edits`.
7. **Report**: polished file, `changes.json`, `changes.csv`, `sentence_ledger.json`,
   `source_map.json`, `glossary.json`, `qa_report.json`, `polish_report.md`, `result.json`
   with contract mapping.

## Rule families

| Family | Examples | Why it is safe |
|---|---|---|
| typography | double spaces, space before comma, `92.5 %`, `5mL` | does not touch words or numbers |
| grammar | `results shows`, `method significantly improve`, `20 epoch`, `A hour` | local agreement/plural, number and adverb kept |
| wordiness | `in order to`, `due to the fact that`, `utilize`, `prior to` | same proposition, fewer words |
| terminology | glossary targets, majority spelling, hyphenation, acronym case | one canonical form, recorded |
| Chinese | `对……进行了分析` → `分析了……`, `由于……的原因`, `通过……的方式`, CJK/Latin spacing | removes redundancy without changing the claim |
| flags only | `novel`, `prove`, `always`, `very`, `significantly` | deciding these needs evidence, so they are left to a human |

## Why the audit is the core

A fluent rewrite that drops `may` or changes `15%` to `15` is worse than no edit. The
audit turns that risk into a hard gate:

- numbers are compared as multisets, so `1,000` vs `1000` and `15` vs `15%` differ;
- citations include bracket and author-year forms and LaTeX commands;
- references are canonicalised (`Figure 2` and `Fig. 2` both become `fig:2`, so a
  pointer change is caught but a harmless style variant is not invented);
- hedges, modals, quantifiers, negation and strong-claim verbs are counted as lemmas.

When a rule and the audit disagree, the audit wins: the sentence is reverted and the
candidate is kept in `changes.json` for review.

## Chinese specifics

The Chinese rules target high-frequency redundancy rather than full grammar correction:
`对 X 进行了分析` becomes `分析了 X` (not `对 X 分析了`), `由于……的原因` and
`通过……的方式` lose the duplicated noun, ASCII commas after Chinese characters become
full-width, and a single space is inserted between Chinese and Latin words. Intensifiers
(`非常`, `十分`) and absolute words (`所有`, `从未`) are flagged, never deleted, because
deleting them changes the claim.

## DOCX and PDF

DOCX is read from `word/document.xml`; PDF from its text layer via `pdftotext`. Both are
delivered as editable Markdown, because writing text into a `.docx` file would produce an
invalid Office document and a binary without a preview. The `uncertainty` list says so.

## Style handling

The style guide and task text are used for advisory notes only (for example, an abstract
that is longer than a typical abstract, or a grant style that should avoid absolute
promises). The script does not silently change register beyond the listed lexical rules;
that judgement stays with the agent or the author.
