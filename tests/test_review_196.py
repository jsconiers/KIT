#!/usr/bin/env python3
"""The findings of the 1.9.6 review, one case each: a small invented input, and what should come of it."""
import datetime as dt, json, os, pathlib, re, sqlite3, subprocess, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from review_cases import ROOT, SHARED, Kit, case, missing, run_all

REVIEW = "1.9.6"
WIN = os.name == "nt"
ICS = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:1\nDTSTART:{start}\nDTEND:{end}\nRRULE:{rule}\nSUMMARY:Board\nEND:VEVENT\nEND:VCALENDAR\n"
# Written out by hand from a 2026 calendar: the second Tuesday, the last Friday, and the first weekday of each month.
SECOND_TUESDAY = "01-13 02-10 03-10 04-14 05-12 06-09 07-14 08-11 09-08 10-13 11-10 12-08".split()
LAST_FRIDAY = "01-30 02-27 03-27 04-24 05-29 06-26 07-31 08-28 09-25 10-30 11-27 12-25".split()
FIRST_WEEKDAY = "01-01 02-02 03-02 04-01 05-01 06-01 07-01 08-03 09-01 10-01 11-02 12-01".split()


@case("W03", "A meeting on the second Tuesday is read as the same date each month")
def _():
    k, out = Kit(), []
    for rule, first, want in (("FREQ=MONTHLY;BYDAY=2TU", "20260113", SECOND_TUESDAY), ("FREQ=MONTHLY;BYDAY=-1FR", "20260130", LAST_FRIDAY),
                              ("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=1", "20260101", FIRST_WEEKDAY), ("FREQ=MONTHLY;BYMONTHDAY=-1;COUNT=3", "20260131", ["01-31", "02-28", "03-31"])):
        p = k.put("x.ics", ICS.format(start=first + "T190000", end=first + "T200000", rule=rule))
        r = k.code(f"import kit_calread as c, datetime as d\nprint(' '.join(e['start'][5:10] for e in c.read(d.date(2026, 1, 1), d.date(2027, 1, 1), ics={str(p)!r})))")
        # the Outlook adapter works the same dates out from the same rules
        o = k.code(f"import sys, datetime as d\nsys.path.insert(0, {str(ROOT / 'platform/mac/mail')!r})\nimport kitmail_outlook as m, kit_recur\n"
                   f"print(m.series_dates is kit_recur.dates, ' '.join(x.strftime('%m-%d') for x in m.series_dates(m.parse_rrule({rule!r}), d.date({first[:4]}, {int(first[4:6])}, {int(first[6:])}), d.date(2026, 12, 31))))")
        out.append((r[1].split() == want and o[1].split() == ["True"] + want, rule, r, o))
    p = k.put("y.ics", ICS.format(start="20260704T190000", end="20260704T200000", rule="FREQ=HOURLY"))
    r = k.code(f"import kit_calread as c, datetime as d\nprint(len(c.read(d.date(2026, 1, 1), d.date(2027, 1, 1), ics={str(p)!r})))")
    out.append((r[1].strip() == "1" and "a rule Kit doesn't know" in r[2], "a rule it doesn't know is said", r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


@case("W04", "Clearing leftovers deletes a newer note without naming it")
def _():
    k = Kit()
    old = time.time() - 7200
    def left(name, text, of_text, newer):
        real, tmp = k.put(name, of_text), k.put(f"notes/.{pathlib.Path(name).name}.4242.tmp" if "/" in name else f".{name}.4242.tmp", text)
        tmp = tmp if "/" not in name else tmp.rename(real.with_name(f".{real.name}.4242.tmp"))
        os.utime(tmp, (old, old))
        os.utime(real, (old - 60, old - 60) if newer else (old + 60, old + 60))
        return tmp
    note = left("notes/plan.md", "# Plan\n- call the bank\n- ZEBRAFINCH order the chairs\n", "# Plan\n- call the bank\n", True)
    data = left("state.json", '{"a": 1, "b": 2}\n', '{"a": 1}\n', True)
    half = left("half.json", '{"a": 1, "b"', '{"a": 1}\n', True)
    stale = left("stale.md", "# Old\n", "# Old\n- newer line\n", False)
    private = left("care/notes.md", "# Care\n- QUOKKAMARK a private line\n", "# Care\n", True)
    shown = k.run("kit-storage", "leftovers")
    r = k.run("kit-storage", "leftovers", "--clear", "--yes")                     # 1.10: with nothing named, nothing goes
    kept = [p.name for p in (note, data, half, stale, private) if p.exists()]
    ok = sorted(kept) == sorted(p.name for p in (note, data, half, stale, private)) and "1 line that one doesn't have" in shown[1] and "+ - ZEBRAFINCH order the chairs" in shown[1] \
        and "QUOKKAMARK" not in shown[1] and "closed folder" in shown[1] and "These may be all there is" in r[1] and "Half written, but newer" in r[1] and "Nothing is lost with these" in r[1] and "QUOKKAMARK" not in r[1]
    ident = next(ln.split()[0] for ln in shown[1].splitlines() if "plan.md" in ln)
    named = k.run("kit-storage", "leftovers", ident, "--clear", "--yes")          # naming it is the only way it goes
    return ok and not note.exists() and data.exists(), (shown, r, kept, named)


MISSED = """import kit_missed as m, datetime as d, os, json
kit = os.environ['KIT_DIR']; jobs = [{'id': 'com.x.kit.morning', 'times': [{'at': '06:00', 'days': [1, 2, 3, 4, 5, 6, 7]}]}]
n, plan = [0], %r
def st(r):
    n[0] += 1
    return (True, '') if plan[min(n[0], len(plan)) - 1] else (False, 'busy')
m.start = st
t = d.datetime(2026, 12, 21, 8, 0)
said = [m.come_back(kit, t + d.timedelta(minutes=i), jobs) for i in (0, 11, 15, 22, 40, 60, 75, 90)]
print(json.dumps({'starts': n[0], 'said': said, 'tries': [[x['n'], x['ok'], x['why']] for x in m.tries(kit, 'morning', t.date())]}))
"""


@case("W05", "One missed run that can't be started is never tried again")
def _():
    out = []
    for plan, starts, last in (([False, True], 2, "started now, try 2 of 3"), ([False, False, False, True], 3, "try 3 of 3"), ([True], 1, "started now")):
        k = Kit()
        k.put(".install/prompts/prompt-morning.md", "x")
        (k.kit / ".install/logs").mkdir(parents=True)
        r = k.code(MISSED % (plan,))
        got = json.loads(r[1]) if r[0] == 0 else {}
        told = [x for x in got.get("said", []) if x]
        # a try that failed is said and tried again ten minutes on, a start that worked is the day's last, and three tries are all there are
        out.append((got.get("starts") == starts and len(told) == starts and told[-1].endswith(last) and (starts == 1 or "it couldn't be started (busy)" in told[0])
                    and got["said"][2] == "", plan, r))
    k = Kit()
    k.put(".install/prompts/prompt-morning.md", "x")
    k.put(".install/logs/2026-12-21.morning.catchup", "")                     # the mark 1.9.6 left: that day's start is taken to have been made
    r = k.code(MISSED % ([True],))
    out.append((json.loads(r[1])["starts"] == 0, "an older Kit's mark", r))
    if not WIN:                                          # the same start by hand, kit-tasks missed RUN --start: a failed one may be tried again, after the wait
        import plistlib
        k = Kit()
        k.put(".install/prompts/prompt-morning.md", "x")
        (k.kit / ".install/logs").mkdir(parents=True)
        jobs = k.home / "jobs"
        jobs.mkdir()
        with open(jobs / "com.x.kit.morning.plist", "wb") as f:
            plistlib.dump({"Label": "com.x.kit.morning", "StartCalendarInterval": {"Hour": 6, "Minute": 0}}, f)
        on_schedule_since = dt.datetime(2026, 12, 1, 12, 0).timestamp()       # a fixed day before the made-up one: five days before the real today stopped being earlier than it on 26-Dec-2026
        os.utime(str(jobs / "com.x.kit.morning.plist"), (on_schedule_since,) * 2)
        tally = k.home / "starts.txt"
        ctl = k.put("ctl", f'#!/bin/sh\necho x >> "{tally}"\n[ "$(wc -l < "{tally}")" -gt 1 ]\n')        # the first start fails, the rest work
        os.chmod(str(ctl), 0o755)
        go = lambda: k.run("kit-tasks", "missed", "morning", "--start", KIT_LAUNCH_DIR=str(jobs), KIT_LAUNCHCTL=str(ctl))  # noqa: E731
        a, b = go(), go()
        k.now = "2026-12-21T09:11:00"
        c, d = go(), go()
        out.append((a[0] != 0 and "couldn't be started" in a[2] and b[0] != 0 and "the next try is after" in b[2] and c[0] == 0 and "Started" in c[1]
                    and d[0] != 0 and "once today already" in d[2] and len(tally.read_text().splitlines()) == 2, "by hand, with kit-tasks", a, b, c, d))
    return all(x[0] for x in out), [x for x in out if not x[0]]


RUNS = """import kit_runs as r, kit_missed as m, os, datetime as d, json
k = os.environ['KIT_DIR']
jobs = [{'id': 'com.x.kit.morning', 'times': [{'at': '06:00', 'days': [1, 2, 3, 4, 5, 6, 7]}]}]
print(json.dumps({'going': [[x.mode, x.state] for x in r.going(k)], 'left': [[x.mode, x.why] for x in r.left(k)], 'weekly waits': bool(r.in_the_way(k, 'weekly')),
                  'missed': [[x['mode'], x['held']] for x in m.missed(k, d.datetime(2026, 12, 21, 8, 0), jobs)]}))
"""


@case("W06", "A run that has ended can block recovery of a missed one")
def _():
    out = []
    # who holds the number, how long ago the lock says it was taken, the limit set, and what must be said of it
    for what, name, ago, limit, want in (("sleep", "a number given out again", 3600, "", "ended"), ("run", "a run going", 30, "", "going"), ("sleep", "a lock past the runner's limit", 5, "2", "ended"),
                                         ("run", "a run going, though the clock makes its lock older than the limit (1.10, 187: it was called ended)", 5, "2", "going"),
                                         ("sleep", "a program that can't be the run, though it began when the lock did", 5, "", "can't tell"), ("", "no program at all", 30, "", "ended")):
        k = Kit()
        k.put(".install/prompts/prompt-morning.md", "x")
        if limit:
            k.put(".install/shared/morning/config", f'RUN_LOCK_STALE="{limit}"  # seconds\n')
        script = k.put("stand/run.sh" if what == "run" else "stand/other.py", "import time\ntime.sleep(60)\n")
        p = subprocess.Popen([sys.executable, str(script)]) if what else None
        lock = k.kit / ".install/logs/.run.lock"
        lock.mkdir(parents=True)
        for f, v in (("mode", "morning"), ("pid", p.pid if p else 999999), ("started", int(time.time()) - ago), ("shares", "all")):
            (lock / f).write_text(f"{v}\n")
        time.sleep(.3)
        r = k.code(RUNS)
        asked = subprocess.run([sys.executable, str(SHARED / "kit_runs.py"), "reused", str(lock)], env=k.env()).returncode       # the runners' question
        tasks = k.run("kit-tasks")
        if p:
            p.kill()
            p.wait()
        got = json.loads(r[1]) if r[0] == 0 else {}
        ok = {"ended": got.get("going") == [] and len(got.get("left", [])) == 1 and not got["weekly waits"] and got["missed"] == [["morning", ""]] and "left behind" in tasks[1],
              "going": got.get("going") == [["morning", "going"]] and got["weekly waits"] and got["missed"] == [] and "Going: the morning run" in tasks[1],
              "can't tell": got.get("going") == [["morning", "can't tell"]] and got["weekly waits"] and [x[0] for x in got["missed"]] == ["morning"] and bool(got["missed"][0][1])
              and "can't be told for sure" in tasks[1]}[want]
        out.append((ok and (asked == 0) == (name == "a number given out again"), name, r, asked, tasks))
    return all(x[0] for x in out), [x for x in out if not x[0]]


FIRSTRUN = """import kit_firstrun as f, os, pathlib, json
kit = pathlib.Path(os.environ['KIT_DIR']); f.note(kit, '9', '8', 'b1')
f.look = lambda *a: {'state': 'bad', 'new': [1, 2, 3], 'why': 'three parts fail'}
calls, plan = [0], %r
def back(b):
    calls[0] += 1
    how = plan[min(calls[0], len(plan)) - 1]
    if how == 'cut': raise OSError('disk')
    if how == 'die': os._exit(7)
    return (True, '') if how == 'ok' else (False, 'a file changed since')
said = []
for i in range(3):
    try: said.append(f.after(kit, 'morning', back, lambda w: '', date='2026-12-21'))
    except Exception as e: said.append('RAISED ' + repr(e))
    said.append([(kit / f.STATE).exists(), (kit / f.NOTICE).read_text() if (kit / f.NOTICE).exists() else '', (kit / f.UNDONE).exists(), f.waiting(kit)])
print(json.dumps({'calls': calls[0], 'said': said}))
"""


@case("W07", "A failed rollback after a bad first run says nothing")
def _():
    out = []
    # how each try at going back ends, how many tries there may be, and how it must stand at the end: (record left, went back)
    for plan, calls, end in ((["cut", "ok"], 2, (False, True)), (["cut", "cut", "ok"], 2, (False, False)), (["ok"], 1, (False, True)), (["no"], 1, (False, False))):
        k = Kit()
        r = k.code(FIRSTRUN % (plan,))
        got = json.loads(r[1]) if r[0] == 0 else {"said": []}
        said = got["said"]
        first = said[1] if len(said) > 1 else [None, "", None, ""]
        last = said[-1] if said else [None, "", None, ""]
        ok = got.get("calls") == calls and not any(str(x).startswith("RAISED") for x in said[::2]) and (last[0], last[2]) == end
        ok = ok and (end[1] or "kit-update --files-back b1" in last[1])              # when it didn't go back, the notice says how to by hand
        if plan[0] == "cut":            # the mark and a notice are there after the stop, and a command asked what's waiting says so
            ok = ok and first[0] and "began going back to 8" in first[1] and "kit-update --files-back b1" in first[1] and "not finished" in first[3] and "the next run finishes it" in said[0]
        if end[1]:
            ok = ok and "Kit went back to 8" in last[1] and last[3] == ""
        out.append((ok, plan, r))
    k = Kit()                           # the program itself ends partway: nothing is caught, and the next run still finds the mark
    r1 = k.code(FIRSTRUN % (["die"],))
    state = k.kit / ".install/state/first-run.json"
    marked = state.exists() and "going_back" in state.read_text() and "began going back" in (k.kit / ".install/logs/update-notice.txt").read_text()
    r2 = k.code("import kit_firstrun as f, os, pathlib\nkit = pathlib.Path(os.environ['KIT_DIR'])\nprint(f.after(kit, 'weekly', lambda b: (True, ''), lambda w: ''))\nprint((kit / f.STATE).exists(), (kit / f.UNDONE).exists())")
    out.append((r1[0] == 7 and marked and "8 is back, at the second try" in r2[1] and r2[1].split()[-2:] == ["False", "True"], "the program ends partway", r1, r2))
    return all(x[0] for x in out), [x for x in out if not x[0]]


STEP2 = """
import kit_formats as f
def up(t):
    return t.replace('"shape": 1', '"shape": 2') if '"shape": 1' in t else None
def down(t):
    return t.replace('"shape": 2', '"shape": 1') if '"shape": 2' in t else None
STEPS = [f.Step(1000, "9.9.9", "the shape of two records", ("desk/*.json",), up, down)]
"""
CONVERT = """import kit_formats as f, kit_save, json, pathlib, os
K = pathlib.Path({kit!r}); a, b = K / 'desk/a.json', K / 'desk/b.json'
real = kit_save.text
def text(p, t, *x, **kw):
    if pathlib.Path(p) == {when} and not seen:
        seen.append(1)
        {change}
    return real(p, t, *x, **kw)
seen = []
kit_save.text = text
try:
    got = f.move(K, None, True); print('done', len(got))
except f.Fail as e: print('STOPPED', e)
print(json.dumps([a.read_text(), b.read_text(), (K / f.DOING).exists(), sorted(f.done(K))]))
"""


@case("W22", "A record saved during a conversion is lost")
def _():
    out = []
    one, two = '{"shape": 1, "rows": [1]}', '{"shape": 1, "rows": [1, "ADDED"]}'
    # the second record gets a row while the first is being written: its change is kept and the first goes back
    for name, when, change, want in (("a later record changes before its own write", "a", "b.write_text(%r)" % two, lambda a, b, done, said: a == one and b == two and "STOPPED desk/b.json was changed" in said and not done),
                                     ("an earlier one changes after its own write", "b", "a.write_text(a.read_text().replace('[1]', '[1, 9]'))", lambda a, b, done, said: '"shape": 2' in a and "[1, 9]" in a and '"shape": 2' in b and done == [1000]),
                                     ("nothing changes", "None", "pass", lambda a, b, done, said: '"shape": 2' in a and '"shape": 2' in b and done == [1000] and "done 1" in said)):
        k = Kit()
        k.put(".install/formats.d/a.py", STEP2)
        k.put("desk/a.json", one)
        k.put("desk/b.json", one)
        r = k.code(CONVERT.format(kit=str(k.kit), when=when, change=change))
        try:
            a, b, doing, done = json.loads(r[1].strip().splitlines()[-1])
        except (ValueError, IndexError):
            a = b = ""
            doing, done = True, None
        out.append((r[0] == 0 and not doing and want(a, b, done, r[1]), name, r))
    k = Kit()                                                # and after the stop, the same command does it whole
    k.put(".install/formats.d/a.py", STEP2)
    k.put("desk/a.json", one)
    k.put("desk/b.json", one)
    k.code(CONVERT.format(kit=str(k.kit), when="a", change="b.write_text(%r)" % two))
    r = k.code(f"import kit_formats as f, pathlib\nK = pathlib.Path({str(k.kit)!r})\nprint(len(f.move(K, None, True)), (K / 'desk/a.json').read_text(), (K / 'desk/b.json').read_text())")
    out.append((r[1].count('"shape": 2') == 2 and "ADDED" in r[1], "run again", r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


INSTALLING = """import kit_targeted as kt, kit_halfway, os, pathlib, signal, json
K = pathlib.Path({kit!r}); fs = [K / '.install' / n for n in 'abc']
for f in fs: f.write_text('old')
rec = K / '.install/VERSION.json'; rec.write_text('{{"version": "1.0.0"}}')            # the version record is an update's last file, as kit-update has it
row = lambda f: {{'path': f.name, 'to': str(f), 'kind': 'package', 'had': kt.sha(b'old'), 'new': b'new', 'exec': False, 'what': 'copy', 'why': ''}}
last = {{'path': '', 'to': str(rec), 'kind': 'record', 'had': kt.sha(kt.read(rec)), 'new': kt.read(rec), 'exec': False, 'what': 'copy', 'why': ''}}
real, n = os.replace, [0]
def rep(x, y):
    if str(y) in [str(f) for f in fs]:
        n[0] += 1
        if n[0] == {at}:
            {how}
    real(x, y)
os.replace = rep
try: print('done', kt.apply([row(f) for f in fs] + [last], K)['done'])
except kt.Stop as e: print('STOPPED', e)
print(json.dumps([[f.read_text() for f in fs], kit_halfway.get(kt.JOB, K) is not None]))
"""


@case("W23", "Stopping an update leaves two versions side by side")
def _():
    out = []
    for at in (1, 2, 3):
        for how in ("raise KeyboardInterrupt", "os.kill(os.getpid(), signal.SIGTERM)"):
            if WIN and "SIGTERM" in how:
                continue
            k = Kit()
            r = k.code(INSTALLING.format(kit=str(k.kit), at=at, how=how))
            try:
                files, note = json.loads(r[1].strip().splitlines()[-1])
            except (ValueError, IndexError):
                files, note = [], True
            out.append((files == ["old"] * 3 and not note and "STOPPED it was stopped while the files were being written, so everything is back as it was" in r[1], f"stopped at file {at} by {how.split('(')[0]}", r))
        k = Kit()                              # a stop nothing can catch: the files stay as they fell, and the next kit-update says so and how to mend it
        r = k.code(INSTALLING.format(kit=str(k.kit), at=at, how="os._exit(9)"))
        told = k.run("kit-update", "--first-run")
        names = sorted(p.name for p in (k.kit / ".install/backups").glob("update-*"))
        mixed = [(k.kit / ".install" / n).read_text() for n in "abc"]
        want = f"{at - 1} {'is' if at == 2 else 'are'} the new version's and {5 - at} are still the old one's" if at > 1 else "none of them is in place"
        back = k.run("kit-update", "--files-back", names[0]) if names and at > 1 else (0, "", "")
        after = k.run("kit-update", "--first-run")
        out.append((r[0] == 9 and mixed == ["new"] * (at - 1) + ["old"] * (4 - at) and want in told[1] and (at == 1 or f"kit-update --files-back {names[0]}" in told[1])
                    and (at == 1 or [(k.kit / ".install" / n).read_text() for n in "abc"] == ["old"] * 3 and "stopped" not in after[1]), f"ended outright at file {at}", r, told, back, after))
    k = Kit()
    r = k.code(INSTALLING.format(kit=str(k.kit), at=9, how="pass"))
    out.append(("done 4" in r[1] and json.loads(r[1].strip().splitlines()[-1]) == [["new"] * 3, False], "not stopped", r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


@case("W08", "A calendar that answers with an error page stops the command")
def _():
    k, out = Kit(), []
    # what a stand-in calendar does, and the words the plain message must have
    for name, body, want in (("an error page", "print('<html>Service unavailable</html>')", "can't be read"), ("nothing", "pass", "answered with nothing"), ("half an answer", "print('[{\"title\": \"Boa')", "can't be read"),
                             ("something that isn't a list of events", "print('{\"error\": \"busy\"}')", "wrong kind"), ("an error", "import sys\nsys.stderr.write('no access')\nsys.exit(3)", "no access"),
                             ("no answer at all", "import time\ntime.sleep(30)", "didn't answer in 1 seconds")):
        cal = k.put("cal.py", body + "\n")
        r = k.code(f"import kit_calread as c, datetime as d, sys\nc.kitcal_cmd = lambda: [sys.executable, {str(cal)!r}]\nc.CAL_LIMIT = 1 if {name == 'no answer at all'} else 60\n"
                   "try:\n    c.read(d.date(2026, 1, 1), d.date(2026, 1, 2))\n    print('READ')\nexcept c.Fail as e:\n    print('Fail:', e)")
        out.append((r[0] == 0 and r[1].startswith("Fail: the calendar") and want in r[1] and "Traceback" not in r[2], name, r))
    cal = k.put("cal.py", "print('[]')\n")
    r = k.code(f"import kit_calread as c, datetime as d, sys\nc.kitcal_cmd = lambda: [sys.executable, {str(cal)!r}]\nprint(c.read(d.date(2026, 1, 1), d.date(2026, 1, 2)))")
    out.append((r[1].strip() == "[]", "a calendar with nothing on it is still an answer", r))
    r = k.code("import kit_call, sys\ntry:\n    kit_call.out(['/no/such/program'], what='the scanner')\nexcept kit_call.Failed as e:\n    print(e)")
    out.append(("the scanner couldn't be asked" in r[1], "a program that isn't there", r))
    if not WIN:                                          # the commands beside it that ask the calendar themselves: the same error page, and no traceback from any
        k = Kit()
        tool = k.home / ".local/bin/kitcal"
        tool.parent.mkdir(parents=True)
        tool.write_text("#!/bin/sh\necho '<html>Service unavailable</html>'\n")
        os.chmod(str(tool), 0o755)
        k.run("kit-touch", "add", "Sam Lee", "--every", "30")
        for name, words in (("kit-touch", ("scan",)), ("kit-meetprep", ("purpose",)), ("kit-timeoff", ("plan", "2026-12-28", "2026-12-30"))):
            r = k.run(name, *words)
            out.append(("Traceback" not in r[2] and "JSONDecodeError" not in r[2], name + ", with a calendar that answers with an error page", r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


NORMAL = """import kit_calread as c, datetime as d, json
ev = lambda title, end, **more: dict({'title': title, 'start': '2026-12-21T09:00', 'end': '2026-12-21T' + end, 'attendees': 3}, **more)
sets = %s
out = {}
for name, rows in sets.items():
    for way, z in (('as given', rows), ('the other way round', rows[::-1])):
        m, b, s = c.normalize(z, d.datetime(2026, 12, 21), d.datetime(2026, 12, 22), 'work')
        out[name + ', ' + way] = [[x['e'].strftime('%%H:%%M'), bool(x['joined'])] for x in sorted(m + b + s, key=lambda x: x['e'])]
print(json.dumps(out))
"""


@case("W09", "The longer of two meetings can disappear")
def _():
    k = Kit()
    sets = """{'short and long': [ev('Board', '09:30'), ev('Board', '11:30')],
 'two organizers': [ev('Board', '09:30', organizer='Ana Ruiz <ana@example.com>'), ev('Board', '11:30', organizer='Bo Chen <bo@example.com>')],
 'one event on two calendars': [ev('Board', '10:00', calendar='Work|Exchange', id='a|1'), ev('Board', '10:00', calendar='Home|iCloud', id='b|1')],
 'one number': [ev('Board', '10:00', id='a|1'), ev('Board', '10:30', id='a|1')]}"""
    r = k.code(NORMAL % sets)
    got = json.loads(r[1]) if r[0] == 0 else {}
    want = {"short and long": [["11:30", True]], "two organizers": [["09:30", False], ["11:30", False]], "one event on two calendars": [["10:00", True]], "one number": [["10:30", True]]}        # a row made of two says why (1.10.1)
    bad = [(n, got.get(f"{n}, {way}")) for n, w in want.items() for way in ("as given", "the other way round") if got.get(f"{n}, {way}") != w]
    ics = k.put("two.ics", "BEGIN:VCALENDAR\n" + "".join(f"BEGIN:VEVENT\nUID:{u}\nDTSTART:20261221T090000\nDTEND:20261221T{e}00\nSUMMARY:Board\nORGANIZER;CN={o}:mailto:x@example.com\nEND:VEVENT\n"
                                                         for u, e, o in (("1", "0930", "Ana Ruiz"), ("2", "1130", "Bo Chen"))) + "END:VCALENDAR\n")
    r2 = k.code(f"import kit_calread as c, datetime as d\nm = sum(c.normalize(c.read(d.date(2026, 12, 21), d.date(2026, 12, 22), ics={str(ics)!r}), d.datetime(2026, 12, 21), d.datetime(2026, 12, 22), 'work'), [])\n"
                "print(sorted((x['e'].strftime('%H:%M'), x['organizer'], x['id'][:2]) for x in m))")
    ok2 = r2[1].strip() == "[('09:30', 'ana ruiz', '1|'), ('11:30', 'bo chen', '2|')]"                  # a calendar file's events carry their number and who called them
    return not bad and ok2, (bad, r, r2)


@case("W10", "Two different invitations with one title count as one")
def _():
    k = Kit()
    ev = lambda title, day, who, **more: dict({"title": title, "start": f"2026-12-{day}T10:00", "end": f"2026-12-{day}T10:30", "attendees": 3, "organizer": who}, **more)
    f = k.put("cal.json", [ev("Quick call", 22, "Ana Ruiz <ana@example.com>"), ev("Quick call", 23, "Bo Chen <bo@example.com>"),
                           ev("Sync", 22, "Cy Diaz", recurring=True, id="S1|2026-12-22"), ev("Sync", 23, "Cy Diaz", recurring=True, id="S1|2026-12-23"), ev("Sync", 24, "Cy Diaz", recurring=True, id="S1|2026-12-24"),
                           ev("Catch up", 22, "Di Evans"), ev("Touch base", 23, "Di Evans")])
    r = k.run("kit-meetprep", "purpose", "--json", f, "--write")
    lines = [ln.strip() for ln in r[1].splitlines() if ln.startswith("  2026")]
    draft = next(iter((k.kit / "briefs/drafts").glob("invitations-*")), None)
    text = draft.read_text() if draft else ""
    ok = (r[0] == 0 and len(lines) == 5 and sum("Quick call, from Ana Ruiz" in ln for ln in lines) == 1 and sum("Quick call, from Bo Chen" in ln for ln in lines) == 1      # two organizers: two rows, told apart
          and sum("Sync (and 2 more dates)" in ln for ln in lines) == 1                                             # one series: one row, which says how many dates
          and sum("Catch up" in ln for ln in lines) == 1 and sum("Touch base" in ln for ln in lines) == 1         # one organizer, two subjects: two rows
          and text.count("Hi Ana") == 1 and text.count("Hi Bo") == 1 and '"Sync" on 2026-12-22 10:00 (and 2 more dates)' in text)
    return ok, (r, text)


def chats(k, rows, pairs=((1, "+14045550100"), (2, "+14045550100"))):
    """A Messages file with one-to-one conversations (chat, number), and ROWS: (chat, from me, when, words)."""
    db = k.home / "chat.db"
    c = sqlite3.connect(str(db))
    c.executescript("create table chat(ROWID integer primary key);create table handle(ROWID integer primary key,id text);create table chat_handle_join(chat_id,handle_id);"
                    "create table message(ROWID integer primary key,is_from_me,date,text,attributedBody,associated_message_type);create table chat_message_join(chat_id,message_id);")
    for n, number in pairs:
        c.execute("insert into chat values(?)", (n,))
        c.execute("insert into handle values(?,?)", (n, number))
        c.execute("insert into chat_handle_join values(?,?)", (n, n))
    for i, (chat, mine, at, words) in enumerate(rows, 1):
        c.execute("insert into message values(?,?,?,?,null,0)", (i, mine, int((at - dt.datetime(2001, 1, 1)).total_seconds() * 1e9), words))
        c.execute("insert into chat_message_join values(?,?)", (chat, i))
    c.commit()
    c.close()
    return db


@case("W11", "A text you answered is still listed as waiting")
def _():
    out, asked, said = [], dt.datetime(2026, 12, 15, 15), dt.datetime(2026, 12, 15, 16)
    for name, rows, pairs, waiting in (("the reply went in the other conversation", [(1, 0, asked, "Can you come Friday?"), (2, 1, said, "Yes, see you Friday")], None, False),
                                       ("the reply went in the same one", [(1, 0, asked, "Can you come Friday?"), (1, 1, said, "Yes, see you Friday")], None, False),
                                       ("no reply anywhere", [(1, 0, asked, "Can you come Friday?"), (2, 0, asked, "Hello")], None, True),
                                       ("the reply went to someone else with a like number", [(1, 0, asked, "Can you come Friday?"), (2, 1, said, "Yes, see you Friday")], ((1, "+14045550100"), (2, "+14045550101")), True),
                                       ("they asked again after the reply, in the other one", [(1, 0, asked, "Can you come Friday?"), (2, 1, said, "Yes"), (1, 0, said + dt.timedelta(hours=1), "What time?")], None, True)):
        k = Kit()
        db = chats(k, rows, *([pairs] if pairs else []))
        r = k.run("kit-touch", "unanswered", KIT_MESSAGES_DB=str(db), KIT_CONTACTS=str(k.home))
        listed = "0100" in r[1]
        out.append((r[0] == 0 and listed == waiting and "Friday" not in r[1], name, r))                     # and never a word of a message
    return all(x[0] for x in out), [x for x in out if not x[0]]


THREAD = """=== message 1
From: Jordan Lee <jordan@example.com>
To: Pat Kim <pat@example.com>
Date: 01-Dec-2026 09:00

Two things before Friday:
1. Please send the budget for the retreat.
2. Who is the contact at the venue?

=== message 2
From: Pat Kim <pat@example.com>
To: Jordan Lee <jordan@example.com>
Date: 02-Dec-2026 10:00

%s
"""


@case("W12", "A list about something else reads as an answer")
def _():
    k, out = Kit(), []
    for name, reply, want in (("a list about something else", "A couple of notes from me:\n1. I am out Thursday and Friday.\n2. The parking deck is closed.", ["maybe", "maybe"]),
                              ("a true numbered reply", "1. It comes to 4,200 all in.\n2. Dana Reed, at the front office.", ["answered", "answered"]),
                              ("a reply in another order", "1. Dana Reed is the contact at the venue.\n2. The budget is 4,200.", ["answered", "answered"]),
                              ("a number with a promise", "1. I'll check with finance and get back to you.\n2. Dana Reed.", ["maybe", "answered"]),
                              ("nothing about either", "Thanks, talk soon.", ["open", "open"])):
        f = k.put("t.txt", THREAD % reply)
        r = k.code(f"import kit_unanswered as u, pathlib, json\nmsg, rows = u.look(pathlib.Path({str(f)!r}).read_text(), u.tc.me())\nprint(json.dumps([[x['state'], x['said']] for x in rows]))", OWNER_NAME="Jordan Lee")
        got = json.loads(r[1]) if r[0] == 0 else []
        ok = [x[0] for x in got] == want
        if name == "a reply in another order":              # each is answered by the line that's about it, whatever its number
            ok = ok and "4,200" in got[0][1] and "Dana Reed" in got[1][1]
        out.append((ok, name, r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


QUEUE4 = "# Queue\n\n## Pat\n\n- [ ] **Call the bank** (added 01-Dec-2026)\n- [ ] **Order chairs** (added 01-Dec-2026)\n- [ ] **Pay the deposit** (added 01-Dec-2026)\n- [ ] **Book the hall** (added 01-Dec-2026)\n\n## Kit\n\n"
ROADMAPS = ("# Queue\n\n## Sprint\n\nSprint S1: 01-Dec-2026 to 31-Dec-2026\n\n## Pat\n\n## Kit\n\n- [ ] **Roadmap A: Settings** (added 01-Dec-2026)\n  - [ ] Tidy the settings\n  - [ ] Other A\n"
            "- [ ] **Roadmap B: Desks** (added 01-Dec-2026)\n  - [ ] Tidy the settings\n  - [ ] Other B\n")


@case("W29", "A number can check off the wrong to-do")
def _():
    out = []
    openers = lambda k: [ln[6:].split("**")[1] for ln in (k.kit / "QUEUE.md").read_text().split("## Kit")[0].splitlines() if ln.startswith("- [ ]")]  # noqa: E731
    k = Kit()                                             # two from one list, by command: each number is the one that was seen
    k.put("QUEUE.md", QUEUE4)
    k.run("todo")
    a, b = k.run("todo", "done", "1"), k.run("todo", "done", "3")
    again = k.run("todo", "done", "3")                    # and a number already used says so, and changes nothing
    out.append(("Done: Call the bank" in a[1] and "Done: Pay the deposit" in b[1] and openers(k) == ["Order chairs", "Book the hall"] and again[0] != 0 and "isn't on it any more" in again[2], "by command", a, b, again))
    k = Kit()                                             # the same by text: the list that was texted is the one "done 3" means, hours on
    k.put("QUEUE.md", QUEUE4)
    r = k.code("tb = cmd('kit-textback')\nprint(tb.textdo.cmd_todos([], {}))\nprint(tb.textdo.cmd_done(['1'], {}))\nprint(tb.textdo.cmd_today([], {})[:0], end='')\nprint(tb.textdo.cmd_done(['3'], {}))\nprint(tb.textdo.cmd_done(['3'], {}))")
    out.append(("Done: Call the bank" in r[1] and "Done: Pay the deposit" in r[1] and openers(k) == ["Order chairs", "Book the hall"] and "Nothing was checked off" in r[1], "by text", r))
    k = Kit()                                             # a list read at the keyboard meanwhile doesn't move the text's numbers, nor the other way
    k.put("QUEUE.md", QUEUE4)
    k.code("tb = cmd('kit-textback')\nprint(tb.textdo.cmd_todos([], {}))")
    k.run("todo", "done", "1")                            # no list was shown at the keyboard: a place, as before
    k.run("todo")
    r = k.code("tb = cmd('kit-textback')\nprint(tb.textdo.cmd_done(['3'], {}))")
    out.append(("Done: Pay the deposit" in r[1] and openers(k) == ["Order chairs", "Book the hall"], "the keyboard and the phone each have their own", r))
    k = Kit()                                             # reworded, dated, and added to since: the numbers still find them
    k.put("QUEUE.md", QUEUE4)
    k.run("todo")
    k.run("todo", "edit", "2", "Order", "forty", "chairs")
    k.run("todo", "due", "2", "2026-12-24")
    k.run("todo", "Send", "the", "invoice")
    r, r5 = k.run("todo", "done", "2"), k.run("todo", "done", "5")
    out.append(("Done: Order forty chairs" in r[1] and "Done: Send the invoice" in r5[1] and openers(k) == ["Call the bank", "Pay the deposit", "Book the hall"], "an item that was changed keeps its number", r, r5))
    k = Kit()                                             # nothing shown yet: a number is a place, as it always was
    k.put("QUEUE.md", QUEUE4)
    r = k.run("todo", "done", "2")
    out.append(("Done: Order chairs" in r[1] and k.run("todo", "done", "9")[0] != 0, "with no list shown", r))
    for which, left in ((1, "Roadmap B: Desks"), (2, "Roadmap A: Settings")):                # one of two items with the same title, from two roadmaps
        k = Kit()
        k.put("QUEUE.md", ROADMAPS)
        road = k.code("import kit_queue as q, os, pathlib\nprint([(i, r['parent'], r['title']) for i, r in enumerate(q.roadmap_subitems(pathlib.Path(os.environ['KIT_DIR'], 'QUEUE.md').read_text().splitlines()), 1)])")
        n = [1, 3][which - 1]                             # Tidy the settings under A is roadmap item 1, under B it's 3
        k.run("todo", "sprint", "add", str(n), "S")
        r = k.run("todo", "sprint", "done", "1")
        text = (k.kit / "QUEUE.md").read_text()
        under = {g: text.split(f"**{g}**")[1].split("- [ ] **")[0].split("\n## ")[0] for g in ("Roadmap A: Settings", "Roadmap B: Desks")}
        out.append(("closed it on the roadmap" in r[1] and "Tidy the settings" in under[left] and "Tidy the settings" not in under[[g for g in under if g != left][0]], f"the sprint held roadmap {which}'s", r, road, text))
    k = Kit()                                             # a sprint item kept by an older Kit doesn't say which: nothing is closed by guess
    k.put("QUEUE.md", ROADMAPS.replace("Sprint S1: 01-Dec-2026 to 31-Dec-2026\n", "Sprint S1: 01-Dec-2026 to 31-Dec-2026\n- [ ] **Tidy the settings** (S) [open] (roadmap)\n"))
    r = k.run("todo", "sprint", "done", "1")
    out.append(("none was closed" in r[1] and (k.kit / "QUEUE.md").read_text().count("  - [ ] Tidy the settings") == 2, "an older sprint line", r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


HOLD = "import sys, time\nsys.path.insert(0, {shared!r})\nimport kit_queue as q\nwith q.locked():\n    print('held', flush=True)\n    time.sleep({secs})\n"


@case("W19", "The to-do list can wait forever with no message")
def _():
    out = []
    for name, held, limit, done in (("held for a moment", 4, "30", True), ("held past the limit", 30, "3", False)):
        k = Kit()
        h = subprocess.Popen([sys.executable, "-c", HOLD.format(shared=str(SHARED), secs=held)], stdout=subprocess.PIPE, text=True, env=k.env())
        h.stdout.readline()
        began = time.time()
        r = k.run("todo", "Call the bank", KIT_LOCK_WAIT=limit)
        took = time.time() - began
        h.kill()
        h.wait()
        added = "Call the bank" in (k.kit / "QUEUE.md").read_text()
        said = "Waiting for the to-do list (QUEUE.md)" in r[2]                 # a word on the screen after two seconds, either way
        if done:
            out.append((r[0] == 0 and added and said and took < 15, name, r, round(took)))   # stopwatch: the list is held for 4 seconds and the limit is 30; under 15 means it went ahead when the list was free
        else:
            out.append((r[0] != 0 and not added and said and "so nothing was changed" in r[2] and "Traceback" not in r[2] and 2 < took < 15, name, r, round(took)))   # stopwatch: the list is held for 30 seconds and the limit is 3; under 15 means it gave up at its limit
    k = Kit()
    r = k.run("todo", "Call the bank")
    out.append((r[0] == 0 and "Waiting" not in r[2], "nobody holds it: nothing is said", r))
    k = Kit()                                                # the other commands that write the list stop the same way
    h = subprocess.Popen([sys.executable, "-c", HOLD.format(shared=str(SHARED), secs=30)], stdout=subprocess.PIPE, text=True, env=k.env())
    h.stdout.readline()
    r = k.run("kit-queue", "auto", KIT_LOCK_WAIT="1")
    h.kill()
    h.wait()
    out.append(("Traceback" not in r[2], "kit-queue", r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


@case("W18", "A number in a spreadsheet file loses its thousands")
def _():
    out = []
    said = "The northern pilot reached 1,200 users by the end of the quarter."
    for name, doc, src, body, want_traced in (("quoted thousands", said, "users.csv", 'Measure,Value\n"Northern pilot, end of quarter","1,200 users"\n', True),
                                              ("a quoted sentence", said, "notes.csv", 'When,What\n2026,"By the end of the quarter, the northern pilot had reached 1,200 users, more or less"\n', True),
                                              ("a semicolon file", said, "users.csv", "Measure;Value\nNorthern pilot, end of quarter;1,200 users\n", True),
                                              ("a figure that really differs", said, "users.csv", 'Measure,Value\n"Northern pilot, end of quarter","1,900 users"\n', False)):
        k = Kit()
        d = k.put("work/report.md", f"# Report\n\n{doc}\n")
        k.put(f"work/{src}", body)
        r = k.run("kit-facts", "source", d)
        traced = "No source found: 0" in r[1] and "200 users" not in r[1].replace("1,200 users", "")
        out.append((r[0] in (0, 1) and traced == want_traced, name, r))
    r = Kit().code("import kit_figures as f\nprint(f.table_text('a,b\\n\"1,200\",\"x, y\"\\n'))")
    out.append((r[1].splitlines()[1] == "1,200 | x, y", "each cell whole", r))
    return all(x[0] for x in out), [x for x in out if not x[0]]


@case("W24", "Two people's call sheets can share one file")
def _():
    k = Kit()
    sheets = lambda: sorted(p.name for p in (k.kit / "briefs/drafts").glob("call-*.html"))  # noqa: E731
    # two names with no letter a file's name keeps. Where this process can't hand such a name to a program (a locale that isn't UTF-8,
    # outside Windows), two that are all punctuation shorten to nothing in the same way
    first, second = ("王伟", "李娜") if WIN or "utf" in sys.getfilesystemencoding().lower() else ("???", "!!!")
    k.run("kit-touch", "cue", first, "--ask", "QUESTION-ONE")
    k.run("kit-touch", "cue", second, "--ask", "QUESTION-TWO")
    two = sheets()
    k.run("kit-touch", "cue", "Dana Reed", "--ask", "QUESTION-THREE")
    k.now = "2026-12-21T09:05:00"
    k.run("kit-touch", "cue", "Dana Reed", "--ask", "QUESTION-FOUR")                                       # one name twice, five minutes on
    k.run("kit-touch", "cue", "Dana Reed!", "--ask", "QUESTION-FIVE")                                      # and two that shorten alike
    held = [q for q in ("ONE", "TWO", "THREE", "FOUR", "FIVE") if k.holds(f"QUESTION-{q}")]
    return len(two) == 2 and len(sheets()) == 5 and held == ["ONE", "TWO", "THREE", "FOUR", "FIVE"], (two, sheets(), held)


@case("W25", "Two notes with the same words share one number")
def _():
    k = Kit()
    k.put("memory/people.md", "# People\n\n## Ana\n\n- Prefers email\n- Likes mornings\n\n## Bo\n\n- Prefers email\n- Prefers email\n")
    r = k.run("kit-facts", "mine", "--all")
    ids = re.findall(r"(?m)^  ([0-9a-f]{5})  .*Prefers email.*$", r[1])
    under = [ln for ln in r[1].splitlines() if "Prefers email" in ln]
    second = next((i for i, ln in zip(ids, under) if "under Bo" in ln), "")
    x = k.run("kit-facts", "mine", second, "--cross-out")
    text = (k.kit / "memory/people.md").read_text()
    ok = (len(ids) == 3 and len(set(ids)) == 3 and sum("under Ana" in ln for ln in under) == 1 and sum("under Bo" in ln for ln in under) == 2          # each has a number of its own, and says whose
          and x[0] == 0 and text.split("## Bo")[0].count("Prefers email") == 1 and text.split("## Bo")[1].count("Prefers email") == 1)                 # and removing Bo's leaves Ana's
    return ok, (r, x, text)


@case("W28", "Two small slips on the screen")
def _():
    # Every file a message of Kit's names is one that's there, or one Kit makes: the names are looked for in the code's own words.
    named = set()
    for p in sorted(SHARED.glob("*.py")) + sorted((SHARED / "bin").iterdir()):
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        named |= {(m, p.name) for m in re.findall(r"\b([a-z][a-z0-9_]*\.[a-z]+\.md)\b", text)}
    odd = sorted(x for x in named if not x[0].startswith(("kit.", "www.")))
    text = (SHARED / "kit_weekversions.py").read_text(encoding="utf-8")
    return not odd and "ml.places.md" not in text and "memory/context/places.md" in text, odd


@case("W30", "An allow rule lets through more than it says")
def _():
    out = []
    r = Kit().code("import kit_commands as c\nreg = c.load_registry() if hasattr(c, 'load_registry') else c.load()\n"
                   "print(sorted((e['name'], p) for e in c.entries(reg) for p in (e.get('session') or {}).get('allow', []) if '*' in p[:-1]))\n"
                   "bad = {'name': 'kit-x', 'session': {'allow': ['* brief'], 'allow_why': 'x'}}\nprint(c.session_problems('kit-x', bad))\n"
                   "print(c.session_problems('kit-x', {'name': 'kit-x', 'session': {'allow': ['brief-for *', '', '*'], 'allow_why': 'x'}}))")
    lines = r[1].splitlines()
    out.append((r[0] == 0 and lines[0] == "[]" and "wildcard before the end" in lines[1] and lines[2] == "[]", "the registry has none, and its check refuses one", r))
    k = Kit()
    k.run("kit-handoffs", "add", "Order the chairs", "--to", "the events lead", "--by", "2026-12-28", "--work")
    a, b = k.run("kit-handoffs", "brief-for", "W1"), k.run("kit-handoffs", "W1", "brief")
    c = k.run("kit-handoffs", "brief-for", "W1", "--done-when", "x")
    d = k.run("kit-handoffs", "brief-for", "W1", "done")
    still = k.run("kit-handoffs", "list", "--work")
    out.append((a[0] == 0 and a[1] == b[1] and "Order the chairs" in a[1] and c[0] != 0 and d[0] != 0 and "Order the chairs" in still[1], "brief-for only reads", a, c, d, still))
    rules = (ROOT / "shared/kit_setup.py").read_text(encoding="utf-8")
    out.append(("kit-handoffs brief-for *" in rules and "Bash(kit-handoffs * brief)" not in rules.split("RETIRED")[0], "the rule Kit adds", ""))
    return all(x[0] for x in out), [x for x in out if not x[0]]


@case("W32", "A section can look read because of a longer word")
def _():
    k = Kit()
    r = k.code("""import kit_unread as u, kit_cmdusage as cu, kit_tuning, datetime as d, os, json
kit, today = os.environ['KIT_DIR'], d.date(2026, 12, 21)
rows = [{'name': '40-dates', 'about': 'Dates coming up', 'command': ''}, {'name': '55-changes', 'about': 'What changed lately', 'command': ''}, {'name': '60-mail', 'about': 'Mail waiting', 'command': ''}]
kit_tuning.load_tally = lambda: []
u.yours = lambda *a: []
out = {}
for name, asked in (('alone', 'kit-why dates'), ('inside a longer word', 'kit-why "three updates since Monday"'), ('as an ordinary word', 'kit-why "confirm the dates with Sam"')):
    cu.from_history = lambda *a, asked=asked: [(d.date(2026, 12, 20), asked)]
    out[name] = sorted(u.signs(kit, 30, today, rows))
os.makedirs(os.path.join(kit, '.install/logs'), exist_ok=True)
u.asked_why(kit, '60-mail', d.date(2026, 12, 19))                      # kit-why's own note of the section it named
cu.from_history = lambda *a: [(d.date(2026, 12, 20), 'kit-why "confirm the dates with Sam"')]
out['once answers are kept'] = sorted(u.signs(kit, 30, today, rows))
print(json.dumps(out))""")
    got = json.loads(r[1]) if r[0] == 0 else {}
    want = {"alone": ["40-dates"], "inside a longer word": [], "as an ordinary word": ["40-dates"], "once answers are kept": ["60-mail"]}
    y = Kit()                                                # and kit-why writes that note: the section, never the line
    y.put("briefs/2026-12-21.md", "# Brief\n\n## Dates coming up\n\n- The lease ends on 31-Dec\n")
    y.put("briefs/extra-dates.txt", "Dates coming up\n- The lease ends on 31-Dec\n")
    y.put("briefs/sections-morning.tsv", "dates\tok\tDates coming up\n")
    (y.kit / ".install/logs").mkdir(parents=True, exist_ok=True)
    w = y.run("kit-why", "lease ends")
    log = y.kit / ".install/logs/why-asked.jsonl"
    noted = log.read_text() if log.exists() else ""
    return got == want and w[0] == 0 and "lease" not in noted and (not noted or '"section"' in noted), (got, r, w, noted)


# One table of line forms, and what every reader of Kit's settings must make of each. KEY is a setting none of them knows.
FORMS = (("quoted, with a note after it", 'AAA_ONE="7"  # why\n', "7"), ("bare, with a note after it", "AAA_ONE=7 # why\n", "7"), ("written twice: the last one stands", 'AAA_ONE="3"\nAAA_ONE="7"\n', "7"),
         ("set in from the margin", '  AAA_ONE="7"\n', "7"), ("with export before it", 'export AAA_ONE="7"\n', "7"), ("in single quotes", "AAA_ONE='7'\n", "7"),
         ("a note with quotes in it", 'AAA_ONE="7" # the "old" value was 3\n', "7"), ("commented out", '# AAA_ONE="7"\n', None), ("set to nothing", "AAA_ONE=\n", None), ("set to nothing, with a note after it", "AAA_ONE= # why\n", None), ("not there", 'OTHER="7"\n', None))
READERS = """import sys, os, json, pathlib, importlib.machinery as m, importlib.util as u, contextlib, io, inspect, re
roots, kit = %r, pathlib.Path(os.environ['KIT_DIR'])
sys.path[:0] = [r for r in roots if os.path.isdir(r)]
conf = kit / '.install/shared/morning/config'
funcs, bad = {}, []
for root in roots:
    for p in sorted(pathlib.Path(root).iterdir()) if os.path.isdir(root) else []:
        if not p.is_file() or p.suffix not in ('', '.py') or p.name in %r:
            continue
        try:
            s = p.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        d = re.search(r'^def (_?setting)\\(', s, re.M)
        if not d:
            continue
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                l = m.SourceFileLoader('reader_%%d' %% len(funcs), str(p)); mod = u.module_from_spec(u.spec_from_loader(l.name, l)); l.exec_module(mod)
            funcs[p.name] = getattr(mod, d.group(1))
        except BaseException as e:
            bad.append([p.name, type(e).__name__ + ': ' + str(e)[:80]])
def ask(f):
    args = []
    for name, q in inspect.signature(f).parameters.items():
        if name in ('kit', 'root', 'home'): args.append(None if q.default is None else kit)
        elif name in ('config_text', 'text'): args.append(conf.read_text())
        elif 'AAA_ONE' not in args: args.append('AAA_ONE')
        else: args.append('DFLT')
    try: return f(*args)
    except Exception as e: return 'RAISED ' + type(e).__name__
out = {}
for name, body, want in %r:
    conf.write_text(body)
    out[name] = {n: ask(f) for n, f in funcs.items()}
print(json.dumps({'readers': sorted(funcs), 'not loaded': bad, 'got': out}))
"""
NOT_SETTINGS = ("kit_daily.py", "kit_compliance.py", "kit_settings.py", "kit_commitments.py", "kit_tuning.py", "kit_restday.py")      # a field of a setup file, a row of the settings page, or one that asks another


def one_reader(k, roots):
    r = k.code(READERS % (roots, NOT_SETTINGS, FORMS))
    got = json.loads(r[1]) if r[0] == 0 else {"readers": [], "not loaded": [["all", r[2][-300:]]], "got": {}}
    odd = []
    for name, _body, want in FORMS:
        for reader, v in got["got"].get(name, {}).items():
            right = str(v) in ("7", "7.0") if want else v in ("", None) or str(v).upper().startswith("DFLT")           # two of them hand their answer back in lower case
            if not right:
                odd.append((name, reader, v))
    return got, odd


@case("W20", "One setting is read in several ways")
def _():
    k = Kit()
    got, odd = one_reader(k, [str(SHARED), str(SHARED / "bin"), str(SHARED / "morning"), str(ROOT / "platform/mac/mail")])
    rules = k.code("import kit_runconfig as c\nprint(c.parse('A=\"x # y\" # z\\nB=a#b\\nC=two words # note\\nD=\"open\\n'))")
    held = k.code("import kit_runconfig as c, os\nos.environ['AAA_ONE'] = '9'\nprint(c.get('AAA_ONE', 'd'), c.get('AAA_TWO', 'd'))")           # the environment first, when it's set
    checks = subprocess.run([sys.executable, str(ROOT / ".github/scripts/checks.py")], capture_output=True, text=True, env=dict(os.environ, SCAN_PATTERNS="")) if (ROOT / ".git").exists() else None
    apart = [x for x in got["not loaded"] if x[0] != "reminders_sync.py"]              # that one loads only inside an install; its reader is one line on kit_runconfig all the same
    sync = (SHARED / "reminders_sync.py").read_text(encoding="utf-8")
    ok = (len(got["readers"]) >= 40 and not apart and "kit_runconfig.at(CONFIG, key" in sync and not odd and rules[1].strip() == "{'A': 'x # y', 'B': 'a#b', 'C': 'two words', 'D': 'open'}" and held[1].split() == ["9", "d"]
          and (checks is None or "own settings reader" in checks.stdout and "takes Kit's settings apart itself" not in checks.stdout))
    return ok, (len(got["readers"]), got["not loaded"], odd[:12], rules, held)


@case("W20C", "The Windows runner reads a note after a value as part of it")
def _():
    import shutil
    if not shutil.which("pwsh"):
        return True, "no pwsh here: the runner's own tests cover it where there is"
    src = (ROOT / "platform/windows/morning/run.ps1").read_text(encoding="utf-8")
    fn = src[src.index("function Read-Config"):src.index("$Config = Read-Config")]
    k = Kit()
    k.put("c", "".join(body.replace("AAA_ONE", f"K{i}") for i, (_n, body, _w) in enumerate(FORMS)))
    ps = k.put("t.ps1", fn + f"\n$c = Read-Config '{k.kit / 'c'}'\n0..{len(FORMS) - 1} | ForEach-Object {{ \"K$_=[\" + $c[\"K$_\"] + \"]\" }}\n")
    r = subprocess.run(["pwsh", "-NoProfile", "-File", str(ps)], capture_output=True, text=True)
    want = [f"K{i}=[{w or ''}]" for i, (_n, _b, w) in enumerate(FORMS)]
    return r.stdout.split() == want, (r.stdout, r.stderr[-300:], want)


@case("LIST", "Every finding of the review that's been fixed has a case that can be run again, tried in the commands beside it too")
def _():
    import review_cases
    gone = [x for x in missing() if x[0] == REVIEW]
    apart = review_cases.beside(REVIEW)
    return not gone and not apart, (gone, apart)


if __name__ == "__main__":
    sys.exit(run_all())
