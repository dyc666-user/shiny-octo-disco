# 字段字典与选取规则

论文卡片固定八个字段。每个字段的值是**一条原文句**（`metrics` 例外，是指标名列表），并附 `page`、`section`、`para`（段号）与 `why`（命中线索）。找不到合格句子时字段为空，`missing_fields` 记名，`uncertainty` 写“原文未明确报告”。

| 字段 | 含义 | 线索（正则摘要） | 选取偏好 |
|---|---|---|---|
| `research_question` | 研究问题或目标 | `we propose/present/study/investigate/address/introduce/describe`、`this paper/work`、`our goal/aim` | 摘要与引言优先 |
| `contributions` | 作者声明的贡献 | `we contribute`、`our contributions?`、`we propose/introduce` | 先找显式贡献句，再取摘要中第二句“we propose” |
| `data` | 数据、语料、评测集 | `datasets?/corpus/corpora/benchmarks?` | 必须同时出现 `we train/trained/evaluate/use/experiment`，避免把结果句当数据句 |
| `method` | 方法、模型、框架 | `we train/use/apply/adopt/build/design/segment/extract/construct/introduce/propose`、`architecture/algorithm/framework/method` | 优先在标题含 method/approach/architecture/model 的节内选句；排除含 `table` 的句子 |
| `conditions` | 训练与实验条件 | `learning rate/batch size/epochs/optimizer/dropout/warmup/label smoothing/beam size` | 需带具体设置，通常含数字 |
| `findings` | 带证据的主要发现 | `achiev*/improv*/outperform/reach/obtain/report/score/reduce/increase/surpass` | 需含数字；含指标名或 `%` 的句子再加权 |
| `metrics` | 评价指标名 | `BLEU/accuracy/F1/perplexity/mAP/IoU/error rate/top-1/top-5/ROUGE/METEOR/precision/recall/coverage/success rate/pass@k` | 全文扫描去重，保留首次出现页；不虚构未出现的指标 |
| `limitations` | 局限与前提 | 节标题含 limitation/discussion/future work，或结论节中的 `limitation/future work/however/only/cannot/do not transfer` | 先取局限节前三条，再退回结论节；确实没有则记“未找到” |

## 打分

`score = 3 × 命中线索数`；若该字段要求数字且句子含数字 `+4`，含指标名或 `%` 再 `+3`；长度 60–320 字符 `+1`；摘要/引言/结论中的句子 `+1`。只保留 `score > 0` 的候选，按分数降序取第一条未被前面字段使用的句子。

## 表区与碎片过滤

以下句子不进入候选池（避免把表格脚注当成结论）：

- 以小写字母开头（跨页断句的后半截）；
- 以 `Table N:` / `Figure N:` 开头（题注单独处理）；
- 含 `†`、`|` 或两个以上 `/`（表格行、编号枚举）；
- 数字字符占比超过 8%（表格式文本）；
- 长度小于 30 字符。

## 未报告与不确定

- `missing_fields` 中的字段：卡片留空，`notes.md` 写“未报告”，`uncertainty` 写“原文未明确报告，未填写”；
- 关键字段（研究问题、方法、发现、数据、条件）缺失会把整体状态降为 `partial`；
- 局限缺失不降级，但会在 `uncertainty` 标注“需人工确认”。
