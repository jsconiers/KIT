"""kit_meetcar: a day with the car spoken for (1.9.11), for kit-meetload car: two appointments on the calendar that both need the one car.

  outings(evs, where)            the events the car is needed for: at a place named in places.md, not online and not at home. Each gets
                                 "place", and "read" when the place came from the title and not from the event's own location
  clashes(outs, drives, buffer)  [{"a", "b", "sure", "why"}]: the pairs one car can't do, and the ones it might not

Sure: the two are at different places at one time, or the drive from one to the other is longer than the time between them. Might be: the
car could go straight from one to the other, and can't come home between them, which matters when they aren't one person's; or a drive
isn't known; or a place was only read out of a title. The calendar is only read. Standard library only.
"""
import datetime as dt
import json
import re

import kit_calread
import kit_daily as kd
from kit_args import flag
from kit_calread import Fail, LONG, parse_when
from kit_meetbase import DAY, opt, setting, today
from kit_meettravel import PLACES, drive_minutes, place_of, places, travel_events

CLOSE = 60          # minutes apart, or fewer, when a drive isn't known: near enough to ask about
AT_HOME = re.compile(r"(?i)\s*(?:at\s+)?home\s*")


def outings(evs, where):
    out = []
    for ev in evs:
        ev["place"] = "Home" if AT_HOME.fullmatch(ev["location"]) else place_of(ev, where)
        ev["read"] = not AT_HOME.fullmatch(ev["location"]) and place_of(dict(ev, title=""), where) != ev["place"]
        if ev["place"].lower() == "home" and ev["read"]:
            ev["place"] = ""                                 # "Home inspection" with no address isn't at home: it can't be told
        if ev["place"] in ("", "online") or ev["place"].lower() == "home":
            continue
        out.append(ev)
    return out


