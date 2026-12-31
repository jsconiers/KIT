"""kit_ics: a calendar's own text, and the clock a repeating meeting keeps (out of the Outlook reader in 1.9.8).

  ical_events(text), ical_one(event, name), ical_when(params, value), ical_zones(text)    an iCalendar text read: its events, one property,
                                       a date or a time with its zone, and the time-zone rules it carries
  zone_named(name), utc_offset(text)   a time zone by its IANA name or by the name Windows gives it, and an offset such as "+0200"
  RuleZone                             a zone made from an iCalendar VTIMEZONE's own rules, for when the computer doesn't know the name
  Clock, series_clock(...)             the wall-clock time a repeating meeting keeps through summer time, in its own zone
  zone_label(zone)                     a zone's name for a message

kit_recur says which dates a rule picks; this says what time it is there on those dates. Nothing of Outlook is in it, so the
calendar-file reader can use the same. Standard library only; the same on macOS and Windows.
"""
import datetime as dt
import re

import kit_recur
from kit_recur import month_days


UTC = dt.timezone.utc


def ical_split(line, sep):
    """LINE split at SEP outside double quotes."""
    out, cur, quoted = [], [], False
    for ch in line:
        if ch == '"':
            quoted = not quoted
        if ch == sep and not quoted:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def ical_lines(text):
    """iCalendar text's content lines, unfolded."""
    lines = []
    for ln in re.split(r"\r\n|\n|\r", text or ""):
        if ln[:1] in (" ", "\t") and lines:
            lines[-1] += ln[1:]
        else:
            lines.append(ln)
    return lines


def ical_prop(ln):
    """(NAME, {PARAM: value}, value) for one content line."""
    head, _, value = ln.partition(":") if '"' not in ln.split(":", 1)[0] else (None, None, None)
    if head is None:
        parts = ical_split(ln, ":")
        head, value = parts[0], ":".join(parts[1:])
    bits = ical_split(head, ";")
    params = {}
    for b in bits[1:]:
        k, _, v = b.partition("=")
        params[k.strip().upper()] = v.strip().strip('"')
    return bits[0].strip().upper(), params, value


def ical_events(text):
    """[{NAME: [(params, value)]}] for each VEVENT in iCalendar text, its lines unfolded."""
    out, cur, depth = [], None, 0
    for ln in ical_lines(text):
        up = ln.strip().upper()
        if up == "BEGIN:VEVENT":
            cur, depth = {}, 0
            continue
        if up == "END:VEVENT":
            if cur is not None:
                out.append(cur)
            cur = None
            continue
        if cur is None:
            continue
        if up.startswith("BEGIN:"):            # a VALARM inside the event: not the event's own lines
            depth += 1
            continue
        if up.startswith("END:"):
            depth = max(0, depth - 1)
            continue
        if depth:
            continue
        name, params, value = ical_prop(ln)
        cur.setdefault(name, []).append((params, value))
    return out


def ical_zones(text):
    """{tzid, lowercased: [observance]} from the VTIMEZONE blocks in iCalendar text; an observance is a STANDARD or
    DAYLIGHT part: {"_kind", "DTSTART", "TZOFFSETFROM", "TZOFFSETTO", "RRULE", "RDATE": [...]}."""
    zones, tzid, parts, cur = {}, None, None, None
    for ln in ical_lines(text):
        up = ln.strip().upper()
        if up == "BEGIN:VTIMEZONE":
            tzid, parts, cur = "", [], None
            continue
        if up == "END:VTIMEZONE":
            if tzid and parts:
                zones[tzid.strip().lower()] = parts
            tzid = parts = cur = None
            continue
        if parts is None:
            continue
        if up in ("BEGIN:STANDARD", "BEGIN:DAYLIGHT"):
            cur = {"_kind": up[6:], "RDATE": []}
            continue
        if up in ("END:STANDARD", "END:DAYLIGHT"):
            if cur:
                parts.append(cur)
            cur = None
            continue
        name, params, value = ical_prop(ln)
        if cur is None:
            if name == "TZID":
                tzid = value.strip().strip('"')
        elif name == "RDATE":
            cur["RDATE"] += [x for x in value.split(",") if x.strip()]
        else:
            cur[name] = value.strip()
    return zones


