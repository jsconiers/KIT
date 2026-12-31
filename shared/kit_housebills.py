"""kit_housebills: what the house uses by the day somebody was home, and two bills whose lines changed their unit (kit-household; 1.10).

  use        what the electric, gas, or water bill says was used, over the days somebody was home: a long trip isn't a saving
  bills      two bills side by side: a line that went from hours to half-days, or each to a box, before the prices are compared

use keeps its records with the rest of the house's (household/, private). bills reads the two files and keeps nothing.
"""
import csv
import datetime as dt
import io
import pathlib
import re

import kit_desk as desk
import kit_same
from kit_housemore import _add, _f, _one, _rows

USE = ('kit-household use "ELECTRIC" 412 kWh --from DAY --to DAY [--away "DAY to DAY"]... | use [ELECTRIC] | use away "DAY to DAY" | use drop N | use away drop N')


# ------------------------------------------------------------------ what the house uses, by the day somebody was home
def _stretch(text):
    parts = re.split(r"\s+(?:to|until|through)\s+|\s*\.\.\s*", (text or "").strip())
    if len(parts) != 2:
        raise desk.Fail(f'a trip is the day you left and the day you were back, like "2026-07-02 to 2026-07-20", not {text!r}')
    a, b = (desk.day_of(x, past=True) for x in parts)
    if b < a:
        raise desk.Fail("the day you were back is before the day you left")
    return a, b


def empty_days(away, a, b):
    """The days from A to B when nobody was home all day: the day you left and the day you were back count as home."""
    out = set()
    for w in away:
        x, end = dt.date.fromisoformat(w["from"]) + dt.timedelta(days=1), dt.date.fromisoformat(w["to"])
        while x < end:
            if a <= x <= b:
                out.add(x)
            x += dt.timedelta(days=1)
    return len(out)


def _figures(rows, away):
    """Each bill of one meter, oldest first: (row, its days, the days somebody was home). A day two bills share is the earlier one's."""
    out, last = [], None
    for r in sorted(rows, key=lambda r: r["from"]):
        a, b = dt.date.fromisoformat(r["from"]), dt.date.fromisoformat(r["to"])
        if last and a == last:
            a += dt.timedelta(days=1)
        days = (b - a).days + 1
        out.append((r, days, days - empty_days(away, a, b)))
        last = b
    return out


def _change(now, was):
    p = round(100 * (now - was) / was)
    return "the same" if not p else f"{'up' if p > 0 else 'down'} {abs(p)}%"


def cmd_use(hh, argv):
    argv = list(argv)
    trips, frm, to = desk.many(argv, "--away"), desk.opt(argv, "--from"), desk.opt(argv, "--to")
    writes = bool(trips or frm or to or argv[:1] in (["away"], ["drop"]) and len(argv) > 1)
    d = hh.load(writes)
    away, rows = _rows(d, "away"), _rows(d, "use")
    if argv[:1] == ["away"]:
        if argv[1:2] == ["drop"] and len(argv) == 3:
            away.remove(_one(away, argv[2], "trip"))
            hh.save(d)
            print("Dropped.")
            return 0
        trips, argv = trips + argv[1:], []
        if not trips:
            for w in sorted(away, key=lambda w: w["from"]):
                print(f"  {w['id']}. {_f(w['from'])} to {_f(w['to'])}")
            print(end="" if away else 'No trips written down yet: kit-household use away "2026-07-02 to 2026-07-20"\n')
            return 0
    elif argv[:1] == ["drop"]:
        if len(argv) != 2:
            raise desk.Fail(USE)
        rows.remove(_one(rows, argv[1], "bill"))
        hh.save(d)
        print("Dropped.")
        return 0
    spans = [_stretch(t) for t in trips]                    # all of them read before the first is kept
    if frm or to or len(argv) > 1:
        if len(argv) == 2 and re.fullmatch(r"[\d.,]+\s*[^\d\s].*", argv[1]):
            argv[1:] = re.match(r"([\d.,]+)\s*(.*)", argv[1]).groups()
        if len(argv) != 3 or not frm or not to:
            raise desk.Fail(USE)
        name, n, unit = " ".join(argv[0].split())[:40], desk.number(argv[1], "what was used"), " ".join(argv[2].split())[:20]
        a, b = desk.day_of(frm, past=True), desk.day_of(to, past=True)
        if b < a:
            raise desk.Fail("--to is before --from")
        mine = [r for r in rows if r["what"].lower() == name.lower()]
        other = next((r["unit"] for r in mine if r["unit"].lower() != unit.lower()), None)
        if other:
            raise desk.Fail(f"{name} is kept in {other}, not {unit}: give it in {other}, or a name of its own")
        clash = next((r for r in mine if r["from"] < b.isoformat() and a.isoformat() < r["to"] or (r["from"], r["to"]) == (a.isoformat(), b.isoformat())), None)
        if clash:
            raise desk.Fail(f"bill {clash['id']} already covers {_f(clash['from'])} to {_f(clash['to'])}. If it's wrong: kit-household use drop {clash['id']}")
        _add(d, "use", {"what": mine[0]["what"] if mine else name, "n": n, "unit": mine[0]["unit"] if mine else unit, "from": a.isoformat(), "to": b.isoformat()})
        argv = argv[:1]
    for a, b in spans:
        if not any((w["from"], w["to"]) == (a.isoformat(), b.isoformat()) for w in away):
            _add(d, "away", {"from": a.isoformat(), "to": b.isoformat()})
    if writes:
        hh.save(d)
    want = " ".join(argv).lower()
    names = list(dict.fromkeys(r["what"] for r in sorted(rows, key=lambda r: r["what"].lower()) if want in r["what"].lower()))
    if not names:
        print(("Kept. " if spans else "") + 'No bill written down yet: kit-household use "Electric" 412 kWh --from 2026-06-05 --to 2026-07-04')
        return 0
    for name in names:
        got = _figures([r for r in rows if r["what"] == name], away)
        unit = got[0][0]["unit"]
        print(name)
        prev = None
        for r, days, home in got:
            every, by = r["n"] / days, r["n"] / home if home else None
            print(f"  {r['id']}. {_f(r['from'])} to {_f(r['to'])}: {r['n']:g} {unit} over {desk.plural(days, 'day')}, {every:.1f} a day" + ("" if home == days else
                  f"; somebody home on {home}, {by:.1f} for each of those" if home else "; nobody home, so that's what an empty house uses"))
            if prev and by and prev[1] and prev[0]:
                whole, lived = _change(every, prev[0]), _change(by, prev[1])
                print(f"     Against the one before: {whole} by the calendar" + (f", {lived} by the days somebody was home." if (home, prev[2]) != (days, prev[3]) else "."))
            prev = (every, by, home, days)
    print("The day you left and the day you were back count as home. " + ("" if away else 'No trip is written down, so every day counts as one (use away "DAY to DAY"). ')
          + "An empty house still uses some, and Kit doesn't know the weather or how many were home.")
    return 0


