"""Kit 1.10.2, the money stream's public half: claims paid in part (kit-lent claims), a timesheet cross-check (kit-timeoff timesheet), the orders
that didn't fill (kit-tradeinsights steps), and a measure's definitions by date (kit-glossary measure). Made-up records only."""
import json

from small197 import check, done, new_kit, put, run, tmp

import kit_measures
import kit_tradefills
import kit_tradesteps

T = "2027-01-12"

# --- 126: a partial reimbursement, reconciled ---
home, kit = new_kit()
L = lambda *a: run(home, "kit-lent", "claims", *a, today=T)  # noqa: E731
rc, out, err = L()
check(rc == 0 and not (kit / "money/claims.json").exists(), "126: with no claims it says so and keeps nothing", out + err)
L("add", "TRIP", "--from", "Work", "--line", "Hotel=400", "--line", "Meals=80")
L("add", "BOOKS", "--from", "Work", "--line", "Books=60")
rc, out, err = L("paid", "385", "--to", "1.1=300", "--to", "2", "--on", "2027-01-10")
check(rc == 0 and "$25 OF IT ISN'T PLACED" in out, "126: one payment over two claims, and the $25 nobody placed is said", out + err)
d = json.loads((kit / "money/claims.json").read_text(encoding="utf-8"))
before = json.dumps(d)
rc, out, err = L()
check("$180 STILL OWED" in out, "126: what's still owed is claimed less paid: 480 - 300", out + err)
rc, out, err = L("paid", "50", "--to", "1.2=90")
check(rc == 1 and json.dumps(json.loads((kit / "money/claims.json").read_text(encoding="utf-8"))) == before, "126: more placed than was paid is refused, and nothing is kept", out + err)
L("refused", "1.2", "OVER THE LIMIT")
rc, out, err = L()
check("$100 STILL OWED" in out, "126: a refused line isn't still owed", out + err)
rc, out, err = L("drop", "1")
check(rc == 1, "126: a claim something was paid on can't be dropped", out + err)
put(kit / "money/claims.json", "{broken")
rc, out, err = L("add", "X", "--from", "Y", "--line", "Z=1")
check(rc == 1 and (kit / "money/claims.json").read_text(encoding="utf-8") == "{broken", "126: a damaged record stops it and is kept as it is", out + err)

# --- 132: a timesheet cross-check ---
home, kit = new_kit()
sheet = put(tmp / "week.csv", "Date,Start,End,Hours,Project\n2026-12-21,09:00,12:00,3,A\n2026-12-21,11:30,13:00,1.5,B\n2026-12-22,09:00,17:00,8,A\n")
kept = sheet.read_bytes()
S = lambda *a: run(home, "kit-timeoff", "timesheet", *a, "--no-calendar", today=T)  # noqa: E731
rc, out, err = S(sheet, "--off", "2026-12-22")
check(rc == 1 and "30 min" in out and "22-Dec-2026" in out, "132: an overlap in minutes, and hours on an approved day off", out + err)
check(sheet.read_bytes() == kept, "132: the timesheet isn't touched")
good = put(tmp / "good.csv", "Date,Start,End,Hours,Project\n2026-12-21,09:00,12:00,3,A\n2026-12-21,12:00,13:00,1,B\n")
rc, out, err = S(good)
check(rc == 0, "132: entries that only touch don't overlap", out + err)
multi = put(tmp / "multi.csv", 'Date,Start,End,Hours,Notes\n2026-12-21,09:00,12:00,3,"one\ntwo"\n2026-12-21,11:00,13:00,2,B\n')
rc, out, err = S(multi)
check(rc == 1 and "60 min" in out, "132: a note of two lines doesn't break the row it's in", out + err)
cal = put(tmp / "cal.json", [{"title": "PTO", "start": "2026-12-21T00:00:00", "end": "2026-12-22T00:00:00", "all_day": True, "allday": True}])
rc, out, err = run(home, "kit-timeoff", "timesheet", good, "--calendar-json", cal, today=T)
check("approved" in out, "132: the calendar's leave is marked as not known to be approved", out + err)

# --- 133: cancelled orders, kept ---
def order(i, state, at, price, strike="6000", fills=(), effect="open", **more):
    return dict({"id": i, "state": state, "created_at": f"2026-12-21T{at}:00Z", "updated_at": f"2026-12-21T{at}:30Z", "price": price, "quantity": "2", "chain_symbol": "SPXW",
                 "legs": [{"position_effect": effect, "strike_price": strike, "option_type": "call", "expiration_date": "2026-12-21", "executions": [{"timestamp": f"2026-12-21T{t}:00Z", "quantity": q, "price": price} for t, q in fills]}]}, **more)


rows = [order("a1", "cancelled", "15:00", "2.10", replaced_by="a2"), order("a2", "filled", "15:04", "2.30", fills=[("15:05", "2")]), order("a3", "cancelled", "15:10", "4.00", fills=[("15:15", "1")], effect="close"),
        order("a4", "filled", "15:25", "3.00", fills=[("15:26", "1")], effect="close"), order("a5", "rejected", "16:00", "1.00", strike="5950")]
