#!/usr/bin/env python3
"""Kit 1.9.9, the trading reviews: when each trade opened, from the broker's own record; two rules at once; both sides of what a rule
would have stopped; the rules you wrote beside the ones the journal keeps; and the day your own rules sit out. Made-up journals and a
made-up broker's record in a throwaway Kit. Reviews only: nothing here places an order, and nothing reaches a broker.

Run: python3 tests/test_trades_199.py
"""
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401
import kit_tradeopens as opens  # noqa: E402
import kit_traderule as tr  # noqa: E402
import kit_tradewritten as tw  # noqa: E402


def journal(rows, with_open=True, lines=(), conditions="trend, gap up"):
    head = "| Open | Close | Contract | Qty | P&L |\n|---|---|---|---|---|\n" if with_open else "| Close | Contract | Qty | P&L |\n|---|---|---|---|\n"
    body = "".join((f"| {o} | {c} | {k} | {q} | {p} |\n" if with_open else f"| {c} | {k} | {q} | {p} |\n") for o, c, k, q, p in rows)
    rules = ("\n## Discipline\n\n" + "".join(f"- **{k}**: {v}\n" for k, v in lines)) if lines else ""
    return f"# Journal\n\nConditions: {conditions}\n\n## Trades\n\n{head}{body}{rules}\n## Scalper bot\n\n- **Bot rule**: kept\n"


# ---------- 27: an open time for every trade ----------
print("when each trade opened, from the broker's own record")
home, kit = new_kit()
ROWS = [("", "09:52", "SPXW 6000C", 1, "+$120"), ("", "10:42", "SPXW 6000C", 2, "-$200"), ("", "12:51", "SPXW 5990P", 1, "+$80"), ("", "13:20", "SPXW 6010C", 1, "-$150")]
put(kit / "journal/2026-11-30.md", journal(ROWS, with_open=False))
put(kit / "journal/2026-12-01.md", journal([("09:45", "09:52", "SPXW 6000C", 1, "+$120"), ("10:30", "10:42", "SPXW 6000C", 2, "-$200"), ("", "12:51", "SPXW 5990P", 1, "+$80"), ("13:05", "13:20", "SPXW 6010C", 1, "-$150")]))
rc, out, err = run(home, "kit-tradeinsights", "opens", today="2026-12-02")
check(rc == 0 and "3 of 8 trades have an open time (3 from the journal's own Open column, 0 from the broker's record, 0 set by you)." in out and "  2026-11    4 trades    0 with an open time    4 without" in out
      and "5 without: a rule about entries can't judge those." in out and "Kit reads what you saved, and places no orders." in out, "kit-tradeinsights opens says where the journals stand, by month", out + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "no new trade after 12:30", today="2026-12-02")
check(rc == 0 and "It can't judge            3" in out and "no open time in the journal (3)" in out and "It would have stopped     1" in out,
      "without open times a rule about entries can't judge the trades that closed after its time and have none", out + err)
record = put(kit / "orders.csv", "Time,Side,Position Effect,Symbol,Quantity,Price\n2026-11-30T14:41:07Z,buy,open,SPXW 6000C,1,2.10\n2026-11-30T14:52:30Z,sell,close,SPXW 6000C,1,3.30\n"
             "2026-11-30T15:31:00Z,buy,open,SPXW 6000C,2,2.00\n2026-11-30T15:42:10Z,sell,close,SPXW 6000C,2,1.00\n2026-11-30T17:40:00Z,buy,open,SPXW 5990P,1,1.5\n2026-11-30T17:51:00Z,sell,close,SPXW 5990P,1,2.3\n"
             "2026-12-01T17:44:00Z,buy,open,SPXW 5990P,1,1.5\nnot a row,,,,,\n")
before = {p.name: p.read_bytes() for p in (kit / "journal").glob("*.md")}
rc, out, err = run(home, "kit-tradeinsights", "opens", "from", str(record), today="2026-12-02")
check(rc == 0 and "orders.csv: 4 opening fills on 2 days, 30-Nov-2026 to 01-Dec-2026 (1 rows it couldn't read)." in out and "It gives an open time to 4 of the 5 journal trades that had none." in out
      and "30-Nov-2026  closed 09:52, opened 09:41  SPXW 6000C" in out and "30-Nov-2026  closed 10:42, opened 10:31  SPXW 6000C" in out and "01-Dec-2026  closed 12:51, opened 12:44  SPXW 5990P" in out
      and "1 it can't place: the record has no opening fill of the 6010C before 13:20 that an earlier trade didn't take" in out and "Nothing was kept." in out and not (kit / "journal/opens.json").exists(),
      "the broker's record gives each trade the opening fill of its contract before its close, in New York's time; one it can't place is said with why; nothing is kept without --write", out + err)
