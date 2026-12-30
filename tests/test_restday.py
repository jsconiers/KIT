#!/usr/bin/env python3
"""Tests for the rest day (kit_restday, kit-restday; 1.8.18): sunset against known times; a rest day kept from sunset
the evening before to sunset on the day (with its margin), or midnight to midnight; status, sunset, and wait
(--dry-run, the cap); texts held during it, listed, and sent as one text after it (through delivery's iMessage path,
stood in for here), kept when they can't be sent; the morning delivery holding its text; settings that don't make
sense. Synthetic times and places.

  python3 tests/test_restday.py
"""
import datetime as dt
import json
import re
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-restday"
sys.path.insert(0, str(REPO / "shared"))
import kit_restday as kr  # noqa: E402

fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1200]}"))
    if not cond:
        fails.append(what)


def near(t, iso, minutes=3):
    want = dt.datetime.fromisoformat(iso)
    return t is not None and abs((t - want).total_seconds()) <= minutes * 60


# Sunset against published times (UTC, so the test doesn't depend on the machine's zone).
ok(near(kr.sunset_utc(dt.date(2026, 6, 21), 33.749, -84.388), "2026-06-22T00:51:00+00:00"), "Atlanta, June 21",
   kr.sunset_utc(dt.date(2026, 6, 21), 33.749, -84.388))
ok(near(kr.sunset_utc(dt.date(2026, 12, 11), 33.749, -84.388), "2026-12-11T22:29:00+00:00"), "Atlanta, December 11")
ok(near(kr.sunset_utc(dt.date(2026, 6, 21), 51.5074, -0.1278), "2026-06-21T20:21:00+00:00"), "London, June 21")
ok(near(kr.sunset_utc(dt.date(2026, 12, 21), -33.8688, 151.2093), "2026-12-21T09:05:00+00:00"), "Sydney, December 21")
ok(kr.sunset_utc(dt.date(2026, 6, 21), 78.2, 15.6) is None, "no sunset in the polar summer")

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-restday-"))
KIT = TMP / "home/Claude/Agents/kit"      # delivery finds Kit under HOME
(KIT / ".install/shared/morning").mkdir(parents=True)
CFG = KIT / ".install/shared/morning/config"
CFG.write_text('REST_DAY="saturday"\nREST_DAY_LAT="33.749"\nREST_DAY_LON="-84.388"\nIMESSAGE_TO="owner@example.com"\n')
ENV = dict(os.environ, KIT_DIR=str(KIT), HOME=str(TMP / "home"), USERPROFILE=str(TMP / "home"),
           TZ="America/New_York", PYTHONUTF8="1")


