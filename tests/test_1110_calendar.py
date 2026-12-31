#!/usr/bin/env python3
"""The calendar in 1.10: sums that don't depend on which calendar is read first (222), the hour that happens twice (223), one reading of a day for
the trades and the Windows free-time search (208), and a clock that moves during a run (187). Invented events in throwaway Kits; the calendar, the
clock, and Outlook are fakes; no network.

Run: python3 tests/test_1110_calendar.py"""
import datetime as dt
import importlib.util
import io
import itertools
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stderr, redirect_stdout

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared")]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-cal-")).resolve()
KIT = TMP / "home/kit"
for d in ("memory/context", ".install/shared/morning", ".install/state", ".install/logs"):
    (KIT / d).mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex Vale"\n', encoding="utf-8")
for k in [k for k in os.environ if k.startswith("KIT_")]:
    os.environ.pop(k)
os.environ.update(KIT_DIR=str(KIT), HOME=str(TMP / "home"), USERPROFILE=str(TMP / "home"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", TZ="America/New_York")
ZONES = hasattr(time, "tzset")                  # Windows keeps its own zone, so what needs New York's isn't asked there
if ZONES:
    time.tzset()
import kit_calread as cal  # noqa: E402
import kit_call  # noqa: E402
import kit_lock  # noqa: E402
import kit_occur as occ  # noqa: E402
import kit_recur as rec  # noqa: E402
import kit_roles as roles  # noqa: E402
import kit_trademeets as tm  # noqa: E402

fails = []
D, T = dt.date, dt.datetime
MON = D(2026, 12, 21)


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:700]}"))
    if not cond:
        fails.append(what)


def ics(*events, name="c.ics"):
    p = TMP / name
    p.write_text("BEGIN:VCALENDAR\n" + "".join(f"BEGIN:VEVENT\n{e}\nEND:VEVENT\n" for e in events) + "END:VCALENDAR\n", encoding="utf-8")
    return p


def js(events):
    p = TMP / "c.json"
    p.write_text(json.dumps(events), encoding="utf-8")
    return p


def run(name, *a, today="2026-12-21"):
    env = {k: v for k, v in os.environ.items() if k != "XPC_SERVICE_NAME"}
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, encoding="utf-8", timeout=120,
                       env=dict(env, KIT_TODAY=today, KIT_NOW=today + "T08:00:00"), stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def E(title, a, b=None, **k):
    return dict({"title": title, "start": a}, **({"end": b} if b is not None else {}), **k)


# ---------------------------------------------------------------- 222: only the days asked for (R20)
print("the days asked for")
who = dict(attendees=3, notes="", organizer="Pat")
week = [E("Sync", "2025-12-22T10:00", "2025-12-22T11:00", **who), E("Sync", "2026-12-22T10:00", "2026-12-22T11:00", **who), E("Catch up", "2026-12-28T00:00", "2026-12-28T01:00", **who),
        E("Call", "2026-12-20T23:00", "2026-12-21T00:00", **who), E("Hold", "2026-12-20T23:00", "2026-12-21T00:30", **who)]
want = ["Sync 2026-12-22", "Hold 2026-12-20"]
got = [f"{e['title']} {e['start'][:10]}" for e in cal.read(MON, D(2026, 12, 28), js=js(week))]
ok(got == want, "a JSON file gives what's on in the days asked for: one still on at the first midnight is in, one that ends then or begins at the last isn't", got)
P2 = "ATTENDEE:mailto:a@example.com\nATTENDEE:mailto:b@example.com\nORGANIZER;CN=Pat:mailto:pat@example.com"
stamp = lambda s: s.replace("-", "").replace(":", "") + "00"  # noqa: E731
got = [f"{e['title']} {e['start'][:10]}" for e in cal.read(MON, D(2026, 12, 28), ics=ics(*[f"UID:{i}\nSUMMARY:{e['title']}\nDTSTART:{stamp(e['start'])}\nDTEND:{stamp(e['end'])}\n{P2}" for i, e in enumerate(week)]))]
ok(got == want, "and so does an .ics file, at both ends", got)
got = [e["title"] for e in cal.read(MON, D(2026, 12, 28), js=js([E("Leave", "2026-12-18", "2026-12-21", all_day=True), E("Old leave", "2026-12-01", "2026-12-02", all_day=True), E("Next", "2026-12-28", "2026-12-28", all_day=True)]))]
ok(got == ["Leave"], "whole days go by their dates", got)
r = run("kit-meetprep", "purpose", "--json", js(week[:2]))
ok(r[0] == 0 and "2026-12-22 10:00  Sync:" in r[1] and "2025" not in r[1] and "more date" not in r[1], "last year's invitation isn't in next week's", r)

