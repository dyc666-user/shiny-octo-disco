# 输出字段说明

## result.json

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | str | 取自 `case.json`；缺省 `unknown` |
| `status` | str | `success` / `partial` / `blocked`，语义见 SKILL.md §2 |
| `status_reasons` | list | 仅 `blocked` 时出现，写实际原因 |
| `task` | str | 题面或 `case.task` |
| `paper` | dict | `title/authors/venue/year/pages/source_file/sha256` 等元数据 |
| `document` | dict | 页数与章节列表（编号、标题、页范围、段落数） |
| `card` | dict | 八字段 + `reported_fields/missing_fields` |
| `section_notes` | list | 每节 `purpose/key_points/tables/figures/page_start/page_end` |
| `knowledge_points` | list | `id/concept/definition/kind/page/section/para` |
| `evidence` | list | `eid/page/quote/role/ref/section/verified/verify_mode` |
| `verification` | dict | `checked/unverified/failures/by_role` |
| `uncertainty` | list[str] | 未报告字段、未校验引文、低置信表格、预览不可用等 |
| `sources` | list | 输入文件名、sha256、页数、解析后端 |
| `change_log` | list | 每次运行的抽取/笔记/校验计数，便于比较重复运行 |
| `slides` | dict | `pptx/slide_count/slides/speaker_notes/preview_status/pdf/previews` |
| `slide_evidence` | list | 每页引用的 `page/ref/quote` |
| `contract_map` | dict | 契约字段映射来源、方式与覆盖率 |

`card` 示例（节选）：

```json
{
  "research_question": {"label": "研究问题", "entry": {"text": "We propose ...", "page": 1, "section": "S2", "para": "S2-P1", "why": "cue: we propose/study/this paper"}},
  "metrics": {"label": "指标", "values": ["BLEU", "perplexity"], "pages": [8, 8], "entry": null},
  "limitations": {"label": "局限与前提", "entries": []},
  "reported_fields": ["research_question", "data", "method", "conditions", "findings", "metrics"],
  "missing_fields": ["contributions"]
}
```

## notes.md

依次为：标题与统计、论文卡片表（含位置列）、逐节笔记（目的 + 要点，每条附 `p.N` 与段号）、知识点表、未报告与不确定。表格中的 `|` 会转义，避免破坏 Markdown。

## evidence.json

每条一项，字段固定，便于 `jq 'select(.role=="findings")'` 检索：

```json
{"eid": "E12", "page": 7, "quote": "We trained on the standard WMT 2014 ...", "role": "data", "ref": "S14-P1", "section": "S14", "section_title": "Training Data and Batching", "verified": true, "verify_mode": "exact"}
```

## knowledge_points.csv

表头 `id,concept,definition,kind,page,section,para`，`kind` 为 `definition` 或 `acronym`；可用于 Anki/表格软件直接导入。

## 幻灯片

- `notes_deck.pptx`：8 页，全部为原生文本框与表格，可编辑；模板来自 `assets/base.pptx.b64`；
- `speaker_notes.md`：`## Slide N` + 要点式讲稿；
- `slides.pdf` 与 `preview/slide-*.png`：真实渲染；`preview_status` 为 `ok/unavailable/skipped`，`preview_reason` 写原因。

## 状态判定

- `success`：关键字段（research_question、method、findings、data、conditions）齐全，引文全部通过；
- `partial`：关键字段缺失、引文有失败或预览不可用；
- `blocked`：没有可用文本层，`result.json` 只保留 `case_id/status/status_reasons/uncertainty`。
