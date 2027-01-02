#!/usr/bin/env python3
"""The ideas of 1.9.2, the public half, and several things at once: the pool, the hooks and sections in lanes, the run lock let go
while a text waits, and the new commands. Synthetic people, places, and figures; its own Kit, library, and home; no network.

Run: python3 tests/test_sprint_192.py
"""
import json
import os
import pathlib
import re
import stat
import subprocess
import sys
import tempfile
import time

SHARED = pathlib.Path(__file__).resolve().parent.parent / "shared"
sys.path.insert(0, str(SHARED))
sys.dont_write_bytecode = True
fails, total = [], 0


def check(cond, what, extra=""):
    global total
    total += 1
    if not cond:
        fails.append(what)
        print("FAIL " + what + "\n     " + str(extra)[:1800].replace("\n", "\n     "))


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
kit, lib = tmp / "kit", tmp / "lib"
for d in (kit / ".install/shared/morning", kit / ".install/logs", kit / "briefs", kit / "memory/context", kit / "author", lib / "decisions", lib / "artifacts/atlas/drafts", tmp / ".claude"):
    d.mkdir(parents=True)
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "PARALLEL", "BRIEF_", "HOOK_", "XPC_"))}
ENV.update(HOME=str(tmp), USERPROFILE=str(tmp), KIT_DIR=str(kit), KIT_TODAY="2026-12-24", KIT_NOW="2026-12-24 09:00", KIT_POWER="ac", PYTHONDONTWRITEBYTECODE="1",
           PYTHONUTF8="1", TZ="UTC", UNDO="off", KIT_LAUNCH_DIR=str(tmp / "agents"))


def run(cmd, *args, **env):
    r = subprocess.run([sys.executable, str(SHARED / "bin" / cmd), *map(str, args)], capture_output=True, encoding="utf-8", errors="replace", timeout=120,
                       env=dict(ENV, **env), cwd=str(tmp), stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def put(rel, text, base=None):
    p = (base or kit) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return p


def private(p):
    return os.name == "nt" or not p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO)


put("memory/context/library.md", f"- **Library root:** `{lib}`\n")

# ---- books
put("author/books.json", {"books": [{"title": "Ruth Gleans", "series": "Fields", "formats": ["paperback"]}]})
OLD = """# Chapter 1: Famine

Naomi leaves Bethlehem with Elimelech. Hunger is the first word of the story.

# Chapter 2: The Road

Ruth stays. As we saw earlier, Naomi told her to go back.

# Chapter 3: The Field

Boaz notices Ruth. See chapter 2 for the vow she made. The reapers greet him.
"""
NEW = OLD.replace("Hunger is the first word of the story.", "Hunger is the first word, as \"the land lay empty for ten long years\" puts it (Ruth 1:1). Orpah waits.").replace("See chapter 2", "See chapter 2 and chapter 9")
old, new = put("old.md", OLD, tmp), put("new.md", NEW, tmp)
idx = put("index.txt", "Boaz, 3, 9\nBethlehem, 1\nharvest, 2-1\nNaomi, 1, 40\n  leaving, 1\nOrpah, 1\n", tmp)
rc, o = run("kit-author", "ripple", "Ruth", "--was", old, "--file", new, "--index", idx)
check(rc == 0 and "Orpah: now also in Chapter 1: Famine" in o and "names chapter 9, which this book doesn't have" in o and "against its source" in o and "Ruth 1:1" in o, "what an edit touches", o)
rc, o = run("kit-author", "ripple", "Ruth", "--move", "3", "1", "--file", old)
check(rc == 0 and "3 becomes 1" in o and "chapter 2 would be chapter 3" in o and "As we saw earlier" in o, "and what moving a chapter would change", o)
for who, at, said in (("Ana", "chapter 2", "This part drags, cut it"), ("Lee", "Chapter 2", "Too long for me"), ("Ana", "ch 3", "I love this scene"), ("Kim", "Chapter three", "The scene was confusing"), ("Kim", "chapter 1", "I'd prefer a map")):
    run("kit-author", "concerns", "Ruth", "add", said, "--reader", who, "--at", at)
rc, o = run("kit-author", "concerns", "Ruth")
a, b = o.find("Several readers"), o.find("want opposite")
check("chapter 2: less of it" in o[a:b] and "chapter 3: loved it against didn't work" in o[b:] and "their taste" in o and private(kit / "author/readers/concerns.json"), "a shared concern apart from a split", o)
csvf = put("c.csv", "Reader,Chapter,Comment\nZoe,chapter 1,More about the farm\nZoe,chapter 1,More about the farm\n,x,y\n", tmp)
check("1 comments added of 3" in run("kit-author", "concerns", "Ruth", "from", csvf)[1], "comments from a file, once each")
run("kit-author", "outreach", "add", "Hill Street Library", "--kind", "library", "--town", "Dayton", "--who", "Ms. Ortiz, adult books")
rc, o = run("kit-author", "outreach", "pitch", "Ruth")
d = next((kit / "briefs/drafts").glob("outreach-*")).read_text(encoding="utf-8")
check(rc == 0 and "Hello Ms. Ortiz," in d and "donate a review copy" in d and "sends nothing" in o, "a pitch for a library, a draft", d)
run("kit-author", "outreach", "heard", "Hill Street", "--book", "Ruth", "yes")
check("Ruth Gleans: yes" in run("kit-author", "outreach")[1] and run("kit-author", "outreach", "pitch", "Ruth")[0] == 1, "and nobody is asked twice")
proof = put("proof.txt", "\f".join(["title", "Naomi leaves Bethlehem. Orpah waits.\n1", "The road.\n2", "Boaz and the reapers.\n3", "Index\nBoaz, 3\n4"]), tmp)
rc, o = run("kit-author", "index", "Ruth", "--proof", proof, "--index", idx)
check(rc == 1 and "Boaz: 9 is outside" in o and "harvest: 2-1 runs backward" in o and "Naomi: 40 is outside" in o and "sheet 2 is page 1" in o and "Bethlehem" not in o, "the index against the proof", o)
check(run("kit-author", "index", "Ruth", "--proof", proof)[0] == 0, "and the proof's own index")

