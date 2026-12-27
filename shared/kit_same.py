"""kit_same: one answer to "are these the same thing?" (1.9.8).

Meetings, invitations, text threads, bookings and notes each decided it their own way, mostly by a title or by where a row stood, and
six of the 1.9.6 review's findings were that one question answered wrongly. 1.9.7 gave calendar events one rule. This is the rule for
the rest, in one place: a thing is known first by its own number, when it has one; without one, by when it is, who it's with and
where; and whoever asks gets the reason with the answer, so a screen can show why two were joined.

  Key(own="", when="", who="", where="", what="", loose=False)
                              what a thing is known by. LOOSE: its number can differ between two copies of one thing (a meeting
                              on two calendars), so two numbers don't settle it
  why(a, b)                   "" when A and B are two things; else why they're one, in words: "one number (E3)", or "the same time,
                              people and place". Without a number in common, every part both have must agree, and at least two must
  joined(things, key)         [(first, [those joined to it], why)], in order: THINGS grouped by why()
  person(handle)              a phone number or an address as the one person it reaches: an address in small letters, a number by
                              its last ten digits (so +1 404 555 0142 and 4045550142 are one)
  people(a, b)                why two handles are one person's, or ""
  events(a, b)                why two calendar rows with one title and start are one meeting, or "" (kit_calread's rows; 1.9.7's rule)
  series(ev)                  (what an invitation belongs to, why its dates count as one thing to ask about)
  booking(row)                a room booking's Key: the event's own number, the day and the room
  alike(a, b, things, small=())
                              why two short notes are one problem, or "": the same thing named and the same trouble with it. THINGS
                              are the words that name a thing (the parts of a car, say); a note that names none goes by its other words
  title(text)                 a title as it's compared: small letters, single spaces, no dash or stop at its ends
  titled(a, b, strict=False)  (how alike from 0 to 1, why) for the titles of two dated things, such as a deadline in two copies of a
                              syllabus; (0.0, "") when they're two. A number names one (Quiz 1 isn't Quiz 2). The course desk kept
                              this rule to itself until 1.9.9

Standard library only.
"""
import re

PARTS = (("when", "time"), ("who", "people"), ("where", "place"), ("what", "words"))


class Key:
    __slots__ = ("own", "when", "who", "where", "what", "loose")

    def __init__(self, own="", when="", who="", where="", what="", loose=False):
        self.own, self.when, self.who, self.where, self.what, self.loose = _flat(own), _flat(when), _flat(who), _flat(where), _flat(what), bool(loose)

    def parts(self):
        return (self.own, self.when, self.who, self.where, self.what)

    def __eq__(self, other):
        return isinstance(other, Key) and self.parts() == other.parts()

    def __hash__(self):
        return hash(self.parts())

    def __repr__(self):
        return "Key(" + ", ".join(f"{n}={getattr(self, n)!r}" for n in ("own", "when", "who", "where", "what") if getattr(self, n)) + ")"


def _flat(v):
    """A part as text to compare: no capitals, one space between words, nothing at the ends."""
    return " ".join(str(v if v is not None else "").lower().split())


