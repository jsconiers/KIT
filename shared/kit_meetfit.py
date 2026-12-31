"""kit_meetfit: a day that fits (out of kit-meetload in 1.9.8): the to-dos due on a day against the hours it has open, the stretches a to-do needs unbroken, and what could move. Nothing is moved."""
import datetime as dt
import json
import os
import re

import kit_daily as kd
import kit_calread
import kit_slots
import kit_times
from kit_args import flag
from kit_calread import Fail, normalize
from kit_meetbase import merged, opt, rest_windows, setting, today, working_hours


# ------------------------------------------------------------------ 1.8.42: a day that fits
EFFORT = re.compile(r"(?i)(?:~\s*|\(\s*(?:est\.?\s*)?)(\d+(?:\.\d+)?)\s*(h|hr|hrs|hours?|m|min|mins|minutes?)\b\)?")
UNBROKEN = re.compile(r"(?i)\[unbroken(?:\s+(\d+(?:\.\d+)?)\s*(h|hrs?|hours?|m|mins?|minutes?))?\]")
FIRM = re.compile(r"(?i)\((?:firm|hard deadline)\)")


def number_setting(key, default, lo, hi):
    try:
        v = float(setting(key, str(default)))
    except ValueError:
        return default
    return min(hi, max(lo, v))


def effort_of(text):
    """(minutes, said): the to-do's own estimate (~45m, ~2h, (1.5h)), else DAYFIT_DEFAULT_MIN and said=False."""
    m = EFFORT.search(text or "")
    if m:
        n = float(m.group(1))
        return int(round(n * 60 if m.group(2).lower().startswith("h") else n)), True
    return int(number_setting("DAYFIT_DEFAULT_MIN", 30, 5, 480)), False


def read_todo(ln, n, took):
    """One open to-do from its line, dated or not: how long it takes, and the least it needs in one stretch. One reader for every
    command that fits to-dos into time (1.9.3: `gap` had its own, which let "[unbroken 90 min]" into 15 minutes)."""
    m = re.match(r"- \[ \] \*\*(.+?)\*\*", ln)
    title = m.group(1) if m else ln[6:].strip()
    minutes, said = effort_of(UNBROKEN.sub("", ln))
    usual = kit_times.typical(EFFORT.sub("", UNBROKEN.sub("", title)), took) if took else None
    if usual and not said:
        minutes, said = usual["minutes"], True
    u, whole = UNBROKEN.search(ln), 0
    if u:
        whole = int(round(float(u.group(1)) * (60 if u.group(2).lower().startswith("h") else 1))) if u.group(1) else minutes
        minutes = max(minutes, whole)
        said = said or bool(u.group(1))
        title = UNBROKEN.sub("", title).strip()
    return {"n": n, "title": title.strip(), "due": kd.due_of(ln), "minutes": minutes, "said": said, "unbroken": whole,
            "work": bool(re.search(r"(?i)\[work\]", ln)), "firm": bool(FIRM.search(ln)), "usual": usual}


def due_todos(day):
    """Your open to-dos due on DAY or before it: read_todo's rows."""
    lines, took = kd.queue_lines(), kit_times.load()
    name = kd.owner_section(lines)
    rows = [ln for ln in (kd.section(lines, name) if name else []) if ln.startswith("- [ ]")]
    return [t for t in (read_todo(ln, n, took) for n, ln in enumerate(rows, 1)) if t["due"] and t["due"] <= day]


def open_minutes(day, meetings, spans, wh, start_at=None):
    """(open minutes in the day's working hours less its meetings, the window, the meetings' minutes). A span (a
    trip, a conference) over the day leaves none."""
    a, b = dt.datetime.combine(day, wh[0]), dt.datetime.combine(day, wh[1])
    if start_at and start_at.date() == day and start_at > a:
        a = min(start_at, b)
    if any(sp["s"] <= dt.datetime.combine(day, dt.time(12)) < sp["e"] for sp in spans):
        return 0, (a, b), 0
    busy = [(max(s, a), min(e, b)) for s, e in merged([m for m in meetings + spans if m["s"] < b and m["e"] > a])]     # a flight from 13:00 takes the afternoon (1.9.13)
    taken = sum(max(0, (e - s).total_seconds() / 60) for s, e in busy)
    return max(0, int((b - a).total_seconds() / 60 - taken)), (a, b), int(taken)


