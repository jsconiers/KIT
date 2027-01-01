"""kit_tables: a document's tables added up again (1.8.48), for kit-tables. Reads; changes nothing.

  tables(path)      [{"where", "rows": [[cell, ...]]}] from Word, Markdown, PowerPoint, or CSV
  number(cell)      {"v", "unit", "step"} for "$1,200", "(450)", "12.5%", "3 h", "1.2M"; None when it isn't one
  check(rows)       [{"row", "col", "says", "is", "why"}]: totals, subtotals, a row's own total, quantity times price, shares
                    of a total, and a column whose units differ
  rounding(rows)    [{"row", "col", "each", "once", "says", "rows"}]: a total whose lines were each rounded, beside one rounded once at
                    the end, where the two differ, with the rows that make the difference (1.10.1)
  twice(rows)       [{"rows", "label", "amount", "groups"}]: one label with one amount under two subtotals, or under one and on a line
                    of its own (1.10.1). A question: two costs can match by chance
  balances(rows)    [{"row", "col", "says", "what", "n", "from", "to", "last"}]: a total that adds the balances of several months, or other
                    dates, as if each were that month's activity (1.10.1). A question too: the label may mean something else

A total is compared to within what rounding the cells could make: half of the last place shown, for each cell added. A
plain whole number is taken as exact.
"""
import csv
import decimal
import pathlib
import re

import kit_doctext as dtx

SCALE = {"k": 1e3, "m": 1e6, "mm": 1e6, "b": 1e9, "bn": 1e9}
NUM = re.compile(r"^(?P<neg>[-\u2212(])?\s*(?P<cur>US\$|USD|EUR|GBP|[$\u20ac\u00a3])?\s*(?P<neg2>[-\u2212])?(?P<n>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
                 r"\s*(?P<unit>%|[A-Za-z][A-Za-z/.]{0,14})?\s*(?P<close>\))?\s*[*\u2020]*$")
TOTAL = re.compile(r"(?i)^\W*(grand\s+total|total|totals|sum|overall)\b")
SUB = re.compile(r"(?i)^\W*(sub-?\s?total)\b")
QTY = re.compile(r"(?i)\b(qty|quantity|units?|count|hours|hrs|nodes|copies|number|no\.|#)\b|#")
PRICE = re.compile(r"(?i)\b(price|rate|each|unit cost|cost per|per unit|per hour|unit price)\b")
AMOUNT = re.compile(r"(?i)\b(total|amount|extended|line total|cost|subtotal)\b")
BALANCE = re.compile(r"(?i)\b(?:balances?|(?:month|quarter|year|period|week)[- ]end|(?:closing|ending|opening|beginning) (?:cash|stock|inventory|headcount|position|value)|headcount|outstanding|on hand)\b")
MOVED = re.compile(r"(?i)\b(?:transfer\w*|pay(?:ment|ments|ing)?|paid|chang\w*|adjust\w*|fees?|costs?|interest|charg\w*|add(?:ed|itions?)|writ\w+[- ]off|movements?|increas\w*|decreas\w*|net|new|sales|revenue|income|expens\w*|spen[dt]\w*|"
                   r"received|collected|deposit\w*|withdraw\w*|activity|issued|sold|bought|used|drawn|reduc\w*|average|avg|hir\w+|sheet)\b")      # a word beside "balance" that makes it money that moved
MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
PERIOD = re.compile(rf"(?i)^(?:(?:end of |as of |at )?(?:\d{{1,2}}[-/ ])?{MON}(?:[-/' ]*\d{{1,2}},?)?(?:[-/' ]*\d{{2,4}})?|\d{{4}}-\d{{2}}(?:-\d{{2}})?|\d{{1,2}}/\d{{1,2}}/\d{{2,4}}|q[1-4](?:[ '-]*(?:fy)?\d{{2,4}})?|(?:fy ?)?(?:19|20)\d\d|(?:week|month|quarter) \d{{1,2}})$")
SHARE = re.compile(r"(?i)%|percent|share")


def number(cell):
    s = re.sub(r"[*_`]", "", (cell or "")).replace("\u00a0", " ").strip()
    m = NUM.match(s)
    if not m or (m.group("neg") == "(") != bool(m.group("close")):
        return None
    unit, cur = (m.group("unit") or ""), m.group("cur") or ""
    raw = m.group("n").replace(",", "")
    step, v = 10.0 ** -(len(raw.split(".")[1]) if "." in raw else 0), float(raw)
    if step == 1 and unit != "%" and unit.lower() not in SCALE:
        step = 0.0                             # a whole number is taken as exact
    k = SCALE.get(unit.lower()) if cur or unit in ("k", "K", "M", "B", "bn", "MM") else None
    if k:
        v, step, unit = v * k, step * k, ""
    if m.group("neg") or m.group("neg2"):
        v = -v
    return {"v": v, "unit": {"US$": "$", "USD": "$"}.get(cur, cur) or unit, "step": step}


