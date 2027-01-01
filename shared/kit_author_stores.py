"""kit_author_stores: every place a book is sold, side by side (kit-author listing "TITLE" store, stores; 1.10.1). You say what each store shows, or save its
page; Kit opens no store and changes nothing in one.

  cmd_store(argv)          keeps what one store shows on a day (author/stores.json, for you alone)
  cmd_stores(argv)         the prices, descriptions, covers, and categories that differ
"""
import datetime as dt
import hashlib
import html
import json
import pathlib
import re

from kit_author_base import Fail, fmt, jload, opt, parse_day, today
from kit_author_books import books, find_book
from kit_author_extras import desk, keep, norm, sentences
from kit_author_layout import image

USAGE = ('listing "TITLE" store "STORE" [--price "ebook 4.99 USD; paperback 14.99 USD"] [--description FILE] [--categories "A; B"] [--cover PICTURE] '
         '[--page SAVED-PAGE [--format ebook]] [--on DATE] | listing "TITLE" store "STORE" drop | listing "TITLE" stores')
SIGN = {"$": "$", "\u20ac": "EUR", "\u00a3": "GBP"}
OLD = 45                                                   # days after which what a store showed is worth looking at again


def prices(text):
    out = {}
    for part in (x.strip() for x in text.split(";") if x.strip()):
        m = re.fullmatch(r"(.+?)\s*[:=]?\s+(?:([A-Z]{3})\s*)?([$\u20ac\u00a3])?\s*(\d{1,4}(?:\.\d{1,2})?)\s*([A-Z]{3})?", part)
        money = m and (m.group(2) or m.group(5) or SIGN.get(m.group(3)))
        if not money:
            raise Fail(f"a price has its format and its currency (\"ebook 4.99 USD\"), not {part!r}")
        out[" ".join(m.group(1).lower().split())] = [round(float(m.group(4)), 2), money]
    return out


