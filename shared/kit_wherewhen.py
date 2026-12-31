"""kit_wherewhen: a place and an hour, weighed before you commit to them (1.10.0). kit_weekread reads the week.

  kit-touch both NAME [--theirs FILE] [--days 30] [--minutes 30]
                               the next time you and someone are in one place and free: from places the calendar confirms, and nothing else
  kit-meetload moving "TITLE" --to "wed 14:00" [--to "thu 9:30"]
                               what each new slot would push aside: the preparation, the room, the drive, and what's there already
  kit-meetload zones --away "ZONE from DAY HH:MM to DAY HH:MM" [--away ...] [--home ZONE] [--week DAY]
                               a travel week with each hour at home and where you'll be, and the moment the clock changes

Nothing is moved, booked, or sent, and nothing is kept. Standard library only.
"""
import datetime as dt
import re

import kit_calread
import kit_daily as kd
import kit_day_more
import kit_desk as desk
import kit_meettravel as mt
import kit_slots
import kit_weekread as wr
import kit_zones as kz
from kit_meetbase import rest_windows, setting, working_hours

DAY = dt.timedelta(days=1)
CAL = "[--json FILE | --ics FILE]"
UNSURE = re.compile(r"(?i)\b(?:tentative\w*|pending|needs?[- ]?action|not ?responded|noresponse)\b")
MAYBE = re.compile(r"(?i)\b(?:tentative|tbc|tbd|hold|maybe)\b")


# ------------------------------------------------------------------ when you'll both be there (49)
def confirmed(ev):
    said = str(ev.get("my_response") or "")
    import kit_threadcheck as tc
    me = tc.me()
    said += "".join(" " + str(p.get("response") or "") for p in ev.get("replies") or [] if tc.is_me((p.get("name", ""), p.get("email", "").lower()), me))
    return not UNSURE.search(said) and not MAYBE.search(str(ev.get("title") or "")) and str(ev.get("status") or "").lower() != "tentative"


def stays(raw, first, last, where, all_theirs=False):
    """{day: [(place, from, to)]}: where the calendar puts somebody, by the location of what's confirmed. Two at one place with nothing
    elsewhere between them are one stay. An all-day event at a place is the working day there."""
    by, days = {}, [first + i * DAY for i in range((last - first).days)]
    wh = working_hours()[:2]
    for ev in raw:
        place = mt.place_of({"location": ev.get("location") or ""}, where)
        if ev.get("all_day") and place not in ("", "online") and confirmed(ev) and str(ev.get("my_response") or "").lower() != "declined":
            import kit_leave
            span = kit_leave.ev_span(ev)
            for d in days:
                if span and span[0] <= d <= span[1]:
                    by.setdefault(d, []).append((dt.datetime.combine(d, wh[0]), dt.datetime.combine(d, wh[1]), place))
    for r in wr.rows(raw, first, last):
        place = mt.place_of({"location": r["ev"].get("location") or ""}, where)
        if place != "online" and (all_theirs or confirmed(r["ev"])):
            by.setdefault(r["s"].date(), []).append((r["s"], r["e"], place))       # "" too: somewhere, and not known where
    out = {}
    for d, rows in by.items():
        for s, e, place in sorted(rows):
            got = out.setdefault(d, [])
            if got and got[-1][0] == place:
                got[-1] = (place, got[-1][1], max(got[-1][2], e))
            else:
                got.append((place, s, e))
    return out


def both(mine, theirs, first, last, where, minutes, now):
    """[(place, from, to)]: MINUTES or more with both at one place and neither busy, the soonest first."""
    a, b = stays(mine, first, last, where), stays(theirs, first, last, where, True)
    busy = [(r["s"], r["e"]) for raw in (mine, theirs) for r in wr.rows(raw, first, last)]
    out = []
    for d in sorted(set(a) & set(b)):
        for p, s, e in a[d]:
            for q, s2, e2 in b[d]:
                if p and p == q:
                    out += [(p, x, y) for x, y in kit_slots.without([(max(s, s2, now), min(e, e2))], busy) if (y - x).total_seconds() >= minutes * 60]
    return sorted(set(out), key=lambda x: x[1])


