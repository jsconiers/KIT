#!/usr/bin/env python3
"""Kit 1.9.5: the allow list read over, an update that undoes itself, a missed run started, a run's life, the manuals held against the
commands, what a crash left, how long --help takes, what Kit has noted, sections nobody uses, the parts of a request still open, one
reader for the calendar, and the handbook's pages. Made-up data in throwaway Kits.

Run: python3 tests/test_sprint_195.py
"""
import datetime as dt
import json
import os
import pathlib
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
BIN = SHARED / "bin"
WIN = os.name == "nt"
sys.path.insert(0, str(SHARED))
n, fails = 0, []
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-195-")).resolve()
os.environ["KIT_DIR"] = str(tmp / "none")
import kit_aboutyou  # noqa: E402
import kit_calread  # noqa: E402
import kit_examples  # noqa: E402
import kit_firstrun  # noqa: E402
import kit_handbook  # noqa: E402
import kit_leftovers  # noqa: E402
import kit_missed  # noqa: E402
import kit_permtidy  # noqa: E402
import kit_unanswered  # noqa: E402
import kit_unread  # noqa: E402


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:1500].replace("\n", "\n     "))


count = [0]


def new_kit():
    count[0] += 1
    home = tmp / f"home{count[0]}"
    kit = home / "Claude/Agents/kit"
    for d in (".install/logs/steps", ".install/state", ".install/shared/morning", "briefs", "memory", "preferences", "lessons"):
        (kit / d).mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text("")
    return home, kit


def run(home, tool, *args, inp=None, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "TERM_SESSION", "XPC_", "RUN_", "UPDATE_"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **env)
    r = subprocess.run([sys.executable, str(BIN / tool), *args], capture_output=True, encoding="utf-8", errors="replace", env=e, input=inp, timeout=300)
    return r.returncode, r.stdout, r.stderr


