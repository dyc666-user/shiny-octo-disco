# 结构、字段与受控词表

## 1. 纳米出版物结构

每条记录四个命名图（TriG）或四个节点（JSON-LD）：

| 图 | 内容 | 关键谓词 |
|---|---|---|
| Head | 声明这是一个纳米出版物并指向其余三图 | `np:hasAssertion`、`np:hasProvenance`、`np:hasPublicationInfo` |
| assertion | 断言本身：原文句、主体、关系、宾语、数值、条件、极性 | `ex:claimText`、`ex:subject`、`ex:relation`、`ex:object`、`ex:value`、`ex:unit`、`ex:condition`、`ex:comparison`、`ex:polarity` |
| provenance | 证据与来源 | `ex:evidenceQuote`、`ex:page`、`ex:paragraph`、`ex:support`、`ex:verified`、`prov:wasDerivedFrom`、`prov:wasGeneratedBy` |
| pubinfo | 发布信息 | `pav:createdOn`、`pav:createdBy`、`dct:license`、`ex:paperTitle`、`ex:paperYear`、`ex:paperDoi`、`ex:sourceSha256` |

IRI 规则：`https://w3id.org/paper-nanopub/<sha12>/NPnnnn`，`sha12` 为 `sha256(title|file_sha256)` 前 12 位；同一论文重复运行前缀稳定，便于去重与增量更新。

## 2. 断言字段

| 字段 | 含义 | 缺失时 |
|---|---|---|
| `text` | 断言原文（未改写；复合句切分后的分句） | 必填 |
| `subject` | 主语短语 | 空字符串 + `subject_missing` |
| `relation` | 受控关系 | `UNKNOWN` + `relation_unknown` |
| `object` | 宾语 / 比较对象 | 空字符串 |
| `value` | 数值及其单位（如 `28.4 BLEU`） | 空 |
| `condition` | 成立条件（数据集、设置） | 空 |
| `comparison` | 比较目标（`than ...`） | 空 |
| `polarity` | `positive` / `negative` | 按否定词判定 |
| `frame_confidence` | 0.35–0.95，由关系、主语、宾语、数值四项累加 | 必填 |
| `subject_resolved` | 主语是否由代词/回指解析得到 | 布尔，默认 `false` |
| `split_from` | 若由复合句切出，保留原句 | 空 |
| `evidence` | 见下 | 必填 |

## 3. 证据字段

| 字段 | 含义 |
|---|---|
| `quote` | 原文逐字片段（≤700 字符），覆盖断言全部数字 |
| `page` | 页码（1 起） |
| `para` | 段号，如 `S19-P1` |
| `section` / `section_title` | 章节编号与标题 |
| `verified` | 与页面文本逐字比对是否通过 |
| `verify_mode` | `exact` / `exact-short` / `normalized`，或失败原因 |
| `support` | `direct`（关系/主语/数字/极性线索均一致）、`partial`（数字齐全但关系或主语线索不同）或 `indirect` |
| `support_confidence` | 0.35–0.95 的证据置信度 |
| `support_reasons` | 逐项说明数字、关系、主语、极性是否匹配 |
| `relation_match` | 证据片段是否含相同关系线索 |
| `subject_hit` | 主语词是否出现在证据片段 |
| `polarity_match` | 否定极性是否一致 |
| `overlap` | 断言与证据的词重叠比例 |

## 4. 关系词表

| 关系 | 触发词（正则摘要） | 语义 |
|---|---|---|
| `OUTPERFORMS` | outperform / surpass / beat / better than / exceed / outpace | 优于比较对象 |
| `SHOWS` | show / find / demonstrate / reveal / observe / indicate / suggest / confirm | 报告一项发现 |
| `EVALUATES` | evaluate / measure / assess / benchmark / test | 评测行为 |
| `HAS` | have / has / contain / include / consist / comprise | 属性或组成 |
| `IMPROVES` | improve / enhance / boost / ameliorate | 指标提升 |
| `REDUCES` | reduce / decrease / lower / drop / mitigate / alleviate / shorten | 指标下降 |
| `INCREASES` | increase / raise / grow / augment / amplify | 指标上升 |
| `ACHIEVES` | achieve / reach / obtain / report / score / establish / attain | 达到某数值或状态 |
| `CAUSES` | cause / lead to / result in / give rise to / induce / trigger | 因果 |
| `CORRELATES_WITH` | correlate / associated with | 相关 |
| `USES` | use / employ / adopt / leverage / utilize / rely on / depend on / build on | 使用某方法或数据 |
| `PROPOSES` | propose / introduce / present / develop / design / build / construct / describe | 提出（非真值断言，通常不单独成条） |
| `IS_A` | is / are / refers to / denotes / is known as / is termed | 定义或类别 |
| `COMPARED_WITH` | compare | 显式比较 |
| `PREDICTS` | predict / forecast / infer / estimate | 预测或估计 |
| `LEARNS` | learn / train / optimize / fit / fine-tune | 训练或优化 |
| `GENERATES` | generate / produce / yield / synthesize / create | 生成或产出 |
| `ENABLES` | enable / allow / facilitate / permit / support | 使能或支持 |
| `GENERALIZES` | generalize / transfer / extrapolate / adapt | 泛化或迁移 |
| `ENCODES` | encode / represent / embed / capture / extract / compute / model | 表示或建模 |
| `UNKNOWN` | 其他 | 不强行归类 |

## 5. TriG 片段（真实输出格式）

```trig
@prefix np: <http://www.nanopub.org/nschema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix pav: <http://purl.org/pav/> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix sio: <http://semanticscience.org/resource/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix ex: <https://w3id.org/paper-nanopub/> .

<https://w3id.org/paper-nanopub/a909a8630389/NP0001#Head> {
  <https://w3id.org/paper-nanopub/a909a8630389/NP0001> a np:Nanopublication ;
    np:hasAssertion <https://w3id.org/paper-nanopub/a909a8630389/NP0001#assertion> ;
    np:hasProvenance <https://w3id.org/paper-nanopub/a909a8630389/NP0001#provenance> ;
    np:hasPublicationInfo <https://w3id.org/paper-nanopub/a909a8630389/NP0001#pubinfo> .
}
```

`nanopubs.jsonld` 用同一批字段构成 `@context` 与 `@graph`，节点数等于纳米出版物数，供不熟悉 TriG 的下游直接解析。
