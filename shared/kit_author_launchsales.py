"""kit_author_launchsales: what the launch plan moved (kit-author launch "TITLE" sales; 1.10.1): the launch tasks done in each month, beside that month's sales
and the next one's. For you alone: sales never go in a text. It reads the checklist and the royalty totals and changes neither.

Totals come by the month, so Kit can't say which of a month's tasks sold a book, or that any of them did. A month with no report is said to have none,
never taken as no sales.
"""
import re

from kit_author_base import Fail, today
from kit_author_books import books, checklist, find_book
from kit_author_dashboard import mlabel, month_add
from kit_author_royalties import ledger

PAGES = "kenp pages"


def is_title(name, title):
    """A report's title for this book: the same, or with its subtitle after it; "Tides and Moons" isn't "Tides"."""
    a, b = (" ".join(x.lower().split()) for x in (name, title))
    return a == b or bool(re.match(re.escape(b) + r"\s*[:(\[\u2013\u2014]|" + re.escape(b) + r"\s+-\s", a))


def month_sales(rows, month):
    mine = [r for r in rows if r["month"] == month]
    money = {}
    for r in mine:
        money[r["currency"]] = money.get(r["currency"], 0) + r["royalty"]
    return {"units": sum(r["units"] for r in mine if r["format"] != PAGES), "pages": sum(r["units"] for r in mine if r["format"] == PAGES), "money": money}


def say(s):
    return f"{s['units']:,.0f} sold" + (f", {s['pages']:,.0f} pages read" if s["pages"] else "") + (", " + ", ".join(f"{v:,.2f} {k}" for k, v in sorted(s["money"].items())) if s["money"] else "")


def cmd_sales(argv):
    argv = list(argv)
    if len(argv) != 2:
        raise Fail('launch "TITLE" sales')
    b = find_book(books(), argv[0])
    rows = ledger()["rows"]
    mine = [r for r in rows if is_title(r["title"], b["title"])]
    done = {}
    todo = 0
    for _n, _o, item, _due, on in checklist(b):
        if on:
            done.setdefault(on[:7], []).append((on, item))
        else:
            todo += 1
    if not done:
        print(f"{b['title']}: no launch task is marked done yet, so there's nothing to set beside the sales.")
        return 0
    if not mine:
        print(f"{b['title']}: no sales under that title in the royalty reports imported (kit-author royalties import FILE).")
        return 0
    platforms = {r["platform"] for r in mine}
    came = {(r["platform"], r["month"]) for r in rows}     # a month a store reported on any book is a month it reported
    now = today().isoformat()[:7]

    def line(month):
        gone = sorted(p for p in platforms if (p, month) not in came)
        if len(gone) == len(platforms):
            return "no report yet" if month >= now else "no report imported, so not known"
        return say(month_sales(mine, month)) + (f" (without {' and '.join(gone)}, which {'has' if len(gone) == 1 else 'have'} no report for it)" if gone else "") + (", so far" if month == now else "")
    print(f"{b['title']}: what was done, and what sold. For you alone: never in a text.")
    for month in sorted(done):
        print(f"\n{mlabel(month)}:")
        for on, item in sorted(done[month]):
            print(f"  {int(on[8:10]):>2}  {item}")
        for name, m in (("the month before", month_add(month, -1)), ("that month", month), ("the month after", month_add(month, 1))):
            print(f"    {name + ', ' + mlabel(m) + ':':<32} {line(m)}")
        if len(done[month]) > 1:
            print(f"    {len(done[month])} tasks share this month, and the reports come by the month: Kit can't tell which of them moved anything.")
    print(f"\nSales after a task aren't sales because of it. The days are the ones you marked each task done." + (f" {todo} task{'s' if todo != 1 else ''} not done yet." if todo else ""))
    return 0