def tables(path):
    p = pathlib.Path(path)
    if p.suffix.lower() == ".csv":
        with open(p, newline="", encoding="utf-8-sig", errors="replace") as f:
            return [{"where": p.name, "rows": [r for r in csv.reader(f) if any(c.strip() for c in r)]}]
    out, last = [], None
    for b in dtx.blocks(p):
        if b.kind != "row":
            last = None
            continue
        n = int(re.search(r"row (\d+)$", b.where).group(1)) if re.search(r"row (\d+)$", b.where) else 1
        if last is None or n <= last:
            out.append({"where": b.section or "the start", "rows": []})
        out[-1]["rows"].append(list(b.cells))
        last = n
    names, seen = [t["where"] for t in out], {}
    for t, name in zip(out, names):
        seen[name] = seen.get(name, 0) + 1
        if names.count(name) > 1:
            t["where"] = f"{name}, table {seen[name]}"
    return out


def shown(v, like):
    places = len(f"{like['step']:.10f}".rstrip("0").split(".")[1]) if 0 < like["step"] < 1 else 0
    s = f"{abs(v):,.{places if abs(v - round(v)) < 1e-6 else max(places, 1 if like['unit'] == '%' else 2)}f}"
    s = f"${s}" if like["unit"] == "$" else f"{like['unit']}{s}" if like["unit"] in ("\u20ac", "\u00a3", "EUR", "GBP") else \
        f"{s}%" if like["unit"] == "%" else f"{s} {like['unit']}".strip()
    return f"-{s}" if v < 0 else s


def _grid(rows):
    """(the width, the rows made as wide as each other, each cell as a number or None, the heading row or blanks, {body row: "sub", "total" or ""})."""
    width = max(len(r) for r in rows)
    rows = [list(r) + [""] * (width - len(r)) for r in rows]
    nums = [[number(c) for c in r] for r in rows]
    head = rows[0] if not any(nums[0]) else [""] * width

    def kind(i):
        label = next((c for c in rows[i] if c.strip()), "")
        return "sub" if SUB.match(re.sub(r"[*_]", "", label)) else "total" if TOTAL.match(re.sub(r"[*_]", "", label)) else ""
    return width, rows, nums, head, {i: kind(i) for i in range(1 if head is rows[0] else 0, len(rows))}


def _shares(width, nums, head, kinds):
    return {j for j in range(width) if SHARE.search(head[j]) or sum(1 for i in kinds if nums[i][j] and nums[i][j]["unit"] == "%") > 1}


def _priced(width, nums, head, kinds, share_cols):
    """The quantity, price, and amount columns, each None when there isn't one."""
    q, p = [next((j for j in range(width) if rx.search(head[j]) and any(nums[i][j] for i in kinds)), None) for rx in (QTY, PRICE)]
    return q, p, next((j for j in range(width - 1, -1, -1) if j not in (q, p) and AMOUNT.search(head[j]) and j not in share_cols), None)


def _standing(label):
    """Whether a label names what's there at a moment (a balance, a headcount) and not what moved in between."""
    return bool(BALANCE.search(label)) and not MOVED.search(label)


def _period(rows, i):
    return next((c.strip() for c in rows[i] if PERIOD.match(c.strip(" *_"))), "")