def ical_when(params, value):
    """(naive time, all day, zone) for a DATE or DATE-TIME value: zone is "Z" for UTC, the value's TZID, or "" (a
    floating time, or a date)."""
    v = (value or "").strip()
    if (params or {}).get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", v):
        try:
            return dt.datetime.strptime(v[:8], "%Y%m%d"), True, ""
        except ValueError:
            return None, False, ""
    m = re.fullmatch(r"(\d{8}T\d{4}(?:\d{2})?)(Z?)", v)
    if not m:
        return None, False, ""
    try:
        t = dt.datetime.strptime(m.group(1).ljust(15, "0"), "%Y%m%dT%H%M%S")
    except ValueError:
        return None, False, ""
    return t, False, "Z" if m.group(2) else (params or {}).get("TZID", "").strip().strip('"')


def ical_time(params, value):
    """(naive datetime, all day) for a DATE or DATE-TIME value: UTC ("Z") becomes this computer's local time; a TZID
    time stays the wall time of its zone (Clock turns it into local time)."""
    t, allday, zone = ical_when(params, value)
    if t is not None and zone == "Z":
        t = t.replace(tzinfo=UTC).astimezone().replace(tzinfo=None)
    return t, allday


def ical_one(ev, name):
    got = ev.get(name) or []
    return got[0] if got else ({}, "")


def parse_rrule(value):
    return kit_recur.parse(value)


