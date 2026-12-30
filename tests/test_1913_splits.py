#!/usr/bin/env python3
"""1.9.13's splits: what kit-textback did with a wide set of made-up texts before its parts moved to modules of their own is what it does now
(textback_replay.py, textback-answers.json). Nothing here reaches Messages, a calendar, Mail, or Claude. Throwaway folders only.

Run: python3 tests/test_1913_splits.py"""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path[:0] = [str(HERE), str(REPO / "shared")]
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:3000]}"))
    if not cond:
        fails.append(what)


def texts():
    """Every command, a stranger, a wrong or spent code, a repeat, odd characters, a phone that's off, a pause, damaged records."""
    if os.name == "nt":
        print("skip the texts: kit-textback is macOS only")
        return
    import textback_replay
    gone = textback_replay.compared(REPO / "shared/bin/kit-textback", HERE / "textback-answers.json")
    ok(not gone, "each made-up text gets the answer it always got, and does the same things in the same order", gone[:2])


def phone():
    """The parts by themselves, with a stand-in for the phone at the last one, where a reply leaves."""
    if os.name == "nt":
        return
    import textback_replay as tr

    class Stopped(BaseException):
        pass

    class Phone:
        """Takes everything, and the program ends right after the first one it took; or takes it and never says so."""
        def __init__(self, stop=False, silent=False):
            self.took, self.stop, self.silent = [], stop, silent

        def text(self, to, msg):
            self.took.append(msg)
            return ": it didn't answer in time" if self.silent else None

        def file(self, to, path):
            return self.text(to, path)

    r = tr.Replay(REPO / "shared/bin/kit-textback")
    try:
        with tr.stand_ins(r.world):
            tb = r.load()
            tb.main(["once"])
            tb.textout.PHONE = p = Phone(silent=True)
            r.text(tb, "kit todo only once")
            tr.CLOCK[0] += 301
            r.world.account = []
            tb.main(["once"])
            asked = [a["ran"] for a in r.world.account if a["ran"][0] == "todo"]
            ok(len([m for m in p.took if "only once" in m]) == 4 and not asked, "a reply the phone took without saying so is sent again, and its command isn't run again", (p.took, asked))
            state = r.kit / ".install/textback/state.json"
            st = tb.base.load_state()
            st["unsent"] = [{"reply": f"answer {n}", "text": "x", "asked": tr.CLOCK[0], "first": tr.CLOCK[0], "last": 0, "tries": 1, "held": ["k"] if n == 1 else None} for n in (1, 2)]
            tb.base.save_state(st)
            tb.textout.PHONE = p = Phone()
            was, tb.textout.clear_held = tb.textout.clear_held, lambda keys: (_ for _ in ()).throw(Stopped()) if keys else None
            try:
                tb.main(["once"])
            except Stopped:
                pass
            tb.textout.clear_held = was
            tb.main(["once"])
            ok([m for m in p.took if "answer" in m] == ["Kit \u00b7 answer 1", "Kit \u00b7 answer 2"], "stopped right after a kept reply went: it isn't sent a second time, and the next still goes", p.took)
            ok(not tb.base.load_state()["unsent"], "and nothing is left waiting", state.read_text(encoding="utf-8")[:300])
            r.world.account = []
            got = tb.handle("Kit ?", tb.context(tb.read_config()))
            ok(got.startswith("Text me starting with Kit") and not [a for a in r.world.account if a["ran"][0] == "claude"], "\"Kit ?\" on its own is the help, and Claude isn't asked", got)
    finally:
        tr.shutil.rmtree(r.top, ignore_errors=True)


# ---------------------------------------------------------------- the calendar: one row for each date, once (item 175)
VTZ = ("BEGIN:VTIMEZONE\nTZID:Our Own Zone\nBEGIN:STANDARD\nDTSTART:20001101T020000\nRRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU\nTZOFFSETFROM:-0700\nTZOFFSETTO:-0800\nEND:STANDARD\n"
       "BEGIN:DAYLIGHT\nDTSTART:20000301T020000\nRRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU\nTZOFFSETFROM:-0800\nTZOFFSETTO:-0700\nEND:DAYLIGHT\nEND:VTIMEZONE\n")
