"""kit_tradegaps: why a journal day is missing (1.9.13), for `kit-tradeinsights missing` and the page a month is summed on. Personal, and it only reads.

  kit-tradeinsights missing [--month YYYY-MM | --from D --to D | --days 30] [--section] [--json]
        each market day with no journal, and why, before those days are left out of a total without a word

  gaps(ti, a, b)   {"journals", "first", "from", "to", "days": [{"date", "kind", "why"}], "notes", "calendar", "none"}, with "first" None when
                   there are no journals at all, and "none" why no day of the period could be checked (1.10.0). KIND is one of
      closed   a market holiday, by the New York exchange's own rules (a one-time closing isn't in them)
      away     a day off by the saved calendar, which goes back about two weeks; the entry's name is never said
      quiet    you noted sitting it out (kit-tradeinsights satout), and no trade is on record
      failed   the journal run failed, ran out of time, or was stopped or skipped
      missing  the run ended well, or trades are on record, and there's no file
      unknown  can't tell: no log from that day, or a log that never mentions the run
  holidays(year)   {day: name}

It reads the journals' names, what kit-tradeinsights keeps beside them, the run logs, and the saved calendar: never a broker, never the
network. Days before the first journal, and today, aren't counted. Standard library and Kit's own parts only.
"""
import datetime as dt
import json

import kit_attempts
import kit_calcache
import kit_daily as kd
import kit_desk as desk
import kit_leave

USAGE = "kit-tradeinsights missing [--month YYYY-MM | --from D --to D | --days 30] [--section] [--json]"
DAY = dt.timedelta(days=1)
HEADS = (("missing", "A file is missing"), ("failed", "The run failed"), ("unknown", "Can't tell"), ("away", "A day off, by the calendar"), ("quiet", "Nothing traded"), ("closed", "The market was closed"))
LOST = ("missing", "failed", "unknown")                   # the days a total may be short of


