"""kit_day_more: small additions about your day and your messages (1.9.7). Each is one subcommand of a command that already exists;
the working is here, so the commands only read their words and print.

  kit-meetload back [DAY]            a day with no margin left: the two meetings that would give back the most, and a message for each
  kit-meetload evening ...           an evening you've set aside, held: what lands on it is offered another time
  kit-meetload routine OLD NEW       the next eight dates when a weekly rule changes, with holidays and the ones you'd moved
  kit-meetload waitlist ...          when an appointment is cancelled, who's waiting for an earlier one
  kit-meetprep where                 a meeting whose room, link, or dial-in changed since Kit first saw it, with the old one struck out
  kit-meetprep aim ...               the one answer you're going for in a meeting, whether you got it, and the meetings that keep
                                     ending without one
  kit-meetprep twice                 someone you'll see twice in a week: both meetings and the topics, so one can shrink or go
  kit-awaiting agenda [NAME]         what's waiting on each person, as a short agenda
  kit-dates use NAME early|late|done|right
                                     was the reminder any use, and a better lead time after a few
  kit-touch hears NAME [KIND [HOW]]  how each person likes to hear scheduling, urgent news, and reviews
  kit-timeoff handed ...             meetings handed to a stand-in who hasn't said yes
  kit-threads no ...                 what you said no to, and what you told them when it comes back in new words
  kit-errands carry [--date DAY]     what to carry tomorrow: the day's things, what's on loan, and what an event asks for

Everything is a draft or a list: nothing is sent, moved, or declined. Records are small files in Kit's folder. Standard library only.
"""
import datetime as dt
import re
import sys

import kit_calread
import kit_daily as kd
import kit_desk as desk
import kit_recur

DAY3 = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WD = {"mon": "MO", "tue": "TU", "wed": "WE", "thu": "TH", "fri": "FR", "sat": "SA", "sun": "SU"}
MUST = re.compile(r"(?i)\b(?:doctor|dr\.?|dentist|hospital|clinic|appointment|surgery|interview|court|hearing|closing|flight|funeral|wedding|exam|"
                  r"school|pick[- ]?up|drop[- ]?off|deadline|go[- ]live|cutover|review board|board meeting)\b")


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50] or "item"


def _day(d):
    return f"{DAY3[d.weekday()]} {kd.fmt(d)}"


def _clock(text, what="a time"):
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", (text or "").strip().lower())
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        raise desk.Fail(f"{what} is a time of day, like 18:00 or 6pm: not {text!r}")
    h = int(m.group(1)) % 12 + (12 if m.group(3) == "pm" else 0) if m.group(3) else int(m.group(1))
    return dt.time(h, int(m.group(2) or 0))


def _merged(spans):
    out = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def _free(a, b, busy, minutes):
    """The first time between A and B with MINUTES clear of the busy spans, or None."""
    at = a
    for s, e in _merged([(max(s, a), min(e, b)) for s, e in busy if e > a and s < b]):
        if (s - at).total_seconds() >= minutes * 60:
            return at
        at = max(at, e)
    return at if (b - at).total_seconds() >= minutes * 60 else None


