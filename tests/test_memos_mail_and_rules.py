#!/usr/bin/env python3
"""Tests for the 1.8.49 ideas about Kit's own reach: voice memos to to-dos (kit-memo), mail pretending to be you (kit-imposter),
a change to the settings seen before it's saved (kit-settings look), the desks (kit-settings desks), allow rules nothing uses
(kit-permissions prune), the JSON each command promises (kit-commands contracts), and a month of awkward dates (kit-selftest
dates). Made-up people, mail, and rules; nothing is sent, and no real settings, sessions, or schedule is read.

  python3 tests/test_memos_mail_and_rules.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-memos-"))
KIT, HOME = TMP / "kit", TMP / "home"
MORNING = KIT / ".install/shared/morning"
MORNING.mkdir(parents=True)
(KIT / ".install/shared/schema").mkdir()
(KIT / "briefs").mkdir()
(KIT / "inbox/memos").mkdir(parents=True)
(HOME / ".claude/projects/p").mkdir(parents=True)
shutil.copy(str(REPO / "shared/schema/config.schema.json"), str(KIT / ".install/shared/schema/config.schema.json"))
shutil.copy(str(REPO / "shared/morning/config.example"), str(MORNING / "config.example"))
CONFIG = MORNING / "config"
CONFIG.write_text((REPO / "shared/morning/config.example").read_text(encoding="utf-8").replace('OWNER_NAME="Alex"', 'OWNER_NAME="Sam Lee"')
                  .replace('IMPOSTER_NAMES=""', 'IMPOSTER_NAMES="Pastor Lee"').replace('KITMAIL_ME=""', 'KITMAIL_ME="sam@example.com; Lee, Sam"'), encoding="utf-8")
(KIT / "QUEUE.md").write_text("# Queue\n\n## Sam Lee\n\n## Kit\n\n## Done\n", encoding="utf-8")
os.environ.update(KIT_DIR=str(KIT), HOME=str(HOME), USERPROFILE=str(HOME), KIT_TODAY="2027-01-05", KIT_NOW="2027-01-05T10:00:00", TZ="America/New_York")
if hasattr(time, "tzset"):
    time.tzset()
for k in ("CLAUDE_CONFIG_DIR", "OWNER_NAME", "MEMO_TRANSCRIBE"):
    os.environ.pop(k, None)
sys.path.insert(0, str(REPO / "shared"))
import kit_awkward as ka  # noqa: E402
import kit_contracts as kx  # noqa: E402
import kit_imposter as ki  # noqa: E402
import kit_lookahead  # noqa: E402
import kit_memos as km  # noqa: E402
import kit_producers as kp  # noqa: E402
import kit_prune as pr  # noqa: E402
import kit_setup  # noqa: E402
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n     {str(detail)[:1500]}"))


def run(tool, *args, stdin=None, **env):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True, input=stdin,
                       encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8", **env), timeout=300)
    return r.returncode, r.stdout, r.stderr


# ---- voice memos
SAID = ("Um, okay so remind me to call Dana Poe about the roof by Friday and I need to buy light bulbs tomorrow. Also send the the invoice for "
        "work. For the sermon, talk about the vine. It never hurries. Oh I have to work on the budget.")
got = km.propose(SAID)
ok([(r["kind"], r["text"], r["who"], r["by"], r["work"]) for r in got] == [
    ("call", "the roof", "Dana Poe", "friday", False), ("todo", "Buy light bulbs", "", "tomorrow", False), ("todo", "Send the invoice", "", "", True),
    ("note", "For the sermon, talk about the vine. It never hurries", "", "", False), ("todo", "Work on the budget", "", "", False)],
   "a memo becomes a call, to-dos, and a note", got)
ok(km.propose("Um, okay. Uh.") == [], "nothing said, nothing proposed")
D = dt.date(2027, 1, 5)
ok([km.day_of(x, D) for x in ("friday", "tuesday", "tonight", "next week", "january 3rd", "february 30", "someday")] ==
   [dt.date(2027, 1, 8), dt.date(2027, 1, 12), D, dt.date(2027, 1, 11), dt.date(2028, 1, 3), None, None], "the day each one means")


def box(kind, body):
    return struct.pack(">I4s", len(body) + 8, kind) + body


REC = json.dumps({"attributedString": {"attributeTable": [], "runs": ["Remember to ", 0, "water the plants.", 1]}, "locale": "en"}).encode()
AUDIO = TMP / "New Recording.m4a"
AUDIO.write_bytes(box(b"ftyp", b"M4A ") + box(b"mdat", b"x" * 500) + box(b"moov", box(b"mvhd", b"0" * 30) + box(b"trak", box(b"udta", box(b"tsrp", REC)))))
ok(km.embedded(AUDIO) == "Remember to water the plants.", "the phone's own transcript, read out of the recording")
BAD = TMP / "broken.m4a"
BAD.write_bytes(b"\x00\x00\x00\x03moov" + os.urandom(60))
ok(km.embedded(BAD) == "", "a broken recording is no transcript, not a crash")
(KIT / "inbox/memos/a.txt").write_text(SAID, encoding="utf-8")
c, o, e = run("kit-memo")
ok(c == 0 and "M1.1  call Dana Poe: the roof, by Fri 08-Jan" in o and "M1.5" in o, "proposed, numbered", o + e)
ok("light bulbs" not in (KIT / "QUEUE.md").read_text(encoding="utf-8"), "nothing is on the list before a yes")
c, o, e = run("kit-memo", "brief")
ok("5 things from your voice memos wait for your yes" in o and "roof" not in o, "the brief has a count, not the words", o + e)
c, o, e = run("kit-memo", "yes", "M1.2", "M1.5", "M1.4")
Q = (KIT / "QUEUE.md").read_text(encoding="utf-8")
ok(c == 0 and "**Buy light bulbs**: due 06-Jan-2027" in Q and "**Work on the budget** (added" in Q, "a yes adds them, and \"work on\" isn't a work tag", o + e + Q)
ok("the vine" in (KIT / "memos/notes-sermon.md").read_text(encoding="utf-8"), "a thought for a sermon is a note")
c, o, e = run("kit-memo", "yes", "M1.2")
ok("settled already" in o and (KIT / "QUEUE.md").read_text(encoding="utf-8") == Q, "a second yes adds nothing", o + e)
run("kit-memo", "no", "M1")
c, o, e = run("kit-memo", "add", AUDIO)
ok("water the plants" in o.lower() and "M2.1" in o, "a recording with a transcript", o + e)
c, o, e = run("kit-memo", "add", BAD, PATH="")
ok(c == 1 and "no transcript in it" in e, "one with none, and no speech program here", o + e)
if os.name != "nt":
    c, o, e = run("kit-memo", "add", BAD, MEMO_TRANSCRIBE="/bin/echo Remember to lock the shed.")
    ok(c == 0 and "Lock the shed" in o, "your own speech command", o + e)
    ok(oct((KIT / "memos").stat().st_mode & 0o777) == "0o700" and (KIT / "memos/.gitignore").read_text() == "*\n", "memos are yours alone")

# ---- mail pretending to be you
ME = ki.mine(CONFIG.read_text(encoding="utf-8"))
ok(ME == {"names": ["Sam Lee", "Pastor Lee"], "addresses": ["sam@example.com"]}, "your names and addresses, from the settings", ME)


def judge(t):
    return ki.judge(ki.parse(t), ME)


CON = "From: Pastor Sam Lee <pastorlee01@example.com>\nSubject: Hello\n\nAre you available? I need a favor. Buy gift cards, keep this between us.\n"
ok(judge(CON)["level"] == "imposter" and "gift cards" in judge(CON)["asks"], "the gift card message", judge(CON))
ok(judge("Did you send this?\n\n-- Forwarded message --\nFrom: Pastor Lee <x@example.com>\nDate: Mon\nSubject: Quick\n\nAre you free?\n")["level"] == "suspect",
   "forwarded by a member, before it asks for anything")
ok(judge("From: Sam Lee <sam@example.com>\nSubject: x\n\nBuy gift cards for the raffle right away\n")["level"] == "clear", "your own mail is yours")
ok(judge("From: Dana Lee <dana@example.com>\nSubject: potluck\n\nBring gift cards\n")["level"] == "clear", "someone who shares your last name isn't you")
ok(judge("From: Sam Lee via Sign <no-reply@example.com>\nSubject: Please sign\n\nSam Lee sent you a document\n")["level"] == "clear", "a service writing for you")
ok(judge("From: S\u0430m L\u0435e <office@example.com>\nSubject: x\n\nhi\n")["level"] == "suspect", "look-alike letters")
ok(judge("Received: x\nMIME-Version: 1.0\nFrom: Sam Lee <sam@example.com>\nReply-To: bad@example.com\nSubject: urgent\nContent-Type: text/plain\n\nwire transfer\n")
   ["level"] == "imposter", "your own address, with replies going somewhere else")
ok(judge("From: Office <o@example.com>\nSubject: x\n\nneed itunes cards asap\n\nSam Lee\n")["level"] == "imposter", "signed with your name at the end")
c, o, e = run("kit-imposter", "check", "-", stdin=CON)
ok(c == 1 and "Someone is pretending to be you." in o, "check", o + e)
c, o, e = run("kit-imposter", "check", "-", stdin="no from line here")
ok(c == 2 and "From line" in e, "no From line", o + e)
c, o, e = run("kit-imposter", "warn", "--to", "First Church; Hope Church")
W = sorted((KIT / "briefs/drafts").glob("imposter-warning-*.md"))
T = W[0].read_text(encoding="utf-8") if W else ""
ok(len(W) == 2 and "pastorlee01@example.com" in T and "gift cards" in T and "Kit drafted this and never sends it" in T, "a warning drafted for each group", o + e + T)
if os.name != "nt":
    BIN = TMP / "bin"
    BIN.mkdir()
    LIST = json.dumps([{"id": "A|1", "from": "Pastor Lee <new@example.com>", "subject": "Hello"}, {"id": "A|2", "from": "Pat <pat@example.com>", "subject": "Hi"}])
    (BIN / "kitmail").write_text(f"#!/bin/sh\nif [ \"$1\" = inbox ]; then cat <<'X'\n{LIST}\nX\nelse echo \"$3\" >> {TMP}/opened; printf 'From: Pastor Lee <new@example.com>\\nSubject: Hello\\n"
                                 "--------------------------\\nGift cards please\\n'; fi\n")
    (BIN / "kitmail").chmod(0o755)
    PATHS = f"{BIN}{os.pathsep}{os.environ['PATH']}"
    c, o, e = run("kit-imposter", "brief", PATH=PATHS)
    ok(c == 0 and "uses your name from new@example.com and asks for gift cards" in o, "the morning brief names it", o + e)
    ok((TMP / "opened").read_text() == "A|1\n", "only the one using your name is opened")
    c, o, e = run("kit-imposter", "brief", PATH=PATHS)
    ok(c == 0 and o == "", "once, not every morning", o + e)
    c, o, e = run("kit-imposter", "brief", PATH=PATHS, IMPOSTER_WATCH="off")
    ok(o == "", "off is off")

# ---- see it before you save it, and the desks
DAY = "2027-01-04"
(KIT / f"briefs/{DAY}.md").write_text("# Morning brief\n\n## To-dos\n\n- Send the plan [work]\n- Renew the registration (personal)\n\n## Prayer list\n\n- Two in the hospital\n", encoding="utf-8")
(KIT / "briefs/extra-wsjf.txt").write_text("Demands by cost of delay\n- one\n- two\n", encoding="utf-8")
HOOKS = KIT / ".install/brief.d"
HOOKS.mkdir()
(HOOKS / "30-garden").write_text("#!/bin/sh\n# kit-audience: personal\nkit-garden brief\n", encoding="utf-8")
(HOOKS / "40-shed").write_text("#!/bin/sh\necho x\n", encoding="utf-8")
(HOOKS / "30-garden").chmod(0o755)
(HOOKS / "40-shed").chmod(0o644)
before = {p: p.read_bytes() for p in KIT.rglob("*") if p.is_file()}
c, o, e = run("kit-settings", "look", "ONEDRIVE_PUBLISH_DIR=/tmp/phone", "PUBLISH_PERSONAL=on", "WSJF_BRIEF=off")
ok(c == 0 and "OneDrive, for the phone: 0 items now" in o and "+ Prayer list" in o, "what the phone would newly get", o + e)
ok("Demands by cost of delay: gone from the weekly review (it last had 2 lines" in o and "Nothing was saved." in o, "the section it takes out", o)
c, o, e = run("kit-settings", "look", "ONEDRIVE_PUBLISH_DIR=/tmp/phone", "PUBLISH_PERSONAL=off")
ok("To-dos" in o and "Prayer" not in o, "with personal publishing off, only what's work", o + e)
c, o, e = run("kit-settings", "look", "QUIET_HOURS=22:00-06:00")
ok("QUIET_HOURS:" in o and "22:00-06:00" in o, "a time of day it moves", o + e)
c, o, e = run("kit-settings", "look", "ALLOW_TOOLS=Bash(*)")
ok(c != 0, "a setting the page won't change isn't tried either", o + e)
c, o, e = run("kit-settings", "look", "NOT_A_SETTING=1")
ok(c != 0 and "isn't one of Kit's run settings" in e, "one Kit doesn't have", o + e)
c, o, e = run("kit-settings", "desks", "--json")
rows = {r["name"]: r for r in json.loads(o)}
ok(rows["30-garden"]["on"] == (True if os.name != "nt" else rows["30-garden"]["on"]) and rows["30-garden"]["audience"] == "personal", "your own desk", rows["30-garden"])
ok(rows["40-shed"]["audience"] == "private", "one that doesn't say who it's for is private")
ok(rows["wsjf"]["lines"] == 2 and rows["wsjf"]["switch"] == "WSJF_BRIEF" and rows["ppmx-pulse"]["on"] is False, "Kit's own, with their setting", rows["wsjf"])
ok("hospital" not in o and "one" not in [r.get("lines") for r in rows.values()], "counts, never the words")
ok({p: p.read_bytes() for p in KIT.rglob("*") if p.is_file() and "__pycache__" not in p.parts} ==
   {p: b for p, b in before.items() if "__pycache__" not in p.parts}, "looking changes no file")
names = [p.name for p in kp.PRODUCERS]
ok(len(names) == len(set(names)) and all(n in kp.ka.BUILTIN_EXTRAS for n in names) and all(n in names for n in kp.ka.BUILTIN_EXTRAS),
   "every section Kit can write is in the table, once, with who it's for")

# ---- allow rules
SET = HOME / ".claude/settings.json"
RULES = ["Bash(kit-tables *)", "Bash(git *)", "Bash(ls *)", "mcp__calendar__list", "mcp__mail", "Read(~/x/**)", "Bash(npm test)", "Bash(kit-power *)"]


def settings():
    SET.write_text(json.dumps({"permissions": {"allow": RULES, "ask": [], "deny": []}, "model": "x"}, indent=2), encoding="utf-8")


settings()
(KIT / ".install/manifest.json").write_text(json.dumps({"settings": {"added": {"allow": ["Bash(kit-tables *)"], "ask": [], "additionalDirectories": []},
                                                                    "created_lists": []}}), encoding="utf-8")


def say(day, *cmds, tools=()):
    rows = [{"timestamp": f"{day}T09:00:00Z", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": x}}]}} for x in cmds]
    rows += [{"timestamp": f"{day}T09:00:00Z", "message": {"content": [{"type": "tool_use", "name": t, "input": {}}]}} for t in tools]
    with open(HOME / ".claude/projects/p/s.jsonl", "a", encoding="utf-8") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))


say("2026-12-20", "cd /x && git status --short", "git log --oneline | head", tools=["mcp__mail__read"])
c, o, e = run("kit-permissions", "prune")
ok(c == 0 and "short of 90 days" in o and "Not used in 90 days" not in o, "sessions that don't go back far enough propose nothing as unused", o + e)
ok("Bash(git *): it allows every git command" in o and "Bash(git status *)" in o and "Bash(git log *)" in o, "a rule broader than what was run, and what would do", o)
ok("Bash(kit-power *): it also allows resume" in o, "one of Kit's commands allowed past what Kit asks about", o)
say("2026-09-20", "ls -la", "npm test")
(KIT / ".install/state/rule-use.json").unlink()
c, o, e = run("kit-permissions", "prune", "--json")
d = json.loads(o)
gone = [r["rule"] for r in d["proposals"] if r["kind"] == "unused"]
ok(gone == ["Bash(kit-tables *)", "Bash(ls *)", "mcp__calendar__list", "Bash(npm test)", "Bash(kit-power *)"] and d["cant_judge"] == 1, "what nothing has used", d)
was = SET.read_bytes()
c, o, e = run("kit-permissions", "prune", "--remove", "1,2")
ok(c == 0 and "Would take out 2" in o and SET.read_bytes() == was, "without --yes it only shows them", o + e)
c, o, e = run("kit-permissions", "prune", "--remove", "77", "--yes")
ok(c == 2 and SET.read_bytes() == was, "a number that isn't there", o + e)
c, o, e = run("kit-permissions", "prune", "--remove", "1,2", "--yes")
left = json.loads(SET.read_text(encoding="utf-8"))
ok(c == 0 and left["permissions"]["allow"] == [r for r in RULES if r not in ("Bash(kit-tables *)", "Bash(ls *)")] and left["model"] == "x", "two taken out, the rest as it was", o + e)
ok(any(p.read_bytes() == was for p in (KIT / ".install/backups").glob("*-before-prune/settings.json")), "after a copy")
man = json.loads((KIT / ".install/manifest.json").read_text(encoding="utf-8"))
ok(man["settings"]["declined"] == ["Bash(kit-tables *)"], "one of Kit's own is noted as declined", man)
perms = {"allow": list(left["permissions"]["allow"]), "ask": [], "additionalDirectories": []}
kit_setup.merge_rules(perms, man["settings"])
ok("Bash(kit-tables *)" not in perms["allow"] and "Bash(kit-a11y)" in perms["allow"], "and an update doesn't put it back")
(HOME / ".claude/projects/p/s.jsonl").unlink()
c, o, e = run("kit-permissions", "prune", "--json", KIT_TODAY="2027-01-20")
ok([r["rule"] for r in json.loads(o)["proposals"] if r["kind"] == "unused"][0] == "mcp__calendar__list" and
   "Bash(git *)" not in [r["rule"] for r in json.loads(o)["proposals"] if r["kind"] == "unused"], "it still knows once the old sessions are deleted", o + e)

# ---- output contracts
A = kx.shape({"n": 1, "rows": [{"id": "a", "due": None}, {"id": "b", "due": "x", "tag": "t"}], "by": {"2027-01-01": 1, "2027-01-02": 2}})
ok(A == {"by": {"*": "number"}, "n": "number", "rows": [{"due": {"or": ["nothing", "text"]}, "id": "text", "tag": {"or": ["missing", "text"]}}]}, "an answer's shape", A)
ok(kx.breaks(A, kx.shape({"n": 2, "rows": [{"id": "z", "due": None, "more": 1}], "by": {"2028-01-01": 3}})) == [], "a new key breaks nothing")
ok(kx.breaks(A, kx.shape({"n": "2", "rows": [{"due": "x"}], "by": {}})) == ["n was number, and is text now", "rows[].id is gone"], "a key gone, and one that changed kind",
   kx.breaks(A, kx.shape({"n": "2", "rows": [{"due": "x"}], "by": {}})))
c, o, e = run("kit-commands", "contracts")
ok(c == 0 and " 0 problems" in o, "every command another one reads keeps its promise", o + e)
ok(kx.missing([], {"kit-x list": ["kit-y"]}) == [("kit-x list", ["kit-y"])], "a reader with no example is named")

# ---- awkward dates
if os.name != "nt":
    ok(not ka.exists(dt.datetime(2028, 3, 12, 2, 30)) and ka.twice(dt.datetime(2028, 11, 5, 1, 30)) and ka.exists(dt.datetime(2028, 3, 12, 3, 0)),
       "the hour that isn't there, and the one that comes twice")
    J = [{"name": "Backup", "times": [{"at": "02:30", "days": [7]}]}, {"name": "Night", "times": [{"at": "01:15", "days": [1, 2, 3, 4, 5, 6, 7]}, {"at": "23:55", "days": [1]}]}]
    ok([x[:3] for x in ka.clock_change(J, 2028)] == [("Backup", "02:30", "skipped"), ("Night", "01:15", "twice")] and ka.late_night(J) == [("Night", "23:55")],
       "runs a clock change would skip or repeat, and one that ends the next day", ka.clock_change(J, 2028))
rep = ka.report(REPO / "shared", 2027, [])
ok(len(rep["moments"]) >= 8 and rep["problems"] == [], "Kit's own part of the brief and the daily commands, on every awkward date", rep["problems"])

print(f"\nmemo, mail, and rule tests: {P} passed, {F} failed")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if F else 0)
