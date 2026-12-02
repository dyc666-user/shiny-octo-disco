"""Build a tiny synthetic two-page PDF for the notes example used only by the documented example.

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
        ("NoteNet: A Synthetic Paper for Structured Reading Notes", 16, True),
        ("A. Example and B. Sample", 10, False),
        ("Institute of Demonstration, Example University", 9, False),
        ("", 9, False),
        ("Abstract", 12, True),
        ("We study whether structured reading notes can keep a paper's own section order and", 9, False),
        ("page anchors. On a synthetic benchmark of 12 papers, notes built by NoteNet recover", 9, False),
        ("92% of key claims with page anchors, 8 points above a flat summary baseline.", 9, False),
        ("", 9, False),
        ("1 Introduction", 12, True),
        ("Reading notes often lose the paper's own structure: a flat summary mixes results with", 9, False),
        ("background and drops the page where each claim was made. This document is synthetic", 9, False),
        ("and exists only to show the interface.", 9, False),
        ("", 9, False),
        ("2 Approach", 12, True),
        ("We segment the paper by headings and font size, then fill one card per field and keep", 9, False),
        ("every value as a verbatim sentence with its page and paragraph id. All runs use the", 9, False),
        ("Adam optimizer with a learning rate of 0.001 for 20 epochs.", 9, False),
        ("", 9, False),
        ("3 Experiments", 12, True),
        ("We evaluate on 12 synthetic papers. Notes built by NoteNet reach 92% claim coverage", 9, False),
        ("and 0 unverified quotes, against 74% coverage for a flat summary baseline.", 9, False),
        ("Table 1: Synthetic claim coverage. Numbers are invented for the example.", 9, False),
        ("Method            Coverage", 9, False),
        ("Baseline          74", 9, False),
        ("NoteNet           92", 9, False),
    ])
    p2 = _page([
        ("SYNTHETIC EXAMPLE - PAGE 2", 8, True),
        ("4 Limitations", 12, True),
        ("The evaluation is synthetic and small: 12 invented papers with clean headings. The", 9, False),
        ("coverage numbers do not transfer to real papers, and scanned PDFs are out of scope.", 9, False),
        ("", 9, False),
        ("5 Conclusion", 12, True),
        ("NoteNet is a placeholder and claims nothing beyond the demonstration.", 9, False),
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
