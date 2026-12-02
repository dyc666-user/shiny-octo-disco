"""Conservative Chinese editing rules for academic prose."""
from __future__ import annotations

import re
from typing import Any, Dict, List

CJK = r"[\u4e00-\u9fff]"

RULES: List[Dict[str, Any]] = [
    {"id": "Z01", "type": "typography", "pattern": r"[ \t]{2,}", "repl": " ",
     "reason": "合并多余空格"},
    {"id": "Z02", "type": "typography", "pattern": rf"({CJK})([A-Za-z])", "repl": r"\1 \2",
     "reason": "中英文之间加空格"},
    {"id": "Z03", "type": "typography", "pattern": rf"([A-Za-z])({CJK})", "repl": r"\1 \2",
     "reason": "中英文之间加空格"},
    {"id": "Z04", "type": "wordiness",
     "pattern": r"对(.{1,20}?)进行了(分析|研究|讨论|比较|评估|验证|测试|计算|统计|观察|测量|检测)",
     "repl": r"\2了\1", "reason": "“对……进行了分析”改为“分析了……”"},
    {"id": "Z05", "type": "wordiness",
     "pattern": r"进行了(分析|研究|讨论|比较|评估|验证|测试|计算|统计|观察|测量|检测)",
     "repl": r"\1了", "reason": "去掉冗余的“进行”"},
    {"id": "Z06", "type": "wordiness", "pattern": r"由于(.{2,30}?)的原因", "repl": r"由于\1",
     "reason": "“由于……的原因”语义重复"},
    {"id": "Z07", "type": "wordiness", "pattern": r"通过(.{2,30}?)的方式", "repl": r"通过\1",
     "reason": "“通过……的方式”语义重复"},
    {"id": "Z08", "type": "wordiness", "pattern": r"在(.{2,30}?)方面上", "repl": r"在\1方面",
     "reason": "“方面上”语义重复"},
    {"id": "Z09", "type": "grammar", "pattern": r"了了", "repl": "了", "reason": "重复助词"},
    {"id": "Z10", "type": "grammar", "pattern": r"的的", "repl": "的", "reason": "重复助词"},
    {"id": "Z11", "type": "punctuation", "pattern": rf"({CJK}),", "repl": r"\1，",
     "reason": "中文句内使用全角逗号"},
    {"id": "Z12", "type": "punctuation", "pattern": rf"({CJK})!", "repl": r"\1！",
     "reason": "中文句末使用全角叹号"},
    {"id": "Z13", "type": "punctuation", "pattern": rf"({CJK})\?", "repl": r"\1？",
     "reason": "中文句末使用全角问号"},
]

FLAGS = [
    {"id": "ZF1", "type": "claim_flag", "pattern": r"证明|证实", "reason": "强断言：核对证据强度"},
    {"id": "ZF2", "type": "claim_flag", "pattern": r"首次|前所未有|突破性", "reason": "新颖性表述：核对是否确有依据"},
    {"id": "ZF3", "type": "claim_flag", "pattern": r"完全|所有|从不|必然", "reason": "绝对化表述：核对范围"},
    {"id": "ZF4", "type": "register_flag", "pattern": r"非常|十分|极其", "reason": "程度副词：确认是否改变限定强度"},
    {"id": "ZF5", "type": "register_flag", "pattern": r"众所周知|显而易见", "reason": "口语化/断言式表达"},
]


def apply(text: str) -> tuple[str, List[Dict[str, str]]]:
    edits: List[Dict[str, str]] = []
    for rule in RULES:
        def sub(m, rule=rule):
            new = m.expand(rule["repl"])
            if new != m.group(0):
                edits.append({"rule": rule["id"], "type": rule["type"], "from": m.group(0),
                              "to": new, "reason": rule["reason"]})
            return new
        text = re.sub(rule["pattern"], sub, text)
    return text, edits


def flags(text: str) -> List[Dict[str, str]]:
    out = []
    for f in FLAGS:
        for m in re.finditer(f["pattern"], text):
            out.append({"id": f["id"], "type": f["type"], "text": m.group(0), "reason": f["reason"]})
    return out
