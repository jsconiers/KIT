"""kit_meettravel: getting between meetings (out of kit-meetload in 1.9.8): the places you've named, the drive between two of them, the events you have to be somewhere for, and the hops that are too tight. kit-errands, kit-meals and kit-meetload gap use it. The calendar is only read."""
import datetime as dt
import json
import re

import kit_daily as kd
import kit_calread
from kit_args import flag
from kit_calread import Fail, LONG, parse_when
from kit_meetbase import DAY, KIT, opt, setting, today


# ------------------------------------------------------------------ travel between appointments (1.8.41)
PLACES = kd.CONTEXT / "places.md"
ONLINE = re.compile(r"(?i)https?://|\b(?:online|virtual|teams|zoom|webex|google meet|meet\.google|phone call|by phone)\b")


def places():
    """({place: [words that find it]}, {frozenset({a, b}): minutes}) from memory/context/places.md."""
    text = kd.read(PLACES)
    where, drives, section = {}, {}, ""
    for line in text.splitlines():
        h = re.match(r"^#{1,4}\s+(.*?)\s*$", line)
        if h:
            section = h.group(1).strip().lower()
            continue
        m = re.match(r"^\s*[-*]\s+(.+?)\s*$", line)
        if not m:
            continue
        item = re.sub(r"\s+\(.*\)\s*$", "", m.group(1)).strip()
        if section.startswith("place") and ":" in item:
            name, words = item.split(":", 1)
            where[name.strip()] = [w.strip() for w in [name] + words.split(",") if w.strip()]
        elif section.startswith("drive"):
            d = re.match(r"(.+?)\s+(?:to|-|<->|and)\s+(.+?)\s*:\s*(\d+)", item)
            if d:
                drives[frozenset((d.group(1).strip().lower(), d.group(2).strip().lower()))] = int(d.group(3))
    return where, drives


def place_of(ev, where):
    """The event's place: a place's name, "online", or "" when it can't tell."""
    loc, title = str(ev.get("location") or ""), str(ev.get("title") or "")
    if loc and ONLINE.search(loc):
        return "online"
    for text in (loc, title):
        best = ""
        for name, words in where.items():
            for w in words:
                if re.search(r"(?i)(?<![\w])" + re.escape(w) + r"(?![\w])", text) and len(w) > len(best):
                    best, found = w, name
        if best:
            return found
    if not loc and ONLINE.search(title):
        return "online"
    return ""


def drive_minutes(a, b, drives):
    return drives.get(frozenset((a.lower(), b.lower())))


def travel_events(raw, start, end):
    """Timed events that count (no all-day, declined, or free ones), sorted, each with its start, end, title, and
    location."""
    out, seen = [], set()
    for ev in raw if isinstance(raw, list) else []:
        if ev.get("all_day") or str(ev.get("my_response") or "").lower() in ("declined", "decline"):
            continue
        if str(ev.get("show_as") or "").lower() == "free":
            continue
        s, e = parse_when(ev.get("start")), parse_when(ev.get("end") or ev.get("start"))
        if not s or not e or e <= s or s >= end or e <= start or e - s >= LONG:
            continue
        key = ((ev.get("title") or ev.get("subject") or "").lower(), s, e)     # one that runs longer is another meeting (1.9.4)
        if key in seen:
            continue
        seen.add(key)
        out.append({"s": s, "e": e, "title": (ev.get("title") or ev.get("subject") or "").strip() or "(no title)",
                    "location": ev.get("location") or "", "people": ev.get("attendees") or 0})
    return sorted(out, key=lambda r: r["s"])


