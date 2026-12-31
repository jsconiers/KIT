"""kit_awkward: Kit against a month of awkward dates (1.8.49): a leap day, both clock changes, the minutes around midnight, and
month and year ends, with a pretend clock in a throwaway Kit.

  moments(year, zone)     [(what's awkward, local datetime)] from YEAR's next leap day through the year end after it, the clock
                          changes looked up from this computer's own time zone data
  clock_change(jobs, day) [(job, "HH:MM", "skipped" | "twice")]: starts that fall in an hour that isn't there, or comes twice
  late_night(jobs)        [(job, "HH:MM")]: runs that start so near midnight that they end the next day
  run(shared, moments, zone)   [(what, step, problem)]: Kit's own part of the brief and the daily commands, at each moment

Standard library only.
"""
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys

STEPS = [
    ("the morning brief's own sections", ["kit-briefprep", "before", "morning"]),
    ("the weekly review's own sections", ["kit-briefprep", "before", "weekly"]),
    ("a to-do due Friday", ["todo", "Awkward sample", "fri"]),
    ("dates coming", ["kit-dates", "--days", "14"]),
    ("renewals coming", ["kit-expiry", "--json", "--cached"]),
    ("the month's cost", ["kit-cost", "report"]),
    ("the evening wrap", ["kit-wrap"]),
    ("what's still waiting", ["kit-approvals"]),
    ("the queue's health", ["kit-queue", "hygiene"]),
    ("errands", ["kit-errands"]),
    ("the rest day", ["kit-restday"]),
]


def _setup(year):
    leap = next(y for y in range(year, year + 9) if y % 4 == 0 and (y % 100 or y % 400 == 0))
    return leap, [
        ["kit-dates", "add", "Leap Sample", "1996-02-29", "--what", "birthday", "--action", "card"],
        ["kit-dates", "add", "Year End Sample", "12-31", "--what", "anniversary", "--action", "call"],
        ["kit-expiry", "add", "Month end sample", "--date", f"{leap}-02-29", "--every", "1y"],
        ["kit-expiry", "add", "Year end sample", "--date", f"{leap}-12-31", "--every", "1m"],
        ["kit-errands", "place", "add", "Sample shop", "--hours", "Mon-Fri 9:00-17:00; Sat 10:00-14:00"],
        ["kit-errands", "add", "Return the router", "--at", "Sample shop", "--by", f"{leap}-02-29"],
        ["kit-touch", "add", "Pat Sample", "--every", "30", "--how", "call"],
    ]


def offset(when):
    """This computer's own offset from UTC at a local time (TZ in the environment decides)."""
    return when.astimezone().utcoffset()


def exists(when):
    """False when the clock jumps over that local time."""
    a = when.replace(fold=0)
    return dt.datetime.fromtimestamp(a.timestamp()) == a


def twice(when):
    return exists(when) and when.replace(fold=0).astimezone().utcoffset() != when.replace(fold=1).astimezone().utcoffset()


def changes(year):
    """The days in YEAR on which the clock changes here."""
    d, out = dt.date(year, 1, 1), []
    while d.year == year:
        a, b = (dt.datetime.combine(d + dt.timedelta(days=i), dt.time(0)) for i in (0, 1))
        if offset(a) != offset(b):
            out.append((d, "forward" if offset(b) > offset(a) else "back"))
        d += dt.timedelta(days=1)
    return out


def moments(year):
    leap, _s = _setup(year)
    out = [("the day before a leap day, near midnight", dt.datetime(leap, 2, 28, 23, 58)), ("a leap day", dt.datetime(leap, 2, 29, 7, 45)),
           ("the day after a leap day", dt.datetime(leap, 3, 1, 7, 45)), ("a year after a leap day", dt.datetime(leap + 1, 2, 28, 7, 45)),
           ("the end of a 30-day month", dt.datetime(leap, 4, 30, 23, 59, 30)), ("the last day of the year", dt.datetime(leap, 12, 31, 23, 59)),
           ("New Year's Day", dt.datetime(leap + 1, 1, 1, 0, 1)), ("the end of January", dt.datetime(leap + 1, 1, 31, 7, 45))]
    for d, way in changes(leap):
        out.append((f"the night the clocks go {way}", dt.datetime.combine(d, dt.time(1, 59))))
        out.append((f"the morning after the clocks went {way}", dt.datetime.combine(d, dt.time(7, 45))))
    return sorted(out, key=lambda x: x[1])


