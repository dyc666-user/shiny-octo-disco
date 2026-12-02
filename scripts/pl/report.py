"""Write the polished manuscript, the change table and the QA report."""
from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, List


def _clip(text: str, n: int = 160) -> str:
    t = " ".join((text or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def write_changes(out_dir: str, changes: List[Dict[str, Any]]) -> Dict[str, str]:
    json_path = os.path.join(out_dir, "changes.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(changes, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    csv_path = os.path.join(out_dir, "changes.csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "section", "status", "original", "revised", "types", "rules", "reason"])
        for c in changes:
            types = ",".join(sorted({e["type"] for e in c.get("edits") or []}))
            rules = ",".join(sorted({e["rule"] for e in c.get("edits") or []}))
            reason = c.get("reason") or "; ".join(sorted({e["reason"] for e in c.get("edits") or []}))
            w.writerow([c["id"], c.get("section", ""), c["status"], c["original"], c["revised"],
                        types, rules, reason])
    return {"json": os.path.basename(json_path), "csv": os.path.basename(csv_path)}


def write_ledger(out_dir: str, ledger: List[Dict[str, Any]]) -> str:
    path = os.path.join(out_dir, "sentence_ledger.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(ledger, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return os.path.basename(path)


def write_source_map(out_dir: str, source_map: List[Dict[str, Any]]) -> str:
    path = os.path.join(out_dir, "source_map.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(source_map, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return os.path.basename(path)


def write_glossary(out_dir: str, glossary: Dict[str, Any]) -> str:
    path = os.path.join(out_dir, "glossary.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(glossary, fh, ensure_ascii=False, indent=2)
    return os.path.basename(path)


def write_qa(out_dir: str, qa: Dict[str, Any]) -> str:
    path = os.path.join(out_dir, "qa_report.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(qa, fh, ensure_ascii=False, indent=2)
    return os.path.basename(path)


def write_report(out_dir: str, result: Dict[str, Any]) -> str:
    s = result.get("summary") or {}
    qa = result.get("qa") or {}
    lines = ["# 学术语言润色报告\n"]
    lines.append(f"- 稿件：`{result.get('manuscript', {}).get('name', '')}`（{result.get('language')}，"
                 f"{s.get('sentences', 0)} 句）")
    lines.append(f"- 状态：**{result.get('status')}**")
    lines.append(f"- 处理：{s.get('sentences', 0)} 句，修改 {s.get('changed', 0)} 句，"
                 f"回退 {s.get('reverted', 0)} 句，未改 {s.get('unchanged', 0)} 句，编辑 {s.get('edits', 0)} 处")
    lines.append(f"- 逐句台账：`sentence_ledger.json`（{s.get('ledger', s.get('sentences', 0))} 条，含未改句）")
    lines.append(f"- 来源锚点：`source_map.json`（{s.get('source_tokens', 0)} 个数字/引用/图表 token）")
    lines.append(f"- 保护性校验：数字 {qa.get('numbers_preserved')}，引用 {qa.get('citations_preserved')}，"
                 f"图表指向 {qa.get('references_preserved')}，限定词 {qa.get('hedges_preserved')}，"
                 f"量词 {qa.get('quantifiers_preserved')}，强度 {qa.get('intensities_preserved')}，"
                 f"否定 {qa.get('negation_preserved')}")
    lines.append(f"- 二次回读稳定性：{s.get('stability_second_pass_edits', 0)} 处（0 表示再跑一遍不会继续改）")
    if s.get("by_type"):
        lines.append("- 修改类型：" + "，".join(f"{k} {v}" for k, v in sorted(s["by_type"].items())))
    lines.append("\n## 逐句修改\n")
    lines.append("| ID | 位置 | 状态 | 原文 | 改文 | 类型 / 理由 |")
    lines.append("|---|---|---|---|---|---|")
    for c in (result.get("changes") or [])[:60]:
        types = ", ".join(sorted({e["type"] for e in c.get("edits") or []}))
        reason = c.get("reason") or "; ".join(sorted({e["reason"] for e in c.get("edits") or []}))
        lines.append(f"| {c['id']} | {c.get('section', '')} | {c['status']} | {_clip(c['original'], 90)} | "
                     f"{_clip(c['revised'], 90)} | {types}：{_clip(reason, 70)} |")
    if not result.get("changes"):
        lines.append("| — | — | 无需修改 | — | — | 未发现可安全修改的硬错误 |")
    if result.get("flags"):
        lines.append("\n## 需人工确认（未自动修改）\n")
        for f in result["flags"][:30]:
            lines.append(f"- {f['sentence']}（{f['section']}）`{f['text']}`：{f['reason']}")
    g = result.get("glossary") or {}
    lines.append("\n## 术语\n")
    if (g.get("terms") or []):
        lines.append("| 原写法 | 统一为 | 次数 | 来源 | 状态 |")
        lines.append("|---|---|---|---|---|")
        for t in g["terms"]:
            lines.append(f"| {t['source']} | {t['target']} | {t.get('count', 0)} | {t.get('origin', '')} | {t.get('status', '')} |")
    else:
        lines.append("未提供术语表，也未发现可安全统一的拼写变体。")
    for c in g.get("conflicts") or []:
        lines.append(f"- 术语冲突：{c['source']} → {c['targets']}（{c['reason']}）")
    if result.get("uncertainty"):
        lines.append("\n## 边界与待确认\n")
        for u in result["uncertainty"]:
            lines.append(f"- {u}")
    lines.append("\n## 自查\n")
    lines.append("- `python3 scripts/polish.py check --out <out>` 重新核对文件与不变量。")
    lines.append("- 原文与改文逐句对照见 `changes.csv` 与 `changes.json`；全句状态见 `sentence_ledger.json`；数字、引用、图表指向、量词、强度与限定词在 `qa_report.json`；token 级来源见 `source_map.json`。")
    path = os.path.join(out_dir, "polish_report.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return os.path.basename(path)
