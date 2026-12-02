#!/usr/bin/env python3
"""Decode the synthetic example PDF that is embedded below as base64.

The skill ships only .py/.md/.json/.csv text, so the demo PDF lives in this module.
"""
import base64
import os

PAPER_PDF_B64 = (
    "JVBERi0xLjQKMSAwIG9iago8PCAvVHlwZSAvQ2F0YWxvZyAvUGFnZXMgMiAwIFIgPj4KZW5kb2JqCjIgMCBvYmoKPDwgL1R5cGUg"
    "L1BhZ2VzIC9LaWRzIFszIDAgUiA0IDAgUl0gL0NvdW50IDIgPj4KZW5kb2JqCjMgMCBvYmoKPDwgL1R5cGUgL1BhZ2UgL1BhcmVu"
    "dCAyIDAgUiAvTWVkaWFCb3ggWzAgMCA2MTIgNzkyXSAvUmVzb3VyY2VzIDw8IC9Gb250IDw8IC9GMSA3IDAgUiAvRjIgOCAwIFIg"
    "Pj4gPj4gL0NvbnRlbnRzIDUgMCBSID4+CmVuZG9iago0IDAgb2JqCjw8IC9UeXBlIC9QYWdlIC9QYXJlbnQgMiAwIFIgL01lZGlh"
    "Qm94IFswIDAgNjEyIDc5Ml0gL1Jlc291cmNlcyA8PCAvRm9udCA8PCAvRjEgNyAwIFIgL0YyIDggMCBSID4+ID4+IC9Db250ZW50"
    "cyA2IDAgUiA+PgplbmRvYmoKNSAwIG9iago8PCAvTGVuZ3RoIDc2MSAvRmlsdGVyIC9GbGF0ZURlY29kZSA+PgpzdHJlYW0KeJyN"
    "VMFy0zAUvOcr9sJQmBCS0KG0N7d1h8y0SScxAxxl+yUWsSUjyU3D1/Mkp0mLw0x9si1p9+1q37tMeh9vRjhHsuydjXE2HiLJe6NT"
    "JLe8MMYXv3Cy+DlNvsbJ5Arxj+ju/jbGB0xnCSLM4+gW99F9POdfN7M5JtMknt9EVzGu47vZdJHMo2Qym75D8quXvA+Yo88BdKod"
    "TcldMMpiq1xBTma4FzUZLLXBwpkmc42hHHMSuVQr+BP2gDTCaBiQogHiR1HVJUGoHJcDLMLX861B4clEWSdd4wh6iWuqNH8b4aRW"
    "/T3ENyUfyFjptt3zL2SMW/LUQ2Suu/k7wbom32LD2gqWZQ+SzE6S8pKQCYU1UQ2B2hvw1kJvFCxlvjRok/NpltblqMXKi84KbewA"
    "M8UIdm9mSrxQCbP2arncgG37O9K0kaVDusXuIrimTLPyLsn5+I1HWNMWWSlkZbGRrsBz7j4npdZSOQuRMgrXsSyFg20qLmCLVFgq"
    "paLBqzwdYaKc0XkT9HePzF+4p5eOFEptCSz8pYNPjl/8W1AlH/moIduUrtXTpUlFtl4Z3XCmfK5yo2u7o2DlfKuGQCIrWlewERaV"
    "yGmApJAWuc6aipQDv+/vpEvikelRWq5Cq3ILp2ELvQk87CeZpcheadsYUV0bzRUdDyOtQj17k/zlF62VNihcal628g/1/SaFpSxL"
    "roo4oCZH6ExJZeuGz2uXhjhAWzyIsuEIMCj4O+UGq5idxaiM2uxIlrvLDwMLI1ZG1Pw7HyBiTtMoi6a90C5JlIsKumZULtW0gAIl"
    "CaN8KrihQ38PB8PhKMwSnmpU66ywr/PxE88CFiu9W/aoleQVBhrlDx1arm2xQTuqjrWYj4vvpzYyoeHYhuOxGKJRvC7Z9By/Gw/Z"
    "h1gJyVMLZ6dv9seDyNd3XCJSnnOji2dz92U5XH9TpSwEwvgUPvi7ywOLDw+1k/II8h0POp3j2XP1X4WXuwIPe89Ou7uenDs85+On"
    "XXHyF+u2DsEKZW5kc3RyZWFtCmVuZG9iago2IDAgb2JqCjw8IC9MZW5ndGggMzI0IC9GaWx0ZXIgL0ZsYXRlRGVjb2RlID4+CnN0"
    "cmVhbQp4nI2QwU7DMBBE7/2KORYEoYmKCtxCSQGpVBH4AEIcts6mMXLsKHYK/XucUuDQHrjuzu6bmWsxOJvFuIQoB5MEk2QEUQzi"
    "McQ8LBJc9Ivh08tC3GXiforsOX3I5xlOkae3GZIjiPeBON5q42QrHmOuauXJK2vc334HGYqKwWvS3VYA5eA2xlfslQSZAq4mra/6"
    "Z8qs2Xgu0FDDrcOH8hWkZjKomAplVi5CeLfPkHbNLa0YpquX/WlhYayHb8m4klt4i5ZJ7z6ffIMlGRNo+c3MgVqG7TxsGea24Wgf"
    "ciD6OabWSN25kGz/YGE9L9j3kQmNJsmV1UVw09OlJlW73mUVgmHJGxumoRcUXIcig/W+r//5eOQQko3kA/2/xm9II2SfVDeaI6Sh"
    "jE1oY3eB0rYHsD965C27UFgySsa/XjLxBQGArcgKZW5kc3RyZWFtCmVuZG9iago3IDAgb2JqCjw8IC9UeXBlIC9Gb250IC9TdWJ0"
    "eXBlIC9UeXBlMSAvQmFzZUZvbnQgL0hlbHZldGljYSA+PgplbmRvYmoKOCAwIG9iago8PCAvVHlwZSAvRm9udCAvU3VidHlwZSAv"
    "VHlwZTEgL0Jhc2VGb250IC9IZWx2ZXRpY2EtQm9sZCA+PgplbmRvYmoKeHJlZgowIDkKMDAwMDAwMDAwMCA2NTUzNSBmIAowMDAw"
    "MDAwMDA5IDAwMDAwIG4gCjAwMDAwMDAwNTggMDAwMDAgbiAKMDAwMDAwMDEyMSAwMDAwMCBuIAowMDAwMDAwMjU3IDAwMDAwIG4g"
    "CjAwMDAwMDAzOTMgMDAwMDAgbiAKMDAwMDAwMTIyNiAwMDAwMCBuIAowMDAwMDAxNjIyIDAwMDAwIG4gCjAwMDAwMDE2OTIgMDAw"
    "MDAgbiAKdHJhaWxlcgo8PCAvU2l6ZSA5IC9Sb290IDEgMCBSID4+CnN0YXJ0eHJlZgoxNzY3CiUlRU9GCg=="
)

HERE = os.path.dirname(os.path.abspath(__file__))
dst = os.path.join(HERE, "minimal", "paper.pdf")
with open(dst, "wb") as fh:
    fh.write(base64.b64decode(PAPER_PDF_B64))
print(dst, os.path.getsize(dst), "bytes")
