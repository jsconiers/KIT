#!/usr/bin/env python3
"""Tests for 1.10.1's timings: a morning written without the model, a run's length on the night the clocks go back, a damaged record of
installed versions, mornings counted on past a release, and the loose ends beside them. Made-up logs in throwaway folders; nothing of
yours is read or run. Standard library only.

  python3 tests/test_1101_timing.py
"""
import contextlib
import datetime as dt
import io
import itertools
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent.parent
SHARED = HERE / "shared"
sys.path.insert(0, str(SHARED))
sys.dont_write_bytecode = True
TMP = tempfile.TemporaryDirectory(prefix="kit-1101-timing-")
ROOT = pathlib.Path(TMP.name).resolve()
for k in [k for k in os.environ if k.startswith("KIT_")]:
    os.environ.pop(k)
os.environ["KIT_DIR"] = str(ROOT / "first")
import kit_attempts  # noqa: E402
import kit_mornings  # noqa: E402
import kit_occur  # noqa: E402
import kit_reliability  # noqa: E402
import kit_same  # noqa: E402
import kit_version  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


def put(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((text if isinstance(text, str) else json.dumps(text)).encode("utf-8"))


def folder(name):
    k = ROOT / name / "Claude/Agents/kit"
    (k / ".install/logs/steps").mkdir(parents=True)
    return k


def stamp(d, hms, zone="EST"):
    return f"== {d:%a %b} {d.day:2d} {hms} {zone} {d.year}"


def log(k, d, *lines):
    put(k / f".install/logs/{d}.log", "\n".join(lines) + "\n")


def run(k, *args):
    env = {x: y for x, y in os.environ.items() if not x.startswith("KIT_")}
    env.update(KIT_DIR=str(k), HOME=str(k.parents[2]), USERPROFILE=str(k.parents[2]), PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(SHARED / "bin" / args[0]), *args[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL, timeout=60)
    return r.returncode, r.stdout, r.stderr


D = dt.date(2026, 12, 14)

print("310: a morning written without the model")
k = folder("without")
for i, why in enumerate(("another run (weekly) was still going after 30 minutes", "92% of the monthly budget used", "")):
    d = D + dt.timedelta(days=i)
    log(k, d, stamp(d, "07:45:00") + " Outlook check: ok", stamp(d, "07:46:00") + " start morning ", *([stamp(d, "07:46:01") + f" morning: no model run ({why}); writing a degraded brief"] if why else []),
        stamp(d, "07:46:02" if why else "07:50:00") + " end morning rc=0")
rows = kit_mornings.mornings(k)
ok([r["ok"] for r in rows] == [False, False, True], "a morning with no model isn't a good one, whether the lock or the budget kept the model out", rows)
ok(rows[0]["without"].startswith("another run (weekly)") and rows[2]["without"] == "", "and it says why", rows)
c = kit_mornings.compare(k, rows, D)
ok(c["counted"] == [0, 1] and c["parts"]["model"][1] == 240, "its two seconds aren't in the model's middle time", c["parts"])
ok("2026-12-14* before" in "\n".join(kit_mornings.lines(c, each=True)) and "without the model (another run" in "\n".join(kit_mornings.lines(c, each=True)), "it's listed with its reason")
ok([a["outcome"] for a in kit_attempts.attempts(k, D, "morning")] == ["ok"], "the run itself still ended well, for what asks only that")
d = D + dt.timedelta(days=4)
log(k, d, stamp(d, "07:46:00") + " start morning ", stamp(d, "07:49:00") + " end morning rc=0")
put(k / f".install/logs/steps/{d}-morning.jsonl", json.dumps({"ts": f"{d}T07:49:01", "mode": "morning", "step": "model", "status": "degraded", "detail": "the model run finished without writing the brief"}) + "\n")
ok(not kit_mornings.one(k, k / f".install/logs/{d}.log")["ok"], "a model that ran and wrote nothing isn't a good morning either")

print("311: the night the clocks go back")
k = folder("clocks")
n = dt.date(2026, 11, 1)
log(k, n, stamp(n, "01:50:00", "EDT") + " start morning ", stamp(n, "01:10:00", "EST") + " end morning rc=0", "== delivered")
kit_reliability.LOGS = k / ".install/logs"
runs, skips = kit_reliability.scheduled_runs(dt.datetime(2026, 10, 30))
w = kit_reliability.window(runs, skips, {}, dt.datetime(2026, 10, 30), dt.datetime(2026, 11, 3))
ok(w["morning"]["median_seconds"] == 1200, "a run from 1:50 to 1:10 took twenty minutes, not minus forty", w)
log(k, n, stamp(n, "07:00:00") + " start morning ", stamp(n, "07:05:00") + " end morning rc=0", "== delivered")
runs, skips = kit_reliability.scheduled_runs(dt.datetime(2026, 10, 30))
ok(kit_reliability.window(runs, skips, {}, dt.datetime(2026, 10, 30), dt.datetime(2026, 11, 3))["morning"]["median_seconds"] == 300, "an ordinary run is timed as it was")
log(k, n, "== 11/01/2026 07:00:00 start morning ", "== 11/01/2026 07:05:00 end morning rc=0", "== delivered")
runs, skips = kit_reliability.scheduled_runs(dt.datetime(2026, 10, 30))
ok(kit_reliability.window(runs, skips, {}, dt.datetime(2026, 10, 30), dt.datetime(2026, 11, 3))["morning"]["median_seconds"] == 300, "so is one Windows logged, which names no zone")

print("312: a damaged record of versions")
k = folder("damaged")
log(k, D, stamp(D, "07:46:00") + " start morning ", stamp(D, "07:50:00") + " end morning rc=0")
ok(kit_attempts.fault(k) == "", "no record isn't a damaged one")
for bad in ("{bad", "[1, 2]"):
    put(k / ".install/VERSION.json", bad)
    ok("can't be read" in kit_attempts.fault(k) and "VERSION.json" in kit_attempts.fault(k), f"{bad!r} is said to be damaged", kit_attempts.fault(k))
rc, out, err = run(k, "kit-reliability", "mornings")
ok(rc == 1 and "can't be read" in err and "--since DATE" in err, "the timed mornings say so, and what to do", out + err)
rc, out, err = run(k, "kit-version")
ok(rc == 1 and "can't be read" in err and "no version recorded" not in out, "kit-version says so and not that there never was one", out + err)
put(k / "package/VERSION", "9.9.9\n")
said = io.StringIO()
with contextlib.redirect_stderr(said):
    prev, cur = kit_version.record(k / "package", k / ".install", dt.datetime(2026, 12, 20, 9, 0))
kept = list((k / ".install").glob("VERSION.json.damaged-*"))
ok(cur["version"] == "9.9.9" and len(kept) == 1 and kept[0].read_text(encoding="utf-8") == "[1, 2]" and "kept as" in said.getvalue(), "the next install keeps the damaged one aside and starts a new one", (kept, said.getvalue()))
for i in range(30):
    put(k / "package/VERSION", f"9.9.{10 + i}\n")
    kit_version.record(k / "package", k / ".install", dt.datetime(2026, 12, 20, 9, 0) + dt.timedelta(hours=i + 1))
ok(kit_attempts.releases(k)[0][1] == "9.9.9", "thirty releases later the first is still on record")

print("326: mornings past a release")
k = folder("past")
put(k / ".install/VERSION.json", {"version": "9.9.4", "installed": "2026-12-20 20:00", "history": [
    {"version": "9.9.0", "installed": "2026-12-01 20:00"}, {"version": "9.9.1", "installed": "2026-12-14 20:00"}, {"version": "9.9.2", "installed": "2026-12-15 20:00"}, {"version": "9.9.3", "installed": "2026-12-16 20:00"}]})
for i in range(-4, 6):
    d = D + dt.timedelta(days=i)
    log(k, d, stamp(d, "07:45:00") + " Outlook check: ok", stamp(d, "07:46:00") + " start morning ", stamp(d, "07:50:00" if i < 1 else "07:48:00") + " end morning rc=0")
rc, out, err = run(k, "kit-reliability", "mornings", "--release", "9.9.1", "--each")
ok(rc == 0 and "5 before, 5 after so far" in out and "The model's part got shorter: 4m 00s before, 2m 00s after" in out, "a release whose next came a day later is measured on", out + err)
ok("Kit 9.9.1 had 1 of those mornings itself" in out and "9.9.2 (1), 9.9.3 (3)" in out, "and the other releases' mornings are named and counted", out)
ok("2026-12-15  before" in out and ", on 9.9.1" in out.split("2026-12-15  before")[1].splitlines()[0] and ", on 9.9.3" in out, "--each marks each morning with its version", out)
rc, out, err = run(k, "kit-reliability", "mornings", "--release", "9.9.1", "--only")
ok(rc == 0 and "5 before, 1 after so far" in out and "Too few mornings after" in out and "counted with them" not in out, "--only keeps to its own", out + err)
rc, out, err = run(k, "kit-reliability", "mornings", "--release", "9.9.3")
ok(rc == 0 and "3 after so far" in out and "counted with them" not in out, "a release with three of its own needs no others", out + err)
rc, out, err = run(k, "kit-reliability", "mornings", "--release", "9.9.1", "--json")
doc = json.loads(out) if rc == 0 else {}
ok(doc.get("spans") == "9.9.1" and doc["releases"]["after"] == [["9.9.1", 1, 180.0], ["9.9.2", 1, 180.0], ["9.9.3", 3, 180.0]], "--json has each release's count and middle time", out[:300] + err)

print("313: loose ends")
ev = lambda **x: dict({"title": "Standup", "start": "2026-12-14T10:00", "end": "2026-12-14T11:00"}, **x)  # noqa: E731
day = (dt.datetime(2026, 12, 14), dt.datetime(2026, 12, 15))
for what, pair, want in (("one number", (ev(id="7", calendar="A"), ev(id="7", calendar="B")), "one number"), ("one title, start and end", (ev(calendar="A"), ev(calendar="B")), "two calendars"),
                         ("one longer", (ev(calendar="A"), ev(calendar="B", end="2026-12-14T11:30")), "longer is kept")):
    got = [kit_occur.rows(list(p), *day) for p in itertools.permutations(pair)]
    ok(all(len(g) == 1 and want in g[0]["joined"] for g in got), f"a meeting made of two says why: {what}", got)
ok(kit_occur.rows([ev()], *day)[0]["joined"] == "", "and one alone says nothing")
ok("kit_reliability" not in (SHARED / "kit_attempts.py").read_text(encoding="utf-8").split('"""', 2)[2], "the reader of run logs no longer loads the report it was split from")
ok(kit_reliability.parse_when is kit_attempts.parse_when and kit_reliability.STAMP is kit_attempts.STAMP, "and the report still has the names others take from it")
K = kit_same.Key
things = {"x": K(when="1", who="p"), "y": K(when="1", who="p", where="r"), "w": K(when="1", where="r", what="q")}
for label, t, want in (("a chain is one group", things, [["w", "x", "y"]]),
                       ("two numbers stay two, and what could be either's is its own", {"a": K(own="1", when="1", who="p"), "b": K(when="1", who="p"), "c": K(own="2", when="1", who="p")}, [["a"], ["b"], ["c"]])):
    got = {json.dumps(sorted(sorted([g[0]] + g[1]) for g in kit_same.joined(p, t.get))) for p in itertools.permutations(t)}
    ok(got == {json.dumps(want)}, label + ", in any order", got)

print(f"{P} passed, {F} failed")
TMP.cleanup()
sys.exit(1 if F else 0)
