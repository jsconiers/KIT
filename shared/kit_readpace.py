"""kit_readpace: your real reading pace (1.9.7), a subcommand of kit-readtime. A few readings you timed, by kind, and a pile of reading set
against the pace you actually keep: the range, not one hopeful number. For you alone; nothing is fetched.

  kit-readtime pace                                      your pace by kind, with the range, and how many readings it rests on
  kit-readtime pace add KIND WORDS|FILE MINUTES [--what "..."]    a reading you timed: a case, a textbook chapter, a paper
  kit-readtime pace load FILE... [--kind KIND] [--a-day MINUTES]  the pile at your pace for that kind: the quickest, the usual, the slowest
  kit-readtime pace drop N

The record is reading/pace.json in Kit's folder, owner-only. Standard library only.
"""
import datetime as dt
import pathlib
import re
import statistics

import kit_daily as kd
import kit_desk as desk
import kit_doctext as doc

FILE = kd.KIT / "reading" / "pace.json"
FEW = 3                                                # readings of a kind before its range is worth trusting


def _words(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    try:
        return sum(len(doc.words(b.text)) for b in doc.blocks(p))
    except Exception as e:  # noqa: BLE001 - a file that can't be read is said plainly
        raise desk.Fail(f"can't read {p.name} ({type(e).__name__}: {str(e)[:80]})")


def _kind(s):
    k = re.sub(r"[^a-z0-9-]+", "-", (s or "").strip().lower()).strip("-")[:30]
    if not k:
        raise desk.Fail("the kind is a word of yours: case, textbook, paper, report")
    return k


def paces(rows):
    """{kind: (slowest, usual, quickest, n)} in words a minute."""
    by = {}
    for r in rows:
        by.setdefault(r["kind"], []).append(r["words"] / r["minutes"])
    return {k: (min(v), statistics.median(v), max(v), len(v)) for k, v in by.items()}


def _span(minutes):
    h, m = divmod(int(round(minutes)), 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def cmd(argv):
    argv = list(argv)
    what, kind, a_day = desk.opt(argv, "--what", ""), desk.opt(argv, "--kind"), desk.opt(argv, "--a-day")
    sub = argv.pop(0) if argv else "show"
    d = desk.load(FILE, "kit-readtime", {"rows": []}, sub in ("add", "drop")) if (sub in ("add", "drop") or FILE.exists()) else {"rows": []}
    if sub == "add":
        if len(argv) != 3:
            raise desk.Fail('kit-readtime pace add KIND WORDS|FILE MINUTES [--what "the Southwest case"]')
        words = int(desk.number(argv[1], "the words", 50, 2_000_000, True)) if re.fullmatch(r"[\d,]+", argv[1]) else _words(argv[1])
        mins = desk.number(argv[2], "the minutes", 1, 6000)
        if words < 50:
            raise desk.Fail("too few words to time a reading by")
        r = {"id": desk.new_id(d), "kind": _kind(argv[0]), "words": words, "minutes": mins, "what": " ".join((what or (argv[1] if not argv[1][:1].isdigit() else "")).split())[:80], "on": kd.today().isoformat()}
        d["rows"].append(r)
        desk.save(FILE, d, "kit-readtime")
        print(f"Kept: {r['kind']}, {words:,} words in {mins:g} minutes: {words / mins:.0f} words a minute.")
        sub, argv = "show", []
    elif sub == "drop":
        if len(argv) != 1:
            raise desk.Fail("kit-readtime pace drop N")
        desk.drop(d, desk.find(d["rows"], argv[0], "timed reading", "what"))
        desk.save(FILE, d, "kit-readtime")
        sub, argv = "show", []
    p = paces(d["rows"])
    if sub == "load":
        if not argv:
            raise desk.Fail("kit-readtime pace load FILE... [--kind KIND] [--a-day MINUTES]")
        if not p:
            raise desk.Fail("no reading has been timed yet: kit-readtime pace add case 4200 31")
        k = _kind(kind) if kind else None
        if k and k not in p:
            raise desk.Fail(f"no {k} reading has been timed; you have: {', '.join(sorted(p))}")
        if not k:
            allv = [r["words"] / r["minutes"] for r in d["rows"]]
            slow, usual, quick, n = min(allv), statistics.median(allv), max(allv), len(allv)
        else:
            slow, usual, quick, n = p[k]
        total = 0
        for f in argv:
            w = _words(f)
            total += w
            print(f"  {pathlib.Path(f).name}: {w:,} words: {_span(w / quick)} to {_span(w / slow)}, usually {_span(w / usual)}")
        print(f"The pile: {total:,} words. At your {k or 'own'} pace ({slow:.0f} to {quick:.0f} words a minute over {desk.plural(n, 'timed reading')}): "
              f"{_span(total / quick)} at your quickest, {_span(total / usual)} usually, {_span(total / slow)} at your slowest.")
        if n < FEW:
            print(f"That range rests on {desk.plural(n, 'reading')}: time a few more before you plan a week by it.")
        if a_day:
            each = desk.number(a_day, "--a-day", 5, 1440)
            print(f"At {each:g} minutes a day: {-(-total / usual // each):.0f} days usually, {-(-total / slow // each):.0f} if it goes slowly. Plan for the slow one.")
        return 0
    if sub != "show" or argv:
        raise desk.Fail("kit-readtime pace [add KIND WORDS|FILE MINUTES | load FILE... | drop N]")
    for k, (slow, usual, quick, n) in sorted(p.items()):
        print(f"{k}: usually {usual:.0f} words a minute ({slow:.0f} to {quick:.0f}), from {desk.plural(n, 'timed reading')}" + ("" if n >= FEW else ": too few to trust the range yet"))
    for r in d["rows"][-8:]:
        print(f"  {r['id']}. {kd.fmt(dt.date.fromisoformat(r['on']))} {r['kind']}: {r['words']:,} words in {r['minutes']:g} min" + (f" ({r['what']})" if r["what"] else ""))
    if not p:
        print("No reading timed yet. Time one, then: kit-readtime pace add case 4200 31")
    return 0
