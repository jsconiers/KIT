"""kit_buys: money looked at before and after (1.9.1), for kit-cooloff, kit-expiry, and kit-tradeinsights.

  cmd_buy, cmd_buys        a purchase over your limit waits the days you set, then Kit asks once (kit-cooloff buy, buys)
  year(...)                a year of money dates on one line a month, the heavy months marked (kit-expiry year)
  cmd_satout, cmd_exits    the sessions you sat out, and each exit beside the one your own rule called for (kit-tradeinsights)

Records only: Kit never buys, pays, or trades."""
import calendar
import csv
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

import kit_daily as kd
import kit_desk as desk

BUYS = "purchases.json"
CLOCK = re.compile(r"(?:[01]?\d|2[0-3]):[0-5]\d")


def setting(key, default):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.at(kd.CONFIG, key, default)


usd = desk.usd


# ------------------------------------------------------------------ a big purchase waits
def full_cost(cost, also):
    """(total over the years named, [(what, amount)]) from "90 shipping; 40 a year insurance for 3 years"."""
    rows, total = [], cost
    for part in [x.strip() for x in (also or "").split(";") if x.strip()]:
        m = re.match(r"\$?([\d,]+(?:\.\d+)?)\s*(?:(?:a|per)\s+(year|month)|/(year|yr|month|mo))?\s*(.*)$", part)
        if not m or not m.group(4) and not m.group(2) and not m.group(3):
            raise desk.Fail(f'--also is like "90 shipping; 40 a year insurance for 3 years", not {part!r}')
        n, every, what = float(m.group(1).replace(",", "")), (m.group(2) or m.group(3) or "")[:2], m.group(4)
        yrs = re.search(r"\s*\b(?:for|over)\s+(\d+)\s+years?\b", what)
        k = int(yrs.group(1)) if yrs else 1
        what = re.sub(r"\s*\b(?:for|over)\s+\d+\s+years?\b", "", what).strip() or "the rest"
        amount = n * (12 * k if every == "mo" else k if every else 1)
        rows.append((what + (f", {k} year{'s' if k > 1 else ''}" if every else ""), amount))
        total += amount
    return total, rows


def cmd_buy(argv):
    path = desk.kit() / BUYS
    limit, wait = desk.number(setting("BIG_PURCHASE", "500"), "BIG_PURCHASE"), desk.number(setting("BIG_PURCHASE_DAYS", "7"), "BIG_PURCHASE_DAYS", 0, 365, True)
    d = desk.load(path, "kit-cooloff", {"buys": []}, write=True)
    if argv and re.fullmatch(r"\d+", argv[0]) and len(argv) >= 2:
        x = next((x for x in d["buys"] if x["id"] == int(argv[0]) and x["state"] in ("waiting", "asked")), None)
        if not x:
            raise desk.Fail(f"no purchase {argv[0]} waiting (kit-cooloff buys)")
        word, note = argv[1].lower(), " ".join(argv[2:])
        if word == "wait":
            n = desk.number(argv[2] if len(argv) > 2 else wait, "wait DAYS", 1, 365, True)
            x.update(state="waiting", ready=(kd.today() + dt.timedelta(days=n)).isoformat())
            print(f"{x['what']}: Kit asks again {kd.fmt(dt.date.fromisoformat(x['ready']))}.")
        elif word in ("yes", "no"):
            early = kd.today() < dt.date.fromisoformat(x["ready"])
            x.update(state="bought" if word == "yes" else "let go", on=kd.today().isoformat(), note=note[:200])
            print(f"{x['what']}: " + ("go ahead when you're ready. Kit buys nothing." if word == "yes" else f"let go. {usd(x['total'])} you still have.")
                  + (f" (Its wait ran to {kd.fmt(dt.date.fromisoformat(x['ready']))}.)" if early and word == "yes" else ""))
        else:
            raise desk.Fail(f"kit-cooloff buy {argv[0]} yes|no|wait [DAYS]")
        desk.save(path, d, "kit-cooloff")
        return 0
    cost, why, also, choices, days = desk.opt(argv, "--cost"), desk.opt(argv, "--why"), desk.opt(argv, "--also"), desk.opt(argv, "--choices"), desk.opt(argv, "--days")
    what = " ".join(argv).strip()
    if not what or not cost or not why:
        raise desk.Fail('kit-cooloff buy "THING" --cost 900 --why "WHY YOU WANT IT" [--also "90 shipping; 40 a year insurance for 3 years"] [--choices "A; B; do nothing"]')
    total, rows = full_cost(desk.number(cost, "--cost"), also)
    n = desk.number(days, "--days", 0, 365, True) if days else wait if total >= limit else 0
    x = {"id": max([y["id"] for y in d["buys"]] or [0]) + 1, "what": what[:160], "cost": desk.number(cost, "--cost"), "also": rows, "total": total, "why": why[:400],
         "choices": [c.strip() for c in (choices or "").split(";") if c.strip()][:6], "state": "waiting", "added": kd.today().isoformat(),
         "ready": (kd.today() + dt.timedelta(days=n)).isoformat()}
    if not n:
        print(f"{x['what']}: {usd(total)} in all, under your {usd(limit)} limit, so it doesn't wait.")
        return 0
    d["buys"].append(x)
    desk.save(path, d, "kit-cooloff")
    print(f"{x['id']}. {x['what']}: {usd(total)} in all" + (f" ({usd(x['cost'])}, " + ", ".join(f"{usd(a)} {w}" for w, a in rows) + ")" if rows else "")
          + f". It waits until {kd.fmt(dt.date.fromisoformat(x['ready']))}, then Kit asks once.")
    return 0


