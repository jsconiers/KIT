"""kit_moneymore: small additions for money that comes and goes unevenly (1.9.7). Each is one subcommand of a command that was already
there. Amounts are your own, kept in Kit's folder for you alone; nothing is fetched, moved, or cancelled. The lumps and the benefits are
in money/ (money/income-lumps.json, money/benefits.json), which is closed to texted questions and to a chat's answers like the rest of
that folder (kit_closed); the refunds are in lent.json beside the returns they're kin to.

  kit-expiry lumps [add "WHAT" MONTH AMOUNT [--likely] | drop N] [--from 2027-01] [--cushion 0]
        a year of irregular money: income that comes in lumps, laid over the year's dated bills, and the thin months
  kit-expiry benefits [add "WHAT" --last DATE [--kind benefit|credit|warranty] [--worth 300] [--form "..."] | used "WHAT" [--amount N] | drop "WHAT"]
        the benefit you haven't used: what runs out this year, the last day, and the form each one needs
  kit-lent owed [add "WHAT" --from WHO --promised DATE [--amount 86] [--kind cancel|claim|refund] [--statement "the card ending 4417"] | came N [--got 86] | drop N]
        the refund that never came: canceled services and claims, with the date promised and the statement to look in

Standard library only.
"""
import contextlib
import datetime as dt
import io
import json
import re

import kit_daily as kd
import kit_desk as desk

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


_usd = desk.usd


def _month(text, start):
    """The first of the month TEXT names (2027-03, Mar, march 2027), on or after START when no year is given."""
    s = (text or "").strip().lower()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", s)
    if m and 1 <= int(m.group(2)) <= 12:
        return dt.date(int(m.group(1)), int(m.group(2)), 1)
    m = re.fullmatch(r"([a-z]{3})[a-z]*\.?(?:\s+(\d{4}))?", s)
    if m and m.group(1) in MONTHS:
        mo = MONTHS.index(m.group(1)) + 1
        if m.group(2):
            return dt.date(int(m.group(2)), mo, 1)
        return dt.date(start.year + (mo < start.month), mo, 1)
    raise desk.Fail(f"a month is like 2027-03 or Mar, not {text!r}")


def _amount(text, what):
    m = re.fullmatch(r"\$?\s*([\d,]+(?:\.\d{1,2})?)", (text or "").strip())
    if not m:
        raise desk.Fail(f"{what} is an amount, like 1200")
    return round(float(m.group(1).replace(",", "")), 2)


# ------------------------------------------------------------------ a year of irregular money (o101)
def cmd_lumps(ex, argv):
    import kit_buys
    likely, frm, cushion = desk.flag(argv, "--likely"), desk.opt(argv, "--from"), desk.opt(argv, "--cushion", "0")
    path = ex.KIT / "money" / "income-lumps.json"
    change = argv[:1] in (["add"], ["drop"])
    d = desk.load(path, "kit-expiry", {"rows": []}, change) if (change or path.exists()) else {"rows": []}
    t = kd.today()
    start = t.replace(day=1)
    if frm:
        try:
            start = dt.datetime.strptime(frm, "%Y-%m").date()
        except ValueError:
            raise desk.Fail("--from is a month, like 2027-01")
    if argv[:1] == ["add"]:
        if len(argv) != 4:
            raise desk.Fail('kit-expiry lumps add "WHAT" MONTH AMOUNT [--likely]   (kit-expiry lumps add "Royalty" Mar 1200)')
        d["rows"].append({"id": desk.new_id(d), "what": " ".join(argv[1].split())[:80], "month": _month(argv[2], start).isoformat()[:7], "amount": _amount(argv[3], "the amount"), "likely": likely})
        desk.save(path, d, "kit-expiry")
    elif argv[:1] == ["drop"] and len(argv) == 2:
        desk.drop(d, desk.find(d["rows"], argv[1], "lump of income", "what"))
        desk.save(path, d, "kit-expiry")
    elif argv:
        raise desk.Fail('kit-expiry lumps [add "WHAT" MONTH AMOUNT [--likely] | drop N] [--from 2027-01] [--cushion 0]')
    floor = desk.number(cushion, "--cushion", -1_000_000, 1_000_000)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        kit_buys.year(ex, ["--json", "--from", f"{start:%Y-%m}"])
    out = {m["month"]: m["total"] for m in json.loads(buf.getvalue() or "{}").get("months", [])}
    months = [kit_buys.shift(start, i) for i in range(12)]
    rows = [r for r in d["rows"] if f"{months[0]:%Y-%m}" <= r["month"] <= f"{months[-1]:%Y-%m}"]
    if not rows and not any(out.values()):
        print('Nothing to lay out yet. Income that comes in lumps: kit-expiry lumps add "Royalty" Mar 1200; the bills: kit-expiry add NAME --date D --every 1y --cost N')
        return 0
    run, sure_run, thin, sure_thin, low = 0.0, 0.0, [], [], (0.0, None)
    for m in months:
        key = f"{m:%Y-%m}"
        mine = [r for r in rows if r["month"] == key]
        came, sure = sum(r["amount"] for r in mine), sum(r["amount"] for r in mine if not r["likely"])
        run += came - out.get(key, 0)
        sure_run += sure - out.get(key, 0)
        if run < floor:
            thin.append(m)
        if sure_run < floor:
            sure_thin.append(m)
        if run < low[0]:
            low = (run, m)
        print(f"{m:%b %Y}  in {_usd(came):>8}  out {_usd(out.get(key, 0)):>8}  running {_usd(run):>9}" + ("  THIN" if run < floor else ""))
        for r in mine:
            print(f"    {r['id']}. {r['what']}, {_usd(r['amount'])}" + (" (likely, not sure)" if r["likely"] else ""))
    total_in, total_out = sum(r["amount"] for r in rows), sum(out.get(f"{m:%Y-%m}", 0) for m in months)
    print(f"The year: {_usd(total_in)} in lumps against {_usd(total_out)} of dated bills. " + (f"Thin months: {', '.join(f'{m:%b}' for m in thin)}." if thin else "No thin month."))
    if low[1]:
        print(f"The deepest is {low[1]:%B}, {_usd(low[0])}: that much set aside by then carries the year.")
    if any(r["likely"] for r in rows) and sure_thin != thin:
        print(f"Without the lumps marked likely: {', '.join(f'{m:%b}' for m in sure_thin)} would be thin.")
    print("Only the bills with a date and an amount in kit-expiry are counted: the monthly ones aren't here.")
    return 1 if thin else 0


