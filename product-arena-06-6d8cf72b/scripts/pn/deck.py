"""Editable summary deck with speaker notes and page-level evidence."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .pptx_lite import TemplateDeck, _para, rect, table, textbox

W, H = 960, 540
M = 56
TEAL = "1F6F78"
INK = "1B2430"
MUTED = "5A6B7B"
LIGHT = "EEF2F5"
RED = "B03A48"


def _p(text: str, size: float, color: str = INK, bold: bool = False) -> str:
    return _para([(text, size, {"color": color, "bold": bold})], line_spacing=1.08)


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
    out = os.path.join(tempfile.gettempdir(), "papernotes_base.pptx")
    if not os.path.exists(out):
        with open(out, "wb") as fh:
            fh.write(base64.b64decode(BASE_PPTX_B64))
    return out


def _ref(entry: Dict[str, Any]) -> str:
    return f"p.{entry.get('page')} · {entry.get('section')}"


def build(result: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
    paper = result.get("paper") or {}
    card = result.get("card") or {}
    secs = result.get("section_notes") or []
    knowledge = result.get("knowledge_points") or []
    evidence = result.get("evidence") or []
    ver = result.get("verification") or {}
    unc = result.get("uncertainty") or []

    tpl = _template()
    deck = TemplateDeck(tpl, W, H) if tpl else TemplateDeck(None, W, H)
    meta: List[Dict[str, Any]] = []

    # 1 title
    s = deck.add_slide()
    s.add(rect(0, 0, 14, H, TEAL, name="SideBar"))
    s.add(textbox(M, 58, W - 2 * M, 20, [_p("文献总结 · 结构化笔记", 11, TEAL, True)]))
    s.add(textbox(M, 92, W - 2 * M - 40, 140, [_p(_clip(paper.get("title") or "未命名论文", 130), 28, INK, True)]))
    s.add(textbox(M, 236, W - 2 * M, 24,
                  [_p(f"{_clip(', '.join((paper.get('authors') or [])[:3]) or '作者未抽取', 90)} · {paper.get('venue') or 'venue unknown'}", 11, MUTED)]))
    stats = [("页", paper.get("pages", 0)), ("章节", len(secs)), ("知识点", len(knowledge)), ("证据", len(evidence))]
    x = M
    for label, val in stats:
        s.add(textbox(x, 298, 160, 70, [_p(str(val), 26, TEAL, True), _p(label, 9.5, MUTED)]))
        x += 170
    s.add(textbox(M, 398, W - 2 * M, 40,
                  [_p("笔记按论文原有章节组织；每个字段与要点都带页码与段号；未报告项明确标注。", 9.5, MUTED)]))
    s.notes = [f"讲稿：本报告总结《{paper.get('title') or ''}》的研究问题、方法、发现与局限。",
               f"共 {paper.get('pages', 0)} 页、{len(secs)} 个章节，{len(evidence)} 条证据。"]
    meta.append({"slide": 1, "kind": "title", "title": paper.get("title"), "refs": [], "notes": s.notes})

    # 2 paper card
    s = deck.add_slide()
    _head(s, "01 · 论文卡片", "统一字段：研究问题、数据、方法、发现", "字段值均为原文逐字句，右侧标注页码与章节")
    rows = [[{"text": "字段", "size": 10}, {"text": "原文依据（截断）", "size": 10}, {"text": "位置", "size": 10}]]
    for key in ("research_question", "contributions", "data", "method", "conditions", "findings"):
        val = card.get(key) or {}
        e = val.get("entry")
        rows.append([
            {"text": val.get("label", key), "size": 9.5, "bold": True},
            {"text": _clip(e["text"], 92) if e else "未报告", "size": 9},
            {"text": _ref(e) if e else "—", "size": 9},
        ])
    s.add(table(M, 138, 848, 330, [110, 600, 120], rows))
    s.notes = ["讲稿：先看论文卡片。每个字段都指向一条原文句子，未报告的字段留空而不是补写。"]
    refs = [card[k]["entry"] for k in ("research_question", "method", "findings") if card.get(k, {}).get("entry")]
    meta.append({"slide": 2, "kind": "card", "title": "论文卡片",
                 "refs": [{"page": e["page"], "ref": e["section"], "quote": _clip(e["text"], 180)} for e in refs],
                 "notes": s.notes})

    # 3 structure
    s = deck.add_slide()
    _head(s, "02 · 结构", "章节骨架与论文自身顺序一致", "章节来自字号与编号识别；页范围与字符数可复核")
    y = 142
    for sec in secs[:9]:
        s.add(textbox(M, y, 470, 22, [_p(f"{sec['id']}  {_clip(sec['title'], 40)}", 11, INK, True)]))
        s.add(textbox(540, y, 170, 22, [_p(f"p.{sec['page_start']}–{sec['page_end']}", 10, MUTED)]))
        s.add(textbox(720, y, 190, 22, [_p(f"{sec['paragraphs']} 段 · {sec['chars']} 字符", 9, MUTED)]))
        y += 38
    s.notes = [f"讲稿：共 {len(secs)} 章，按论文顺序排列；每章列出页范围与段落数。"]
    meta.append({"slide": 3, "kind": "structure", "title": "章节结构",
                 "refs": [{"page": secs[0]["page_start"], "ref": secs[0]["id"], "quote": secs[0]["title"]}] if secs else [],
                 "notes": s.notes})

    # 4 method
    s = deck.add_slide()
    _head(s, "03 · 方法与条件", "论文实际做了什么、在什么条件下成立", "方法与训练条件分开记录，避免把结论与前提混在一起")
    method = (card.get("method") or {}).get("entry")
    cond = (card.get("conditions") or {}).get("entry")
    y = 140
    for label, e in (("方法", method), ("条件", cond)):
        s.add(textbox(M, y, 120, 24, [_p(label, 11, TEAL, True)]))
        s.add(textbox(M + 130, y - 4, 690, 80, [_p(_clip(e["text"], 300) if e else "未报告", 11.5, INK)]))
        if e:
            s.add(textbox(M + 130, y + 60, 690, 18, [_p(_ref(e), 9, MUTED)]))
        y += 120
    method_secs = [x for x in secs if any(k in (x["title"] or "").lower() for k in ("method", "approach", "model", "方法"))]
    if method_secs:
        s.add(textbox(M, 380, 848, 90,
                      [_p(f"• {_clip(k['text'], 150)}  ({_ref(k)})", 9.5, INK) for k in method_secs[0]["key_points"][:2]]))
    s.notes = ["讲稿：方法回答“怎么做”，条件回答“在什么设置下成立”。两者都在原文有对应句。"]
    meta.append({"slide": 4, "kind": "method", "title": "方法与条件",
                 "refs": [{"page": e["page"], "ref": e["section"], "quote": _clip(e["text"], 180)} for e in (method, cond) if e],
                 "notes": s.notes})

    # 5 findings
    s = deck.add_slide()
    _head(s, "04 · 主要发现", "带数字的结论与对应指标", "数字必须与原文一致；指标名单独列出")
    find = (card.get("findings") or {}).get("entry")
    s.add(textbox(M, 140, 848, 70, [_p(_clip(find["text"], 320) if find else "未找到带数字的结论句", 12, INK)]))
    if find:
        s.add(textbox(M, 200, 848, 20, [_p(_ref(find), 9, MUTED)]))
    metric_vals = (card.get("metrics") or {}).get("values") or []
    if metric_vals:
        s.add(textbox(M, 236, 848, 40, [_p("指标：" + "、".join(metric_vals[:8]), 10, TEAL)]))
    RESULT_WORDS = ("result", "experiment", "evaluation", "translation", "classification",
                    "parsing", "benchmark", "case study", "ablation", "结果", "实验", "评测")
    result_secs = [x for x in secs if any(k in (x["title"] or "").lower() for k in RESULT_WORDS)]
    pts = (result_secs[0]["key_points"] if result_secs else [])[:2]
    s.add(textbox(M, 290, 848, 150,
                  [_p(f"• {_clip(k['text'], 170)}  ({_ref(k)})", 9.8, INK) for k in pts] or [_p("", 9)]))
    s.notes = ["讲稿：主要发现以带数字的结论为准，指标名与数值都可在原文核对。"]
    meta.append({"slide": 5, "kind": "findings", "title": "主要发现",
                 "refs": ([{"page": find["page"], "ref": find["section"], "quote": _clip(find["text"], 180)}] if find else [])
                         + [{"page": p, "ref": "metric", "quote": v} for v, p in zip(metric_vals, (card.get("metrics") or {}).get("pages") or [])][:4],
                 "notes": s.notes})

    # 6 knowledge points
    s = deck.add_slide()
    _head(s, "05 · 知识点", "概念、缩写与定义", "概念来自原文定义句或缩写展开，去重后保留页码")
    rows = [[{"text": "概念", "size": 10}, {"text": "定义（原文）", "size": 10}, {"text": "位置", "size": 10}]]
    for k in knowledge[:8]:
        rows.append([{"text": _clip(k["concept"], 24), "size": 9.5, "bold": True},
                     {"text": _clip(k["definition"], 86), "size": 9},
                     {"text": f"p.{k['page']} · {k['section']}", "size": 9}])
    if len(rows) > 1:
        s.add(table(M, 138, 848, 330, [150, 560, 120], rows))
    s.notes = [f"讲稿：共提取 {len(knowledge)} 个知识点，按出现顺序排列，每条都能回到原文。"]
    meta.append({"slide": 6, "kind": "knowledge", "title": "知识点",
                 "refs": [{"page": k["page"], "ref": k["section"], "quote": _clip(k["definition"], 160)} for k in knowledge[:4]],
                 "notes": s.notes})

    # 7 limitations
    s = deck.add_slide()
    _head(s, "06 · 局限与不确定", "作者承认的限制与解析边界", "未报告的字段不补写；不确定项单列")
    lims = (card.get("limitations") or {}).get("entries") or []
    body = [_p(f"• {_clip(e['text'], 150)}  ({_ref(e)})", 10, INK) for e in lims[:3]]
    body += [_p(f"· {_clip(u, 110)}", 9.2, MUTED) for u in unc[:4]]
    s.add(textbox(M, 140, 848, 320, body or [_p("未找到作者明示的局限段落", 10, INK)]))
    s.notes = ["讲稿：局限分两类——作者自己承认的，和本次解析未能覆盖的；两者都写在页面上。"]
    meta.append({"slide": 7, "kind": "limits", "title": "局限与不确定",
                 "refs": [{"page": e["page"], "ref": e["section"], "quote": _clip(e["text"], 160)} for e in lims],
                 "notes": s.notes})

    # 8 evidence index
    s = deck.add_slide()
    _head(s, "07 · 复核", "证据索引与校验结果", "完整清单见 evidence.json；未通过校验的条目单列")
    s.add(textbox(M, 140, 380, 40, [_p(f"证据 {ver.get('checked', 0)} 条", 14, INK, True)]))
    s.add(textbox(M, 184, 380, 40, [_p(f"未通过 {ver.get('unverified', 0)} 条", 14, RED if ver.get("unverified") else TEAL, True)]))
    by = ver.get("by_role") or {}
    y = 240
    for role, n in list(by.items())[:7]:
        s.add(textbox(M, y, 360, 22, [_p(f"{role}: {n}", 10, MUTED)]))
        y += 30
    s.add(textbox(470, 140, 420, 300, [
        _p("如何使用这份笔记", 11, TEAL, True),
        _p("1. 先读论文卡片，确认研究问题与主要发现；", 9.5, INK),
        _p("2. 按章节顺序看要点，每条后面有页码与段号；", 9.5, INK),
        _p("3. 需要引用时回到 evidence.json 取逐字引文；", 9.5, INK),
        _p("4. 未报告字段与不确定项不要当作结论使用。", 9.5, INK),
    ]))
    s.notes = [f"讲稿：证据共 {ver.get('checked', 0)} 条，未通过 {ver.get('unverified', 0)} 条；完整清单在 evidence.json。"]
    meta.append({"slide": 8, "kind": "evidence", "title": "证据索引",
                 "refs": [{"page": None, "ref": "evidence.json", "quote": "see file"}], "notes": s.notes})

    os.makedirs(out_dir, exist_ok=True)
    pptx_path = os.path.join(out_dir, "notes_deck.pptx")
    deck.save(pptx_path)
    notes_path = os.path.join(out_dir, "speaker_notes.md")
    with open(notes_path, "w", encoding="utf-8") as fh:
        for m in meta:
            fh.write(f"## Slide {m['slide']} · {m.get('title') or m['kind']}\n")
            for line in m["notes"]:
                fh.write(f"- {line}\n")
            fh.write("\n")
    return {"pptx": pptx_path, "slides": meta, "slide_count": len(deck.slides), "notes": notes_path}
