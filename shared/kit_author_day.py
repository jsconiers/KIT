"""kit_author_day: launch day by the clock (kit-author launch "TITLE" day; 1.9.11). The checklist says what's due on which day; this is
the day itself: each post, mail, and price change at its minute, on your clock and on your readers'. It's a list to work from. Kit
posts nothing, sends nothing, and changes no price.

  cmd_launch(argv)   kit-author launch: the day itself here, everything else to the checklist (kit_author_books)
  cmd_day(argv)      launch "TITLE" day [add HH:MM "WHAT" [--kind post|mail|price|other] [--in ZONE] | drop N | zones "ZONE, ZONE" | zones none]

The rows are kept with the book (author/books.json), as the time and the zone it was given in, so a launch that moves to another day
is worked out again for that day, clock changes and all.
"""
import datetime as dt
import re

import kit_zones as kz
from kit_author_base import Fail, fmt, opt
from kit_author_books import books, cmd_launch as checklist_launch, find_book, save_books

KINDS = ("post", "mail", "price", "other")
USAGE = 'kit-author launch "TITLE" day [add HH:MM "WHAT" [--kind post|mail|price|other] [--in ZONE] | drop N | zones "Eastern, Pacific, Europe/London" | zones none]'


def is_day(argv):
    """Whether this is `launch "TITLE" day ...`, and not a title given without quotes that has the word day in it."""
    if argv[1:2] != ["day"]:
        return False
    named = " ".join(argv).lower()
    return not any(named in b["title"].lower() for b in books()["books"])


def _zone(name):
    try:
        return kz.zone(name) if name else None
    except ValueError as e:
        raise Fail(str(e))


def clock(text):
    """Minutes after midnight from 09:00, 9am, 9:30 pm, noon, or midnight (the start of the day)."""
    s = re.sub(r"[\s.]", "", (text or "").lower())
    if s in ("noon", "midnight"):
        return 720 if s == "noon" else 0
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", s)
    h, mi, half = (int(m.group(1)), int(m.group(2) or 0), m.group(3)) if m and (m.group(2) or m.group(3)) else (99, 0, "")
    if mi > 59 or h > 23 or half and not 1 <= h <= 12:
        raise Fail(f"not a time: {text!r} (like 09:00, 9am, or noon)")
    return (h % 12 + (12 if half == "pm" else 0) if half else h) * 60 + mi


def hhmm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def _on(t, day):
    """A time on somebody's clock, with the date when it isn't launch day there."""
    return f"{t:%H:%M}" + ("" if t.date() == day else f" {t:%a %d-%b-%Y}")


def _odd(day, r):
    how, where = kz.odd(day, r["at"], _zone(r.get("in"))), kz.label(r["in"]) if r.get("in") else "your zone"
    return {"skipped": f"THERE IS NO {hhmm(r['at'])} in {where} that day, the clocks jump over it: give it another time",
            "twice": f"{hhmm(r['at'])} COMES TWICE in {where} that day, the clocks go back: this is the first"}.get(how, "")


def show(b):
    rows, zones = b.get("day") or [], b.get("zones") or []
    if not rows:
        print(f'Nothing on the clock for {b["title"]} yet: kit-author launch "{b["title"][:40]}" day add 09:00 "The post with the link" --kind post')
        return 0
    if not b.get("launch"):
        print(f"{b['title']} has no launch date, so its times can't be set beside your readers' (kit-author book set \"{b['title'][:40]}\" --launch DATE). As given:")
        for r in sorted(rows, key=lambda r: (r["at"], r["id"])):
            print(f"  {r['id']}. {hhmm(r['at'])}" + (f" in {kz.label(r['in'])}" if r.get("in") else "") + f"  {r['kind']}: {r['what']}")
        return 0
    day = dt.date.fromisoformat(b["launch"])
    print(f"Launch day: {b['title']}, {fmt(day)}. Times are yours" + (", then your readers'." if zones else "."))
    bad = 0
    for when, r in sorted(((kz.instant(day, r["at"], _zone(r.get("in"))), r) for r in rows), key=lambda x: (x[0], x[1]["id"])):
        print(f"  {_on(kz.there(when), day)}  {r['kind']}: {r['what']}  ({r['id']}" + (f"; {hhmm(r['at'])} in {kz.label(r['in'])}" if r.get("in") else "") + ")")
        if zones:
            print("         " + ", ".join(f"{kz.label(z)} {_on(kz.there(when, _zone(z)), day)}" for z in zones))
        said = _odd(day, r)
        if said:
            bad += 1
            print("         " + said)
    for name, tz in [("where you are", None)] + [(f"in {kz.label(z)}", _zone(z)) for z in dict.fromkeys(zones + [r["in"] for r in rows if r.get("in")])]:
        moved = kz.shift(day, tz)
        if moved:
            print(f"The clocks go {'forward' if moved > 0 else 'back'} {name} that day; the times above allow for it.")
    if not zones:
        print(f'No reader time zones kept: kit-author launch "{b["title"][:40]}" day zones "Eastern, Pacific, Europe/London"')
    print("A list to work from: Kit posts nothing, sends nothing, and changes no price.")
    return 1 if bad else 0


def cmd_day(argv):
    argv = list(argv)
    kind, where = opt(argv, "--kind", "other"), opt(argv, "--in")
    d = books()
    b, rest = find_book(d, argv[0]), argv[2:]
    if rest[:1] == ["add"] and len(rest) == 3:
        if kind.lower() not in KINDS:
            raise Fail("--kind is one of: " + ", ".join(KINDS))
        what = " ".join(rest[2].split())[:200]
        if not what:
            raise Fail(USAGE)
        _zone(where)
        rows = b.setdefault("day", [])
        r = {"id": max([x["id"] for x in rows] or [0]) + 1, "at": clock(rest[1]), "kind": kind.lower(), "what": what, "in": kz.full(where) if where else ""}
        rows.append(r)
    elif where or kind != "other":
        raise Fail("--kind and --in go with day add")
    elif rest[:1] == ["drop"] and len(rest) == 2:
        hit = [r for r in b.get("day") or [] if str(r["id"]) == rest[1]]
        if not hit:
            raise Fail(f"nothing numbered {rest[1]} on {b['title']}'s launch day")
        b["day"].remove(hit[0])
        print(f"Dropped: {hhmm(hit[0]['at'])} {hit[0]['what']}")
    elif rest[:1] == ["zones"] and len(rest) == 2:
        names = [] if rest[1].strip().lower() == "none" else list(dict.fromkeys(kz.full(z) for z in rest[1].split(",") if z.strip()))
        if not names and rest[1].strip().lower() != "none":
            raise Fail(USAGE)
        for z in names:
            _zone(z)
        b["zones"] = names
    elif rest:
        raise Fail(USAGE)
    if rest:
        save_books(d)
    return show(b)


def cmd_launch(argv):
    return cmd_day(argv) if is_day(argv) else checklist_launch(argv)
