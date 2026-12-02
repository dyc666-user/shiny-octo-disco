---
name: paper-knowledge-graph
description: 把一批论文（材料 JSON / JATS XML / PDF / 文本）构建成带证据的知识图谱：解析材料为段落清单（位置=来源段落 ID，PDF 回退标记为抽取页索引），由 Agent 按工作单写入实体/关系/合并操作，脚本强制逐字证据核验（无验证证据的节点与边不入图）、同名归一（缩写对自动链接）、同名异物不合并、跨篇数值冲突双方保留，并真实执行 ≥3 个查询（含案例问题），输出 graph.json、nodes/edges.csv、查询与证据、QA 报告和可选幻灯片。适用于文献知识图谱构建、跨篇实体对齐、证据绑定与图谱查询；不适用于无原文依据的自由生成。
---

# paper-knowledge-graph：证据绑定的文献知识图谱

本 Skill 把"从论文建图谱"拆成可检查的三步：**准备（脚本，含自动起草）→ 审改（Agent）→ 核验建图（脚本）**。
`prepare` 先由确定性模式生成 `graph_edits.auto.jsonl`：候选实体（类型推断，中英文）与高精度关系
（按 `assets/relation_types.csv` 端点类型约束过滤），每条都带逐字句子证据；**否定句不起草**、
作者块与表格碎片不起草、同名多类型拆成多个实体。
Agent 在其基础上审改：删除错误起草（`drop` 操作）、补充模式漏掉的关系与合并判断。
脚本负责解析材料、核验证据、归一合并、冲突留痕、执行查询（含"最高/最低"聚合）。**共现不是关系**：
每个节点与每条边都必须有逐字出自来源段落的证据，无验证证据的对象一律不入图，不靠自述。

**不得编造**：没有读到的内容不写；quote 不是逐字片段的条目被核验拒绝；不同论文的数值、条件、
样品绝不合并成一个结论；查不到的关系如实回答"无法确定"。

## 1. 何时使用

- 给定一批论文（`primary-material.json` / `secondary-material.json` / `material.json` /
  JATS XML / PDF / txt / md），要求构建实体—关系图谱并保留来源证据；
- 需要跨篇对齐（别名、缩写、同名冲突）与合并/不合并依据；
- 需要对图谱执行真实查询并展示结果子图与证据；
- 需要增量加入新论文且保留既有节点编号。