# ---- promises, answers, the quarter, a target role, the inbox
run("kit-threads", "new", "Six more test servers", "--decides", "the platform board", "--record", "the register; the plan")
run("kit-threads", "link", "1", "Test servers for Atlas", "--with", "Priya Shah", "--said", "Yes, 6 servers by 14-Jan-2027", "--on", "20-Dec-2026")
rc, o = run("kit-threads", "link", "1", "Re: capacity", "--with", "Tom", "--said", "We can do 4 servers by 28-Jan-2027")
check("1 conflict now" in o, "linking a second answer finds the conflict", o)
rc, o = run("kit-threads", "1")
check("28-Jan-2027" in o and "6 against 4 servers" in o and "14-Jan-2027 against 28-Jan-2027" in o and "Still to record: the register; the plan" in o, "answers side by side", o)
rc, o = run("kit-threads", "settle", "1", "Approved: 4 servers by 28-Jan-2027")
check("To tell: Priya Shah" in o and "Tom" not in o, "who heard something else", o)
rc, o = run("kit-threads", "tell", "1")
d = next((kit / "briefs/drafts").glob("thread-1-*")).read_text(encoding="utf-8")
check("Hello Priya," in d and "That has changed" in d, "a draft to tell them", o + d)
run("kit-threads", "recorded", "1", "register")
run("kit-threads", "heard", "1", "Priya")
check("closed" in run("kit-threads", "recorded", "1", "plan")[1] and "None open" in run("kit-threads")[1], "it closes when it's told and written down")
put("briefs/drafts/a.md", "To: Ana\nSubject: Atlas\n\nWe will deliver the Atlas migration plan by 14-Jan-2027.\n")
put("briefs/drafts/b.md", "To: Lee\nSubject: Status\n\nI'll have the Atlas migration plan ready by 21-Jan-2027. We will meet Friday.\n")
rc, o = run("kit-cooloff", "promises")
check(rc == 1 and "14-Jan-2027 against 21-Jan-2027" in o and "1 pair" in o, "two drafts that promise different dates", o)
check(run("kit-cooloff", "promises", kit / "briefs/drafts/a.md")[0] == 0, "one alone doesn't disagree")
run("kit-answers", "keep", "How long does a firewall change take?", "--answer", "Five working days once it's approved.", "--source", "the network team's page", "--topic", "network", "--check", "3m")
rc, o = run("kit-answers", "match", "how long will my firewall change take", "--draft")
check(rc == 0 and "Five working days" in o and "Drafted" in o, "a kept answer found and drafted", o)
run("kit-answers", "match", "Where do I park at the office?")
check("2 times" in run("kit-answers", "match", "where can I park at the office")[1], "a question with no answer is counted")
rc, o = run("kit-answers", "match", "how long will my firewall change take", "--draft", KIT_TODAY="2027-04-24")
check("Not drafted" in o and "firewall" in run("kit-answers", "kept", "--brief", KIT_TODAY="2027-04-24")[1], "past its date it isn't drafted, and the brief says so", o)
for a in (("part", "Work", "--words", "sync; review board", "--hours", "40"), ("part", "Writing", "--words", "chapter", "--hours", "6"), ("goal", "Work", "Atlas live"), ("goal", "Work", "Two hires"), ("stands", "1", "design approved")):
    run("kit-quarter", *a)
check(run("kit-quarter", "goal", "Work", "A third")[0] == 1, "two goals to a part")
cal = put("q.json", [{"title": "Team sync", "start": "2026-12-15T09:00", "end": "2026-12-15T11:00"}, {"title": "Chapter 4", "start": "2026-12-16T20:00", "end": "2026-12-16T22:00"},
                     {"title": "Lunch with Sam", "start": "2026-12-17T12:00", "end": "2026-12-17T13:00"}], tmp)
