"""kit_occur: one row for each time something is on the calendar, and what it takes of a day (1.9.13).

kit_calread reads the calendar, kit_recur and kit_ics work out when a repeating meeting falls, and kit_slots fits things into what's left.
Between them each command had its own reading of a time, its own rule for one meeting met on two calendars, and its own way across
midnight. Those are here, once.

  when(text)                 a time as the calendar gives it, on this computer's clock; one written with a zone or an offset is turned to
                             it. None when it isn't a time
  row(ev)                    an event as a row: s and e (this computer's clock), title, calendar, zone (its own, when it's known), id,
                             organizer, organizer_email, place, people, mine, recurring, joined, ev (the event). None without its times
  answers(ev)                whether it takes your time at all: not an all-day event, not one you declined, not one marked free
  one(a, b)                  why two rows are one meeting, or "": kit_same's rule for two with one title and start, and two all the same
                             when they're in two places, or are two entries on one calendar that end together
  rows(raw, start, end)      the rows that touch START to END, each meeting once, in the order they start. The longer of two copies
                             stands, whichever came first, and "joined" says why
  by_day(s, e)               a span cut at each midnight, so hours after it are the next day's
  hours(spans)               how long they are together, what overlaps counted once, in hours that really pass: a night the clocks go
                             back is an hour longer than it looks

It reads nothing and changes nothing. Standard library only; the same on macOS and Windows.
"""
import datetime as dt
import re

import kit_same

ONLINE = re.compile(r"(?i)https?:|\b(zoom|teams|webex|online|google meet)\b")


def when(text):
    s = str(text or "").strip()
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T") if len(s) > 10 else s)
    except ValueError:
        return None
    return t.astimezone().replace(tzinfo=None) if t.tzinfo is not None else t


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
    s, e = when(ev.get("start")), when(ev.get("end") or ev.get("start"))
    if s is None or e is None:
        return None
    n = ev.get("attendees")
    try:
        people = len(n) if isinstance(n, list) else int(n or 0)
    except (TypeError, ValueError):                              # a list that didn't come through read(): counted as nobody, not a crash
        people = 0
    return {"s": s, "e": e, "title": str(ev.get("title") or ev.get("subject") or "").strip() or "(no title)",
            "recurring": bool(ev.get("recurring")), "people": people,
            "mine": bool(ev.get("i_organize")) or str(ev.get("my_response") or "").lower() == "organizer",
            "id": str(ev.get("id") or ev.get("uid") or ""), "organizer": who_runs(ev), "organizer_email": who_mails(ev),
            "calendar": str(ev.get("calendar") or ""), "zone": str(ev.get("zone") or ""), "place": " ".join(str(ev.get("location") or "").lower().split()),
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


def rows(raw, start, end):
    out, seen = [], {}
    for ev in raw if isinstance(raw, list) else []:
        r = row(ev) if isinstance(ev, dict) and answers(ev) else None
        if r is None or r["e"] <= r["s"] or r["s"] >= end or r["e"] <= start:
            continue
        for old in seen.setdefault((r["title"].lower(), r["s"]), []):
            why = one(old, r)
            if why:
                if r["e"] > old["e"]:                            # the longer stands, whichever came first, and its row says another was joined to it
                    old["e"] = r["e"]
                if "longer" in why:
                    old["joined"] = why
                old["people"], old["mine"] = max(old["people"], r["people"]), old["mine"] or r["mine"]
                break
        else:
            seen[(r["title"].lower(), r["s"])].append(r)
            out.append(r)
    return sorted(out, key=lambda r: r["s"])


def by_day(s, e):
    out = []
    while s.date() < e.date():
        cut = dt.datetime.combine(s.date() + dt.timedelta(days=1), dt.time(0))
        out.append((s, cut))
        s = cut
    if e > s:
        out.append((s, e))
    return out


def hours(spans):
    total, last = 0.0, None
    for s, e in sorted((s.astimezone(dt.timezone.utc), e.astimezone(dt.timezone.utc)) for s, e in spans):
        if last is None or s >= last:
            total += (e - s).total_seconds()
            last = e
        elif e > last:
            total += (e - last).total_seconds()
            last = e
    return total / 3600.0
