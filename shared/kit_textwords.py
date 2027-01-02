"""kit_textwords: what the words of a text ask for (1.10.2), apart from doing it, so each way of asking can be tried with no Kit at all.

kit_textrules says which command a text is for; here that command's words become what was asked: which to-do, which date, which document.
kit_textdo does it. Nothing here reads a file, runs a program, looks at the clock, or knows who is asking, and nothing here allows anything.
None means the words don't say enough, and the command then says what to text instead.

  todo, done, date, touch, find, number, sermons, renew, renewed, approve, days, sentence      one for each way a command takes its words
  event, move, draft      what Claude made of a sentence, held to what a calendar or a draft can take, before it's proposed to you
"""
import datetime as dt
import re

DATE_ACTIONS = {"card", "call", "gift", "note"}
DAY = re.compile(r"\d{1,2}[-/]\d{1,2}|\d{4}-\d{2}-\d{2}|\d{1,2}-[A-Za-z]{3}(-\d{4})?|\d{1,2}/\d{1,2}/\d{4}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def sentence(args):
    """The words as they were said, or "" for none."""
    return " ".join(args).strip()


def days(args, usual):
    """How far to look, as it was written: the number that comes first, else USUAL."""
    return args[0] if args and args[0].isdigit() else usual


def number(args):
    """The number that comes first, as it was written."""
    return args[0] if args and args[0].isdigit() else None


def done(args):
    """Which to-do, by its number in the list."""
    n = number(args)
    return None if n is None else int(n)


def todo(args):
    """{"words", "force"}: "me" and "to" in front are how it's said, not what to do; "force" adds one that looks like another."""
    words = [w for w in args if w]
    if words and words[0].lower() in ("me", "to") and len(words) > 1:
        words = words[1:]
    if words and words[0].lower() == "to":
        words = words[1:]
    force = bool(words) and words[0].lower() == "force"   # "kit todo force ...": add even if it looks like a duplicate
    if force:
        words = words[1:]
    return {"words": words, "force": force} if words else None


def date(args):
    """{"name", "on", "what", "action", "work"}, from: Blake 11-14 birthday card | add Sam Rivera 2021-03-01 work anniversary note"""
    if args and args[0].lower() in ("add", "new"):
        args = args[1:]
    idx = next((i for i, a in enumerate(args) if DAY.fullmatch(a)), None)
    if not idx:                                           # no day, or no name before it
        return None
    rest = [a.lower() for a in args[idx + 1:]]
    what = " ".join(a for a in rest if a not in DATE_ACTIONS and not (a == "work" and "anniversary" not in rest)) or "birthday"
    return {"name": " ".join(args[:idx]), "on": args[idx], "what": what, "action": next((a for a in rest if a in DATE_ACTIONS), None),
            "work": "work" in rest or "work" in what}


def touch(args):
    """{"do": "add", "words", "every"} | {"do": "snooze", "words"} | {"do": "list"}: who's due a call, or a change to who you keep up with."""
    words = list(args)
    sub = words[0].lower() if words else ""
    if sub in ("add", "track", "follow"):
        rest, every = words[1:], None
        for i, w in enumerate(rest):
            if w.lower() == "every" and i + 1 < len(rest):
                every = re.sub(r"\D", "", rest[i + 1]) or "30"
                rest = rest[:i] + rest[i + 2:]
                break
        return {"do": "add", "words": rest, "every": every}
    return {"do": "snooze", "words": words[1:]} if sub in ("snooze", "later") else {"do": "list"}


def renew(args):
    """What to renew, and its date."""
    return None if len(args) < 2 else args


def renewed(args):
    return args or None


def approve(args):
    """The code, and the items."""
    return None if len(args) < 2 else args


def find(args):
    """{"more": True} for the next page, or {"more": False, "query"}: the words as one, then --in and the collection when one is named."""
    if args and args[0].lower() == "more" and len(args) == 1:
        return {"more": True}
    words, where = list(args), []
    if len(words) >= 3 and words[-2].lower() == "in":
        words, where = words[:-2], ["--in", words[-1].lower()]
    return {"more": False, "query": [" ".join(words)] + where} if words else None


def sermons(args):
    """The passage or the subject, without the "on" or "about" before it."""
    return " ".join(w for w in args if w.lower() not in ("on", "about", "from")) or None


# ------------------------------------------------------------------ what Claude made of a sentence
def event(ev, cals):
    """(the event to propose, ""), or (None, why): "backwards" when it ends before it starts, "unclear" when it has no day or time that
    can be read. CALS: {short name: calendar}, the ones texts may change; one that isn't among them is the first of them."""
    try:
        dt.date.fromisoformat(ev["date"])
        all_day = bool(ev.get("all_day")) or not ev.get("start")
        start = None if all_day else dt.datetime.strptime(ev["start"], "%H:%M").strftime("%H:%M")
        end = None
        if start:
            end = ev.get("end") or (dt.datetime.strptime(start, "%H:%M") + dt.timedelta(hours=1)).strftime("%H:%M")
            end = dt.datetime.strptime(end, "%H:%M").strftime("%H:%M")
            if end <= start:
                return None, "backwards"
    except (KeyError, ValueError, TypeError):
        return None, "unclear"
    return {"title": re.sub(r"\s+", " ", str(ev.get("title") or "")).strip()[:120] or "Event", "date": ev["date"], "start": start, "end": end, "all_day": all_day,
            "cal": cals.get(str(ev.get("calendar", "")).lower()) or list(cals.values())[0], "location": str(ev.get("location") or "").strip()[:120],
            "notes": str(ev.get("notes") or "")[:300]}, ""


def move(mv, allowed):
    """(the event to move, its new start, its new end or None), or None when it isn't one of ALLOWED or the day or time can't be read."""
    ev = next((e for e in allowed if e["id"] == mv.get("id")), None)
    try:
        dt.date.fromisoformat(mv["date"])
        start = dt.datetime.strptime(mv["start"], "%H:%M").strftime("%H:%M")
        end = dt.datetime.strptime(mv["end"], "%H:%M").strftime("%H:%M") if mv.get("end") else None
    except (KeyError, ValueError, TypeError):
        return None
    return (ev, start, end) if ev else None


def draft(d):
    """{"to", "subject", "body"}: three addresses at most, each a whole one; "to" or "body" is empty when there's none."""
    return {"to": [t for t in (d.get("to") or []) if isinstance(t, str) and EMAIL.fullmatch(t.strip())][:3],
            "subject": str(d.get("subject") or "").strip()[:140], "body": str(d.get("body") or "").strip()[:6000]}