CALENDAR = "BEGIN:VCALENDAR\nX-WR-CALNAME:Team\\, west\n" + VTZ + "".join("BEGIN:VEVENT\n" + e + "\nEND:VEVENT\n" for e in (
    "UID:a\nSUMMARY:By name\nDTSTART;TZID=Pacific Standard Time:20261020T090000\nDTEND;TZID=Pacific Standard Time:20261020T100000",
    "UID:b\nSUMMARY:By rules\nDTSTART;TZID=Our Own Zone:20261020T090000\nDTEND;TZID=Our Own Zone:20261020T100000",
    "UID:c\nSUMMARY:Long\nDTSTART:20261020T090000\nDURATION:PT2H30M",
    "UID:d\nSUMMARY:Alarmed\nDTSTART:20261021T090000\nDTEND:20261021T093000\nBEGIN:VALARM\nACTION:EMAIL\nSUMMARY:Wake up\nATTENDEE:mailto:x@example.com\nTRIGGER:-PT15M\nEND:VALARM",
    "UID:e\nSUMMARY:Night watch\nDTSTART:20261011T220000\nDTEND:20261012T060000\nRRULE:FREQ=WEEKLY",
    "UID:f\nSUMMARY:Series\nDTSTART;TZID=America/New_York:20261005T083000\nDTEND;TZID=America/New_York:20261005T090000\nRRULE:FREQ=WEEKLY\nEXDATE;VALUE=DATE:20261026",
    "UID:f\nSUMMARY:Series\nRECURRENCE-ID;TZID=America/New_York:20261019T083000\nDTSTART;TZID=America/New_York:20261020T140000\nDTEND;TZID=America/New_York:20261020T143000",
    "UID:g\nSUMMARY:Retreat\nDTSTART;VALUE=DATE:20261020\nDTEND;VALUE=DATE:20261023",
    "UID:h\nSUMMARY:Abroad\nDTSTART:20261025T020000Z\nDTEND:20261025T110000Z\nRRULE:FREQ=WEEKLY;COUNT=2")) + "END:VCALENDAR\n"
ASK = """import sys, json, random, datetime as d
sys.path.insert(0, sys.argv[1])
import kit_calread as c, kit_occur as o, kit_roles as r, kit_slots
D = d.datetime
out = {"ics": sorted([e["title"], e["start"][5:], e["end"][5:], e.get("zone", ""), e.get("calendar", "")] for e in c.from_ics(sys.argv[2], D(2026, 10, 19), D(2026, 11, 2)))}
ev = lambda title, a, b, **more: dict({"title": title, "start": a, "end": b, "attendees": 2}, **more)
out["spring"], out["autumn"] = o.hours([(D(2026, 3, 7, 22), D(2026, 3, 8, 6))]), o.hours([(D(2026, 10, 31, 22), D(2026, 11, 1, 6))])
out["by day"] = [round(o.hours([x]), 2) for x in o.by_day(D(2026, 10, 31, 22), D(2026, 11, 2, 1))]
feeds = [ev("Board", "2026-10-20T09:00", "2026-10-20T10:00", calendar="Work", id="1"), ev("Board", "2026-10-20 09:00", "2026-10-20 10:30", calendar="Home", id="2"),
         ev("board", "2026-10-20T13:00:00Z", "2026-10-20T14:00:00Z", calendar="Third", id="3"),
         ev("Visit", "2026-10-20T13:00", "2026-10-20T14:00", location="North hall"), ev("Visit", "2026-10-20T13:00", "2026-10-20T14:00", location="South hall"),
         ev("Call", "2026-10-20T15:00", "2026-10-20T16:00", location="Room 4", calendar="Work"), ev("Call", "2026-10-20T15:00", "2026-10-20T16:00", location="https://zoom.example/1", calendar="Home"),
         ev("Off", "2026-10-20T17:00", "2026-10-20T18:00", show_as="free"), ev("No", "2026-10-20T17:00", "2026-10-20T18:00", my_response="declined"), ev("Day", "2026-10-20", "2026-10-21", all_day=True)]
for way, f in (("one way", feeds), ("the other", feeds[::-1])):
    out[way] = sorted([x["title"].lower(), x["s"].strftime("%H:%M"), x["e"].strftime("%H:%M"), x["place"]] for x in o.rows(f, D(2026, 10, 20), D(2026, 10, 21)) if x["title"] != "Call")
    out[way] += [len([x for x in o.rows(f, D(2026, 10, 20), D(2026, 10, 21)) if x["title"] == "Call"])]
rnd, bad = random.Random(3), 0                       # against the occupied minutes counted one at a time, over both changes
U = d.timezone.utc
for start in (D(2026, 3, 6), D(2026, 10, 30)):
    for _ in range(12):
        spans = [(a, a + d.timedelta(minutes=rnd.randrange(5, 700, 5))) for a in (start + d.timedelta(minutes=rnd.randrange(0, 4300, 5)) for _ in range(6)) if a.hour not in (1, 2)]
        spans = [(a, b) for a, b in spans if b.hour not in (1, 2)]
        minutes = {m for a, b in spans for m in range(int(a.astimezone(U).timestamp() // 60), int(b.astimezone(U).timestamp() // 60))}
        cut = [x for a, b in spans for x in o.by_day(a, b)]
        days = {x[0].date() for x in cut}
        bad += abs(o.hours(spans) * 60 - len(minutes)) > .01 or abs(sum(o.hours([x for x in cut if x[0].date() == day]) for day in days) * 60 - len(minutes)) > .01
out["bad"] = bad
print(json.dumps(out))
"""


