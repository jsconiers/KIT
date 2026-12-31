#!/usr/bin/env python3
"""1.10, files: a Word file or a deck saved as "Strict Open XML" reads the same as an ordinary one in the commands with readers of their own, and
kit-derive says it can't build from one (205); and the library finds the words a workbook keeps in its cells, in one cataloged before too (206).
Made-up files in throwaway folders.

Run: python3 tests/test_1110_files_office.py"""
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
import docfixtures as F  # noqa: E402
import kit_docextras  # noqa: E402
import kit_doctext  # noqa: E402
import kit_libtext  # noqa: E402
import kit_second_opinion  # noqa: E402
import kit_xlsx  # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-office-")).resolve()
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "XPC_"))}
ENV.update(HOME=str(TMP), USERPROFILE=str(TMP), KIT_DIR=str(TMP / "kit"), KIT_LIBRARY_APP=str(TMP / "no-app"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
(TMP / "kit").mkdir()
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


def run(tool, *args):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True, encoding="utf-8", env=ENV, timeout=120, cwd=str(TMP))
    return r.returncode, r.stdout, r.stderr


def strict(path):
    """Its twin, of the same name in a folder beside its own, with every part's addresses written the strict way."""
    out = path.parent.parent / "strict" / path.name
    out.parent.mkdir(exist_ok=True)

    def one(m):
        kind = m.group(2).replace(b"extended-properties", b"extendedProperties").replace(b"custom-properties", b"customProperties")
        return b"http://purl.oclc.org/ooxml/" + m.group(1) + b"/" + kind
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(out, "w") as b:
        for n in a.namelist():
            b.writestr(n, re.sub(rb"http://schemas\.openxmlformats\.org/(wordprocessingml|presentationml|drawingml|officeDocument|spreadsheetml)/2006/([\w/-]+)", one, a.read(n)))
    return out


def both(tool, words, path, *want, **how):
    """TOOL says the same of a file and of its strict twin, and it's something: WANT is in it. "FILE" in WORDS is the file."""
    twin = strict(path)
    got = []
    for p in (path, twin):
        r = run(tool, *[p if w == "FILE" else w for w in words])
        got.append((r[0], *(x.replace("\\\\", "\\").replace(str(p), "FILE").replace(str(p.parent), "FOLDER") for x in r[1:])))
    ok(got[0] == got[1] and all(w in got[1][1] for w in want), how.get("what") or f"{tool} {words[0]}: the same of a strict file", got)
    return twin


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NSD = f'xmlns:w="{W}" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml"'
D = TMP / "ordinary"


def para(text, style=""):
    return "<w:p>" + (f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else "") + f"<w:r><w:t>{text}</w:t></w:r></w:p>"


def comments():
    def ref(i):
        return f'<w:commentRangeEnd w:id="{i}"/><w:r><w:commentReference w:id="{i}"/></w:r>'

    def cm(i, text):
        return f'<w:comment w:id="{i}" w:author="Reviewer {i}" w:date="2026-12-01T10:00:00Z"><w:p w14:paraId="0A00000{i}"><w:r><w:t>{text}</w:t></w:r></w:p></w:comment>'
    body = para("Purpose", "Heading1") + '<w:p><w:commentRangeStart w:id="0"/><w:r><w:t>Retire the host.</w:t></w:r>' + ref(0) + \
        '<w:commentRangeStart w:id="1"/><w:r><w:t>By March.</w:t></w:r>' + ref(1) + '<w:commentRangeStart w:id="2"/><w:r><w:t>In one step.</w:t></w:r>' + ref(2) + "</w:p>"
    parts = {"word/comments.xml": f'<?xml version="1.0"?><w:comments {NSD}>' + cm(0, "Which host?") + cm(1, "Please make this longer") + cm(2, "Please make this shorter") + "</w:comments>",
             "word/commentsExtended.xml": f'<?xml version="1.0"?><w15:commentsEx {NSD}><w15:commentEx w15:paraId="0A000000" w15:done="1"/></w15:commentsEx>'}
    doc = F.docx(D / "review.docx", [], comments=parts, raw_body=body)
    twin = both("kit-comments", ["list", "FILE"], doc, "3 comments, 2 open, 1 resolved", 'on "Retire the host."')
    both("kit-comments", ["opposed", "FILE"], doc, "longer or shorter", "Purpose")
    r = run("kit-comments", "strip", twin, "--out", TMP / "clean.docx")
    with zipfile.ZipFile(TMP / "clean.docx") as z:
        body, kept = z.read("word/document.xml"), z.read("word/comments.xml")
    ok(r[0] == 0 and b'w:id="0"' not in body and b"Which host?" not in kept and b"longer" in kept and b"purl.oclc.org" in body, "kit-comments strip: the resolved one goes, and the copy is as strict as the file", r)
    deck = F.pptx(D / "review.pptx", [("Status", ["Green"])])
    with zipfile.ZipFile(deck, "a") as z:
        z.writestr("ppt/commentAuthors.xml", '<p:cmAuthorLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cmAuthor id="0" name="PMO lead"/></p:cmAuthorLst>')
        z.writestr("ppt/comments/comment1.xml", '<p:cmLst xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cm authorId="0" dt="2026-12-02T09:00:00" idx="1"><p:text>Fix the date</p:text></p:cm></p:cmLst>')
    both("kit-comments", ["list", "FILE"], deck, "PMO lead", "Fix the date", what="kit-comments list: the same of a strict deck")


def templates():
    tpl = F.docx(TMP / "GDS template v2.docx", [("h1", "Purpose"), ("h1", "Recovery"), ("h1", "Risks")])
    doc = F.docx(D / "Payments GDS.docx", [("title", "Payments GDS"), ("h1", "Purpose"), ("", "[insert the purpose]"), ("h1", "Risks")])
    both("kit-templatecheck", ["--type", "GDS", "--template", tpl, "FILE"], doc, "2 draft sections, 3 in the template", "Recovery", "[insert the purpose]", what="kit-templatecheck: a strict draft's sections are read, and the missing one is said")
    deck = F.pptx(D / "deck.pptx", [("Status", ["Green"]), ("Next", ["Review"])])
    both("kit-templatecheck", ["--template", F.pptx(TMP / "team.pptx", [("Team", [])]), "--json", "FILE"], deck, '"slides"', what="kit-templatecheck: a strict deck's look is read")


def legibility():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 600" width="1200px"><text x="5" y="20" font-size="12">Payments API</text></svg>'
    A = "http://schemas.openxmlformats.org/drawingml/2006"
    draw = ('<w:p><w:r><w:drawing><wp:inline><wp:extent cx="5943600" cy="2971800"/><wp:docPr id="1" name="P" descr="Context"/><a:graphic><a:graphicData>'
            '<a:blip r:embed="rId1"/></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
    path = D / "figures.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}" xmlns:wp="{A}/wordprocessingDrawing" xmlns:a="{A}/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f'<w:body>{para("Context", "Heading1")}{draw}{para("Figure 1: Context", "Caption")}</w:body></w:document>')
        z.writestr("word/_rels/document.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" '
                   'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/a.svg"/></Relationships>')
        z.writestr("word/media/a.svg", svg)
    both("kit-legibility", ["FILE", "--json"], path, '"printed_pt": 4.7', "Figure 1: Context", what="kit-legibility: a strict file's figures are measured")


def in_place():
    doc = F.docx(D / "Hub v1.docx", [("title", "Hub"), ("", "Version 1.2"), ("h1", "Purpose"), ("", "Retire the host.")], footer="Hub, Version 1.2")
    twin = both("kit-inplace", ["begin", "FILE"], doc, "1.2", what="kit-inplace begin: a strict file's version is read from its cover")
    edited = strict(F.docx(D / "scratch" / "Hub v1.docx", [("title", "Hub"), ("", "Version 1.3"), ("h1", "Purpose"), ("", "Retire the host by March.")], footer="Hub, Version 1.3"))
    r = run("kit-inplace", "diff", twin, "--from", edited)
    ok(r[0] == 0 and "March" in r[1] and "1.3" in r[1], "kit-inplace diff: its changes and its new version are shown", r)


def derive():
    items = [("title", "Hub"), ("h1", "Purpose"), ("", "Why."), ("h1", "Notes"), ("", "Inside only.")]
    plain = F.docx(D / "Master.docx", items)
    with zipfile.ZipFile(plain) as z:                         # headings whose IDs aren't Word's English ones, so only the styles part says what they are
        parts = {n: z.read(n).replace(b'"Heading1"', b'"Kop1"') for n in z.namelist()}
    with zipfile.ZipFile(plain, "w") as z:
        for n, data in parts.items():
            z.writestr(n, data)
    twin = strict(plain)
    for name, master, copy in (("master", twin, plain), ("copy", plain, twin)):
        m = TMP / f"{name}.json"
        m.write_text(json.dumps({"copies": {"main": {"file": str(copy), "drop": ["Notes"]}}}), encoding="utf-8")
        r = run("kit-derive", "build", master, "main", "--out", TMP / f"built-{name}.docx", "--manifest", m)
        built = TMP / f"built-{name}.docx"
        ok(not built.exists() or b"Inside only" not in zipfile.ZipFile(built).read("word/document.xml"), f"kit-derive: a strict {name}: a section left out never gets into the copy", r)
        ok(r[0] == 2 and "Strict Open XML" in r[2] and "Word Document (.docx)" in r[2] and not (TMP / f"built-{name}.docx").exists(), f"kit-derive: a strict {name} is refused, with what to do", r)


def readers():
    deck = strict(F.pptx(D / "hand.pptx", [("Status", ["Green"])]))
    slides, _hidden = kit_docextras.shown_slides(deck)
    ok("Green" in json.dumps(slides), "a strict deck's handout has its points", slides)
    doc = strict(F.docx(D / "label.docx", [("", "Text")], header="Classification: Restricted"))
    ok(any("Restricted" in lab for _w, lab in kit_second_opinion.word_label(doc)), "a classification in a strict file's header is seen before a second opinion", kit_second_opinion.word_label(doc))
    raw = b'xmlns="http://purl.oclc.org/ooxml/officeDocument/extendedProperties" T="http://purl.oclc.org/ooxml/officeDocument/relationships/customProperties"'
    ok(kit_doctext.usual(raw) == b'xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" T="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"',
       "the addresses spelled another way are too", kit_doctext.usual(raw))


def workbooks():
    folder = TMP / "Books"
    folder.mkdir()
    kit_xlsx.write(folder / "matrix.xlsx", [kit_xlsx.Sheet("Matrix", ["Requirement", "Evidence"], [["Quokka & sons", "a <b>"], ["Numbat", 12]]), kit_xlsx.Sheet("More", ["Other"], [["Bilby"]])])
    words = kit_libtext.text_xlsx(folder / "matrix.xlsx")
    ok(words.splitlines() == ["Requirement", "Evidence", "Quokka & sons", "a <b>", "Numbat", "Other", "Bilby"], "the words in a workbook's own cells are read, sheet by sheet", words)
    mixed = folder / "mixed.xlsx"
    with zipfile.ZipFile(mixed, "w") as z:
        z.writestr("xl/sharedStrings.xml", "<sst><si><t>Shared one</t></si></sst>")
        z.writestr("xl/worksheets/sheet10.xml", '<worksheet><c t="inlineStr"><is><t>Last</t></is></c><tableParts count="1"/></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", '<worksheet><c t="inlineStr"><is><r><rPr/><t>Two </t></r><r><t xml:space="preserve">runs</t></r></is></c><c><v>7</v></c></worksheet>')
    ok(kit_libtext.text_xlsx(mixed).splitlines() == ["Shared one", "Two runs", "Last"], "with the shared ones, in the sheets' order, and a cell's runs together", kit_libtext.text_xlsx(mixed))
    kit_xlsx.write(TMP / "Register.xlsx", [kit_xlsx.Sheet("Cover", ["Register"], [["Version 2.4"]])])
    r = run("kit-inplace", "begin", TMP / "Register.xlsx")
    ok(r[0] == 0 and "at version 2.4" in r[1], "kit-inplace: a version line in a workbook's own cells is found", r)
    run("kit-library", "add", "books", folder)
    r = run("kit-library", "index")
    ok("2 read" in r[1] and "matrix" in run("kit-library", "search", "quokka")[1], "search finds the workbook by them", r)
    db = sqlite3.connect(str(TMP / "kit/.install/library/index.db"))                 # as 1.9.13 left it: cataloged, with no words
    db.execute("UPDATE fts SET body=''")
    db.execute("UPDATE docs SET chars=0, status='no-text', indexed=indexed-1000")
    db.execute("DELETE FROM meta WHERE key='cells_since'")
    db.commit()
    db.close()
    ok("matrix" not in run("kit-library", "search", "quokka")[1], "(not in a catalog from before)")
    first, second = run("kit-library", "index"), run("kit-library", "index")
    ok("2 read" in first[1] and "0 read" in second[1] and "matrix" in run("kit-library", "search", "quokka")[1], "one cataloged before is read again, once, though it hasn't changed", (first, second))


D.mkdir()
for part in (comments, templates, legibility, in_place, derive, readers, workbooks):
    part()
print("all passed" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
