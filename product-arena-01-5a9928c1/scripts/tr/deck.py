"""Optional bilingual report deck (PPTX) with speaker notes and page-level evidence."""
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


def _head(s, kicker: str, title: str, footer: str) -> None:
    s.add(rect(0, 0, 14, H, TEAL, name="SideBar"))
    s.add(textbox(M, 46, W - 2 * M, 20, [_p(kicker, 11, TEAL, True)]))
    s.add(textbox(M, 70, W - 2 * M, 46, [_p(title, 24, INK, True)]))
    s.add(rect(M, 122, W - 2 * M, 2, "D8E0E8", name="Rule"))
    s.add(textbox(M, H - 34, W - 2 * M, 18, [_p(footer, 9, MUTED)]))


def _clip(text: str, n: int) -> str:
    t = " ".join((text or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def _template() -> Optional[str]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for cand in (os.environ.get("PAPERDECK_TEMPLATE"),
                 os.path.join(root, "..", "assets", "base.pptx"),
                 os.path.join(root, "assets", "base.pptx")):
        if cand and os.path.exists(cand):
            return cand
    try:
        from .template_data import BASE_PPTX_B64
    except Exception:
        return None
    import base64
    import tempfile
    out = os.path.join(tempfile.gettempdir(), "papertranslate_base.pptx")
    if not os.path.exists(out):
        with open(out, "wb") as fh:
            fh.write(base64.b64decode(BASE_PPTX_B64))
    return out


def build(result: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
    paper = result.get("paper") or {}
    tr = result.get("translation") or {}
    qa = result.get("qa") or {}
    glossary = result.get("glossary") or []
    segments = result.get("segments") or []
    locked = [g for g in glossary if str(g.get("status")) in ("locked", "confirmed") and g.get("zh")]
    locked.sort(key=lambda g: -int(g.get("count") or 0))

    tpl = _template()
    deck = TemplateDeck(tpl, W, H) if tpl else TemplateDeck(None, W, H)
    meta: List[Dict[str, Any]] = []

    # 1 title
    s = deck.add_slide()
    s.add(rect(0, 0, 14, H, TEAL, name="SideBar"))
    s.add(textbox(M, 58, W - 2 * M, 20, [_p("文献翻译 · 双语对照报告", 11, TEAL, True)]))
    s.add(textbox(M, 92, W - 2 * M - 40, 140, [_p(_clip(paper.get("title") or "未命名论文", 130), 28, INK, True)]))
    s.add(textbox(M, 238, W - 2 * M, 24, [_p(f"源文件 {paper.get('source_file', '')} · {paper.get('pages', 0)} 页", 11, MUTED)]))
    stats = [("段", tr.get("segments", 0)), ("已译", tr.get("translated", 0)),
             ("覆盖率", f"{int(round((tr.get('coverage') or 0) * 100))}%"), ("术语", len(locked))]
    x = M
    for label, val in stats:
        s.add(textbox(x, 300, 160, 70, [_p(str(val), 26, TEAL, True), _p(label, 9.5, MUTED)]))
        x += 170
    s.add(textbox(M, 400, W - 2 * M, 40,
                  [_p("每段译文标注段号与页码；术语、数字、引用与公式由占位符保护；未译与不确定项单列。", 9.5, MUTED)]))
    s.notes = [f"讲稿：本报告汇报《{paper.get('title') or ''}》的中文翻译与核验结果。",
               f"共 {tr.get('segments', 0)} 段，已译 {tr.get('translated', 0)} 段，覆盖率 {tr.get('coverage', 0):.0%}。"]
    meta.append({"slide": 1, "kind": "title", "title": paper.get("title"), "refs": [], "notes": s.notes})

    # 2 glossary
    s = deck.add_slide()
    _head(s, "01 · 术语", "锁定术语表：全篇同一译名", "术语来自种子词表与全文抽取；locked 行由脚本强制校验")
    rows = [[{"text": "原文", "size": 10}, {"text": "译名", "size": 10}, {"text": "次数", "size": 10}]]
    for g in locked[:9]:
        rows.append([{"text": _clip(str(g["term"]), 34), "size": 10},
                     {"text": str(g["zh"]), "size": 10},
                     {"text": str(g.get("count", "")), "size": 10, "align": "r"}])
    if len(rows) > 1:
        s.add(table(M, 140, 600, 340, [300, 200, 100], rows))
    s.add(textbox(690, 150, 210, 300, [
        _p("为什么用表锁死", 11, TEAL, True),
        _p("同一术语在标题、正文、图表与结论里都要求同一译名；", 9.5, INK),
        _p("译后逐段检查，缺失即报错，不靠提示词自觉。", 9.5, INK),
    ]))
    s.notes = [f"讲稿：共锁定 {len(locked)} 条术语，示例见左表；每条术语的出现次数来自全文统计。"]
    meta.append({"slide": 2, "kind": "glossary", "title": "术语表",
                 "refs": [{"page": None, "ref": "glossary.csv", "quote": g["term"]} for g in locked[:5]],
                 "notes": s.notes})

    # 3-4 bilingual samples
    samples = [r for r in segments if r.get("status") == "ok" and r.get("kind") == "paragraph"][:2]
    for i, seg in enumerate(samples, 1):
        s = deck.add_slide()
        _head(s, f"0{i + 1} · 双语样例", f"{seg['id']} · p.{seg['page']} · {_clip(seg.get('section') or '', 30)}",
              "原文与译文逐段对应；段号与页码可直接回查原文")
        s.add(textbox(M, 140, W - 2 * M, 90, [_p("原文", 10, MUTED, True), _p(_clip(seg["source"], 330), 11.5, INK)]))
        s.add(rect(M, 238, W - 2 * M, 1, "D8E0E8"))
        s.add(textbox(M, 250, W - 2 * M, 130, [_p("译文", 10, MUTED, True), _p(_clip(seg.get("translation") or "", 260), 13, INK)]))
        terms = seg.get("terms") or []
        if terms:
            s.add(textbox(M, 400, W - 2 * M, 40, [_p("术语：" + "；".join(terms[:5]), 9, TEAL)]))
        s.notes = [f"讲稿：这一段是 {seg['id']}，位于第 {seg['page']} 页。",
                   f"原文：{_clip(seg['source'], 200)}",
                   f"译文：{_clip(seg.get('translation') or '', 200)}"]
        meta.append({"slide": len(deck.slides), "kind": "sample", "title": seg["id"],
                     "refs": [{"page": seg["page"], "ref": seg["id"], "quote": _clip(seg["source"], 180)}],
                     "notes": s.notes})

    # 5 checks
    s = deck.add_slide()
    _head(s, "05 · 核验", "机械可核验的指标与人工复核清单", "指标由 qa_report.json 生成，未通过项逐条列出")
    metrics = [("段落覆盖", f"{tr.get('translated', 0)}/{tr.get('segments', 0)}"),
               ("占位符失败", str(qa.get("placeholder_fail", 0))),
               ("数字不一致", str(qa.get("number_fail", 0))),
               ("引用不一致", str(qa.get("citation_fail", 0))),
               ("术语一致率", f"{int(round((qa.get('glossary_compliance') or 0) * 100))}%" if qa.get("glossary_compliance") is not None else "—"),
               ("待人工复核", str(qa.get("review", 0)))]
    y = 140
    for label, val in metrics:
        s.add(textbox(M, y, 360, 30, [_p(label, 12, INK)]))
        s.add(textbox(430, y, 120, 30, [_p(val, 12, RED if val not in ("0", "—") and label not in ("段落覆盖",) else TEAL, True)]))
        y += 42
    issues = (qa.get("issues") or [])[:5]
    s.add(textbox(600, 140, 300, 340, [_p("需要关注的条目", 11, TEAL, True)]
                  + [_p(f"· {i['id']} p.{i['page']} {i['kind']}", 9.2, INK) for i in issues]))
    s.notes = [f"讲稿：覆盖率 {tr.get('coverage', 0):.0%}，术语一致率 {qa.get('glossary_compliance')}；"
               f"占位符失败 {qa.get('placeholder_fail', 0)} 段，数字不一致 {qa.get('number_fail', 0)} 段。"]
    meta.append({"slide": len(deck.slides), "kind": "checks", "title": "核验",
                 "refs": [{"page": None, "ref": "qa_report.json", "quote": "metrics"}], "notes": s.notes})

    # 6 limits
    s = deck.add_slide()
    _head(s, "06 · 边界", "未译、不确定与人工接管位置", "未报告的内容不作为译文事实；不确定项保留在 result.json")
    unc = result.get("uncertainty") or []
    s.add(textbox(M, 140, W - 2 * M, 300, [_p(f"· {_clip(u, 120)}", 10.5, INK) for u in unc[:8]] or [_p("无", 10.5, INK)]))
    s.notes = ["讲稿：最后说明边界。" + ("；".join(_clip(u, 80) for u in unc[:4]) if unc else "无不确定项。")]
    meta.append({"slide": len(deck.slides), "kind": "limits", "title": "边界", "refs": [], "notes": s.notes})

    os.makedirs(out_dir, exist_ok=True)
    pptx_path = os.path.join(out_dir, "translation_report.pptx")
    deck.save(pptx_path)
    notes_path = os.path.join(out_dir, "speaker_notes.md")
    with open(notes_path, "w", encoding="utf-8") as fh:
        for m in meta:
            fh.write(f"## Slide {m['slide']} · {m.get('title') or m['kind']}\n")
            for line in m["notes"]:
                fh.write(f"- {line}\n")
            fh.write("\n")
    return {"pptx": pptx_path, "slides": meta, "slide_count": len(deck.slides), "notes": notes_path}
