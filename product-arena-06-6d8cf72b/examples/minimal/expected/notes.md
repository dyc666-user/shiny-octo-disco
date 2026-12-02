# NoteNet: A Synthetic Paper for Structured Reading Notes：结构化阅读笔记

- 源文件：`paper.pdf`（2 页）
- 章节：5；知识点：3；证据：19 条（未通过 0）
- 运行状态：`success`

> 每个字段与要点都是原文逐字句，后附页码与段号；未报告项标 `未报告`，不补写。

## 论文卡片

| 字段 | 内容 | 位置 |
|---|---|---|
| 研究问题 | We study whether structured reading notes can keep a paper's own section order and page anchors. | p.1 · S1 |
| 主要贡献 | 未报告 | — |
| 数据与评测集 | On a synthetic benchmark of 12 papers, notes built by NoteNet recover 92% of key claims with page anchors, 8 points above a flat summary baseline. | p.1 · S1 |
| 方法与模型 | We segment the paper by headings and font size, then fill one card per field and keep every value as a verbatim sentence with its page and paragraph id. | p.1 · S3 |
| 训练与实验条件 | All runs use the Adam optimizer with a learning rate of 0.001 for 20 epochs. | p.1 · S3 |
| 主要发现 | Notes built by NoteNet reach 92% claim coverage and 0 unverified quotes, against 74% coverage for a flat summary baseline. | p.1 · S4 |
| 指标 | coverage | p.1 |
| 局限 | The evaluation is synthetic and small: 12 invented papers with clean headings. | p.2 · S6 |

## 章节笔记

### S2 Introduction（p.1–1，1 段）

**目的**：Reading notes often lose the paper's own structure: a flat summary mixes results with background and drops the page where each claim was made.  
<sub>p.1 · S2-P1</sub>

**要点**：
- This document is synthetic and exists only to show the interface.  
  <sub>p.1 · S2-P1</sub>

图表：Table 1

### S3 Approach（p.1–1，1 段）

**目的**：We segment the paper by headings and font size, then fill one card per field and keep every value as a verbatim sentence with its page and paragraph id.  
<sub>p.1 · S3-P1</sub>

**要点**：
- All runs use the Adam optimizer with a learning rate of 0.001 for 20 epochs.  
  <sub>p.1 · S3-P1</sub>

图表：Table 1

### S4 Experiments（p.1–1，1 段）

**目的**：We evaluate on 12 synthetic papers.  
<sub>p.1 · S4-P1</sub>

**要点**：
- Notes built by NoteNet reach 92% claim coverage and 0 unverified quotes, against 74% coverage for a flat summary baseline.  
  <sub>p.1 · S4-P1</sub>
- Numbers are invented for the example.  
  <sub>p.1 · S4-P1</sub>

图表：Table 1

### S6 Limitations（p.2–2，1 段）

**目的**：The evaluation is synthetic and small: 12 invented papers with clean headings.  
<sub>p.2 · S6-P1</sub>

**要点**：
- The coverage numbers do not transfer to real papers, and scanned PDFs are out of scope.  
  <sub>p.2 · S6-P1</sub>

### S7 Conclusion（p.2–2，1 段）

**目的**：NoteNet is a placeholder and claims nothing beyond the demonstration.  
<sub>p.2 · S7-P1</sub>

## 知识点

| 概念 | 定义（原文） | 位置 |
|---|---|---|
| Numbers | Numbers are invented for the example. | p.1 · S4 |
| The evaluation | The evaluation is synthetic and small: 12 invented papers with clean headings. | p.2 · S6 |
| NoteNet | NoteNet is a placeholder and claims nothing beyond the demonstration. | p.2 · S7 |

## 未报告与不确定

- 主要贡献：原文未明确报告，未填写