def calendar():
    """The clock changes are New York's, so this needs a computer that takes TZ."""
    if os.name == "nt":
        return
    top = pathlib.Path(tempfile.mkdtemp())
    (top / "c.ics").write_text(CALENDAR, encoding="utf-8")
    env = dict(os.environ, HOME=str(top), USERPROFILE=str(top), KIT_DIR=str(top / "kit"), TZ="America/New_York", PYTHONUTF8="1")
    r = subprocess.run([sys.executable, "-c", ASK, str(REPO / "shared"), str(top / "c.ics")], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    got = json.loads(r.stdout) if r.returncode == 0 else {}
    ok(bool(got), "the calendar's parts answer", r.stderr[-600:])
    if not got:
        return
    rows, named = got["ics"], lambda t: [x[1:3] for x in got["ics"] if x[0] == t]
    try:
        import zoneinfo  # noqa: F401 - Python 3.9
        ok(named("By name") == [["10-20 12:00", "10-20 13:00"]], "a zone by the name Windows gives it is read as that zone, not as here", named("By name"))
    except ImportError:
        pass
    ok(named("By rules") == [["10-20 12:00", "10-20 13:00"]], "a zone the file carries the rules for is read by them", named("By rules"))
    ok(named("Long") == [["10-20 09:00", "10-20 11:30"]], "an event with a length and no end is as long as it says", named("Long"))
    ok(named("Alarmed") == [["10-21 09:00", "10-21 09:30"]] and not named("Wake up"), "an alarm's words aren't the event's")
    ok(named("Night watch") == [["10-18 22:00", "10-19 06:00"], ["10-25 22:00", "10-26 06:00"], ["11-01 22:00", "11-02 06:00"]], "a repeating event that began the evening before the first day is still on", named("Night watch"))
    ok(named("Series") == [["10-20 14:00", "10-20 14:30"]], "one moved date of a series is where it was moved to, once, and a date left out by its day is out", named("Series"))
    ok(named("Abroad") == [["10-24 22:00", "10-25 07:00"], ["10-31 22:00", "11-01 06:00"]], "a series in another zone ends when it ends there, on the night the clocks change too", named("Abroad"))
    ok(named("Retreat") == [["10-20 00:00", "10-23 00:00"]] and all(x[4] == "Team, west" for x in rows) and [x[3] for x in rows if x[0] == "By name"] == ["Pacific Standard Time"], "each date keeps its calendar and the zone it was written in", rows)
    ok((got["spring"], got["autumn"], got["by day"]) == (7.0, 9.0, [2.0, 25.0, 1.0]), "a night over a clock change is as long as it really was", (got["spring"], got["autumn"], got["by day"]))
    want = [["board", "09:00", "10:30", ""], ["visit", "13:00", "14:00", "north hall"], ["visit", "13:00", "14:00", "south hall"], 1]
    ok(got["one way"] == got["the other"] == want, "the same event on three calendars is one, whichever comes first; two places are two; free, declined and all-day aren't there", (got["one way"], got["the other"]))
    ok(got["bad"] == 0, "the hours are the occupied minutes, whole and cut by day, over both clock changes", got["bad"])


def asked():
    """What the commands say of the same calendar."""
    top = pathlib.Path(tempfile.mkdtemp())
    kit = top / "kit"
    (kit / "memory/context").mkdir(parents=True)
    (kit / "memory/context/calendar.md").write_text("# Calendar\n\n- **Working hours and time zone:** 09:00-17:00\n", encoding="utf-8")
    (kit / "QUEUE.md").write_text("# Queue\n\n## Pat\n\n- [ ] **Order chairs** ~1h (added 01-Oct-2026, due 28-Oct-2026)\n\n## Kit\n\n## Waiting on others\n\n", encoding="utf-8")
    (kit / "quarter").mkdir()
    (kit / "quarter/quarters.json").write_text(json.dumps({"parts": [{"name": "Work", "words": ["review"], "hours": 20, "goals": []}], "quarters": {}}), encoding="utf-8")
    ev = lambda title, a, b, **more: dict({"title": title, "start": a, "end": b, "attendees": 2, "all_day": False}, **more)  # noqa: E731
    put = lambda name, rows: (top / name).write_text(rows if isinstance(rows, str) else json.dumps(rows), encoding="utf-8") and str(top / name)  # noqa: E731
    env = dict({k: v for k, v in os.environ.items() if not k.startswith("KIT_")}, HOME=str(top), USERPROFILE=str(top), KIT_DIR=str(kit), KIT_TODAY="2026-10-27", KIT_NOW="2026-10-27T08:00:00", TZ="America/New_York", PYTHONUTF8="1")

    def run(name, *words):
        r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name)] + list(words), capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        return r.stdout + r.stderr
    f = put("a.json", [ev("Flight", "2026-10-28 13:00", "2026-10-29 02:00"), ev("Night call", "2026-10-29 22:00", "2026-10-30 09:45")])
    r = run("kit-meetload", "fit", "--date", "2026-10-28", "--profile", "work", "--json", f, "--as-json")
    ok('"free": 240' in r, "a flight from 13:00 takes the afternoon: the day has four hours, not eight", r[:300])
    r = run("kit-meetload", "--from", "2026-10-26", "--weeks", "1", "--profile", "work", "--json", f)
    ok("Fri 30-Oct 9:45 AM to 5:00 PM" in r, "a call that ran past midnight takes the next morning's first minutes", r[-900:])
    f = put("b.json", [ev("Review", "2026-10-28 10:00", "2026-10-28 11:00", calendar="Work", id="1"), ev("Review", "2026-10-28 10:00", "2026-10-28 11:00", calendar="Home", id="2"),
                       ev("Review", "2026-10-28 12:00", "2026-10-28 13:00", my_response="declined"), ev("Review", "2026-10-28 14:00", "2026-10-28 15:00", show_as="free")])
    r = run("kit-quarter", "hours", "2026-10-28", "--json", f)
    ok("Work 1 h" in r, "kit-quarter counts a meeting on two calendars once, and none declined or marked free", r)
    block = ("propose", "--block", "2026-10-28 14:15 30m Focus")
    r = run("kit-holds", *block, "--calendar-json", f)
    ok("drafted" in r, "a hold can go where the calendar says free", r)
    r = run("kit-holds", *block, "--calendar-json", put("c.json", "<html>an error page</html>"))
    ok("couldn't be read" in r, "kit-holds says when the calendar couldn't be read", r)
    if os.name != "nt":
        r = run("kit-holds", "propose", "--block", "2026-10-29 14:15 30m Later", "--calendar-json", put("d.json", [ev("Abroad", "2026-10-29T18:00:00Z", "2026-10-29T19:00:00Z")]))
        ok("clashes" in r, "a meeting written in UTC is in the way at its own hour here", r)


