#!/usr/bin/env python3
"""Minimal, dependency-free PPTX writer.

Emits native DrawingML shapes (text boxes, tables, pictures) and speaker notes,
so the deck stays fully editable.  Only the parts of ECMA-376 that the deck
uses are produced; every part is declared in [Content_Types].xml and wired
through OPC relationships.

Coordinates are in points (1 pt = 12700 EMU).
"""
from __future__ import annotations

import os
import zipfile
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

EMU = 12700
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

FONT_LATIN = "Arial"
FONT_EA = "Microsoft YaHei"


def _emu(v: float) -> int:
    return int(round(v * EMU))


def _x(s: str) -> str:
    return escape(s, {'"': "&quot;"})


def _run(text: str, sz: float = 14, bold: bool = False, italic: bool = False,
         color: str = "1F2937", baseline: int = 0, font: Optional[str] = None) -> str:
    b = ' b="1"' if bold else ' b="0"'
    i = ' i="1"' if italic else ""
    base = f' baseline="{baseline}"' if baseline else ""
    return (f'<a:r><a:rPr lang="zh-CN" altLang="en-US" sz="{int(round(sz * 100))}"{b}{i}{base} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f'<a:latin typeface="{_x(font or FONT_LATIN)}"/><a:ea typeface="{_x(FONT_EA)}"/>'
            f'</a:rPr><a:t>{_x(text)}</a:t></a:r>')


def _para(runs: List[tuple], align: str = "l", bullet: bool = False,
          space_before: float = 0, line_spacing: float = 1.0, indent: float = 0,
          bullet_char: str = "•") -> str:
    # Child order inside a:pPr is fixed by CT_TextParagraphProperties:
    # lnSpc, spcBef, spcAft, bullet*, tabLst, defRPr.
    attrs = f' algn="{align}"'
    if indent:
        attrs += f' marL="{_emu(indent)}" indent="{-_emu(indent)}"'
    inner = ""
    inner += f'<a:lnSpc><a:spcPct val="{int(line_spacing * 100000)}"/></a:lnSpc>'
    if space_before:
        inner += f'<a:spcBef><a:spcPts val="{int(space_before * 100)}"/></a:spcBef>'
    if bullet:
        inner += f'<a:buFont typeface="Arial"/><a:buChar char="{bullet_char}"/>'
    else:
        inner += "<a:buNone/>"
    body = "".join(_run(*r[:2], **(r[2] if len(r) > 2 else {})) for r in runs)
    return f"<a:p><a:pPr{attrs}>{inner}</a:pPr>{body}<a:endParaRPr lang=\"zh-CN\" sz=\"1200\"/></a:p>"


def textbox(x: float, y: float, w: float, h: float, paragraphs: List[str],
            anchor: str = "t", inset: float = 4, name: str = "TextBox") -> dict:
    return {"kind": "text", "x": x, "y": y, "w": w, "h": h, "paragraphs": paragraphs,
            "anchor": anchor, "inset": inset, "name": name}


def table(x: float, y: float, w: float, h: float, cols: List[float],
          rows: List[List[dict]], name: str = "Table", header_rows: int = 1) -> dict:
    return {"kind": "table", "x": x, "y": y, "w": w, "h": h, "cols": cols,
            "rows": rows, "name": name, "header_rows": header_rows}


def picture(x: float, y: float, w: float, h: float, path: str, name: str = "Picture") -> dict:
    return {"kind": "image", "x": x, "y": y, "w": w, "h": h, "path": path, "name": name}


def rect(x: float, y: float, w: float, h: float, fill: str = "1F7A8C",
         name: str = "Rect", line: Optional[str] = None) -> dict:
    return {"kind": "rect", "x": x, "y": y, "w": w, "h": h, "fill": fill,
            "line": line, "name": name}


class Slide:
    def __init__(self) -> None:
        self.shapes: List[dict] = []
        self.notes: List[str] = []

    def add(self, shape: dict) -> None:
        self.shapes.append(shape)