# ------------------------------------------------------------------ a bill that changed its unit
UNITS = {"half-day": r"half[- ]days?", "hour": r"hours?|hrs?\.?", "day": r"days?", "week": r"weeks?|wks?\.?", "month": r"months?", "visit": r"visits?|trips?", "each": r"each|ea\.?|pcs?\.?|pieces?|items?|units?",
         "box": r"box(?:es)?|bx\.?", "case": r"cases?|cs\.?", "pack": r"packs?|packages?|pkgs?\.?|pk\.?", "dozen": r"dozens?|doz\.?|dz\.?", "pair": r"pairs?|pr\.?", "roll": r"rolls?", "bag": r"bags?",
         "square foot": r"sq\.?\s?ft\.?|square f(?:ee|oo)t", "foot": r"f(?:ee|oo)t|ft\.?", "mile": r"miles?|mi\.?", "gallon": r"gallons?|gal\.?", "pound": r"pounds?|lbs?\.?", "flat fee": r"flat(?: fee| rate)?|lump sum"}
ANY = "|".join(f"(?:{p})" for p in UNITS.values())
NUM = r"\d[\d,]*(?:\.\d+)?"
QTY = re.compile(rf"(?i)(?<![\d.,$/-])({NUM})\s*({ANY})(?![\w-])")
RATE = re.compile(rf"(?i)\$?\s*({NUM})\s*(?:/|per\b|an?\b)\s*({ANY})(?![\w-])")
AT = re.compile(rf"(?i)(?:@|\bat\b|\bx\b|\u00d7)\s*\$?\s*({NUM})")
MONEY = re.compile(r"\$\s*(\d[\d,]*(?:\.\d+)?)|(?<![\d.,])(\d[\d,]*\.\d\d)(?![\d%])")
SKIP = re.compile(r"(?i)^\W*(?:sub-?\s*total|total|tax|sales tax|amount due|balance|previous|payment|due|invoice|date|bill to)\b")
KNOWN = {("dozen", "each"): 12.0, ("pair", "each"): 2.0}


def unit_of(text):
    t = " ".join((text or "").strip().split())
    return next((k for k, p in UNITS.items() if re.fullmatch(rf"(?i)(?:{p})", t)), "")


def _n(s):
    return float(s.replace(",", ""))


