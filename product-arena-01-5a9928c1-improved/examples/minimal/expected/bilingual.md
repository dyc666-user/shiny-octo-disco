# EchoNet: A Small Model for Demonstrating Bilingual Translation：双语对照译稿

- 源文件：`paper.pdf`（2 页）
- 段落：7 段，已译 7 段，覆盖率 100%
- 术语一致率：100%（锁定 4 条）
- 占位符失败 0 段；数字不一致 0 段；引用不一致 0 段

> 每段先原文、后译文；段号与页码可回查。未译段落标为 `[未译]`，不省略。

## 术语表（锁定）

| 原文 | 译名 | 出现次数 |
|---|---|---|
| accuracy | 准确率 | 2 |
| translation | 翻译 | 2 |
| baseline | 基线 | 1 |
| convolution | 卷积 | 1 |

## Abstract（S · p.1）

**[S1-P1 · p.1]**
> We present EchoNet, a deliberately small model used to demonstrate paragraph-level translation with terminology locking. On the synthetic EchoBench split it reaches 71.2% accuracy, 3.4 points above the baseline. Numbers and citations [12] are protected during translation and restored afterwards.

我们提出 EchoNet，一个刻意做小的模型，用于演示带术语锁定的段落级翻译。在合成的 EchoBench 划分上，它达到 71.2% 的准确率，比基线高 3.4 个百分点。数字与引用 [12] 在翻译过程中受到保护，并在译后还原。

<sub>术语：translation→翻译；accuracy→准确率；baseline→基线</sub>
<sub>句级对齐：3/3；页码：1–1</sub>
<sub>译法依据：合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。</sub>

**[S2-P1 · p.1]**
> Translating a scientific paper is not only a language task: terminology must stay consistent and every statement must remain traceable to its page. This document is synthetic and exists only to show the interface.

翻译一篇科学论文不只是语言任务：术语必须保持一致，每条陈述都必须能追溯到其所在页码。本文档为合成材料，仅用于展示接口。

<sub>句级对齐：2/2；页码：1–1</sub>
<sub>译法依据：合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。</sub>

**[S5-P1 · p.2]**
> EchoNet is a placeholder and claims nothing beyond the demonstration.

EchoNet 只是一个占位模型，除演示之外不作任何主张。

<sub>句级对齐：1/1；页码：2–2</sub>
<sub>译法依据：合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。</sub>

**[S3-P1 · p.1]**
> EchoNet stacks two convolution blocks followed by a linear head. Training uses the Adam optimizer with a learning rate of 0.001 for 20 epochs on one GPU.

EchoNet 将两个卷积块堆叠后接一个线性头。训练使用 Adam 优化器，学习率为 0.001，训练 20 epochs，在一块 GPU 上完成。

<sub>术语：convolution→卷积</sub>
<sub>句级对齐：2/2；页码：1–1</sub>
<sub>译法依据：合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。</sub>

## 图表题注与表头

**[F1-CAP · p.1]**  
原文：The two-block architecture of EchoNet.  
译文：EchoNet 的两块式架构。  
句级对齐：1/1；译法依据：合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。

**[T1-CAP · p.1]**  
原文：Table 1: Synthetic accuracy on EchoBench. Numbers are invented for the example.  
译文：Table 1：在 EchoBench 上的合成准确率。数值为示例虚构。  
句级对齐：2/2；译法依据：合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。

**[T1-HEAD · p.1]**  
原文：Model | Accuracy  
译文：模型 | 准确率  
句级对齐：1/1；译法依据：合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。