class Deck:
    def __init__(self, width: float = 960, height: float = 540) -> None:
        self.width = width
        self.height = height
        self.slides: List[Slide] = []
        self.include_notes = True

    def add_slide(self) -> Slide:
        s = Slide()
        self.slides.append(s)
        return s

    # ------------------------------------------------------------------
    def save(self, path: str) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        images: List[str] = []
        for s in self.slides:
            for sh in s.shapes:
                if sh["kind"] == "image":
                    images.append(sh["path"])
        uniq = list(dict.fromkeys(images))
        img_part = {p: f"image{i + 1}{os.path.splitext(p)[1].lower() or '.png'}"
                    for i, p in enumerate(uniq)}

        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", self._content_types(len(self.slides), uniq))
            z.writestr("_rels/.rels", self._root_rels())
            z.writestr("docProps/core.xml", self._core())
            z.writestr("docProps/app.xml", self._app())
            z.writestr("ppt/presentation.xml", self._presentation())
            z.writestr("ppt/_rels/presentation.xml.rels", self._presentation_rels())
            z.writestr("ppt/slideMasters/slideMaster1.xml", self._master())
            z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", self._master_rels())
            z.writestr("ppt/slideLayouts/slideLayout1.xml", self._layout())
            z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", self._layout_rels())
            z.writestr("ppt/theme/theme1.xml", self._theme())
            z.writestr("ppt/presProps.xml", self._pres_props())
            z.writestr("ppt/viewProps.xml", self._view_props())
            z.writestr("ppt/tableStyles.xml", self._table_styles())
            if self.include_notes:
                z.writestr("ppt/notesMasters/notesMaster1.xml", self._notes_master())
                z.writestr("ppt/notesMasters/_rels/notesMaster1.xml.rels", self._notes_master_rels())
            for i, s in enumerate(self.slides, 1):
                z.writestr(f"ppt/slides/slide{i}.xml", self._slide(s, i, img_part))
                z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels",
                           self._slide_rels(s, i, img_part))
                if self.include_notes:
                    z.writestr(f"ppt/notesSlides/notesSlide{i}.xml", self._notes_slide(s, i))
                    z.writestr(f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels", self._notes_rels(i))
            for p in uniq:
                with open(p, "rb") as fh:
                    z.writestr("ppt/media/" + img_part[p], fh.read())
        return path

    # ------------------------------------------------------------------
    def _content_types(self, n: int, images: List[str]) -> str:
        exts = {os.path.splitext(p)[1].lower().lstrip(".") for p in images}
        defaults = ['<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
                    '<Default Extension="xml" ContentType="application/xml"/>']
        for e in sorted(exts):
            mime = "image/png" if e == "png" else "image/jpeg" if e in ("jpg", "jpeg") else "application/octet-stream"
            defaults.append(f'<Default Extension="{e}" ContentType="{mime}"/>')
        over = [
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
            '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
            '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>',
            '<Override PartName="/ppt/viewProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"/>',
            '<Override PartName="/ppt/tableStyles.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"/>',
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
            '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>',
        ]
        if self.include_notes:
            over.append('<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>')
        for i in range(1, n + 1):
            over.append(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
            if self.include_notes:
                over.append(f'<Override PartName="/ppt/notesSlides/notesSlide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>')
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                + "".join(defaults) + "".join(over) + "</Types>")

    def _root_rels(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
                "</Relationships>")

    def _core(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                '<dc:title>paper2deck</dc:title><dc:creator>paper2deck</dc:creator>'
                '<cp:lastModifiedBy>paper2deck</cp:lastModifiedBy></cp:coreProperties>')

    def _app(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
                'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
                '<Application>paper2deck</Application></Properties>')

    def _presentation(self) -> str:
        ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{2 + i}"/>'
                      for i in range(1, len(self.slides) + 1))
        notes = ('<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst>'
                 if self.include_notes else "")
        notes_sz = '<p:notesSz cx="6858000" cy="9144000"/>'
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
                '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                + notes +
                f'<p:sldIdLst>{ids}</p:sldIdLst>'
                f'<p:sldSz cx="{_emu(self.width)}" cy="{_emu(self.height)}" type="screen16x9"/>'
                + notes_sz +
                '<p:defaultTextStyle><a:defPPr><a:defRPr lang="zh-CN"/></a:defPPr></p:defaultTextStyle>'
                "</p:presentation>")

    def _presentation_rels(self) -> str:
        rels = ['<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
        if self.include_notes:
            rels.append('<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster" Target="notesMasters/notesMaster1.xml"/>')
        for i in range(1, len(self.slides) + 1):
            rels.append(f'<Relationship Id="rId{2 + i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>')
        base = 2 + len(self.slides)
        rels.append(f'<Relationship Id="rId{base + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>')
        rels.append(f'<Relationship Id="rId{base + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/presProps" Target="presProps.xml"/>')
        rels.append(f'<Relationship Id="rId{base + 3}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/viewProps" Target="viewProps.xml"/>')
        rels.append(f'<Relationship Id="rId{base + 4}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/tableStyles" Target="tableStyles.xml"/>')
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                + "".join(rels) + "</Relationships>")

    def _pres_props(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:presentationPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>')

    def _view_props(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:viewPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
                '<p:normalViewPr><p:restoredLeft sz="15620"/><p:restoredTop sz="94660"/></p:normalViewPr>'
                '<p:gridSpacing cx="72008" cy="72008"/></p:viewPr>')

    def _table_styles(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<a:tblStyleLst xmlns:a="{NS_A}" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>')

    def _master(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:sldMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
                '<p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
                '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title Placeholder 1"/>'
                '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                '<p:spPr><a:xfrm><a:off x="457200" y="274638"/><a:ext cx="8229600" cy="1143000"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
                '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp>'
                '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Text Placeholder 2"/>'
                '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
                '<p:spPr><a:xfrm><a:off x="457200" y="1600200"/><a:ext cx="8229600" cy="4525963"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
                '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp>'
                "</p:spTree></p:cSld>"
                '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
                'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" '
                'hlink="hlink" folHlink="folHlink"/>'
                '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
                '<p:txStyles>'
                '<p:titleStyle><a:lvl1pPr algn="l"><a:defRPr sz="3200" b="1"/></a:lvl1pPr></p:titleStyle>'
                '<p:bodyStyle><a:lvl1pPr marL="0" indent="0"><a:defRPr sz="1800"/></a:lvl1pPr></p:bodyStyle>'
                '<p:otherStyle><a:defPPr><a:defRPr lang="zh-CN"/></a:defPPr></p:otherStyle>'
                '</p:txStyles>'
                "</p:sldMaster>")

    def _master_rels(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
                "</Relationships>")

    def _layout(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:sldLayout xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" type="blank" preserve="1">'
                '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
                '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
                '<a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm>'
                "</p:grpSpPr></p:spTree></p:cSld>"
                '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')

    def _layout_rels(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
                "</Relationships>")

    def _theme(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="paper2deck">'
                '<a:themeElements><a:clrScheme name="paper2deck">'
                '<a:dk1><a:srgbClr val="1F2937"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
                '<a:dk2><a:srgbClr val="111827"/></a:dk2><a:lt2><a:srgbClr val="F3F4F6"/></a:lt2>'
                '<a:accent1><a:srgbClr val="1D4ED8"/></a:accent1><a:accent2><a:srgbClr val="B45309"/></a:accent2>'
                '<a:accent3><a:srgbClr val="047857"/></a:accent3><a:accent4><a:srgbClr val="7C3AED"/></a:accent4>'
                '<a:accent5><a:srgbClr val="BE123C"/></a:accent5><a:accent6><a:srgbClr val="0F766E"/></a:accent6>'
                '<a:hlink><a:srgbClr val="1D4ED8"/></a:hlink><a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink>'
                "</a:clrScheme>"
                '<a:fontScheme name="paper2deck"><a:majorFont><a:latin typeface="Arial"/>'
                '<a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:majorFont>'
                '<a:minorFont><a:latin typeface="Arial"/><a:ea typeface="Microsoft YaHei"/>'
                '<a:cs typeface=""/></a:minorFont></a:fontScheme>'
                '<a:fmtScheme name="paper2deck">'
                '<a:fillStyleLst>'
                '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
                '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
                '<a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"/></a:gs>'
                '<a:gs pos="100000"><a:schemeClr val="phClr"/></a:gs></a:gsLst>'
                '<a:lin ang="5400000" scaled="0"/></a:gradFill>'
                "</a:fillStyleLst>"
                '<a:lnStyleLst>'
                '<a:ln w="6350" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>'
                '<a:ln w="12700" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>'
                '<a:ln w="19050" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>'
                "</a:lnStyleLst>"
                '<a:effectStyleLst>'
                '<a:effectStyle><a:effectLst/></a:effectStyle>'
                '<a:effectStyle><a:effectLst/></a:effectStyle>'
                '<a:effectStyle><a:effectLst/></a:effectStyle>'
                "</a:effectStyleLst>"
                '<a:bgFillStyleLst>'
                '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
                '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
                '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
                "</a:bgFillStyleLst>"
                "</a:fmtScheme></a:themeElements></a:theme>")

    def _notes_master(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:notesMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
                '<p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
                '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
                '</p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder"/>'
                '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" sz="quarter" idx="1"/></p:nvPr></p:nvSpPr>'
                '<p:spPr><a:xfrm><a:off x="685800" y="4343400"/><a:ext cx="5486400" cy="4114800"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
                '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp>'
                "</p:spTree></p:cSld>"
                '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
                'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
                "</p:notesMaster>")

    def _notes_master_rels(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
                "</Relationships>")

    # ------------------------------------------------------------------
    def _slide(self, s: Slide, idx: int, img_part: Dict[str, str]) -> str:
        parts = [f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">',
                 '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
                 '<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>'
                 '<a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/>'
                 '<a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>']
        sid = 2
        rid = 3
        for sh in s.shapes:
            if sh["kind"] == "text":
                parts.append(self._shape_text(sh, sid))
            elif sh["kind"] == "table":
                parts.append(self._shape_table(sh, sid))
            elif sh["kind"] == "image":
                sh["_rid"] = f"rId{rid}"
                parts.append(self._shape_image(sh, sid))
                rid += 1
            elif sh["kind"] == "rect":
                parts.append(self._shape_rect(sh, sid))
            sid += 1
        parts.append("</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")
        return "".join(parts)

    def _shape_text(self, sh: dict, sid: int) -> str:
        ins = _emu(sh.get("inset", 4))
        return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{_x(sh.get("name", "TextBox"))}"/>'
                '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
                f'<p:spPr><a:xfrm><a:off x="{_emu(sh["x"])}" y="{_emu(sh["y"])}"/>'
                f'<a:ext cx="{_emu(sh["w"])}" cy="{_emu(sh["h"])}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
                '<a:ln><a:noFill/></a:ln></p:spPr>'
                f'<p:txBody><a:bodyPr wrap="square" lIns="{ins}" tIns="{ins}" rIns="{ins}" bIns="{ins}" '
                f'anchor="{sh.get("anchor", "t")}"><a:normAutofit/></a:bodyPr><a:lstStyle/>'
                + "".join(sh["paragraphs"]) + "</p:txBody></p:sp>")

    def _shape_rect(self, sh: dict, sid: int) -> str:
        line = sh.get("line")
        ln = (f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{line}"/></a:solidFill></a:ln>'
              if line else '<a:ln><a:noFill/></a:ln>')
        return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{_x(sh.get("name", "Rect"))}"/>'
                '<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                f'<p:spPr><a:xfrm><a:off x="{_emu(sh["x"])}" y="{_emu(sh["y"])}"/>'
                f'<a:ext cx="{_emu(sh["w"])}" cy="{_emu(sh["h"])}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                f'<a:solidFill><a:srgbClr val="{sh.get("fill", "1F7A8C")}"/></a:solidFill>{ln}</p:spPr>'
                '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp>')

    def _shape_table(self, sh: dict, sid: int) -> str:
        cols = sh["cols"]
        total = sum(cols) or 1
        widths = [int(round(sh["w"] * c / total)) for c in cols]
        n_rows = len(sh["rows"])
        row_h = sh["h"] / max(n_rows, 1)
        out = [f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="{_x(sh.get("name", "Table"))}"/>'
               '<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/>'
               '</p:nvGraphicFramePr>'
               f'<p:xfrm><a:off x="{_emu(sh["x"])}" y="{_emu(sh["y"])}"/>'
               f'<a:ext cx="{_emu(sh["w"])}" cy="{_emu(sh["h"])}"/></p:xfrm>'
               '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
               '<a:tbl><a:tblPr firstRow="1" bandRow="1"><a:tableStyleId>'
               '{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}</a:tableStyleId></a:tblPr><a:tblGrid>']
        out += [f'<a:gridCol w="{_emu(w)}"/>' for w in widths]
        out.append("</a:tblGrid>")
        header_rows = sh.get("header_rows", 1)
        for ri, row in enumerate(sh["rows"]):
            out.append(f'<a:tr h="{_emu(row_h)}">')
            for ci, cell in enumerate(row):
                span = int(cell.get("span", 1))
                merge = cell.get("merge", False)
                attrs = f' gridSpan="{span}"' if span > 1 else ""
                if merge:
                    attrs += ' hMerge="1"'
                header = ri < header_rows
                fill = cell.get("fill") or ("1E3A8A" if header else "FFFFFF")
                color = cell.get("color") or ("FFFFFF" if header else "1F2937")
                size = cell.get("size", 11)
                bold = header or cell.get("bold", False)
                align = cell.get("align", "l")
                body = cell.get("text", "")
                out.append(f'<a:tc{attrs}><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="{align}"/>'
                           + _run(body, size, bold, color=color)
                           + "</a:p></a:txBody>"
                           f'<a:tcPr marL="{_emu(4)}" marR="{_emu(4)}" marT="{_emu(2)}" marB="{_emu(2)}" anchor="ctr">'
                           '<a:lnL w="6350"><a:solidFill><a:srgbClr val="D1D5DB"/></a:solidFill></a:lnL>'
                           '<a:lnR w="6350"><a:solidFill><a:srgbClr val="D1D5DB"/></a:solidFill></a:lnR>'
                           '<a:lnT w="6350"><a:solidFill><a:srgbClr val="D1D5DB"/></a:solidFill></a:lnT>'
                           '<a:lnB w="6350"><a:solidFill><a:srgbClr val="D1D5DB"/></a:solidFill></a:lnB>'
                           f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill></a:tcPr></a:tc>')
            out.append("</a:tr>")
        out.append("</a:tbl></a:graphicData></a:graphic></p:graphicFrame>")
        return "".join(out)

    def _shape_image(self, sh: dict, sid: int) -> str:
        rel = sh.get("_rid", "rId3")
        if os.environ.get("P2D_IMAGE_AS_FILL") == "1":
            return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{_x(sh.get("name", "Picture"))}"/>'
                    '<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                    f'<p:spPr><a:xfrm><a:off x="{_emu(sh["x"])}" y="{_emu(sh["y"])}"/>'
                    f'<a:ext cx="{_emu(sh["w"])}" cy="{_emu(sh["h"])}"/></a:xfrm>'
                    '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                    f'<a:blipFill><a:blip r:embed="{rel}"/><a:stretch><a:fillRect/></a:stretch></a:blipFill>'
                    '<a:ln><a:noFill/></a:ln></p:spPr></p:sp>')
        return (f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="{_x(sh.get("name", "Picture"))}"/>'
                '<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
                f'<p:blipFill><a:blip r:embed="{rel}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
                f'<p:spPr><a:xfrm><a:off x="{_emu(sh["x"])}" y="{_emu(sh["y"])}"/>'
                f'<a:ext cx="{_emu(sh["w"])}" cy="{_emu(sh["h"])}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
                '<p:style><a:lnRef idx="1"><a:schemeClr val="accent1"/></a:lnRef>'
                '<a:fillRef idx="0"><a:schemeClr val="accent1"/></a:fillRef>'
                '<a:effectRef idx="0"><a:schemeClr val="accent1"/></a:effectRef>'
                '<a:fontRef idx="minor"><a:schemeClr val="lt1"/></a:fontRef></p:style>'
                '</p:pic>')

    def _slide_rels(self, s: Slide, idx: int, img_part: Dict[str, str]) -> str:
        layout = getattr(self, "layout_target", "slideLayout1.xml")
        rels = [f'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/{layout}"/>']
        rid = 3
        for sh in s.shapes:
            if sh["kind"] != "image":
                continue
            rels.append(f'<Relationship Id="rId{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{img_part[sh["path"]]}"/>')
            rid += 1
        if self.include_notes:
            rels.append(f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide{idx}.xml"/>')
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                + "".join(rels) + "</Relationships>")
    def _notes_slide(self, s: Slide, idx: int) -> str:
        paras = "".join(_para([(t, 12, {"color": "1F2937"})]) for t in (s.notes or [""]))
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:notes xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:cSld><p:spTree>'
                '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder"/>'
                '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
                '<p:nvPr><p:ph type="body" idx="3" sz="quarter"/></p:nvPr></p:nvSpPr><p:spPr/>'
                f'<p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>'
                "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>")

    def _notes_rels(self, idx: int) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster" Target="../notesMasters/notesMaster1.xml"/>'
                f'<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="../slides/slide{idx}.xml"/>'
                "</Relationships>")


