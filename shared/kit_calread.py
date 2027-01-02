"""kit_calread: the one way Kit's commands read the calendar (1.9.5). Four commands used to load the whole of kit-meetload for it.

  read(start, end, js=None, ics=None)   the events from START up to END (days): from a file you name, or kitcal. A list, always: a
                                        calendar that can't be read, or a file that isn't a list of events, is a Fail that says so,
                                        and never an empty day. Only what's on in those days is given, whatever a file holds (1.10)
  read(..., more=True)                  the same events, with what only two commands ask for (1.10.2): "notes" (the event's own), "series" (what
                                        its dates share), and on a date of a series that was changed by itself "moved_from" (the date it
                                        stands for) and, from an .ics file, "in_series": whether the series still has that date (None:
                                        the file doesn't say). A field the calendar didn't give isn't there
  whole_days(start, end)                the same two days as date-times, midnight to midnight
  normalize(raw, start, end, profile)   (meetings, your own blocks, spans of 12 hours or more), as rows with s, e, title
  parse_when, from_kitcal, from_ics     the parts of it, for a command that needs one

kit_recur and kit_ics say when a repeating event falls, kit_occur what each date is and takes, and kit_slots what's left (1.9.13).

It reads; it never changes a calendar. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re
import sys

import kit_daily as kd
import kit_ics
import kit_occur
import kit_recur
from kit_apps import calendar_command
from kit_occur import when as parse_when
from kit_same import events as one_event  # noqa: F401 - why two rows are one meeting (1.9.7's rule); kit_occur.one asks it

KIT = kd.KIT
DAY = dt.timedelta(days=1)


class Fail(Exception):
    pass


def whole_days(start, end):
    return dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time())


def read(start, end, js=None, ics=None, more=False):
    del UNREAD[:]
    if js:
        try:
            raw = json.loads(pathlib.Path(js).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise Fail(f"can't read {js}: {e.strerror if isinstance(e, OSError) else 'not JSON'}")
    elif ics:
        raw = from_ics(ics, *whole_days(start, end), more=more)
    else:
        raw = from_kitcal(start, end, more) if more else from_kitcal(start, end)
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise Fail("the calendar's answer isn't a list of events, so it can't be told what's on it")
    a, b = whole_days(start, end)
    raw = checked([ev for ev in raw if kit_occur.touches(ev, a, b)])      # a file kept for years gave last year's invitations as next week's (1.10, R20)
    INCOMPLETE.extend(UNREAD)
    return raw


INCOMPLETE = []              # the events of the last read() that couldn't be read in full: (title, what couldn't be)


def checked(raw):
    """Each event's own fields, looked at once, here (1.9.10, X21). An error handed back inside the list was read as an event with
    no time, and passed over, so a calendar that failed looked like a free week; and a word where the number of people goes
    stopped the command that met it. An error stops the read. An event with a field that can't be read stays, without that field,
    and is listed in INCOMPLETE so a command can say its count is short. So is one with no end that can be used (1.10): it took no
    time at all, and its evening looked free. An empty list is still an empty calendar."""
    del INCOMPLETE[:]
    for ev in raw:
        title = str(ev.get("title") or ev.get("subject") or "").strip() or "(no title)"
        if not ev.get("start") and any(ev.get(k) for k in ("error", "errors", "message", "detail")):
            said = next(str(ev[k]) for k in ("error", "errors", "message", "detail") if ev.get(k))
            raise Fail(f"the calendar answered with an error, so it can't be told what's on it: {' '.join(said.split())[:160]}")
        if not ev.get("start") or parse_when(ev.get("start")) is None:
            INCOMPLETE.append((title, "when it starts"))
        elif ev.get("end") and parse_when(ev.get("end")) is None or kit_occur.answers(ev) and not kit_occur.ends(ev)[2]:
            INCOMPLETE.append((title, "when it ends"))
        n = ev.get("attendees")
        if n is not None and not isinstance(n, list):
            try:
                if isinstance(n, bool):
                    raise ValueError
                ev["attendees"] = max(0, int(n))
            except (TypeError, ValueError):
                ev["attendees"] = 0
                INCOMPLETE.append((title, "how many people are in it"))
    return raw


def incomplete():
    """A line for whoever reads the count, or ""."""
    if not INCOMPLETE:
        return ""
    what = sorted({w for _t, w in INCOMPLETE})
    return (f"{len(INCOMPLETE)} event{'s' if len(INCOMPLETE) != 1 else ''} on the calendar couldn't be read in full ({', '.join(what)}): "
            + "; ".join(t for t, _w in INCOMPLETE[:3]) + (f" and {len(INCOMPLETE) - 3} more" if len(INCOMPLETE) > 3 else "")
            + (". One with no end to go by is counted as an hour" if "when it ends" in what else "") + ". What's counted here is short of them, so a gap may not be free.")


def kitcal_cmd():
    got = calendar_command(KIT)
    if not got:
        raise Fail("kitcal isn't installed, so the calendar can't be read (or give --json or --ics)")
    return got


def from_kitcal(start, end, more=False):
    """A calendar that fails, never answers, or answers with something that isn't a list of events is one plain Fail (1.9.7: an error
    page in place of the events showed a traceback, and so did a calendar that hung)."""
    import kit_call
    try:
        return kit_call.answer(kitcal_cmd() + ["events", "--from", start.isoformat(), "--to", (end - DAY).isoformat()] + (["--details"] if more else []), limit=CAL_LIMIT, what="the calendar", kind=list)
    except kit_call.Failed as e:
        raise Fail(str(e)) from None


def ics_time(value, params, clock=None):
    """(local time, all day, zone) for an ICS date or date-time. ZONE is what it's written in: UTC, the TZID's own, or None for a whole
    day, a time with no zone, or one in a zone that can't be told, which is read as this computer's. A zone is known by the name
    Windows gives it too, or by the rules the file carries (CLOCK, a kit_ics.Clock; 1.9.13): "Pacific Standard Time" was read as here."""
    t, whole, zid = kit_ics.ical_when(params, value)
    if t is None:
        raise ValueError(value)
    if whole or not zid:
        return t, whole, None
    if re.fullmatch(r"(?i)(?:etc/)?(?:utc|gmt|z|zulu)", zid):      # known without a zone list (Python 3.8 has none)
        zone = dt.timezone.utc
    else:
        zone = next(iter((clock or kit_ics.Clock("")).candidates(zid)), None)
    return (here(t, zone), False, zone) if zone else (t, False, None)


def here(t, zone):
    return kit_occur.local(t.replace(tzinfo=zone)) if zone else t


def ics_until(value):
    """RRULE's UNTIL as the last moment it allows. A bare date (20261130) means the whole of that day, so
    a meeting at 10:00 on the UNTIL date still counts."""
    v = value.strip()
    if len(v) == 8 and v.isdigit():
        return dt.datetime.strptime(v, "%Y%m%d") + dt.timedelta(days=1) - dt.timedelta(microseconds=1)
    return ics_time(v, {})[0]


UNREAD = []                  # what a file's events held that couldn't be worked out: (title, what). read() adds it to INCOMPLETE


def expand(ev, rule, start, end):
    """[(start, end)] of a repeating event's dates that touch START to END, by Kit's one set of rules (kit_recur; 1.9.7): daily, weekly,
    monthly (a day of the month, the second Tuesday, the last Friday, the first weekday), and yearly, with INTERVAL, COUNT, UNTIL,
    and BYMONTH. Before, a monthly rule was read as the same date every month. A rule Kit doesn't know gives the first occurrence
    only, and that is said on standard error, never passed over. So does one whose UNTIL isn't a date (1.10, X39): it stopped the report."""
    r = kit_recur.parse(rule)
    try:
        until = ics_until(r["UNTIL"]) if r.get("UNTIL") else None
    except ValueError:
        r, until = {}, None                                              # no rule at all is one kit_recur doesn't know
    # 1.9.10 (X19): a series written in another zone repeats by that zone's clock, and each date is turned to local time on its own.
    # The first start was turned to local time and that hour used for every date, so a 15:00 UTC meeting stayed at 10:00 here after
    # the clocks went forward, an hour early. Its end goes the same way (1.9.13).
    zone = ev.get("zone") if not ev.get("all_day") else None
    there = ev["start"].astimezone(zone).replace(tzinfo=None) if zone else ev["start"]
    length = (ev["end"].astimezone(zone).replace(tzinfo=None) if zone else ev["end"]) - there
    days = kit_recur.dates(r, there.date(), (end + (dt.timedelta(days=1) if zone else -dt.timedelta(microseconds=1))).date())
    if days is None:
        if ev["start"] < end:
            UNREAD.append((ev.get("title") or "(no title)", "how it repeats"))
        print(f"kit: \"{ev.get('title') or 'an event'}\" repeats by a rule Kit doesn't know ({rule[:80]}), so only its first date is counted", file=sys.stderr)
        return [(ev["start"], ev["end"])] if start <= ev["start"] < end else []
    out = []
    for d in days:
        c = dt.datetime.combine(d, there.time())
        s, e = here(c, zone), here(c + length, zone)
        if until and s > until or s >= end:
            break
        if s >= start or e > start:                                      # one that began the evening before is still on (1.9.13)
            out.append((s, e))
    return out