def stretches(day, meetings, spans, wh, start_at=None):
    """[(start, end)] of the day's open stretches inside working hours, longest first."""
    _free, (a, b), _taken = open_minutes(day, meetings, spans, wh, start_at)
    if any(sp["s"] <= dt.datetime.combine(day, dt.time(12)) < sp["e"] for sp in spans):
        return []
    out = kit_slots.without([(a, b)], [(m["s"], m["e"]) for m in meetings + spans])
    return sorted(out, key=lambda x: (x[0] - x[1], x[0]))


def one_stretch(todos, spaces):
    """({n: (start, end)}, [the to-dos no stretch holds]): each to-do that needs an unbroken stretch, longest first, in
    the smallest open one that holds it."""
    spaces, got, none = [list(x) for x in spaces], {}, []
    for t in sorted((t for t in todos if t["unbroken"]), key=lambda t: -t["unbroken"]):
        need = dt.timedelta(minutes=t["unbroken"])
        fits = sorted((x for x in spaces if x[1] - x[0] >= need), key=lambda x: (x[1] - x[0], x[0]))
        if not fits:
            none.append(t)
            continue
        got[t["n"]] = (fits[0][0], fits[0][0] + need)
        fits[0][0] += need
    return got, none


def reserve(slots, t):
    """(whether it fits, what's left of SLOTS): the to-do's one stretch in the smallest opening that holds it, then the
    rest of its time in pieces."""
    need, whole, left = t["minutes"], t["unbroken"], slots
    if whole:
        fits = sorted((x for x in slots if x[1] - x[0] >= dt.timedelta(minutes=whole)), key=lambda x: (x[1] - x[0], x[0]))
        if not fits:
            return False, slots
        left = kit_slots.without(slots, [(fits[0][0], fits[0][0] + dt.timedelta(minutes=whole))])
        need -= whole
    if need > 0:
        got, left = kit_slots.take_pieces(left, need)
        if got is None:
            return False, slots
    return True, left


def hm(minutes):
    minutes = int(round(minutes))
    h, m = divmod(abs(minutes), 60)
    return (f"{h}h {m:02d}m" if h and m else f"{h}h" if h else f"{m}m")


def away_days(raw):
    """The days an all-day event takes (1.8.43, review R21): one that shows as busy or out of office, or that reads
    as leave (kit-timeoff's own rule, your Leave words included). One that shows as free or tentative, a declined
    one, and a holiday or birthday calendar's take none. normalize leaves all-day events out, since they aren't
    meeting time, so a day off looked open."""
    import kit_leave as to                    # kit-timeoff's rule for what is leave, from its own module (1.9.8: the command used to be loaded for it)
    rx, out = to.leave_rx(), set()
    for e in raw if isinstance(raw, list) else []:
        if not isinstance(e, dict) or not e.get("all_day"):
            continue
        shows = str(e.get("show_as") or "").lower()
        if shows in ("free", "tentative") or str(e.get("my_response") or "").lower() in ("declined", "decline") \
                or to.NOT_MINE.search(str(e.get("calendar") or "").split("|")[0]):
            continue
        if shows not in ("busy", "out of office", "oof") and not to.is_leave(e, rx):
            continue
        span = to.ev_span(e)
        if span:
            out |= {span[0] + dt.timedelta(days=i) for i in range((span[1] - span[0]).days + 1)}
    return out


