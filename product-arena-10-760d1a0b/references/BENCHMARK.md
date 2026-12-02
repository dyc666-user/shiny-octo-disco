# BENCHMARK：本机实测与失败模式目录（v1.2.2，2026-11-29）

本文件沉淀可复核的本机基准与自测中发现的失败模式，供复用与评审核对。
**全部数字来自本机自测，不是平台成绩，不代表正式案例表现。**
测试语料：合成双论文（英文 9 段、中文 5 段，虚构）+ 公开论文
（Attention Is All You Need 15 页 + Deep Residual Learning 12 页双栏），
分别以 PDF 文本层回退与**平台形态的 JSON 材料**（标题/作者/DOI 清单 + 段落数组）输入。

v1.2.1（平台形态 JSON 材料实测后）：PROPOSES 客体收紧为方法/材料
（"We present experiments on ImageNet" 不再起草 PROPOSES→ImageNet）；
数值抽取跳过实体名内部数字（"WMT 2014" 的 2014 不再误作测量值，数据集规模 36M 正确保留）。

v1.2.2（边召回归因后）：漏斗分析显示 215 个关系线索句中 155 个因**小写方法构件
（multi-head attention、positional encoding、self-attention 等）从未被实体识别**而丢失；
新增受控小写构件词表（白名单词尾 + 引导词剥离 + 单词须带连字符约束），
JSON 材料边数 6→10、段落覆盖 41%→49%，无新增错边
（"we apply dropout"、裸词 "embedding/attention" 已被守卫拦截）。

## 1. 基线效率（自动起草路径，无 Agent 操作）

| 语料 | 请求数（prepare+apply+verify） | 图谱规模 | 证据核验 | verify |
|---|---|---|---|---|
| 英文合成 9 段 | 3 | 10 节点 / 7 边 / 冲突 1 组 | 22/22 | 0 |
| 中文合成 5 段 | 3 | 10 节点 / 5 边 / 冲突 1 组（跨篇 82.4% vs 68.9%） | 22/22 | 0 |
| 真实论文 110 段（**JSON 材料**，v1.2.2） | 3 | 125 节点 / 10 边（含 self-attention 等构件边） | 142/142 | 0 |
| 真实论文 110 段（**JSON 材料**，v1.2.1） | 3 | 122 节点 / 6 边（含 paper-PROPOSES->Transformer） | 135/135 | 0 |
| 真实论文 110 段（PDF 回退） | 3 | 120 节点 / 4 边（拼接句已过滤） | 131/131 | 0 |

效率口径：不依赖 Skill 时，Agent 需自行解析材料格式、逐段阅读并维护证据引用，
同等段落规模通常需要 10 次以上模型请求且无法保证证据可逐字核验；
本 Skill 的确定性基线固定为 3 次请求，剩余预算全部可用于审改与案例问题。

## 2. Agent 混合流（英文合成 + 26 条人工操作）

18 节点 / 15 边（agent 14 节点·11 边 + auto 4 节点·4 边，同键去重 agent 优先）、
冲突 2 组、段落覆盖 100%、3 个案例查询全部命中、证据 47/47、verify=0、selftest=OK。

## 3. 失败模式目录（自测三轮共 22 项，全部修复并回归）

| 类别 | 典型实例 | 处置 |
|---|---|---|
| 证据张冠李戴 | 两篇论文同段落号 p0001，证据按段落号键取错来源 | 键改为 (source_id, paragraph_id) |
| 否定句误起草 | "does not outperform" → OUTPERFORMS | 否定守卫（cue 前 60 字符扫描） |
| 话语词实体化 | "Training"/"Compared"/"Recent" 成节点 | 句中大写证据规则（驼峰/全大写/函数词前置/跨段复现豁免；句首出现不计） |
| 类型误判 | "EchoBlock improves accuracy" → EchoBlock 判为 metric | 后随动词守卫；出现级类型优先、全局主导兜底 |
| 方向/客体错误 | "outperforms … by 2.0 BLEU" 客体取成 BLEU | relation_types.csv 端点类型强制 + 次优客体重选 |
| 同名异物融合 | Delta（数据集 vs 方法） | 按类型拆分两个实体并记录 non_merge |
| 跨源冲突丢失 | 同 (主,关系,客) 去重吞掉第二来源边 | 去重键含来源；冲突组双方保留 |
| 作者块/表格碎片 | "Jakob Uszkoreit-USES->Google Brain"；"3x3" 实体 | @/∗†‡ 与 ≥6 数字行过滤；断词连字符拼接句过滤 |
| 引用编号数值 | "[3]" 的 3 成 ACHIEVES 值 | 数值前字符为 [/(字母/连字符 跳过 |
| CJK 支持缺失 | canon() 清空汉字致全库碰撞；。不切断句子；中文缩写对吞掉"本文提出" | canon 保留 CJK；全角句号直接断句；中文扩展名前缀清洗；中文线索词/类型提示 |
| 注册表污染 | "We present experiments on CIFAR-10" 把数据集注册为所提方法 | proposed 注册要求正向方法型证据 |
| 模板注入 | 伪引文实体/无证据关系/坏合并 | 全部拒绝并记错误级问题，verify 退出码 1 |

## 4. 已知残余噪声（如实说明）

- PDF 文本层回退下，双栏拼接句按"断词连字符"整体跳过（精确率优先，召回下降）；
  干净 JSON/文本输入不受影响；
- 出现级类型推断对罕见上下文仍可能误判（如 GPU 判为 material），Agent 可用 `drop` 删除；
- SUPPORTS/CONTRADICTS/CAUSES/IS_A/MEASURES 仍留给 Agent 判断，自动起草只覆盖 9 类高精度关系。
