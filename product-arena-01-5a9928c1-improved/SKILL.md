---
name: paper-bilingual-translate
description: 把科研 PDF 逐段译成中文并保留页级、句级证据：先抽取段落、表格题注与图注，锁定术语表，用占位符保护数字、单位、公式、引用与图表编号，再由 Agent 按自适应批次断点续译，最后由脚本核验覆盖率、术语一致率、数字引用、句级对齐、译法依据与限定逻辑关系，产出可编辑的双语 DOCX、Markdown、术语表与 QA 报告。适用于文献翻译、双语对照、术语一致性检查；不适用于无原文依据的自由写作。
---

# paper-bilingual-translate：段落级双语翻译与可核验交付

本 Skill 把“翻译一篇论文”拆成可检查的三步：**准备（脚本）→ 翻译（Agent）→ 核验（脚本）**。
脚本负责切段、锁术语、保护不可译片段、对齐与验收；Agent 负责把每段的 `source_masked` 译成中文，
原样保留 `⟦Tn⟧` 占位符，并给出多句段的 `sentence_zh`、简短 `rationale` 与 `uncertainty`。译文是否漏段、
术语是否统一、数字与引用是否被改动、句级证据是否齐全，都由脚本判定，不靠自述。

**不得编造**：没有读到的内容不写；未译段落标 `[未译]`；无法判断的译法写入 `uncertainty`，不冒充已确定。

## 1. 何时使用

- 给定一篇（或指定段落区间的）PDF，要求中文译文、双语对照、术语表或译文核验；
- 需要每段译文能回到原文页码与段号；
- 需要可编辑交付物（DOCX）与机器可读结果（`result.json`）；
- 契约中出现 `translation / bilingual / glossary / segments / 术语 / 译文 / 对照` 等字段。

不适用：无文本层且无 OCR 的扫描件（会返回 `blocked`）、纯图片表格的数值读取、要求文学化改写的任务。

