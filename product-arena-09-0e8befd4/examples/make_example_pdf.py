"""Build a tiny synthetic two-page PDF for the nanopublication example used only by the documented example.

The text is invented and every page says so.  No external PDF library is needed.
"""
from __future__ import annotations

import os
import zlib


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _page(lines):
    out = ["BT", "/F1 9 Tf", "72 720 Td", "14 TL"]
    for text, size, bold in lines:
        out.append(("/F2" if bold else "/F1") + f" {size} Tf")
        out.append(f"({_escape(text)}) Tj")
        out.append("T*")
    out.append("ET")
    return "\n".join(out).encode("latin-1")


def build(path: str) -> str:
    p1 = _page([
        ("SYNTHETIC EXAMPLE - NOT A REAL PAPER - FOR INTERFACE DEMONSTRATION", 8, True),
        ("ClaimNet: A Synthetic Paper for Claim-Level Nanopublications", 16, True),
        ("A. Example and B. Sample", 10, False),
        ("Institute of Demonstration, Example University", 9, False),
        ("", 9, False),
        ("Abstract", 12, True),
        ("We present ClaimNet, a rule-based workflow that splits a paper paragraph into", 9, False),
        ("single claims. On 12 synthetic papers, ClaimNet recovers 92% of key claims and", 9, False),
        ("binds 100% of them to verbatim evidence, 18 points above a flat summary baseline.", 9, False),
        ("", 9, False),
        ("1 Introduction", 12, True),
        ("A flat summary baseline merges 3.1 claims per paragraph into one sentence, reducing", 9, False),
        ("anchor coverage to 74%. This document is synthetic and exists only to show the interface.", 9, False),
        ("", 9, False),
        ("2 Method", 12, True),
        ("ClaimNet splits each sentence at semicolons and contrastive conjunctions; the resulting", 9, False),
        ("claims average 2.4 per paragraph. Each claim binds the smallest sentence window that", 9, False),
        ("covers all of its numbers.", 9, False),
        ("", 9, False),
        ("3 Results", 12, True),
        ("On the synthetic set, ClaimNet achieves 92% claim coverage and 100% evidence precision.", 9, False),
        ("Table 1: Synthetic claim coverage. Numbers are invented for the example.", 9, False),
        ("Method            Coverage", 9, False),
        ("Baseline          74", 9, False),
        ("ClaimNet          92", 9, False),
    ])
    p2 = _page([
        ("SYNTHETIC EXAMPLE - PAGE 2", 8, True),
        ("4 Limitations", 12, True),
        ("The evaluation uses 12 invented papers with clean headings. The coverage numbers", 9, False),
        ("do not transfer to scanned PDFs, and the relation vocabulary covers only verbs", 9, False),
        ("seen in the examples.", 9, False),
        ("", 9, False),
        ("5 Conclusion", 12, True),
        ("ClaimNet reduces manual checking time by 40% on the synthetic set, so claim-level", 9, False),
        ("splitting can be verified mechanically.", 9, False),
        ("", 9, False),
        ("References", 12, True),
        ("[1] A. Example. A toy reference for the demonstration. Example Press, 2024.", 9, False),
    ])

    objs = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>")
    objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                b"/Resources << /Font << /F1 7 0 R /F2 8 0 R >> >> /Contents 5 0 R >>")
    objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                b"/Resources << /Font << /F1 7 0 R /F2 8 0 R >> >> /Contents 6 0 R >>")
    for content in (p1, p2):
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
