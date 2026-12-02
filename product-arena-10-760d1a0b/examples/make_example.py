#!/usr/bin/env python3
"""Generate the synthetic two-paper example in the revised input format.

Everything written here is SYNTHETIC (marked in every title) and exists only to
demonstrate the interface: two papers, cross-paper shared concepts, an acronym
pair, a same-name-different-type case, and a cross-paper value conflict.
"""
import json
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "minimal")

PRIMARY = {
    "source_id": "primary",
    "title": "EchoBlock: A Residual Module for Small Vision Models (SYNTHETIC EXAMPLE)",
    "paragraphs": [
        {"id": "p0001", "section": "Abstract",
         "text": "We propose EchoBlock, a residual module for small vision models. On the synthetic TinyVision-10 dataset, EchoBlock reaches 88.1% accuracy, 2.3 points above PlainNet."},
        {"id": "p0002", "section": "Introduction",
         "text": "Residual learning, popularized by the Residual Network (ResNet), eases optimization. Our EchoBlock builds on residual connections but shares no weights with ResNet."},
        {"id": "p0003", "section": "Method",
         "text": "EchoBlock uses depthwise convolutions and a squeeze gate. Training uses the Adam optimizer with a learning rate of 0.001."},
        {"id": "p0004", "section": "Results",
         "text": "Compared with PlainNet, EchoBlock improves accuracy on TinyVision-10, reaching 88.1% versus 85.8% on the clean test split. We also evaluate on the Delta dataset, where both models stay below 60%."},
        {"id": "p0005", "section": "Results",
         "text": "Prior work [3] reported that PlainNet achieves 86.2% on TinyVision-10, which is close to our measurement."},
    ],
}

SECONDARY = {
    "source_id": "secondary",
    "title": "EchoBlock Revisited: Behaviour under Label Noise (SYNTHETIC EXAMPLE)",
    "paragraphs": [
        {"id": "p0001", "section": "Abstract",
         "text": "We revisit EchoBlock under label noise. On TinyVision-10 with 20% label noise, EchoBlock reaches only 71.4% accuracy, below PlainNet at 74.0%."},
        {"id": "p0002", "section": "Introduction",
         "text": "EchoBlock was introduced for small vision models. Delta, a new augmentation method, stabilizes training under noise."},
        {"id": "p0003", "section": "Method",
         "text": "We use the same depthwise convolutions as EchoBlock and add Delta augmentation before the squeeze gate."},
        {"id": "p0004", "section": "Results",
         "text": "Under 20% label noise, EchoBlock does not outperform PlainNet, which contradicts the original ranking reported on clean data."},
    ],
}

MANIFEST = {
    "sources": [
        {"source_id": "primary", "doi": "10.0000/synthetic.echoblock.1",
         "title": PRIMARY["title"], "authors": ["A. Example", "B. Sample"],
         "license": "CC-BY-4.0", "file": "primary-material.json"},
        {"source_id": "secondary", "doi": "10.0000/synthetic.echoblock.2",
         "title": SECONDARY["title"], "authors": ["C. Demo", "D. Trial"],
         "license": "CC-BY-4.0", "file": "secondary-material.json"},
    ]
}

INDEX = {
    "materials": [
        {"source_id": "primary", "file": "primary-material.json",
         "paragraphs": [p["id"] for p in PRIMARY["paragraphs"]]},
        {"source_id": "secondary", "file": "secondary-material.json",
         "paragraphs": [p["id"] for p in SECONDARY["paragraphs"]]},
    ]
}

CASE = {
    "case_id": "example-synthetic-kg",
    "task": "SYNTHETIC EXAMPLE (not an official case). Build an evidence-bound knowledge graph from the two papers and answer the questions with evidence.",
    "output_contract": {
        "graph": "图谱", "nodes": "节点", "edges": "边", "queries": "查询",
        "qa": "质量检查", "uncertainty": "不确定项", "status": "状态",
    },
    "questions": [
        "EchoBlock 在 TinyVision-10 上达到多少准确率？",
        "EchoBlock 是否优于 PlainNet？",
        "EchoBlock 使用了哪些技术或组件？",
    ],
}


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "primary-material.json"), "w", encoding="utf-8") as fh:
        json.dump(PRIMARY, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "secondary-material.json"), "w", encoding="utf-8") as fh:
        json.dump(SECONDARY, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "corpus-manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(MANIFEST, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "material.json"), "w", encoding="utf-8") as fh:
        json.dump(INDEX, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(CASE, fh, ensure_ascii=False, indent=1)
    print(f"example written to {OUT}: 2 synthetic papers, "
          f"{len(PRIMARY['paragraphs']) + len(SECONDARY['paragraphs'])} paragraphs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
