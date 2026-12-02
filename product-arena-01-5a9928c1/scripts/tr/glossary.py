"""Terminology extraction, locking and enforcement.

The glossary is a CSV file (``term,zh,notes,count,status``).  Extraction proposes
candidates from the source text; a human or the agent fills in ``zh`` and sets
``status=locked``.  Enforcement is mechanical: every locked term that occurs in a
source paragraph must occur with the locked Chinese form in the translation,
otherwise the segment is flagged with the missing term.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

# A small seed dictionary for common research-writing terms.  It is a suggestion
# source, not an authority: any row the user locks overrides it.
SEED: Dict[str, str] = {
    "attention": "注意力",
    "self-attention": "自注意力",
    "multi-head attention": "多头注意力",
    "transformer": "Transformer",
    "encoder": "编码器",
    "decoder": "解码器",
    "embedding": "嵌入",
    "positional encoding": "位置编码",
    "layer normalization": "层归一化",
    "residual connection": "残差连接",
    "feed-forward": "前馈",
    "fine-tuning": "微调",
    "pre-training": "预训练",
    "pretraining": "预训练",
    "benchmark": "基准",
    "dataset": "数据集",
    "baseline": "基线",
    "ablation": "消融",
    "hyperparameter": "超参数",
    "inference": "推理",
    "gradient": "梯度",
    "regularization": "正则化",
    "dropout": "丢弃",
    "accuracy": "准确率",
    "perplexity": "困惑度",
    "state-of-the-art": "最优",
    "convergence": "收敛",
    "generalization": "泛化",
    "throughput": "吞吐量",
    "latency": "延迟",
    "supervised": "有监督",
    "unsupervised": "无监督",
    "reinforcement learning": "强化学习",
    "convolution": "卷积",
    "pooling": "池化",
    "batch normalization": "批归一化",
    "loss function": "损失函数",
    "objective function": "目标函数",
    "training set": "训练集",
    "validation set": "验证集",
    "test set": "测试集",
    "annotation": "标注",
    "corpus": "语料库",
    "tokenization": "分词",
    "vocabulary": "词表",
    "translation": "翻译",
    "sequence-to-sequence": "序列到序列",
    "machine translation": "机器翻译",
}

ACRONYM = re.compile(r"\b([A-Z][A-Za-z]*(?:\s+[A-Za-z][A-Za-z-]*){0,4})\s*\(([A-Z]{2,6})\)")
CAP_PHRASE = re.compile(r"\b([A-Z][A-Za-z-]+(?:\s+[A-Z][A-Za-z-]+){1,3})\b")
NOUN_PHRASE = re.compile(r"\b([a-z][a-z-]+(?:\s+[a-z][a-z-]+){1,2})\b")
STOP = set("""the a an of and or in on for to with by from as at is are was were be been this that these those
we our their its it they he she his her not no than then than then when where which who whom whose can may might
however therefore thus also such more most less least very much many few several both each other same new
""".split())


def _clean(term: str) -> str:
    t = re.sub(r"\s+", " ", term).strip(" ,.;:()[]")
    return re.sub(r"^(?:the|a|an)\s+", "", t, flags=re.I)


def candidates(text: str, min_count: int = 3, seed_lock: bool = True) -> List[Dict[str, Any]]:
    """Propose glossary candidates from one text (typically title + abstract + body)."""
    counts: Dict[str, int] = {}
    kinds: Dict[str, str] = {}

    # curated seed terms: counted directly, auto-locked so enforcement starts at once
    for term, zh in SEED.items():
        n = _occurrences(text, term)
        if n >= max(2, min_count - 1):
            counts[term] = n
            kinds[term] = "seed"

    for m in ACRONYM.finditer(text):
        expansion, acronym = _clean(m.group(1)), m.group(2)
        if len(expansion.split()) >= 2:
            key = expansion.lower()
            counts[key] = counts.get(key, 0) + 1
            kinds[key] = f"acronym:{acronym}"

    for m in CAP_PHRASE.finditer(text):
        term = _clean(m.group(1))
        if len(term) < 5 or term.lower() in STOP:
            continue
        if re.search(r"\bet al\b|\d", term, re.I):
            continue
        key = term.lower()
        counts[key] = counts.get(key, 0) + 1
        kinds.setdefault(key, "capitalized")

    for m in NOUN_PHRASE.finditer(text.lower()):
        term = _clean(m.group(1))
        words = term.split()
        if len(words) < 2 or any(w in STOP for w in words):
            continue
        if len(term) < 6:
            continue
        counts[term] = counts.get(term, 0) + 1
        kinds.setdefault(term, "noun-phrase")

    out = []
    for term, n in counts.items():
        if n < min_count and kinds.get(term) != "seed":
            continue
        if re.search(r"\bet al\b", term, re.I):
            continue
        seed = SEED.get(term)
        out.append({
            "term": term,
            "count": n,
            "kind": kinds.get(term, "phrase"),
            "zh": seed or "",
            "status": "locked" if (seed and seed_lock) else ("proposed" if seed else "new"),
            "notes": "seed dictionary" if seed else "",
        })
    out.sort(key=lambda r: (-r["count"], r["term"]))
    return out


def read_csv(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return [dict(row) for row in csv.DictReader(fh)]


def write_csv(path: str, rows: Iterable[Dict[str, Any]]) -> None:
    rows = list(rows)
    fields = ["term", "zh", "notes", "count", "status"]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def merge(seed_rows: List[Dict[str, Any]], user_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """User rows win; seed fills gaps."""
    by_term: Dict[str, Dict[str, Any]] = {}
    for r in seed_rows:
        key = _clean(str(r.get("term", ""))).lower()
        if key:
            by_term[key] = dict(r)
    for r in user_rows:
        key = _clean(str(r.get("term", ""))).lower()
        if not key:
            continue
        base = by_term.get(key, {})
        base.update({k: v for k, v in r.items() if v not in (None, "")})
        by_term[key] = base
    return sorted(by_term.values(), key=lambda r: (-int(r.get("count") or 0), str(r.get("term"))))


def locked(rows: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    out = []
    for r in rows:
        if str(r.get("status", "")).lower() in ("locked", "confirmed") and str(r.get("zh", "")).strip():
            out.append({"term": _clean(str(r["term"])), "zh": str(r["zh"]).strip()})
    # longest term first so "multi-head attention" wins over "attention"
    out.sort(key=lambda r: -len(r["term"]))
    return out


def _occurrences(text: str, term: str) -> int:
    pattern = r"(?<![A-Za-z])" + re.escape(term) + r"(?:s|es)?(?![A-Za-z])"
    return len(re.findall(pattern, text or "", re.I))


def enforce(source: str, target: str, terms: List[Dict[str, str]]) -> Dict[str, Any]:
    """Check that locked terms appear in the translation with their locked form."""
    relevant = []
    missing = []
    for t in terms:
        n = _occurrences(source, t["term"])
        if not n:
            continue
        relevant.append({"term": t["term"], "zh": t["zh"], "source_hits": n})
        if t["zh"] not in target:
            # allow the translation to keep an English acronym in parentheses
            if t["term"].lower() in target.lower():
                continue
            missing.append({"term": t["term"], "zh": t["zh"], "source_hits": n})
    return {
        "terms_in_source": relevant,
        "missing": missing,
        "compliance": round(1 - len(missing) / len(relevant), 3) if relevant else None,
    }
