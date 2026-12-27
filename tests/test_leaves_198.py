#!/usr/bin/env python3
"""Kit 1.9.8: what a failure may leave. A command stopped dead at every step of its writing leaves each record as it was or as the
whole run leaves it, never half; the table of what each command changes (shared/data/leaves.json) agrees with real runs; and no
command writes a record in place. Throwaway Kits and made-up records.

Run: python3 tests/test_leaves_198.py
"""
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401
from halfway import stops  # noqa: E402
import kit_readtrace as rt  # noqa: E402

K = "Claude/Agents/kit/"
QUEUE = "# Queue\n\n## Pat\n\n- [ ] **Old item** (added 01-Nov-2026)\n\n## Kit\n\n## Waiting on others\n\n## Done\n"

# ---------- stopped at every step ----------
print("a command stopped dead at every step of its writing")


def kit_with(setup, library=False):
    got = new_kit(queue=QUEUE, library=library)
    (got[1] / ".install/shared/morning/config").write_text('OWNER_NAME="Pat"\n')
    for s in setup:
        r = run(got[0], *s)
        check(r[0] == 0, f"(setting up: {' '.join(s[:3])})", r[1] + r[2])
    return got


CASES = [
    ("a to-do added", [], "todo", ["Buy milk"], [K + "QUEUE.md"]),
    ("a to-do finished", [], "todo", ["done", "1"], [K + "QUEUE.md"]),
    ("something lent", [("kit-lent", "out", "Ladder", "--to", "Sam")], "kit-lent", ["out", "Drill", "--to", "Dana"], [K + "lent.json"]),
    ("a renewal with its cost: two files", [("kit-expiry", "add", "Domain", "--date", "2027-03-01", "--cost", "18.50")], "kit-expiry",
     ["add", "Licence", "--date", "2027-06-01", "--cost", "250"], [K + "expiry.json", K + "money/amounts.json"]),
    ("a return's refund", [("kit-lent", "returns", "add", "Boots", "--to", "Outdoor Co", "--by", "2026-12-10", "--refund", "40")], "kit-lent",
     ["returns", "add", "Lamp", "--to", "Home Store", "--by", "2026-12-12", "--refund", "61"], [K + "lent.json", K + "money/amounts.json"]),
    ("a decision written down", [("kit-decision-journal", "add", "First", "--chose", "x", "--write")], "kit-decision-journal",
     ["add", "Vendor B", "--chose", "B", "--why", "lead time", "--write"], [K + "decision-journal/journal.md"]),
    ("a handoff", [("kit-handoffs", "add", "Survey", "--to", "the surveyor", "--by", "2026-12-10", "--work")], "kit-handoffs",
     ["add", "Quote", "--to", "the vendor manager", "--by", "2026-12-12", "--work"], [K + "handoffs/work.json"]),
    ("a date to remember", [("kit-dates", "add", "Sam", "1990-05-12")], "kit-dates", ["add", "Dana", "1988-03-02"], [K + "dates.json"]),
    ("a book on the author's list", [("kit-author", "book", "add", "First Book")], "kit-author", ["book", "add", "Second Book"], [K + "author/books.json"]),
]
for what, setup, tool, args, records in CASES:
    home, kit = kit_with(setup)
    r = stops(home, BIN / tool, args, records)
    changed = [rel for rel in records if r["after"][rel] is not None]
    check(r["code"] == 0 and r["steps"] >= 3 and len(changed) == len(records), f"{what}: the whole run writes its record ({r['steps']} steps of writing)", (r["code"], r["err"], r["steps"]))
    check(not r["bad"], f"{what}: at no stop is a record half-written, empty or gone", r["bad"][:4])
    check(not r["stuck"], f"{what}: after a stop that changed nothing yet, the same command run again finishes as it does", r["stuck"][:3])

print("the ledgers this release moved to one-step saves")
home, kit, lib = kit_with([], library=True)
put(kit / "memory/context/decisions.md", "- **Folder:** `decisions/`\n")
put(kit / "memory/context/principles.md", "# Principles\n\n- **P1** Cloud first: ...\n- **P2** Buy before build\n- **P3** Secure by design\n")
put(lib / "decisions/ADR-0001-queue.md", "# ADR-0001 Queue\n\nDate: 2026-10-05\n")
put(lib / "decisions/ADR-0002-cache.md", "# ADR-0002 Cache\n\nDate: 2026-11-12\n")
rc, out, err = run(home, "kit-principles", "tag", "ADR-0001", "--applies", "P1")
ledger = next((p for p in lib.rglob("principles-ledger.json")), None)
check(rc == 0 and ledger is not None, "(setting up: the principles' ledger)", out + err)
if ledger is not None:
    r = stops(home, BIN / "kit-principles", ["tag", "ADR-0002", "--waives", "P2", "--why", "vendor lock-in"], [ledger.relative_to(home).as_posix()])
    check(r["code"] == 0 and not r["bad"] and not r["stuck"], "the principles' ledger: whole at every stop (1.9.7 wrote it over in place)", (r["bad"][:3], r["stuck"][:2], r["err"]))

print("the look itself")
home, kit = new_kit()
put(kit / "rec.json", '{"rows": ["a"]}')
bad = put(kit / "writes-in-place", "import json, os, pathlib, sys\np = pathlib.Path(os.environ['KIT_DIR']) / 'rec.json'\nd = json.loads(p.read_text())\nd['rows'].append(sys.argv[1])\np.write_text(json.dumps(d))\n")
r = stops(home, bad, ["b"], [K + "rec.json"])
check(r["steps"] == 1 and r["bad"] == [(1, K + "rec.json", "inside the step: empty")], "a made-up command that writes its record over in place is caught: a stop inside the write leaves it empty", r["bad"])
good = put(kit / "writes-whole", "import json, os, pathlib, sys\nsys.path.insert(0, " + repr(str(SHARED)) + ")\nimport kit_save\np = pathlib.Path(os.environ['KIT_DIR']) / 'rec.json'\nd = json.loads(p.read_text())\n"
           "d['rows'].append(sys.argv[1])\nkit_save.text(p, json.dumps(d))\n")