def tight_hops(evs, where, drives, buffer_min):
    """[{a, b, from, to, drive, gap, taken, short}] for each move the same day from one place to the next where the free
    time is shorter than the drive (plus the buffer), and the count of events at no named place. An online meeting
    between the two doesn't move you, and takes its own time out of the gap (1.8.46); so does one at a place Kit
    doesn't know, since it leaves no more time for the drive."""
    hops, unknown = [], 0
    for ev in evs:
        ev["place"] = place_of(ev, where)
        unknown += ev["place"] == ""
    by_day = {}
    for ev in evs:
        by_day.setdefault(ev["s"].date(), []).append(ev)
    for day, rows in sorted(by_day.items()):
        rows.sort(key=lambda r: r["s"])
        a, between = None, []
        for b in rows:
            if b["place"] in ("", "online"):
                between.append(b)
                continue
            if a is not None and a["place"] != b["place"]:
                mins = drive_minutes(a["place"], b["place"], drives)
                gap = int((b["s"] - a["e"]).total_seconds() // 60)
                taken, at = 0, a["e"]
                for c in between:
                    s, e = max(c["s"], at), min(c["e"], b["s"])
                    if e > s:
                        taken += int((e - s).total_seconds() // 60)
                        at = e
                free = gap - taken
                if mins is not None and free < mins + buffer_min:
                    hops.append({"a": a, "b": b, "from": a["place"], "to": b["place"], "drive": mins,
                                 "need": mins + buffer_min, "gap": gap, "taken": taken,
                                 "short": mins + buffer_min - free})
            if a is None or a["place"] != b["place"] or b["e"] > a["e"]:
                a = b
            between = []
    return hops, unknown


def holds(evs, where, drives, buffer_min):
    """The drives of each day as holds for the calendar (1.9.10): [{"day", "from", "to", "s", "e", "drive", "for", "fits"}]. One before
    each appointment at a place you have to get to from the place before it, and, when places.md names a Home, the drive out to the
    day's first place and back from its last: both ways. Only where both places and the drive between them are known. "fits" is
    False when the hold would start before the appointment before it ends."""
    home = next((n for n in where if n.lower() == "home"), None)
    out, by_day = [], {}
    for ev in evs:
        ev["place"] = place_of(ev, where)
        if ev["place"] not in ("", "online"):
            by_day.setdefault(ev["s"].date(), []).append(ev)
    for day, rows in sorted(by_day.items()):
        rows.sort(key=lambda r: r["s"])
        last = None
        for i, b in enumerate(rows):
            frm, ends = (last["place"], last["e"]) if last is not None else (home, None)
            if frm and frm != b["place"]:
                mins = drive_minutes(frm, b["place"], drives)
                if mins is not None:
                    start = b["s"] - dt.timedelta(minutes=mins + buffer_min)
                    out.append({"day": day, "from": frm, "to": b["place"], "s": start, "e": b["s"], "drive": mins, "for": b["title"], "fits": ends is None or start >= ends})
            if last is None or b["e"] >= last["e"] or b["place"] != last["place"]:
                last = b
        if home and last is not None and last["place"] != home:
            mins = drive_minutes(last["place"], home, drives)
            if mins is not None:
                end = max(r["e"] for r in rows)
                out.append({"day": day, "from": last["place"], "to": home, "s": end, "e": end + dt.timedelta(minutes=mins + buffer_min), "drive": mins, "for": "the way home", "fits": True})
    return out


def holds_ics(rows):
    """The holds as a calendar file to open yourself: Kit adds nothing to a calendar."""
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Kit//travel holds//EN"]
    for i, h in enumerate(rows, 1):
        out += ["BEGIN:VEVENT", f"UID:kit-drive-{h['s']:%Y%m%dT%H%M}-{i}@kit.invalid", f"DTSTART:{h['s']:%Y%m%dT%H%M%S}", f"DTEND:{h['e']:%Y%m%dT%H%M%S}",
                f"SUMMARY:Drive: {h['from']} to {h['to']}", f"DESCRIPTION:{h['drive']} min drive\\, for {h['for']}. A hold Kit drafted; change or delete it as you like.", "END:VEVENT"]
    return "\r\n".join(out + ["END:VCALENDAR"]) + "\r\n"


def proposals(h):
    later = (h["b"]["s"] + dt.timedelta(minutes=h["short"])).strftime("%H:%M")
    earlier = (h["a"]["e"] - dt.timedelta(minutes=h["short"])).strftime("%H:%M")
    return [f"join {h['b']['title']} remotely, if it allows", f"start {h['b']['title']} at {later}",
            f"leave {h['a']['title']} at {earlier}"]


def hop_line(h, titles=True):
    a, b = h["a"], h["b"]
    gap = f"{h['gap']} min between" if h["gap"] >= 0 else f"they overlap by {-h['gap']} min"
    if h.get("taken"):
        gap += f", {h['taken']} of them in another meeting"
    what = (f"{a['title']} ({h['from']}, ends {a['e']:%H:%M}) then {b['title']} ({h['to']}, {b['s']:%H:%M})" if titles
            else f"{a['e']:%H:%M} at {h['from']} to {b['s']:%H:%M} at {h['to']}")
    return (f"{b['s']:%a %d-%b}: {what}: a {h['drive']}-min drive (with the buffer, {h['need']}), {gap}: "
            f"{h['short']} min short")


def draft_note(h, n):
    b = h["b"]
    later = (b["s"] + dt.timedelta(minutes=h["short"])).strftime("%H:%M")
    # Named for the meeting, not its place in the list, and never written over once you change it (1.8.44, R10)
    import kit_drafts
    name = re.sub(r"[^a-z0-9]+", "-", b["title"].lower()).strip("-")[:40] or "meeting"
    path = KIT / "briefs" / "drafts" / f"travel-{b['s']:%Y-%m-%d-%H%M}-{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    return kit_drafts.save(KIT, path, f"# A draft about {b['title']} ({b['s']:%a %d-%b %H:%M})\n\n"
                    f"Hi,\n\nI'm coming from another appointment that ends at {h['a']['e']:%H:%M} and it's a "
                    f"{h['drive']}-minute drive. Could I join {b['title']} remotely, or could we start at {later}?\n\n"
                    "Thank you.\n\n_Kit never sends this. Send it yourself, or not._\n")


def cmd_travel(argv):
    brief = bool(argv) and argv[0] == "brief"
    if brief:
        argv = argv[1:]
    days = int(opt(argv, "--days", "2" if brief else "7"))
    frm, js, ics = opt(argv, "--from"), opt(argv, "--json"), opt(argv, "--ics")
    draft, as_json, want_holds = flag(argv, "--draft"), flag(argv, "--as-json"), flag(argv, "--holds")
    if argv:
        raise Fail(f"unknown: {' '.join(argv)} (kit-meetload --help)")
    where, drives = places()
    if not where or not drives:
        if brief:
            return 0
        raise Fail(f"no places or drives in {PLACES} yet (kit-meetload --help shows the form)")
    try:
        start = (kd.parse_date(frm) or dt.date.fromisoformat(frm)) if frm else today()
    except ValueError:
        raise Fail(f"not a date: {frm!r}")
    end = start + dt.timedelta(days=max(1, days))
    s_dt, e_dt = dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time())
    raw = kit_calread.read(start, end, js, ics)
    try:
        buffer_min = max(0, int(setting("TRAVEL_BUFFER_MIN", "10")))
    except ValueError:
        buffer_min = 10
    if want_holds:                                        # 1.9.10: each drive as a hold, both ways; a draft, never put on the calendar
        rows = holds(travel_events(raw, s_dt, e_dt), where, drives, buffer_min)
        if as_json:
            print(json.dumps({"holds": [{"day": h["day"].isoformat(), "from": h["from"], "to": h["to"], "starts": h["s"].strftime("%H:%M"), "ends": h["e"].strftime("%H:%M"),
                                         "drive": h["drive"], "for": h["for"], "fits": h["fits"]} for h in rows]}, indent=1))
            return 0
        print(f"Drives as holds, {start:%a %d-%b} to {end - DAY:%a %d-%b} ({buffer_min} min added to each for parking and walking in):")
        if not rows:
            print("- none: no two appointments are at places with a drive between them in " + PLACES.name
                  + ("" if any(n.lower() == "home" for n in where) else '. With a place called Home there, the drive out and the drive back are held too'))
        for h in rows:
            print(f"- {h['s']:%a %d-%b %H:%M} to {h['e']:%H:%M}: {h['from']} to {h['to']} ({h['drive']} min), for {h['for']}" + ("" if h["fits"] else "  DOESN'T FIT: it starts before the appointment before it ends"))
        if draft and rows:
            import kit_drafts
            path = KIT / "briefs" / "drafts" / f"travel-holds-{start:%Y-%m-%d}.ics"
            path.parent.mkdir(parents=True, exist_ok=True)
            print(f"Drafted: {kit_drafts.save(KIT, path, holds_ics(rows)).relative_to(KIT)}. Open it to add the holds yourself; Kit put nothing on your calendar.")
        elif rows:
            print("--draft writes them as a calendar file you can open. Nothing is put on your calendar.")
        return 0
    hops, unknown = tight_hops(travel_events(raw, s_dt, e_dt), where, drives, buffer_min)
    if as_json:
        print(json.dumps({"hops": [{"day": h["b"]["s"].date().isoformat(), "from": h["from"], "to": h["to"],
                                    "ends": h["a"]["e"].strftime("%H:%M"), "starts": h["b"]["s"].strftime("%H:%M"),
                                    "drive": h["drive"], "gap": h["gap"], "taken": h["taken"], "short": h["short"]} for h in hops],
                          "unknown_places": unknown}, indent=1))
        return 0
    if brief:
        if hops:
            print("Travel between appointments")
            for h in hops:
                later = (h["b"]["s"] + dt.timedelta(minutes=h["short"])).strftime("%H:%M")
                print(f"- {hop_line(h, titles=False)}: join the second remotely or start it at {later} "
                      "(kit-meetload travel)")
        return 0
    print(f"Travel between appointments, {start:%a %d-%b} to {end - DAY:%a %d-%b} (drives from {PLACES.name}, "
          f"{buffer_min} min added for parking and walking in):")
    if not hops:
        print("- nothing tight: every move between places has the drive's time.")
    for n, h in enumerate(hops, 1):
        print(f"- {hop_line(h)}.")
        print("  " + "; or ".join(proposals(h)) + ". Change nothing until you've asked.")
        if draft:
            print(f"  drafted: {draft_note(h, n).relative_to(KIT)}")
    if unknown:
        print(f"{unknown} appointment(s) at a place not named in {PLACES.name}: add the places you drive to, and the "
              "drives between them, to check those too.")
    return 0
