#!/usr/bin/env python3
"""Tests for kit-templatecheck's template guard (1.8.15): a deck made on the slide template passes; one with other
theme fonts, colours, slide size, and layouts fails, slide by slide, with the fonts typed into its slides; the slide
template comes from writing.md's Decks line; and a Word draft says which template it was built on, with a warning for
Word's blank Normal.dotm. Synthetic files only.

  python3 tests/test_templatecheck_deck.py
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
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as F  # noqa: E402

TOOL = REPO / "shared/bin/kit-templatecheck"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-tplguard-"))
KIT = TMP / "kit"
LIB = TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
(LIB / "templates").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), PYTHONDONTWRITEBYTECODE="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=60)
    return r.returncode, r.stdout, r.stderr


tpl = F.pptx(LIB / "templates/team-deck.pptx", [("Team template", []), ("Sample", ["x"])])
on = F.pptx(TMP / "on.pptx", [("Status", ["Green"]), ("Next", ["Review"])], template=tpl)
base = F.pptx(TMP / "base.pptx", [("Status", ["Green"]), ("Next", ["Review"])])
off = TMP / "off.pptx"
with zipfile.ZipFile(base) as zin, zipfile.ZipFile(off, "w") as zout:
    for n in zin.namelist():
        d = zin.read(n)
        if n == "ppt/theme/theme1.xml":
            d = (d.replace(b'<a:latin typeface="Arial"/>', b'<a:latin typeface="Calibri"/>')
                 .replace(b"1F5FAD", b"4472C4").replace(b'<a:clrScheme name="Kit"', b'<a:clrScheme name="Office"')
                 .replace(b'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Kit"',
                          b'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Office Theme"'))
        elif n == "ppt/slideLayouts/slideLayout2.xml":
            d = d.replace(b'name="Title and Content"', b'name="1_Custom Layout"')
        elif n == "ppt/presentation.xml":
            d = d.replace(b'cx="12192000" cy="6858000"', b'cx="9144000" cy="6858000"')
        elif n == "ppt/slides/slide2.xml":
            d = d.replace(b'<a:rPr lang="en-US" dirty="0"/><a:t>Review',
                          b'<a:rPr lang="en-US" dirty="0"><a:latin typeface="Comic Sans MS"/></a:rPr><a:t>Review')
        zout.writestr(n, d)

rc, out, err = run(on, "--template", tpl)
ok(rc == 0 and "Result: on the template." in out, "a deck made on the template passes", out + err)
rc, out, err = run(off, "--template", tpl)
ok(rc == 1 and "Result: NOT on the template:" in out, "an off-template deck: exit 1", out + err)
ok("theme fonts Calibri / Calibri (headings / body), not the template's Arial / Arial" in out, "theme fonts", out)
ok("colours \"Office\", not the template's \"Kit\"" in out, "colours", out)
ok("slide size 4:3, not the template's 16:9" in out, "slide size", out)
ok("slide 2 (Next): \"1_Custom Layout\"" in out and "The template's layouts: Title Slide; Title and Content" in out,
   "each slide on a layout the template doesn't have, and the template's own", out)
ok("Comic Sans MS: slide 2" in out, "a font typed into a slide", out)
ok("Note: theme \"Office Theme\" (the template's: \"Kit\")" in out, "the theme name, as a note", out)
rc, out, _ = run(off, "--template", tpl, "--json")
j = json.loads(out)
ok(not j["on_template"] and len(j["off_layout"]) == 2 and j["stray_fonts"] == {"Comic Sans MS": [2]}, "--json", j)

# the slide template from writing.md
rc, out, err = run(on)
ok(rc == 2 and "writing.md" in err, "no Decks line: says so", err)
(KIT / "memory/context/writing.md").write_text("- **Decks:** slide template `templates/team-deck.pptx`; IA decks "
                                               "follow the review order.\n")
rc, out, err = run(on)
ok(rc == 0 and "team-deck.pptx" in out, "the Decks line's template, read from the library root", out + err)
rc, out, err = run(on, "--template", TMP / "missing.potx")
ok(rc == 4 and "template not found" in err, "a missing template: exit 4 (nothing was checked)", err)

# a Word draft: which template it was built on
tdoc = F.docx(TMP / "IA-template.dotx", [("h1", "1 Purpose"), ("p", "x"), ("h1", "2 Scope"), ("p", "y")])
d1 = F.docx(TMP / "Payments IA.docx", [("h1", "1 Purpose"), ("p", "x"), ("h1", "2 Scope"), ("p", "y")],
            app={"Template": "Normal.dotm"})
rc, out, err = run(d1, "--template", tdoc)
ok(rc == 0 and "built on: Normal.dotm  WARNING: built on Word's blank Normal.dotm, not the team's template" in out,
   "a draft built on Normal.dotm is pointed out", out + err)
d2 = F.docx(TMP / "Payments IA 2.docx", [("h1", "1 Purpose"), ("p", "x"), ("h1", "2 Scope"), ("p", "y")],
            app={"Template": "IA-template.dotx"})
rc, out, _ = run(d2, "--template", tdoc)
ok("built on: IA-template.dotx" in out and "WARNING" not in out, "the team's template: no warning", out)
d3 = F.docx(TMP / "Payments IA 3.docx", [("h1", "1 Purpose"), ("p", "x"), ("h1", "2 Scope"), ("p", "y")],
            app={"Template": "Old-GDS-template.dotx"})
rc, out, _ = run(d3, "--template", tdoc)
ok("WARNING: built on Old-GDS-template.dotx, not IA-template.dotx" in out, "another template is pointed out", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-templatecheck template guard tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