def _min(a, b):
    return int((b - a).total_seconds() // 60)


def clashes(outs, drives, buffer_min):
    rows = []
    outs = sorted(outs, key=lambda r: (r["s"], r["e"]))
    for i, a in enumerate(outs):
        for b in outs[i + 1:]:
            if a["place"] == b["place"]:                     # one car can take both
                continue
            gap, hop = _min(a["e"], b["s"]), drive_minutes(a["place"], b["place"], drives)
            back, out = drive_minutes(a["place"], "home", drives), drive_minutes("home", b["place"], drives)
            between = any(c is not a and c is not b and c["s"] >= a["e"] and c["e"] <= b["s"] for c in outs)
            sure = False
            if gap < 0:
                sure, why = True, "they overlap" + (f" by {min(-gap, _min(b['s'], b['e']))} min")
            elif hop is not None and gap < hop:
                sure, why = True, f"{gap} min between them, and the drive from one to the other is {hop}"
            elif between:                                    # the one in the middle is set against each of them already
                continue
            elif back is not None and out is not None:
                if gap >= back + out + 2 * buffer_min:
                    continue
                why = (f"{gap} min between them, and the drive home and back out is {back + out}" + (f" ({2 * buffer_min} more for parking)" if buffer_min else "")
                       + ("; one person can go straight from one to the other, two people can't share the car" if hop is not None else "; the drive from one to the other isn't known"))
            elif gap < CLOSE:
                why = f"{gap} min between them, and " + ("the drive home and back out isn't known" if hop is not None else "no drive between them is known")
            else:
                continue
            if sure and (a.get("read") or b.get("read")):
                sure, why = False, why + "; but the place of " + " and ".join(x["title"] for x in (a, b) if x.get("read")) + " was read out of its title, not its location"
            rows.append({"a": a, "b": b, "sure": sure, "why": why})
    return rows


def no_hours(raw, where, start, end):
    """How many events at a named place have no hours to set against the others: all-day ones, and ones of twelve hours or more."""
    n = 0
    for ev in raw:
        s, e = parse_when(ev.get("start")), parse_when(ev.get("end") or ev.get("start"))
        if not s or str(ev.get("my_response") or "").lower() in ("declined", "decline") or str(ev.get("show_as") or "").lower() == "free":
            continue
        e = max(e or s, s + dt.timedelta(minutes=1))
        if s < end and e > start and (ev.get("all_day") or e - s >= LONG):
            n += bool(outings([{"location": str(ev.get("location") or ""), "title": str(ev.get("title") or ev.get("subject") or "")}], where))
    return n


def _said(ev):
    return f"{ev['title']} ({ev['place']}, {ev['s']:%H:%M} to {ev['e']:%H:%M}" + (f" {kd.fmt(ev['e'].date())}" if ev["e"].date() != ev["s"].date() else "") + ")"


def cmd_car(argv):
    argv = list(argv)
    days, frm, js, ics, as_json = opt(argv, "--days", "7"), opt(argv, "--from"), opt(argv, "--json"), opt(argv, "--ics"), flag(argv, "--as-json")
    import kit_args
    import kit_carplace                                  # 1.10.2: who drives to what, and where the car is when the next one needs it
    who, at = (kit_carplace.pairs(kit_args.many(opt, argv, n), n) for n in ("--drives", "--at"))
    if at and not who:
        raise Fail('--at goes with --drives "WORDS IN THE TITLE=WHO": no calendar says who drives')
    if who and as_json:
        raise Fail("--drives has no --as-json")
    if argv:
        raise Fail(f"unknown: {' '.join(argv)} (kit-meetload --help)")
    if not days.isdigit() or not 1 <= int(days) <= 366:
        raise Fail("--days is a whole number from 1 to 366")
    try:
        start = (kd.parse_date(frm) or dt.date.fromisoformat(frm)) if frm else today()
    except ValueError:
        raise Fail(f"not a date: {frm!r}")
    if PLACES.exists() and not kd.read(PLACES).strip():
        raise Fail(f"{PLACES} is empty or can't be read, so no appointment's place is known")
    where, drives = places()
    if not where:
        raise Fail(f"no places in {PLACES} yet, so no appointment's place is known (kit-meetload --help shows the form)")
    end = start + dt.timedelta(days=int(days))
    raw = kit_calread.read(start, end, js, ics)
    try:
        buffer_min = max(0, int(setting("TRAVEL_BUFFER_MIN", "10")))
    except ValueError:
        buffer_min = 10
    s_dt, e_dt = kit_calread.whole_days(start, end)
    evs = travel_events(raw, s_dt, e_dt)
    outs = outings(evs, where)
    if who:
        rc = kit_carplace.show(outs, who, at, drives, start, end)
        left = sum(ev["place"] == "" for ev in evs)
        if left:
            print(f"{left} with no place, or one not named in {PLACES.name}: left out, so the car could be there and Kit wouldn't know.")
        if kit_calread.incomplete():
            print(kit_calread.incomplete())
        return rc
    rows = clashes(outs, drives, buffer_min)
    unknown, whole = sum(ev["place"] == "" for ev in evs), no_hours(raw, where, s_dt, e_dt)
    if as_json:
        side = lambda ev: {"title": ev["title"], "place": ev["place"], "starts": ev["s"].isoformat(timespec="minutes"), "ends": ev["e"].isoformat(timespec="minutes")}  # noqa: E731
        print(json.dumps({"clashes": [{"day": r["b"]["s"].date().isoformat(), "certain": r["sure"], "why": r["why"], "first": side(r["a"]), "second": side(r["b"])} for r in rows],
                          "need_the_car": len(outs), "unknown_places": unknown, "no_hours": whole, "unread": len(kit_calread.INCOMPLETE)}, indent=1, ensure_ascii=False))
        return 1 if rows else 0
    last = end - DAY
    print(f"The car, {start:%a} {kd.fmt(start)}" + (f" to {last:%a} {kd.fmt(last)}" if last != start else "") + f": {len(outs)} appointment{'' if len(outs) == 1 else 's'} at a place to drive to.")
    for head, sure in (("Both need the car:", True), ("Might both need it:", False)):
        some = [r for r in rows if r["sure"] == sure]
        if some:
            print(head)
        for r in some:
            print(f"- {r['b']['s']:%a} {kd.fmt(r['b']['s'].date())}: {_said(r['a'])} and {_said(r['b'])}: {r['why']}.")
    if not rows:
        print("- no two of them need it at once.")
    if rows:
        print("This takes it there's one car, and that each is driven to. Nothing on the calendar was changed.")
    if unknown:
        print(f"{unknown} with no place, or one not named in {PLACES.name}: not counted, since Kit can't tell whether the car is needed.")
    if whole:
        print(f"{whole} at a named place, all day or twelve hours or more: not set against the others, since the hours the car is out aren't known.")
    if not any(n.lower() == "home" for n in where):
        print(f"{PLACES.name} has no place called Home, so the drives home and back out can't be counted.")
    if kit_calread.incomplete():
        print(kit_calread.incomplete())
    return 1 if rows else 0
