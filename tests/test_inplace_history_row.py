#!/usr/bin/env python3
"""Tests for kit-inplace history-row: the Document History row drafted from the archive copy and the edited scratch
copy: the next version, today's date in the table's own format, the author, a summary of the sections changed,
added, and removed, in the table's own column order; a standard row with no table; and a refusal with no record.

  python3 tests/test_inplace_history_row.py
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
TOOL = REPO / "shared/bin/kit-inplace"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-history-row-"))
(TMP / "kit/.install/shared/morning").mkdir(parents=True)
(TMP / "kit/.install/shared/morning/config").write_text('OWNER_NAME="Alex Rivera"\n')
ENV = dict(os.environ, KIT_DIR=str(TMP / "kit"), KIT_INPLACE_STATE=str(TMP / "state"), KIT_TODAY="2026-12-10")
LIB = TMP / "Library"
LIB.mkdir()
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def para(t):
    return f'<w:p><w:r><w:t xml:space="preserve">{t}</w:t></w:r></w:p>'


def heading(t):
    return f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{t}</w:t></w:r></w:p>'


def table(rows):
    return "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc>{para(c)}</w:tc>" for c in r) + "</w:tr>"
                                for r in rows) + "</w:tbl>"


def docx(path, sections, history):
    body = para("Payments Design") + para("Document History") + table(
        [["Version", "Date", "Description", "Author", "Approved by"]] + history)
    for title, paras in sections:
        body += heading(title) + "".join(para(x) for x in paras)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{body}</w:body></w:document>")
    return path


def run(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV,
                       timeout=60)
    return r.returncode, r.stdout + r.stderr


hist = [["1.1", "02-Nov-2026", "First draft", "Alex Rivera", ""]]
doc = docx(LIB / "Payments Design.docx", [("1 Scope", ["One zone."]), ("2 Network", ["Flat network."]),
                                           ("Appendix C", ["Old notes."])], hist)
code, out = run("history-row", doc)
ok(code == 1 and "no record" in out, "no record: begin first", out)
code, out = run("begin", doc, "--json")
ok(code == 0 and json.loads(out)["version"] == "1.1", "begin records version 1.1", out)
scratch = docx(TMP / "scratch.docx", [("1 Scope", ["One zone."]), ("2 Network", ["Segmented network with a DMZ."]),
                                      ("3 Monitoring", ["Alerts on every tier."])], hist)
code, out = run("history-row", doc, "--from", scratch, "--json")
j = json.loads(out) if code == 0 else {}
ok(j.get("header") == ["Version", "Date", "Description", "Author", "Approved by"], "the table's own columns", j)
ok(j.get("row", [None])[0] == "1.2" and j["row"][1] == "10-Dec-2026" and j["row"][3] == "Alex Rivera"
   and j["row"][4] == "", "next version, the table's date format, the owner as author, approval left blank", j)
ok(j.get("summary") == "Updated 2 Network; Added 3 Monitoring; Removed Appendix C.", "the summary of what changed",
   j.get("summary"))
code, out = run("history-row", doc, "--from", scratch, "--version", "2.0", "--author", "Sam Lee")
ok(code == 0 and "| 2.0 | 10-Dec-2026 | Updated 2 Network" in out and "Sam Lee" in out, "--version and --author", out)
iso = docx(LIB / "Other.docx", [("1 Scope", ["A."])], [["0.3", "2026-11-02", "Draft", "Alex", ""]])
run("begin", iso)
code, out = run("history-row", iso, "--json")
j = json.loads(out) if code == 0 else {}
ok(j.get("row", ["", ""])[1] == "2026-12-10" and j.get("summary") == "No content change found.",
   "ISO dates stay ISO; no change says so", j)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-inplace history-row tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