r = stops(home, good, ["b"], [K + "rec.json"])
check(r["steps"] == 2 and not r["bad"] and json.loads(r["after"][K + "rec.json"])["rows"] == ["a", "b"], "the same change through kit_save (a new file, then a rename) is whole at every stop", (r["steps"], r["bad"]))

# ---------- how a run wrote each file ----------
print("how each file was written, from a run")
steps = [("x", "/k/.a.json.1.2.tmp"), ("m", "/k/.a.json.1.2.tmp", "/k/a.json"), ("w", "/k/b.md"), ("a", "/k/log.txt"), ("x", "/k/.c.json.3.4.tmp"), ("r", "/k/old.txt"), ("w", "/k/t.txt"), ("r", "/k/t.txt"),
         ("m", "/k/d.json", "/k/d.json.prev")]
got = rt.how(steps)
check(got == {"replaced": ["/k/a.json", "/k/d.json.prev"], "inplace": ["/k/b.md"], "appended": ["/k/log.txt"], "removed": ["/k/d.json", "/k/old.txt"], "left": ["/k/.c.json.3.4.tmp"]},
      "replaced in one step, written in place, appended, removed, and a temporary file left; a file made and removed in the run is none of them", got)
home, kit = new_kit()
env = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}
env.update(HOME=str(home), KIT_DIR=str(kit), PYTHONUTF8="1", KIT_TODAY="2026-12-01")
subprocess.run([sys.executable, str(SHARED / "kit_readtrace.py"), str(tmp / "t.json"), str(BIN / "kit-lent"), "out", "Ladder", "--to", "Sam"], env=env, capture_output=True, timeout=120)
t = json.loads((tmp / "t.json").read_text(encoding="utf-8"))
check(str(kit / "lent.json") in t["replaced"] and str(kit / "lent.json") not in t["inplace"] and not t["left"], "a real command's trace says its ledger was replaced in one step, and nothing temporary was left", {k: t[k][:4] for k in ("replaced", "inplace", "left")})

# ---------- the table: what each command left, in a run of every test with each program listened to ----------
print("the table")
import kit_leftbehind as lb  # noqa: E402

table = lb.load()
check(len(table) >= 150 and all(isinstance(e.get("runs"), int) and e["runs"] > 0 and isinstance(e.get("files"), list) for e in table.values())
      and all(isinstance(r, list) and len(r) in (2, 3) and isinstance(r[0], str) and r[1] and set(r[1]) <= {"replaced", "in place", "appended", "removed", "made", "database"} for e in table.values() for r in e["files"]),
      "shared/data/leaves.json has a row for each program the tests ran: its runs, and each file it changed with how", len(table))
risky = {n: [r[0] for r in lb.halves(e)] for n, e in table.items() if lb.halves(e)}
check(not risky, "no command writes a record over itself: a stop mid-write would leave half of it (use kit_save, which writes beside it and swaps in one step)", risky)
check(not any(str(tmp) in r[0] or "/tmp/" in r[0] or "kit-small197" in r[0] for e in table.values() for r in e["files"]), "no row carries a path from the computer the table was made on")
lent = table.get("kit-lent", {"files": []})
check(any(r[0] == "lent.json" and "replaced" in r[1] for r in lent["files"]) and any(r[0] == "money/amounts.json" and "replaced" in r[1] for r in lent["files"]),
      "a real row: kit-lent replaces its list, and the amounts in money/, each in one step", lent["files"][:8])
home, kit = new_kit()
rc, out, err = run(home, "kit-commands", "leaves")
check(rc == 0 and f"{len(table)} programs were listened to as the tests ran them. None writes a record in place" in out and "kit-commands leaves NAME" in out, "kit-commands leaves: the count, and that none writes a record in place", out + err)
rc, out, err = run(home, "kit-commands", "leaves", "kit-lent")
check(rc == 0 and out.startswith("kit-lent: what it changed in ") and "  lent.json: replaced" in out and "never half" in out, "one command's rows", out + err)
rc, out, err = run(home, "kit-commands", "leaves", "kit-lent", "--json")
check(rc == 0 and json.loads(out)["kit-lent"]["runs"] == lent["runs"], "the same rows as JSON")
rc, out, err = run(home, "kit-commands", "leaves", "kit-nope")
check(rc == 1 and "no rows for 'kit-nope'" in err, "a command the tests never ran has no rows, and it says so", err)
put(kit / ".install/leaves.d/mine.json", {"commands": {"kit-mine": {"runs": 2, "stopped": 0, "files": [["notes/mine.json", ["in place"]]]}, "kit-lent": {"runs": 1, "stopped": 0, "files": []}}})
rc, out, err = run(home, "kit-commands", "leaves")
check(rc == 0 and f"{len(table) + 1} programs" in out and "1 could leave half a file if stopped mid-write:" in out and "  kit-mine: notes/mine.json" in out, "your own desks' table is read beside it, and one that writes in place is named", out + err)
check(run(home, "kit-commands", "leaves", "kit-lent")[1].startswith(f"kit-lent: what it changed in {lent['runs']} runs"), "a row of Kit's own isn't replaced by one of yours")

done("1.9.8 what a failure may leave")
