"""kit_occur: one row for each time something is on the calendar, and what it takes of a day (1.9.13).

kit_calread reads the calendar, kit_recur and kit_ics work out when a repeating meeting falls, and kit_slots fits things into what's left.
Between them each command had its own reading of a time, its own rule for one meeting met on two calendars, and its own way across
midnight. Those are here, once.

  when(text)                 a time as the calendar gives it, on this computer's clock; one written with a zone or an offset is turned to
                             it. None when it isn't a time
  local(t)                   a time with a zone, on this computer's clock with the zone left off. In the hour that comes twice when the
                             clocks go back, the second one is marked (Python's fold), so what's between two times stays right
  ends(ev)                   (start, end, sure) of an event. SURE is False when it gives no end that can be used (none, a word, or one
                             before its start): it's then taken to be an hour, never no time at all (1.10). None without its start
  touches(ev, start, end)    whether an event is on between two date-times. One whose start can't be read is, so it can be said
  row(ev)                    an event as a row: s and e (this computer's clock), title, calendar, calendars (all it was found on), zone
                             (its own, when it's known), id, organizer, organizer_email, place, people, mine, recurring, joined,
                             guess (its end isn't known), ev (the event). None without its start
  answers(ev)                whether it takes your time at all: not an all-day event, not one you declined, not one marked free
  one(a, b)                  why two rows are one meeting, or "": kit_same's rule for two with one title and start, and two all the same
                             when they're in two places, or are two entries on one calendar that end together
  rows(raw, start, end)      the rows that touch START to END, each meeting once, in the order they start. The longer of two copies
                             stands, whichever came first, and "joined" says why. The answer doesn't depend on which came first
  by_day(s, e)               a span cut at each midnight, so hours after it are the next day's
  hours(spans)               how long they are together, what overlaps counted once, in hours that really pass: a night the clocks go
                             back is an hour longer than it looks

It reads nothing and changes nothing. Standard library only; the same on macOS and Windows.
"""
import datetime as dt
import re

import kit_same

HOUR = dt.timedelta(hours=1)
ONLINE = re.compile(r"(?i)https?:|\b(zoom|teams|webex|online|google meet)\b")


def when(text):
    s = str(text or "").strip()
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T") if len(s) > 10 else s)
    except ValueError:
        return None
    return local(t) if t.tzinfo is not None else t


def _utc(t):
    return t.astimezone(dt.timezone.utc)


def local(t):
    n = t.astimezone().replace(tzinfo=None, fold=0)
    return n if _utc(n) == _utc(t) else n.replace(fold=1)


def twice(t):
    """Whether a local time comes twice: it's in the hour the clocks go back over."""
    return _utc(t.replace(fold=1)) > _utc(t.replace(fold=0))


def after(s, e):
    """Whether E is later than S. On the clock's face 01:30 isn't after 01:30, and in the hour that comes twice it can be."""
    return e > s or bool(e.fold) and not s.fold and _utc(e) > _utc(s)


def ends(ev):
    s, e = when(ev.get("start")), when(ev.get("end"))
    if s is None:
        return None
    marks = ev.get("fold")                                       # which of the two hours each time is in, from a file that says (kit_calread.from_ics)
    if isinstance(marks, (list, tuple)) and len(marks) == 2:
        s, e = s.replace(fold=1 if marks[0] else 0), e and e.replace(fold=1 if marks[1] else 0)
    elif e is not None and e <= s and not ev.get("all_day") and not s.fold and not e.fold and s - e < HOUR and twice(s) and twice(e):
        e = e.replace(fold=1)                                    # 01:30 to 01:30 on that night, as the calendar's own program writes it, is an hour
    if e is None or e < s and not after(s, e) or ev.get("no_end"):
        return s, s + HOUR, False
    return s, e, True


def touches(ev, start, end):
    got = ends(ev)
    if got is None:
        return True
    s, e, _sure = got
    if ev.get("all_day"):                                        # its last day may be given as itself or as the day after: either is let in
        return s < end and max(s, e).date() >= start.date()
    return s < end and (s >= start or e > start)


def answers(ev):
    return not (ev.get("all_day") or str(ev.get("my_response") or "").lower() in ("declined", "decline") or str(ev.get("show_as") or "").lower() == "free")


