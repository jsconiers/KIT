#!/usr/bin/env python3
"""kit_ledger holds (1.8.40): one change to a ledger, from its read to its save, at a time. A second writer that
reads while the first is between its read and its save waits its turn and then reads what the first saved, so two
additions made at once both stay, each with its own ID. A wait that runs out stops with a message and changes
nothing; a plain read never waits; a holder that crashes lets go; holding twice in one command is fine; a desk's
commands take turns, so a desk with two ledgers can't wait on itself; the short lock for a file that isn't a
ledger (the phone's prayer inbox) is shared; and the rehearsal reads, saves, and compares copies, never the
ledgers. Made-up data only, in a throwaway Kit folder.

Run: python3 tests/test_ledger_hold.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
SHARED = HERE.parent / "shared"
sys.path.insert(0, str(SHARED))
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp())
kit = tmp / "kit"
kit.mkdir()
os.environ["KIT_DIR"] = str(kit)
os.environ.pop("KIT_LEDGER_WAIT", None)
import kit_ledger as kl  # noqa: E402

led = kit / "desk" / "records.json"
other = kit / "desk" / "evidence.json"
marks = tmp / "marks"
marks.mkdir()

WRITER = r'''
import json, os, pathlib, sys, time
sys.path.insert(0, sys.argv[1])
import kit_ledger as kl
led, mark = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
pause, name, desk = float(sys.argv[4]), sys.argv[5], sys.argv[6]
start = time.monotonic()
d = kl.load(led, {"records": []}, desk=desk, for_update=True)
waited = time.monotonic() - start
mark.write_text("held")
time.sleep(pause)
if name == "crash":
    os._exit(1)
if name != "-":
    d["records"].append({"id": kl.next_id(d, "C", "records"), "who": name})
    kl.save(led, d, desk=desk)
print(json.dumps({"waited": round(waited, 2)}))
'''


def writer(name, pause, mark, path=led, desk="kit-test", wait=None):
    env = dict(os.environ)
    if wait is not None:
        env["KIT_LEDGER_WAIT"] = str(wait)
    return subprocess.Popen([sys.executable, "-c", WRITER, str(SHARED), str(path), str(mark), str(pause), name, desk],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)


def wait_for(mark, limit=20):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if mark.exists():
            return True
        time.sleep(0.02)
    return False


# 1. A second writer paused between read and save: the other waits, then reads what it saved. Both stay.
a = writer("first", 1.5, marks / "a")
check(wait_for(marks / "a"), "the first writer holds the ledger")
b = writer("second", 0, marks / "b")
time.sleep(0.4)
check(not (marks / "b").exists(), "the second writer waits while the first is between its read and its save")
out_a, err_a = a.communicate(timeout=30)
out_b, err_b = b.communicate(timeout=30)
got = json.loads(led.read_text())
check(a.returncode == 0 and b.returncode == 0, "both writers finish", err_a + err_b)
check([r["who"] for r in got["records"]] == ["first", "second"], "two additions made at once both stay", got)
check([r["id"] for r in got["records"]] == ["C1", "C2"] and got["last_id"] == 2,
      "each with its own ID: the second reads the first's save and takes the next", got)
check(json.loads(out_b)["waited"] >= 0.8, "the second one waited its turn", out_b)

# 2. A plain read never waits: it's back while the other still holds the ledger (no stopwatch since 1.9.9).
a = writer("-", 3, marks / "c")
wait_for(marks / "c")
plain = kl.load(led, {"records": []}, desk="kit-test")
check(a.poll() is None and len(plain["records"]) == 2, "a plain read doesn't wait for a hold")
a.communicate(timeout=30)

# 3. A wait that runs out: LedgerBusy, a message naming the ledger, exit 1, and the ledger as it was.
before = led.read_bytes()
a = writer("-", 3, marks / "d")
wait_for(marks / "d")
b = writer("late", 0, marks / "e", wait=0.5)
out_b, err_b = b.communicate(timeout=30)
a.communicate(timeout=30)
check(b.returncode == 1 and os.path.join("desk", "records.json") + " is in use by another Kit command" in err_b
      and "Nothing was changed" in err_b and "Traceback" not in err_b, "a wait that runs out stops with a message",
      err_b)
check(led.read_bytes() == before, "and the ledger is exactly as it was")
check(issubclass(kl.LedgerBusy, kl.LedgerError) and issubclass(kl.LedgerBusy, SystemExit),
      "LedgerBusy is a LedgerError, so desks stop on it as on any ledger problem")

# 4. A holder that crashes lets go at once.
a = writer("crash", 0.2, marks / "f")
wait_for(marks / "f")
a.communicate(timeout=30)
b = writer("after a crash", 0, marks / "g", wait=2)
out_b, err_b = b.communicate(timeout=30)
check(b.returncode == 0 and json.loads(out_b)["waited"] < 1.5, "a crashed holder's hold ends with it", err_b)
check(json.loads(led.read_text())["records"][-1]["id"] == "C3", "and nothing the crash didn't save is in the ledger")

# 5. In one command: holding twice, and edit() on a held ledger, neither waits nor lets go early.
d1 = kl.load(led, {"records": []}, desk="kit-test", for_update=True)
d2 = kl.load(led, {"records": []}, desk="kit-test", for_update=True)
check(kl.held(led), "a second for_update read in the same command doesn't wait on the first")
with kl.edit(led, {"records": []}, desk="kit-test") as d:
    d["records"].append({"id": kl.next_id(d, "C", "records"), "who": "edit"})
check(kl.held(led), "edit() on a ledger the command already holds leaves the hold in place")
kl.release()
check(not kl.held(led), "release() lets go of everything")
with kl.edit(other, {"records": []}, desk="kit-test") as d:
    check(kl.held(other), "edit() holds the ledger for its block")
check(not kl.held(other) and not kl._HELD, "and lets go when the block ends")

# 6. A desk's commands take turns: a second ledger of the same desk waits; another desk's doesn't.
a = writer("-", 1.5, marks / "h")
wait_for(marks / "h")
b = writer("same desk", 0, marks / "i", path=other)
c = writer("other desk", 0, marks / "j", path=kit / "elsewhere" / "list.json", desk="kit-other")
out_c, _ = c.communicate(timeout=30)
out_b, _ = b.communicate(timeout=30)
a.communicate(timeout=30)
check(json.loads(out_b)["waited"] >= 0.8, "the same desk's other ledger waits its turn (no desk waits on itself)",
      out_b)
check(json.loads(out_c)["waited"] < 0.8, "another desk's ledger doesn't wait", out_c)

# 7. The short shared lock for a file that isn't a ledger (the phone's prayer inbox).
inbox = kit / ".install" / "inbox" / "prayer.jsonl"
inbox.parent.mkdir(parents=True)
LOCKER = r'''
import sys, time, pathlib
sys.path.insert(0, sys.argv[1])
import kit_ledger as kl
with kl.locked(pathlib.Path(sys.argv[2]), desk="kit-test"):
    pathlib.Path(sys.argv[3]).write_text("held")
    time.sleep(1.2)
'''
a = subprocess.Popen([sys.executable, "-c", LOCKER, str(SHARED), str(inbox), str(marks / "k")], env=dict(os.environ))
wait_for(marks / "k")
t0 = time.monotonic()
with kl.locked(inbox, desk="kit-test"):
    waited = time.monotonic() - t0
a.wait(timeout=30)
check(waited >= 0.6, "a second taker of the inbox lock waits for the first", waited)

# 8. A save never goes over a change made since this command read the ledger (one that didn't hold it).
third = kit / "desk" / "third.json"
mine = kl.load(third, {"records": []}, desk="kit-test")
kl.save(third, {"records": [{"id": "C1", "who": "someone else"}], "last_id": 1}, desk="kit-test")   # as if another
kl._READ.clear()                                                                                        # command
mine = kl.load(third, {"records": []}, desk="kit-test")
third.write_text(json.dumps({"records": [{"id": "C1", "who": "someone else"}, {"id": "C2", "who": "theirs"}],
                             "last_id": 2}))
mine["records"].append({"id": "C2", "who": "mine"})
try:
    kl.save(third, mine, desk="kit-test")
    raised = ""
except kl.LedgerConflict as e:
    raised = str(e)
check(os.path.join("desk", "third.json") + " was changed by another Kit command after this one read it" in raised
      and "Nothing was saved" in raised, "a save over a change made since the read is refused", raised)
check([r["who"] for r in json.loads(third.read_text())["records"]] == ["someone else", "theirs"],
      "and the other command's change stays")
again = kl.load(third, {"records": []}, desk="kit-test")
again["records"].append({"id": kl.next_id(again, "C", "records"), "who": "mine"})
kl.save(third, again, desk="kit-test")
again["records"].append({"id": kl.next_id(again, "C", "records"), "who": "mine too"})
kl.save(third, again, desk="kit-test")
check([r["id"] for r in json.loads(third.read_text())["records"]] == ["C1", "C2", "C3", "C4"],
      "run again, it saves; and a command that saves twice isn't stopped by its own first save")
blind = kit / "desk" / "blind.json"
blind.write_text("{}")
kl.save(blind, {"n": 1}, desk="kit-test")
check(json.loads(blind.read_text()) == {"n": 1}, "a file this command never read is saved as before")

# 9. The rehearsal: copies read for update, saved, and read back; the ledgers untouched; nothing from inside printed.
good = kit / "church" / "list.json"
good.parent.mkdir(parents=True)
good.write_text(json.dumps({"last_id": 3, "requests": [{"id": "R1", "who": "Ann"}, {"id": "R3", "who": "Bo",
                            "follows": "R1"}], "budget": {"amount": 120.5}}, indent=2))
(kit / "church" / "list.json.prev").write_text("{}")
bad = kit / "church" / "broken.json"
bad.write_text("{not json")
(kit / "church" / "broken.json.prev").write_text("{}")
stamp = {p: (p.read_bytes(), p.stat().st_mtime) for p in (good, bad)}
r = subprocess.run([sys.executable, str(SHARED / "kit_ledger.py"), "rehearse", str(good), str(kit / "none.json")],
                   capture_output=True, text=True, env=dict(os.environ))
check(r.returncode == 0 and "church/list.json: ok, the same after the round trip" in r.stdout
      and "requests 2" in r.stdout and "counter last_id 3" in r.stdout and "1 link" in r.stdout
      and "1 balance figure" in r.stdout and "none.json: missing" in r.stdout, "rehearse: a good ledger", r.stdout)
check("Ann" not in r.stdout and "120" not in r.stdout, "and nothing from inside a ledger is printed")
r = subprocess.run([sys.executable, str(SHARED / "kit_ledger.py"), "rehearse", "--all", "--json"],
                   capture_output=True, text=True, env=dict(os.environ))
got = {x["path"]: x for x in json.loads(r.stdout)}
check(r.returncode == 1 and got.get("church/broken.json", {}).get("result") == "unreadable"
      and got.get("church/list.json", {}).get("result") == "ok" and got["church/list.json"]["previous_kept"],
      "rehearse --all: every ledger Kit has saved, an unreadable one failing it", r.stdout[-400:])
check(all(p.read_bytes() == b and p.stat().st_mtime == m for p, (b, m) in stamp.items()),
      "the ledgers themselves aren't touched by a rehearsal")
check(not (kit / ".install" / "logs" / "ledger-problems.json").exists() or "broken" not in
      (kit / ".install" / "logs" / "ledger-problems.json").read_text(), "and it notes nothing in the live Kit")

print()
print("ledger hold tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
