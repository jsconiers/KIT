"""kit_timesheet: a timesheet cross-check (kit-timeoff timesheet; 1.10.2): the hours you recorded, beside approved time off and each other. It
changes nothing, here or in the timesheet: each correction is yours to make.

  kit-timeoff timesheet FILE [--off 2026-12-24 | --off 2026-12-24..2026-12-26 | --off 2026-12-23=4] [--no-calendar | --calendar-json FILE]
        FILE is the timesheet saved as CSV with a row of headings: a date, and hours, or a start and an end, or both. --off is time off you
        know was approved (a day, a stretch, or part of a day in hours), as many as you have. Your calendar's leave is set beside the
        hours too, and marked: Kit can't know whether it was approved

  entries(path)          ([{"row", "day", "start", "end", "hours", "what", "leave"}], rows it couldn't read)
  overlaps(rows)         the pairs that cover the same time: (row, row, minutes)
Standard library only.
"""
import csv
import datetime as dt
import io
import json
import pathlib
import re

import kit_daily as kd
import kit_day
import kit_desk as desk
import kit_leave
import kit_occur
from kit_tradefills import minutes

LEAVE = re.compile(r"(?i)\b(?:pto|vacation|annual leave|leave|time off|day off|holiday|sick|bereavement|jury duty)\b")
SPAN = re.compile(r"(?P<a>.+?)(?:\.\.(?P<b>[^=]+))?(?:=(?P<h>\d+(?:\.\d+)?))?")


def _norm(h):
    return re.sub(r"[^a-z]+", "", str(h or "").lower())


def length(text):
    """Hours from 7.5, 7:30, 7h 30m, or 45m; None when it isn't a length."""
    s = str(text or "").strip().lower()
    m = re.fullmatch(r"(\d+):([0-5]\d)", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / 60
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*h(?:ours?|rs?)?)?\s*(?:(\d+)\s*m(?:in(?:ute)?s?)?)?", s)
    if m and (m.group(1) or m.group(2)):
        return float(m.group(1) or 0) + int(m.group(2) or 0) / 60
    return float(s) if re.fullmatch(r"\d*\.?\d+|\d+\.", s) else None