def put(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


# ------------------------------------------------------------------ the allow list, read over
R = ["Bash(kit-a find:*)", "Bash(kit-a find *)", "Bash(kit-a find)", "Bash(kit-b)", "Bash(kit-b *)", "Bash(kit-b x *)", "Bash(kit-bc)", "Bash(kit-c ics * --preview)",
     "Bash(kit-c ics)", "Bash(kit-old go *)", "mcp__s", "mcp__s__read", "mcp__sx__read", "Edit(~/notes/**)"] + [f"Bash(kit-d v{i})" for i in range(6)]
r = kit_permtidy.report(R, ["Bash(kit-d set *)"], {"kit-a", "kit-b", "kit-bc", "kit-c", "kit-d"})
same = {x for x, _by in r["same"]}
check(same == {"Bash(kit-a find:*)", "Bash(kit-a find)", "Bash(kit-b)", "Bash(kit-b x *)", "mcp__s__read"}, "only rules another one covers are called covered", r["same"])
check([x for x, _n in r["gone"]] == ["Bash(kit-old go *)"], "a rule for a command that's gone", r["gone"])
check([w["one"] for w in r["widen"]] == ["Bash(kit-d *)"] and r["widen"][0]["asks"] == ["Bash(kit-d set *)"], "many that one could stand for, and what would still ask", r["widen"])
check(r["after"] == len(R) - len(same) - 1, "how many are left", r["after"])
import kit_policy_drift as drift  # noqa: E402
left = [x for x in R if x not in same]
for probe in ("kit-a find x", "kit-a find", "kit-b", "kit-b x y", "kit-bc", "kit-c ics a --preview", "kit-c ics"):
    check(drift.classify(probe, [], [], R)[0] == drift.classify(probe, [], [], left)[0], f"without them, {probe!r} is let through as before")
home, kit = new_kit()
f = put(home / ".claude/settings.json", json.dumps({"permissions": {"allow": R, "ask": []}}))
before = f.read_bytes()
rc, out, err = run(home, "kit-permissions", "tidy", "--all")
check(rc == 0 and "can't change anything" in out and "Bash(kit-a find)" in out and f.read_bytes() == before, "tidy only says", out + err)
rc, out, err = run(home, "kit-permissions", "tidy", "--remove", "1")
check(rc != 0 and f.read_bytes() == before, "tidy has no way to take one out", out + err)

# ------------------------------------------------------------------ the first run after an update
today = dt.date.today()


def ran(kit, status, steps=(), model=("ok", ""), day=None):
    put(kit / "briefs/sections-morning.tsv", "".join(f"{k}\t{v}\t\n" for k, v in status.items()))
    f = kit / f".install/logs/steps/{(day or today).isoformat()}-morning.jsonl"
    rows = [{"ts": "2026-01-01T07:00:00", "mode": "morning", "step": s, "status": v, "detail": ""} for s, v in steps]
    rows.append({"ts": "2026-01-01T07:09:00", "mode": "morning", "step": "model", "status": model[0], "detail": model[1]})
    put(f, "".join(json.dumps(r) + "\n" for r in rows))


GOOD = {"10-a": "ok", "20-b": "empty", "30-c": "ok", "40-d": "ok"}
calls = []


def back(name):
    calls.append(name)
    return True, ""


def first(status, steps=(), model=("ok", ""), lost="", how="on", backup="update-1"):
    _home, kit = new_kit()
    ran(kit, GOOD, [("dates", "ok"), ("renewals", "ok")], day=today - dt.timedelta(days=1))
    os.utime(str(kit / "briefs/sections-morning.tsv"), (time.time() - 86400,) * 2)
    kit_firstrun.note(kit, "2.0.0", "1.9.0", backup)
    ran(kit, status, steps, model)
    del calls[:]
    said = kit_firstrun.after(kit, "morning", back, lambda was: lost, how)
    f = kit / kit_firstrun.NOTICE
    return kit, said, f.read_text(encoding="utf-8") if f.exists() else ""


kit, said, note = first(dict(GOOD), [("dates", "ok")])
check("still works" in said and not calls and not note and not (kit / kit_firstrun.STATE).exists(), "a good first run ends the wait", said)
kit, said, note = first(dict(GOOD, **{"10-a": "failed"}))
check(not calls and "a worked before it and fails now" in note and "--files-back update-1" in note, "one part is said, and nothing undone", note)
kit, said, note = first(dict(GOOD, **{"10-a": "failed", "30-c": "timeout"}), [("dates", "failed")])
check(calls == ["update-1"] and "went back to 1.9.0" in note and kit_firstrun.undone(kit, "2.0.0"), "three parts put the version before back", said + note)
check(kit_firstrun.after(kit, "morning", back, lambda w: "") == "", "and only once")
BAD = dict(GOOD, **{"10-a": "failed", "30-c": "failed", "40-d": "failed"})
kit, said, note = first(BAD, lost="dates' records")
check(not calls and "would lose sight of dates' records" in note, "never when it would lose sight of a record", note)
kit, said, note = first(BAD, how="ask")
check(not calls and "worked before it" in note, "ask only says it", note)
kit, said, note = first(BAD, how="off")
check(not calls and not said and (kit / kit_firstrun.STATE).exists(), "off doesn't look")
kit, said, note = first(BAD, model=("skipped", "no internet connection"))
check(not calls and "can't tell yet" in said and (kit / kit_firstrun.STATE).exists(), "an offline run is no judge", said)
kit, said, note = first(GOOD, model=("failed", "exit 1"))
check(not calls and "still works" in said, "a model run that failed isn't the update's fault", said)
_h, kit = new_kit()
ran(kit, GOOD)
kit_firstrun.note(kit, "2.0.0", "1.9.0", "update-1")
put(kit / ".install/shared/kit_x.py", "def broken(:\n")
check(kit_firstrun.look(kit, "morning")["state"] == "bad", "a program that can't be read is bad by itself")
home, kit = new_kit()
rc, out, err = run(home, "kit-update", "--first-run")
check(rc == 0 and "No update is waiting" in out, "kit-update --first-run says there's nothing", out + err)
for f, text in ((REPO / "platform/mac/morning/run.sh", '--first-run "$MODE"'), (REPO / "platform/windows/morning/run.ps1", '"--first-run", $Mode')):
    check(text in f.read_text(encoding="utf-8-sig"), f"{f.name} looks at the first run")

# ------------------------------------------------------------------ a run that never began, and one run's life
home, kit = new_kit()
jobs = home / "jobs"
jobs.mkdir()
now = dt.datetime.combine(today, dt.time(9, 0))


def job(name, h, m, **more):
    with open(jobs / f"com.x.kit.{name}.plist", "wb") as f:
        plistlib.dump(dict({"Label": f"com.x.kit.{name}", "StartCalendarInterval": {"Hour": h, "Minute": m}}, **more), f)
    os.utime(str(jobs / f"com.x.kit.{name}.plist"), (time.time() - 5 * 86400,) * 2)


job("morning", 7, 45)
job("open", 9, 45)
job("backup", 7, 0)
os.environ["KIT_LAUNCH_DIR"] = str(jobs)
day = today.isoformat()
got = kit_missed.missed(kit, now)
check([g["mode"] for g in got] == ["morning"] and not got[0]["late"], "the run that was due and never began", got)
check([g["mode"] for g in kit_missed.missed(kit, now.replace(hour=16))][:1] == ["morning"] and kit_missed.missed(kit, now.replace(hour=16))[0]["late"], "late in the day it's of no use")
starts = home / "starts.txt"
ctl = put(home / ("ctl.cmd" if WIN else "ctl"), f'@echo %* >> "{starts}"\n' if WIN else f'#!/bin/sh\necho "$@" >> "{starts}"\n')
os.chmod(str(ctl), 0o755)
if not WIN:
    os.environ["KIT_LAUNCHCTL"] = str(ctl)
    check(kit_missed.come_back(kit, now) == "" and not starts.exists(), "the first look only notes it")
    said = kit_missed.come_back(kit, now + dt.timedelta(minutes=12))
    check("started now" in said and "com.x.kit.morning" in starts.read_text(), "ten minutes on, it's started", said)
    check(kit_missed.come_back(kit, now + dt.timedelta(minutes=30)) == "" and len(starts.read_text().splitlines()) == 1, "and once a day")
    del os.environ["KIT_LAUNCHCTL"]


def stamp(t, what):
    return f"== {t:%a %b} {t.day:2d} {t:%H:%M:%S} EST {t:%Y} {what}\n"


log = kit / f".install/logs/{day}.log"
put(log, stamp(now.replace(hour=7, minute=45), "morning run skipped: Kit is paused (away)"))
check(not kit_missed.missed(kit, now), "one that was skipped for a reason wasn't missed")
put(log, "")
put(kit / ".install/PAUSED", "x\n")
check(not kit_missed.missed(kit, now), "nor is one while Kit is paused")
(kit / ".install/PAUSED").unlink()
os.utime(str(jobs / "com.x.kit.morning.plist"), (now.replace(hour=8).timestamp(),) * 2)
check(not kit_missed.missed(kit, now), "nor one put on the schedule after it was due")
os.utime(str(jobs / "com.x.kit.morning.plist"), (time.time() - 5 * 86400,) * 2)
put(log, stamp(now.replace(hour=7, minute=50), "morning: waiting for another run (weekly)") + stamp(now.replace(hour=8, minute=0), "start morning ")
    + stamp(now.replace(hour=8, minute=21), "end morning rc=0"))
put(kit / f".install/logs/steps/{day}-morning.jsonl", "".join(json.dumps({"ts": f"{day}T{t}", "mode": "morning", "step": s, "status": v, "detail": ""}) + "\n"
                                                             for t, s, v in (("08:01:00", "health", "ok"), ("08:19:00", "model", "ok"), ("08:20:00", "delivery", "delivered"))))
x = kit_missed.life(kit, "morning", today)
text = "\n".join(kit_missed.told(x, now))
check("took 21 min, 18 of them on model" in text and "waited 10 min for weekly" in text and "15 min after it was due" in text, "one run from due to done", text)
check("never began" in kit_missed.told(kit_missed.life(kit, "open", today), now.replace(hour=11))[0], "one that never ran says so")
rc, out, err = run(home, "kit-tasks", "life", KIT_LAUNCH_DIR=str(jobs))
check(rc == 0 and "The morning run of" in out, "kit-tasks life", out + err)
rc, out, err = run(home, "kit-tasks", "missed", KIT_LAUNCH_DIR=str(jobs))
check(rc == 0, "kit-tasks missed", out + err)
del os.environ["KIT_LAUNCH_DIR"]

# ------------------------------------------------------------------ the manuals against the commands
bad = kit_examples.examples(REPO)
check(not bad, "every command in the manuals is one Kit has, with options it takes", "\n".join(f"{b['file']}:{b['line']} {b['text']}: {b['why']}" for b in bad))
r2 = tmp / "manual"
put(r2 / "shared/bin/kit-one", '#!/usr/bin/env python3\nimport sys\nif sys.argv[1:2] == ["go"] and "--fast" in sys.argv:\n    pass\n')
put(r2 / "README.md", "Run `kit-one go --fast`, `kit-one stop`, `kit-one go --slow`, and `kit-two go`.\n\n```\nkit-one go -- --theirs\n```\n")
got = [b["why"] for b in kit_examples.examples(r2)]
check(got == ["kit-one never names 'stop'", "kit-one has no option --slow", "kit-two isn't a command here"], "each kind of mismatch, by name", got)
t = kit_examples.timings([BIN / "kit-dates"], 2)["kit-dates"]
check(t["ms"] > 0 and "kit_opts" in t["loads"], "how long --help takes, and what loads", t)
check(kit_examples.slower({"a": {"ms": 200}, "b": {"ms": 110}}, {"a": {"ms": 100}, "b": {"ms": 100}}) == [("a", 100, 200)], "only what's much slower")

# ------------------------------------------------------------------ what a crash left behind
home, kit = new_kit()
old = time.time() - 7200
put(kit / "dates.json", '{"a": 1}')
os.utime(str(kit / "dates.json"), (old - 9000,) * 2)
for name, body in ((".dates.json.999999.123.tmp", '{"a": 1, "b": 2}'), (".lent.json.999999.tmp", '{"things": ['), ("note.md", "x"), (".fresh.json.999999.tmp", "{}")):
    p = put(kit / name, body)
    if "fresh" not in name:
        os.utime(str(p), (old,) * 2)
rows = {r["of"].name: r for r in kit_leftovers.found(kit)}
check(set(rows) == {"dates.json", "lent.json"} and rows["dates.json"]["whole"] and not rows["lent.json"]["whole"], "whole or half written, and never a fresh one", rows)
rc, out, err = run(home, "kit-storage", "leftovers", "--clear")
check("Nothing was deleted" in out and all(r["id"] in out for r in rows.values()) and (kit / ".lent.json.999999.tmp").exists(), "nothing goes without a yes, and each is named", out + err)
rc, out, err = run(home, "kit-storage", "leftovers", rows["lent.json"]["id"], "--keep")
check(rc == 1 and "doesn't read to its end" in err, "a half-written one never takes a file's place", out + err)
rc, out, err = run(home, "kit-storage", "leftovers", rows["dates.json"]["id"], "--keep")
check(rc == 0 and json.loads((kit / "dates.json").read_text())["b"] == 2 and list(kit.glob("dates.json.before-*")), "a whole one does, with the old copy beside it", out + err)
rc, out, err = run(home, "kit-storage", "leftovers", rows["lent.json"]["id"], "--clear", "--yes")
check(rc == 0 and not (kit / ".lent.json.999999.tmp").exists() and (kit / ".fresh.json.999999.tmp").exists() and (kit / "note.md").exists(), "and one you name goes on your yes", out + err)

# ------------------------------------------------------------------ what Kit has noted about you
home, kit = new_kit()
put(kit / "memory/people/casey.md", "---\nname: casey\n---\n# Casey\n\n- Likes the early train\n  and a window seat\n- Works on Tuesdays\n")
put(kit / "memory/personal/plans.md", "- A private plan\n")
put(kit / "preferences/INDEX.md", "- [tables](tables.md)\n")
put(kit / "preferences/tables.md", "- Prefers tables\n")
os.utime(str(kit / "preferences/tables.md"), (time.time() - 400 * 86400,) * 2)
rows = kit_aboutyou.notes(kit)
check([r["text"] for r in rows][0] == "Prefers tables" and len(rows) == 3, "the oldest first, with personal notes and lists left out", rows)
rc, out, err = run(home, "kit-facts", "mine")
check("A private plan" not in out and "--personal" in out, "personal ones only when you ask", out + err)
a = next(r for r in rows if "early train" in r["text"])
rc, out, err = run(home, "kit-facts", "mine", a["id"], "Likes the late train")
check((kit / "memory/people/casey.md").read_text() == "---\nname: casey\n---\n# Casey\n\n- Likes the late train\n- Works on Tuesdays\n", "a note is fixed where it is, with the line it ran on to", out + err)
b = next(r for r in rows if "Tuesdays" in r["text"])
rc, out, err = run(home, "kit-facts", "mine", b["id"], "--cross-out")
check("Tuesdays" not in (kit / "memory/people/casey.md").read_text() and rc == 0, "or taken out", out + err)
rc, out, err = run(home, "kit-facts", "mine", b["id"], "--cross-out")
check(rc == 1, "one that's gone is said", out + err)

# ------------------------------------------------------------------ sections nobody shows a sign of using
home, kit = new_kit()
hook = put(kit / ".install/brief.d/50-lent", "#!/bin/sh\n# kit-audience: personal\nkit-lent brief\n")
quiet = put(kit / ".install/brief.d/60-meals", "#!/bin/sh\n# kit-audience: personal\nkit-meals brief\n")
for h in (hook, quiet):
    os.chmod(str(h), 0o755)
rows = "".join(json.dumps({"at": f"{(today - dt.timedelta(days=d)).isoformat()}T07:00:00", "hook": h, "status": "ok"}) + "\n" for d in range(1, 7) for h in ("50-lent", "60-meals"))
put(kit / ".install/logs/hooks.jsonl", rows)
bash = lambda c, e: json.dumps({"timestamp": f"{today.isoformat()}T12:00:00Z", "entrypoint": e, "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": c}}]}}) + "\n"  # noqa: E731
put(home / ".claude/projects/p/s.jsonl", bash("kit-lent list", "cli") + bash("kit-meals brief", "sdk-cli"))
rc, out, err = run(home, "kit-sections", "unread")
if WIN:                                     # which hooks are on isn't told by a mode bit there
    check(rc == 0, "kit-sections unread", out + err)
