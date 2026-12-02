# 方法：从段落走到可核验断言

## 1. 候选句

按章节权重扫描：摘要、结果、实验、讨论、结论中的陈述句优先；其余章节只有在同时出现数字与指标时才进入候选。过滤规则：

- 少于 40 字符或超过 420 字符；
- 以小写字母开头（跨页断句的后半截）；
- 以 `Table N:` / `Figure N:` 开头（题注另行处理）；
- 含 `†`、竖线或两个以上斜杠（表格行与枚举）；
- 数字字符占比超过 8%（表格式文本）；
- 纯“we propose/present”且不含数字（属于贡献声明，不是可判断的结果）。

## 2. 原子化

切分顺序：`;` → `, whereas` → `, while` → `, but` → `, and`。前四种要求切出的每一段至少 5 词；`and` 额外要求两侧都含数字或指标，避免把名词并列切开。切出的片段必须：

- 以大写字母开头；
- 不以 `being/also/which/that/while/whereas/and/but/however/thus/then` 开头；
- 不少于 6 词。

不满足就保留原句，宁可不切，也不产生不可判断的碎片。

## 3. 框架槽位

1. 在句中找**最早出现**的关系动词（不是词表顺序），得到 `relation` 与动词位置；
2. 主语：动词之前的文本，去掉括号内容，若含逗号取最后一小句，去掉 `we/our/the/a` 等起始词与含数字的词，取末 8 词；为空且句中出现 `we/our` 时记 `this work`；
   - 若主语为空或为 `it/this/these/our model/this approach` 等显式代词/回指，回指最近 6 条中的最近一个具体主语，并标 `subject_resolved=true`；
3. 宾语：动词之后的文本，在 `by/over/compared/after/before/that/which` 或第一个数字处截断；截断后不足 2 词则取前 8 词；
4. 数值：第一个带单位或其后 26 字符内出现指标名的数字，`raw` 形如 `28.4 BLEU`；
5. 条件：`on/with/for/in/under/using/across/over` 开头且含数据集或设置词的短语；
6. 比较对象：`than ...` 片段；
7. 极性：句中出现 `not/no/never/cannot/without/lack/fail` 记为 `negative`。

这是**启发式**框架：槽位为空表示规则没能抽出，不表示原文没有；质量报告会逐条标注。

## 4. 证据窗口

1. 断言所在段落按句切分；
2. 计算断言与每句的词重叠（去掉停用词），取最高分句；
3. 若断言中的数字不在窗口内，向后扩展一句，仍缺则向前扩展，最多三次；
4. 窗口超过 700 字符时退回最高分单句（此时通常标 `indirect`）；
5. 用 `verify.verify_anchor` 与页面文本比对：允许连字符断行与空白差异，其余必须逐字一致；
6. `support` 三级判定：
   - `direct`：逐字校验通过、数字齐全、关系线索一致、极性一致、词重叠 ≥0.5；
   - `partial`：逐字校验通过、数字齐全、极性一致，但关系或主语线索不同；
   - `indirect`：其余情况；
   同时输出 `support_confidence` 与 `support_reasons`（数字/关系/主语/极性逐项说明）。

## 5. 序列化

`claims → nanopub.build_records → to_trig / to_jsonld`。每条断言一个 `NPnnnn`，IRI 前缀由 `sha256(title|file_sha256)` 决定，保证同一论文重复运行得到相同 IRI，便于下游按 IRI 去重。

## 6. 质量检查

见 `QA.md`。错误级问题会把整体状态降为 `partial`，警告级只记录不降级。

## 7. 汇报

8 页 PPTX：标题、方法、断言表（按框架完整度排序取前 7 条）、证据卡（前 2 条最佳断言）、来源链、质量检查、导出结构、边界。每页写 `speaker_notes` 与 `slide_evidence`；渲染优先 PowerPoint COM，其次 LibreOffice，都不可用时如实标 `unavailable`。
