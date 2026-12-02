#!/usr/bin/env python3
"""End-to-end checks on synthetic manuscripts (English, Chinese, LaTeX, DOCX)."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pl import audit, pipeline  # noqa: E402

EN = """# Abstract

The results shows that the proposed method significantly improve the accuracy on the benchmark [12]. We utilize a large number of samples in order to evaluate the model. The model was trained on 1,000 images for 20 epoch at a learning rate of 0.001. Accuracy was 92.5 % on the test set (Fig. 2). These findings suggests that the approach is very effective. A hour was needed for training. We use multi head attention in the encoder.
"""

ZH = """# 摘要

我们对实验数据进行了分析，结果表明该方法能够显著提高准确率[12]。由于样本数量不足的原因，结果的可靠性受到了影响。通过对比实验的方式验证了模型的有效性。该方法在ImageNet数据集上取得了92.5%的准确率（图2）。结果证明该方法是有效的。
"""

TEX = r"""\section{Introduction}
The results shows that the model improve accuracy by 2.5\% on ImageNet \cite{smith2020}. We utilize a large number of samples in order to train the model. The loss was 0.35 and the accuracy was 92.5\% (Fig.~\ref{fig:2}).
"""


def _write_case(d: str, name: str, text: str, case_id: str, extra=None) -> str:
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, name), "w", encoding="utf-8").write(text)
    if extra:
        for fn, body in extra.items():
            open(os.path.join(d, fn), "w", encoding="utf-8").write(body)
    case = {"case_id": case_id, "task": "SELFTEST: polish and keep numbers, citations and hedging.",
            "output_contract": {"polished_text": "润色全文", "changes": "修改清单", "glossary": "术语表",
                                "qa": "校验", "uncertainty": "不确定", "status": "状态"}}
    p = os.path.join(d, "case.json")
    json.dump(case, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return p


def _run(skill: str, case: str, inp: str, out: str, proposals: str = "") -> dict:
    cmd = [sys.executable, os.path.join(skill, "scripts", "polish.py"), "run",
           "--case", case, "--input", inp, "--work", os.path.join(out, "work"),
           "--out", out]
    if proposals:
        cmd += ["--proposals", proposals]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))


def _docx(path: str) -> None:
    from xml.sax.saxutils import escape
    body = "".join(f"<w:p><w:r><w:t>{escape(p)}</w:t></w:r></w:p>" for p in
                   ["The results shows that the method improve accuracy by 3.1% on the benchmark [7].",
                    "We utilize a large number of samples in order to evaluate the model."])
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f'<w:body>{body}</w:body></w:document>')
    ct = ('<?xml version="1.0" encoding="UTF-8"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)


def check(skill: str) -> list:
    problems = []
    base = os.path.join(os.path.dirname(os.path.abspath(skill)), "_selftest_run")
    if os.path.isdir(base):
        import shutil
        shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)

    # English
    d = os.path.join(base, "en")
    case = _write_case(d, "manuscript.md", EN, "selftest-en",
                       {"glossary.csv": "source,target,note\nmulti head attention,multi-head attention,term\n"})
    r = _run(skill, case, d, os.path.join(base, "en-out"))
    text = r["polished_text"]
    for needle in ("method significantly improves", "An hour", "multi-head attention", "92.5%", "[12]", "20 epochs"):
        if needle not in text:
            problems.append(f"EN missing expected fix: {needle}")
    for bad in ("method significantly improve ", "A hour", "92.5 %", "multi head attention"):
        if bad in text:
            problems.append(f"EN still contains: {bad}")
    for key in ("numbers_preserved", "citations_preserved", "references_preserved",
                "hedges_preserved", "quantifiers_preserved", "intensities_preserved"):
        if not r["qa"].get(key):
            problems.append(f"EN {key} false")
    if r["summary"]["stability_second_pass_edits"]:
        problems.append("EN not stable on second pass")
    if not os.path.exists(os.path.join(base, "en-out", "changes.json")):
        problems.append("EN changes.json missing")
    if os.path.exists(os.path.join(base, "en-out", "changes.jsonl")):
        problems.append("EN unsupported changes.jsonl still written")
    ledger = json.load(open(os.path.join(base, "en-out", "sentence_ledger.json"), encoding="utf-8"))
    if len(ledger) != r["summary"]["ledger"]:
        problems.append("EN sentence ledger count mismatch")
    if not any("(Fig. 2)" in x["original"] for x in ledger):
        problems.append("EN Fig. abbreviation was split into a separate sentence")
    smap = json.load(open(os.path.join(base, "en-out", "source_map.json"), encoding="utf-8"))
    if len(smap) != r["summary"]["source_tokens"]:
        problems.append("EN source map count mismatch")
    if not any(x.get("kind") == "number" and x.get("token") == "92.5" and x.get("status") == "preserved"
               for x in smap):
        problems.append("EN source map lacks preserved 92.5 anchor")
    if not any(x.get("kind") == "citation" and x.get("token") == "[12]" for x in smap):
        problems.append("EN source map lacks citation anchor")

    # Chinese output-contract field names must map to the actual content, not fall back
    d = os.path.join(base, "zh-contract")
    os.makedirs(d)
    open(os.path.join(d, "manuscript.md"), "w", encoding="utf-8").write(
        "The results shows that the model improve accuracy by 2.5% [3].\n")
    case = os.path.join(d, "case.json")
    json.dump({"case_id": "selftest-zh-contract", "task": "润色并保留来源",
               "output_contract": {"润色全文": "完整文本", "修改说明": "逐句记录",
                                   "术语表": "术语", "校验": "检查", "不确定": "边界",
                                   "状态": "状态", "逐句台账": "句级记录"}},
              open(case, "w", encoding="utf-8"), ensure_ascii=False)
    r = _run(skill, case, d, os.path.join(base, "zh-contract-out"))
    for key in ("润色全文", "修改说明", "术语表", "校验", "不确定", "状态", "逐句台账"):
        if key not in r:
            problems.append(f"ZH contract field missing: {key}")
    if r.get("润色全文") != r.get("polished_text"):
        problems.append("ZH 润色全文 did not map to polished_text")
    if not isinstance(r.get("修改说明"), list) or not r["修改说明"]:
        problems.append("ZH 修改说明 did not map to changes")
    if r.get("状态") != r.get("status"):
        problems.append("ZH 状态 did not map to status")

    # UTF-8 BOM input must not leak into the heading or output
    d = os.path.join(base, "bom")
    os.makedirs(d)
    open(os.path.join(d, "manuscript.md"), "w", encoding="utf-8-sig").write(
        "# Abstract\n\nThe results shows that the model improve accuracy by 2.5% [3].\n")
    case = os.path.join(d, "case.json")
    json.dump({"case_id": "selftest-bom", "task": "polish",
               "output_contract": {"polished_text": "text"}},
              open(case, "w", encoding="utf-8"))
    r = _run(skill, case, d, os.path.join(base, "bom-out"))
    if "\ufeff" in r["polished_text"] or not r["polished_text"].startswith("# Abstract"):
        problems.append("UTF-8 BOM leaked into manuscript text")

    # Chinese
    d = os.path.join(base, "zh")
    case = _write_case(d, "manuscript.md", ZH, "selftest-zh")
    r = _run(skill, case, d, os.path.join(base, "zh-out"))
    text = r["polished_text"]
    for needle in ("分析了实验数据", "由于样本数量不足，", "通过对比实验验证", "ImageNet 数据集"):
        if needle not in text:
            problems.append(f"ZH missing expected fix: {needle}")
    if "进行了分析" in text:
        problems.append("ZH still contains 进行了分析")
    if not any("证明" in f["text"] for f in r.get("flags") or []):
        problems.append("ZH strong claim 证明 not flagged")
    if r["summary"]["stability_second_pass_edits"]:
        problems.append("ZH not stable on second pass")

    # LaTeX
    d = os.path.join(base, "tex")
    case = _write_case(d, "manuscript.tex", TEX, "selftest-tex")
    r = _run(skill, case, d, os.path.join(base, "tex-out"))
    text = r["polished_text"]
    for needle in (r"\cite{smith2020}", r"2.5\%", r"Fig.~\ref{fig:2}", "improves"):
        if needle not in text:
            problems.append(f"TEX missing or broken: {needle}")
    if not r["qa"]["citations_preserved"]:
        problems.append("TEX citation changed")

    # DOCX input -> editable markdown
    d = os.path.join(base, "docx")
    os.makedirs(d)
    _docx(os.path.join(d, "manuscript.docx"))
    case = _write_case(d, "notes.md", "", "selftest-docx")  # case only; manuscript is the docx
    os.remove(os.path.join(d, "notes.md"))
    r = _run(skill, case, d, os.path.join(base, "docx-out"))
    if not any(f.startswith("polished.md") for f in os.listdir(os.path.join(base, "docx-out"))):
        problems.append("DOCX input did not produce polished.md")
    if "improves" not in r["polished_text"]:
        problems.append("DOCX text was not polished")

    # glossary conflict must be reported, not silently resolved
    d = os.path.join(base, "conflict")
    case = _write_case(d, "manuscript.md", "We use the Widget method.\n", "selftest-conflict",
                       {"glossary.csv": "source,target\nWidget,Gadget\nWidget,Device\n"})
    r = _run(skill, case, d, os.path.join(base, "conflict-out"))
    if not (r.get("glossary") or {}).get("conflicts"):
        problems.append("glossary conflict was not reported")
    if "Gadget" in r["polished_text"] or "Device" in r["polished_text"]:
        problems.append("conflicted glossary source was still applied")

    # acronym used before its definition is reported as advisory
    d = os.path.join(base, "acronym")
    case = _write_case(d, "manuscript.md",
                       "GN is used here. Later we define Graph Network (GN).\n", "selftest-acronym")
    r = _run(skill, case, d, os.path.join(base, "acronym-out"))
    acr = (r.get("glossary") or {}).get("acronyms") or []
    if not any(a.get("status") == "used_before_definition" for a in acr):
        problems.append("acronym used before definition was not flagged")

    # optional model-proposal channel: prepare, then audit each proposed sentence
    d = os.path.join(base, "proposal")
    case = _write_case(d, "manuscript.md",
                       "The results shows that the model improve accuracy by 2.5% [3]. "
                       "We utilize many samples in order to evaluate 20 models.\n",
                       "selftest-proposal")
    prep = subprocess.run([sys.executable, os.path.join(skill, "scripts", "polish.py"), "prepare",
                           "--case", case, "--input", d, "--work", os.path.join(d, "work")],
                          check=True, capture_output=True, text=True)
    sheet = json.load(open(os.path.join(d, "work", "worksheet.json"), encoding="utf-8"))
    if len(sheet["sentences"]) < 2:
        problems.append("prepare did not emit sentence rows")
    proposal = {
        "S1": "The results show that the model improves accuracy by 2.5% [3].",
        "S2": "We use many samples to evaluate 30 models.",
    }
    pp = os.path.join(d, "proposals.json")
    json.dump(proposal, open(pp, "w", encoding="utf-8"), ensure_ascii=False)
    r = _run(skill, case, d, os.path.join(base, "proposal-out"), pp)
    if r["summary"].get("manual_proposals") != 2:
        problems.append("proposal channel did not record both proposals")
    if "2.5% [3]" not in r["polished_text"] or "improves accuracy" not in r["polished_text"]:
        problems.append("accepted proposal was not applied")
    if "30 models" in r["polished_text"] or "20 models" not in r["polished_text"]:
        problems.append("number-changing proposal was not reverted")
    if not any(c["status"] == "reverted" for c in r["changes"]):
        problems.append("reverted proposal not recorded")

    # deterministic repeat
    d = os.path.join(base, "repeat")
    case = _write_case(d, "manuscript.md", "The results shows that the model improve accuracy by 2.5% [3].\n",
                       "selftest-repeat")
    r1 = _run(skill, case, d, os.path.join(base, "repeat-out1"))
    r2 = _run(skill, case, d, os.path.join(base, "repeat-out2"))
    if r1["polished_text"] != r2["polished_text"] or len(r1["changes"]) != len(r2["changes"]):
        problems.append("repeat run is not deterministic")

    # missing manuscript must block without inventing text
    d = os.path.join(base, "missing")
    os.makedirs(d)
    case = _write_case(d, "placeholder.md", "", "selftest-missing")
    os.remove(os.path.join(d, "placeholder.md"))
    p = subprocess.run([sys.executable, os.path.join(skill, "scripts", "polish.py"), "run",
                        "--case", case, "--input", d, "--work", os.path.join(base, "missing-work"),
                        "--out", os.path.join(base, "missing-out")], capture_output=True, text=True)
    if p.returncode != 2:
        problems.append("missing manuscript did not return blocked/exit 2")

    # sentence boundary: abbreviations stay attached, ordinary words do not
    if len(pipeline.split_segments("We play piano. The next sentence starts.")) != 2:
        problems.append("piano. was mistaken for an abbreviation")
    if len(pipeline.split_segments("Set the config. Then run it.")) != 2:
        problems.append("config. was mistaken for an abbreviation")
    if len(pipeline.split_segments("Accuracy was 92.5 % (Fig. 2). Next.")) != 2:
        problems.append("Fig. 2 was split into two sentences")

    # audit unit checks
    v = audit.check("The method may reduce error by 15%.", "The method reduces error by 15%.")["violations"]
    if not any(x["code"] == "hedge_shift" for x in v):
        problems.append("audit failed to catch a removed hedge")
    v = audit.check("We used 20 samples.", "We used 30 samples.")["violations"]
    if not any(x["code"] == "number_mismatch" for x in v):
        problems.append("audit failed to catch a changed number")
    v = audit.check("Some samples were excluded.", "All samples were excluded.")["violations"]
    if not any(x["code"] == "quantifier_shift" for x in v):
        problems.append("audit failed to catch a quantifier shift")
    v = audit.check("The method significantly improves accuracy.", "The method improves accuracy.")["violations"]
    if not any(x["code"] == "intensity_shift" for x in v):
        problems.append("audit failed to catch a dropped intensity")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", default=os.path.dirname(HERE))
    a = ap.parse_args()
    problems = check(a.skill)
    if problems:
        print("SELFTEST FAILED")
        for p in problems:
            print(" -", p)
        return 1
    print("SELFTEST OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