else:
    check("Meals" in out and "Lent" not in out.split("A sign is")[0] and "Nothing was changed" in out, "yours counts, a scheduled run's doesn't", out + err)
check(kit_unread.LEAST == 4, "four times before it's weighed")

# ------------------------------------------------------------------ the parts of a request
T = """From: Jordan Lee <jordan@example.com>
To: Pat Kim <pat@example.com>
Date: 01-Dec-2026 09:00

Hi Pat, three things:
1. Which vendor did the board choose?
2. Send the signed contract, please
3. Is the Dallas site in scope?
Also, when does the freeze start?

=== message 2
From: Pat Kim <pat@example.com>
To: Jordan Lee <jordan@example.com>
Date: 02-Dec-2026 10:00

1. Northwind, approved Tuesday.
2. I'll check with legal and get back to you.
The freeze starts on 18-Dec.

> Is the Dallas site
"""
os.environ["OWNER_NAME"] = "Jordan Lee"
msg, rows = kit_unanswered.look(T, kit_unanswered.tc.me())
got = {r["ask"][:12]: r["state"] for r in rows}
check(got == {"Which vendor": "answered", "Send the sig": "maybe", "Is the Dalla": "open", "Also, when d": "answered"}, "each part by itself", got)
home, kit = new_kit()
rc, out, err = run(home, "kit-threads", "unanswered", "-", inp=T, OWNER_NAME="Jordan Lee")
check(rc == 0 and "Open: 1. Maybe: 1. Answered: 2." in out and not (kit / "threads").exists(), "kit-threads unanswered, with nothing kept", out + err)
msg, rows = kit_unanswered.look(T.replace("> Is the Dallas site", "> 3. Is the Dallas site in scope?\nNot this year."), kit_unanswered.tc.me())
check([r["state"] for r in rows if "Dallas" in r["ask"]] == ["answered"], "an answer written under the quoted line", rows)
del os.environ["OWNER_NAME"]