def cmd_both(argv):
    usage = f"kit-touch both NAME [--theirs FILE] [--days 30] [--minutes 30] {CAL}"
    theirs = desk.opt(argv, "--theirs")
    days, minutes = desk.number(desk.opt(argv, "--days", "30"), "--days", 1, 120, True), desk.number(desk.opt(argv, "--minutes", "30"), "--minutes", 5, 480, True)
    first = kd.today()
    last = first + days * DAY
    raw = wr.between(first, last, argv)
    name = " ".join(argv)
    if not name or name.startswith("--"):
        raise desk.Fail(usage)
    where, _drives = mt.places()
    if not where:
        raise desk.Fail("no places are named yet: list them in memory/context/places.md, under \"Places\" (- Main office: 100 Oak St)")
    now = kd.now()
    if theirs:
        their = kit_calread.read(first, last, None if theirs.lower().endswith(".ics") else theirs, theirs if theirs.lower().endswith(".ics") else None)
        got = both(raw, their, first, last, where, minutes, now)
        if not got:
            print(f"In the next {desk.plural(days, 'day')} the two calendars never put you and {name} at one named place with {minutes} minutes free for both.")
        for place, s, e in got[:3]:
            print(f"{'Next' if (place, s, e) == got[0] else 'Then'}: {wr.day(s.date())}, {s:%H:%M} to {e:%H:%M}, at {place}. Both calendars are clear.")
    else:                                                          # only yours: what you're both invited to says where, not when they're free
        met = []
        for r in wr.rows(raw, first, last):
            there = [p for p in r["ev"].get("replies") or [] if _is(name, p.get("name", ""))]
            place = mt.place_of({"location": r["ev"].get("location") or ""}, where)
            if place not in ("", "online") and confirmed(r["ev"]) and r["e"] > now and (any(p.get("response") == "accepted" for p in there) or _is(name, r["title"], True)):
                met.append((r, place))
        if not met:
            print(f"Nothing confirmed on your calendar in the next {desk.plural(days, 'day')} puts {name} at a named place with you. With their calendar's file, --theirs FILE, Kit can look for more.")
        for r, place in met[:3]:
            day_rows = wr.rows(raw, r["s"].date(), r["s"].date() + DAY)
            nxt = next((x["s"] for x in day_rows if x["s"] >= r["e"]), None)
            clear = (nxt - r["e"]).total_seconds() / 60 if nxt else None
            print(f"{wr.day(r['s'].date())}, {r['s']:%H:%M} to {r['e']:%H:%M}, at {place}: {r['title']}. " + ("You're clear after it." if clear is None else f"You have {wr.hm(clear)} after it." if clear >= minutes else "You go straight into something else.")
                  + f" Whether {name} is, your calendar can't say.")
    print("Only a location written on something that isn't tentative counts, never a place in a title or an online meeting. The Mac's calendar doesn't say what you've yet to answer.")
    if wr.short():
        print(wr.short())
    return 0


def _is(name, text, inside=False):
    want, have = re.findall(r"[^\W\d_]+", name.lower()), re.findall(r"[^\W\d_]+", text.lower())
    if inside:
        return any(have[i:i + len(want)] == want for i in range(len(have)))
    return want == have or len(want) == 1 and have[:1] == want or have == want[1:] + want[:1]


# ------------------------------------------------------------------ the price of moving a meeting (61)
def slot(text):
    m = re.match(r"^(.*?)[\s,]+(?:at\s+)?(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)$", (text or "").strip(), re.I)
    if not m:
        raise desk.Fail(f"--to is a day and a time, like \"wed 14:00\": not {text!r}")
    return dt.datetime.combine(desk.day_of(m.group(1)), kit_day_more._clock(m.group(2), "the time in --to"))