# ---------------------------------------------------------------- time zones (1.8.34)
# A series' meetings are worked out in the series' own time zone, then each one is turned into this computer's time
# on its own date: a meeting set at 18:00 India time is 08:30 in New York in August and 07:30 in December. 1.8.33 kept
# Outlook's offset at the series' start all year. The zone comes from the TZID: an IANA name, or a Windows name
# ("India Standard Time") through the table below, else the VTIMEZONE rules in the same iCalendar data; for a series
# read from Outlook's recurrence record, the event's own time zone name. A zone is used only when it puts the series'
# first meeting where Outlook does; when none does, the 1.8.33 way stands (Outlook's offset, kept all year).
# Windows zone names and their IANA zones, from the Unicode CLDR's windowsZones table (territory 001); where the IANA
# name changed, the older one follows as a fallback for older tz data.
WINDOWS_ZONES = {
    "Dateline Standard Time": "Etc/GMT+12", "UTC-11": "Etc/GMT+11", "Aleutian Standard Time": "America/Adak",
    "Hawaiian Standard Time": "Pacific/Honolulu", "Marquesas Standard Time": "Pacific/Marquesas",
    "Alaskan Standard Time": "America/Anchorage", "UTC-09": "Etc/GMT+9",
    "Pacific Standard Time (Mexico)": "America/Tijuana", "UTC-08": "Etc/GMT+8",
    "Pacific Standard Time": "America/Los_Angeles", "US Mountain Standard Time": "America/Phoenix",
    "Mountain Standard Time (Mexico)": "America/Mazatlan", "Mountain Standard Time": "America/Denver",
    "Yukon Standard Time": "America/Whitehorse", "Central America Standard Time": "America/Guatemala",
    "Central Standard Time": "America/Chicago", "Easter Island Standard Time": "Pacific/Easter",
    "Central Standard Time (Mexico)": "America/Mexico_City", "Canada Central Standard Time": "America/Regina",
    "SA Pacific Standard Time": "America/Bogota", "Eastern Standard Time (Mexico)": "America/Cancun",
    "Eastern Standard Time": "America/New_York", "Haiti Standard Time": "America/Port-au-Prince",
    "Cuba Standard Time": "America/Havana", "US Eastern Standard Time": "America/Indiana/Indianapolis",
    "Turks And Caicos Standard Time": "America/Grand_Turk", "Paraguay Standard Time": "America/Asuncion",
    "Atlantic Standard Time": "America/Halifax", "Venezuela Standard Time": "America/Caracas",
    "Central Brazilian Standard Time": "America/Cuiaba", "SA Western Standard Time": "America/La_Paz",
    "Pacific SA Standard Time": "America/Santiago", "Newfoundland Standard Time": "America/St_Johns",
    "Tocantins Standard Time": "America/Araguaina", "E. South America Standard Time": "America/Sao_Paulo",
    "SA Eastern Standard Time": "America/Cayenne", "Argentina Standard Time": "America/Argentina/Buenos_Aires",
    "Greenland Standard Time": "America/Nuuk America/Godthab", "Montevideo Standard Time": "America/Montevideo",
    "Magallanes Standard Time": "America/Punta_Arenas", "Saint Pierre Standard Time": "America/Miquelon",
    "Bahia Standard Time": "America/Bahia", "UTC-02": "Etc/GMT+2", "Mid-Atlantic Standard Time": "Etc/GMT+2",
    "Azores Standard Time": "Atlantic/Azores", "Cape Verde Standard Time": "Atlantic/Cape_Verde", "UTC": "Etc/UTC",
    "Coordinated Universal Time": "Etc/UTC", "GMT Standard Time": "Europe/London",
    "Greenwich Standard Time": "Atlantic/Reykjavik", "Sao Tome Standard Time": "Africa/Sao_Tome",
    "Morocco Standard Time": "Africa/Casablanca", "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Budapest", "Romance Standard Time": "Europe/Paris",
    "Central European Standard Time": "Europe/Warsaw", "W. Central Africa Standard Time": "Africa/Lagos",
    "Jordan Standard Time": "Asia/Amman", "GTB Standard Time": "Europe/Bucharest",
    "Middle East Standard Time": "Asia/Beirut", "Egypt Standard Time": "Africa/Cairo",
    "E. Europe Standard Time": "Europe/Chisinau", "Syria Standard Time": "Asia/Damascus",
    "West Bank Standard Time": "Asia/Hebron", "South Africa Standard Time": "Africa/Johannesburg",
    "FLE Standard Time": "Europe/Kyiv Europe/Kiev", "Israel Standard Time": "Asia/Jerusalem",
    "South Sudan Standard Time": "Africa/Juba", "Kaliningrad Standard Time": "Europe/Kaliningrad",
    "Sudan Standard Time": "Africa/Khartoum", "Libya Standard Time": "Africa/Tripoli",
    "Namibia Standard Time": "Africa/Windhoek", "Arabic Standard Time": "Asia/Baghdad",
    "Turkey Standard Time": "Europe/Istanbul", "Arab Standard Time": "Asia/Riyadh",
    "Belarus Standard Time": "Europe/Minsk", "Russian Standard Time": "Europe/Moscow",
    "E. Africa Standard Time": "Africa/Nairobi", "Volgograd Standard Time": "Europe/Volgograd",
    "Iran Standard Time": "Asia/Tehran", "Arabian Standard Time": "Asia/Dubai",
    "Astrakhan Standard Time": "Europe/Astrakhan", "Azerbaijan Standard Time": "Asia/Baku",
    "Russia Time Zone 3": "Europe/Samara", "Mauritius Standard Time": "Indian/Mauritius",
    "Saratov Standard Time": "Europe/Saratov", "Georgian Standard Time": "Asia/Tbilisi",
    "Caucasus Standard Time": "Asia/Yerevan", "Afghanistan Standard Time": "Asia/Kabul",
    "West Asia Standard Time": "Asia/Tashkent", "Qyzylorda Standard Time": "Asia/Qyzylorda",
    "Ekaterinburg Standard Time": "Asia/Yekaterinburg", "Pakistan Standard Time": "Asia/Karachi",
    "India Standard Time": "Asia/Kolkata Asia/Calcutta", "Sri Lanka Standard Time": "Asia/Colombo",
    "Nepal Standard Time": "Asia/Kathmandu Asia/Katmandu", "Central Asia Standard Time": "Asia/Bishkek",
    "Bangladesh Standard Time": "Asia/Dhaka", "Omsk Standard Time": "Asia/Omsk",
    "Myanmar Standard Time": "Asia/Yangon Asia/Rangoon", "SE Asia Standard Time": "Asia/Bangkok",
    "Altai Standard Time": "Asia/Barnaul", "W. Mongolia Standard Time": "Asia/Hovd",
    "North Asia Standard Time": "Asia/Krasnoyarsk", "N. Central Asia Standard Time": "Asia/Novosibirsk",
    "Tomsk Standard Time": "Asia/Tomsk", "China Standard Time": "Asia/Shanghai",
    "North Asia East Standard Time": "Asia/Irkutsk", "Singapore Standard Time": "Asia/Singapore",
    "W. Australia Standard Time": "Australia/Perth", "Taipei Standard Time": "Asia/Taipei",
    "Ulaanbaatar Standard Time": "Asia/Ulaanbaatar", "Aus Central W. Standard Time": "Australia/Eucla",
    "Transbaikal Standard Time": "Asia/Chita", "Tokyo Standard Time": "Asia/Tokyo",
    "North Korea Standard Time": "Asia/Pyongyang", "Korea Standard Time": "Asia/Seoul",
    "Yakutsk Standard Time": "Asia/Yakutsk", "Cen. Australia Standard Time": "Australia/Adelaide",
    "AUS Central Standard Time": "Australia/Darwin", "E. Australia Standard Time": "Australia/Brisbane",
    "AUS Eastern Standard Time": "Australia/Sydney", "West Pacific Standard Time": "Pacific/Port_Moresby",
    "Tasmania Standard Time": "Australia/Hobart", "Vladivostok Standard Time": "Asia/Vladivostok",
    "Lord Howe Standard Time": "Australia/Lord_Howe", "Bougainville Standard Time": "Pacific/Bougainville",
    "Russia Time Zone 10": "Asia/Srednekolymsk", "Magadan Standard Time": "Asia/Magadan",
    "Norfolk Standard Time": "Pacific/Norfolk", "Sakhalin Standard Time": "Asia/Sakhalin",
    "Central Pacific Standard Time": "Pacific/Guadalcanal", "Russia Time Zone 11": "Asia/Kamchatka",
    "Kamchatka Standard Time": "Asia/Kamchatka", "New Zealand Standard Time": "Pacific/Auckland",
    "UTC+12": "Etc/GMT-12", "Fiji Standard Time": "Pacific/Fiji", "Chatham Islands Standard Time": "Pacific/Chatham",
    "UTC+13": "Etc/GMT-13", "Tonga Standard Time": "Pacific/Tongatapu", "Samoa Standard Time": "Pacific/Apia",
    "Line Islands Standard Time": "Pacific/Kiritimati",
}


