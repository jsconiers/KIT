#!/usr/bin/env python3
"""A Word file or a deck saved as "Strict Open XML" reads the same as an ordinary one (1.9.13): it used to read as empty, with no word said."""
import pathlib
import re
import sys
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "shared"), str(ROOT / "tests")]
import docfixtures as F  # noqa: E402
import kit_doctext as T  # noqa: E402

fails = 0


def ok(cond, what, more=""):
    global fails
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f" {str(more)[-400:]}"))
    fails += not cond


def strict(path):
    """The same file with every part's addresses written the strict way."""
    out = path.with_name("strict-" + path.name)
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(out, "w") as b:
        for n in a.namelist():
            b.writestr(n, re.sub(rb"http://schemas\.openxmlformats\.org/(wordprocessingml|presentationml|drawingml|officeDocument)/2006/(\w+)",
                                 rb"http://purl.oclc.org/ooxml/\1/\2", a.read(n)))
    return out


with tempfile.TemporaryDirectory(prefix="kit-strict-") as t:
    t = pathlib.Path(t)
    doc = F.docx(t / "a.docx", [("Heading1", "Recovery"), ("", "The site fails over in four hours.")])
    deck = F.pptx(t / "b.pptx", [("Status", ["Green"]), ("Next", ["Review"])])
    for f, word in ((doc, "four hours"), (deck, "Green")):
        f = pathlib.Path(f)
        s = strict(f)
        plain, got = [(b.text, b.section) for b in T.blocks(f)], [(b.text, b.section) for b in T.blocks(s)]
        ok(b"purl.oclc.org" in b"".join(zipfile.ZipFile(s).read(n) for n in zipfile.ZipFile(s).namelist()), f"{f.name}: the made-up file is strict")
        ok(got == plain and any(word in x for x, _s in got), f"{f.name}: read the same, headings and all", (plain, got))
sys.exit(1 if fails else 0)