def _list(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def why(a, b):
    if a.own and a.own == b.own:
        return f"one number ({a.own})"
    if a.own and b.own and not (a.loose or b.loose):
        return ""                                        # each has its own number, and they differ: two things
    both = [(label, getattr(a, name), getattr(b, name)) for name, label in PARTS if getattr(a, name) and getattr(b, name)]
    if len(both) < 2 or any(x != y for _l, x, y in both):
        return ""
    return "the same " + _list([label for label, _x, _y in both])


def joined(things, key):
    out = []
    for t in things:
        k = key(t)
        for first, rest, reason, fk in out:
            said = why(fk, k)
            if said:
                rest.append(t)
                reason.append(said)
                break
        else:
            out.append((t, [], [], k))
    return [(first, rest, reason[0] if reason else "") for first, rest, reason, _k in out]


# ---------- people ----------

def person(handle):
    handle = str(handle or "").strip()
    return handle.lower() if "@" in handle else re.sub(r"\D", "", handle)[-10:]


def people(a, b):
    x, y = person(a), person(b)
    if not x or x != y:
        return ""
    return "one address" if "@" in x else "one number, written two ways" if str(a).strip() != str(b).strip() else "one number"


# ---------- calendar events and invitations ----------

def events(a, b):
    """Why two events with one title and one start are taken as one, or "" when they're two (1.9.7). The calendar's own number first;
    without one, the end and the organizer. Only the title and the start were looked at, so the shorter of two meetings could hide
    the longer, and which one depended on their order."""
    if a.get("id") and a.get("id") == b.get("id"):
        return "the calendar gives them one number"
    if a["organizer"] and b["organizer"] and a["organizer"] != b["organizer"]:
        return ""
    if a["e"] == b["e"]:
        return "one title, start and end" + ("" if a.get("calendar") == b.get("calendar") else ", on two calendars")
    return f"one title and start; one ends at {min(a['e'], b['e']):%H:%M} and the other at {max(a['e'], b['e']):%H:%M}, and the longer is kept"


def series(ev):
    """What makes two invitations one thing to ask about: the series they belong to, by the calendar's own word, else the title and who
    sent it (1.9.7). The title alone was used, so a second person's "Quick call" was never listed, and never got a question. Returns
    (the key, why dates under it are one)."""
    own = str(ev.get("series") or (str(ev.get("id")).split("|")[0] if ev.get("recurring") and ev.get("id") else "")).strip()
    title = str(ev.get("title") or ev.get("subject") or "").strip().lower()
    if own:
        return ("series", own, title), "the calendar says they're one series"
    return ("title", title, str(ev.get("organizer") or "").split("<")[0].strip().lower()), "one title, from one sender"


# ---------- bookings ----------

def booking(row):
    """A room's booking: the event's own number, the day, and the room. One event can have the room twice, on two days, or two rooms
    on one day, so its number alone doesn't say which booking is meant."""
    return Key(own=f"{row.get('id', '')} {row.get('on', '')} {row.get('room', '')}" if row.get("id") else "", when=row.get("on", ""), where=row.get("room", ""),
               who=row.get("church", ""), what=row.get("what", ""))


# ---------- short notes of one problem ----------

def stem(word):
    return re.sub(r"e$", "", re.sub(r"(?:ing|ed|es|s)$", "", word)) if len(word) > 3 else word


def words(text, small=()):
    return set(written(text, small))


def written(text, small=()):
    """{a word's stem: the word as TEXT has it}, so a reason can use the words that were written, not their stems."""
    out = {}
    for x in re.findall(r"[a-z]{3,}", str(text).lower()):
        if x not in small:
            out.setdefault(stem(x), x)
    return out


def alike(a, b, things, small=()):
    """Two notes of one problem: the same thing named AND the same trouble with it (1.9.7, for the notes on a car). Half the words of the
    shorter note used to be enough, so "Brake noise" joined "Engine noise", and "Steering wheel shakes" joined "Steering is heavy". A
    note that names no thing goes by its other words, and one with nothing but a thing by the thing. The answer is the reason, in A's
    own words, or ""."""
    said = written(a, small)
    x, y = set(said), words(b, small)
    if not x or not y:
        return ""
    if x == y:
        return "the same words"
    show = lambda stems: _list(sorted(said[s] for s in stems))      # noqa: E731
    px, py, tx, ty = x & things, y & things, x - things, y - things
    if px or py:                                            # a thing is named: it has to be the same thing
        if not px & py:
            return ""
        if tx and ty:
            return f"both name the {show(px & py)}, and the same trouble ({show(tx & ty)})" if tx & ty else ""
        return f"both name the {show(px & py)} and nothing else" if not tx and not ty else ""
    return f"most of their words are the same ({show(x & y)})" if len(x & y) * 2 >= max(len(x), len(y)) else ""


def title(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip(" -:|\u2013\u2014.;,")


def titled(a, b, strict=False):
    """How alike two titles are, and why they're read as one: the same title; one inside the other (four letters or more); or nearly
    the same letters, eight in ten when STRICT (nothing else says they're one) and six in ten otherwise (they fall on one day).
    When both have a number, the first of each must be the same."""
    import difflib
    a, b = title(a), title(b)
    na, nb = re.findall(r"\d+", a), re.findall(r"\d+", b)
    if not a or not b or (na and nb and na[0] != nb[0]):
        return 0.0, ""
    if a == b:
        return 1.0, "the same title"
    if len(min(a, b, key=len)) >= 4 and (a in b or b in a):
        return 0.9, "one title holds the other"
    r = difflib.SequenceMatcher(None, a, b).ratio()
    if r >= (0.8 if strict else 0.6):
        return r, f"nearly the same title ({round(r * 10)} letters in 10)"
    return 0.0, ""
