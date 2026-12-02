#!/usr/bin/env python3
"""Decode the synthetic example PDF embedded below as base64."""
import base64
import os

PAPER_PDF_B64 = (
    "JVBERi0xLjQKMSAwIG9iago8PCAvVHlwZSAvQ2F0YWxvZyAvUGFnZXMgMiAwIFIgPj4KZW5kb2JqCjIgMCBvYmoKPDwgL1R5cGUg"
    "L1BhZ2VzIC9LaWRzIFszIDAgUiA0IDAgUl0gL0NvdW50IDIgPj4KZW5kb2JqCjMgMCBvYmoKPDwgL1R5cGUgL1BhZ2UgL1BhcmVu"
    "dCAyIDAgUiAvTWVkaWFCb3ggWzAgMCA2MTIgNzkyXSAvUmVzb3VyY2VzIDw8IC9Gb250IDw8IC9GMSA3IDAgUiAvRjIgOCAwIFIg"
    "Pj4gPj4gL0NvbnRlbnRzIDUgMCBSID4+CmVuZG9iago0IDAgb2JqCjw8IC9UeXBlIC9QYWdlIC9QYXJlbnQgMiAwIFIgL01lZGlh"
    "Qm94IFswIDAgNjEyIDc5Ml0gL1Jlc291cmNlcyA8PCAvRm9udCA8PCAvRjEgNyAwIFIgL0YyIDggMCBSID4+ID4+IC9Db250ZW50"
    "cyA2IDAgUiA+PgplbmRvYmoKNSAwIG9iago8PCAvTGVuZ3RoIDc3MiAvRmlsdGVyIC9GbGF0ZURlY29kZSA+PgpzdHJlYW0KeJyN"
    "VN9v2jAQfu9fcS+TuqnNCK1K17fQhg2pBQSutmnag3EO4tWxI9uBsr9+Z0OBDjY1ioRw7O/u+3HuspOPvRQ+AZuddNrQabeAFSfp"
    "JbB7+tCG6/DhdPJ9wL7krH8L+bfsYXSfwzkMhgwyGOfZPYyyUT6mpd5wDP0By8e97DaHu/xhOJiwccb6w8F7YL9O2IeImV5F0FyU"
    "ZoD+hlAmFVcKHkyBCmbGwh1WRjtvuZd6Dl2p6KfhCpjl2ilaNXoHmELaioBZAvkzr2qFwHUB3QQm8d/+1kj0tE/g0jcewcz2ixl9"
    "toV41HKB1km/Ojz/ik17XXwaIIQ/3PwVobboUHvYUD4DDkRVTpGKolqBi/yryL9xWIA3tOGlLTrPLZ9bXpfnCheoDmv4nTCwlL4E"
    "j7aS2igzX4Ey4okETGCowZcIbqXpx0sR++miFiW4WkkP9FrkokR3WKKTJu13wIVoiObqDC6SS6iN1N4Bn5oFRugpd8RLYwKDpiJ6"
    "LjohpI+tOfiRtn8Ct0csqa3xKDxxLxobXN+nFEBIQm8sfeczIrfktnDJm5xJoa+9NUUj/s7N+sg2VFSUgxOSnJIzUqfmNVqQDrTx"
    "YDT5xEHxkMQ5seXu6eaVzFXjPDjPj+RFEHfpfIhAoEIe2lXY6rEKa/GkxYpLHWgL5FMKIGVAkrg1VUuAldRHYUQTD8gj/uxcjSWe"
    "qZ5bd01ArjTLaBD5hXZGJd6mXRse0JemONy8iXJgIZ4c+KUBYrkwqomOTUPoHA2zUmZJpk2jeJQMbqFEXiRhlqUOmlPgXejtsEZW"
    "8ApM7WUlf5MTMdiEQhjxYBwNGuBW0mql8d6g2wtrI8pAnF6Ez6PHtxG9gDG6RvkjwrLoRnoDk53CmykIZbYztJd5G4RekFPEPPQV"
    "lMf1vXKknfW9t/dkG/jDrd3NfG23XnWS63+bs33C8P5Ph5eVnpw3NpJl1DKZeh6NJEailGE+w1eSfFPgCJlwTlY0zQvcRHXvpjij"
    "jFR1E2WxpoKNtFuYnP0BrUz93gplbmRzdHJlYW0KZW5kb2JqCjYgMCBvYmoKPDwgL0xlbmd0aCAyMTIgL0ZpbHRlciAvRmxhdGVE"
    "ZWNvZGUgPj4Kc3RyZWFtCnicbY5NT8MwEETv+RVzLAhCY0UqHNPKfEilimAPRYiD62xIkOOtbCPRf0+oKBza6763MzOn7Oq2wA2o"
    "zWYKMzUFNVlRgpYjULj+AZPnlxXda3pYQK+rx3qpcYm6utNQZ6CPjM73bqH2comFeOs+Yy/+H/92TLTtZMUJfYTB1hnLnbiGA4xv"
    "YJ3phwgvqev9Oza8k/GaOkbDg/iYgkljan4ce2LHE7cc2FuOx/prod5Q5dBfZtg6zlEhyQ7h8IJWwoneg486cIwXUFNV/o3R9A27"
    "3l68CmVuZHN0cmVhbQplbmRvYmoKNyAwIG9iago8PCAvVHlwZSAvRm9udCAvU3VidHlwZSAvVHlwZTEgL0Jhc2VGb250IC9IZWx2"
    "ZXRpY2EgPj4KZW5kb2JqCjggMCBvYmoKPDwgL1R5cGUgL0ZvbnQgL1N1YnR5cGUgL1R5cGUxIC9CYXNlRm9udCAvSGVsdmV0aWNh"
    "LUJvbGQgPj4KZW5kb2JqCnhyZWYKMCA5CjAwMDAwMDAwMDAgNjU1MzUgZiAKMDAwMDAwMDAwOSAwMDAwMCBuIAowMDAwMDAwMDU4"
    "IDAwMDAwIG4gCjAwMDAwMDAxMjEgMDAwMDAgbiAKMDAwMDAwMDI1NyAwMDAwMCBuIAowMDAwMDAwMzkzIDAwMDAwIG4gCjAwMDAw"
    "MDEyMzcgMDAwMDAgbiAKMDAwMDAwMTUyMSAwMDAwMCBuIAowMDAwMDAxNTkxIDAwMDAwIG4gCnRyYWlsZXIKPDwgL1NpemUgOSAv"
    "Um9vdCAxIDAgUiA+PgpzdGFydHhyZWYKMTY2NgolJUVPRgo="
)

HERE = os.path.dirname(os.path.abspath(__file__))
dst = os.path.join(HERE, "minimal", "paper.pdf")
with open(dst, "wb") as fh:
    fh.write(base64.b64decode(PAPER_PDF_B64))
print(dst, os.path.getsize(dst), "bytes")
