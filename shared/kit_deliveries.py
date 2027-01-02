"""kit_deliveries: one invoice, several deliveries (1.10.2): which of its lines are still waiting for goods, even when the total agrees.

  kit-household deliveries INVOICE DELIVERY [DELIVERY...]
        each is a .csv, .xlsx, .docx, .pdf, .txt, or .md file with a table or a list of its lines: what it is, and how many. A delivery note
        that says both how many were ordered and how many came is read by what came

  lines(rows)                  ([{"code", "what", "n", "unit", "row"}], [lines that couldn't be read], {"number", "date"})
  match(wanted, arrived)       ([(line, [(which note, how many)])], [(note, line, why it fits none)])

A line is matched by its item number when both have one, and by its words otherwise. Charges that aren't goods (shipping, tax, labor) are left
out and named. Nothing is kept. Standard library only.
"""
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_housebills
import kit_rowsin
import kit_same

CAME = re.compile(r"(?i)\b(?:shipped|delivered|received|this shipment|sent|picked|packed)\b")
LEFT = re.compile(r"(?i)\b(?:back ?order(?:ed)?|outstanding|remaining|to follow|balance|open|due)\b")
MANY = re.compile(r"(?i)^(?:qty|quantity|quantities|count|units?|pieces|pcs|no\. of|number of|how many)\b|\b(?:qty|quantity)\b")
ORDER = re.compile(r"(?i)\border(?:ed)?\b")
WHAT = re.compile(r"(?i)^(?:item|items|description|product|goods|material|part|article|details?|what)\b(?!\s*(?:no|num|number|#|code|id))")
CODE = re.compile(r"(?i)^(?:sku|code|(?:item|part|product|article|catalog|model|stock)\s*(?:no|num|number|#|code|id)\b.*|upc|model)\.?$")
UNIT = re.compile(r"(?i)^(?:unit|units of measure|uom|u/m|unit of measure|pack|per)$")
FEE = re.compile(r"(?i)^(?:[\w&-]+ ){0,2}(?:shipping|freight|delivery|postage|handling|tax|vat|labou?r|installation|discount|credit|deposit|surcharge|warranty)(?: (?:fees?|charges?|costs?|hours?))?\s*(?:[(@\d].*)?$")
SUM = re.compile(r"(?i)^\W*(?:sub ?-?total|(?:grand |invoice |order )?totals?(?: due| paid| items| units| pieces| quantity| qty)?|amount (?:due|paid)|balance(?: due)?|paid|payment(?: received| due)?|thank you.*|terms.*)\W*(?:[$\d].*)?$")
NOTE = re.compile(r"(?i)\b(?:(?:packing (?:slip|list)|delivery (?:note|ticket|slip|order)|shipment|dispatch note|bill of lading)\s*(?:no\.?|num(?:ber)?|#|id)?|(?:slip|note|ticket)\s*(?:no\.?|number|#))\s*[:#]?\s*([A-Z]{0,5}-?\d[\w-]*)")
STREET = re.compile(r"(?i)\b(?:street|st|avenue|ave|road|rd|drive|dr|lane|ln|blvd|boulevard|way|court|ct|highway|hwy|suite|ste|floor|p\.? ?o\.? box)\b\.?(?:\W|$)")
LOOSE = (re.compile(r"(?i)^(?P<n>\d[\d,]*)\s*(?:x|\u00d7|ea\.?|each|pcs?\.?|units?|no\.)?\s+(?:of\s+)?(?P<w>[^\W\d_].*)$"),
         re.compile(r"(?i)^(?P<w>.*[^\W\d_].*?)\s*(?:[-:,(]|\bx|\u00d7|\bqty\.?:?|\bquantity:?)\s*(?P<n>\d[\d,]*)\s*(?:ea\.?|each|pcs?\.?|units?)?\)?$"))


def _columns(head):
    """{what, code, n, unit} by place, or None when the row isn't a heading."""
    what, code = next((i for i, c in enumerate(head) if WHAT.match(c)), None), next((i for i, c in enumerate(head) if CODE.match(c)), None)
    came = [i for i, c in enumerate(head) if CAME.search(c) and not LEFT.search(c) and not re.search(r"(?i)date|by|method|via|to\b", c)]
    plain = [i for i, c in enumerate(head) if (MANY.search(c) or re.match(r"(?i)ordered$", c)) and not LEFT.search(c) and not UNIT.match(c) and not re.search(r"(?i)price|cost|rate", c)]
    n = came[0] if came else next((i for i in plain if not ORDER.search(head[i])), None)
    asked = next((i for i in plain if ORDER.search(head[i])), None) if n is None else None
    if what is None and code is None or n is None and asked is None and not any(LEFT.search(c) for c in head):
        return None
    return {"what": what, "code": code, "n": n if n is not None else asked, "ordered": n is None, "unit": next((i for i, c in enumerate(head) if UNIT.match(c)), None)}


