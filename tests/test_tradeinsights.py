#!/usr/bin/env python3
"""Tests for kit-tradeinsights: trades read from the journals' tables of your own trades in the layouts the journal
run has used (Close, Closed, Open and Close, a numbered table, a Unicode minus), tables under the trail guard, the
paper scalper, and the agentic account skipped; the day's fee-inclusive net; the rules as written (bold before or
after the colon, "not assessed"), and the 13:00 rule worked out from close times when the journal is silent; no-trade
days and days the journal couldn't show; the groupings, the after-a-loss check, the leaks, "too few to judge", and
--write. Synthetic journals; nothing personal.

  python3 tests/test_tradeinsights.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-tradeinsights"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-tradeinsights-"))
KIT = TMP / "kit"
J = KIT / "journal"
J.mkdir(parents=True)


def day(date, text):
    (J / f"{date}.md").write_text(text, encoding="utf-8")


# Thu 01-Oct: Close (ET) table; rules bold after the colon; net in the numbers table.
day("2026-10-01", """# Journal · Thu 01-Oct-2026

## Numbers
| Metric | Value | Source |
|---|---|---|
| Fee-inclusive P&L | **-$60.00** | realized_pnl |

## Trades
| Close (ET) | Contract | P&L |
|---|---|---|
| 09:45:10 | SPXW 7700C | -$40.00 |
| 10:05:00 | SPXW 7700C | -$30.00 |
| 13:20:00 | SPXW 7690C | +$20.00 |

## Trail guard (shadow mode)
| Close | Contract | P&L |
|---|---|---|
| 11:00:00 | SPXW 9999P | +$999.00 |

## Discipline and tilt
- 13:00 ET hard stop: **broken.** One trade after 13:00.
- At most 9 round trips: **kept** (3).
- Stop at target: **not applicable.**
- tilt_detector: too few trips to assess.
""")
# Mon 05-Oct: Open and Close columns, a Unicode minus, bold before the colon; net in the headline only.
day("2026-10-05", """# Journal · Mon 05-Oct-2026

**Headline:** Fee-inclusive P&L was **+$140.00** against the target.

## Real trades
| Open | Close | Contract | Gross P&L |
|---|---|---|---|
| 09:35 | 09:41 | SPXW 7650P | +$100.00 |
| 10:00 | 10:50 | SPXW 7655P | −$20.00 |
| 11:00 | 11:04 | SPXW 7660P | +$70.00 |

## Paper bot (scalper, dry run)
| Closed | Contract | P&L |
|---|---|---|
| 10:00 | SPXW 1C | -$500.00 |

## Rules
- **13:00 ET hard stop: kept.**
- **At most 9 round trips: kept** (3).
- **Stop at target: not tested** (target not reached).
- **Tilt:** none detected.
""")
# Thu 08-Oct: a numbered table with "Closed" and a P&L-after-fees row; no rule lines at all.
day("2026-10-08", """# Journal · Thu 08-Oct-2026

| Metric | Value | Source |
|---|---|---|
| P&L after fees | -$85.00 | realized_pnl |

## Your trades
| # | Closed | Contract | Entry | Gross P&L | Cumulative |
|---|---|---|---|---|---|
| 1 | 12:10:00 | SPXW 7700P | $2.00 | -$50.00 | -$50.00 |
| 2 | 14:02:00 | SPXW 7710C | $1.50 | -$30.00 | -$80.00 |