def cmd_buys(argv):
    path = desk.kit() / BUYS
    brief = argv[:1] == ["brief"]
    desk.done(argv[1:] if brief else argv, "kit-cooloff buys [brief]")
    t = kd.today()
    d = desk.load(path, "kit-cooloff", {"buys": []}, write=brief)
    if brief:                                   # asks once, the first morning it's ready; a run the same day says it again
        due = [x for x in d["buys"] if x["state"] == "waiting" and dt.date.fromisoformat(x["ready"]) <= t or x["state"] == "asked" and x.get("asked") == t.isoformat()]
        if due:
            print("Purchases to decide (personal)")
            for x in due:
                x.update(state="asked", asked=t.isoformat())
                print(f"- {x['what']}, {usd(x['total'])} in all. You wanted it because: {x['why'].rstrip('.')}." + (f" The choices: {'; '.join(x['choices'])}." if x["choices"] else "")
                      + f" kit-cooloff buy {x['id']} yes, no, or wait")
            desk.save(path, d, "kit-cooloff")
        return 0
    live = [x for x in d["buys"] if x["state"] in ("waiting", "asked")]
    for x in live:
        r = dt.date.fromisoformat(x["ready"])
        print(f"  {x['id']}. {x['what']}, {usd(x['total'])} in all: " + (f"waits until {kd.fmt(r)}" if r > t else "yours to decide")
              + f"\n     why: {x['why']}" + (f"\n     choices: {'; '.join(x['choices'])}" if x["choices"] else ""))
    gone = [x for x in d["buys"] if x["state"] == "let go" and x.get("on", "")[:4] == str(t.year)]
    if gone:
        print(f"Let go this year: {desk.plural(len(gone), 'thing')}, {usd(sum(x['total'] for x in gone))}")
    print(end="" if live or gone else 'Nothing waiting: kit-cooloff buy "THING" --cost N --why WHY\n')
    return 0


# ------------------------------------------------------------------ a year of money dates
def shift(d, months):
    m = d.month - 1 + months
    y = d.year + m // 12
    return dt.date(y, m % 12 + 1, min(d.day, calendar.monthrange(y, m % 12 + 1)[1]))


def outside():
    """Money dates your own commands know: MONEY_DATES_FROM="cmd one; cmd two", each printing [{"name", "date", "amount"}]."""
    out, bad = [], []
    for cmd in [c.split() for c in setting("MONEY_DATES_FROM", "").split(";") if c.strip()]:
        here = next((p for p in (desk.kit() / ".install" / "bin" / cmd[0], pathlib.Path(__file__).resolve().parent / "bin" / cmd[0]) if p.is_file()), None)
        if not re.fullmatch(r"[a-z][a-z0-9-]+", cmd[0]) or not here:
            bad.append(cmd[0])
            continue
        try:
            r = subprocess.run([sys.executable, str(here)] + cmd[1:], capture_output=True, text=True, timeout=60)
            for x in json.loads(r.stdout or "[]") if r.returncode == 0 else [None]:
                if x is None:
                    bad.append(cmd[0])
                    break
                out.append({"name": str(x["name"])[:80], "date": dt.date.fromisoformat(x["date"]), "amount": float(x["amount"]) if x.get("amount") is not None else None})
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            bad.append(cmd[0])
    return out, bad


