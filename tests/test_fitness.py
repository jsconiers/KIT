#!/usr/bin/env python3
"""Tests the fitness function register (kit-fitness, 1.8.42): qualities added with a target (the kind guessed from
the name), measurements judged against the target (times converted, percentages, money, rates; lower or higher
better by kind when the target has no < or >), stale ones flagged by their own interval or FITNESS_STALE_DAYS, the
weekly review's lines tagged [work], retire and restore, and the register kept as a ledger. A throwaway Kit folder.
  python3 tests/test_fitness.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-fitness"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-700:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
kit = tmp / "kit"
kit.mkdir()
ENV = dict(os.environ, KIT_DIR=str(kit), PYTHONUTF8="1", KIT_TODAY="2026-12-21")
ENV.pop("FITNESS_STALE_DAYS", None)


def kf(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=dict(ENV, **env),
                       timeout=120)
    return r.returncode, r.stdout + r.stderr


rc, out = kf("brief")
ok(rc == 0 and out == "", "no register: nothing in the review", out)
rc, out = kf()
ok(rc == 0 and "no fitness functions yet" in out, "an empty register says how to start", out)
rc, out = kf("add", "Payments API", "p95 latency", "--target", "<= 300 ms", "--owner", "Platform team",
             "--how", "APM dashboard, p95 over a week", "--every", "30")
ok(rc == 0 and "FF1" in out and "(latency)" in out and "every 30 days" in out, "add: the kind guessed from the name",
   out)
kf("add", "Payments API", "RTO", "--target", "1 h", "--source", "the IA, section 4")
kf("add", "Payments API", "Availability", "--target", "99.9%")
kf("add", "Ledger", "Cost per transaction", "--target", "<= $0.002")
kf("add", "Ledger", "Peak TPS", "--target", ">= 500/s")
rc, out = kf("add", "Ledger", "Something", "--target", "fast")
ok(rc == 2 and "figure with its unit" in out, "a target needs a figure", out)
rc, out = kf("add", "Payments API", "p95 latency", "--target", "<= 250 ms")
ok(rc == 2 and "already has" in out, "the same quality twice is refused", out)
reg = json.loads((kit / "fitness/register.json").read_text(encoding="utf-8"))
ok([f["kind"] for f in reg["functions"]] == ["latency", "rto", "availability", "cost", "throughput"],
   "the kinds", [f["kind"] for f in reg["functions"]])

rc, out = kf("measure", "FF1", "280 ms", "--date", "2026-12-01")
ok(rc == 0 and "meets the target" in out and "next due 31-Dec-2026" in out, "a measurement that meets it", out)
rc, out = kf("measure", "ff2", "75 min", "--date", "2026-11-15", "--note", "the failover test")
ok(rc == 1 and "MISSES the target" in out, "an RTO of 75 min against 1 h misses (minutes and hours convert)", out)
rc, out = kf("measure", "FF3", "99.95%", "--date", "2026-06-01")
ok(rc == 0 and "meets" in out, "availability: higher is better", out)
rc, out = kf("measure", "FF4", "0.0018", "--date", "2026-12-20")
ok(rc == 0 and "not judged" in out, "a value without its unit or currency isn't judged", out)
rc, out = kf("measure", "FF4", "$0.0018", "--date", "2026-12-20")
ok(rc == 0 and "meets" in out, "money", out)
rc, out = kf("measure", "FF1", "250 ms", "--date", "2027-01-05")
ok(rc == 2 and "future" in out, "a measurement can't be dated in the future", out)

rc, out = kf("list")
ok(rc == 0 and "Fitness functions [work]: 5 for 2 systems" in out and "FF2   MISSED" in out and "FF3   STALE" in out
   and "FF5   NEVER" in out and "FF1   ok" in out, "the register: missed, stale, never measured, ok", out)
rc, out = kf("stale")
ok("FF3" in out and "FF5" in out and "FF1" not in out and "FF2" not in out,
   "stale: never measured, or past the interval (FITNESS_STALE_DAYS, 90, unless set)", out)
rc, out = kf("stale", FITNESS_STALE_DAYS="30")
ok("FF2" in out and "FF4" not in out, "FITNESS_STALE_DAYS shortens the default interval", out)
rc, out = kf("brief")
ok(out.startswith("Fitness functions [work]\n") and "Missed the target at the last measurement [work]: Payments API RTO"
   in out and "Due a measurement [work]: 2" in out and "1 never measured" in out, "the weekly review's lines", out)
rc, out = kf("show", "FF2")
ok("75 min" in out and "missed" in out and "the failover test" in out and "the IA, section 4" in out,
   "show: every measurement", out)
rc, out = kf("set", "FF2", "--target", "<= 90 min")
ok(rc == 0 and "<= 90 min" in out, "set changes the target", out)
ok("ok" in out and "75 min" in out, "and judges the last measurement against it (1.8.43, review R23)", out)
rc, out = kf("show", "FF2")
ok("missed (the target was 1 h then)" in out, "the history keeps the verdict and the target it had", out)
kf("set", "FF1", "--target", "<= 200 ms")
rc, out = kf("list")
ok("FF1   MISSED" in out, "a tighter target: the same 280 ms is a miss", out)
rc, out = kf("brief")
ok("Missed the target at the last measurement [work]: Payments API p95 latency;" in out, "in the weekly review too", out)
kf("measure", "FF1", "99%", "--date", "2026-12-21")
rc, out = kf("list")
ok("FF1   ?" in out and "not judged: different units (ms and %)" in out, "a figure that doesn't compare isn't ok", out)
rc, out = kf("brief")
ok("can't be judged against its target [work]: Payments API p95 latency" in out, "and the weekly review says so", out)
kf("set", "FF2", "--target", "1 h")
rc, out = kf("retire", "FF5")
rc, out = kf("list")
ok("FF5" not in out, "a retired function leaves the register", out)
rc, out = kf("list", "--all")
ok("FF5" in out and "retired" in out, "and --all shows it", out)
kf("restore", "FF5")
rc, out = kf("list", "--json")
data = json.loads(out)
ok(len(data) == 5 and {d["state"] for d in data} >= {"missed", "stale", "never measured"}, "--json", out[:300])
ok((kit / "fitness/register.json.prev").exists(), "the register is a ledger: the copy before is kept")
rc, out = kf("show", "FF9")
ok(rc == 2 and "no fitness function FF9" in out, "an ID that isn't there", out)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-fitness tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