WINDOWS_ZONES_LC = {k.lower(): v for k, v in WINDOWS_ZONES.items()}


def zone_named(name):
    """A tzinfo for an IANA zone name or a Windows one, or None when this computer's tz data doesn't know it."""
    n = (name or "").strip().strip('"').strip().lstrip("/")
    if not n:
        return None
    try:
        import zoneinfo
    except ImportError:                     # Python before 3.9: no zone data here, so the VTIMEZONE or 1.8.33's way
        return None
    for key in (WINDOWS_ZONES_LC.get(n.lower(), "").split() + [n]):
        try:
            return zoneinfo.ZoneInfo(key)
        except (KeyError, ValueError, OSError):
            continue
    return None


def utc_offset(s):
    """A TZOFFSETFROM or TZOFFSETTO value (+0530, -0400, +053000) as a timedelta, or None."""
    m = re.fullmatch(r"([+-])(\d{2})(\d{2})(\d{2})?", (s or "").strip())
    if not m:
        return None
    secs = int(m.group(2)) * 3600 + int(m.group(3)) * 60 + int(m.group(4) or 0)
    return dt.timedelta(seconds=secs if m.group(1) == "+" else -secs)


class RuleZone(dt.tzinfo):
    """A time zone from the STANDARD and DAYLIGHT parts of a VTIMEZONE: each part starts at its DTSTART, then again by
    its yearly RRULE (and at each RDATE); the part in force at a wall time is the one that started last. An hour that comes
    twice, or one the clocks skip, is told by fold, as Python's own zones do (1.9.12)."""

    def __init__(self, name, observances):
        self.name, self.parts, self._years = name, [], {}
        for o in observances:
            start, _, _ = ical_when({}, o.get("DTSTART", ""))
            to = utc_offset(o.get("TZOFFSETTO", ""))
            if start is None or to is None:
                continue
            frm = utc_offset(o.get("TZOFFSETFROM", ""))
            rule = parse_rrule(o.get("RRULE", ""))
            until = ical_when({}, rule["UNTIL"])[0] if rule.get("UNTIL") else None
            rdates = [t for t in (ical_when({}, x)[0] for x in o.get("RDATE", [])) if t is not None]
            self.parts.append({"start": start, "to": to, "from": to if frm is None else frm, "rule": rule,
                               "until": until, "rdates": rdates, "daylight": o.get("_kind") == "DAYLIGHT"})
        self.ok = bool(self.parts)
        std = [p["to"] for p in self.parts if not p["daylight"]]
        self.std = std[0] if std else (self.parts[0]["to"] if self.parts else dt.timedelta(0))

    def onsets(self, year):
        if year not in self._years:
            got = []
            for p in self.parts:
                s, rule = p["start"], p["rule"]
                if rule.get("FREQ") != "YEARLY" or year < s.year:
                    continue
                months = [int(x) for x in rule.get("BYMONTH", "").split(",") if x.strip().isdigit()] or [s.month]
                sub = {k: rule[k] for k in ("BYDAY", "BYMONTHDAY") if rule.get(k)}
                for mo in months:
                    for d in month_days(year, mo, sub, s.day):
                        t = dt.datetime.combine(dt.date(year, mo, d), s.time())
                        if t >= s and (p["until"] is None or t <= p["until"]):
                            got.append((t, p))
            self._years[year] = got
        return self._years[year]

    def changes(self, year):
        """[(the wall time a part starts, by the clock before it, the part)] that may bear on a time in YEAR."""
        once = [(t, p) for p in self.parts for t in ([] if p["rule"].get("FREQ") else [p["start"]]) + p["rdates"]]
        # A rule that ended before then still says where the clocks were left (1.10): its last two years are looked at as well.
        ended = {p["until"].year - n for p in self.parts for n in (0, 1) if p["until"] is not None and p["until"].year < year}
        return once + [x for y in sorted(ended | {year - 1, year, year + 1}) for x in self.onsets(y)]

    def part_at(self, wall, fold=0):
        """(offset, daylight) at a wall time. The clocks move by TO less FROM as a part starts: fold 0 is the time by the clock
        before the change, fold 1 by the one after it, which matters only in the hour that's repeated or skipped."""
        best = None
        for t, p in self.changes(wall.year):
            moved = p["to"] - p["from"]
            if t + (min if fold else max)(moved, dt.timedelta(0)) <= wall and (best is None or t > best[0]):
                best = (t, p)
        if best is None:                      # before every part began: the first part's offset before it
            first = min(self.parts, key=lambda p: p["start"])
            return first["from"], False
        return best[1]["to"], best[1]["daylight"]

    def utcoffset(self, d):
        return self.part_at(d.replace(tzinfo=None), d.fold)[0] if self.parts else dt.timedelta(0)

    def dst(self, d):
        if not self.parts:
            return dt.timedelta(0)
        off, daylight = self.part_at(d.replace(tzinfo=None), d.fold)
        return off - self.std if daylight else dt.timedelta(0)

    def tzname(self, d):
        return self.name

    def fromutc(self, d):
        """By the last change before that moment (1.9.12): asked of each offset in turn, the second time round of a repeated hour
        fitted none, and in London, Paris, and Sydney it came out an hour late."""
        u = d.replace(tzinfo=None, fold=0)
        if not self.parts:
            return u.replace(tzinfo=self)
        past = [(t - p["from"], p["to"]) for t, p in self.changes(u.year) if t - p["from"] <= u]
        off = max(past, key=lambda x: x[0])[1] if past else min(self.parts, key=lambda p: p["start"])["from"]
        wall = u + off
        return wall.replace(tzinfo=self, fold=int(self.part_at(wall)[0] != off))


