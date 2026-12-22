"""kit_bookstock: the arithmetic behind an author's own copies, prices, and orders (1.8.48), for kit-author copies, price,
table, and order. Nothing is bought, posted, or changed anywhere; the figures come from what you enter.

  RATES            KDP's published US printing costs and royalty rates, with the day they were checked. A line in
                   author/print-rates.json of the same shape wins over them
  printing(rates, form, ink, pages, large)      what one copy costs to print, or None when that isn't offered
  large_trim("6x9")                             whether KDP counts the trim as large (over 6.12 in wide or 9 in high)
  paperback(rates, ...)                         {"cost", "rate", "royalty", "least"} at a list price
  ebook(rates, price, mb)                       [{"rate", "royalty", "why"}], both plans
  stock(moves)                                  {"in", "sold", "given", "mailed", "lost", "left", "each"} from the ledger
"""
import math
import re

RATES = {
    "checked": "2026-10-27", "currency": "USD",
    # (least pages, most pages): [fixed, per page], regular then large trim
    "paperback": {"black": {"24-108": [[2.30, 0], [2.84, 0]], "109-828": [[1.00, 0.012], [1.00, 0.017]]},
                  "premium": {"24-41": [[3.60, 0], [4.20, 0]], "42-828": [[1.00, 0.065], [1.00, 0.08]]},
                  "standard": {"72-600": [[1.00, 0.0255], [1.00, 0.0402]]}},
    "hardcover": {"black": {"75-108": [[6.80, 0], [7.49, 0]], "109-550": [[5.65, 0.012], [5.65, 0.017]]},
                  "premium": {"75-550": [[5.65, 0.065], [5.65, 0.08]]}},
    "print_rate": 0.60, "print_rate_low": 0.50, "print_low_under": 9.99, "expanded_rate": 0.40,
    "ebook_high": 0.70, "ebook_low": 0.35, "ebook_from": 2.99, "ebook_to": 9.99, "ebook_mb": 0.15,
}


def large_trim(trim):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[xX\u00d7]\s*(\d+(?:\.\d+)?)\s*(?:in)?\s*", trim or "")
    if not m:
        raise ValueError("a trim is WIDTHxHEIGHT in inches, like 6x9")
    return float(m.group(1)) > 6.12 or float(m.group(2)) > 9


def printing(rates, form, ink, pages, large):
    for span, costs in (rates.get(form, {}).get(ink) or {}).items():
        lo, hi = map(int, span.split("-"))
        if lo <= pages <= hi:
            fixed, each = costs[1 if large else 0]
            return round(fixed + each * pages + 1e-9, 2)
    return None


def paperback(rates, form, ink, pages, large, price):
    cost = printing(rates, form, ink, pages, large)
    if cost is None:
        return None
    rate = rates["print_rate_low"] if price < rates["print_low_under"] else rates["print_rate"]
    least = min((math.ceil(cost / r * 100 - 1e-6) / 100 for r in (rates["print_rate_low"], rates["print_rate"])
                 if (math.ceil(cost / r * 100 - 1e-6) / 100 < rates["print_low_under"]) == (r == rates["print_rate_low"])),
                default=rates["print_low_under"])
    return {"cost": cost, "rate": rate, "royalty": round(price * rate - cost + 1e-9, 2), "least": least,
            "expanded": round(price * rates["expanded_rate"] - cost + 1e-9, 2)}


def ebook(rates, price, mb):
    out = [{"rate": rates["ebook_low"], "royalty": round(price * rates["ebook_low"] + 1e-9, 2), "why": "no delivery charge"}]
    if rates["ebook_from"] <= price <= rates["ebook_to"]:
        out.insert(0, {"rate": rates["ebook_high"], "royalty": round((price - mb * rates["ebook_mb"]) * rates["ebook_high"] + 1e-9, 2),
                       "why": f"after {mb:g} MB of delivery at ${rates['ebook_mb']:.2f} a MB"})
    return out


def stock(moves):
    """MOVES: [{"kind": ordered|sold|given|mailed|lost, "n", "cost": of all of them, "got"}], in order."""
    out = {k: 0 for k in ("ordered", "sold", "given", "mailed", "lost")}
    spent = got = 0.0
    for m in moves:
        out[m["kind"]] += int(m["n"])
        spent += float(m.get("cost") or 0)
        got += float(m.get("got") or 0)
    left = out["ordered"] - sum(out[k] for k in ("sold", "given", "mailed", "lost"))
    return {**out, "left": left, "spent": round(spent, 2), "got": round(got, 2),
            "each": round(spent / out["ordered"], 2) if out["ordered"] else 0.0}