def clock_change(jobs, year):
    out = []
    for d, way in changes(year):
        for j in jobs:
            for t in j["times"]:
                if d.isoweekday() not in t["days"] or len(j["times"]) >= 24:
                    continue
                at = dt.datetime.combine(d, dt.time(int(t["at"][:2]), int(t["at"][3:])))
                if not exists(at):
                    out.append((j["name"], t["at"], "skipped", d))
                elif twice(at):
                    out.append((j["name"], t["at"], "twice", d))
    return out


def late_night(jobs, minutes=20):
    return [(j["name"], t["at"]) for j in jobs if len(j["times"]) < 24 for t in j["times"] if int(t["at"][:2]) * 60 + int(t["at"][3:]) >= 1440 - minutes]


def run(shared, when, box=None, steps=None):
    """[(step, problem)] for Kit's steps at one moment, in one throwaway Kit, one after the other as a day would have them."""
    import kit_contracts
    box = box or kit_contracts.sandbox(shared)
    config = {"OWNER_NAME": "Sam", "REST_DAY": "saturday", "REST_DAY_BOUNDS": "midnight", "QUIET_HOURS": "21:30-07:00", "TIMEMAP_BRIEF": "on"}
    scratch, kit, env = box.scratch_kit({"config": config}, when.date())
    for k in ("KIT_TODAY", "KIT_NOW"):
        env.pop(k, None)
    env.update(KIT_CLOCK=when.isoformat(), PYTHONPATH=str(pathlib.Path(shared) / "clock"), PYTHONIOENCODING="utf-8")
    out = []
    try:
        cal = kit / "bin" / "kitcal"
        cal.unlink(missing_ok=True) if sys.version_info >= (3, 8) and cal.exists() else None
        for step in _setup(when.year - 1 if when.month == 1 else when.year)[1]:
            r = subprocess.run(box.argv_for(step, scratch), cwd=str(kit), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            if r.returncode != 0:                             # a record that wasn't made is said (1.10): what reads it would be blamed instead
                out.append(("setting up: " + " ".join(step[:3]), (r.stderr or r.stdout).strip()[-200:] or f"exit {r.returncode}"))
        for name, cmd in steps or STEPS:
            r = subprocess.run(box.argv_for(cmd, scratch), cwd=str(kit), env=env, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=300, stdin=subprocess.DEVNULL)
            said = r.stderr.strip().splitlines()
            no_calendar = "kitcal" in " ".join(said).lower()          # the throwaway Kit has none, even where this computer does
            bad = [ln for ln in said if "Traceback" in ln or " exited " in ln and not no_calendar or "didn't run" in ln]
            if r.returncode not in (0, 1) or bad:
                out.append((name, f"exit {r.returncode}: {(bad + said[-1:] or [''])[0][:200]}" if not any("Traceback" in b for b in bad) else said[-1][:200]))
        if steps is None:
            r = subprocess.run(box.argv_for(["kit-dates", "--days", "1"], scratch), cwd=str(kit), env=env, capture_output=True, text=True, timeout=120)
            d = when.date()
            leap_here = d.month == 2 and (d.day == 29 or d.day == 28 and (d + dt.timedelta(days=1)).month == 3)
            if leap_here != any("Leap Sample" in ln and ln.startswith("TODAY") for ln in r.stdout.splitlines()):
                out.append(("dates coming", "a birthday on 29 February isn't shown on its day"))
        want = when.date().strftime("%d-%b-%Y")
        q = (kit / "QUEUE.md").read_text(encoding="utf-8")
        if steps is None and f"(added {want})" not in q and f"(added {(when.date() + dt.timedelta(days=1)).strftime('%d-%b-%Y')})" not in q:
            out.append(("a to-do due Friday", "it isn't stamped with that day"))
    finally:
        shutil.rmtree(str(scratch), ignore_errors=True)
    return out


def report(shared, year, jobs):
    rows, problems = moments(year), []
    import kit_contracts
    box = kit_contracts.sandbox(shared)
    for what, when in rows:
        problems += [(what, when.isoformat(timespec="minutes"), step, why) for step, why in run(shared, when, box)]
    leap = _setup(year)[0]
    return {"moments": [(w, t.isoformat(timespec="minutes")) for w, t in rows], "problems": problems,
            "clock": [(n, at, how, d.isoformat()) for n, at, how, d in clock_change(jobs, leap)], "late": late_night(jobs)}


def dump(rep):
    return json.dumps(rep, indent=1)
