#!/usr/bin/env python3
"""Tests kit-timeline (dates and durations against working days, holidays, boards, freezes, and leave) with synthetic
documents. python3 tests/test_timeline.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "shared"))
import docfixtures  # noqa: E402

TOOL = REPO / "shared/bin/kit-timeline"
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "kit"
LIB = TMP / "library"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, detail)


os.environ["KIT_DIR"] = str(KIT)
loader = importlib.machinery.SourceFileLoader("kit_timeline", str(TOOL))
spec = importlib.util.spec_from_loader("kit_timeline", loader)
tl = importlib.util.module_from_spec(spec)
loader.exec_module(tl)
D = dt.date

# ---- calendars
fed = tl.us_federal(2027)
ok(fed.get(D(2027, 1, 18)) == "Martin Luther King Jr. Day" and fed.get(D(2027, 5, 31)) == "Memorial Day",
   "Monday holidays")
ok(fed.get(D(2027, 6, 18)) == "Juneteenth" and fed.get(D(2027, 7, 5)) == "Independence Day",
   "a Saturday holiday is observed the Friday before, a Sunday one the Monday after")
ok(fed.get(D(2027, 12, 24)) == "Christmas Day" and fed.get(D(2027, 12, 31)) == "New Year's Day",
   "New Year's Day 2028 (a Saturday) is observed on 31-Dec-2027")
ok(fed.get(D(2027, 11, 25)) == "Thanksgiving Day" and fed.get(D(2027, 10, 11)) == "Columbus Day", "Thanksgiving, Columbus")
mkt = tl.us_market(2027)
ok(tl.easter(2026) == D(2026, 4, 5) and tl.easter(2027) == D(2027, 3, 28), "Easter")
ok(mkt.get(D(2027, 3, 26)) == "Good Friday" and D(2027, 12, 31) not in mkt and D(2027, 10, 11) not in mkt,
   "the market: Good Friday closed; no Saturday New Year's make-up; Columbus Day open")
th = tl.cadence("every other Thursday from 07-Jan-2027", D(2026, 12, 1), D(2027, 2, 28))
ok(th == [D(2027, 1, 7), D(2027, 1, 21), D(2027, 2, 4), D(2027, 2, 18)], "every other Thursday from a date", th)
ok(tl.cadence("first Tuesday", D(2027, 1, 1), D(2027, 3, 31)) == [D(2027, 1, 5), D(2027, 2, 2), D(2027, 3, 2)],
   "first Tuesday")
ok(tl.cadence("1st and 3rd Wednesday", D(2027, 1, 1), D(2027, 1, 31)) == [D(2027, 1, 6), D(2027, 1, 20)], "1st and 3rd")
ok(tl.cadence("12-Jan-2027, 2027-02-09", D(2027, 1, 1), D(2027, 3, 1)) == [D(2027, 1, 12), D(2027, 2, 9)], "plain dates")
ok(tl.cadence("not set", D(2027, 1, 1), D(2027, 3, 1)) is None, "not set: no board")

# ---- a project
(KIT / "memory/context").mkdir(parents=True)
(KIT / "briefs").mkdir()
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`.\n")
setup = (REPO / "kit/memory/context/timeline.md").read_text()
setup = setup.replace("- **Review board:** not set.", "- **Review board:** every other Thursday from 07-Jan-2027.")
setup = setup.replace("- **Change board:** not set.", "- **Change board:** every Tuesday.")
setup = setup.replace("- **Freezes:** not set.", "- **Freezes:** 15-Dec-2026 to 04-Jan-2027.")
setup = setup.replace("- **Leave:** not set.", "- **Leave:** 08-Feb-2027 to 12-Feb-2027.")
(KIT / "memory/context/timeline.md").write_text(setup)
drafts = LIB / "artifacts/orders/drafts"
drafts.mkdir(parents=True)
md = drafts / "orders-GDS-v1.md"
md.write_text("""# Orders GDS

## 2 Commercials

The contract was signed on 06-Dec-2026 and renews on 01-Jan-2028.

