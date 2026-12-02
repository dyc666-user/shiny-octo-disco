"""Sentence-by-sentence polishing with preservation audit."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from . import audit, protect, rules_en, rules_zh, terms

ABBREV = ("et al.", "e.g.", "i.e.", "Fig.", "Eq.", "vs.", "cf.", "approx.", "Ref.", "No.")


def split_segments(text: str) -> List[Dict[str, str]]:
    """Split into sentences, keeping the original separators for exact rejoin."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    segments: List[Dict[str, str]] = []
    pos = 0
    n = len(text)
    current = ""
    while pos < n:
        current += text[pos]
        ch = text[pos]
        pos += 1
        if ch == "\n" and pos < n and text[pos] == "\n":
            sep = "\n\n"
            pos += 1
            while pos < n and text[pos] in " \t\n":
                sep += text[pos]
                pos += 1
            if current.strip():
                segments.append({"text": current.strip(), "sep": sep})
            current = ""
            continue
        if ch in ".!?。！？":
            # consume trailing closing quotes/brackets
            while pos < n and text[pos] in "\"')]}”’":
                current += text[pos]
                pos += 1
            # abbreviation guard: require a word boundary before the abbreviation,
            # so "piano." and "config." are not mistaken for "No." and "Fig.".
            if any(re.search(rf"(?<![A-Za-z]){re.escape(a)}$", current, re.I)
                   for a in ABBREV):
                continue
            # decimals: "3.5"
            if ch == "." and pos < n and text[pos].isdigit():
                continue
            sep = ""
            while pos < n and text[pos] in " \t\n":
                sep += text[pos]
                pos += 1
            segments.append({"text": current.strip(), "sep": sep})
            current = ""
    if current.strip():
        segments.append({"text": current.strip(), "sep": ""})
    return segments


def _section_of(segment: str, current: str) -> str:
    s = segment.strip()
    if s.startswith("#"):
        return s.lstrip("# ").strip()[:80]
    m = re.match(r"\\section\*?\{([^{}]*)\}", s)
    if m:
        return m.group(1)[:80]
    m = re.match(r"\\(?:subsection|subsubsection)\*?\{([^{}]*)\}", s)
    if m:
        return m.group(1)[:80]
    return current


def worksheet(text: str, language: str) -> List[Dict[str, Any]]:
    """Sentence-level worklist for an optional model rewrite pass."""
    section = ""
    rows: List[Dict[str, Any]] = []
    for idx, seg in enumerate(split_segments(text), 1):
        original = seg["text"]
        section = _section_of(original, section)
        if not original:
            continue
        seg_flags = rules_zh.flags(original) if language == "zh" else rules_en.flags(original)
        rows.append({
            "id": f"S{idx}", "section": section, "original": original,
            "words": len(re.findall(r"\b\w+\b", original)),
            "flags": seg_flags,
            "revised": "",
        })
    return rows


