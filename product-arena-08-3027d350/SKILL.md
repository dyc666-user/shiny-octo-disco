---
name: paper-parse
description: 把科研 PDF 解析成可复核的结构化文档：poppler 文本层 + bbox 几何重建多栏阅读顺序（左栏→右栏），识别章节层级（编号+行高双证据）、表格行列（词框聚类，合并单元格为近似并标注）、公式（文本层逐字+编号连续性核验+符号保真标记）、图注（含跨行题注续行）、参考文献条目拆分（支持 Ł 等非 ASCII 姓氏）、页眉页脚/页码/脚注分离（跨页重复+边缘区域+印章模式）。每个段落/表格/公式/题注带页码与位置；行级归类账给出覆盖率（未归类行逐条列出，不靠猜补齐）。输出 document.json、全文 Markdown、tables/formulas/references.md、可编辑 DOCX、QA 报告与可选报告幻灯片（真实渲染预览）。加密/损坏/纯扫描件如实 blocked/partial。适用于文献解析、结构化提取与可核验阅读；不适用于无原文依据的内容生成。
---

# paper-parse：可复核的科研 PDF 结构化解析

本 Skill 把 PDF 解析拆成**抽取 → 结构 → 对象 → 核验**四个确定性阶段，全部基于 poppler
文本层与 bbox 几何，不依赖外部模型服务。设计准则：**提得全**（行级归类账，未归类行逐条列出）、
**排得对**（多栏按几何切分重建，不串栏）、**拆得清**（章节/表格/公式/参考文献结构化）、
**核得回**（每个对象带页码与位置，核验指标可重算）。

**不得编造**：读不出的页如实标注；公式不做 LaTeX 臆造（文本层逐字保留并标记保真风险）；
合并单元格标注为近似；加密/损坏/纯扫描件返回 blocked 或 partial 及原因。

## 1. 何时使用

- 把论文 PDF 解析为结构化结果（正文、章节层级、表格、公式、图注、参考文献、页眉页脚、脚注）；
- 需要每个解析结果指回原文页码与区块位置；
- 需要多栏论文的正确阅读顺序；
- 需要对解析完整性给出可重算的量化证据（而不是"看起来像全文"）。