# ------------------------------------------------------------------ one reader for the calendar
f = put(tmp / "cal.json", json.dumps([{"title": "A", "start": "2026-12-01T09:00", "end": "2026-12-01T10:00"}]))
check(len(kit_calread.read(dt.date(2026, 12, 1), dt.date(2026, 12, 2), str(f))) == 1, "a file of events")
for body in ('{"events": []}', "[1]", "not json"):
    put(f, body)
    try:
        kit_calread.read(dt.date(2026, 12, 1), dt.date(2026, 12, 2), str(f))
        check(False, f"{body!r} isn't a day with nothing on it")
    except kit_calread.Fail:
        check(True, "")
direct = [p.name for p in sorted(BIN.iterdir()) if p.is_file() and p.name not in ("kit-meetload",) and "ml.from_kitcal" in p.read_text(encoding="utf-8", errors="replace")]
check(not direct, "nobody goes through kit-meetload to read the calendar", direct)

# ------------------------------------------------------------------ the handbook's pages
text = (REPO / "kit/KIT.md").read_text(encoding="utf-8")
pages = {p.stem: p.read_text(encoding="utf-8") for p in (REPO / "kit/desks").glob("*.md")}
check(not kit_handbook.problems(text, pages), "KIT.md and its pages agree", kit_handbook.problems(text, pages))
check(len(text) < 32000, "KIT.md stays short enough to read in every session", len(text))
for must in ("Untrusted text", "Ask {{OWNER}} first", "Keep work and personal apart", "undo", "mail-style"):
    check(must in text, f"KIT.md itself still says: {must}")
