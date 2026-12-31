#!/usr/bin/env python3
"""Kit 1.10.0, the ledgers: what a renewal costs and what you're owed (216), when each trade opened (217, 218, 176), the promises (219, 170),
and the months with no journal to check (236). Made-up records in throwaway Kits; nothing reaches a broker, a mailbox, or the network.

Run: python3 tests/test_1110_ledgers.py"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, SHARED, check, done, new_kit, put, run  # noqa: E402


def read(p):
    return pathlib.Path(p).read_text(encoding="utf-8")


def inject(home, tool, code, *args, today="2026-12-23"):
    """The real command, after CODE has changed one function in it."""
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY=today, TOOL=str(BIN / tool), SHARED=str(SHARED))
    pre = "import sys,os,runpy,pathlib,subprocess\nsys.path.insert(0,os.environ['SHARED'])\n"
    post = "\nsys.argv=[os.environ['TOOL']]+sys.argv[1:]\nrunpy.run_path(os.environ['TOOL'],run_name='__main__')\n"
    r = subprocess.run([sys.executable, "-c", pre + code + post, *args], capture_output=True, encoding="utf-8", errors="replace", env=e, timeout=60)
    return r.returncode, r.stdout, r.stderr


# ---------------------------------------------------------------- 216: costs that stay private
print("costs that stay private")
GYM = {"warn_days": 30, "items": [{"name": "Gym", "expires": "2027-03-01", "cost": 1234}]}


def open_files(kit):
    """The files beside the lists that hold the amount."""
    return sorted(p.name for p in kit.iterdir() if p.is_file() and "1234" in p.read_text(encoding="utf-8", errors="replace"))


home, kit = new_kit()
for n in (1, 2):                                          # the list from before, put back, and moved again with the same cost kept already
    put(kit / "expiry.json", GYM)
    rc, out, err = run(home, "kit-expiry", "move", "--yes")
    check(rc == 0 and open_files(kit) == [], f"X01: after move {n} no file beside the list holds the cost", (rc, out, err, open_files(kit)))
check(not (kit / "money/.amounts-pending.json").exists() and "1234" in read(kit / "money/expiry.json.before-move"), "X01: the move's note is gone, and the list as it was is in the closed folder")
OWED = {"things": [], "returns": [], "owed": [{"id": 1, "what": "Refund", "from": "Store", "promised": "2027-01-20", "amount": 1234, "got": None}]}
for n in (1, 2):
    put(kit / "lent.json", OWED)
    rc, out, err = run(home, "kit-lent", "move", "--yes")
    check(rc == 0 and open_files(kit) == [], f"X01: the same for kit-lent, move {n}", (rc, out, err, open_files(kit)))

HALT = """
import kit_amounts
def stop(*a): os._exit(9)
kit_amounts.behind = stop
"""
put(kit / "expiry.json", GYM)
rc, out, err = inject(home, "kit-expiry", HALT, "move", "--yes")
left = open_files(kit)
rc2, out2, err2 = run(home, "kit-expiry", "year")
check(rc == 9 and left == ["expiry.json.prev"] and rc2 == 0 and "1,234" in out2 and open_files(kit) == [], "X01: a second move stopped before that copy was seen to is finished by the next read", (rc, left, out2, err2, open_files(kit)))

ONCE = """
import kit_amounts
real = kit_amounts._stays
def once(kit, name, spec):
    rb = pathlib.Path.read_bytes
    def bad(self):
        if self.name == name: raise PermissionError(13, "refused for a moment")
        return rb(self)
    pathlib.Path.read_bytes = bad
    try: return real(kit, name, spec)
    finally: pathlib.Path.read_bytes = rb