## 2. 输入与输出

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id`、任务说明、`output_contract` |
| `/input/*.pdf` | 待解析论文（case.json 中可显式给出文件名；否则取目录中第一个 PDF） |
| `/app/output/document.json` | 主交付：meta/摘要/章节/段落/表格/图注/公式/参考文献/页眉页脚/脚注/阅读顺序/页面账 |
| `/app/output/full_text.md` | 阅读顺序全文（`[p.N]` 页码标记；页眉页脚与脚注单列文末） |
| `/app/output/tables.md`、`formulas.md`、`references.md` | 对象级 Markdown 导出 |
| `/app/output/parsed_document.docx` | 可编辑全文文档（真实 DOCX） |
| `/app/output/qa_report.json` | 核验：行归类账、逐字一致性、公式编号、引用对照、表格统计 |
| `/app/output/result.json` | 契约字段 + 状态 + 不确定项 + 来源哈希 |
| `/app/output/parse_deck.pptx`、`slides.pdf`、`preview/` | 契约要求幻灯片时的 7 页报告（真实渲染预览 + 逐页讲稿） |

## 3. 调用步骤

```bash
# 一键：解析 + 核验 + 导出（契约要求时自动加幻灯片）
python3 /skills/weekly-skill/scripts/paper_parse.py run \
  --case /input/case.json --input /input --work /app/work --out /app/output

# 核验（退出码 0 = 无错误且行归类覆盖率 ≥90%）
python3 /skills/weekly-skill/scripts/paper_parse.py verify --out /app/output

# 面向案例问题的检索（答问题前先用它定位证据）
python3 /skills/weekly-skill/scripts/paper_parse.py query --out /app/output --section "Method"
python3 /skills/weekly-skill/scripts/paper_parse.py query --out /app/output --page 5
python3 /skills/weekly-skill/scripts/paper_parse.py query --out /app/output --table T1 --formula E2
python3 /skills/weekly-skill/scripts/paper_parse.py query --out /app/output --text "Adam optimizer"

# 环境自检
python3 /skills/weekly-skill/scripts/paper_parse.py doctor
```

**Agent 的职责边界**：解析全部由脚本确定完成。若 case.json 提出具体问题，用 `query` 定位
（节/页/表/公式/关键词），从返回的段落原文回答并引用 `[p.N]`；查不到的内容回答"未报告"，
不得从印象补写。回答中涉及数值、表格行列、公式符号时，以 document.json 的原文为准。

**预算纪律**（64 请求 / 900 秒）：一次 `run` 即完成解析与核验，通常 1–3 次请求足够；
把预算留给案例问题的回答与证据引用。

## 4. 解析方法（摘要）

1. **抽取**：poppler `pdftotext` 默认/`-layout` 双通道按连贯度择优；bbox 几何给出每行
   `(x, y, h)`；页面双栏时在几何 gutter 处切分，按左栏→右栏重建阅读顺序
   （保留 85% 以上字符才采用，否则回退并记录）。无文本层页面尝试 tesseract OCR；
   OCR 不可用如实记录。加密/0 页 → blocked。
2. **章节**：编号模式（`3.2 Title`、`IV.`、中文 `一、`）与行高排版证据双重判定，
   被拒候选保留在 `document.json.rejected_headings`；无标题时退化为定长窗口并明确标注
   "非原文标题"。
3. **表格**：题注定界区域内按词框纵向聚类成行、横向空隙分列、跨行聚左缘成列；
   合并单元格与多层表头为**近似**并在 `limits` 标注；每表带置信度。
4. **公式**：文本层逐字保留（页码 + bbox + 印刷编号）；私有区字形、替换字符、
   上下标拼接风险逐条 `flags`；编号连续性与重复在 QA 中核验。
5. **页眉页脚/脚注**：跨页重复的边缘行（≥max(3, 30%页数)）为 running head/footer；
   边缘孤立数字为页码；arXiv/DOI/版权印章按窄模式识别；底部 30% 区域小号或
   标记引导的行为脚注候选。全部与正文分离单列。
6. **参考文献**：`[n]`/`n.` 起始拆条，行内并入的第二条引用按"前导大写字母或非 ASCII
   字母（Ł、É…）"再切分；正文单方括号引用与最大文献编号对照（`[256, 480]` 这类
   数值区间不误判为引用）；编号缺失（并条）如实警告。

## 5. 核验口径（qa_report.json）

- **行归类账（提得全）**：每页每条几何行归入 body/table/figure/formula/reference/
  header_footer/footnote/front_matter/heading/noise 之一，剩下的逐条列在
  `unaccounted_samples`；覆盖率 = 已归类字符 / 总字符（空白与连字符归一后比对）。
- **逐字一致性**：每段文本必须出现在其页文本中（拼装错误的保险丝）。
- **阅读顺序证据**：每页抽取模式（columns/layout/default/ocr）与双栏页列表。
- **公式**：编号单调性与重复；保真标记计数。
- **引用**：正文最大单方括号引用 ≤ 参考文献最大编号；编号缺失列出。
- **表格**：行/单元格/空单元格计数与低置信度张数。
- `verify` 退出码 0 当且仅当无错误级问题且覆盖率 ≥90%。

## 6. 异常处理

| 情况 | 信号 | 处置 |
|---|---|---|
| 无 PDF | `status: blocked` | 如实写原因 |
| 加密/损坏/0 页可提取 | `status: blocked`，exit 2 | 报告 backend 与哈希，不猜内容 |
| 纯扫描件 + 无 tesseract | `status: partial` | 低文本页逐页列出，说明内容未恢复 |
| 无章节标题 | 定长窗口分节 + 警告 | 窗口标题明确标"非原文标题" |
| 表格合并单元格 | `confidence` + `limits` | 近似结构，标注需人工复核 |
| 公式符号保真风险 | `flags` | 逐条列出，不做 LaTeX 臆造 |
| 行无法归类 | `unaccounted_samples` | 逐条列出原文，不静默丢弃 |
| 幻灯片渲染不可用 | `slides.preview_status=unavailable` | 保留 PPTX，如实写原因 |

## 7. 完成前自检

1. `result.json` 可解析，`case_id` 与输入一致，`status` 与缺口一致；
2. `qa.completeness.coverage` ≥ 0.9，未归类行已逐条审阅（确属图内文字等可接受项）；
3. 公式编号断点、引用编号缺失、低置信度表格均已写入 `uncertainty`；
4. `verify` 退出码 0；`scripts/selftest.py --out /app/output` 通过；
5. 生成幻灯片时 `preview_status=ok` 且 PNG 页数 = `slide_count`。

## 8. 最小示例

`examples/minimal/` 是**合成三页 PDF**（每页含 SYNTHETIC 标记）：第 1 页单栏
（标题/作者/单位/摘要/编号公式/脚注），第 2 页双栏（节 2 左栏、节 3+表格+图注右栏），
第 3 页参考文献；页眉三页重复、页码在底部。复现：

```bash
python3 examples/make_example_pdf.py examples/minimal/paper.pdf
python3 scripts/paper_parse.py run --case examples/minimal/case.json \
  --input examples/minimal --work /tmp/w --out examples/minimal/expected --deck 0 --no-docx
python3 scripts/paper_parse.py verify --out examples/minimal/expected
python3 scripts/selftest.py --out examples/minimal/expected
```

`examples/minimal/expected/` 是这次运行的真实产物（7 节、9 段、1 表、1 图注、1 公式、
2 条参考文献、行归类覆盖率 100%、verify=0），只作接口示例，不代表任何正式案例成绩。

## 9. 文件与依赖

```
SKILL.md
scripts/paper_parse.py        CLI：run / parse / verify / query / doctor
scripts/selftest.py           输出结构一致性检查
scripts/pp/extract.py         poppler 抽取、多栏重建、OCR 回退、加密识别
scripts/pp/segment.py         章节层级（编号+行高双证据）
scripts/pp/tables.py          表格行列重建（词框聚类）
scripts/pp/formulas.py        公式清单（逐字+编号+保真标记）
scripts/pp/hf.py              页眉页脚/页码/脚注/印章识别
scripts/pp/verify_parse.py    行归类账、一致性、编号与引用核验、参考文献拆条
scripts/pp/assemble.py        document.json 与全部导出、DOCX、result.json
scripts/pp/deck.py            7 页报告幻灯片（讲稿+真实预览）
scripts/pp/pptx_lite.py、render.py、template_data.py、docx_lite.py、textio.py、contract.py
references/                   方法、schema、核验、限制、示例
examples/minimal/             合成三页示例（生成器 + case.json + expected/）
```

运行环境：Python 3.9+，仅标准库；解析依赖 `pdftotext`/`pdftoppm`（poppler）；
OCR 依赖 `tesseract`（可选，缺失时如实降级）；DOCX 由内置模块生成；
幻灯片预览需要 PowerPoint 或 LibreOffice（不可用时如实标记）。无网络依赖。

## 10. 边界

- 解析基于文本层几何；**图片型表格/公式的像素内容不识别**（OCR 可用时识别整页文字，
  但表格结构仍按文本行重建）；
- 合并单元格、多层表头、跨页续表为近似重建，逐表标注置信度与限制；
- 作者/单位为首页启发式识别（`authors_basis` 注明），引用前需人工确认；
- 章节检测对无编号、无排版差异的极端版式退化为窗口分节并明确标注；
- 双栏重建以几何 gutter 为依据，跨栏通栏元素（大标题、跨栏图表）按整宽保留；
- 脚注为区域+字号启发式，标记为 candidate；
- 图内文字（坐标轴标签等）不进入正文，未归类时列入 `unaccounted_samples` 供人工判断。
