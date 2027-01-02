"""kit_author_stock: your own copies, prices, and orders (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import html
import json
import os
import pathlib
import re
import sys

from kit_author_base import SHARED_CODE, DIR, Fail, fmt, jload, opt, parse_day, slug, today, write
from kit_author_books import books, find_book

SALES = DIR / "sales"
SALES_FILE = SALES / "sales.json"
MOVES = {"sold": "sold", "gave": "given", "given": "given", "mailed": "mailed", "lost": "lost"}


def stock_module():
    sys.path.insert(0, str(SHARED_CODE))
    import kit_bookstock
    return kit_bookstock


def sales():
    d = jload(SALES_FILE, {})
    for key in ("moves", "orders", "tables"):
        d.setdefault(key, [])
    return d


def save_sales(d):
    write(SALES_FILE, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)


def _dollars(text, name):
    m = re.fullmatch(r"\$?\s*(\d{1,6}(?:,\d{3})*(?:\.\d{1,2})?)", (text or "").strip())
    if not m:
        raise Fail(f"{name} is an amount, like 14.99")
    return float(m.group(1).replace(",", ""))


def _count(text, name="how many"):
    if not re.fullmatch(r"\d{1,5}", text or "") or int(text) < 1:
        raise Fail(f"{name} is a whole number, 1 or more")
    return int(text)


def _move(d, title, kind, n, cost=0.0, got=0.0, note=""):
    d["moves"].append({"book": title, "kind": kind, "n": n, "cost": cost, "got": got, "day": today().isoformat(), "note": note})


def _left(d, title):
    return stock_module().stock([m for m in d["moves"] if m["book"] == title])


def stock_line(title, s):
    bits = [f"{s[k]} {k}" for k in ("ordered", "sold", "given", "mailed", "lost") if s[k]]
    return f"{title}: {s['left']} left" + (" (more have gone than you ordered: a line is missing)" if s["left"] < 0 else "") \
        + f" ({', '.join(bits)}); each cost you ${s['each']:.2f}" + (f"; ${s['got']:.2f} taken in" if s["got"] else "")


def cmd_copies(argv):
    argv, d = list(argv), sales()
    cost, got, note = opt(argv, "--cost"), opt(argv, "--for"), opt(argv, "--note", "")
    if not argv:
        titles = list(dict.fromkeys(m["book"] for m in d["moves"]))
        for t in titles:
            print(stock_line(t, _left(d, t)))
        if not titles:
            print('No copies yet: kit-author copies "TITLE" ordered 50 --cost 212.40')
        return 0
    b = find_book(books(), argv[0])
    if len(argv) == 1:
        for m in [m for m in d["moves"] if m["book"] == b["title"]][-30:]:
            print(f"  {fmt(m['day'])}  {m['kind']} {m['n']}" + (f", ${m['cost']:.2f}" if m["cost"] else "")
                  + (f", ${m['got']:.2f} in" if m["got"] else "") + (f": {m['note']}" if m["note"] else ""))
    elif len(argv) == 3 and argv[1] == "ordered":
        if not cost:
            raise Fail("--cost is what the whole order cost you, shipping included")
        _move(d, b["title"], "ordered", _count(argv[2]), cost=_dollars(cost, "--cost"), note=note)
        save_sales(d)
    elif len(argv) == 3 and argv[1] in MOVES:
        n = _count(argv[2])
        if n > _left(d, b["title"])["left"]:
            raise Fail(f"that's more than you have ({_left(d, b['title'])['left']} left): add the order first, or check the count")
        _move(d, b["title"], MOVES[argv[1]], n, got=_dollars(got, "--for") if got else 0.0, note=note)
        save_sales(d)
    else:
        raise Fail('copies ["TITLE" [ordered N --cost TOTAL | sold N [--for TOTAL] | gave N | mailed N | lost N] [--note TEXT]]')
    print(stock_line(b["title"], _left(d, b["title"])))
    return 0


def cmd_price(argv):
    argv, bs = list(argv), stock_module()
    pages, trim, ink = opt(argv, "--pages"), opt(argv, "--trim", "6x9"), opt(argv, "--ink", "black")
    hard, kindle, mb = opt(argv, "--hardcover"), opt(argv, "--ebook"), opt(argv, "--mb", "1")
    lists = []
    while "--list" in argv:
        lists.append(_dollars(opt(argv, "--list"), "--list"))
    if argv or not (lists or hard or kindle):
        raise Fail("price --list 14.99 [--list 16.99] --pages 240 [--trim 6x9] [--ink black|premium|standard] "
                   "[--hardcover 24.99] [--ebook 6.99 --mb 1.2]")
    rates = {**bs.RATES, **jload(DIR / "print-rates.json", {})}
    if (lists or hard) and not pages:
        raise Fail("--pages is needed for a printed copy")
    n = _count(pages, "--pages") if pages else 0
    try:
        large = bs.large_trim(trim)
        mb = float(mb)
    except ValueError as x:
        raise Fail(str(x) if "trim" in str(x) else "--mb is the ebook file's size in megabytes")
    if ink not in ("black", "premium", "standard"):
        raise Fail("--ink is black, premium, or standard")
    for form, prices in (("paperback", lists), ("hardcover", [_dollars(hard, "--hardcover")] if hard else [])):
        for p in prices:
            r = bs.paperback(rates, form, ink, n, large, p)
            if r is None:
                print(f"{form.capitalize()}: not offered in {ink} ink at {n} pages")
                continue
            print(f"{form.capitalize()} at ${p:.2f}, {n} pages, {trim}{' (large)' if large else ''}, {ink} ink: printing "
                  f"${r['cost']:.2f}; " + (f"below the least you can list it at (${r['least']:.2f})" if p < r["least"] - 1e-9 else
                                           f"${r['royalty']:.2f} a copy at {r['rate']:.0%}; ${r['expanded']:.2f} through expanded "
                                           "distribution" + (" (a loss, so KDP won't offer it at this price)" if r["expanded"] < 0 else "")))
    if kindle:
        p = _dollars(kindle, "--ebook")
        for r in bs.ebook(rates, p, mb):
            print(f"Ebook at ${p:.2f}: ${r['royalty']:.2f} a copy at {r['rate']:.0%}, {r['why']}")
    print(f"Amazon.com, in US dollars, before tax, by KDP's published rates as of {fmt(rates['checked'])}; check KDP's own "
          "calculator before you set a price. Nothing at KDP changed.")
    return 0


def _pairs(text, priced=True):
    out = []
    for part in [p.strip() for p in (text or "").split(";") if p.strip()]:
        m = re.fullmatch(r"(.+?)\s*=\s*(\d+)(?:\s*@\s*\$?(\d+(?:\.\d{1,2})?))?", part)
        if not m:
            raise Fail(f'{part!r}: like "TITLE=20@15" (how many, at what price)')
        out.append((find_book(books(), m.group(1))["title"], int(m.group(2)), float(m.group(3)) if m.group(3) else None))
    if not out:
        raise Fail('which books? "TITLE=20@15; TITLE=10@12"')
    return out


TABLE_TAKE = ["Signing pens, and a spare", "Message cards (kit-author sign \"TITLE\" card)", "A sign with the prices", "Change, and a cash box",
              "Bags or mailers", "Book stands and a tablecloth", "Paper for names to follow up", "Phone, charged, and a battery"]


def cmd_table(argv):
    argv, d = list(argv), sales()
    on, bring, pay = opt(argv, "--date"), opt(argv, "--bring"), opt(argv, "--pay")
    sold, about = opt(argv, "--sold"), opt(argv, "--about", "")
    follow = opt(argv, "--follow-up")
    if not argv:
        for t in d["tables"]:
            print(table_line(t))
        if not d["tables"]:
            print('No signings yet: kit-author table "Book fair" --date DATE --bring "TITLE=20@15"')
        return 0
    name = " ".join(argv)
    t = next((t for t in d["tables"] if t["name"].lower() == name.lower()), None)
    if bring:
        if not on and not t:
            raise Fail("--date DATE is needed")
        rows = _pairs(bring)
        if any(p is None for _t, _n, p in rows):
            raise Fail('give each a price: "TITLE=20@15"')
        for title, n, _p in rows:
            have = _left(d, title)["left"]
            if have < n:
                print(f"You have {max(have, 0)} of {title}, and mean to bring {n}: order more, or bring fewer.")
        new = {"name": name, "date": parse_day(on).isoformat() if on else t["date"], "bring": rows,
               "pay": pay or (t or {}).get("pay", ""), "sold": (t or {}).get("sold", []), "follow": (t or {}).get("follow", [])}
        if t:
            d["tables"][d["tables"].index(t)] = new
        else:
            d["tables"].append(new)
        save_sales(d)
        out = SALES / f"table-{slug(name, 40)}.html"
        write(out, table_page(new), private=True)
        print(table_line(new) + f"\nSaved: {out} (what to take, and the price sign to print)")
        return 0
    if not t:
        raise Fail(f"no signing called {name!r}")
    if sold:
        if t["sold"]:
            raise Fail(f"what sold at {t['name']} is noted already; a correction goes in kit-author copies")
        rows = _pairs(sold)
        price = {title: p for title, _n, p in t["bring"]}
        for title in dict.fromkeys(title for title, _n, _p in rows):      # the whole sale, a book named twice counted together (1.9.3)
            n, have = sum(k for x, k, _p in rows if x == title), _left(d, title)["left"]
            if n > have:
                raise Fail(f"{n} of {title} is more than you had ({have}), so nothing was noted")
        free = [title for title, _n, p in rows if p is None and price.get(title) is None]
        if free:                                          # a book that wasn't on the list to bring went down as sold for $0 (1.10)
            raise Fail(f"{free[0]} wasn't on the list to bring, so Kit has no price for it: give one, like --sold \"{free[0]}=2@15\". Nothing was noted")
        for title, n, p in rows:
            each = p if p is not None else price.get(title) or 0
            _move(d, title, "sold", n, got=round(n * each, 2), note=t["name"])
            t["sold"].append([title, n, each])
    if follow:
        t["follow"].append({"who": follow, "about": about, "done": False})
    save_sales(d)
    print(table_line(t))
    for f in t["follow"]:
        print(f"  Follow up: {f['who']}" + (f": {f['about']}" if f["about"] else ""))
    return 0


def table_line(t):
    return f"{t['name']}, {fmt(t['date'])}: bring " + ", ".join(f"{n} {b} at ${p:.2f}" for b, n, p in t["bring"]) + (
        "; sold " + ", ".join(f"{n} {b}" for b, n, _p in t["sold"]) + f", ${sum(n * p for _b, n, p in t['sold']):.2f}" if t["sold"] else "") + (
        f"; {len(t['follow'])} to follow up" if t["follow"] else "")


def _picture(path):
    import base64
    f = pathlib.Path(os.path.expanduser(path))
    kind = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}.get(f.suffix.lower())
    if not kind or not f.is_file():
        raise Fail(f"--pay is a picture of your own payment code (.png or .jpg): {path}")
    return f'<img alt="Payment code" src="data:image/{kind};base64,{base64.b64encode(f.read_bytes()).decode()}">'


def table_page(t):
    e = html.escape
    code = _picture(t["pay"]) if t.get("pay") else ""
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{e(t['name'])}</title><style>body{{font:14pt Georgia,serif;margin:.6in;color:#1c1712;background:#fff}}"
            "h1{font-size:22pt}ul{list-style:none;padding:0}li{margin:.35em 0}.box::before{content:'\\2610\\00a0'}"
            ".sign{break-before:page;text-align:center}.sign p{font-size:30pt;margin:.5em 0}.sign img{width:2.6in}</style></head><body>"
            f"<h1>{e(t['name'])}</h1><p>{e(fmt(t['date']))}</p><h2>To take</h2><ul>"
            + "".join(f'<li class="box">{n} copies of {e(b)}</li>' for b, n, _p in t["bring"])
            + "".join(f'<li class="box">{e(x)}</li>' for x in TABLE_TAKE) + "</ul><section class=\"sign\"><h2>Books</h2>"
            + "".join(f"<p>{e(b)}<br>${p:g}</p>" for b, _n, p in t["bring"]) + code + "</section></body></html>\n")


def cmd_order(argv):
    argv, d = list(argv), sales()
    to, n, price, ship = opt(argv, "--to"), opt(argv, "--n", "1"), opt(argv, "--price"), opt(argv, "--shipping", "0")
    address, message, tracking = opt(argv, "--address", ""), opt(argv, "--message", ""), opt(argv, "--tracking", "")
    if not argv:
        rows = [o for o in d["orders"] if o["state"] not in ("shipped", "cancelled")]
        for o in rows:
            print(order_line(o))
        if not rows:
            print('No orders waiting: kit-author order "TITLE" --to NAME --price 18 --shipping 5 --address "..."')
        return 0
    o = next((o for o in d["orders"] if o["id"] == argv[0].upper()), None)
    if not o:
        if re.fullmatch(r"(?i)o\d+", argv[0]):
            raise Fail(f"no order {argv[0]}")
        if not to:
            raise Fail('order "TITLE" --to NAME [--n 1] [--price 18] [--shipping 5] [--address "STREET; CITY"] [--message "..."]')
        b = find_book(books(), " ".join(argv))
        k = d["next_order"] = int(d.get("next_order") or 0) + 1
        o = {"id": f"O{k}", "book": b["title"], "to": to, "n": _count(n, "--n"), "price": _dollars(price, "--price") if price else 0.0,
             "shipping": _dollars(ship, "--shipping"), "address": address, "message": message, "state": "new", "paid": "",
             "day": today().isoformat(), "shipped": ""}
        if not price:
            o["paid"] = "a gift"
        d["orders"].append(o)
        have = _left(d, b["title"])["left"]
        if have < o["n"]:
            print(f"You have {max(have, 0)} of {b['title']} on hand.")
    elif len(argv) == 1:
        for key in ("address", "message"):
            if locals()[key]:
                o[key] = locals()[key]
    elif argv[1] == "paid":
        o["paid"] = today().isoformat()
    elif argv[1] == "slip":
        out = SALES / f"{o['id']}-slip.html"
        write(out, slip_page(o), private=True)
        print(f"Saved: {out} (the packing slip, and the label on its own page)")
        return 0
    elif argv[1] == "shipped":
        if o["state"] == "shipped":
            raise Fail(f"{o['id']} went on {fmt(o['shipped'])}")
        if o["state"] == "cancelled":
            raise Fail(f"{o['id']} is cancelled: enter it again if it's on after all")
        if not o["paid"]:
            raise Fail(f"{o['id']} isn't marked paid: kit-author order {o['id']} paid, first")
        have = _left(d, o["book"])["left"]
        if have < o["n"]:                                  # said, not refused: copies may not be written down yet (1.10.2)
            print(f"You had {max(have, 0)} of {o['book']} on hand for an order of {o['n']}: if more came, add them with kit-author copies.")
        _move(d, o["book"], "sold" if o["price"] else "mailed", o["n"], got=round(o["n"] * o["price"], 2) if o["price"] else 0.0,
              note=f"order {o['id']}")
        o.update(state="shipped", shipped=today().isoformat(), tracking=tracking)
    elif argv[1] == "cancel":
        if o["state"] == "shipped":                       # its copies and its money are counted already (1.10)
            raise Fail(f"{o['id']} went on {fmt(o['shipped'])}, so it can't be cancelled; copies that came back go in kit-author copies")
        o["state"] = "cancelled"
    elif argv[1] == "forget":
        if o["state"] not in ("shipped", "cancelled"):
            raise Fail("only one that's shipped or cancelled")
        import kit_undo
        kit_undo.forget("author/sales/")                 # no older copy of the name and address stays either (1.9.0)
        o.update(to="(removed)", address="", message="", tracking="")
        slip = SALES / f"{o['id']}-slip.html"
        if slip.exists():
            slip.unlink()
    else:
        raise Fail("order ID paid | slip | shipped [--tracking T] | cancel | forget")
    save_sales(d)
    print(order_line(o))
    return 0


def order_line(o):
    total = o["n"] * o["price"] + o["shipping"]
    say = {"shipped": f"shipped {fmt(o['shipped'])}" if o["shipped"] else "", "cancelled": "cancelled"}.get(o["state"]) or (
        "ready to pack" if o["paid"] else "not paid yet")
    return f"{o['id']} {o['n']} x {o['book']} for {o['to']}" + (f", ${total:.2f}" if total else "") + (
        ", a gift" if o["paid"] == "a gift" else "") + f": {say}" + ("" if o["message"] or o["state"] != "new" else "; no message inside yet") + (
        "" if o["address"] or o["state"] != "new" else "; no address yet")


def slip_page(o):
    e = html.escape
    lines = "<br>".join(e(x.strip()) for x in o["address"].split(";") if x.strip())
    money = f"<p>{o['n']} x ${o['price']:.2f}, shipping ${o['shipping']:.2f}: ${o['n'] * o['price'] + o['shipping']:.2f}, paid</p>" \
        if o["price"] and o["paid"] else ""
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>' + e(o["id"]) + "</title><style>"
            "body{font:13pt Georgia,serif;margin:.6in;color:#111;background:#fff}.label{break-before:page;font-size:20pt;line-height:1.5}"
            f"</style></head><body><h1>Packing slip {e(o['id'])}</h1><p>{e(fmt(today()))}</p><p>For {e(o['to'])}</p>"
            f"<ul><li>{o['n']} x {e(o['book'])}, signed</li></ul>{money}<p>Thank you.</p>"
            f'<section class="label"><h2 style="font-size:12pt">To</h2><p>{e(o["to"])}<br>{lines}</p></section></body></html>\n')
