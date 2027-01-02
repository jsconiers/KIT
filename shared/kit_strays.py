"""kit_strays: moved meetings left behind (1.10.2): one date of a repeating meeting that was moved by itself, and stayed where it was put when the
whole series got a new invitation.

  kit-meetload strays [--days 90] [--before FILE] [--json FILE | --ics FILE]
        each such date still ahead, where the series is now, and what it was before. --before is an older export of the calendar (.ics, or JSON),
        for a calendar that doesn't say which dates were moved

  find(now, old=())       ([(row, why, where the series is now)], [(row, why it can't be told)]) from kit_calread's events (more=True)
  slots(rows)             {(weekday, time): how many} of a series' ordinary dates

It goes by the series' own rule where the calendar gives it (an .ics file does), and by the days its other dates fall on where it doesn't. What a
series was before is known only from a file you give or the copies Kit keeps of the calendar; when neither shows it, that's said. Nothing on a
calendar is changed. Standard library only.
"""
import collections
import datetime as dt

import kit_calcache
import kit_calread
import kit_daily as kd
import kit_desk as desk
import kit_occur

DAY = dt.timedelta(days=1)
DAY3 = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def title(ev):
    return " ".join(str(ev.get("title") or ev.get("subject") or "").split())


def _at(ev):
    return kit_occur.when(ev.get("start"))


def said(t, whole=False):
    return f"{DAY3[t.weekday()]} {kd.fmt(t.date())}" + ("" if whole else f" {t:%H:%M}")


def slots(rows):
    return collections.Counter((s.weekday(), s.time()) for s in map(_at, rows) if s)


def usual(rows):
    got = slots(rows)
    most = [k for k, n in got.most_common(3) if n > 1] or [k for k, _n in got.most_common(1)]
    return " and ".join(f"{DAY3[d]} {t:%H:%M}" for d, t in sorted(most)) if most and len(got) <= 3 else f"{min(t for _d, t in got):%H:%M} on several days" if len({t for _d, t in got}) == 1 else "several times"


def _fits(at, rows):
    """Whether AT is a date like the ordinary ROWS: their weekday and time, or their day of the month and time."""
    days = {(s.weekday(), s.time()) for s in map(_at, rows) if s}
    return (at.weekday(), at.time()) in days or len({d for d, _t in days}) > 1 and (at.day, at.time()) in {(s.day, s.time()) for s in map(_at, rows) if s}


def find(now, old=()):
    left, unsure = [], []
    timed = [ev for ev in now if _at(ev)]
    plain = [ev for ev in timed if ev.get("recurring") and not ev.get("moved_from")]
    old = [ev for ev in old if _at(ev)]
    for ev in sorted(timed, key=_at):
        at, name = _at(ev), title(ev).lower()
        was = kit_occur.when(ev.get("moved_from"))
        same = [x for x in plain if title(x).lower() == name]
        own = [x for x in same if ev.get("series") and x.get("series") == ev.get("series")]
        known = {x.get("series") for x in old if title(x).lower() == name and x.get("series")}
        # another series by this title, and not one that was there all along or that somebody else runs
        runs = kit_occur.who_runs(ev)
        newer = [x for x in same if x not in own and x.get("series") and x.get("series") not in known and not (runs and kit_occur.who_runs(x) and kit_occur.who_runs(x) != runs)]
        if was:
            whole = ev.get("all_day")
            if ev.get("in_series") is False:
                left.append((ev, f"it stands for {said(was, whole)}, and its series no longer has that date", own or newer))
            elif ev.get("in_series") is None:
                if own and _fits(was, own):
                    continue
                if own:
                    left.append((ev, f"it stands for {said(was, whole)}, and the rest of its series isn't on that day or time", own))
                elif newer:
                    left.append((ev, f"it stands for {said(was, whole)}, the rest of its series is gone, and another series has its title", newer))
                else:
                    unsure.append((ev, f"it stands for {said(was, whole)}, and nothing else of its series is in what Kit read"))
        elif old and (at, name) in {(_at(x), title(x).lower()) for x in old}:        # a calendar that doesn't say what was moved, beside an older copy
            a = {k for k, n in slots(x for x in old if title(x).lower() == name and x.get("recurring")).items() if n > 1}
            b = {k for k, n in slots(same).items() if n > 1}
            if a and b and a != b and (at.weekday(), at.time()) not in b:
                left.append((ev, "it's where the older copy had it, and the rest of the series has moved since", [x for x in same if x is not ev]))
    return left, unsure


def _before(ev, old, kept, today):
    """What its series was before: (words, where that's from), or ("", "")."""
    for rows, source in ((old, "the older file"), (kept, "a copy of the calendar Kit kept")):
        mine = [x for x in rows if x.get("recurring") and not x.get("moved_from") and (ev.get("series") and x.get("series") == ev.get("series") or title(x).lower() == title(ev).lower())]
        if mine:
            return usual(mine), source
    return "", ""


def cmd_strays(_ml, argv):
    usage = "kit-meetload strays [--days 90] [--before FILE] [--json FILE | --ics FILE]"
    days, before = desk.number(desk.opt(argv, "--days", "90"), "--days", 7, 366, True), desk.opt(argv, "--before")
    js, ics = desk.opt(argv, "--json"), desk.opt(argv, "--ics")
    desk.done(argv, usage)
    t = kd.today()
    old = kit_calread.read(t, t + days * DAY, None if before.lower().endswith(".ics") else before, before if before.lower().endswith(".ics") else None, more=True) if before else []
    now = kit_calread.read(t, t + days * DAY, js, ics, more=True)
    short = kit_calread.incomplete()
    kept, seen = [], set()
    for _day, doc in kit_calcache.copies(desk.kit()):
        for x in doc["events"]:
            if isinstance(x, dict) and _at(x) and (title(x), _at(x)) not in seen:
                seen.add((title(x), _at(x)))
                kept.append(x)
    left, unsure = find(now, old)
    for ev, why, series in left:
        print(f"- {said(_at(ev), ev.get('all_day'))} {title(ev)}: {why}.")
        print("    " + (f"Now it's on {usual(series)}, next {said(min(map(_at, series)), ev.get('all_day'))}." if series else f"Nothing else of it is on the calendar in the next {days} days."))
        was, source = _before(ev, old, kept, t)
        print("    " + (f"Before, it was on {was} ({source})." if was else "What the rest of the series was before isn't known: no copy Kit has shows it."))
    for ev, why in unsure:
        print(f"- Can't tell: {said(_at(ev), ev.get('all_day'))} {title(ev)}: {why}.")
    if left or unsure:
        print("Ask whoever runs it whether that date still stands. Kit changes nothing on the calendar.")
    else:
        print(f"No date of a repeating meeting in the next {days} days looks left behind by a new invitation.")
    if any(x.get("recurring") for x in now) and not any("series" in x for x in now):
        print("This calendar doesn't say which dates were moved by themselves" + (", so only the older file was gone by." if before else ", so one can be missed. An .ics export says it, and so does --before with an older export."))
    if short:
        print(short)
    return 1 if left else 0
