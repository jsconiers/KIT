#!/usr/bin/env python3
"""Tests for the 1.8.49 desk ideas: a series' story timeline and scripture references (kit-author bible scene, timeline,
refs), proofreaders' corrections by location (kit-author proofs), a gap that opens up (kit-meetload gap), and one week two
ways (kit-meetload versions). Made-up books, people, and calendars; nothing is sent and no calendar is read.

  python3 tests/test_scenes_proofs_weeks.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-scenes-"))
KIT, HOME = TMP / "kit", TMP / "home"
(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
HOME.mkdir()
os.environ.update(KIT_DIR=str(KIT), HOME=str(HOME), KIT_TODAY="2027-01-05", KIT_NOW="2027-01-05T10:00:00", TZ="America/New_York")
sys.path.insert(0, str(REPO / "shared"))
import kit_proofs as kp  # noqa: E402
import kit_scenes as ks  # noqa: E402
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n     {str(detail)[:1500]}"))


def run(tool, *args, stdin=None, **env):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True, input=stdin,
                       encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8", **env), timeout=90)
    return r.returncode, r.stdout, r.stderr


def put(name, text):
    f = TMP / name
    f.write_text(text, encoding="utf-8")
    return f


def raises(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return True
    return False


# ---- the story timeline
A, B = ks.when("year 20, month 3, day 4"), ks.when("year 20, month 4")
ok(ks.before(A, B) and not ks.before(B, A), "a day in month 3 is before month 4")
ok(not ks.before(ks.when("year 20"), A) and not ks.before(A, ks.when("year 20")), "a loose time that could hold the other isn't out of order")
ok(not ks.before(ks.when("day 3"), A), "two ways of counting aren't compared")
ok(ks.when("2027-03-04") == ks.when("year 2027, month 3, day 4"), "a real date is a story time")
ok(all(raises(ks.when, x) for x in ("spring", "", "year 3, day 4", "year 1 year 2", "2027-14-01", "month 3 day 40")), "what isn't a time is refused")
SC = [{"id": "S1", "what": "feast", "when": "day 4", "who": ["Eli"], "where": "Timnah", "ref": "Judges 14:10"},
      {"id": "S2", "what": "riddle", "when": "day 2", "after": ["S1"], "by": "day 1", "ref": "Judges 14:18"},
      {"id": "S3", "what": "gates", "when": "day 4", "who": ["eli", "Dan"], "where": "Gaza"},
      {"id": "S4", "what": "loop", "after": ["S5"]}, {"id": "S5", "what": "loop back", "after": ["S4", "S9"]}]
kinds = sorted(k for k, _i, _t in ks.check(SC))
ok(kinds == ["circle", "deadline", "missing", "order", "places", "scripture"], "each kind of trouble once", kinds)
ok([s["id"] for s in ks.order(SC)] == ["S2", "S1", "S3", "S4", "S5"], "story order, undated last", ks.order(SC))
ok(not ks.check([dict(SC[0], when="year 1"), dict(SC[2], when="year 1")]), "the same year isn't the same moment")

# ---- references
REFS = [r[:4] for r in ks.references("Judg 14:6-9, 1 Sam. 3:40; II Kings 2:11 and Psalm 23. Mark 3 men, Is 5 ready. Job 3:4. Song of Songs 2:1")]
ok(REFS == [("Judges", 14, 6, 9), ("1 Samuel", 3, 40, None), ("2 Kings", 2, 11, None), ("Psalms", 23, None, None), ("Job", 3, 4, None),
            ("Song of Solomon", 2, 1, None)], "references read from running text, not everyday words", REFS)


def why(t):
    return ks.problem(ks.references(t)[0])


ok(why("Judges 22:3") == "Judges has 21 chapters" and why("1 Samuel 3:40") == "1 Samuel 3 has 21 verses", "a passage that can't exist")
ok(why("Judges 14:9-6") == "the range runs backward" and not why("Psalm 119:176") and why("Psalm 119:177"), "ranges and the longest chapter")
ok(sum(sum(b[2]) for b in json.loads(ks.DATA.read_text(encoding="utf-8"))["books"]) == 31102, "the verse table adds up")

run("kit-author", "book", "add", "The Vow", "--series", "Judge")
run("kit-author", "bible", "Judge", "scene", "The feast", "--when", "year 20, month 3, day 4", "--who", "Eli", "--where", "Timnah")
c, o, e = run("kit-author", "bible", "Judge", "scene", "The answer", "--when", "year 20, month 3, day 2", "--after", "S1")
ok(c == 0 and "before what it depends on" in o, "a scene out of order says so as it's added", o + e)
c, o, e = run("kit-author", "bible", "Judge", "timeline")
ok(c == 1 and o.index("The answer") < o.index("The feast"), "the timeline in story order, exit 1", o + e)
run("kit-author", "bible", "Judge", "scene", "S2", "--when", "year 20, month 3, day 11")
c, o, e = run("kit-author", "bible", "Judge", "timeline")
ok(c == 0 and "Nothing out of order" in o, "changed, it's right", o + e)
for bad in (("--after", "S9"), ("--when", "soon"), ("--ref", "Judges 40:1")):
    c, o, e = run("kit-author", "bible", "Judge", "scene", "S2", *bad)
    ok(c == 1 and e.startswith("kit-author:"), f"{bad[1]!r} is refused", o + e)
c, o, e = run("kit-author", "bible", "Judge", "scene", "S12")
ok(c == 1 and "isn't on the timeline" in e, "an id that isn't there isn't a new scene", o + e)
c, o, e = run("kit-author", "bible", "Judge", "scene", "remove", "S1")
ok(c == 0 and "S2 still says it comes first" in o, "removing one another depends on says so", o + e)
MS = put("m.md", "# Chapter One\n\nHe read Judges 14:5 and Judges 22:3.\n\n# Chapter Two\n\nSee Judg 14:6-9.\n")
c, o, e = run("kit-author", "bible", "Judge", "refs", MS)
ok(c == 1 and "Judges has 21 chapters" in o and "Judges 14: m, Chapter One (v. 5); m, Chapter Two (v. 6)" in o, "references in the manuscripts", o + e)

# ---- proofs
good, bad = kp.parse("p. 12, para 3: teh => the\nch 4 para 2: \u201cwas\u201d -> \u201cwere\u201d\n- page 9: delete very\n"
                     "p. 31, para 2: insert not after did\np. 2: insert , after well\nnonsense\np. 3: same => same\n")
ok([(g["at"], g["para"], g["old"], g["new"]) for g in good] == [
    ("p. 12", 3, "teh", "the"), ("ch 4", 2, "was", "were"), ("p. 9", None, "very", ""), ("p. 31", 2, "did", "did not"),
    ("p. 2", None, "well", "well,")] and len(bad) == 2, "the ways to write a correction", (good, bad))
st = kp.status
ok(st("the cat sat there", "the cat sat then", {"old": "there", "new": "then"}) == "made", "made")
ok(st("the cat sat there", "the cat sat there", {"old": "the", "new": "a"}) == "missing", "a word inside another isn't it")
ok(st("he did go", "he did not go", {"old": "did", "new": "did not"}) == "made" and
   st("he did go", "he did go", {"old": "did", "new": "did not"}) == "missing", "an insertion")
ok(st("was was", "were was", {"old": "was", "new": "were"}) == "made", "one of two changed")
ok(st("a b c", "x y z", {"old": "b", "new": "d"}) == "look" and st("a", None, {"old": "a", "new": "b"}) == "look", "a rewritten passage is yours to look at")
P1 = put("p1.md", "# Chapter One\n\nTeh man was very tired and he did go home to rest.\n\nHe said \u201ccome\u201d and they there came over the hill at dawn.\n")
P2 = put("p2.md", "# Chapter One\n\nA new opening line, all by itself, for the reader.\n\nThe man was very tired and he did not go home to rest.\n\n"
                  "He said \u201ccome\u201d and they there came over the hill at dawn.\n")
run("kit-author", "proofs", "The Vow", "start", "--file", P1)
c, o, e = run("kit-author", "proofs", "The Vow", "add", "Ann", "-", stdin="ch 1, para 1: Teh => The\nch 1, para 1: delete very\n"
              "ch one, para 1: insert not after did\nch 1, para 2: there => then\nch 1, para 2: zebra => x\nblah\n")
ok(c == 1 and "5 corrections from Ann" in o and "zebra" in o and "- blah" in o, "corrections added, the doubtful ones named", o + e)
c, o, e = run("kit-author", "proofs", "The Vow", "add", "Bo", "-", stdin="ch 1, para 2: there => their\n")
ok(c == 0, "a second reader", o + e)
c, o, e = run("kit-author", "proofs", "The Vow", "check")
ok(c == 1 and "start that one first" in e, "nothing to check against yet", o + e)
run("kit-author", "proofs", "The Vow", "start", "--file", P2)
c, o, e = run("kit-author", "proofs", "The Vow", "check", "--write")
ok(c == 1 and "2 of 6 corrections are in proof 2; 3 still missing, 1 to look at" in o, "checked against the next proof", o + e)
ok("now Chapter One, para 2" in o and "Ann wants" in o and "Bo wants" in o, "where each one is now, and who disagrees", o)
ok((KIT / "author/proofs/.gitignore").read_text(encoding="utf-8") == "*\n", "proofs stay out of Kit's history")
PDF = REPO / "docs/OVERVIEW.pdf"
if shutil.which("pdftotext") and PDF.is_file():          # Kit's installed copy has no docs/
    rows = kp.pdf_paragraphs(PDF)
    ok(len(rows) > 50 and rows[0][0] == "p. 1" and {r[0] for r in rows} >= {"p. 2", "p. 3"}, "a PDF proof by page", rows[:3])

# ---- a gap, and one week two ways
(KIT / "memory/context/calendar.md").write_text("- **Working hours and time zone:** 09:00-17:00\n", encoding="utf-8")
(KIT / "memory/context/places.md").write_text("## Places\n- Office: office, 100 Main St\n- Clinic: clinic\n- Home: home\n\n## Drives\n"
                                              "- Home to Office: 40\n- Office to Clinic: 25\n", encoding="utf-8")
CFG = KIT / ".install/shared/morning/config"
CFG.write_text('REST_DAY="saturday"\nREST_DAY_BOUNDS="midnight"\nDAYFIT_USABLE_PCT="100"\n', encoding="utf-8")
(KIT / "QUEUE.md").write_text("""# Queue