## 2. 输入与输出

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id`、任务说明、`output_contract`、可选 `glossary` 路径 |
| `/input/task.md` | 任务书；语言、范围、术语要求以它为准 |
| `/input/*.pdf` | 原文；事实依据 |
| `/app/work/segments.jsonl` | 段落、表题、表头、图注的切分结果（含 `source_masked`、`tokens`） |
| `/app/work/glossary.csv` | 术语表（`term,zh,notes,count,status`），`status=locked` 的行会被强制校验 |
| `/app/work/worksheet.md` | 当前批次的工作单（原文 + 占位符对照） |
| `/app/work/translations.jsonl` | **Agent 写入**的译文，一行一段 |
| `/app/output/result.json` | 主交付：`case_id`、状态、译文、术语、QA、证据、契约映射 |
| `/app/output/bilingual.md` | 全文双语对照（先原文后译文，带段号与页码） |
| `/app/output/bilingual.docx` | 可编辑双语稿：原文灰底、译文正文、术语表、表格 |
| `/app/output/segments.json` | 段级与句级对齐（页码范围、原句 ID、译文句、译法依据、不确定项、状态、术语） |
| `/app/output/glossary.csv`、`qa_report.json` | 术语表与核验报告 |
| `/app/output/slides.pptx`、`speaker_notes.md`、`preview/` | 仅在契约要求幻灯片时生成，附真实预览 |

## 3. 三步流程

```bash
# 1) 准备：切段、抽术语、保护占位符（一次即可，约 2–5 秒/篇）
python3 /skills/weekly-skill/scripts/paper_translate.py prepare \
  --case /input/case.json --input /input --work /app/work --out /app/output

# 2) 续译：每次只取未完成段落；短段合批，单批源文不超过 7000 字符
python3 /skills/weekly-skill/scripts/paper_translate.py next \
  --work /app/work --count 20 --max-chars 7000
# 按工作单把译文追加到 translations.jsonl；重复调用 next 直到输出 COMPLETE。

# 每完成 1–2 批先保存可检查的中间交付，避免超时丢失全部结果：
python3 /skills/weekly-skill/scripts/paper_translate.py apply \
  --work /app/work --out /app/output --no-docx --no-render --deck 0

# 3) 最终交付：核验 + 生成 DOCX/Markdown/结果与可用预览
python3 /skills/weekly-skill/scripts/paper_translate.py apply --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/paper_translate.py verify --out /app/output
```

一次跑完（没有译文时输出 `blocked` 与全量 `[未译]` 对照，不伪造译文）：

```bash
python3 /skills/weekly-skill/scripts/paper_translate.py run \
  --case /input/case.json --input /input --work /app/work --out /app/output
```

### 译文格式（唯一契约）

`/app/work/translations.jsonl`，一行一段，**id 必须与 segments.jsonl 完全一致**：

```json
{"id":"S2-P1","sentence_zh":["主流的序列转换模型基于……⟦T1⟧ BLEU……。"],"rationale":"sequence transduction 统一译为序列转换；保留数值与 BLEU。","uncertainty":[]}
```

规则：

1. `zh` 中保留 `⟦Tn⟧` 占位符，**不要重写数字、引用、公式、图表编号**；占位符缺失、重复或残留都会判错。
2. 段内所有锁定术语必须使用 `glossary.csv` 中的译名；脚本逐段检查，缺失即报错。
3. 长段已在句界切分（`S2-P1.1`、`S2-P1.2`），逐段翻译可避免截断；跨页余句单独成段，不要合并。
4. 多句段必须提供 `sentence_zh`，顺序与 `source_sentences` 一致；此时可省略完整 `zh`，脚本按顺序合成，避免重复输出占用 token。单句段只写 `zh` 即可，脚本自动一对一连接。也可用显式 `alignment` 指定 `source_sentence_id`，未知句 ID 会判错。
5. `rationale` 用一句短文说明关键术语、否定/限定、因果/让步或占位符处理依据；不得写“翻译准确”这类不可核验自述。`uncertainty` 列出译法不确定项，没有则为 `[]`。
6. 译不准的片段保留原文并写明理由，同时写入 `uncertainty`；不要猜测。
7. 不要新增 id、不要合并段落、不要翻译参考文献条目（默认不进入段表）。修订已有译文时编辑原行，不要追加同 ID 的第二行；重复或越界 ID 均为错误。

### 术语表

`glossary.csv` 列：`term,zh,notes,count,status`。`status` 取 `locked`（强制）、`proposed`（建议）、`new`（待定）。
`assets/glossary_seed.csv` 提供 48 条常见科研术语的锁定译名；可用 `--glossary your.csv` 覆盖或追加。
领域术语建议在 `prepare` 后手工补 `zh` 并把 `status` 改为 `locked`，再 `apply`。

## 4. 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--limit N` | 0 | 只处理前 N 段（按优先级），用于长文或时间受限 |
| `--batch-size N` | 10 | `prepare` 生成的初始工作单批次 |
| `next --count N` | 20 | 续译单批最大段数；短表行自动合批 |
| `next --max-chars N` | 7000 | 续译单批源文字符预算；长段优先保证不截断 |
| `--min-term-count N` | 3 | 术语候选的最小出现次数 |
| `--max-segment-chars N` | 1400 | 超长段落按句界切分 |
| `--no-tables` / `--no-figures` | 关 | 跳过表题/表头/图注 |
| `--deck auto\|0\|1` | auto | `auto` 仅在契约或任务书要求幻灯片时生成 |
| `--no-docx` / `--no-render` | 关 | 跳过 DOCX 或跳过 PDF/PNG 预览 |

## 5. 核验口径

`qa_report.json` 与 `result.json.qa` 给出：

- **覆盖率**：已译段 / 总段；`missing_ids` 列出缺口；
- **占位符**：每段 `⟦Tn⟧` 是否全部回填且未重复（错误级）；
- **数字/引用一致性**：源文与译文抽取的数值、`[n]` 引用集合必须相同（错误级）；
- **术语一致率**：锁定术语在译文中出现的比例（错误级，逐段列出缺失项）；
- **语言比例**：CJK 占比过低提示“未真正翻译”（警告级）；
- **句级证据**：`source_sentences` 保留原句 ID，`sentence_alignment` 连接译文句，`translation_basis` 记录译法依据；报告 `alignment_coverage` 与 `rationale_coverage`；
- **ID 完整性**：重复 ID、越界 ID、显式对齐到未知句 ID 均为错误；
- **否定/限定/逻辑关系**：否定、程度限定、因果、让步与转折线索缺失时列入人工复核（review 级，不作结论）。

`verify` 退出码非 0 表示仍有缺口或错误，应逐条修复后重跑 `apply`。`scripts/regression.py` 另用合成数据测试续译、跨页、占位符、句级对齐与 ID 验收；它不是正式案例成绩。

## 6. 异常处理

| 情况 | 信号 | 处置 |
|---|---|---|
| 无文本层 | `status: blocked`，`status_reasons` 含 no text layer | 有 tesseract 时自动 OCR 并标注；没有则如实 blocked |
| 加密/损坏 PDF | 抽取报错、页数为 0 | 写 blocked 与原始错误，不猜内容 |
| 双栏/跨页 | `reading_order.mode=columns`，段号带 `.1/.2` | 按段翻译，不合并跨页余句 |
| 表格为图片 | `tables=[]` | 在图注段说明“表格为图片，未解析”，不编造表头 |
| 术语缺失 | `qa.issues[].kind=glossary` | 按提示把译名改为锁定译名，或补充 `glossary.csv` |
| 数字/引用不一致 | `kind=number_mismatch/citation_mismatch` | 用 `⟦Tn⟧` 替换手写数字后重译该段 |
| 渲染不可用 | `translation.docx.status=unavailable` | 保留 DOCX，如实写明原因；不得伪造预览 |
| 契约字段未覆盖 | `contract_map.fields[*].how=fallback:*` | 补写该字段或说明无法提供 |

## 7. 完成前自检

1. `result.json` 可解析，`case_id` 与输入一致，`status` 与缺口一致；
2. `qa.coverage` 达到任务要求；未译段落全部列在 `missing_ids`；
3. `qa.errors == 0`，`qa.glossary_compliance` 为 1.0（或逐条说明）；
4. 每段 `segments.json` 有 `page/page_end`、原句 ID 与句级对齐；多句段应对齐完整，`translation_basis` 说明关键译法；
5. `python3 scripts/selftest.py --out /app/output` 与 `python3 scripts/regression.py` 均通过；
6. DOCX 可打开（本机可用 `python -c "import docx; docx.Document('bilingual.docx')"` 验证）；
7. 生成幻灯片时，`preview/` 页数与 `slides.slide_count` 一致，`preview_status=ok`。

## 8. 最小示例

`examples/minimal/` 是**合成文档**（页眉标注 SYNTHETIC），演示完整接口：

```bash
python3 examples/decode_example.py
python3 scripts/paper_translate.py run \
  --case examples/minimal/case.json --input examples/minimal \
  --work examples/minimal/work --out examples/minimal/expected --no-render --deck 0
```

`examples/minimal/expected/` 是这次运行的真实产物，只作接口示例，不代表任何正式案例的成绩。

## 9. 文件与依赖

```
SKILL.md
scripts/paper_translate.py       CLI：prepare / worksheet / next / apply / run / verify / doctor
scripts/selftest.py              输出结构、页码范围、句级对齐与译法字段检查
scripts/regression.py            合成回归：续译、跨页、ID、占位符、句级证据
scripts/tr/extract.py            pdftotext 抽取、双栏重排、OCR 回退
scripts/tr/segment.py            标题与段落切分
scripts/tr/tables.py             表格区域与单元格恢复
scripts/tr/segments.py           翻译单元（段号、句子、占位符）
scripts/tr/protect.py            数字/引用/公式/链接占位符
scripts/tr/glossary.py           术语抽取、锁定与强制校验
scripts/tr/qa.py                 覆盖率、占位符、数字、引用、术语、否定检查
scripts/tr/docx_lite.py          无依赖 DOCX 写入
scripts/tr/bilingual.py          Markdown/DOCX/result.json 组装
scripts/tr/deck.py               可选汇报幻灯片（含讲稿与页级证据）
scripts/tr/render.py             PPTX → PDF/PNG 真实预览
scripts/tr/render_docx.py        DOCX → PDF/PNG（Word COM 或 LibreOffice）
assets/glossary_seed.csv         48 条锁定术语
scripts/tr/template_data.py     幻灯片模板（base64 内嵌在 .py，避免二进制资源）
references/                      方法、字段、术语表、核验、限制、示例、BENCHMARK（批次对照与回归）
examples/minimal/                合成示例（PDF 由 decode_example.py 内嵌还原、case.json、expected/）
```

运行环境：Python 3.9+，抽取与 DOCX/PPTX 写入仅用标准库；需要 `pdftotext`（poppler）；
可选 `tesseract`（OCR）、`soffice` 或 Word（DOCX 预览）、PowerPoint 或 LibreOffice（幻灯片预览）。
无网络依赖。

## 10. 边界

- 只翻译文本层可读的内容；扫描件依赖 OCR，字符误差会降低引用可核验性；
- 表格按文字层重建，合并单元格为近似；图片型表格只译题注，不译表内数据；
- 公式保留原字符与编号，不做 LaTeX 转换，不判断数学正确性；
- 参考文献条目不翻译（保留原文），需要时用 `--include-references` 扩展；
- 译文质量由 Agent 决定；本 Skill 保证的是“不漏段、术语统一、数字引用不变、可回查”，不保证文风。
