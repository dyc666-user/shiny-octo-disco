# 最小示例（合成，非平台案例）

`examples/minimal/` 是**合成文档**：第 1 页页眉写明 “SYNTHETIC EXAMPLE - NOT A REAL PAPER”。
内容为演示接口而编写，不是任何正式案例的答案，不代表平台成绩。

## 1. 输入

`case.json`：

```json
{
  "case_id": "example-synthetic-notenet",
  "task": "SYNTHETIC EXAMPLE (not an official case). Turn the paper into section-aligned structured notes with page anchors.",
  "output_contract": {"paper_card": "论文卡片", "sections": "章节笔记", "knowledge_points": "知识点",
                      "evidence": "证据", "uncertainty": "不确定", "status": "状态",
                      "slides": "幻灯片", "speaker_notes": "讲稿"}
}
```

`paper.pdf` 为两页合成论文，含摘要、引言、方法、实验、局限、结论与一张表。提交目录保持纯文本，PDF 以 base64 内嵌在 `decode_example.py` 中：

```bash
python3 examples/decode_example.py     # -> examples/minimal/paper.pdf
```

## 2. 调用

```bash
python3 scripts/paper_notes.py run \
  --case examples/minimal/case.json --input examples/minimal \
  --work examples/minimal/work --out examples/minimal/expected --deck 0
python3 scripts/paper_notes.py verify --out examples/minimal/expected --work examples/minimal/work
python3 scripts/selftest.py --out examples/minimal/expected
```

去掉 `--deck 0` 即生成 8 页幻灯片、讲稿与预览；示例目录为了保持纯文本而关闭。

## 3. 实际输出（这次运行）

```json
{"status": "success", "pages": 2, "sections": 5, "card_fields": 6,
 "knowledge_points": 3, "evidence": 19, "unverified": 0, "contract_coverage": 1.0}
```

`expected/notes.md` 的卡片部分：

```markdown
| 字段 | 内容 | 位置 |
|---|---|---|
| 研究问题 | We study whether structured reading notes can keep a paper's own section order and page anchors. | p.1 · S1 |
| 主要贡献 | 未报告 | — |
| 数据与评测集 | On a synthetic benchmark of 12 papers, notes built by NoteNet recover 92% of key claims with page anchors, 8 points above a flat summary baseline. | p.1 · S1 |
| 方法与模型 | We segment the paper by headings and font size, then fill one card per field ... | p.1 · S3 |
| 训练与实验条件 | All runs use the Adam optimizer with a learning rate of 0.001 for 20 epochs. | p.1 · S3 |
| 主要发现 | Notes built by NoteNet reach 92% claim coverage and 0 unverified quotes, against 74% coverage for a flat summary baseline. | p.1 · S4 |
| 指标 | coverage | p.1 |
| 局限 | The evaluation is synthetic and small: 12 invented papers with clean headings. | p.2 · S6 |
```

`expected/` 还包含 `notes.json`、`card.json`、`evidence.json`、`knowledge_points.csv`、`result.json`。
“主要贡献”为 `未报告`，因为合成论文没有显式贡献句；这展示了缺失字段的处理方式，而不是填充。

## 4. 说明

- 章节：S2 引言、S3 方法、S4 实验、S6 局限、S7 结论（S1 摘要参与卡片抽取但不列入章节笔记）；
- 证据 19 条全部逐字校验通过；
- 输出可删除后按上面命令复现；
- 正式案例由平台提供，本目录不含任何正式案例材料或答案。