def price(ev, at, rows, raw, todos):
    """[words] for each thing that moving EV [a row] to AT would push aside."""
    end, out, others = at + (ev["e"] - ev["s"]), [], [r for r in rows if r is not ev]
    prep = [r for r in others if wr.mine(r) and re.search(r"(?i)\bprep|\bfocus\b|\bprepar", r["title"]) and r["e"] <= ev["s"]]
    mine = [r for r in prep if wr.alike(wr.about(r["title"]) - {"prep", "prepar", "prepare"} or {"-"}, ev["title"])]
    for r in others:
        if r["s"] < end and r["e"] > at:
            out.append(f"{'the time you set aside for' if wr.mine(r) else 'clashes with'} {r['title']}, {r['s']:%H:%M} to {r['e']:%H:%M}")
    for r in mine:
        if r["e"] > at:
            out.append(f"its preparation, {wr.day(r['s'].date())} {r['s']:%H:%M} ({wr.hm((r['e'] - r['s']).total_seconds() / 60)}), would come after it")
    for t in todos:
        if t["due"] and wr.alike(t["title"], ev["title"]) and t["due"] > at.date():
            out.append(f"\"{t['title']}\" is due {kd.fmt(t['due'])}, after it")
    where, drives = mt.places()
    pad = str(setting("TRAVEL_BUFFER_MIN", "10"))
    buffer = int(pad) if pad.isdigit() else 10
    loc = str(ev["ev"].get("location") or "").strip()
    if loc and not mt.ONLINE.search(loc):
        have = next((r for r in others if r["place"] == ev["place"] and r["s"] <= at and r["e"] >= end), None)
        out.append(f"the room ({loc}) is booked for the old time" + (f"; you have it then for {have['title']}" if have else "; it would have to be asked for again, and Kit can't see whether it's free"))
    if where:
        day = (dt.datetime.combine(at.date(), dt.time()), dt.datetime.combine(at.date() + DAY, dt.time()))
        stay = [e for e in mt.travel_events(raw, *day) if not (e["title"] == ev["title"] and e["s"] == ev["s"])]
        moved = {"s": at, "e": end, "title": ev["title"], "location": loc, "people": ev["people"]}
        was = {(h["a"]["title"], h["b"]["title"]) for h in mt.tight_hops([dict(e) for e in stay], where, drives, buffer)[0]}
        for h in mt.tight_hops([dict(e) for e in stay] + [moved], where, drives, buffer)[0]:
            if (h["a"]["title"], h["b"]["title"]) not in was:
                out.append(f"the drive from {h['from']} to {h['to']} ({h['drive']}m) would be {h['short']}m short, between {h['a']['title']} and {h['b']['title']}")
    wh = working_hours()[:2]
    if at.time() < wh[0] or end > dt.datetime.combine(at.date(), wh[1]):
        out.append("it's outside your working hours")
    if any(a < end and b > at for a, b in rest_windows(at.date(), at.date() + 2 * DAY)):
        out.append("it falls in your rest day")
    return out


def cmd_moving(ml, argv):
    usage = f'kit-meetload moving "TITLE" --to "wed 14:00" [--to "thu 9:30"] {CAL}'
    slots = [slot(x) for x in desk.many(argv, "--to")]
    t = kd.today()
    if not slots:
        raise desk.Fail(usage)
    if min(slots) < kd.now():
        raise desk.Fail(f"{kd.fmt(min(slots).date())} {min(slots):%H:%M} has passed")
    last = max([s.date() for s in slots] + [t + 28 * DAY]) + DAY
    raw = wr.between(t, last, argv)
    title = " ".join(argv)
    if not title or title.startswith("--"):
        raise desk.Fail(usage)
    rows = [r for r in wr.rows(raw, t, last) if r["e"] > kd.now()]
    hit = [r for r in rows if r["title"].lower() == title.lower()] or [r for r in rows if title.lower() in r["title"].lower()]
    if len({r["title"].lower() for r in hit}) > 1:
        raise desk.Fail("more than one meeting fits: " + "; ".join(sorted({r["title"] for r in hit})))
    if not hit:
        raise desk.Fail(f"nothing called {title!r} in the next {(last - t).days} days")
    ev = hit[0]
    lines = kd.queue_lines()
    mine = kd.owner_section(lines)
    todos = [{"title": it["title"], "due": kd.due_of(it["line"])} for it in (kd.items(lines, mine) if mine else []) if not it["done"]]
    print(f"{ev['title']}, now {wr.day(ev['s'].date())} {ev['s']:%H:%M} to {ev['e']:%H:%M}" + (f" ({desk.plural(ev['people'], 'person', 'people')} on it)" if ev["people"] else "") + (". The next one of a series" if ev["recurring"] else "") + ".")
    costs = []
    for at in slots:
        got = price(ev, at, rows, raw, todos)
        costs.append((len(got), at))
        print(f"\n{wr.day(at.date())} {at:%H:%M}: " + ("pushes nothing aside that Kit can see." if not got else f"{desk.plural(len(got), 'thing')} to pay for."))
        for x in got:
            print(f"- {x}")
    if len(costs) > 1 and min(costs)[0] < max(costs)[0]:
        print(f"\nThe least to undo: {wr.day(min(costs)[1].date())} {min(costs)[1]:%H:%M}.")
    print("\nIt's your side only: the others' calendars and the room's aren't seen. Nothing was moved.")
    if wr.short():
        print(wr.short())
    return 0


# ------------------------------------------------------------------ a week across two time zones (66)
AWAY = re.compile(r"(?i)^\s*(?P<zone>.+?)\s+from\s+(?P<a>.+?)\s+(?P<at>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s+to\s+(?P<b>.+?)\s+(?P<bt>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s*$")


def _mins(t):
    return t.hour * 60 + t.minute