rc, out, err = run(home, "kit-tradeinsights", "opens", "from", str(record), "--write", today="2026-12-02")
led = json.loads((kit / "journal/opens.json").read_text()) if (kit / "journal/opens.json").exists() else {}
check(rc == 0 and "Kept 4 open times in journal/opens.json." in out and [r["open"] for r in led["days"]["2026-11-30"]] == ["09:41", "10:31", "12:40"] and led["days"]["2026-12-01"][0]["from"] == "orders.csv"
      and {p.name: p.read_bytes() for p in (kit / "journal").glob("*.md")} == before, "--write keeps them beside the journals, with where each came from, and no journal is changed", (out + err, led))
rc, out, err = run(home, "kit-tradeinsights", "opens", today="2026-12-02")
check("7 of 8 trades have an open time (3 from the journal's own Open column, 4 from the broker's record, 0 set by you)." in out, "and the journals stand better for it", out)
rc, out, err = run(home, "kit-tradeinsights", "rule", "no new trade after 12:30", today="2026-12-02")
check(rc == 0 and "It would have stopped     3" in out and "It can't judge            1" in out, "the rule about entries can judge them now: three it would have stopped, and only the one still without an open time left over", out + err)
rc, out, err = run(home, "kit-tradeinsights", "opens", "set", "2026-11-30", "13:20", "13:02", today="2026-12-02")
rc2, out2, err2 = run(home, "kit-tradeinsights", "opens", today="2026-12-02")
check(rc == 0 and "the trade that closed at 13:20 opened at 13:02" in out and "8 of 8 trades have an open time" in out2 and "1 set by you" in out2 and "Every trade has one" in out2, "one can be set by hand, and is counted as yours", out + err + out2)
rc, out, err = run(home, "kit-tradeinsights", "opens", "set", "2026-11-30", "13:20", "13:40", today="2026-12-02")
rc2, out2, err2 = run(home, "kit-tradeinsights", "opens", "set", "2026-11-30", "11:11", "11:00", today="2026-12-02")
check(rc != 0 and "is after it closed" in err and rc2 != 0 and "has no trade that closed at 11:11" in err2, "an open after its close, or for a trade that isn't in the journal, is refused", err + err2)
rc, out, err = run(home, "kit-tradeinsights", "opens", "drop", "2026-11-30", "13:20", today="2026-12-02")
check(rc == 0 and "1 open time taken back out" in out and "7 of 8" in run(home, "kit-tradeinsights", "opens", today="2026-12-02")[1], "and taken back out", out + err)
rc, out, err = run(home, "kit-tradeinsights", "opens", "from", str(kit / "journal/2026-12-01.md"), today="2026-12-02")
rc2, out2, err2 = run(home, "kit-tradeinsights", "opens", "from", str(kit / "no-such.csv"), today="2026-12-02")
check(rc != 0 and "has no opening fill Kit can read" in err and rc2 != 0 and "no file" in err2, "a file that isn't the broker's record is said in a sentence", err + err2)
# the broker's own JSON, and a table of round trips
home, kit = new_kit()
put(kit / "journal/2026-07-06.md", journal([("", "09:52", "SPXW 6000C", 1, "+$120"), ("", "10:42", "SPXW 6000C", 2, "-$200"), ("", "11:15", "SPX 07/06 5990 P", 1, "+$50")], with_open=False))
orders = put(kit / "orders.json", {"results": [
    {"state": "filled", "chain_symbol": "SPXW", "legs": [{"position_effect": "open", "side": "buy", "strike_price": "6000.0000", "option_type": "call", "executions": [{"timestamp": "2026-07-06T13:41:07.123456789Z", "quantity": "1"}]}]},
    {"state": "filled", "chain_symbol": "SPXW", "legs": [{"position_effect": "close", "side": "sell", "strike_price": "6000.0000", "option_type": "call", "executions": [{"timestamp": "2026-07-06T13:52:00Z", "quantity": "1"}]}]},
    {"state": "filled", "chain_symbol": "SPXW", "legs": [{"position_effect": "open", "side": "buy", "strike_price": "6000.0000", "option_type": "call", "executions": [{"timestamp": "2026-07-06T14:20:00Z", "quantity": "1"}, {"timestamp": "2026-07-06T14:21:30Z", "quantity": "1"}]}]},
    {"state": "cancelled", "chain_symbol": "SPXW", "legs": [{"position_effect": "open", "side": "buy", "strike_price": "6000.0000", "option_type": "call", "executions": []}]},
    {"state": "filled", "chain_symbol": "SPXW", "legs": [{"position_effect": "open", "side": "buy", "strike_price": "5990.0000", "option_type": "put", "executions": [{"timestamp": "2026-07-06T15:05:00Z", "quantity": "1"}]}]}]})
