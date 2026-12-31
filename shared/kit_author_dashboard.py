"""kit_author_dashboard: the launch dashboard (kit-author, in parts since 1.9.0). Its commands and files are kit-author's."""
import datetime as dt
import html
import re
import subprocess
import sys

from kit_author_base import Fail, ROYAL, SHARED, fmt, opt, today, write
from kit_author_books import books, checklist
from kit_author_royalties import ledger

SPARK = "\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588"
LINE_COLORS = ["#7a2e2e", "#2e5a7a", "#5a7a2e", "#7a5a2e", "#5a2e7a", "#2e7a6a"]   # the chart's lines


def month_add(ym, k):
    y, m = map(int, ym.split("-"))
    m += k
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def mlabel(ym):
    return dt.datetime.strptime(ym, "%Y-%m").strftime("%b-%Y")


def money(v):
    return f"${v:,.0f}" if abs(v) >= 100 else f"${v:,.2f}"


def spark(vals):
    top = max(vals) if vals else 0
    return "".join(SPARK[max(0, min(7, int(v / top * 7.999)))] if top > 0 else SPARK[0] for v in vals)


def milestones(b):
    """What the dashboard says about one book's launch: (launch date or None, done, total, overdue items, next item)."""
    cl = checklist(b)
    done = sum(1 for x in cl if x[4])
    late = sorted(((x[3], x[2]) for x in cl if not x[4] and x[3] and x[3] < today()), key=lambda x: x[0])
    nxt = next(((x[3], x[2]) for x in cl if not x[4] and x[3] and x[3] >= today()), None)
    launch = dt.date.fromisoformat(b["launch"]) if b.get("launch") else None
    return launch, done, len(cl), late, nxt


def forecast(vals, ahead):
    """[(low, likely, high)] for the next `ahead` months from a book's months, oldest first, and how it was made.
    Four or more of the last six months: the straight-line trend, give or take its widest miss. Two or three: the
    lowest to the highest of them. Fewer: nothing."""
    hist = vals[-6:]
    n = len(hist)
    if n >= 4:
        mx, my = (n - 1) / 2, sum(hist) / n
        var = sum((x - mx) ** 2 for x in range(n))
        slope = sum((x - mx) * (y - my) for x, y in enumerate(hist)) / var
        base = my - slope * mx
        miss = max(abs(y - (base + slope * x)) for x, y in enumerate(hist))
        out = []
        for k in range(1, ahead + 1):
            mid = max(0.0, base + slope * (n - 1 + k))
            out.append((max(0.0, mid - miss), mid, mid + miss))
        how = (f"the trend of the last {n} months ({'+' if slope >= 0 else '-'}{money(abs(slope))} a month), give or "
               f"take its widest miss ({money(miss)})")
        return out, how
    if n >= 2:
        lo, hi, mean = min(hist), max(hist), sum(hist) / n
        return [(lo, mean, hi)] * ahead, f"the lowest to the highest of the {n} months so far (too few for a trend)"
    return None, f"not enough history ({n} month{'' if n == 1 else 's'} of royalties)"