def check(rows):
    if len(rows) < 2:
        return []
    width, rows, nums, head, kinds = _grid(rows)
    found = []

    def off(i, j, want, slack, why):
        n = nums[i][j]
        if n and abs(n["v"] - want) > slack + 1e-6:
            found.append({"row": i + 1, "col": j + 1, "says": rows[i][j].strip(), "is": shown(want, n), "why": why})
    share_cols = _shares(width, nums, head, kinds)
    dated = {j for j in range(width) if len({_period(rows, i) for i in kinds if nums[i][j] and not kinds[i]} - {""}) > 1}
    for j in range(width):
        body = [i for i in kinds if nums[i][j] and not kinds[i]]
        units = {nums[i][j]["unit"] for i in body if nums[i][j]["v"]}
        if len(units) > 1:
            by = {}
            for i in body:
                by.setdefault(nums[i][j]["unit"], []).append(i)
            few = min(by.items(), key=lambda x: len(x[1]))
            if len(by) == 2 and len(few[1]) * 3 <= len(body):       # one stray in a column that otherwise agrees
                i = few[1][0]
                found.append({"row": i + 1, "col": j + 1, "says": rows[i][j].strip(), "is": "",
                              "why": f"its unit isn't the column's ({next(u for u in by if u != few[0]) or 'none'})"})
            continue
        if PRICE.search(head[j]):
            continue
        since, subs, all_ = [], [], []
        for i in kinds:
            n = nums[i][j]
            if kinds[i] == "sub":
                if n and since:
                    off(i, j, sum(x["v"] for x in since), sum(x["step"] / 2 for x in since) + n["step"] / 2, "the rows above it add up to")
                    subs.append(n)
                since = []
            elif kinds[i] == "total":
                if n and all_ and n["v"] == all_[-1]["v"] and _standing(head[j]) and j in dated:
                    pass                       # month-end balances: the last one is the total there is (1.10.1)
                elif n and all_ and n["unit"] in units | {""}:
                    parts = subs if subs and not since else all_
                    off(i, j, sum(x["v"] for x in parts), sum(x["step"] / 2 for x in parts) + n["step"] / 2, "the column adds up to")
                since, subs, all_ = [], [], []
            elif n:
                since.append(n)
                all_.append(n)
    q, p, a = _priced(width, nums, head, kinds, share_cols)
    if None not in (q, p, a):
        for i in kinds:
            x, y, z = nums[i][q], nums[i][p], nums[i][a]
            if x and y and z and not kinds[i]:
                off(i, a, x["v"] * y["v"], abs(x["v"]) * y["step"] / 2 + abs(y["v"]) * x["step"] / 2 * (x["step"] < 1) + z["step"] / 2,
                    f"{head[q].strip()} times {head[p].strip()} is")
    elif width > 2 and TOTAL.match(head[-1].strip() or "-"):
        for i in kinds:
            z = nums[i][-1]
            parts = [nums[i][j] for j in range(width - 1) if nums[i][j] and j not in share_cols]
            if z and len(parts) > 1 and {x["unit"] for x in parts} == {z["unit"]}:
                off(i, width - 1, sum(x["v"] for x in parts), sum(x["step"] / 2 for x in parts) + z["step"] / 2, "the row adds up to")
    for j in share_cols:                       # each share of the one amount column beside it
        others = [k for k in range(width) if k not in share_cols and k not in (q, p)
                  and sum(1 for i in kinds if nums[i][k] and not kinds[i]) > 1]
        if len(others) != 1 or not re.search(r"(?i)% of|share|percent of", head[j]):
            continue
        whole = sum(nums[i][others[0]]["v"] for i in kinds if nums[i][others[0]] and not kinds[i])
        for i in kinds:
            n, x = nums[i][j], nums[i][others[0]]
            if n and x and whole and not kinds[i]:
                off(i, j, 100 * x["v"] / whole, n["step"] / 2 + 100 * x["step"] / 2 / abs(whole), f"its share of {head[others[0]].strip() or 'the total'} is")
    best = {}
    for f in found:
        best.setdefault((f["row"], f["col"]), f)
    return sorted(best.values(), key=lambda f: (f["row"], f["col"]))


def rounding(rows):
    """Worked from the quantities and prices as shown. A table where a line isn't its own product, rounded, is left alone: either it's wrong
    (check says so) or its price holds more places than it shows, and then the second total can't be known."""
    if len(rows) < 2:
        return []
    width, rows, nums, head, kinds = _grid(rows)
    q, p, a = _priced(width, nums, head, kinds, _shares(width, nums, head, kinds))
    if None in (q, p, a):
        return []
    D = lambda n: decimal.Decimal(repr(round(n["v"], 9)))  # noqa: E731
    place = D({"v": max([nums[i][a]["step"] for i in kinds if nums[i][a]] or [0]) or 1.0})
    near = lambda v, how=decimal.ROUND_HALF_UP: (v / place).quantize(decimal.Decimal(1), rounding=how) * place  # noqa: E731
    out, each, once, rest, lines, ok, units = [], decimal.Decimal(0), decimal.Decimal(0), decimal.Decimal(0), [], True, set()
    for i in kinds:
        x, y, z = nums[i][q], nums[i][p], nums[i][a]
        if not z or kinds[i] == "sub":
            continue
        if kinds[i] == "total":
            if ok and lines and units == {z["unit"]} and near(once) != each:
                out.append({"row": i + 1, "col": a + 1, "says": rows[i][a].strip(), "each": shown(float(each + rest), z), "once": shown(float(near(once) + rest), z), "rows": lines,
                            "which": "each" if D(z) == each + rest else "once" if D(z) == near(once) + rest else ""})
            each, once, rest, lines, ok, units = decimal.Decimal(0), decimal.Decimal(0), decimal.Decimal(0), [], True, set()
            continue
        units.add(z["unit"])
        if not x or not y:                     # a fee or a tax with no quantity: the same either way
            rest += D(z)
            continue
        v = D(x) * D(y)
        ok = ok and D(z) in (near(v), near(v, decimal.ROUND_HALF_EVEN))
        each, once = each + D(z), once + v
        if v != D(z):
            lines.append({"row": i + 1, "says": rows[i][a].strip(), "is": f"{v.normalize():f}"})
    return out


