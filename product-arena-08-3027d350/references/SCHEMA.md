# SCHEMA：document.json 与 QA 字段

## 1. document.json

| 字段 | 内容 |
|---|---|
| `meta` | `title`（首个大字号行）、`pages`、`source_file`、`sha256`、`backend`、`backend_version`、`authors`/`affiliations`/`emails`（首页启发式，`authors_basis` 注明）、`authors_basis` |
| `abstract` | `text`/`page`/`basis`（取自标题为 Abstract/摘要 的节；无则 null） |
| `sections[]` | `id`(S1…)/`level`/`number`/`title`/`heading_line`/`heading_ratio`/`page_start`/`page_end`/`chars`/`text`/`paragraphs[]`/`is_references` |
| `paragraphs[]`（节内） | `id`(S3-P2)/`page`/`line`/`chars`/`text`/`section` |
| `tables[]` | `id`(T1…)/`label`/`page`/`bbox`/`caption`（含续行）/`n_rows`/`n_cols`/`cells[][]`/`markdown`/`confidence`/`method`/`limits` |
| `figures[]` | `id`(F1…)/`page`/`bbox`/`caption`（含续行）/`kind` |
| `formulas[]` | `id`(E1…)/`page`/`line`/`number`（印刷编号或 null）/`text`（逐字）/`bbox`/`math_chars`/`flags[]`/`source` |
| `references[]` | `id`/`label`/`index`/`text`/`page` |
| `headers_footers` | `headers[]`/`footers[]`（各含 `text`/`pages`/`basis`）、`stamps[]`、`page_numbers[]`、`threshold_pages` |
| `footnotes[]` | `page`/`text`/`y`/`kind=footnote-candidate` |
| `reading_order` | `modes`（每模式页数）/`column_pages`/`note` |
| `page_map[]` | 每页 9 类行计数（body/table/figure/formula/reference/header_footer/footnote/front_matter/heading/noise/unaccounted） |
| `rejected_headings[]` | 被否决的标题候选及理由 |

## 2. qa_report.json

| 字段 | 含义 |
|---|---|
| `integrity` | 段落数与未通过逐字一致性数（应为 0） |
| `completeness.coverage` | 已归类字符/总字符（squash 归一后） |
| `completeness.per_page` | 每页分类计数 |
| `completeness.unaccounted_samples` | 未归类行原文（≤20） |
| `reading_order` | 模式分布与双栏页 |
| `formulas` | 总数/有编号数/编号断点/保真标记数 |
| `references` | 条目数/正文最大单号引用/最大编号/缺失编号 |
| `tables` | 张数/行/单元格/空单元格/低置信度 |
| `issues[]` | `severity`(error/warn) + `kind` + `detail` |

### issue 类型

| kind | 级别 | 含义 |
|---|---|---|
| `paragraph_not_in_page` / `paragraph_integrity` | error | 段落未通过逐字一致性（拼装错误） |
| `unaccounted_lines` | warn | 存在未归类行（示例另列） |
| `formula_numbering` | warn | 公式编号断点或重复 |
| `reference_label_gaps` | warn | 参考文献编号缺失（并条） |
| `dangling_citations` | warn | 正文单号引用超过最大文献编号 |
| `low_confidence_tables` | warn | 低置信度表格需人工复核 |

## 3. result.json 附加

`status`(success/partial/blocked)、`verification`（QA 摘要）、`evidence`（几何后端）、
`uncertainty[]`、`sources[]`（文件+SHA-256+backend）、`change_log[]`（各阶段计数）、
`contract_map`（契约字段映射）、`slides`（生成时）、`document.docx`。