rc, o = run("kit-quarter", "hours", "14-Dec-2026", "--json", cal)
check("Work 2 h" in o and "Writing 2 h" in o and "1 h fit no part" in o, "a week's hours by part", o)
run("kit-quarter", "add", "Writing", "3", "--on", "18-Dec-2026")
rc, o = run("kit-quarter", "--print")
raw = (kit / "quarter/quarters.json").read_text()
check("5.0 h a week" in o and "short of what you meant" in o and "design approved" in o and "Lunch" not in raw and "sync\"" in raw and private(kit / "quarter/2026Q4.html"), "the page, with no title kept", o)
needs = put("role.txt", "- Led platform migrations across several teams\n- Managed a yearly budget over $1M\n", tmp)
put("memory/accomplishments.md", "# Log\n\n- 12-Nov-2026: led the Atlas platform migration for three teams\n")
run("kit-wins", "goal", "new", "Head of Platforms", "--needs", needs)
rc, o = run("kit-wins", "goal")
check("1. Led platform migrations" in o and "could be: 12-Nov-2026" in o and "could fill: 2." in o and (kit / "career/.gitignore").exists(), "a target role against the record", o)
run("kit-wins", "goal", "evidence", "2", "Ran the 2026 lab budget")
check("could fill" not in run("kit-wins", "goal")[1], "and evidence fills the gap")
mail = put("in.txt", """=== message 1
From: News <no-reply@example.com>
Date: 23-Dec-2026 08:00
Subject: Weekly newsletter
------------------------------
Unsubscribe here.
=== message 2
From: Ana Ruiz <ana@example.com>
To: Sam
Date: 23-Dec-2026 09:00
Subject: Budget approval
------------------------------
Can you approve the budget by Friday?
=== message 3
From: Lee <lee@example.com>
Date: 23-Dec-2026 10:00
Subject: Re: Floor plan
------------------------------
Here it is, attached.
""", tmp)
run("kit-triage", "later", "Floor plan", "--until-reply", "Ana")
run("kit-triage", "later", "Paint colors", "--until-file", "--until", "2-Jan")
rc, o = run("kit-triage", "zero", mail)
check("1 put off" in o and "Clear out" in o and "Floor plan" not in o and o.index("newsletter") < o.index("Budget approval"), "the inbox in the order that empties it", o)
rc, o = run("kit-triage", "zero", mail)
check("0 cleared, 0 new" in o, "and what's left since last time", o)
put("threads/later.json", {"rows": [{"id": 1, "subject": "Floor plan", "key": "floor plan", "who": "", "file": True, "day": "", "on": "2026-12-22T09:00", "back": "", "done": ""}]})
rc, o = run("kit-triage", "later", "check", mail)
check("a file came from Lee" in o, "a thread comes back when its file does", o)
check(run("kit-triage", "later", "done", "1")[0] == 0 and "Nothing put off" in run("kit-triage", "later")[1], "and is retired once settled")

# ---- Kit itself
import datetime as dt  # noqa: E402

import kit_kitself as ks  # noqa: E402
import kit_pool  # noqa: E402

os.environ["KIT_DIR"] = str(kit)
put("QUEUE.md", "# Queue\n\n## Sam\n\n- [ ] **Water the plants**\n- [ ] **Call Lee** due 05-Jan-2027\n")
hist = kit / ".install/state/sync-history.json"
hist.parent.mkdir(parents=True, exist_ok=True)
ks.note_sync(kit, None, [{"title": "Water the plants", "due": None}, {"title": "Call Lee", "due": "2027-01-05"}])
for i in range(3):
    ks.note_sync(kit, None, [{"title": "Call Lee", "due": "2027-01-06" if i % 2 else "2027-01-05"}])
    ks.note_sync(kit, None, [{"title": "Water the plants", "due": None}, {"title": "Call Lee", "due": "2027-01-06" if i % 2 else "2027-01-05"}])
raw = hist.read_text()
check("Water" not in raw and "Lee" not in raw, "the sync's memory has no titles", raw[:300])
now = dt.datetime.now().isoformat(timespec="minutes").replace("T", " ")   # real clock: the sync's memory was written a moment ago, so this run is told that same hour as its made-up one
rc, o = run("kit-sync-doctor", "loops", KIT_NOW=now, KIT_TODAY=now[:10])
check(rc == 1 and "Water the plants: came back 3 times" in o, "an item that keeps coming back", o)
n = next(x.split(".")[0].strip() for x in o.splitlines() if "Water the plants" in x)
run("kit-sync-doctor", "loops", "pause", n, KIT_NOW=now, KIT_TODAY=now[:10])
check(ks._id("Water the plants") in ks.paused(kit) and "Paused 1. Water" in run("kit-sync-doctor", "loops", KIT_NOW=now)[1], "and a pause for it")
put("lent.json", {"things": [{"id": 1, "what": "a drill", "done": "2025-01-01"}, {"id": 2, "what": "a book", "done": "2026-12-01"}, {"id": 3, "what": "a pan", "done": ""}]})
put("decisions/waiting.json", {"rows": [{"id": 1, "what": "old", "done": "2023-05-05"}]})
rc, o = run("kit-retention", "sweep")
check("1. kit-lent: 1 record" in o and "kit-wsjf waiting: 1 record" in o and "archive" in o and len(json.loads((kit / "lent.json").read_text())["things"]) == 3, "records past their time are proposed, and nothing changes", o)
rc, o = run("kit-retention", "sweep", "1", "2", "--yes")
left = json.loads((kit / "lent.json").read_text())["things"]
arch = list((kit / ".install/archive/desks").glob("*.json"))
check(rc == 0 and [x["id"] for x in left] == [2, 3] and not (kit / "lent.json.prev").exists() and len(arch) == 1 and "old" in arch[0].read_text() and private(arch[0]), "then deleted, or archived for you alone", o)
put("memory/context/desk-retention.json", {"rules": [{"desk": "x", "file": "../x.json", "list": "rows", "since": "on", "days": 1}]})
check(run("kit-retention", "sweep")[0] == 1, "a rule that reaches outside Kit's folder stops the sweep")
(kit / "memory/context/desk-retention.json").unlink()
rc, o = run("kit-commands", "desk", "plants", "--about", "what's watered and when", "--fields", "room, due")
check(rc == 0 and "Nothing was written" in o and not (kit / "plants").exists(), "a new desk is shown first", o)
rc, o = run("kit-commands", "desk", "plants", "--about", "what's watered and when", "--fields", "room, due", "--yes", PYTHONPATH=str(SHARED))
check(rc == 0 and "passed" in o and json.loads((kit / ".install/privacy.json").read_text())["folders"]["plants"]["audience"] == "private", "then made, tested, and declared private", o)
r = subprocess.run([sys.executable, str(kit / ".install/bin/kit-plants"), "add", "Fern", "--room", "hall", "--due", "tomorrow"], capture_output=True, text=True, env=dict(ENV, PYTHONPATH=str(SHARED)))
r2 = subprocess.run([sys.executable, str(next((kit / ".install/brief.d").iterdir())), "morning"], capture_output=True, text=True, env=dict(ENV, PYTHONPATH=str(SHARED)))
check("1. Fern" in r.stdout and "1 one due within a week" in r2.stdout, "and it works, its brief line too", r.stdout + r.stderr + r2.stdout + r2.stderr)
for h in (kit / ".install/brief.d").iterdir():           # its line has been shown. Left there, it runs again under the hooks further down, where
    h.unlink()                                           # nothing gives it Kit's shared code, and it ended in a traceback nobody read (1.9.9)
