"""Review deck for nanopublications: claims, evidence, checks, export."""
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
    out = os.path.join(tempfile.gettempdir(), "paper_nanopub_base.pptx")
    if not os.path.exists(out):
        with open(out, "wb") as fh:
            fh.write(base64.b64decode(BASE_PPTX_B64))
    return out


def build(result: Dict[str, Any], out_dir: str) -> Dict[str, Any]:
    paper = result.get("paper") or {}
    claims = result.get("claims") or []
    summary = result.get("quality", {}).get("summary") or {}
    issues = result.get("quality", {}).get("issues") or []
    records = result.get("nanopubs") or []
    unc = result.get("uncertainty") or []

    tpl = _template()
    deck = TemplateDeck(tpl, W, H) if tpl else TemplateDeck(None, W, H)
    meta: List[Dict[str, Any]] = []

    def refs(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [{"page": (i.get("evidence") or {}).get("page") or i.get("page"),
                 "ref": (i.get("evidence") or {}).get("para") or i.get("para"),
                 "quote": _clip((i.get("evidence") or {}).get("quote") or i.get("text", ""), 180)} for i in items]

    # 1 title
    s = deck.add_slide()
    s.add(rect(0, 0, 14, H, TEAL, name="SideBar"))
    s.add(textbox(M, 58, W - 2 * M, 20, [_p("NANOPUBLICATION · 断言与证据", 11, TEAL, True)]))
    s.add(textbox(M, 92, W - 2 * M - 40, 130, [_p(_clip(paper.get("title") or "未命名论文", 120), 27, INK, True)]))
    s.add(textbox(M, 232, W - 2 * M, 24, [_p(f"{_clip(', '.join((paper.get('authors') or [])[:3]) or '作者未抽取', 90)} · {paper.get('year') or '年份未知'}", 11, MUTED)]))
    x = M
    for label, val in (("断言", summary.get("claims", 0)), ("已核验证据", summary.get("evidence_verified", 0)),
                       ("直接支撑", summary.get("direct_support", 0)), ("问题", summary.get("issues", 0))):
        s.add(textbox(x, 296, 170, 70, [_p(str(val), 26, TEAL, True), _p(label, 9.5, MUTED)]))
        x += 180
    s.add(textbox(M, 392, W - 2 * M, 42,
                  [_p("每条断言单一可判断；每条证据是原文逐字片段并带页码、段号；导出 TriG 与 JSON-LD 可直接解析。", 9.5, MUTED)]))
    s.notes = [f"讲稿：本报告把《{paper.get('title') or ''}》拆成 {summary.get('claims', 0)} 条断言，并为每条绑定证据。",
               f"其中 {summary.get('evidence_verified', 0)} 条证据逐字校验通过，{summary.get('direct_support', 0)} 条为直接支撑。"]
    meta.append({"slide": 1, "kind": "title", "title": paper.get("title"), "refs": [], "notes": s.notes})

    # 2 method
    s = deck.add_slide()
    _head(s, "01 · 拆解与绑定", "从句到断言：单一、可判断、带条件", "规则在 SKILL.md 与 references/METHOD.md 中可复核")
    steps = [
        ("候选句", "摘要、结果、讨论、结论中的陈述句；过滤表格碎片与跨页半句"),
        ("原子化", "按分号与转折连词切分；并列句两侧都有数字或指标时才切"),
        ("框架槽位", f"主语 / 关系（{len(summary.get('by_relation') or {})} 类受控词表）/ 宾语 / 数值 / 条件"),
        ("证据窗口", "同段落内覆盖断言全部数字的最小句窗，逐字比对页码"),
        ("质量检查", f"过宽、缺主语、未知关系、证据不符、否定错配、重复，共 {summary.get('issues', 0)} 条记录"),
    ]
    y = 142
    for i, (k, v) in enumerate(steps):
        s.add(textbox(M, y, 118, 22, [_p(k, 10.5, TEAL, True)]))
        s.add(textbox(M + 126, y, 700, 24, [_p(v, 10.2, INK)]))
        y += 42
    s.notes = ["讲稿：先选可判断的句子，再切成单一断言，最后绑定最小证据窗口。每一步都有可复现的规则。"]
    meta.append({"slide": 2, "kind": "method", "title": "方法", "refs": [], "notes": s.notes})

    # 3 assertions table
    s = deck.add_slide()
    _head(s, "02 · 断言", "主体—关系—宾语—数值", "空白槽位表示规则未能抽取，不补写")
    rows = [[{"text": "主语", "size": 10}, {"text": "关系", "size": 10}, {"text": "宾语", "size": 10},
             {"text": "数值", "size": 10}, {"text": "位置", "size": 10}]]
    ranked = sorted(claims, key=lambda c: (c.get("relation") != "UNKNOWN", bool(c.get("subject")),
                                           bool(c.get("value")), c.get("frame_confidence") or 0), reverse=True)[:7]
    for c in ranked:
        rows.append([{"text": _clip(c.get("subject") or "—", 26), "size": 8.8},
                     {"text": c.get("relation") or "UNKNOWN", "size": 8.8, "bold": True},
                     {"text": _clip(c.get("object") or "—", 40), "size": 8.8},
                     {"text": _clip((c.get("value") or {}).get("raw") or "—", 12), "size": 8.8},
                     {"text": f"p.{c.get('page')}", "size": 8.8}])
    s.add(table(M, 136, 848, 340, [150, 120, 330, 90, 90], rows))
    s.notes = ["讲稿：表格给出断言的结构化槽位。关系使用受控词表，未知关系显式标 UNKNOWN，不强行归类。"]
    meta.append({"slide": 3, "kind": "assertions", "title": "断言表", "refs": refs(claims[:3]), "notes": s.notes})

    # 4 evidence binding
    s = deck.add_slide()
    _head(s, "03 · 证据", "最小充分片段与原文位置", "每条证据都能回到页码与段号；直接/间接分开标注")
    y = 140
    for c in ranked[:2]:
        ev = c.get("evidence") or {}
        s.add(textbox(M, y, 848, 20, [_p(f"{c['id']} · {c.get('relation')} · p.{ev.get('page')} · {ev.get('para') or ''}", 9.5, TEAL, True)]))
        s.add(textbox(M, y + 22, 848, 52, [_p(_clip(c["text"], 150), 10, INK)]))
        s.add(textbox(M, y + 74, 848, 46, [_p("证据：" + _clip(ev.get("quote") or "", 150), 9.2, MUTED)]))
        s.add(textbox(M, y + 116, 848, 18, [_p(f"support={ev.get('support')} · verified={ev.get('verified')} · overlap={ev.get('overlap')}", 8.8, MUTED)]))
        y += 150
    s.notes = ["讲稿：上半部分是断言，下半部分是它绑定的原文片段。先看片段是否真的支持这条断言，再看校验状态。"]
    meta.append({"slide": 4, "kind": "evidence", "title": "证据绑定", "refs": refs(claims[:2]), "notes": s.notes})

    # 5 chain
    s = deck.add_slide()
    _head(s, "04 · 来源链", "论文 → 证据 → 断言 → 导出标识符", "链路字段与 TriG/JSON-LD 中的谓词一一对应")
    chain = [
        ("论文", f"{_clip(paper.get('title') or '', 60)} · {paper.get('year') or '—'}"),
        ("文件", f"{paper.get('source_file') or ''} · sha256 {(paper.get('sha256') or '')[:16]}…"),
        ("证据", f"p.{claims[0].get('page') if claims else '—'} / {(claims[0].get('evidence') or {}).get('para') if claims else '—'} · 逐字校验"),
        ("断言", f"{records[0]['iri'] if records else '—'}#assertion"),
        ("发布信息", f"pav:createdOn · dct:license · ex:sourceSha256"),
    ]
    y = 146
    for k, v in chain:
        s.add(textbox(M, y, 110, 22, [_p(k, 10.5, TEAL, True)]))
        s.add(textbox(M + 120, y, 720, 24, [_p(_clip(v, 96), 9.8, INK)]))
        y += 48
    s.notes = ["讲稿：来源链从论文文件哈希开始，经证据片段到断言与发布信息，任何一环都能独立核对。"]
    meta.append({"slide": 5, "kind": "chain", "title": "来源链",
                 "refs": [{"page": claims[0].get("page") if claims else None, "ref": "source", "quote": paper.get("sha256", "")[:32]}],
                 "notes": s.notes})

    # 6 quality
    s = deck.add_slide()
    _head(s, "05 · 质量检查", "问题类型、数量与样例", "每条问题都带判定依据，便于人工复核")
    by_code = summary.get("by_issue") or {}
    y = 142
    for code, n in sorted(by_code.items(), key=lambda kv: -kv[1])[:7]:
        s.add(textbox(M, y, 250, 22, [_p(f"{code}: {n}", 10.5, RED if code in ("evidence_unverified", "polarity_mismatch", "evidence_number_mismatch", "no_evidence") else INK, True)]))
        y += 30
    sample = issues[:3]
    right = [_p("样例", 10.5, TEAL, True)]
    right += [_p(f"· {i['claim']} {i['code']}: {_clip(i['detail'], 70)}", 9, MUTED) for i in sample] \
        if sample else [_p("未发现质量问题", 10, TEAL)]
    s.add(textbox(430, 142, 470, 260, right))
    s.notes = [f"讲稿：共记录 {summary.get('issues', 0)} 个问题，其中错误 {summary.get('errors', 0)} 个；错误级问题会阻止 success 状态。"]
    meta.append({"slide": 6, "kind": "quality", "title": "质量检查", "refs": [], "notes": s.notes})

    # 7 export
    s = deck.add_slide()
    _head(s, "06 · 导出", "TriG / JSON-LD / JSON 三种形态", "命名图：Head、assertion、provenance、pubinfo")
    snippet = [
        "@prefix np: <http://www.nanopub.org/nschema#> .",
        "ex:NP0001#Head { ex:NP0001 a np:Nanopublication ;",
        "  np:hasAssertion ex:NP0001#assertion ; ... }",
        "ex:NP0001#assertion { ex:claimText \"...\" ; ex:relation ex:OUTPERFORMS ; ... }",
        "ex:NP0001#provenance { ex:evidenceQuote \"...\" ; ex:page 8 ; ... }",
    ]
    s.add(textbox(M, 140, 848, 180, [_p(line, 9.5, INK) for line in snippet]))
    s.add(textbox(M, 330, 848, 110, [
        _p("文件：nanopubs.trig · nanopubs.jsonld · claims.json · evidence.json · qa_report.json", 9.5, MUTED),
        _p("标识符：https://w3id.org/paper-nanopub/<sha12>/NPnnnn", 9.5, MUTED),
        _p("下游可直接解析；无需人工清洗字段", 9.5, MUTED),
    ]))
    s.notes = ["讲稿：导出采用纳米出版物惯例的四个命名图，断言、证据、发布信息分开，便于下游程序按图查询。"]
    meta.append({"slide": 7, "kind": "export", "title": "导出格式",
                 "refs": [{"page": None, "ref": "nanopubs.trig", "quote": "named graphs"}], "notes": s.notes})

    # 8 limits
    s = deck.add_slide()
    _head(s, "07 · 边界与复核", "哪些是机器判定，哪些必须人工确认", "未报告与不确定项单列，不写成事实")
    body = [_p(f"· {_clip(u, 110)}", 9.5, MUTED) for u in unc[:6]]
    s.add(textbox(M, 140, 848, 300, body or [_p("无额外不确定项", 10, INK)]))
    s.notes = ["讲稿：最后一页列出解析边界与不确定项，便于人工接管。"]
    meta.append({"slide": 8, "kind": "limits", "title": "边界", "refs": [], "notes": s.notes})

    os.makedirs(out_dir, exist_ok=True)
    pptx_path = os.path.join(out_dir, "claims_deck.pptx")
    deck.save(pptx_path)
    notes_path = os.path.join(out_dir, "speaker_notes.md")
    with open(notes_path, "w", encoding="utf-8") as fh:
        for m in meta:
            fh.write(f"## Slide {m['slide']} · {m.get('title') or m['kind']}\n")
            for line in m["notes"]:
                fh.write(f"- {line}\n")
            fh.write("\n")
    return {"pptx": pptx_path, "slides": meta, "slide_count": len(deck.slides), "notes": notes_path}
