# 知识图谱构建报告

- 节点 21，边 15，跨篇对齐节点 3
- 类型分布：paper=3，method=10，task=1，metric=1，dataset=2，conclusion=2，other=2
- 合并记录 8 条；不得合并 3 条；跨篇冲突 2 组
- 证据核验 50/50 通过；错误级问题 0 条
- 来源构成：节点 agent=14/auto=7，边 agent=11/auto=4
- 段落覆盖：9/9（100%）段落被图谱证据引用

## 合并依据（节选）

- EchoBlock → N0001：normalized name match
- EchoBlock → N0001：normalized name match
- PlainNet → N0003：normalized name match
- TinyVision-10 → N0002：normalized name match
- Delta → N0009：normalized name match
- Residual Network → N0005：acronym pair defined in corpus
- ResNet → N0005：normalized name match
- accuracy → N0004：normalized name match

## 不得合并（同名异物 / 仅共享通用术语）

- N0009 × N0010：same normalized name, different types (dataset vs method)
- Delta (dataset, primary) × Delta (augmentation method, secondary)：同名异物：primary 中 Delta 是评测数据集，secondary 中 Delta 是数据增强方法，类型与所指均不同
- N0009 × N0015：same normalized name, different types (dataset vs method)

## 跨篇冲突（双方保留，不合成一个结论）

- [CF001] EchoBlock —ACHIEVES→ accuracy：
  - R0002：值 88.1%，条件 TinyVision-10 clean test split，来源 primary
  - R0008：值 71.4%，条件 TinyVision-10 with 20% label noise，来源 secondary
- [CF002] PlainNet —ACHIEVES→ accuracy：
  - R0007：值 86.2%，条件 TinyVision-10, as reported by prior work，来源 primary
  - R0009：值 74.0%，条件 TinyVision-10 with 20% label noise，来源 secondary

## 查询

已执行 3 个查询，详见 `queries.md`。