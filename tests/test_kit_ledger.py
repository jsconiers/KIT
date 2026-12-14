#!/usr/bin/env python3
"""kit_ledger (1.8.25): a missing ledger is new; one Kit can't read (bad JSON, empty, the wrong kind, unreadable)
stops with a message and is never saved over; each save keeps the copy before as NAME.prev through a unique
temporary file; IDs come from a counter that never goes down; edit() saves only when its block finishes; the
problem note doctor.py reads comes and goes with the file; and kit-answers, which keeps its pending proposals in a
ledger, stops on a bad one instead of starting over at proposal 1. Made-up data only.

Run: python3 tests/test_kit_ledger.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SHARED = HERE.parent / "shared"
sys.path.insert(0, str(SHARED))
fails = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp())
kit = tmp / "kit"
kit.mkdir()
os.environ["KIT_DIR"] = str(kit)
import kit_ledger as kl  # noqa: E402

led = kit / "desk" / "records.json"

# Missing: a fresh copy of the default each time (not the same object).
a = kl.load(led, {"records": []}, desk="kit-test")
a["records"].append(1)
check(kl.load(led, {"records": []}, desk="kit-test") == {"records": []}, "a missing ledger is a new one, a fresh copy")

# A save makes the file owner-only, with no .prev the first time, and no temporary files left.
kl.save(led, {"records": [{"id": "C1"}], "last_id": 1}, desk="kit-test")
check(json.loads(led.read_text()) == {"records": [{"id": "C1"}], "last_id": 1}, "save writes the ledger")
check(os.name == "nt" or oct(led.stat().st_mode & 0o777) == "0o600", "the ledger is owner-only")
check(not kl.previous(led).exists(), "no previous copy after the first save")
check(not [p for p in led.parent.iterdir() if p.name.endswith(".tmp")], "no temporary file left behind")

# The second save keeps the first as .prev.
kl.save(led, {"records": [{"id": "C1"}, {"id": "C2"}], "last_id": 2}, desk="kit-test")
check(json.loads(kl.previous(led).read_text())["last_id"] == 1, "the save before is kept as records.json.prev")
check(json.loads(led.read_text())["last_id"] == 2, "and the new one is in place")
check((led.parent / ".gitignore").read_text() == "*.prev\n", "a folder with no .gitignore gets one for *.prev")
own = kit / "private" / "notes.json"
own.parent.mkdir()
(own.parent / ".gitignore").write_text("*\n")
kl.save(own, {"n": 1})
kl.save(own, {"n": 2})
check((own.parent / ".gitignore").read_text() == "*\n", "a folder's own .gitignore is left as it is")

# Bad files: each stops with a message naming the file, and the bytes stay exactly as they were.
cases = {
    "bad JSON": (b'{"records": [ {"id": "C1"} ', "isn't valid JSON (line 1"),
    "empty": (b"", "is empty"),
    "only spaces": (b"  \n", "is empty"),
    "a list where an object belongs": (b'[{"id": "C1"}]', "holds a list where an object belongs"),
    "not UTF-8": (b'{"records": ["\xff\xfe"]}', "isn't UTF-8 text"),
}
for name, (raw, why) in cases.items():
    led.write_bytes(raw)
    try:
        kl.load(led, {"records": []}, desk="kit-test")
        check(False, f"{name}: load stops")
    except kl.LedgerError as e:
        msg = str(e)
        check(why in msg and "desk/records.json" in msg and msg.startswith("kit-test: "), f"{name}: {msg}")
        check("Nothing was changed" in msg and "records.json.prev" in msg, f"{name}: points to the copy before")
        check(isinstance(e, SystemExit), f"{name}: a SystemExit, so `except Exception` can't swallow it")
    check(led.read_bytes() == raw, f"{name}: the file is left exactly as it was")

# save() won't write over a file that isn't JSON, even when nothing loaded it first.
led.write_bytes(b"{oops")
try:
    kl.save(led, {"records": []}, desk="kit-test")
    check(False, "save over a bad file stops")
except kl.LedgerError as e:
    check("isn't valid JSON" in str(e), "save over a bad file stops: " + str(e))
check(led.read_bytes() == b"{oops", "and leaves it as it was")
check(json.loads(kl.previous(led).read_text())["last_id"] == 1, "and leaves the copy before alone")

# The problem note doctor.py reads: there while the file is bad, gone once it reads again.
probs = kl.problems(kit)
check(len(probs) == 1 and probs[0]["path"] == "desk/records.json" and probs[0]["desk"] == "kit-test"
      and "isn't valid JSON" in probs[0]["why"], f"the problem is noted: {probs}")
note = json.loads((kit / ".install/logs/ledger-problems.json").read_text())
check("records" not in json.dumps(note).replace("records.json", ""), "the note has the path and why, never the contents")
led.write_text('{"records": [], "last_id": 5}')
check(kl.problems(kit) == [] and not (kit / ".install/logs/ledger-problems.json").exists(),
      "fixed: doctor's list clears and the note goes")
led.write_bytes(b"[")
try:
    kl.load(led, {}, desk="kit-test")
except kl.LedgerError:
    pass
led.write_text('{"records": []}')
kl.load(led, {}, desk="kit-test")
check(not (kit / ".install/logs/ledger-problems.json").exists(), "a load that works clears its note too")

# A file that can't be read at all (not a missing one): stops, too.
if os.name != "nt" and os.geteuid() != 0:
    led.write_text('{"records": []}')
    os.chmod(led, 0)
    try:
        kl.load(led, {}, desk="kit-test")
        check(False, "an unreadable ledger stops")
    except kl.LedgerError as e:
        check("can't be read" in str(e), "an unreadable ledger stops: " + str(e))
    os.chmod(led, 0o600)

# IDs: from the stored counter, never back down, even after records are removed.
d = {"records": [{"id": "C1"}, {"id": "C2"}, {"id": "C3"}]}
check(kl.next_id(d, "C", "records") == "C4" and d["last_id"] == 4, "the next ID is past the highest there")
d["records"] = [{"id": "C1"}]  # C2 and C3 removed
check(kl.next_id(d, "C", "records") == "C5", "removed records' IDs aren't used again")
d2 = {"records": [{"id": "M9"}, {"id": "x"}, "not a record"], "last_id": "junk"}
check(kl.next_id(d2, "M", "records") == "M10", "odd entries and a bad counter are passed over")

# edit(): saved when the block finishes, not when it raises.
led2 = kit / "desk" / "plan.json"
with kl.edit(led2, {"items": []}, desk="kit-test") as d:
    d["items"].append("first")
check(json.loads(led2.read_text()) == {"items": ["first"]}, "edit saves when its block finishes")
try:
    with kl.edit(led2, {"items": []}, desk="kit-test") as d:
        d["items"].append("second")
        raise RuntimeError("stop")
except RuntimeError:
    pass
check(json.loads(led2.read_text()) == {"items": ["first"]}, "and saves nothing when the block raises")

# The command line: check changes nothing and says what it found.
bad = kit / "desk" / "bad.json"
bad.write_text("{")
r = subprocess.run([sys.executable, str(SHARED / "kit_ledger.py"), "check", str(led2), str(bad), str(kit / "none.json")],
                   capture_output=True, text=True)
check(r.returncode == 1 and "plan.json: ok" in r.stdout and "bad.json: isn't valid JSON" in r.stdout
      and "none.json: missing" in r.stdout, "kit_ledger.py check: " + r.stdout.strip().replace("\n", " | "))
check(bad.read_text() == "{", "check leaves the files alone")

# kit-answers keeps its pending proposals in a ledger: a bad one stops it rather than starting again at 1.
store = kit / ".install/state/answers/pending.json"
store.parent.mkdir(parents=True)
store.write_text('{"next": 7, "proposals": [ {"n": 6')
env = dict(os.environ, KIT_DIR=str(kit))
r = subprocess.run([sys.executable, str(SHARED / "bin" / "kit-answers"), "list"], capture_output=True, text=True, env=env)
check(r.returncode != 0 and "pending.json isn't valid JSON" in r.stderr and "Traceback" not in r.stderr,
      "kit-answers stops on a pending list it can't read: " + (r.stderr.strip() or r.stdout.strip())[:160])
check(store.read_text() == '{"next": 7, "proposals": [ {"n": 6', "and leaves the list as it was")

# doctor.py names a ledger Kit couldn't read, for the brief's health lines, and drops it once it reads again.
store.write_text('{"next": 7, "proposals": []}')
led.write_text("{")
try:
    kl.load(led, {}, desk="kit-test")
except kl.LedgerError:
    pass
import doctor  # noqa: E402
doctor.results.clear()
doctor.check_ledgers()
check(any(r[0] == "warn" and r[1] == "Ledger" and "desk/records.json isn't valid JSON" in r[2] and "kit-test" in r[2]
          for r in doctor.results), f"doctor names it: {doctor.results}")
led.write_text("{}")
doctor.results.clear()
doctor.check_ledgers()
check(not doctor.results, "and drops it once it reads again")

shutil_ok = True
try:
    import shutil
    shutil.rmtree(tmp)
except OSError:
    shutil_ok = False
print()
print("kit_ledger tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