import kit_audience  # noqa: E402

check("plants" in str(kit_audience.declared_private(kit)), "and texts and other models can't read it", kit_audience.declared_private(kit))
check(run("kit-commands", "desk", "plants", "--about", "again")[0] == 1, "never over one that's there")
files = {"a.json": json.dumps({"rows": [{"n": i} for i in range(40)]}), "b.csv": "n\n" + "".join(f"{i}\n" for i in range(30))}
got, tries, whole = __import__("kit_support").smallest(files, lambda f: any(r["n"] == 17 for r in json.loads(f["a.json"])["rows"]) and "\n9\n" in f["b.csv"])
check(json.loads(got["a.json"])["rows"] == [{"n": 17}] and got["b.csv"] == "n\n9\n" and whole and tries < 200, "the smallest example that still fails", (got, tries))
put("artifacts/atlas/drafts/GDS v1.0.md", "# Atlas\n\nThe quorum lives in two sites.\n", lib)
put("artifacts/atlas/notes.txt", "Lunch </script> notes\n", lib)
rc, o = run("kit-project", "pack", "atlas", "--about", "The Atlas move.")
check("Nothing was written" in o and not (lib / "archive").exists(), "a closed project's pack is shown first", o)
rc, o = run("kit-project", "pack", "atlas", "--about", "The Atlas move.", "--yes")
import zipfile  # noqa: E402

z = zipfile.ZipFile(next((lib / "archive").glob("*.zip")))
page = z.read("index.html").decode()
check(rc == 0 and "files/drafts/GDS v1.0.md" in z.namelist() and "quorum" in page and page.count("</script>") == 1 and not re.search(r"https?://", page) and "Start with:" in z.read("README.txt").decode(), "then packed, with a page that searches it", o)

# ---- several at once
t0 = time.monotonic()
d = kit_pool.run([kit_pool.Task(str(i), lambda left, i=i: (time.sleep(.2), i)[1], "g" if i < 2 else "") for i in range(4)], 4)
took = time.monotonic() - t0
# At once is shown by the tasks' own times, not by how long it all took: a slow machine is late, and still right.
both = [(a, b) for a, b in ((0, 2), (0, 3), (2, 3)) if d[a].start < d[b].start + d[b].took and d[b].start < d[a].start + d[a].took]
check([x.value for x in d] == [0, 1, 2, 3] and took > .38 and both and d[1].start >= d[0].start + d[0].took - .001, "four at once, two of them taking turns, the answers in order", (took, [(round(x.start, 3), round(x.took, 3)) for x in d]))
d = kit_pool.run([kit_pool.Task("a", lambda left: time.sleep(.3)), kit_pool.Task("b", lambda left: 1), kit_pool.Task("c", lambda left: 1 / 0)], 1, .2)
check(d[1].skipped and d[2].skipped, "one there's no time for is named as skipped")
check(isinstance(kit_pool.run([kit_pool.Task("c", lambda left: 1 / 0)], 2)[0].error, ZeroDivisionError), "one that fails stops nothing")
check(kit_pool.jobs(kit, lambda k, d: "off") == 1 and kit_pool.jobs(kit, lambda k, d: "6") == 6, "PARALLEL is a number, or off")
if os.name != "nt":
    # Together is shown by the hooks themselves, not by a stopwatch (a slow machine once took 1.71 seconds against a limit of 1.7).
    # Each notes when it begins and when it ends. One of the first five that finds another still going says so, and the one that asked
    # to run alone counts who is still going as it begins and as it ends.
    marks = tmp / "together"
    marks.mkdir()
    going = f"$(( $(ls '{marks}' | grep -c '^in-[0-4]$') - $(ls '{marks}' | grep -c '^out-[0-4]$') ))"
    for i in range(6):
        if i == 5:
            body = f"# kit-alone\n: > '{marks}'/alone-began-with-{going}\nsleep 0.3\n: > '{marks}'/alone-ended-with-{going}\n"
        else:
            body = (f": > '{marks}'/in-{i}\nn=0\nwhile [ $n -lt 400 ]; do\n  ls '{marks}' | grep -q '^with-' && break\n  for j in 0 1 2 3 4; do\n"
                    f"    [ $j != {i} ] && [ -e '{marks}'/in-$j ] && [ ! -e '{marks}'/out-$j ] && {{ : > '{marks}'/with-{i}; break 2; }}\n  done\n"
                    f"  sleep 0.05; n=$((n+1))\ndone\nsleep 0.3\n: > '{marks}'/out-{i}\n")
        h = put(f".install/brief.d/1{i}-h", f"#!/bin/sh\n{body}echo hook {i} $1\n")
        h.chmod(0o755)
    rc, o = run("kit-hooks", "run", "morning", PARALLEL="4")
    tsv = (kit / "briefs/sections-morning.tsv").read_text().splitlines()
    seen = sorted(x.name for x in marks.iterdir())
    check(any(x.startswith("with-") for x in seen) and {"alone-began-with-0", "alone-ended-with-0"} <= set(seen) and [x.split("\t")[0] for x in tsv][:6] == [f"1{i}-h" for i in range(6)]
          and (kit / "briefs/extra-13-h.txt").read_text() == "hook 3 morning\n", "hooks run together, their record in order", (seen, tsv, o))
    # the run lock is let go while a text waits for quiet hours to end
    lock = kit / ".install/logs/.run.lock"
    for token, gone in (("mine", True), ("another's", False)):
        lock.mkdir(exist_ok=True)
        (lock / "token").write_text(token + "\n")
        code = "import sys; sys.argv=['deliver.py']; sys.path.insert(0, %r); import deliver; print(deliver.let_go_of_the_run_lock())" % str(SHARED)
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(ENV, KIT_RUN_LOCK=str(lock), KIT_RUN_LOCK_TOKEN="mine", KIT_RUN_SENDING=str(lock.parent / ".sending-preach"), KIT_RUN_PID="1"))
        check(lock.exists() != gone, "the run's own lock is let go, and never another run's", r.stdout + r.stderr)
