# Measured behaviour and limits

All figures come from synthetic self-test manuscripts written for this Skill. They are
not organiser cases and not evaluation scores.

## English manuscript (`examples/minimal`)

| Metric | Value |
|---|---|
| sentences | 12 |
| changed / unchanged | 10 / 2 |
| edits | 13 (grammar 6, typography 2, wordiness 2, register 1, terminology 2) |
| reverted | 0 |
| flags for human review | 2 (`significantly`, `very`) |
| numbers / citations / references / hedges / quantifiers / intensities / negation preserved | true / true / true / true / true / true / true |
| second-pass edits (stability) | 0 |

## Chinese manuscript

| Metric | Value |
|---|---|
| sentences | 6 |
| changed / unchanged | 4 / 2 |
| edits | 5 (wordiness 3, typography 1, punctuation 1) |
| flags | 1 (`证明`) |
| preserved | all seven checks true |
| stability | 0 |

## LaTeX manuscript

| Metric | Value |
|---|---|
| sentences | 3 |
| changed / unchanged | 2 / 1 |
| edits | 5 |
| `\cite{smith2020}`, `2.5\%`, `Fig.~\ref{fig:2}` | unchanged |
| stability | 0 |

## DOCX manuscript

| Metric | Value |
|---|---|
| sentences | 2 |
| changed / edits | 2 / 5 |
| delivered as | `polished.md` (editable text) |

## Deliberate revert probe

Input: `The model may possibly improve the accuracy by 2.5% [4].`

The rule `may possibly → may` would drop a hedge, so the sentence is reverted:
`status=reverted`, `reason=hedge_shift`, the polished text is unchanged, and the
candidate is kept in `changes.json`.

## What the Skill does not do

- **No automatic deep rewriting**: the default channel fixes enumerable patterns; the
  optional `proposals.json` channel lets the agent rewrite selected sentences, but every
  proposal is still subject to the same audit. Awkward but grammatical sentences survive
  unless the agent proposes a safer wording.
- **No semantic fact-checking**: it cannot decide whether `significant` is statistically
  supported or whether a claim is justified; those are flagged, not edited.
- **No translation**: Chinese-to-English or English-to-Chinese rewriting is a different
  task. Bilingual glossaries are applied only as term substitutions.
- **Limited Chinese grammar**: a small high-precision set (redundant `进行`/`由于……的原因`/
  `通过……的方式`, CJK–Latin spacing, full-width punctuation). It does not attempt full
  语法纠错 or 标点风格统一 beyond the listed cases.
- **No cross-paragraph discourse pass**: articles, pronouns and connectives are handled
  only inside one sentence.
- **DOCX/PDF are read-only**: polished text is Markdown; no Office file is produced, so no
  rendered Office preview is claimed.
- **Glossary conflicts**: one source mapped to two targets is skipped in full and
  reported; the script never picks a winner silently.
- **Acronym order is advisory**: an acronym used before its definition is reported in
  `glossary.json`, not moved or redefined automatically.
- **Scale**: sentence-by-sentence, linear time; no batching for book-length manuscripts.