# ---------------------------------------------------------------- 222: which calendar was read first (R21)
print("two calendars, either order")
RULES = roles.rules("- work: 40 a week: [Work]\n- family: 10 a week: [Family]\n")[0]
two = [E("Team dinner", "2026-12-22T18:00", "2026-12-22T19:00", calendar="Work"), E("Team dinner", "2026-12-22T18:00", "2026-12-22T19:00", calendar="Family")]
see = lambda evs: ({n: v["hours"] for n, v in roles.count(evs, RULES, MON, D(2026, 12, 28))["roles"].items()}, [q["role"] for q in roles.quiet(evs, RULES, MON, 1)])  # noqa: E731
ok(see(two) == see(two[::-1]) == ({"work": 1.0, "family": 0.0}, ["family"]), "an event on two calendars is the first role's in roles.md, whichever was read first", (see(two), see(two[::-1])))
ok([r["calendars"] for r in occ.rows(two, T(2026, 12, 21), T(2026, 12, 28))] == [["Work", "Family"]], "its row names both calendars")
three = [E("Board", "2026-12-22T09:00", "2026-12-22T10:00", organizer="Ana"), E("Board", "2026-12-22T09:00", "2026-12-22T10:00"), E("Board", "2026-12-22T09:00", "2026-12-22T10:00", organizer="Bo", recurring=True)]
counts = {len(occ.rows(list(p), T(2026, 12, 21), T(2026, 12, 28))) for p in itertools.permutations(three)}
ok(counts == {2}, "a copy with no organizer doesn't join two people's meetings into one, in any order", counts)

# ---------------------------------------------------------------- 222: an end that isn't known (X21)
print("an event with no end")
(KIT / "memory/context/roles.md").write_text("- family: 10 a week: dinner\n", encoding="utf-8")
for label, more in (("no end", {}), ("an end before its start", {"end": "2026-12-22T17:00"}), ("a word for an end", {"end": "later"})):
    f = js([dict(E("Elders", "2026-12-22T18:00", attendees=4), **more)])
    r = run("kit-meetload", "roles", "--quiet", "--json", f)
    ok(r[0] == 0 and "Wed 23-Dec-2026, 18:00" in r[1] and "couldn't be read in full (when it ends): Elders" in r[1], f"{label}: that evening isn't offered, and it's said", r)
    r = run("kit-meetload", "--from", "2026-12-21", "--weeks", "1", "--json", f)
    ok("| Mon 21-Dec | 1 | 1.0 |" in r[1] and "counted as an hour" in r[1], f"{label}: it's one meeting of an hour, and that's said", r)
f = js([E("Elders", "2026-12-22T18:00", attendees=4)])
r = json.loads(run("kit-meetload", "roles", "--quiet", "--json", f, "--as-json")[1])
ok("Elders" in r["incomplete"] and r["quiet"][0]["evening"]["day"] == "2026-12-23", "--as-json says it too", r)
r = run("kit-meetload", "roles", "--json", f)
ok("couldn't be read in full" in r[1], "and so do the hours by role", r)
ok(roles.free_evening([E("Dinner", "2026-12-22T15:00")], D(2026, 12, 22), 3)[0] == D(2026, 12, 23), "nor is an evening after something that afternoon with no end")
for extra in ([], [E("Elders", "2026-12-22T18:00", "2026-12-22T18:30", calendar="B")]):
    rows = [occ.rows(p, T(2026, 12, 21), T(2026, 12, 28)) for p in ([E("Elders", "2026-12-22T18:00", calendar="A")] + extra, extra + [E("Elders", "2026-12-22T18:00", calendar="A")])]
    ok(all(len(x) == 1 and x[0]["e"] == (T(2026, 12, 22, 18, 30) if extra else T(2026, 12, 22, 19)) and x[0]["guess"] == (not extra) for x in rows), "a copy that knows its end gives it" if extra else "alone, it's an hour", rows)