kit_amounts._stays = once
"""
was, amounts = read(kit / "expiry.json"), read(kit / "money/amounts.json")
rc, out, err = inject(home, "kit-expiry", ONCE, "set", "Gym", "2027-04-01")
check(rc == 1 and "Nothing was changed" in err and "Traceback" not in err and read(kit / "expiry.json") == was and read(kit / "money/amounts.json") == amounts and open_files(kit) == [],
      "R01: a list that can't be read again before the save stops it; the cost isn't written where a chat can read it", (rc, out, err, open_files(kit)))
rc, out, err = run(home, "kit-expiry", "set", "Gym", "2027-04-01")
check(rc == 0 and open_files(kit) == [] and "1,234" in run(home, "kit-expiry", "year")[1], "R01: and it saves the next time", (rc, out, err))

doc = json.loads(read(kit / "expiry.json"))
doc["items"].append({"name": "Gym", "expires": "2027-06-01"})
put(kit / "expiry.json", doc)
rc, out, err = run(home, "kit-expiry", "year")
check(rc == 0 and "The year: $1,234" in out and "both named Gym" in err and "1,234" not in err, "X14: a second renewal of that name, added by hand, has no cost of its own: the year counts it once, and Kit says so", (out, err))
rc, out, err = run(home, "kit-expiry", "set", "Gym", "2027-05-01")
now = json.loads(read(kit / "expiry.json"))["items"]
check(rc == 0 and open_files(kit) == [] and [i["expires"] for i in now] == ["2027-05-01", "2027-06-01"] and json.loads(read(kit / "money/amounts.json"))["expiry.json"]["items"] == {"Gym": {"cost": 1234}},
      "X14: an edit leaves the cost in the closed folder, once", (rc, out, err, now))
rc, out, err = run(home, "kit-expiry", "cost", "Gym", "77")
check(rc == 0 and json.loads(read(kit / "money/amounts.json"))["expiry.json"]["items"] == {"Gym": {"cost": 77}} and "77" not in read(kit / "expiry.json"), "X14: a new cost for that name is kept there too", (rc, err))
doc = json.loads(read(kit / "expiry.json"))
doc["items"].insert(0, {"name": "Gym", "expires": "2027-02-01", "cost": 50})
put(kit / "expiry.json", doc)
rc, out, err = run(home, "kit-expiry", "add", "Passport", "--date", "2030-01-01")
now = json.loads(read(kit / "expiry.json"))["items"]
check(rc == 0 and [i.get("cost") for i in now] == [50, None, None, None] and json.loads(read(kit / "money/amounts.json"))["expiry.json"]["items"] == {"Gym": {"cost": 77}},
      "X14: a row that has its own cost in the list keeps it there until your yes, and the one kept for the other row stays kept", (rc, err, now))

for label, name, doc, says in (("an object", "expiry.json", {"items": {"Gym": GYM["items"][0]}}, 'holds an object under "items"'), ("a list in a list", "expiry.json", {"items": [GYM["items"]]}, 'holds a list as row 1 of "items"'),
                               ("an object", "lent.json", {"returns": {"r1": {"id": 1, "refund": 1234}}, "owed": []}, 'holds an object under "returns"')):
    home, kit = new_kit()
    put(kit / name, doc)
    was, prog = (kit / name).read_bytes(), "kit-expiry" if name == "expiry.json" else "kit-lent"
    rc, out, err = run(home, "kit-update", "--moves")
    check(rc == 1 and "Not checked" in out and name in out, f"X15: {name} with {label} for its rows isn't a list with nothing waiting", (rc, out, err))
    for words in (["move"], [], ["add", "Pass", "--date", "2030-01-01"] if prog == "kit-expiry" else ["out", "Rake", "--to", "Sam"], ["year"] if prog == "kit-expiry" else ["returns"]):
        rc, out, err = run(home, prog, *words)
        check(rc == 1 and says in err and "Nothing was changed" in err and "Traceback" not in err and "1234" not in err and (kit / name).read_bytes() == was, f"X15: {prog} {' '.join(words[:1])} says what's wrong with it, and leaves it as it is", (rc, out, err))
home, kit = new_kit()
put(kit / "expiry.json", {"items": [{"name": "Gym", "expires": "2027-03-01"}]})
put(kit / "money/amounts.json", {"expiry.json": {"items": [1234]}})
rc, out, err = run(home, "kit-expiry", "year")
check(rc == 1 and "isn't in the shape Kit writes" in err and "Traceback" not in err and "1234" not in out + err, "the amounts' own file in another shape is said the same way", (rc, out, err))

# ---------------------------------------------------------------- 217, 218: open times, kept right
print("open times, kept right")
import kit_tradeopens as ko  # noqa: E402

D, T = "2026-12-22", {"today": "2026-12-23"}
DAY = dt.date(2026, 12, 22)


def journal(rows, opens=False):
    h = "| Open | Close | Contract | Qty | P&L |\n|---|---|---|---|---|\n" if opens else "| Close | Contract | Qty | P&L |\n|---|---|---|---|\n"
    return "# Journal\n\nConditions: trend\n\n## Trades\n\n" + h + "".join("| " + " | ".join(map(str, r)) + " |\n" for r in rows)


def traded(*rows, **how):
    home, kit = new_kit()
    put(kit / f"journal/{D}.md", journal(rows, **how))
    return home, kit


def kept(kit):
    p = kit / "journal/opens.json"
    return [(r["close"], r["open"]) for r in json.loads(read(p))["days"].get(D, [])] if p.exists() else []


def opens(home, *words):
    return run(home, "kit-tradeinsights", "opens", *words, **T)


def placed(home, f, *more):
    rc, out, err = opens(home, "from", str(f), "--json", *more)
    return [(r["close"], r["contract"], r["open"]) for r in json.loads(out)["placed"]]


TWO = (("11:00", "SPXW 6000C", 1, "+$10"), ("12:00", "SPXW 6010C", 1, "+$10"))
home, kit = traded(*TWO)
SECOND = """
import kit_tradeopens as ko
real, other = ko.save, []
def save(j, d):
    if not other:
        other.append(subprocess.Popen([sys.executable, os.environ["TOOL"], "opens", "set", "2026-12-22", "12:00", "11:30"], stdout=subprocess.DEVNULL))
        try: other[0].wait(1.0)
        except subprocess.TimeoutExpired: pass
    real(j, d)
