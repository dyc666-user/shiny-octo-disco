# METHOD：从一批论文到可查询图谱

## 1. 材料解析

`kg/material.py` 把输入目录统一成段落清单：

1. `*-material.json`：文件名前缀即 `source_id`（增量输入只含 secondary 时不错位）；
   递归收集带文本字段与 id 字段的对象；纯字符串数组按序编号；
2. `corpus-manifest.json`：只用于来源元数据（DOI/作者/许可证/哈希）；
   **根 DOI/title/authors 只属于第一篇，绝不套用到其他来源**；
3. JATS XML：`<p>` 元素，优先 `@id`，否则顺序编号；章节取自祖先 `<sec>/<title>`；
4. PDF（回退）：`pdftotext -layout` 按空行切段；位置记为**抽取页索引**（`extractor_page`），
   不声称是印刷页码；
5. txt/md：空行分块。

每段保留 `source_id` / `paragraph_id` / `section` / `text` / `position_kind`。

## 2. 自动起草（autodraft.py，v1.2）

`prepare` 用确定性模式生成 `graph_edits.auto.jsonl`，每条操作带逐字句子证据。
关系起草分两遍：**A 遍收集句级候选**（线索、就近主客体、数值/条件），
**B 遍做跨关系类型推断后按 `assets/relation_types.csv` 的端点类型约束强制过滤**：

1. **实体**：大写短语/缩写/引号术语/分子式/CJK 术语（"残差注意力模块"）候选；类型由名称本身、
   缩写扩展、后随同位语或类别名词推断；**后随动词时不取类型**；句首孤立大写词按话语词剔除
   （驼峰/全大写/函数词前置/跨段复现豁免）；同段前缀被吸收；中文括号缩写对
   （"残差注意力模块（RAM）"）清洗"本文提出/在……"等话语前缀后互链；
   同一实体在**每个来源**的首现句子都进证据（跨篇对齐的前提）。
2. **同名多类型拆分**：同一名称在不同上下文得到冲突类型（Delta=数据集 vs Delta=增强方法）
   时按类型各发一条实体操作，由建图器记录 non_merge——**自动起草也不融合同名异物**。
3. **类型推断（B 遍前置）**：比较类边（OUTPERFORMS/COMPARES_WITH/IMPROVES）中未定型端点
   继承对端的 method/material 类型（"EchoBlock outperforms PlainNet" ⇒ PlainNet 是方法）；
   ACHIEVES/IMPROVES 边中未定型主体继承 method（"PlainNet achieves 86.2%"）。
4. **端点类型强制**：每类关系的主体/客体必须属于 relation_types.csv 声明的类型集合；
   未定型（other）实体只有在表面形态像专名（驼峰/全大写/含数字/CJK）时才允许占据比较客体槽；
   客体不合格时按句中顺序重选下一个合格候选；主体严格（杜绝 "PASCAL VOC-USES->Faster R-CNN"
   这类方向颠倒）。
5. **关系线索**：9 类高精度关系（OUTPERFORMS/IMPROVES/ACHIEVES/EVALUATES_ON/PROPOSES/USES/
   BASED_ON/COMPARES_WITH/REPORTS），中英文线索（优于/高出/达到/提出/使用/评测…）；
   **否定守卫**；"We propose X"/"本文提出 X" 以论文节点为主体（仅 PROPOSES/REPORTS）；
   "we/our … achieve/use/evaluate"（含 "our big model achieves"）以**所提方法注册表**恢复主体——
   注册要求正向方法型证据，"We present experiments on X" 不会把数据集注册成方法；
   ACHIEVES/IMPROVES 优先取句中指标词为客体；数值抽取跳过标识符内部数字与引用编号；
   作者块、数字密集行与断词连字符拼接句（PDF 文本层碎片）不起草；每句至多 2 条、每段至多 4 条。
6. **去重与撤销**：同一 (主,关系,客,来源) 只起草一次（跨来源各保留，冲突由建图器检测）；
   agent 的 `drop` 操作与同 (主,关系,客) 的 agent 关系优先于 auto。

## 3. Agent 审改

Agent 按 worksheet 分批阅读，把 `entity / relation / merge / no_merge / drop` 操作追加到
`graph_edits.jsonl`；每条操作必须带 ≥1 条逐字证据。同名端点用 `subject_type`/`object_type` 消歧。
自动起草保证基线覆盖；Agent 的边际价值在于：修正方向/客体错误、补充判断型关系
（SUPPORTS/CONTRADICTS/CAUSES/IS_A/REPORTS）、合并判断与案例问题回答。

## 4. 建图与核验（确定性）

`kg/graph.py`：

1. **证据核验**：quote 经空白/连字符归一后必须是所指段落的子串；`match=exact|normalized`；
   关系证据再判 `support=direct|indirect`（引文是否含关系线索词）；
2. **入图门槛**：全部证据无法验证的实体/关系**不入图**并记错误；
3. **归一合并**：`canon()`（小写、去标点、单复数、连字符）同名且类型相容自动合并；
   语料显式缩写对（`Residual Network (ResNet)`）双向互链，两种写法解析到同一节点；
4. **同名异物**：同名不同类型 → 各自成节点，记入 `non_merges`；合并请求类型不兼容被拒绝；
5. **冲突**：同一（subject, relation, object）在不同 source 下值/条件不同 → 两边保留，
   记 `conflicts` 组，**数值不平均、不融合、不合成一个结论**；
6. **转述识别**：引文含 `we/our` 标 `attribution=self`，含 `[n]`/`(Author, year)` 标 `reported`；
7. **稳定编号**：节点 `N0001` 起、边 `R0001` 起；增量更新加载既有 graph.json，编号只续不重排。

## 5. 查询

`kg/query.py` 支持结构化过滤（subject/relation/object/type/source/neighbors/path≤3）与自由文本
（实体名匹配 + 中英关系关键词推断）。`apply` 自动执行案例 `questions`，不足 3 个时以默认查询
补足（最高度节点邻居、优劣关系全集、跨篇对齐节点证据、最常见类型关系、最 frequent 关系）。
无证据支持的问题返回 `determined=false` 与原因。

## 6. 导出与幻灯片

`kg/export.py` 写出 `graph.json`、`nodes.csv`、`edges.csv`、`queries.json/md`、`kg_report.md`、
`qa_report.json`、`result.json`（含契约映射与不确定项）。契约要求幻灯片时 `kg/deck.py` 生成
7 页报告（概览/流程/实体/关系证据/跨篇对齐与冲突/查询/边界），逐页讲稿，
PowerPoint 或 LibreOffice 真实渲染 `slides.pdf` 与 `preview/slide-*.png`，不可用时如实标记。

## 7. 与基础 Agent 的对照口径

- 基础 Agent 直接读全文写图谱：实体/关系凭记忆，证据靠自述，同名靠运气；
- 本 Skill：解析、核验、合并、冲突、查询全部由脚本确定执行，模型只在证据约束下做语义判断；
  每个节点/边可回查 `(source_id, paragraph_id, quote)`，无法验证即不入图。