put(".claude/settings.json", {"permissions": {"allow": ["Bash(kit-quarter)", "Bash(kit-threads)", "Bash(kit-dates *)"], "ask": ["Bash(kit-dates add *)"]}}, tmp)
rc, o = run("kit-tasks", "run", "kit-quarter", "kit-threads")
check(rc == 0 and o.index("==== kit-quarter") < o.index("==== kit-threads") and "2 commands in" in o, "several of Kit's commands at once", o)
check("Nothing was run" in run("kit-tasks", "run", "kit-quarter", "kit-dates add x")[1] and "not one of" in run("kit-tasks", "run", "kit-quarter; ls", "ls")[1], "never one that would ask first, or that isn't Kit's")
put(".install/logs/2026-12-23.log", "== Wed Dec 23 06:20:05 EST 2026 sslesson: waiting for another run (preach) to finish\n== Wed Dec 23 06:50:22 EST 2026 sslesson run skipped: another run (preach) was still going\n")
check("sslesson waited for preach: 1 time, 30 minutes in all, skipped 1 time" in run("kit-tasks", "waits")[1], "who waited for whom")
put(".install/logs/hooks.jsonl", "".join(json.dumps({"at": f"2026-12-{10 + i}T07:45:00", "hook": "20-quiet", "status": "empty", "run_ms": 900}) + "\n" for i in range(8)))
check("hook 20-quiet: 8 of 8 runs had nothing, 7.2 s" in run("kit-tasks", "wasted")[1], "what runs and says nothing", run("kit-tasks", "wasted")[1])
# every section in the table is one the brief can run (five weren't, from 1.9.0 to 1.9.1)
import kit_producers as kpr  # noqa: E402

src = (SHARED / "bin/kit-briefprep").read_text(encoding="utf-8")
check("kp.PRODUCERS[len(kp.FIRST):]" in src and {"trials", "canaries", "privacy", "retire", "model-changes"} <= set(kpr.BY_NAME) - set(kpr.FIRST), "the brief runs the table, all of it")

# ---- architecture: decisions, assumptions, estimates, reviews
put("decisions/ADR-0003-queue.md", "# ADR-0003 Message queue\n\nStatus: Superseded by ADR-0007\n", lib)
put("decisions/ADR-0007-broker.md", "# ADR-0007 Event broker\n\nStatus: Accepted\nSupersedes ADR-0003.\nAtlas failover tested yearly with the broker cluster.\n", lib)
gds = put("artifacts/atlas/drafts/GDS Atlas v0.9.md", """# Atlas design

## Assumptions

- We assume orders stay under 5,000 a day through next year.

## Messaging

Per ADR-0003 the queue is durable. The web tier calls the Orders database over HTTP.

## Recovery

The RTO is 24 hours. The RPO is 4 hours. Failover of the Orders database to a standby is tested every March.

## Security

Controls follow NIST SP 800-53 Rev. 4. A shared account runs the batch.

## Monitoring

Alerts go to the platform team when CPU passes 80%.
""", lib)
put("artifacts/beacon/IA Beacon v1.1.md", "# Beacon\n\n## Recovery\n\nThe recovery time objective is 8 hours; backups are kept for 24 hours.\n", lib)
put("artifacts/beacon/IA Beacon v1.0.md", "# Beacon\n\n## Recovery\n\nThe RTO is 24 hours.\n", lib)
rc, o = run("kit-revisit", "superseded", gds)
check(rc == 1 and "treats ADR-0003 as in force; it's replaced by ADR-0007" in o, "a draft that leans on a replaced decision", o)
run("kit-revisit", "assumptions", "add", "The vendor supports version 9 through 2028", "--owner", "platform lead", "--evidence", "their roadmap", "--on", "2026-05-01", "--expires", "6m", "--in", "GDS Atlas 4.1")
rc, o = run("kit-revisit", "assumptions", "due")
check(rc == 1 and "EXPIRED" in o and "rests on it: GDS Atlas 4.1" in o and "[work]" in run("kit-revisit", "assumptions", "--brief")[1], "an assumption whose evidence ran out, and what rests on it", o)
rc, o = run("kit-revisit", "assumptions", "scan", gds)
check("orders stay under 5,000" in o and "1 not in the register" in o, "assumptions a document makes and nobody wrote down", o)
put("tech-radar/tech-debt.md", "", lib)
rc, o = run("kit-techdebt", "add", "Old scheduler", "--system", "Atlas", "--write")
rc, o = run("kit-techdebt", "interest", "note", "TD-001", "restarted it by hand", "--hours", "3")
run("kit-techdebt", "interest", "rate", "100")
rc, o = run("kit-techdebt", "interest")
check("TD-001 Old scheduler: $300 a month" in o, "what a debt costs while it stands", o)
for a in (("40d", "the first site", "2026-09-01", ()), ("60d", "the first site", "2026-10-01", ()), ("90d", "both sites", "2026-11-01", ("--change", "CHG-9"))):
    run("kit-roadmap", "estimates", "add", "atlas", "--effort", a[0], "--scope", a[1], "--on", a[2], *a[3])
