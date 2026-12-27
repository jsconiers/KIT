"""kit_meetgap: what a free stretch is good for (out of kit-meetload in 1.9.8): the to-dos that fit the minutes you have, where you are, and what you can reach. Nothing is changed."""
import datetime as dt
import json
import os
import re

import kit_daily as kd
import kit_calread
import kit_dayparts
import kit_times
from kit_args import flag
from kit_calread import Fail
from kit_meetbase import DAY, day_bounds, opt, rest_windows, working_hours
from kit_meettravel import drive_minutes, place_of, places, travel_events
from kit_meetfit import hm, number_setting, read_todo


BLOCKED = re.compile(r"(?i)\b(?:waiting (?:on|for)|blocked|on hold|once [\w' ]{2,40} (?:replies|answers|sends|confirms|signs)|"
                     r"when [\w' ]{2,40} (?:replies|answers|sends|confirms|signs)|after [\w' ]{2,40} (?:replies|answers|confirms|signs))\b|\[wait")


SPOT = re.compile(r"(?<![\w.])@([A-Za-z][\w-]*)(?![\w.]*\.\w)")
DOC = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)|`([^`]+\.\w{2,5})`|((?:~|\.{0,2})?/?[\w./-]+\.(?:docx|md|pdf|pptx|xlsx|vsdx|txt))\b")


def open_todos():
    """Your open to-dos, each with whether it's waiting on something, where it has to be done, and its document."""
    lines, out, took = kd.queue_lines(), [], kit_times.load()
    name = kd.owner_section(lines)
    for n, ln in enumerate([ln for ln in (kd.section(lines, name) if name else []) if ln.startswith("- [ ]")], 1):
        doc = DOC.search(ln)
        out.append(dict(read_todo(ln, n, took), needs=kit_dayparts.tools_of(ln), blocked=bool(BLOCKED.search(ln)), at=[x.lower() for x in SPOT.findall(ln)],
                        doc=next((g for g in doc.groups() if g), "") if doc else ""))
    return out


def none_free(minutes, until, why, words, as_json, start=""):
    """No time worth filling, in words or in the same shape as when there is some."""
    print(json.dumps({"minutes": max(0, minutes), "from": start, "until": until, "why": why, "waiting": 0, "elsewhere": 0, "todos": []}, indent=1)
          if as_json else words)
    return 0


def cmd_gap(argv):
    argv = list(argv)
    minutes, until, at = opt(argv, "--minutes"), opt(argv, "--until"), opt(argv, "--at")
    tools = opt(argv, "--with")
    tools = None if tools is None else [] if tools.strip().lower() in ("nothing", "none") else kit_dayparts.names(tools)
    profile = opt(argv, "--profile") or ("work" if os.name == "nt" else "personal")
    js, ics, as_json = opt(argv, "--json"), opt(argv, "--ics"), flag(argv, "--as-json")
    if argv or minutes and until:
        raise Fail("kit-meetload gap [--minutes N | --until HH:MM] [--at PLACE] [--with \"laptop, printer\"]")
    now = kd.now().replace(second=0, microsecond=0)
    if any(a <= now < b for a, b in rest_windows(now.date() - DAY, now.date() + 2 * DAY)):
        return none_free(0, "", "it's your rest day", "It's your rest day: nothing to fill the time with.", as_json)
    where, drives = places()
    here = next((n for n, ws in where.items() if at and at.lower() in [w.lower() for w in ws]), at or "")
    why, end, start = "", None, now
    if minutes:
        if not re.fullmatch(r"\d{1,3}", minutes) or not int(minutes):
            raise Fail("--minutes is a number, like 45")
        end = now + dt.timedelta(minutes=int(minutes))
    elif until:
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", until)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise Fail("--until is a time, like 14:30")
        end = now.replace(hour=int(m.group(1)), minute=int(m.group(2)))
        if end <= now:
            raise Fail(f"{until} has passed")
    else:
        s_dt, e_dt = dt.datetime.combine(now.date(), dt.time()), dt.datetime.combine(now.date() + DAY, dt.time())
        raw = kit_calread.read(now.date(), now.date() + DAY, js, ics)
        evs = travel_events(raw, s_dt, e_dt)
        for ev in evs:                               # in one now, and any that start before it's over: the time is after them (1.9.3)
            if ev["s"] <= start < ev["e"]:
                start, busy = ev["e"], ev["title"]
        coming = [ev for ev in evs if ev["s"] > start]
        _a, close = day_bounds(now.date(), profile, working_hours()[:2])
        if coming and coming[0]["s"] < max(close, start):
            nxt = coming[0]
            end, why = nxt["s"], f"{nxt['title']} is at {nxt['s']:%H:%M}"
            place = place_of(nxt, where)
            mins = drive_minutes(here, place, drives) if here and place not in ("", "online") else None
            if mins and here.lower() != place.lower():
                mins += int(number_setting("TRAVEL_BUFFER_MIN", 10, 0, 120))
                end -= dt.timedelta(minutes=mins)
                why += f", {mins} min away"
        else:
            end, why = max(close, start), "nothing else is on the calendar today"
        if start > now:
            why = f"after {busy}; " + why
    have = int((end - start).total_seconds() // 60)
    later = start.strftime("%H:%M") if start > now else ""
    if have < 10:
        return none_free(have, end.strftime("%H:%M"), why or "too short for anything on the list",
                         f"{'No' if have <= 0 else f'Only {have}'} minutes free" + (f" ({why})" if why else "") + ": take the break.", as_json, later)
    rows = open_todos()
    spot = {here.lower(), at.lower() if at else ""} - {""}
    lacks = lambda t: [] if tools is None else [n for n in t["needs"] if not any(kit_dayparts.same_tool(n, x) for x in tools)]  # noqa: E731
    ready = [t for t in rows if not t["blocked"] and (not t["at"] or spot & set(t["at"])) and not lacks(t)
             and max(t["minutes"], t["unbroken"]) <= have]
    late = sorted((t for t in ready if t["due"] and t["due"] < now.date()), key=lambda t: t["due"])
    soon = sorted((t for t in ready if t not in late), key=lambda t: (t["due"] or dt.date.max, t["n"]))
    pick = (late[:1] + soon + late[1:])[:3]
    waiting = sum(t["blocked"] for t in rows)
    elsewhere = sum(1 for t in rows if not t["blocked"] and t["at"] and not spot & set(t["at"]))
    if as_json:
        print(json.dumps({"minutes": have, "from": later, "until": end.strftime("%H:%M"), "why": why, "waiting": waiting, "elsewhere": elsewhere, "without": sorted({n for t in rows if not t["blocked"] for n in lacks(t)}),
                          "todos": [{"n": t["n"], "title": t["title"], "minutes": t["minutes"], "said": t["said"],
                                     "due": t["due"] and t["due"].isoformat(), "doc": t["doc"], "work": t["work"]} for t in pick]}, indent=1))
        return 0
    print(f"You have {hm(have)}, {f'from {later} ' if later else ''}until {end:%H:%M}" + (f" ({why})" if why else "") + ".")
    for t in pick:
        tag = " [work]" if t["work"] and "[work]" not in t["title"].lower() else ""
        due = "" if not t["due"] else f", overdue since {t['due']:%a %d-%b}" if t["due"] < now.date() else \
            ", due today" if t["due"] == now.date() else f", due {t['due']:%a %d-%b}"
        print(f"- {t['n']}. {t['title']}{tag} ({hm(t['minutes'])}{'' if t['said'] else ', a guess'}{due})"
              + (f", needs the {' and '.join(t['needs'])}" if t["needs"] and tools is None else "") + (f": {t['doc']}" if t["doc"] else ""))
    if not pick:
        print("Nothing on your list that's ready fits." if rows else "Your list is empty.")
    short = [t for t in rows if not t["blocked"] and lacks(t)]
    left = [f"{waiting} waiting on someone" if waiting else "", f"{elsewhere} for another place" if elsewhere else "",
            f"{len(short)} that need the {', '.join(sorted({n for t in short for n in lacks(t)}))}" if short else ""]
    if any(left):
        left = [x for x in left if x]
        print("Left out: " + ", ".join(left[:-1]) + (" and " if left[1:] else "") + left[-1] + ".")
    return 0
