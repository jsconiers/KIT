"""kit_repaid: a partial reimbursement, reconciled (kit-lent claims; 1.10.2): what you claimed, line by line, what has come, and what's still
owed, when one payment covers several claims or part of one. Kept in money/claims.json, a folder texts and chats can't read.

  kit-lent claims [--all]                the claims with something still owed (--all: the settled ones too), and every payment
  kit-lent claims add "TRIP TO ATLANTA" --from WHO --line "Hotel=412.50" --line "Meals=80" [--on DATE]
  kit-lent claims paid AMOUNT --to 1.1=300 --to 2 [--on DATE] [--note "remittance of 12-Jan"]
        one payment, and what it paid: a line (1.1), a whole claim (2), or an amount toward either. An amount toward a claim of several
        lines is kept as paid on the claim, its lines not known; what you don't place is said, and never placed for you
  kit-lent claims refused 1.2 "OVER THE MEAL LIMIT" | unpaid N | drop N
        a line they won't pay (what came on it stays), a payment taken back out to enter again, and a claim nothing was paid on

Standard library only.
"""
import datetime as dt
import re

import kit_daily as kd
import kit_desk as desk
from kit_moneymore import _amount

PROG = "kit-lent"
USAGE = ('kit-lent claims [--all] | claims add "WHAT" --from WHO --line "HOTEL=412.50" [--line ...] [--on DATE] | claims paid AMOUNT --to 1.1=300 [--to 2 ...] '
         '[--on DATE] [--note TEXT] | claims refused 1.2 "WHY" | claims unpaid N | claims drop N')
_usd = desk.usd


def _path():
    return desk.kit() / "money" / "claims.json"


def _clean(text, n):
    text = " ".join((text or "").split())[:n]
    desk.no_secret(text)
    if re.search(r"\d{7,}", text):
        raise desk.Fail("that looks like an account number. Name it by its last four digits, or by its day")
    return text


def state(d):
    """{claim id: {"claimed", "paid", "refused", "owed", "loose", "lines": {n: {"paid", "owed", "by": [(payment id, amount)]}}}}. LOOSE is what
    came toward a claim with no line named."""
    out = {}
    for c in d["claims"]:
        lines = {x["n"]: {"paid": 0.0, "owed": 0.0, "by": []} for x in c["lines"]}
        loose = 0.0
        for p in d["payments"]:
            for cid, n, amt in p["to"]:
                if cid == c["id"] and n:
                    lines[n]["paid"] = round(lines[n]["paid"] + amt, 2)
                    lines[n]["by"].append((p["id"], amt))
                elif cid == c["id"]:
                    loose = round(loose + amt, 2)
        for x in c["lines"]:
            lines[x["n"]]["owed"] = 0.0 if x["refused"] else round(x["amount"] - lines[x["n"]]["paid"], 2)
        claimed = round(sum(x["amount"] for x in c["lines"]), 2)
        paid = round(loose + sum(v["paid"] for v in lines.values()), 2)
        refused = round(sum(x["amount"] - lines[x["n"]]["paid"] for x in c["lines"] if x["refused"]), 2)
        out[c["id"]] = {"claimed": claimed, "paid": paid, "refused": refused, "owed": round(claimed - paid - refused, 2), "loose": loose, "lines": lines}
    return out


def _claim(d, text):
    c = next((c for c in d["claims"] if str(c["id"]) == str(text)), None)
    if not c:
        raise desk.Fail(f"no claim {text} (kit-lent claims --all lists them)")
    return c


def _line(d, text):
    """(claim, line or None) for "2.1" or "2"."""
    m = re.fullmatch(r"(\d+)(?:\.(\d+))?", str(text or "").strip())
    if not m:
        raise desk.Fail(f"{text!r} isn't a claim or a line of one: 2, or 2.1")
    c = _claim(d, m.group(1))
    x = next((x for x in c["lines"] if m.group(2) and x["n"] == int(m.group(2))), None)
    if m.group(2) and not x:
        raise desk.Fail(f"claim {c['id']} has no line {m.group(2)}: it has {desk.plural(len(c['lines']), 'line')}")
    return c, x


