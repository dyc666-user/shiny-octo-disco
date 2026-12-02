# 最小示例（合成，非平台案例）

`examples/minimal/` 是**合成文档**：页眉写明 “SYNTHETIC EXAMPLE - NOT A REAL PAPER”。
内容为演示接口而编写，不是任何正式案例的答案，不代表平台成绩。

## 1. 输入

`case.json`：

```json
{
  "case_id": "example-synthetic-claimnet",
  "task": "SYNTHETIC EXAMPLE (not an official case). Split claims, bind evidence, export TriG.",
  "output_contract": {"claims": "断言", "evidence": "证据", "nanopubs": "纳米出版物",
                      "quality": "质量检查", "uncertainty": "不确定", "status": "状态",
                      "slides": "幻灯片", "speaker_notes": "讲稿"}
}
```

`paper.pdf` 为两页合成论文，含摘要、引言、方法、结果（一张表）、局限、结论。PDF 以 base64 内嵌在 `examples/decode_example.py`：

```bash
python3 examples/decode_example.py     # -> examples/minimal/paper.pdf
```

## 2. 调用

```bash
python3 scripts/paper_nanopub.py run \
  --case examples/minimal/case.json --input examples/minimal \
  --work examples/minimal/work --out examples/minimal/expected --deck 0 --no-render
python3 scripts/paper_nanopub.py verify --out examples/minimal/expected --work examples/minimal/work
python3 scripts/validate_trig.py --trig examples/minimal/expected/nanopubs.trig.txt \
  --jsonld examples/minimal/expected/nanopubs.jsonld.txt
python3 scripts/selftest.py --out examples/minimal/expected
```

去掉 `--deck 0` 即生成 8 页幻灯片、讲稿与预览；示例目录为保持纯文本而关闭。

## 3. 实际输出（这次运行）

```json
{"status": "success", "pages": 2, "claims": 3, "with_frame": 3,
 "verified": 3, "direct": 3, "issues": 0, "errors": 0}
```

`expected/claims.json` 三条：

| ID | 关系 | 主语 | 宾语 | 数值 |
|---|---|---|---|---|
| C1 | ACHIEVES | ClaimNet | 92% claim coverage and 100% evidence precision | 92 % |
| C2 | REDUCES | ClaimNet | manual checking time | 40 % |
| C3 | REDUCES | baseline merges claims per paragraph into one sentence | anchor coverage to | 74 % |

`expected/nanopubs.trig.txt`（运行时写 `nanopubs.trig`；示例目录为避免非文本扩展名改为 `.txt`，`result.json` 的 `formats` 已同步）生成 3 条纳米出版物，每条四个命名图；`validate_trig.py` 输出 `errors: []`，JSON-LD 节点数为 3。

## 4. 说明

- C3 的主语偏长，是启发式框架的真实结果，未改写断言，也未强行截断成不忠实的短语；
- 表格数值（74/92）只用于人工核对，不单独生成断言；
- `expected/` 可删除后按上面命令复现；
- 正式案例由平台提供，本目录不含任何正式案例材料或答案。
