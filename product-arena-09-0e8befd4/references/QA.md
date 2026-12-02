# 质量检查：代码、级别与处置

`qa_report.json` 的 `issues` 每条包含 `claim`、`code`、`severity`、`detail`；`summary.by_issue` 按类型计数，`summary.errors` 为错误级数量。

| 代码 | 级别 | 判定 | 处置 |
|---|---|---|---|
| `too_broad` | warn | 断言超过 45 词 | 回到原文再切；或作为背景，不作为断言 |
| `subject_missing` | warn | `subject` 为空 | 人工补主语，或在卡片中标注“主语未抽出” |
| `relation_unknown` | warn | 关系不在受控词表 | 人工映射到 12 类之一；不要强行套用 |
| `no_evidence` | error | 没有绑定到证据 | 检查段落切分与页码 |
| `evidence_unverified` | error | 引文与页面文本不逐字一致 | 按 `verify_mode` 定位断行、上标或字符差异 |
| `evidence_number_mismatch` | error | 断言里的数字不在证据窗口 | 扩展窗口或修正断言 |
| `polarity_mismatch` | error | 断言否定而证据无否定 | 检查 `not/no/never` 是否被切分丢失 |
| `evidence_too_short` | warn | 证据少于 6 词 | 通常不足以支撑，扩展窗口 |
| `indirect_support` | warn | 证据不足：数字或关系/主语线索缺失 | 需要人工确认是否真的支持 |
| `partial_support` | warn | 数字齐全但关系或主语线索不同 | 按 `support_reasons` 逐项核对后再定级 |
| `duplicate` | warn | 归一化文本与已有断言相同 | 合并或删除后者 |

## 判定口径

- **错误级**只给“可机械判定且确定有问题”的情况：无证据、校验失败、数字缺失、否定错配；
- **警告级**给“需要人工判断”的情况：过宽、缺主语、未知关系、证据偏短、间接支撑、重复；
- `status=success` 要求错误级为 0 且全部证据校验通过；否则 `partial`；
- 每条问题都带 `claim` 编号，可直接在 `claims.json` 或 `claims.md` 中定位。

## 自检命令

```bash
python3 scripts/paper_nanopub.py verify --out /app/output --work /app/work
python3 scripts/validate_trig.py --trig /app/output/nanopubs.trig --jsonld /app/output/nanopubs.jsonld
python3 scripts/selftest.py --out /app/output
```

期望：`verify` 输出 `unverified=0`；`validate_trig` 输出 `errors: []` 且 `nanopubs` 与记录数一致；`selftest` 输出 `SELFTEST OK`。
