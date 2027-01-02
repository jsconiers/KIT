#!/usr/bin/env python3
"""Tests for the document comparisons of 1.8.15: kit-pdfdiff (a .docx against its PDF, two Word files, two decks),
kit-inplace diff (a shared document against its archive copy: version, Document History rows, sections), and the
"what changed" deck both make (shared/kit_docdiff.py and shared/kit_pptx.py): sections paired with their numbers left
out, a PDF's running headers, page numbers, and hyphenation tidied, word-level changes, exit codes, the report, page,
and deck written only where asked, a deck on a slide template, and a deck that is a valid PowerPoint package.
Synthetic files only; the PDF parts need pdftotext and say so when it's missing.

  python3 tests/test_docdiff.py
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
sys.path.insert(0, str(REPO / "shared"))
import docfixtures as F  # noqa: E402
import kit_doctext  # noqa: E402

PDFDIFF = REPO / "shared/bin/kit-pdfdiff"
INPLACE = REPO / "shared/bin/kit-inplace"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-docdiff-"))
KIT = TMP / "kit"
LIB = TMP / "library"
PROJ = LIB / "artifacts/payments-hub"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", KIT_INPLACE_STATE=str(TMP / "state"),
           PYTHONDONTWRITEBYTECODE="1")


def run(tool, *a):
    r = subprocess.run([sys.executable, str(tool), *map(str, a)], capture_output=True, text=True, env=ENV,
                       timeout=180)
    return r.returncode, r.stdout, r.stderr


OLD = [("title", "Payments hub IA"), ("p", "Prepared for the review board."),
       ("h1", "Purpose"), ("p", "Retire the legacy transfer host. It runs on Server 2012."),
       ("h1", "Network design"), ("p", "The firewall pair sits in each region. Failover takes 30 minutes."),
       ("table", [["Component", "Count"], ["Firewall", "2"], ["Proxy", "4"]]),
       ("h1", "Risks"), ("p", "Vendor support ends in 2027."),
       ("h1", "Appendix"), ("p", "Glossary terms are in the project glossary.")]
NEW = [("title", "Payments hub IA"), ("p", "Prepared for the review board."),
       ("h1", "Purpose"), ("p", "Retire the legacy transfer host. It runs on Server 2012."),
       ("h1", "Network design"), ("p", "A firewall pair sits in each of the three regions. Failover takes 15 minutes."),
       ("table", [["Component", "Count"], ["Firewall", "2"], ["Proxy", "6"]]),
       ("h1", "Risks"), ("p", "Vendor support ends in 2027."), ("p", "The new proxies need a change window."),
       ("h1", "Rollback"), ("p", "Rollback restores the old host within two hours.")]
old = F.docx(PROJ / "drafts/Payments hub IA v1.2.docx", OLD)
new = F.docx(PROJ / "drafts/Payments hub IA v1.3.docx", NEW)

# ---- two Word files
rc, out, err = run(PDFDIFF, old, new)
ok(rc == 1, "differences exit 1", (rc, err))
ok("2 sections changed, 1 added, 1 removed, 2 the same" in out, "the headline counts sections", out)
ok("~ [-The-]{+A+} firewall pair sits in each [-region.-]{+of the three regions.+}" in out,
   "a changed sentence shows its words", out)
ok("~ Failover takes [-30-]{+15+} minutes." in out, "the second sentence of the paragraph lines up on its own", out)
ok("~ Proxy | [-4-]{+6+}" in out, "a changed table row", out)
ok("## Risks (changed)\n  + The new proxies need a change window." in out, "an added sentence", out)
ok("## Rollback (only in Payments hub IA v1.3.docx)" in out and "## Appendix (only in Payments hub IA v1.2.docx)" in out,
   "added and removed sections name the file they're in", out)
ok("Purpose" not in out, "sections that are the same aren't listed", out)
rc, out, _ = run(PDFDIFF, old, new, "--all")
ok("## Purpose (the same)" in out, "--all lists them", out)
rc, out, _ = run(PDFDIFF, new, new)
ok(rc == 0 and "No differences in the text." in out, "the same file: exit 0", out)
rc, out, _ = run(PDFDIFF, old, new, "--json")
j = json.loads(out)
ok(j["counts"] == {"same": 2, "changed": 2, "renamed": 0, "added": 1, "removed": 1}
   and j["units"] == {"added": 2, "removed": 1, "changed": 3}, "JSON counts", j.get("counts"))
ok(not any((PROJ / "reviews").glob("*")) if (PROJ / "reviews").exists() else True, "nothing written without --write")

# numbering and a renamed heading
num = F.docx(TMP / "numbered.docx", [("h1", "1 Purpose"), ("p", "Retire the host."), ("h1", "2 Network Design"),
                                     ("p", "Flat.")])
plain = F.docx(TMP / "plain.docx", [("h1", "Purpose"), ("p", "Retire the host."), ("h1", "Network design"),
                                    ("p", "Flat.")])
rc, out, _ = run(PDFDIFF, num, plain)
ok(rc == 0, "headings match without their numbers or case", out)
ren = F.docx(TMP / "renamed.docx", [("h1", "Purpose"), ("p", "Retire the host."), ("h1", "Network designs"),
                                    ("p", "Flat.")])
rc, out, _ = run(PDFDIFF, plain, ren)
ok(rc == 1 and "## Network designs (renamed; was \"Network design\")" in out, "a close name is a rename", out)
t2 = F.docx(TMP / "retitled.docx", [("title", "Payments hub GDS")] + OLD[1:])
rc, out, _ = run(PDFDIFF, old, t2)
ok("## Title (changed)" in out and "{+GDS+}" in out, "a changed title is reported on its own", out)

# --strict: curly quotes
curly = F.docx(TMP / "curly.docx", [("h1", "Purpose"), ("p", "The host’s “old” name — retired.")])
straight = F.docx(TMP / "straight.docx", [("h1", "Purpose"), ("p", "The host's \"old\" name - retired.")])
rc, _, _ = run(PDFDIFF, curly, straight)
rc2, out2, _ = run(PDFDIFF, curly, straight, "--strict")
ok(rc == 0 and rc2 == 1, "curly quotes and dashes match unless --strict", out2)

# --write, --html, and the deck
rc, out, _ = run(PDFDIFF, old, new, "--write", "--html", TMP / "out/diff.html", "--deck", TMP / "out/what.pptx",
                 "--plain")
reports = sorted((PROJ / "reviews").glob("*-compare-2026-12-10.md"))
ok(len(reports) == 1 and "# Payments hub IA v1.3.docx against Payments hub IA v1.2.docx" in reports[0].read_text(),
   "--write saves the report in the project's reviews/", [str(r) for r in reports])
saved = reports[0].read_text().splitlines() if reports else []
ok(len(saved) > 8 and any("Network design" in ln for ln in saved[2:]), "the whole of it, not its first line alone (a mistake put here on purpose went unnoticed)", saved[:12])
page = (TMP / "out/diff.html").read_text()
ok("<del>The</del><ins>A</ins>" in page and "<!DOCTYPE html>" in page, "--html marks the words", page[:300])
deck = TMP / "out/what.pptx"
ok(deck.is_file() and zipfile.ZipFile(deck).testzip() is None, "--deck writes a PowerPoint file", out)
titles = [b.text for b in kit_doctext.blocks(deck) if b.kind == "heading"]
ok(titles[:3] == ["Slide 1: What changed: Payments hub IA", "Slide 2: Summary", "Slide 3: Network design"],
   "the deck: a title, a summary, then each changed section", titles)
ok("Slide 5: Rollback (new)" in titles and any("Removed and renamed" in t for t in titles)
   and titles[-1].endswith("About this deck"), "new sections are marked; removed ones and a closing slide", titles)
text = " ".join(b.text for b in kit_doctext.blocks(deck))
ok("was: The firewall pair sits in each region." in text and "Full comparison: payments-hub-ia-v1-3-vs-" in text,
   "a change shows what it was; the closing slide names the report", text[:800])
z = zipfile.ZipFile(deck)
ct = z.read("[Content_Types].xml").decode()
ok(all(f"/ppt/slides/slide{i}.xml" in ct for i in range(1, len(titles) + 1))
   and "presentation.main+xml" in ct, "every slide is in the package's content types", ct[:300])

# a deck on a slide template (writing.md's Decks line)
tpl = F.pptx(LIB / "templates/team-deck.pptx", [("Team template", []), ("Old slide", ["Remove me"])])
(KIT / "memory/context/writing.md").write_text("- **Decks:** slide template `templates/team-deck.pptx`.\n")
rc, out, err = run(PDFDIFF, old, new, "--deck", TMP / "out/on-template.pptx")
on = TMP / "out/on-template.pptx"
names = zipfile.ZipFile(on).namelist() if on.is_file() else []
heads = [b.text for b in kit_doctext.blocks(on)] if on.is_file() else []
ok(rc == 1 and on.is_file() and "Remove me" not in " ".join(heads) and heads[0].startswith("Slide 1: What changed"),
   "on the template: its own slides left out, ours in", (err, heads[:3]))
ok("ppt/slideLayouts/slideLayout1.xml" in names and "ppt/theme/theme1.xml" in names, "the template's parts kept",
   names[:10])
rc, out, err = run(PDFDIFF, old, new, "--deck", TMP / "out/x.pptx", "--template", TMP / "missing.potx")
ok(rc == 2 and "no slide template" in err, "a missing template stops it", err)

# two decks
d1 = F.pptx(TMP / "deck1.pptx", [("Status", ["Green across the board", "Two risks open"]),
                                 ("Next steps", ["Book the review"])])
d2 = F.pptx(TMP / "deck2.pptx", [("Status", ["Green across the board", "One risk open"]),
                                 ("Next steps", ["Book the review"]), ("Budget", ["On plan"])])
rc, out, _ = run(PDFDIFF, d1, d2)
ok(rc == 1 and "~ [-Two risks-]{+One risk+} open" in out and "## Slide 3: Budget (only in deck2.pptx)" in out,
   "slides compare as sections", out)

# problems
rc, out, err = run(PDFDIFF, old, TMP / "nope.docx")
ok(rc == 2 and "no such file" in err, "a missing file: exit 2", err)
(TMP / "x.key").write_text("x")
rc, out, err = run(PDFDIFF, old, TMP / "x.key")
ok(rc == 2 and "can't compare .key" in err, "an unsupported kind: exit 2", err)
(TMP / "x.xlsx").write_text("x")
rc, out, err = run(PDFDIFF, old, TMP / "x.xlsx")
ok(rc == 2 and "x.xlsx can't be read" in err, "a workbook that isn't one: exit 2, and which (1.10.2)", err)

# ---- the PDF printed from the new Word file
if shutil.which("pdftotext"):
    head = "Payments hub IA      CONFIDENTIAL"
    pdf = F.pdf(PROJ / "drafts/Payments hub IA v1.3.pdf", [
        [head, "Prepared for the review board.", "", "1 Purpose", "Retire the legacy transfer host. It runs on "
         "Server 2012.", "", "2 Network design", "A firewall pair sits in each of the three re-",
         "gions. Failover takes 15 minutes.", "", "Component    Count", "Firewall     2", "Proxy        6", "",
         "Page 1 of 3"],
        [head, "3 Risks", "Vendor support ends in 2027.", "", "The new proxies need a change window.", "",
         "Page 2 of 3"],
        [head, "4 Rollback", "Rollback restores the old host within two hours.", "", "Page 3 of 3"]])
    rc, out, err = run(PDFDIFF, new, pdf)
    ok(rc == 0 and "No differences in the text." in out,
       "the PDF of the same text: numbering, headers, page numbers, and hyphenation don't count", out + err)
    rc, out, _ = run(PDFDIFF, old, pdf)
    ok(rc == 1 and "## 2 Network design (changed)" in out and "~ Failover takes [-30-]{+15+} minutes." in out,
       "the PDF against the older Word file: the changes, under the PDF's headings", out)
    bad = F.pdf(TMP / "edited.pdf", [["1 Purpose", "Retire the legacy transfer host. It runs on Server 2016.",
                                      "", "2 Network design", "Flat."]])
    rc, out, _ = run(PDFDIFF, plain, bad)
    ok(rc == 1 and "+ It runs on Server 2016." in out or "{+2016" in out, "a PDF that differs", out)
    empty = F.pdf(TMP / "blank.pdf", [[]])
    rc, out, err = run(PDFDIFF, plain, empty)
    ok(rc == 2 and "no text found in blank.pdf" in err, "a PDF with no text: exit 2", err)
else:
    print("skip the PDF comparisons (pdftotext not installed)")

# ---- kit-inplace diff
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def para(t):
    return f'<w:p><w:r><w:t xml:space="preserve">{t}</w:t></w:r></w:p>'


def heading(t):
    return f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{t}</w:t></w:r></w:p>'


def table(rows):
    return "<w:tbl>" + "".join("<w:tr>" + "".join(f"<w:tc>{para(c)}</w:tc>" for c in r) + "</w:tr>"
                                for r in rows) + "</w:tbl>"


def shared_doc(path, sections, history, version):
    body = para("Payments Design") + para(f"Version: {version}") + para("Document History") + table(
        [["Version", "Date", "Description", "Author"]] + history)
    for title, paras in sections:
        body += heading(title) + "".join(para(x) for x in paras)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{body}</w:body></w:document>")
        z.writestr("word/styles.xml", f'<w:styles {W}><w:style w:styleId="Heading1"><w:name w:val="heading 1"/>'
                   "</w:style></w:styles>")
    return path


team = TMP / "team-library"
hist = [["1.1", "02-Nov-2026", "First draft", "Alex"]]
doc = shared_doc(team / "Payments Design.docx", [("1 Scope", ["One zone."]), ("2 Network", ["Flat network.",
                 "Two firewalls."]), ("Appendix C", ["Old notes."])], hist, "1.1")
rc, out, err = run(INPLACE, "diff", doc)
ok(rc == 1 and "no record" in err, "diff needs begin first", out + err)
run(INPLACE, "begin", doc)
scratch = shared_doc(TMP / "scratch.docx", [("1 Scope", ["One zone."]), ("2 Network", ["Segmented network with a "
                     "DMZ.", "Two firewalls."]), ("3 Monitoring", ["Alerts on every tier."])],
                     hist + [["1.2", "10-Dec-2026", "Network and monitoring", "Alex"]], "1.2")
rc, out, err = run(INPLACE, "diff", doc, "--from", scratch)
ok(rc == 0 and "Version: 1.1 → 1.2" in out, "the version before and after", out + err)
ok("Document History: 1 row added" in out and "| 1.2 | 10-Dec-2026 | Network and monitoring | Alex |" in out,
   "the history row added, shown on its own", out)
ok("02-Nov-2026" not in out.split("Document History: 1 row added")[1].split("|", 5)[-1]
   and "+ 1.2 | 10-Dec-2026" not in out, "history rows aren't repeated as section changes", out)
ok("## 2 Network (changed)\n  - Flat network.\n  + Segmented network with a DMZ." in out
   and "## 3 Monitoring (only in scratch.docx)" in out and "## Appendix C (only in Payments Design v1.1.docx)" in out,
   "each section's changes", out)
ok("Note:" not in out, "no notes when the version and history were updated", out)
rc, out, _ = run(INPLACE, "diff", doc)
ok(rc == 0 and "Version: 1.1, not changed" in out and "Note: the version is still 1.1: bump it" in out
   and "Note: no Document History row added: kit-inplace history-row drafts one" in out
   and "No differences in the text." in out, "before an edit: nothing changed, and the reminders", out)
rc, out, _ = run(INPLACE, "diff", doc, "--from", scratch, "--write", "--html", TMP / "ip.html", "--deck",
                 TMP / "ip.pptx", "--plain")
saved = KIT / "briefs/inplace/payments-design-diff-2026-12-10.md"
ok(saved.is_file() and not any(p.name.endswith(".md") for p in team.rglob("*")),
   "--write saves in briefs/inplace/, never in the shared folder", [str(p) for p in team.rglob("*")])
ok("Version: 1.1 → 1.2" in (TMP / "ip.html").read_text(), "the page carries the version line")
heads = [b.text for b in kit_doctext.blocks(TMP / "ip.pptx") if b.kind == "heading"]
ok(heads[0] == "Slide 1: What changed: Payments Design", "the deck is named for the document, without its version",
   heads)
body = " ".join(b.text for b in kit_doctext.blocks(TMP / "ip.pptx"))
ok("v1.1 → v1.2" in body and "Document History: 1 row added" in body, "the deck's title and summary carry them", body)
rc, out, _ = run(INPLACE, "diff", doc, "--from", scratch, "--json")
j = json.loads(out)
ok(j["version_before"] == "1.1" and j["version_after"] == "1.2" and len(j["history_rows_added"]) == 1
   and j["counts"]["changed"] == 2, "diff --json", {k: j.get(k) for k in ("version_before", "counts")})

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-pdfdiff and kit-inplace diff tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
