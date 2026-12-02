# ClaimNet: A Synthetic Paper for Claim-Level Nanopublications：断言与证据

- 源文件：`paper.pdf`（2 页，sha256 `1ba6292b16e8bea6…`）
- DOI：未检出
- 断言 3 条；证据核验 3/3；直接支撑 3
- 质量问题 0 条（错误 0）
- 抽取规则：pdftotext-bbox + section reflow + rule-based atomic split（v1.0.0）

> 断言是原文句（或其中一个分句），未改写；证据是原文逐字片段，附页码与段号。槽位空缺表示规则未能抽取，不是原文没有。

## 断言与证据

### C1（p.1 · S4-P1）

**断言**：On the synthetic set, ClaimNet achieves 92% claim coverage and 100% evidence precision.

**框架**：ClaimNet | ACHIEVES | 92% claim coverage and 100% evidence precision | 92 %

**证据**：On the synthetic set, ClaimNet achieves 92% claim coverage and 100% evidence precision.

**状态**：verified=True · support=direct · mode=exact

### C2（p.2 · S6-P1）

**断言**：ClaimNet reduces manual checking time by 40% on the synthetic set, so claim-level splitting can be verified mechanically.

**框架**：ClaimNet | REDUCES | manual checking time | 40 %

**证据**：ClaimNet reduces manual checking time by 40% on the synthetic set, so claim-level splitting can be verified mechanically.

**状态**：verified=True · support=direct · mode=exact

### C3（p.1 · S2-P1）

**断言**：A flat summary baseline merges 3.1 claims per paragraph into one sentence, reducing anchor coverage to 74%.

**框架**：baseline merges claims per paragraph into one sentence | REDUCES | anchor coverage to | 74 %

**证据**：A flat summary baseline merges 3.1 claims per paragraph into one sentence, reducing anchor coverage to 74%.

**状态**：verified=True · support=direct · mode=exact