def royalty_series(months_back):
    """(months covered, oldest first; {title: [USD by month]}; other currencies; months left out). A book's months
    start at its first month with any row; a month no imported report covers is left out."""
    rows = ledger()["rows"]
    last_done = (today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    covered = sorted({r["month"] for r in rows if re.fullmatch(r"\d{4}-\d{2}", r["month"]) and r["month"] <= last_done})
    if not covered:
        return [], {}, {}, []
    end = covered[-1]
    window = [month_add(end, -k) for k in range(months_back - 1, -1, -1)]
    months = [m for m in window if m in covered]
    gaps = [m for m in window if m not in covered and m >= covered[0]]
    by = {}
    other = {}
    for r in rows:
        if r["month"] not in months:
            continue
        if r["currency"] != "USD":
            other[r["currency"]] = other.get(r["currency"], 0.0) + r["royalty"]
            continue
        by.setdefault(r["title"], {}).setdefault(r["month"], 0.0)
        by[r["title"]][r["month"]] += r["royalty"]
    series = {}
    for title, per in by.items():
        first = min(per)
        series[title] = [round(per.get(m, 0.0), 2) for m in months if m >= first]
    total = [round(sum(per.get(m, 0.0) for per in by.values()), 2) for m in months]
    if by:
        series["All books"] = total
    return months, series, other, gaps


def cmd_dashboard(argv):
    argv = list(argv)
    try:
        back = int(opt(argv, "--months", "12"))
        ahead = int(opt(argv, "--ahead", "3"))
    except ValueError:
        raise Fail("--months and --ahead take a number")
    if not 3 <= back <= 60 or not 1 <= ahead <= 12:
        raise Fail("--months is 3 to 60 and --ahead 1 to 12")
    as_html, deliver = "--html" in argv, "--deliver" in argv
    d = books()
    lines = [f"Book launch dashboard, {fmt(today())} (personal)", "", "Milestones"]
    marks = []
    for b in sorted(d["books"], key=lambda b: (b.get("launch") or "9999", b["title"])):
        launch, done, total, late, nxt = milestones(b)
        when = (f"launches {fmt(launch)} (in {(launch - today()).days} days)" if launch and launch >= today() else
                f"launched {fmt(launch)}" if launch else "no launch date")
        bits = [f"checklist {done} of {total}"]
        if late:
            bits.append(f"overdue: {len(late)} (the oldest: {late[0][1]}, due {fmt(late[0][0])})")
        if nxt:
            bits.append(f"next: {nxt[1]} ({fmt(nxt[0])})")
        status = b.get("status") or "writing"
        lines.append(f"  {b['title']} ({status}): {when}; " + "; ".join(bits))
        marks.append({"title": b["title"], "status": status, "launch": launch, "done": done, "total": total,
                      "late": late, "next": nxt})
    if not d["books"]:
        lines.append('  No books yet: kit-author book add "TITLE" --launch DATE')
    months, series, other, gaps = royalty_series(back)
    fc = {}
    if months:
        lines += ["", f"Royalties, {mlabel(months[0])} to {mlabel(months[-1])} (USD, from the imported reports)"]
        width = max(len(t) for t in series)
        for title in sorted(series, key=lambda t: (t != "All books", -sum(series[t]))):
            v = series[title]
            lines.append(f"  {title:<{width}}  {money(sum(v)):>10}  {spark(v)}  last month {money(v[-1])}")
        if gaps:
            lines.append(f"  No report imported for {', '.join(mlabel(m) for m in gaps)}: left out, not counted as nothing")
        if other:
            lines.append("  Other currencies (not converted): " + ", ".join(f"{v:,.2f} {k}" for k, v in sorted(other.items())))
        nexts = [month_add(months[-1], k) for k in range(1, ahead + 1)]
        lines += ["", f"Forecast, {mlabel(nexts[0])}" + (f" to {mlabel(nexts[-1])}" if ahead > 1 else "") +
                  " (a range, not a promise)"]
        for title in sorted(series, key=lambda t: (t != "All books", -sum(series[t]))):
            out, how = forecast(series[title], ahead)
            fc[title] = (out, how)
            if out:
                rng = ", ".join(f"{dt.datetime.strptime(m, '%Y-%m'):%b} {money(lo)} to {money(hi)}"
                                for m, (lo, mid, hi) in zip(nexts, out))
                lines.append(f"  {title}: {rng} ({how})")
            else:
                lines.append(f"  {title}: {how}")
    else:
        lines += ["", "Royalties: none imported yet (kit-author royalties import FILE)"]
        nexts = []
    print("\n".join(lines))
    if as_html or deliver:
        f = ROYAL / "launch-dashboard.html"
        write(f, dashboard_page(marks, months, series, fc, nexts, other, gaps), private=True)
        print(f"Wrote author/royalties/{f.name}")
        if deliver:
            r = subprocess.run([sys.executable, str(SHARED / "bin" / "kit-library"), "deliver", str(f), "--kind", "other",
                                "--sub", "Author", "--name", "Book launch dashboard", "--replace"], capture_output=True,
                               text=True, timeout=900)
            out = (r.stdout or r.stderr).strip()
            if r.returncode:                 # said as done until 1.9.13
                raise Fail("the dashboard wasn't delivered: " + (((r.stderr or r.stdout).strip().splitlines() or [f"kit-library stopped with {r.returncode}"])[-1]))
            print(out.splitlines()[-1] if out else "Delivered.")
    return 0


def dashboard_page(marks, months, series, fc, nexts, other, gaps):
    esc = html.escape
    rows = []
    for m in marks:
        pct = int(100 * m["done"] / m["total"]) if m["total"] else 0
        when = m["launch"].strftime("%d-%b-%Y") if m["launch"] else "no date"
        late = (f'{len(m["late"])}: {esc(m["late"][0][1])} (due {m["late"][0][0]:%d-%b})' if m["late"] else "none")
        nxt = f'{esc(m["next"][1])} ({m["next"][0]:%d-%b})' if m["next"] else "&mdash;"
        rows.append(f'<tr><td>{esc(m["title"])}</td><td>{esc(m["status"])}</td><td>{when}</td>'
                    f'<td><div class="bar"><span style="width:{pct}%"></span></div>{m["done"]} of {m["total"]}</td>'
                    f'<td class="{"late" if m["late"] else ""}">{late}</td><td>{nxt}</td></tr>')
    chart = ""
    if months:
        allm = months + nexts
        top = max([max(v) for v in series.values()] + [hi for out, _ in fc.values() if out for _, _, hi in out] + [1])
        W, H, L, B = 680, 260, 56, 30
        xs = {m: L + i * (W - L - 16) / max(1, len(allm) - 1) for i, m in enumerate(allm)}
        y = lambda v: H - B - (H - B - 14) * v / top  # noqa: E731
        parts = []
        for k in range(5):
            v = top * k / 4
            parts.append(f'<line x1="{L}" x2="{W - 10}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#eee"/>'
                         f'<text x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end" font-size="10">{money(v)}</text>')
        for i, m in enumerate(allm):
            if len(allm) <= 12 or i % 2 == 0:
                parts.append(f'<text x="{xs[m]:.1f}" y="{H - 10}" text-anchor="middle" font-size="10">'
                             f'{dt.datetime.strptime(m, "%Y-%m"):%b}</text>')
        titles = sorted(series, key=lambda t: (t != "All books", -sum(series[t])))[:len(LINE_COLORS)]
        for c, title in zip(LINE_COLORS, titles):
            v = series[title]
            ms = months[len(months) - len(v):]
            pts = " ".join(f"{xs[m]:.1f},{y(val):.1f}" for m, val in zip(ms, v))
            width = 3 if title == "All books" else 1.6
            parts.append(f'<polyline fill="none" stroke="{c}" stroke-width="{width}" points="{pts}">'
                         f'<title>{esc(title)}</title></polyline>')
            out = fc.get(title, (None, ""))[0]
            if out and title == "All books":
                band = [(xs[months[-1]], y(v[-1]))] + [(xs[m], y(hi)) for m, (_, _, hi) in zip(nexts, out)]
                band += [(xs[m], y(lo)) for m, (lo, _, _) in reversed(list(zip(nexts, out)))] + [(xs[months[-1]], y(v[-1]))]
                parts.append(f'<polygon fill="{c}" fill-opacity="0.15" stroke="none" points="'
                             + " ".join(f"{a:.1f},{b:.1f}" for a, b in band) + '"><title>Forecast range</title></polygon>')
                mid = [(xs[months[-1]], y(v[-1]))] + [(xs[m], y(mid)) for m, (_, mid, _) in zip(nexts, out)]
                parts.append(f'<polyline fill="none" stroke="{c}" stroke-width="2" stroke-dasharray="5 4" points="'
                             + " ".join(f"{a:.1f},{b:.1f}" for a, b in mid) + '"/>')
            for m, val in zip(ms, v):
                parts.append(f'<circle cx="{xs[m]:.1f}" cy="{y(val):.1f}" r="2.5" fill="{c}">'
                             f'<title>{esc(title)}, {mlabel(m)}: ${val:,.2f}</title></circle>')
        legend = "".join(f'<span><i style="background:{c}"></i>{esc(t)}</span>' for c, t in zip(LINE_COLORS, titles))
        chart = (f'<h2>Royalties by month</h2><div class="legend">{legend}</div>'
                 f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Royalties by month, with the '
                 f'forecast range">{"".join(parts)}</svg>')
    frows = []
    for title in sorted(fc, key=lambda t: (t != "All books", -sum(series.get(t, [0])))):
        out, how = fc[title]
        cells = "".join(f"<td>{money(lo)} to {money(hi)}</td>" for lo, _, hi in out) if out else \
            f'<td colspan="{len(nexts)}">{esc(how)}</td>'
        frows.append(f"<tr><td>{esc(title)}</td><td>{money(sum(series[title]))}</td>{cells}</tr>")
    ftable = ""
    if frows:
        heads = "".join(f"<th>{dt.datetime.strptime(m, '%Y-%m'):%b-%Y}</th>" for m in nexts)
        hows = "".join(f"<li><b>{esc(t)}</b>: {esc(h)}</li>" for t, (o, h) in fc.items() if o)
        ftable = (f"<h2>Forecast</h2><p>A range, not a promise.</p><table><tr><th>Book</th>"
                  f"<th>Last {len(months)} months</th>{heads}</tr>{''.join(frows)}</table><ul class='how'>{hows}</ul>")
    notes = []
    if gaps:
        notes.append("No report imported for " + ", ".join(mlabel(m) for m in gaps) + ": left out, not counted as nothing.")
    if other:
        notes.append("Other currencies (not converted): " + ", ".join(f"{v:,.2f} {k}" for k, v in sorted(other.items())) + ".")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Book launch dashboard</title><style>
body{{font-family:Georgia,serif;max-width:860px;margin:2em auto;color:#2b1d14}}h1,h2{{color:#7a2e2e}}
table{{border-collapse:collapse;width:100%;margin-bottom:1.5em}}td,th{{border-bottom:1px solid #ddd;padding:5px 8px;
text-align:left;vertical-align:top}}.bar{{width:90px;height:8px;background:#eee;display:inline-block;margin-right:6px}}
.bar span{{display:block;height:8px;background:#7a2e2e}}.late{{color:#a83232}}.legend span{{margin-right:14px;
font-size:13px}}.legend i{{display:inline-block;width:12px;height:12px;margin-right:4px;vertical-align:-1px}}
.how{{color:#555;font-size:13px}}.note{{color:#777;font-size:13px}}</style></head><body>
<h1>Book launch dashboard</h1><p class="note">{today():%d-%b-%Y}. Personal: the royalties are totals from the KDP and
IngramSpark reports imported into Kit, in USD; nothing else is kept, and this page never goes in a text.</p>
<h2>Milestones</h2><table><tr><th>Book</th><th>Status</th><th>Launch</th><th>Checklist</th><th>Overdue</th>
<th>Next</th></tr>{"".join(rows) or '<tr><td colspan="6">No books yet.</td></tr>'}</table>
{chart}{ftable}{"".join(f'<p class="note">{esc(n)}</p>' for n in notes)}
<p class="note">Made by kit-author dashboard.</p></body></html>
"""