def fit_plan(day, raw, profile, wh, now=None):
    """The day's load, its usable time, and the moves that make it fit (see fit's help)."""
    horizon = day + dt.timedelta(days=8)
    s_dt, e_dt = dt.datetime.combine(day, dt.time()), dt.datetime.combine(horizon, dt.time())
    meetings, blocks, spans = normalize(raw, s_dt, e_dt, profile)
    pct = number_setting("DAYFIT_USABLE_PCT", 75, 10, 100) / 100
    todos = due_todos(day)
    load = sum(t["minutes"] for t in todos)
    away = away_days(raw)
    free, window, taken = open_minutes(day, meetings, spans, wh, now)
    if day in away:
        free = 0
    usable = int(free * pct)
    over = load - usable
    rest = rest_windows(day, horizon)
    room, open_then, moves = {}, {}, []
    # What each of the next seven days has left, once what's due then has its place: one account of it for the moves below and for
    # where a to-do that needs one stretch could go (1.9.3: the second looked at the days afresh, and gave two the same two hours).
    due_later = {}
    for t in [t for t in due_todos(horizon) if t["due"] > day]:
        due_later.setdefault(t["due"], []).append(t)
    for d in (day + dt.timedelta(days=i) for i in range(1, 8)):
        noon = dt.datetime.combine(d, dt.time(12))
        if d in away or any(a <= noon < b for a, b in rest):
            continue
        f, _, _ = open_minutes(d, meetings, spans, wh)
        room[d] = int(f * pct) - sum(t["minutes"] for t in due_later.get(d, []))
        # Real time on that day, not just enough minutes in all (1.8.48): what's due then has its place first,
        # the ones that need one stretch before the ones that don't.
        slots = kit_slots.merged(stretches(d, meetings, spans, wh))
        for t in sorted(due_later.get(d, []), key=lambda t: -t["unbroken"]):
            got, slots = reserve(slots, t)
            if not got:                      # it's still due that day: what it can't have whole, it takes in pieces, and nothing else gets it (1.9.4)
                slots = kit_slots.take_pieces(slots, min(t["minutes"], kit_slots.minutes(slots)), 1)[1] if kit_slots.minutes(slots) > t["minutes"] else []
        open_then[d] = slots
    if over > 0:
        movable = [t for t in todos if t["due"] == day and not t["firm"]]
        for t in reversed(movable):                     # the lowest on your list first
            if over <= 0:
                break
            for d in sorted(room):
                if t["work"] and d.weekday() >= 5:
                    continue
                got, left = reserve(open_then[d], t)
                if room[d] >= t["minutes"] and got:
                    room[d] -= t["minutes"]
                    open_then[d] = left
                    moves.append({**t, "to": d})
                    over -= t["minutes"]
                    break
    moved = {m["n"] for m in moves}
    here = [t for t in todos if t["n"] not in moved]
    open_now = [] if day in away else stretches(day, meetings, spans, wh, now)
    held, broken = one_stretch(here, open_now)
    for t in broken:
        t["longest"] = int((open_now[0][1] - open_now[0][0]).total_seconds() // 60) if open_now else 0
        t["next"] = None
        for d in sorted(open_then):
            if t["work"] and d.weekday() >= 5:
                continue
            got, left = one_stretch([t], open_then[d]), reserve(open_then[d], t)
            if got[0] and left[0]:
                t["next"], open_then[d] = got[0][t["n"]], left[1]
                break
    return {"held": held, "broken": broken, "day": day, "todos": todos, "load": load, "free": free, "usable": usable, "taken": taken,
            "window": window, "over": load - usable, "after": over, "moves": moves,
            "overdue": sum(1 for t in todos if t["due"] < day),
            "overdue_minutes": sum(t["minutes"] for t in todos if t["due"] < day), "pct": int(pct * 100)}


def fit_lines(p, brief=False):
    d, out = p["day"], []
    if not p["todos"]:
        return [] if brief else [f"Nothing of yours is due {d:%a %d-%b}."]
    head = (f"{d:%a %d-%b} has {hm(p['load'])} of to-dos due ({len(p['todos'])}"
            + (f", {p['overdue']} of them overdue" if p["overdue"] else "") + f") and {hm(p['usable'])} to do them in "
            f"({hm(p['free'])} open in {p['window'][0]:%H:%M}-{p['window'][1]:%H:%M} after {hm(p['taken'])} of "
            f"meetings, {p['pct']}% of it counted as usable)")
    # The to-dos that need one stretch (1.8.46), whether or not the hours add up
    whole = []
    for t in p["broken"]:
        tag = " [work]" if t["work"] and "[work]" not in t["title"] else ""
        whole.append(f"**{t['title']}**{tag} needs {hm(t['unbroken'])} in one stretch, and the longest open one is "
                     + (hm(t["longest"]) if t["longest"] else "none") + (
                         f"; {t['next'][0]:%a %d-%b} has it from {t['next'][0]:%H:%M}" if t["next"] else
                         "; no day in the coming week has one") + ".")
    if not brief:
        for t in p["todos"]:
            if t["n"] in p["held"]:
                a, b = p["held"][t["n"]]
                whole.append(f"**{t['title']}** needs one stretch: {a:%H:%M}-{b:%H:%M} holds it.")
    if p["over"] <= 0:
        return whole if brief else [head + ": it fits" + (", in hours." if p["broken"] else ".")] + whole
    out.append(head + f": {hm(p['over'])} too much.")
    for m in p["moves"]:
        # One move to a line (1.8.43): the work copy keeps a mixed section's [work] lines, so a personal to-do on
        # the same line as a work one went with it.
        out.append(f"Move **{m['title']}**" + (" [work]" if m["work"] and "[work]" not in m["title"] else "")
                   + f" ({hm(m['minutes'])}{'' if m['said'] else ', estimated'}) to {m['to']:%a %d-%b} "
                   f"(todo due {m['n']} {m['to']:%d-%b}).")
    if p["after"] > 0:
        out.append(f"Even then it's {hm(p['after'])} over" + (
            f": the overdue items alone need {hm(p['overdue_minutes'])}" if p["overdue_minutes"] else "")
            + ". Say which to drop or hand off.")
    out += whole
    for t in p["todos"]:
        u = t.get("usual")
        if u and t["minutes"] < u["minutes"] * 0.8:
            out.append(f"**{t['title']}**" + (" [work]" if t["work"] and "[work]" not in t["title"] else "")
                       + f" says {hm(t['minutes'])}; ones like it usually take {hm(u['minutes'])}.")
    guessed = sum(1 for t in p["todos"] if not t["said"])
    if guessed:
        out.append(f"{guessed} of the to-dos have no estimate, so each counts "
                   f"{hm(number_setting('DAYFIT_DEFAULT_MIN', 30, 5, 480))}: add one to the line (~45m, ~2h).")
    return out


def cmd_fit(argv):
    brief = bool(argv) and argv[0] == "brief"
    if brief:
        argv = argv[1:]
    when = opt(argv, "--date")
    profile = opt(argv, "--profile") or ("work" if os.name == "nt" else "personal")
    js, ics, as_json = opt(argv, "--json"), opt(argv, "--ics"), flag(argv, "--as-json")
    if argv:
        raise Fail(f"unknown: {' '.join(argv)} (kit-meetload --help)")
    try:
        day = (kd.parse_date(when) or dt.date.fromisoformat(when)) if when else today()
    except ValueError:
        raise Fail(f"not a date: {when!r}")
    if not due_todos(day):
        if as_json:
            print(json.dumps({"day": day.isoformat(), "unbroken": [], "load": 0, "free": None, "usable": None, "over": 0, "after": 0, "overdue": 0, "moves": [], "why": "nothing of yours is due"}, indent=1))
        elif not brief:
            print(f"Nothing of yours is due {day:%a %d-%b}.")
        return 0
    raw = kit_calread.read(day, day + dt.timedelta(days=8), js, ics)
    wh0, wh1, _ = working_hours()
    p = fit_plan(day, raw, profile, (wh0, wh1), kd.now() if day == today() else None)
    if as_json:
        print(json.dumps({"day": day.isoformat(), "unbroken": [
            {"n": t["n"], "title": t["title"], "minutes": t["unbroken"],
             "at": p["held"][t["n"]][0].strftime("%H:%M") if t["n"] in p["held"] else None,
             "longest_open": t.get("longest"), "next": t["next"][0].isoformat() if t.get("next") else None}
            for t in p["todos"] if t["unbroken"]], "load": p["load"], "free": p["free"], "usable": p["usable"],
                          "over": p["over"], "after": p["after"], "overdue": p["overdue"],
                          "moves": [{"n": m["n"], "title": m["title"], "minutes": m["minutes"],
                                     "to": m["to"].isoformat()} for m in p["moves"]]}, indent=1))
        return 0
    lines = fit_lines(p, brief)
    if kit_calread.incomplete() and (lines or not brief):  # 1.10: the open hours may be fewer
        lines = lines + [kit_calread.incomplete()]
    if brief and lines:
        print("A day that fits")
        for ln in lines:
            print("- " + ln)
    elif not brief:
        print(f"A day that fits, {day:%a %d-%b-%Y}:")
        for ln in lines:
            print("- " + ln)
        if p["over"] > 0:
            print("Nothing is moved until you say: `todo due N DATE` moves one.")
    return 0
