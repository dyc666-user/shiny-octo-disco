# EXAMPLE：最小示例（合成，非平台案例）

`examples/minimal/` 是**合成双论文**，两个标题均含 "SYNTHETIC EXAMPLE"，内容为演示接口而编写，
不是任何正式案例的答案，也不代表平台成绩。

## 1. 输入

`make_example.py` 生成：

- `primary-material.json`：EchoBlock 原始论文（5 段）：干净数据上 88.1%，优于 PlainNet；
- `secondary-material.json`： revisit 论文（4 段）：20% 标签噪声下只有 71.4%，低于 PlainNet；
- `corpus-manifest.json`：两篇的 DOI、作者、许可证（合成值）；
- `material.json`：段落索引；
- `case.json`：契约字段（图谱/节点/边/查询/质量检查/状态）+ 3 个查询问题。

设计覆盖的考点：跨篇共享概念（EchoBlock、TinyVision-10、PlainNet）、跨篇数值冲突
（88.1% clean vs 71.4% noise）、同名异物（Delta：数据集 vs 增强方法）、
缩写对（Residual Network (ResNet)）、转述（`[3]` 报告的 86.2%）。

## 2. 调用

```bash
python3 examples/make_example.py
python3 scripts/paper_kg.py prepare --case examples/minimal/case.json --input examples/minimal \
  --work examples/minimal/work --out examples/minimal/expected
cp examples/minimal/graph_edits.txt examples/minimal/work/graph_edits.jsonl
python3 scripts/paper_kg.py apply --work examples/minimal/work --out examples/minimal/expected \
  --deck 0 --no-render
python3 scripts/paper_kg.py verify --out examples/minimal/expected
python3 scripts/selftest.py --out examples/minimal/expected
```

## 3. 实际输出（来自上面这次运行，v1.1.0）

```json
{"status": "success", "nodes": 18, "edges": 15, "cross_source": 3, "conflicts": 2,
 "evidence": "47/47", "node_origins": {"agent": 14, "auto": 4},
 "edge_origins": {"agent": 11, "auto": 4}, "coverage": 1.0, "queries": 3, "errors": 0}
```

- 跨篇节点：EchoBlock（method）、TinyVision-10（dataset）、PlainNet（method），来源均为 primary+secondary；
- 冲突组：CF001 EchoBlock ACHIEVES accuracy（88.1% clean @primary ｜ 71.4% noise @secondary）；
  CF002 PlainNet ACHIEVES accuracy（86.2% prior @primary ｜ 74.0% noise @secondary）；双方保留，未融合；
- 不得合并：Delta（dataset, primary）× Delta（method, secondary）——**自动起草阶段即按类型拆分为两个实体**，
  建图器记录 non_merge，Agent 另有显式 no_merge；
- 自动起草贡献 4 节点/4 边（含 Residual Network↔ResNet 缩写互链、跨来源证据汇集）；
- 3 个案例查询全部 determined 并带证据引用；
- 基线对照：不写任何 agent 操作（仅 prepare+apply）→ 10 节点/7 边/冲突 1 组/覆盖 88.9%。

`expected/` 含 `graph.json`、`nodes.csv`、`edges.csv`、`queries.json/md`、`kg_report.md`、
`qa_report.json`、`result.json`，均为纯文本，可删除后按上面命令复现。

## 4. 说明

- `graph_edits.txt` 是本次运行的图操作输入（示例），使用时需复制为 `work/graph_edits.jsonl`；
- 示例中的数值全部为虚构，仅用于演示冲突与合并的处置；
- 正式案例由平台提供，本目录不含任何正式案例材料或答案。