ko.save = save
"""
rc, out, err = inject(home, "kit-tradeinsights", SECOND, "opens", "set", D, "11:00", "10:30")
for _ in range(100):                                      # the other command has the ledger's turn now, and ends by itself
    if len(kept(kit)) == 2:
        break
    time.sleep(0.1)
check(rc == 0 and kept(kit) == [("11:00", "10:30"), ("12:00", "11:30")], "R02: a time set while another is being saved waits its turn, and both are kept", (rc, out, err, kept(kit)))

home, kit = traded(("11:00", "SPXW 6000C", 1, "+$10"), ("13:20", "SPXW 6010C", 1, "+$10"))
opens(home, "set", D, "11:00", "10:15")
for words in (("set", D, "11:00", "09:75"), ("set", D, "10:60", "09:30"), ("drop", D, "10:60"), ("set", D, "13:20", "13:05 am"), ("set", D, "13:20", "25:00")):
    rc, out, err = opens(home, *words)
    check(rc == 1 and "isn't a time of day" in err and kept(kit) == [("11:00", "10:15")], f"R26: {' '.join(words)} is refused, and nothing changes", (rc, out, err, kept(kit)))
rc, out, err = opens(home, "set", D, "1:20 pm", "1:05 pm")
check(rc == 0 and "closed at 13:20 opened at 13:05" in out and kept(kit)[1] == ("13:20", "13:05"), "a time with am or pm is read as it's meant", (rc, out, err))
rc, out, err = opens(home, "set", D, "1:20", "pm", "1:06", "PM")
check(rc == 0 and kept(kit)[1] == ("13:20", "13:06"), "and with the pm typed apart from it", (rc, out, err))
check([ko.minutes(x) for x in ("9:05", "09:05:30", "12:10 am", "12:10 p.m.", "1:05PM", "0:30", "09:60", "24:00", "0:10 pm", "9", "")] == [545, 545, 10, 730, 785, 30, None, None, None, None, None], "the one reader of a time of day")
check(ko.eastern("1:05 pm", DAY) == (DAY, 785, False) and ko.eastern("10:75", DAY) is None, "a record's times go through it")
home, kit = traded(("9:45 am", "1:20 PM", "SPXW 6000C", 1, "+$10"), ("", "2:05:30 pm", "SPXW 6010C", 1, "+$10"), ("", "10:60", "SPXW 6020C", 1, "+$10"), opens=True)
rc, out, err = opens(home, "set", D, "14:05", "2:00 pm")
check(rc == 0 and kept(kit) == [("14:05", "14:00")] and "2 of 2 trades have an open time (1 from the journal's own" in opens(home)[1], "and so do the journal's own", (rc, out, err, opens(home)[1]))

CSV = "Time,Position Effect,Symbol,Quantity\n"
home, kit = traded(("11:00", "SPXW 6000C", 1, "+$10"))
one = put(home / "one.csv", CSV + "2026-12-22T15:30:00Z,open,SPXW 6000C,1\n")
bad = put(kit / "journal/opens.json", '{"days": {"2026')
rc, out, err = opens(home, "from", str(one), "--json", "--write")
check(rc == 1 and json.loads(out)["written"] is False and "can't be read" in err and read(bad) == '{"days": {"2026', "R25: an import that couldn't be saved says it wasn't written", (rc, out, err))
bad.unlink()
NOSAVE = """
import kit_ledger
def full(*a, **k): raise OSError(28, "No space left on device")
kit_ledger.write_text = full
"""
rc, out, err = inject(home, "kit-tradeinsights", NOSAVE, "opens", "from", str(one), "--json", "--write")
check(rc == 1 and json.loads(out)["written"] is False and "No space left" in err and "Traceback" not in err and kept(kit) == [], "R25: the same when the disk is full", (rc, out, err))
rc, out, err = opens(home, "from", str(one), "--json", "--write")
check(rc == 0 and json.loads(out)["written"] is True and kept(kit) == [("11:00", "10:30")], "R25: and it says so when it was", (rc, out, err))

GOOD = {"close": "11:00", "contract": "SPXW 6000C", "open": "10:15", "from": "you"}
for label, days, names in (("a null in another day", {"2026-12-21": [None, GOOD]}, "row 1 under 2026-12-21"), ("a null in the same day", {D: [GOOD, None]}, f"row 2 under {D}"), ("text for a row", {D: ["11:00 opened 10:15"]}, f"row 1 under {D}"),
                           ("a time that isn't one", {D: [dict(GOOD, open="10:75")]}, f"row 1 under {D}")):
    home, kit = traded(("11:00", "SPXW 6000C", 1, "+$10"))
    led = put(kit / "journal/opens.json", {"days": days})
    was = led.read_bytes()
    for words in (("set", D, "11:00", "10:30"), ("drop", D), ("from", str(one), "--write")):
        rc, out, err = opens(home, *words)
        check(rc == 1 and names in err and "Traceback" not in err and led.read_bytes() == was, f"X08: with {label}, opens {words[0]} names the row and changes nothing", (rc, out, err))
    check(opens(home)[0] == 0, f"X08: with {label}, a reader still answers", opens(home))

THREE = CSV + "2026-12-22T14:31:00Z,open,SPXW 6000C,1\n2026-12-22T14:32:00Z,open,SPXW 6000C,1\n2026-12-22T16:52:00Z,open,SPXW 6000C,1\n"
home, kit = traded(("09:31", "10:00", "SPXW 6000C", 2, "+$10"), ("", "12:30", "SPXW 6000C", 1, "+$10"), opens=True)
got = placed(home, put(home / "o.csv", THREE))
check(got == [("12:30", "SPXW 6000C", "11:52")], "X33: a trade of two keeps both its fills, a minute apart, and the next trade gets its own", got)
home, kit = traded(("10:00", "SPXW 6000C", 2, "+$10"))
f = put(home / "o.csv", THREE)
rc, out, err = opens(home, "from", str(f), "--write")
check(rc == 0 and "1 opening fill no trade in the journals took (the first: 22-Dec-2026 11:52 SPX 6000C)" in out, "an opening fill no trade took is said", (out, err))
put(kit / f"journal/{D}.md", journal([("10:00", "SPXW 6000C", 2, "+$10"), ("12:30", "SPXW 6000C", 1, "+$10")]))
got = placed(home, f)
check(got == [("12:30", "SPXW 6000C", "11:52")], "X33: imported a second time, with a trade added since, it's the same", got)

# which contract a time belongs to
SPYXSP = CSV + "2026-12-22T14:40:00Z,open,SPY 600C,1\n2026-12-22T15:30:00Z,open,XSP 600C,1\n"
home, kit = traded(("11:00", "XSP 600C", 1, "+$10"), ("11:30", "SPY 600C", 1, "+$10"))
f = put(home / "o.csv", SPYXSP)
check(placed(home, f, "--write") == [("11:00", "XSP 600C", "10:30"), ("11:30", "SPY 600C", "09:40")], "X32: SPY and XSP at one strike each get their own time", read(kit / "journal/opens.json"))
legs = lambda sym, at, exp: {"state": "filled", "chain_symbol": sym, "legs": [{"position_effect": "open", "strike_price": "600.0000", "option_type": "call", "expiration_date": exp, "executions": [{"timestamp": f"2026-12-22T{at}:00Z", "quantity": "1"}]}]}  # noqa: E731
j = put(home / "o.json", {"results": [legs("SPY", "14:40", D), legs("XSP", "15:30", D)]})
home2, kit2 = traded(("11:00", "XSP 600C", 1, "+$10"), ("11:30", "SPY 600C", 1, "+$10"))
check(placed(home2, j) == [("11:00", "XSP 600C", "10:30"), ("11:30", "SPY 600C", "09:40")], "X32: from the broker's JSON too, where the symbol is the order's own", placed(home2, j))
home2, kit2 = traded(("11:00", "600C", 1, "+$10"))
rc, out, err = opens(home2, "from", str(j), "--write")
check(rc == 0 and "under more than one symbol or date (SPY 12/22, XSP 12/22)" in out and kept(kit2) == [], "a row that doesn't say which of the two it is gets no time, and Kit says why", (out, err, kept(kit2)))
j = put(home / "o2.json", {"results": [legs("SPXW", "14:40", "2026-12-23"), legs("SPXW", "15:30", D)]})
home2, kit2 = traded(("11:00", "SPX 12/22 600C", 1, "+$10"), ("11:30", "SPX 23-Dec-2026 600C", 1, "+$10"))
check(placed(home2, j) == [("11:00", "SPX 12/22 600C", "10:30"), ("11:30", "SPX 23-Dec-2026 600C", "09:40")], "X32: the next day's contract keeps its own time, and SPXW is SPX", placed(home2, j))


def attached(contract_kept, contract_now):
    _home, kit = new_kit()
    put(kit / "journal/opens.json", {"days": {D: [dict(GOOD, contract=contract_kept)]}})
    days = [{"date": DAY, "trades": [{"close": 660, "contract": contract_now, "open": None}]}]
    ko.attach(kit / "journal", days)
    return days[0]["trades"][0]["open"]


check([attached(a, b) for a, b in (("SPXW 12/23 6000C", "SPXW 12/24 6000C"), ("SPY 600C", "XSP 600C"), ("SPXW 12/23 6000C", "SPX 12/23/26 6000 C"), ("SPXW 6000C", "SPXW 12/22 6000C"), ("", "XSP 600C"), ("SPY 600C", ""))] == [None, None, 615, 615, 615, 615],
      "X32: a kept time isn't given to another day's contract, or another symbol's; what one of them doesn't say isn't held against it")
check([ko.symbol(x) for x in ("BUY 1 SPXW 6000C", "xsp 600 call", "SPX 22 DEC 26 6000 PUT", "6000C", "a trade", "ATM CALL")] == ["SPX", "XSP", "SPX", "", "", ""], "the symbol a contract names")
check([ko.expiry(x) for x in ("SPXW 12/23 6000C", "SPY 1/2/27 600P", "XSP 2027-01-02 600P", "SPX 2-Jan-2027 6000C", "SPX Jan 2, 2027 6000C", "SPX 13/40 6000C", "SPXW 6000C")]
      == [(0, 12, 23), (2027, 1, 2), (2027, 1, 2), (2027, 1, 2), (2027, 1, 2), None, None], "the date a contract names")

# two of one contract that closed together
A, B = ("11:00", "SPXW 6000C", 1, "+$10"), ("11:00", "SPXW 6000C", 2, "+$20")
PAIR = CSV + "2026-12-22T14:31:00Z,open,SPXW 6000C,1\n2026-12-22T15:33:00Z,open,SPXW 6000C,2\n"


def by_size(home, kit, rows):
    put(kit / f"journal/{D}.md", journal(rows))
    code = "import importlib.machinery as m, importlib.util as u, json, os, sys, datetime as dt\nsys.path.insert(0, os.environ['SHARED'])\nl = m.SourceFileLoader('ti', os.environ['TOOL'])\nx = u.module_from_spec(u.spec_from_loader('ti', l))\nsys.modules['ti'] = x\nl.exec_module(x)\nd = dt.date(2026, 12, 22)\nprint(json.dumps(sorted([t['qty'], t['open']] for t in x.read_days(d, d)[0]['trades'])))"
    e = dict(os.environ, HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(kit), SHARED=str(SHARED), TOOL=str(BIN / "kit-tradeinsights"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8", env=e, timeout=60)
    return json.loads(r.stdout) if r.returncode == 0 else r.stderr


for rows in ([A, B], [B, A]):
    home, kit = traded(*rows)
    opens(home, "from", str(put(home / "o.csv", PAIR)), "--write")
    got = [by_size(home, kit, r) for r in ([A, B], [B, A])]
    check(got == [[[1, 571], [2, 633]]] * 2, "X34: each keeps its own time whichever row is first, at the import and after", got)
got = by_size(home, kit, [("11:00", "SPXW 6000C", 1, "+$12"), B])
check(got == [[1, 571], [2, 633]], "X34: a result corrected in the journal doesn't lose the trade its time", got)
got = by_size(home, kit, [("11:00", "SPXW 6000C", 3, "+$12"), ("11:00", "SPXW 6000C", 4, "+$20")])
check(got == [[3, None], [4, None]], "X34: when nothing says which is which, neither gets one", got)
C = ("11:00", "SPXW 6000C", 5, "+$50")
put(kit / f"journal/{D}.md", journal([C, A, B]))
opens(home, "from", str(put(home / "o3.csv", PAIR + "2026-12-22T15:50:00Z,open,SPXW 6000C,5\n")), "--write")
got = by_size(home, kit, [C, A, B])
check(got == [[1, 571], [2, 633], [5, 650]], "a third one, written above them later, takes nobody's place", (got, read(kit / "journal/opens.json")))
old = {"days": {D: [dict(GOOD), dict(GOOD, open="10:40", nth=1)]}}
put(kit / "journal/opens.json", old)
check(by_size(home, kit, [A, B]) == [[1, 615], [2, 640]], "a ledger from 1.9.13, with no marks, reads as it did", by_size(home, kit, [A, B]))

# the list you looked at is what's kept
home, kit = traded(("11:00", "SPXW 6000C", 1, "+$10"))
rc, out, err = opens(home, "from", str(one))
plan = out.rsplit("--plan ", 1)[-1].split()[0]
put(kit / f"journal/{D}.md", journal([("11:05", "SPXW 6000C", 1, "+$10")]))
rc, out, err = opens(home, "from", str(one), "--write", "--plan", plan)
check(rc == 1 and "isn't what plan" in err and kept(kit) == [], "--plan: a list that has changed since it was looked at isn't kept", (rc, out, err))
put(kit / f"journal/{D}.md", journal([("11:00", "SPXW 6000C", 1, "+$10")]))
rc, out, err = opens(home, "from", str(one), "--write", "--plan", plan)
check(rc == 0 and kept(kit) == [("11:00", "10:30")], "--plan: and the one that hasn't is", (rc, out, err))

# ---------------------------------------------------------------- 236: months with no journal to check
print("months with no journal to check")
home, kit = new_kit()
ONE = [("11:00", "SPXW 6000C", 1, "+$10")]
for d in ("2026-12-01", "2026-12-03"):
    put(kit / f"journal/{d}.md", journal(ONE))
second = kit / "journal/2026-12-02.md"


def missing(*words):
    return run(home, "kit-tradeinsights", "missing", *words, today="2026-12-30")


SPAN = ("--from", "2026-12-01", "--to", "2026-12-03")


def folder():
    second.mkdir()


def link():
    try:
        second.symlink_to(kit / "nowhere.md")
        return True
    except OSError:                                       # Windows, without the right to make one
        return False


for label, make, words in (("no bytes", lambda: put(second, ""), "the file is there and empty; "), ("only blank lines", lambda: put(second, " \n\n"), "the file is there and empty; "), ("a folder", folder, "a folder has the journal's name; "),
                           ("a link to nothing", link, "a link to a file that isn't there; ")):
    if make() is False:
        continue
    rc, out, err = missing(*SPAN)
    check(rc == 1 and "02-Dec-2026" in out and words in out and "1 weekday with no journal, beside 2 journals" in out, f"R27: a journal that's {label} isn't a day accounted for", (rc, out, err))
    if second.is_dir() and not second.is_symlink():
        second.rmdir()
    else:
        second.unlink()
put(second, journal(ONE))
rc, out, err = missing(*SPAN)
check(rc == 0 and "Every market day has its journal." in out, "R27: and with a real one there, every day has its journal", (rc, out, err))
for words, why in ((("--month", "2026-11"), "your first journal is 01-Dec-2026, after that"), (("--month", "2027-03"), "those days aren't over yet"), (("--from", "2026-12-05", "--to", "2026-12-06"), "there's no weekday in it")):
    rc, out, err = missing(*words)
    check(rc == 0 and "No market day to check: " + why in out and "Every market day" not in out, f"R47: {' '.join(words)} has no day to check, and says so", (rc, out, err))
    check(why in json.loads(missing(*words, "--json")[1])["nothing_to_check"], "R47: in --json too")

# ---------------------------------------------------------------- 219, 170: promises edited outside Kit
print("promises edited outside Kit")
import kit_commitments as kc  # noqa: E402

ROW = "| C1 | proposed | Send the draft | client | no date | mail | 01-Dec-2026 |"
TWO_ROWS = kc.HEADER + ROW + "\n| C2 | proposed | Call the printer | vendor | no date | mail | 02-Dec-2026 |\n"


def promises(text):
    home, kit = new_kit()
    p = kit / "briefs/pending-commitments.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return home, kit, p


# an editor saves the table after Kit has read it and before Kit saves
EDITOR = """
import kit_commitments as kc
table = kc.pending_path()
new = "| C7 | proposed | Typed in an editor | self | no date | me | 03-Dec-2026 |\\n"
line, once = kc._line if hasattr(kc, "_line") else sys.modules["kit_promisestore"]._line, []
def typed(r):
    if not once:
        once.append(1)
        table.write_bytes(table.read_bytes() + new.encode())
    return line(r)
