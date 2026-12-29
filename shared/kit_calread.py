"""kit_calread: the one way Kit's commands read the calendar (1.9.5). Four commands used to load the whole of kit-meetload for it.

  read(start, end, js=None, ics=None)   the events from START up to END (days): from a file you name, or kitcal. A list, always: a
                                        calendar that can't be read, or a file that isn't a list of events, is a Fail that says so,
                                        and never an empty day
  whole_days(start, end)                the same two days as date-times, midnight to midnight
  normalize(raw, start, end, profile)   (meetings, your own blocks, spans of 12 hours or more), as rows with s, e, title
  parse_when, from_kitcal, from_ics     the parts of it, for a command that needs one

It reads; it never changes a calendar. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re
import sys

import kit_daily as kd
import kit_logs
import kit_recur
from kit_apps import calendar_command

KIT = kd.KIT
DAY = dt.timedelta(days=1)


class Fail(Exception):
    pass


def whole_days(start, end):
    return dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time())


def read(start, end, js=None, ics=None):
    if js:
        try:
            raw = json.loads(pathlib.Path(js).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise Fail(f"can't read {js}: {e.strerror if isinstance(e, OSError) else 'not JSON'}")
    elif ics:
        raw = from_ics(ics, *whole_days(start, end))
    else:
        raw = from_kitcal(start, end)
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise Fail("the calendar's answer isn't a list of events, so it can't be told what's on it")
    return checked(raw)


INCOMPLETE = []              # the events of the last read() that couldn't be read in full: (title, what couldn't be)


def checked(raw):
    """Each event's own fields, looked at once, here (1.9.10, X21). An error handed back inside the list was read as an event with
    no time, and passed over, so a calendar that failed looked like a free week; and a word where the number of people goes
    stopped the command that met it. An error stops the read. An event with a field that can't be read stays, without that field,
    and is listed in INCOMPLETE so a command can say its count is short. An empty list is still an empty calendar."""
    del INCOMPLETE[:]
    for ev in raw:
        title = str(ev.get("title") or ev.get("subject") or "").strip() or "(no title)"
        if not ev.get("start") and any(ev.get(k) for k in ("error", "errors", "message", "detail")):
            said = next(str(ev[k]) for k in ("error", "errors", "message", "detail") if ev.get(k))
            raise Fail(f"the calendar answered with an error, so it can't be told what's on it: {' '.join(said.split())[:160]}")
        if not ev.get("start") or parse_when(ev.get("start")) is None:
            INCOMPLETE.append((title, "when it starts"))
        elif ev.get("end") and parse_when(ev.get("end")) is None:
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
            + ". What's counted here is short of them, so a gap may not be free.")


def parse_when(s):
    s = str(s or "").strip()
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T") if len(s) > 10 else s)
    except ValueError:
        return None
    if isinstance(t, dt.datetime) and t.tzinfo is not None:
        t = t.astimezone().replace(tzinfo=None)
    return t


def kitcal_cmd():
    got = calendar_command(KIT)
    if not got:
        raise Fail("kitcal isn't installed, so the calendar can't be read (or give --json or --ics)")
    return got


def from_kitcal(start, end):
    """A calendar that fails, never answers, or answers with something that isn't a list of events is one plain Fail (1.9.7: an error
    page in place of the events showed a traceback, and so did a calendar that hung)."""
    import kit_call
    try:
        return kit_call.answer(kitcal_cmd() + ["events", "--from", start.isoformat(), "--to", (end - DAY).isoformat()], limit=CAL_LIMIT, what="the calendar", kind=list)
    except kit_call.Failed as e:
        raise Fail(str(e)) from None


def unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def ics_time(value, params):
    """(local time, all day) for an ICS date or date-time. A UTC time (…Z) or one with a TZID is turned into
    this computer's local time; a time with neither is already local ("floating")."""
    v = value.strip()
    if "VALUE=DATE" in params.upper() and len(v) == 8:
        return dt.datetime.strptime(v, "%Y%m%d"), True
    utc = v.endswith("Z")
    t = dt.datetime.strptime(v.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    zone = re.search(r"TZID=\"?([^\";:]+)", params, re.I)
    if utc or zone and re.fullmatch(r"(?i)(?:etc/)?(?:utc|gmt|z|zulu)", zone.group(1).strip()):      # known without a zone list (Python 3.8 has none)
        t = t.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    elif zone:
        try:
            from zoneinfo import ZoneInfo
            t = t.replace(tzinfo=ZoneInfo(zone.group(1).strip())).astimezone().replace(tzinfo=None)
        except Exception:  # noqa: BLE001 - an unknown zone name (a Windows one, say): read the time as local
            kit_logs.note()
            pass
    return t, False


def ics_zone(value, params):
    """The zone an ICS date-time is written in, or None for one that's local, a whole day, or in a zone this Python can't name."""
    if "VALUE=DATE" in params.upper() and len(value.strip()) == 8:
        return None
    zone = re.search(r"TZID=\"?([^\";:]+)", params, re.I)
    if value.strip().endswith("Z") or zone and re.fullmatch(r"(?i)(?:etc/)?(?:utc|gmt|z|zulu)", zone.group(1).strip()):
        return dt.timezone.utc
    if zone:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(zone.group(1).strip())
        except Exception:  # noqa: BLE001 - quiet: an unknown zone is read as local, and ics_time has noted it
            return None
    return None


def ics_until(value):
    """RRULE's UNTIL as the last moment it allows. A bare date (20261130) means the whole of that day, so
    a meeting at 10:00 on the UNTIL date still counts."""
    v = value.strip()
    if len(v) == 8 and v.isdigit():
        return dt.datetime.strptime(v, "%Y%m%d") + dt.timedelta(days=1) - dt.timedelta(microseconds=1)
    return ics_time(v, "")[0]


UNKNOWN = []                 # the rules of repeating events this couldn't work out, for a command that wants to say so itself


def expand(ev, rule, start, end):
    """Occurrence starts of a repeating event inside [start, end), by Kit's one set of rules (kit_recur; 1.9.7): daily, weekly,
    monthly (a day of the month, the second Tuesday, the last Friday, the first weekday), and yearly, with INTERVAL, COUNT, UNTIL,
    and BYMONTH. Before, a monthly rule was read as the same date every month. A rule Kit doesn't know gives the first occurrence
    only, and that is said on standard error, never passed over."""
    first, r = ev["start"], kit_recur.parse(rule)
    until = ics_until(r["UNTIL"]) if r.get("UNTIL") else None
    # 1.9.10 (X19): a series written in another zone repeats by that zone's clock, and each date is turned to local time on its own.
    # The first start was turned to local time and that hour used for every date, so a 15:00 UTC meeting stayed at 10:00 here after
    # the clocks went forward, an hour early.
    zone = ev.get("zone") if not ev.get("all_day") else None
    there = first.astimezone().astimezone(zone) if zone else first
    days = kit_recur.dates(r, there.date(), (end + (dt.timedelta(days=1) if zone else -dt.timedelta(microseconds=1))).date())
    if days is None:
        UNKNOWN.append((ev.get("title", ""), rule))
        print(f"kit: \"{ev.get('title') or 'an event'}\" repeats by a rule Kit doesn't know ({rule[:80]}), so only its first date is counted", file=sys.stderr)
        return [first] if start <= first < end else []
    out = []
    for d in days:
        c = dt.datetime.combine(d, there.time())
        if zone:
            c = c.replace(tzinfo=zone).astimezone().replace(tzinfo=None)
        if until and c > until or c >= end:
            break
        if c >= start:
            out.append(c)
    return out


def from_ics(path, start, end):
    try:
        lines = unfold(pathlib.Path(path).read_text(encoding="utf-8", errors="replace"))
    except OSError as e:
        raise Fail(f"can't read {path}: {e}")
    events, cur = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            cur = {"exdates": []}
        elif line == "END:VEVENT" and cur is not None:
            events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            name = name.upper()
            try:
                if name == "DTSTART":
                    cur["start"], cur["all_day"] = ics_time(value, params)
                    cur["zone"] = ics_zone(value, params)
                elif name == "DTEND":
                    cur["end"] = ics_time(value, params)[0]
                elif name == "SUMMARY":
                    cur["title"] = value.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").strip()
                elif name == "LOCATION":                     # 1.9.11: a place in an .ics file was passed over, so only a title could name one
                    cur["location"] = re.sub(r"\\([,;\\])", r"\1", re.sub(r"\\[nN]", " ", value)).strip()
                elif name == "RRULE":
                    cur["rrule"] = value
                elif name == "EXDATE":
                    cur["exdates"] += [ics_time(v, params)[0] for v in value.split(",")]
                elif name == "RECURRENCE-ID":
                    cur["recurrence_id"] = ics_time(value, params)[0]
                elif name == "UID":
                    cur["uid"] = value.strip()
                elif name == "ORGANIZER":
                    cn = re.search(r'(?i)(?:^|;)CN=(?:"([^"]*)"|([^;]*))', params)
                    cur["organizer"] = ((cn.group(1) or cn.group(2) or "") if cn else "").strip() or re.sub(r"(?i)^mailto:", "", value).strip()
                    if "@" in value:                             # the address too (1.9.10, W10): two people can show one name
                        cur["organizer_email"] = re.sub(r"(?i)^mailto:", "", value).strip().lower()
                elif name == "ATTENDEE":
                    cur["attendees"] = cur.get("attendees", 0) + 1
                    cn = re.search(r'(?i)(?:^|;)CN=(?:"([^"]*)"|([^;]*))', params)
                    answer = re.search(r"(?i)(?:^|;)PARTSTAT=([^;]*)", params)
                    cur.setdefault("replies", []).append({
                        "name": (cn.group(1) or cn.group(2) or "") if cn else "",
                        "email": re.sub(r"(?i)^mailto:", "", value).strip(),
                        "response": answer.group(1).lower() if answer else ""})
                elif name == "TRANSP" and value.strip().upper() == "TRANSPARENT":
                    cur["show_as"] = "free"
                elif name == "X-MICROSOFT-CDO-BUSYSTATUS" and value.strip().upper() in ("OOF", "BUSY"):
                    cur.setdefault("show_as", {"OOF": "out of office", "BUSY": "busy"}[value.strip().upper()])
                elif name == "STATUS" and value.strip().upper() == "CANCELLED":
                    cur["cancelled"] = True
            except ValueError:
                continue
    moved = {(e.get("uid"), e["recurrence_id"]) for e in events if e.get("recurrence_id")}
    out = []
    for e in events:
        if "start" not in e or e.get("cancelled"):
            continue
        length = (e.get("end") or e["start"] + dt.timedelta(hours=1)) - e["start"]
        starts = expand(e, e["rrule"], start, end) if e.get("rrule") else [e["start"]]
        for s in starts:
            if s in e["exdates"] or (e.get("rrule") and (e.get("uid"), s) in moved):
                continue
            out.append({"title": e.get("title", ""), "start": s.isoformat(sep=" ", timespec="minutes"),
                        "end": (s + length).isoformat(sep=" ", timespec="minutes"), "all_day": e.get("all_day", False),
                        "recurring": bool(e.get("rrule") or e.get("recurrence_id")),
                        "attendees": e.get("attendees", 0), "show_as": e.get("show_as"),
                        **({"location": e["location"]} if e.get("location") else {}),
                        **({"id": f"{e['uid']}|{s.isoformat(timespec='minutes')}", "series": e["uid"]} if e.get("uid") else {}),
                        **({"organizer": e["organizer"]} if e.get("organizer") else {}),
                        **({"organizer_email": e["organizer_email"]} if e.get("organizer_email") else {}),
                        **({"replies": e["replies"]} if e.get("replies") else {})})
    return out


TRAVEL = re.compile(r"\b(flights?|fly|rental|pick ?up|drop ?off|reminder|hotel|check[- ]?in|check[- ]?out|travel|"
                    r"trip|depart|departs|arrive|arrives)\b", re.I)
LONG = dt.timedelta(hours=12)
CAL_LIMIT = 300                     # seconds the calendar may take to answer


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


from kit_same import events as one_event  # noqa: E402 - why two rows are one meeting (1.9.7's rule; with the other kinds since 1.9.8)


def normalize(raw, start, end, profile):
    """Events inside the window that count: (meetings, own blocks, long spans). Each is a dict with s, e, title,
    and so on. A timed event of 12 hours or more (a trip, a conference) is a span, not a meeting, and the same
    event on two calendars counts once: one_event() says when two are one, and a row's "joined" why its end was taken
    from another."""
    meetings, blocks, spans, seen, rows = [], [], [], {}, []
    for ev in raw if isinstance(raw, list) else []:
        if ev.get("all_day"):
            continue
        if str(ev.get("my_response") or "").lower() in ("declined", "decline"):
            continue
        if str(ev.get("show_as") or "").lower() == "free":
            continue
        s, e = parse_when(ev.get("start")), parse_when(ev.get("end") or ev.get("start"))
        if not s or not e or e <= s or s >= end or e <= start:
            continue
        n = ev.get("attendees")
        try:
            people = len(n) if isinstance(n, list) else int(n or 0)
        except (TypeError, ValueError):                              # a list that didn't come through read(): counted as nobody, not a crash
            people = 0
        row = {"s": s, "e": e, "title": (ev.get("title") or ev.get("subject") or "").strip() or "(no title)",
               "recurring": bool(ev.get("recurring")), "people": people,
               "mine": bool(ev.get("i_organize")) or str(ev.get("my_response") or "").lower() == "organizer",
               "id": str(ev.get("id") or ev.get("uid") or ""), "organizer": who_runs(ev), "organizer_email": who_mails(ev), "calendar": str(ev.get("calendar") or ""), "joined": ""}
        key, twin = (row["title"].lower(), s), None
        for old in seen.get(key, []):
            why = one_event(old, row)
            if why:
                twin = old
                if row["e"] > old["e"]:                              # the longer stands, whichever came first, and its row says another was joined to it
                    old["e"] = row["e"]
                if "longer" in why:
                    old["joined"] = why
                old["people"], old["mine"] = max(old["people"], people), old["mine"] or row["mine"]
                break
        if twin is not None:
            continue
        seen.setdefault(key, []).append(row)
        rows.append(row)
    # What each is, once every copy has been read (1.9.10, X22): a copy with nobody on it, met first, made a meeting of five your own
    # block, and the other way round it was a meeting.
    for row in rows:
        if row["e"] - row["s"] >= LONG:
            spans.append(row)
        elif profile == "work" and row["people"] == 0 and not row["mine"]:
            blocks.append(row)
        else:
            meetings.append(row)
    by = lambda r: r["s"]  # noqa: E731
    return sorted(meetings, key=by), sorted(blocks, key=by), sorted(spans, key=by)
