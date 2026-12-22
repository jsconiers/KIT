#!/usr/bin/env python3
"""Tests for the 1.8.47 desk ideas: messages for signing a book and studio time (kit-author sign, studio), the latest safe
start (kit-meetload start), what to bring and the time things take (kit-errands bring, done --took; todo done --took,
times, stopped), and the wrap's "start here". Made-up names; nothing is sent.

  python3 tests/test_signing_and_starts.py
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BIN = REPO / "shared/bin"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-signing-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Sam"\nREST_DAY="saturday"\nREST_DAY_BOUNDS="midnight"\n',
                                                    encoding="utf-8")
P = F = 0
sys.path.insert(0, str(REPO / "shared"))
import kit_inscribe as ki  # noqa: E402


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n     {str(detail)[:1500]}"))


def run(tool, *args, now="2026-12-21T10:00:00", **more):
    env = dict(os.environ, KIT_DIR=str(KIT), HOME=str(TMP), KIT_TODAY=now[:10], KIT_NOW=now, TZ="America/New_York",
               PYTHONIOENCODING="utf-8", **more)
    r = subprocess.run([sys.executable, str(BIN / tool), *args], capture_output=True, text=True, env=env, timeout=60,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def put(name, text):
    f = TMP / name
    f.write_text(text, encoding="utf-8")
    return str(f)


# ---- the bank of messages
ok(set(ki.WHO) == set(ki.LINE) == set(ki.SHORT), "every kind of person has lines and short messages")
ok(all(len(t.split()) <= 16 for v in ki.LINE.values() for t in v), "a line is a line")
flat = [t for b in (ki.LINE, ki.SHORT) for v in b.values() for t in v]
ok(len(set(flat)) == len(flat), "no message is in twice")
ok(ki.who_is("coworker") == "colleague" and ki.who_is("purchaser") == "buyer" and ki.who_is("martian") is None,
   "who it's for, in other words")
ok(ki.spelled("Dana Q") == "D-A-N-A   Q", "the name, a letter at a time")

# ---- kit-author sign
run("kit-author", "book", "add", "Sample Title")
rc, o, err = run("kit-author", "sign", "Sample", "Dana Quill", "--for", "colleague", "--length", "line", "--verse", "Joshua 1:9")
ids = re.findall(r"\[([0-9a-f]{10})\]", o)
ok(rc == 0 and len(ids) == 4 and o.count("Dana Quill,") == 4 and "D-A-N-A   Q-U-I-L-L" in o and "Joshua 1:9" in o,
   "four choices, the name spelled out, the verse", o + err)
rc, o, err = run("kit-author", "sign", "Sample", "Dana Quill", "--for", "colleague", "--length", "line", "--use", ids[0],
                 "--at", "Book fair")
f = KIT / "author/signing/signing.json"
ok(rc == 0 and json.loads(f.read_text(encoding="utf-8"))["used"][0]["at"] == "Book fair", "the one used is kept", o + err)
ok(os.name == "nt" or f.stat().st_mode & 0o077 == 0, "names are readable only by the owner")
ok((f.parent / ".gitignore").exists(), "and stay out of Kit's history")
seen = [ids[0]]
for i in range(4):
    _rc, o, _e = run("kit-author", "sign", "Sample", f"Reader {i}", "--for", "colleague", "--length", "line", "--at", "Book fair")
    nxt = re.findall(r"\[([0-9a-f]{10})\]", o)[0]
    seen.append(nxt)
    run("kit-author", "sign", "Sample", f"Reader {i}", "--for", "colleague", "--length", "line", "--use", nxt, "--at", "Book fair")
ok(len(set(seen)) == 5, "none repeats at one signing until all are used", seen)
_rc, o, _e = run("kit-author", "sign", "Sample", "Last", "--for", "colleague", "--length", "line", "--at", "Book fair")
ok(re.findall(r"\[([0-9a-f]{10})\]", o)[0] == seen[0] and "(used before)" in o, "then the one used longest ago, and it says so", o)
run("kit-author", "sign", "mine", "add", "Keep the light on.", "--for", "colleague")
_rc, o, _e = run("kit-author", "sign", "Sample", "Eve", "--for", "colleague", "--length", "line")
ok("1. [" in o and "(yours)" in o.split("\n2.")[0] and "Keep the light on." in o, "your own come first", o)
_rc, o, _e = run("kit-author", "sign", "Sample", "Eve", "--length", "half", "--about", "we met at the fair")
ok("We met at the fair." in o and "{title}" not in o, "half a page, with what's personal first", o)
rc, _o, err = run("kit-author", "sign", "Sample", "Eve", "--for", "martian")
ok(rc == 1 and "colleague" in err, "an unknown kind of person: the choices", err)
rc, o, err = run("kit-author", "sign", "Sample", "card")
page = next((KIT / "author/signing").glob("messages-*.html")).read_text(encoding="utf-8")
ok(rc == 0 and not re.search(r"(?:src|href)=|https?://", page) and "Dana" not in page and "Keep the light on." in page
   and '<html lang="en">' in page and page.count("<label for=") == 4, "the page needs no connection, and names no one", o + err)

# ---- kit-author studio
ms = put("ms.md", "# Chapter One\n\n" + "word " * 6000 + "\n\n# Chapter Two\n\n" + "word " * 1500 + "\n")
rc, _o, err = run("kit-author", "studio", "Sample", "--file", ms)
ok(rc == 1 and "no reading pace yet" in err, "no sample yet: it asks for one", err)
rc, o, err = run("kit-author", "studio", "Sample", "--words", "600", "--took", "4:00", "--retakes", "50%", "--break", "10m",
                 "--every", "30m", "--file", ms, "--json")
d = json.loads(o or "{}")
ok(rc == 0 and d["wpm"] == 150 and [round(c["finished"]) for c in d["chapters"]] == [40, 10]
   and [round(c["retakes"]) for c in d["chapters"]] == [20, 5] and [c["breaks"] for c in d["chapters"]] == [10, 0],
   "each chapter: finished, retakes, and breaks apart", o + err)
rc, o, err = run("kit-author", "studio", "Sample", "--file", ms)
ok(rc == 0 and "at 150 words a minute" in o, "the pace is kept", o + err)
rc, _o, err = run("kit-author", "studio", "Sample", "--words", "600", "--took", "20s", "--file", ms)
ok(rc == 1 and "isn't a reading pace" in err, "a pace nobody reads at is refused", err)

# ---- to-dos: the time they take, and where you stopped
(KIT / "QUEUE.md").write_text("# Q\n\n## Sam\n- [ ] **Write the plan** [work]: due 22-Dec-2026 (added 01-Dec-2026)\n"
                              "  - see docs/plan.docx\n- [ ] **Later thing**\n\n## Kit\n\n## Done\n", encoding="utf-8")
rc, o, err = run("todo", "stopped", "1", "after the second table")
run("todo", "stopped", "1", "after the third table")
q = (KIT / "QUEUE.md").read_text(encoding="utf-8")
ok(rc == 0 and q.count("- Stopped ") == 1 and "after the third table" in q and "see docs/plan.docx" in q,
   "where you stopped: one note, the newest", q + err)
rc, o, err = run("kit-wrap", "--no-calendar")
part = o.partition("## Start here")[2].partition("\n## ")[0]
ok("**Write the plan** [work]: due" in part and "Open: docs/plan.docx" in part and "after the third table" in part,
   "the wrap starts you there, with the document", o[:1500] + err)
ok("Start here" not in run("kit-wrap", "--no-calendar", WRAP_START="off")[1], "WRAP_START=off leaves it out")
for i, m in enumerate((40, 50, 60, 70, 80)):
    run("todo", "Send weekly report", "abcde"[i] * 3, "~30m", "--force")
    rc, o, err = run("todo", "done", "3", "--took", f"{m}m")
ok(rc == 0 and "usually take 60 min (5 of them); the first guess was short 5 of 5 times" in o, "after five: the usual time", o + err)
ok(run("todo", "done", "1", "--took", "soon")[0] != 0 and "Write the plan" in (KIT / "QUEUE.md").read_text(encoding="utf-8").split("## Done")[0],
   "a time that isn't one changes nothing")
q = (KIT / "QUEUE.md").read_text(encoding="utf-8")
(KIT / "QUEUE.md").write_text(q.replace("- [ ] **Later thing**", "- [ ] **Send weekly report**: due 21-Dec-2026"), encoding="utf-8")
p = json.loads(run("kit-meetload", "fit", "--json", put("none.json", "[]"), "--as-json")[1] or "{}")
ok(p.get("load") == 60, "a day that fits counts the usual time for one with no estimate", p)

# ---- the latest safe start
ev = put("ev.json", json.dumps([{"title": "Board meeting, December", "start": "2026-12-22T10:00", "end": "2026-12-22T11:00",
                                 "location": "Hall"}]))


def start(due, steps, *a):
    rc, o, err = run("kit-meetload", "start", "The deck", "--due", due, "--steps", steps, "--json", ev, "--as-json", *a,
                     DAYFIT_USABLE_PCT="100")
    return rc, {s["name"]: s["latest_start"] for s in json.loads(o)["steps"]} if o.startswith("{") else o + err


ok(start("2026-12-23 12:00", "draft 4h; fix 3h") == (0, {"draft": "2026-12-22T13:00", "fix": "2026-12-23T09:00"}), "worked back through the open time")
rc, got = start("2026-12-23 12:00", "draft 7h; fix 3h")
ok(rc == 0 and got == {"draft": "2026-12-22T09:00", "fix": "2026-12-23T09:00"}, "a meeting's hour is left out", got)
rc, got = start("2026-12-28 12:00", "draft 2h; review wait 1d; fix 1h", "--profile", "personal")
ok(rc == 0 and got["review"] == "2026-12-27T11:00" and got["draft"] == "2026-12-27T09:00", "a wait in working days", got)
rc, got = start("2026-12-27 10:00", "draft 9h")
ok(rc == 0 and got["draft"] == "2026-12-25T09:00", "the rest day has no work time", got)
rc, got = start("2026-12-21 16:00", "draft 9h")
ok(rc == 1, "already too late: exit 1", got)
rc, _o, err = run("kit-meetload", "start", "x", "--due", "2026-12-23", "--steps", "draft 2d", "--json", ev)
ok(rc == 1 and "hours or minutes" in err, "your own work isn't counted in days", err)

# ---- what to bring
run("kit-errands", "place", "add", "Depot", "--hours", "Mon-Fri 9:00-17:00")
run("kit-errands", "place", "add", "Shop", "--hours", "Wed 9:00-17:00")
run("kit-errands", "add", "Return the router", "--at", "Depot", "--by", "23-Dec", "--bring", "the router; the receipt")
run("kit-errands", "add", "Swap the lamp", "--at", "Shop", "--bring", "the lamp")
rc, o, err = run("kit-errands", "bring", "add", "projector; keys", "--for", "board meeting", "--home")
run("kit-errands", "bring", "add", "cake", "--for", "Party", "--on", "2026-12-23")
rc, o, err = run("kit-errands", "bring", "--date", "tomorrow", "--json", ev)
ok(rc == 0 and "projector; keys: 10:00 Board meeting, December" in o and "the router; the receipt" in o and "lamp" not in o
   and "cake" not in o and o.count("[ ] projector") == 2, "the day's things, and what comes home", o + err)
_rc, o, _e = run("kit-errands", "bring", "--date", "2026-12-23", "--no-calendar")
ok("cake" in o and "lamp" in o and "projector" not in o, "a one-day thing on its day only", o)
for i in range(3):
    run("kit-errands", "add", f"Pick up part {i}", "--at", "Depot")
    rc, o, err = run("kit-errands", "done", f"E{i + 3}", "--took", "10m", "--waited", "20m")
ok(rc == 0 and "The usual wait at Depot: 20 min (3 visits)" in o, "a place's usual line, after three", o + err)
_rc, o, _e = run("kit-errands", "plan", "--date", "2026-12-22")
ok("About 15 min at the counters, 20 in line, without the driving" in o, "plan counts it, apart from the drive", o)
f = KIT / "times.json"
ok(os.name == "nt" or f.stat().st_mode & 0o077 == 0, "times.json is the owner's")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nsigning, starts, and times tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
