#!/usr/bin/env python3
"""Tests for kit-notecoach, the speaker-note coach (1.8.17): missing and thin notes on content slides (a title slide
left alone), notes that read the slide out, a slide too long to say, an acronym said before it's spelled out (and
one spelled out on the slide, in the notes, or earlier), a figure the notes give differently from the slide, filler
words, the timing against a slot with the slides to shorten, --wpm, --json, exit codes, and the deck left as it was.
Synthetic decks only.

  python3 tests/test_notecoach.py
"""
import json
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
import docfixtures as F  # noqa: E402

TOOL = REPO / "shared/bin/kit-notecoach"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


def add_notes(path, notes):
    """Give slide N (1-based) the speaker notes NOTES[N]."""
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    for n, text in notes.items():
        paras = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in text.split("\n"))
        parts[f"ppt/notesSlides/notesSlide{n}.xml"] = (
            '<?xml version="1.0"?><p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide Image"/><p:cNvSpPr/><p:nvPr><p:ph type="sldImg"/></p:nvPr>'
            '</p:nvSpPr></p:sp><p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes"/><p:cNvSpPr/><p:nvPr>'
            f'<p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:txBody><a:bodyPr/>{paras}</p:txBody></p:sp>'
            '</p:spTree></p:cSld></p:notes>').encode()
        rel = f"ppt/slides/_rels/slide{n}.xml.rels"
        x = parts[rel].decode()
        x = x.replace("</Relationships>", '<Relationship Id="rIdN" Type="http://schemas.openxmlformats.org/'
                      f'officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide{n}.xml"/>'
                      "</Relationships>")
        parts[rel] = x.encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in parts.items():
            z.writestr(n, d)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-notecoach-"))
deck = TMP / "Payments hub ARB.pptx"
F.pptx(deck, [
    ("Payments hub: ARB review", []),
    ("Why now", ["Card volumes doubled in 2026", "The old switch reaches end of support in 2027"]),
    ("Design", ["Active-active across two regions", "Availability target 99.95%", "RTO 1 hour"]),
    ("Security", ["Keys in the Key Management Service (KMS)", "Zero Trust between services"]),
    ("Costs", ["$1.2M build", "$300k a year to run"]),
    ("Risks", ["Vendor lock-in", "Skills"]),
    ("Ask", ["Approve the design", "Fund phase 1"]),
])
LONG = " ".join(["The migration runs in waves, each with its own rollback, and every wave is rehearsed in the "
                 "staging region the week before it goes live so the team has practised the cutover twice."] * 12)
add_notes(deck, {
    2: "Card volumes doubled in 2026 and the old switch reaches end of support in 2027. Card volumes doubled.",
    3: "We run active-active across both regions. The target is 99.9% availability, and the RTO is one hour. The "
       "SLO sits behind the SLA we offer the business units, so the numbers carry real weight here.",
    4: "Keys stay in the KMS, so nothing leaves the HSM boundary. Basically we just apply Zero Trust, basically "
       "everywhere, and I think that's really the point.",
    5: "Build cost.",
    6: LONG,
})
before = deck.read_bytes()
env = dict(os.environ, PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env, timeout=120,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run(deck, "--json")
res = json.loads(out) if out.strip() else {}
f = {s["n"]: [(x["kind"], x["text"]) for x in s["findings"]] for s in res.get("slides", [])}
ok(rc == 1 and len(res.get("slides", [])) == 7, "every slide, exit 1 when something needs a look", (rc, err))
ok(f[1] == [], "a title slide needs no notes", f.get(1))
ok([k for k, _ in f[2]] == ["reads"], "notes that read the slide out", f.get(2))
ok(("figure", "the notes say 99.9%; the slide shows 99.95%") in f[3], "a figure given differently", f.get(3))
ok([t.split()[0] for k, t in f[3] if k == "acronym"] == ["RTO", "SLO", "SLA"],
   "acronyms said before they're spelled out (shown on the slide but never spelled out counts too)", f.get(3))
ok(not any("KMS" in t for _, t in f[4]) and ("acronym", "HSM is said before it's spelled out: say it in full the "
                                                         "first time") in f[4], "an acronym the slide spells out",
   f.get(4))
fill = next((t for k, t in f[4] if k == "filler"), "")
ok('"basically" x2' in fill and '"just"' in fill and '"i think"' in fill, "filler words", f.get(4))
ok([k for k, _ in f[5]] == ["thin"], "thin notes", f.get(5))
ok(any(k == "long" for k, _ in f[6]), "a slide too long to say", f.get(6))
ok([k for k, _ in f[7]] == ["missing"], "missing notes", f.get(7))
t = res["timing"]
ok(t["wpm"] == 130 and t["words"] == sum(s["words"] for s in res["slides"]) and t["minutes"] is None, "the timing",
   t)
rc, out, _ = run(deck, "--minutes", "1")
ok("your slot is 1.0 min" in out and "over" in out and "To fit: shorten the longest notes first: slide 6" in out,
   "over the slot: the slides to shorten", out)
rc, out, _ = run(deck, "--minutes", "30")
ok("to spare" in out and "To fit" not in out, "within the slot", out)
rc, out, _ = run(deck, "--wpm", "260", "--json")
ok(json.loads(out)["timing"]["wpm"] == 250, "--wpm kept to a speakable pace", out[:200])
rc, out, _ = run(deck)
ok(out.startswith("Speaker notes: Payments hub ARB.pptx, 7 slides") and "- Slide 3 (Design), " in out
   and "    figure: the notes say 99.9%" in out and "Read-only" in out, "the report", out)
ok(deck.read_bytes() == before, "the deck left as it was")

good = TMP / "good.pptx"
F.pptx(good, [("Title", []), ("One point", ["Approve phase 1"])])
add_notes(good, {2: "The ask today is simple: approve phase one so the team can start building in January, with the "
                    "budget we agreed last quarter and the risks we walked through."})
rc, out, _ = run(good)
ok(rc == 0 and "Nothing to look at." in out, "a clean deck: exit 0", out)
bare = TMP / "bare.pptx"
F.pptx(bare, [("Title", []), ("One", ["A point"]), ("Two", ["Another"])])
rc, out, _ = run(bare)
ok(rc == 1 and "No speaker notes in this deck yet" in out and "- Slide" not in out,
   "a deck with no notes at all: one line, not every slide", out)
rc, _, err = run(TMP / "nope.pptx")
ok(rc == 2 and "no such file" in err, "a missing deck", err)
(TMP / "x.docx").write_text("x")
rc, _, err = run(TMP / "x.docx")
ok(rc == 2 and "give a PowerPoint deck" in err, "not a deck", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-notecoach tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
