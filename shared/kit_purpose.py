"""kit_purpose: invitations that don't say why (1.9.6), for kit-meetprep purpose: no reason, no decision, no time to prepare.

  why(ev)       what an invitation lacks: "a reason", "what's to be decided", "time to prepare", or [] when it says enough
  ask(rows)     a short note to each organizer, for you to send or not

It goes by the title, and by the notes when the calendar gives them. One you organize, a one-to-one, and one with nobody else on it
are left alone. Standard library only.
"""
import datetime as dt
import re

PLAIN = re.compile(r"(?i)\b(?:sync|catch[- ]?up|check[- ]?in|touch ?base|connect|chat|call|meeting|discussion|discuss|follow[- ]?up|quick|time|hold|placeholder|tbd|session|with|and|the|a|re|weekly|biweekly|monthly|"
                   r"team|review|update|\d+|min|mins|minutes)\b|[\W_]+")
DECIDE = re.compile(r"(?i)\b(?:decid\w*|decision|approv\w*|choose|pick|agree|sign[- ]?off|vote|go/no[- ]go|select)\b")
AGENDA = re.compile(r"(?im)^\s*(?:agenda|purpose|goal|objective|outcome|topics?)\b|^\s*(?:[-*\u2022]|\d+[.)])\s+\S")
LINKS = re.compile(r"(?i)https?://\S+|\bmeeting id:.*|\bpasscode:.*|\bdial[- ]?in.*|join (?:zoom|microsoft teams|the) meeting.*|_{5,}")


def people(ev):
    n = ev.get("attendees")
    return len(n) if isinstance(n, list) else int(n or 0)


def why(ev, now=None):
    title = str(ev.get("title") or ev.get("subject") or "")
    notes = ev.get("notes") if ev.get("notes") is not None else ev.get("body") if ev.get("body") is not None else ev.get("description")
    said = LINKS.sub(" ", str(notes or ""))
    topic = PLAIN.sub(" ", title).split()
    out = []
    if len(topic) < 1 and len(said.split()) < 6:
        out.append("a reason")
    if not DECIDE.search(f"{title} {said}") and not AGENDA.search(said) and (notes is not None or not topic):
        out.append("what's to be decided")
    made = ev.get("created")
    try:
        lead = dt.datetime.fromisoformat(str(ev["start"])[:16]) - dt.datetime.fromisoformat(str(made)[:16]) if made else None
    except (ValueError, KeyError):
        lead = None
    if lead is not None and lead < dt.timedelta(hours=24) and re.search(r"(?i)\b(?:review|read|come prepared|attached|deck|draft)\b", f"{title} {said}"):
        out.append("time to prepare")
    return out if "a reason" in out or "time to prepare" in out or notes is not None and len(out) and not topic else []


def series_of(ev):
    """What makes two invitations one thing to ask about: the series they belong to, by the calendar's own word, else the title and who
    sent it (1.9.7). The title alone was used, so a second person's "Quick call" was never listed, and never got a question."""
    series = str(ev.get("series") or (str(ev.get("id")).split("|")[0] if ev.get("recurring") and ev.get("id") else "")).strip()
    title = str(ev.get("title") or ev.get("subject") or "").strip().lower()
    return ("series", series, title) if series else ("title", title, str(ev.get("organizer") or "").split("<")[0].strip().lower())


def rows_of(events, now):
    out, seen = [], {}
    for ev in sorted(events, key=lambda e: str(e.get("start"))):
        if ev.get("all_day") or people(ev) < 2 or ev.get("i_organize") or str(ev.get("my_response") or "").lower() in ("organizer", "declined", "decline"):
            continue
        title = str(ev.get("title") or ev.get("subject") or "").strip()
        lack = why(ev, now)
        if not lack:
            continue
        key, start = series_of(ev), str(ev["start"])[:16].replace("T", " ")
        if key in seen:                                         # one row for a series, which says how many dates it stands for
            if start not in seen[key]["dates"]:
                seen[key]["dates"].append(start)
            continue
        seen[key] = {"title": title or "(no title)", "start": start, "lacks": lack, "organizer": str(ev.get("organizer") or "").split("<")[0].strip(), "dates": [start]}
        out.append(seen[key])
    return out


def more(r):
    """" (and 2 more dates)" for a row that stands for several."""
    n = len(r.get("dates") or []) - 1
    return f" (and {n} more date{'s' if n > 1 else ''})" if n > 0 else ""


def ask(r):
    want = {"a reason": "what it's for", "what's to be decided": "what we need to decide", "time to prepare": "what I should read first"}
    need = [want[x] for x in r["lacks"]]
    return (f"Hi{' ' + r['organizer'].split(',')[-1].split()[0] if r['organizer'] else ''}, I have \"{r['title']}\" on {r['start']}{more(r)}. Could you tell me "
            + (", ".join(need[:-1]) + " and " + need[-1] if len(need) > 1 else need[0]) + "? I'd like to come ready, or send the right person.")


def cmd(argv):
    """kit-meetprep purpose [--days 7] [--json FILE | --ics FILE] [--write]"""
    import kit_calread
    import kit_daily as kd
    import kit_desk as desk
    days = desk.number(desk.opt(argv, "--days", "7"), "--days", 1, 60, True)
    js, ics, write = desk.opt(argv, "--json"), desk.opt(argv, "--ics"), desk.flag(argv, "--write")
    desk.done(argv, "kit-meetprep purpose [--days 7] [--write]")
    t = kd.today()
    raw = kit_calread.read(t, t + dt.timedelta(days=days), js, ics)
    rows = rows_of([e for e in raw if e.get("start")], t)
    known = any(e.get(k) is not None for e in raw for k in ("notes", "body", "description"))
    if not rows:
        print(f"Every invitation in the next {days} days says why." + ("" if known or not raw else " Going by their titles: this calendar doesn't give their notes."))
        return 0
    print(f"{desk.plural(len(rows), 'invitation')} in the next {days} days without much said" + ("" if known else " (by the titles: this calendar doesn't give their notes, so look before you ask)") + ":")
    for r in rows:
        print(f"  {r['start']}  {r['title']}" + (f", from {r['organizer']}" if r["organizer"] and sum(1 for x in rows if x["title"].lower() == r["title"].lower()) > 1 else "") + more(r)
              + f": doesn't say {' or '.join(x if x != 'time to prepare' else 'how you would prepare' for x in r['lacks'])}")
    if write:
        p = desk.draft(f"invitations-{t.isoformat()}", "# Notes to organizers\n\nDrafts. Send the ones you want, yourself.\n\n" + "\n\n".join(ask(r) for r in rows) + "\n")
        print(f"A note to each organizer is drafted in {p}. Nothing was sent.")
    else:
        print("--write drafts a note to each organizer. Nothing is sent.")
    return 0