for m in (kc, sys.modules.get("kit_promisestore")):
    if m and hasattr(m, "_line"): m._line = typed
"""
for words in (("mark", "C1", "confirmed"), ("due", "C1", "2026-12-24"), ("scan", "--file", "MAIL")):
    home, kit, p = promises(TWO_ROWS)
    mail = put(home / "m.txt", "I'll send the quarterly figures by Friday.\n")
    rc, out, err = inject(home, "kit-commitments", EDITOR, *(str(mail) if w == "MAIL" else w for w in words), today="2026-12-22")
    now, log = read(p), kit / ".install/commitments/log.jsonl"
    check(rc == 1 and "changed by another program" in err and "Run this again" in err and "Traceback" not in err, f"R03: {words[0]}: Kit sees that an editor saved the table meanwhile, and says to try again", (rc, out, err))
    check("Typed in an editor" in now and ROW in now and "quarterly" not in now and (not log.exists() or not read(log)), f"R03: {words[0]}: what was typed is still there, and nothing else changed or was logged", now)
    rc, out, err = run(home, "kit-commitments", *(str(mail) if w == "MAIL" else w for w in words), today="2026-12-22")
    check(rc == 0 and "Typed in an editor" in read(p) and ROW not in read(p) if words[0] != "scan" else "| C8 | proposed |" in read(p), f"R03: {words[0]}: and the second try goes through", (rc, out, err, read(p)))

home, kit, p = promises("\ufeff" + (TWO_ROWS + "A note of mine\n").replace("\n", "\r\n"))
was = p.read_bytes()
rc, out, err = run(home, "kit-commitments", "due", "C2", "2026-12-24", today="2026-12-22")
check(rc == 0 and p.read_bytes() == was.replace(b"| vendor | no date |", b"| vendor | 24-Dec-2026 |"), "X04: a table saved on Windows keeps its line ends, its mark at the start and its last note", (rc, err, p.read_bytes()[-200:]))
mail = put(home / "m.txt", "I'll send the quarterly figures by Friday.\n")
run(home, "kit-commitments", "scan", "--file", str(mail), today="2026-12-22")
raw = p.read_bytes()
check(b"| C3 | proposed |" in raw and raw.count(b"\n") == raw.count(b"\r\n"), "a promise added to it ends its line the same way", raw[-200:])

home, kit, p = promises(TWO_ROWS + "| C1 | proposed | A row with a | bar in it | self | no date | mail | 01-Dec-2026 |\n|C9|proposed|cut sho\n")
was = p.read_bytes()
for cid, why in (("C1", "2 times"), ("C9", "can't be read")):
    rc, out, err = run(home, "kit-commitments", "mark", cid, "dropped", today="2026-12-22")
    check(rc == 1 and why in err and p.read_bytes() == was, f"X04: {cid}, there twice or damaged, is refused, and the file stays as it was", (rc, out, err))
run(home, "kit-commitments", "scan", "--file", str(put(home / "m.txt", "I'll send the quarterly figures by Friday.\n")), today="2026-12-22")
check(p.read_bytes().startswith(was) and "| C10 | proposed |" in read(p), "a damaged row's number isn't given to a new promise, and the row stays byte for byte", read(p))
home, kit, p = promises(TWO_ROWS.encode() + b"caf\xe9 note\n")
was = p.read_bytes()
for words in (("mark", "C1", "dropped"), ("list",)):
    rc, out, err = run(home, "kit-commitments", *words, today="2026-12-22")
    check(rc == 1 and "isn't UTF-8" in err and "Traceback" not in err and p.read_bytes() == was, f"X04: a table that isn't UTF-8 stops {words[0]} in one line, and is kept", (rc, out, err))

# the log: private from the start, and never behind the table
home, kit, p = promises(TWO_ROWS)
MODES = """
import json, pathlib
real, seen = os.open, []
def spy(path, flags, mode=0o777, *a, **k):
    if str(path).endswith("log.jsonl"): seen.append(mode)
    return real(path, flags, mode, *a, **k)
