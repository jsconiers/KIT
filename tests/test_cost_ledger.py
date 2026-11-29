#!/usr/bin/env python3
"""Tests kit-cost's ledger when jobs finish at once: several processes append at the same time, and every line
arrives whole. (kit-review-loop runs three reviewers side by side. On Windows an append is a move to the end and
then a write, not one step, so kit-cost takes them one at a time there.)
  python3 tests/test_cost_ledger.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-cost"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:400]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp())
kit = tmp / "kit"
(kit / ".install/logs").mkdir(parents=True)
ledger = kit / ".install/logs/cost.jsonl"

# Each worker loads kit-cost (no .py suffix, so by its path) and appends EACH lines as fast as it can.
WORKER = r"""
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("kit_cost", sys.argv[1])
mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_cost", loader))
loader.exec_module(mod)
import os, time
while not os.path.exists(sys.argv[4]):
    time.sleep(0.002)
for i in range(int(sys.argv[3])):
    mod.append({"date": "2026-11-29T00:00:00", "mode": "ledger-test", "worker": int(sys.argv[2]), "n": i,
                "pad": "x" * 300})
"""
N, EACH = 6, 80
go = tmp / "go"
env = dict(os.environ, KIT_DIR=str(kit))
procs = [subprocess.Popen([sys.executable, "-c", WORKER, str(TOOL), str(w), str(EACH), str(go)], env=env)
         for w in range(N)]
go.write_text("go\n")   # all of them start appending at once
rcs = [p.wait(timeout=300) for p in procs]
ok(all(rc == 0 for rc in rcs), f"{N} jobs appending at once all finish", rcs)

lines = ledger.read_text(encoding="utf-8").splitlines() if ledger.exists() else []
recs, torn = [], []
for line in lines:
    try:
        recs.append(json.loads(line))
    except ValueError:
        torn.append(line[:80])
ok(not torn, "no line is torn or run into another", torn[:3])
got = {(r.get("worker"), r.get("n")) for r in recs}
want = {(w, i) for w in range(N) for i in range(EACH)}
ok(len(lines) == N * EACH and got == want, f"every one of the {N * EACH} lines arrives, once",
   f"{len(lines)} lines, {len(want - got)} missing")
if os.name != "nt":
    ok(oct(ledger.stat().st_mode & 0o777) == "0o600", "the ledger is the owner's alone", oct(ledger.stat().st_mode))

shutil.rmtree(tmp, ignore_errors=True)
print(f"\ncost ledger tests: {'passed' if not fails else 'FAILED'}, {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
