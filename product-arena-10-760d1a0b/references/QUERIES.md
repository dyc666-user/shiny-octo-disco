# QUERIES：查询语义与示例

## 1. 结构化参数

| 参数 | 含义 |
|---|---|
| `--subject X` | 端点为 X 的边（主体或客体） |
| `--object Y` | 端点为 Y 的边 |
| `--relation R` | 指定关系类型（14 类受控词表） |
| `--type T` | 端点类型含 T 的边 |
| `--source S` | 证据来源含 S 的边 |
| `--neighbors X` | X 的全部邻边（一度） |
| `--path "A->B"` | A 到 B 的最短路径（BFS，深度 ≤3） |
| `--text "..."` | 自由文本：实体名匹配 + 关系关键词推断 |

自由文本关系关键词覆盖中英双语：优于/outperform、改进/improve、比较/compare、矛盾/contradict、
支持/support、使用/use、提出/propose、评测/evaluate、达到/achieve、报告/report、基于/based on、
导致/cause、测量/measure、是什么/is a。

## 2. 结果语义

- `determined=true`：返回命中边（含节点引用、值、条件、attribution、support、冲突组）与证据引用
  （`source_id`/`paragraph_id`/引文摘要/verified）；
- `determined=false`：返回 `undetermined_note`；**查询无证据不是错误，如实报告，不猜测**；
- 冲突组的边在结果中成组出现，双方的值与来源都展示。

## 3. 自动执行的查询

`apply` 先执行案例 `questions`/`queries`（`origin=case`）；不足 3 个时按序补足（`origin=auto`）：

1. 最高度节点的邻居；
2. 全部 OUTPERFORMS/IMPROVES 边；
3. 一个跨篇对齐节点及其各篇证据；
4. 最常见实体类型的全部关系；
5. 出现次数最多关系类型的全部边。

## 4. 合成示例中的真实输出

- `EchoBlock 在 TinyVision-10 上达到多少准确率？` → 命中 2 条 ACHIEVES 边
  （88.1% clean @primary ｜ 71.4% 20% noise @secondary，冲突组 CF001，两组数值都展示）；
- `EchoBlock 是否优于 PlainNet？` → 命中 1 条 OUTPERFORMS 边（clean 条件，证据 p0004）；
- `EchoBlock 使用了哪些技术或组件？` → 命中 2 条 USES 边（depthwise convolutions、Adam optimizer）。