os.open = spy
import atexit
atexit.register(lambda: pathlib.Path(os.environ["HOME"], "modes.json").write_text(json.dumps(seen)))
"""
rc, out, err = inject(home, "kit-commitments", MODES, "mark", "C1", "confirmed", today="2026-12-22")
check(rc == 0 and json.loads(read(home / "modes.json")) == [0o600], "X16: the log is made readable only by you, not made and then closed", (rc, err, read(home / "modes.json")))
FULL = """
import kit_commitments as kc
def full(log, raw):
    log.write(raw[:9])
    raise OSError(28, "No space left on device")
sys.modules["kit_promisestore"]._append = full
"""
was, log = p.read_bytes(), kit / ".install/commitments/log.jsonl"
said = log.read_bytes()
rc, out, err = inject(home, "kit-commitments", FULL, "mark", "C2", "dropped", today="2026-12-22")
check(rc == 1 and "put back as it was" in err and p.read_bytes() == was and log.read_bytes() == said, "X16: a disk that fills while the decision is logged leaves the table and the log as they were", (rc, err, log.read_bytes()))
rc, out, err = run(home, "kit-commitments", "scan", "--file", str(home / "gone.txt"), today="2026-12-22")
check(rc == 1 and "Traceback" not in err and "gone.txt" in err, "a file that isn't there is one line, not a traceback", (rc, err))

done("test_1110_ledgers")