def _add(d, argv):
    who, on, given = desk.opt(argv, "--from"), desk.opt(argv, "--on"), desk.many(argv, "--line")
    if len(argv) != 1 or not argv[0].strip() or not who or not given:
        raise desk.Fail('kit-lent claims add "WHAT" --from WHO --line "HOTEL=412.50" [--line "MEALS=80"] [--on DATE]')
    lines = []
    for n, text in enumerate(given, 1):
        what, eq, amount = text.rpartition("=")
        if not eq or not what.strip():
            raise desk.Fail(f'a line is what it was for and its amount, like "Hotel=412.50", not {text!r}')
        amount = _amount(amount, "a line's amount")
        if not amount:
            raise desk.Fail(f"{what.strip()} has no amount")
        lines.append({"n": n, "what": _clean(what, 80), "amount": amount, "refused": ""})
    c = {"id": desk.new_id(d, "claims"), "what": _clean(argv[0], 120), "from": _clean(who, 80), "on": (desk.day_of(on, past=True) if on else kd.today()).isoformat(), "lines": lines}
    d["claims"].append(c)


def _paid(d, argv):
    to, on, note = desk.many(argv, "--to"), desk.opt(argv, "--on"), desk.opt(argv, "--note", "")
    if len(argv) != 1 or not to:
        raise desk.Fail("kit-lent claims paid AMOUNT --to 1.1=300 [--to 2 ...] [--on DATE] [--note TEXT]: say what it paid, since Kit won't guess")
    total = _amount(argv[0], "a payment")
    if not total:
        raise desk.Fail("a payment of nothing isn't one. A line they won't pay is `claims refused`")
    p = {"id": max([x["id"] for x in d["payments"]] + [d.get("last_payment") or 0]) + 1, "on": (desk.day_of(on, past=True) if on else kd.today()).isoformat(),
         "amount": total, "note": _clean(note, 120), "to": []}
    d["last_payment"] = p["id"]
    d["payments"].append(p)
    for text in to:
        where, eq, amount = text.partition("=")
        c, x = _line(d, where)
        at = state(d)[c["id"]]                            # with what this same payment has paid so far
        owed = min(at["lines"][x["n"]]["owed"], at["owed"]) if x else at["owed"]
        amt = _amount(amount, "what it paid on " + where) if eq else owed
        if amt <= 0:
            raise desk.Fail(f"nothing is owed on {where}. Nothing was kept")
        if amt > owed + 0.004:
            raise desk.Fail(f"{_usd(amt)} is more than the {_usd(owed)} still owed on {where}. Nothing was kept; what a payment holds beyond a claim can be left out of --to, and is said")
        open_ = [y for y in c["lines"] if at["lines"][y["n"]]["owed"] > 0]
        if x:
            p["to"].append([c["id"], x["n"], amt])
        elif abs(amt - at["owed"]) < 0.005 and not at["loose"]:       # the whole of it, so every open line is paid
            p["to"] += [[c["id"], y["n"], at["lines"][y["n"]]["owed"]] for y in open_]
        elif len(open_) == 1 and not at["loose"]:
            p["to"].append([c["id"], open_[0]["n"], amt])
        else:
            p["to"].append([c["id"], 0, amt])
    placed = round(sum(a for _c, _n, a in p["to"]), 2)
    if placed > total + 0.004:
        raise desk.Fail(f"that places {_usd(placed)} of a payment of {_usd(total)}. Nothing was kept")


