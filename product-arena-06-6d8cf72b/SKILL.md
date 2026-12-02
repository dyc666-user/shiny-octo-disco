---
name: paper-notes-deck
description: 把一篇科研 PDF 变成与论文自身章节对齐的结构化阅读笔记：抽取章节与段落，按统一字段生成论文卡片，逐节提炼目的与要点，提取概念与缩写，所有条目保留页码、段号与逐字引文，输出 notes.md、notes.json、evidence.json、知识点 CSV，并生成带讲稿与真实渲染预览的可编辑 PPTX。适用于文献总结、结构化笔记、论文卡片、知识点清单与证据回链；不用于翻译全文或复现实验。
---

# paper-notes-deck：章节对齐的结构化阅读笔记

## 1. 用途与适用条件

把**有文本层的科研 PDF**（英文或中文，单栏或双栏）整理成一份可复核的笔记。核心不是压缩成一段摘要，而是：

- **对得上**：笔记骨架取自论文自身的章节顺序与编号，不套通用模板；
- **留得住**：研究问题、数据、方法、条件、发现、局限逐项落位，未报告就写未报告；
- **找得回**：每个字段与要点都是原文逐字句，附页码与段号，可回到 PDF 核对；
- **用得上**：同时给出 Markdown、JSON、CSV、证据 JSONL 和可编辑 PPTX，可检索、可比较、可继续加工。

不适用：纯扫描件（无 tesseract 时）、需要理解图表像素内容的任务、全文翻译（用 `paper-bilingual-translate`）、实验复现。

## 2. 输入与输出

输入（Harbor 约定）：

| 路径 | 内容 |
|---|---|
| `/input/case.json` | 案例标识、任务说明、`output_contract`（字段名可能是中文） |
| `/input/task.md` | 题面；用于判断是否需要幻灯片 |
| `/input/*.pdf` | 原论文，事实依据 |

输出（`/app/output`）：

| 文件 | 内容 |
|---|---|
| `result.json` | 主结果：`case_id`、`status`、`paper`、`card`、`section_notes`、`knowledge_points`、`evidence`、`verification`、`uncertainty`、`sources`、`change_log`、`slides`，以及按 `output_contract` 映射的字段 |
| `notes.md` | 人读版：卡片表格 + 逐节目的/要点 + 知识点 + 不确定项 |
| `notes.json` | 机读版笔记（卡片、章节、知识点、核验统计） |
| `card.json` | 仅论文卡片，便于多篇并排比较 |
| `evidence.json` | JSON array，每条证据包含 `eid/page/quote/role/ref/section/verified` |
| `knowledge_points.csv` | `id,concept,definition,kind,page,section,para` |
| `notes_deck.pptx` | 可编辑幻灯片（8 页），含讲稿与页级证据映射 |
| `speaker_notes.md` | 每页讲稿 |
| `slides.pdf` / `preview/slide-*.png` | 真实渲染预览（有 PowerPoint 或 LibreOffice 时） |

`status` 语义：`success` 关键字段齐全且引文全部逐字校验通过；`partial` 有字段未报告、引文未通过或幻灯片预览不可用（原因写入 `uncertainty`）；`blocked` 无 PDF 或无文本层，`status_reasons` 说明原因。

## 3. 调用

```bash
python3 scripts/paper_notes.py run \
  --case /input/case.json --input /input --work /app/work --out /app/output
python3 scripts/paper_notes.py verify --out /app/output --work /app/work   # 复检引文，0 通过
python3 scripts/selftest.py --out /app/output                              # 结构不变量
python3 scripts/paper_notes.py doctor                                      # 依赖自检
```

常用参数：`--deck auto|1|0`（默认 auto：契约或任务书出现 slides/讲稿时生成）、`--knowledge-limit 24`、`--no-tables`、`--no-figures`、`--no-render`。

一次完整运行（Attention 论文 15 页）实测约 4 秒，输出约 100 条证据、24 个知识点、8 页幻灯片。

## 4. 管线

1. **抽取**：`pdftotext -bbox` 得词框；按双栏/单栏重排阅读顺序；字号与编号识别标题层级；跨页段落合并，页眉页脚剔除。图片型页面在无 OCR 时标记 `no_text`。
2. **切节**：标题成节，正文段落按出现顺序归入最近一章；每段有 `S{节}-P{序}` 段号与页码。
3. **卡片**：`research_question / contributions / data / method / conditions / findings / metrics / limitations` 八个字段，用线索词与打分选句，候选句逐条过滤表区碎片、跨页半句、编号枚举。
4. **章节笔记**：每节取首句为目的，按“含数字 + 结果/方法/条件线索 + 长度适中”排序取前三条为要点；表题、图注按页范围归节。
5. **知识点**：定义句（`X is/refers to ...`）与缩写展开（`long short-term memory (LSTM)`），按概念归一化去重，保留首次出现位置。
6. **证据**：卡片、要点、知识点逐条转成 `{page, quote}`，与页面文本逐字比对；允许 PDF 连字符断行与多余空白，其余不通过即列入 `verification.failures`。
7. **多形态输出**：Markdown 对照、JSON/CSV 检索、PPTX 汇报；PPTX 每页写入讲稿与 `slide_evidence`。

字段定义、线索词与回退规则见 `references/FIELDS.md`；切节与打分细节见 `references/METHOD.md`。

## 5. 异常处理

| 情况 | 行为 |
|---|---|
| 无 PDF | `status=blocked`，`status_reasons=["no PDF under the input directory"]` |
| 无文本层且无 OCR | `status=blocked`，保留页数，提示安装 tesseract |
| 双栏错序 | 按列切分重排；列内仍错序时在 `uncertainty` 记录 |
| 超长论文 | 全量处理，不截断；章节多时幻灯片只取前 9 节，完整内容在 MD/JSON |
| 表格为图片 | 只记表题与页码，表内数据不臆测 |
| 引文校验失败 | 该条 `verified=false`，写入 `verification.failures`，整体 `partial` |
| 预览不可用 | `preview_status=unavailable` 并列原因，DOCX/PPTX 本体仍交付 |
| 契约字段名不同 | `contract.apply_contract` 做同义词映射，`contract_map` 记录来源与覆盖率 |

## 6. 文件清单

```
SKILL.md
scripts/paper_notes.py         CLI: run / verify / doctor
scripts/selftest.py            输出结构不变量检查
scripts/pn/                    抽取、切节、笔记、证据、契约、PPTX、渲染
scripts/pn/template_data.py    幻灯片模板（base64 字符串内嵌，不引入二进制资源）
references/FIELDS.md           字段字典与线索词
references/METHOD.md           切节、选句、去重、校验方法
references/OUTPUTS.md          result.json 与各产物的字段说明
references/LIMITS.md           实测记录、已知弱点、未验证项
references/EXAMPLE.md          最小示例的输入、调用与输出
examples/minimal/              合成示例（PDF 由 decode_example.py 从内嵌 base64 还原，输出为真实运行结果）
```

## 7. 自检与边界

- 运行后执行 `verify`（引文 0 未通过）与 `selftest`（字段、证据、幻灯片、契约一致性）；
- 笔记只写原文说过的话：字段缺失写“未报告”，不根据常识补数据、补年份、补指标；
- 幻灯片中的数字与正文同源，讲稿只解释页面内容，不引入新结论；
- 已知弱点：图表内部数据不可读、合并单元格表格、公式上下标在纯文本中会丢失（如 `10-9`）、无编号章节的层级判定依赖字号；
- 完整实测与未验证项见 `references/LIMITS.md`。
