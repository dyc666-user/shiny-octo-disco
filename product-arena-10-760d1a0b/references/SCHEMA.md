# SCHEMA：实体、关系与证据字段

## 1. 实体类型（assets/entity_types.csv）

| type | 含义 | 判定要点 |
|---|---|---|
| `paper` | 一篇具体论文/文档 | 用于 PROPOSES/REPORTS 的主体 |
| `researcher` | 研究者/团队 | 作者自述或转述他人时保留区分 |
| `material` | 材料/样品/化学体系 | **共享材料术语不等于同一样品** |
| `method` | 方法/模型/算法/流程 | 含优化器、模块、协议 |
| `task` | 科研任务/问题 | 分类、翻译、合成、诊断等 |
| `metric` | 指标/度量 | accuracy、BLEU、conductivity 等 |
| `dataset` | 数据集/语料/基准/数据库 | |
| `conclusion` | 结论/发现/论断 | 可带数值与条件 |
| `other` | 无法归类但确有证据 | 兜底，警告级 |

## 2. 关系类型（assets/relation_types.csv）

14 类受控关系：`PROPOSES / USES / EVALUATES_ON / OUTPERFORMS / IMPROVES / COMPARES_WITH /
SUPPORTS / CONTRADICTS / REPORTS / ACHIEVES / BASED_ON / CAUSES / MEASURES / IS_A`。
每类定义了方向（`subject->object` 或 `symmetric`）、允许的主/客体类型与英文线索词。
`OUTPERFORMS` 的方向固定为"主体优于客体"，不可反写；仅共现或综述转述不构成关系。

## 3. 节点字段（graph.json.nodes[]）

| 字段 | 含义 |
|---|---|
| `id` | `N0001` 起，**全局稳定**（增量更新不重排） |
| `name` / `canon` | 原始名 / 归一化名（小写、去标点、单复数、连字符） |
| `type` | 实体类型 |
| `aliases` | 别名（缩写、全称、异体） |
| `evidence[]` | `source_id`/`paragraph_id`/`quote`/`verified`/`match`/`section`（PDF 回退带 `extractor_page`） |
| `sources[]` | 出现过的 `source_id`/`paragraph_id` 列表（跨篇节点 >1 个 source_id） |
| `note` | 备注 |

## 4. 边字段（graph.json.edges[]）

| 字段 | 含义 |
|---|---|
| `id` | `R0001` 起，全局稳定 |
| `subject`/`object`（+`_name`） | 端点节点 id 与原名 |
| `relation` / `direction` | 关系与方向 |
| `value` / `condition` / `qualifier` | 数值、适用条件、限定语；**不同论文的值各自成边，不融合** |
| `evidence[]` | 同节点证据，另带 `support`（direct/indirect：引文中是否含关系线索） |
| `attribution` | `self`（含 we/our）/ `reported`（含引用标记）/ `unknown` |
| `support` | 取各证据最强档 |
| `conflict_group` | 冲突组编号（见下） |
| `sources` | 证据来源 source_id 集合 |

## 5. 合并与冲突

- `merge_log[]`：`auto_merge`（归一化同名/缩写对）或 `agent_merge`（显式依据），记录并入节点与理由；
- `non_merges[]`：同名异物（类型不同）或 Agent 显式 `no_merge`，记录双方与理由；
- `conflicts[]`：同一（subject, relation, object）在不同 source 下数值/条件不同：
  `variants[]` 逐条保留值、条件、来源与边 id，`resolution` 固定为"双方保留，不融合"。

## 6. 查询结果字段

`queries[]`：`label`、`origin`（case/auto）、`result`：
- `determined=true`：`edges[]`（含节点引用、值、证据引用）、`subgraph_nodes[]`、`edge_count`；
- `determined=false`：`undetermined_note` 说明原因；**不补写答案**。

## 7. QA 问题代码

| kind | 级别 | 含义 |
|---|---|---|
| `entity_no_evidence` / `relation_no_evidence` | error | 无证据，拒绝 |
| `evidence_unverified` | error | quote 未逐字命中段落 |
| `entity_rejected` / `relation_rejected` | error | 全部证据无法验证，未入图 |
| `orphan_edge` | error | 边引用不存在的节点 |
| `merge_rejected` / `merge_unresolvable` | error | 类型不兼容或端点缺失的合并 |
| `entity_type_unknown` / `relation_type_unknown` | warn | 词表外类型，保留 |
| `auto_node` | warn | 关系端点未显式建实体 |
| `ambiguous_name` | warn | 同名多端点未给 type hint |
| `unknown_op` | warn | 无法识别的操作 |