def series_date():
    """F1639: kitcal on Windows, one date of a repeating event and another calendar."""
    spec = importlib.util.spec_from_file_location("kitcal_win", str(REPO / "platform/windows/calendar/kitcal.py"))
    kc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kc)

    class Event:
        def __init__(self, state):
            self.__dict__.update(RecurrenceState=state, IsRecurring=bool(state), Subject="Board", did=[])

        def __setattr__(self, name, value):
            self.did.append(name)

        def Save(self):
            self.did.append("Save")

        def Move(self, target):
            self.did.append("Move")
            return self
    kc.calendar_named = lambda ns, name, *more: type("C", (), {"Name": name})()
    kc.ensure_writable, kc.describe, kc.emit = lambda *a: None, lambda e: "x", lambda x: None
    for state in (0, 1, 2, 3):
        e, err = Event(state), io.StringIO()
        kc.find_event = lambda *a, e=e: e
        code = 0
        with contextlib.redirect_stderr(err):
            try:
                kc.cmd_update(None, type("A", (), {"opt": lambda self, k: {"id": "1", "cal": "Home", "title": "New"}.get(k)})(), "", [])
            except SystemExit as x:
                code = x.code
        if state:
            ok(code == 1 and not e.did and "Nothing was changed" in err.getvalue(), f"one date of a series isn't moved to another calendar, and nothing is changed first ({state})", (code, e.did, err.getvalue()))
        else:
            ok(code == 0 and "Move" in e.did, "an event of its own still moves", (code, e.did, err.getvalue()))


