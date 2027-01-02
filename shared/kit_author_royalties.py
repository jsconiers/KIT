"""kit_author_royalties: the royalty ledger (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import csv
import datetime as dt
import hashlib
import html
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

import kit_doctext as dtx
from kit_author_base import Fail, LEDGER, ROYAL, SHARED, jload, opt, today, write

def col_index(ref):
    letters = re.match(r"[A-Z]+", ref or "A").group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_sheets(path):
    """{sheet name: rows} from an .xlsx, standard library only."""
    m = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    r_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(dtx.usual(z.read("xl/sharedStrings.xml"))).iter(f"{m}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{m}t")))
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(dtx.usual(z.read("xl/_rels/workbook.xml.rels")))}
        out = {}
        for sh in ET.fromstring(dtx.usual(z.read("xl/workbook.xml"))).iter(f"{m}sheet"):
            target = rels.get(sh.get(f"{r_ns}id"), "").lstrip("/")
            target = target if target.startswith("xl/") else f"xl/{target}"
            if target not in names:
                continue
            rows = []
            for row in ET.fromstring(dtx.usual(z.read(target))).iter(f"{m}row"):
                vals = {}
                for c in row.iter(f"{m}c"):
                    t, v = c.get("t"), c.find(f"{m}v")
                    if t == "s" and v is not None:
                        try:
                            val = shared[int(v.text)]
                        except (IndexError, TypeError, ValueError):
                            raise Fail(f"{path.name} is damaged (cell {c.get('r')} names words that aren't in it); nothing was imported. Download the report again")
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(f"{m}t"))
                    else:
                        val = v.text if v is not None and v.text is not None else ""
                    vals[col_index(c.get("r"))] = val
                rows.append([vals.get(i, "") for i in range(max(vals) + 1)] if vals else [])
            out[sh.get("name")] = rows
    return out


def as_month(v):
    v = str(v or "").strip()
    if re.fullmatch(r"\d{5}(?:\.\d+)?", v) and 20000 < float(v) < 80000:     # a spreadsheet date serial
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(v)))).strftime("%Y-%m")
    for f in ("%Y-%m-%d", "%Y-%m", "%m/%d/%Y", "%m/%Y", "%b %Y", "%B %Y", "%Y/%m/%d", "%d-%b-%Y", "%b-%y",
              "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(v, f).strftime("%Y-%m")
        except ValueError:
            pass
    m = re.search(r"(\d{4})-(\d{2})", v)
    return f"{m.group(1)}-{m.group(2)}" if m else ""


def num(v):
    s = str(v or "").replace(",", "").replace("$", "").strip()
    if re.fullmatch(r"\(.*\)", s):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return None


def pick(head, *wants, avoid=()):
    for w in wants:
        for i, h in enumerate(head):
            hl = h.lower()
            if w in hl and not any(a in hl for a in avoid):
                return i
    return None


def tables_of(path):
    """[(sheet name, rows)] from a .csv or .xlsx report."""
    if path.suffix.lower() == ".xlsx":
        return list(xlsx_sheets(path).items())
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return [(path.stem, list(csv.reader(io.StringIO(text))))]


COMBINED_SHEET = re.compile(r"combined|summary|total|overview|dashboard|\ball\b", re.I)
ORDERS_SHEET = re.compile(r"\border", re.I)


def parse_report(path, platform=None):
    """(platform, rows). A workbook with a tab per format may also have a combined or summary tab, or order tabs
    beside the royalty ones: those repeat the same sales, so they're left out when the per-format or royalty tabs
    are there."""
    sheets, seen_platform = [], platform
    for sheet, rows in tables_of(path):
        hi = next((i for i, r in enumerate(rows[:30]) if any("title" in str(c).lower() for c in r)
                   and any(re.search(r"royalt|compensation|earning|units|qty|quantity|kenp", str(c), re.I) for c in r)),
                  None)
        if hi is None:
            continue
        head = [str(c).strip() for c in rows[hi]]
        hl = " | ".join(head).lower()
        plat = seen_platform or ("ingramspark" if re.search(r"compensation|net qty|ingram", hl) else "kdp")
        seen_platform = plat
        c_title = pick(head, "title")
        c_month = pick(head, "royalty date", "period", "month", "date", "sale date")
        c_units = pick(head, "net units", "net qty", "net quantity", "units sold", "quantity", "qty", "kenp read",
                       "units", avoid=("refund", "free"))
        c_money = pick(head, "publisher compensation", "royalty", "compensation", "earnings",
                       avoid=("date", "type", "rate"))
        c_fmt = pick(head, "format", "binding", "product type")
        c_mkt = pick(head, "marketplace", "market", "country", "sales territory")
        c_cur = pick(head, "currency")
        if c_title is None or c_units is None:
            continue
        sheet_fmt = ("kenp pages" if "kenp" in sheet.lower() else "ebook" if re.search(r"e-?book|kindle", sheet, re.I)
                     else "paperback" if "paperback" in sheet.lower() else "hardcover" if "hardcover" in sheet.lower()
                     else "")
        out = []
        sheets.append((sheet, sheet_fmt, out))
        for r in rows[hi + 1:]:
            if not r or c_title >= len(r) or not str(r[c_title]).strip():
                continue
            cell = lambda c: r[c] if c is not None and c < len(r) else ""
            units = num(cell(c_units))
            if units is None:
                continue
            month = as_month(cell(c_month)) if c_month is not None else ""
            raw = str(cell(c_fmt)).strip().lower()
            fmt_ = ("ebook" if re.search(r"e-?book|kindle|digital", raw) else "paperback" if "paper" in raw else
                    "hardcover" if "hard" in raw or "cloth" in raw else "kenp pages" if "kenp" in raw else
                    sheet_fmt or raw or "unknown")
            out.append({"platform": plat, "month": month or "unknown", "title": str(cell(c_title)).strip()[:200],
                        "format": fmt_, "market": str(cell(c_mkt)).strip()[:40] or "all",
                        "currency": (str(cell(c_cur)).strip().upper() or "USD")[:5], "units": units,
                        "royalty": num(cell(c_money)) or 0.0,
                        "unread": num(cell(c_money)) is None and str(cell(c_money)).strip().lower() not in ("", "-", "\u2013", "\u2014", "n/a", "na")})
    used = [s for s in sheets if s[2]]
    if any(f for _, f, _ in used):                  # per-format tabs: a combined or summary tab repeats them
        used = [s for s in used if s[1] or not COMBINED_SHEET.search(s[0])]
    if any("royalt" in n.lower() for n, _, _ in used):   # royalty tabs: the order tabs count the same sales
        used = [s for s in used if not ORDERS_SHEET.search(s[0])]
    out = [r for _, _, rs in used for r in rs]
    if not out:
        raise Fail("no royalty rows found: the report needs a title column and a units or royalty column")
    return seen_platform, out


def ledger():
    d = jload(LEDGER, {"rows": [], "imports": []})
    d.setdefault("rows", [])
    d.setdefault("imports", [])
    return d


def other_money(rows):
    """What a dollar total leaves out: " and 12.00 EUR in other currencies", or ""."""
    other = {}
    for r in rows:
        if r["currency"] != "USD":
            other[r["currency"]] = other.get(r["currency"], 0.0) + r["royalty"]
    return (" and " + ", ".join(f"{v:,.2f} {k}" for k, v in sorted(other.items())) + " in other currencies") if other else ""


def covers(k, x):
    """Whether a report's total K (platform, month, title, format, market, currency) speaks for the ledger's row X: the same book, format,
    and currency in that month, at the same marketplace or where either gives no marketplace."""
    return (k[:2] + k[3:4] + k[5:] == (x["platform"], x["month"], x["format"], x["currency"]) and " ".join(k[2].lower().split()) == " ".join(x["title"].lower().split())
            and (k[4] == x["market"] or "all" in (k[4], x["market"])))


def row_line(x):
    return f"  {x['month']} {x['title']}, {x['format']}, {x['market']}: {x['royalty']:,.2f} {x['currency']} on {x['units']:,.0f}"


def cmd_royalties(argv):
    argv = list(argv)
    if argv[:1] == ["import"]:
        argv.pop(0)
        platform = opt(argv, "--platform")
        whole = "--whole" in argv
        argv = [x for x in argv if x != "--whole"]
        if platform and platform.lower() not in ("kdp", "ingramspark"):
            raise Fail("--platform is kdp or ingramspark")
        if not argv:
            raise Fail("kit-author royalties import FILE [--platform kdp|ingramspark] [--whole]")
        f = pathlib.Path(os.path.expanduser(argv[0]))
        if not f.is_file():
            raise Fail(f"no file {argv[0]}")
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        d = ledger()
        if any(x["sha256"] == digest for x in d["imports"]) and not whole:
            raise Fail(f"{f.name} was imported already")
        plat, rows = parse_report(f, platform.lower() if platform else None)
        agg = {}
        for r in rows:
            k = (r["platform"], r["month"], r["title"], r["format"], r["market"], r["currency"])
            a = agg.setdefault(k, {"units": 0.0, "royalty": 0.0})
            a["units"] += r["units"]
            a["royalty"] += r["royalty"]
        months = {k[1] for k in agg}
        # 1.9.12 (F0746): only what the report speaks for. Every row of its months went, so a report of page reads alone took January's sales.
        same = [x for x in d["rows"] if x["platform"] == plat and x["month"] in months]
        gone = [x for x in same if whole or any(covers(k, x) for k in agg)]
        stay = [x for x in same if x not in gone]
        d["rows"] = [x for x in d["rows"] if x not in gone]
        replaced = len(gone)
        for (p, mo, t, fm, mk, cu), a in agg.items():
            d["rows"].append({"platform": p, "month": mo, "title": t, "format": fm, "market": mk, "currency": cu,
                              "units": round(a["units"], 2), "royalty": round(a["royalty"], 2)})
        d["rows"].sort(key=lambda x: (x["month"], x["title"], x["format"]))
        d["imports"].append({"file": f.name, "sha256": digest, "platform": plat, "months": sorted(months),
                             "rows": len(agg), "at": dt.datetime.now().isoformat(timespec="minutes")})
        write(LEDGER, json.dumps(d, indent=1, ensure_ascii=False) + "\n", private=True)
        os.chmod(ROYAL, 0o700)
        usd = sum(a["royalty"] for k, a in agg.items() if k[5] == "USD")
        print(f"Imported {f.name} ({plat}): {len(agg)} total(s) for {', '.join(sorted(months))}; ${usd:,.2f} in USD"
              + (f"; replaced {replaced} earlier total(s) for those months" if replaced else "") + ".")
        odd = [r for r in rows if r["unread"]]
        if odd:                                    # it was kept as nothing without a word (1.10.2)
            print(f"{len(odd)} row(s) had a royalty Kit couldn't read, counted as 0.00: " + "; ".join(f"{r['month']} {r['title']}" for r in odd[:5]) + (", ..." if len(odd) > 5 else ""))
        for word, some in (("Replaced", gone), ("Kept, because this report doesn't have them", stay)):
            if some:
                print(f"{word}:\n" + "\n".join(row_line(x) for x in some[:12]) + (f"\n  and {len(some) - 12} more" if len(some) > 12 else ""))
        if stay:
            print("If this report is everything for those months, import it again with --whole and those are replaced too.")
        return 0
    year = int(opt(argv, "--year", str(today().year)))
    as_html, deliver = "--html" in argv, "--deliver" in argv
    d = ledger()
    rows = [r for r in d["rows"] if r["month"].startswith(str(year))]
    if not rows:
        print(f"No royalties for {year} yet: kit-author royalties import FILE (a KDP or IngramSpark report)")
        return 0
    usd = [r for r in rows if r["currency"] == "USD"]
    by_month, by_book, by_fmt = {}, {}, {}
    for r in usd:
        for dct, k in ((by_month, r["month"]), (by_book, r["title"]), (by_fmt, r["format"])):
            a = dct.setdefault(k, [0.0, 0.0])
            a[0] += r["units"]
            a[1] += r["royalty"]
    other = {}
    for r in rows:
        if r["currency"] != "USD":
            other[r["currency"]] = other.get(r["currency"], 0.0) + r["royalty"]
    total = sum(a[1] for a in by_month.values())
    units = sum(a[0] for k, a in by_fmt.items() if k != "kenp pages")
    lines = [f"Royalties, {year}: ${total:,.2f} on {units:,.0f} units (in USD; " + (
        ", ".join(f"{v:,.2f} {k}" for k, v in sorted(other.items())) + " in other currencies)" if other else "no other currencies)")]
    lines.append("By month: " + "; ".join(f"{dt.datetime.strptime(k, '%Y-%m'):%b} ${a[1]:,.2f} ({a[0]:,.0f})"
                                          for k, a in sorted(by_month.items()) if k != "unknown"))
    lines.append("By book: " + "; ".join(f"{k} ${a[1]:,.2f} ({a[0]:,.0f})" for k, a in
                                         sorted(by_book.items(), key=lambda x: -x[1][1])))
    lines.append("By format: " + "; ".join(f"{k} ${a[1]:,.2f} ({a[0]:,.0f})" for k, a in
                                           sorted(by_fmt.items(), key=lambda x: -x[1][1])))
    print("\n".join(lines))
    if as_html or deliver:
        f = ROYAL / f"dashboard-{year}.html"
        write(f, dashboard_html(year, by_month, by_book, by_fmt, total, units, other), private=True)
        print(f"Wrote author/royalties/{f.name}")
        if deliver:
            try:
                r = subprocess.run([sys.executable, str(SHARED / "bin" / "kit-library"), "deliver", str(f), "--kind", "other",
                                    "--sub", "Author", "--name", f"Royalties {year}", "--replace"], capture_output=True,
                                   text=True, timeout=900)
            except (OSError, subprocess.SubprocessError) as e:
                raise Fail(f"the dashboard is made, but it wasn't delivered ({type(e).__name__})")
            if r.returncode != 0:                # it was reported as delivered before 1.10
                raise Fail("the dashboard is made, but it wasn't delivered: " + ((r.stderr or r.stdout).strip().splitlines() or ["no reason given"])[-1])
            out = (r.stdout or r.stderr).strip()
            print(out.splitlines()[-1] if out else "Delivered.")
    return 0


def dashboard_html(year, by_month, by_book, by_fmt, total, units, other):
    months = [f"{year}-{m:02d}" for m in range(1, 13)]
    vals = [by_month.get(m, [0, 0])[1] for m in months]
    top = max(vals) or 1
    bars = "".join(f'<g><rect x="{40 + i * 52}" y="{200 - 170 * v / top:.1f}" width="36" height="{170 * v / top:.1f}" '
                   f'fill="#7a2e2e"><title>{dt.date(year, i + 1, 1):%B}: ${v:,.2f}</title></rect>'
                   f'<text x="{58 + i * 52}" y="218" text-anchor="middle" font-size="11">{dt.date(year, i + 1, 1):%b}</text>'
                   f'</g>' for i, v in enumerate(vals))

    def table(title, dct):
        rows = "".join(f"<tr><td>{html.escape(k)}</td><td>{a[0]:,.0f}</td><td>${a[1]:,.2f}</td></tr>"
                       for k, a in sorted(dct.items(), key=lambda x: -x[1][1]))
        return f"<h2>{title}</h2><table><tr><th></th><th>Units</th><th>Royalties</th></tr>{rows}</table>"
    extra = ("<p>Other currencies: " + html.escape(", ".join(f"{v:,.2f} {k}" for k, v in sorted(other.items())))
             + " (not converted).</p>") if other else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Royalties {year}</title><style>
body{{font-family:Georgia,serif;max-width:760px;margin:2em auto;color:#2b1d14}}h1{{color:#7a2e2e}}
table{{border-collapse:collapse;width:100%;margin-bottom:1.5em}}td,th{{border-bottom:1px solid #ddd;padding:4px 8px;text-align:right}}
td:first-child,th:first-child{{text-align:left}}</style></head><body>
<h1>Royalties, {year}</h1><p><b>${total:,.2f}</b> on {units:,.0f} units, in USD. Totals from the KDP and IngramSpark
reports imported into Kit; nothing else is kept.</p>{extra}
<svg viewBox="0 0 680 230" width="100%" role="img" aria-label="Royalties by month">{bars}</svg>
{table("By book", by_book)}{table("By format", by_fmt)}
<p style="color:#777">Made by kit-author on {today():%d-%b-%Y}.</p></body></html>
"""