def run(*a, now, extra=None):
    r = subprocess.run([sys.executable, str(TOOL), *a], capture_output=True, text=True, timeout=60,
                       env=dict(ENV, KIT_NOW=now, **(extra or {})), encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


# Friday 11-Dec-2026: sunset about 5:29 PM; Saturday 12-Dec about 5:30 PM, plus 10 minutes' margin.
rc, out, err = run("status", "--json", now="2026-12-11T17:00:00")
j = json.loads(out) if rc == 0 else {}
ok(j.get("inside") is False and j.get("begins", "").startswith("2026-12-11T17:2") and
   j.get("ends", "").startswith("2026-12-12T17:3"), "before Friday's sunset: not yet, and when it begins and ends",
   (rc, out, err))
rc, out, _ = run("status", now="2026-12-11T18:00:00")
ok("is under way: it ends Sat 12-Dec 5:39 PM" in out and "(in 23 h" in out, "Friday evening: under way", out)
rc, out, _ = run("status", "--json", now="2026-12-12T17:35:00")
ok(json.loads(out)["inside"] is True, "Saturday just after sunset, inside the margin: still under way", out)
rc, out, _ = run("status", "--json", now="2026-12-12T17:45:00")
j = json.loads(out)
ok(j["inside"] is False and j["begins"].startswith("2026-12-18T17:"), "after it: the next one, next Friday", out)
rc, out, _ = run("sunset", "2026-06-20", now="2026-12-11T12:00:00")
ok(out.startswith("Sunset Sat 20-Jun-2026: 8:5"), "sunset on a date, local time", out)

# The weekly review: Saturday 6 PM in June waits for sunset; in December it doesn't.
rc, out, _ = run("wait", "--dry-run", now="2026-06-20T18:00:00")
ok(rc == 0 and "ends Sat 20-Jun 9:00 PM: waiting 3 h" in out, "the June review waits for sunset (8:50 PM) "
   "and its margin", out)
rc, out, _ = run("wait", "--dry-run", now="2026-12-12T18:00:00")
ok(rc == 0 and "Not the rest day" in out, "the December review runs at once", out)
rc, out, _ = run("wait", "--dry-run", "--max-hours", "1", now="2026-06-20T12:00:00")
ok(rc == 4 and "not waiting that long" in out, "no wait longer than the cap", out)
rc, out, _ = run("wait", "--dry-run", now="2026-06-20T18:00:00", extra={"WEEKLY_AFTER_REST": "off"})
ok(rc == 0 and "No wait" in out, "WEEKLY_AFTER_REST off", out)

# Texts: held during it, sent as one text after it.
rc, out, _ = run("hold", "The letters desk filed a new letter.", "--source", "letters", now="2026-12-11T19:00:00")
ok(rc == 0 and out.strip() == "held", "held during the rest day", out)
rc, out, _ = run("hold", "Receipts: 2 filed.", now="2026-12-12T09:00:00")
rc2, out2, _ = run("hold", "Not held.", now="2026-12-12T18:30:00")
ok(rc2 == 3 and out2 == "", "after it: exit 3, the caller sends it now", out2)
held = KIT / ".install/state/restday-held.jsonl"
if os.name != "nt":
    ok(held.stat().st_mode & 0o077 == 0, "the held texts are readable only by you")
rc, out, _ = run("list", now="2026-12-12T18:30:00")
ok("letters: The letters desk filed" in out and "Receipts: 2 filed." in out, "list", out)
rc, out, _ = run("release", "--dry-run", now="2026-12-12T12:00:00")
ok("isn't over yet" in out, "nothing released before it ends", out)
rc, out, _ = run("release", "--dry-run", now="2026-12-12T18:30:00")
ok(out.strip() == "Held during the rest day (2): (1) The letters desk filed a new letter. (2) Receipts: 2 filed.",
   "one text for everything held", out)

# The real release, with delivery's iMessage call stood in for.
STUB = f'''
import importlib.machinery, importlib.util, json, sys
sys.path.insert(0, {str(REPO / "shared")!r})
import deliver
sent = []
deliver.IS_MAC = True
deliver.run = lambda cmd, timeout=60, env=None, stdin=None: (sent.append(cmd[-1]) or (int(sys.argv[1]), "", "busy"))
loader = importlib.machinery.SourceFileLoader("kr_cli", {str(TOOL)!r})
spec = importlib.util.spec_from_loader("kr_cli", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
rc = m.main(["release"])
print(json.dumps({{"rc": rc, "sent": sent}}))
'''
r = subprocess.run([sys.executable, "-c", STUB, "1"], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T18:30:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
ok(j.get("rc") == 1 and held.exists(), "a send that fails keeps them for the next run", (r.stdout, r.stderr))
r = subprocess.run([sys.executable, "-c", STUB, "0"], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T18:30:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
ok(j.get("rc") == 0 and len(j.get("sent", [])) == 1 and "Held during the rest day (2)" in j["sent"][0]
   and not held.exists() and (KIT / ".install/logs/restday-released.jsonl").exists(),
   "sent as one text, the queue cleared, a note of it kept", (r.stdout, r.stderr))
sent_ledger = (KIT / ".install/textback/sent.jsonl")
ok(sent_ledger.exists(), "recorded as Kit's own text, so text-back never takes it for a command")

# Three texts' worth (1.8.26): every entry goes whole, a text at a time, and a send that fails part way keeps the
# rest. Before, one text was cut at 1,500 characters and every entry was cleared.
STUB2 = f'''
import importlib.machinery, importlib.util, json, sys
sys.path.insert(0, {str(REPO / "shared")!r})
import deliver
sent, works = [], int(sys.argv[1])
deliver.IS_MAC = True
def fake(cmd, timeout=60, env=None, stdin=None):
    sent.append(cmd[-1])
    return (0, "", "") if len(sent) <= works else (1, "", "busy")
deliver.run = fake
loader = importlib.machinery.SourceFileLoader("kr_cli2", {str(TOOL)!r})
spec = importlib.util.spec_from_loader("kr_cli2", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
rc = m.main(["release"])
print(json.dumps({{"rc": rc, "sent": sent[:works]}}))
'''
entries = [f"Entry {i:02d}: the letters desk filed a reply for the clerk about the December board minutes and "
           f"the deacons' schedule." for i in range(1, 31)]
for i, e in enumerate(entries):
    run("hold", e, "--source", "test", now=f"2026-12-12T09:{i:02d}:00")
rc, out, _ = run("release", "--dry-run", now="2026-12-12T18:30:00", extra={"HELD_PAGES": "off"})
texts = out.strip().split("\n\n")
ok(len(texts) >= 3 and all(len(t) <= 1500 for t in texts), "30 held entries make three or more texts, none over 1,500",
   [len(t) for t in texts])
ok(texts[0].startswith("Held during the rest day (1-") and " of 30):" in texts[0].split(")", 1)[0] + "):",
   "each text says which of the 30 it carries", texts[0][:60])
ok(all(sum(t.count(e) for t in texts) == 1 for e in entries), "every entry appears whole, once")
r = subprocess.run([sys.executable, "-c", STUB2, "1"], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T18:30:00", HELD_PAGES="off"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
first = j.get("sent", [""])[0] if j.get("sent") else ""
in_first = [e for e in entries if e in first]
left = [json.loads(x)["text"] for x in held.read_text().splitlines()] if held.exists() else []
ok(j.get("rc") == 1 and in_first and left == entries[len(in_first):],
   "a send that fails after the first text: that text's entries are cleared, the rest kept in order",
   (len(in_first), len(left), r.stderr[-200:]))
r = subprocess.run([sys.executable, "-c", STUB2, "99"], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T18:30:00", HELD_PAGES="off"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
later = j.get("sent", [])
ok(j.get("rc") == 0 and not held.exists() and all(sum(t.count(e) for t in [first] + later) == 1 for e in entries),
   "the next release sends the rest: all 30 arrive, each once", (j.get("rc"), len(later), r.stderr[-200:]))

# Held alerts in pages (1.8.29, HELD_PAGES on by default): after the rest day, the first page goes with how many
# remain; the rest wait for "more" (text-back) or for a run a day later; --all sends them all.
STUB3 = STUB2.replace('rc = m.main(["release"])', 'rc = m.main(sys.argv[2:] or ["release"])')
for i, e in enumerate(entries):
    run("hold", e, "--source", "test", now=f"2026-12-12T09:{i:02d}:00")
pages_file = KIT / ".install/state/restday-pages.json"
r = subprocess.run([sys.executable, "-c", STUB3, "99"], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T18:30:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
page1 = (j.get("sent") or [""])[0]
left1 = [json.loads(x)["text"] for x in held.read_text().splitlines()] if held.exists() else []
m1 = re.search(r"\((\d+) more: text Kit more\)$", page1)
ok(j.get("rc") == 0 and len(j.get("sent", [])) == 1 and m1 and int(m1.group(1)) == len(left1) > 0
   and len(page1) <= 1500 and pages_file.exists(), "paged: one text goes, saying how many remain and to text more",
   (j.get("rc"), len(j.get("sent", [])), page1[-60:]))
r = subprocess.run([sys.executable, "-c", STUB3, "99"], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T21:00:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
ok(j.get("rc") == 0 and not j.get("sent") and "waiting for" in r.stdout, "a run soon after sends nothing more",
   r.stdout[-200:])
MORE = f'''
import importlib.machinery, importlib.util, sys
sys.path.insert(0, {str(REPO / "shared")!r})
loader = importlib.machinery.SourceFileLoader("tb", {str(REPO / "shared/bin/kit-textback")!r})
spec = importlib.util.spec_from_loader("tb", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
ctx = {{}}
print(m.textdo.cmd_more([], ctx))
m.textout.clear_held(ctx["held"])        # what the live path does once the page has gone (1.8.44)
'''
r = subprocess.run([sys.executable, "-c", MORE], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T21:05:00"))
left2 = [json.loads(x)["text"] for x in held.read_text().splitlines()] if held.exists() else []
page2 = r.stdout.strip()
ok(page2.startswith("Held during the rest day (") and len(left2) < len(left1)
   and all(e in page2 for e in left1[:len(left1) - len(left2)]), "text-back's more: the next page, cleared once given",
   (page2[:80], len(left1), len(left2), r.stderr[-300:]))
r = subprocess.run([sys.executable, "-c", STUB3, "99"], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-13T22:00:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
left3 = [json.loads(x)["text"] for x in held.read_text().splitlines()] if held.exists() else []
ok(j.get("rc") == 0 and len(j.get("sent", [])) == 1 and len(left3) < len(left2),
   "a run a day after the last page sends the next one", (len(j.get("sent", [])), len(left2), len(left3)))
r = subprocess.run([sys.executable, "-c", STUB3, "99", "release", "--all"], capture_output=True, text=True,
                   timeout=60, env=dict(ENV, KIT_NOW="2026-12-13T22:05:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
everything = [page1, page2] + [t for t in (j.get("sent") or [])]
ok(j.get("rc") == 0 and not held.exists() and not pages_file.exists()
   and all(sum(t.count(e) for t in everything) >= 1 for e in entries[len(entries) - len(left3):]),
   "release --all sends the rest at once and forgets the pages", (j.get("rc"), held.exists(), pages_file.exists()))

# The morning delivery holds its text during the rest day.
DELIVER = f'''
import sys, json
sys.path.insert(0, {str(REPO / "shared")!r})
import deliver
deliver.IS_MAC = True
calls = []
deliver.run = lambda cmd, timeout=60, env=None, stdin=None: (calls.append(cmd) or (0, "", ""))
ok = deliver.ch_imessage({{"cfg": deliver.read_config(), "test": False, "text": "Morning: 3 things."}})
print(json.dumps({{"ok": ok, "calls": len(calls)}}))
'''
r = subprocess.run([sys.executable, "-c", DELIVER], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-12T09:00:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
ok(j == {"ok": True, "calls": 0} and "held for the end of the rest day" in r.stdout and held.exists(),
   "the brief's text is held, not sent", (r.stdout, r.stderr))
r = subprocess.run([sys.executable, "-c", DELIVER], capture_output=True, text=True, timeout=60,
                   env=dict(ENV, KIT_NOW="2026-12-14T09:00:00"))
j = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
ok(j == {"ok": True, "calls": 1}, "on another day it's sent", r.stdout)

# Midnight bounds, and settings that don't make sense.
rc, out, _ = run("status", "--json", now="2026-12-12T23:30:00", extra={"REST_DAY_BOUNDS": "midnight",
                                                                        "REST_DAY_LAT": "", "REST_DAY_LON": ""})
j = json.loads(out)
ok(j["inside"] is True and j["ends"].startswith("2026-12-13T00:00"), "midnight bounds need no place", out)
rc, out, _ = run("status", now="2026-12-12T12:00:00", extra={"REST_DAY": "funday"})
ok(rc == 2 and "isn't a day's name" in out, "a day that isn't one", out)
rc, out, _ = run("status", now="2026-12-12T12:00:00", extra={"REST_DAY_LAT": ""})
ok(rc == 2 and "need REST_DAY_LAT" in out, "sunset bounds without a place", out)
rc, out, _ = run("status", now="2026-12-12T12:00:00", extra={"REST_DAY": ""})
ok(rc == 0 and "No rest day set" in out, "no rest day", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nrest day tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
