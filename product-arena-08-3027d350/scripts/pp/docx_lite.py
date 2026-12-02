"""Dependency-free DOCX writer for bilingual documents.

Produces a minimal OOXML package that Word/WPS open and edit natively: real
paragraph styles, a table grid, and per-run fonts with an East Asian face so
Chinese text keeps its intended typeface.  No external library is required.
"""
from __future__ import annotations

import os
import zipfile
from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')

STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {ns}>
  <w:docDefaults>
    <w:rPrDefault><w:rPr>
      <w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="SimSun"/>
      <w:sz w:val="22"/><w:szCs w:val="22"/>
    </w:rPr></w:rPrDefault>
    <w:pPrDefault><w:pPr><w:spacing w:after="90" w:line="300" w:lineRule="auto"/></w:pPr></w:pPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/><w:qFormat/>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Title">
    <w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:pPr><w:jc w:val="left"/><w:spacing w:before="240" w:after="120"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="40"/><w:szCs w:val="40"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:pPr><w:keepNext/><w:spacing w:before="280" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="30"/><w:szCs w:val="30"/><w:color w:val="1F3A5F"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading2">
    <w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:pPr><w:keepNext/><w:spacing w:before="200" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="25"/><w:szCs w:val="25"/><w:color w:val="2E5A88"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Source">
    <w:name w:val="Source"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:pPr><w:shd w:val="clear" w:color="auto" w:fill="F5F6F8"/><w:spacing w:after="40"/></w:pPr>
    <w:rPr><w:color w:val="4A4A4A"/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Target">
    <w:name w:val="Target"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:pPr><w:spacing w:after="120"/></w:pPr>
    <w:rPr><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Meta">
    <w:name w:val="Meta"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
    <w:pPr><w:spacing w:before="120" w:after="20"/></w:pPr>
    <w:rPr><w:color w:val="6B7A8F"/><w:sz w:val="17"/><w:szCs w:val="17"/></w:rPr>
  </w:style>
  <w:style w:type="table" w:styleId="TableGrid">
    <w:name w:val="Table Grid"/>
    <w:tblPr><w:tblBorders>
      <w:top w:val="single" w:sz="4" w:color="C9D2DE"/><w:left w:val="single" w:sz="4" w:color="C9D2DE"/>
      <w:bottom w:val="single" w:sz="4" w:color="C9D2DE"/><w:right w:val="single" w:sz="4" w:color="C9D2DE"/>
      <w:insideH w:val="single" w:sz="4" w:color="C9D2DE"/><w:insideV w:val="single" w:sz="4" w:color="C9D2DE"/>
    </w:tblBorders></w:tblPr>
  </w:style>
</w:styles>
""".replace("{ns}", NS)


def _run(text: str, bold: bool = False, italic: bool = False, color: Optional[str] = None,
         size: Optional[int] = None, east: str = "SimSun") -> str:
    props = [f'<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="{east}"/>']
    if bold:
        props.append("<w:b/>")
    if italic:
        props.append("<w:i/>")
    if color:
        props.append(f'<w:color w:val="{color}"/>')
    if size:
        props.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    return ('<w:r><w:rPr>' + "".join(props) + '</w:rPr><w:t xml:space="preserve">'
            + escape(text) + "</w:t></w:r>")


class Docx:
    def __init__(self) -> None:
        self.body: List[str] = []
        self._first_section = True

    def para(self, text: str = "", style: str = "Normal", **run_kw) -> None:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        runs = _run(text, **run_kw) if text else ""
        self.body.append(f"<w:p>{ppr}{runs}</w:p>")

    def heading(self, text: str, level: int = 1) -> None:
        self.para(text, "Heading1" if level <= 1 else "Heading2", bold=True,
                  color="1F3A5F" if level <= 1 else "2E5A88",
                  size=60 if level <= 1 else 50)

    def page_break(self) -> None:
        self.body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')

    def table(self, rows: Sequence[Sequence[str]], widths: Optional[Sequence[int]] = None,
              header: bool = True) -> None:
        if not rows:
            return
        ncols = max(len(r) for r in rows)
        widths = list(widths) if widths else [int(9000 / max(1, ncols))] * ncols
        grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths[:ncols])
        border = ('<w:tblBorders>'
                  + "".join(f'<w:{side} w:val="single" w:sz="4" w:color="C9D2DE"/>'
                            for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
                  + "</w:tblBorders>")
        parts = [f'<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/>{border}</w:tblPr>',
                 f"<w:tblGrid>{grid}</w:tblGrid>"]
        for ri, row in enumerate(rows):
            cells = []
            for ci in range(ncols):
                text = str(row[ci]) if ci < len(row) else ""
                shade = '<w:shd w:val="clear" w:color="auto" w:fill="EDF1F6"/>' if (header and ri == 0) else ""
                runs = _run(text, bold=(header and ri == 0), size=18)
                cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{widths[ci]}" w:type="dxa"/>{shade}</w:tcPr>'
                             f'<w:p><w:pPr><w:pStyle w:val="Normal"/><w:spacing w:after="0"/></w:pPr>{runs}</w:p></w:tc>')
            parts.append(f'<w:tr>{"".join(cells)}</w:tr>')
        parts.append("</w:tbl>")
        self.body.append("".join(parts))

    def save(self, path: str) -> str:
        sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
                'w:header="851" w:footer="992" w:gutter="0"/></w:sectPr>')
        document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    f'<w:document {NS}><w:body>' + "".join(self.body) + sect + "</w:body></w:document>")
        content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""
        rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""
        doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""
        core = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
  <dc:title>Bilingual translation</dc:title><dc:creator>paper-translate</dc:creator>
</cp:coreProperties>"""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", content_types)
            z.writestr("_rels/.rels", rels)
            z.writestr("word/document.xml", document)
            z.writestr("word/styles.xml", STYLES)
            z.writestr("word/_rels/document.xml.rels", doc_rels)
            z.writestr("docProps/core.xml", core)
        return path