def year(ex, argv):
    """kit-expiry year: every dated money item in the next twelve months, a month at a time."""
    write, as_json, frm = desk.flag(argv, "--write"), desk.flag(argv, "--json"), desk.opt(argv, "--from")
    desk.done(argv, "kit-expiry year [--from MONTH] [--write]")
    t = kd.today()
    start = t.replace(day=1)
    if frm:
        try:
            start = dt.datetime.strptime(frm, "%Y-%m").date()
        except ValueError:
            raise desk.Fail("--from is a month, like 2027-01")
    end, rows, undated = shift(start, 12), [], []
    for item in ex.load().get("items", []):
        if item.get("kind") in ("login", "token", "certificate") and not item.get("cost"):
            continue
        if not item.get("expires"):
            undated.append(item["name"])
            continue
        d, every = dt.date.fromisoformat(item["expires"]), item.get("every")
        for _ in range(400):
            if d >= end:
                break
            if d >= start:
                rows.append({"name": item["name"], "date": d, "amount": item.get("cost")})
            if not every:
                break
            nxt = ex.add_period(d, every)
            if nxt <= d:
                break
            d = nxt
    more, bad = outside()
    rows += [r for r in more if start <= r["date"] < end]
    rows.sort(key=lambda r: (r["date"], r["name"].lower()))
    months = [shift(start, i) for i in range(12)]
    sums = {m: sum(r["amount"] or 0 for r in rows if r["date"].replace(day=1) == m) for m in months}
    total = sum(sums.values())
    heavy = {m for m in months if total and sums[m] >= 1.5 * total / 12 and sums[m] > 0}
    if as_json:
        print(json.dumps({"months": [{"month": f"{m:%Y-%m}", "total": sums[m], "heavy": m in heavy, "items": [
            {"name": r["name"], "date": r["date"].isoformat(), "amount": r["amount"]} for r in rows if r["date"].replace(day=1) == m]} for m in months], "total": total}, indent=1))
        return 0
    if not rows:
        print("No dated money items in those twelve months. kit-expiry add NAME --date D --every 1y --cost N")
        return 0
    top = max(sums.values()) or 1
    out = []
    for m in months:
        its = [r for r in rows if r["date"].replace(day=1) == m]
        out.append(f"{m:%b %Y}  {usd(sums[m]):>8}  {'#' * round(20 * sums[m] / top):<20}" + ("  HEAVY" if m in heavy else ""))
        out += [f"    {r['date']:%d-%b} {r['name']}" + (f", {usd(r['amount'])}" if r["amount"] is not None else ", no amount yet") for r in its]
    out.append(f"The year: {usd(total)}, {usd(total / 12)} a month if you set it aside evenly.")
    none = sum(1 for r in rows if r["amount"] is None)
    if none:
        out.append(f"{desk.plural(none, 'date')} with no amount: kit-expiry cost NAME N")
    if undated:
        out.append(f"No date yet: {', '.join(undated[:8])}")
    if bad:
        out.append(f"Couldn't be read: {', '.join(bad)} (MONEY_DATES_FROM)")
    print("\n".join(out))
    if write:
        body = "<table><thead><tr><th>Month</th><th>Due</th><th>Total</th></tr></thead><tbody>" + "".join(
            f"<tr><td>{m:%B %Y}{'<br><strong>Heavy</strong>' if m in heavy else ''}</td><td>" + "<br>".join(desk.esc(f"{r['date']:%d-%b}: {r['name']}" + (
                f", {usd(r['amount'])}" if r["amount"] is not None else "")) for r in rows if r["date"].replace(day=1) == m) + f"</td><td>{usd(sums[m])}</td></tr>" for m in months)
        body += f"</tbody></table><p>The year: {usd(total)}. Set aside {usd(total / 12)} a month to meet it evenly.</p>"
        f = desk.write_private(desk.kit() / "briefs" / "money-dates.html", desk.page("A year of money dates", body))
        print(f"Saved {f.relative_to(desk.kit())}")
    return 0


# ------------------------------------------------------------------ the sessions you sat out, and exits against your rule
def _marks(ti, write=False):
    return desk.load(ti.JOURNAL / "reviews.json", "kit-tradeinsights", {"satout": {}, "exits": {}}, write)


def _signed(s):
    m = re.fullmatch(r"([+\-\u2212]?)\$?([\d,]+(?:\.\d+)?)", (s or "").strip())
    if not m:
        raise desk.Fail(f"an amount is like +120 or -80, not {s!r}")
    return float(m.group(2).replace(",", "")) * (-1 if m.group(1) in ("-", "\u2212") else 1)


