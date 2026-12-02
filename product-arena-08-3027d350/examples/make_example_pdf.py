"""Build a synthetic three-page PDF used only by the documented example.

The text is invented and every page says so.  Page 1 is single column with a
numbered formula and a footnote; page 2 is two-column; page 3 holds references.
Running heads and page numbers are placed in real edge zones so furniture
detection is exercised.  No external PDF library is needed.
"""
from __future__ import annotations

import os
import zlib


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _page(lines) -> bytes:
    out = []
    for text, size, bold, x, y in lines:
        font = "/F2" if bold else "/F1"
        out.append(f"BT {font} {size} Tf {x} {y} Td ({_escape(text)}) Tj ET")
    return "\n".join(out).encode("cp1252", errors="replace")


def build(path: str) -> str:
    p1 = _page([
        ("SYNTHETIC EXAMPLE - INTERFACE DEMO", 8, True, 72, 770),
        ("GridFormer: A Tiny Parser-Friendly Model for Demonstration", 15, True, 72, 736),
        ("A. Example, B. Sample and C. Demo", 10, False, 72, 716),
        ("Institute of Demonstration, Example University", 9, False, 72, 700),
        ("", 9, False, 72, 684),
        ("Abstract", 12, True, 72, 664),
        ("We present GridFormer, a deliberately small model whose document is laid out", 9, False, 72, 646),
        ("to exercise structural parsing. On the synthetic GridBench split it reaches", 9, False, 72, 632),
        ("73.5% accuracy, 2.1 points above the baseline. All numbers are invented.", 9, False, 72, 618),
        ("", 9, False, 72, 602),
        ("1 Introduction", 12, True, 72, 582),
        ("Parsing a scientific PDF is not only a text task: reading order, table cells", 9, False, 72, 564),
        ("and formula numbers must stay traceable to the page. This document is synthetic", 9, False, 72, 550),
        ("and exists only to show the interface [1].", 9, False, 72, 536),
        ("The toy scoring rule is", 9, False, 72, 516),
        ("score = sum_i w_i * x_i + b (1)", 9, False, 72, 496),
        ("where w_i is a learned weight and b a bias term.", 9, False, 72, 480),
        ("† Synthetic footnote: this line is invented and belongs to the footnote zone.", 8, False, 72, 60),
        ("1", 9, False, 300, 40),
    ])
    left2 = [
        ("SYNTHETIC EXAMPLE - INTERFACE DEMO", 8, True, 72, 770),
        ("2 Method", 12, True, 72, 736),
        ("GridFormer stacks two gated blocks", 9, False, 72, 718),
        ("followed by a linear head. Training", 9, False, 72, 704),
        ("uses the Adam optimizer with a", 9, False, 72, 690),
        ("learning rate of 0.002 for 30 epochs", 9, False, 72, 676),
        ("on one GPU.", 9, False, 72, 662),
        ("", 9, False, 72, 646),
        ("2.1 Implementation", 11, True, 72, 626),
        ("The block is implemented in 40 lines", 9, False, 72, 608),
        ("of pseudocode. We release no real", 9, False, 72, 594),
        ("code; the listing itself is the demo.", 9, False, 72, 580),
    ]
    right2 = [
        ("3 Results", 12, True, 340, 736),
        ("Table 1: Synthetic accuracy on", 9, False, 340, 718),
        ("GridBench (invented numbers).", 9, False, 340, 704),
        ("Model            Accuracy", 9, False, 340, 686),
        ("Baseline         71.4", 9, False, 340, 670),
        ("GridFormer       73.5", 9, False, 340, 654),
        ("", 9, False, 340, 638),
        ("Figure 1: The two-block architecture", 9, False, 340, 618),
        ("of GridFormer.", 9, False, 340, 604),
        ("The improvement is 2.1 points,", 9, False, 340, 586),
        ("computed from Table 1 [2].", 9, False, 340, 572),
        ("2", 9, False, 300, 40),
    ]
    p2 = _page(left2 + right2)
    p3 = _page([
        ("SYNTHETIC EXAMPLE - INTERFACE DEMO", 8, True, 72, 770),
        ("4 Conclusion", 12, True, 72, 736),
        ("GridFormer is a placeholder and claims nothing beyond the demonstration.", 9, False, 72, 718),
        ("", 9, False, 72, 702),
        ("References", 12, True, 72, 682),
        ("[1] A. Example. A toy reference for the demonstration. Example Press, 2024.", 9, False, 72, 664),
        ("[2] B. Sample. Another invented citation for the interface. Demo Journal, 2023.", 9, False, 72, 648),
        ("3", 9, False, 300, 40),
    ])

    objs = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"<< /Type /Pages /Kids [3 0 R 4 0 R 5 0 R] /Count 3 >>")
    for i in range(3):
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    b"/Resources << /Font << /F1 9 0 R /F2 10 0 R >> >> /Contents %d 0 R >>" % (6 + i))
    for content in (p1, p2, p3):
        c = zlib.compress(content)
        objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(c) + c + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n" % (len(objs) + 1)
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(out)
    return path


if __name__ == "__main__":
    import sys
    print(build(sys.argv[1] if len(sys.argv) > 1 else "example.pdf"))