rc, o = run("kit-roadmap", "estimates", "atlas")
check(rc == 1 and "effort +50%: NEEDS A REASON (the same scope)" in o and "CHG-9" in o, "a jump with no reason", o)
run("kit-roadmap", "estimates", "why", "atlas", "2026-10-01", "the vendor's quote")
check(run("kit-roadmap", "estimates", "atlas")[0] == 0, "and one explained")
put("artifacts/beacon/comments.md", "| ID | Document | By | Date | On | Comment | Decision | Reply | Replies |\n|---|---|---|---|---|---|---|---|---|\n"
    "| C-1 | IA | JR | x | Monitoring | Who gets the alerts after hours, and how fast? | | | |\n| C-2 | IA | JR | x | alerts | Who gets alerts after hours? | | | |\n", lib)
rc, o = run("kit-comments", "forecast", gds)
check("Monitoring:" in o and "asked 2 times by JR, on beacon" in o and "doesn't seem to answer" in o, "what the board will ask, by section", o)
rows = "".join(f"| F-{i} | reviewer | consider | Typo in heading | {'accept' if i < 6 else 'reject'} |\n" for i in range(6)) + "".join(f"| S-{i} | red-team | must fix | Encrypt the backups | reject |\n" for i in range(6))
put("artifacts/atlas/review-decisions-2026-12-01.md", "| ID | Source | Severity | Finding | Decision |\n|---|---|---|---|---|\n" + rows, lib)
rc, o = run("kit-reportcard", "calibrate")
check("red-team's security findings at must fix: you turn down 6 of 6" in o and "reviewer's clarity findings at consider: you accept 6 of 6" in o, "severity tuned from your own decisions", o)
run("kit-lifecycle", "standards", "moved", "NIST SP 800-53", "Rev. 5", "--on", "2020-09-23")
rc, o = run("kit-lifecycle", "standards")
check(rc == 1 and "GDS Atlas v0.9.md, " in o and ": 4" in o, "what cites a standard's old version", o)
rc, o = run("kit-precedent", "assume", "RTO of 24 hours")
a, b = o.split("A different value")
check(rc == 0 and "GDS Atlas" in a and "Beacon v1.0" not in o and "[8 hours]" in b, "which documents assume an RTO of 24 hours", o)
rc, o = run("kit-exceptions", "forecast", gds)
check(rc == 1 and "Encryption in transit: possible" in o and "Single sign-on" in o and "shared account" in o, "the exceptions a design will need", o)

