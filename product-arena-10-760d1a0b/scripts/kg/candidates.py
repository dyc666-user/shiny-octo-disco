"""Heuristic candidate spotting: entities, relations and acronym pairs.

These candidates only *seed* the worksheet.  Nothing here becomes a node or an
edge by itself: the agent confirms type, name and evidence, and the graph
builder verifies every quote against the source paragraph.  Co-occurrence is
never treated as a relation.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

# relation keyword → (relation type, direction, example cue)
RELATION_PATTERNS: List[Tuple[str, str]] = [
    ("OUTPERFORMS", r"\b(outperform\w*|surpass\w*|beats?\b|better than|exceed\w*|outpace\w*|superior to|points? (?:above|ahead of))\b|优于|超过|胜过|高出|领先"),
    ("IMPROVES", r"\b(improve\w*|enhance\w*|boost\w*|increase[sd]?\b|raise[sd]?\b)\b|改进|提升|提高|增强"),
    ("COMPARES_WITH", r"\b(compar\w+ (?:with|to|against)|versus|vs\.?)\b|与.{0,6}比较|对比"),
    ("CONTRADICTS", r"\b(contradict\w*|in contrast to|contrary to|inconsistent with|however,\s+we|unlike)\b|矛盾|相反"),
    ("SUPPORTS", r"\b(support\w*|confirm\w*|consistent with|corroborat\w*|in agreement with|demonstrate\w*)\b|支持|证实"),
    ("USES", r"\b(us\w+|employ\w*|adopt\w*|leverag\w*|utiliz\w*|appl\w+|based on|built on|rely on|relying on)\b|使用|采用|利用"),
    ("PROPOSES", r"\b(propose\w*|introduc\w*|present\w*|develop\w*|design\w*|construct\w*)\b|提出|引入|设计了"),
    ("EVALUATES_ON", r"\b(evaluat\w+|benchmark\w*|test\w+ on|measure\w+ on|assess\w*)\b|评测|评估|测试"),
    ("ACHIEVES", r"\b(achiev\w*|reach\w*|obtain\w*|attain\w*|report\w* (?:a|an|the)?\s*\d|yield\w*)\b|达到|取得|获得了?\d"),
    ("REPORTS", r"\b(report\w*|show\w*|find\w*|found\b|observ\w*|reveal\w*|indicat\w*|suggest\w*)\b|报告|表明|发现"),
    ("BASED_ON", r"\b(based on|derive[sd]? from|extend\w*|inspired by|built upon|generaliz\w+ of)\b|基于|扩展自"),
    ("CAUSES", r"\b(cause[sd]?\b|lead\w* to|result\w+ in|give rise to|induc\w*|trigger\w*|attribut\w+ to)\b|导致|引起"),
    ("MEASURES", r"\b(measur\w*|quantif\w*|estimat\w*|determin\w*)\b|测量|量化"),
    ("IS_A", r"\b(is|are|was|were|remains?|denotes?|refers? to|known as|termed|called)\b|是一种|指的是|称为"),
]
RELATION_RES = [(rel, re.compile(pat, re.I)) for rel, pat in RELATION_PATTERNS]

ACRONYM_PAIR = re.compile(r"\b([A-Z][A-Za-z][A-Za-z\-]*(?:\s+[A-Za-z][A-Za-z\-]*){0,5})\s*\(([A-Za-z][A-Za-z0-9\-]{1,9})\)")
# Chinese full-width parenthesis definition: 图神经网络（GNN）
ACRONYM_PAIR_CN = re.compile(r"([一-鿿][一-鿿A-Za-z0-9\-]{1,15})[（(]([A-Z][A-Za-z0-9\-]{1,9})[）)]")
# discourse prefixes bleed into the expansion: 本文提出残差注意力模块（RAM）
_CN_EXPANSION_PREFIX = re.compile(r"^(?:本文|本工作|本研究|我们|在|于|由|将|对|为|了|的|还|仍然|"
                                  r"用于|比|与|和|及|或|通过|经过|利用|"
                                  r"提出|引入|复现了?|合成了?|使用|采用|基于)+")
CAP_PHRASE = re.compile(r"\b([A-Z][A-Za-z0-9\-]+(?:\s+[A-Z0-9][A-Za-z0-9\-]*){0,4})\b")
QUOTED = re.compile(r"[\"“]([^\"”]{3,60})[\"”]|《([^《》]{2,40})》|「([^「」]{2,40})」")
# material-like formula: BaTiO3, LiFePO4, Sr2FeMoO6, CO2, MoS2 ...
FORMULA = re.compile(r"\b(?:[A-Z][a-z]?\d*){2,}\b")
PURE_ACRONYM = re.compile(r"\b[A-Z]{2,8}\b")
# lowercase method-component terms: ML papers name their building blocks in
# lowercase ("multi-head attention", "scaled dot-product attention", "positional
# encoding"); a capitalized-phrase-only spotter never sees them
LC_TERM = re.compile(
    r"(?<![A-Za-z])((?:[a-z][a-z\-]{1,24}\s+){1,3}"
    r"(?:attention|encoder|decoder|embeddings?|encoding|normalization|normalisation|"
    r"convolutions?|pooling|dropout|distillation|tokenization|fine[- ]tuning|"
    r"pre[- ]training|augmentation|pruning|quantization|recurrence)"
    r"|(?:self|multi-head|scaled dot-product|single-head|cross|masked|causal)[- ]attention)\b")
_LC_LEAD = {"the", "a", "an", "its", "our", "this", "that", "these", "such", "of", "to",
            "in", "on", "for", "with", "by", "as", "using", "used", "use", "via", "and",
            "or", "both", "into", "through", "between", "their", "each", "more", "most",
            "we", "apply", "applied", "applies", "employ", "employs", "employed"}

STOP_CAP = set("""The A An And Or In On For To With By From As At Is Are Was Were Be Been This That These Those
We Our Their Its It They He She His Her Not No Than Then When Where Which Who Whom Can May Might However Therefore
Thus Also Such More Most Less Least Very Much Many Few Several Both Each Other Same New Fig Figure Table Eq
Section Appendix Note See E.g I.e Et Al Vs In In On Of""".split())
# heading splice artifacts: "Model The Transformer", "Table 1 The baseline"
_HEADING_SPLICE = re.compile(r"\b(Models?|Tables?|Figures?|Fig|Sections?|Equations?|Eq|"
                             r"Results?|Methods?|Appendix|Algorithm)\s+(The|A|An)\s", re.I)

ENTITY_HINTS = {
    "metric": re.compile(r"\b(accuracy|precision|recall|f1|auc|bleu|rouge|perplexity|error rate|loss|"
                         r"conductivity|efficiency|capacity|strength|modulus|band ?gap|tensile)\b|"
                         r"准确率|精确率|召回率|误差|损失|电导率|效率", re.I),
    "dataset": re.compile(r"\b(dataset|corpus|benchmark|database|registry|cohort|ImageNet|COCO|SQuAD)\b|"
                          r"数据集|语料库|基准|数据库", re.I),
    "task": re.compile(r"\b(classification|detection|segmentation|translation|generation|prediction|"
                       r"synthesis|diagnosis|screening|retrieval)\b|任务|分类|检测|分割|翻译|合成", re.I),
    "material": re.compile(r"\b(alloy|oxide|ceramic|polymer|composite|catalyst|perovskite|electrode|"
                           r"electrolyte|semiconductor|nanoparticle|thin film|crystal)\b|"
                           r"合金|氧化物|陶瓷|聚合物|催化剂|钙钛矿|电极|电解质|半导体", re.I),
    "method": re.compile(r"\b(model|network|algorithm|method|approach|framework|architecture|protocol|"
                         r"procedure|simulation|learning|module|block|encoder|decoder|optimizer|"
                         r"pipeline|detector|classifier|augmentation|attention|embedding|encoding|"
                         r"normalization|dropout|convolution|distillation|recurrence)\b|"
                         r"模型|网络|算法|方法|框架|架构|模块|编码器|解码器|优化器|注意力", re.I),
}

# CJK technical term: 2-12 chars ending with a category noun (图神经网络/残差模块)
CJK_TERM = re.compile(r"[一-鿿]{2,12}(?:模型|网络|方法|算法|模块|框架|数据集|基准|任务|指标|材料|催化剂|合金|协议)")


def spot_entities(text: str) -> List[Dict[str, str]]:
    """Candidate entity mentions in one paragraph (hints, not decisions)."""
    out: List[Dict[str, str]] = []
    seen = set()

    def push(name: str, hint: str):
        key = name.strip().lower()
        if len(key) < 2 or key in seen:
            return
        seen.add(key)
        out.append({"name": name.strip(), "hint": hint})

    for m in QUOTED.finditer(text):
        term = next((g for g in m.groups() if g), "")
        if term:
            push(term, "quoted-term")
    for m in CJK_TERM.finditer(text):
        term = _CN_EXPANSION_PREFIX.sub("", m.group(0))
        if len(term) >= 2:
            push(term, "cjk-term")
    for m in FORMULA.finditer(text):
        tok = m.group(0)
        if re.search(r"[a-z]", tok) and not tok.isupper():
            push(tok, "formula?")
    for m in CAP_PHRASE.finditer(text):
        tok = m.group(1).strip()
        if tok in STOP_CAP:
            continue
        words = tok.split()
        # "On TinyVision-10" / "The EchoNet variant": drop leading stopwords,
        # keep the proper-noun tail instead of discarding the whole phrase
        while words and words[0] in STOP_CAP:
            words = words[1:]
        if not words:
            continue
        tok = " ".join(words)
        if len(tok) < 3:
            continue
        # heading splice artifacts: "Model The Transformer", "Results The baseline"
        if _HEADING_SPLICE.search(tok):
            continue
        push(tok, "capitalized")
    for m in PURE_ACRONYM.finditer(text):
        tok = m.group(0)
        if tok not in STOP_CAP and len(tok) >= 2:
            push(tok, "acronym")
    for m in LC_TERM.finditer(text):
        words = [w for w in m.group(1).split() if w not in _LC_LEAD]
        tok = " ".join(words).strip(" -")
        # a bare component noun ("attention", "embedding") is too generic alone;
        # keep single words only when hyphenated ("self-attention")
        if len(tok) >= 6 and len(tok.split()) <= 4 and (len(tok.split()) >= 2 or "-" in tok):
            push(tok, "lc-term")

    # type hints from local context words
    low = text.lower()
    for ent in out:
        for typ, rx in ENTITY_HINTS.items():
            if rx.search(ent["name"]):
                ent["hint"] = f"{ent['hint']}|type:{typ}"
    return out[:40]


def spot_relations(text: str) -> List[Dict[str, str]]:
    out = []
    for rel, rx in RELATION_RES:
        m = rx.search(text)
        if m:
            out.append({"relation": rel, "cue": m.group(0)})
    return out


def acronym_pairs(paragraphs: List[Dict[str, Any]]) -> Dict[str, str]:
    """Expansion → acronym pairs explicitly defined in the corpus.

    The acronym must contain at least one uppercase letter and must not simply
    repeat the expansion (so "image (image)" never links).
    """
    pairs: Dict[str, str] = {}
    for p in paragraphs:
        for m in ACRONYM_PAIR.finditer(p["text"]):
            expansion, acr = m.group(1).strip(), m.group(2)
            if len(expansion) < 4 or not re.search(r"[A-Z]", acr):
                continue
            if acr.lower() in expansion.lower():
                continue
            pairs[expansion] = acr
        for m in ACRONYM_PAIR_CN.finditer(p["text"]):
            expansion = _CN_EXPANSION_PREFIX.sub("", m.group(1).strip())
            acr = m.group(2)
            if len(expansion) < 2 or not re.search(r"[A-Z]", acr):
                continue
            pairs[expansion] = acr
    return pairs