def who_mails(ev):
    """An event's organizer's address, "" when it gives none (1.9.10, W10): two people can show one name."""
    o = ev.get("organizer")
    at = re.search(r"[\w.+-]+@[\w.-]+\w", " ".join([str(ev.get("organizer_email") or ""), str(o.get("email") or "") if isinstance(o, dict) else str(o or "")]))
    return at.group(0).lower() if at else ""


def who_runs(ev):
    """An event's organizer as a name to compare, "" when it doesn't say."""
    o = ev.get("organizer")
    o = o.get("name") or o.get("email") or "" if isinstance(o, dict) else str(o or "")
    return re.sub(r"\s*<[^>]*>", "", o).strip().lower()


def row(ev):
    got = ends(ev)
    if got is None:
        return None
    s, e, sure = got
    n = ev.get("attendees")
    try:
        people = len(n) if isinstance(n, list) else int(n or 0)
    except (TypeError, ValueError):                              # a list that didn't come through read(): counted as nobody, not a crash
        people = 0
    return {"s": s, "e": e, "title": str(ev.get("title") or ev.get("subject") or "").strip() or "(no title)",
            "recurring": bool(ev.get("recurring")), "people": people,
            "mine": bool(ev.get("i_organize")) or str(ev.get("my_response") or "").lower() == "organizer",
            "id": str(ev.get("id") or ev.get("uid") or ""), "organizer": who_runs(ev), "organizer_email": who_mails(ev),
            "calendar": str(ev.get("calendar") or ""), "calendars": [str(ev.get("calendar") or "")], "guess": not sure, "zone": str(ev.get("zone") or ""), "place": " ".join(str(ev.get("location") or "").lower().split()),
            "joined": "", "ev": ev}


def one(a, b):
    if a["id"] and a["id"] == b["id"]:
        return kit_same.events(a, b)
    x, y = a["place"], b["place"]
    if x and y and x not in y and y not in x and not ONLINE.search(x) and not ONLINE.search(y):
        return ""                                                # two visits at one hour in two places (1.9.10, X28)
    if a["id"] and b["id"] and a["calendar"].lower() == b["calendar"].lower() and a["e"] == b["e"]:
        return ""                                                # two entries on one calendar
    return kit_same.events(a, b)


ENDS = "one title and start, and only one of them says when it ends"


def rows(raw, start, end):
    out, seen = [], {}
    for ev in raw if isinstance(raw, list) else []:
        r = row(ev) if isinstance(ev, dict) and answers(ev) else None
        if r is None or not after(r["s"], r["e"]) or r["s"] >= end or r["e"] <= start:
            continue
        here = seen.setdefault((r["title"].lower(), r["s"], r["s"].fold), [])
        for old, copies in here:
            whys = [one(c, r) for c in copies]                   # against every copy joined so far, not only the first one read (1.10)
            if all(whys):
                copies.append(dict(r))
                if old["guess"] and not r["guess"]:              # one copy knows when it ends, and the other doesn't (1.10)
                    old["e"], old["guess"], why = r["e"], False, ENDS
                elif r["guess"] and not old["guess"]:
                    why = ENDS
                else:
                    if after(old["e"], r["e"]):                  # the longer stands, whichever came first, and its row says another was joined to it
                        old["e"] = r["e"]
                    why = next((w for w in whys if "longer" in w), "")
                old["joined"] = why or old["joined"] or whys[0]                 # every row made of two says why (1.10.1); it did only when one was longer
                old["people"], old["mine"], old["recurring"] = max(old["people"], r["people"]), old["mine"] or r["mine"], old["recurring"] or r["recurring"]
                old["calendars"] += [c for c in r["calendars"] if c not in old["calendars"]]
                break
        else:
            here.append((r, [dict(r)]))
            out.append(r)
    return sorted(out, key=lambda r: r["s"])


def by_day(s, e):
    out = []
    while s.date() < e.date():
        cut = dt.datetime.combine(s.date() + dt.timedelta(days=1), dt.time(0))
        out.append((s, cut))
        s = cut
    if after(s, e):
        out.append((s, e))
    return out


def hours(spans):
    total, last = 0.0, None
    for s, e in sorted((_utc(s), _utc(e)) for s, e in spans):
        if last is None or s >= last:
            total += (e - s).total_seconds()
            last = e
        elif e > last:
            total += (e - last).total_seconds()
            last = e
    return total / 3600.0
