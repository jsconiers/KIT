"""kit_pptx: write a short PowerPoint deck (title slides and bullet slides) with the Python standard library.

  deck = Deck(template=None)       a plain 16:9 design, or the layouts, master, and theme of a .pptx or .potx you
                                   give (its own slides are left out), so the deck is on the team's template
  deck.title(title, subtitle="")
  deck.bullets(title, items)       items: text, or (level, text) with level 0 to 2
  deck.save(path)                  a .pptx; returns the path

Used by kit-pdfdiff --deck and kit-inplace diff --deck (1.8.15). It writes only the file it's given. Text that
doesn't fit is clipped by the caller; slides are never more than BULLETS_MAX bullets.
"""
import datetime as dt
import os
import pathlib
import re
import zipfile
from xml.sax.saxutils import escape

NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
CT_PRES = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
CT_TEMPLATE = "application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"
NSDECL = f'xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"'
BULLETS_MAX = 7
W, H = 12192000, 6858000


def _x(s):
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s or "")), {'"': "&quot;"})


def _runs(text, size=None):
    sz = f' sz="{size}"' if size else ""
    return f'<a:r><a:rPr lang="en-US"{sz} dirty="0"/><a:t>{_x(text)}</a:t></a:r>'


def _para(text, level=0, size=None):
    ppr = f'<a:pPr lvl="{level}"/>' if level else ""
    return f"<a:p>{ppr}{_runs(text, size)}</a:p>"


def _sp(sid, name, ph, paras, autofit=False):
    body = "".join(paras) or '<a:p><a:endParaRPr lang="en-US" dirty="0"/></a:p>'
    fit = "<a:normAutofit/>" if autofit else ""
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{_x(name)}"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            f"<p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr>{fit}</a:bodyPr><a:lstStyle/>{body}"
            f"</p:txBody></p:sp>")


GRP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm>'
       '<a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def _ph(kind, idx):
    t = f' type="{kind}"' if kind else ""
    i = f' idx="{idx}"' if idx not in (None, "") else ""
    return f"<p:ph{t}{i}/>"


def slide_xml(title_ph, body_ph, title, items, title_size=None):
    shapes = [_sp(2, "Title 1", _ph(*title_ph), [_para(title, size=title_size)])]
    if body_ph is not None:
        paras = []
        for it in items[:BULLETS_MAX]:
            lvl, text = it if isinstance(it, tuple) else (0, it)
            paras.append(_para(text, min(max(int(lvl), 0), 2)))
        shapes.append(_sp(3, "Content 2", _ph(*body_ph), paras, autofit=True))
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:sld {NSDECL}><p:cSld><p:spTree>{GRP}'
            f'{"".join(shapes)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def slide_rels(layout_target):
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{NS_PKG}">'
            f'<Relationship Id="rId1" Type="{RT}/slideLayout" Target="{layout_target}"/></Relationships>')


# ---------------------------------------------------------------- the plain design
THEME = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="{NS_A}" name="Kit"><a:themeElements><a:clrScheme name="Kit"><a:dk1><a:srgbClr val="1B1B1B"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F3864"/></a:dk2><a:lt2><a:srgbClr val="EEF2F7"/></a:lt2><a:accent1><a:srgbClr val="1F5FAD"/></a:accent1><a:accent2><a:srgbClr val="2E7D32"/></a:accent2><a:accent3><a:srgbClr val="C62828"/></a:accent3><a:accent4><a:srgbClr val="8A5300"/></a:accent4><a:accent5><a:srgbClr val="5B6B7C"/></a:accent5><a:accent6><a:srgbClr val="00897B"/></a:accent6><a:hlink><a:srgbClr val="1F5FAD"/></a:hlink><a:folHlink><a:srgbClr val="6A3D9A"/></a:folHlink></a:clrScheme><a:fontScheme name="Kit"><a:majorFont><a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="Kit"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme></a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>'''