def polish(text: str, glossary: List[Dict[str, str]], language: str,
           style: str = "", proposals: Optional[Dict[str, str]] = None,
           source_name: str = "") -> Dict[str, Any]:
    proposals = proposals or {}
    used_proposals = set()
    plan = terms.plan(glossary, text)
    mapping = plan["mapping"]
    conflicts = list(plan["conflicts"])

    # style-specific checks are advisory only; they never rewrite text
    style_notes: List[str] = []
    low_style = (style or "").lower()
    if ("abstract" in low_style or "摘要" in style) and (
            len(re.findall(r"[A-Za-z]+", text)) > 400 or
            (language == "zh" and len(text) > 1200)):
        style_notes.append("目标文体为摘要，但输入篇幅较长：请确认是否只润色摘要部分")
    if "grant" in low_style or "基金" in style:
        style_notes.append("目标文体含基金申请：避免绝对化承诺，保留限定词")
    if "response" in low_style or "审稿" in style or "回复" in style:
        style_notes.append("目标文体含审稿回复：区分作者判断与审稿人意见，保留回应语气")

    segments = split_segments(text)
    section = ""
    changes: List[Dict[str, Any]] = []
    ledger: List[Dict[str, Any]] = []
    flags: List[Dict[str, Any]] = []
    polished_parts: List[str] = []
    applied_counts: Dict[str, int] = {}
    rule_edits_total = 0
    reverted = 0
    unchanged = 0
    checked = 0

    for idx, seg in enumerate(segments, 1):
        original = seg["text"]
        section = _section_of(original, section)
        if not original:
            polished_parts.append(original + seg["sep"])
            continue

        masked, store = protect.mask(original)
        if language == "zh":
            worked, edits = rules_zh.apply(masked)
            seg_flags = rules_zh.flags(original)
        else:
            worked, edits = rules_en.apply(masked)
            seg_flags = rules_en.flags(original)
        proposal = proposals.get(f"S{idx}")
        if isinstance(proposal, str) and proposal.strip():
            used_proposals.add(f"S{idx}")
            if proposal.strip() == original:
                # An explicit "keep as is" proposal suppresses rule edits for this sentence.
                revised = original
                edits = []
            else:
                # Model-proposed rewrite: it replaces rule edits for this sentence, but is
                # still subject to the same preservation audit below.
                pmasked, pstore = protect.mask(proposal.strip())
                pworked, term_edits, _ = terms.apply(pmasked, mapping)
                revised = protect.restore(pworked, pstore)
                edits = [{"rule": "M01", "type": "manual", "from": original, "to": revised,
                          "reason": "agent rewrite candidate; checked by preservation audit"}] + term_edits
        else:
            worked, term_edits, _ = terms.apply(worked, mapping)
            edits = term_edits + edits
            revised = protect.restore(worked, store)

        change_id = None
        status = "unchanged"
        candidate = original
        violations: List[Dict[str, Any]] = []
        if revised != original:
            checked += 1
            report = audit.check(original, revised)
            violations = report["violations"]
            if violations:
                status = "reverted"
                reverted += 1
                candidate = revised
                change_id = f"C{len(changes) + 1}"
                changes.append({
                    "id": change_id, "section": section, "status": "reverted",
                    "original": original, "revised": original, "candidate": revised,
                    "edits": edits, "violations": violations,
                    "reason": "; ".join(v["code"] for v in violations),
                })
                polished_parts.append(original + seg["sep"])
            else:
                status = "applied"
                change_id = f"C{len(changes) + 1}"
                changes.append({
                    "id": change_id, "section": section, "status": "applied",
                    "original": original, "revised": revised,
                    "edits": edits, "violations": [], "reason": "",
                })
                for e in edits:
                    applied_counts[e["type"]] = applied_counts.get(e["type"], 0) + 1
                    applied_counts[f"rule:{e['rule']}"] = applied_counts.get(f"rule:{e['rule']}", 0) + 1
                rule_edits_total += len(edits)
                polished_parts.append(revised + seg["sep"])
        else:
            unchanged += 1
            polished_parts.append(original + seg["sep"])

        ledger.append({
            "id": f"S{idx}", "section": section, "status": status, "change_id": change_id,
            "original": original,
            "revised": revised if status == "applied" else original,
            "candidate": candidate if status == "reverted" else None,
            "edit_types": sorted({e["type"] for e in edits}),
            "rule_ids": sorted({e["rule"] for e in edits}),
            "violations": [v["code"] for v in violations],
            "flags": [f["id"] for f in seg_flags],
        })
        for f in seg_flags:
            flags.append({"sentence": f"S{idx}", "section": section, **f})

    polished = "".join(polished_parts)

    # Source map: one entry per distinct protected token per sentence. It gives a
    # third party a sentence-level anchor for every number, citation and reference.
    source_map: List[Dict[str, Any]] = []
    for row in ledger:
        original_counts = Counter(t["token"] for t in audit.extract_tokens(row["original"]))
        revised_counts = Counter(t["token"] for t in audit.extract_tokens(row["revised"]))
        seen_tokens = set()
        for token in audit.extract_tokens(row["original"]):
            key = token["token"]
            if key in seen_tokens:
                continue
            seen_tokens.add(key)
            source_map.append({
                "kind": token["kind"], "token": key, "count": original_counts[key],
                "sentence": row["id"], "section": row["section"],
                "source": source_name, "change_id": row["change_id"],
                "status": "preserved" if original_counts[key] == revised_counts[key] else "changed",
            })

    # stability: a second pass, with the same audit filter, must not change the text again
    engine = rules_zh if language == "zh" else rules_en
    stability_edits = 0
    for seg in split_segments(polished):
        if not seg["text"]:
            continue
        masked, store = protect.mask(seg["text"])
        candidate, _ = engine.apply(masked)
        candidate, _, _ = terms.apply(candidate, mapping)
        candidate = protect.restore(candidate, store)
        if candidate != seg["text"] and not audit.check(seg["text"], candidate)["violations"]:
            stability_edits += 1

    for item in mapping:
        if item.get("applied_occurrences"):
            item["status"] = "applied"
        elif item["status"] == "planned":
            item["status"] = "not_found"

    summary = {
        "sentences": len(segments), "ledger": len(ledger),
        "changed": len([c for c in changes if c["status"] == "applied"]),
        "reverted": reverted, "unchanged": unchanged, "checked": checked,
        "edits": rule_edits_total, "by_type": {k: v for k, v in applied_counts.items() if not k.startswith("rule:")},
        "flags": len(flags), "stability_second_pass_edits": stability_edits,
        "manual_proposals": len(used_proposals), "source_tokens": len(source_map),
    }
    return {"polished": polished, "changes": changes, "ledger": ledger, "flags": flags,
            "source_map": source_map,
            "glossary": terms.report(mapping, conflicts, text),
            "summary": summary, "style_notes": style_notes,
            "language": language, "sentences": len(segments),
            "proposal_ids_used": sorted(used_proposals),
            "proposal_ids_ignored": sorted(set(proposals) - used_proposals)}
