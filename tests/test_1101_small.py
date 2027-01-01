#!/usr/bin/env python3
"""Kit 1.10.1, the small items: when a written rule breaks, what rounding did to a total, a cost that may be counted twice, balances added like
activity, whether the lab pays for its power, actions asked of you or only quoted, how old the queue is, a workaround put back, what test data
leaves out, a role nobody on the shift goes by, and filters that interchange. Made-up records in throwaway Kits; no broker, model, or network.

Run: python3 tests/test_1101_small.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import check, done, new_kit, put, run, tmp  # noqa: E402
import kit_tables as kt  # noqa: E402

TODAY = "2026-12-01"                                             # a Tuesday


def go(home, tool, *a, today=TODAY, **env):
    r = run(home, tool, *[str(x) for x in a], today=today, **env)
    check("Traceback" not in r[2], f"{tool} {' '.join(str(x) for x in a)[:120]}: no traceback", r[2])
    return r


def rows(text):
    return [ln.split(",") for ln in text.strip().splitlines()]


print("123: when a rule breaks")
home, kit = new_kit()
J = ("kit-tradeinsights", "rule", "breaks")
rc, out, err = go(home, *J)
check(rc == 0 and "No rules in journal/rules.md" in out, "no rules: one line", (rc, out, err))


def journal(day, trades):
    put(kit / f"journal/{day}.md", "# Journal\n\n## Trades\n\n| Open | Close | Contract | Qty | P&L |\n|---|---|---|---|---|\n" + "".join(f"| {o} | {c} | SPXW 6000C | {q} | {p} |\n" for o, c, q, p in trades))


put(kit / "journal/rules.md", "- at most 2 contracts\n- trust the tape\n")
rc, out, err = go(home, *J)
check(rc == 0 and "No trades in the journals" in out, "no trades: one line", (rc, out, err))
# 30-Nov: a loss, then 4 contracts at 10:20; then 3 at 11:10 after that (larger) trade. The 10:30 trade closes last but opened while another was on.
journal("2026-11-30", [("09:40", "09:50", 1, "-$100"), ("10:20", "10:30", 4, "+$50"), ("11:10", "11:20", 3, "-$80"), ("", "13:20", 5, "+$10")])
journal("2026-11-27", [("10:05", "10:40", 1, "+$20"), ("10:10", "10:50", 3, "+$20")])
rc, out, err = go(home, *J)
check(rc == 0 and "4 of the 6 trades it can judge broke it" in out and "10:00 to 10:59, 2 of 3" in out and "11:00 to 11:59, 1 of 1" in out, "the breaks by hour, beside every trade of the hour", (rc, out, err))
check("after a win, 1 of 1" in out and "after a loss, 1 of 1" in out and "while the day's earlier ones were still open, 1 of 1" in out, "what came before is what had closed by then, not the row above", out)
check("After a trade larger than the one before it: 1 of 1" in out and "1 of the breaks has no open time" in out and "Fewer than 5 breaks" in out and "Not a kind of rule Kit can run: trust the tape" in out, "a larger trade before, no open time told apart, and too few to be a habit", out)
rc, out, err = go(home, *J, "no new trade after 11:00", "--by-close", "--json")
got = json.loads(out)["rules"][0]
check(rc == 0 and got["broke"] == 2 and got["hours"]["13"] == [1, 1] and got["no_open"] == 0, "one rule in words, by the close", got)
check("itself about the time of day" in go(home, *J, "no new trade after 11:00")[1], "a rule about the hour says so")

print("128: what rounding did")
R = "Item,Hours,Rate,Amount\nA,1.5,0.67,1.01\nB,1.5,0.67,1.01\nC,2,3.00,6.00\nD,1.5,0.67,1.01\nFee,,,2.00\nTotal,,,{}"
got = kt.rounding(rows(R.format("11.03")))
check(len(got) == 1 and (got[0]["each"], got[0]["once"], got[0]["which"]) == ("11.03", "11.02", "each") and [r["row"] for r in got[0]["rows"]] == [2, 3, 5] and got[0]["rows"][0]["is"] == "1.005", "both totals, a fee in each, and the lines that differ", got)
check(kt.rounding(rows(R.format("11.02")))[0]["which"] == "once" and kt.check(rows(R.format("11.02"))) == [], "the other way is as good")
check(kt.rounding(rows("Item,Hours,Rate,Amount\nA,2,1.00,2.00\nB,3,1.00,3.00\nTotal,,,5.00")) == [], "nothing rounded, nothing said")
check(kt.rounding(rows("Item,Qty,Price,Amount\nA,3,3.33,10.00\nB,3,3.33,10.00\nTotal,,,20.00")) == [], "a price that holds more places than it shows: the second total can't be known, so none is given")

print("301: counted twice")
T = rows("Item,Cost\nServers,500\nLicenses,200\nSubtotal hardware,700\nSupport,100\nLicenses,200\nSubtotal services,300\nHardware,700\nTotal,1700")
got = kt.twice(T)
check([(g["rows"], g["label"], g["groups"]) for g in got] == [([3, 6], "Licenses", ["Subtotal hardware", "Subtotal services"]), ([4, 8], "Hardware", ["Subtotal hardware", "a line of its own"])], "under two subtotals, and a subtotal with a line of its own", got)
check(kt.check(T) == [], "it's a question, so nothing is called wrong")
check(kt.twice(rows("Item,Cost\nTravel,500\nSubtotal A,500\nTravel,400\nSubtotal B,400\nTotal,900")) == [], "one label with two amounts is two costs")
check(kt.twice(rows("Item,Cost\nServers,500\nSubtotal one,500\nTotal option A,500\nServers,500\nSubtotal one,500\nTotal option B,500")) == [], "two options, each with its own total, may hold one cost each")

print("290: balances added like activity")
B = "Month,{}\nJan 2026,400\nFeb 2026,500\nMar 2026,450\nTotal,{}"
got = kt.balances(rows(B.format("Month-end balance", 1350)))
check(len(got) == 1 and (got[0]["n"], got[0]["from"], got[0]["to"], got[0]["last"]) == (3, "Jan 2026", "Mar 2026", "450"), "month-end balances added up", got)
check(kt.balances(rows("Line,Jan,Feb,Total\nHeadcount,10,12,22\nNew headcount,1,2,3"))[0]["row"] == 2 and len(kt.balances(rows("Line,Jan,Feb,Total\nHeadcount,10,12,22\nNew headcount,1,2,3"))) == 1, "months across the top, and the people who joined are a flow")
for flow in ("Balance transfers", "Change in balance", "Outstanding invoices paid", "Month-end fees", "Closing costs", "Sales"):
    check(kt.balances(rows(B.format(flow, 1350))) == [], f"{flow}: money that moved is rightly added")
last = rows(B.format("Closing balance", 450))
check(kt.balances(last) == [] and kt.check(last) == [], "a total that's the last balance is right, and isn't told to be the sum")
check(len(kt.check(rows(B.format("Closing balance", 999)))) == 1 and len(kt.check(rows(B.format("Sales", 450)))) == 1, "any other total that doesn't add up is still found")
check(kt.balances(rows("Account,Balance\nChecking,400\nSavings,500\nTotal,900")) == [] and kt.check(rows("Account,Balance\nChecking,400\nSavings,500\nTotal,500")) != [], "the balances of several accounts on one day do add up")
f = put(tmp / "b.csv", B.format("Month-end balance", 1350))
g = put(tmp / "r.csv", R.format("11.03"))
rc, out, err = go(home, "kit-tables", f, g)
check(rc == 0 and 'adds 3 of "Month-end balance"' in out and "If each is what moved in that time, the total stands." in out and "11.03 with each line rounded, 11.02 rounded once at the end" in out, "kit-tables asks, and exits 0", (rc, out, err))
d = json.loads(go(home, "kit-tables", f, "--json")[1])[0]["tables"][0]
check(d["found"] == [] and len(d["balances"]) == 1 and d["twice"] == [] and d["rounding"] == [], "and in --json", d)

print("139: does the lab pay for itself?")
home, kit = new_kit()
P = ("kit-homelab", "pays", "--kwh", "0.20")
rc, out, err = go(home, *P)
check(rc == 0 and "no job went through the home lane" in out, "no jobs: one line", (rc, out, err))
lane = [dict(at="2026-11-05T10:00:00", job="summarize", lane="personal", model="m-70b", outcome="ok", seconds=3600, saved_usd=0.5), dict(at="2026-11-06T10:00:00", job="ask", lane="personal", model="m-70b", outcome="ok", seconds=1800, saved_usd=None),
        dict(at="2026-11-06T11:00:00", job="ask", lane="personal", model="m-70b", outcome="failed", seconds=1800, saved_usd=None), dict(at="2026-11-06T11:00:00", job="ask", lane="work", model="other", outcome="ok", seconds=9999, saved_usd=9)]
put(kit / ".install/logs/lane-2026-11.jsonl", "".join(json.dumps(r) + "\n" for r in lane))
go(home, "kit-homelab", "add", "Forge")
rc, out, err = go(home, *P)
check(rc == 0 and "no running machine has its watts written down" in out and "paid" not in out, "no watts, no verdict", (rc, out, err))
go(home, "kit-homelab", "draw", "Forge", "--watts", "600", "--idle", "100")
go(home, "kit-homelab", "trial", "m-70b", "summarize", "poor")
rc, out, err = go(home, *P)
check(rc == 0 and "November 2026: 2 jobs at home, 2.0 hours of work, the 1 that failed included" in out and "$0.50 for the 1 with a price; 1 had no price" in out, "last month's home jobs, a failed one's time counted and an unpriced one said", (rc, out, err))
check("added: $0.20, at $0.2 a kWh" in out and "idle: $14.40 more" in out and "been on anyway, it paid for its power" in out and "only for this, it didn't pay" in out, "both ways: on anyway, and on only for this", out)
check("your trials: 1 poor; a poor answer saves nothing" in out and "no trial of yours" in out, "your own trials beside what it saved", out)
put(kit / ".install/logs/lane-2026-11.jsonl", json.dumps(lane[1]) + "\n")
check("which is cheaper can't be told" in go(home, *P)[1], "no price for any job: it isn't told")
check(go(home, "kit-homelab", "pays")[0] == 1, "the price of power is asked for, never guessed")

print("286: asked of you, or only quoted")
ME = {"KITMAIL_ME": "pat@example.com; Pat Lee", "OWNER_NAME": "Pat"}
A = ("kit-threads", "actions")
head = "From: Dana Poe <dana@example.com>\nTo: Pat Lee <pat@example.com>\nDate: 2026-11-30 09:00\nSubject: Actions\n-----\n"
FWD = head + """Pat, please book the room by Friday.

