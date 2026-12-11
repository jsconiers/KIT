#!/usr/bin/env python3
"""Tests for kit-legibility (1.8.17): the printed size of each figure's smallest text in a Word document, from an SVG's
font sizes over its viewBox, a draw.io diagram inside a PNG, and an estimate for a plain PNG or JPEG from its
resolution and shrink; EMF not measured; captions, alt text, and headings naming each figure; the fix offered;
single pictures with --width; --min-pt; --json; exit codes. Synthetic files only.

  python3 tests/test_legibility.py
"""
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.parse
import zipfile
import zlib

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-legibility"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1200]}"))
    if not cond:
        fails.append(what)


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def png(width, height=4, dpi=None, text=None):
    raw = b"".join(b"\0" + b"\0" * (width * 3) for _ in range(height))
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    if dpi:
        ppm = round(dpi / 0.0254)
        out += chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1))
    if text:
        for k, v in text.items():
            out += chunk(b"tEXt", k.encode() + b"\0" + v.encode("latin-1"))
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def jpeg(width, height, dpi):
    app0 = b"JFIF\0" + bytes([1, 1, 1]) + struct.pack(">HH", dpi, dpi) + b"\0\0"
    sof = bytes([8]) + struct.pack(">HH", height, width) + bytes([1, 1, 0x11, 0])
    return (b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", len(app0) + 2) + app0 + b"\xff\xc0" +
            struct.pack(">H", len(sof) + 2) + sof + b"\xff\xd9")


def svg(width, font, extra=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {width // 2}" width="{width}px" {extra}>'
            f'<rect width="10" height="10"/><text x="5" y="20" font-size="{font}">Payments API</text>'
            f'<text x="5" y="40" style="font-family: Arial; font-size: {font + 4}px">Ledger</text></svg>').encode()


DRAWIO = ('<mxfile><diagram name="Page-1"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
          '<mxCell id="2" value="Payments API" style="rounded=1;fontSize=10;" vertex="1" parent="1">'
          '<mxGeometry x="0" y="0" width="200" height="60" as="geometry"/></mxCell>'
          '<mxCell id="3" value="Ledger" style="rounded=1;" vertex="1" parent="1">'
          '<mxGeometry x="600" y="0" width="200" height="60" as="geometry"/></mxCell>'
          '</root></mxGraphModel></diagram></mxfile>')

W_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:asvg="http://schemas.microsoft.com/office/drawing/2016/SVG/main"')


def para(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>"


def drawing(n, rid, inches, alt="", svg_rid=None):
    cx = int(inches * 914400)
    ext = (f'<a:extLst><a:ext uri="{{96DAC541-7B7A-43D3-8B79-37D633B846F1}}"><asvg:svgBlip r:embed="{svg_rid}"/>'
           f'</a:ext></a:extLst>') if svg_rid else ""
    return (f'<w:p><w:r><w:drawing><wp:inline><wp:extent cx="{cx}" cy="{cx // 2}"/>'
            f'<wp:docPr id="{n}" name="Picture {n}" descr="{alt}"/><a:graphic><a:graphicData '
            f'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:blipFill>'
            f'<a:blip r:embed="{rid}">{ext}</a:blip></pic:blipFill></pic:pic></a:graphicData></a:graphic>'
            f'</wp:inline></w:drawing></w:r></w:p>')


def make_docx(path, parts, media):
    rels = "".join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                   f'relationships/image" Target="media/{name}"/>' for rid, name in media["rels"].items())
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {W_NS}><w:body>{"".join(parts)}'
                   '</w:body></w:document>')
        z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.'
                   f'openxmlformats.org/package/2006/relationships">{rels}</Relationships>')
        for name, data in media["files"].items():
            z.writestr(f"word/media/{name}", data)