def lines(rows, slip=False):
    """SLIP: a delivery note, where a column that says only what was ordered isn't what came."""
    got, odd, cols, width, spaced = [], [], None, 0, False
    text = [" ".join(r) for r in rows]
    about = {"number": "", "date": None}
    for t in text[:25]:
        m = NOTE.search(t)
        about["number"] = about["number"] or (m.group(1).upper() if m else "")
        about["date"] = about["date"] or next(iter(kit_rowsin.days(t)), None)
    table = any(len(r) > 1 and _columns(r) for r in rows)
    for n, (r, t) in enumerate(zip(rows, text), 1):
        head = _columns(r) if len(r) > 1 else None
        if head:
            cols, width, spaced = head, len(r), isinstance(r, kit_rowsin.Spaced)
            continue
        if SUM.match(t) or not re.search(r"[^\W\d_]", t):
            continue
        if cols:
            if len(r) < 2:
                continue
            if spaced and len(r) != width:
                odd.append(t)
                continue
            cell = lambda k: r[cols[k]] if cols[k] is not None and cols[k] < len(r) else ""  # noqa: E731, B023
            what, code = cell("what") or cell("code"), cell("code")
            if not what:
                continue
            many = None if slip and cols["ordered"] else kit_rowsin.number(re.sub(r"(?i)\s*(?:ea|each|pcs?|units?)\.?$", "", cell("n")))
            unit = (kit_housebills.unit_of(cell("unit")) or cell("unit").lower()) if cell("unit") else ""
        else:
            if table or NOTE.search(t) or kit_rowsin.days(t) or STREET.search(t) or re.match(r"(?i)(?:invoice|order|po|p\.o\.|account|phone|page|tel|fax|customer|ship to|bill to)\b", t):
                continue                                     # what stands over or under a table isn't one of its lines
            figures = [kit_rowsin.number(c) for c in r]
            m = next((m for m in (rx.match(t) for rx in LOOSE) if m), None) if len(r) <= 2 else None
            if len(r) == 2 and [f is None for f in figures] in ([True, False], [False, True]) and "$" not in t:
                what, many = (r[0], figures[1]) if figures[0] is None else (r[1], figures[0])
            elif m and "$" not in t:
                what, many = m.group("w").strip(" -:,("), float(m.group("n").replace(",", ""))
            else:
                odd += [t] if len(r) > 1 and any(f is not None for f in figures) else []
                continue
            code, unit = "", ""
        got.append({"what": what[:100], "code": re.sub(r"\W", "", code).upper(), "n": many, "unit": {"ea": "each", "pc": "each", "pcs": "each", "piece": "each", "unit": "each"}.get(unit.rstrip("."), unit.rstrip(".")), "row": n})
    return got, odd, about


def _words(x):
    return set(kit_same.names("item " + x["what"])) - {"item"}      # a size in front ("6 ft table") isn't a count


def _fits(a, b):
    """How well two lines are one thing: 2 by their number, 0 to 1 by their words."""
    if a["code"] and b["code"]:
        return 2 if a["code"] == b["code"] else 0
    x, y = _words(a), _words(b)
    figures = [{w for w in s if re.search(r"\d", w)} for s in (x, y)]
    if figures[0] and figures[1] and figures[0] != figures[1]:            # a 6 ft table isn't an 8 ft one
        return 0
    alike = len(x & y) / len(x | y) if x | y else 0
    return alike if alike >= .75 or x <= y or y <= x else 0                # a black chair isn't the blue one


def match(wanted, notes):
    came, stray = [[] for _ in wanted], []
    for name, got in notes:
        for x in got:
            score = sorted(((_fits(w, x), i) for i, w in enumerate(wanted)), key=lambda s: (-s[0], s[1]))
            best = [i for s, i in score if s == score[0][0]] if score and score[0][0] >= .5 else []
            near = [wanted[i]["what"] for s, i in score if s > 0]
            if not best and near:
                stray.append((name, x, "it says too little to be sure of: it could be " + "; ".join(near[:4])))
            elif not best:
                stray.append((name, x, "it isn't on the invoice, as far as its words go"))
            elif len(best) > 1:
                stray.append((name, x, "it fits more than one line: " + "; ".join(wanted[i]["what"] for i in best[:4])))
            elif x["unit"] != wanted[best[0]]["unit"] and x["unit"] and wanted[best[0]]["unit"]:
                stray.append((name, x, f"the note counts by the {x['unit']} and the invoice by the {wanted[best[0]]['unit']}"))
            else:
                came[best[0]].append((name, x["n"]))
    return list(zip(wanted, came)), stray