def trips(given):
    """[(zone, its label, the moment it starts, the moment it ends)] in UTC: each time is read by the clock where you'll be."""
    out = []
    for g in given:
        m = AWAY.match(g)
        if not m:
            raise desk.Fail(f'--away is "ZONE from DAY HH:MM to DAY HH:MM", like "America/Chicago from 2027-03-12 14:00 to 2027-03-16 09:00": not {g!r}')
        name = m.group("zone")
        try:
            z = kz.zone(name)
        except ValueError as e:
            raise desk.Fail(str(e))
        ends = []
        for d, t in ((m.group("a"), m.group("at")), (m.group("b"), m.group("bt"))):
            day, clock = desk.day_of(d), kit_day_more._clock(t, "a time in --away")
            if kz.odd(day, _mins(clock), z) == "skipped":
                raise desk.Fail(f"{clock:%H:%M} doesn't happen on {kd.fmt(day)} there: the clocks jump over it")
            ends.append(kz.instant(day, _mins(clock), z))
        if ends[1] <= ends[0]:
            raise desk.Fail(f"that trip ends before it starts: {g}")
        out.append((z, kz.label(name), ends[0], ends[1]))
    out.sort(key=lambda x: x[2])
    if any(a[3] > b[2] for a, b in zip(out, out[1:])):
        raise desk.Fail("two of those trips overlap")
    return out


def _gap(when, z, home):
    m = int((kz.there(when, z) - kz.there(when, home)).total_seconds() // 60)
    return "the same time as home" if not m else f"{wr.hm(abs(m))} {'ahead of' if m > 0 else 'behind'} home"


def cmd_zones(ml, argv):
    usage = f'kit-meetload zones --away "ZONE from DAY HH:MM to DAY HH:MM" [--away ...] [--home ZONE] [--week this|next|DAY] {CAL}'
    away, home_name = trips(desk.many(argv, "--away")), desk.opt(argv, "--home")
    if not away:
        raise desk.Fail(usage)
    try:
        home = kz.zone(home_name) if home_name else None
    except ValueError as e:
        raise desk.Fail(str(e))
    week = desk.opt(argv, "--week")
    first = kz.there(away[0][2], home).date()
    mon = wr.monday(week) if week else first - first.weekday() * DAY
    raw = wr.between(mon, mon + 7 * DAY, argv)
    desk.done(argv, usage)
    hname = kz.label(home_name) if home_name else "home"

    def place(when):
        return next(((z, n) for z, n, a, b in away if a <= when < b), (home, hname))
    print(f"The week of {kd.fmt(mon)}, {hname} time first:")
    rows = wr.rows(raw, mon, mon + 7 * DAY)
    marks = []
    for z, n, a, b in away:
        marks.append((a, f"your clock changes: {kz.there(a, home):%H:%M} at {hname} is {kz.there(a, z):%H:%M} in {n}, {_gap(a, z, home)}"))
        nxt = next((x for x in away if x[2] >= b), None)
        marks.append((b, f"you leave {n}: {kz.there(b, z):%H:%M} there is {kz.there(b, home):%H:%M} at {hname}" + ("" if nxt and nxt[2] == b else f", and you're back on {hname} time")))
    for i in range(7):
        d = mon + i * DAY
        lines = []
        for r in rows:
            if r["s"].date() == d:
                when = kz.instant(d, _mins(r["s"]), None)              # the calendar's times are this computer's
                z, n = place(when)
                here, there = kz.there(when, home), kz.there(when, z)
                odd = there.hour < 7 or there.hour >= 21
                lines.append((when, f"{here:%H:%M} {r['title']}" + ("" if n == hname else f": {there:%H:%M}{'' if there.date() == here.date() else ' ' + wr.DAY3[there.weekday()]} in {n}" + (", early or late there" if odd else ""))))
        lines += [(w, f"{kz.there(w, home):%H:%M} ** {s}") for w, s in marks if kz.there(w, home).date() == d]
        for z, n in [(home, hname)] + sorted({(x[0], x[1]) for x in away if x[2] < kz.instant(d + DAY, 0, home) and x[3] > kz.instant(d, 0, home)}, key=lambda x: x[1]):
            s = kz.shift(d, z)
            if s:
                lines.append((kz.instant(d, 0, home), f"the clocks go {'forward' if s > 0 else 'back'} {wr.hm(abs(s))} in {n} this day"))
        noon = place(kz.instant(d, 12 * 60, home))
        print(f"\n{wr.day(d)}" + ("" if noon[1] == hname else f", {noon[1]}: {_gap(kz.instant(d, 12 * 60, home), noon[0], home)} at midday"))
        for _w, s in sorted(lines):
            print("  " + s)
        if not lines:
            print("  nothing timed")
    print("\nThe calendar's times are read as this computer's. Kit goes by the hours you gave for the trip, not by a ticket.")
    if wr.short():
        print(wr.short())
    return 0