# ------------------------------------------------------------------ the benefit you haven't used (n47)
KINDS = ("benefit", "credit", "warranty")


def cmd_benefits(ex, argv):
    last, kind, worth, form, amount = desk.opt(argv, "--last"), desk.opt(argv, "--kind", "benefit"), desk.opt(argv, "--worth"), desk.opt(argv, "--form", ""), desk.opt(argv, "--amount")
    usage = 'kit-expiry benefits [add "WHAT" --last DATE [--kind benefit|credit|warranty] [--worth 300] [--form "the claim form on the benefits site"] | used "WHAT" [--amount N] | drop "WHAT"]'
    path = ex.KIT / "money" / "benefits.json"
    change = argv[:1] in (["add"], ["used"], ["drop"])
    d = desk.load(path, "kit-expiry", {"rows": []}, change) if (change or path.exists()) else {"rows": []}
    if argv[:1] == ["add"]:
        if len(argv) != 2 or not last or kind not in KINDS:
            raise desk.Fail(usage)
        desk.no_secret(argv[1], form)
        d["rows"].append({"id": desk.new_id(d), "what": " ".join(argv[1].split())[:80], "kind": kind, "last": desk.day_of(last).isoformat(), "worth": _amount(worth, "--worth") if worth else None,
                          "form": " ".join(form.split())[:200], "used": 0.0, "done": ""})
        desk.save(path, d, "kit-expiry")
    elif argv[:1] in (["used"], ["drop"]) and len(argv) == 2:
        r = desk.find([r for r in d["rows"] if not r["done"]], argv[1], "benefit", "what")
        if argv[0] == "drop":
            desk.drop(d, r)
        elif amount:                                      # part of one with no worth noted isn't all of it (1.10)
            r["used"] = round(r["used"] + _amount(amount, "--amount"), 2)
            r["done"] = kd.today().isoformat() if r["worth"] and r["used"] >= r["worth"] else ""
        else:
            r["done"] = kd.today().isoformat()
        desk.save(path, d, "kit-expiry")
    elif argv:
        raise desk.Fail(usage)
    t = kd.today()
    live = sorted((r for r in d["rows"] if not r["done"]), key=lambda r: r["last"])
    this_year = [r for r in live if r["last"][:4] == str(t.year)]
    gone = left = 0
    for r in live:
        day = dt.date.fromisoformat(r["last"])
        n = (day - t).days
        rest = (r["worth"] - r["used"]) if r["worth"] else None
        gone += n < 0
        left += (rest or 0) if 0 <= n and r in this_year else 0
        print(f"{r['id']}. {r['what']} ({r['kind']}): " + (f"{_usd(rest)} left, " if rest is not None else f"{_usd(r['used'])} used so far, " if r["used"] else "") + (f"last day {kd.fmt(day)}, {desk.plural(n, 'day')}" if n >= 0 else f"RAN OUT {kd.fmt(day)}")
              + (f"; needs: {r['form']}" if r["form"] else "; no form noted: what does it take to use it?"))
    if not live:
        print('Nothing unused on the list. kit-expiry benefits add "Dental allowance" --last 2026-12-31 --worth 300 --form "the claim form on the benefits site"')
        return 0
    soon = [r for r in live if 0 <= (dt.date.fromisoformat(r["last"]) - t).days <= 45]
    print(f"{desk.plural(len(this_year), 'thing')} that run{'s' if len(this_year) == 1 else ''} out this year" + (f", {_usd(left)} still unused" if left else "")
          + (f"; {len(soon)} within 45 days" if soon else "") + (f"; {gone} already ran out" if gone else "") + ".")
    return 1 if soon or gone else 0