def entries(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    try:
        rows = list(csv.reader(io.StringIO(p.read_text(encoding="utf-8-sig"))))
    except (UnicodeDecodeError, csv.Error):
        raise desk.Fail(f"{p.name} isn't a CSV Kit can read: save the timesheet as CSV (UTF-8) and give that")
    at = next((i for i, r in enumerate(rows) if any(_norm(c) in ("date", "day", "workdate", "entrydate") for c in r)), None)
    if at is None:
        raise desk.Fail(f"{p.name} has no row of headings with a Date in it")
    head = [_norm(c) for c in rows[at]]
    col = lambda *names: next((head.index(n) for n in names if n in head), None)  # noqa: E731
    day, a, b, h = col("date", "workdate", "entrydate", "day"), col("start", "starttime", "timein", "in", "from", "clockin"), col("end", "endtime", "timeout", "out", "to", "clockout", "finish"), \
        col("hours", "duration", "hrs", "quantity", "totalhours", "time")
    if h is None and (a is None or b is None):
        raise desk.Fail(f"{p.name} needs an Hours column, or a Start and an End")
    said = [i for i, n in enumerate(head) if n in ("project", "task", "type", "description", "category", "activity", "paycode", "code", "notes", "timetype", "hourstype")]
    out, bad = [], []
    for n, r in enumerate(rows[at + 1:], at + 2):
        get = lambda i: r[i].strip() if i is not None and i < len(r) else ""  # noqa: E731,B023
        if not any(c.strip() for c in r) or re.match(r"(?i)\s*(?:sub)?total\b", next(c for c in r if c.strip())):
            continue
        d, s, e, hours = kit_day.whole(get(day)), minutes(get(a)), minutes(get(b)), length(get(h)) if get(h) else None
        if d is None or (s is None or e is None) and hours is None or get(h) and hours is None or get(a) and s is None or get(b) and e is None:
            bad.append(n)
            continue
        start = end = None
        if s is not None and e is not None:
            start = dt.datetime.combine(d, dt.time()) + dt.timedelta(minutes=s)
            end = dt.datetime.combine(d, dt.time()) + dt.timedelta(minutes=e, days=e <= s and not s == e)
        what = " / ".join(dict.fromkeys(get(i) for i in said if get(i)))
        out.append({"row": n, "day": d, "start": start, "end": end, "hours": hours if hours is not None else kit_occur.hours([(start, end)]), "typed": hours is not None, "what": what[:60], "leave": bool(LEAVE.search(what))})
    return out, bad


def overlaps(rows):
    timed = sorted((r for r in rows if r["start"] and r["end"] > r["start"]), key=lambda r: (r["start"], r["row"]))
    out = []
    for i, a in enumerate(timed):
        for b in timed[i + 1:]:
            if b["start"] >= a["end"]:
                break
            out.append((a, b, round(kit_occur.hours([(b["start"], min(a["end"], b["end"]))]) * 60)))
    return out


def off_days(given):
    """{day: hours off, or None for the whole day} from the --off words."""
    out = {}
    for text in given:
        m = SPAN.fullmatch(text.strip())
        a, b = kit_day.whole(m.group("a")), kit_day.whole(m.group("b")) if m.group("b") else None
        if not a or m.group("b") and (not b or b < a) or m.group("h") and (b or not 0 < float(m.group("h")) <= 24):
            raise desk.Fail(f"--off is a day with its year, a stretch, or part of a day: 2026-12-24, 2026-12-24..2026-12-26, or 2026-12-23=4, not {text!r}")
        for i in range(((b or a) - a).days + 1):
            out[a + dt.timedelta(days=i)] = float(m.group("h")) if m.group("h") else None
    return out


def _h(x):
    return f"{round(x, 2):g} h"


def _say(r):
    at = f"{r['start']:%H:%M} to {r['end']:%H:%M}, " if r["start"] else ""
    return f"row {r['row']} ({at}{_h(r['hours'])}" + (f", {r['what']}" if r["what"] else "") + ")"


def cmd(argv):
    argv = list(argv)
    given, js, nocal = desk.many(argv, "--off"), desk.opt(argv, "--calendar-json"), desk.flag(argv, "--no-calendar")
    if len(argv) != 1:
        raise desk.Fail("kit-timeoff timesheet FILE [--off 2026-12-24 | --off 2026-12-24..2026-12-26 | --off 2026-12-23=4] [--no-calendar | --calendar-json FILE]")
    approved = off_days(given)
    rows, bad = entries(argv[0])
    name = pathlib.Path(argv[0]).name
    if not rows:
        raise desk.Fail(f"{name} has no entry Kit can read" + (f" ({desk.plural(len(bad), 'row')} with a date or a length it can't)" if bad else ""))
    first, last = min(r["day"] for r in rows), max(r["day"] for r in rows)
    if js:
        try:
            events, note = json.loads(pathlib.Path(js).expanduser().read_text(encoding="utf-8")), "from the calendar file you gave"
        except (OSError, ValueError):
            raise desk.Fail(f"can't read {js} as a calendar's events")
        if not isinstance(events, list):
            raise desk.Fail(f"{js} isn't a list of events")
    else:
        events, note = kit_leave.meetings(first, last, not nocal)
    rx, cal = kit_leave.leave_rx(), {}
    for e in events:
        if kit_leave.is_leave(e, rx) and kit_leave.ev_span(e):
            a, b = kit_leave.ev_span(e)
            for i in range((b - a).days + 1):
                d = a + dt.timedelta(days=i)
                cal[d] = cal.get(d, False) or bool(e.get("all_day"))
    by_day, found = {}, []
    for r in rows:
        by_day.setdefault(r["day"], []).append(r)
    for a, b, n in overlaps(rows):
        same = (a["start"], a["end"], a["what"]) == (b["start"], b["end"], b["what"])
        found.append((a["day"], ("the same entry twice: " if same else f"{desk.plural(n, 'minute')} recorded twice: ") + f"{_say(a)} and {_say(b)}"))
    for r in rows:
        if r["start"] and r["typed"] and r["hours"] > kit_occur.hours([(r["start"], r["end"])]) + 0.02:
            found.append((r["day"], f"{_say(r)} has more hours than its own times hold"))
    for d, mine in by_day.items():
        twins = {}
        for r in mine:
            if not r["start"]:
                twins.setdefault((r["hours"], r["what"]), []).append(r)
        found += [(d, "alike, with no times to tell them apart: " + " and ".join(_say(r) for r in v)) for v in twins.values() if len(v) > 1]
        work, away = [r for r in mine if not r["leave"]], [r for r in mine if r["leave"]]
        w, lv = sum(r["hours"] for r in work), sum(r["hours"] for r in away)
        if w + lv > 24:
            found.append((d, f"{_h(w + lv)} recorded in one day"))
        if d in approved:
            if work and approved[d] is None:
                found.append((d, f"{_h(w)} of work recorded on a day you said was approved off: " + ", ".join(_say(r) for r in work)))
            elif approved[d] is not None and (abs(lv - approved[d]) > 0.01):
                found.append((d, f"{_h(approved[d])} approved off, {_h(lv)} recorded as leave, and {_h(w)} as work"))
        elif d in cal and work:
            found.append((d, f"{_h(w)} of work recorded, and your calendar has {'leave or travel that day' if cal[d] else 'leave or travel for part of that day'}: whether it was approved, and whether you worked, Kit can't tell"))
        if away and d not in approved:
            found.append((d, f"{_h(lv)} recorded as leave" + (", and it's on your calendar, but" if d in cal else ", and") + " no approval was given here for it (--off)"))
    for d in sorted(approved):
        if first <= d <= last and not any(r["leave"] for r in by_day.get(d, [])) and not (d in by_day and approved[d] is not None) and d not in by_day:
            found.append((d, "approved off, with nothing recorded, leave or work"))
    print(f"{name}: {desk.plural(len(rows), 'entry', 'entries')}, {kd.fmt(first)} to {kd.fmt(last)}, {_h(sum(r['hours'] for r in rows))}.")
    for d, text in sorted(found, key=lambda f: f[0]):
        print(f"  {d:%a} {kd.fmt(d)}: {text}.")
    if bad:
        print(f"  {desk.plural(len(bad), 'row')} Kit couldn't read, so not checked: {', '.join(str(n) for n in bad[:12])}" + (" and more" if len(bad) > 12 else "") + ".")
    untimed = sum(1 for r in rows if not r["start"])
    print((f"{desk.plural(len(found), 'thing')} to look at. Each correction is yours to make: Kit changed nothing." if found else "Nothing overlaps, and nothing disagrees with the time off it was given.")
          + (f" {desk.plural(untimed, 'entry has', 'entries have')} no start and end, so an overlap there can't be seen." if untimed else "")
          + ("" if approved else " No approved time off was given (--off).") + f" The calendar: {note}.")
    return 1 if found or bad else 0
