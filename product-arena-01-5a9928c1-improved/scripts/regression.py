#!/usr/bin/env python3
"""Deterministic regression checks for the v1.1 translation workflow.

These are synthetic interface tests, not official-case results or a model-quality
benchmark.  They exercise behavior that the original output-only selftest missed.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tr import bilingual, protect, qa, segments as seg_mod  # noqa: E402
import selftest  # noqa: E402


def main() -> int:
    checks = []
    source = "Although the synthetic method is only marginally better, it remains stable. However, the result may vary across splits."
    section = {"id": "S2", "title": "Results", "level": 1, "page_start": 2, "page_end": 4,
               "paragraphs": [{"id": "S2-P1", "page": 3, "text": source}]}
    seg = seg_mod.build([section])[0]
    assert seg["page"] == 3 and seg["page_end"] == 4
    assert len(seg["sentences"]) == 2
    checks.append("cross_page_and_sentence_ids")

    protected = "It reaches 71.2% accuracy and cites [12]."
    masked, tokens = protect.mask(protected)
    restored, report = protect.unmask(masked, tokens)
    assert restored == protected and report["ok"]
    checks.append("placeholder_roundtrip")

    translation = {"id": "S2-P1",
                   "sentence_zh": ["尽管该合成方法仅略有改善，但它仍保持稳定。", "然而，结果可能随数据划分而变化。"],
                   "rationale": "保留 although/however 的让步与转折，以及 only/may 的限定。",
                   "uncertainty": []}
    report = qa.check([seg], [translation], [])
    assert report["errors"] == 0 and report["alignment_coverage"] == 1.0
    assert report["rationale_coverage"] == 1.0
    checks.append("sentence_alignment_and_rationale")

    duplicate = qa.check([seg], [translation, translation], [])
    assert duplicate["errors"] >= 1 and duplicate["duplicate_ids"] == ["S2-P1"]
    checks.append("duplicate_id_rejected")

    extra = qa.check([seg], [translation, {"id": "S9-P9", "zh": "越界段落。"}], [])
    assert extra["errors"] >= 1 and extra["extra_ids"] == ["S9-P9"]
    checks.append("extra_id_rejected")

    many = []
    for idx in range(4):
        item = copy.deepcopy(seg)
        item["id"] = f"S2-P{idx + 1}"
        item["chars"] = 100
        many.append(item)
    batch, remaining = seg_mod.next_batch(many, [{"id": "S2-P1", "zh": "已完成。"}], count=2, max_chars=200)
    assert [s["id"] for s in batch] == ["S2-P2", "S2-P3"] and remaining == 3
    checks.append("adaptive_resume")

    with tempfile.TemporaryDirectory(prefix="paper-translate-regression-") as out:
        ctx = {"case_id": "synthetic-regression", "paper": {"title": "Synthetic", "pages": 4},
               "sections": [], "tables": [], "sources": [], "uncertainty": [], "change_log": []}
        result = bilingual.assemble(ctx, [seg], [translation], [], [], out, "synthetic regression", {},
                                    lambda canonical, contract: ({}, {"fields": {}}), make_docx=False)
        assert result["status"] == "success"
        row = result["segments"][0]
        assert row["page_end"] == 4 and row["alignment_status"] == "complete"
        assert len(row["sentence_alignment"]) == 2
        problems = selftest.check(out)
        assert not problems, problems
        with open(os.path.join(out, "bilingual.md"), encoding="utf-8") as fh:
            assert "译法依据" in fh.read()
    checks.append("assembled_output_selftest")

    print("REGRESSION OK " + json.dumps({"tests": len(checks), "checks": checks}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