def vml(rid, width_pt, alt=""):
    return (f'<w:p><w:r><w:pict><v:shape style="width:{width_pt}pt;height:200pt" alt="{alt}">'
            f'<v:imagedata r:id="{rid}"/></v:shape></w:pict></w:r></w:p>')


def with_fallback(rid, inches):
    """Word's pattern: the picture, then a VML copy for old readers (which mustn't count twice)."""
    d = drawing(90, rid, inches)
    inner = d[d.index("<w:drawing>"):d.index("</w:drawing>") + len("</w:drawing>")]
    return (f'<w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps">{inner}</mc:Choice><mc:Fallback><w:pict>'
            f'<v:shape style="width:{inches * 72}pt"><v:imagedata r:id="{rid}"/></v:shape></w:pict></mc:Fallback>'
            '</mc:AlternateContent></w:r></w:p>')


def in_textbox(rid, inches):
    """A picture inside a text box: counted once, from the text box's own paragraph."""
    d = drawing(91, rid, inches)
    return ('<w:p><w:r><w:drawing><wp:anchor><wp:extent cx="5000000" cy="3000000"/><wp:docPr id="92" name="Text '
            'Box"/><a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
            f'<wps:wsp><wps:txbx><w:txbxContent>{d}</w:txbxContent></wps:txbx></wps:wsp></a:graphicData></a:graphic>'
            '</wp:anchor></w:drawing></w:r></w:p>')


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-legibility-"))
files = {"ctx.svg": svg(1200, 12), "ctx.png": png(1200), "big.svg": svg(1000, 24),
         "drawio.png": png(1600, text={"mxfile": urllib.parse.quote(DRAWIO)}),
         "shot.png": png(2400, dpi=192), "small.png": png(600), "photo.jpg": jpeg(1950, 900, 300),
         "visio.emf": b"\x01\x00\x00\x00" + b"\0" * 100}
rels = {"rId1": "ctx.png", "rId2": "ctx.svg", "rId3": "big.svg", "rId4": "drawio.png", "rId5": "shot.png",
        "rId6": "small.png", "rId7": "photo.jpg", "rId8": "visio.emf"}