rc, out, err = run(home, "kit-tradeinsights", "opens", "from", str(orders), "--json", today="2026-07-07")
doc = json.loads(out) if rc == 0 else {}
check([(r["close"], r["open"]) for r in doc.get("placed", [])] == [("09:52", "09:41"), ("10:42", "10:20"), ("11:15", "11:05")] and doc["fills"] == 3 and not doc["not_placed"],
      "the broker's own JSON of orders is read: each leg's first fill, in summer's New York time, a cancelled order left out, and a strike written two ways matched", out[:600] + err)
trips = put(kit / "trips.csv", "Date,Contract,Opened,Closed,P&L\n2026-07-06,SPXW 6000C,9:40,9:52,120\n2026-07-06,SPXW 6000C,10:19,10:42,-200\n")
rc, out, err = run(home, "kit-tradeinsights", "opens", "from", str(trips), today="2026-07-07")
check(rc == 0 and "trips.csv: 2 round trips on 1 day" in out and "closed 09:52, opened 09:40" in out and "closed 10:42, opened 10:19" in out and "2 times had no time zone, and were taken as Eastern already." in out
      and "the record has no opening fill of the 5990P" in out, "a table of round trips with its own Opened and Closed columns is read too, and a time with no zone is said to be taken as Eastern", out + err)
check(opens.eastern("2026-01-15T15:31:00Z")[:2] == (dt.date(2026, 1, 15), 10 * 60 + 31) and opens.eastern("2026-07-15T15:31:00Z")[:2] == (dt.date(2026, 7, 15), 11 * 60 + 31)
      and opens.eastern("2026-03-08T06:59:00Z")[1] == 1 * 60 + 59 and opens.eastern("2026-03-08T07:00:00Z")[1] == 3 * 60 and opens.eastern("2026-11-01T05:59:00Z")[1] == 1 * 60 + 59 and opens.eastern("2026-11-01T06:00:00Z")[1] == 1 * 60
      and opens.eastern("2026-07-15 10:31:00")[1:] == (10 * 60 + 31, False) and opens.eastern("2026-07-15T10:31:00-04:00")[1:] == (10 * 60 + 31, True) and opens.eastern("2026-07-15") is None,
      "eastern(): winter and summer, the hour the clocks change in March and November, a time with no zone left as it is, and a bare date no time at all")
check(opens.contract("SPXW 6000C") == ("6000", "C") and opens.contract("SPX 12/01 5990 P") == ("5990", "P") and opens.contract("", "6000.0000", "call") == ("6000", "C") and opens.contract("SPX 6000 put") == ("6000", "P")
      and opens.contract("a trade") == ("", ""), "contract(): a strike and call or put, however it's written")
prompt = (SHARED / "morning/prompt-journal.md").read_text(encoding="utf-8")
check("Open column" in prompt and "never estimate one" in prompt and "broker's own record" in prompt, "the journal run asks for the Open column from the broker's record, and never an estimate")

# ---------- 28 and 29: two rules at once, and both sides of what a rule would have stopped ----------
print("two rules at once, and both sides of what a rule would have stopped")
home, kit = new_kit()
put(kit / "journal/2026-11-30.md", journal([("09:45", "09:52", "SPXW 6000C", 1, "-$100"), ("10:00", "10:10", "SPXW 6000C", 1, "-$120"), ("10:20", "10:42", "SPXW 6000C", 2, "+$400"), ("12:40", "12:51", "SPXW 5990P", 1, "+$80"),
                                             ("13:05", "13:20", "SPXW 6010C", 1, "-$150")]))