# ---------------------------------------------------------------- the library in parts (item 167)
def library():
    """Every library command over a made-up library: what it printed, what it returned, and what was left on disk are what they were in 1.9.12."""
    if os.name == "nt":
        print("skip the library's replay: its made-up file names and /usr/bin programs are the Mac's and Linux's")
        return
    import library_replay
    gone = library_replay.compared(REPO / "shared/bin/kit-library", HERE / "library-answers.json")
    ok(not gone, "each library command answers as it did, and leaves the same files", gone[:2])


STOPS = """import contextlib, importlib.machinery as im, importlib.util as iu, io, json, os, pathlib, shutil, sys, tempfile
sys.path.insert(0, sys.argv[1])
import kit_save, kit_libcatalog as catalog, kit_libconf as conf, kit_libbase as base, kit_libout as out
way = sys.argv[2]
class Stopped(BaseException): pass
top = pathlib.Path(os.environ["KIT_DIR"]).parent
count, stop, real = [0], [0], {}
def step(half=None):
    count[0] += 1
    if count[0] == stop[0]:
        if half: half()
        raise Stopped()
def around(where, name):
    was = getattr(where, name)
    def f(*a, **k):
        def half():
            if name == "copyfile": pathlib.Path(a[1]).write_bytes(pathlib.Path(a[0]).read_bytes()[:3])
        step(half)
        got = was(*a, **k)
        step()
        return got
    setattr(where, name, f)
if way == "no links":
    def nolink(*a, **k): raise OSError(1, "no links here")
    os.link = nolink
for where, name in ((os, "link"), (os, "rename"), (os, "replace"), (os, "open"), (shutil, "copyfile"), (shutil, "rmtree"), (kit_save, "text"), (catalog, "connect"), (catalog, "index_paths")):
    if hasattr(where, name): around(where, name)
was_unlink = pathlib.Path.unlink
def unlink(self, *a, **k):
    step(); was_unlink(self, *a, **k); step()
pathlib.Path.unlink = unlink
bad, n = [], 0
while True:
    n += 1
    here = top / ("run %d" % n)
    folder, box = here / "Kit Output", here / "outbox"
    (folder / "Other").mkdir(parents=True)
    (folder / "Other/one.txt").write_text("his own")
    base.OUTBOX, base.STATE, base.DB, base.CONFIG = box, here, here / "index.db", here / "collections.json"
    out.DELIVERED, out.NO_MIRROR = here / "delivered.log", here / "no-mirror.txt"
    base.CONFIG.write_text(json.dumps({"output": {"folder": str(folder)}, "collections": [{"name": "out", "folders": [str(folder)]}]}))
    for job, files in (("a", ("one.txt", "two.txt")), ("b", ("three.txt",))):
        (box / job).mkdir(parents=True)
        for f in files: (box / job / f).write_text("the whole of " + f)
        (box / job / "manifest.json").write_text(json.dumps({"kind": "other", "dir": "Other", "replace": way == "replace", "no_mirror": True, "files": [{"file": f, "as": f} for f in files]}))
    count[0], stop[0] = 0, n
    try:
        out.flush(conf.load_config())
        stopped = False
    except Stopped:
        stopped = True
    stop[0] = 0
    with contextlib.redirect_stdout(io.StringIO()): out.flush(conf.load_config())
    got = {p.name: p.read_text() for p in (folder / "Other").iterdir()}
    want = {"one.txt": "his own", "one (2).txt": "the whole of one.txt", "two.txt": "the whole of two.txt", "three.txt": "the whole of three.txt"}
    if way == "replace": want = {f: "the whole of " + f for f in ("one.txt", "two.txt", "three.txt")}
    if way == "no links": got = {k: v for k, v in got.items() if v}      # a name taken and not yet filled may be left, empty
    log = [ln.split(chr(9))[2] for ln in out.DELIVERED.read_text(encoding="utf-8").splitlines()]
    db = catalog.connect()
    known = sorted(pathlib.Path(p).name for (p,) in db.execute("SELECT path FROM docs"))
    db.close()
    waiting = [p.name for p in box.iterdir() if (p / "manifest.json").exists()]
    if way == "no links" and sorted(got.values()) == sorted(want.values()): want = got
    if got != want or len(log) != 3 or len(set(log)) != 3 or len(known) != 3 or waiting: bad.append([n, got, log, known, waiting])
    if not stopped: break
print(json.dumps({"steps": n - 1, "bad": bad[:3], "of": len(bad)}))
"""


