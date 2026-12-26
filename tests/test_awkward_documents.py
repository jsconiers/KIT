#!/usr/bin/env python3
"""Awkward documents (1.9.7): invented forms with the same heading over and over, tables too wide for a page, two tables under one
heading, blank pages, an empty file, and a file that breaks off, read by every release through the three readers Kit has: the block
reader (kit_doctext), the library's text reader (kit_libtext), and the table reader (kit_figures).

Run: python3 tests/test_awkward_documents.py
"""
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "shared"))
import docfixtures as df  # noqa: E402
import kit_doctext as kd  # noqa: E402
import kit_figures  # noqa: E402
import kit_libtext as lt  # noqa: E402

n, fails = 0, []
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-awkward-"))


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:1500].replace("\n", "\n     "))


# ---- a form: one heading three times, a heading with no words, fields with nothing after them
items = [("title", "Intake form")]
for i in range(3):
    items += [("h1", "Applicant"), ("p", f"Name: Person {i + 1}"), ("p", "Date:"), ("h2", "Signature"), ("p", "")]
items += [("h1", ""), ("p", "Under a heading with no words")]
WIDE = [[f"H{c + 1}" for c in range(16)], [f"r1c{c + 1}" for c in range(16)], ["" if c % 2 else f"r2c{c + 1}" for c in range(16)]]
items += [("h1", "Schedule"), ("table", WIDE), ("table", [["Date", "Amount", "Date"], ["01-Dec", "10", "02-Dec"]]), ("table", [["", ""], ["", ""]])]
form = df.docx(tmp / "form.docx", items)
bl = kd.blocks(form)
names = [b for b in bl if b.text.startswith("Name: Person")]
check([b.where for b in names] == ["Applicant (1st), paragraph 1", "Applicant (2nd), paragraph 1", "Applicant (3rd), paragraph 1"], "the same heading three times: each one's lines say which it is", [b.where for b in names])
check(len({b.where for b in bl}) == len(bl), "no two blocks of the form are named the same place", sorted(b.where for b in bl if [x.where for x in bl].count(b.where) > 1))
check({b.section for b in names} == {"Applicant"}, "and the section's own name is as it's written, for the commands that match sections")
check(all(b.text.strip() for b in bl), "a paragraph or a heading with no words isn't a block")
rows = [b for b in bl if b.kind == "row"]
check([len(b.cells) for b in rows[:3]] == [16, 16, 16] and rows[1].cells[15] == "r1c16" and rows[2].cells[1] == "", "a table sixteen columns wide keeps every cell, the empty ones too", [b.cells for b in rows[:3]])
check([kd.table_row(b) for b in rows] == [(1, 1), (1, 2), (1, 3), (2, 1), (2, 2)] and rows[3].where == "Schedule, table 2, row 1" and rows[0].where == "Schedule, table row 1",
      "two tables under one heading: the second's rows say so, and a table of empty cells isn't there", [b.where for b in rows])
check(kd.first_row(rows[0]) and kd.first_row(rows[3]) and not kd.first_row(rows[1]) and kd.table_row(names[0]) is None, "a table's first row is found by asking, not by reading the words")
check(rows[3].cells == ["Date", "Amount", "Date"], "a heading used twice in one table stays twice")
text, status = lt.extract(str(form), ".docx")
check(status == "ok" and all(w in text for w in ("Person 3", "r1c16", "02-Dec", "Under a heading with no words")) and "\n\n\n" not in text, "the library reads all of it, with no run of blank lines", text[-300:])

# ---- nothing at all, and a file that breaks off
empty = df.docx(tmp / "empty.docx", [])
check(kd.blocks(empty) == [] and lt.extract(str(empty), ".docx") == ("", "no-text"), "a document with nothing in it is no blocks and no text, not an error")
cut = tmp / "cut.docx"
cut.write_bytes(form.read_bytes()[:300])
try:
    kd.blocks(cut)
    check(False, "a Word file that breaks off")
except kd.Unreadable as e:
    check(isinstance(e, ValueError) and "cut.docx can't be read" in str(e) and "breaks off" in e.why, "a Word file that breaks off is said in one line a command can show", e)
check(lt.extract(str(cut), ".docx") == ("", "error:unreadable (BadZipFile)"), "and the library catalogs it as unreadable")
other = tmp / "really-text.docx"
other.write_text("This is a text file somebody named .docx\n")
try:
    kd.blocks(other)
    check(False, "a text file named .docx")
except kd.Unreadable:
    check(True, "a text file named .docx")
shutil.copy(form, tmp / "form.pptx")
try:
    got = kd.blocks(tmp / "form.pptx")
    check(got == [], "a Word file named .pptx is a deck with no slides, or refused: never a traceback", got)
except kd.Unreadable:
    check(True, "a Word file named .pptx is a deck with no slides, or refused: never a traceback")

# ---- the same in Markdown
md = tmp / "notes.md"
md.write_text("# Applicant\n\nName: one\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nbetween\n\n| p | q |\n|---|---|\n| 3 | 4 |\n\n# Applicant\n\nName: two\n\n#\n\n\n\n\n", encoding="utf-8")
bl = kd.blocks(md)
check([b.where for b in bl if b.text.startswith("Name")] == ["Applicant (1st), paragraph 1", "Applicant (2nd), paragraph 1"], "Markdown: the same heading twice", [b.where for b in bl])
check([kd.table_row(b) for b in bl if b.kind == "row"] == [(1, 1), (1, 2), (2, 1), (2, 2)], "Markdown: two tables under one heading", [b.where for b in bl if b.kind == "row"])

# ---- blank pages
if shutil.which("pdftotext"):
    pdf = df.pdf(tmp / "blank.pdf", [["First page line"], [], [], ["Fourth page line", "and another"]])
    bl = kd.blocks(pdf)
    check([b.text for b in bl] == ["First page line", "Fourth page line and another"], "a PDF with two blank pages in the middle: the text either side, and nothing for the blanks", [(b.where, b.text) for b in bl])
    blank = df.pdf(tmp / "all-blank.pdf", [[], [], []])
    check(kd.blocks(blank) == [], "a PDF of blank pages is no blocks", kd.blocks(blank))
else:
    print("note: no pdftotext here, so the blank pages weren't tried")

# ---- a table too wide to be anything but data
wide = "\n".join([",".join(f"col{c}" for c in range(40))] + [",".join(str(r * c) for c in range(40)) for r in range(1, 4)])
got = kit_figures.table_text(wide)
check("col39" in got and got.count("\n") >= 3, "a table forty columns wide is still a table to the reader of figures", got[:300])
both = 'name,note\n"Baker, Ruth","said ""wait"", then left"\n,\n"",""\n'
got = kit_figures.table_text(both)
check("Baker, Ruth" in got and 'said "wait", then left' in got, "a cell with a comma or a quote in it is one cell", got)

shutil.rmtree(str(tmp), ignore_errors=True)
print(f"\nawkward documents: {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