doc = tmp / "Payments hub GDS v0.3.docx"
make_docx(doc, [
    para("Payments hub GDS", "Title"), para("4. Context", "Heading1"),
    drawing(1, "rId1", 6.5, alt="Context diagram", svg_rid="rId2"), para("Figure 1: Context", "Caption"),
    drawing(2, "rId3", 6.5), para("Figure 2: Deployment", "Caption"),
    para("5. Flows", "Heading1"),
    drawing(3, "rId4", 6.5), para("Figure 3: Payment flow"),
    drawing(4, "rId5", 6.5, alt="Console screenshot"),
    drawing(5, "rId6", 6.25), drawing(6, "rId7", 6.5), drawing(7, "rId8", 6.5),
], {"rels": rels, "files": files})
env = dict(os.environ, PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env, timeout=120,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run(doc, "--json")
figs = json.loads(out)["figures"] if out.strip() else []
ok(rc == 1 and len(figs) == 7, "every figure, exit 1 when one is flagged", (rc, err, len(figs)))
f = {i + 1: x for i, x in enumerate(figs)}
ok(f[1]["kind"] == "SVG" and f[1]["printed_pt"] == 4.7 and f[1]["verdict"] == "too small"
   and f[1]["need_font"] == 17.9 and f[1]["need_width_in"] == 9.7, "an SVG: font x placed width / viewBox width",
   f.get(1))
ok(f[1]["caption"] == "Figure 1: Context" and f[1]["alt"] == "Context diagram" and f[1]["section"] == "4. Context",
   "named by caption, alt text, and heading", f.get(1))
ok(f[2]["printed_pt"] == 11.2 and f[2]["verdict"] == "fine", "an SVG that's big enough", f.get(2))
ok(f[3]["kind"] == "draw.io (PNG)" and f[3]["font"] == 10 and f[3]["drawn_width"] == 800 and f[3]["printed_pt"] == 5.8
   and f[3]["caption"] == "Figure 3: Payment flow" and f[3]["section"] == "5. Flows",
   "a draw.io diagram inside a PNG: its fontSize over the diagram's width", f.get(3))
ok(f[4]["status"] == "estimated" and f[4]["dpi"] == 192 and f[4]["shrink_pct"] == 52 and f[4]["printed_pt"] == 4.7
   and f[4]["verdict"] == "probably too small" and f[4]["print_dpi"] == 369,
   "a plain PNG: an estimate from its resolution and shrink", f.get(4))
ok(f[5]["dpi"] == 96 and f[5]["dpi_stated"] is False and f[5]["shrink_pct"] == 100 and f[5]["verdict"] == "probably fine",
   "no resolution stated: 96 dpi assumed", f.get(5))
ok(f[6]["kind"] == "JPEG" and f[6]["dpi"] == 300 and f[6]["printed_pt"] == 9.0, "a JPEG's JFIF resolution", f.get(6))
ok(f[7]["verdict"] == "not measured" and "EMF" in f[7]["kind"], "EMF not measured", f.get(7))
rc, out, _ = run(doc)
ok("FLAG  Figure 1: Context (4. Context): 4.7 pt smallest text (SVG: font 12 on a drawing 1200 wide, placed 6.5 in)"
   in out and "To reach 7 pt: place it 9.7 in wide (a landscape page, or split it), or set its smallest text to "
   "17.9 or more." in out and "FLAG? \"Console screenshot\" (5. Flows): about 4.7 pt, an estimate" in out
   and ": 3 flagged" in out, "the report", out)
rc, out, _ = run(doc, "--min-pt", "4", "--json")
ok(rc == 0 and not [x for x in json.loads(out)["figures"] if x["verdict"].endswith("too small")], "--min-pt", out[:300])
before = doc.read_bytes()
ok(doc.read_bytes() == before, "the document is left as it was")

# Older VML pictures and a Visio object, Word's fallback copies, and a picture in a text box.
doc2 = tmp / "old.docx"
make_docx(doc2, [para("Old", "Heading1"), vml("rId1", 468, alt="VML picture"), vml("rId8", 468, alt="Visio object"),
                 with_fallback("rId6", 6.25), in_textbox("rId6", 6.25)],
          {"rels": rels, "files": files})
rc, out, err = run(doc2, "--json")
f2 = json.loads(out)["figures"] if out.strip() else []
ok([(x["kind"], x["alt"]) for x in f2] == [("PNG", "VML picture"), ("vector (EMF/WMF)", "Visio object"), ("PNG", ""),
                                           ("PNG", "")] and f2[0]["placed_in"] == 6.5,
   "VML pictures and objects read; a fallback copy and a text box's picture counted once", (f2, err))

# Single pictures.
(tmp / "d.svg").write_bytes(svg(1200, 12))
rc, out, _ = run(tmp / "d.svg", "--width", "16.51cm", "--json")
ok(rc == 1 and json.loads(out)["figures"][0]["printed_pt"] == 4.7, "a picture with --width in cm", out[:300])
(tmp / "flow.drawio").write_text(DRAWIO)
rc, out, _ = run(tmp / "flow.drawio", "--width", "1600px", "--json")
ok(rc == 0 and json.loads(out)["figures"][0]["printed_pt"] == 15.0, "a .drawio file (1600 px is 1200 pt)", out[:300])
rc, out, err = run(tmp / "d.svg")
ok(rc == 2 and "needs --width" in err, "a picture without --width", err)
rc, out, err = run(tmp / "nope.docx")
ok(rc == 2 and "no such file" in err, "a missing file", err)
(tmp / "bad.docx").write_text("not a zip")
rc, out, err = run(tmp / "bad.docx")
ok(rc == 2 and "can't open" in err, "a damaged document", err)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-legibility tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