## Sam

- [ ] **Send the invoice** ~20m (due 04-Jan-2027) [the invoice](money/invoice.docx)
- [ ] **Read the draft** ~30m (due 07-Jan-2027) [work]
- [ ] **Sort the photos** ~25m
- [ ] **Price the roof** ~20m waiting on Dana
- [ ] **Fix the gate** ~20m @home
- [ ] **Write the plan** ~3h (due 12-Jan-2027)
- [ ] **Long read** ~2h
""", encoding="utf-8")
CAL = TMP / "cal.json"


def ev(title, a, b, **kw):
    return dict({"title": title, "start": a, "end": b, "attendees": 3}, **kw)


CAL.write_text(json.dumps([ev("Staff meeting", "2027-01-05T11:15", "2027-01-05T12:00", location="Clinic")]), encoding="utf-8")
c, o, e = run("kit-meetload", "gap", "--json", CAL, "--profile", "work")
ok(c == 0 and "You have 1h 15m, until 11:15 (Staff meeting is at 11:15)" in o, "until the next meeting", o + e)
ok([x[:3] for x in o.splitlines() if x.startswith("- ")] == ["- 1", "- 2", "- 3"] and "money/invoice.docx" in o, "overdue first, with its document", o)
ok("Price the roof" not in o and "Fix the gate" not in o and "1 waiting on someone and 1 for another place" in o, "what isn't ready is left out", o)
c, o, e = run("kit-meetload", "gap", "--json", CAL, "--at", "office", "--as-json")
ok(json.loads(o)["minutes"] == 40, "less the drive to it", o + e)
c, o, e = run("kit-meetload", "gap", "--minutes", "22", "--at", "home")
ok("Fix the gate" in o and "Send the invoice" in o and "Read the draft" not in o, "at home, and only what fits", o + e)
c, o, e = run("kit-meetload", "gap", "--minutes", "5")
ok("take the break" in o, "five minutes is a break", o + e)
c, o, e = run("kit-meetload", "gap", "--minutes", "60", KIT_NOW="2027-01-09T10:00:00", KIT_TODAY="2027-01-09")
ok("rest day" in o and "invoice" not in o, "the rest day is left alone", o + e)
c, o, e = run("kit-meetload", "gap", "--until", "09:00")
ok(c == 1 and "has passed" in e, "a time that's gone", o + e)

WEEK = [ev("Board prep", "2027-01-11T09:00", "2027-01-11T12:00"), ev("Design review", "2027-01-12T10:00", "2027-01-12T11:00", location="Office"),
        ev("Town hall", "2027-01-12T13:00", "2027-01-12T17:00"), ev("Checkup", "2027-01-14T10:00", "2027-01-14T11:00", location="Clinic")]
CAL.write_text(json.dumps(WEEK), encoding="utf-8")
before = CAL.read_bytes()
V = ("versions", "--json", CAL, "--profile", "work", "--office", "Tue,Wed")
c, o, e = run("kit-meetload", *V, "--change", "office Mon,Wed,Thu", "--change", "move design review to Thu 11:10",
              "--change", "add Offsite Mon 12:00 5h", "--as-json")
d = json.loads(o or "{}")
ok(c == 0 and d["as_it_is"]["drive"] == 160 and d["changed"]["drive"] == 240, "the commute by office days", o + e)
ok(d["as_it_is"]["open"] - d["changed"]["open"] == 300 and d["changed"]["too_short"] == 1, "open time and a drive that's too short", d)
ok(d["changed"]["late"] == [], "what was already late has the whole week", d)
c, o, e = run("kit-meetload", *V, "--change", "office Mon", "--change", "add Offsite Mon 12:00 5h", "--change", "add Retreat Tue 9:00 8h")
ok("No longer fits before it's due Tue 12-Jan: Write the plan" in o and "Design review (Tue 10:00) is at the office on a day you wouldn't be there" in o,
   "a deadline that stops fitting, and the wrong place", o + e)
for bad in ("move Nothing to Wed 10:00", "office Funday", "hours 17:00-09:00", "sing", "add X Mon 25:00 1h"):
    c, o, e = run("kit-meetload", *V, "--change", bad)
    ok(c == 1 and e.startswith("kit-meetload:"), f"{bad!r} is refused", o + e)
ok(CAL.read_bytes() == before, "the calendar is only read")

print(f"\nscene, proof, and week tests: {P} passed, {F} failed")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if F else 0)