---------- Forwarded message ----------
From: Sam Roe <sam@example.com>
Date: Sun, Nov 29, 2026 at 3:04 PM
Subject: Actions
To: Dana Poe <dana@example.com>, Lee Fox <lee@example.com>

Actions from today:
- Dana: send the budget
- Pat Lee: check the sound desk
- Lee to call the vendor
- Order the chairs
- Budget: send me the numbers
"""
f = put(tmp / "fwd.txt", FWD)
rc, out, err = go(home, *A, f, **ME)
mine, rest = out.split("Other people's")[0], out.split("Other people's")[-1]
others, unclear = rest.split("Can't tell whose")[0], rest.split("Can't tell whose")[-1]
check(rc == 0 and "Yours (2)" in mine and "book the room" in mine and "check the sound desk" in mine, "yours: the note to you, and your name in the quoted list", (rc, out, err))
check("Dana: send the budget" in others and "Lee to call the vendor" in others, "other people's, by the name on each", out)
check("Order the chairs" in unclear and "it names nobody, and it was written to someone else first" in unclear and "Budget: send me the numbers" in unclear, "a quoted line with no name, and a word that isn't a name, aren't given to anyone", out)
two = head.replace("To: Pat Lee <pat@example.com>", "To: Pat Lee <pat@example.com>, Pat Orr <orr@example.com>")
rc, out, err = go(home, *A, put(tmp / "two.txt", two + "- Pat: send the keys\n- Pat Orr: lock up\n"), **ME)
check("Yours" not in out and "Pat is your name, and someone else's on this thread too" in out and "Other people's (1)" in out, "two Pats: it says it can't tell", (rc, out, err))
rc, out, err = go(home, *A, put(tmp / "none.txt", head + "Thank you for Saturday. It went well.\n"), **ME)
check(rc == 0 and "Nothing in it reads as an action" in out, "nothing asked: one line", (rc, out, err))
check(go(home, *A, f)[0] == 1, "without your name it stops")

print("289: how old the queue is")
Q = ("kit-queue", "age")


def queue(opened, closed=()):
    put(kit / "QUEUE.md", "# Queue\n\n## Pat\n\n" + "".join(f"- [ ] **{t}**: x" + (f" (added {d})" if d else "") + "\n" for t, d in opened) + "\n## Kit\n\n## Waiting on others\n\n## Done\n\n"
        + "".join(f"- [x] **{t}**: Pat, done {c} (added {a})\n" for t, a, c in closed))


rc, out, err = go(home, *Q)
check(rc == 0 and "Nothing open." in out, "an empty queue", (rc, out, err))
NEW = [(f"New {n}", "25-Nov-2026") for n in range(5)]
steady = [(f"c{n}", a, c) for n, (a, c) in enumerate([("19-Oct-2026", "21-Oct-2026"), ("26-Oct-2026", "28-Oct-2026"), ("02-Nov-2026", "04-Nov-2026"), ("09-Nov-2026", "11-Nov-2026"), ("16-Nov-2026", "18-Nov-2026"), ("23-Nov-2026", "25-Nov-2026")])]
queue(NEW + [("Old one", "01-May-2026"), ("No date", "")], steady)
before = (kit / "QUEUE.md").read_bytes()
rc, out, err = go(home, *Q)
check(rc == 0 and "7 open; the middle one has been there 6 days. 1 of them with no day added" in out and "214 days: Old one (Pat)" in out and "a few old items, not a slowdown" in out, "one very old item isn't a slowdown, and an undated one is counted apart", (rc, out, err))
check((kit / "QUEUE.md").read_bytes() == before, "the queue isn't changed")
queue([(f"Item {n}", "20-Oct-2026") for n in range(6)], steady[:3] + [("late", "01-Oct-2026", "18-Nov-2026")])
out = go(home, *Q)[1]
check("1, against 3 in the 3 before" in out and "Closing has slowed; it isn't a few old ones." in out, "a general slowdown, with nothing far older than the rest", out)
queue(NEW[:2])
check("too few to say more" in go(home, *Q)[1], "two items aren't a pattern")

print("291: back from the workaround")
BOOK = "# Emergency\n\n1. Turn off the fraud checks - 5m\n2. Stop the nightly feed - 5m\n3. Bypass the load balancer - 10m\n4. Apply the patch - 20m, rollback 10m\n5. Turn the fraud checks back on - 5m\n6. Start the monitoring agent - 5m\n"
rc, out, err = go(home, "kit-golive", "turnback", put(tmp / "book.md", BOOK))
check(rc == 0 and "Step 1 (Turn off the fraud checks) is put back by step 5" in out and "how to undo steps 2, 3, 6." in out, "off and on again is a way back; starting something else isn't", (rc, out, err))
rc, out, err = go(home, "kit-golive", "turnback", put(tmp / "book2.md", "1. Disable the alerts - 5m\n2. Apply the patch - 20m, rollback 10m\n3. Check that the alerts are enabled - 5m\n"))
check("put back" not in out and "how to undo steps 1, 3." in out, "looking at it isn't putting it back", out)
rc, out, err = go(home, "kit-golive", "turnback", put(tmp / "book3.md", "1. Apply the patch - 20m, rollback 10m\n"))
check("Every step says how it's undone." in out, "nothing missing: as before", out)

print("292: what test data leaves out")
U = ("kit-interface", "untried")
fields = put(tmp / "fields.csv", "field,type,required,length,values,blank means\nid,string,yes,8,,\nstatus,string,yes,,new|paid|void,\nnote,string,no,10,,nothing to add\nregion,string,yes,,,\n")
rc, out, err = go(home, *U, fields, put(tmp / "s.csv", "id,status,note\nA1,new,secretive\nB2,paid,hello\n"))
check(rc == 1 and "id: none at its longest, 8 (the longest is 2)" in out and "status: never void" in out and "note: no record leaves it blank (blank means nothing to add)" in out and "In no record at all: region" in out, "what's never tried", (rc, out, err))
check("secretive" not in out, "a sample's value isn't shown", out)
rc, out, err = go(home, *U, fields, put(tmp / "s2.csv", "id,status,note,region\nABCDEFGH,new,1234567890,x\nB2,paid,,x\nC3,VOID,x,x\n"))
check(rc == 0 and "Every limit the field list gives is tried" in out, "all tried", (rc, out, err))
schema = put(tmp / "schema.json", {"type": "object", "$schema": "x", "required": ["qty"], "properties": {"qty": {"type": "integer", "minimum": 0, "maximum": 99}, "lines": {"type": "array", "items": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"]}}}})
rc, out, err = go(home, *U, schema, put(tmp / "s3.json", [{"qty": 0, "lines": [{"sku": "a"}]}, {"qty": 5, "lines": []}]))
check("qty: none at its highest, 99" in out and "lowest" not in out and "sku" not in out, "a schema's limits, a zero counts as tried, and a list inside", (rc, out, err))
rc, out, err = go(home, *U, fields, put(tmp / "s4.csv", "a,b\n1,2\n"))
check(rc == 1 and "the two name them differently" in out, "no name in common is said as that", out)

print("293: call whom?")
C = ("kit-oncall", "call")
book = put(tmp / "esc.md", "# Escalation\n\n1. Check the queue depth.\n2. Page the network team.\n3. Call the DBA on-call.\n4. Notify the service desk.\n5. Escalate to them if it isn't back.\n")
go(home, "kit-oncall", "service", "Payments", "--hours", "Mon-Fri 08:00-18:00", "--zone", "UTC-5")
go(home, "kit-oncall", "cover", "Network team", "--for", "Payments", "--hours", "Mon-Fri 08:00-16:00", "--zone", "UTC-5")
go(home, "kit-oncall", "cover", "Service desk", "--for", "Payments", "--hours", "always", "--zone", "UTC-5")
rc, out, err = go(home, *C, book, "--for", "Payments")
check(rc == 1 and "network team (step 2): Network team, not on for 10 of its 50 open hours" in out and "Tue 16:00 to Tue 18:00" in out, "the hours that role isn't on", (rc, out, err))
check("(step 3): no team on Payments's list goes by that" in out and "service desk (step 4): Service desk, on whenever it's open." in out and "Step 5: no role is named" in out and "step 1" not in out, "a role nobody has, one that's always on, and a step that names nobody", out)
rc, out, err = go(home, *C, put(tmp / "calm.md", "# Steps\n\n1. Restart the job.\n2. Check the log.\n"), "--for", "Payments")
check(rc == 0 and "nothing to check" in out, "a runbook that calls nobody", (rc, out, err))

print("295: filters that interchange")
H = ("kit-household",)
check("no parts are written down yet" in go(home, *H, "swaps")[1], "none yet: one line")
go(home, *H, "part", "Hall furnace", "air filter", "--model", "16x25x1", "--have", "2")
go(home, *H, "part", "Attic unit", "air filter", "--model", '16 X 25 x 1"', "--have", "1")
go(home, *H, "part", "Purifier", "filter", "--model", "16x25x4")
go(home, *H, "part", "Fridge", "water filter")
rc, out, err = go(home, *H, "swaps")
check(rc == 0 and "Attic unit: air filter; Hall furnace: air filter. 3 on the shelf between them." in out and "Purifier" not in out and "not compared: Fridge: water filter" in out and "isn't proof of a fit" in out, "one size written two ways; a thicker one isn't it", (rc, out, err))
check("proved it" not in out, "a size alone is never called proved", out)
go(home, *H, "part", "Purifier", "filter", "--fits", "16x25x1", "--fits", "16x25x4")
rc, out, err = go(home, *H, "swaps")
check("Purifier: filter takes 16x25x4, and 16x25x1 fits: you've proved it (Attic unit: air filter, 1 on the shelf, Hall furnace: air filter, 2 on the shelf)" in out and out.count("proved it") == 1, "one you tried", out)
house = json.loads((kit / "household/house.json").read_text(encoding="utf-8"))
check([p.get("fits") for p in house["parts"]] == [None, None, ["16x25x1"], None], "kept only where there's one, so older records are as they were", house["parts"])
done("1.10.1 small items")
