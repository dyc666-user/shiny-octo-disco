# 实测记录与已知边界

以下为 2026-11-27 在本机（Windows，poppler + PowerPoint）上的真实运行记录，**不是平台成绩**，也不代表三个正式案例的表现。

## 1. 实测

| 材料 | 页 | 章节 | 卡片字段 | 知识点 | 证据 | 未通过 | 状态 | 耗时 |
|---|---|---|---|---|---|---|---|---|
| Attention Is All You Need | 15 | 19 | 7/8 | 24 | 103 | 0 | success | 10.9 s（含 8 页 PPTX 与渲染） |
| Deep Residual Learning | 12 | 12 | 7/8 | 24 | 78 | 0 | success | 约 9 s |
| 合成示例 NoteNet | 2 | 5 | 6/8 | 3 | 19 | 0 | success | 2.5 s（不生成幻灯片） |
| 空白 PDF（无文本层） | 1 | 0 | 0 | 0 | 0 | — | blocked | <1 s |

- 幻灯片：8 页，`speaker_notes` 8 段，`slide_evidence` 8 块，PowerPoint COM 渲染出 `slides.pdf` 与 8 张 PNG（`preview_status=ok`）；
- `selftest.py` 在上述输出上均为 `SELFTEST OK`；
- `verify` 子命令重跑同一批引文，结果与主流程一致（未通过 0）。

## 2. 已验证的处理

- 双栏重排：Attention 与 ResNet 均为双栏，章节顺序与页码正确；
- 章节对齐：19 / 12 节，顺序与论文一致，含 `3.1` 这类二级编号；
- 表区碎片过滤：ResNet 表格脚注、`†` 行、`ResNet-50/101/152` 枚举不再进入卡片；
- 未报告字段：合成示例无“贡献”句，卡片留空并写入 `uncertainty`；
- 契约映射：中文契约键（论文卡片/章节笔记/知识点/证据/幻灯片/讲稿）映射覆盖率 1.0；
- 无文本层：`blocked`，`status_reasons` 与 `uncertainty` 写明原因。

## 3. 已知弱点

1. **图表内容**：只记表题、图注与页码，不读取像素或表内数值；图片型表格仅保留标题；
2. **公式上下标**：`10^-9` 在纯文本中常变为 `10-9`，本工具不还原；
3. **要点选择**：ResNet 的“主要发现”取到了摘要中的编号式总结句（`We show that: 1) ...`），可核对但不是最具体的数字句；正式案例中如出现，需人工替换或在 `--knowledge-limit` 之外另行挑选；
4. **方法句**：少数方法句来自架构小节的过程描述（如“Then we use a stack of 6n layers…”），语义正确但不如概述句凝练；
5. **无编号章节**：层级依赖字号与编号，字号一致的长文可能少切节；
6. **知识点上限**：默认 24 条，超出按出现顺序截断，长综述会漏掉后段概念；
7. **指标列表**：按正则抓取，可能收入 `coverage` 这类通用词，需结合原文判断；
8. **幻灯片**：只展示前 9 个章节；完整结构在 `notes.json` 与 `notes.md`。

## 4. 未验证项

- **OCR**：本机无 tesseract，扫描件路径只验证了 `blocked` 分支；
- **LibreOffice 渲染**：本机无 `soffice`，预览走 PowerPoint COM；无 Office 的环境会得到 `preview_status=unavailable`；
- **中文论文**：切节与线索词含中文关键词，但未在真实中文 PDF 上测试；
- **超长论文**（>50 页）：未测运行时间与 token 预算；
- **三栏排版**：只实现单栏/双栏；
- **正式案例**：未运行，因此没有任何平台分数或对照结论。

## 5. 失败模式与处置

| 现象 | 原因 | 处置 |
|---|---|---|
| `blocked` | 无 PDF 或无文本层 | 检查 `/input`；扫描件装 tesseract 后重跑 |
| 章节过少 | 标题字号与正文接近，或标题无编号 | 查看 `document.sections`，必要时在 `notes.json` 手工补节 |
| 卡片字段为空 | 论文未用该线索表述 | 查看 `missing_fields`；确属未报告则保留空值 |
| 引文 `unverified` | 跨页断行、上标、特殊字符 | 查看 `verification.failures`，按页核对后修正引文 |
| 预览不可用 | 无 PowerPoint 且无 LibreOffice | 保留 PPTX 本体，`preview_reason` 写明原因 |
| 表格串入正文 | 表格无边框、文本流与正文混合 | 已过滤数字密度高、含 `†`、竖线或多斜杠的句子；仍异常时用 `--no-tables` |