def _nth(year, month, weekday, n):
    """The Nth WEEKDAY of a month, or its last with N of -1."""
    if n > 0:
        first = dt.date(year, month, 1)
        return first + DAY * ((weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = dt.date(year + (month == 12), month % 12 + 1, 1) - DAY
    return last - DAY * ((last.weekday() - weekday) % 7)


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    n = h + k - 7 * m + 114
    return dt.date(y, n // 31, n % 31 + 1)


def holidays(year):
    out = {_nth(year, 1, 0, 3): "Martin Luther King Jr. Day", _nth(year, 2, 0, 3): "Presidents' Day", _easter(year) - 2 * DAY: "Good Friday", _nth(year, 5, 0, -1): "Memorial Day",
           _nth(year, 9, 0, 1): "Labor Day", _nth(year, 11, 3, 4): "Thanksgiving"}
    for month, day, name in ((1, 1, "New Year's Day"), (6, 19, "Juneteenth"), (7, 4, "Independence Day"), (12, 25, "Christmas")):
        d = dt.date(year, month, day)
        if d.weekday() == 5 and month == 1:
            continue                                      # a New Year's Day on a Saturday closes nothing: the Friday ends the year's books
        out[d - DAY if d.weekday() == 5 else d + DAY if d.weekday() == 6 else d] = name
    return out


def _away(kit):
    """({day} off by the saved calendar, {day} any copy covers). The newest copy that covers a day is the one that's asked."""
    rx, off, seen = kit_leave.leave_rx(), set(), set()
    for saved, doc in kit_calcache.copies(kit):           # newest first
        try:
            last = min(dt.date.fromisoformat(str(doc.get("covers_to") or saved)[:10]), saved + 400 * DAY)
        except ValueError:
            last = saved
        fresh = {saved + DAY * i for i in range((last - saved).days + 1)} - seen
        for e in doc["events"]:
            span = kit_leave.ev_span(e) if isinstance(e, dict) and e.get("all_day") and kit_leave.is_leave(e, rx) else None
            if span:
                off |= {d for d in fresh if span[0] <= d <= span[1]}
        seen |= fresh
    return off, seen


def _run(kit, day):
    """(kind, words) for the journal run of a day."""
    tries = [a for a in kit_attempts.attempts(kit, day, "journal") if not a["test"]]
    if tries:
        a = tries[-1]
        how = {"ok": "the run ended well and left no journal: the market closed for the day, or the file is gone", "failed": f"the run ended with an error (rc={a['rc']})",
               "timeout": "the run hit its time limit", "unfinished": "the run began and never finished"}[a["outcome"]]
        return ("missing" if a["outcome"] == "ok" else "failed"), how
    said = kit_attempts.skipped(kit, day, "journal")
    if said:
        return "failed", f"the run was {said}"
    return "unknown", "the day's log never mentions the journal run" if kit_attempts.lines(kit, day) else "no run log from that day"


def _noted(path, key):
    """A reader's look at one ledger beside the journals: ({}, "") when it isn't there, and why when it can't be read."""
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
        got = d.get(key, {}) if isinstance(d, dict) else None
        if not isinstance(got, dict):
            raise ValueError
        return got, ""
    except FileNotFoundError:
        return {}, ""
    except (OSError, ValueError):
        return {}, f"journal/{path.name} can't be read, so what it says of these days isn't counted"


def _no_good(p):
    """What's wrong with a journal that's there by name (1.10.0: a file of blank lines, a folder and a link to nothing all counted as one)."""
    try:
        if p.is_dir():
            return "a folder has the journal's name"
        return "" if p.read_text(encoding="utf-8-sig", errors="replace").strip() else "the file is there and empty"
    except FileNotFoundError:
        return "the journal is a link to a file that isn't there"
    except OSError as e:
        return f"the file is there and can't be read ({e.strerror or type(e).__name__})"


def _none(first, a, b):
    """Why no day from A to B can be checked."""
    if a > b:
        return f"{kd.fmt(a)} is after {kd.fmt(b)}"
    if b < first:
        return f"your first journal is {kd.fmt(first)}, after that"
    if a >= kd.today():
        return "those days aren't over yet"
    return "there's no weekday in it that's over"


def gaps(ti, a, b):
    have = {}
    for p in ti.JOURNAL.glob("????-??-??.md"):
        try:
            have[dt.date.fromisoformat(p.stem)] = p
        except ValueError:
            continue
    first = min(have, default=None)
    out = {"first": first, "from": a, "to": b, "journals": 0, "days": [], "notes": [], "calendar": False, "none": ""}
    if first is None:
        return out
    sat, bad = _noted(ti.JOURNAL / "reviews.json", "satout")
    opened, worse = _noted(ti.JOURNAL / "opens.json", "days")
    out["notes"] = [x for x in (bad, worse) if x]
    off, covered = _away(kd.KIT)
    d, end = max(a, first), min(b, kd.today() - DAY)
    while d <= end:
        day, iso = d, d.isoformat()
        d += DAY
        bad = _no_good(have[day]) if day in have else ""
        if day in have and not bad:
            out["journals"] += 1
            continue
        if day.weekday() > 4:
            continue
        shut = holidays(day.year).get(day)
        kind, why = _run(kd.KIT, iso)
        note = sat.get(iso) if isinstance(sat.get(iso), dict) else None
        trades = len(opened[iso]) if isinstance(opened.get(iso), list) else 0
        if trades:
            why, kind = f"{desk.plural(trades, 'trade')} on record that day; {why}", "missing"
        elif shut:
            kind, why = "closed", shut
        elif note is not None and note.get("stopped"):
            why = f"you noted stopping at {note['stopped']}, so there may be trades; {why}"
        elif note is not None:
            kind, why = "quiet", "you noted sitting it out"
        elif day in off:
            kind, why = "away", "the calendar has it as time away" + ("" if kind == "missing" else f"; {why}")
        out["days"].append({"date": day, "kind": kind, "why": (bad + "; " if bad else "") + why})
        out["calendar"] = out["calendar"] or day not in covered
    if not out["days"] and not out["journals"]:
        out["none"] = _none(first, a, b)
    return out


def lines(g):
    """The gaps in words, the ones a total may be short of first; [] when every market day has its journal or the market was closed."""
    out = []
    for kind, head in HEADS:
        rows = [x for x in g["days"] if x["kind"] == kind]
        out += [f"- {head}: {kd.fmt(x['date'])} ({x['date']:%a}), {x['why']}" for x in rows]
    return out


def tally(g):
    lost = [x for x in g["days"] if x["kind"] in LOST]
    if g["none"]:
        return f"No market day to check: {g['none']}."
    if not g["days"]:
        return "Every market day has its journal."
    return (f"{desk.plural(len(g['days']), 'weekday')} with no journal, beside {desk.plural(g['journals'], 'journal')}. "
            + (f"The totals may be short of {desk.plural(len(lost), 'day')}." if lost else "None of them looks like a day you traded."))


def section(g, head="## Days with no journal"):
    """The page's own section, "" when there's nothing to say."""
    return "\n".join([head, "", tally(g)] + [""] + lines(g)) + "\n" if g["first"] and g["days"] else ""


def before(text, g, mark="## The period"):
    """TEXT with the section put in before MARK, so what's missing is read before the sums."""
    part = section(g)
    return text.replace(mark + "\n", part + "\n" + mark + "\n", 1) if part else text


def plain(g):
    """The same for --json."""
    return [dict(x, date=x["date"].isoformat()) for x in g["days"]]


def cmd(ti, argv):
    import kit_tradereview
    argv = list(argv)
    as_json, as_section = desk.flag(argv, "--json"), desk.flag(argv, "--section")
    days = int(desk.number(desk.opt(argv, "--days", "30"), "--days", 1, 3660, True))
    a, b = kit_tradereview._span(argv, days)
    desk.done(argv, USAGE)
    g = gaps(ti, a, b)
    if as_json:
        print(json.dumps({"from": a.isoformat(), "to": b.isoformat(), "first_journal": g["first"].isoformat() if g["first"] else None, "journals": g["journals"], "nothing_to_check": g["none"], "days": plain(g), "notes": g["notes"]}, indent=1))
        return 0
    if as_section:
        print(section(g), end="")
        return 0
    if not g["first"]:
        print("No journals yet, so no day is missing one.")
        return 0
    if g["none"]:
        print(f"{kd.fmt(a)} to {kd.fmt(b)}: {tally(g)}")
        return 0
    print(f"{kd.fmt(max(a, g['first']))} to {kd.fmt(min(b, kd.today() - DAY))}: {tally(g)}")
    for x in lines(g):
        print(x[2:])
    if a < g["first"]:
        print(f"Days before the first journal ({kd.fmt(g['first'])}) aren't counted.")
    if g["calendar"]:
        print("The saved calendar doesn't reach every one of these days, so a day off may be listed as something else.")
    for x in g["notes"]:
        print(x + ".")
    return 1 if any(x["kind"] in LOST for x in g["days"]) else 0