## Agentic account (Robinhood MCP)
| Closed | Symbol | P&L |
|---|---|---|
| 09:31 | MU | -$43.78 |
""")
day("2026-10-06", "# Journal · Tue 06-Oct-2026\n\nNo SPX trades today. Fee-inclusive P&L was $0.00 and there were 0 round trips.\n")
day("2026-10-07", "# Journal · Wed 07-Oct-2026\n\n| Fee-inclusive P&L | not available | realized_pnl failed |\n")
day("2026-09-30", "# Journal · Wed 30-Sep-2026\n\n## Trades\n| Close | Contract | P&L |\n|---|---|---|\n| 10:00 | SPXW 1P | +$5.00 |\n")
(J / "scorecard-2026-10.md").write_text("# Scorecard\n| Close | Contract | P&L |\n|---|---|---|\n| 10:00 | X | +$1.00 |\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-10-31", PYTHONDONTWRITEBYTECODE="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *a], capture_output=True, text=True, env=ENV, timeout=60)
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("--month", "2026-10", "--json")
r = json.loads(out) if rc == 0 else {}
o = r.get("overall", {})
ok(rc == 0 and o.get("trades") == 8, "only your own trades are read: 8, not the trail guard's, the bot's, or the "
   "agentic account's", (o, err))
ok(o.get("pnl") == 20.0 and o.get("wins") == 3, "gross P&L and wins across the layouts (Unicode minus included)", o)
ok(r["trading_days"] == 3 and r["no_trade_days"] == 1 and [u["date"] for u in r["unreadable"]] == ["07-Oct-2026"]
   and "sources failed" in r["unreadable"][0]["why"], "trading days, no-trade days, and days it couldn't read", r)
ok(r["net_fee_inclusive"] == -5.0 and r["net_days_known"] == 3, "fee-inclusive nets from the table, the headline, and "
   "a P&L-after-fees row", (r["net_fee_inclusive"], r["net_days_known"]))
ok(r["journals"] == 5, "September's journal and the scorecard aren't counted", r["journals"])
rules = r["rules"]
ok(rules["13:00 ET hard stop"]["broken"] == ["01-Oct-2026", "08-Oct-2026"] and rules["13:00 ET hard stop"]["kept"] == ["05-Oct-2026"],
   "the 13:00 rule as written, and from close times when the journal is silent (08-Oct)", rules["13:00 ET hard stop"])
ok(rules["stop at target"]["n/a"] == ["01-Oct-2026", "05-Oct-2026"] and rules["stop at target"]["unknown"] == ["08-Oct-2026"],
   "not applicable and not tested, and a day with no rule lines is couldn't tell", rules["stop at target"])
ok(rules["tilt"]["n/a"] == ["01-Oct-2026"] and rules["tilt"]["kept"] == ["05-Oct-2026"], "tilt: too few to assess is "
   "not applicable; none detected is kept", rules["tilt"])
bt = r["by_time"]
ok(bt["09:30-10:30 (first hour)"]["trades"] == 3 and bt["after 13:00"]["trades"] == 2 and bt["after 13:00"]["pnl"] == -10.0,
   "by time of day, by close time", bt)
ok(r["by_weekday"]["Thursday"]["trades"] == 5 and r["by_weekday"]["Thursday"]["pnl"] == -130.0
   and r["by_weekday"]["Monday"]["pnl"] == 150.0, "by weekday", r["by_weekday"])
ok(r["by_side"]["call"]["trades"] == 4 and r["by_side"]["put"]["trades"] == 4, "calls and puts from the contract", r["by_side"])
ok(r["held_known"] == 3 and r["by_hold"]["under 5 min"]["trades"] == 1 and r["by_hold"]["5-15 min"]["trades"] == 1,
   "hold time where the journal has open times", r["by_hold"])
ok(r["first_trade"]["trades"] == 3 and r["after_loss"]["trades"] == 4 and r["after_win"]["trades"] == 1,
   "first trade of the day, after a loss, after a win (each day in close order)", (r["after_loss"], r["after_win"]))
ok(r["without_after_1300"] == 30.0, "what the period would have been without the trades after 13:00")
ok(all(not g["enough"] for g in r["by_side"].values()) and r["by_weekday"]["Thursday"]["enough"],
   "groups under 5 trades are too few to judge", r["by_side"])
ok(any("Thursday" in x for x in r["leaks"]) and not any(x.startswith("calls") for x in r["leaks"]),
   "leaks come only from groups with enough trades", r["leaks"])

rc, out, _ = run("--month", "2026-10")
ok("too few to judge" in out and "## Couldn't read" in out and "07-Oct-2026" in out and "[work]" not in out,
   "the report says what's thin and what it couldn't read, and nothing is tagged work", out[:600])
rc, out, _ = run("--from", "2026-10-05", "--to", "2026-10-06", "--json")
ok(json.loads(out)["overall"]["trades"] == 3, "--from and --to")
rc, out, _ = run("--json")
ok(json.loads(out)["from"] == "2026-10-02", "the default is the last 30 days")
rc, out, _ = run("--month", "2026-10", "--write")
ok(rc == 0 and (J / "insights-2026-10.md").is_file(), "--write saves journal/insights-<period>.md", out)
rc, out, err = run("--month", "2026-13")
ok(rc != 0 and "2026-13 isn't a month" in err and "Traceback" not in err, "a bad month is refused, in a sentence (1.9.9: it was a traceback, and this test took that for a refusal)", err[-300:])

# ---- the setup library (1.8.29): a Setup column, tags, phone notes, conditions, results by setup
ok("## By setup" not in run("--month", "2026-10")[1], "no setups anywhere: no By setup table")
for n, date in enumerate(["2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09"]):
    cond = "Conditions: trend, gap up, VIX under 15" if n % 2 == 0 else "- **Conditions:** range, flat open, VIX 15-20"
    day(date, f"# Journal\n\n{cond}\n\n## Trades\n| Open | Close | Contract | P&L | Setup |\n|---|---|---|---|---|\n"
              f"| 09:40 | 09:50 | SPXW 1C | +$30.00 | Breakout |\n| 10:10 | 10:20 | SPXW 1P | -$20.00 | fade |\n"
              f"| 11:00 | 11:05 | SPXW 1C | +$10.00 |  |\n| 11:30 | 11:45 | SPXW 1P | {'+$15.00' if n % 2 else '-$15.00'} | - |\n")
(J / "phone-notes.md").write_text("# Trade notes from your phone\n\n- 02-Nov-2026 11:20 that was a clean reclaim of VWAP\n"
                                  "- 03-Nov-2026 15:00 reclaim again, late\n")
ENV["KIT_TODAY"] = "2026-11-10"
rc, out, err = run("tag", "2026-11-03", "11:00", "Reclaim")
ok(rc == 0 and "Tagged 03-Nov-2026 11:00: reclaim." in out, "tag: by the trade's open time", out + err)
rc, out, err = run("tag", "2026-11-03", "12:59", "fade")
ok(rc == 1 and "closes: 09:50, 10:20, 11:05, 11:45" in err, "tag: no trade at that time says which there are", err)
rc, out, err = run("conditions", "2026-11-09", "range, flat open")
rc, out, err = run("setups", "--days", "10", "--json")
r = json.loads(out) if rc == 0 else {}
bs = r.get("by_setup", {})
ok(bs.get("breakout", {}).get("trades") == 6 and bs["breakout"]["pnl"] == 180.0 and bs["fade"]["pnl"] == -120.0,
   "the journal's Setup column, any case", (bs, err))
ok(bs.get("reclaim", {}).get("trades") == 2 and r["sources"] == {"journal": 12, "phone note": 1, "tag": 1},
   "a tag, and a phone note within 30 minutes (11:20 against an 11:30 open); a note hours off counts for nothing",
   r.get("sources"))
ok(bs.get("(untagged)", {}).get("trades") == 10, "the rest untagged, never guessed", bs.get("(untagged)"))
ok(list(bs)[:2] == ["breakout", "reclaim"], "best first", list(bs))
rc, out, err = run("setups", "--like", "trend, VIX under 15", "--json")
r = json.loads(out)
ok(r["days"] == 3 and r["by_setup"]["breakout"]["trades"] == 3, "--like: the days whose conditions have every word",
   r)
rc, out, err = run("setups", "--like", "trend", "--brief")
ok(out == "Setups in conditions like today's (trend)\n- Too few to judge yet: breakout, reclaim, fade\n",
   "--brief for the morning checklist: three days of a setup is too few to call it paid", out)
rc, out, err = run("setups", "--brief")
ok("- Paid: breakout, 6 trades, 100% wins, $+180.00" in out and "- Cost you: fade, 6 trades, 0% wins, $-120.00" in out
   and "- Too few to judge yet: reclaim" in out and "[work]" not in out, "--brief: paid, cost you, too few", out)
rc, out, err = run("setups", "--like", "range")
ok("4 journal day(s)" not in out and "3 journal day(s)" in out, "a day's conditions from the ledger when the journal "
   "has a line too: the journal wins", out)
rc, out, err = run("--from", "2026-11-01", "--to", "2026-11-10")
ok("## By setup" in out and "| breakout | 6 trades, 100% wins, $+180.00" in out, "the report's By setup table", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-tradeinsights tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
