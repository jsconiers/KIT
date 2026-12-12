#!/usr/bin/env python3
"""Tests the health trend (shared/kit_health.py: record, history, trend; doctor.py --trend and --score's daily point;
the dashboard's line). python3 tests/test_health_trend.py"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_health as kh  # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "Claude/Agents/kit"
KIT.mkdir(parents=True)
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:800])


def res(score, runs=25, runs_problems=(), conn=25, conn_problems=()):
    parts = [{"name": "connectors", "score": conn, "max": 25, "detail": "", "problems": list(conn_problems)},
             {"name": "runs", "score": runs, "max": 25, "detail": "", "problems": list(runs_problems)},
             {"name": "audit", "score": 25, "max": 25, "detail": "", "problems": []},
             {"name": "setup", "score": score - runs - conn - 25, "max": 25, "detail": "", "problems": []}]
    return {"score": score, "band": kh.band(score), "parts": parts}


D = dt.date(2026, 12, 11)
day = lambda n: D - dt.timedelta(days=n)  # noqa: E731
kh.record(res(95), KIT, day(20))
kh.record(res(94), KIT, day(12))
kh.record(res(84, runs=15, runs_problems=["morning run failed on 2 days"]), KIT, day(8))
kh.record(res(80, runs=15, runs_problems=["morning run failed on 2 days"], conn=21,
              conn_problems=["github: no result in 3 days"]), KIT, day(5))
kh.record(res(70), KIT, day(5))                       # a later score the same day replaces the first
kh.record(res(86, runs=21, conn=21, conn_problems=["github: no result in 3 days"]), KIT, day(5))
kh.record(res(91, conn=25), KIT, day(0))
kh.record(res(99), KIT, day(45))                      # outside the 30 days
hist = kh.history(KIT)
ok(len(hist) == 6 and [h["score"] for h in hist if h["date"] == day(5).isoformat()] == [86],
   "one score a day, the day's latest winning", [(h["date"], h["score"]) for h in hist])
t = kh.trend(KIT, 30, D)
ok(t["recorded"] == 5 and t["first"] == 95 and t["last"] == 91 and t["low"] == (day(8).isoformat(), 84),
   "the 30 days: first, last, and low", t)
moves = {(m["date"], m["part"]): m for m in t["moves"]}
m = moves.get((day(8).isoformat(), "runs"))
ok(m and m["delta"] == -10 and m["why"] == ["morning run failed on 2 days"], "a drop, with the problem that came", m)
m = moves.get((day(5).isoformat(), "connectors"))
ok(m and m["delta"] == -4 and m["why"] == ["github: no result in 3 days"], "another drop, its own problem", m)
m = moves.get((day(0).isoformat(), "connectors"))
ok(m and m["delta"] == 4 and m["why"] == ["github: no result in 3 days"], "a rise, with the problem that went", m)
ok(not any(x["part"] == "audit" for x in t["moves"]), "a part that didn't move isn't listed")
text = kh.render_trend(t)
ok(text.startswith("Health trend: 91/100, down 4 over 30 days (5 day(s) recorded; low 84 on ")
   and "What moved it:" in text and "runs" in text, "the text", text)
b = kh.render_trend(t, brief=True)
ok(b.splitlines()[0] == "Health trend" and "Moved by: runs -10 on" in b, "the weekly review's lines", b)
ok(kh.render_trend(kh.trend(TMP / "empty", 30, D), brief=True) == "", "no history: the brief says nothing")
ok("<polyline" in kh.trend_html(t) and "95 to 91 (-4)" in kh.trend_html(t), "the dashboard's line")
ENV = dict(os.environ, KIT_DIR=str(KIT), HOME=str(TMP), PYTHONDONTWRITEBYTECODE="1")
r = subprocess.run([sys.executable, str(REPO / "shared/doctor.py"), "--trend", "--days", "400"], capture_output=True,
                   text=True, env=ENV, timeout=120)
ok(r.returncode == 0 and "6 day(s) recorded" in r.stdout, "doctor.py --trend --days", r.stdout + r.stderr)
r = subprocess.run([sys.executable, str(REPO / "shared/doctor.py"), "--trend", "--json"], capture_output=True,
                   text=True, env=ENV, timeout=120)
ok(r.returncode == 0 and "moves" in json.loads(r.stdout), "doctor.py --trend --json")
before = len(kh.history(KIT))
r = subprocess.run([sys.executable, str(REPO / "shared/doctor.py"), "--score", "--no-record"], capture_output=True,
                   text=True, env=ENV, timeout=120)
ok(r.returncode == 0 and len(kh.history(KIT)) == before, "--score --no-record keeps nothing", r.stderr)
r = subprocess.run([sys.executable, str(REPO / "shared/doctor.py"), "--score"], capture_output=True, text=True,
                   env=ENV, timeout=120)
today = dt.date.today().isoformat()
ok(r.returncode == 0 and any(h["date"] == today for h in kh.history(KIT)), "--score keeps today's point", r.stderr)
shutil.rmtree(TMP)
print(f"\nhealth trend tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