put(kit / "journal/2026-12-01.md", journal([("09:40", "09:50", "SPXW 6000C", 1, "+$200"), ("12:35", "12:45", "SPXW 6000P", 1, "-$90"), ("12:50", "12:58", "SPXW 6000P", 1, "-$60"), ("13:01", "13:10", "SPXW 6000P", 1, "+$300")]))
put(kit / "journal/rules.md", "# My rules\n\n- No new trade after 12:30\n- Stop after 2 losses in a row\n- At most 1 contract\n")
rc, out, err = run(home, "kit-tradeinsights", "rule", "1", today="2026-12-02")
check(rc == 0 and "Both sides of what it would have stopped:" in out and "  Winners    2  +$380   the biggest: Tue 01-Dec-2026 13:10 SPXW 6000P +$300; Mon 30-Nov-2026 12:51 SPXW 5990P +$80" in out
      and "  Losers     3  -$300   the biggest: Mon 30-Nov-2026 13:20 SPXW 6010C -$150" in out and "So it would have kept you out of $300 of losses, and out of $380 of gains." in out,
      "a rule's answer has both sides now: the winners it would have stopped beside the losers, the total and the biggest of each", out + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "1", "--stopped", today="2026-12-02")
check(rc == 0 and "      Tue 01-Dec-2026 12:58 SPXW 6000P -$60" in out and "the biggest:" not in out, "--stopped lists every one", out + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "at most 1 contract", "--json", today="2026-12-02")
doc = json.loads(out) if rc == 0 else {}
check(doc.get("winners", {}).get("n") == 1 and doc["winners"]["total"] == 200.0 and doc["winners"]["rows"][0]["cut"] is True and doc["losers"]["n"] == 0 and "keys" not in doc and "took" not in doc,
      "a rule that makes a winner smaller takes the part it cuts, and that is on the winners' side", out[:500] + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "1", "+", "2", today="2026-12-02")
check(rc == 0 and out.startswith("Two rules at once:\n  1. no new trade after 12:30\n  2. no new trade after 2 losses in a row\n") and "2 days traded, 9 trades, +$460 as you traded them." in out, "rule 1 + 2 runs two together", out + err)
lines = {ln.split("  ")[1].strip(): ln.split() for ln in out.splitlines() if ln.startswith("  The ") or ln.startswith("  Both ")}
check(lines.get("The first alone", [])[-4:] == ["5", "+$380", "-$80", "0"] and lines.get("The second alone", [])[-4:] == ["4", "-$170", "-$630", "0"] and lines.get("Both together", [])[-4:] == ["6", "-$20", "-$480", "0"],
      "each alone and the two together: together, the trade one stops can't be the loss that sets the other off", out)
check("with the second already kept, the first adds +$150 (2 more trades stopped or cut); with the first already kept, the second adds -$400 (1 more trade stopped or cut)." in out
      and "3 trades each would have stopped by itself." in out, "and what each adds to the other, with the trades both would have stopped anyway", out)
check("Both sides of what it would have stopped:" in out and "  Winners    3  +$780" in out and "The days the two change most:" in out and "Mon 30-Nov-2026  3 of 5 stopped or cut  +$110 as traded, -$220 under both (-$330)" in out
      and "never advice, and Kit places no orders." in out, "with both sides for the pair, and the days they change most", out)
rc, out, err = run(home, "kit-tradeinsights", "rule", "2", "+", "at most 1 contract", "--json", today="2026-12-02")
doc = json.loads(out) if rc == 0 else {}
check(doc.get("adds") == {"first": -430.0, "second": 0.0, "first_trades": 3, "second_trades": 0} and doc["together"]["difference"] == -630.0 and doc["both_alone"] == 1,
      "a rule given in words can be the other one, and --json has the same", out[:300] + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "1", "+", today="2026-12-02")
rc2, out2, err2 = run(home, "kit-tradeinsights", "rule", "1", "+", "2", "+", "3", today="2026-12-02")
rc3, out3, err3 = run(home, "kit-tradeinsights", "rule", "1", "+", "buy low", today="2026-12-02")
check(rc != 0 and "two rules, with a + between them" in err and rc2 != 0 and "two rules" in err2 and rc3 != 0 and "Kit can't run 'buy low' as a rule" in err3, "one rule and a +, three rules, or a rule it can't read: each refused in a sentence", err + err2 + err3)
DAY = {"date": dt.date(2026, 12, 1), "trades": [{"close": 590, "open": 580, "contract": "A", "pnl": -50.0, "qty": 2, "side": "call"}, {"close": 610, "open": 600, "contract": "B", "pnl": -40.0, "qty": 1, "side": "call"},
                                                {"close": 640, "open": 630, "contract": "C", "pnl": 300.0, "qty": 1, "side": "call"}, {"close": 700, "open": 690, "contract": "D", "pnl": -70.0, "qty": 1, "side": "call"}]}
