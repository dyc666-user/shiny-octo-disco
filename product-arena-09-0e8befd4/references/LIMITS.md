# 实测记录与已知边界

以下为本机 2026-11-27 / 2026-11-29（v1.1.0）的真实运行记录，**不是平台成绩**，
也不代表三个正式案例的表现。

## 1. 实测

| 材料 | 页 | 断言 | 框架完整 | 证据校验 | 直接支撑 | 问题（错误） | 状态 |
|---|---|---|---|---|---|---|---|
| Attention Is All You Need（v1.1.0） | 15 | 19 | 19 | 19/19 | 19 | 0（0） | success |
| Deep Residual Learning（v1.1.0） | 12 | 40 | 40 | 40/40 | 38 | 2（0） | success |
| 合成示例 ClaimNet（v1.1.0） | 2 | 3 | 3 | 3/3 | 3 | 0（0） | success |

v1.1.0 框架质量修复（Attention 19 条逐条复核）：

- 关系词表中名词性模式 `model\w*` 导致 19 条中 8 条误判为 ENCODES（"Our model achieves…"
  中 "model" 早于谓语命中）；改为仅匹配动词形态后，`achieves/establishes/outperforms`
  分别正确归入 ACHIEVES/ACHIEVES/OUTPERFORMS；
- 主语跨断言污染（摘要首句主语传播到 5 条后续断言）：第一人称句不再继承上一条主语，
  无所有格通名保留 "our model/our best model"，"In the Transformer, this is reduced"
  由介词短语还原主语 "the Transformer"；
- 数值漏检："BLEU score of 41.0"（指标词在数字之前）现可抽取；"Table 4" 这类图表编号
  不再误作数值（此前单位 `s` 从 "show" 误切）；嵌套括号 `"(Transformer (big) in Table 2)"`
  残留已清理；
- `result(?:s)? in` 名词性误触（"Our results in Table 4"）以所有格/冠词后视排除。

- TriG：Attention 输出 76 个命名图、19 条纳米出版物、7 个前缀；ResNet 输出 160 个命名图、40 条；结构校验均 `errors: []`，JSON-LD 节点数与 TriG 一致；
- 幻灯片：8 页，讲稿 8 段，`slide_evidence` 8 块，PowerPoint COM 渲染 `slides.pdf` 与 8 张 PNG（`preview_status=ok`）；
- `verify` 重跑同一批证据：`unverified=0`；`selftest` 在上述输出上均 `SELFTEST OK`。

## 2. 已验证的处理

- 双栏重排：两篇双栏论文的页码、段号与证据引文均可回查；
- 表格碎片过滤：`†`、竖线、数字密度高的表区文本不再进入断言；
- 复合句切分：`while/whereas/;` 切出的片段若以小写或从句词开头会被丢弃，避免“being more parallelizable…”这类不可判断碎片；
- 数值与单位：`28.4 BLEU`、`41.8`、`92%`、`40%` 等按“数字 + 单位或邻近指标名”抽取；
- 否定错配：断言含 `not/no` 而证据不含时记错误级问题；
- 主语回指：`it/this/these/our model/this approach` 等显式代词与回指，回指最近一个具体主语；Attention 实测 19 条中 7 条被解析，ResNet 40 条中 9 条被解析；
- 证据分级：除 `direct/indirect` 外新增 `partial`，并给 `support_confidence` 与 `support_reasons`（数字/关系/主语/极性四项逐项说明）；
- 无文本层：`blocked`，不猜测内容；
- 契约映射：中文契约键（断言/证据/纳米出版物/质量检查/幻灯片/讲稿）覆盖率 1.0。

## 3. 已知弱点

1. **框架是启发式**：主语已做从句截断、括号与引用剥离、`ResNet-101` 这类含数字名称保留，但仍可能在复杂从句处切错；宾语可能在介词处截断；槽位为空或偏长时以原文为准，不据此改写断言；
2. **关系词表仍是受控启发式**：由 14 类扩到 20 类（新增 predict/learn/generate/enable/generalize/encode），ResNet 自测中 `UNKNOWN` 归零；但领域动词（如 generalize、enable 之外的新词）仍可能归 `UNKNOWN`；
3. **语义蕴含仍未完整判定**：`support_confidence` 只由逐字校验、数字齐全、关系/主语/极性线索四项构成，不能证明片段在语义上充分支持断言；`direct` 仍需人工抽查；
4. **图表数值不读**：表格与图中的数字不进入断言；只在 `uncertainty` 说明；
5. **条件短语不全**：只保留含数据集/设置词的介词短语，训练超参数等条件可能缺失；
6. **共指是回指规则而非完整指代消解**：只回指最近一个具体主语，不解析 `the former/latter`、跨段落先行语或多实体链，也不回指图片/表格编号；
7. **一条断言只对一个证据窗口**：跨两段成立的结论只绑定其中一段，另一段不记录；
8. **重复判定按文本归一化**：改写的同义断言不会被判重。

## 4. 未验证项

- **OCR**：本机无 tesseract，扫描件只验证 `blocked` 分支；
- **LibreOffice 渲染**：本机无 `soffice`，预览走 PowerPoint COM；无 Office 环境会 `preview_status=unavailable`；
- **中文论文**：候选句与关系词表含中文关键词，但未在真实中文 PDF 上测试；
- **超长论文**（>50 页）：未测运行时间与断言上限（默认 40 条）之外的行为；
- **正式案例**：未运行，因此没有平台分数或对照结论；
- **TriG 外部校验**：本机无法安装 rdflib，使用自带的子集校验器（前缀、命名图、语句终止、节点数）；未用通用 TriG 解析器验证。

## 5. 失败模式与处置

| 现象 | 原因 | 处置 |
|---|---|---|
| `blocked` | 无 PDF 或无文本层 | 检查 `/input`；扫描件装 tesseract 后重跑 |
| 断言少于 3 条 | 论文以叙述为主，缺少数字与结果动词 | 放宽 `--limit` 不解决；查看候选过滤规则，必要时手工补句 |
| 大量 `UNKNOWN` | 动词不在词表 | 在 `references/SCHEMA.md` 的关系词表中扩展，或在质量报告里人工映射 |
| `evidence_unverified` | 跨页断行、上标、特殊字符 | 看 `verify_mode`，按页核对后修正窗口 |
| `polarity_mismatch` | 否定词被切分或未进窗口 | 扩展证据窗口，确认否定范围 |
| `indirect_support` | 片段含数字但关系词不同 | 人工确认；不满足则改写断言或换证据句 |
| TriG 校验失败 | 引号/换行未转义、图未闭合 | `validate_trig.py` 给出行号，修正序列化 |