def _show(d, everything):
    at = state(d)
    rows = [c for c in d["claims"] if everything or at[c["id"]]["owed"] > 0]
    day = lambda s: kd.fmt(dt.date.fromisoformat(s))  # noqa: E731
    for c in rows:
        s = at[c["id"]]
        print(f"{c['id']}. {c['what']}, from {c['from']}, {day(c['on'])}: {_usd(s['claimed'])} claimed, {_usd(s['paid'])} paid" + (f", {_usd(s['refused'])} refused" if s["refused"] else "")
              + (f", {_usd(s['owed'])} STILL OWED" if s["owed"] > 0 else ", settled"))
        for x in c["lines"]:
            v = s["lines"][x["n"]]
            by = ", ".join(f"{_usd(a)} in payment {n}" for n, a in v["by"])
            print(f"   {c['id']}.{x['n']} {x['what']}, {_usd(x['amount'])}: " + "; ".join(p for p in (by, f"{_usd(x['amount'] - v['paid'])} refused, {x['refused']}" if x["refused"] else
                  f"{_usd(v['owed'])} owed" if v["owed"] > 0 else "paid in full") if p))
        if s["loose"]:
            print(f"   {_usd(s['loose'])} came toward this claim with no line named, so the lines above add to more than what's owed.")
    for p in d["payments"]:
        mine = [(c, n, a) for c, n, a in p["to"]]
        left = round(p["amount"] - sum(a for _c, _n, a in mine), 2)
        if everything or left > 0 or any(c == r["id"] for r in rows for c, _n, _a in mine):
            print(f"Payment {p['id']}, {day(p['on'])}, {_usd(p['amount'])}" + (f" ({p['note']})" if p["note"] else "") + ": " + ", ".join(f"{c}.{n} {_usd(a)}" if n else f"claim {c} {_usd(a)}" for c, n, a in mine)
                  + (f"; {_usd(left)} OF IT ISN'T PLACED on any claim" if left > 0 else ""))
    total = lambda k: round(sum(v[k] for v in at.values()), 2)  # noqa: E731
    spare = round(sum(p["amount"] for p in d["payments"]) - total("paid"), 2)
    if not d["claims"]:
        print('No claims kept. kit-lent claims add "Trip to Atlanta" --from "the treasurer" --line "Hotel=412.50" --line "Meals=80"')
        return
    print(("" if rows else "Every claim is settled. ") + f"In all: {_usd(total('claimed'))} claimed, {_usd(total('paid'))} paid, " + (f"{_usd(total('refused'))} refused, " if total("refused") else "") + f"{_usd(total('owed'))} still owed."
          + (f" {_usd(spare)} came that isn't placed, so less may be owed than this says: ask what it was for, then `claims unpaid N` and enter it again." if spare > 0 else ""))


def cmd(argv):
    argv = list(argv)
    everything = desk.flag(argv, "--all")
    sub = argv[0] if argv else ""
    if sub and sub not in ("add", "paid", "refused", "unpaid", "drop"):
        raise desk.Fail(USAGE)
    d = desk.load(_path(), PROG, {"claims": [], "payments": []}, bool(sub))
    rest = argv[1:]
    if sub == "add":
        _add(d, rest)
    elif sub == "paid":
        _paid(d, rest)
    elif sub == "refused":
        if len(rest) != 2 or not rest[1].strip():
            raise desk.Fail('kit-lent claims refused 1.2 "WHY"')
        c, x = _line(d, rest[0])
        if not x:
            raise desk.Fail(f"which line of claim {c['id']}? " + ", ".join(f"{c['id']}.{y['n']} {y['what']}" for y in c["lines"]))
        if x["refused"] or state(d)[c["id"]]["lines"][x["n"]]["owed"] <= 0:
            raise desk.Fail(f"{rest[0]} is {'refused' if x['refused'] else 'paid in full'} already")
        x["refused"] = _clean(rest[1], 120)
        if state(d)[c["id"]]["owed"] < 0:
            raise desk.Fail(f"more has come toward claim {c['id']} than its other lines come to, so some of it paid this one. Say which line first (claims unpaid N, and enter it again). Nothing was kept")
    elif sub == "unpaid":
        p = next((p for p in d["payments"] if rest == [str(p["id"])]), None)
        if not p:
            raise desk.Fail("which payment? kit-lent claims unpaid N (kit-lent claims --all lists them)")
        d["payments"].remove(p)
    elif sub == "drop":
        if len(rest) != 1:
            raise desk.Fail("kit-lent claims drop N")
        c = _claim(d, rest[0])
        if any(cid == c["id"] for p in d["payments"] for cid, _n, _a in p["to"]):
            raise desk.Fail(f"claim {c['id']} has a payment on it: take that out first (claims unpaid N)")
        desk.drop(d, c, "claims")
    if sub:
        desk.save(_path(), d, PROG)
    _show(d, everything)
    return 0
