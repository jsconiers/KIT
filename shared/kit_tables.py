"""kit_tables: a document's tables added up again (1.8.48), for kit-tables. Reads; changes nothing.

  tables(path)      [{"where", "rows": [[cell, ...]]}] from Word, Markdown, PowerPoint, or CSV
  number(cell)      {"v", "unit", "step"} for "$1,200", "(450)", "12.5%", "3 h", "1.2M"; None when it isn't one
  check(rows)       [{"row", "col", "says", "is", "why"}]: totals, subtotals, a row's own total, quantity times price, shares
                    of a total, and a column whose units differ

A total is compared to within what rounding the cells could make: half of the last place shown, for each cell added. A
plain whole number is taken as exact.
"""
import csv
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


def check(rows):
    if len(rows) < 2:
        return []
    width = max(len(r) for r in rows)
    rows = [list(r) + [""] * (width - len(r)) for r in rows]
    nums = [[number(c) for c in r] for r in rows]
    head = rows[0] if not any(nums[0]) else [""] * width
    first = 1 if head is rows[0] else 0
    found = []

    def kind(i):
        label = next((c for c in rows[i] if c.strip()), "")
        return "sub" if SUB.match(re.sub(r"[*_]", "", label)) else "total" if TOTAL.match(re.sub(r"[*_]", "", label)) else ""
    kinds = {i: kind(i) for i in range(first, len(rows))}

    def off(i, j, want, slack, why):
        n = nums[i][j]
        if n and abs(n["v"] - want) > slack + 1e-6:
            found.append({"row": i + 1, "col": j + 1, "says": rows[i][j].strip(), "is": shown(want, n), "why": why})
    share_cols = {j for j in range(width) if SHARE.search(head[j]) or sum(1 for i in kinds if nums[i][j] and nums[i][j]["unit"] == "%") > 1}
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
                if n and all_ and n["unit"] in units | {""}:
                    parts = subs if subs and not since else all_
                    off(i, j, sum(x["v"] for x in parts), sum(x["step"] / 2 for x in parts) + n["step"] / 2, "the column adds up to")
                since, subs, all_ = [], [], []
            elif n:
                since.append(n)
                all_.append(n)
    q, p = [next((j for j in range(width) if rx.search(head[j]) and any(nums[i][j] for i in kinds)), None) for rx in (QTY, PRICE)]
    a = next((j for j in range(width - 1, -1, -1) if j not in (q, p) and AMOUNT.search(head[j]) and j not in share_cols), None)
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
