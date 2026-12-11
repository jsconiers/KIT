#!/usr/bin/env python3
"""Tests for kit-cover (1.8.15): a document whose cover, footer, properties (Title, Version, DocVersion), and
Document History agree passes; one where they don't fails on each disagreement; template text left in the
properties, a footer, or the body ("Base Template", "PROJECT NAME", "Document Title") and a content control still
showing its placeholder are caught; warnings for an empty or different Title property and a cover date that isn't
the newest history row's; a deck's first slide; the template the file names; JSON; exit codes 0, 1, 3, and 2; and
the file is never changed. Synthetic files only.

  python3 tests/test_cover.py
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as F  # noqa: E402

TOOL = REPO / "shared/bin/kit-cover"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-cover-"))
ENV = dict(os.environ, KIT_TODAY="2026-12-10", PYTHONDONTWRITEBYTECODE="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    return r.returncode, r.stdout, r.stderr


HIST = ["Version", "Date", "Description", "Author"]
good = F.docx(TMP / "good.docx", [
    ("title", "Payments hub IA"), ("p", "Version: 1.3"), ("p", "Date: 10-Dec-2026"), ("p", "Document History"),
    ("table", [HIST, ["1.2", "02-Nov-2026", "Draft", "Alex"], ["1.3", "10-Dec-2026", "Review fixes", "Alex"]]),
    ("h1", "Purpose"), ("p", "Retire the host.")],
    core={"title": "Payments hub IA", "version": "1.3"}, custom={"DocVersion": "1.3"},
    footer="Payments hub IA | Version 1.3 | Internal", app={"Template": "IA-template-v3.dotx"})
rc, out, err = run(good)
ok(rc == 0 and "Nothing to fix." in out, "a document that agrees with itself: exit 0", out + err)
ok("version 1.3 wherever it's stated" in out and "property 'DocVersion'" in out and "a footer" in out
   and "the Document History table" in out, "it says where the version was found", out)
ok("the Title property matches the cover: \"Payments hub IA\"" in out
   and "the cover's date matches the newest Document History row (10-Dec-2026)" in out,
   "title and dates agree", out)
ok("info  built on the template IA-template-v3.dotx" in out, "the template it names", out)

bad = F.docx(TMP / "bad.docx", [
    ("title", "Payments hub IA"), ("p", "Version: 1.3"), ("p", "Date: 02-Nov-2026"), ("p", "Document History"),
    ("table", [HIST, ["1.2", "02-Nov-2026", "Draft", "Alex"]]),
    ("cc", "Click or tap here to enter text."), ("h1", "Purpose"), ("p", "Retire the host for PROJECT NAME.")],
    core={"title": "Base Template", "subject": "PROJECT NAME"}, custom={"DocVersion": "1.2"},
    footer="Document Title | Version 1.3", app={"Template": "Normal.dotm"})
before = hashlib.sha256(bad.read_bytes()).hexdigest()
rc, out, err = run(bad)
ok(rc == 1 and "Fix the FAIL lines" in out, "something to fix: exit 1", out + err)
ok("FAIL  the document doesn't agree on its version: 1.2 (document property 'DocVersion'); 1.3 (a Version line in "
   "the cover); 1.3 (a Version line in a footer); 1.2 (the Document History table)" in out,
   "the version disagreement, place by place", out)
ok("template text in the Title property: \"Base Template\"" in out
   and "template text in the Subject property: \"PROJECT NAME\"" in out, "leftovers in the properties", out)
ok("template text in a footer: \"Document Title\"" in out, "a leftover in the footer", out)
ok("template text in the body (Purpose): \"PROJECT NAME\"" in out, "a leftover in the body, with its section", out)
ok(out.count("Click or tap here to enter text") == 1
   and "a content control in the body still shows its placeholder text" in out,
   "a content control showing its placeholder, reported once", out)
ok("Word's blank template, not the team's" in out, "built on Normal.dotm is pointed out", out)
ok("the Title property matches" not in out, "a leftover title isn't also called a match", out)
ok(hashlib.sha256(bad.read_bytes()).hexdigest() == before, "the file isn't changed")

warn = F.docx(TMP / "warn.docx", [
    ("title", "Payments hub IA"), ("p", "Version: 1.3"), ("p", "Date: 01-Dec-2026"), ("p", "Document History"),
    ("table", [HIST, ["1.3", "12-Dec-2026", "Review fixes", "Alex"]]), ("h1", "Purpose"), ("p", "Retire it.")],
    core={"version": "1.3"})
rc, out, err = run(warn)
ok(rc == 3 and "Warnings only." in out, "warnings only: exit 3", out + err)
ok("WARN  the Title property is empty" in out and "the cover says \"Payments hub IA\"" in out, "an empty Title", out)
ok("WARN  a Document History row is dated 12-Dec-2026, after today" in out, "a row dated after today", out)
ok("WARN  the cover's date (01-Dec-2026) isn't the newest Document History row's (12-Dec-2026)" in out,
   "the cover's date against the history", out)
other = F.docx(TMP / "other.docx", [("title", "Payments hub IA"), ("p", "Version: 1.0")],
               core={"title": "Card vault GDS"})
rc, out, _ = run(other)
ok(rc == 3 and "the Title property says \"Card vault GDS\" but the cover says \"Payments hub IA\"" in out,
   "a Title property that names another document", out)
none = F.docx(TMP / "none.docx", [("p", "Just text.")], core={"title": "Notes"})
rc, out, _ = run(none)
ok(rc == 3 and "no version stated anywhere" in out, "no version anywhere is a warning", out)

# a deck: the first slide's version and leftovers
deck = F.pptx(TMP / "deck.pptx", [("Payments hub review", ["Version 1.3", "PROJECT NAME"]), ("Scope", ["One zone"])])
rc, out, err = run(deck)
ok(rc == 1 and "template text in the first slide: \"PROJECT NAME\"" in out, "a deck's first slide", out + err)

# JSON and several files
rc, out, _ = run(good, "--json")
j = json.loads(out)
ok(rc == 0 and j["version"] == "1.3" and j["fail"] == [] and j["title"] == "Payments hub IA", "--json", j)
rc, out, _ = run(good, warn, bad, "--json")
ok(rc == 1 and isinstance(json.loads(out), list) and len(json.loads(out)) == 3, "the worst result wins", rc)

# usage
rc, out, err = run(TMP / "missing.docx")
ok(rc == 2 and "no such file" in err, "a missing file: exit 2", err)
(TMP / "notes.md").write_text("# Notes\n")
rc, out, err = run(TMP / "notes.md")
ok(rc == 2 and "give a Word document (.docx) or a deck (.pptx)" in err, "another kind of file: exit 2", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-cover tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