def _lvl(n, mar, ind, sz, bullet=True, algn="l", color="tx1", font="+mn-lt"):
    bu = ('<a:buFont typeface="Arial"/><a:buChar char="&#8226;"/>' if bullet else "<a:buNone/>")
    return (f'<a:lvl{n}pPr marL="{mar}" indent="{ind}" algn="{algn}" defTabSz="914400" rtl="0" eaLnBrk="1" '
            f'latinLnBrk="0" hangingPunct="1"><a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPts '
            f'val="600"/></a:spcBef>{bu}<a:defRPr sz="{sz}" kern="1200"><a:solidFill><a:schemeClr val="{color}"/>'
            f'</a:solidFill><a:latin typeface="{font}"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr>'
            f"</a:lvl{n}pPr>")


MASTER = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:sldMaster {NSDECL}><p:cSld><p:bg><p:bgRef '
          f'idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg><p:spTree>{GRP}'
          '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title Placeholder 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
          '<p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="609600" y="365125"/><a:ext '
          'cx="10972800" cy="1066800"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody>'
          '<a:bodyPr anchor="b"><a:normAutofit/></a:bodyPr><a:lstStyle/><a:p><a:r><a:rPr lang="en-US"/><a:t>Title'
          '</a:t></a:r></a:p></p:txBody></p:sp>'
          '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Text Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
          '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="609600" y="1600200"/>'
          '<a:ext cx="10972800" cy="4572000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
          '<p:txBody><a:bodyPr><a:normAutofit/></a:bodyPr><a:lstStyle/><a:p><a:pPr lvl="0"/><a:r><a:rPr lang="en-US"/>'
          '<a:t>Text</a:t></a:r></a:p></p:txBody></p:sp>'
          '<p:sp><p:nvSpPr><p:cNvPr id="4" name="Rule"/><p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr><a:xfrm>'
          '<a:off x="609600" y="1463040"/><a:ext cx="10972800" cy="27432"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
          '</a:prstGeom><a:solidFill><a:schemeClr val="accent1"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr>'
          '<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/></a:p></p:txBody></p:sp>'
          '</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
          'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
          '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/><p:sldLayoutId id="2147483650" r:id="rId2"/>'
          '</p:sldLayoutIdLst><p:txStyles><p:titleStyle>'
          + _lvl(1, 0, 0, 3200, bullet=False, color="tx2", font="+mj-lt") +
          "</p:titleStyle><p:bodyStyle>"
          + _lvl(1, 285750, -285750, 2200) + _lvl(2, 742950, -285750, 1900) + _lvl(3, 1200150, -228600, 1700) +
          '</p:bodyStyle><p:otherStyle><a:defPPr><a:defRPr lang="en-US"/></a:defPPr>'
          + _lvl(1, 0, 0, 1800, bullet=False) + "</p:otherStyle></p:txStyles></p:sldMaster>")


def _layout(kind, name, shapes, master_shapes=True):
    show = "" if master_shapes else ' showMasterSp="0"'
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:sldLayout {NSDECL} type="{kind}" '
            f'preserve="1"{show}><p:cSld name="{name}"><p:spTree>{GRP}{shapes}</p:spTree></p:cSld><p:clrMapOvr>'
            "<a:masterClrMapping/></p:clrMapOvr></p:sldLayout>")


LAYOUT_TITLE = _layout("title", "Title Slide", (
    '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph '
    'type="ctrTitle"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="914400" y="1828800"/><a:ext cx="10363200" '
    'cy="1828800"/></a:xfrm></p:spPr><p:txBody><a:bodyPr anchor="b"><a:normAutofit/></a:bodyPr><a:lstStyle>'
    '<a:lvl1pPr algn="l"><a:defRPr sz="4000"/></a:lvl1pPr></a:lstStyle><a:p><a:r><a:rPr lang="en-US"/><a:t>Title'
    '</a:t></a:r></a:p></p:txBody></p:sp>'
    '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Subtitle 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph '
    'type="subTitle" idx="1"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="914400" y="3840480"/><a:ext '
    'cx="10363200" cy="1371600"/></a:xfrm></p:spPr><p:txBody><a:bodyPr><a:normAutofit/></a:bodyPr><a:lstStyle>'
    '<a:lvl1pPr marL="0" indent="0" algn="l"><a:buNone/><a:defRPr sz="2000"><a:solidFill><a:schemeClr val="accent5"/>'
    '</a:solidFill></a:defRPr></a:lvl1pPr></a:lstStyle><a:p><a:r><a:rPr lang="en-US"/><a:t>Subtitle</a:t></a:r>'
    '</a:p></p:txBody></p:sp>'), master_shapes=False)
