# 字段字典：result.json

| 字段 | 类型 | 说明 | 验收 |
|---|---|---|---|
| `case_id` | string | 来自 `case.json`；缺失时用 PDF 文件名 | 与输入一致 |
| `status` | enum | `success` / `partial` / `blocked` | 与覆盖率、错误数一致 |
| `task` | string | 任务书原文（截断 20k 字符） | 与 `task.md` 一致 |
| `paper` | object | `title/authors/pages/doi/arxiv/source_file` | 未识别字段为 null，不猜 |
| `translation` | object | `source_lang/target_lang/segments/translated/coverage/bilingual_md/docx/missing_ids/alignment_coverage/rationale_coverage` | 数字可复算 |
| `segments[]` | object | `id/kind/parent/page/page_end/section/source/translation/status/terms` | 与 `segments.json` 一致 |
| `segments[].source_sentences[]` | object | `id/text`：原句稳定 ID 与未掩码原文 | ID 在段内唯一 |
| `segments[].sentence_alignment[]` | object | `source_sentence_id/zh`：源句与译文句连接 | 只能引用已有源句 ID |
| `segments[].alignment_status` | enum | `complete/partial/not_provided` | 与句级对齐全度一致 |
| `segments[].translation_basis` | string | 关键术语、否定、限定、逻辑关系或占位符的译法依据 | 不用自述替代证据 |
| `segments[].translation_uncertainty` | array | 本段译法不确定项，没有则为 `[]` | 不把猜测写成事实 |
| `glossary[]` | object | `term/zh/notes/count/status` | 与 `glossary.csv` 一致 |
| `qa` | object | 覆盖率、占位符、数字、引用、术语、语言、否定/限定/逻辑、句级对齐与译法依据统计、`issues[]` | 与 `qa_report.json` 一致 |
| `verification` | object | `checked/errors/warnings/review/placeholder_fail/number_fail/citation_fail/alignment_coverage/rationale_coverage` | 与 `qa` 对应 |
| `uncertainty` | string[] | 未译、术语未达标、渲染不可用、人工复核项 | 不把不确定写成事实 |
| `sources` | object[] | `file/sha256/pages/backend` | 可核对来源 |
| `change_log` | object[] | 抽取、切段、术语、核验各步计数 | 与结果一致 |
| `slides` | object | `pptx/slides/slide_count/speaker_notes/preview_status/preview_reason/pdf/previews` | 仅按需出现 |
| `speaker_notes[]` | object | `slide/lines[]` | 每页有讲稿 |
| `slide_evidence[]` | object | `slide/kind/title/refs[{page,ref,quote}]` | 每条要点可回查 |
| `contract_map` | object | `fields{key:{from,how,description}}/coverage/declared/filled` | 覆盖每个声明字段 |

## 段状态

| `status` | 含义 |
|---|---|
| `ok` | 有译文且通过回填 |
| `missing` | 未提供译文 |
| `untranslated` | 显式标注 `UNTRANSLATED`，或译文与原文完全相同 |

## 顶层契约字段

`case.json.output_contract` 的每个键都会出现在 `result.json` 顶层。映射方式记在
`contract_map.fields[key].how`：`exact` / `substring:*` / `token-overlap:*` / `fallback:summary`。
`fallback:*` 表示该字段没有专用结构承接，应在最终答复中说明或手工补写。

## 幻灯片字段

仅在 `--deck 1` 或契约要求时出现：

- `slides.pptx`：原生文本框与表格，可在 PowerPoint/WPS 中直接编辑；
- `slides.slides[]`：每页 `kind/title/bullets/refs/notes`；
- `speaker_notes.md`：逐页讲稿；
- `preview/slide-*.png`：真实渲染结果，`preview_status` 为 `ok/partial/unavailable/skipped`。
