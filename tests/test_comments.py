#!/usr/bin/env python3
"""Tests for kit-comments (1.8.15): list a Word document's comments (open and resolved, replies under their comment,
the text each is on), strip the resolved ones into a copy (a resolved thread goes with its replies; open comments
keep their anchors; the comment parts and their ids go too; the text is the same; the original is untouched),
--all, nothing to strip, a deck's newer comments listed, and the refusals. Synthetic files only.

  python3 tests/test_comments.py
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "shared"))
import docfixtures as F  # noqa: E402
import kit_doctext  # noqa: E402

TOOL = REPO / "shared/bin/kit-comments"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-comments-"))
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    return r.returncode, r.stdout, r.stderr


NSD = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
       'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml" '
       'xmlns:w16cid="http://schemas.microsoft.com/office/word/2016/wordml/cid" '
       'xmlns:w16cex="http://schemas.microsoft.com/office/word/2018/wordml/cex"')


def ref(i):
    return f'<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:commentReference w:id="{i}"/></w:r>'


def cm(i, para, author, text):
    return (f'<w:comment w:id="{i}" w:author="{author}" w:date="2026-12-01T10:00:00Z" w:initials="X">'
            f'<w:p w14:paraId="{para}"><w:r><w:t>{text}</w:t></w:r></w:p></w:comment>')


BODY = ('<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Purpose</w:t></w:r></w:p>'
        '<w:p><w:commentRangeStart w:id="0"/><w:commentRangeStart w:id="1"/><w:r><w:t>Retire the legacy host.</w:t>'
        '</w:r><w:commentRangeEnd w:id="0"/>' + ref(0) + '<w:commentRangeEnd w:id="1"/>' + ref(1) +
        '<w:r><w:t xml:space="preserve"> It runs on </w:t></w:r><w:commentRangeStart w:id="2"/><w:r><w:t>Server 2012'
        '</w:t></w:r><w:commentRangeEnd w:id="2"/>' + ref(2) + '<w:r><w:t>.</w:t></w:r></w:p>')
PARTS = {
    "word/comments.xml": f'<?xml version="1.0"?><w:comments {NSD}>' + cm(0, "0A000001", "SRE lead", "Which host?")
    + cm(1, "0A000002", "Alex", "Done: the transfer host.") + cm(2, "0A000003", "CISO delegate",
                                                                  "Is 2012 still supported?") + "</w:comments>",
    "word/commentsExtended.xml": f'<?xml version="1.0"?><w15:commentsEx {NSD}><w15:commentEx w15:paraId="0A000001" '
    'w15:done="1"/><w15:commentEx w15:paraId="0A000002" w15:paraIdParent="0A000001" w15:done="0"/><w15:commentEx '
    'w15:paraId="0A000003" w15:done="0"/></w15:commentsEx>',
    "word/commentsIds.xml": f'<?xml version="1.0"?><w16cid:commentsIds {NSD}><w16cid:commentId w16cid:paraId="0A000001" '
    'w16cid:durableId="11111111"/><w16cid:commentId w16cid:paraId="0A000002" w16cid:durableId="22222222"/>'
    '<w16cid:commentId w16cid:paraId="0A000003" w16cid:durableId="33333333"/></w16cid:commentsIds>',
    "word/commentsExtensible.xml": f'<?xml version="1.0"?><w16cex:commentsExtensible {NSD}><w16cex:commentExtensible '
    'w16cex:durableId="11111111"/><w16cex:commentExtensible w16cex:durableId="22222222"/><w16cex:commentExtensible '
    'w16cex:durableId="33333333"/></w16cex:commentsExtensible>',
}
doc = F.docx(TMP / "Payments IA v1.3.docx", [], comments=PARTS, raw_body=BODY)
before = hashlib.sha256(doc.read_bytes()).hexdigest()

rc, out, err = run("list", doc)
ok(rc == 0 and "3 comments, 1 open, 2 resolved" in out, "list counts open and resolved", out + err)
lines = out.splitlines()
ok(lines[1].startswith("- [resolved] SRE lead, 2026-12-01 on \"Retire the legacy host.\": Which host?")
   and lines[2].startswith("    - [resolved] Alex") and lines[3].startswith("- [open] CISO delegate"),
   "replies sit under their comment and share its state; each shows the text it's on", out)
rc, out, _ = run("list", doc, "--open")
ok("CISO delegate" in out and "SRE lead" not in out, "--open", out)
rc, out, _ = run("list", doc, "--resolved", "--json")
j = json.loads(out)
ok([c["author"] for c in j] == ["SRE lead", "Alex"] and all(c["done"] for c in j), "--resolved --json", j)

clean = TMP / "out/Payments IA v1.3 for approval.docx"
rc, out, err = run("strip", doc, "--out", clean)
ok(rc == 0 and "removed 2 resolved comments (1 thread) and kept 1 open" in out, "strip removes the resolved thread",
   out + err)
ok(hashlib.sha256(doc.read_bytes()).hexdigest() == before, "the original is untouched")
z = zipfile.ZipFile(clean)
body = z.read("word/document.xml").decode()
ok('w:id="0"' not in body and 'w:id="1"' not in body and body.count('w:id="2"') == 3,
   "the resolved anchors go; the open comment keeps its three", body[-600:])
ok("Which host?" not in z.read("word/comments.xml").decode() and "Is 2012" in z.read("word/comments.xml").decode(),
   "the comments part keeps only the open comment")
ok("0A000001" not in z.read("word/commentsExtended.xml").decode() and "11111111" not in
   z.read("word/commentsIds.xml").decode() and "22222222" not in z.read("word/commentsExtensible.xml").decode()
   and "33333333" in z.read("word/commentsExtensible.xml").decode(), "their ids go from every comment part")
text_before = [b.text for b in kit_doctext.blocks(doc)]
text_after = [b.text for b in kit_doctext.blocks(clean)]
ok(text_before == text_after, "the document's text is the same", (text_before, text_after))
rc, out, _ = run("list", clean)
ok("1 comment, 1 open, 0 resolved" in out, "the copy lists the open one only", out)
rc, out, _ = run("strip", clean, "--out", TMP / "again.docx")
ok(rc == 1 and "no resolved comments to remove; nothing written" in out and not (TMP / "again.docx").exists(),
   "nothing to strip: exit 1, nothing written", out)
rc, out, _ = run("strip", doc, "--out", TMP / "none.docx", "--all")
z2 = zipfile.ZipFile(TMP / "none.docx")
ok(rc == 0 and "removed 3 comments (2 threads) and kept 0 open" in out and "commentRange" not in
   z2.read("word/document.xml").decode(), "--all removes every comment and anchor", out)
rc, out, err = run("strip", doc, "--out", doc)
ok(rc == 2 and "never changed" in err, "--out can't be the file itself", err)

# a deck's newer (threaded) comments
deck = F.pptx(TMP / "deck.pptx", [("Status", ["Green"])])
with zipfile.ZipFile(deck, "a") as zz:
    zz.writestr("ppt/authors.xml", '<p188:authorLst xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/'
                '8/main"><p188:author id="{A1}" name="PMO lead" initials="PL" userId="x" providerId="None"/>'
                "</p188:authorLst>")
    zz.writestr("ppt/comments/modernComment_100_1.xml",
                '<p188:cmLst xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p188:cm id="{C1}" authorId="{A1}" '
                'created="2026-12-02T09:00:00.000" status="resolved"><p188:txBody><a:bodyPr/><a:p><a:r><a:t>Fix the '
                'date</a:t></a:r></a:p></p188:txBody></p188:cm><p188:cm id="{C2}" authorId="{A1}" '
                'created="2026-12-03T09:00:00.000"><p188:txBody><a:bodyPr/><a:p><a:r><a:t>Add the cost</a:t></a:r>'
                "</a:p></p188:txBody></p188:cm></p188:cmLst>")
rc, out, err = run("list", deck)
ok(rc == 0 and "2 comments, 1 open, 1 resolved" in out and "[resolved] PMO lead, 2026-12-02: Fix the date" in out,
   "a deck's comments, with who and whether resolved", out + err)
rc, out, err = run("strip", deck, "--out", TMP / "d2.pptx")
ok(rc == 2 and "resolve and delete a deck's comments in PowerPoint" in err, "strip is for Word documents", err)
rc, out, err = run("list", TMP / "missing.docx")
ok(rc == 2 and "no such file" in err, "a missing file: exit 2", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-comments tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
