"""Review deck for the knowledge graph: overview, pipeline, entities, relations,
cross-paper alignment, executed queries, limits."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .pptx_lite import TemplateDeck, _para, rect, table, textbox

W, H = 960, 540
M = 56
TEAL = "1F6F78"
INK = "1B2430"
MUTED = "5A6B7B"
RED = "B03A48"


def _p(text: str, size: float, color: str = INK, bold: bool = False) -> str:
    return _para([(text, size, {"color": color, "bold": bold})], line_spacing=1.06)


def _clip(text: str, n: int) -> str:
    t = " ".join((text or "").split())
    if len(t) <= n:
        return t
    cut = t[: n - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:，；：") + "…"


def _head(s, kicker: str, title: str, footer: str) -> None:
    s.add(rect(0, 0, 14, H, TEAL, name="SideBar"))
    s.add(textbox(M, 46, W - 2 * M, 20, [_p(kicker, 11, TEAL, True)]))
    s.add(textbox(M, 70, W - 2 * M - 30, 46, [_p(_clip(title, 64), 24, INK, True)]))
    s.add(rect(M, 122, W - 2 * M, 2, "D8E0E8", name="Rule"))
    s.add(textbox(M, H - 34, W - 2 * M, 18, [_p(footer, 9, MUTED)]))


def _template() -> Optional[str]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for cand in (os.environ.get("PAPERDECK_TEMPLATE"),
                 os.path.join(root, "assets", "base.pptx"),
                 os.path.join(root, "..", "assets", "base.pptx")):
        if cand and os.path.exists(cand):
            return cand
    try:
        from .template_data import BASE_PPTX_B64
    except Exception:
        return None
    import base64
    import tempfile
    out = os.path.join(tempfile.gettempdir(), "paper_kg_base.pptx")
    if not os.path.exists(out):
        with open(out, "wb") as fh:
            fh.write(base64.b64decode(BASE_PPTX_B64))
    return out


def build(view: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
    g = view.get("graph") or {}
    qa = view.get("qa") or {}
    nodes = view.get("nodes") or []
    edges = view.get("edges") or []
    queries = view.get("queries") or []
    conflicts = view.get("conflicts") or []
    merges = view.get("merge_log") or []
    sources = view.get("sources") or []
    unc = view.get("uncertainty") or []

    tpl = _template()
    deck = TemplateDeck(tpl, W, H) if tpl else TemplateDeck(None, W, H)
    meta: List[Dict[str, Any]] = []

    # 1 title / overview
    s = deck.add_slide()
    s.add(rect(0, 0, 14, H, TEAL, name="SideBar"))
    s.add(textbox(M, 58, W - 2 * M, 20, [_p("KNOWLEDGE GRAPH · 文献知识图谱", 11, TEAL, True)]))
    s.add(textbox(M, 92, W - 2 * M - 40, 60,
                  [_p(_clip(f"案例 {view.get('case_id') or ''}：{len(sources)} 篇材料 → 节点 + 边 + 证据", 110), 24, INK, True)]))
    x = M
    for label, val in (("节点", g.get("nodes", 0)), ("边", g.get("edges", 0)),
                       ("跨篇对齐", g.get("cross_source_nodes", 0)),
                       ("证据核验", f"{qa.get('evidence_verified', 0)}/{qa.get('evidence_total', 0)}")):
        s.add(textbox(x, 210, 170, 70, [_p(str(val), 26, TEAL, True), _p(label, 9.5, MUTED)]))
        x += 190
    src_lines = []
    for row in sources[:3]:
        tag = row.get("doi") or row.get("title") or row.get("file")
        src_lines.append(f"· {row.get('source_id', '')}：{_clip(str(tag), 80)}")
    s.add(textbox(M, 310, W - 2 * M, 120, [_p(t, 10, MUTED) for t in src_lines] or [_p("来源未提供", 10, MUTED)]))
    s.notes = [f"讲稿：本图谱从 {len(sources)} 篇材料构建，共 {g.get('nodes', 0)} 个节点、{g.get('edges', 0)} 条边。",
               f"证据核验 {qa.get('evidence_verified', 0)}/{qa.get('evidence_total', 0)} 条逐字通过。"]
    meta.append({"slide": 1, "kind": "title", "title": "图谱概览", "refs": [], "notes": s.notes})

    # 2 pipeline
    s = deck.add_slide()
    _head(s, "01 · 构建流程", "解析 → 候选 → 建图 → 核验 → 查询", "规则见 SKILL.md 与 references/SCHEMA.md")
    steps = [
        ("材料解析", "material.json / primary / secondary / JATS XML；位置=段落 ID，无 PDF 页码"),
        ("候选提示", "大写短语、缩写展开、材料式分子式、14 类关系动词线索，仅作提示"),
        ("代理建图", "graph_edits.jsonl 逐条写入；实体与边必须带逐字证据"),
        ("机械核验", "引文逐字比对段落；同名归一并记录依据；跨篇冲突双方保留"),
        ("真实查询", "结构化 + 自由文本查询；无证据时如实回答无法确定"),
    ]
    y = 142
    for k, v in steps:
        s.add(textbox(M, y, 150, 24, [_p(k, 11, TEAL, True)]))
        s.add(textbox(M + 160, y, 660, 40, [_p(v, 10, INK)]))
        y += 64
    s.notes = ["讲稿：脚本负责解析、核验与查询，模型只负责在证据约束下写图操作；共现不算关系。"]
    meta.append({"slide": 2, "kind": "pipeline", "title": "构建流程", "refs": [], "notes": s.notes})

    # 3 entities by type
    s = deck.add_slide()
    _head(s, "02 · 实体", "按类型分布与别名归一", "合并依据全部留痕（merge_log）")
    by_type = g.get("by_type") or {}
    rows = [[{"text": "类型", "size": 10}, {"text": "数量", "size": 10}, {"text": "示例", "size": 10}]]
    for t, c in [(t, c) for t, c in by_type.items() if c][:8]:
        sample = _clip(", ".join(n["name"] for n in nodes if n["type"] == t)[:60] or "—", 60)
        rows.append([{"text": t, "size": 9, "bold": True}, {"text": str(c), "size": 9},
                     {"text": sample, "size": 9}])
    if len(rows) > 1:
        s.add(table(M, 140, W - 2 * M, 30 * len(rows), [140, 80, W - 2 * M - 220], rows))
    mg = [f"· {_clip(m.get('merged_name') or str(m.get('merged')), 40)} → {m.get('into')}：{_clip(m.get('reason'), 70)}"
          for m in merges[:4]]
    s.add(textbox(M, 150 + 30 * len(rows), W - 2 * M, 110,
                  [_p("合并记录（节选）", 10, TEAL, True)] + [_p(t, 9.5, MUTED) for t in mg]))
    s.notes = [f"讲稿：实体按 {len(by_type)} 类组织；同名归一 {len(merges)} 次，依据写入 merge_log。"]
    meta.append({"slide": 3, "kind": "entities", "title": "实体与归一", "refs": [], "notes": s.notes})

    # 4 relations with evidence
    s = deck.add_slide()
    _head(s, "03 · 关系与证据", "每条边可回到来源段落", "引用标记附近的关系自动标 attribution=reported")
    y = 140
    for e in edges[:5]:
        ev0 = (e.get("evidence") or [{}])[0]
        head = f"[{e['id']}] {_clip(e['subject_name'], 24)} —{e['relation']}→ {_clip(e['object_name'], 24)}"
        if e.get("value"):
            head += f"（{ _clip(e['value'], 40)}）"
        s.add(textbox(M, y, W - 2 * M, 22, [_p(head, 10.5, INK, True)]))
        s.add(textbox(M + 18, y + 20, W - 2 * M - 18, 30,
                      [_p(f"证据 {ev0.get('source_id')}/{ev0.get('paragraph_id')}：{_clip(ev0.get('quote') or '', 90)}",
                          9, MUTED)]))
        y += 56
    s.notes = ["讲稿：每条边带来源、段落 ID 与逐字引文；方向以原文陈述为准。"]
    meta.append({"slide": 4, "kind": "relations", "title": "关系与证据", "refs": [], "notes": s.notes})

    # 5 cross-paper alignment & conflicts
    s = deck.add_slide()
    _head(s, "04 · 跨篇对齐与冲突", "同概念合并留依据，异结果双方保留", "不同论文的数值与条件绝不合成一个结论")
    cross = [n for n in nodes if len({x.get("source_id") for x in n.get("sources", [])}) > 1][:3]
    lines: List[str] = []
    for n in cross:
        srcs = "; ".join(sorted({x.get("source_id") for x in n.get("sources", [])}))
        lines.append(f"· 跨篇节点 {n['name']}（{n['type']}）：来源 {srcs}")
    for c in conflicts[:3]:
        vs = " ｜ ".join(f"{v.get('value') or '—'}@{'/'.join(v.get('sources') or [])}" for v in c.get("variants") or [])
        lines.append(f"· 冲突 [{c['group']}] {c['subject']}—{c['relation']}→{c['object']}：{vs}")
    s.add(textbox(M, 140, W - 2 * M, 320, [_p(t, 10, INK) for t in lines] or [_p("无跨篇节点与冲突", 10, MUTED)]))
    s.notes = ["讲稿：跨篇对齐只合并概念节点，数值与条件各立各的边；冲突组双方保留。"]
    meta.append({"slide": 5, "kind": "alignment", "title": "跨篇对齐与冲突", "refs": [], "notes": s.notes})

    # 6 queries
    s = deck.add_slide()
    _head(s, "05 · 查询", "真实执行的查询与证据", "无证据支持的问题如实回答无法确定")
    y = 140
    for i, item in enumerate(queries[:4], 1):
        res = item["result"]
        if res.get("determined"):
            n_edges = res.get("edge_count", len(res.get("edges") or []))
            head = f"Q{i} {_clip(item['label'], 70)} → 命中 {n_edges} 条边"
        else:
            head = f"Q{i} {_clip(item['label'], 70)} → 无法确定"
        s.add(textbox(M, y, W - 2 * M, 24, [_p(head, 10, INK)]))
        y += 34
    s.notes = [f"讲稿：本案例执行 {len(queries)} 个查询，含案例问题与自动查询；细节见 queries.md。"]
    meta.append({"slide": 6, "kind": "queries", "title": "查询与证据", "refs": [], "notes": s.notes})

    # 7 limits
    s = deck.add_slide()
    _head(s, "06 · 边界与接管", "哪些是机器判定，哪些需要人工", "未报告与冲突单列，不写成事实")
    body = [_p(f"· {_clip(u, 110)}", 9.5, MUTED) for u in unc[:7]]
    s.add(textbox(M, 140, W - 2 * M, 320, body or [_p("无额外不确定项", 10, INK)]))
    s.notes = ["讲稿：最后一页列出不确定项与人工接管位置。"]
    meta.append({"slide": 7, "kind": "limits", "title": "边界", "refs": [], "notes": s.notes})

    os.makedirs(out_dir, exist_ok=True)
    pptx_path = os.path.join(out_dir, "kg_deck.pptx")
    deck.save(pptx_path)
    notes_path = os.path.join(out_dir, "speaker_notes.md")
    with open(notes_path, "w", encoding="utf-8") as fh:
        for m in meta:
            fh.write(f"## Slide {m['slide']} · {m.get('title') or m['kind']}\n")
            for line in m["notes"]:
                fh.write(f"- {line}\n")
            fh.write("\n")
    return {"pptx": pptx_path, "slides": meta, "slide_count": len(deck.slides), "notes": notes_path}
