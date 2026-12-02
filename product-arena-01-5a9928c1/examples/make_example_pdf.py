"""Build a tiny synthetic two-page PDF used only by the documented example.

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
        ("EchoNet: A Small Model for Demonstrating Bilingual Translation", 16, True),
        ("A. Example and B. Sample", 10, False),
        ("Institute of Demonstration, Example University", 9, False),
        ("", 9, False),
        ("Abstract", 12, True),
        ("We present EchoNet, a deliberately small model used to demonstrate paragraph-level", 9, False),
        ("translation with terminology locking. On the synthetic EchoBench split it reaches", 9, False),
        ("71.2% accuracy, 3.4 points above the baseline. Numbers and citations [12] are", 9, False),
        ("protected during translation and restored afterwards.", 9, False),
        ("", 9, False),
        ("1 Introduction", 12, True),
        ("Translating a scientific paper is not only a language task: terminology must stay", 9, False),
        ("consistent and every statement must remain traceable to its page. This document is", 9, False),
        ("synthetic and exists only to show the interface.", 9, False),
        ("", 9, False),
        ("2 Method", 12, True),
        ("EchoNet stacks two convolution blocks followed by a linear head. Training uses the", 9, False),
        ("Adam optimizer with a learning rate of 0.001 for 20 epochs on one GPU.", 9, False),
        ("", 9, False),
        ("3 Results", 12, True),
        ("Table 1: Synthetic accuracy on EchoBench. Numbers are invented for the example.", 9, False),
        ("Model            Accuracy", 9, False),
        ("Baseline         67.8", 9, False),
        ("EchoNet          71.2", 9, False),
        ("", 9, False),
        ("Figure 1: The two-block architecture of EchoNet.", 9, False),
        ("The improvement is 3.4 points, computed from Table 1.", 9, False),
    ])
    p2 = _page([
        ("SYNTHETIC EXAMPLE - PAGE 2", 8, True),
        ("4 Conclusion", 12, True),
        ("EchoNet is a placeholder and claims nothing beyond the demonstration.", 9, False),
        ("", 9, False),
        ("References", 12, True),
        ("[12] A. Example. A toy reference for the demonstration. Example Press, 2024.", 9, False),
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
