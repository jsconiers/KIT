#!/usr/bin/env python3
"""Tests quiet hours (QUIET_HOURS in shared/kit_restday.py and kit-restday): non-urgent texts wait for their end,
the brief's text waits for it when it's close, and release sends what was held once they're over.
  python3 tests/test_quiet_hours.py"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "kit"
os.environ["KIT_DIR"] = str(KIT)
sys.path.insert(0, str(REPO / "shared"))
import kit_restday as kr  # noqa: E402

P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:600])


def at(s):
    return dt.datetime.fromisoformat(s).astimezone()


ok(kr.parse_quiet("22:00-07:00") == (((22, 0), (7, 0)), None), "22:00-07:00")
ok(kr.parse_quiet("10pm-7am") == (((22, 0), (7, 0)), None), "10pm-7am")
ok(kr.parse_quiet("9:30pm to 6am") == (((21, 30), (6, 0)), None), "9:30pm to 6am")
ok(kr.parse_quiet("") == (None, None) and kr.parse_quiet("off") == (None, None), "empty or off: none")
ok(kr.parse_quiet("late") [1] and kr.parse_quiet("25:00-07:00")[1] and kr.parse_quiet("7am-7am")[1],
   "a bad range says why")
s = kr.Settings({"QUIET_HOURS": "22:00-07:00"})
w = s.quiet_window(at("2026-12-11T23:30"))
ok(w and w[0] == at("2026-12-11T22:00") and w[1] == at("2026-12-12T07:00"), "late evening: until 07:00 tomorrow", w)
w = s.quiet_window(at("2026-12-12T06:00"))
ok(w and w[0] == at("2026-12-11T22:00") and w[1] == at("2026-12-12T07:00"), "early morning: since 22:00 yesterday", w)
ok(s.quiet_window(at("2026-12-12T12:00")) is None and s.quiet_window(at("2026-12-12T07:00")) is None,
   "midday, and the end itself: not quiet")
d = kr.Settings({"QUIET_HOURS": "13:00-14:00"})
ok(d.quiet_window(at("2026-12-12T13:30")) and not d.quiet_window(at("2026-12-12T14:30")), "a daytime window")
both = kr.Settings({"QUIET_HOURS": "22:00-07:00", "REST_DAY": "saturday", "REST_DAY_BOUNDS": "midnight"})
w = both.hold_window(at("2026-12-12T03:00"))
ok(w and w[2] == "rest day" and w[1] == at("2026-12-13T00:00"), "rest day and quiet hours: the later end wins", w)
w = both.hold_window(at("2026-12-12T23:30"))
ok(w and w[2] == "quiet hours" and w[1] == at("2026-12-13T07:00"), "quiet hours running past the rest day", w)
cfg = {"QUIET_HOURS": "22:00-07:00", "QUIET_HOURS_WAIT": "90"}
ok(kr.brief_decision(cfg, at("2026-12-12T06:00")) == ("wait", 3600.0), "the brief at 06:00 waits an hour")
ok(kr.brief_decision(cfg, at("2026-12-12T01:00")) == ("hold", at("2026-12-12T07:00")), "at 01:00 it's held")
ok(kr.brief_decision(cfg, at("2026-12-12T08:00")) == ("send", None), "after them it goes")
ok(kr.brief_decision({"QUIET_HOURS": "22:00-07:00", "QUIET_HOURS_WAIT": "0"}, at("2026-12-12T06:59")) ==
   ("hold", at("2026-12-12T07:00")), "QUIET_HOURS_WAIT 0: never waits")
ok(kr.brief_decision({}, at("2026-12-12T03:00")) == ("send", None), "no quiet hours: it goes")
ok(kr.hold("Reminder: card for Sam", "kit-text", cfg=cfg, at=at("2026-12-11T23:00")) is True, "a nudge is held")
ok(kr.hold("Another", "kit-text", cfg=cfg, at=at("2026-12-12T12:00")) is False, "outside them it isn't")
recs = kr.held()
ok(len(recs) == 1 and recs[0]["kind"] == "quiet hours" and recs[0]["until"].startswith("2026-12-12T07:00"),
   "held with its kind and end", recs)
ok(kr.combined(recs).startswith("Held during quiet hours (1): (1) Reminder: card for Sam"), "one text for them",
   kr.combined(recs))
ok(kr.combined(recs + [{"text": "x", "kind": "rest day"}]).startswith("Held for you (2):"), "mixed kinds")
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('QUIET_HOURS="22:00-07:00"\n')
ENV = dict(os.environ, KIT_DIR=str(KIT), PYTHONDONTWRITEBYTECODE="1")


def run(*args, now):
    return subprocess.run([sys.executable, str(REPO / "shared/bin/kit-restday"), *args], capture_output=True,
                          text=True, env=dict(ENV, KIT_NOW=now), timeout=60)


r = run("status", now="2026-12-11T23:00")
ok("No rest day set" in r.stdout and "Quiet hours: 22:00 to 07:00, under way until" in r.stdout, "status", r.stdout)
r = run("status", "--json", now="2026-12-11T23:00")
ok(json.loads(r.stdout)["quiet_now"] is True and json.loads(r.stdout)["held"] == 1, "status --json")
r = run("release", "--dry-run", now="2026-12-12T05:00")
ok("1 held; quiet hours aren't over yet." in r.stdout, "release waits for their end", r.stdout)
r = run("release", "--dry-run", now="2026-12-12T07:30")
ok(r.stdout.startswith("Held during quiet hours (1):"), "after them, release sends it (dry run here)", r.stdout)
r = run("hold", "Nudge", "--source", "test", now="2026-12-12T12:00")
ok(r.returncode == 3, "hold outside quiet hours: exit 3, send it now")
# A brief that waits for quiet hours to end checks every hold again when it wakes (1.8.27): quiet hours ending at 00:30,
# a midnight-bounded rest day starting at 00:00 Saturday, and a Friday 23:45 brief. Before, it went out at 00:30.
import deliver  # noqa: E402
sent, slept = [], []
deliver.IS_MAC = True
deliver.run = lambda cmd, timeout=60, env=None, stdin=None: (sent.append(cmd[-1]) or (0, "", ""))


def fake_sleep(seconds):
    slept.append(seconds)
    t = dt.datetime.fromisoformat(os.environ["KIT_NOW"]) + dt.timedelta(seconds=seconds)
    os.environ["KIT_NOW"] = t.isoformat(timespec="seconds")


deliver.time.sleep = fake_sleep
cfg2 = {"QUIET_HOURS": "22:00-00:30", "QUIET_HOURS_WAIT": "90", "REST_DAY": "saturday", "REST_DAY_BOUNDS": "midnight",
        "IMESSAGE_TO": "owner@example.com"}
for f in KIT.glob(".install/state/restday-held.jsonl"):
    f.unlink()
os.environ["KIT_NOW"] = "2026-12-11T23:45:00"
went = deliver.ch_imessage({"cfg": cfg2, "test": False, "text": "Morning: 3 things."})
held_now = kr.held()
ok(went and not sent and slept == [2700.0], "a Friday 23:45 brief waits for quiet hours' end (00:30) and sends nothing",
   (sent, slept))
ok(held_now and held_now[-1]["text"] == "Morning: 3 things." and held_now[-1]["kind"] == "rest day"
   and held_now[-1]["until"].startswith("2026-12-13T00:00"),
   "at 00:30 the rest day has begun, so it's held for the rest day's end", held_now[-1:])
for f in KIT.glob(".install/state/restday-held.jsonl"):
    f.unlink()
sent.clear(); slept.clear()
os.environ["KIT_NOW"] = "2026-12-08T23:45:00"
went = deliver.ch_imessage({"cfg": cfg2, "test": False, "text": "Tuesday brief."})
ok(went and sent == ["Tuesday brief."] and slept[:1] == [2700.0] and not kr.held(),
   "a Tuesday 23:45 brief waits for 00:30 and then goes", (sent, slept))
os.environ.pop("KIT_NOW", None)
shutil.rmtree(TMP)
print(f"\nquiet hours tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