# ---- diagrams, inventories, services, the team
dia = put("atlas.drawio", """<mxfile><diagram name="Physical"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="u" value="Users" vertex="1" parent="1"/><mxCell id="lb" value="Load balancer" vertex="1" parent="1"/>
<mxCell id="w1" value="web1" vertex="1" parent="1"/><mxCell id="w2" value="web2" vertex="1" parent="1"/>
<mxCell id="db" value="Orders database&lt;br&gt;PostgreSQL 14, Dayton" vertex="1" parent="1"/><mxCell id="x" value="Report server" vertex="1" parent="1"/>
<mxCell id="e1" value="confidential, TLS 1.2, via WAF" edge="1" source="u" target="lb" parent="1"/><mxCell id="e2" value="HTTP" edge="1" source="lb" target="w1" parent="1"/><mxCell id="e3" value="" edge="1" source="lb" target="w2" parent="1"/>
<mxCell id="e4" value="" edge="1" source="w1" target="db" parent="1"/><mxCell id="e5" value="" edge="1" source="w2" target="db" parent="1"/><mxCell id="e6" value="" edge="1" source="x" target="db" parent="1"/>
</root></mxGraphModel></diagram></mxfile>""", tmp)
inv = put("inv.csv", "Name,Location,Version,App,Status\nweb1,Dayton,,Atlas,Live\nweb2,Dayton,,Atlas,Live\nOrders database,Toledo,PostgreSQL 12,Atlas,Live\nload balancer,Dayton,,Atlas,Live\nbatch01,Dayton,,Atlas,Live\nold,Dayton,,Atlas,Retired\n", tmp)
rc, o = run("kit-cmdb", "diagram", dia, "--export", inv, "--where", "app=Atlas; status!=Retired")
check(rc == 1 and "Report server" in o and "batch01" in o and "says Dayton; the inventory says Toledo" in o and "PostgreSQL 12" in o and "old" not in o.split("batch01")[1], "a diagram and the inventory, both ways", o)
rc, o = run("kit-diaglint", "single", dia, "--doc", gds)
check("Box: Load balancer." in o and "Orders database" in o and "The document says how" in o and "Box: web" not in o, "single points of failure, and what the text says", o)
rc, o = run("kit-diaglint", "flows", dia)
check("Users to Load balancer" in o and "confidential, TLS 1.2, WAF" in o and "HTTP isn't encrypted" in o and "6 flows; 5 with" in o, "each arrow's class, encryption, and control", o)
run("kit-cmdb", "domains", "set", "corp.example.com", "--dcs", "4", "--retires", "2026-06-30")
put("artifacts/beacon/IA Beacon v1.1.md", "# Beacon\n\n## Recovery\n\nThe recovery time objective is 8 hours.\n\n## Identity\n\ncorp.example.com has 6 domain controllers.\n", lib)
rc, o = run("kit-cmdb", "domains", "used")
check(rc == 1 and "6 domain controllers, not 4" in o and "due to retire 30-Jun-2026" in o and "No owner" in run("kit-cmdb", "domains")[1], "domains, and documents that disagree with the register", o)
run("kit-lifecycle", "retire", "new", "Old Portal", "--owner", "web lead", "--by", "2027-01-15")
run("kit-lifecycle", "retire", "user", "Old Portal", "Finance reports")
run("kit-lifecycle", "retire", "data", "Old Portal", "seven years of orders to the archive")
check(run("kit-lifecycle", "retire", "signoff", "Old Portal", "web lead")[0] == 1, "no sign-off while someone uses it")
rc, o = run("kit-lifecycle", "retire", "off", "Old Portal")
check(rc == 1 and "still used by Finance reports" in o and "seven years" in o, "and it isn't off until it's settled", o)
run("kit-lifecycle", "retire", "moved", "Old Portal", "Finance")
run("kit-lifecycle", "retire", "data", "Old Portal", "done seven years")
run("kit-lifecycle", "retire", "signoff", "Old Portal", "web lead")
check(run("kit-lifecycle", "retire", "off", "Old Portal")[0] == 0 and "None on the way out" in run("kit-lifecycle", "retire")[1], "then it is")
dut = put("d.csv", "Service,Duty,Owner,Backup\nAtlas,Patch the servers,Platform,Ops\nAtlas,Restore test,,\nBeacon,Patch the servers,Ops,\n", tmp)
run("kit-teammap", "duties", "from", dut)
run("kit-teammap", "duties", "set", "Atlas", "Patch the servers", "--owner", "Database team", "--source", "the runbook")
rc, o = run("kit-teammap", "duties")
check(rc == 1 and "Atlas: Restore test" in o.split("Two each")[0] and "Platform, says d.csv; Database team, says the runbook" in o and "only Ops" in o, "duties nobody owns, and ones two do", o)
run("kit-teammap", "skills", "has", "Ana", "Kubernetes", "--level", "4", "--role", "Engineer")
run("kit-teammap", "skills", "has", "Lee", "Kubernetes", "--level", "2")
run("kit-teammap", "skills", "need", "Atlas", "Kubernetes", "--people", "2")
rc, o = run("kit-teammap", "skills", "--plan")
check("needs 2 at 3, has 1 (Ana)" in o and "nearest: Lee; Ana could teach it" in o and private(kit / "feedback/skills.json"), "skills against what's coming, for you alone", o)

# ---- go-live, incidents, interfaces
rc, o = run("kit-golive", "ready", "atlas", "--write")
check(rc == 1 and "1. Monitoring" in o and "Alerts go to the platform team" in o and "Not in the design:" in o and "Patching" in o.split("Not in the design:")[1], "a go-live checklist from the design", o)
run("kit-golive", "ready", "atlas", "done", "1", "watched since Monday")
check("[x] Monitoring: watched since Monday" in run("kit-golive", "ready", "atlas")[1], "worked through")
run("kit-golive", "runbooks", "add", "Atlas failover", "--system", "atlas", "--tested", "2026-03-01")
run("kit-golive", "runbooks", "change", "Atlas", "moved to new storage", "--on", "2026-09-09", "--ref", "CHG-4")
rc, o = run("kit-golive", "runbooks")
check(rc == 1 and "THE SYSTEM HAS MOVED ON" in o and "CHG-4 moved to new storage" in o, "a runbook its system has left behind", o)
rb = put("cut.md", "# Cutover\n\n1. Stop the feeds - 30m, rollback 10m\n2. Copy the data - 2h, rollback 20m\n3. Switch the names - 15m, point of no return\n4. Test - 45m\n5. Tell people\n", tmp)
rc, o = run("kit-golive", "clock", "new", "Atlas", rb, "--start", "2027-01-16 22:00", "--end", "2027-01-17 03:00")
check("4 steps, 210 minutes" in o and "left out: Tell people" in o and "90 minutes to spare" in o and "decide by 02:30 (+1), after step 2" in o and "Step 3 can't be undone" in o, "a cutover's plan and its last safe moment", o)
run("kit-golive", "clock", "Atlas", "begin", "22:00")
rc, o = run("kit-golive", "clock", "Atlas", "done", "1", "23:40")
check("ended 23:40 (70 late)" in o and "20 minutes to spare" in o and "after step 2" in o, "worked out again as a step finishes late", o)
rc, o = run("kit-golive", "clock", "Atlas", "hold", "2", "60")
check(rc == 1 and "40 MINUTES PAST THE END" in o, "and it says when it won't make it", o)
rc, o = run("kit-golive", "tabletop", rb, "--surprises", "3", "--seed", "4")
fac, par = ((lib / f"operations/tabletop/cut-{w}.html").read_text(encoding="utf-8") for w in ("facilitator", "participants"))
check("Surprise 3" in fac and "Read aloud" in fac and "Surprise" not in par and "Read aloud" not in par and "Stop the feeds" in par, "the surprises are on the facilitator's page only", o)
for t, h in (("app", "Sat 22:00-04:00"), ("network", "Sat 23:00-02:00"), ("vendor", "Sun 00:30-06:00")):
    run("kit-golive", "windows", "add", t, h, "--zone", "UTC")