def line(text):
    """{"what", "n", "unit", "rate", "whole"} from one line of a bill (WHOLE: the one amount on it, taken as the price of all of them), {} for one with a price and no unit Kit can read, or None for any other."""
    cells = [c.strip() for c in re.split(r"\s*\|\s*|\t+|\s{3,}", text) if c.strip()]
    text = re.sub(r"(?<![\d/])(\d+)\s+1/2(?!\d)", r"\1.5", " ".join(cells))
    text = re.sub(r"(?i)(?<![\d ] )(?<!\d)(?:1/2|half an?)[- ](day|hour)s?\b", r"1 half-\1", text)
    text = re.sub(r"(?i)\b1 half-hour\b", "0.5 hour", text)
    if SKIP.search(text):
        return None
    money = [_n(a or b) for a, b in MONEY.findall(text)]
    alone = next((i for i, c in enumerate(cells) if i and unit_of(c)), None)
    if alone is not None:                                    # a table: the unit has a column of its own
        nums = [(i, _n(c.lstrip("$ "))) for i, c in enumerate(cells) if i and re.fullmatch(rf"\$?\s*{NUM}", c)]
        qty = next((v for i, v in reversed(nums) if i < alone and "$" not in cells[i]), None)
        rest = [v for i, v in nums if i > alone]
        if qty is None and len(rest) > 1 and "$" not in cells[next(i for i, _v in nums if i > alone)] and "." not in cells[next(i for i, _v in nums if i > alone)]:
            qty = rest.pop(0)
        what, unit, rate = cells[0], unit_of(cells[alone]), rest[0] if len(rest) > 1 or rest and not qty else rest[0] / qty if rest and qty else None
    else:
        per, many = RATE.search(text), list(QTY.finditer(text))
        q = many[-1] if many else None
        if not per and not q:
            word = re.search(rf"(?i)(?<![\w-])(?:{UNITS['half-day']}|{UNITS['flat fee']}|each)(?![\w-])", text)
            if not word or not money:
                return {} if money else None
            what, unit, qty, rate = text[:word.start()], unit_of(word.group(0)), 1.0, money[0]
        else:
            unit = unit_of(per.group(2)) if per else unit_of(q.group(2))
            q = next((x for x in many if unit_of(x.group(2)) == unit), None)
            qty = _n(q.group(1)) if q else None
            at = AT.search(text, q.end()) if q else None
            rate = _n(per.group(1)) if per else _n(at.group(1)) if at else money[-1] / qty if money and qty else None
            what = text[:min(m.start() for m in (per, q) if m)]
            if not re.search(r"[^\W\d_]{3}", what):          # "12 hours of labor at $85"
                what = MONEY.sub(" ", AT.sub(" ", text[max(m.end() for m in (per, q) if m):]))
    what = " ".join(re.sub(r"[$@]|(?<![\w])\d{1,4}[/-]\d{1,2}(?:[/-]\d{2,4})?(?!\w)", " ", what).split()).strip(" -:,.|()")
    what = re.sub(r"(?i)^(?:of|for)\s+", "", what)
    if not re.search(r"[^\W\d_]{3}", what) or rate is None:
        return {} if money else None
    return {"what": what[:80], "n": qty, "unit": unit, "rate": rate, "whole": money[0] if len(money) == 1 and (qty or 1) != 1 and abs(rate * qty - money[0]) < .005 else None}


def read_bill(path):
    """([its lines], how many have a price and no unit)."""
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    try:
        if p.suffix.lower() == ".csv":
            text = [" | ".join(r) for r in csv.reader(io.StringIO(p.read_text(encoding="utf-8-sig", errors="replace")))]
        elif p.suffix.lower() in (".docx", ".pdf"):
            import kit_doctext
            text = [" | ".join(b.cells) if b.cells else b.text for b in kit_doctext.blocks(p)] if p.suffix.lower() == ".docx" else pdf_lines(p)
        elif p.suffix.lower() in (".txt", ".md"):
            text = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        else:
            raise desk.Fail(f"{p.name}: Kit reads a bill saved as .pdf, .docx, .csv, .txt, or .md")
    except (OSError, ValueError, RuntimeError) as e:
        raise desk.Fail(f"can't read {p.name}: {str(e)[:160]}")
    got = [x for x in (line(t) for t in text) if x is not None]
    return [x for x in got if x], sum(1 for x in got if not x)