f = put(tmp / "orders.json", {"results": rows})
got = {r["id"]: r for r in kit_tradesteps.lead(kit_tradesteps.orders(f))["undone"]}
check(set(got) == {"a1", "a3", "a5"}, "133: the cancelled and rejected orders are the ones kept", got)
check(got["a1"]["linked"] and got["a1"]["before"] == "10:05", "133: an order the record says was replaced goes with the one that took its place", got["a1"])
check(got["a3"]["before"] == "10:26" and not got["a3"]["linked"], "133: a part-filled, cancelled order goes with the next fill, never its own", got["a3"])
check(got["a5"]["before"] == "", "133: another contract's fill isn't taken for it", got["a5"])
home, kit = new_kit()
I = lambda *a: run(home, "kit-tradeinsights", "steps", *a, today=T)  # noqa: E731,E741
(kit / "journal").mkdir(exist_ok=True)
rc, out, err = I()
check(rc == 0 and "No unfilled orders" in out, "133: nothing kept is said", out + err)
I("from", f)
check(not (kit / "journal/orders.json").exists(), "133: shown first, and kept only with --write")
I("from", f, "--write")
one = (kit / "journal/orders.json").read_text(encoding="utf-8")
rc, out, err = I("from", f, "--write")
check("0 new" in out and json.loads(one)["days"] == json.loads((kit / "journal/orders.json").read_text(encoding="utf-8"))["days"], "133: the same file read twice adds nothing", out + err)
check('"a1"' not in one, "133: an order's number isn't kept")
rc, out, err = I("2026-12-21")
check("doesn't link them" in out and "With no fill" in out, "133: what Kit goes by is said, and an order no fill followed", out + err)
c = put(tmp / "orders.csv", "Date,Time Placed,Filled Time,Status,Action,Contract,Qty,Price\n12/21/2026,10:00,,Canceled,Buy to open,SPXW 12/21 6000 C,1,2.10\n12/21/2026,10:03,10:05,Filled,Buy to open,SPXW 12/21 6000 C,1,2.30\n")
rc, out, err = I("from", c)
check("1 order that didn't fill" in out and "beside 1 fill" in out, "133: a CSV with a Status column reads the same way", out + err)
n = put(tmp / "fills.csv", "Date,Time,Action,Contract,Qty,Price\n12/21/2026,10:05,Buy to open,SPXW 12/21 6000 C,1,2.30\n")
rc, out, err = I("from", n)
check(rc == 1 and "can't tell" in out, "133: a file that gives no state can't pass for one with no cancelled orders", out + err)
rec = kit_tradefills.record(f)
check(len(rec["fills"]) == 3 and rec["undone"] == 2, "133: the part of a cancelled order that filled is a fill to `opens` too", rec)
x = put(tmp / "both.csv", "Date,Time,State,Side,Contract,Qty,Price\n12/21/2026,10:00,Cancelled,Buy to open,SPXW 12/21 6000 C,1,2.10\n12/21/2026,10:05,Filled,Buy to open,SPXW 12/21 6000 C,1,2.30\n")
rec = kit_tradefills.record(x)
check(len(rec["fills"]) == 1 and rec["undone"] == 1, "133: a cancelled row of a CSV isn't read as a fill", rec)

# --- 134: a report in the units of its time ---
home, kit, lib = new_kit(library=True)
p = lib / "artifacts/atlas"
p.mkdir()
M = lambda *a: run(home, "kit-glossary", "measure", *a, today=T)  # noqa: E731
rc, out, err = M("show", "atlas")
check(rc == 0 and not (p / "measures.md").exists(), "134: no definitions yet is said", out + err)
M("add", "atlas", "Availability", "minutes up over minutes in the month", "--unit", "%")
M("add", "atlas", "Availability", "requests answered over requests made", "--since", "2026-07-01")
check(len(kit_measures.read(p)) == 2, "134: both definitions are kept, the later one with its day", (p / "measures.md").read_text(encoding="utf-8") if (p / "measures.md").exists() else err)
doc = put(p / "report.md", "# Report\n\nAvailability rose from 99.1% in May 2026 to 99.6% in September 2026.\n\nAvailability rose from 99.2% in August 2026 to 99.6% in September 2026.\n")
was = doc.read_bytes()
rc, out, err = M("check", "atlas", doc)
check(rc == 1 and "1 comparison" in out and "paragraph 1" in out and "paragraph 2" not in out, "134: the comparison across the change is marked, and the one inside it isn't", out + err)
check(doc.read_bytes() == was, "134: the document isn't changed, and nothing is converted")
fy = put(p / "fy.md", "# Report\n\nAvailability in FY26 beat FY25.\n")
rc, out, err = M("check", "atlas", fy)
check("can't tell" in out, "134: a fiscal year, whose start Kit doesn't know, is said and not passed", out + err)

done("test_1102_money")