def zone_label(z):
    return getattr(z, "key", None) or (f"{z.name}'s VTIMEZONE" if isinstance(z, RuleZone) else str(z))


class Clock:
    """A series' wall times turned into this computer's time: its own zone (ZID, with ZONE resolved, or None and an
    OFFSET from Outlook's time when no zone could be trusted), other zones (an EXDATE in UTC, say), floating times."""

    def __init__(self, ical_text, zid="", zone=None, offset=dt.timedelta(0)):
        self.defs = ical_zones(ical_text)
        self.zid, self.zone, self.offset, self._cands = zid or "", zone, offset, {}

    def candidates(self, zid):
        """The zones a TZID may mean, most trusted first: its name (IANA or Windows), then its VTIMEZONE."""
        key = (zid or "").strip().lower()
        if key not in self._cands:
            got = []
            z = zone_named(zid)
            if z is not None:
                got.append(z)
            obs = self.defs.get(key)
            if obs:
                rz = RuleZone(zid.strip(), obs)
                if rz.ok:
                    got.append(rz)
            self._cands[key] = got
        return self._cands[key]

    def local(self, t, zid=None):
        """T, a wall time in zone ZID ("Z", a TZID, "" for floating; the series' own by default), in this computer's
        time; None when its zone isn't known here."""
        zid = self.zid if zid is None else zid
        if not zid:
            return t if self.zid else t + self.offset
        if zid == "Z":
            return t.replace(tzinfo=UTC).astimezone().replace(tzinfo=None)
        if zid.strip().lower() == self.zid.strip().lower():
            if self.zone is not None:
                return t.replace(tzinfo=self.zone).astimezone().replace(tzinfo=None)
            return t + self.offset
        cands = self.candidates(zid)
        return t.replace(tzinfo=cands[0]).astimezone().replace(tzinfo=None) if cands else None


