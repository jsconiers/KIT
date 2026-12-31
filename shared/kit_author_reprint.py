"""kit_author_reprint: permissions against the next printing (kit-author rights ... reprint; 1.10). It reads the rights logs and changes nothing.

  cmd_reprint(argv)        rights ["TITLE"] reprint --on DATE [--territory "US, Canada"] [--edition E]
  covers(given, asked)     (the places asked for that a grant's words don't name, whether that can only be judged by you)

What a permission says is only what was typed when it was noted. An end date or a territory that isn't there is said to be missing, never
taken to be "none".
"""
import datetime as dt
import re

from kit_author_base import Fail, fmt, opt, parse_day
from kit_author_books import books, find_book

USAGE = 'kit-author rights ["TITLE"] reprint --on DATE [--territory "US, Canada"] [--edition "2nd"]'
PLACES = {"us": "United States", "usa": "United States", "u s": "United States", "u s a": "United States", "united states of america": "United States", "america": "United States",
          "uk": "United Kingdom", "u k": "United Kingdom", "great britain": "United Kingdom", "britain": "United Kingdom"}
WORLD = re.compile(r"(?i)\b(?:world(?:wide)?|all territories|all countries|everywhere|global(?:ly)?)\b")
LIMITS = re.compile(r"(?i)\b(?:except|excluding|not|other than|but|outside)\b")
GROUPS = re.compile(r"(?i)\b(?:north america|europe|european union|eu|commonwealth|africa|asia|caribbean|latin america|south america|oceania|english[- ]speaking|english[- ]language)\b")


def places(text):
    out = []
    for p in re.split(r"[,;/&]|\band\b", text or ""):
        p = re.sub(r"^the\s+", "", " ".join(re.findall(r"[^\W_]+", p.lower())))
        if p:
            out.append(PLACES.get(p, p.title()))
    return list(dict.fromkeys(out))


def covers(given, asked):
    if LIMITS.search(given):
        return list(asked), True
    if WORLD.search(given):
        return [], False
    left = [p for p in asked if p not in places(given)]
    return left, bool(left) and bool(GROUPS.search(given) or GROUPS.search(", ".join(left)) or any(WORLD.search(p) for p in left))


def look(it, on, asked, edition):
    """([what needs a new permission], [what the record can't say]) for one item."""
    need, ask, status = [], [], it.get("status", "to-check")
    g = it.get("grant") or {}
    if status in ("to-check", "needs-permission", "requested"):
        return [{"to-check": "nobody has decided yet whether it needs permission", "needs-permission": "it needs permission, and none is noted",
                 "requested": "permission was asked for, and no answer is noted"}[status]], []
    if status == "licensed" and not g:
        return [], ["it's marked licensed, with no end date or territory noted"]
    if status not in ("granted", "licensed"):
        return [], []                                      # public domain, fair use, your own, or not in the book: no license to run out
    end = g.get("expires")
    if not end:
        ask.append("no end date is noted")
    elif dt.date.fromisoformat(end) < on:
        need.append(f"it ends {fmt(end)}, before the printing")
    if not g.get("territory"):
        ask.append("no territory is noted")
    elif asked:
        left, judge = covers(g["territory"], asked)
        if left:
            (ask if judge else need).append(f"it covers \"{g['territory']}\"" + (f": is {', '.join(left)} in that?" if judge else f", not {', '.join(left)}"))
    if g.get("edition") and (not edition or g["edition"].strip().lower() != edition.strip().lower()):
        (need if edition else ask).append(f"it's for the {g['edition']} edition" + ("" if edition else ": is this printing that one?"))
    if g.get("note"):
        ask.append(f"its note says \"{g['note'][:120]}\"")
    return need, ask


def cmd_reprint(argv):
    from kit_author_rights import all_logs, bible_lines
    argv = list(argv)
    argv.remove("reprint")
    on, land, edition = opt(argv, "--on"), opt(argv, "--territory"), opt(argv, "--edition")
    if not on or len(argv) > 1 or argv and argv[0].startswith("--"):
        raise Fail(USAGE)
    on, asked, d = parse_day(on), places(land), books()
    logs = all_logs(d)
    if argv:
        b = find_book(d, argv[0])
        logs = [(t, lg) for t, lg in logs if t == b["title"]]
        if not logs:
            print(f"{b['title']}: no rights log yet, so Kit can't tell (kit-author rights \"{b['title'][:40]}\" scan MANUSCRIPT --write).")
            return 0
    if not logs:
        print('No rights logs yet: kit-author rights "TITLE" scan MANUSCRIPT --write')
        return 0
    again = unsure = 0
    for title, log in logs:
        rows = [(it, *look(it, on, asked, edition)) for it in log["items"]]
        bad, soft = [r for r in rows if r[1]], [r for r in rows if r[2] and not r[1]]
        over = [ln for urgent, ln in bible_lines(log["bible"], log.get("words") or 0) if urgent]
        n = len(bad) + len(over)
        again, unsure = again + n, unsure + len(soft)
        print(f"{title}, printing {fmt(on)}" + (f", sold in {', '.join(asked)}" if asked else "") + ": "
              + (f"{n} to clear first" if n else "nothing on record stands in its way") + (f", {len(soft)} the record can't settle" if soft else "") + ".")
        for mark, group in (("!", bad), ("?", soft)):
            for it, need, ask in group:
                who = (it.get("grant") or {}).get("from")
                print(f"  {mark} {it['id']} {it['kind']} ({it['where']}), \"{it['text'][:60]}\"" + (f", from {who}" if who else "") + ": " + "; ".join(need + ask) + ".")
        for ln in over:
            print(f"  ! {ln}.")
    if not asked and any((it.get("grant") or {}).get("territory") for _t, lg in logs for it in lg["items"]):
        print('Territories weren\'t checked: say where it will be sold, with --territory "US, Canada".')
    print("From what was typed into each permission. The letter itself decides, and Kit has asked nobody.")
    return 1 if again or unsure else 0