def _together(got):
    """One item on two lines of the invoice is one thing to wait for."""
    out = []
    for x in got:
        old = next((o for o in out if (o["code"] and o["code"] == x["code"] or not (o["code"] and x["code"]) and _words(o) == _words(x)) and o["unit"] == x["unit"]), None)
        if old and old["n"] is not None and x["n"] is not None:
            old["n"] += x["n"]
            old["lines"] += 1
        else:
            out.append(dict(x, lines=1))
    return out


def cmd_deliveries(_hh, argv):
    argv = list(argv)
    if len(argv) < 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-household deliveries INVOICE DELIVERY [DELIVERY...]")
    got, odd, _about = lines(kit_rowsin.rows(argv[0]))
    fees, goods = [x for x in got if FEE.search(x["what"])], [x for x in got if not FEE.search(x["what"])]
    blank = [x for x in goods if x["n"] is None]
    wanted = _together([x for x in goods if x["n"]])
    name = pathlib.Path(argv[0]).name
    if not wanted:
        print(f"No line in {name} says what it is and how many, so there's nothing to match a delivery to.")
        return 0
    notes, seen, said, unsaid = [], {}, [], []
    for a in argv[1:]:
        label = pathlib.Path(a).name
        slip, bad, about = lines(kit_rowsin.rows(a), slip=True)
        goods_in = [x for x in slip if not FEE.search(x["what"])]
        key = about["number"] or ""
        shape = tuple(sorted((x["code"] or x["what"].lower(), x["n"] or 0) for x in goods_in))
        if key and key in seen and seen[key][1] == shape:
            said.append(f"{label} is the same note as {seen[key][0]} (number {key}, the same lines), so it's counted once")
            continue
        twin = next((n for n, (_l, s) in seen.items() if s == shape and shape), None)
        if twin is not None:
            said.append(f"{label} has the same lines as {seen[twin][0]}" + (f", and the same number ({key})" if key and key == twin else "") + ". Both are counted: check that it isn't one delivery twice")
        seen[key or label] = (label, shape)
        if not goods_in:
            said.append(f"Nothing in {label} says what came and how many, so it isn't counted")
        odd += [f"{label}: {t}" for t in bad]
        unsaid += [f"{label}: {x['what']}" for x in goods_in if x["n"] is None]
        notes.append((label + (f", {kd.fmt(about['date'])}" if about["date"] else ""), [x for x in goods_in if x["n"] is not None]))
    rows, stray = match(wanted, notes)
    short = [(w, c, w["n"] - sum(n for _l, n in c)) for w, c in rows]
    waiting, over = [x for x in short if x[2] > 0], [x for x in short if x[2] < 0]
    asked, came = sum(w["n"] for w in wanted), sum(x["n"] for _l, xs in notes for x in xs)
    print(f"{name}: {desk.plural(len(wanted), 'line')} of goods, {asked:g} in all. {desk.plural(len(notes), 'delivery', 'deliveries')}: {came:g} in all.")
    if asked == came and (waiting or stray):
        print("The totals agree, and that hides what's below.")
    for w, c, n in waiting:
        unit = f" ({w['unit']})" if w["unit"] not in ("", "each") else ""
        print(f"Still waiting: {w['what']}: {n:g} of {w['n']:g}{unit}" + (" (" + "; ".join(f"{k:g} in {lab}" for lab, k in c) + ")" if c else ", none has come") + (f". It's on {w['lines']} lines of the invoice" if w["lines"] > 1 else "") + ".")
    for w, c, n in over:
        print(f"More than billed: {w['what']}: {-n:g} over the {w['n']:g}.")
    for lab, x, why in stray:
        print(f"Not matched: {x['n']:g} {x['what']} ({lab}): {why}.")
    full = len(short) - len(waiting) - len(over)
    if not waiting:
        print("Every line of goods has come in full." if not stray and not over else "No line is short, by what could be matched.")
    elif full:
        print(f"{full} {'has' if full == 1 else 'have'} come in full.")
    if unsaid:
        print("Came, with no count on the note of how many (not counted; a note may say only what was ordered): " + "; ".join(unsaid[:6]) + (f"; and {len(unsaid) - 6} more" if len(unsaid) > 6 else "") + ".")
    if blank:
        print("On the invoice with no count: " + "; ".join(x["what"] for x in blank[:6]) + ".")
    if fees:
        print("Left out, as not goods: " + "; ".join(x["what"] for x in fees[:6]) + ".")
    if odd:
        print("Couldn't be read for certain, a box being empty: " + "; ".join(kd.clip(t, 60) for t in odd[:5]) + ".")
    for s in said:
        print(s + ".")
    print("It goes by what the notes say came, not by what's in the house. Nothing was kept.")
    return 1 if waiting else 0