def _span(argv):
    frm, to, month = desk.opt(argv, "--from"), desk.opt(argv, "--to"), desk.opt(argv, "--month")
    t = kd.today()
    if month:
        try:
            a = dt.datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise desk.Fail("--month is like 2026-12")
        return a, shift(a, 1) - dt.timedelta(days=1)
    b = desk.day_of(to, past=True) if to else t
    return (desk.day_of(frm, past=True) if frm else b - dt.timedelta(days=90)), b


def cmd_satout(ti, argv):
    why, at, would = desk.opt(argv, "--why"), desk.opt(argv, "--stopped"), desk.many(argv, "--would")
    if argv and argv[0] == "add":
        argv.pop(0)
        day = desk.day_of(argv.pop(0), past=True) if argv else kd.today()
        desk.done(argv, 'kit-tradeinsights satout add [DAY] [--why TEXT] [--stopped HH:MM] [--would "breakout +120"]...')
        if at and not CLOCK.fullmatch(at):
            raise desk.Fail("--stopped is a time, like 10:45")
        rows = []
        for w in would:
            bits = w.rsplit(None, 1)
            if len(bits) != 2:
                raise desk.Fail('--would is a setup and what it would have made: "breakout +120"')
            rows.append([bits[0].lower(), _signed(bits[1])])
        d = _marks(ti, True)
        old = d["satout"].get(day.isoformat(), {"why": "", "stopped": "", "would": []})
        kept = d["satout"][day.isoformat()] = {"why": (why or old["why"])[:200], "stopped": at or old["stopped"], "would": rows or old["would"]}
        desk.save(ti.JOURNAL / "reviews.json", d, "kit-tradeinsights")
        print(f"{kd.fmt(day)}: " + (f"stopped at {at or old['stopped']}" if at or old["stopped"] else "sat out") + (f" ({why or old['why']})" if why or old["why"] else "")
              + (f"; your setups would have made {sum(r[1] for r in kept['would']):+,.0f}" if kept["would"] else "") + ".")
        return 0
    a, b = _span(argv)
    desk.done(argv, "kit-tradeinsights satout [--month YYYY-MM] | satout add ...")
    days = {x["date"]: x for x in ti.read_days(a, b)}
    marks = _marks(ti)["satout"]
    out = {d: marks.get(d.isoformat(), {"why": "", "stopped": "", "would": []}) for d in sorted(set(dt.date.fromisoformat(k) for k in marks) | {
        d for d, x in days.items() if x["traded"] is False}) if a <= d <= b}
    if not out:
        print(f"No session sat out from {kd.fmt(a)} to {kd.fmt(b)}. kit-tradeinsights satout add DAY --why TEXT")
        return 0
    known, guess, n_known, n_guess = 0, 0, 0, 0
    print(f"Sessions you sat out or stopped early, {kd.fmt(a)} to {kd.fmt(b)}:")
    traded = [x for x in days.values() if x["traded"] and x["trades"]]
    for d, m in out.items():
        words = set(re.findall(r"[a-z]{4,}", days.get(d, {}).get("conditions", "") or "")) - {"with", "open", "market"}
        like = [x for x in traded if words and len(words & set(re.findall(r"[a-z]{4,}", x.get("conditions", "") or ""))) * 2 >= len(words)]
        head = f"- {d:%a} {kd.fmt(d)}, " + (f"stopped at {m['stopped']}" if m["stopped"] else "sat out") + (f": {m['why']}" if m["why"] else "")
        if m["would"]:
            s = sum(r[1] for r in m["would"])
            known, n_known = known + s, n_known + 1
            print(f"{head}. Your setups would have made {s:+,.0f} ({', '.join(f'{n} {v:+,.0f}' for n, v in m['would'])}).")
        elif len(like) >= 5:
            s = sum(sum(t["pnl"] for t in x["trades"]) for x in like) / len(like)
            guess, n_guess = guess + s, n_guess + 1
            print(f"{head}. Not looked up; on {len(like)} days like it you averaged {s:+,.0f}.")
        else:
            print(f"{head}. What your setups would have done isn't written down.")
    if n_known:
        print(f"Where you looked: your setups would have made {known:+,.0f} over {desk.plural(n_known, 'session')}, so staying out "
              + (f"saved {-known:,.0f}." if known < 0 else f"cost {known:,.0f}." if known > 0 else "came out even."))
    if n_guess:
        print(f"An estimate from days like them, for {desk.plural(n_guess, 'more session', 'more sessions')}: {guess:+,.0f}. Lean on it lightly.")
    if n_known + n_guess < 5:
        print("Fewer than five to go on: too few to call it a pattern.")
    return 0