def ics_length(value):
    """An event's DURATION (P1D, PT1H30M), or None."""
    m = re.fullmatch(r"\+?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value.strip().upper())
    got = m and dt.timedelta(**{k: int(v) for k, v in zip(("weeks", "days", "hours", "minutes", "seconds"), m.groups()) if v})
    return got or None


def words(value):
    return re.sub(r"\\([,;\\])", r"\1", re.sub(r"\\[nN]", " ", value)).strip()


def ics_person(params):
    return params.get("CN", "").strip()


def ics_event(got, clock):
    """A VEVENT's properties as the reader's own fields. A value that can't be read is left out."""
    cur = {"exdates": set(), "exdays": set()}
    for name, lines in got.items():
        for params, value in lines:
            try:
                if name == "DTSTART":
                    cur["start"], cur["all_day"], cur["zone"] = ics_time(value, params, clock)
                    cur["tz"] = params.get("TZID", "") or ("UTC" if cur["zone"] else "")
                elif name == "DTEND":
                    cur["end"] = ics_time(value, params, clock)[0]
                elif name == "DURATION":                                 # 1.9.13: an event with a length and no end was read as an hour
                    cur["length"] = ics_length(value)
                elif name == "SUMMARY":
                    cur["title"] = words(value)
                elif name == "LOCATION":                     # 1.9.11: a place in an .ics file was passed over, so only a title could name one
                    cur["location"] = words(value)
                elif name == "DESCRIPTION":
                    cur["notes"] = words(value)
                elif name == "RRULE":
                    cur["rrule"] = value
                elif name == "EXDATE":
                    for v in value.split(","):
                        t, whole, _z = ics_time(v, params, clock)
                        if whole:
                            cur["exdays"].add(t.date())
                        else:
                            cur["exdates"].add(t)
                elif name == "RECURRENCE-ID":
                    cur["recurrence_id"] = ics_time(value, params, clock)[0]
                elif name == "UID":
                    cur["uid"] = value.strip()
                elif name == "ORGANIZER":
                    cur["organizer"] = ics_person(params) or re.sub(r"(?i)^mailto:", "", value).strip()
                    if "@" in value:                             # the address too (1.9.10, W10): two people can show one name
                        cur["organizer_email"] = re.sub(r"(?i)^mailto:", "", value).strip().lower()
                elif name == "ATTENDEE":
                    cur["attendees"] = cur.get("attendees", 0) + 1
                    cur.setdefault("replies", []).append({"name": ics_person(params), "email": re.sub(r"(?i)^mailto:", "", value).strip(),
                                                          "response": params.get("PARTSTAT", "").lower(),
                                                          **({"optional": True} if params.get("ROLE", "").upper() == "OPT-PARTICIPANT" else {})})
                elif name == "TRANSP" and value.strip().upper() == "TRANSPARENT":
                    cur["show_as"] = "free"
                elif name == "X-MICROSOFT-CDO-BUSYSTATUS" and value.strip().upper() in ("OOF", "BUSY"):
                    cur.setdefault("show_as", {"OOF": "out of office", "BUSY": "busy"}[value.strip().upper()])
                elif name == "STATUS" and value.strip().upper() == "CANCELLED":
                    cur["cancelled"] = True
            except ValueError:
                if name in ("DTSTART", "DTEND"):
                    cur["odd"] = name
    if "start" in cur:
        cur.setdefault("end", cur["start"] + (cur.get("length") or dt.timedelta(hours=1)))
    return cur


def still_in(ev, events):
    """Whether the series EV was one date of still has the date it stands for: True, False (its rule doesn't fall there any more, or the
    whole series is canceled), or None when the file can't say (the series isn't in it, or repeats by a rule Kit doesn't know)."""
    at, whole = ev["recurrence_id"], [e for e in events if e.get("uid") == ev.get("uid") and not e.get("recurrence_id") and "start" in e]
    if not ev.get("uid") or not whole:
        return None
    said = []
    for e in whole:
        if e.get("cancelled"):
            said.append(False)
        elif not e.get("rrule"):
            said.append(e["start"] == at)
        else:
            r = kit_recur.parse(e["rrule"])
            try:
                known = not r.get("UNTIL") or ics_until(r["UNTIL"])
            except ValueError:
                known = False
            if not known or kit_recur.dates(r, e["start"].date(), e["start"].date()) is None:
                return None
            first = dt.datetime.combine(at.date(), dt.time())
            on = [s for s, _e in expand(e, e["rrule"], first, first + DAY)]
            said.append(at.date() in [s.date() for s in on] if e.get("all_day") or at.time() == dt.time() else at in on)
    return any(said)


def from_ics(path, start, end, more=False):
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise Fail(f"can't read {path}: {e}")
    if not isinstance(start, dt.datetime):
        start, end = whole_days(start, end)
    clock = kit_ics.Clock(text)
    named = re.search(r"(?im)^X-WR-CALNAME[^:\n]*:(.*)$", text)
    calendar = words(named.group(1)) if named else ""
    events = [ics_event(got, clock) for got in kit_ics.ical_events(text)]
    moved = {(e.get("uid"), e["recurrence_id"]) for e in events if e.get("recurrence_id")}
    out = []
    for e in events:
        if "start" not in e or e.get("cancelled"):
            if e.get("odd") == "DTSTART" and not e.get("cancelled"):     # one whose start can't be read was passed over without a word (1.10)
                UNREAD.append((e.get("title") or "(no title)", "when it starts"))
            continue
        once = [(e["start"], e["end"])] if e["start"] < end and (e["start"] >= start or e["end"] > start) else []
        for s, till in expand(e, e["rrule"], start, end) if e.get("rrule") else once:
            if s in e["exdates"] or s.date() in e["exdays"] or (e.get("rrule") and (e.get("uid"), s) in moved):
                continue
            out.append({"title": e.get("title", ""), "start": s.isoformat(sep=" ", timespec="minutes"),
                        "end": till.isoformat(sep=" ", timespec="minutes"), "all_day": e.get("all_day", False),
                        "recurring": bool(e.get("rrule") or e.get("recurrence_id")),
                        "attendees": e.get("attendees", 0), "show_as": e.get("show_as"),
                        **({"no_end": True} if e.get("odd") else {}), **({"fold": [s.fold, till.fold]} if s.fold or till.fold else {}),
                        **({"calendar": calendar} if calendar else {}), **({"zone": e["tz"]} if e.get("tz") else {}),
                        **({"location": e["location"]} if e.get("location") else {}),
                        **({"id": f"{e['uid']}|{s.isoformat(timespec='minutes')}", "series": e["uid"]} if e.get("uid") else {}),
                        **({"organizer": e["organizer"]} if e.get("organizer") else {}),
                        **({"organizer_email": e["organizer_email"]} if e.get("organizer_email") else {}),
                        **({"replies": e["replies"]} if e.get("replies") else {}),
                        **({"notes": e.get("notes", "")} if more else {}),
                        **({"moved_from": e["recurrence_id"].isoformat(sep=" ", timespec="minutes"), "in_series": still_in(e, events)} if more and e.get("recurrence_id") else {})})
    return out


TRAVEL = re.compile(r"\b(flights?|fly|rental|pick ?up|drop ?off|reminder|hotel|check[- ]?in|check[- ]?out|travel|"
                    r"trip|depart|departs|arrive|arrives)\b", re.I)
LONG = dt.timedelta(hours=12)
CAL_LIMIT = 300                     # seconds the calendar may take to answer


def normalize(raw, start, end, profile):
    """Events inside the window that count: (meetings, own blocks, long spans), as kit_occur's rows. A timed event of 12 hours or more (a
    trip, a conference) is a span, not a meeting. What each is comes once every copy has been read (1.9.10, X22): a copy with nobody on
    it, met first, made a meeting of five your own block, and the other way round it was a meeting."""
    meetings, blocks, spans = [], [], []
    for r in kit_occur.rows(raw, start, end):
        (spans if r["e"] - r["s"] >= LONG else blocks if profile == "work" and r["people"] == 0 and not r["mine"] else meetings).append(r)
    return meetings, blocks, spans
