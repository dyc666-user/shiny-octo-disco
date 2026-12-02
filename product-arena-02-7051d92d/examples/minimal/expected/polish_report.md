# 学术语言润色报告

- 稿件：`manuscript.md`（en，12 句）
- 状态：**success**
- 处理：12 句，修改 10 句，回退 0 句，未改 2 句，编辑 13 处
- 逐句台账：`sentence_ledger.json`（12 条，含未改句）
- 来源锚点：`source_map.json`（9 个数字/引用/图表 token）
- 保护性校验：数字 True，引用 True，图表指向 True，限定词 True，量词 True，强度 True，否定 True
- 二次回读稳定性：0 处（0 表示再跑一遍不会继续改）
- 修改类型：grammar 6，register 1，terminology 2，typography 2，wordiness 2

## 逐句修改

| ID | 位置 | 状态 | 原文 | 改文 | 类型 / 理由 |
|---|---|---|---|---|---|
| C1 | Abstract | applied | The results shows that the proposed method significantly improve the accuracy on the benc… | The results show that the proposed method significantly improves the accuracy on the benc… | grammar：subject-verb agreement |
| C2 | Abstract | applied | We utilize a large number of samples in order to evaluate the model. | We use many samples to evaluate the model. | register, wordiness：concise phrasing; plain academic verb 'use' |
| C3 | Abstract | applied | The model was trained on 1,000 images for 20 epoch at a learning rate of 0.001. | The model was trained on 1,000 images for 20 epochs at a learning rate of 0.001. | grammar：countable noun after a number > 1 |
| C4 | Abstract | applied | Accuracy was 92.5 % on the test set (Fig. 2). | Accuracy was 92.5% on the test set (Fig. 2). | typography：no space between number and percent sign |
| C5 | Abstract | applied | These findings suggests that the approach is very effective. | These findings suggest that the approach is very effective. | grammar：subject-verb agreement |
| C6 | Abstract | applied | A hour was needed for training. | An hour was needed for training. | grammar：use 'an' before a silent h |
| C7 | Abstract | applied | We use multi head attention in the encoder. | We use multi-head attention in the encoder. | terminology：glossary: keep one canonical form |
| C8 | Methods | applied | We use multi head attention and a CNN encoder. | We use multi-head attention and a CNN encoder. | terminology：glossary: keep one canonical form |
| C9 | Methods | applied | The CNN model was trained with 5mL batches. | The CNN model was trained with 5 mL batches. | typography：space between number and unit |
| C10 | Methods | applied | Our results indicates that the method may reduce the error rate by 15% [12, 13]. | Our results indicate that the method may reduce the error rate by 15% [12, 13]. | grammar：subject-verb agreement |

## 需人工确认（未自动修改）

- S2（Abstract）`significantly`：check whether statistical significance is reported
- S6（Abstract）`very`：intensifier: check whether the strength is intended

## 术语

| 原写法 | 统一为 | 次数 | 来源 | 状态 |
|---|---|---|---|---|
| multi head attention | multi-head attention | 2 | glossary | applied |

## 边界与待确认

- 2 处语气/断言需人工确认，未自动改写

## 自查

- `python3 scripts/polish.py check --out <out>` 重新核对文件与不变量。
- 原文与改文逐句对照见 `changes.csv` 与 `changes.json`；全句状态见 `sentence_ledger.json`；数字、引用、图表指向、量词、强度与限定词在 `qa_report.json`；token 级来源见 `source_map.json`。
