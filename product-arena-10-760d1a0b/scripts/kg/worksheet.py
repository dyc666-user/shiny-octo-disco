"""Batch worksheets for the agent: paragraphs + spotted candidates.

The agent answers by appending graph edit operations to ``graph_edits.jsonl``;
the worksheet itself never becomes graph content.
"""
from __future__ import annotations

from typing import Any, Dict, List

from . import candidates as cand

EDIT_SPEC = """## 写入格式（graph_edits.jsonl，一行一个操作）

实体：
{"op":"entity","name":"ResNet","type":"method","aliases":["ResNet-50"],
 "evidence":[{"source_id":"primary","paragraph_id":"p0005","quote":"原文短句（必须逐字出自该段）"}]}

关系：
{"op":"relation","subject":"ResNet","relation":"OUTPERFORMS","object":"VGG",
 "value":"top-5 error 3.57%","condition":"on ImageNet test",
 "evidence":[{"source_id":"primary","paragraph_id":"p0012","quote":"原文短句"}]}

合并（仅当有依据；不同论文的数值/条件/样本绝不合并为一个结论）：
{"op":"merge","from":"ResNet-50","into":"ResNet","reason":"同段定义 ResNet-50 为 ResNet 变体"}

不得合并（同名异物或仅共享通用术语）：
{"op":"no_merge","a":"residual connection(paper1)","b":"residual connection(paper2)","reason":"共享方法术语不等于同一样品/实例"}

规则：
1. type ∈ paper/researcher/material/method/task/metric/dataset/conclusion/other；
   relation ∈ PROPOSES/USES/EVALUATES_ON/OUTPERFORMS/IMPROVES/COMPARES_WITH/SUPPORTS/
   CONTRADICTS/REPORTS/ACHIEVES/BASED_ON/CAUSES/MEASURES/IS_A。
2. 每个实体与每条关系必须带 ≥1 条 evidence；quote 必须逐字出自 source_id/paragraph_id
   所指段落（空白/连字符差异可容忍），否则核验判错。
3. 共现不是关系：只有原文明确陈述的关系才可建立；转述他人的结论 quote 中含引用标记
   （如 [12]）时该边会被自动标 attribution=reported。
4. 不同论文的同一概念可以合并为一个节点（各自保留来源），但它们的数值结果、实验条件、
   样品各立各的边，绝不合并成一个值。
"""


def worksheet(paragraphs: List[Dict[str, Any]], start: int, count: int,
              node_types: List[str], relations: List[str]) -> str:
    batch = paragraphs[start:start + count]
    total = len(paragraphs)
    lines: List[str] = []
    if start == 0:
        lines.append(f"# 图谱构建工作单（共 {total} 段，分 {(total + count - 1) // max(1, count)} 批）\n")
        lines.append(EDIT_SPEC)
    done = start + len(batch)
    lines.append(f"\n## 第 {start + 1}–{done} 段（共 {total} 段，本批后剩余 {total - done} 段）\n")
    for p in batch:
        lines.append(f"### {p['source_id']}/{p['paragraph_id']}"
                     + (f" · {p['section']}" if p.get("section") else "")
                     + (f" · 抽取页 p.{p['page']}" if p.get("page") else ""))
        lines.append("```text")
        lines.append(p["text"][:1500])
        lines.append("```")
        ents = cand.spot_entities(p["text"])
        rels = cand.spot_relations(p["text"])
        if ents:
            lines.append("候选实体：" + "；".join(f"{e['name']}({e['hint']})" for e in ents[:12]))
        if rels:
            lines.append("候选关系线索：" + "；".join(f"{r['relation']}[{r['cue']}]" for r in rels[:8]))
        lines.append("")
    if done < total:
        lines.append(f"下一批：`worksheet --start {done} --count {count}`")
    else:
        lines.append("全部批次已列出。下一步：运行 `apply` 建图并核验，再 `verify`。")
    return "\n".join(lines)
