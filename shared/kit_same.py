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
  joined(things, key)         [(first, [those joined to it], why)], in order: THINGS grouped by why(),
                              whatever order they come in (1.10.1): one that matches any of a group is in it. When that would put two
                              things with numbers of their own together, those stay apart, and so does what could be either's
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
  listed(a, b)                "yes" when two names of things are one thing ("the tripod", "Tripod or stand"), "maybe" when they only share
                              the word that names it ("camera", "camera bag"), else "" (1.9.11). Whole words, one or many the same
  named(thing, text)          "yes" when TEXT has every word of THING's name, "maybe" when it has only the last ("Acme dishwasher",
                              "dishwasher leaks"), else "" (1.9.11)
  names(text)                 the words of a thing's name, in order, as those two compare them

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
    things = list(things)
    keys = [key(t) for t in things]
    said = {(i, j): w for j in range(len(things)) for i in range(j) for w in [why(keys[i], keys[j])] if w}

    def groups(pairs):
        of = list(range(len(things)))
        for i, j in pairs:
            a, b = sorted((of[i], of[j]))
            of = [a if x == b else x for x in of]
        return of
    own = [getattr(k, "own", "") if not getattr(k, "loose", False) else "" for k in keys]
    of = groups(said)
    mixed = {g for g in of if len({own[i] for i, x in enumerate(of) if x == g and own[i]}) > 1}
    if mixed:
        of = groups(p for p in said if of[p[0]] not in mixed or own[p[0]] and own[p[0]] == own[p[1]])
    out = []
    for g in sorted(set(of)):
        mine = [i for i, x in enumerate(of) if x == g]
        out.append((things[mine[0]], [things[i] for i in mine[1:]], next((w for p, w in said.items() if p[0] in mine and p[1] in mine), "")))
    return out


# ---------- people ----------

HOME_CODE = "1"      # the country a number written without one is in (1.9.10): a local number and the same one with this code are one person


def person(handle):
    """A number or an address as the one person it reaches. A country code that was written is kept (1.9.10, W11): the last ten digits
    alone made +44 20 7946 0958 and +1 207 946 0958 one person, and a reply to one hid a question from the other. A number with no
    code is taken to be in the home country, so the local and the international way of writing one number still meet."""
    handle = str(handle or "").strip()
    if "@" in handle:
        return handle.lower()
    d = re.sub(r"\D", "", handle)
    if not d:
        return ""
    if handle.startswith("+"):
        return "+" + d
    if handle.startswith("00") and len(d) > 11:
        return "+" + d[2:]
    if len(d) == 10 + len(HOME_CODE) and d.startswith(HOME_CODE):
        return "+" + d
    return "+" + HOME_CODE + d if len(d) == 10 else d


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
    if a.get("organizer_email") and b.get("organizer_email") and a["organizer_email"] != b["organizer_email"]:
        return ""                                         # one name shown by two addresses is two people (1.9.10, W10)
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
    o = ev.get("organizer")
    who = str((o.get("name") or o.get("email") or "") if isinstance(o, dict) else o or "")
    at = re.search(r"[\w.+-]+@[\w.-]+\w", " ".join([str(ev.get("organizer_email") or ""), str(o.get("email") or "") if isinstance(o, dict) else str(o or "")]))
    # 1.9.10 (W10): the sender's address before the name they show. Two people who both show as "Sam Lee" were one sender, and the second got no question.
    return ("title", title, at.group(0).lower() if at else who.split("<")[0].strip().lower()), "one title, from one sender"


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


def alike(a, b, things, small=(), beside=()):
    """Two notes of one problem: the same thing named AND the same trouble with it (1.9.7, for the notes on a car). Half the words of the
    shorter note used to be enough, so "Brake noise" joined "Engine noise", and "Steering wheel shakes" joined "Steering is heavy". A
    note that names no thing goes by its other words, and one with nothing but a thing by the thing. The answer is the reason, in A's
    own words, or "". BESIDE is the words that say where on the thing or in what conditions (1.9.10, W15): they aren't the trouble, so
    "Left brake squeals" and "Left brake sticks" share a place and are two problems, as are a noise when hot and a stall when hot."""
    said = written(a, small)
    x, y = set(said), words(b, small)
    if not x or not y:
        return ""
    if x == y:
        return "the same words"
    show = lambda stems: _list(sorted(said[s] for s in stems))      # noqa: E731
    beside = set(beside)
    if (x - beside) and (y - beside):                       # where and when are left out of it, unless a note says nothing else
        x, y = x - beside, y - beside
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


# ---------- the names of things (1.9.11) ----------

FILLER = set("a an the my your our his her its their this that each every and or per".split())
ASIDE = re.compile(r"(?i)\b(?:for|on|in|at|from|with|under|by|to|of)\b")


def names(text):
    """The words of a name, in order: small letters, whole words, "chairs" and "chair" one word; no filler and no count in front."""
    s = re.sub(r"(?i)^\s*(?:\d+\s*(?:x\s+|\s)\s*)?(?:(?:a|the|my)\s+)?(?:(?:pairs?|sets?|box(?:es)?)\s+of\s+)?", "", str(text or "").replace("\u2019", "'"))
    out = []
    for w in re.findall(r"\w+", re.sub(r"'s\b|'", "", s.lower())):
        if w not in FILLER:
            out.append(w[:-3] + "y" if len(w) > 4 and w.endswith("ies") else w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def _pieces(text):
    """A line's things, each as its words: "Phone and charger" is a phone, a charger, and the line as a whole."""
    return [w for w in [names(text)] + [names(p) for p in re.split(r"(?i)[,;/&+()]|\b(?:and|or)\b", str(text or ""))] if w]


def _heads(text):
    """The word that names each thing in TEXT: the last before a "for" or an "on" ("Books for the table": the books)."""
    return {w[-1] for p in re.split(r"(?i)[,;/&+()]|\b(?:and|or)\b", str(text or "")) for w in [names(ASIDE.split(re.sub(r"(?i)\b(?:pairs?|sets?|box(?:es)?)\s+of\s+", "", p))[0])] if w}


def listed(a, b):
    x, y = _pieces(a), _pieces(b)
    if any(set(p) == set(q) for p in x for q in y):
        return "yes"
    both = {w for p in x for w in p} & {w for p in y for w in p}
    return "maybe" if both & (_heads(a) | _heads(b)) else ""


def named(thing, text):
    said = set(names(text))
    if any(set(p) <= said for p in _pieces(thing)):
        return "yes"
    return "maybe" if _heads(thing) & said else ""
