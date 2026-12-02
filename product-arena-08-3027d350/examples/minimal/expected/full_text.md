# GridFormer: A Tiny Parser-Friendly Model for Demonstration

作者（启发式）：A. Example, B. Sample and C. Demo

- 源文件：`paper.pdf`（3 页）
- 阅读顺序：columns 页按左栏→右栏重建；其余为 poppler 文本层顺序；每段带页码与行号可回查

> 段落按版面阅读顺序排列；`[p.N]` 为页面标记，`§` 为章节。页眉页脚与脚注单列在文末，未混入正文。

## 摘要

We present GridFormer, a deliberately small model whose document is laid out
to exercise structural parsing. On the synthetic GridBench split it reaches
73.5% accuracy, 2.1 points above the baseline. All numbers are invented.

## §S1 Abstract（p.1–1）

[p.1] We present GridFormer, a deliberately small model whose document is laid out to exercise structural parsing. On the synthetic GridBench split it reaches 73.5% accuracy, 2.1 points above the baseline. All numbers are invented.

## §S2 1 Introduction（p.1–2）

[p.1] Parsing a scientific PDF is not only a text task: reading order, table cells and formula numbers must stay traceable to the page. This document is synthetic and exists only to show the interface [1]. The toy scoring rule is score = sum_i w_i * x_i + b (1) where w_i is a learned weight and b a bias term.

[p.1] Synthetic footnote: this line is invented and belongs to the footnote zone.

## §S3 2 Method（p.2–2）

[p.2] GridFormer stacks two gated blocks followed by a linear head. Training uses the Adam optimizer with a learning rate of 0.002 for 30 epochs on one GPU.

## §S4 2.1 Implementation（p.2–2）

[p.2] The block is implemented in 40 lines of pseudocode. We release no real code; the listing itself is the demo.

## §S5 3 Results（p.2–3）

[p.2] Table 1: Synthetic accuracy on GridBench (invented numbers). Model

[p.2] Figure 1: The two-block architecture of GridFormer. The improvement is 2.1 points, computed from Table 1 [2].

## §S6 4 Conclusion（p.3–3）

[p.3] GridFormer is a placeholder and claims nothing beyond the demonstration.

## §S7 References（p.3–3）

[p.3] [1] A. Example. A toy reference for the demonstration. Example Press, 2024. [2] B. Sample. Another invented citation for the interface. Demo Journal, 2023.

## 页眉页脚（已从正文分离）

- SYNTHETIC EXAMPLE - INTERFACE DEMO（repeated on 3/3 pages in top zone）

## 脚注候选

- [p.1] Synthetic footnote: this line is invented and belongs to the footnote zone.