# ------------------------------------------------------------------ two hours back (o12)
def cmd_back(ml, argv):
    js, ics, hours = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.opt(argv, "--hours", "9-17")
    margin, write = desk.number(desk.opt(argv, "--margin", "60"), "--margin", 0, 600, True), desk.flag(argv, "--write")
    day = desk.day_of(argv.pop(0)) if argv else kd.today()
    desk.done(argv, "kit-meetload back [DAY] [--hours 9-17] [--margin 60] [--write]")
    m = re.fullmatch(r"(\d{1,2})(?::(\d\d))?-(\d{1,2})(?::(\d\d))?", hours)
    if not m or not int(m.group(1)) < int(m.group(3)) <= 24:
        raise desk.Fail("--hours is your working day, like 9-17 or 8:30-17:00")
    a = dt.datetime.combine(day, dt.time(int(m.group(1)), int(m.group(2) or 0)))
    b = dt.datetime.combine(day, dt.time(0)) + dt.timedelta(hours=int(m.group(3)), minutes=int(m.group(4) or 0))
    nxt = day + dt.timedelta(days=3 if day.weekday() == 4 else 1)
    raw = kit_calread.read(day, nxt + dt.timedelta(days=1), js, ics)
    evs = ml.travel_events(raw, a, b)
    busy = _merged([(max(e["s"], a), min(e["e"], b)) for e in evs])
    left = int((b - a).total_seconds() // 60 - sum((e - s).total_seconds() for s, e in busy) // 60)
    if left >= margin:
        print(f"{_day(day)}: {ml.hm(left)} of the working day is still clear, so nothing needs to move.")
        return 0
    could = sorted((e for e in evs if not MUST.search(e["title"])), key=lambda e: e["s"] - e["e"])[:2]
    print(f"{_day(day)}: {ml.hm(max(left, 0))} clear between {a:%H:%M} and {b:%H:%M}, under the {ml.hm(margin)} you want." if left > 0 else
          f"{_day(day)}: no time clear between {a:%H:%M} and {b:%H:%M}.")
    if not could:
        print("Every meeting that day is one you can't move (other dates depend on it). Nothing is proposed.")
        return 1
    na, nb = dt.datetime.combine(nxt, a.time()), dt.datetime.combine(nxt, dt.time(0)) + (b - dt.datetime.combine(day, dt.time(0)))
    there = [(e["s"], e["e"]) for e in ml.travel_events(raw, na, nb)]
    for e in could:
        mins = int((e["e"] - e["s"]).total_seconds() // 60)
        slot = _free(na, nb, there, mins)
        offer = f"{DAY3[nxt.weekday()]} at {slot:%H:%M}" if slot else "later this week"
        text = (f"Could we move \"{e['title']}\" from {DAY3[day.weekday()]} {e['s']:%H:%M}? That day has no room left on my side. "
                f"I could do {offer} instead, or another time that suits you.")
        print(f"\n{e['s']:%H:%M} {e['title']}: moving it gives back {ml.hm(mins)}.")
        print(f"  To say: {text}")
        if slot:
            there.append((slot, slot + dt.timedelta(minutes=mins)))
        if write:
            print("  Draft: " + str(desk.draft(f"move-{day.isoformat()}-{_slug(e['title'])}", f"Subject: Moving {e['title']}\n\n{text}\n")))
    print(f"\nTogether: {ml.hm(sum(int((e['e'] - e['s']).total_seconds() // 60) for e in could))} back. Kit moves nothing and sends nothing.")
    return 1


# ------------------------------------------------------------------ a quiet evening, kept (o14)
EVENINGS = "evenings.json"


def cmd_evening(ml, argv):
    path = desk.kit() / EVENINGS
    if argv[:1] == ["add"]:
        frm, note = desk.opt(argv, "--from", "18:00"), desk.opt(argv, "--note", "")
        if len(argv) != 2:
            raise desk.Fail("kit-meetload evening add DAY [--from 18:00] [--note TEXT]")
        day, t = desk.day_of(argv[1]), _clock(frm, "--from")
        d = desk.load(path, "kit-meetload", {"rows": []}, write=True)
        d["rows"] = [r for r in d["rows"] if r["day"] != day.isoformat()] + [{"day": day.isoformat(), "from": f"{t:%H:%M}", "note": note[:120]}]
        d["rows"].sort(key=lambda r: r["day"])
        desk.save(path, d, "kit-meetload")
        print(f"Kept: the evening of {_day(day)}, from {t:%H:%M}.")
        return 0
    if argv[:1] == ["remove"]:
        if len(argv) != 2:
            raise desk.Fail("kit-meetload evening remove DAY")
        day = desk.day_of(argv[1], past=True)
        d = desk.load(path, "kit-meetload", {"rows": []}, write=True)
        had = len(d["rows"])
        d["rows"] = [r for r in d["rows"] if r["day"] != day.isoformat()]
        desk.save(path, d, "kit-meetload")
        print(f"The evening of {_day(day)} is no longer kept." if len(d["rows"]) < had else f"The evening of {_day(day)} wasn't kept.")
        return 0
    js, ics, days = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.number(desk.opt(argv, "--days", "30"), "--days", 1, 120, True)
    desk.done(argv, "kit-meetload evening [--days 30] | evening add DAY [--from 18:00] [--note TEXT] | evening remove DAY")
    t = kd.today()
    rows = [r for r in desk.load(path, "kit-meetload", {"rows": []})["rows"] if t.isoformat() <= r["day"] <= (t + dt.timedelta(days=int(days))).isoformat()]
    if not rows:
        print("No evening is set aside in that time. kit-meetload evening add fri keeps one.")
        return 0
    raw = kit_calread.read(t, t + dt.timedelta(days=int(days) + 15), js, ics)
    kept, landed = {r["day"] for r in rows}, 0

    def after(day, frm):
        a = dt.datetime.combine(day, _clock(frm))
        return ml.travel_events(raw, a, dt.datetime.combine(day, dt.time(23, 59)))
    for r in rows:
        day = dt.date.fromisoformat(r["day"])
        on = after(day, r["from"])
        print(f"{_day(day)}, from {r['from']}" + (f" ({r['note']})" if r["note"] else "") + (": clear." if not on else f": {desk.plural(len(on), 'thing')} landed on it."))
        if not on:
            continue
        landed += len(on)
        other = []
        for i in range(1, 15):
            alt = day + dt.timedelta(days=i)
            if alt.isoformat() not in kept and not after(alt, r["from"]):
                other.append(alt)
            if len(other) == 2:
                break
        offer = " or ".join(f"{DAY3[x.weekday()]} {x.day}-{kd.MONTHS[x.month - 1]}" for x in other) or "another evening"
        for e in on:
            print(f"  {e['s']:%H:%M} {e['title']}. To say: I've set that evening aside. Could we do {offer} instead?")
    print("Kit declines nothing and moves nothing." if landed else "Every kept evening is still yours.")
    return 1 if landed else 0


# ------------------------------------------------------------------ try a change to a routine (o35)
def holidays(year):
    """US federal holidays, by the day each is observed on a calendar."""
    def nth(month, weekday, n):
        d = dt.date(year, month, 1)
        d += dt.timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
        return d

    def last(month, weekday):
        d = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
        return d - dt.timedelta(days=(d.weekday() - weekday) % 7)
    return {dt.date(year, 1, 1): "New Year's Day", nth(1, 0, 3): "Martin Luther King Jr. Day", nth(2, 0, 3): "Presidents' Day", last(5, 0): "Memorial Day",
            dt.date(year, 6, 19): "Juneteenth", dt.date(year, 7, 4): "Independence Day", nth(9, 0, 1): "Labor Day", nth(10, 0, 2): "Columbus Day",
            dt.date(year, 11, 11): "Veterans Day", nth(11, 3, 4): "Thanksgiving", dt.date(year, 12, 25): "Christmas Day"}


def weekly(text):
    """An RRULE for "every tue", "tue and thu", or "every 2 weeks on wed"; Fail for anything else."""
    low = (text or "").lower()
    days = [WD[w[:3]] for w in re.findall(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b", low)]
    every = re.search(r"every\s+(\d+|other|second)\s+weeks?|every\s+(other|second)\b", low)
    n = 1 if not every else 2 if (every.group(1) or every.group(2)) in ("other", "second") else int(every.group(1))
    if not days or n < 1 or n > 12:
        raise desk.Fail(f"a weekly rule names its days, like \"every tue\" or \"every 2 weeks on wed and fri\": not {text!r}")
    return f"FREQ=WEEKLY;INTERVAL={n};BYDAY={','.join(dict.fromkeys(days))}"


def _next(rule, start, count):
    got = kit_recur.dates(kit_recur.parse(rule), start, start + dt.timedelta(days=7 * 14 * int(kit_recur.parse(rule).get("INTERVAL", "1")) + 14)) or []
    return [d for d in got if d >= start][:count]


def cmd_routine(_ml, argv):
    frm, moved, own = desk.opt(argv, "--from"), desk.opt(argv, "--moved", ""), desk.opt(argv, "--holidays", "")
    if len(argv) != 2:
        raise desk.Fail('kit-meetload routine "every tue" "every wed" [--from DAY] [--moved DAY,DAY] [--holidays DAY,DAY]')
    old, new = weekly(argv[0]), weekly(argv[1])
    start = desk.day_of(frm) if frm else kd.today()
    off = {}
    for y in (start.year, start.year + 1):
        off.update(holidays(y))
    off.update({desk.day_of(x.strip()): "a day you named" for x in own.split(",") if x.strip()})
    gone = sorted(desk.day_of(x.strip()) for x in moved.split(",") if x.strip())
    dates = _next(new, start, 8)
    was = _next(old, start, 40)
    print(f"From {_day(start)}, {argv[1]} instead of {argv[0]}. The next eight:")
    clash = 0
    for d in dates:
        why = off.get(d, "")
        clash += bool(why)
        print(f"  {_day(d)}" + (f": {why}; it would need another day" if why else ""))
    for g in gone:
        week = [d for d in dates if d - dt.timedelta(days=d.weekday()) == g - dt.timedelta(days=g.weekday())]
        print(f"  You'd moved {_day(g)}" + ("" if g in was else " (not a day of the old rule)") + (f": that week's is now {_day(week[0])}, so the move may not be needed." if week else ": no date of the new rule falls in that week."))
    print(f"{desk.plural(clash, 'date')} of the eight fall on a holiday." if clash else "None of the eight falls on a holiday.")
    return 0


# ------------------------------------------------------------------ someone who'd take the slot (o37)
WAITING = "waitlist.json"


def cmd_waitlist(_ml, argv):
    path = desk.kit() / WAITING
    usage = 'kit-meetload waitlist | waitlist add NAME [--has DAY] [--note TEXT] | waitlist free DAY [TIME] | waitlist remove NAME'
    if argv[:1] == ["add"]:
        has, note = desk.opt(argv, "--has"), desk.opt(argv, "--note", "")
        name = " ".join(argv[1:]).strip()
        if not name:
            raise desk.Fail(usage)
        desk.no_secret(note)
        d = desk.load(path, "kit-meetload", {"rows": []}, write=True)
        d["rows"] = [r for r in d["rows"] if r["name"].lower() != name.lower()]
        d["rows"].append({"id": desk.new_id(d), "name": name[:60], "has": desk.day_of(has).isoformat() if has else "", "note": note[:120], "added": kd.today().isoformat()})
        desk.save(path, d, "kit-meetload")
        print(f"On the list: {name}" + (f", who has {_day(dt.date.fromisoformat(d['rows'][-1]['has']))} now" if has else "") + ".")
        return 0
    if argv[:1] == ["remove"]:
        d = desk.load(path, "kit-meetload", {"rows": []}, write=True)
        r = desk.find(d["rows"], " ".join(argv[1:]), "person on the list")
        desk.drop(d, r)
        desk.save(path, d, "kit-meetload")
        print(f"Off the list: {r['name']}.")
        return 0
    rows = desk.load(path, "kit-meetload", {"rows": []})["rows"]
    if argv[:1] == ["free"]:
        if len(argv) not in (2, 3):
            raise desk.Fail(usage)
        day = desk.day_of(argv[1])
        at = f" at {_clock(argv[2]):%H:%M}" if len(argv) == 3 else ""
        fit = sorted((r for r in rows if not r["has"] or r["has"] > day.isoformat()), key=lambda r: (r["added"], r["id"]))
        if not fit:
            print(f"Nobody on the list is waiting for a time before {_day(day)}.")
            return 0
        print(f"{_day(day)}{at} is open. Waiting for an earlier time, the longest first:")
        for n, r in enumerate(fit, 1):
            print(f"  {n}. {r['name']}: " + (f"has {_day(dt.date.fromisoformat(r['has']))}" if r["has"] else "has no time yet") + f", asked {kd.fmt(dt.date.fromisoformat(r['added']))}" + (f" ({r['note']})" if r["note"] else ""))
        print(f"To say: A time has opened on {_day(day)}{at}. Would you like it? Kit offers it to nobody: that's yours to do.")
        return 0
    desk.done(argv, usage)
    if not rows:
        print("Nobody is waiting for an earlier time. kit-meetload waitlist add NAME --has DAY puts someone on the list.")
        return 0
    for r in sorted(rows, key=lambda r: (r["added"], r["id"])):
        print(f"{r['name']}: " + (f"has {_day(dt.date.fromisoformat(r['has']))}" if r["has"] else "no time yet") + f", asked {kd.fmt(dt.date.fromisoformat(r['added']))}" + (f" ({r['note']})" if r["note"] else ""))
    return 0


# ------------------------------------------------------------------ where the meeting really is (o13)
PLACES = ".install/state/meeting-places.json"
LINK = re.compile(r"https?://[^\s<>\"')\]]*(?:zoom\.us|teams\.microsoft\.com|teams\.live\.com|meet\.google\.com|webex\.com|gotomeeting\.com|whereby\.com)[^\s<>\"')\]]*", re.I)
DIAL = re.compile(r"(?i)(?:dial[- ]?in|call[- ]?in|phone)[^\n\d+]{0,20}(\+?\d[\d ().-]{7,}\d)")


def place_of(ev):
    """Where a meeting is, as one line: its room, its link, and its dial-in number."""
    notes = " ".join(str(ev.get(k) or "") for k in ("notes", "body", "description"))
    room = " ".join(str(ev.get("location") or "").split())
    link = LINK.search(room) or LINK.search(str(ev.get("url") or ev.get("join_url") or ev.get("online_meeting_url") or "")) or LINK.search(notes)
    dial = DIAL.search(room) or DIAL.search(notes)
    bits = [LINK.sub("", room).strip(" ;,|")] + ([link.group(0).rstrip(".,;")] if link else []) + (["dial " + " ".join(dial.group(1).split())] if dial else [])
    return "; ".join(b for b in bits if b)


def cmd_where(argv):
    import kit_read
    import kit_save
    js, ics, brief = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.flag(argv, "--brief")
    within = desk.opt(argv, "--within")
    desk.done(argv, "kit-meetprep where [--within MINUTES] [--brief] [--json FILE | --ics FILE]")
    now, t = kd.now(), kd.today()
    raw = kit_calread.read(t, t + dt.timedelta(days=2), js, ics)
    path = desk.kit() / PLACES
    seen = kit_read.data(path, {}, what="so a changed room can't be told from a new one until it's seen again", kit=desk.kit())
    out, keep = [], {}
    for ev in raw:
        if ev.get("all_day") or str(ev.get("my_response") or "").lower().startswith("declin"):
            continue
        try:
            start = dt.datetime.fromisoformat(str(ev.get("start"))[:19])
        except ValueError:
            continue
        key = str(ev.get("id") or "") or f"{(ev.get('title') or ev.get('subject') or '').lower()}|{start.isoformat()}"
        place, was = place_of(ev), seen.get(key) or {}
        first = was.get("first", place)
        keep[key] = {"first": first, "now": place, "start": start.isoformat()}
        if start < now or within and (start - now).total_seconds() > desk.number(within, "--within", 1, 2880, True) * 60:
            continue
        if place != first and (place or first):
            out.append((start, (ev.get("title") or ev.get("subject") or "(no title)").strip(), place, first))
    kit_read.keep(path, desk.kit())
    kit_save.as_json(path, {k: v for k, v in keep.items() if v["start"] >= (now - dt.timedelta(days=1)).isoformat()}, 0o600)
    if not out:
        if not brief:
            print("No meeting in the next two days has moved since Kit first saw it.")
        return 0
    if brief:
        print("A meeting that moved")
    for start, title, place, first in sorted(out):
        day = "" if start.date() == t else f"{DAY3[start.weekday()]} "
        print(f"- {day}{start:%H:%M} {title}: now {place or 'no place given'} (was ~~{first or 'no place given'}~~)")
    return 1


# ------------------------------------------------------------------ the one thing you need from this meeting (n1)
AIMS = "meeting-aims.json"


def cmd_aim(argv):
    path = desk.kit() / AIMS
    usage = 'kit-meetprep aim "MEETING" "THE ANSWER YOU\'RE GOING FOR" [--on DAY] | aim got "MEETING" yes|no | aim'
    if argv[:1] == ["got"]:
        if len(argv) != 3 or argv[2].lower() not in ("yes", "no"):
            raise desk.Fail(usage)
        d = desk.load(path, "kit-meetprep", {"rows": []}, write=True)
        open_ = [r for r in d["rows"] if not r["got"] and r["day"] <= kd.today().isoformat()]
        r = desk.find(sorted(open_, key=lambda r: r["day"], reverse=True)[:40], argv[1], "meeting with an answer still to mark", "meeting")
        r["got"] = argv[2].lower()
        desk.save(path, d, "kit-meetprep")
        print(f"{r['meeting']}, {kd.fmt(dt.date.fromisoformat(r['day']))}: " + ("you got it." if r["got"] == "yes" else f"it ended without: {r['aim']}"))
        return 0
    on = desk.opt(argv, "--on")
    if len(argv) == 2:
        day = desk.day_of(on) if on else kd.today()
        desk.no_secret(argv[1])
        d = desk.load(path, "kit-meetprep", {"rows": []}, write=True)
        d["rows"] = [r for r in d["rows"] if (r["meeting"].lower(), r["day"]) != (argv[0].lower(), day.isoformat())]
        d["rows"].append({"id": desk.new_id(d), "meeting": " ".join(argv[0].split())[:120], "day": day.isoformat(), "aim": " ".join(argv[1].split())[:200], "got": ""})
        desk.save(path, d, "kit-meetprep")
        print(f"{d['rows'][-1]['meeting']}, {_day(day)}: you're going for: {d['rows'][-1]['aim']}")
        return 0
    desk.done(argv, usage)
    rows, t = desk.load(path, "kit-meetprep", {"rows": []})["rows"], kd.today().isoformat()
    ahead = [r for r in rows if not r["got"] and r["day"] >= t]
    asked = [r for r in rows if not r["got"] and r["day"] < t]
    for r in sorted(ahead, key=lambda r: r["day"]):
        print(f"{_day(dt.date.fromisoformat(r['day']))}, {r['meeting']}: going for: {r['aim']}")
    for r in sorted(asked, key=lambda r: r["day"]):
        print(f"Did you get it? {r['meeting']}, {kd.fmt(dt.date.fromisoformat(r['day']))}: {r['aim']}   (kit-meetprep aim got \"{r['meeting']}\" yes|no)")
    by = {}
    for r in sorted(rows, key=lambda r: r["day"]):
        if r["got"]:
            by.setdefault(r["meeting"].lower(), []).append(r)
    stuck = [(v[-1]["meeting"], len(v)) for v in by.values() if len(v) >= 2 and all(x["got"] == "no" for x in v[-2:])]
    for name, times in stuck:
        last = [x for x in by[name.lower()] if x["got"] == "no"]
        print(f"Keeps ending without one: {name} ({len(last)} of its last {times}). The last time you were going for: {last[-1]['aim']}")
    if not (ahead or asked or stuck):
        print('Nothing written down yet. Before a meeting: kit-meetprep aim "MEETING" "the single answer you\'re going for".')
    return 1 if asked or stuck else 0


# ------------------------------------------------------------------ two meetings with the same person (n7)
WITH = re.compile(r"(?:\b(?:1:1|1-1|one[- ]on[- ]one|sync|catch[- ]?up|check[- ]?in|coffee|lunch|call|meeting)\b[\s:,-]*(?:with\s+)?|\bwith\s+)([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)")


def _people(ev, me):
    got = []
    for a in ev.get("attendees") if isinstance(ev.get("attendees"), list) else []:
        name = (a.get("name") or a.get("email") or "") if isinstance(a, dict) else str(a)
        name = re.sub(r"<.*?>", "", name).split("@")[0].replace(".", " ").strip().title() if "@" in name and " " not in name.split("@")[0] else re.sub(r"<.*?>", "", name).strip()
        if name and name.lower() != me.lower() and name.split()[0].lower() != me.split()[0].lower():
            got.append(name)
    if not got:
        m = WITH.search(ev.get("title") or ev.get("subject") or "")
        if m and m.group(1).split()[0].lower() != me.split()[0].lower():
            got.append(m.group(1))
    return got if len(got) <= 2 else []       # a room of people isn't a meeting with one of them


def cmd_twice(argv):
    js, ics, days = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.number(desk.opt(argv, "--days", "7"), "--days", 2, 31, True)
    desk.done(argv, "kit-meetprep twice [--days 7] [--json FILE | --ics FILE]")
    t = kd.today()
    raw = kit_calread.read(t, t + dt.timedelta(days=int(days)), js, ics)
    lines = kd.queue_lines()
    me = kd.owner_section(lines) or "you"
    by = {}
    for ev in raw:
        if ev.get("all_day") or str(ev.get("my_response") or "").lower().startswith("declin"):
            continue
        try:
            s, e = dt.datetime.fromisoformat(str(ev.get("start"))[:19]), dt.datetime.fromisoformat(str(ev.get("end") or ev.get("start"))[:19])
        except ValueError:
            continue
        for who in _people(ev, me):
            by.setdefault(who.split()[0].lower(), [who.split()[0], []])[1].append((s, e, (ev.get("title") or ev.get("subject") or "(no title)").strip()))
    twice = {k: v for k, v in by.items() if len({x[0] for x in v[1]}) >= 2}
    if not twice:
        print(f"Nobody is down for two small meetings with you in the next {int(days)} days.")
        return 0
    open_items = [it for sec in kd.sections(lines) if sec not in ("Done", "Someday") for it in kd.items(lines, sec) if not it["done"]]
    for key, (name, evs) in sorted(twice.items()):
        evs = sorted(set(evs))
        total = sum(int((e - s).total_seconds() // 60) for s, e, _t in evs)
        print(f"{name}: {len(evs)} meetings, {total} minutes in all.")
        for s, e, title in evs:
            print(f"  {DAY3[s.weekday()]} {s:%d-%b %H:%M} {title} ({int((e - s).total_seconds() // 60)} min)")
        topics = [it["title"] for it in open_items if re.search(rf"(?i)\b{re.escape(name)}\b", it["line"])][:6]
        print("  Topics that name them: " + ("; ".join(kd.clip(x, 70) for x in topics) if topics else "none on your list") + ".")
        print("  One agenda could cover both: the shorter meeting could shrink or go.")
    return 1


# ------------------------------------------------------------------ decisions by who can unblock them (o15)
WAITS = re.compile(r"(?i)\b(?:waiting (?:on|for)|blocked (?:on|by)|needs? (?:an? )?(?:decision|answer|sign-?off|approval|reply|review) from)\s+(?:the\s+)?"
                   r"(?P<who>[^,;:()\n]+?)(?=\s+(?:since|for|to|about|until|before|by|on)\b|\s*[,;:()]|\s*$)")
SINCE = re.compile(r"(?i)\bsince\s+(\d{1,2}-[A-Z][a-z]{2}-\d{4}|\d{4}-\d{2}-\d{2})")
ADDED = re.compile(r"\badded\s+(\d{1,2}-[A-Z][a-z]{2}-\d{4})")


def waiting_on(lines, today):
    """{who (lower case): [the name as written, [(days waited or None, since or None, title, section)]]} from the open items."""
    by = {}
    for sec in kd.sections(lines):
        if sec in ("Done", "Someday"):
            continue
        for it in kd.items(lines, sec):
            m = None if it["done"] else WAITS.search(it["line"].replace("**", ""))
            if not m:
                continue
            who = " ".join(m.group("who").split())[:60]
            d = SINCE.search(it["line"]) or ADDED.search(it["line"])
            since = kd.parse_date(d.group(1)) if d else None
            title = it["title"] if not it["sub"] else f"{it['parent']}: {it['title']}"
            by.setdefault(who.lower(), [who, []])[1].append(((today - since).days if since else None, since, WAITS.sub("", title).strip(" :,-") or title, sec))
    return by


def cmd_agenda(argv):
    js = desk.flag(argv, "--json")
    desk.done([a for a in argv if a.startswith("--")], "kit-awaiting agenda [NAME] [--json]")
    name = " ".join(argv).strip().lower()
    by = waiting_on(kd.queue_lines(), kd.today())
    if name:
        hit = [k for k in by if k == name] or [k for k in by if any(w.startswith(name) for w in k.split())]
        if len(hit) != 1:
            raise desk.Fail((f"nothing on your list is waiting on {name!r}" if not hit else f"more than one fits {name!r}: " + ", ".join(by[k][0] for k in hit))
                            + ("" if not by else ". Waiting on: " + ", ".join(sorted(v[0] for v in by.values()))))
        by = {hit[0]: by[hit[0]]}
    rows = sorted(by.values(), key=lambda v: (-max([x[0] or 0 for x in v[1]]), v[0].lower()))
    if js:
        import json
        print(json.dumps([{"who": who, "items": [{"what": t, "since": s.isoformat() if s else None, "days": d, "section": sec} for d, s, t, sec in its]} for who, its in rows], indent=1))
        return 0
    if not rows:
        print('Nothing on your list says who it\'s waiting on. An item that reads "waiting on NAME since DATE" shows up here.')
        return 0
    for who, its in rows:
        its = sorted(its, key=lambda x: -(x[0] or 0))
        oldest = its[0][0]
        print(f"{who} ({len(its)} waiting" + (f"; the oldest {oldest} day{'s' if oldest != 1 else ''}" if oldest else "") + ")")
        for n, (days, since, title, _sec) in enumerate(its, 1):
            print(f"  {n}. {kd.clip(title, 90)}" + (f" ({days} day{'s' if days != 1 else ''}, since {kd.fmt(since)})" if since else ""))
    total = sum(len(v[1]) for v in rows)
    if not name:
        print(f"{total} thing{'s' if total != 1 else ''} waiting on {len(rows)} {'person' if len(rows) == 1 else 'people'}. One person's agenda: kit-awaiting agenda NAME")
    return 0


# ------------------------------------------------------------------ was the reminder any use? (o34)
VERDICTS = {"early": "too early", "late": "too late", "done": "done already", "right": "about right"}


def dates_use(item, verdict, year, default_lead):
    """Notes the verdict on the item; after three, two alike among the last three move its lead time. What to say."""
    if verdict not in VERDICTS:
        raise ValueError("kit-dates use NAME early|late|done|right")
    lead = int(item.get("lead_days", default_lead))
    log = [u for u in item.get("use", []) if u.get("year") != year] + [{"year": year, "was": verdict, "lead": lead}]
    item["use"] = log[-8:]
    said = f"{item['name']}: the reminder {lead} day{'s' if lead != 1 else ''} ahead was {VERDICTS[verdict]}."
    last = [u["was"] for u in item["use"][-3:]]
    if len(item["use"]) < 3:
        return said + f" Noted ({len(item['use'])} of the 3 it takes to change the lead time)."
    for was, step, word in (("early", -1, "later"), ("late", 1, "earlier")):
        if last.count(was) >= 2:
            new = max(1, min(60, lead + step * max(2, round(lead * 0.3))))
            if new != lead:
                item["lead_days"] = new
                item["use"] = []                            # a fresh count for the new lead time
                return said + f" {last.count(was)} of your last 3 said {VERDICTS[was]}, so the next one comes {word}: {new} day{'s' if new != 1 else ''} ahead."
    if last.count("done") >= 2:
        return said + " 2 of your last 3 were done before it came: this one may not need a reminder."
    return said + " The lead time stays as it is."


# ------------------------------------------------------------------ how each person likes to hear (o41)
HEARS = ("scheduling", "urgent", "review")
HEAR_WORDS = {"schedule": "scheduling", "scheduling": "scheduling", "urgent": "urgent", "news": "urgent", "review": "review", "reviews": "review"}


def cmd_hears(argv, load, save, find):
    clear = desk.flag(argv, "--clear")
    usage = 'kit-touch hears [NAME [scheduling|urgent|review ["HOW"]]] [--clear]'
    if len(argv) > 3:
        raise desk.Fail(usage)
    d = load()
    kept = d.get("hears", {})
    if not argv:
        desk.done(argv, usage)
        for key in sorted(kept):
            print(f"{kept[key]['name']}: " + "; ".join(f"{k} by {kept[key][k]}" for k in HEARS if kept[key].get(k)))
        if not kept:
            print('Nobody yet: kit-touch hears NAME urgent "a call"')
        return 0
    p = find(d, argv[0], False)
    name = p["name"] if p else " ".join(argv[0].split())[:60]
    key = re.sub(r"[^a-z0-9 ]+", "", name.lower()).strip()
    if not key:
        raise desk.Fail(usage)
    row = kept.get(key) or {"name": name}
    if len(argv) == 1:
        if clear:
            d.setdefault("hears", {}).pop(key, None)
            save(d)
            print(f"{name}: nothing kept about how they like to hear things now.")
            return 0
        got = [f"  {k}: {row[k]}" for k in HEARS if row.get(k)]
        print(name + (":" if got else ": nothing kept yet") + ("" if got else f' (kit-touch hears "{name}" urgent "a call")'))
        print("\n".join(got) if got else "", end="\n" if got else "")
        if p and p.get("how"):
            print(f"  otherwise: {p['how']}")
        return 0
    kind = HEAR_WORDS.get(argv[1].lower())
    if not kind:
        raise desk.Fail(f"the kinds are scheduling, urgent, and review, not {argv[1]!r}")
    if len(argv) == 2 and not clear:                       # the one line a draft needs
        how = row.get(kind) or (p or {}).get("how") or ""
        print(f"{name}, {kind}: {how}" if how else f"{name}, {kind}: nothing kept; use what you'd use for anyone")
        return 0
    if clear:
        row.pop(kind, None)
    else:
        desk.no_secret(argv[2])
        row[kind] = " ".join(argv[2].split())[:60]
    d.setdefault("hears", {})[key] = row
    if not any(row.get(k) for k in HEARS):
        d["hears"].pop(key)
    save(d)
    print(f"{name}, {kind}: " + (row.get(kind) or "cleared"))
    return 0


# ------------------------------------------------------------------ a stand-in who hasn't said yes (o42)
STANDINS = "stand-ins.json"


def cmd_handed(argv):
    path = desk.kit() / STANDINS
    usage = 'kit-timeoff handed "MEETING" "WHO" [--on DAY] | handed N yes|no | handed N drop | handed [--brief]'
    brief, on = desk.flag(argv, "--brief"), desk.opt(argv, "--on")
    t = kd.today()
    if len(argv) == 2 and argv[0].isdigit():
        d = desk.load(path, "kit-timeoff", {"rows": []}, write=True)
        r = next((x for x in d["rows"] if x["id"] == int(argv[0])), None)
        if r is None or argv[1].lower() not in ("yes", "no", "drop"):
            raise desk.Fail(usage if r is not None else f"no {argv[0]} on the list (kit-timeoff handed)")
        if argv[1].lower() == "drop":
            desk.drop(d, r)
        else:
            r["said"], r["said_on"] = argv[1].lower(), t.isoformat()
        desk.save(path, d, "kit-timeoff")
        print(f"{r['meeting']}, {_day(dt.date.fromisoformat(r['day']))}: " + {"yes": f"{r['who']} has it.", "no": f"{r['who']} can't: it needs someone else, or to move.", "drop": "off the list."}[argv[1].lower()])
        return 0
    if len(argv) == 2:
        day = desk.day_of(on) if on else None
        if day is None:
            raise desk.Fail("which day is the meeting? --on DAY")
        desk.no_secret(*argv)
        d = desk.load(path, "kit-timeoff", {"rows": []}, write=True)
        r = {"id": desk.new_id(d), "meeting": " ".join(argv[0].split())[:120], "who": " ".join(argv[1].split())[:60], "day": day.isoformat(), "asked": t.isoformat(), "said": "", "said_on": ""}
        d["rows"].append(r)
        desk.save(path, d, "kit-timeoff")
        print(f"{r['id']}. {r['meeting']}, {_day(day)}: handed to {r['who']}, who hasn't said yes yet. (kit-timeoff handed {r['id']} yes)")
        return 0
    desk.done(argv, usage)
    rows = [r for r in desk.load(path, "kit-timeoff", {"rows": []})["rows"] if r["day"] >= t.isoformat()]
    open_ = sorted((r for r in rows if r["said"] != "yes"), key=lambda r: r["day"])
    if brief:
        if open_:
            first = dt.date.fromisoformat(open_[0]["day"])
            print("A stand-in who hasn't said yes")
            print(f"- {len(open_)} meeting{'s' if len(open_) != 1 else ''} you handed to someone {'has' if len(open_) == 1 else 'have'} no yes yet, the first {_day(first)}: kit-timeoff handed")
        return 0
    for r in open_:
        left = (dt.date.fromisoformat(r["day"]) - t).days
        word = "said no" if r["said"] == "no" else "hasn't said yes"
        print(f"{r['id']}. {_day(dt.date.fromisoformat(r['day']))} {r['meeting']}: {r['who']} {word} ({'today' if left == 0 else f'in {left} day' + ('s' if left != 1 else '')}; asked {kd.fmt(dt.date.fromisoformat(r['asked']))})")
    yes = len(rows) - len(open_)
    print((f"{len(open_)} without a yes" if open_ else "Every meeting you handed on has a yes") + (f"; {yes} confirmed." if yes else "."))
    return 1 if open_ else 0


# ------------------------------------------------------------------ what you said no to (n2)
DECLINED = "threads/declined.json"


def no_like(rows, text):
    """The requests you declined that TEXT looks like, the closest first: by the words they share, however it's put this time."""
    import kit_promises
    w, out = kit_promises.words(text), []
    for r in rows:
        rw = kit_promises.words(r["what"])
        both = w & rw
        if len(both) >= 2 and len(both) / max(1, min(len(w), len(rw))) >= .5:
            out.append((len(both) / max(1, len(w | rw)), r))
    return [r for _score, r in sorted(out, key=lambda x: (-x[0], x[1]["on"]))]


def said_no_before(text):
    """Lines to print when a request looks like one you declined; [] when it doesn't, or nothing is kept."""
    path = desk.kit() / DECLINED
    if not path.exists():
        return []
    return [f"You said no to something like this on {kd.fmt(dt.date.fromisoformat(r['on']))}" + (f" (to {r['to']})" if r["to"] else "") + f": {r['what']}. You told them: {r['why']}"
            for r in no_like(desk.load(path, "kit-threads", {"rows": []})["rows"], text)[:3]]


def cmd_no(argv):
    path = desk.kit() / DECLINED
    usage = 'kit-threads no "THE REQUEST" --why "THE REASON YOU GAVE" [--to WHO] [--on DAY] | no like "IT, IN NEW WORDS" | no N drop | no'
    if argv[:1] == ["like"]:
        text = " ".join(argv[1:]).strip()
        if not text:
            raise desk.Fail(usage)
        got = said_no_before(text)
        print("\n".join(got) if got else "Nothing you've declined looks like that.")
        return 1 if got else 0
    if len(argv) == 2 and argv[0].isdigit() and argv[1] == "drop":
        d = desk.load(path, "kit-threads", {"rows": []}, write=True)
        r = desk.find(d["rows"], argv[0], "declined request", "what")
        desk.drop(d, r)
        desk.save(path, d, "kit-threads")
        print(f"Taken off: {r['what']}")
        return 0
    why, to, on = desk.opt(argv, "--why"), desk.opt(argv, "--to", ""), desk.opt(argv, "--on")
    what = " ".join(argv).strip()
    if what:
        if not why:
            raise desk.Fail(usage)
        desk.no_secret(what, why)
        d = desk.load(path, "kit-threads", {"rows": []}, write=True)
        before = no_like(d["rows"], what)
        r = {"id": desk.new_id(d), "what": " ".join(what.split())[:200], "why": " ".join(why.split())[:300], "to": " ".join(to.split())[:80],
             "on": (desk.day_of(on, past=True) if on else kd.today()).isoformat()}
        d["rows"].append(r)
        desk.save(path, d, "kit-threads")
        print(f"{r['id']}. Declined {kd.fmt(dt.date.fromisoformat(r['on']))}" + (f", to {r['to']}" if r["to"] else "") + f": {r['what']}. You said: {r['why']}")
        if before:
            b = before[0]
            print(f"It's been asked before: {kd.fmt(dt.date.fromisoformat(b['on']))}" + (f", by {b['to']}" if b["to"] else "") + f". Then you said: {b['why']}")
        return 0
    if why or to or on:
        raise desk.Fail(usage)
    rows = desk.load(path, "kit-threads", {"rows": []})["rows"]
    for r in sorted(rows, key=lambda r: r["on"], reverse=True):
        print(f"{r['id']}. {kd.fmt(dt.date.fromisoformat(r['on']))}" + (f", to {r['to']}" if r["to"] else "") + f": {r['what']}. You said: {r['why']}")
    if not rows:
        print('Nothing kept yet: kit-threads no "THE REQUEST" --why "THE REASON YOU GAVE" --to WHO')
    return 0


# ------------------------------------------------------------------ what to carry tomorrow (n4)
ASKS_FOR = re.compile(r"(?im)^\s*(?:please\s+)?(?:bring|take|carry|pack|needs?|you(?:'ll| will) need)\s*:\s*(.+?)\s*$")


def cmd_carry(er, argv):
    """er is kit-errands itself: its lists, its hours, and its way of reading the day's appointments."""
    date, file, none, brief = er.opt(argv, "--date"), er.opt(argv, "--json"), "--no-calendar" in argv, "--brief" in argv
    rest = [a for a in argv if a not in ("--no-calendar", "--brief")]
    if rest:
        raise er.Fail(f"not sure what {' '.join(rest)!r} is (kit-errands carry [--date DAY] [--json FILE | --no-calendar] [--brief])")
    t = kd.today()
    day = er.day_of(date) if date else t + dt.timedelta(days=1)
    d = er.load()
    events = [] if none else er.appointments(day, file)
    rows, home = er.bring_for(d, day, events)
    asked = []
    if not none:
        try:
            raw = kit_calread.read(day, day + dt.timedelta(days=1), file)
        except Exception as e:  # noqa: BLE001 - the appointments above were read the same way; say why and go on with the lists
            raw = []
            print(f"kit-errands: the calendar's notes couldn't be read ({type(e).__name__})", file=sys.stderr)
        for ev in raw if isinstance(raw, list) else []:
            when = str(ev.get("start") or "")
            if when[:10] != day.isoformat() or str(ev.get("my_response") or "").lower().startswith("declin"):
                continue
            notes = "\n".join(str(ev.get(k) or "") for k in ("notes", "body", "description"))
            got = [x.strip(" .") for m in ASKS_FOR.finditer(notes) for x in re.split(r"\s*[;,]\s*|\s+and\s+", m.group(1)) if x.strip(" .")]
            if got:
                asked.append(((when[11:16] + " ") if len(when) > 11 else "", (ev.get("title") or ev.get("subject") or "(no title)").strip(), list(dict.fromkeys(got))[:12]))
    loans, lent = [], desk.kit() / "lent.json"
    if lent.exists():
        ld = desk.load(lent, "kit-lent", {"things": [], "returns": []})
        titles = " | ".join(e["title"].lower() for e in events)
        for x in ld["things"]:
            if x.get("done") or x.get("way") != "in":
                continue
            due = dt.date.fromisoformat(x["back"]) if x.get("back") else None
            seeing = bool(x.get("who")) and re.search(r"(?<!\w)" + re.escape(x["who"].split()[0].lower()) + r"(?!\w)", titles)
            if due and due <= day + dt.timedelta(days=1) or seeing:
                loans.append(f"{x['thing']}: back to {x['who']}" + (f" (due {kd.fmt(due)})" if due else "") + ("; you're seeing them" if seeing else ""))
        for r in ld["returns"]:
            if r.get("sent") or r.get("refunded"):
                continue
            by = dt.date.fromisoformat(r["by"])
            if by <= day + dt.timedelta(days=2):
                loans.append(f"{r['thing']}: back to {r['to']}, last day {kd.fmt(by)}" + (f" (in the box: {', '.join(r['with'])})" if r.get("with") else ""))
    count = len(rows) + len(asked) + len(loans)
    if brief:
        if count:
            print(f"To carry, {day:%a %d-%b}")
            print(f"- {count} thing{'s' if count != 1 else ''} to gather tonight: kit-errands carry" + ("" if day == t + dt.timedelta(days=1) else f" --date {day.isoformat()}"))
        return 0
    print(f"To carry, {day:%a %d-%b-%Y}" + (" (tomorrow)" if day == t + dt.timedelta(days=1) else "") + ":")
    for at, what, got in rows:
        print(f"  [ ] {'; '.join(got)}: {at + ' ' if at else ''}{what}")
    for at, what, got in asked:
        print(f"  [ ] {'; '.join(got)}: {at}{what} asks for it")
    if loans:
        print("On loan, going back:")
        for line in loans:
            print(f"  [ ] {line}")
    if not count:
        print("  nothing on your lists, on loan, or asked for by an appointment that day")
    if home:
        print("To come home with:")
        for thing in home:
            print(f"  [ ] {thing}")
    return 0
