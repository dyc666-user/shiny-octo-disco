# 核验口径

`qa_report.json` 与 `result.json.qa` 的每个数字都能从 `segments.json` 与 `translations.jsonl` 复算。
检查分三级：`error`（必须修）、`warn`（建议修）、`review`（人工判断，不作结论）。

## 1. 覆盖率

- `coverage = translated / segments`；
- `missing_ids` 列出未提供的段号，最多 50 条；
- `duplicate_ids` 同一段号出现多次时列出，只保留第一条；
- `extra_ids` 译文中存在但段表中没有的 id，说明段号写错。

未译段落不会被静默丢弃：`bilingual.md` 与 DOCX 中保留 `[未译]` 占位。

## 2. 占位符

对每段回填 `⟦Tn⟧` 并检查：

| 情况 | 判定 |
|---|---|
| 译文缺少某个 `⟦Tn⟧` | `error: placeholder`，`missing=[...]` |
| 同一标记出现多次 | `error: placeholder`，`duplicated=[...]` |
| 出现段表中不存在的标记 | `error: placeholder`，`unknown=[...]` |
| 回填后仍残留 `⟦Tn⟧` | `error: placeholder_left` |

## 3. 数字与引用

- 数字：源文与译文分别抽取（含单位），排序后比较集合；
- 引用：`[13]`、`[35, 2, 5]`、`(Smith et al., 2020)` 分别抽取比较；
- 不一致即 `error: number_mismatch` / `citation_mismatch`，并给出前 6 个差异项；
- 常见原因：手写数字而没有使用占位符，或占位符被漏掉。

## 4. 术语

- `glossary_compliance = 1 - 缺失次数 / 出现次数`；
- 逐段检查锁定术语：源文出现而译文未出现锁定译名 → `error: glossary`；
- 例外：译文直接保留英文术语（如 `Transformer`）视为通过。

## 5. 语言与否定

- `cjk_ratio` 低于 0.25 且译文长度 >20 → `warn: not_chinese`，提示可能未真正翻译；
- 源文有否定词（not/never/without/…）而译文无否定词（不/未/无/…）→ `review: negation`；
- 译文否定词数量超过源文两倍以上 → `review: negation`，可能是双重否定或误译；
- `review` 只提示人工核对，不计入 `errors`，也不改写译文。

## 6. 退出码

`paper_translate.py verify --out`：

- `0`：无 `error` 且无缺段；
- `1`：仍有缺段或 `error`；
- `2`：缺少 `segments.json` 或 `qa_report.json`（未运行 `apply`）。

## 7. 建议的修复顺序

1. 先补缺段（覆盖率），再修占位符与数字（正确性），最后处理术语；
2. 术语报错时先看 `glossary.csv` 是否译名不当，而不是改译文迁就；
3. `review` 项逐条人工判断，必要时在 `translations.jsonl` 的 `notes` 写明保留原文的理由；
4. 修完重跑 `apply`（会重新生成 DOCX/Markdown/result.json）与 `verify`。