def cmd_exits(ti, argv):
    if argv and argv[0] in ("add", "import"):
        word = argv.pop(0)
        rows = []
        if word == "add":
            rule, why = desk.opt(argv, "--rule"), desk.opt(argv, "--why", "")
            if len(argv) != 2 or rule is None or not CLOCK.fullmatch(argv[1]):
                raise desk.Fail('kit-tradeinsights exits add DAY HH:MM --rule +85 [--why "HELD PAST THE STOP"]   (HH:MM: when you closed it)')
            rows.append((desk.day_of(argv[0], past=True), argv[1], _signed(rule), why))
        else:
            if len(argv) != 1 or not pathlib.Path(argv[0]).expanduser().is_file():
                raise desk.Fail("kit-tradeinsights exits import FILE.csv, with columns Date, Closed, and Rule P&L")
            with pathlib.Path(argv[0]).expanduser().open(encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    low = {re.sub(r"[^a-z]", "", (k or "").lower()): v for k, v in r.items()}
                    v = low.get("rulepl") or low.get("rulepnl") or low.get("rule")
                    when = re.search(r"\d{1,2}:\d{2}", low.get("closed") or low.get("close") or low.get("time") or "")
                    if v and low.get("date") and when:
                        if not CLOCK.fullmatch(when.group(0)):
                            raise desk.Fail(f"{when.group(0)} ({low['date']}) isn't a time of day; nothing was kept")
                        rows.append((desk.day_of(low["date"], past=True), when.group(0), _signed(v), low.get("why") or ""))
        d = _marks(ti, True)
        miss = 0
        for day, at, v, why in rows:
            mins = int(at.split(":")[0]) * 60 + int(at.split(":")[1])
            have = [t for x in ti.read_days(day, day) for t in x["trades"] if t["close"] == mins]
            miss += not have
            if have:
                d["exits"][f"{day.isoformat()} {mins // 60:02d}:{mins % 60:02d}"] = {"rule": v, "why": why[:200]}
        desk.save(ti.JOURNAL / "reviews.json", d, "kit-tradeinsights")
        print(f"Kept {desk.plural(len(rows) - miss, 'rule exit')}" + (f"; {miss} left out: no trade in your journal closed at that time" if miss else "") + ".")
        return 1 if miss else 0
    a, b = _span(argv)
    desk.done(argv, "kit-tradeinsights exits [--month YYYY-MM] | exits add DAY HH:MM --rule +85 | exits import FILE.csv")
    marks, months, all_n = _marks(ti)["exits"], {}, 0
    for x in ti.read_days(a, b):
        for t in x["trades"]:
            all_n += 1
            m = marks.get(f"{x['date'].isoformat()} {t['close'] // 60:02d}:{t['close'] % 60:02d}")
            if m:
                months.setdefault(f"{x['date']:%Y-%m}", []).append((t["pnl"] - m["rule"], x["date"], t, m))
    if not months:
        print(f"No rule exits written down from {kd.fmt(a)} to {kd.fmt(b)} ({desk.plural(all_n, 'trade')}): kit-tradeinsights exits add DAY HH:MM --rule +85")
        return 0
    n = sum(len(v) for v in months.values())
    print(f"Your exits against your own rule's, {n} of {all_n} trades compared. A review only: Kit places no orders.")
    for k, rows in sorted(months.items()):
        s = sum(r[0] for r in rows)
        print(f"- {dt.date.fromisoformat(k + '-01'):%b %Y}: yours made {sum(r[2]['pnl'] for r in rows):+,.0f}, the rule's {sum(r[3]['rule'] for r in rows):+,.0f}: "
              + (f"yours did {s:,.0f} better" if s > 0 else f"following the rule would have made {-s:,.0f} more" if s < 0 else "even") + f" ({desk.plural(len(rows), 'trade')})")
    worst = sorted((r for v in months.values() for r in v), key=lambda r: r[0])[:3]
    if worst and worst[0][0] < 0:
        print("Where leaving the rule cost the most:")
        for diff, day, t, m in worst:
            if diff < 0:
                print(f"  {kd.fmt(day)} {t['close'] // 60:02d}:{t['close'] % 60:02d}: {t['pnl']:+,.0f} against {m['rule']:+,.0f}" + (f" ({m['why']})" if m["why"] else ""))
    if n < 20:
        print("Fewer than twenty compared: too few to judge the rule by.")
    return 0