def stops():
    """A delivery stopped before and after each thing it does, then taken up again: each file arrives once, whole, and nothing is written over."""
    for way in ("plain", "replace", "no links"):
        if way == "no links" and os.name == "nt":
            continue
        top = pathlib.Path(tempfile.mkdtemp())
        env = dict({k: v for k, v in os.environ.items() if not k.startswith("KIT_")}, HOME=str(top), USERPROFILE=str(top), KIT_DIR=str(top / "kit"), PYTHONUTF8="1")
        r = subprocess.run([sys.executable, "-c", STOPS, str(REPO / "shared"), way], capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
        got = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
        ok(got.get("steps", 0) > 20 and not got["of"], f"a delivery stopped at any step is finished by the next one, once ({way}: {got.get('steps')} steps)", got or r.stderr[-900:])


FAULTS = """import contextlib, io, json, os, pathlib, subprocess, sys, types
sys.path.insert(0, sys.argv[1])
import kit_libcatalog as catalog, kit_libconf as conf, kit_libbase as base, kit_libout as out
top, res = pathlib.Path(os.environ["KIT_DIR"]).parent, {}
folder = top / "Kit Output"
folder.mkdir()
base.LIBRARY.mkdir(parents=True)
base.CONFIG.write_text(json.dumps({"output": {"folder": str(folder)}, "collections": []}))
for job in ("a", "b", "c"):
    (base.OUTBOX / job).mkdir(parents=True)
    (base.OUTBOX / job / "f.txt").write_text(job)
    (base.OUTBOX / job / "manifest.json").write_text(json.dumps({"kind": "other", "dir": "Other", "files": [{"file": "f.txt", "as": job + ".txt"}]}))
real = out.shutil.copyfile
def copyfile(src, dest, **k):
    if "b" in pathlib.Path(src).parent.name: raise PermissionError(1, "not here")
    return real(src, dest, **k)
out.shutil.copyfile = copyfile
app, handed = catalog.run_in_app, []
catalog.run_in_app = lambda argv: handed.append(argv) or 0
said = io.StringIO()
with contextlib.redirect_stdout(said): out.cmd_flush([])
log = out.DELIVERED.read_text(encoding="utf-8") if out.DELIVERED.exists() else ""
res["one refused"] = [said.getvalue().count("Delivered:"), log.count(".txt"), len(handed), sorted(p.name for p in base.OUTBOX.iterdir())]
base.APP = top
def opened(o, e, code):
    def run(cmd, **k):
        for flag, words in (("--stdout", o), ("--stderr", e)): pathlib.Path(cmd[cmd.index(flag) + 1]).write_text(words)
        if code is not None and "--exit-code-to" in cmd: pathlib.Path(cmd[cmd.index("--exit-code-to") + 1]).write_text(str(code))
        return types.SimpleNamespace(returncode=0, stderr="")
    return run
res["codes"] = []
for args in (("Delivered: x", "kit-library: no room", 1), ("", "a word of warning", 0), ("done", "", 0), ("half", "", None)):
    catalog.subprocess = types.SimpleNamespace(run=opened(*args), TimeoutExpired=subprocess.TimeoutExpired)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): res["codes"].append(app(["flush"]))
print(json.dumps(res))
"""


def faults():
    top = pathlib.Path(tempfile.mkdtemp())
    env = dict({k: v for k, v in os.environ.items() if not k.startswith("KIT_")}, HOME=str(top), USERPROFILE=str(top), KIT_DIR=str(top / "kit"), PYTHONUTF8="1")
    r = subprocess.run([sys.executable, "-c", FAULTS, str(REPO / "shared")], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    got = json.loads(r.stdout) if r.returncode == 0 else {}
    ok(got.get("one refused") == [2, 2, 1, ["b"]], "one delivery macOS refuses: the others arrive, are said and logged, and only it waits for KitLibrary.app", got or r.stderr[-900:])
    ok(got.get("codes") == [1, 0, 0, 1], "KitLibrary.app's run ends with its own exit code: an error isn't hidden by what else it printed, and a run that broke off isn't a success", got)

    # the app's side of it: kit-library writes its code where its caller asked, and nowhere else
    tool = str(REPO / "shared/bin/kit-library")
    (top / "kit-library-x").mkdir()
    for at, there in ((top / "kit-library-x/code", True), (top / "kit-library-x/other", False), (top / "code", False)):
        subprocess.run([sys.executable, tool, "--check", "--exit-code-to", str(at)], capture_output=True, env=dict(env, KIT_LIBRARY_IN_APP="1"), timeout=120)
        ok(at.exists() == there and (not there or at.read_text(encoding="utf-8").strip() == "0"), f"the exit code goes only to the file run_in_app made room for ({at.parent.name}/{at.name})")

    if os.name == "nt" or os.geteuid() == 0:
        return
    docs, shut = top / "Docs", top / "Docs/Shut"
    shut.mkdir(parents=True)
    (shut / "kept.txt").write_text("still here", encoding="utf-8")
    (docs / "gone.txt").write_text("not for long", encoding="utf-8")
    run = lambda *a: subprocess.run([sys.executable, tool, *a], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)  # noqa: E731
    run("add", "docs", str(docs))
    run("index")
    (docs / "gone.txt").rename(top / "gone.txt")
    shut.chmod(0)
    try:
        r = run("index", "--quiet")
    finally:
        shut.chmod(0o755)
    ok("Shut" in r.stdout and "can't be read" in r.stdout and "1 gone" in r.stdout, "a folder inside that can't be read is said, in the nightly run too", r.stdout + r.stderr)
    ok("kept" in run("search", "still").stdout and "Nothing found" in run("search", "long").stdout, "and what's cataloged from it is kept, while a file that's really gone is dropped")


def main():
    texts()
    phone()
    calendar()
    asked()
    series_date()
    library()
    stops()
    faults()
    print(f"\n{len(fails)} failed" if fails else "\nall passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