## 1 Document history

| Version | Date | Author |
|---|---|---|
| 0.1 | 05-Dec-2026 | architect |

## 6 Implementation plan

Phase 1 runs 6 weeks, from 04-Jan-2027 to 12-Feb-2027.

Phase 2 runs 4 weeks, from 15-Feb-2027 to 26-Mar-2027.

The build takes 15 working days, from 11-Jan-2027 to 22-Jan-2027.

Integration testing ends 05-Mar-2027 - 01-Mar-2027.

Go-live is planned for 26-Dec-2026.

The design goes to the ARB on 14-Jan-2027.

Cutover on 18-Jan-2027.

Deploy to production on 15-Dec-2026.

UAT will finish by 01-Dec-2026.

The pilot was completed on 01-Nov-2026.

UAT sign-off on 10-Feb-2027.

Training starts 09-Feb-2027.

| Stage | Start | End | Duration |
|---|---|---|---|
| Design | 04-Jan-2027 | 15-Jan-2027 | 2 weeks |
| Build | 18-Jan-2027 | 26-Feb-2027 | 3 weeks |

| Wave | Start | End | Working days |
|---|---|---|---|
| Wave 1 | 01-Mar-2027 | 12-Mar-2027 | 10 |
| Wave 2 | 15-Mar-2027 | 26-Mar-2027 | 7 |
""")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-11")


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, env=ENV)


r = run(md, "--json")
ok(r.returncode == 1, "a FAIL exits 1", r.stderr)
res = json.loads(r.stdout or "{}")
fs = res.get("findings", [])


def has(level, check, *words):
    return any(f["level"] == level and f["check"] == check and all(w in f["say"] + " " + f["words"] for w in words)
               for f in fs)


ok(not any("Phase 1" in f["words"] and f["check"] == "duration" for f in fs),
   "6 weeks from 04-Jan to 12-Feb (5.7 weeks) holds up")
ok(has("NOTE", "leave", "12-Feb-2027 falls in your leave"), "and its last day is in your leave: NOTE")
ok(has("FAIL", "duration", "15-Feb-2027 to 26-Mar-2027 is 5.7 weeks, not 4"), "4 weeks that are really 5.7: FAIL")
ok(has("FAIL", "duration", "is 9 working days, not 15"), "working days leave out weekends and MLK Day")
ok(has("FAIL", "order", "ends (01-Mar-2027) before it starts (05-Mar-2027)"), "a range that ends before it starts")
ok(has("FAIL", "freeze", "26-Dec-2026 is inside the change freeze") and has("RISK", "non-working", "26-Dec-2026 is a Saturday"),
   "a go-live in the freeze, on a Saturday")
ok(has("RISK", "review board", "doesn't meet on 14-Jan-2027", "before it: 07-Jan-2027", "after it: 21-Jan-2027"),
   "an ARB date that isn't a board date, with the dates either side")
ok(has("RISK", "non-working", "18-Jan-2027 is Martin Luther King Jr. Day"), "a cutover on a holiday")
ok(not has("RISK", "change board", "18-Jan-2027"), "a change board fits before 18-Jan-2027")
ok(has("FAIL", "freeze", "15-Dec-2026") and has("RISK", "change board", "before 15-Dec-2026"),
   "a deployment in the freeze, too soon for the change board")
ok(has("RISK", "passed", "01-Dec-2026 has passed"), "a planned date that has passed")
ok(not any("01-Nov-2026" in f["say"] for f in fs), "a past date spoken of as done is fine")
ok(has("RISK", "leave", "10-Feb-2027 falls in your leave"), "a sign-off in your leave: RISK")
ok(has("NOTE", "leave", "09-Feb-2027"), "another date in your leave: NOTE")
ok(not any("05-Dec-2026" in f["say"] for f in fs), "the document history isn't checked")
ok(not any("01-Jan-2028" in f["say"] for f in fs), "a date outside schedule text isn't checked")
ok(not any("Design" in f["words"] and f["check"] == "duration" for f in fs), "a table row that holds up")
ok(has("FAIL", "duration", "18-Jan-2027 to 26-Feb-2027 is 5.7 weeks, not 3"), "a table row that doesn't")
ok(has("FAIL", "duration", "15-Mar-2027 to 26-Mar-2027 is 10 working days, not 7")
   and not any("01-Mar-2027 to 12-Mar-2027" in f["say"] for f in fs), "a numeric Working days column")
cal = TMP / "cal.json"
cal.write_text(json.dumps([{"title": "PTO", "all_day": True, "start": "2027-03-01T00:00", "end": "2027-03-02T00:00"},
                           {"title": "Holiday", "all_day": True, "calendar": "US Holidays", "start": "2027-03-03"}]))
r = run(md, "--json", "--calendar-json", cal)
fs = json.loads(r.stdout)["findings"]
ok(has("NOTE", "leave", "01-Mar-2027 falls in your leave (calendar)"), "leave from a calendar file")
ok(not has("NOTE", "leave", "03-Mar-2027"), "a holiday calendar's events aren't your leave")
# a .docx draft, newer: picked by default
docx = drafts / "orders-GDS-v2.docx"
docfixtures.docx(docx, [("h1", "Plan"), ("p", "Phase A runs 2 weeks, from 04-Jan-2027 to 29-Jan-2027."),
                        ("table", [["Stage", "Start", "End", "Duration"], ["Build", "01-Feb-2027", "12-Feb-2027", "2 weeks"]])])
t = md.stat().st_mtime + 60
os.utime(docx, (t, t))
r = run("orders", "--json")
res = json.loads(r.stdout or "{}")
ok(res.get("document", "").endswith("orders-GDS-v2.docx"), "the project's newest draft by default", res.get("document"))
ok([f["say"] for f in res["findings"] if f["check"] == "duration"] ==
   ["04-Jan-2027 to 29-Jan-2027 is 3.7 weeks, not 2 (\"2 weeks\")"], "a .docx paragraph and table", res["findings"])
r = run("orders", "--write")
rep = LIB / "artifacts/orders/reviews/orders-gds-v2-timeline-2026-12-11.md"
ok(r.returncode == 1 and rep.exists(), "--write saves the report in reviews/", r.stdout + r.stderr)
ok("[work]" in rep.read_text().splitlines()[0] and "## FAIL" in rep.read_text(), "the report")
latest = json.loads((KIT / "briefs/timeline-latest.json").read_text())
ok(latest["checks"]["orders/orders-GDS-v2.docx"]["fail"] == 1, "timeline-latest.json counts it", latest)
clean = drafts / "clean.md"
clean.write_text("## Plan\n\nPhase 1 runs 2 weeks, from 04-Jan-2027 to 15-Jan-2027.\n\nKick-off on 09-Jan-2027.\n")
r = run(clean)
ok(r.returncode == 0 and "RISK 1" in r.stdout, "a RISK alone exits 0", r.stdout)
r = run(clean, "--strict")
ok(r.returncode == 1, "--strict: a RISK exits 1")
r = run("holidays", "2027")
ok("24-Dec-2027  Fri  Christmas Day" in r.stdout and "31-Dec-2027  Fri  New Year's Day" in r.stdout, "holidays YEAR",
   r.stdout)
(KIT / "memory/context/timeline.md").write_text(setup.replace("- **Holiday calendars:** us-federal.",
                                                              "- **Holiday calendars:** us-market.")
                                                .replace("- **Other days off:** not set.",
                                                         "- **Other days off:** 24-Dec-2027."))
r = run("holidays", "2027")
ok("26-Mar-2027  Fri  Good Friday" in r.stdout and "11-Oct-2027" not in r.stdout
   and "24-Dec-2027  Fri  Christmas Day" in r.stdout, "us-market, and other days off", r.stdout)
r = run("nowhere")
ok(r.returncode == 2 and "no project folder" in r.stderr, "an unknown project says so")
shutil.rmtree(TMP)
print(f"\nkit-timeline tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
