#!/usr/bin/env python3
"""Kit 1.9.10: the findings of the two reviews of 1.9.9, each with the example that showed it. Made-up data in throwaway Kits.

Run: python3 tests/test_review_1910.py
"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401

py = sys.executable


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


def env_of(home, **more):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(pathlib.Path(home) / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **more)
    return e


# ---------------------------------------------------------------- promises: one row changed, the rest untouched (X04, X05, X16, X40)
print("promises")
import kit_commitments as kc  # noqa: E402

home, kit = new_kit()
HEAD = kc.HEADER
table = HEAD + "| C1 | proposed | Send the draft | client | no date | mail | 01-Dec-2026 |\n|C2|confirmed|Call the printer|vendor|no date|mail|02-Dec-2026|\nA note of my own.\n| C3 | proposed |  | self | no date | mail | 03-Dec-2026 |\n"
put(kit / "briefs/pending-commitments.md", table)
rc, out, err = run(home, "kit-commitments", "due", "C1", "2026-12-22")
now = (kit / "briefs/pending-commitments.md").read_text()
check(rc == 0 and "| C1 | proposed | Send the draft | client | 22-Dec-2026 | mail | 01-Dec-2026 |" in now, "X04: a promise gets its day", (rc, out, err, now))
check("|C2|confirmed|Call the printer|vendor|no date|mail|02-Dec-2026|\nA note of my own.\n" in now, "X04: the row written without spaces, and a line that's no row, stay byte for byte", now)
check([r["id"] for r in kc.read_pending(kit)] == ["C1", "C2", "C3"], "X04: a row with no spaces round its bars is read as a row")
rc, out, err = run(home, "kit-commitments", "undated")
check(rc == 0 and "C2" in out and "C3" in out and "no words" in out and "Traceback" not in err, "X40: a promise with no words is named, and the rest are listed", (rc, out, err))
# the decision can't be logged: the day goes back
log = kit / ".install/commitments/log.jsonl"
keep = log.read_text()
log.unlink()
log.mkdir()
rc, out, err = run(home, "kit-commitments", "due", "C2", "2026-12-23")
now = (kit / "briefs/pending-commitments.md").read_text()
check(rc == 1 and "as it was" in err and "|C2|confirmed|Call the printer|vendor|no date|mail|02-Dec-2026|" in now, "X16: when the decision can't be logged, the promise keeps the day it had, and Kit says so", (rc, err, now))
log.rmdir()
log.write_text(keep)
# two changes at once: each waits for the other
os.environ["KIT_DIR"] = str(kit)
import threading  # noqa: E402
errs = []


def both(fn, *a):
    try:
        fn(*a, kit=kit)
    except Exception as e:  # noqa: BLE001
        errs.append(e)


ts = [threading.Thread(target=both, args=(kc.set_due, "C1", dt.date(2026, 12, 24))), threading.Thread(target=both, args=(kc.mark, "C2", "dropped"))]
for t in ts:
    t.start()
for t in ts:
    t.join()
rows = {r["id"]: r for r in kc.read_pending(kit)}
check(not errs and rows["C1"]["due"] == "24-Dec-2026" and rows["C2"]["status"] == "dropped", "X05: a day set and a verdict given at once both stand", (errs, rows))
import kit_promisestore as store  # noqa: E402 - the table is its own module since 1.10.0
real_save = store._save
seen = {}


def slow_save(lines, k, was):
    if "first" not in seen:                       # between this change's read and its save, another program tries to change another row
        seen["first"] = True
        t = threading.Thread(target=both, args=(kc.mark, "C2", "confirmed"))
        t.start()
        t.join(0.6)
        seen["waited"] = t.is_alive()
        seen["t"] = t
    return real_save(lines, k, was)


store._save = slow_save
kc.set_due("C1", dt.date(2026, 12, 26), kit=kit)
store._save = real_save
seen["t"].join()
rows = {r["id"]: r for r in kc.read_pending(kit)}
check(seen.get("waited") and rows["C1"]["due"] == "26-Dec-2026" and rows["C2"]["status"] == "confirmed", "X05: a change that arrives between another's read and its save waits, and neither is lost", (seen, rows))
put(kit / "briefs/pending-commitments.md", HEAD + "| C1 | proposed | One | self | no date | mail | 01-Dec-2026 |\n| C1 | proposed | Two | self | no date | mail | 01-Dec-2026 |\n")
rc, out, err = run(home, "kit-commitments", "mark", "C1", "confirmed")
check(rc == 1 and "2 times" in err and "confirmed" not in (kit / "briefs/pending-commitments.md").read_text(), "a number that two rows share is refused, and nothing changes", (rc, err))
new = [{"id": "C1", "status": "proposed", "action": "Three", "role": "self", "due": "no date", "source": "mail", "found": "04-Dec-2026"}]
kc.write_pending(new, kit)
check(new[0]["id"] == "C2" and "| C2 | proposed | Three |" in (kit / "briefs/pending-commitments.md").read_text() and "| C1 | proposed | One |" in (kit / "briefs/pending-commitments.md").read_text(),
      "a new promise whose number is taken gets the next one, and nothing already there is rewritten")

# ---------------------------------------------------------------- when a trade opened (X08, X32, X33, X34)
print("open times")


def journal(rows):
    return "# Journal\n\nConditions: trend\n\n## Trades\n\n| Close | Contract | Qty | P&L |\n|---|---|---|---|\n" + "".join(f"| {c} | {k} | {q} | {pl} |\n" for c, k, q, pl in rows) + "\n## Scalper bot\n\n- **Bot rule**: kept\n"


home, kit = new_kit()
put(kit / "journal/2026-12-10.md", journal([("11:00", "SPXW 6000C", 1, "+$10")]))
put(kit / "journal/2026-12-22.md", journal([("11:00", "SPXW 6000C", 1, "+$10")]))
run(home, "kit-tradeinsights", "opens", "set", "2026-12-10", "11:00", "10:15", today="2026-12-23")
led = kit / "journal/opens.json"
broken = led.read_text()[:-20]
led.write_text(broken)
rc, out, err = run(home, "kit-tradeinsights", "opens", "set", "2026-12-22", "11:00", "10:30", today="2026-12-23")
check(rc != 0 and "can't be read" in err and led.read_text() == broken, "X08: a damaged list of open times is refused by a writer and stays byte for byte", (rc, out, err))
rc, out, err = run(home, "kit-tradeinsights", "opens", today="2026-12-23")
check(rc == 0 and "Traceback" not in err, "X08: a reader still answers", (rc, err))
led.unlink()
rc, out, err = run(home, "kit-tradeinsights", "opens", "set", "2026-12-22", "11:00", "10:30", today="2026-12-23")
check(rc == 0 and "2026-12-22" in led.read_text(), "X08: only a list that isn't there starts empty")
import kit_tradeopens as ko  # noqa: E402
D = dt.date(2026, 12, 22)
days = [{"date": D, "trades": [{"close": 11 * 60, "contract": "SPXW 6050P", "open": None}]}]
put(kit / "journal/opens.json", {"days": {"2026-12-22": [{"close": "11:00", "contract": "SPXW 6000C", "open": "10:15", "from": "you"}]}})
ko.attach(kit / "journal", days)
check(days[0]["trades"][0].get("open") is None, "X32: a time kept for the 6000C isn't given to a 6050P that closed in the same minute", days)
days = [{"date": D, "trades": [{"close": 11 * 60, "contract": "", "open": None}]}]
ko.attach(kit / "journal", days)
check(days[0]["trades"][0].get("open") == 10 * 60 + 15, "X32: a journal row that names no contract still takes the one time kept for its minute")
fills = [{"date": D, "at": 9 * 60 + 31, "effect": "open", "strike": "6000", "side": "C", "qty": 1.0}, {"date": D, "at": 11 * 60 + 52, "effect": "open", "strike": "6000", "side": "C", "qty": 1.0}]
days = [{"date": D, "trades": [{"close": 10 * 60, "contract": "SPXW 6000C", "qty": 1, "open": 9 * 60 + 31}, {"close": 12 * 60 + 30, "contract": "SPXW 6000C", "qty": 1, "open": None}]}]
rows = ko.place(days, {"fills": fills, "trips": []})
check(len(rows) == 1 and rows[0]["open"] == "11:52", "X33: a fill that a trade with a known time already used isn't given to the next trade", rows)
days = [{"date": D, "trades": [{"close": 11 * 60, "contract": "SPXW 6000C", "qty": 1, "open": None}, {"close": 11 * 60, "contract": "SPXW 6000C", "qty": 1, "open": None}]}]
fills = [dict(fills[0], at=9 * 60 + 35), dict(fills[1], at=10 * 60 + 10)]
rows = ko.place(days, {"fills": fills, "trips": []})
ledger = {"days": {}}
for r in rows:
    ko._keep(ledger, r["date"], r["close"], r["contract"], r["open"], "orders.csv", r["nth"])
put(kit / "journal/opens.json", ledger)
again = [{"date": D, "trades": [{"close": 11 * 60, "contract": "SPXW 6000C", "open": None}, {"close": 11 * 60, "contract": "SPXW 6000C", "open": None}]}]
ko.attach(kit / "journal", again)
check(len(ledger["days"]["2026-12-22"]) == 2 and sorted(t["open"] for t in again[0]["trades"]) == [9 * 60 + 35, 10 * 60 + 10], "X34: two trades of one contract that closed in one minute each keep their own time", (ledger, again))

# ---------------------------------------------------------------- a renewal and its cost, saved as one change (X01, X06, X07, X14, X15)
print("a list and its amounts")
import kit_amounts  # noqa: E402
import kit_ledger  # noqa: E402

home, kit = new_kit()
put(kit / "expiry.json", {"warn_days": 30, "items": [{"name": "Gym", "expires": "2027-03-01", "cost": 1234}, {"name": "Domain", "expires": "2027-04-01", "cost": 18.5}]})
rc, out, err = run(home, "kit-expiry", "move", "--yes")
outside = [p.name for p in kit.iterdir() if p.is_file() and "1234" in p.read_text(errors="replace")]
check(rc == 0 and not outside and "1234" in (kit / "money/expiry.json.before-move").read_text() and (kit / "expiry.json.prev").exists(),
      "X01: after the move no copy outside the closed folder holds a cost; the list as it was is kept inside it", (rc, out, err, outside))
check("Gym, $1,234" in run(home, "kit-expiry", "year")[1] or "1,234" in run(home, "kit-expiry", "year")[1], "X01: and every command still shows the cost")
# X06: the list's save fails after the amounts were saved
os.environ["KIT_DIR"] = str(kit)
data = kit_amounts.join(kit, "expiry.json", json.loads((kit / "expiry.json").read_text()))
data["items"] = [i for i in data["items"] if i["name"] != "Gym"]
was_amounts, was_list = (kit / "money/amounts.json").read_text(), (kit / "expiry.json").read_text()


def fails(out):
    raise OSError(28, "No space left on device")


try:
    kit_amounts.save(kit, "expiry.json", data, fails)
    raised = False
except OSError:
    raised = True
check(raised and json.loads((kit / "money/amounts.json").read_text())["expiry.json"] == json.loads(was_amounts)["expiry.json"] and (kit / "expiry.json").read_text() == was_list
      and not (kit / "money/.amounts-pending.json").exists(), "X06: when the list can't be saved, the amounts go back: Gym is still listed with its cost", (kit / "money/amounts.json").read_text())


def dies(out):
    raise KeyboardInterrupt


real_save = kit_ledger.save
calls = []


def once(p, d, **kw):                                    # the amounts are saved, and then the program is stopped before it can put them back
    calls.append(str(p))
    if len(calls) > 1:
        raise KeyboardInterrupt
    return real_save(p, d, **kw)


kit_ledger.save = once
try:
    kit_amounts.save(kit, "expiry.json", data, dies)
except KeyboardInterrupt:
    pass
kit_ledger.save = real_save
half = "Gym" not in json.dumps(json.loads((kit / "money/amounts.json").read_text()).get("expiry.json", {}))
rc, out, err = run(home, "kit-expiry", "year")
check(half and rc == 0 and "1,234" in out and not (kit / "money/.amounts-pending.json").exists(), "X06: stopped between the two saves, the next read puts the amounts back as they were", (half, out, err))
# X07: your own edit between this command's read and its save
import importlib  # noqa: E402
importlib.reload(kit_ledger)
kit_amounts.kit_ledger = kit_ledger
cfg = kit_ledger.load(kit / "expiry.json", {}, desk="kit-expiry", for_update=True)
cfg = kit_amounts.join(kit, "expiry.json", cfg)
mine = json.loads((kit / "expiry.json").read_text())
mine["items"].append({"name": "Passport", "expires": "2030-01-01"})
(kit / "expiry.json").write_text(json.dumps(mine, indent=2))
cfg["warn_days"] = 45
try:
    kit_amounts.save(kit, "expiry.json", cfg, lambda out: kit_ledger.save(kit / "expiry.json", out, indent=2, desk="kit-expiry"))
    refused = False
except kit_ledger.LedgerError:
    refused = True
kit_ledger.release()
check(refused and "Passport" in (kit / "expiry.json").read_text(), "X07: a row you added after the command read the list is still there, and the save is refused", (kit / "expiry.json").read_text())
# X14: two renewals with one name
home, kit = new_kit()
put(kit / "expiry.json", {"warn_days": 30, "items": [{"name": "Alpha", "expires": "2027-03-01", "cost": 12}, {"name": "Alpha", "expires": "2027-04-01", "cost": 37}]})
before = (kit / "expiry.json").read_text()
rc, out, err = run(home, "kit-expiry", "move", "--yes")
check(rc == 1 and "share a name" in err and (kit / "expiry.json").read_text() == before and not (kit / "money/amounts.json").exists(), "X14: two renewals with one name aren't moved, and Kit says which", (rc, out, err))
# X15: a list that can't be read isn't a list with nothing waiting
(kit / "expiry.json").write_text(before[:40])
rc, out, err = run(home, "kit-update", "--moves")
check(rc == 1 and "Not checked: expiry.json can't be read" in out and "Nothing waits" not in out, "X15: kit-update --moves says the list couldn't be checked", (rc, out, err))

# ---------------------------------------------------------------- your edits, kept through an update and a rollback (V09, W23, X03, X09 to X12)
print("update and rollback")
import kit_targeted as kt  # noqa: E402
import kit_firstrun as fr  # noqa: E402
import kit_halfway  # noqa: E402

home, kit = new_kit()
fa, fb = put(kit / "a.txt", "A old\n"), put(kit / "b.txt", "B old\n")


def rows_for():
    return [{"path": "a", "to": str(fa), "kind": "file", "had": kt.sha(kt.read(fa)), "new": b"A new\n", "exec": False, "what": "copy", "why": ""},
            {"path": "b", "to": str(fb), "kind": "file", "had": kt.sha(kt.read(fb)), "new": b"B new\n", "exec": False, "what": "copy", "why": ""}]


rows = rows_for()
real_put = kt.put
state = {}


def edit_b_after_first_copy(path, data, execute=False, mode=None):
    real_put(path, data, execute, mode)
    if pathlib.Path(path).name == "0000" and "done" not in state:     # the copy of A is kept; you save B before its own copy is taken
        state["done"] = True
        fb.write_text("B yours\n")


kt.put = edit_b_after_first_copy
try:
    kt.apply(rows, kit)
    stopped = ""
except kt.Stop as e:
    stopped = str(e)
kt.put = real_put
check("b.txt was changed" in stopped and fa.read_text() == "A old\n" and fb.read_text() == "B yours\n" and not list((kit / kt.BACKUPS).glob("update-*")),
      "V09: a file saved after the check and before its copy stops the install; nothing is written and the edit is kept", (stopped, fa.read_text(), fb.read_text()))
fb.write_text("B old\n")
done_ = kt.apply(rows_for(), kit, hold=True)
check(kit_halfway.get(kt.JOB, kit) is not None, "W23: with the files in place, the note that an update is under way stays until the caller has recorded it")
kt.unmark(kit)
check(kit_halfway.get(kt.JOB, kit) is None and fa.read_text() == "A new\n", "W23: and goes when it has")
# X03: an edit made while files are being put back
state.clear()


def edit_b_while_restoring(path, data, execute=False, mode=None):
    real_put(path, data, execute, mode)
    if pathlib.Path(path) == fa and "done" not in state:
        state["done"] = True
        fb.write_text("B edited during the restore\n")


kt.put = edit_b_while_restoring
name, left = kt.put_back(kit, done_["backup"])
kt.put = real_put
check(fa.read_text() == "A old\n" and fb.read_text() == "B edited during the restore\n" and left == [str(fb)], "X03: an edit made while the files before it were being put back is kept, and named", (left, fb.read_text()))
# X09: a restore that fails part-way leaves a note
fb.write_text("B old\n")
done_ = kt.apply(rows_for(), kit)


def fail_second(path, data, execute=False, mode=None):
    if pathlib.Path(path) == fb:
        raise OSError(28, "No space left on device")
    real_put(path, data, execute, mode)


kt.put = fail_second
try:
    kt.put_back(kit, done_["backup"])
    failed = False
except OSError:
    failed = True
kt.put = real_put
note = kit_halfway.get(kt.BACK_JOB, kit)
check(failed and note is not None and done_["backup"] in " ".join(note.get("back", [])), "X09: a rollback stopped part-way leaves a note of itself, with how to finish it", note)
name, left = kt.put_back(kit, done_["backup"])
check(not left and fb.read_text() == "B old\n" and kit_halfway.get(kt.BACK_JOB, kit) is None, "X09: and finishing it takes the note away")
# X10 to X12: the first run after an update
import time  # noqa: E402
today = dt.date.today()                                   # real clock: kit_firstrun's own records are dated by the day they're made


def ran(kit, status, day=None):
    put(kit / "briefs/sections-morning.tsv", "".join(f"{k}\t{v}\t\n" for k, v in status.items()))
    put(kit / f".install/logs/steps/{(day or today).isoformat()}-morning.jsonl", json.dumps({"ts": "2026-01-01T07:09:00", "mode": "morning", "step": "model", "status": "ok", "detail": ""}) + "\n")


GOOD = {"10-a": "ok", "20-b": "ok", "30-c": "ok", "40-d": "ok"}


def waiting(now):
    _h, kit = new_kit()
    ran(kit, GOOD, today - dt.timedelta(days=1))
    os.utime(str(kit / "briefs/sections-morning.tsv"), (time.time() - 86400,) * 2)      # real clock: a file's age is its age
    fr.note(kit, "2.0.0", "1.9.0", "update-1")
    ran(kit, now)
    return kit


kit = waiting({"10-a": "ok"})
said = fr.after(kit, "morning", lambda n: (True, ""), lambda w: "")
check("can't tell yet" in said and "3 parts" in said and (kit / fr.STATE).exists(), "X12: three parts that worked before and left no record aren't parts that still work; the wait goes on", said)
fr.after(kit, "morning", lambda n: (True, ""), lambda w: "")
said = fr.after(kit, "morning", lambda n: (True, ""), lambda w: "")
check("left no record in 3 runs" in said and not (kit / fr.STATE).exists() and "retired" in (kit / fr.NOTICE).read_text(), "X12: after three such runs Kit says so once and stops waiting", said)
BAD = {"10-a": "failed", "20-b": "ok", "30-c": "failed", "40-d": "failed"}
kit = waiting(BAD)
said = fr.after(kit, "morning", lambda n: (False, "update-1 was put back except for 1 file changed since it, which was kept as it is: b.txt"), lambda w: "")
check("going back failed" in said and "kept as it is: b.txt" in (kit / fr.NOTICE).read_text() and "went back to" not in (kit / fr.NOTICE).read_text(),
      "X10: a rollback that kept a file you changed isn't announced as done", (said, (kit / fr.NOTICE).read_text()))
kit = waiting(BAD)
calls = []


def cut(n):
    calls.append(n)
    raise RuntimeError("cut off")


fr.after(kit, "morning", cut, lambda w: "")
said = fr.after(kit, "morning", cut, lambda w: "", "off")
check(calls == ["update-1"] and "UPDATE_UNDO is off now" in said and "changed nothing" in (kit / fr.NOTICE).read_text() and (kit / fr.STATE).exists(),
      "X11: a rollback that was cut off isn't tried again once UPDATE_UNDO is off; Kit says what waits and changes nothing", (calls, said))

# ---------------------------------------------------------------- what a stopped program left behind (W04, X02)
print("leftovers")
import kit_leftovers as kl  # noqa: E402

home, kit = new_kit()
old = time.time() - 3 * 86400
for name, text in ((".rows.csv.tmp", "a,b\n1,2\n3,4"), (".log.jsonl.tmp", '{"a": 1}\n{"a": 2}'), (".cut.csv.tmp", "a,b\n1,2\n3"), (".full.csv.tmp", "a,b\n1,2\n")):
    put(kit / "notes" / name, text)
    os.utime(str(kit / "notes" / name), (old, old))         # real clock: a leftover is one by its file's age
got = {r["path"].name: r for r in kl.found(kit)}
check(got[".rows.csv.tmp"]["whole"] is None and got[".log.jsonl.tmp"]["whole"] is None and got[".cut.csv.tmp"]["whole"] is False and got[".full.csv.tmp"]["whole"] is True,
      "W04: whole rows with no last line break can't be told from all there is; a short row is still half written", {n: r["whole"] for n, r in got.items()})
r = run(home, "kit-storage", "leftovers", "--clear", "--yes")
check(all((kit / "notes" / n).exists() for n in got) and r[1].index(".rows.csv.tmp") < r[1].index("Half written, but newer") < r[1].index(".cut.csv.tmp"),
      "W04: clearing with nothing named deletes nothing, and tells the ones that may be all there is from the half written (1.10)", r)
put(kit / ".install/privacy.json", json.dumps({"folders": {"Family Letters": {"audience": "private"}}}))
for folder in ("Family Letters", "plans"):
    put(kit / folder / "list.jsonl", '{"line": "one"}\n')
    put(kit / folder / ".list.jsonl.tmp", '{"line": "one"}\n{"line": "QUAGGA two"}\n')
    os.utime(str(kit / folder / ".list.jsonl.tmp"), (old, old))      # real clock: as above
os.utime(str(kit / "Family Letters/list.jsonl"), (old - 60, old - 60))      # real clock: as above
os.utime(str(kit / "plans/list.jsonl"), (old - 60, old - 60))      # real clock: as above
r = run(home, "kit-storage", "leftovers")
check(r[1].count("QUAGGA") == 1 and "closed folder" in r[1], "X02: a line from a folder you declared private isn't printed; one from an open folder is", r)

# ---------------------------------------------------------------- which one is meant (W10, W11, W12, W29)
print("which one is meant")
import kit_same  # noqa: E402
import kit_unanswered as ku  # noqa: E402

check(kit_same.person("+44 20 7946 0958") != kit_same.person("+1 (207) 946-0958") and kit_same.people("+44 2079460958", "+12079460958") == "",
      "W11: two numbers in two countries that end alike are two people", (kit_same.person("+44 20 7946 0958"), kit_same.person("+1 (207) 946-0958")))
check(kit_same.person("(207) 946-0958") == kit_same.person("+1 207 946 0958") == kit_same.person("1-207-946-0958") and kit_same.people("2079460958", "+12079460958"),
      "W11: one number written the local way and with the home country's code is one person")
ev = lambda who, mail, start, **k: dict({"title": "Quick call", "organizer": who, "organizer_email": mail, "start": start}, **k)  # noqa: E731
a, b = ev("Sam Lee", "sam@example.com", "2026-12-28T10:00"), ev("Sam Lee", "s.lee@example.com", "2026-12-29T10:00")
check(kit_same.series(a)[0] != kit_same.series(b)[0] and kit_same.series(a)[0] == kit_same.series(ev("Sam Lee", "SAM@example.com", "2026-12-30T10:00"))[0],
      "W10: two senders who show one name are two; one address is one sender", (kit_same.series(a), kit_same.series(b)))
T0 = dt.datetime(2026, 12, 28, 10)
m = lambda mail: {"id": "", "organizer": "sam lee", "organizer_email": mail, "e": T0, "calendar": "Work"}  # noqa: E731
check(kit_same.events(m("sam@example.com"), m("s.lee@example.com")) == "" and kit_same.events(m("sam@example.com"), m("sam@example.com")) != "",
      "W10: two meetings at one time from two addresses under one name are two meetings")
check(kit_same.series(ev("Sam Lee", "sam@example.com", "x", series="S1"))[0] == kit_same.series(ev("Sam Lee", "s.lee@example.com", "y", series="S1"))[0],
      "W10: a true series is still one")
budget = {"n": "1", "text": "What is the budget for the retreat?"}
got = [ku._reply_to(budget, x)[0] for x in ("1. I am out 3 days", "1. What is the budget?", "1. $4,500", "1. about 4500", "1. The retreat budget is 4500")]
check(got == ["maybe", "maybe", "answered", "answered", "answered"], "W12: a number about something else, or a question back, doesn't settle a budget; an amount does", got)
check(ku._reply_to({"n": "1", "text": "How many chairs do we need?"}, "1. 40 chairs")[0] == "answered", "W12: a count is still answered by a count")

Q = ("# Queue\n\n## Pat\n\n- [ ] **Call the bank** (added 01-Dec-2026, due 01-Dec-2026)\n- [ ] **Order chairs** (added 01-Dec-2026)\n"
     "- [ ] **Pay the deposit** (added 01-Dec-2026, due 01-Dec-2026)\n- [ ] **Book the hall** (added 01-Dec-2026)\n\n## Kit\n\n## Waiting on others\n\n")
left = lambda kit: [ln.split("**")[1] for ln in (kit / "QUEUE.md").read_text().split("## Kit")[0].splitlines() if ln.startswith("- [ ]")]  # noqa: E731
home, kit = new_kit(Q)
env = dict(os.environ)
os.environ.update(HOME=str(home), KIT_DIR=str(kit), KIT_TODAY="2026-12-01")
tb = load("kit_textback_1910", BIN / "kit-textback")
try:
    listed = tb.textdo.cmd_todos([], {})
    tb.textdo.cmd_done(["1"], {})
    due = tb.textdo.todo_due(dt.date(2026, 12, 1), "text")
    said = tb.textdo.cmd_done(["3"], {})
    twice = tb.textdo.cmd_done(["3"], {})
    check(any(x.startswith("3. Pay the deposit") for x in due) and "Done: Pay the deposit" in said and left(kit) == ["Order chairs", "Book the hall"],
          "W29: what's due today goes under the numbers of the list you were texted, and done goes by them", (listed, due, said, left(kit)))
    check("Nothing was checked off" in twice and left(kit) == ["Order chairs", "Book the hall"], "W29: a number said twice checks nothing else off", twice)
    run(home, "todo", "Pay", "the", "invoice", "2026-12-01")
    due = tb.textdo.todo_due(dt.date(2026, 12, 1), "text")
    said = tb.textdo.cmd_done(["5"], {})
    check(any(x.startswith("5. Pay the invoice") for x in due) and "Done: Pay the invoice" in said, "W29: one added since takes the next number, and done finds it", (due, said))
finally:
    os.environ.clear()
    os.environ.update(env)
Q2 = ("# Queue\n\n## Pat\n\n- [ ] **Renew the permit** (added 01-Dec-2026, due 05-Dec-2026)\n- [ ] **Order chairs** (added 01-Dec-2026)\n"
      "- [ ] **Renew the permit** (added 01-Dec-2026, due 20-Dec-2026)\n\n## Kit\n\n## Waiting on others\n\n")
home, kit = new_kit(Q2)
run(home, "todo")
a = run(home, "todo", "done", "1")
b = run(home, "todo", "done", "1")
check(a[0] == 0 and b[0] != 0 and "Nothing was changed" in b[2] and "due 20-Dec-2026" in (kit / "QUEUE.md").read_text().split("## Kit")[0],
      "W29: done 1 twice leaves the reminder with the same title and a later date alone", (a, b))
home, kit = new_kit(Q2)
run(home, "todo")
put(kit / "QUEUE.md", Q2.replace("- [ ] **Renew the permit** (added 01-Dec-2026, due 05-Dec-2026)\n", ""))        # the first was finished some other way
b = run(home, "todo", "done", "1")
check(b[0] != 0 and "isn't on it any more" in b[2] and "due 20-Dec-2026" in (kit / "QUEUE.md").read_text().split("## Kit")[0],
      "W29: a number whose item is gone doesn't fall on one with its title and another date", b)

import kit_partsign as kp  # noqa: E402

rule = lambda sec, verdict, sha: {"document": "Design", "role": "Operations", "verdict": verdict, "section": sec, "sha": sha, "version": "1", "date": "2026-12-01", "why": ""}  # noqa: E731
sec = lambda t, sha: {"key": kp.norm(t), "title": t, "sha": sha}  # noqa: E731
res = kp.stand([rule("Limits", "approved", "aa"), rule("Retention", "returned", "aa")], [sec("New limits", "aa")], "Design", "Operations")
check(not res["approved"] and not res["unfixed"] and [x["section"] for x in res["conflict"]] == ["New limits"] and len(res["conflict"][0]["then"]) == 2,
      "X35: one section with the words of two that were ruled on differently carries neither ruling", res)
res = kp.stand([rule("Limits", "approved", "aa")], [sec("New limits", "aa")], "Design", "Operations")
check([x["section"] for x in res["approved"]] == ["New limits"] and not res["conflict"], "X35: one section renamed, word for word, still carries its approval", res)
res = kp.stand([rule("Limits", "approved", "aa")], [sec("Limits one", "aa"), sec("Limits two", "aa")], "Design", "Operations")
check(not res["approved"] and len(res["conflict"]) == 2, "X35: an approval isn't handed to one of two new sections with its words", res)

# ---------------------------------------------------------------- what the calendar says (X17 to X22, X28, X29)
print("the calendar")
import kit_calread  # noqa: E402
import kit_recur  # noqa: E402
import kit_roles  # noqa: E402
import subprocess  # noqa: E402

D = dt.date
E = lambda title, a, b, **k: dict({"title": title, "start": a, "end": b}, **k)  # noqa: E731
for hours, want in (("05:00", "2026-12-23"), ("05:01", "2026-12-23"), ("10:00", "2026-12-23")):
    got = kit_roles.free_evening([E("Shift", f"2026-12-22T{hours}", "2026-12-22T21:00")], D(2026, 12, 22), 5)
    check(got and got[0].isoformat() == want, f"X17: an evening inside a shift from {hours} to 21:00 isn't free", got)
got = kit_roles.free_evening([E("Night", "2026-12-21T20:00", "2026-12-22T19:00"), E("Away", "2026-12-23T08:00", "2026-12-25T22:00")], D(2026, 12, 22), 6)
check(got and got[0].isoformat() == "2026-12-26", "X17: nor one inside an overnight shift or a block of days", got)
check(kit_roles.count([E("Shift", "2026-12-22T05:00", "2026-12-22T21:00")], [{"role": "Work", "target": None, "words": ["shift"], "calendars": []}], D(2026, 12, 21), D(2026, 12, 28))["roles"]["Work"]["hours"] == 0,
      "X17: and the hours still leave a sixteen-hour block out, as before")
home, kit = new_kit()
put(kit / "memory/context/roles.md", "# Roles\n\n- Work: 20 hours a week: standup, review\n- Family: 10 hours a week: dinner\n")
cal = kit / "cal.json"
put(cal, json.dumps([E("Review", "2026-12-09T10:00", "2026-12-09T12:00", attendees=3)]))
r = run(home, "kit-meetload", "roles", "--ahead", "--json", str(cal))
check(r[0] == 0 and "Work" in r[1] and "--from" not in r[2], "X18: roles --ahead gives the weeks ahead", r)
r2 = run(home, "kit-meetload", "roles", "--ahead", "--quiet", "--json", str(cal))
r3 = run(home, "kit-meetload", "roles", "--from", "18:00", "--json", str(cal))
check(r2[0] != 0 and "--ahead doesn't go with it" in r2[2] and r3[0] != 0 and "--from goes with --quiet" in r3[2], "X18: the two that don't go together are still refused, each in its own words", (r2, r3))
if os.name != "nt":
    ics = kit / "utc.ics"
    put(ics, "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:u1\nDTSTART:20260301T150000Z\nDTEND:20260301T160000Z\nSUMMARY:Sync\nRRULE:FREQ=WEEKLY;COUNT=3\nEXDATE:20260315T150000Z\nEND:VEVENT\n"
             "BEGIN:VEVENT\nUID:u2\nDTSTART:20261025T150000Z\nDTEND:20261025T160000Z\nSUMMARY:Autumn\nRRULE:FREQ=WEEKLY;COUNT=2\nEND:VEVENT\n"
             "BEGIN:VEVENT\nUID:u3\nDTSTART:20260301T100000\nDTEND:20260301T110000\nSUMMARY:Local\nRRULE:FREQ=WEEKLY;COUNT=2\nEND:VEVENT\nEND:VCALENDAR\n")
    code = (f"import sys\nsys.path.insert(0, {str(SHARED)!r})\nimport kit_calread as c, datetime as d\n"
            f"print(sorted((e['title'], e['start']) for e in c.from_ics({str(ics)!r}, d.datetime(2026, 1, 1), d.datetime(2026, 12, 31))))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(env_of(home), TZ="America/New_York")).stdout
    check("('Sync', '2026-03-01 10:00'), ('Sync', '2026-03-08 11:00')" in out and "2026-03-15" not in out, "X19: a weekly 15:00 UTC meeting is at 11:00 once the clocks go forward, and its left-out date stays out", out)
    check("('Autumn', '2026-10-25 11:00'), ('Autumn', '2026-11-01 10:00')" in out and "('Local', '2026-03-01 10:00'), ('Local', '2026-03-08 10:00')" in out,
          "X19: and at 10:00 once they go back; a series with no zone keeps its hour", out)
rule = kit_recur.parse("FREQ=MONTHLY;BYMONTHDAY=13;BYDAY=FR;COUNT=3")
got = kit_recur.dates(rule, D(2026, 2, 13), D(2027, 12, 31))
check(got == [D(2026, 2, 13), D(2026, 3, 13), D(2026, 11, 13)], "X20: the 13th and a Friday is Friday the 13th", got)
check(kit_recur.dates(kit_recur.parse("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1;COUNT=2"), D(2026, 1, 30), D(2026, 12, 31)) == [D(2026, 1, 30), D(2026, 2, 27)]
      and kit_recur.dates(kit_recur.parse("FREQ=YEARLY;BYWEEKNO=20"), D(2026, 1, 1), D(2027, 1, 1)) is None, "X20: the last weekday still works, and a part Kit can't work out is said as not known")
put(cal, json.dumps([{"error": "the calendar service timed out"}]))
r = run(home, "kit-meetload", "--from", "2026-12-21", "--json", str(cal))
check(r[0] != 0 and "answered with an error" in r[2] and "timed out" in r[2], "X21: an error inside the list isn't a free week", r)
put(cal, json.dumps([E("Budget review", "2026-12-22T10:00", "2026-12-22T11:00", attendees="unknown"), E("No time", "", "", attendees=2)]))
r = run(home, "kit-meetload", "--from", "2026-12-21", "--json", str(cal))
check(r[0] == 0 and "2 events on the calendar couldn't be read in full" in r[1] and "Budget review" in r[1], "X21: an event with a field that can't be read is counted as far as it goes, and said", r)
put(cal, "[]")
r = run(home, "kit-meetload", "--from", "2026-12-21", "--json", str(cal))
check(r[0] == 0 and "couldn't be read in full" not in r[1], "X21: an empty list is still an empty calendar", r)
two = [E("Board", "2026-12-22T10:00", "2026-12-22T11:00", attendees=0, id="a|1"), E("Board", "2026-12-22T10:00", "2026-12-22T11:00", attendees=5, id="a|1")]
shape = lambda evs: [[(x["title"], x["people"]) for x in g] for g in kit_calread.normalize(evs, dt.datetime(2026, 12, 21), dt.datetime(2026, 12, 28), "work")]  # noqa: E731
check(shape(two) == shape(two[::-1]) == [[("Board", 5)], [], []], "X22: a meeting met first as a copy with nobody on it is still a meeting", (shape(two), shape(two[::-1])))
visits = [E("Visit", "2026-12-22T09:00", "2026-12-22T10:00", id="v1", organizer="Ana", location="North hall"), E("Visit", "2026-12-22T09:00", "2026-12-22T10:00", id="v2", organizer="Bo", location="South hall")]
seen = lambda evs: [x["ev"]["location"] for x in kit_roles.timed(evs, D(2026, 12, 21), D(2026, 12, 28))]  # noqa: E731
check(sorted(seen(visits)) == sorted(seen(visits[::-1])) == ["North hall", "South hall"], "X28: two visits at one hour in two places are both kept, in either order", (seen(visits), seen(visits[::-1])))
same = [E("Board", "2026-12-22T09:00", "2026-12-22T10:00", id="a|1", calendar="Work"), E("Board", "2026-12-22T09:00", "2026-12-22T10:00", id="b|1", calendar="Home")]
check(len(kit_roles.timed(same, D(2026, 12, 21), D(2026, 12, 28))) == 1, "X28: one event on two calendars is still counted once")
got = kit_roles.by_month([E("Visit", "2026-11-30T23:00", "2026-12-01T01:00")], [("With people", ["visit"])], D(2026, 11, 1), D(2026, 12, 31))
check(got == {"2026-11": {"With people": 1.0}, "2026-12": {"With people": 1.0}}, "X29: a visit across midnight on the last of the month gives each month its hour", got)

# ---------------------------------------------------------------- the runs themselves (X13, X36, X37)
print("the runs")
import kit_missed  # noqa: E402
import kit_mornings  # noqa: E402

home, kit = new_kit()
jobs = [{"id": "com.x.kit.morning", "times": [{"at": "06:00", "days": [1, 2, 3, 4, 5, 6, 7]}]}, {"id": "com.x.kit.open", "times": [{"at": "06:30", "days": [1, 2, 3, 4, 5, 6, 7]}]}]
began = []


def start(r):
    began.append(r["mode"])
    return (False, "busy") if r["mode"] == "morning" else (True, "")


real_start, kit_missed.start = kit_missed.start, start
t0 = dt.datetime(2026, 12, 21, 8, 0)
try:
    if [m for m, _j in kit_missed.runs(kit, jobs)] == ["morning", "open"]:
        said = [kit_missed.come_back(kit, t0 + dt.timedelta(minutes=i), jobs) for i in (0, 11, 15, 30, 45, 60, 75, 90)]
        check(began.count("morning") == kit_missed.TRIES and began.count("open") == 1 and any("open run" in x and "started now" in x for x in said),
              "X13: a morning run that used up its tries doesn't keep the open run from being started", (began, said))
        check(all(sum(1 for b in began[i:i + 1]) <= 1 for i in range(len(began))) and len([x for x in said if x]) == len(began), "X13: and one run is started at a look, never two", (began, said))
    else:
        check(False, "X13: the two runs are read from the jobs", kit_missed.runs(kit, jobs))
finally:
    kit_missed.start = real_start

stamp = lambda d, hms: f"== {d:%a %b} {d.day:2d} {hms} EST {d.year}"  # noqa: E731
home, kit = new_kit()
d1 = dt.date(2026, 12, 14)
put(kit / f".install/logs/{d1}.log", "\n".join([stamp(d1, "07:00:00") + " start morning ", stamp(d1, "08:00:00") + " start morning ", stamp(d1, "08:02:00") + " end morning rc=0"]) + "\n")
row = kit_mornings.one(kit, kit / f".install/logs/{d1}.log")
check(row["model"] == 120 and row["ok"] and row["tries"] == 2, "X36: a morning begun again is timed from its second start, not its first", row)
d2 = dt.date(2026, 12, 15)
put(kit / f".install/logs/{d1}.log", stamp(d1, "23:50:00") + " start morning \n")
put(kit / f".install/logs/{d2}.log", "\n".join([stamp(d2, "00:10:00") + " end morning rc=0", stamp(d2, "07:00:00") + " start morning ", stamp(d2, "07:03:00") + " end morning rc=0"]) + "\n")
a, b = kit_mornings.one(kit, kit / f".install/logs/{d1}.log"), kit_mornings.one(kit, kit / f".install/logs/{d2}.log")
check(a["model"] is None and not a["ok"] and b["model"] == 180, "X36: one left unfinished overnight isn't given the next day's end", (a, b))


def morning(kit, d, start="07:00:00", end="07:05:00"):
    put(kit / f".install/logs/{d}.log", "\n".join([stamp(d, start) + " start morning ", stamp(d, end) + " end morning rc=0"]) + "\n")


home, kit = new_kit()
put(kit / ".install/VERSION.json", json.dumps({"version": "9.9.2", "installed": "2026-12-12 09:00", "history": [{"version": "9.9.1", "installed": "2026-12-10 21:30"}, {"version": "9.9.0", "installed": "2026-12-01 08:00"}]}))
for i in range(8, 15):
    morning(kit, dt.date(2026, 12, i))
at, until = kit_mornings.installed_at(kit, "9.9.1")
c = kit_mornings.compare(kit, kit_mornings.mornings(kit), at, 7, until)
check(at == dt.datetime(2026, 12, 10, 21, 30) and [r["day"] for r in c["before"]] == ["2026-12-08", "2026-12-09", "2026-12-10"] and [r["day"] for r in c["after"]] == ["2026-12-11", "2026-12-12"],
      "X37: the morning before an evening install is a morning of the old release, and the next release's mornings aren't this one's", ([r["day"] for r in c["before"]], [r["day"] for r in c["after"]]))
put(kit / ".install/VERSION.json", json.dumps({"version": "9.9.1", "installed": "2026-12-10", "history": [{"version": "9.9.0", "installed": "2026-12-01"}]}))
r = run(home, "kit-reliability", "mornings", "--release", "9.9.1", today="2026-12-15")
check(r[0] == 0 and "2 before, 4 after" in r[1] and "Left out" in r[1] and "2026-12-10" in r[1].split("Left out")[1], "X37: with only the day on record, that day's morning is left out and named", r)

# ---------------------------------------------------------------- the home model's review of 27-Dec-2026
print("the second review")
bl = load("kit_brieflint_1910", BIN / "kit-brieflint")
rules = lambda t: [f["rule"] for f in bl.lint(t)["findings"]]  # noqa: E731
check(rules("Don't touch the shared drive, and send the summary to the team channel.") == rules("Send the summary to the team channel.") != [],
      "No. 95: an instruction after a don't in the same sentence is still read", rules("Don't touch the shared drive, and send the summary to the team channel."))
check(rules("Don't send the summary to the team channel.") == [] and rules("Do not email the list or post to the channel.") == [] and rules("Don't send mail, and don't post to the channel.") == [],
      "No. 95: a don't still covers its own part, and what's joined to it by or")

home, kit = new_kit()
bk = home / "bk"
(bk / "kit-backup-20200101-010101.tar.gz" / "inside").mkdir(parents=True)      # an old backup that can't be removed: a folder with its name
put(kit / "memory/context/a.md", "a\n")
r = run(home, "kit-backup", BACKUP_DIR=str(bk), BACKUP_ENCRYPT="off", BACKUP_KEEP="1", BACKUP_OFFSITE="on", BACKUP_OFFSITE_DIR=str(home / "OneDrive - Example" / "b"))
check("couldn't remove the old backup kit-backup-20200101-010101.tar.gz" in r[1] and "off-computer copy" in r[1] and "restore rehearsal: passed" in r[1] and "Traceback" not in r[2],
      "No. 74: an old backup that can't be removed is said, and the copy elsewhere and the rehearsal still happen", r)
made = sorted(p for p in bk.glob("kit-backup-*.tar.gz") if p.is_file())
r = run(home, "kit-backup", "restore", str(made[-1]) if made else "none", "--to", BACKUP_DIR=str(bk))
check(r[0] != 0 and "--to needs a folder" in r[2] and "Nothing was restored" in r[2], "No. 84: restore --to with the folder left off restores nothing", r)

import kit_records as kr  # noqa: E402
import kit_transport as ktr  # noqa: E402


def team_rec(kit_id, local, project="general"):
    stamp = kr.now_iso()
    return {"schema": "lesson", "schema_version": "1.0", "id": f"{kit_id}:lesson:{local}", "kit_id": kit_id, "owner_role": "solutions architect", "project": project, "created": stamp, "updated": stamp,
            "classification": "internal", "source": "kit:lessons/x.md", "body": {"title": "Check dates first", "rule": "Check dates first.", "why": "Old copies get cited.", "how_to_apply": "Look first."}}


schemas = kr.load_schemas()
home, kit = new_kit()
shared = home / "team"
a, reader = ktr.FolderTransport(shared, "kit-alpha", "shared"), ktr.FolderTransport(shared, layout="shared")
for name in ("one", "two"):
    a.publish(team_rec("kit-alpha", name))
a.finish()
cache = ktr.Cache(home / "team.db")
first = cache.sync([reader], schemas)
two = shared / "kits/kit-alpha/records/lesson/two.json"
whole = two.read_text()
two.write_text(whole[: len(whole) // 2])                    # half written: still syncing, say
got = cache.sync([reader], schemas)
check(first["new"] == 2 and got["removed"] == 0 and len(cache.records()) == 2, "No. 55: a Kit whose folder couldn't be read in full keeps the records already cached from it", (first, got))
two.unlink()
a.finish()
real_hold, ktr.team_retention = ktr.team_retention, lambda kit=None: (None, {"general": {"reason": "a hold"}})
try:
    held = cache.sync([reader], schemas)
finally:
    ktr.team_retention = real_hold
check(held["removed"] == 0 and held.get("held") == 1 and len(cache.records()) == 2, "No. 56: a record in a project on legal hold isn't dropped from the cache", held)
gone = cache.sync([reader], schemas)
check(gone["removed"] == 1 and len(cache.records()) == 1, "No. 55: read in full and with no hold, a record gone at the source still leaves the cache", gone)
mpath = shared / "kits/kit-alpha/manifest.json"
m = json.loads(mpath.read_text())
m["chain"][0]["prev"] = "f" * 64                           # this Kit's own history, damaged
mpath.write_text(json.dumps(m))
a.publish(team_rec("kit-alpha", "three"))
del ktr.OWN_CHAIN[:]
import contextlib  # noqa: E402
import io  # noqa: E402

with contextlib.redirect_stderr(io.StringIO()):            # it says so on standard error too; here only the record is read
    a.finish()
kept = list(mpath.parent.glob("manifest.damaged-*"))
check(len(ktr.OWN_CHAIN) == 1 and "a new one was started" in ktr.OWN_CHAIN[0] and len(kept) == 1 and json.loads(kept[0].read_text())["chain"][0]["prev"] == "f" * 64 and not ktr.verify_chain(json.loads(mpath.read_text())),
      "No. 58: when this Kit's own history is damaged, the owner is told and the damaged one is kept", (ktr.OWN_CHAIN, kept))

home, kit = new_kit()
bk = home / "bk2"
put(kit / "memory/context/a.md", "first\n")
code = (f"import sys, runpy, datetime as d\nsys.path.insert(0, {str(SHARED)!r})\n"
        "class Still(d.datetime):\n    @classmethod\n    def now(cls, tz=None):\n        return cls(2026, 12, 27, 9, 0, 0, tzinfo=tz)\n"
        f"d.datetime = Still\nsys.argv = ['kit-backup']\nrunpy.run_path({str(BIN / 'kit-backup')!r}, run_name='__main__')\n")
e = dict(env_of(home), BACKUP_DIR=str(bk), BACKUP_ENCRYPT="off", BACKUP_REHEARSE_DAYS="0")
one = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=e)
put(kit / "memory/context/a.md", "second\n")
two = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=e)
made = sorted(p for p in bk.glob("kit-backup-*.tar.gz"))
back = []
for i, arc in enumerate(made):
    r = run(home, "kit-backup", "restore", str(arc), "--to", str(home / f"out{i}"), BACKUP_DIR=str(bk))
    f = home / f"out{i}" / "memory/context/a.md"
    back.append(f.read_text() if f.exists() else r[1] + r[2])
check(len(made) == 2 and back == ["first\n", "second\n"], "two backups made in the same second are two archives, and each restores what it held", (one.stdout[-300:], one.stderr[-300:], two.stderr[-300:], [p.name for p in made], back))
import kit_setup  # noqa: E402

keep = (kit_setup.INSTALL_DIR, kit_setup.CLAUDE_MD, kit_setup.SETTINGS, kit_setup.stamp)
try:
    kit_setup.INSTALL_DIR, kit_setup.CLAUDE_MD, kit_setup.SETTINGS, kit_setup.stamp = home / "inst", home / "CLAUDE.md", home / "settings.json", lambda: "20261227-090000"
    put(home / "settings.json", '{"n": 1}')
    a = kit_setup.backup("update")
    put(home / "settings.json", '{"n": 2}')
    b = kit_setup.backup("update")
    check(a != b and (a / "settings.json").read_text() == '{"n": 1}' and (b / "settings.json").read_text() == '{"n": 2}', "two copies of the settings made in the same second are both kept", (a, b))
finally:
    kit_setup.INSTALL_DIR, kit_setup.CLAUDE_MD, kit_setup.SETTINGS, kit_setup.stamp = keep

import kit_ahead  # noqa: E402

home, kit = new_kit()
row = {"part": "calendar", "status": "read", "at": "2026-12-01T05:58:00", "rows": [{"title": "Board"}], "free": ""}
kit_ahead._keep_night(kit, row)
ig = kit / ".install/cache/.gitignore"
check(ig.read_text() == "*\n" and (kit_ahead.night_folder(kit) / "calendar.json").exists(), "the night's reading has an ignore file of its own from the first copy", row)
if os.name != "nt":
    Gk = lambda *a: subprocess.run(["git", "-C", str(kit), *a], capture_output=True, text=True, env=dict(env_of(home), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)).stdout  # noqa: E731
    Gk("init", "-q")
    Gk("add", "-A")
    check(".install/cache" not in Gk("status", "--porcelain") and "QUEUE.md" in Gk("status", "--porcelain"), "and a run's commit of everything leaves it out", Gk("status", "--porcelain"))
for runner in [r for r in ("platform/mac/morning/run.sh", "platform/windows/morning/run.ps1") if (REPO / r).is_file()]:
    check("cache" in (REPO / runner).read_text(encoding="utf-8").split("add -A")[0] and ".gitignore" in (REPO / runner).read_text(encoding="utf-8").split("add -A")[0],
          f"{runner.split('/')[1]}'s runner gives a cache folder its ignore file before it commits anything")

site = REPO / ".github/scripts/leaves_site"
if site.is_dir():                                          # not part of an install
    home, kit = new_kit()
    heard_log, t = home / "heard.jsonl", home / "t.py"
    put(t, f"import subprocess, sys, os\nfor env in (dict(HOME={str(home)!r}, KIT_DIR={str(kit)!r}, PATH=os.environ.get('PATH', ''), PYTHONPATH={str(SHARED)!r}, SYSTEMROOT=os.environ.get('SYSTEMROOT', '')), None):\n"
           f"    subprocess.run([sys.executable, {str(BIN / 'todo')!r}], env=env, capture_output=True)\n")
    subprocess.run([sys.executable, str(t)], env=dict(env_of(home), LEAVES_TRACE_LOG=str(heard_log), PYTHONPATH=str(site)), capture_output=True)
    names = [json.loads(x)["cmd"] for x in heard_log.read_text().splitlines()] if heard_log.exists() else []
    check(names == ["todo", "todo"], "a program a test starts with a module path of its own is heard, as one started plainly is: started twice, heard twice", names)

# ---------------------------------------------------------------- GitHub's jobs before main (y:branch, y:steps)
print("before main")
rel = load("kit_release_1910", BIN / "kit-release")
R = lambda name, status, concl: {"name": name, "status": status, "conclusion": concl}  # noqa: E731
check([rel.jobs_verdict(x)[0] for x in (None, [], [R("Checks", "completed", "success"), R("Nightly", "completed", "skipped")], [R("Checks", "completed", "failure")], [R("Checks", "in_progress", "")])]
      == ["unknown", "none", "passed", "failed", "running"], "what GitHub's runs made of a commit is one of five answers")
home, kit = new_kit()
gh = home / "gh"
put(gh, "#!/bin/sh\necho '[{\"name\":\"Checks\",\"status\":\"completed\",\"conclusion\":\"failure\",\"createdAt\":\"2026-12-27T10:00:00Z\"},"
        "{\"name\":\"Checks\",\"status\":\"completed\",\"conclusion\":\"success\",\"createdAt\":\"2026-12-27T12:00:00Z\"}]'\n")
if os.name != "nt":
    os.chmod(str(gh), 0o755)
    got = rel.jobs_rows(str(gh), "acme/kit", "abc123")
    check(got == [R("Checks", "completed", "success")], "a run made again is read by its last answer", got)
    G = lambda *a, cwd=None: subprocess.run(["git", *a], cwd=str(cwd) if cwd else None, capture_output=True, text=True, env=dict(env_of(home), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull))  # noqa: E731
    far, near = home / "far.git", home / "near"
    G("init", "-q", "--bare", "-b", "main", str(far))
    G("init", "-q", "-b", "main", str(near))
    for k, v in (("user.name", "Pat"), ("user.email", "pat@example.com")):
        G("config", k, v, cwd=near)
    put(near / "a.txt", "one\n")
    G("add", "-A", cwd=near)
    G("commit", "-qm", "one", cwd=near)
    G("remote", "add", "origin", str(far), cwd=near)
    G("push", "-q", "origin", "main", cwd=near)
    put(near / "a.txt", "two\n")
    G("commit", "-qam", "Release 9.9.1", cwd=near)
    G("tag", "v9.9.1", cwd=near)
    r = subprocess.run([sys.executable, str(BIN / "kit-release"), "9.9.1", "--try", "--repo", str(near)], capture_output=True, text=True, env=dict(env_of(home), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull))
    there = G("ls-remote", str(far)).stdout
    tip = G("rev-parse", "v9.9.1^{commit}", cwd=near).stdout.strip()
    check(r.returncode == 0 and f"{tip}\trefs/heads/release/v9.9.1" in there and "refs/tags" not in there and f"{tip}\trefs/heads/main" not in there,
          "--try puts the release on a branch of its own; main and the tag stay where they were", (r.stdout, r.stderr, there))
wf = (REPO / ".github/workflows/checks.yml").read_text(encoding="utf-8") if (REPO / ".github/workflows/checks.yml").is_file() else ""      # not part of an install
for job in ("checks", "windows-install") if wf else ():
    part = wf.split(f"\n  {job}:\n")[1].split("\n  macos:\n")[0].split("\n  windows-install:\n")[0]
    steps = part.split("\n      - ")[1:]
    after = steps[next(i for i, x in enumerate(steps) if "id: ready" in x) + 1:]
    check(len(after) > 30 and all("if: ${{ !cancelled() && steps.ready.outcome == 'success' }}" in x for x in after), f"every step of GitHub's {job} job runs whatever the one before it did", len(after))

# ---------------------------------------------------------------- the edge of a day (y:dates)
print("the edge of a day")
touch = load("kit_touch_1910", BIN / "kit-touch")
D21 = dt.date(2026, 12, 21)
got = [touch.happened(s, D21, "15:00") for s in ("2026-12-20T23:59:00", "2026-12-21T14:59:00", "2026-12-21T15:00:00", "2026-12-21T15:01:00", "2026-12-22T00:00:00")]
check(got == [True, True, True, False, False] and touch.happened("2026-12-21T23:59:00", D21, "00:00", pinned=True) and not touch.happened("2026-12-22T00:00:00", D21, "23:59", pinned=True),
      "kit-touch: later today hasn't happened yet, the hour itself has, and tomorrow never has", got)
ppmx = load("kit_ppmx_1910", BIN / "kit-ppmx")
got = [ppmx.token_note(D21 + dt.timedelta(days=n), D21) for n in (15, 14, 1, 0, -1)]
check(got[0] == "" and "within two weeks" in got[1] and "within two weeks" in got[2] and "expires today" in got[3] and "expires today" in got[4],
      "kit-ppmx: a token is spoken of from fourteen days before its last day, and as today's on the day", got)
import kit_calcache  # noqa: E402

home, kit = new_kit()
E2 = lambda day, title: {"title": title, "start": f"{day}T10:00:00", "end": f"{day}T11:00:00"}  # noqa: E731
put(kit / ".install/cache/calendar-2026-12-21.json", json.dumps({"saved": "2026-12-21T06:00:00", "covers_from": "2026-12-21", "covers_to": "2026-12-22", "events": [E2("2026-12-21", "Monday's"), E2("2026-12-22", "Tuesday's")]}))
keep_today = os.environ.get("KIT_TODAY")
try:
    seen = {}
    for day in ("2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"):
        os.environ["KIT_TODAY"] = day
        evs, _label, kind = kit_calcache.lookup(kit)
        seen[day] = ([e["title"] for e in evs], kind)
finally:
    os.environ.pop("KIT_TODAY", None)
    if keep_today:
        os.environ["KIT_TODAY"] = keep_today
check(seen["2026-12-21"] == (["Monday's"], "cache") and seen["2026-12-22"] == (["Tuesday's"], "cache") and seen["2026-12-20"][1] != "cache" and seen["2026-12-23"][1] != "cache",
      "the calendar's kept copy answers for the days it covers and no other: not the day before it was saved, nor the day after it ends", seen)
import deliver  # noqa: E402

home, kit = new_kit()
keep = (deliver.SHARED, deliver.merge_receipt, deliver.receipt_sides)
merged = []
try:
    deliver.SHARED, deliver.merge_receipt, deliver.receipt_sides = kit / ".install/shared", lambda p, sides, job=None: merged.append(sorted(sides)) or False, lambda job, sent: {}
    for when, made, want in (("2026-12-21", "2026-12-21T07:00:00", 1), ("2026-12-20", "2026-12-21T07:00:00", 0), ("2026-12-21", "2026-12-20T23:59:00", 0)):
        del merged[:]
        put(kit / ".install/logs/delivery-morning.json", json.dumps({"date": when}))
        os.environ["KIT_TODAY"] = "2026-12-21"
        deliver.later({"mode": "morning", "made": made, "id": "j1"}, {})
        check(len(merged) == want, f"the deliverer: a side that went later counts on the day of its run only (receipt of {when}, job made {made[:10]})", merged)
finally:
    deliver.SHARED, deliver.merge_receipt, deliver.receipt_sides = keep
    os.environ.pop("KIT_TODAY", None)
    if keep_today:
        os.environ["KIT_TODAY"] = keep_today
import doctor  # noqa: E402

home, kit = new_kit()
keep = (doctor.LOGS, doctor.add)
said = []
try:
    doctor.LOGS, doctor.add = kit / ".install/logs", lambda level, name, detail="": said.append((level, name))
    for back, want in ((2, True), (3, False)):
        del said[:]
        put(kit / ".install/logs/mail.log", f"{D21 - dt.timedelta(days=back)} 07:00 quick inbox unavailable (no-access)\n")
        os.environ["KIT_TODAY"] = "2026-12-21"
        doctor.check_mail_index()
        check(bool(said) == want, f"the doctor: a mail failure {back} days old is {'still' if want else 'no longer'} recent", said)
finally:
    doctor.LOGS, doctor.add = keep
    os.environ.pop("KIT_TODAY", None)
    if keep_today:
        os.environ["KIT_TODAY"] = keep_today

if (REPO / ".github/scripts/mutate.py").is_file():
    sys.path.insert(0, str(REPO / ".github/scripts"))
    import mutate  # noqa: E402

    M = lambda line, green: {"line": line, "what": "== became !=", "code": "x == 1", "green": green}  # noqa: E731
    rep_ = [{"file": "shared/a.py", "tried": 4, "noticed": 2, "missed": [M(3, ["test_a.py"]), M(9, [])], "timed_out": [{"line": 5, "what": "3 became 4", "code": "n > 3", "tests": ["test_slow.py"]}], "invalid": 1}]
    t = mutate.tally(rep_, 7, 13)
    check(t == {"noticed": 2, "missed": 1, "no_test": 1, "timed_out": 1, "invalid": 1, "untried": 7, "planned": 13, "adds_up": True} and not mutate.tally(rep_, 7, 14)["adds_up"],
          "X42: every planned mistake is counted under how it ended, and the counts add up to the plan or say they don't", t)
    text = mutate.notes(rep_, 4, 2, 7, 0, "v9", 13)
    check("13 small mistakes planned" in text and "No test noticed this one" in text and "tried against nothing" in text and "ran out of time" in text
          and "line 9" not in text.split("tried against nothing")[0], "X42: one with no test to run against isn't listed among the ones a test missed", text)
    night = (REPO / ".github/workflows/nightly.yml").read_text(encoding="utf-8")
    check("--hours 4" in night and "adds_up" in night and "schedule:" in night, "the night's run gives the mistakes hours, and fails when the count doesn't add up")

# ---------------------------------------------------------------- new rules, offered and never taken (y:askrules)
print("an offer")
home, kit = new_kit()
sj = home / ".claude/settings.json"
put(sj, json.dumps({"permissions": {"allow": ["Bash(git status)"], "ask": [], "deny": []}}, indent=2) + "\n")
was = sj.read_text()
r = run(home, "kit-permissions", "offer", "--json")
doc = json.loads(r[1]) if r[0] == 0 else {}
offer = doc.get("offer", [])
kinds = {x["kind"] for x in offer}
check(r[0] == 0 and kinds == {"ask", "reading"} and doc["new"] == len(offer) > 10 and all(x["before"] and x["after"] and x["command"] for x in offer) and all(x["writes"] == (x["kind"] == "ask") for x in offer)
      and sj.read_text() == was, "the offer lists Kit's ask rules and reading forms your settings lack, each with before, after, its command and whether it writes; nothing is added", (r[0], r[2][-300:], len(offer)))
a1 = next(x for x in offer if x["kind"] == "ask")
r1 = next(x for x in offer if x["kind"] == "reading")
r = run(home, "kit-permissions", "offer", "--add", f"{a1['n']},{r1['n']}")
check(r[0] == 0 and "Would add" in r[1] and "Nothing was changed" in r[1] and sj.read_text() == was, "without --yes it only shows them", r)
r = run(home, "kit-permissions", "offer", "--add", f"{a1['n']},{r1['n']}", "--yes", XPC_SERVICE_NAME="com.example.kit.morning")
check(r[0] != 0 and sj.read_text() == was, "a scheduled run adds nothing", r)
r = run(home, "kit-permissions", "offer", "--add", f"{a1['n']},{r1['n']}", "--yes")
now = json.loads(sj.read_text())["permissions"]
copies = list((kit / ".install/backups").glob("*-before-offer*/settings.json"))
check(r[0] == 0 and a1["rule"] in now["ask"] and r1["rule"] in now["allow"] and "Bash(git status)" in now["allow"] and len(copies) == 1 and copies[0].read_text() == was,
      "the ones chosen go on the ask list and the allow list, after a copy of the file as it was", r)
no = next(x for x in offer if x["kind"] == "reading" and x["rule"] != r1["rule"])
r = run(home, "kit-permissions", "offer", "--no", str(no["n"]))
r2 = run(home, "kit-permissions", "offer", "--declined")
check(r[0] == 0 and no["rule"] in r2[1], "a no is kept, and can be looked at again", (r, r2))
r = run(home, "kit-permissions", "offer", "--json")
again = json.loads(r[1]) if r[0] == 0 else {}
b = run(home, "kit-permissions", "offer", "--brief")
check(again.get("new") == 0 and again.get("offer") == [] and again.get("could_add", 0) >= len(offer) - 3 and b[1] == "", "asked a second time, nothing is offered twice, and the one line after an update says nothing", (again, b))
every = json.loads(run(home, "kit-permissions", "offer", "--all", "--json")[1])["offer"]
check(a1["rule"] not in [x["rule"] for x in every] and r1["rule"] not in [x["rule"] for x in every] and no["rule"] in [x["rule"] for x in every], "--all shows what could still be added: not what was, and the no among them")
r = run(home, "kit-permissions", "offer", "--again", "1")
again = json.loads(run(home, "kit-permissions", "offer", "--json")[1])
check(r[0] == 0 and [x["rule"] for x in again["offer"]] == [no["rule"]], "a no taken back is on offer again", (r, again))
home, kit = new_kit()
put(home / ".claude/settings.json", json.dumps({"permissions": {"allow": [], "ask": [], "deny": []}}))
b = run(home, "kit-permissions", "offer", "--brief")
check(b[0] == 0 and "Nothing was added" in b[1] and "kit-permissions offer" in b[1] and b[1].count("\n") == 1, "after an update, one line says there's something new to look at", b)

# ---------------------------------------------------------------- the ideas (z71, z73, z74, z07, z08, z19, z23)
print("what changed for you")
home, kit = new_kit()
put(kit / ".install/CHANGELOG.md", "# Changelog\n\n## [9.9.1] - 2026-12-20\n\n### Added\n- `kit-lent due` lists what's owed back this week.\n- `kit-plants` waters nothing.\n\n### Fixed\n"
    "- `kit-expiry` counted a renewal twice. It counts it once.\n- `kit-lent returns` showed a row twice.\n- `kit-never-used` did a thing.\n\n## [9.9.0] - 2026-11-01\n\n### Fixed\n- `kit-lent` older.\n")
ts = lambda d: int(dt.datetime(2026, 12, d, 12).timestamp())  # noqa: E731
put(home / ".zsh_history", "".join(f": {ts(d)}:0;{c}\n" for d, c in ((1, "kit-lent list"), (2, "kit-lent list && kit-expiry"), (3, "kit-lent returns"), (5, "ls"))) + f": {int(dt.datetime(2026, 10, 1).timestamp())}:0;kit-plants\n")
r = run(home, "kit-whatsnew", "--for-you", "--json", HISTFILE="")
d = json.loads(r[1]) if r[0] == 0 else {}
got = [(x["kind"], x["command"], x["times"]) for x in d.get("for_you", [])]
check(d.get("version") == "9.9.1" and got == [("Fixed", "kit-lent", 3), ("Fixed", "kit-expiry", 1), ("Added", "kit-lent", 3)] and d.get("others") == 2,
      "z71: the newest release's changes to the commands you used in the month before, what changed an answer first and the most used first", (r[0], got, d.get("others"), r[2][-300:]))
r = run(home, "kit-whatsnew", "--for-you", HISTFILE="")
check(r[0] == 0 and r[1].index("Fixed:") < r[1].index("kit-lent (3 times)") < r[1].index("kit-expiry (1 time)") and "2 more changes name no command you used" in r[1], "z71: and in words", r)
check(run(home, "kit-whatsnew", "--for-you", "--release", "9.9.0", "--json", HISTFILE="")[1].count('"for_you": []') == 1 and run(home, "kit-whatsnew", "--release", "9.9.0")[0] == 2,
      "z71: an older release is set against its own month before; --release alone is refused")

import kit_examples  # noqa: E402
import kit_leftbehind  # noqa: E402

heavy = kit_examples.heaviest("import time: self [us] | cumulative | imported package\nimport time:       100 |        100 |   _io\nimport time:       500 |       9000 | kit_big\nimport time:       200 |       200 |   kit_inner\n"
                              "import time:       300 |       4000 | json\nimport time:        50 |         50 | site\nimport time:       10 |       1000 | os\nimport time:       10 |        500 | re\n")
check(heavy == [("kit_big", 9.0), ("json", 4.0), ("os", 1.0)], "z73: the parts that cost a start most are the ones loaded at the top, each with what it loads itself", heavy)
r = run(home, "kit-commands", "slow", "kit-lent", "kit-brieflint", "--json")
d = json.loads(r[1]) if r[1].strip().startswith("{") else {}
check(d.get("timed") == 2 and all(x["ms"] > 0 and x["costly"] and len(x["costly"]) <= 3 for x in d.get("slowest", [])) and d["slowest"][0]["ms"] >= d["slowest"][1]["ms"],
      "z73: kit-commands slow gives the slowest first, each with what costs it most", (r[0], r[1][:300], r[2][-300:]))
table = {"kit-a": {"runs": 5, "steps": 40, "files": [["lent.json", ["replaced"]]]}, "kit-b": {"runs": 3, "files": [["notes.md", ["in place"]]], "gaps": [["list.json", ["empty"]]]}, "kit-c": {"runs": 2, "files": []}}
got = {n: kit_leftbehind.stopped(n, table) for n in ("kit-a", "kit-b", "kit-c", "kit-never")}
check("never half" in got["kit-a"]["words"][0] and got["kit-b"]["half"] == ["notes.md"] and "could leave half of notes.md" in got["kit-b"]["words"][0] and "list.json was empty" in got["kit-b"]["words"][0]
      and "nothing of yours is touched" in got["kit-c"]["words"][0] and got["kit-never"]["seen"] == 0 and "isn't known" in got["kit-never"]["words"][0],
      "z74: what a command leaves if it's stopped part-way, in a sentence: never half, half of what, nothing, or not known", {n: g["words"][0] for n, g in got.items()})
r = run(home, "kit-commands", "show", "kit-lent")
r2 = run(home, "kit-commands", "show", "kit-lent", "--json")
check(r[0] == 0 and "If it's stopped part-way:" in r[1] and "kit-commands leaves kit-lent" in r[1] and "stopped" in json.loads(r2[1]), "z74: and a command's own page says it", r[1][-600:])

print("the same question from two people")
home, kit = new_kit()
A = lambda *a, today="2026-12-21": run(home, "kit-answers", *a, today=today)  # noqa: E731
r1 = A("match", "When does the parking permit renew for the downtown office?", "--from", "Ana", today="2026-12-15")
r2 = A("match", "When does the downtown office parking permit renew?", "--from", "Bo", today="2026-12-17")
check(r1[0] == 1 and "asked much the same" not in r1[1] and r2[0] == 1 and "Ana asked much the same this week" in r2[1] and "one answer would do for both" in r2[1] and "kit-answers keep" in r2[1],
      "z07: the second person to ask the same thing in a week is told of the first, with an offer to keep one answer", (r1, r2))
r3 = A("twice", today="2026-12-18")
check(r3[0] == 1 and "Ana and Bo asked much the same" in r3[1] and "No answer is kept for it" in r3[1], "z07: kit-answers twice lists it", r3)
A("keep", "When does the downtown office parking permit renew?", "--answer", "Every 1 March, at the front desk.", "--source", "the facilities page", today="2026-12-18")
r4 = A("match", "When does the parking permit for the downtown office renew?", "--from", "Cy", today="2026-12-19")
r5 = A("twice", today="2026-12-19")
check(r4[0] == 0 and "Every 1 March" in r4[1] and "asked much the same this week: the one answer goes to all of them" in r4[1] and "One answer for all of them" in r5[1], "z07: once an answer is kept, it's the one answer for everyone who asked", (r4, r5))
r6 = A("twice", today="2027-01-20")
check(r6[0] == 0 and "Nobody asked the same thing" in r6[1], "z07: a week on, it's no longer two people in one week", r6)

print("travel, held")
home, kit = new_kit()
put(kit / "memory/context/places.md", "# Places\n\n## Places\n- Home: home\n- Office: office, 100 Main St\n- Clinic: clinic\n\n## Drives\n- Home to Office: 30\n- Office to Clinic: 20\n- Clinic to Home: 25\n")
cal = kit / "cal.json"
put(cal, json.dumps([{"title": "Standup", "start": "2026-12-22T09:00", "end": "2026-12-22T10:00", "location": "Office", "attendees": 3},
                     {"title": "Check-up", "start": "2026-12-22T10:15", "end": "2026-12-22T11:00", "location": "Clinic", "attendees": 2},
                     {"title": "Call", "start": "2026-12-22T13:00", "end": "2026-12-22T13:30", "location": "Teams", "attendees": 2}]))
r = run(home, "kit-meetload", "travel", "--holds", "--from", "2026-12-22", "--days", "1", "--json", str(cal), "--as-json", today="2026-12-21", TRAVEL_BUFFER_MIN="10")
hs = json.loads(r[1])["holds"] if r[0] == 0 else []
got = [(h["from"], h["to"], h["starts"], h["ends"], h["fits"]) for h in hs]
check(got == [("Home", "Office", "08:20", "09:00", True), ("Office", "Clinic", "09:45", "10:15", False), ("Clinic", "Home", "11:00", "11:35", True)],
      "z08: each drive is a hold, out and back, and one that starts before the appointment before it ends is marked", (got, r[2][-300:]))
r = run(home, "kit-meetload", "travel", "--holds", "--from", "2026-12-22", "--days", "1", "--json", str(cal), "--draft", today="2026-12-21", TRAVEL_BUFFER_MIN="10")
ics = kit / "briefs/drafts/travel-holds-2026-12-22.ics"
check(r[0] == 0 and "DOESN'T FIT" in r[1] and ics.is_file() and ics.read_text().count("BEGIN:VEVENT") == 3 and "SUMMARY:Drive: Home to Office" in ics.read_text() and "put nothing on your calendar" in r[1],
      "z08: --draft writes them as a calendar file to open; nothing is put on a calendar", r)

print("the answer changed")
home, kit, lib = new_kit(library=True)
put(lib / "artifacts/orders/ia-v1.md", "# IA Orders\n\n## Recovery\n\nThe RTO is 4 hours. Logs are retained for 90 days.\n")
put(lib / "artifacts/billing/gds.md", "# GDS Billing\n\n## Recovery\n\nRTO: 4 hours. Audit logs are kept for 3 months.\n")
r = run(home, "kit-precedent", "answers", "--moved", today="2026-11-20")
check(r[0] != 0 and "no earlier month's answers are kept yet" in r[2], "z19: with no month kept, it says so and how to keep one", r)
r = run(home, "kit-precedent", "keep-answers", today="2026-11-20")
kept = kit / ".install/state/answers-by-month/2026-11.json"
check(r[0] == 0 and kept.is_file() and (kept.parent / ".gitignore").read_text() == "*\n" and "RTO" in json.loads(kept.read_text())["answers"], "z19: a month's answers are kept, out of the folder's history", r)
r = run(home, "kit-precedent", "answers", "--moved", today="2026-12-21")
check(r[0] == 0 and "No question's answers have moved since November 2026" in r[1], "z19: nothing moved, said plainly", r)
put(lib / "artifacts/billing/gds.md", "# GDS Billing\n\n## Recovery\n\nRTO: 8 hours. Audit logs are kept for 3 months.\n")
put(lib / "artifacts/reports/gds.md", "# GDS Reports\n\n## Recovery\n\nLogs are retained for 1 year.\n")
r = run(home, "kit-precedent", "answers", "--moved", "--json", today="2026-12-21")
got = {g["subject"]: g for g in json.loads(r[1])["moved"]} if r[0] == 0 else {}
check(set(got) == {"RTO", "retention"} and [(d["file"], bool(d["was"]), bool(d["now"])) for d in got["RTO"]["by"]] == [("artifacts/billing/gds.md", True, True)]
      and [(d["file"], bool(d["was"])) for d in got["retention"]["by"]] == [("artifacts/reports/gds.md", False)],
      "z19: a question whose answers moved, and the document that moved them: one that says something else now, and a new one", (r[0], got, r[2][-300:]))
r = run(home, "kit-precedent", "answers", "--moved", today="2026-12-21")
check(r[0] == 1 and "RTO: was" in r[1] and "artifacts/billing/gds.md:" in r[1] and "new, and says" in r[1], "z19: and in words, with an exit that says something moved", r)

print("still fine, by portfolio")
import kit_still  # noqa: E402

home, kit = new_kit()
P = lambda name, portfolio, manager, **k: dict({"name": name, "status": "On track", "status_code": 0, "progress": "40%", "finish": "2027-03-01", "start": "2026-09-01", "manager": manager, "portfolio": portfolio}, **k)  # noqa: E731
snap = {"projects": {"1": P("Alpha", "Payments", "Ana Ruiz"), "2": P("Beta", "Payments", "Ana Ruiz"), "3": P("Gamma", "Payments", "Bo Chen"), "4": P("Delta", "Risk", "Bo Chen"),
                     "5": P("Moving", "Risk", "Cy Diaz"), "6": P("Trouble", "Risk", "Cy Diaz", status="At risk", status_code=1)}, "key_dates": {}}
for day, prog in (("2026-11-30", "10%"), ("2026-12-07", "20%"), ("2026-12-14", "30%"), ("2026-12-21", "40%")):
    doc = json.loads(json.dumps(snap))
    doc["projects"]["5"]["progress"] = prog
    put(kit / f"briefs/ppmx/pulse-{day}.json", json.dumps(doc))
os.environ["KIT_DIR"] = str(kit)
rep_s = kit_still.find(kit_still.snapshots(kit / "briefs/ppmx"), 3, dt.date(2026, 12, 21), kit, {})
m = kit_still.most(rep_s)
line = kit_still.most_line(rep_s)
check(m == {"still": 4, "portfolio": ("Payments", 3), "manager": ("Ana Ruiz", 2)} and line.startswith("[work] Reported fine and not moving") and "4 projects, 3 in the Payments portfolio and 2 managed by Ana Ruiz" in line,
      "z23: the projects that haven't moved, added up: the portfolio and the manager with the most, in one work line", (m, line))
one = dict(rep_s, still=rep_s["still"][:1])
check(kit_still.most_line(one) == "" and kit_still.most(dict(rep_s, still=[rep_s["still"][0], rep_s["still"][2]]))["portfolio"] is None, "z23: one project alone, or none sharing a portfolio, makes no line")
r = run(home, "kit-ppmx", "still", "--line", today="2026-12-21")
check(r[0] == 0 and r[1].strip() == line, "z23: kit-ppmx still --line prints it", r)

done("1.9.10 review")
