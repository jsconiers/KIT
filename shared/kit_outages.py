"""kit_outages: announced outages of the water, the power, the gas or the internet, laid over the calendar (1.10.2), for kit-household.

  outage WHAT --on DAY [--from 09:00] [--to 15:00] [--until DAY] [--note "the notice"]     keep one that's been announced
  outage needs "WORDS IN THE TITLE" water,power                                            what an appointment needs, in your words
  outage remove N | outage forget N                                                        an outage, or a mark, off the list
  outages [--json FILE | --ics FILE]                                                       the coming ones, and what's on in those hours

  over(out, rows, marks, where)      [(row, "needs" or "may", why)] for one outage, how many are elsewhere, and how many need something else

An appointment is said to need something only when you marked it. Any other that could be at home "may". None is ever said to be off,
and the calendar is only read. Kept in household/house.json, private. Standard library only.
"""
import datetime as dt
import re

import kit_daily as kd
import kit_desk as desk
from kit_housemore import _add, _one, _rows

WHAT = ("water", "power", "gas", "internet")


def _clock(text, what):
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", text or "")
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise desk.Fail(f"{what} is a time, like 09:00")
    return dt.time(int(m.group(1)), int(m.group(2)))


def _say(o):
    a, b = dt.datetime.fromisoformat(o["start"]), dt.datetime.fromisoformat(o["end"])
    last = b - dt.timedelta(minutes=1)
    hours = (f", {a:%H:%M} to {b:%H:%M}" + (f" {b:%a} {kd.fmt(b.date())}" if b.date() != a.date() else "") if o["hours"] else
             (f" to {last:%a} {kd.fmt(last.date())}" if last.date() != a.date() else "") + ", hours not all given, so whole days are counted")
    return f"{o['id']}. {o['what'].capitalize()} off {a:%a} {kd.fmt(a.date())}{hours}" + (f" ({o['note']})" if o["note"] else "")


def over(o, rows, marks, where):
    from kit_meetcar import AT_HOME
    from kit_meettravel import ONLINE, place_of
    a, b = dt.datetime.fromisoformat(o["start"]), dt.datetime.fromisoformat(o["end"])
    out, away, other = [], 0, 0
    for r in rows:
        if r["s"] >= b or r["e"] <= a:
            continue
        said = [m for m in marks if re.search(r"(?i)(?<!\w)" + re.escape(m["words"]) + r"(?!\w)", r["title"])]
        loc = str(r["ev"].get("location") or "").strip()
        place = "home" if AT_HOME.fullmatch(loc) else place_of({"location": loc, "title": ""}, where).lower() if loc else ""
        if any(o["what"] in m["needs"] for m in said):
            out.append((r, "needs", "you marked it"))
        elif said:
            other += 1                                         # you've said what it needs, and it isn't this
        elif ONLINE.search(loc) or ONLINE.search(r["title"]) and not loc:
            if o["what"] in ("power", "internet"):
                out.append((r, "may", "it's online"))
            else:
                away += 1
        elif place and place != "home":
            away += 1
        else:
            out.append((r, "may", "it's at home" if place == "home" else "no place is given" if not loc else "Kit doesn't know its place"))
    return out, away, other


