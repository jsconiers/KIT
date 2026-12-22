"""kit_scenes: a series' story on one timeline (1.8.49), and the scripture references its manuscripts cite.

  when(text)              a story time: "year 20, month 3, day 4", "year 3", "day 12", or a real date (2027-03-04). It may be
                          as loose as you like: {"scale", "lo", "hi"}, and two times are out of order only when they can't be
                          right whatever the loose parts turn out to be. Raises ValueError
  check(scenes)           [(kind, scene ids, sentence)]: a scene set before one it depends on, or after its deadline; scenes
                          that depend on each other in a circle; one person in two places at the same time; scenes whose
                          passages come in the other order in scripture (a question, not an error)
  order(scenes)           the scenes by story time, those with none last
  references(text)        [(book, chapter, verse or None, end verse or None, as written)] in running text
  problem(ref)            why a reference can't be right (no such chapter or verse), or ""

A scene is {"id", "what", "book", "chapter", "when", "after": [ids], "by": time, "who": [...], "where", "ref"}.
Verse counts are the ones English Bibles use (shared/data/bible-verses.json). Standard library only.
"""
import json
import pathlib
import re

DATA = pathlib.Path(__file__).resolve().parent / "data" / "bible-verses.json"
UNITS = ("year", "month", "day", "hour")
SIZE = {"year": 12, "month": 31, "day": 24}


def when(text):
    t = " ".join((text or "").lower().replace(",", " ").split())
    m = re.fullmatch(r"(\d{1,4})-(\d{2})(?:-(\d{2}))?", t)
    if m:
        got, scale = {"year": int(m.group(1)), "month": int(m.group(2))}, "year"
        if m.group(3):
            got["day"] = int(m.group(3))
    else:
        got = {}
        for unit, n in re.findall(r"\b(year|month|day|hour)\s+(\d{1,5})\b", t):
            if unit in got:
                raise ValueError(f"{unit} is there twice in {text!r}")
            got[unit] = int(n)
        left = re.sub(r"\b(year|month|day|hour)\s+\d{1,5}\b", "", t).strip()
        if not got or left:
            raise ValueError(f"a story time looks like \"year 20, month 3, day 4\", \"day 12\", or 2027-03-04, not {text!r}")
        scale = next(u for u in UNITS if u in got)
    if got.get("month", 1) not in range(1, 14) or scale in ("year", "month") and got.get("day", 1) not in range(1, 32) \
            or got.get("hour", 0) > 23:
        raise ValueError(f"no such time: {text!r}")
    lo, hi = [], []
    for u in UNITS[UNITS.index(scale):]:
        lo.append(got.get(u, 0))
        hi.append(got.get(u, 99999))
    seen_gap = [u for u in UNITS[UNITS.index(scale):] if u not in got]
    if seen_gap and any(UNITS.index(u) > UNITS.index(seen_gap[0]) for u in got):
        raise ValueError(f"{text!r} gives a {[u for u in got][-1]} with no {seen_gap[0]}")
    return {"scale": scale, "lo": tuple(lo), "hi": tuple(hi)}


def _t(s):
    try:
        return when(s) if s else None
    except ValueError:
        return None


def before(a, b):
    """Whether time A is before time B whatever their loose parts are. Two scales can't be compared."""
    return bool(a and b and a["scale"] == b["scale"] and a["hi"] < b["lo"])


def order(scenes):
    rows = [(i, s, _t(s.get("when"))) for i, s in enumerate(scenes)]
    return [s for _i, s, t in sorted(rows, key=lambda r: (r[2] is None, UNITS.index(r[2]["scale"]) if r[2] else 9,
                                                         r[2]["lo"] if r[2] else (), r[0]))]


def _circles(by):
    done, out = set(), []

    def walk(x, path):
        if x in path:
            c = path[path.index(x):]
            if set(c) not in [set(o) for o in out]:
                out.append(c)
            return
        if x in done or x not in by:
            return
        for y in by[x].get("after") or []:
            walk(y, path + [x])
        done.add(x)
    for x in by:
        walk(x, [])
    return out


