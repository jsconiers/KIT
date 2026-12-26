"""kit_weekversions: a week as it is and with a change, side by side (kit-meetload versions; in a file of its own since 1.9.5).

  changed_week(ml, raw, changes, monday)          (events, office days or None, hours or None), with the changes made to a copy
  week_as(ml, raw, monday, profile, wh, office)   one version: open time, focus blocks, commuting, and the to-dos that don't fit
  cmd_versions(ml, argv)                          the command

ML is kit-meetload itself, whose rules for a day (rest, travel, the to-dos' time) both versions go by. Nothing on the calendar changes.
"""
import datetime as dt
import json
import os
import re

import kit_calread
import kit_daily as kd
import kit_slots

DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def weekdays(ml, text):
    got = [w[:3].lower() for w in re.split(r"[\s,]+", text or "") if w]
    if any(w not in DAYS for w in got):
        raise ml.Fail(f"not days: {text!r} (Mon,Wed)")
    return {DAYS[w] for w in got}


def changed_week(ml, raw, changes, monday):
    """(events, office days or None, hours or None) with CHANGES made to a copy of RAW."""
    evs, office, wh = [dict(ev) for ev in raw], None, None
    end = monday + dt.timedelta(days=7)

    def named(title):
        hits = [ev for ev in evs if title.lower() in str(ev.get("title") or ev.get("subject") or "").lower()
                and not ev.get("all_day") and (ml.parse_when(ev.get("start")) or dt.datetime.min).date() >= monday
                and ml.parse_when(ev.get("start")).date() < end]
        names = {str(ev.get("title") or ev.get("subject")) for ev in hits}
        if not hits or len(names) > 1:
            raise ml.Fail(f"{title!r} " + ("isn't on that week's calendar" if not hits else "fits more than one meeting: " + "; ".join(sorted(names))))
        return hits

    def at(day, clock):
        h, m = clock.split(":")
        if day[:3].lower() not in DAYS or int(h) > 23 or int(m) > 59:
            raise ml.Fail(f"not a time: {day} {clock}")
        return dt.datetime.combine(monday + dt.timedelta(days=DAYS[day[:3].lower()]), dt.time(int(h), int(m)))
    for c in changes:
        c = c.strip()
        off = re.fullmatch(r"(?i)office\s+(.+)", c)
        hrs = re.fullmatch(r"(?i)hours\s+(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", c)
        move = re.fullmatch(r'(?i)move\s+"?(.+?)"?\s+to\s+([a-z]{3,9})\s+(\d{1,2}:\d{2})', c)
        drop = re.fullmatch(r'(?i)drop\s+"?(.+?)"?', c)
        add = re.fullmatch(r'(?i)add\s+"?(.+?)"?\s+([a-z]{3,9})\s+(\d{1,2}:\d{2})\s+(\d+)\s*(h|m)\w*', c)
        if off:
            office = set() if off.group(1).strip().lower() == "none" else weekdays(ml, off.group(1))
        elif hrs:
            a, b, x, y = map(int, hrs.groups())
            if a > 23 or x > 23 or b > 59 or y > 59 or (a, b) >= (x, y):
                raise ml.Fail(f"not working hours: {c!r}")
            wh = dt.time(a, b), dt.time(x, y)
        elif move:
            hits = named(move.group(1))
            if len(hits) > 1:
                raise ml.Fail(f"{move.group(1)!r} meets {len(hits)} times that week: move one by dropping it and adding it again")
            s, e = ml.parse_when(hits[0].get("start")), ml.parse_when(hits[0].get("end"))
            to = at(move.group(2), move.group(3))
            hits[0].update(start=to.isoformat(), end=(to + (e - s)).isoformat())
        elif drop:
            gone = named(drop.group(1))
            evs = [ev for ev in evs if not any(ev is g for g in gone)]
        elif add:
            s = at(add.group(2), add.group(3))
            long = int(add.group(4)) * (60 if add.group(5).lower() == "h" else 1)
            evs.append({"title": add.group(1), "start": s.isoformat(), "end": (s + dt.timedelta(minutes=long)).isoformat(),
                        "attendees": 2, "i_organize": True})
        else:
            raise ml.Fail(f'can\'t read the change {c!r} (office Tue,Thu | hours 08:00-16:00 | move TITLE to Wed 14:00 | drop TITLE | '
                       "add TITLE Thu 10:00 60m)")
    return evs, office, wh


