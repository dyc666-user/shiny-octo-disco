"""Report deck for the parse: overview, structure, tables, formulas, references,
verification, limits."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .pptx_lite import TemplateDeck, _para, rect, table, textbox

W, H = 960, 540
M = 56
TEAL = "1F6F78"
INK = "1B2430"
MUTED = "5A6B7B"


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
    out = os.path.join(tempfile.gettempdir(), "paper_parse_base.pptx")
    if not os.path.exists(out):
        with open(out, "wb") as fh:
            fh.write(base64.b64decode(BASE_PPTX_B64))
    return out


def build(view: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
    meta = view.get("meta") or {}
    qa = view.get("qa") or {}
    sections = view.get("sections") or []
    tables = view.get("tables") or []
    figures = view.get("figures") or []
    formulas = view.get("formulas") or []
    references = view.get("references") or []
    ro = view.get("reading_order") or {}
    unc = view.get("uncertainty") or []

    tpl = _template()
    deck = TemplateDeck(tpl, W, H) if tpl else TemplateDeck(None, W, H)
    meta_rows: List[Dict[str, Any]] = []

    # 1 overview
    s = deck.add_slide()
    s.add(rect(0, 0, 14, H, TEAL, name="SideBar"))
    s.add(textbox(M, 58, W - 2 * M, 20, [_p("DOCUMENT PARSING · 文献文档解析", 11, TEAL, True)]))
    s.add(textbox(M, 92, W - 2 * M - 40, 60, [_p(_clip(meta.get("title") or "未命名文档", 100), 24, INK, True)]))
    x = M
    comp = qa.get("completeness") or {}
    for label, val in (("页数", meta.get("pages", 0)), ("章节", len(sections)),
                       ("表格", len(tables)), ("行归类覆盖", f"{comp.get('coverage', 0):.0%}")):
        s.add(textbox(x, 210, 170, 70, [_p(str(val), 26, TEAL, True), _p(label, 9.5, MUTED)]))
        x += 190
    modes = ro.get("modes") or {}
    s.add(textbox(M, 310, W - 2 * M, 60,
                  [_p("阅读顺序：" + "，".join(f"{k}×{v}" for k, v in modes.items()), 10, MUTED),
                   _p("页眉页脚与脚注已分离；每段带页码与行号可回查", 10, MUTED)]))
    s.notes = [f"讲稿：《{_clip(meta.get('title') or '', 40)}》共 {meta.get('pages', 0)} 页，"
               f"解析出 {len(sections)} 节、{len(tables)} 表，行归类覆盖率 {comp.get('coverage', 0):.0%}。"]
    meta_rows.append({"slide": 1, "kind": "title", "title": "解析概览", "refs": [], "notes": s.notes})

    # 2 structure
    s = deck.add_slide()
    _head(s, "01 · 章节结构", "层级与编号（含被否决的标题候选）", "判定依据：编号 + 行高排版证据")
    y = 140
    for sec in sections[:9]:
        num = f"{sec['number']} " if sec.get("number") else ""
        indent = "　" * max(0, (sec.get("level") or 1) - 1)
        s.add(textbox(M, y, W - 2 * M, 22,
                      [_p(f"{indent}§{sec['id']} {num}{_clip(sec['title'], 46)}"
                          f"（p.{sec['page_start']} · {len(sec.get('paragraphs') or [])} 段）", 10, INK)]))
        y += 32
    s.notes = [f"讲稿：共识别 {len(sections)} 个章节，层级由编号与行高共同判定；被拒候选保留在 document.json.rejected_headings。"]
    meta_rows.append({"slide": 2, "kind": "structure", "title": "章节结构", "refs": [], "notes": s.notes})

    # 3 tables & figures
    s = deck.add_slide()
    _head(s, "02 · 表格与图注", "行列重建与置信度", "合并单元格为近似并标注 limits")
    rows = [[{"text": "表", "size": 10}, {"text": "页", "size": 10}, {"text": "行×列", "size": 10},
             {"text": "置信度", "size": 10}, {"text": "题注", "size": 10}]]
    for t in tables[:6]:
        cells = t.get("cells") or []
        rows.append([{"text": str(t.get("label") or t["id"]), "size": 8.8},
                     {"text": str(t.get("page")), "size": 8.8},
                     {"text": f"{len(cells)}×{max((len(r) for r in cells), default=0)}", "size": 8.8},
                     {"text": str(t.get("confidence")), "size": 8.8},
                     {"text": _clip(t.get("caption") or "—", 46), "size": 8.8}])
    if len(rows) > 1:
        s.add(table(M, 140, W - 2 * M, 34 * len(rows), [90, 60, 90, 100, W - 2 * M - 340], rows))
    fig_line = f"图注 {len(figures)} 条：" + "；".join(f"{f['id']}·p.{f['page']}" for f in figures[:8])
    s.add(textbox(M, 150 + 34 * len(rows), W - 2 * M, 40, [_p(fig_line, 9.5, MUTED)]))
    s.notes = [f"讲稿：{len(tables)} 张表完成行列重建，{len(figures)} 条图注定位到页。"]
    meta_rows.append({"slide": 3, "kind": "tables", "title": "表格与图注", "refs": [], "notes": s.notes})

    # 4 formulas
    s = deck.add_slide()
    _head(s, "03 · 公式与符号", "文本层逐字保留，编号连续性核验", "不做 LaTeX 臆造；保真风险逐条标记")
    y = 140
    for f in formulas[:6]:
        num = f"（{f['number']}）" if f.get("number") else ""
        flag = " ⚠" if f.get("flags") else ""
        s.add(textbox(M, y, W - 2 * M, 24, [_p(f"[{f['id']} p.{f['page']}]{num} {_clip(f['text'], 86)}{flag}", 9.5, INK)]))
        y += 34
    fq = qa.get("formulas") or {}
    s.add(textbox(M, y + 10, W - 2 * M, 50,
                  [_p(f"共 {fq.get('count', 0)} 条，编号 {fq.get('numbered', 0)} 条，"
                      f"编号断点 {len(fq.get('numbering_breaks') or [])} 处，保真标记 {fq.get('fidelity_flagged', 0)} 条",
                      10, MUTED)]))
    s.notes = ["讲稿：公式按文本层逐字保留并附页码与 bbox；私有区字形、替换字符等风险逐条标记。"]
    meta_rows.append({"slide": 4, "kind": "formulas", "title": "公式与符号", "refs": [], "notes": s.notes})

    # 5 references & furniture
    s = deck.add_slide()
    _head(s, "04 · 参考文献与页眉页脚", "条目拆分与页家具分离", "最大正文引用号与条目数对照")
    rq = qa.get("references") or {}
    hf = view.get("headers_footers") or {}
    lines = [f"参考文献条目 {rq.get('entries', 0)} 条；正文最大引用号 [{rq.get('max_intext_citation', 0)}]"]
    for row in (hf.get("headers") or [])[:3]:
        lines.append(f"页眉：{_clip(row['text'], 60)}（{row['basis']}）")
    for row in (hf.get("footers") or [])[:2]:
        lines.append(f"页脚：{_clip(row['text'], 60)}（{row['basis']}）")
    for r in references[:4]:
        lines.append(f"[{r.get('label') or r.get('index')}] {_clip(r['text'], 80)}")
    s.add(textbox(M, 140, W - 2 * M, 320, [_p(t, 10, INK) for t in lines]))
    s.notes = ["讲稿：页眉页脚按跨页重复与位置识别，与正文分离单列。"]
    meta_rows.append({"slide": 5, "kind": "references", "title": "参考文献与页家具", "refs": [], "notes": s.notes})

    # 6 verification
    s = deck.add_slide()
    _head(s, "05 · 核验", "每个数字都能从几何行重算", "不给出'看起来对'的印象分")
    comp = qa.get("completeness") or {}
    vlines = [
        f"行归类覆盖率：{comp.get('accounted_line_chars', 0)}/{comp.get('total_line_chars', 0)} 字符（{comp.get('coverage', 0):.1%}）",
        f"段落逐字一致性：{qa.get('integrity', {}).get('paragraphs', 0)} 段，失败 {qa.get('integrity', {}).get('not_in_page', 0)} 段",
        f"公式编号断点：{len(fq.get('numbering_breaks') or [])} 处",
        f"表格：{qa.get('tables', {}).get('count', 0)} 张 / {qa.get('tables', {}).get('rows', 0)} 行 / 空单元格 {qa.get('tables', {}).get('empty_cells', 0)}",
        f"未归类行示例：{len(comp.get('unaccounted_samples') or [])} 条（见 qa_report）",
        f"错误级 {qa.get('errors', 0)} · 警告级 {qa.get('warnings', 0)}",
    ]
    s.add(textbox(M, 140, W - 2 * M, 300, [_p(t, 10.5, INK) for t in vlines]))
    s.notes = ["讲稿：覆盖率、逐字一致性、编号连续性、引用对照全部可复算。"]
    meta_rows.append({"slide": 6, "kind": "verification", "title": "核验", "refs": [], "notes": s.notes})

    # 7 limits
    s = deck.add_slide()
    _head(s, "06 · 边界与接管", "读不出的部分如实标注", "不靠猜补齐")
    body = [_p(f"· {_clip(u, 110)}", 9.5, MUTED) for u in unc[:7]]
    s.add(textbox(M, 140, W - 2 * M, 320, body or [_p("无额外不确定项", 10, INK)]))
    s.notes = ["讲稿：最后一页列出解析边界与人工接管位置。"]
    meta_rows.append({"slide": 7, "kind": "limits", "title": "边界", "refs": [], "notes": s.notes})

    os.makedirs(out_dir, exist_ok=True)
    pptx_path = os.path.join(out_dir, "parse_deck.pptx")
    deck.save(pptx_path)
    notes_path = os.path.join(out_dir, "speaker_notes.md")
    with open(notes_path, "w", encoding="utf-8") as fh:
        for m in meta_rows:
            fh.write(f"## Slide {m['slide']} · {m.get('title') or m['kind']}\n")
            for line in m["notes"]:
                fh.write(f"- {line}\n")
            fh.write("\n")
    return {"pptx": pptx_path, "slides": meta_rows, "slide_count": len(deck.slides), "notes": notes_path}