LAYOUT_CONTENT = _layout("obj", "Title and Content", (
    '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph '
    'type="title"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US"/>'
    '<a:t>Title</a:t></a:r></a:p></p:txBody></p:sp>'
    '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Content Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
    '<p:nvPr><p:ph idx="1"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr lvl="0"/>'
    '<a:r><a:rPr lang="en-US"/><a:t>Text</a:t></a:r></a:p></p:txBody></p:sp>'))


def _rels(items):
    body = "".join(f'<Relationship Id="{i}" Type="{t}" Target="{g}"/>' for i, t, g in items)
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{NS_PKG}">{body}</Relationships>'


class Deck:
    def __init__(self, template=None, title="Kit deck"):
        self.template = pathlib.Path(template) if template else None
        self.doc_title = title
        self.slides = []

    def title(self, title, subtitle=""):
        self.slides.append(("title", title, [subtitle] if subtitle else []))

    def bullets(self, title, items):
        self.slides.append(("content", title, list(items)))

    def save(self, path):
        path = pathlib.Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if self.template:
            parts = self._template_parts()
        else:
            parts = self._plain_parts()
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("[Content_Types].xml", parts.pop("[Content_Types].xml"))
                for name, data in parts.items():
                    z.writestr(name, data)
            tmp.replace(path)
        except BaseException:
            if tmp.exists():
                tmp.unlink()
            raise
        return path

    # -- plain
    def _plain_parts(self):
        n = len(self.slides)
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        parts = {
            "_rels/.rels": _rels([("rId1", f"{RT}/officeDocument", "ppt/presentation.xml"),
                                  ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/"
                                   "core-properties", "docProps/core.xml"),
                                  ("rId3", f"{RT}/extended-properties", "docProps/app.xml")]),
            "docProps/core.xml": (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties xmlns:cp="http://schemas.'
                'openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                f"<dc:title>{_x(self.doc_title)}</dc:title><dc:creator>Kit</dc:creator>"
                f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created><dcterms:modified '
                f'xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>'),
            "docProps/app.xml": (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns="http://schemas.'
                'openxmlformats.org/officeDocument/2006/extended-properties"><Application>Kit</Application>'
                f"<Slides>{n}</Slides></Properties>"),
            "ppt/theme/theme1.xml": THEME,
            "ppt/slideMasters/slideMaster1.xml": MASTER,
            "ppt/slideMasters/_rels/slideMaster1.xml.rels": _rels([
                ("rId1", f"{RT}/slideLayout", "../slideLayouts/slideLayout1.xml"),
                ("rId2", f"{RT}/slideLayout", "../slideLayouts/slideLayout2.xml"),
                ("rId3", f"{RT}/theme", "../theme/theme1.xml")]),
            "ppt/slideLayouts/slideLayout1.xml": LAYOUT_TITLE,
            "ppt/slideLayouts/slideLayout2.xml": LAYOUT_CONTENT,
            "ppt/slideLayouts/_rels/slideLayout1.xml.rels": _rels([("rId1", f"{RT}/slideMaster",
                                                                    "../slideMasters/slideMaster1.xml")]),
            "ppt/slideLayouts/_rels/slideLayout2.xml.rels": _rels([("rId1", f"{RT}/slideMaster",
                                                                    "../slideMasters/slideMaster1.xml")]),
            "ppt/presProps.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:presentationPr {NSDECL}/>',
            "ppt/viewProps.xml": (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:viewPr {NSDECL}>'
                                  '<p:normalViewPr><p:restoredLeft sz="15620"/><p:restoredTop sz="94660"/>'
                                  '</p:normalViewPr><p:gridSpacing cx="76200" cy="76200"/></p:viewPr>'),
            "ppt/tableStyles.xml": (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<a:tblStyleLst '
                                    f'xmlns:a="{NS_A}" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>'),
        }
        rels = [("rId1", f"{RT}/slideMaster", "slideMasters/slideMaster1.xml"), ("rId2", f"{RT}/theme",
                                                                                 "theme/theme1.xml"),
                ("rId3", f"{RT}/presProps", "presProps.xml"), ("rId4", f"{RT}/viewProps", "viewProps.xml"),
                ("rId5", f"{RT}/tableStyles", "tableStyles.xml")]
        ids = []
        for i, (kind, title, items) in enumerate(self.slides, 1):
            if kind == "title":
                xml = slide_xml(("ctrTitle", None), ("subTitle", "1"), title, items)
                lay = "../slideLayouts/slideLayout1.xml"
            else:
                xml = slide_xml(("title", None), (None, "1"), title, items)
                lay = "../slideLayouts/slideLayout2.xml"
            parts[f"ppt/slides/slide{i}.xml"] = xml
            parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = slide_rels(lay)
            rels.append((f"rId{5 + i}", f"{RT}/slide", f"slides/slide{i}.xml"))
            ids.append(f'<p:sldId id="{255 + i}" r:id="rId{5 + i}"/>')
        parts["ppt/_rels/presentation.xml.rels"] = _rels(rels)
        parts["ppt/presentation.xml"] = (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<p:presentation {NSDECL} saveSubsetFonts="1">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{"".join(ids)}</p:sldIdLst><p:sldSz cx="{W}" cy="{H}"/><p:notesSz cx="6858000" '
            'cy="9144000"/><p:defaultTextStyle><a:defPPr><a:defRPr lang="en-US"/></a:defPPr></p:defaultTextStyle>'
            "</p:presentation>")
        over = [("/ppt/presentation.xml", CT_PRES),
                ("/ppt/slideMasters/slideMaster1.xml",
                 "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"),
                ("/ppt/slideLayouts/slideLayout1.xml",
                 "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"),
                ("/ppt/slideLayouts/slideLayout2.xml",
                 "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"),
                ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
                ("/ppt/presProps.xml", "application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"),
                ("/ppt/viewProps.xml", "application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"),
                ("/ppt/tableStyles.xml",
                 "application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"),
                ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
                ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml")]
        over += [(f"/ppt/slides/slide{i}.xml", CT_SLIDE) for i in range(1, n + 1)]
        parts["[Content_Types].xml"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
            'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-'
            'package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            + "".join(f'<Override PartName="{p}" ContentType="{c}"/>' for p, c in over) + "</Types>")
        return parts

    # -- on a template
    def _template_parts(self):
        with zipfile.ZipFile(self.template) as z:
            parts = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        ct = parts["[Content_Types].xml"].decode("utf-8")
        pres = parts["ppt/presentation.xml"].decode("utf-8")
        prels = parts["ppt/_rels/presentation.xml.rels"].decode("utf-8")
        # the template's own slides (and their notes) go
        gone = set()
        for m in re.finditer(r"<Relationship\b[^>]*/>", prels):
            rel = m.group(0)
            if re.search(r'Type="[^"]*/slide"', rel):
                t = re.search(r'Target="([^"]+)"', rel).group(1)
                gone.add("ppt/" + t.lstrip("/").replace("ppt/", "", 1))
        for name in list(parts):
            if re.match(r"ppt/(slides|notesSlides)/(_rels/)?[^/]+$", name):
                gone.add(name)
        for name in gone:
            parts.pop(name, None)
        prels = re.sub(r'<Relationship\b[^>]*Type="[^"]*/slide"[^>]*/>', "", prels)
        ct = re.sub(r'<Override PartName="/ppt/(slides|notesSlides)/[^"]+"[^>]*/>', "", ct)
        ct = ct.replace(CT_TEMPLATE, CT_PRES)
        # its layouts: one for a title slide, one for title and content
        layouts = {}
        for name in sorted(n for n in parts if re.match(r"ppt/slideLayouts/slideLayout\d+\.xml$", n)):
            x = parts[name].decode("utf-8", "replace")
            kind = (re.search(r'<p:sldLayout\b[^>]*\btype="(\w+)"', x) or [None, ""])[1]
            lname = (re.search(r'<p:cSld\b[^>]*\bname="([^"]*)"', x) or [None, ""])[1]
            phs = re.findall(r"<p:ph\b([^>]*)/?>", x)
            layouts[name] = (kind, lname, phs)

        def pick(kinds, names):
            for want in kinds:
                for n, (k, ln, _) in layouts.items():
                    if k == want:
                        return n
            for want in names:
                for n, (k, ln, _) in layouts.items():
                    if want in ln.lower():
                        return n
            return next(iter(layouts), None)

        title_lay = pick(["title"], ["title slide"])
        content_lay = pick(["obj", "tx"], ["title and content", "content"])
        if not title_lay or not content_lay:
            raise ValueError(f"{self.template.name} has no slide layouts to use")

        def placeholders(layout, body_kinds):
            title_ph, body_ph = ("title", None), None
            for attrs in layouts[layout][2]:
                k = (re.search(r'type="(\w+)"', attrs) or [None, ""])[1]
                i = (re.search(r'idx="(\d+)"', attrs) or [None, ""])[1]
                if k in ("title", "ctrTitle"):
                    title_ph = (k, None)
                elif body_ph is None and (k in body_kinds or (not k and i)):
                    body_ph = (k or None, i or None)
            return title_ph, body_ph

        t_title, t_body = placeholders(title_lay, ("subTitle", "body"))
        c_title, c_body = placeholders(content_lay, ("body", "obj"))
        nums = [int(m) for m in re.findall(r'Id="rId(\d+)"', prels)] or [0]
        rid = max(nums)
        ids = []
        for i, (kind, title, items) in enumerate(self.slides, 1):
            lay = title_lay if kind == "title" else content_lay
            tp, bp = (t_title, t_body) if kind == "title" else (c_title, c_body)
            if bp is None and items:
                tp, bp = c_title, c_body
                lay = content_lay
            parts[f"ppt/slides/slide{i}.xml"] = slide_xml(tp, bp, title, items).encode("utf-8")
            parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = slide_rels(
                "../slideLayouts/" + lay.rsplit("/", 1)[1]).encode("utf-8")
            rid += 1
            prels = prels.replace("</Relationships>", f'<Relationship Id="rId{rid}" Type="{RT}/slide" '
                                                      f'Target="slides/slide{i}.xml"/></Relationships>')
            ids.append(f'<p:sldId id="{255 + i}" r:id="rId{rid}"/>')
            ct = ct.replace("</Types>", f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{CT_SLIDE}"/></Types>')
        lst = f'<p:sldIdLst>{"".join(ids)}</p:sldIdLst>'
        if re.search(r"<p:sldIdLst\b", pres):
            pres = re.sub(r"<p:sldIdLst\b.*?</p:sldIdLst>|<p:sldIdLst\s*/>", lst, pres, count=1, flags=re.S)
        else:
            ends = list(re.finditer(r"</p:(handoutMasterIdLst|notesMasterIdLst|sldMasterIdLst)>", pres))
            if not ends:
                raise ValueError(f"{self.template.name} has no slide master list")
            last = max(ends, key=lambda m: m.end())
            pres = pres[:last.end()] + lst + pres[last.end():]
        parts["ppt/presentation.xml"] = pres.encode("utf-8")
        parts["ppt/_rels/presentation.xml.rels"] = prels.encode("utf-8")
        parts["[Content_Types].xml"] = ct.encode("utf-8")
        return parts