size, losses, loss = tr.parse("at most 1 contract"), tr.parse("stop after 2 losses"), tr.parse("stop at -80")
both = tr.together([size, loss], DAY)
check([(r["verdict"], r["under"], r["by"]) for r in both] == [("smaller", -25.0, [0]), ("kept", -40.0, []), ("kept", 300.0, []), ("kept", -70.0, [])] and [r["verdict"] for r in tr.judge(loss, DAY)] == ["kept", "kept", "stopped", "stopped"],
      "together(): a trade one rule makes smaller counts at its smaller size for the other, so a day's loss limit it would have hit alone isn't hit", both)
both = tr.together([tr.parse("no trade before 9:55"), losses], DAY)
check([(r["verdict"], r["by"]) for r in both] == [("stopped", [0]), ("kept", []), ("kept", []), ("kept", [])] and [r["verdict"] for r in tr.judge(losses, DAY)] == ["kept", "kept", "stopped", "stopped"],
      "and a loss one rule would have kept you out of isn't counted toward the other's two", both)
one = tr.run(losses, [DAY])
check(one["winners"]["n"] == 1 and one["winners"]["total"] == 300.0 and one["losers"]["n"] == 1 and one["losers"]["total"] == -70.0 and one["difference"] == -230.0, "run(): the winners and the losers a rule would have stopped, each side's total", one["winners"])

# ---------- 30 and 31: rules written, rules kept; and the day your own rules sit out ----------
print("rules written, rules kept, and the day they sit out")
home, kit = new_kit()
for i, d in enumerate(("2026-11-23", "2026-11-24", "2026-11-25", "2026-11-27", "2026-11-30", "2026-12-01")):
    put(kit / f"journal/{d}.md", journal([("09:45", "09:52", "SPXW 6000C", 1, "+$100")], lines=[("13:00 ET hard stop", "kept" if i != 2 else "broken (a trade at 13:20)"), ("At most 9 round trips", "kept (5)"),
                                                                                              ("Stop at target", "not applicable" if i % 2 else "kept"), ("Tilt", "none detected")]))
rc, out, err = run(home, "kit-tradeinsights", "rule", "tracked", today="2026-12-02")
check(rc == 0 and "0 in journal/rules.md (there's no such file yet), 4 the journal tracks each day" in out and "Tracked, and never written (4)" in out and '  "13:00 ET hard stop": kept 5, broken 1' in out and "Bot rule" not in out,
      "with no rules written, every rule the journal tracks is one you never wrote down (and the bot's own section isn't yours)", out + err)
put(kit / "journal/rules.md", "# My rules\n\n- Flat by 13:00\n- At most 3 round trips a day\n- Wait 10 minutes after a loss\n- Not on Fridays\n- Not on trend days\n- Journal every evening before dinner\n")
rc, out, err = run(home, "kit-tradeinsights", "rule", "tracked", today="2026-12-02")
check(rc == 0 and "Rules written, rules kept: 6 in journal/rules.md, 4 the journal tracks each day (03-Oct-2026 to 02-Dec-2026, 6 journal days with a line on them)." in out and "Written and tracked (3):" in out
      and '  1. Flat by 13:00: tracked as "13:00 ET hard stop", kept 5, broken 1' in out, "a rule you wrote and the journal tracks is shown with how often it was kept", out + err)
check('  2. At most 3 round trips a day: tracked as "At most 9 round trips", kept 6, broken 0. Note: the journal\'s number isn\'t yours (9, and you wrote 3)' in out
      and '  3. Wait 10 minutes after a loss: tracked as "Tilt", kept 6, broken 0. Note: the journal\'s line is its own check for trading on tilt' in out,
      "and where the journal's number isn't the one you wrote, or its line is only the nearest thing to your rule, it says so", out)