def from_page(path, form):
    """({format: [price, currency]}, description, [every price named]) from what a saved store page says of itself to search engines, where it does."""
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise Fail(f"no file {path}")
    raw, got, said = p.read_text(encoding="utf-8", errors="replace"), {}, ""
    todo = []
    for m in re.finditer(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", raw):
        try:
            todo.append(json.loads(m.group(1)))
        except ValueError:
            continue
    amounts = []
    while todo:
        x = todo.pop()
        if isinstance(x, list):
            todo += x
        elif isinstance(x, dict):
            kind = str(x.get("@type"))
            if re.search(r"Book|Product", kind) and isinstance(x.get("description"), str) and len(x["description"]) > len(said):
                said = x["description"]
            if kind.endswith("Offer") and x.get("price") not in (None, "") and x.get("priceCurrency"):
                try:
                    amounts.append([round(float(str(x["price"]).replace(",", "")), 2), str(x["priceCurrency"])])
                except ValueError:
                    pass
            todo += [v for v in x.values() if isinstance(v, (dict, list))]
    amounts = [list(x) for x in dict.fromkeys(map(tuple, amounts))]
    if amounts and len(amounts) == 1 and form:
        got[" ".join(form.lower().split())] = amounts[0]
    return got, html.unescape(re.sub(r"<[^>]+>", " ", said)).strip(), amounts


def cmd_store(argv):
    argv = list(argv)
    price, desc, cats, cover, page, form, on = (opt(argv, f"--{k}") for k in ("price", "description", "categories", "cover", "page", "format", "on"))
    if len(argv) not in (3, 4) or len(argv) == 4 and argv[3] != "drop":
        raise Fail(USAGE)
    b, name = find_book(books(), argv[0]), " ".join(argv[2].split())[:60]
    d = jload(desk("stores"), {})
    mine = d.setdefault(b["title"], {})
    name = next((s for s in mine if s.lower() == name.lower()), name)
    if len(argv) == 4:
        if name not in mine:
            raise Fail(f"nothing kept for {name}")
        del mine[name]
        keep("stores", d)
        print(f"Dropped {name} from {b['title']}.")
        return 0
    if all(x is None for x in (price, desc, cats, cover, page)):
        raise Fail(USAGE)
    day = parse_day(on) if on else today()
    if day > today():
        raise Fail("--on is the day you looked, and that one hasn't come")
    r, notes = mine.setdefault(name, {"prices": {}, "description": "", "categories": [], "cover": {}}), []
    if page:
        got, said, amounts = from_page(page, form)
        r["prices"].update(got)
        r["description"] = said or r["description"]
        if not got:
            notes.append(f"the page names {len(amounts)} prices and not which format each is: --price \"ebook 4.99 USD\"" if len(amounts) > 1
                         else f"the page names {amounts[0][0]:.2f} {amounts[0][1]}: say which format it is with --format" if amounts else "no price Kit can read on that page: --price \"ebook 4.99 USD\"")
        if not said:
            notes.append("no description Kit can read on that page: copy it into a file, --description FILE")
    if price is not None:
        r["prices"].update(prices(price))
    if desc:
        p = pathlib.Path(desc).expanduser()
        if not p.is_file():
            raise Fail(f"--description is a file: {desc}")
        r["description"] = p.read_text(encoding="utf-8-sig", errors="replace").strip()
    if cats is not None:
        r["categories"] = [x.strip() for x in cats.split(";") if x.strip()]
    if cover:
        p = pathlib.Path(cover).expanduser()
        if not p.is_file():
            raise Fail(f"--cover is the picture the store shows, saved: no file {cover}")
        r["cover"] = {"file": p.name, "mark": hashlib.sha256(p.read_bytes()).hexdigest()[:16], "w": image(p).get("w"), "h": image(p).get("h")}
    r["on"] = day.isoformat()
    keep("stores", d)
    print(f"{b['title']} at {name}, {fmt(day)}: " + ("; ".join(f"{f} {a:.2f} {c}" for f, (a, c) in r["prices"].items()) or "no price") + "; "
          + (f"a description of {len(r['description']):,} characters" if r["description"] else "no description") + f"; {len(r['categories'])} categories; " + ("a cover" if r["cover"] else "no cover") + ".")
    for n in notes:
        print(f"  - {n}")
    return 0


def plain(text):
    return [s for s in sentences(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)([.!?:]?)\s*(?:</(?:p|li|h\d)>|<br\s*/?>)", lambda k: (k.group(1) or ".") + " ", text)))) if norm(s)]


def words_differ(mine, theirs):
    """What a store's description leaves out of MINE, and adds, or [] when they say the same."""
    a, b = plain(mine), plain(theirs)
    ka, kb = norm(" ".join(a)), norm(" ".join(b))
    if ka == kb:
        return []
    if ka.startswith(kb) and len(kb) < len(ka):
        return [f"it stops early, after \"... {' '.join(b[-1].split()[-8:])}\""]
    gone, more = [s for s in a if norm(s) not in kb], [s for s in b if norm(s) not in ka]
    show = lambda s: f"\"{' '.join(s.split()[:14])}{' ...' if len(s.split()) > 14 else ''}\""  # noqa: E731
    return ([f"it doesn't have {show(gone[0])}" + (f" and {len(gone) - 1} more" if len(gone) > 1 else "")] if gone else []) + (
        [f"it says {show(more[0])}" + (f" and {len(more) - 1} more" if len(more) > 1 else "") + ", which yours doesn't"] if more else []) or ["the same sentences in another order"]


def cmd_stores(argv):
    argv = list(argv)
    if len(argv) != 2:
        raise Fail(USAGE)
    b = find_book(books(), argv[0])
    mine = jload(desk("stores"), {}).get(b["title"], {})
    if not mine:
        print(f'{b["title"]}: no store written down yet: kit-author listing "{b["title"][:40]}" store "Amazon" --price "ebook 4.99 USD"')
        return 0
    master = jload(desk("listings"), {}).get(b["title"], {})
    found, cant = [], []
    for form in sorted({f for r in mine.values() for f in r["prices"]}):
        by = {}
        for s, r in mine.items():
            if form in r["prices"]:
                a, c = r["prices"][form]
                by.setdefault(c, {}).setdefault(a, []).append(s)
        shown = "; ".join(f"{a:.2f} {c} at {', '.join(ss)}" for c, rows in by.items() for a, ss in sorted(rows.items()))
        print(f"{form}: {shown}")
        found += [f"{form} has {len(rows)} prices in {c}: " + ", ".join(f"{a:.2f} at {' and '.join(ss)}" for a, ss in sorted(rows.items())) for c, rows in by.items() if len(rows) > 1]
        if len(by) > 1:
            cant.append(f"{form} is priced in {' and '.join(by)}, which Kit doesn't turn into each other")
    ref = ("your own copy", master["description"]) if master.get("description") else next(((s, r["description"]) for s, r in mine.items() if r["description"]), None)
    for s, r in mine.items():
        if ref and r["description"] and s != ref[0]:
            found += [f"{s}'s description against {ref[0]}: {x}" for x in words_differ(ref[1], r["description"])]
    covers = [(s, r["cover"]) for s, r in mine.items() if r["cover"]]
    for s, c in covers[1:]:
        s0, c0 = covers[0]
        if c["mark"] == c0["mark"]:
            continue
        if all((c["w"], c["h"], c0["w"], c0["h"])) and abs(c["w"] / c["h"] - c0["w"] / c0["h"]) > .02 * c0["w"] / c0["h"]:
            found.append(f"the covers at {s0} and {s} aren't the same shape ({c0['w']}x{c0['h']} and {c['w']}x{c['h']})")
        else:
            cant.append(f"the covers at {s0} and {s} are different files, as a store's own resizing makes them: look at {c0['file']} beside {c['file']}")
    leaf = lambda c: norm(re.split(r"\s*[>/]\s*", c)[-1])  # noqa: E731
    cats = {s: r["categories"] for s, r in mine.items() if r["categories"]}
    for c in sorted({leaf(c) for cs in cats.values() for c in cs}):
        has = [s for s, cs in cats.items() if c in map(leaf, cs)]
        if len(has) < len(cats):
            cant.append(f"the category \"{c}\" is at {', '.join(has)} and not at {', '.join(s for s in cats if s not in has)}: each store has its own list, so it may have another name there")
    for s, r in mine.items():
        gone = [w for w, v in (("price", r["prices"]), ("description", r["description"]), ("cover", r["cover"]), ("categories", r["categories"])) if not v]
        if gone:
            cant.append(f"{s}: no {', '.join(gone)} written down")
        if (today() - dt.date.fromisoformat(r["on"])).days > OLD:
            cant.append(f"{s} was looked at {fmt(r['on'])}: a store changes its own prices, so look again")
    for x in found:
        print(f"! {x}")
    for x in cant:
        print(f"? {x}")
    print(f"{b['title']} at {len(mine)} store{'s' if len(mine) != 1 else ''}: " + (f"{len(found)} that differ" if found else "nothing written down differs" if len(mine) > 1 else "one store, so nothing to compare it with but your own copy")
          + ". As you wrote it down; Kit opened no store.")
    return 1 if found else 0