def pdf_lines(p):
    """A PDF's lines as they're printed: a bill's columns are lost when its lines are joined into paragraphs."""
    import shutil
    import subprocess
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("reading a PDF needs pdftotext (poppler); save the bill as text instead")
    r = subprocess.run([exe, "-layout", str(p), "-"], capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode or not r.stdout.strip():
        raise RuntimeError("it has no words in it (a scan, or a damaged file)")
    return r.stdout.splitlines()


def _match(old, new):
    """[(old line, new line)] by the words that name them, the closest first; each line once."""
    names = [set(kit_same.names(x["what"])) for x in old], [set(kit_same.names(x["what"])) for x in new]
    score = sorted(((len(a & b) / len(a | b), -abs(i - j), i, j) for i, a in enumerate(names[0]) for j, b in enumerate(names[1]) if a | b), reverse=True)
    out, seen = [], (set(), set())
    for s, _d, i, j in score:
        if s >= .5 and i not in seen[0] and j not in seen[1]:
            out.append((i, j))
            seen[0].add(i)
            seen[1].add(j)
    return [(old[i], new[j]) for i, j in sorted(out)], [x for i, x in enumerate(old) if i not in seen[0]], [x for j, x in enumerate(new) if j not in seen[1]]


def _many(unit):
    return {"each": "single ones", "box": "boxes", "foot": "feet", "square foot": "square feet"}.get(unit, unit + "s")


def cmd_bills(hh, argv):
    argv = list(argv)
    same = dict(KNOWN)
    for s in desk.many(argv, "--is"):
        m = re.fullmatch(rf"\s*(.+?)\s*=\s*({NUM})\s*(.+?)\s*", s)
        a, b = (unit_of(m.group(1)), unit_of(m.group(3))) if m else ("", "")
        if not a or not b or a == b or not _n(m.group(2)):
            raise desk.Fail(f'--is says how many of one unit are in the other, like "half-day=4 hours" or "box=12 each", not {s!r}')
        same.pop((b, a), None)
        same[(a, b)] = _n(m.group(2))
    if len(argv) != 2:
        raise desk.Fail('kit-household bills OLD NEW [--is "half-day=4 hours"]...')
    (old, bare1), (new, bare2) = read_bill(argv[0]), read_bill(argv[1])
    if not old or not new:
        print(f"No line with a unit Kit can read (hours, days, each, box, case...) in {pathlib.Path(argv[0] if not old else argv[1]).name}, so there's nothing to compare.")
        return 0
    both, gone, added = _match(old, new)
    price = lambda x: f"${x['rate']:,.2f} {'an' if x['unit'] == 'hour' else 'a'} {x['unit']}" if x["unit"] not in ("each", "flat fee") else f"${x['rate']:,.2f} {'each' if x['unit'] == 'each' else 'flat'}"  # noqa: E731
    changed = [(a, b) for a, b in both if a["unit"] != b["unit"]]
    for a, b in changed:
        print(f"{b['what']}: it was {price(a)}, and now it's {price(b)}.")
        up, down = same.get((b["unit"], a["unit"])), same.get((a["unit"], b["unit"]))
        k = up or (1 / down if down else None)               # how many of the old unit are in one of the new
        if k and a["rate"]:
            now = b["rate"] / k
            print(f"  {'For one' if a['unit'] == 'each' else 'By the ' + a['unit']}, that's ${now:,.2f} against ${a['rate']:,.2f}: {_change(now, a['rate'])}.")
        elif "flat fee" in (a["unit"], b["unit"]):
            print("  A flat fee has no amount of work in it: ask what it covers before you compare the two.")
        elif a["rate"] and b["rate"]:
            big, small, r = (b, a, b["rate"] / a["rate"]) if b["rate"] >= a["rate"] else (a, b, a["rate"] / b["rate"])
            print(f"  The prices are even if {'an' if big['unit'] == 'hour' else 'a'} {big['unit']} is {r:.1f} {_many(small['unit'])}. The bills don't say how many it is; when you know: --is \"{big['unit']}=N {small['unit']}\"")
        for x, which in ((a, "old"), (b, "new")):
            if x["whole"]:
                print(f"  The {which} bill gives one amount for it, ${x['whole']:,.2f}, taken as the price of all {x['n']:g}.")
    kept = [(a, b) for a, b in both if a["unit"] == b["unit"]]
    moved = [(a, b) for a, b in kept if abs(a["rate"] - b["rate"]) >= .005]
    for a, b in moved:
        print(f"  {b['what']}: {price(a)} before, {price(b)} now" + (f", {_change(b['rate'], a['rate'])}" if a["rate"] else "") + ".")
    print((f"{desk.plural(len(changed), 'line')} changed its unit" if len(changed) == 1 else f"{len(changed)} lines changed their unit" if changed else "No line changed its unit")
          + f"; {len(kept)} kept it" + (f", {len(moved)} at another price" if moved else "") + ".")
    for word, rows in (("the old bill", gone), ("the new bill", added)):
        if rows:
            print(f"Only on {word}: " + "; ".join(x["what"] for x in rows[:8]) + (f"; and {len(rows) - 8} more" if len(rows) > 8 else "") + ".")
    if bare1 + bare2:
        print(f"{desk.plural(bare1 + bare2, 'line')} with a price and no unit Kit could read: look at those yourself.")
    print("Lines are matched by their words. Nothing was kept.")
    return 1 if changed else 0
