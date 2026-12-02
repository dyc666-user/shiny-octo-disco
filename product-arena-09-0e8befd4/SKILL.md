---
name: paper-nanopub
description: 把论文中的关键结论拆成单一可判断的断言，为每条断言绑定原文最小证据片段与页码/段号，补齐论文、作者、年份、DOI 与文件哈希等来源元数据，执行过宽、缺主语、证据不符、否定错配、重复等质量检查，并导出 TriG、JSON-LD、claims.json、evidence.json 与可编辑汇报 PPTX。适用于纳米出版物生成、断言拆解、证据绑定、来源追溯与结构化导出；不用于全文翻译或实验复现。
---

# paper-nanopub：断言级纳米出版物

## 1. 用途

把一篇**有文本层的科研 PDF**转成一组可复核的纳米出版物。每条记录由三部分组成：断言（assertion）、来源（provenance）、发布信息（pubinfo），并满足四个要求：

- **拆得细**：一条断言只表达一个可判断真假的陈述；复合句按分号与转折连词切开，切不动就保留原句并在质量报告里标注；
- **对得上**：每条断言绑定同段落内的最小证据窗口，窗口必须覆盖断言里的全部数字，并与页面文本逐字比对；
- **追得回**：记录论文标题、作者、年份、DOI（若首页可检出）、文件名与 sha256，断言与证据都带页码和段号；
- **读得懂**：同时导出 TriG（四个命名图）与 JSON-LD，字段固定，下游可直接解析。

不适用：扫描件（无 tesseract 时）、需要读图表的定量断言、多跳推理、跨论文合并。

## 2. 输入与输出

输入：`/input/case.json`（含 `case_id`、`task`、`output_contract`）、`/input/task.md`、`/input/*.pdf`。

输出（`/app/output`）：

| 文件 | 内容 |
|---|---|
| `result.json` | `case_id`、`status`、`paper`、`document`、`claims`、`nanopubs`、`evidence`、`quality`、`formats`、`sources`、`uncertainty`、`change_log`，以及按契约映射的字段 |
| `claims.json` | JSON array, one item per assertion: 文本、页码、段号、主体/关系/宾语/数值/条件、置信度、证据对象 |
| `evidence.json` | JSON array, one item per evidence: 引文、页码、段号、是否逐字校验、直接/间接支撑、重叠度 |
| `nanopubs.trig` | TriG：每条纳米出版物含 Head、assertion、provenance、pubinfo 四个命名图 |
| `nanopubs.jsonld` | 同一内容的 JSON-LD（`@context` + `@graph`） |
| `qa_report.json` | 质量问题列表与汇总（按类型计数） |
| `claims.md` | 人读版：断言 + 框架 + 证据 + 状态 |
| `claims_deck.pptx` | 8 页可编辑汇报：断言表、证据卡、来源链、质量检查、导出结构 |
| `speaker_notes.md` / `slides.pdf` / `preview/*.png` | 讲稿与真实渲染预览 |

`status`：`success` 无错误级质量问题且证据全部校验通过；`partial` 有错误级问题、证据未通过或断言不足 3 条；`blocked` 无 PDF 或无文本层。

## 3. 调用

```bash
python3 scripts/paper_nanopub.py run \
  --case /input/case.json --input /input --work /app/work --out /app/output
python3 scripts/paper_nanopub.py verify --out /app/output --work /app/work
python3 scripts/validate_trig.py --trig /app/output/nanopubs.trig --jsonld /app/output/nanopubs.jsonld
python3 scripts/selftest.py --out /app/output
python3 scripts/paper_nanopub.py doctor
```

参数：`--deck auto|1|0`（auto：契约/任务书出现 slides、讲稿等字段时生成）、`--limit 40`（断言上限）、`--no-render`。

## 4. 管线