cal.read(MON, D(2026, 12, 28), js=js([E("Note", "2026-12-22T09:00", "2026-12-22T09:00"), E("Off", "2026-12-22", all_day=True), E("No", "2026-12-22T09:00", my_response="declined")]))
ok(not cal.INCOMPLETE, "a reminder of no length, a whole day, and one you declined aren't said to be short", cal.INCOMPLETE)
cal.read(MON, D(2026, 12, 28), ics=ics("UID:1\nSUMMARY:Lost\nDTSTART:20261299T100000", "UID:2\nSUMMARY:Open\nDTSTART:20261222T100000\nDTEND:oops"))
ok(cal.INCOMPLETE == [("Open", "when it ends"), ("Lost", "when it starts")], "an .ics event whose start or end can't be read is said", cal.INCOMPLETE)

# ---------------------------------------------------------------- 222: rules that repeat (X20, X39)
print("repeating events")
got = lambda rule: rec.dates(rec.parse(rule), D(2026, 2, 13), D(2027, 12, 31))  # noqa: E731
ok(got("FREQ=DAILY;BYMONTHDAY=13;COUNT=3") == [D(2026, 2, 13), D(2026, 3, 13), D(2026, 4, 13)], "every day that's the 13th, three times", got("FREQ=DAILY;BYMONTHDAY=13;COUNT=3"))
ok(got("FREQ=DAILY;BYMONTHDAY=13;BYDAY=FR;COUNT=3") == [D(2026, 2, 13), D(2026, 3, 13), D(2026, 11, 13)] and got("FREQ=DAILY;BYMONTHDAY=-1;COUNT=2") == [D(2026, 2, 28), D(2026, 3, 31)], "with a weekday, and from the month's end")
ok(got("FREQ=WEEKLY;BYMONTHDAY=13;BYDAY=FR;COUNT=3") is None and got("FREQ=DAILY;BYDAY=FR;COUNT=2") == [D(2026, 2, 13), D(2026, 2, 20)], "a weekly rule with a day of the month isn't known; the others are as they were")
for bad in ("oops", "20260231"):
    f = ics(f"UID:1\nSUMMARY:Board\nDTSTART:20260105T100000\nDTEND:20260105T110000\nRRULE:FREQ=MONTHLY;UNTIL={bad}", "UID:2\nSUMMARY:Other\nDTSTART:20260106T100000\nDTEND:20260106T110000")
    r = run("kit-meetload", "--from", "2026-01-05", "--weeks", "1", "--ics", f)
    ok(r[0] == 0 and "| Mon 05-Jan | 2 | 2.0 |" in r[1] and "(how it repeats): Board" in r[1] and "Traceback" not in r[2], f"UNTIL={bad}: the report comes, and names the event", r)

# ---------------------------------------------------------------- 208: the trades, and the Windows search
print("one reading of a day")
if ZONES:
    trade = lambda m: [{"date": D(2026, 12, 22), "open": m}]  # noqa: E731
    ev = E("Review", "2026-12-22T15:00:00Z", "2026-12-22T16:00:00Z", my_response="accepted", attendees=3)
    ok([tm.judge(trade(m), [ev])[0][1] for m in (599, 600, 659, 660)] == ["", "meeting", "meeting", ""], "a meeting written in UTC is held against New York's clock")
    open_ = E("Review", "2026-12-22T10:00", my_response="accepted", attendees=3)
    ok([tm.judge(trade(m), [open_])[0][1] for m in (630, 660)] == ["meeting", ""] and tm.kind(E("x", "2026-12-22T10:00", "2026-12-22T10:00")) == "unread", "one with no end is an hour there too, and one of no length isn't a meeting")
spec = importlib.util.spec_from_file_location("kitcal_win", str(REPO / "platform/windows/calendar/kitcal.py"))
win = importlib.util.module_from_spec(spec)
spec.loader.exec_module(win)


class Item:
    def __init__(self, a, b, busy=2, whole=False):
        self.Start, self.End, self.BusyStatus, self.AllDayEvent = a, b, busy, whole


def free(*items):
    win.allowed_calendars, win.query = lambda ns, out: ["c"], lambda cals, a, b: list(items)
    said = io.StringIO()
    with redirect_stdout(said):
        win.cmd_free(None, win.Args(["--date", "2026-12-22", "--from", "09:00", "--to", "17:00"]), None, set())
    x = json.loads(said.getvalue())
    return [[s["from"][11:] + "-" + s["to"][11:] for s in x[k]] for k in ("busy", "free")]


