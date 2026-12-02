# 最小示例（合成，非平台案例）

`examples/minimal/` 是**合成文档**：第 1 页页眉写明 “SYNTHETIC EXAMPLE - NOT A REAL PAPER”，
内容为演示接口而编写，不是任何正式案例的答案，也不代表平台成绩。

## 1. 输入

`case.json`：

```json
{
  "case_id": "example-synthetic-echonet",
  "task": "SYNTHETIC EXAMPLE (not an official case). Translate the paper into Chinese ...",
  "output_contract": {"translation": "段落级译文", "glossary": "术语表", "segments": "段落对齐",
                      "qa": "核验指标", "uncertainty": "不确定项", "status": "运行状态"}
}
```

`paper.pdf` 为两页合成论文，含摘要、引言、方法、结果、结论、一张表与一条图注。
提交目录保持纯文本，PDF 以 `paper.pdf.b64` 存放：

```bash
python3 examples/decode_example.py      # -> examples/minimal/paper.pdf
```

## 2. 调用

```bash
python3 scripts/paper_translate.py prepare \
  --case examples/minimal/case.json --input examples/minimal \
  --work examples/minimal/work --out examples/minimal/expected

# 按 work/worksheet.md 翻译后写入 work/translations.jsonl，然后：
python3 scripts/paper_translate.py apply \
  --work examples/minimal/work --out examples/minimal/expected --no-docx --no-render --deck 0
python3 scripts/paper_translate.py verify --out examples/minimal/expected
```

## 3. 实际输出（来自上面这次运行）

```json
{"status": "success", "segments": 7, "translated": 7, "coverage": 1.0,
 "glossary": 4, "glossary_compliance": 1.0,
 "alignment_coverage": 1.0, "rationale_coverage": 1.0}
```

`expected/result.json` 节选：

```json
{
  "paper": {"title": "EchoNet: A Small Model for Demonstrating Bilingual Translation", "pages": 2},
  "translation": {"segments": 7, "translated": 7, "coverage": 1.0,
                  "bilingual_md": "bilingual.md", "docx": {"status": "skipped"}},
  "segments": [
    {"id": "S1-P1", "page": 1, "page_end": 1,
     "source": "We present EchoNet, ... reaches 71.2% accuracy, 3.4 points above the baseline. ...",
     "translation": "我们提出 EchoNet，……达到 71.2% 的准确率，比基线高 3.4 个百分点。……",
     "source_sentences": [{"id": "S1-P1-S1", "text": "We present EchoNet, ..."}],
     "sentence_alignment": [{"source_sentence_id": "S1-P1-S1", "zh": "我们提出 EchoNet，……"}],
     "translation_basis": "合成示例：保持源句顺序，统一锁定术语，并原样回填数字、引用和图表标记。",
     "status": "ok"}
  ],
  "qa": {"segments": 7, "translated": 7, "coverage": 1.0, "errors": 0,
         "glossary_compliance": 1.0},
  "status": "success"
}
```

`expected/` 还包含 `bilingual.md`（全文对照）、`glossary.csv`（术语表）、
`segments.json`（段级与句级对齐、译法依据）、`qa_report.json`（核验明细）。
示例不生成 DOCX，以保持示例目录为纯文本；实际运行默认生成。

## 4. 说明

- 译名为示例用途，用于演示占位符回填与术语锁定，不是领域标准译法；
- `expected/` 是这次真实运行的结果，可删除后按上面的命令复现；
- 正式案例由平台提供，本目录不含任何正式案例材料或答案。