## 2. 输入与输出

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id`、任务说明、`output_contract`、可选 `questions`/`queries` |
| `/input/*-material.json`、`material.json` | 论文正文（JSON）；`*-material.json` 的文件名前缀即 `source_id` |
| `/input/corpus-manifest.json` | 各论文 DOI、作者、哈希、许可证；根 DOI/title/authors 只属于第一篇 |
| `/input/*.xml` | JATS 全文（段落位置为其段落 ID） |
| `/input/*.pdf` | 回退输入；位置记为**抽取页索引**，不声称是印刷页码 |
| `/app/work/paragraphs.jsonl` | 段落清单（`source_id`/`paragraph_id`/`section`/`text`） |
| `/app/work/graph_edits.jsonl` | **Agent 写入**的图操作，一行一条 |
| `/app/output/graph.json` | 主交付：节点、边、merge_log、non_merges、conflicts、统计 |
| `/app/output/nodes.csv`、`edges.csv` | 可查询的扁平导出 |
| `/app/output/queries.json`、`queries.md` | 已执行查询（≥3）、结果子图、证据、无法确定项 |
| `/app/output/kg_report.md`、`qa_report.json` | 人读报告与机读核验 |
| `/app/output/result.json` | 契约字段 + 状态 + 证据统计 + 不确定项 |
| `/app/output/kg_deck.pptx`、`slides.pdf`、`preview/` | 契约要求幻灯片时生成，附真实渲染预览 |

## 3. 流程与循环契约

```bash
# 1) 准备：解析材料 → 段落清单 + 自动起草 graph_edits.auto.jsonl（一次即可）
python3 /skills/weekly-skill/scripts/paper_kg.py prepare \
  --case /input/case.json --input /input --work /app/work --out /app/output

# 2) 读工作单审改：删除错误起草（drop 写入 graph_edits.jsonl），
#    补充模式漏掉的实体/关系/合并（8–14 段/批）
python3 /skills/weekly-skill/scripts/paper_kg.py worksheet --work /app/work --start 0 --count 12

# 3) 建图 + 核验 + 查询 + 导出（agent 操作与 auto 操作合并去重，agent 优先）
python3 /skills/weekly-skill/scripts/paper_kg.py apply --work /app/work --out /app/output
python3 /skills/weekly-skill/scripts/paper_kg.py verify --out /app/output

# 4) 修复：verify 退出码非 0 时，只修失败条目
python3 /skills/weekly-skill/scripts/paper_kg.py fixlist --work /app/work --out /app/output
```

**循环契约（必须遵守）**：

1. worksheet 每批打印"第 a–b 段（共 N 段，剩余 M 段）"；**即使预算不足也要先跑一次
   `apply`**——自动起草已保证一个证据完整的基线图；审改是加分项不是前提。
2. `verify` 退出码 0 才算完成：无错误级问题、有节点有边、已执行查询 ≥3。
3. 退出码非 0 时运行 `fixlist`：逐条列出失败操作（原因 + 相关段落原文），修正后重跑 `apply`+`verify`。
4. 预算纪律（64 次请求 / 900 秒）：`prepare`+`apply` 只需 2 次请求即有完整产出；
   剩余预算用于审改 auto 草稿（优先抽查 OUTPERFORMS/ACHIEVES 边的方向与数值）与回答案例问题。

增量加入新论文（保留既有节点编号）：

```bash
python3 /skills/weekly-skill/scripts/paper_kg.py update \
  --case /new/case.json --input /new --work /app/work2 --out /app/output2 --existing /app/output
# 按 worksheet 写图操作后：
python3 /skills/weekly-skill/scripts/paper_kg.py apply --work /app/work2 --out /app/output2 --existing /app/output
```

## 4. 图操作格式（唯一契约）

`graph_edits.jsonl` 一行一条操作：

```json
{"op":"entity","name":"ResNet","type":"method","aliases":["Residual Network"],
 "evidence":[{"source_id":"primary","paragraph_id":"p0005","quote":"逐字出自该段的短句"}]}
{"op":"relation","subject":"ResNet","relation":"OUTPERFORMS","object":"VGG",
 "value":"top-5 error 3.57%","condition":"on ImageNet test",
 "evidence":[{"source_id":"primary","paragraph_id":"p0012","quote":"逐字短句"}]}
{"op":"merge","from":"Residual Network","into":"ResNet","reason":"p0002 定义缩写对 Residual Network (ResNet)"}
{"op":"no_merge","a":"Delta (dataset, primary)","b":"Delta (augmentation, secondary)","reason":"同名异物"}
```

规则：

1. `type` ∈ `paper/researcher/material/method/task/metric/dataset/conclusion/other`；
   `relation` ∈ `PROPOSES/USES/EVALUATES_ON/OUTPERFORMS/IMPROVES/COMPARES_WITH/SUPPORTS/CONTRADICTS/REPORTS/ACHIEVES/BASED_ON/CAUSES/MEASURES/IS_A`（定义见 `assets/relation_types.csv`）。
2. **每条操作必须带 ≥1 条 evidence**；`quote` 必须逐字出自 `source_id`/`paragraph_id` 所指段落
   （空白/连字符差异可容忍）。全部证据都无法验证的实体/关系**不入图**（`entity_rejected`/`relation_rejected`，错误级）。
3. 同名消歧：同名不同义时先建两个 `type` 不同的实体（自动记录 `non_merges`），关系操作用
   `subject_type`/`object_type` 指明端点类型。
4. 合并：归一化同名（大小写/连字符/单复数）且类型相容自动合并并记录依据；语料中定义的缩写对
   （如 `Residual Network (ResNet)`）自动互链；其余合并必须显式 `merge` 且写明依据。
5. 冲突：同一（主体、关系、客体）在不同论文有不同数值/条件时，**两条边都保留**，记入
   `conflicts`，值绝不平均或融合。
6. 转述：quote 含引用标记（如 `[3]`、`(Smith et al., 2020)`）的边自动标 `attribution=reported`，
   与作者自述（`self`）区分。
7. 不要把 `primary` 的 DOI/作者套到 `secondary`；不要从行内公式/上下标推断未报告的数值。
8. **自动起草审改**：`graph_edits.auto.jsonl` 由确定性模式生成（`origin=auto`）。删除错误起草：
   向 `graph_edits.jsonl` 写 `{"op":"drop","subject":"X","relation":"R","object":"Y"}`；
   同名关系的 agent 操作自动覆盖同 (主,关系,客) 的 auto 操作。自动起草的局限：
   只做高精度线索；否定句、作者块、表格碎片已过滤，但方向与客体选择仍可能出错——
   优先抽查 OUTPERFORMS/ACHIEVES 边。

## 5. 查询

交互查询（`--text` 自由文本或结构化参数）：

```bash
python3 /skills/weekly-skill/scripts/paper_kg.py query --out /app/output --text "EchoBlock 是否优于 PlainNet？"
python3 /skills/weekly-skill/scripts/paper_kg.py query --out /app/output --subject EchoBlock --relation OUTPERFORMS
python3 /skills/weekly-skill/scripts/paper_kg.py query --out /app/output --path "Delta->PlainNet"
```

`apply` 自动执行案例 `questions`/`queries` 中的问题；不足 3 个时用默认查询补足
（最高度节点邻居 / 优劣关系全集 / 跨篇对齐节点证据等）。无证据支持的问题返回
`determined=false` 与说明，**不猜答案**。

## 6. 核验口径

`qa_report.json` 与 `verify` 检查：

- **证据**：每条 evidence 的 quote 与所指段落逐字比对（`exact`/`normalized`）；`evidence_verified/evidence_total` 必须 = 1；
- **入图门槛**：无任何已验证证据的实体/关系不入图（错误级）；
- **结构**：边引用存在的节点（orphan_edge 错误）；节点 id 唯一；
- **词表**：未知 type/relation 警告但保留；
- **消歧**：同名多端点未用 type hint 时警告并使用先建节点；
- **来源构成**：`node_origins`/`edge_origins` 分列 agent 与 auto（自动起草）数量；
- **段落覆盖**：`paragraph_coverage` = 被已验证证据引用的段落 / 总段落；
- **查询**：已执行 ≥3 个查询；无法确定的查询如实标注；
- **退出码**：`verify` 返回 0 当且仅当无错误级问题、有节点有边、查询 ≥3。

## 7. 异常处理

| 情况 | 信号 | 处置 |
|---|---|---|
| 无材料文件 | `status: blocked` | 如实写原因，不猜内容 |
| 材料解析为 0 段 | `status: blocked`，warnings 列出 | 检查格式；PDF 无文本层时如实报告 |
| quote 非逐字 | `evidence_unverified`（error） | `fixlist` 显示原段落，改写 quote 后重 apply |
| 同名异物 | `non_merges` + `ambiguous_name`（warn） | 用 `subject_type`/`object_type` 消歧 |
| 跨篇数值不同 | `conflicts` 组 | 双方保留，不合并；查询结果两组都展示 |
| 查询无证据 | `determined=false` | 如实回答无法确定 |
| 幻灯片渲染不可用 | `slides.preview_status=unavailable` | 保留 PPTX，如实写原因，不伪造预览 |
| 契约字段未覆盖 | `contract_map.fields[*].how=fallback:*` | 补写字段或说明无法提供 |

## 8. 完成前自检

1. `result.json` 可解析，`case_id` 与输入一致，`status` 与缺口一致；
2. `qa.evidence_verified == qa.evidence_total`，`qa.errors == 0`；
3. 每个节点/边有 ≥1 条已验证证据；`merge_log`/`non_merges`/`conflicts` 与实际处置一致；
4. `queries` ≥3，无法确定的查询有 `undetermined_note`；
5. `verify` 退出码 0；`scripts/selftest.py --out /app/output` 通过；
6. 生成幻灯片时 `preview_status=ok` 且 PNG 页数 = `slide_count`。

## 9. 最小示例

`examples/minimal/` 是**合成双论文**（标题含 SYNTHETIC）：同一方法 EchoBlock 在干净数据与
20% 标签噪声下得到不同准确率（跨篇冲突），`Delta` 在一篇是数据集、另一篇是增强方法（同名异物），
`Residual Network (ResNet)` 演示缩写对。复现：

```bash
python3 examples/make_example.py
python3 scripts/paper_kg.py prepare --case examples/minimal/case.json --input examples/minimal \
  --work examples/minimal/work --out examples/minimal/expected
# 把 examples/minimal/graph_edits.txt 复制为 work/graph_edits.jsonl 后：
python3 scripts/paper_kg.py apply --work examples/minimal/work --out examples/minimal/expected --deck 0 --no-render
python3 scripts/paper_kg.py verify --out examples/minimal/expected
```

`examples/minimal/expected/` 是这次运行的真实产物（18 节点、15 边、3 个跨篇节点、2 组冲突、
证据 47/47、段落覆盖 100%、3 个案例查询全部命中；其中 agent 操作 14 节点/11 边、自动起草补充
4 节点/4 边），只作接口示例，不代表任何正式案例成绩。**仅运行 prepare+apply（不写任何 agent
操作）也可得到 10 节点/7 边的基线图**，含跨篇对齐与 1 组冲突。

## 10. 文件与依赖

```
SKILL.md
scripts/paper_kg.py            CLI：prepare / worksheet / apply / run / verify / fixlist / query / update / doctor
scripts/selftest.py            输出结构一致性检查
scripts/kg/material.py         材料解析（JSON/JATS/XML/PDF/文本 → 段落清单）
scripts/kg/pdf_extract.py      PDF 文本层回退（抽取页索引，不冒充印刷页码）
scripts/kg/candidates.py       实体/关系候选与缩写对
scripts/kg/autodraft.py        确定性自动起草（graph_edits.auto.jsonl，全部带逐字证据）
scripts/kg/worksheet.py        分批工作单
scripts/kg/graph.py            图存储、归一合并、冲突检测、证据核验
scripts/kg/query.py            结构化/自由文本查询与默认查询
scripts/kg/export.py           graph.json、CSV、查询、QA、result.json 组装
scripts/kg/deck.py             可选幻灯片（讲稿 + 真实预览）
scripts/kg/pptx_lite.py、render.py、template_data.py、textio.py、contract.py
assets/entity_types.csv        9 类实体定义
assets/relation_types.csv      14 类关系定义（方向、主客体类型、线索词）
references/                    schema、方法、查询语义、限制、示例、BENCHMARK（实测与失败模式目录）
examples/minimal/              合成双论文示例（输入 + graph_edits.txt + expected/）
```

运行环境：Python 3.9+，仅标准库；PDF 输入需要 `pdftotext`（poppler）；幻灯片预览需要
PowerPoint 或 LibreOffice（不可用时如实标记）。无网络依赖。

## 11. 边界

- 位置以来源材料的段落 ID 为准（JATS/材料 JSON）；PDF 回退路径只提供抽取页索引；
- 实体与关系的**语义判断由 Agent 完成**；本 Skill 保证的是"有证据才入图、同名处置留痕、
  冲突不融合、查询不猜测"，不保证候选提示的完整性；
- 合并是保守的：只有归一化同名或语料显式缩写对才自动合并，其余由 Agent 显式给出依据；
- 行内公式/上下标已被线性化，不从其中推断未报告的数值；
- 不解析图片、补充附件与底层实验数据，相关数值一律不推断。