def cmd_outage(hh, argv):
    usage = ('kit-household outage water|power|gas|internet --on DAY [--from 09:00] [--to 15:00] [--until DAY] [--note "the notice"] '
             '| outage needs "WORDS IN THE TITLE" water,power | outage remove N | outage forget N')
    on, frm, to, until, note = (desk.opt(argv, "--" + k) for k in ("on", "from", "to", "until", "note"))
    d = hh.load(True)
    if len(argv) == 3 and argv[0] == "needs":
        needs = [w for w in re.findall(r"[a-z]+", argv[2].lower()) if w != "and"]
        words = " ".join(argv[1].split())[:80]
        if not words or not needs or set(needs) - set(WHAT):
            raise desk.Fail(usage)
        rows = _rows(d, "outage_needs")
        m = next((m for m in rows if m["words"].lower() == words.lower()), None) or _add(d, "outage_needs", {"words": words, "needs": []})
        m["needs"] = list(dict.fromkeys(needs))
        hh.save(d)
        print(f"{m['id']}. An appointment with \"{words}\" in its title needs the {' and the '.join(m['needs'])}.")
        return 0
    if len(argv) == 2 and argv[0] in ("remove", "forget"):
        rows = _rows(d, "outages" if argv[0] == "remove" else "outage_needs")
        x = _one(rows, argv[1], "outage" if argv[0] == "remove" else "mark")
        rows.remove(x)
        hh.save(d)
        print("Off the list: " + (_say(x).split(". ", 1)[1] if argv[0] == "remove" else f'"{x["words"]}"') + ".")
        return 0
    if len(argv) != 1 or argv[0].lower() not in WHAT or not on:
        raise desk.Fail(usage)
    desk.no_secret(note)
    day = desk.day_of(on)
    last = desk.day_of(until) if until else day
    full = bool(frm and to)
    a = dt.datetime.combine(day, _clock(frm, "--from") if frm else dt.time())
    b = dt.datetime.combine(last, _clock(to, "--to")) if to else dt.datetime.combine(last + dt.timedelta(days=1), dt.time())
    if b <= a:
        raise desk.Fail("it ends before it starts: one that runs past midnight needs --until DAY")
    o = _add(d, "outages", {"what": argv[0].lower(), "start": a.isoformat(timespec="minutes"), "end": b.isoformat(timespec="minutes"), "hours": full, "note": " ".join((note or "").split())[:120]})
    hh.save(d)
    print(_say(o) + ". What's on then: kit-household outages")
    return 0


def cmd_outages(hh, argv):
    import kit_calread
    import kit_occur
    from kit_meettravel import places
    js, ics = desk.opt(argv, "--json"), desk.opt(argv, "--ics")
    desk.done(argv, "kit-household outages [--json FILE | --ics FILE]")
    d, now = hh.load(), kd.now()
    now = now if now.date() == kd.today() else dt.datetime.combine(kd.today(), dt.time())
    marks = d.get("outage_needs", [])
    live = sorted((o for o in d.get("outages", []) if dt.datetime.fromisoformat(o["end"]) > now), key=lambda o: o["start"])
    if not live:
        print('No outage is coming that Kit was told of: kit-household outage water --on DAY --from 09:00 --to 15:00 --note "the notice"')
        return 0
    first, last = dt.datetime.fromisoformat(live[0]["start"]).date(), max(dt.datetime.fromisoformat(o["end"]) for o in live).date()
    raw = kit_calread.read(first, last + dt.timedelta(days=1), js, ics)
    rows = kit_occur.rows(raw, *kit_calread.whole_days(first, last + dt.timedelta(days=1)))
    where = places()[0]
    for o in live:
        print(_say(o))
        got, away, other = over(o, rows, marks, where)
        for word, head in (("needs", f"Needs the {o['what']}, by your own mark"), ("may", f"May need the {o['what']}")):
            for r, _w, why in [g for g in got if g[1] == word]:
                print(f"   {head}: {r['title']}, {r['s']:%a %H:%M} to {r['e']:%H:%M}" + (f" ({why})" if word == "may" else "") + ("; when it ends isn't known" if r["guess"] else ""))
        if not got:
            print("   Nothing on the calendar in those hours that could be at home.")
        if away:
            print(f"   {desk.plural(away, 'other')} then: at another place" + (", or online" if o["what"] in ("water", "gas") else "") + ".")
        if other:
            print(f"   {desk.plural(other, 'other')} you marked as needing something else, not the {o['what']}.")
        a, b = dt.datetime.fromisoformat(o["start"]), dt.datetime.fromisoformat(o["end"])
        whole = [str(e.get("title") or e.get("subject") or "(no title)") for e in raw if e.get("all_day") and kit_occur.touches(e, a, b)]
        if whole:
            print(f"   All day, so not set against the hours: {', '.join(whole[:6])}" + (f", and {len(whole) - 6} more" if len(whole) > 6 else "") + ".")
    print('Whether any of them goes ahead is for you to settle; nothing on the calendar was changed. To say what one needs: kit-household outage needs "WORDS IN THE TITLE" water,power')
    if kit_calread.incomplete():
        print(kit_calread.incomplete())
    return 0
