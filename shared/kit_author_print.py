"""kit_author_print: a print estimate for each trim, and the copies you gave away (kit-author; 1.9.3). Its commands and files are
kit-author's; who was sent a copy stays with the sales records, readable only by you.

  cmd_signatures(argv)   kit-author signatures: pages, blank pages, and chapter openings at each trim, for a printer's multiple
  cmd_courtesy(argv)     kit-author courtesy: who got a complimentary copy, which edition, and why
"""
import math
import re
import unicodedata

from kit_author_base import Fail, fmt, opt, today
from kit_author_books import books, find_book
from kit_author_stock import _left, _move, sales, save_sales

SIDE, HEAD = 1.375, 1.5      # inches of a page's width and height that aren't text: inside and outside margins, top and bottom


def area(t):
    return max(0.5, t[0] - SIDE) * max(0.5, t[1] - HEAD)


def cmd_signatures(argv):
    import kit_printcheck as pc
    argv = list(argv)
    pages, now, trims, mult, chapters = opt(argv, "--pages"), opt(argv, "--trim", "6x9"), opt(argv, "--try", "5x8,5.5x8.5,6x9"), opt(argv, "--multiple", "16"), opt(argv, "--chapters", "")
    usage = "signatures --pages 243 [--trim 6x9] [--try 5x8,5.5x8.5,6x9] [--multiple 16] [--chapters 1,15,33]"
    if argv or not (pages or "").isdigit() or not int(pages) or not mult.isdigit() or not 2 <= int(mult) <= 96:
        raise Fail(usage)
    pages, mult, base = int(pages), int(mult), pc.parse_trim(now)
    sizes = [pc.parse_trim(x) for x in trims.split(",")]
    starts = [x.strip() for x in chapters.split(",") if x.strip()]
    if not base or not all(sizes) or not all(x.isdigit() and 0 < int(x) <= pages for x in starts):
        raise Fail(usage + "; a trim is like 6x9, and a chapter's page is one of the book's")
    starts, bad = [int(x) for x in starts], 0
    print(f"{pages} pages at {pc.trim_name(base)}, printed {mult} pages at a time:")
    for t in sizes:
        r = area(base) / area(t)
        n = pages if t == base else math.ceil(pages * r)
        total = math.ceil(n / mult) * mult
        at = [(s, s if t == base else 1 + round((s - 1) * r)) for s in starts]
        left = [(s, p) for s, p in at if p % 2 == 0 and (s % 2 or t == base)]
        bad += bool(left)
        print(f"  {pc.trim_name(t)}: {'' if t == base else 'about '}{n} pages, {total} printed, {total - n} blank" + (f" ({n - (total - mult)} more than {total - mult})" if 0 < n - (total - mult) <= mult // 4 and total > mult else ""))
        for s, p in left:
            print(f"    the chapter on page {s} opens on a left-hand page{'' if t == base else f', about {p}'}: a blank page before it moves it to the right")
    print("An estimate from the text's area at the same type size and margins. The page count of the laid-out file decides.")
    return 1 if bad else 0


def name_key(who):
    """A name to compare, in any alphabet (1.9.4)."""
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", who).casefold()))


def cmd_courtesy(argv):
    argv = list(argv)
    again = "--again" in argv
    argv = [a for a in argv if a != "--again"]
    who, why, ed, n = opt(argv, "--to"), opt(argv, "--for"), opt(argv, "--edition", "paperback"), opt(argv, "--copies", "1")
    d = sales()
    rows = d.setdefault("courtesy", [])
    if not who and not why:
        want = find_book(books(), " ".join(argv))["title"] if argv else ""
        got = [r for r in rows if not want or r["book"] == want]
        for r in got[-60:]:
            print(f"  {fmt(r['day'])}  {r['n']} {r['book']} ({r['edition']}) to {r['to']}: {r['why']}")
        print(f"{sum(r['n'] for r in got)} complimentary cop{'y' if sum(r['n'] for r in got) == 1 else 'ies'}, to {len({r['to'].lower() for r in got})}." if got else
              'None noted: kit-author courtesy "TITLE" --to NAME --for "WHY" [--edition paperback]')
        return 0
    if len(argv) != 1 or not who or not why or not n.isdigit() or not 1 <= int(n) <= 100:
        raise Fail('courtesy "TITLE" --to NAME --for "WHY" [--edition paperback] [--copies 1] [--again]')
    b, n, key = find_book(books(), argv[0]), int(n), name_key(who)
    if not key:
        raise Fail("who is it to? A name, with letters in it")
    had = [r for r in rows if r["book"] == b["title"] and name_key(r["to"]) == key]
    if had and not again:
        raise Fail(f"{who} was sent {b['title']} already: {fmt(had[-1]['day'])}, {had[-1]['edition']}, {had[-1]['why']}. Nothing was noted; --again if it's meant")
    rows.append({"book": b["title"], "to": who[:80], "why": why[:200], "edition": ed[:40], "n": n, "day": today().isoformat()})
    have = _left(d, b["title"])["left"]
    if ed.lower() != "ebook" and have >= n:
        _move(d, b["title"], "given", n, note="complimentary")
    save_sales(d)
    print(f"Noted: {n} {b['title']} ({ed}) to {who}, {why}." + (f" {_left(d, b['title'])['left']} left." if ed.lower() != "ebook" and have >= n else "" if ed.lower() == "ebook" else
                                                              f" Your count has {have}, so it wasn't taken off it."))
    return 0