def week_as(ml, raw, monday, profile, wh, office):
    """One version of the week: {"days": {date: {...}}, "late": [to-dos that don't fit before they're due], ...}."""
    end = monday + dt.timedelta(days=7)
    s_dt, e_dt = dt.datetime.combine(monday, dt.time()), dt.datetime.combine(end, dt.time())
    meetings, _blocks, spans = ml.normalize(raw, s_dt, e_dt, profile)
    focus = int(ml.number_setting("MEETLOAD_FOCUS_MIN", 90, 15, 480))
    pct = ml.number_setting("DAYFIT_USABLE_PCT", 75, 10, 100) / 100
    away, rest = ml.away_days(raw), ml.rest_windows(monday, end)
    where, drives = ml.places()
    commute = drives.get(frozenset(("home", "office")))
    out, slots = {"days": {}, "wrong": []}, []
    for i in range(7):
        d = monday + dt.timedelta(days=i)
        noon = dt.datetime.combine(d, dt.time(12))
        if d in away or any(a <= noon < b for a, b in rest) or d.weekday() >= 5 and profile == "work":
            continue
        free = ml.stretches(d, meetings, spans, wh)
        slots += free
        out["days"][d] = {"open": kit_slots.minutes(free), "focus": sum(1 for a, b in free if b - a >= dt.timedelta(minutes=focus)),
                          "meetings": sum(1 for m in meetings if m["s"].date() == d), "office": d.weekday() in office}
    evs = ml.travel_events(raw, s_dt, e_dt)
    hops, _unknown = ml.tight_hops(evs, where, drives, int(ml.number_setting("TRAVEL_BUFFER_MIN", 10, 0, 120)))
    out["short"] = [(h["b"]["s"], h["b"]["title"], h["short"]) for h in hops]
    if "office" in [n.lower() for n in where]:
        out["wrong"] = [(ev["s"], ev["title"]) for ev in evs if ev["place"].lower() == "office" and ev["s"].weekday() not in office]
    office_days = sum(1 for d in out["days"] if d.weekday() in office)
    out["drive"] = None if commute is None and office_days else (commute or 0) * 2 * office_days
    out["office_days"] = office_days
    # The deadlines, soonest first, each in the open time left before it's due
    left, late = kit_slots.merged(slots), []
    for t in sorted((t for t in ml.due_todos(end - ml.DAY)), key=lambda t: (t["due"] < monday, t["due"], t["n"])):
        by = dt.datetime.combine(t["due"] + ml.DAY, dt.time()) if t["due"] >= monday else e_dt      # already late: any time that week
        early = kit_slots.within(left, [(dt.datetime.min, by)])
        ok, rest_of = ml.reserve(sorted(early, key=lambda x: (x[0] - x[1], x[0])), dict(t, minutes=int(-(-t["minutes"] // pct))))
        if ok:
            left = kit_slots.merged(rest_of + kit_slots.within(left, [(by, dt.datetime.max)]))
        else:
            late.append(t)
    out["late"] = late
    return out


def cmd_versions(ml, argv):
    argv = list(argv)
    changes = []
    while "--change" in argv:
        changes.append(ml.opt(argv, "--change"))
    office, week = weekdays(ml, ml.opt(argv, "--office", "")), ml.opt(argv, "--week", "next")
    profile = ml.opt(argv, "--profile") or ("work" if os.name == "nt" else "personal")
    js, ics, as_json = ml.opt(argv, "--json"), ml.opt(argv, "--ics"), ml.flag(argv, "--as-json")
    if argv or not changes:
        raise ml.Fail('kit-meetload versions --change "office Tue,Thu" [--change "move TITLE to Wed 14:00"] [--office "Mon,Wed"]')
    now = ml.today()
    try:
        d = now if week == "this" else now + dt.timedelta(days=7) if week == "next" else kd.parse_date(week) or dt.date.fromisoformat(week)
    except ValueError:
        raise ml.Fail(f"not a week: {week!r}")
    monday = d - dt.timedelta(days=d.weekday())
    raw = kit_calread.read(monday, monday + dt.timedelta(days=7), js, ics)
    wh = ml.working_hours()[:2]
    new, office2, wh2 = changed_week(ml, raw, changes, monday)
    a = week_as(ml, raw, monday, profile, wh, office)
    b = week_as(ml, new, monday, profile, wh2 or wh, office if office2 is None else office2)
    ids = lambda w: {t["n"] for t in w["late"]}  # noqa: E731
    worse, better = [t for t in b["late"] if t["n"] not in ids(a)], [t for t in a["late"] if t["n"] not in ids(b)]
    if as_json:
        def shape(w):
            return {"open": sum(x["open"] for x in w["days"].values()), "focus": sum(x["focus"] for x in w["days"].values()),
                    "meetings": sum(x["meetings"] for x in w["days"].values()), "drive": w["drive"], "office_days": w["office_days"],
                    "late": [{"n": t["n"], "title": t["title"], "due": t["due"].isoformat()} for t in w["late"]],
                    "too_short": len(w["short"]), "wrong_place": len(w["wrong"])}
        print(json.dumps({"week": monday.isoformat(), "changes": changes, "as_it_is": shape(a), "changed": shape(b)}, indent=1))
        return 0
    print(f"The week of {monday:%a %d-%b-%Y}, as it is and with: {'; '.join(changes)}\n")
    print(f"  {'':<10} {'as it is':<26} changed")
    for d in sorted(set(a["days"]) | set(b["days"])):
        def cell(w):
            x = w["days"].get(d)
            return "off" if not x else f"{ml.hm(x['open'])} open, {x['focus']} focus" + (", office" if x["office"] else "")
        mark = " *" if cell(a) != cell(b) else ""
        print(f"  {d:%a %d-%b} {cell(a):<26} {cell(b)}{mark}")
    total = lambda w, k: sum(x[k] for x in w["days"].values())  # noqa: E731
    print(f"\nOpen time: {ml.hm(total(a, 'open'))}, then {ml.hm(total(b, 'open'))}. Focus blocks: {total(a, 'focus')}, then {total(b, 'focus')}.")
    if a["office_days"] or b["office_days"]:
        said = lambda w: "not known" if w["drive"] is None else ml.hm(w["drive"])  # noqa: E731
        print(f"Commuting: {said(a)}, then {said(b)}." + (" Add \"- Home to Office: MINUTES\" under Drives in memory/context/places.md."
                                                          if None in (a["drive"], b["drive"]) else ""))
    for t in worse:
        print(f"- No longer fits before it's due {t['due']:%a %d-%b}: {t['title']} ({ml.hm(t['minutes'])}).")
    for t in better:
        print(f"- Now fits before it's due {t['due']:%a %d-%b}: {t['title']}.")
    still = [t for t in b["late"] if t not in worse and t["n"] in ids(a)]
    if still:
        print(f"- {len(still)} to-do{'s' if len(still) != 1 else ''} won't fit before the due date either way.")
    for when_, title in [x for x in b["wrong"] if x not in a["wrong"]]:
        print(f"- {title} ({when_:%a %H:%M}) is at the office on a day you wouldn't be there.")
    for when_, title, short in [x for x in b["short"] if x not in a["short"]]:
        print(f"- {title} ({when_:%a %H:%M}) would be {short} minutes too far from the one before it.")
    if not worse and not better:
        print("- No deadline changes either way.")
    print("Nothing on the calendar changed.")
    return 0
