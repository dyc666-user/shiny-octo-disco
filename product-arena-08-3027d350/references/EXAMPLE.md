# EXAMPLE：最小示例（合成，非平台案例）

`examples/minimal/` 的 `paper.pdf` 由 `make_example_pdf.py` 生成，三页均为合成内容，
每页含 "SYNTHETIC EXAMPLE" 页眉；不对应任何正式案例，不代表平台成绩。

## 1. 覆盖的接口考点

- 第 1 页单栏：标题、作者（含缩写首字母 A./B./C.）、单位、摘要、编号公式 `(1)`、
  † 脚注（底部区域）、页码 `1`；
- 第 2 页**双栏**：左栏节 2 与 2.1，右栏节 3 + 表 1 + 图 1 题注——检验 gutter
  切分与左→右阅读顺序（不串栏）；
- 第 3 页：节 4 + 两条 `[n]` 参考文献；
- 三页相同页眉（跨页重复 → running head）与底部页码。

## 2. 复现

```bash
python3 examples/make_example_pdf.py examples/minimal/paper.pdf
python3 scripts/paper_parse.py run --case examples/minimal/case.json \
  --input examples/minimal --work /tmp/w --out examples/minimal/expected --deck 0 --no-docx
python3 scripts/paper_parse.py verify --out examples/minimal/expected
python3 scripts/selftest.py --out examples/minimal/expected
```

## 3. 实际输出（来自上面这次运行）

```json
{"status": "success", "pages": 3, "sections": 7, "paragraphs": 9,
 "tables": 1, "figures": 1, "formulas": 1, "references": 2,
 "line_coverage": 1.0, "errors": 0}
```

- 7 节 = Abstract / 1 Introduction / 2 Method / 2.1 Implementation / 3 Results /
  4 Conclusion / References；第 2 页为 columns 模式重建；
- 页眉 "SYNTHETIC EXAMPLE - INTERFACE DEMO" 识别为 running head（3/3 页），
  页码 3 个、脚注候选 1 条，均与正文分离；
- 作者识别为 "A. Example, B. Sample and C. Demo"（启发式，`authors_basis` 注明）；
- 行归类覆盖率 100%，未归类行为 0。

`expected/` 含 `document.json`、`full_text.md`、`tables.md`、`formulas.md`、
`references.md`、`qa_report.json`、`result.json`，均为纯文本，可删除后按上面命令复现。