1. **抽取与切节**：`pdftotext -bbox` 取词框，双栏重排，字号与编号识别标题，段落编号 `S2-P1`，跨页段合并。
2. **候选句**：摘要、结果、讨论、结论优先；必须有结果类动词或“数字 + 指标”；过滤表格碎片（`†`、竖线、多斜杠、数字密度过高）、跨页半句与题注。
3. **原子化**：按 `;`、`whereas`、`while`、`, but` 切分，两侧都成形才切；`and` 仅当两侧都含数字或指标时切；切出的片段必须以大写字母开头且不少于 6 词。
4. **框架槽位**：取句中**最早出现**的关系动词（受控词表 20 类，含 predict/learn/generate/enable/generalize/encode 等），向前取主语（剥离子句、括号、`we/our`；代词/回指回指最近具体主语），向后取宾语（在 `by/over/than/after` 或数字处截断）；数值要求带单位或紧跟指标名；条件只保留含数据集或设置词的介词短语。
5. **证据绑定**：在同段落内找与断言词重叠最高的句子，向前后扩展到覆盖断言全部数字，长度上限 700 字符；与页面文本逐字比对，输出 `support=direct|partial|indirect`、`support_confidence` 与 `support_reasons`（数字/关系/主语/极性逐项说明）。
6. **质量检查**：过宽、缺主语、未知关系、无证据、证据未校验、证据缺数字、否定错配、证据过短、间接支撑、部分支撑、重复，共 11 类（见 `references/QA.md`）。
7. **序列化**：每条断言生成一个纳米出版物，四个命名图；IRI 为 `https://w3id.org/paper-nanopub/<sha12>/NPnnnn`，同一论文重复运行得到相同前缀。
8. **汇报**：8 页 PPTX，优先展示框架完整的断言；每页写讲稿与该页引用的证据。

字段、词表与判定规则见 `references/SCHEMA.md`、`references/METHOD.md`、`references/QA.md`。

## 5. 异常处理

| 情况 | 行为 |
|---|---|
| 无 PDF | `blocked`，`status_reasons` 写 `no PDF under the input directory` |
| 无文本层 | `blocked`，写明原因；不做 OCR 猜测 |
| 断言无主语 | 断言照常输出，`subject` 留空或 `this work`，进 `subject_missing` |
| 关系不在词表 | 记 `UNKNOWN`，不强行归类，进 `relation_unknown` |
| 找不到证据 | `no_evidence`（错误级），`status=partial` |
| 证据与数字不符 | `evidence_number_mismatch`（错误级） |
| 否定错配 | `polarity_mismatch`（错误级） |
| 扫描/图表数值 | 不抽取，写入 `uncertainty` |
| 预览不可用 | `preview_status=unavailable` 并写原因，PPTX 本体仍交付 |
| 契约字段名不同 | `contract.apply_contract` 同义词映射，`contract_map` 记录覆盖率 |

## 6. 文件清单

```
SKILL.md
scripts/paper_nanopub.py     CLI: run / verify / doctor
scripts/validate_trig.py     TriG 子集结构校验（前缀、命名图、语句终止）
scripts/selftest.py          输出不变量检查
scripts/npub/                抽取、切节、断言拆解、证据绑定、序列化、质量检查、PPTX、渲染
references/SCHEMA.md         TriG/JSON-LD 结构与关系词表
references/METHOD.md         候选、切分、框架、证据窗口规则
references/QA.md             质量问题代码、严重级别与处置
references/LIMITS.md         实测记录、已知弱点、未验证项
references/EXAMPLE.md        最小示例输入、调用与真实输出
examples/minimal/            合成示例（PDF 由 decode_example.py 内嵌还原，expected/ 为真实运行产物）
```

## 7. 自检与边界

- `verify`：重跑证据逐字校验，未通过应为 0；
- `validate_trig.py`：前缀齐全、每个命名图非空、语句以 `.` 或 `;` 终止、JSON-LD 节点数与纳米出版物数一致；
- `selftest.py`：断言数=纳米出版物数=证据行数、汇总计数一致、契约字段齐全；
- 断言不改写原文：拆分只切分、不润色；槽位空缺表示规则未抽出，不表示原文没有；
- 已知弱点：主语/宾语为启发式、不解析共指、不读图表内数值、条件短语可能缺失；完整清单见 `references/LIMITS.md`。