def twice(rows):
    if len(rows) < 2:
        return []
    width, rows, nums, head, kinds = _grid(rows)
    share_cols = _shares(width, nums, head, kinds)
    a = _priced(width, nums, head, kinds, share_cols)[2]
    flat = lambda s: " ".join(re.sub(r"[*_`]", "", s).lower().split()).strip(" :.-")  # noqa: E731
    found, lines, subs, since = [], [], [], []

    def told():
        """One table's worth of lines, up to its total: two tables in one (option A, option B) may each hold the same cost."""
        here = lines + [dict(x, group="a line of its own") for x in since]
        for n, x in enumerate(here):
            for y in here[n + 1:]:
                if x["label"] and (x["label"], x["amount"]) == (y["label"], y["amount"]) and x["group_n"] != y["group_n"] and subs:
                    found.append({"rows": [x["row"], y["row"]], "label": x["said"], "amount": x["shown"], "groups": [x["group"], y["group"]]})
        for s in subs:                         # the group's own sum, and a line by the group's name with the same amount
            for x in here:
                if x["label"] and x["label"] == s["label"] and x["amount"] == s["amount"] and x["group_n"] != s["group_n"]:
                    found.append({"rows": sorted([s["row"], x["row"]]), "label": x["said"], "amount": x["shown"], "groups": [s["group"], x["group"]]})
    for i in kinds:
        label = next((c for c in rows[i] if c.strip() and not number(c)), "")
        cells = [(j, nums[i][j]) for j in range(width) if nums[i][j] and j not in share_cols and a in (None, j)]
        row = {"row": i + 1, "said": re.sub(r"[*_`]", "", label).strip(), "label": flat(label), "amount": tuple((j, n["v"], n["unit"]) for j, n in cells), "shown": rows[i][cells[-1][0]].strip() if cells else "", "group_n": len(subs)}
        if kinds[i] == "total":
            told()
            lines, subs, since = [], [], []
        elif kinds[i] == "sub":
            name = re.sub(r"(?i)^\W*(?:of|for)?\W*", "", SUB.sub("", re.sub(r"[*_`]", "", label)))
            row.update(group=row["said"] + ("" if name else f" (row {i + 1})"), label=flat(name))
            lines += [dict(x, group=row["group"]) for x in since]
            subs.append(row)
            since = []
        elif any(n["v"] for _j, n in cells):
            since.append(row)
    told()
    return found


def balances(rows):
    if len(rows) < 2:
        return []
    width, rows, nums, head, kinds = _grid(rows)
    found = []

    def ask(i, j, parts, what):
        """PARTS: [(the period, its number, its cell)], in the table's order."""
        n = nums[i][j]
        if not n or len({p for p, _n, _c in parts}) < 2 or not all(p for p, _n, _c in parts) or sum(1 for _p, x, _c in parts if x["v"]) < 2 or n["v"] == parts[-1][1]["v"]:
            return
        if abs(n["v"] - sum(x["v"] for _p, x, _c in parts)) <= sum(x["step"] / 2 for _p, x, _c in parts) + n["step"] / 2 + 1e-6:
            found.append({"row": i + 1, "col": j + 1, "says": rows[i][j].strip(), "what": re.sub(r"[*_`]", "", what).strip(), "n": len(parts), "from": parts[0][0], "to": parts[-1][0], "last": parts[-1][2].strip()})
    for j in range(width):
        if not _standing(head[j]):
            continue
        since, all_ = [], []
        for i in kinds:
            if kinds[i]:
                ask(i, j, since if kinds[i] == "sub" else all_, head[j])
                since, all_ = [], all_ if kinds[i] == "sub" else []
            elif nums[i][j]:
                since.append((_period(rows, i), nums[i][j], rows[i][j]))
                all_.append(since[-1])
    cols = [j for j in range(width) if PERIOD.match(head[j].strip(" *_"))]
    last = next((j for j in range(width) if TOTAL.match(head[j].strip() or "-")), None)
    if last is not None and len(cols) > 1:     # the months across the top, and a total at the end of each row
        for i in kinds:
            label = next((c for c in rows[i] if c.strip() and not number(c)), "")
            if _standing(label):
                ask(i, last, [(head[j].strip(" *_"), nums[i][j], rows[i][j]) for j in cols if nums[i][j]], label)
    return found
