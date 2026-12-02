"""Strict source decoding and encoding-preserving writes for automatic edits."""
from __future__ import annotations


def read_text(path: str) -> tuple[str, str]:
    with open(path, "rb") as fh:
        raw = fh.read()
    encodings = ("utf-8-sig", "utf-8", "gb18030", "latin-1") if raw.startswith(b"\xef\xbb\xbf") else (
        "utf-8", "gb18030", "latin-1")
    for encoding in encodings:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise UnicodeError("unable to decode TeX source without replacement: " + path)


def write_text(path: str, text: str, encoding: str) -> None:
    # No errors='replace': undecodable source must never be silently corrupted.
    with open(path, "w", encoding=encoding, errors="strict", newline="\n") as fh:
        fh.write(text)
