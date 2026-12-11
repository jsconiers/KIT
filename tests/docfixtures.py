"""Synthetic Word, PDF, and PowerPoint files for Kit's tests (1.8.15): built with the standard library, so the
tests need no Office, LibreOffice, or python-docx. Not a test itself (run_tests.py runs only test_*).

  docx(path, items, ...)   items: ("h1"|"h2"|"title"|"p"|"caption", text), ("table", [[cells], ...]),
                           ("cc", text) a content control still showing its placeholder text
  pdf(path, pages)         pages: [[line, ...], ...], one PDF page each, Helvetica 11pt (pdftotext reads it)
  pptx(path, slides, ...)  slides: [(title, [bullet, ...]), ...], through shared/kit_pptx.py
"""
import pathlib
import sys
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_pptx  # noqa: E402

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" ' \
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
STYLES = {"h1": ("Heading1", "heading 1"), "h2": ("Heading2", "heading 2"), "title": ("Title", "Title"),
          "caption": ("Caption", "caption")}


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _p(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>'


def body_xml(items):
    out = []
    for kind, val in items:
        if kind == "table":
            rows = "".join("<w:tr>" + "".join(f"<w:tc>{_p(c)}</w:tc>" for c in r) + "</w:tr>" for r in val)
            out.append(f"<w:tbl>{rows}</w:tbl>")
        elif kind == "cc":
            out.append('<w:sdt><w:sdtPr><w:showingPlcHdr/></w:sdtPr><w:sdtContent>' + _p(val) +
                       "</w:sdtContent></w:sdt>")
        elif kind == "raw":
            out.append(val)
        else:
            out.append(_p(val, STYLES.get(kind, (None,))[0]))
    return "".join(out)


def docx(path, items, core=None, custom=None, header=None, footer=None, app=None, comments=None, raw_body=None):
    """CORE: {title, subject, creator, keywords, version, ...} for docProps/core.xml; CUSTOM: {name: value};
    HEADER / FOOTER: text; APP: {Template: ..., Company: ...}; COMMENTS: the word/comments.xml etc. parts as a
    {part name: xml} dict (the caller writes the anchors into the body)."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = "".join(f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/></w:style>'
                     for sid, name in STYLES.values())
    rels = ['<Relationship Id="rIdS" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>']
    over = ['<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/>',
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.styles+xml"/>']
    sect = ""
    parts = {}
    if header:
        parts["word/header1.xml"] = f'<?xml version="1.0"?><w:hdr {W_NS}>{_p(header)}</w:hdr>'
        rels.append('<Relationship Id="rIdH" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                    'header" Target="header1.xml"/>')
        over.append('<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                    'wordprocessingml.header+xml"/>')
        sect += '<w:headerReference w:type="default" r:id="rIdH"/>'
    if footer:
        parts["word/footer1.xml"] = f'<?xml version="1.0"?><w:ftr {W_NS}>{_p(footer)}</w:ftr>'
        rels.append('<Relationship Id="rIdF" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                    'footer" Target="footer1.xml"/>')
        over.append('<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                    'wordprocessingml.footer+xml"/>')
        sect += '<w:footerReference w:type="default" r:id="rIdF"/>'
    for name, xml in (comments or {}).items():
        parts[name] = xml
        kind = {"word/comments.xml": "comments", "word/commentsExtended.xml": "commentsExtended",
                "word/commentsIds.xml": "commentsIds"}.get(name)
        if kind:
            rid = "rIdC" + kind
            rel_type = {"comments": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments",
                        "commentsExtended": "http://schemas.microsoft.com/office/2011/relationships/commentsExtended",
                        "commentsIds": "http://schemas.microsoft.com/office/2016/09/relationships/commentsIds"}[kind]
            ct = {"comments": "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml",
                  "commentsExtended": "application/vnd.openxmlformats-officedocument.wordprocessingml."
                                      "commentsExtended+xml",
                  "commentsIds": "application/vnd.openxmlformats-officedocument.wordprocessingml.commentsIds+xml"}[kind]
            rels.append(f'<Relationship Id="{rid}" Type="{rel_type}" Target="{name.split("/", 1)[1]}"/>')
            over.append(f'<Override PartName="/{name}" ContentType="{ct}"/>')
    body = raw_body if raw_body is not None else body_xml(items)
    doc = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W_NS}><w:body>{body}'
           f"<w:sectPr>{sect}</w:sectPr></w:body></w:document>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        ov = list(over)
        if core:
            ov.append('<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.'
                      'core-properties+xml"/>')
        if custom:
            ov.append('<Override PartName="/docProps/custom.xml" ContentType="application/vnd.openxmlformats-'
                      'officedocument.custom-properties+xml"/>')
        if app:
            ov.append('<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-'
                      'officedocument.extended-properties+xml"/>')
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.'
                   'org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.'
                   'openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   + "".join(ov) + "</Types>")
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
                   'officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", f'<?xml version="1.0"?><w:styles {W_NS}>{styles}</w:styles>')
        z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.'
                   'openxmlformats.org/package/2006/relationships">' + "".join(rels) + "</Relationships>")
        for name, xml in parts.items():
            z.writestr(name, xml)
        if core:
            fields = "".join(f"<{tag}>{esc(v)}</{tag}>" for tag, v in (
                ("dc:title", core.get("title")), ("dc:subject", core.get("subject")),
                ("dc:creator", core.get("creator")), ("cp:keywords", core.get("keywords")),
                ("cp:lastModifiedBy", core.get("lastModifiedBy")), ("cp:version", core.get("version")),
                ("cp:category", core.get("category"))) if v is not None)
            z.writestr("docProps/core.xml", '<?xml version="1.0"?><cp:coreProperties xmlns:cp="http://schemas.'
                       'openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/'
                       'elements/1.1/">' + fields + "</cp:coreProperties>")
        if custom:
            props = "".join(f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{i}" name="{esc(k)}">'
                            f"<vt:lpwstr>{esc(v)}</vt:lpwstr></property>" for i, (k, v) in enumerate(custom.items(), 2))
            z.writestr("docProps/custom.xml", '<?xml version="1.0"?><Properties xmlns="http://schemas.openxmlformats.'
                       'org/officeDocument/2006/custom-properties" xmlns:vt="http://schemas.openxmlformats.org/'
                       'officeDocument/2006/docPropsVTypes">' + props + "</Properties>")
        if app:
            fields = "".join(f"<{k}>{esc(v)}</{k}>" for k, v in app.items())
            z.writestr("docProps/app.xml", '<?xml version="1.0"?><Properties xmlns="http://schemas.openxmlformats.org/'
                       'officeDocument/2006/extended-properties">' + fields + "</Properties>")
    return path


def _pdf_text(s):
    return str(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf(path, pages):
    """A text PDF, one page per list of lines (Helvetica 11pt, 14pt leading), that pdftotext reads back."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(pages)
    objs = ["<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [" + " ".join(f"{3 + 2 * i} 0 R" for i in range(n)) + f"] /Count {n} >>"]
    for i, lines in enumerate(pages):
        ops = "BT /F1 11 Tf 72 740 Td 14 TL " + " ".join(f"({_pdf_text(ln)}) Tj T*" for ln in lines) + " ET"
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R "
                    f"/Resources << /Font << /F1 {3 + 2 * n} 0 R >> >> >>")
        objs.append(f"<< /Length {len(ops)} >>\nstream\n{ops}\nendstream")
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out.encode("latin-1")))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    x = len(out.encode("latin-1"))
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n"
    path.write_bytes(out.encode("latin-1"))
    return path


def pptx(path, slides, template=None):
    d = kit_pptx.Deck(template=template, title=pathlib.Path(path).stem)
    for i, (title, bullets) in enumerate(slides):
        if i == 0 and not bullets:
            d.title(title)
        else:
            d.bullets(title, bullets)
    return d.save(path)