class TemplateDeck(Deck):
    """Deck writer that reuses a known-good .pptx for masters, layouts and theme.

    Only the presentation part, slides, notes and [Content_Types].xml are
    regenerated; every other part is copied byte-for-byte from the template.
    This keeps the package inside the subset PowerPoint accepts while still
    producing native, editable shapes.
    """

    def __init__(self, template_path: str, width: float = 960, height: float = 540) -> None:
        super().__init__(width, height)
        self.template_path = template_path
        self.layout_target = "slideLayout7.xml"

    def _template_content_types(self, n: int) -> str:
        import re
        with zipfile.ZipFile(self.template_path) as z:
            raw = z.read("[Content_Types].xml").decode("utf-8")
        raw = re.sub(r'<Override PartName="/ppt/(?:notes)?[sS]lides/[^"]+"[^>]*/>', "", raw)
        extra = []
        for i in range(1, n + 1):
            extra.append(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
            if self.include_notes:
                extra.append(f'<Override PartName="/ppt/notesSlides/notesSlide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>')
        return raw.replace("</Types>", "".join(extra) + "</Types>")

    def save(self, path: str) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        images: List[str] = []
        for s in self.slides:
            for sh in s.shapes:
                if sh["kind"] == "image":
                    images.append(sh["path"])
        uniq = list(dict.fromkeys(images))
        img_part = {p: f"image{i + 1}{os.path.splitext(p)[1].lower() or '.png'}"
                    for i, p in enumerate(uniq)}
        skip_prefixes = ("ppt/slides/", "ppt/notesSlides/")
        skip_exact = {"[Content_Types].xml", "ppt/presentation.xml",
                      "ppt/_rels/presentation.xml.rels"}
        with zipfile.ZipFile(self.template_path) as zt, \
                zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zw:
            for item in zt.infolist():
                name = item.filename
                if name in skip_exact or name.startswith(skip_prefixes):
                    continue
                zw.writestr(item, zt.read(name))
            zw.writestr("[Content_Types].xml", self._template_content_types(len(self.slides)))
            zw.writestr("ppt/presentation.xml", self._presentation())
            zw.writestr("ppt/_rels/presentation.xml.rels", self._presentation_rels())
            for i, s in enumerate(self.slides, 1):
                zw.writestr(f"ppt/slides/slide{i}.xml", self._slide(s, i, img_part))
                zw.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", self._slide_rels(s, i, img_part))
                if self.include_notes:
                    zw.writestr(f"ppt/notesSlides/notesSlide{i}.xml", self._notes_slide(s, i))
                    zw.writestr(f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels", self._notes_rels(i))
            for p in uniq:
                with open(p, "rb") as fh:
                    zw.writestr("ppt/media/" + img_part[p], fh.read())
        return path