at = lambda h, m=0: T(2026, 12, 22, h, m)  # noqa: E731
got = free(Item(at(13), at(14)), Item(at(8), at(10)), Item(at(13, 30), at(15)), Item(at(15), at(15, 30)), Item(at(11), at(12), 0), Item(at(0), at(23), 2, True))
ok(got == [["09:00-10:00", "13:00-15:30"], ["10:00-13:00", "15:30-17:00"]], "the Windows free-time search joins what touches, and leaves out free time and whole days", got)
ok(free() == [[], ["09:00-17:00"]] and free(Item(at(8), at(18))) == [["09:00-17:00"], []], "a clear day, and a full one")

# ---------------------------------------------------------------- 222 and 223: the nights the clocks change (R46, X19)
print("the nights the clocks change")
if ZONES:
    rule = roles.rules("- work: 40 a week: review\n")[0]
    for day, n in (("2026-03-15", 3.0), ("2026-03-08", 2.0), ("2026-11-01", 4.0)):
        m = D.fromisoformat(day) - dt.timedelta(days=6)
        x = roles.count([E("Review", day + "T01:00", day + "T04:00")], rule, m, m + dt.timedelta(days=7))["roles"]["work"]
        ok(x["hours"] == x["biggest"]["a_week"] == n, f"{day}, 01:00 to 04:00: {n:g} hours for the role and for its largest title", x)
    a, b = T(2026, 11, 1), T(2026, 11, 2)
    long = lambda raw: [round(occ.hours([(r["s"], r["e"])]), 2) for r in occ.rows(raw, a, b)]  # noqa: E731
    for s, e, n in (("0530", "0630", 1.0), ("0515", "0645", 1.5), ("0545", "0615", 0.5), ("0630", "0730", 1.0), ("0430", "0630", 2.0), ("0730", "0830", 1.0)):
        raw = cal.read(D(2026, 11, 1), D(2026, 11, 2), ics=ics(f"UID:2\nSUMMARY:Night\nDTSTART:20261101T{s}00Z\nDTEND:20261101T{e}00Z"))
        ok(long(raw) == [n] and not cal.INCOMPLETE, f"{s} to {e} UTC on the night the clocks go back is {n:g} hours", (raw, long(raw)))
    ok(long([E("Night", "2026-11-01 01:30", "2026-11-01 01:30")]) == [1.0] and long([E("Night", "2026-11-01 01:45", "2026-11-01 01:15")]) == [0.5], "as the Mac's calendar writes it, too")
    ok(long([E("Night", "2026-11-01T01:30:00-04:00", "2026-11-01T01:30:00-05:00")]) == [1.0], "and with its offsets")
    ok(occ.rows([E("Note", "2026-11-02 01:30", "2026-11-02 01:30")], b, T(2026, 11, 3)) == [], "any other night, 01:30 to 01:30 is no time")
    r = run("kit-meetload", "--from", "2026-10-26", "--weeks", "1", "--json", js([E("Night", "2026-11-01 01:30", "2026-11-01 01:30", recurring=True, attendees=2)]))
    ok("| Mon 26-Oct | 1 | 1.0 |" in r[1] and "| Night | 60 min | 1 | 1.0 |" in r[1], "the week's report has the hour in both its tables", r)

# ---------------------------------------------------------------- 187: a clock that moves during a run
print("a clock that moves during a run")
true = time.time
for jump in (0, 4 * 3600, -4 * 3600):
    looks = itertools.count()
    time.time = lambda jump=jump, looks=looks: true() + jump * next(looks)      # it moves again between any two looks at it
    try:
        r = kit_call.ran([sys.executable, "-c", "print(1)"], limit=60, what="it")
        slow = ""
        try:
            kit_call.ran([sys.executable, "-c", "import time; time.sleep(30)"], limit=1, what="it")
        except kit_call.Failed as e:
            slow = e.why
        with open(TMP / "a.lock", "a+", encoding="utf-8") as one, open(TMP / "a.lock", "a+", encoding="utf-8") as other:
            kit_lock.take(one)
            began = time.monotonic()
            with redirect_stderr(io.StringIO()):
                had = kit_lock.take(other, wait=0.4)
            waited = time.monotonic() - began
            kit_lock.let_go(one)
    finally:
        time.time = true
    ok(0 <= r.took < 60 and slow == "slow", f"a clock moved {jump // 3600:+d} hours: a program's time and its limit are as on a steady one", (r.took, slow))
    ok(had is False and 0.3 < waited < 20, f"a clock moved {jump // 3600:+d} hours: a lock is waited for as long as it was asked to be", (had, waited))   # stopwatch: it was asked to wait 0.4 s; under 20 means the clock that moved by hours didn't hold it

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)}")
sys.exit(1 if fails else 0)