# ------------------------------------------------------------------ the refund that never came (n45)
OWED_KINDS = ("cancel", "claim", "refund")
SAY = {"cancel": "canceled", "claim": "claim", "refund": "refund"}


def cmd_owed(lent, argv):
    who, promised, amount, kind, statement, got = (desk.opt(argv, "--from"), desk.opt(argv, "--promised"), desk.opt(argv, "--amount"), desk.opt(argv, "--kind", "refund"),
                                                  desk.opt(argv, "--statement", ""), desk.opt(argv, "--got"))
    usage = ('kit-lent owed [add "WHAT" --from WHO --promised DATE [--amount 86] [--kind cancel|claim|refund] [--statement "the card ending 4417, January"] | came N [--got 86] | drop N]')
    change = argv[:1] in (["add"], ["came"], ["drop"])
    d = lent.load(change)
    rows = d.setdefault("owed", [])
    if argv[:1] == ["add"]:
        if len(argv) != 2 or not who or not promised or kind not in OWED_KINDS:
            raise desk.Fail(usage)
        desk.no_secret(argv[1], statement)
        if re.search(r"\d{7,}", statement + argv[1]):
            raise desk.Fail("that looks like an account number. Name the statement by its last four digits, or by the month")
        rows.append({"id": desk.new_id(d, "owed"), "what": " ".join(argv[1].split())[:120], "from": " ".join(who.split())[:80], "kind": kind, "promised": desk.day_of(promised).isoformat(),
                     "amount": _amount(amount, "--amount") if amount else None, "statement": " ".join(statement.split())[:120], "on": kd.today().isoformat(), "came": "", "got": None})
        lent.save(d)
    elif argv[:1] in (["came"], ["drop"]) and len(argv) == 2:
        r = desk.find([r for r in rows if not r["came"]], argv[1], "amount you're waiting on", "what")
        if argv[0] == "drop":
            desk.drop(d, r, "owed")
        else:
            r["came"], r["got"] = kd.today().isoformat(), (_amount(got, "--got") if got else r["amount"])
        lent.save(d)
        if argv[0] == "came":
            short = r["amount"] is not None and r["got"] is not None and r["got"] < r["amount"]
            print(f"{r['id']}. {r['what']}: it came" + (f", {_usd(r['got'])}" if r["got"] is not None else "") + (f": ${r['amount'] - r['got']:.2f} less than they said" if short else ""))
            return 1 if short else 0
    elif argv:
        raise desk.Fail(usage)
    t = kd.today()
    live = sorted((r for r in rows if not r["came"]), key=lambda r: r["promised"])
    late = 0
    for r in live:
        day = dt.date.fromisoformat(r["promised"])
        n = (t - day).days
        late += n > 0
        print(f"{r['id']}. {r['what']} ({SAY[r['kind']]}), from {r['from']}" + (f", {_usd(r['amount'])}" if r["amount"] is not None else "") + ": "
              + (f"NEVER CAME: promised {kd.fmt(day)}, {desk.plural(n, 'day')} ago" if n > 0 else f"promised by {kd.fmt(day)}")
              + (f"; look in {r['statement']}" if r["statement"] else "; no statement noted: where would it show up?") + (f", then ask {r['from']}" if n > 0 else ""))
    waiting = [r for r in d.get("returns", []) if r.get("sent") and not r.get("refunded") and (t - dt.date.fromisoformat(r["sent"])).days >= 21]
    for r in waiting:
        late += 1
        print(f"From your returns: {r['thing']}, sent back to {r['to']} {kd.fmt(dt.date.fromisoformat(r['sent']))}" + (f", ${r['refund']:.2f} to come" if r.get("refund") else "") + ": no refund noted yet")
    if not live and not waiting:
        print('Nothing you\'re waiting on. kit-lent owed add "Gym membership" --from "the gym" --promised 2027-01-15 --amount 86 --kind cancel --statement "the card ending 4417, January"')
        return 0
    total = sum(r["amount"] or 0 for r in live)
    print(f"{desk.plural(len(live) + len(waiting), 'amount')} you're waiting on" + (f", {_usd(total)} of it with a figure" if total else "") + (f"; {late} past the day promised." if late else "; none late yet."))
    return 1 if late else 0