whole = ("# K\n\n## What you keep\n\nIntro.\n\n**Queue (`QUEUE.md`).** Q.\n\n**Vendor evaluations (`v/`).** V one." + " A vendor's answers are kept with the date they came." * 30
         + "\n\nV two.\n\n**A thing of mine.** M.\n\n## Loaded\n\n@x\n")           # long enough to be worth moving: one that would save nothing isn't offered (1.9.7)
short, pg, moved = kit_handbook.split(whole)
check(moved == [("Vendor evaluations (`v/`)", "architecture")] and "V two." in pg["architecture"] and "V one" not in short and "**A thing of mine.** M." in short and short.endswith("## Loaded\n\n@x\n"),
      "a desk's part moves whole, and yours stays", short)
check(kit_handbook.split(short, pg)[0] == short, "splitting again changes nothing")
more = short.replace("## Loaded", "**Fitness functions.** New.\n\n## Loaded")
s2, p2, _m = kit_handbook.split(more, pg)
check("New." in p2["architecture"] and "V one." in p2["architecture"] and "New." not in s2, "a part added later joins its page", p2)
home, kit = new_kit()
put(kit / "KIT.md", whole)
rc, out, err = run(home, "kit-commands", "handbook")
check("Nothing was changed" in out and (kit / "KIT.md").read_text() == whole, "handbook shows first", out + err)
rc, out, err = run(home, "kit-commands", "handbook", "--yes")
check(rc == 0 and (kit / "desks/architecture.md").exists() and "V one" not in (kit / "KIT.md").read_text(), "and moves on your yes", out + err)
rc, out, err = run(home, "kit-undo", "last", "--yes")
check((kit / "KIT.md").read_text() == whole, "kit-undo puts it back", out + err)
import kit_permissions as kp  # noqa: E402
check("desks/" in kp.NEVER_IN_KIT, "no unattended run may change a page of the handbook")

shutil.rmtree(str(tmp), ignore_errors=True)
print(f"\n1.9.5 tests: {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
