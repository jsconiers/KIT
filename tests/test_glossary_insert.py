#!/usr/bin/env python3
"""Tests kit-glossary insert, the executive glossary put into a copy of a document (1.8.17): the terms the document
uses, in place of the table under its Glossary heading (the header row and the rows' formatting kept, columns found
by their headers), a table added under a Glossary heading that has none, a Glossary section added at the end when
there's no heading, Markdown too, --all, the document itself never changed, the Word file's namespaces and other
parts kept, and the refusals. Synthetic documents only.

  python3 tests/test_glossary_insert.py
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "shared"))
import docfixtures as F  # noqa: E402
import kit_doctext as dtx  # noqa: E402

TOOL = REPO / "shared/bin/kit-glossary"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-glossary-insert-"))
KIT, LIB = TMP / "kit", TMP / "library"
PROJ = LIB / "artifacts/payments-hub"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n")
(PROJ / "glossary.md").write_text(
    "# Glossary: payments-hub\n\n| Term | Meaning | Also written | Avoid | Source |\n|---|---|---|---|---|\n"
    "| failover | Switching to the standby site | | fail-over | IA |\n"
    "| KMS | Key Management Service | | | IA |\n"
    "| Zero Trust | Never trust, always verify | | | GDS |\n"
    "| Landing zone | The account baseline | | | |\n"
    "| R&D | Research & development | | | |\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=120,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def doc_xml(path):
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml").decode("utf-8")


HEADER_ROW = ('<w:tr><w:trPr><w:tblHeader/></w:trPr>'
              '<w:tc><w:tcPr><w:tcW w:w="2000" w:type="dxa"/><w:shd w:val="clear" w:fill="1F3864"/></w:tcPr>'
              '<w:p><w:r><w:rPr><w:b/><w:color w:val="FFFFFF"/></w:rPr><w:t>Acronym</w:t></w:r></w:p></w:tc>'
              '<w:tc><w:tcPr><w:tcW w:w="5000" w:type="dxa"/><w:shd w:val="clear" w:fill="1F3864"/></w:tcPr>'
              '<w:p><w:r><w:rPr><w:b/><w:color w:val="FFFFFF"/></w:rPr><w:t>Definition</w:t></w:r></w:p></w:tc>'
              '<w:tc><w:tcPr><w:tcW w:w="2000" w:type="dxa"/><w:shd w:val="clear" w:fill="1F3864"/></w:tcPr>'
              '<w:p><w:r><w:rPr><w:b/><w:color w:val="FFFFFF"/></w:rPr><w:t>Source</w:t></w:r></w:p></w:tc></w:tr>')
DATA_ROW = ('<w:tr><w:tc><w:tcPr><w:tcW w:w="2000" w:type="dxa"/></w:tcPr><w:p><w:pPr><w:spacing w:after="0"/></w:pPr>'
            '<w:r><w:rPr><w:sz w:val="18"/></w:rPr><w:t>OLD</w:t></w:r></w:p></w:tc>'
            '<w:tc><w:tcPr><w:tcW w:w="5000" w:type="dxa"/></w:tcPr><w:p><w:r><w:rPr><w:sz w:val="18"/></w:rPr>'
            '<w:t>An old term</w:t></w:r></w:p></w:tc>'
            '<w:tc><w:tcPr><w:tcW w:w="2000" w:type="dxa"/></w:tcPr><w:p><w:r><w:rPr><w:sz w:val="18"/></w:rPr>'
            '<w:t>v0.1</w:t></w:r></w:p></w:tc></w:tr>')
APPENDIX_TABLE = '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Keep me</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
src = F.docx(PROJ / "drafts/Payments hub exec summary.docx", [
    ("title", "Payments hub: executive summary"), ("h1", "1 Summary"),
    ("p", "Keys stay in the KMS. Failover is automatic, and the design follows Zero Trust. R&D signed off."),
    ("h1", "9 Glossary"), ("p", "Terms used in this summary."),
    ("raw", f"<w:tbl><w:tblPr><w:tblW w:w=\"9000\" w:type=\"dxa\"/></w:tblPr><w:tblGrid><w:gridCol w:w=\"2000\"/>"
            f"<w:gridCol w:w=\"5000\"/><w:gridCol w:w=\"2000\"/></w:tblGrid>{HEADER_ROW}{DATA_ROW}{DATA_ROW}</w:tbl>"),
    ("h1", "10 Appendix"), ("raw", APPENDIX_TABLE)])
# Word's own namespaces and the Ignorable list must survive the edit.
with zipfile.ZipFile(src) as z:
    parts = {n: z.read(n) for n in z.namelist()}
x = parts["word/document.xml"].decode()
x = x.replace("<w:document ", '<w:document xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
                               'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14" ', 1)
parts["word/document.xml"] = x.encode()
parts["word/numbering.xml"] = b'<?xml version="1.0"?><w:numbering xmlns:w="http://schemas.openxmlformats.org/' \
                              b'wordprocessingml/2006/main"/>'
with zipfile.ZipFile(src, "w", zipfile.ZIP_DEFLATED) as z:
    for n, d in parts.items():
        z.writestr(n, d)
before = src.read_bytes()

out1 = TMP / "out/exec summary with glossary.docx"
rc, out, err = run("insert", "payments-hub", src.name, "--out", out1)
ok(rc == 0 and "replaced the table under \"9 Glossary\" (4 terms; it had 2 rows)" in out, "the table replaced",
   (rc, out, err))
ok(src.read_bytes() == before, "the document itself unchanged")
nx = doc_xml(out1)
ok('mc:Ignorable="w14"' in nx and 'xmlns:w14=' in nx and "ns0:" not in nx, "Word's namespaces kept", nx[:400])
with zipfile.ZipFile(out1) as z:
    ok("word/numbering.xml" in z.namelist() and z.testzip() is None, "the other parts kept, the file whole")
tbl = re.search(r"<w:tbl>.*?</w:tbl>", nx[nx.index("9 Glossary"):], re.S).group(0)
rows = re.findall(r"<w:tr>.*?</w:tr>", tbl, re.S)
ok(len(rows) == 5 and rows[0] == HEADER_ROW, "the header row kept as it was", rows[0] if rows else tbl)
texts = [re.findall(r"<w:t[^>]*>([^<]*)</w:t>", r) for r in rows[1:]]
ok(texts == [["failover", "Switching to the standby site"], ["KMS", "Key Management Service"],
             ["R&amp;D", "Research &amp; development"], ["Zero Trust", "Never trust, always verify"]],
   "the terms the document uses, sorted, under Acronym and Definition; Source left blank", texts)
ok(all(r.count('<w:sz w:val="18"/>') == 2 and '<w:spacing w:after="0"/>' in r and 'w:w="5000"' in r for r in rows[1:]),
   "each row keeps the rows' formatting", rows[1:2])
ok("Landing zone" not in nx and "OLD" not in nx and "Keep me" in nx, "unused terms and the old rows out; the "
   "appendix's table untouched")
blocks = dtx.blocks(out1)
ok(any(b.kind == "row" and "Key Management Service" in b.text for b in blocks), "Kit reads the new table back")

# A Glossary heading with no table, then no heading at all; Markdown; --all.
src2 = F.docx(PROJ / "drafts/IA brief.docx", [("h1", "Summary"), ("p", "The KMS holds the keys."),
                                              ("h1", "Glossary"), ("p", "To come."), ("h1", "Next steps"),
                                              ("p", "Approve.")])
out2 = TMP / "out/IA brief glossary.docx"
rc, out, err = run("insert", "payments-hub", src2, "--out", out2)
nx = doc_xml(out2)
ok(rc == 0 and "added a table under \"Glossary\" (1 term)" in out
   and nx.index("To come.") < nx.index("Key Management Service") < nx.index("Next steps"),
   "a table added under a Glossary heading that has none", (out, err))
src3 = F.docx(PROJ / "drafts/Note.docx", [("h1", "Summary"), ("p", "Zero Trust applies; failover is tested.")])
out3 = TMP / "out/Note.docx"
rc, out, err = run("insert", "payments-hub", src3, "--out", out3, "--heading", "Terms")
nx = doc_xml(out3)
ok(rc == 0 and "added a \"Terms\" section at the end (2 terms)" in out and
   nx.index("failover is tested") < nx.index('<w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t xml:space="preserve">Terms')
   < nx.index("Never trust") < nx.index("<w:sectPr"), "a section added at the end, before the page settings",
   (out, err))
md = PROJ / "drafts/summary.md"
md.write_text("# Summary\n\nThe KMS and Zero Trust.\n\n## Glossary\n\n| Term | Meaning |\n|---|---|\n| X | old |\n\n"
              "## Next\n\nDone.\n")
out4 = TMP / "out/summary.md"
rc, out, err = run("insert", "payments-hub", md, "--out", out4)
t4 = out4.read_text()
ok(rc == 0 and "| KMS | Key Management Service |" in t4 and "| X | old |" not in t4 and t4.index("Zero Trust |") <
   t4.index("## Next") and "it had 1 row)" in out, "Markdown: the table under the heading replaced", (out, t4))
rc, out, _ = run("insert", "payments-hub", md, "--out", out4, "--all", "--force")
ok(rc == 0 and "| Landing zone | The account baseline |" in out4.read_text(), "--all puts in every term", out)

# Refusals.
rc, _, err = run("insert", "payments-hub", src, "--out", src)
ok(rc == 2 and "never changes the document itself" in err, "--out the document itself refused", err)
rc, _, err = run("insert", "payments-hub", src.name, "--out", out1)
ok(rc == 2 and "--force replaces it" in err, "an existing --out kept without --force", err)
(PROJ / "drafts/empty.md").write_text("# Hello\n\nNothing here.\n")
rc, _, err = run("insert", "payments-hub", "empty.md", "--out", TMP / "out/e.md")
ok(rc == 2 and "uses none of the glossary's 5 terms" in err, "a document that uses no term", err)
rc, _, err = run("insert", "payments-hub", src.name, "--out", TMP / "out/x.md")
ok(rc == 2 and "should be a .docx file" in err, "--out of another type refused", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-glossary insert tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
