#!/usr/bin/env python3
"""Tests for kit-bundle, version bundle publishing (1.8.18): copies found by name (versions, dates, and words like
clean stripped; signed copies never written; archive/ never looked in); the plan changes nothing; a copy open in Office
or a stale PDF blocks everything; a clean copy needs a clean source; another library's copy keeps its own Document ID
and columns; --yes writes every copy in place (file ID kept, archive copy made) and logs it; a PDF that isn't
SOURCE's is refused; --new; check; log. Throwaway Word packages and hand-made PDFs.

  python3 tests/test_bundle.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-bundle"
PDFTOTEXT = shutil.which("pdftotext")
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-bundle-"))
ENV = dict(os.environ, KIT_DIR=str(TMP / "kit"), KIT_INPLACE_STATE=str(TMP / "state"), PYTHONUTF8="1")
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CT = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
      'content-types"><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" '
      'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>{extra}</Types>')
RELS = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        'relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="word/document.xml"/>{extra}</Relationships>')


def sp(doc_id, column):
    ns = "0a1b2c3d-0000-4000-8000-000000000001"
    return ('<p:properties xmlns:p="http://schemas.microsoft.com/office/2006/metadata/properties"><documentManagement>'
            f'<_dlc_DocId xmlns="{ns}">{doc_id}</_dlc_DocId><_dlc_DocIdUrl xmlns="{ns}"><Url>https://example.invalid/'
            f'DocIdRedir.aspx?ID={doc_id}</Url><Description>{doc_id}</Description></_dlc_DocIdUrl>'
            f'<Library_x0020_Column xmlns="{ns}">{column}</Library_x0020_Column></documentManagement></p:properties>')


def custom(props):
    body = "".join(f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{i + 2}" name="{n}">'
                   f'<vt:lpwstr>{v}</vt:lpwstr></property>' for i, (n, v) in enumerate(props.items()))
    return ('<?xml version="1.0" encoding="UTF-8"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/'
            '2006/custom-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            f'{body}</Properties>')


def docx(path, version, doc_id=None, column="Architecture", tracked=False, props=None, sp_block=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = f'<w:p><w:r><w:t>Orders GDS</w:t></w:r></w:p><w:p><w:r><w:t>Version {version}</w:t></w:r></w:p>'
    if tracked:
        body += '<w:p><w:ins w:id="1" w:author="A"><w:r><w:t>Added text</w:t></w:r></w:ins></w:p>'
    parts = {"[Content_Types].xml": CT.format(extra='<Override PartName="/docProps/custom.xml" ContentType="'
                                                    'application/vnd.openxmlformats-officedocument.custom-properties'
                                                    '+xml"/>' if props is not None else ""),
             "_rels/.rels": RELS.format(extra='<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/'
                                              'officeDocument/2006/relationships/custom-properties" Target="docProps/'
                                              'custom.xml"/>' if props is not None else ""),
             "word/document.xml": f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'}
    if doc_id and sp_block:
        parts["customXml/item1.xml"] = sp(doc_id, column)
    if props is not None:
        parts["docProps/custom.xml"] = custom(props)
    with zipfile.ZipFile(str(path), "w") as z:
        for n, d in parts.items():
            z.writestr(n, d)
    return path


def pdf(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R"
            b" >> >> >>", b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    path.write_bytes(out)
    return path


def run(*a, env=None):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True,
                       env=dict(ENV, **(env or {})), timeout=120, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


sys.path.insert(0, str(REPO / "shared/bin"))
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402

loader = importlib.machinery.SourceFileLoader("kb", str(TOOL))
spec = importlib.util.spec_from_loader("kb", loader)
kb = importlib.util.module_from_spec(spec)
loader.exec_module(kb)

for a_, b_ in (("Orders GDS v1.3.docx", "Orders GDS.docx"), ("Orders GDS v1.3.docx", "Orders GDS (clean).docx"),
               ("Orders_GDS_v1.3.docx", "Orders GDS v1.2.pdf"), ("Orders GDS 2026-12-11.docx", "Orders GDS - Final.pdf"),
               ("Orders GDS v1.3.docx", "Orders GDS - signed.pdf")):
    ok(kb.family(pathlib.Path(a_)) == kb.family(pathlib.Path(b_)), f"same document: {a_} / {b_}",
       (kb.family(pathlib.Path(a_)), kb.family(pathlib.Path(b_))))
ok(kb.family(pathlib.Path("Orders GDS v1.3.docx")) != kb.family(pathlib.Path("Orders IA v1.0.docx")),
   "a different document")

WORK, LIBA, LIBB, NEWF = TMP / "work", TMP / "Library A" / "Orders", TMP / "Library B" / "Review", TMP / "ARB"
NEWF.mkdir(parents=True)
src = docx(WORK / "Orders GDS v1.3.docx", "1.3", "DOC-1", tracked=True, props={"_dlc_DocId": "DOC-1", "Owner": "Arch"})
a_doc = docx(LIBA / "Orders GDS.docx", "1.2", "DOC-1", props={"_dlc_DocId": "DOC-1", "Owner": "Arch"})
a_pdf = pdf(LIBA / "Orders GDS.pdf", "Orders GDS Version 1.2")
b_doc = docx(LIBB / "Orders GDS v1.2.docx", "1.2", "DOC-9", column="Review board",
             props={"_dlc_DocId": "DOC-9", "Owner": "Board"})
b_clean = docx(LIBB / "Orders GDS (clean).docx", "1.2", "DOC-10", column="Review board")
b_signed = pdf(LIBB / "Orders GDS - signed.pdf", "Orders GDS Version 1.1 signed")
docx(LIBA / "archive" / "Orders GDS v1.1.docx", "1.1", "DOC-1")
other = docx(LIBA / "Orders IA.docx", "2.0", "DOC-2")
snap = {p: (p.read_bytes(), os.stat(p).st_ino) for p in (a_doc, a_pdf, b_doc, b_clean, b_signed, other)}

rc, out, err = run(src, "--to", LIBA, "--to", LIBB)
ok(rc == 1 and "BLOCKED: a clean copy, and SOURCE has tracked changes: give --clean FILE" in out
   and "1 of 4 blocked: nothing is written" in out, "the plan: a clean copy blocks while SOURCE has tracked changes",
   out + err)
ok("Orders GDS - signed.pdf" in out and "never written" in out and "Orders IA" not in out
   and "v1.1.docx" not in out, "signed copies skipped; other documents and archive/ left out", out)
ok("its name says v1.2; the name is kept, the content becomes 1.3" in out and "its own Document ID and library columns "
   "are kept" in out, "notes: an old version in a name, another library's copy", out)
ok(all(p.read_bytes() == b and os.stat(p).st_ino == i for p, (b, i) in snap.items())
   and not (LIBA / "archive" / "Orders GDS v1.2.docx").exists(), "the plan changes nothing", out)

clean = docx(WORK / "Orders GDS v1.3 clean.docx", "1.3", "DOC-1", props={"_dlc_DocId": "DOC-1", "Owner": "Arch"})
lock = LIBA / "~$ders GDS.docx"
lock.write_text("lock")
rc, out, err = run(src, "--to", LIBA, "--to", LIBB, "--clean", clean, "--yes",
                   env={"KIT_BUNDLE_PDF": str(pdf(TMP / "new.pdf", "Orders GDS Version 1.3"))})
ok(rc == 1 and "BLOCKED: open in Office" in out and all(p.read_bytes() == b for p, (b, _) in snap.items())
   and not (LIBB / "archive").exists(), "a copy open in Office: nothing written, no archive copies", out + err)
lock.unlink()

if PDFTOTEXT:
    rc, out, err = run(src, "--to", LIBA, "--to", LIBB, "--clean", clean, "--yes",
                       env={"KIT_BUNDLE_PDF": str(pdf(TMP / "old.pdf", "Orders GDS Version 1.1"))})
    ok(rc == 1 and "nothing written: the PDF says version 1.1, and SOURCE is 1.3" in out
       and all(p.read_bytes() == b for p, (b, _) in snap.items()), "a PDF that isn't SOURCE's: nothing written",
       out + err)
else:
    print("skip a PDF that isn't SOURCE's: pdftotext isn't installed to read it")

new_pdf = pdf(TMP / "new.pdf", "Orders GDS Version 1.3")
rc, out, err = run(src, "--to", LIBA, "--to", LIBB, "--clean", clean, "--new", NEWF, "--yes",
                   env={"KIT_BUNDLE_PDF": str(new_pdf)})
ok(rc == 0 and "6 of 6 published" in out, "--yes publishes every copy", out + err)
ok(PDFTOTEXT or "the PDF's version wasn't checked" in out, "without pdftotext, the report says the PDF wasn't read",
   out)
ok(a_doc.read_bytes() == src.read_bytes() and os.stat(a_doc).st_ino == snap[a_doc][1],
   "the same library's copy: SOURCE's bytes, written in place", out)
ok(a_pdf.read_bytes() == new_pdf.read_bytes() and os.stat(a_pdf).st_ino == snap[a_pdf][1], "its PDF, in place", out)
sys.path.insert(0, str(REPO / "shared/bin"))
ipl = kb.ip
ok(ipl.doc_id(b_doc)["id"] == "DOC-9" and "Review board" in zipfile.ZipFile(b_doc).read("customXml/item1.xml").decode()
   and "Version 1.3" in zipfile.ZipFile(b_doc).read("word/document.xml").decode()
   and os.stat(b_doc).st_ino == snap[b_doc][1], "another library's copy: new content, its own ID and columns", out)
cp = kb.ip.custom_props(b_doc)
ok(cp.get("_dlc_DocId") == "DOC-9" and cp.get("Owner") == "Arch", "its custom properties: SOURCE's, its own ID",
   cp)
ok(kb.ip.doc_id(b_clean)["id"] == "DOC-10" and b"<w:ins" not in zipfile.ZipFile(b_clean).read("word/document.xml"),
   "the clean copy from --clean, with its own ID", out)
ok(b_signed.read_bytes() == snap[b_signed][0], "the signed copy untouched", out)
ok((LIBA / "archive" / "Orders GDS v1.2.docx").read_bytes() == snap[a_doc][0]
   and (LIBA / "archive" / "Orders GDS v1.2.pdf").read_bytes() == snap[a_pdf][0]
   and (LIBB / "archive" / "Orders GDS v1.2 v1.2.docx").read_bytes() == snap[b_doc][0],
   "archive copies of what each copy was", sorted(str(p) for p in TMP.rglob("archive/*")))
ok((NEWF / "Orders GDS v1.3.docx").read_bytes() == src.read_bytes() and (NEWF / "Orders GDS v1.3.pdf").is_file(),
   "--new: a first copy and its PDF", out)
ok("1.2 -> 1.3" in out and "file ID kept; Document ID kept (DOC-9)" in out, "the identity report", out)

rc, out, _ = run("log", "--json")
log = json.loads(out)
ok(len(log) == 1 and log[0]["version"] == "1.3" and len(log[0]["copies"]) == 6 and all(c["ok"] for c in
   log[0]["copies"]), "the publish log", log)
ok(oct(os.stat(TMP / "kit/.install/logs/bundle-publish.jsonl").st_mode & 0o777) == "0o600" or os.name == "nt",
   "the log is owner-only")
rc, out, _ = run("check", LIBA, LIBB)
ok(rc == 0 and "orders gds: " in out and "to look at" not in out.split("orders ia")[0], "check: the bundle agrees", out)
pdf(LIBA / "Orders GDS.pdf", "Orders GDS Version 1.2")
rc, out, _ = run("check", LIBA)
if PDFTOTEXT:
    ok(rc == 1 and "Orders GDS.pdf is at 1.2, behind 1.3" in out, "check: a PDF that trails its Word copy", out)
else:
    ok(rc == 0 and "pdftotext isn't installed" in out, "check without pdftotext: says the PDFs weren't read", out)
rc, _, err = run(src)
ok(rc == 2 and "--to" in err, "usage: no folders", err)

# carrying identity in the other shapes: an older copy with its ID only in the custom properties (SOURCE has none
# of its own), and a copy with no Document ID at all
s2 = docx(TMP / "s2" / "Plan v2.0.docx", "2.0", "DOC-1")
t2 = docx(TMP / "t2" / "Plan.docx", "1.0", None, props={"_dlc_DocId": "DOC-5", "_dlc_DocIdUrl": "https://x/DOC-5"})
out2 = kb.for_copy(s2, t2, TMP / "o2.docx")
z2 = zipfile.ZipFile(out2)
ok(kb.ip.doc_id(out2) == {"id": "DOC-5", "url": "https://x/DOC-5"} and "docProps/custom.xml" in z2.namelist()
   and b"custom.xml" in z2.read("[Content_Types].xml") and b"custom-properties" in z2.read("_rels/.rels"),
   "an ID only in custom properties: the part added and declared", kb.ip.doc_id(out2))
t3 = docx(TMP / "t3" / "Plan.docx", "1.0", None)
out3 = kb.for_copy(s2, t3, TMP / "o3.docx")
ok(kb.ip.doc_id(out3) is None and b"Architecture" in zipfile.ZipFile(out3).read("customXml/item1.xml"),
   "a copy with no Document ID: SOURCE's ID taken out, its other columns kept", kb.ip.doc_id(out3))
t4 = docx(TMP / "t4" / "Plan.docx", "1.0", "DOC-7")
s4 = docx(TMP / "s4" / "Plan v2.0.docx", "2.0", None)
try:
    kb.for_copy(s4, t4, TMP / "o4.docx")
    ok(False, "a SOURCE with no SharePoint block can't carry an ID")
except kb.Blocked as e:
    ok("no SharePoint block" in str(e), "a SOURCE with no SharePoint block can't carry an ID", e)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-bundle tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