def series_clock(ical_text, zid, wall, local_start, allday, info):
    """The Clock for a series whose first meeting is WALL in zone ZID, which Outlook shows at LOCAL_START."""
    clock = Clock(ical_text, zid)
    if allday or not zid:
        if not allday and local_start is not None and abs(local_start - wall) <= dt.timedelta(hours=26):
            clock.offset = local_start - wall      # a floating series: where Outlook puts it, as 1.8.33 had it
        info["zone"] = "all day" if allday else "floating (this computer's time)"
        return clock
    if zid == "Z":
        clock.zone = UTC
        info["zone"] = "UTC"
        return clock
    cands = clock.candidates(zid)
    near = local_start is not None and abs(local_start - wall) <= dt.timedelta(hours=26)
    for z in cands:
        if not near or abs(wall.replace(tzinfo=z).astimezone().replace(tzinfo=None) - local_start) < \
                dt.timedelta(minutes=1):
            clock.zone = z
            info["zone"] = f"{zid} ({zone_label(z)})"
            return clock
    if near:                                     # no zone puts the first meeting where Outlook does: 1.8.33's way
        clock.offset = local_start - wall
        info["zone"] = (f"{zid}: " + ("its zone doesn't put the first meeting where Outlook does" if cands else
                                      "not a zone this computer knows") + ", so Outlook's offset at the start")
    else:
        info["zone"] = f"{zid}: not a zone this computer knows, so its own clock"
    return clock