run("kit-golive", "windows", "freeze", "everyone", "2026-12-24", "2027-01-03", "year end")
rc, o = run("kit-golive", "windows", "--needs", "app, network, vendor", "--minutes", "60")
check(rc == 0 and "Sun 10-Jan-2027 00:30 to 02:00, 90 minutes" in o and "03-Jan" not in o, "the first window they all share, after the freeze", o)
rc, o = run("kit-golive", "windows", "--minutes", "120")
check(rc == 1 and "longest they share is 90 minutes" in o and "Without network" in o, "and who to ask when there isn't one", o)
run("kit-incidents", "new", "INC-7", "Orders stopped", "--systems", "Atlas; Orders database")
ops = put("ops.txt", "2026-12-20 23:50 Alert: orders queue depth high\n23:58 I think it's the disk\n00:20 Failover started to the standby database\n", tmp)
mon = put("mon.csv", "time,event\n2026-12-20T23:49:00Z,orders queue depth alert high\n2026-12-21T00:25:00Z,Database failover started standby\n", tmp)
run("kit-incidents", "add", "INC-7", "operators", ops)
rc, o = run("kit-incidents", "add", "INC-7", "monitoring", mon, "--off", "+5m")
rc, o = run("kit-incidents", "timeline", "INC-7", "--print")
check("[a view] I think it's the disk" in o and "21-Dec-2026" in o and "00:20:00  monitoring" in o and "300 s ahead; corrected" in o and "nothing recorded for 22 minutes" in o, "one timeline, clocks set right, views apart", o)
page = next((lib / "operations/incidents").glob("*timeline.html")).read_text(encoding="utf-8")
check(page.index("What people thought") > page.index("What was seen") and "the disk" in page.split("What people thought")[1], "and on its page", page[:300])
run("kit-incidents", "lesson", "INC-7", "Test failover of the Orders database to the standby every month")
rc, o = run("kit-incidents", "lessons", "--write")
check("GDS Atlas" in o and "Recovery" in o and "Drafted: operations/incidents/L1-proposal.md" in o and "Lesson" not in gds.read_text(), "the sections a lesson touches, drafted and not changed", o)
rc, o = run("kit-incidents", "cite", gds)
check(rc == 1 and "NOT MENTIONED" in o, "a design that doesn't mention the lesson", o)
v1 = {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}, "total": {"type": "number", "description": "Order total in dollars"}, "state": {"enum": ["new", "paid", "void"]}, "note": {"type": "string", "maxLength": 200}, "ship": {"type": "object", "properties": {"zip": {"type": "string"}}}}}
v2 = {"type": "object", "required": ["id", "channel"], "properties": {"id": {"type": "string"}, "total": {"type": "number", "description": "Order total in cents"}, "state": {"enum": ["new", "paid"]}, "note": {"type": "string", "maxLength": 80}, "channel": {"type": "string"}, "gift": {"type": "boolean"}}}
a, b = put("v1.json", v1, tmp), put("v2.json", v2, tmp)
run("kit-interface", "consumer", "Billing", "--of", "orders", "--uses", "total")
run("kit-interface", "consumer", "Mail room", "--of", "orders", "--uses", "ship.zip")
rc, o = run("kit-interface", "compare", a, b, "--of", "orders")
check(rc == 1 and "channel is new and required [whoever sends it]" in o and "no longer takes void" in o and "at most 80 long now, was 200" in o and "ship is gone" in o and "ship.zip is gone" not in o and "in cents where it was dollars" in o and "gift is new, optional" in o, "what a new version breaks, and for whom", o)
check("Tell Billing: total" in o and "nothing they use changes" not in o.split("Tell Billing")[1].split("\n")[0], "and who to tell", o)
check(run("kit-interface", "compare", a, a)[0] == 0, "the same version breaks nobody")
xa = put("a.xsd", '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"><xs:element name="Order"><xs:complexType><xs:sequence><xs:element name="Qty" type="xs:int" minOccurs="0"/></xs:sequence></xs:complexType></xs:element></xs:schema>', tmp)
xb = put("b.xsd", xa.read_text().replace('type="xs:int" minOccurs="0"', 'type="xs:string"'), tmp)
rc, o = run("kit-interface", "compare", xa, xb)
check("Order.Qty was int, now string" in o and "was optional, now required" in o, "XML Schema too", o)

#NEXT
if __name__ == "__main__":
    print(f"1.9.2 tests: {total - len(fails)} passed, {len(fails)} failed")
    sys.exit(1 if fails else 0)