def check(scenes):
    by = {s["id"]: s for s in scenes}
    out = []

    def name(s):
        return f"{s['id']} ({s['what']})"
    for s in scenes:
        t = _t(s.get("when"))
        for a in s.get("after") or []:
            o = by.get(a)
            if not o:
                out.append(("missing", [s["id"]], f"{name(s)} depends on {a}, which isn't on the timeline"))
            elif before(t, _t(o.get("when"))):
                out.append(("order", [s["id"], a], f"{name(s)} is set {s['when']}, before what it depends on: {name(o)}, "
                                                   f"set {o['when']}"))
        due = _t(s.get("by"))
        if before(due, t):
            out.append(("deadline", [s["id"]], f"{name(s)} is set {s['when']}, after its deadline ({s['by']})"))
    for c in _circles(by):
        out.append(("circle", c, "these depend on each other in a circle: " + " → ".join(c + c[:1])))
    timed = [(s, _t(s.get("when"))) for s in scenes if s.get("where")]
    for i, (a, ta) in enumerate(timed):
        for b, tb in timed[i + 1:]:
            # The same moment only when both are given to the day at least, and the same
            if not (ta and tb and ta == tb and a["where"].lower() != b["where"].lower()):
                continue
            if len([x for x in ta["hi"] if x != 99999]) < (3 if ta["scale"] == "year" else 2 if ta["scale"] == "month" else 1):
                continue
            both = sorted({w.lower(): w for w in a.get("who") or [] if w.lower() in [x.lower() for x in b.get("who") or []]}.values())
            if both:
                out.append(("places", [a["id"], b["id"]], f"{', '.join(both)} {'is' if len(both) == 1 else 'are'} in two places "
                                                          f"at {a['when']}: {a['where']} in {name(a)}, {b['where']} in {name(b)}"))
    spots = [(s, _t(s.get("when")), references(s["ref"])) for s in scenes if s.get("ref") and _t(s.get("when"))]
    for i, (a, ta, ra) in enumerate(spots):
        for b, tb, rb in spots[i + 1:]:
            if not ra or not rb or ra[0][0] != rb[0][0]:
                continue
            (x, rx, first), (y, ry, second) = ((a, ra, ta), (b, rb, tb)) if before(ta, tb) else ((b, rb, tb), (a, ra, ta))
            if before(first, second) and (rx[0][1], rx[0][2] or 0) > (ry[0][1], ry[0][2] or 0):
                out.append(("scripture", [x["id"], y["id"]], f"{name(x)} comes first in the story, but {x['ref']} comes after "
                                                             f"{y['ref']} ({name(y)}): right if you mean it"))
    return out


# ---- scripture references ------------------------------------------------------------------------------------------
_BOOKS = None


def _table():
    global _BOOKS
    if _BOOKS is None:
        counts, names = {}, {}
        for name, short, verses in json.loads(DATA.read_text(encoding="utf-8"))["books"]:
            counts[name] = verses
            num, _, base = name.partition(" ") if name[0].isdigit() else ("", "", name)
            for w in [base] + [x.replace("_", " ") for x in short.split()]:
                names.setdefault(w.lower(), {})[num] = name
        _BOOKS = counts, names
        for w, by_num in list(names.items()):            # "Sam" is listed once, for all its books
            base = next(iter(by_num.values())).split(" ", 1)[-1]
            for n in counts:
                if n[0].isdigit() and n[2:] == base:
                    names[w].setdefault(n[0], n)
    return _BOOKS


REF = re.compile(r"(?<![A-Za-z0-9])(?:([1-3]|I{1,3}|First|Second|Third)\s+)?([A-Z][a-z]+(?:\s+of\s+(?:Solomon|Songs))?)\.?\s+(\d{1,3})"
                 r"(?::(\d{1,3})(?:\s?[-\u2013]\s?(\d{1,3})(?!\d*:))?)?(?![\d:])")
NUM = {"I": "1", "II": "2", "III": "3", "First": "1", "Second": "2", "Third": "3"}


def references(text):
    _counts, names = _table()
    out = []
    for m in REF.finditer(text or ""):
        num, word, ch, v, end = m.groups()
        by = names.get(word.lower())
        if not by:
            continue
        num = NUM.get(num, num or "")
        name = by.get(num) or (by.get("") if not num else None)
        if not name or not v and len(word) < 5 and word.lower() not in ("ruth", "ezra", "job", "joel", "amos", "acts", "jude"):
            continue                         # "Is 5" and "Am 3" with no verse are more likely words than books
        if not v and word.lower() in ("numbers", "mark", "acts", "job", "judges", "kings", "song", "ruth", "james"):
            continue
        out.append((name, int(ch), int(v) if v else None, int(end) if end else None, " ".join(m.group(0).split())))
    return out


def problem(ref):
    counts, _names = _table()
    book, ch, v, end, _said = ref
    vs = counts[book]
    if len(vs) == 1 and v is None:
        return "" if 1 <= ch <= vs[0] else f"{book} has {vs[0]} verses"
    if not 1 <= ch <= len(vs):
        return f"{book} has {len(vs)} chapter{'s' if len(vs) > 1 else ''}"
    top = max(v or 1, end or 1)
    if v is not None and (v < 1 or top > vs[ch - 1]):
        return f"{book} {ch} has {vs[ch - 1]} verses"
    if v and end and end < v:
        return "the range runs backward"
    return ""