check("Written, and never tracked (3): no journal says whether you kept them." in out and "  4. Not on Fridays   (`kit-tradeinsights rule 4` runs it over the trades you made)" in out
      and "  6. Journal every evening before dinner   (not a kind of rule Kit can run either)" in out and 'Tracked, and never written (1): the journal judges each day by a rule that isn\'t in journal/rules.md.\n  "Stop at target": kept 3, broken 0, not judged 3' in out,
      "a rule you wrote that no journal tracks, and one it tracks that you never wrote, are the two lists the item asks for", out)
rc, out, err = run(home, "kit-tradeinsights", "rule", "tracked", "--json", today="2026-12-02")
doc = json.loads(out) if rc == 0 else {}
check([x["n"] for x in doc.get("both", [])] == [1, 2, 3] and [x["n"] for x in doc["written_only"]] == [4, 5, 6] and [e["label"] for e in doc["tracked_only"]] == ["Stop at target"] and doc["rules_file"] is True, "--json has the three lists", out[:300] + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "today", "--brief", today="2026-12-04")
check(rc == 0 and out.strip() == 'By your own written rules, today is one to sit out: "Not on Fridays" (today is a Friday).', "on a Friday, the checklist's one line names the rule that sits it out, and says nothing about what to trade", out + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "today", "--conditions", "Trend, gap up", "--brief", today="2026-12-03")
check(rc == 0 and out.strip() == 'By your own written rules, today is one to sit out: "Not on trend days" (today\'s conditions are trend, gap up).', "given the day's conditions, a rule that turns on them is read too", out + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "today", "--conditions", "range, flat open", "--brief", today="2026-12-03")
rc2, out2, err2 = run(home, "kit-tradeinsights", "rule", "today", "--brief", today="2026-12-05")
check(rc == 0 and out == "" and err == "" and rc2 == 0 and out2 == "", "a day no rule sits out has no line at all, and neither has a weekend", out + err + out2)
run(home, "kit-tradeinsights", "conditions", "2026-12-03", "trend, gap down")
rc, out, err = run(home, "kit-tradeinsights", "rule", "today", today="2026-12-03")
check(rc == 0 and out.startswith("Thursday 03-Dec-2026, conditions: trend, gap down. 2 rules of yours turn on the day:") and "  4. Not on Fridays: today isn't one it sits out" in out
      and "  5. Not on trend days: sits today out (today's conditions are trend, gap down)" in out and "It doesn't say what to trade, and Kit places no orders." in out,
      "asked plainly, it lists each rule that turns on the day, with the conditions kit-tradeinsights conditions noted", out + err)
rc, out, err = run(home, "kit-tradeinsights", "rule", "today", "--on", "2026-12-07")
check(rc == 0 and "Monday 07-Dec-2026, conditions not noted." in out and "  5. Not on trend days: can't be told: today's conditions aren't noted" in out, "a rule that turns on conditions nobody noted can't be told, and it says so", out + err)
check(tw.sits_out(tr.parse("only on Mondays"), dt.date(2026, 12, 8), "")[0] is True and tw.sits_out(tr.parse("only on Mondays"), dt.date(2026, 12, 7), "")[0] is False
      and tw.sits_out(tr.parse("only on range days"), dt.date(2026, 12, 7), "trend")[0] is True and tw.sits_out(tr.parse("only on range days"), dt.date(2026, 12, 7), "range, flat")[0] is False
      and tw.sits_out(tr.parse("flat by 13:00"), dt.date(2026, 12, 7), "trend") == (False, ""), "sits_out(): only-on rules sit every other day out, and a rule that doesn't turn on the day never does")
check(tw.same("Flat by 13:00", tr.parse("flat by 13:00"), "12:30 hard stop") == (True, "the journal's time isn't yours (12:30, and you wrote 13:00)") and tw.same("x", tr.parse("stop at +500"), "Stop at target") == (True, "")
      and tw.same("Journal every evening", None, "Evening journal written")[0] and not tw.same("Journal every evening", None, "Tilt")[0], "same(): by what the rule is, a differing time noted; a rule Kit can't run is matched by its words")
prompt = (SHARED / "morning/prompt-open.md").read_text(encoding="utf-8")
check("kit-tradeinsights rule today --conditions" in prompt and "--brief" in prompt and "isn't a view on what to trade" in prompt, "the open read asks for the line, and is told to add no view to it")
rc, out, err = run(home, "kit-tradeinsights", "--help")
check(rc == 0 and all(w in out for w in ("kit-tradeinsights opens from FILE", "rule N + M", "rule tracked", "rule today", "--stopped")), "the help lists them all")

done("1.9.9 the trading reviews")
