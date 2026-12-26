#!/usr/bin/env python3
"""Kit 1.9.7's small additions about Kit itself: each a subcommand of a command that was already there. Made-up records in
throwaway Kits; nothing outside this computer is reached.

Run: python3 tests/test_small_ideas_197_kit.py
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time

from small197 import SHARED, check, done, new_kit, put, run, tmp

# ---- commands you haven't met (n61)
home, kit = new_kit("# Queue\n\n## Pat\n\n- [ ] **Pick up the dry cleaning before the shop closes, and the errands by its opening hours** (added 30-Nov-2026)\n\n## Kit\n\n## Waiting on others\n\n## Done\n")
rc, out, err = run(home, "kit-commands", "meet")
check(rc == 0 and out.startswith("A command you haven't met:") and "\nkit-errands: " in out and "Try: kit-errands" in out and "(\"Pick up the dry cleaning" in out,
      "one command you haven't used that fits something on your list, with the line to try", out + err)
rc, out2, err = run(home, "kit-commands", "meet", today="2026-12-03")
check(out2 == out, "the same one for the week", out2 + err)
rc, out, err = run(home, "kit-commands", "meet", "--brief", today="2026-12-03")
check(rc == 0 and out.splitlines()[0] == "A command you haven't met" and out.splitlines()[1].startswith("- kit-errands: "), "the weekly review's lines", out + err)
rc, out, err = run(home, "kit-commands", "meet", "--stop")
check("No more of these" in out and run(home, "kit-commands", "meet", "--brief")[1] == "" and "are off" in run(home, "kit-commands", "meet")[1], "it stops when you say so", out + err)
run(home, "kit-commands", "meet", "--start")
rc, out, err = run(home, "kit-commands", "meet", "--next")
check(rc == 0 and "kit-errands:" not in out, "--next never shows one again", out + err)

# ---- a new command's first month (n66)
rc, out, err = run(home, "kit-commands", "firstmonth")
check(rc == 0 and "No command is in its first month" in out, "the commands that were here when the watch began aren't new", out + err)
seen = kit / ".install/state/commands-seen.json"
d = json.loads(seen.read_text())
d["first"]["kit-errands"], d["first"]["kit-lent"] = "2026-10-20", "2026-11-25"
seen.write_text(json.dumps(d))
put(kit / ".install/logs/undone.jsonl", json.dumps({"at": "2026-11-01T10:00:00", "what": "kit-errands"}) + "\n" + json.dumps({"at": "2026-11-02T10:00:00", "what": "kit-touch"}) + "\n")
rc, out, err = run(home, "kit-commands", "firstmonth")
check(rc == 1 and "kit-errands: new 20-Oct-2026 (42 days); used 0, 0 errors, 1 put back. Its month is up: kit-commands verdict kit-errands keep|change|drop" in out
      and "kit-lent: new 25-Nov-2026 (6 days)" in out and "24 days to go" in out, "its use, its errors, and what was put back; put to you when the month is up", out + err)
rc, out, err = run(home, "kit-commands", "firstmonth", "--brief")
check(rc == 0 and out.splitlines()[0] == "A new command's first month is up" and "kit-errands" in out and "kit-lent" not in out, "the review asks once the month is up, and not before", out + err)
rc, out, err = run(home, "kit-commands", "verdict", "kit-errands", "keep", "used every Saturday")
check(rc == 0 and "kit-errands: keep. It won't be asked about again." in out and run(home, "kit-commands", "firstmonth", "--brief")[1] == "", "your verdict is kept, and it isn't asked again", out + err)
check("kit-errands: you said keep on 01-Dec-2026: used every Saturday" in run(home, "kit-commands", "firstmonth")[1] and run(home, "kit-commands", "verdict", "kit-nope", "keep")[0] == 1, "what you said is on the list; a command that isn't there")

# ---- try a new word (o5)
fake = tmp / "clone"
put(fake / "shared/bin/kit-demo", '#!/usr/bin/env python3\n"""kit-demo: the demo desk.\n\n  kit-demo list     every desk, and the Desks page\n"""\nx = desk_count = 1\n')
put(fake / "kit/KIT.md", "# Kit\n\nEach desk has its own page. An area is a group of commands.\n")
before = {p: p.read_bytes() for p in fake.rglob("*") if p.is_file()}
rc, out, err = run(home, "kit-commands", "word", "desk", "counter", "--root", fake)
check(rc == 0 and '"""kit-demo: the demo counter.' in out and "every counter, and the Counters page" in out and "Each counter has its own page." in out and "desk_count" not in out,
      "every line the word is shown on, as it would read with the other; a name in the code isn't a word shown", out + err)
check("'desk' appears on 3 lines in 2 files" in out and "Nothing was changed" in out and {p: p.read_bytes() for p in fake.rglob("*") if p.is_file()} == before, "and nothing is renamed", out)
rc, out, err = run(home, "kit-commands", "word", "desk", "area", "--root", fake)
check("'area' is already used 1 time: check it doesn't mean something else there" in out, "a word that's already used for something else is said", out + err)
check("isn't in the words Kit shows you" in run(home, "kit-commands", "word", "zeppelin", "airship", "--root", fake)[1], "a word that isn't there")

# ---- a newer oldest Python (o119)
rc, out, err = run(home, "kit-version", "python")
check(rc == 0 and "Kit runs on Python 3.8 and newer; this computer has " in out and "with no end date set" in out and "What a newer oldest Python (3.9) would give" in out, "where things stand, and what a newer oldest Python would give", out + err)
rc, out, err = run(home, "kit-version", "python", "--until", "2027-06-30")
check("Python 3.8 is supported until 30-Jun-2027 (211 days)." in out, "the day you set, and how long that is", out + err)
rc, out, err = run(home, "kit-version", "python", "--json")
j = json.loads(out)
check(j["until"] == "2027-06-30" and j["days_left"] == 211 and j["oldest"] == "3.8" and isinstance(j["marked_for_38"], int), "as JSON", out + err)
run(home, "kit-version", "python", "--clear")
check("with no end date set" in run(home, "kit-version", "python")[1], "and cleared")

# ---- a folder with a strange name, moved once (o120)
# Where this process can't write such a name at all (a locale that isn't UTF-8, outside Windows, which keeps names in Unicode whatever the
# locale), the spaces, the ampersand and the brackets are still tried.
odd = tmp / ("Büro 日本 & (old) place" if os.name == "nt" or "utf" in sys.getfilesystemencoding().lower() else "Buro & (old) place")
ohome = odd / "home"
okit = ohome / "Claude/Agents/kit"
for sub in (".install/logs", ".install/state", ".install/shared/morning", "briefs", "memory/context"):
    (okit / sub).mkdir(parents=True)
put(okit / ".install/shared/morning/config", "")
put(okit / "QUEUE.md", "# Queue\n\n## Pat\n\n## Kit\n\n## Waiting on others\n\n")
rc, out, err = run(ohome, "todo", "Water the plants")
check(rc == 0 and "Water the plants" in (okit / "QUEUE.md").read_text(), "a to-do added in a Kit under spaces, brackets, and another alphabet", out + err)
rc, out, err = run(ohome, "kit-errands", "place", "add", "Post office", "--hours", "Mon-Fri 9:00-17:00")
check(rc == 0 and (okit / "errands.json").exists(), "and a desk's own file kept there", out + err)
nhome = tmp / "new home"
shutil.move(str(ohome), str(nhome))
nkit = nhome / "Claude/Agents/kit"
HOOK = f"{okit}/.install/shared/bin/kit-hook"
put(nhome / ".claude/settings.json", json.dumps({
    "hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": HOOK}]}]},
    # and three that aren't an old place: this Kit by its own path (with the space in it), a line that runs a program from it, and a link on the web
    "env": {"KIT_HERE": str(nkit), "KIT_GUIDE": "https://example.com/Claude/Agents/kit/guide"},
    "statusLine": {"type": "command", "command": f"python3 {nkit}/.install/shared/bin/kit-status --short"},
    "permissions": {"allow": ["Bash(todo *)"]}}))
(nhome / ".local/bin").mkdir(parents=True)
try:
    os.symlink(str(okit / ".install/shared/bin/todo"), str(nhome / ".local/bin/todo"))
    os.symlink(str(nkit / "QUEUE.md"), str(nhome / ".local/bin/kit-fine"))
    linked = True
except (OSError, NotImplementedError):        # a Windows account that may not make links: the settings line is still found
    linked = False


def places(out):
    return [x for x in out.splitlines() if x.startswith("  ")]


rc, out, err = run(nhome, "kit-selftest", "moved")
check(rc == 1 and f"  ~/.claude/settings.json (Claude Code's settings) still points at {HOOK}" in places(out), "after a move: the settings line that points at the old place, with the whole of its path, spaces and all", out + err)
check((not linked or any(x.startswith("  ~/.local/bin/todo (a command's link) still points at ") and x.endswith("todo") for x in places(out))) and len(places(out)) == (2 if linked else 1)
      and ("2 places still point at an old place" if linked else "1 place still points at an old place") in out and "kit-fine" not in out and "example.com" not in out and "kit-status" not in out,
      "the link that points there too, and nothing else: not this Kit under its own name, not a link on the web", out + err)
rc, out, err = run(nhome, "kit-selftest", "moved", "--from", okit)
check(rc == 1 and len(places(out)) == (2 if linked else 1) and f"  ~/.claude/settings.json (Claude Code's settings) still points at {HOOK}" in places(out), "the same when you name the old folder", out + err)
rc, out, err = run(nhome, "kit-selftest", "moved", "--from", odd)
check(rc == 1 and len(places(out)) == (2 if linked else 1), "or the folder it was in", out + err)
rc, out, err = run(nhome, "kit-selftest", "moved", "--from", tmp / "never there")
check(rc == (1 if linked else 0) and len(places(out)) == (1 if linked else 0) and "settings.json" not in out, "a folder nothing points at: only the link that leads nowhere is said", out + err)
put(nkit / ".install/shared/morning/config", f"LIBRARY_ROOT={okit}/library\nOUTPUT={nkit}/out\n")
put(nhome / ".zshrc", f'export PATH="$HOME/.local/bin:{okit}/.install/shared/bin:$PATH"\nalias k="cd ~/Claude/Agents/kit"\n')
rc, out, err = run(nhome, "kit-selftest", "moved")
check(f"  ~/Claude/Agents/kit/.install/shared/morning/config (Kit's config) still points at {okit}/library" in places(out), "Kit's own config is read too", out + err)
check(f"  ~/.zshrc (your shell's start-up file) still points at {okit}/.install/shared/bin:$PATH" in places(out) and len(places(out)) == (4 if linked else 3),
      "and the shell's start-up file: the old place in a list of folders, and not the line that names this Kit by ~", out + err)
put(nkit / ".install/shared/morning/config", "")
os.remove(nhome / ".zshrc")
check("Water the plants" in run(nhome, "todo")[1] and "Post office" in run(nhome, "kit-errands", "places")[1], "and what it kept reads from the new place")
if linked:
    os.remove(nhome / ".local/bin/todo")
(nhome / ".claude/settings.json").write_text("{}")
rc, out, err = run(nhome, "kit-selftest", "moved")
check(rc == 0 and "Nothing Kit can see points at an old place" in out, "once they're put right, nothing points back", out + err)

# ---- how sure is this release? (o4)
reg = json.loads((SHARED / "commands.json").read_text())
put(fake / "shared/commands.json", {"about": reg["about"], "version": reg["version"], "areas": reg["areas"],
                                     "commands": [{"name": "kit-demo", "area": "day", "help": "A demo."}, {"name": "kit-mailer", "area": "day", "help": "Drafts mail."},
                                                  {"name": "kit-untried", "area": "ops", "help": "Nothing tries it."}]})
put(fake / "shared/bin/kit-mailer", '#!/usr/bin/env python3\n"""kit-mailer: drafts."""\nimport subprocess\nsubprocess.run(["kitmail", "draft"])\n')
put(fake / "shared/bin/kit-untried", '#!/usr/bin/env python3\n"""kit-untried."""\n')
put(fake / "tests/test_demo.py", 'run("kit-demo", "list")\nrun("kit-mailer", "draft")  # with a stand-in for kitmail\n')
rc, out, err = run(home, "kit-release", "sure", "--root", fake)
check(rc == 1 and "Your queue and day: 2 commands; 2 tried by a test, 1 of those with a stand-in at the edge; 0 never tried" in out and "Safety and operations: 1 commands; 0 tried by a test, 0 of those with a stand-in at the edge; 1 never tried: kit-untried" in out,
      "by what you do with Kit: tried, tried with a stand-in, and never tried", out + err)
check("Only imitated: the mail app (1 commands)" in out and "1 command no test names" in out, "what was only imitated is named", out)
rc, out, err = run(home, "kit-release", "sure", "--root", fake, "--json")
check(rc == 1 and json.loads(out)["day"]["imitated"] == [{"name": "kit-mailer", "stands_in_for": ["the mail app"]}], "as JSON", out + err)

# ---- what the backup hasn't got yet (n69)
home, kit = new_kit()
put(kit / "errands.json", "{}")
put(kit / "memory/context/notes.md", "x")
put(kit / "feedback/log.md", "x")
old = time.time() - 40 * 86400
for p in kit.rglob("*"):
    if p.is_file():
        os.utime(p, (old, old))
made = dt.datetime.now() - dt.timedelta(days=10)
put(kit / ".install/logs/backup-status.json", {"newest": "kit-backup-x.tar.gz", "made": made.isoformat(timespec="seconds"), "ok": True})
recent = time.time() - 2 * 86400
os.utime(kit / "errands.json", (recent, recent))
put(kit / "feedback/new.md", "private words that must not be shown")
rc, out, err = run(home, "kit-backup", "behind")
check(rc == 1 and f"The last good backup: {made:%d-%b-%Y %H:%M}." in out and "errands: 1 record added or changed since" in out and "feedback: 1 record" in out and "memory" not in out,
      "the desks with records the backup hasn't got, and none that it has", out + err)
check(out.index("errands:") < out.index("feedback:") and "private words" not in out and "new.md" not in out and "2 records in 2 desks the backup hasn't got yet" in out, "the oldest first; counts, never contents or file names", out)
put(kit / ".install/logs/backup-status.json", {"newest": "kit-backup-x.tar.gz", "made": (dt.datetime.now() + dt.timedelta(seconds=5)).isoformat(timespec="seconds"), "ok": True})
rc, out, err = run(home, "kit-backup", "behind")
check(rc == 0 and "the backup has everything" in out, "right after a good backup, nothing is behind", out + err)
put(kit / ".install/logs/backup-status.json", {"newest": "x", "made": made.isoformat(timespec="seconds"), "ok": False})
check("none that checked out" in run(home, "kit-backup", "behind")[1], "a backup that failed its check isn't the last good one")

# ---- one decision, every way it's told (o6)
put(kit / "briefs/pending-lessons.md", "<!-- kit-quality: a -->\n- lesson one\n<!-- kit-quality: b -->\n- lesson two\n")
put(kit / ".install/textback/pending.json", {"K7Q2": {"summary": "add milk to the errands list", "expires": time.time() + 3600}})
rc, out, err = run(home, "kit-approvals", "told")
check(rc == 0 and "Lessons to approve: 2 proposed lessons" in out and "  text:     2 proposed lessons (lessons to approve)" in out and '"status": "waiting"' in out
      and "  page:     - 2 proposed lessons: `read briefs/pending-lessons.md, then keep or drop each`" in out and "  out loud: " in out, "one waiting decision as a text, as JSON, on the page, and out loud", out + err)
check("2 decisions waiting, each told four ways from the same words; every telling carries the same words and the same status." in out, "and the tellings agree", out)
home3, kit3 = new_kit()
check("Nothing is waiting" in run(home3, "kit-approvals", "told")[1], "nothing waiting, nothing to tell")

# ---- named places on the internet (o1)
home, kit = new_kit()
put(kit / "models.json", {"providers": {"gateway": {"base_url": "https://llm.gateway.example.com/v1"}, "homebox": {"base_url": "http://192.168.1.50:11434/v1"}}})
rc, out, err = run(home, "kit-privacy", "places")
check(rc == 0 and "api.osv.dev: Kit's own list (known security problems" in out and "llm.gateway.example.com: your settings (named in models.json)" in out and "192.168.1.50" not in out
      and "your own computer and network: always" in out, "every place Kit may reach, on one list: its own, your network, and the ones in your settings", out + err)
check(run(home, "kit-privacy", "places", "check", "https://api.osv.dev/v1/querybatch")[0] == 0 and run(home, "kit-privacy", "places", "check", "http://192.168.1.50:11434/v1/models")[0] == 0
      and run(home, "kit-privacy", "places", "check", "https://llm.gateway.example.com/v1/chat")[0] == 0, "a listed place, your own network, and one your settings name may be reached")
rc, out, err = run(home, "kit-privacy", "places", "check", "https://tracker.example.net/collect")
check(rc == 1 and "tracker.example.net: not on the list; a request to it stops" in out, "a new one isn't on the list", out + err)
import kit_places  # noqa: E402
import kit_providers  # noqa: E402
try:
    kit_places.check("https://tracker.example.net/collect", "a test", kit)
    said = ""
except PermissionError as e:
    said = str(e)
check('tracker.example.net isn\'t on the list of places Kit may reach (a test). If it should be: kit-privacy places allow tracker.example.net --why "WHAT IT\'S FOR"' in said, "a request to it stops, with the line that would allow it", said)
os.environ["KIT_DIR"] = str(kit)
try:
    kit_providers._post("https://tracker.example.net/v1/chat", {}, {}, 1, retries=0)
    said = "it went"
except kit_providers.ProviderError as e:
    said = str(e)
check("isn't on the list of places Kit may reach" in said, "a model provider at an address nothing names is stopped before anything is sent", said)
rc, out, err = run(home, "kit-privacy", "places", "allow", "tracker.example.net", "--why", "the status page I watch")
check(rc == 0 and "Kit may reach it now, for: the status page I watch" in out and kit_places.ok("https://tracker.example.net/x", kit).startswith("you allowed it"), "allowed by you, with why", out + err)
check(run(home, "kit-privacy", "places", "allow", "other.example.net")[0] == 1, "allowing one needs its reason")
run(home, "kit-privacy", "places", "remove", "tracker.example.net")
check(kit_places.ok("https://tracker.example.net/x", kit) == "" and run(home, "kit-privacy")[0] in (0, 1), "and taken off again; the privacy map itself still runs")

# ---- what it was doing when it got stuck (n68)
e = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
e.update(KIT_DIR=str(kit), KIT_STUCK_AFTER="0.4", KIT_STUCK_SAY="1", PYTHONPATH=str(SHARED), PYTHONDONTWRITEBYTECODE="1")
slow = put(tmp / "slow.py", "import kit_stuck, time\nsecret = 'a private word'\nkit_stuck.watch('kit-demo')\ntime.sleep(1.2)\nprint('finished')\n")
r = subprocess.run([sys.executable, str(slow)], capture_output=True, text=True, env=e, timeout=30)
notes = sorted((kit / ".install/logs/stuck").glob("kit-demo-*.txt"))
check(r.returncode == 0 and r.stdout.strip() == "finished" and "kit-demo has run 0.4 seconds, longer than its usual: it's waiting on its own pause" in r.stderr and len(notes) == 1,
      "a command past its usual time says so, saves what it was waiting on, and still finishes", r.stdout + r.stderr)
text = notes[0].read_text() if notes else ""
check("Waiting on: its own pause" in text and "slow.py:4 <module>" in text and "a private word" not in text and "secret" not in text and "sleep" not in text, "the note holds places in the code, never a value or a line of it", text)
asks = put(tmp / "asks.py", "import kit_stuck\nkit_stuck.watch('kit-asks')\nx = input()\nprint('got ' + x)\n")
p = subprocess.Popen([sys.executable, str(asks)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e)
time.sleep(1.2)                               # three times its usual time, with nothing typed yet
said, errs = p.communicate("yes\n", timeout=30)
check(p.returncode == 0 and said.strip() == "got yes" and errs == "" and len(list((kit / ".install/logs/stuck").glob("kit-asks-*"))) == 0, "one that's waiting for you to type isn't stuck", said + errs)
chat = put(tmp / "chat.py", "import kit_stuck, time\nkit_stuck.watch('kit-chat')\ntime.sleep(0.8)\n")
r = subprocess.run([sys.executable, str(chat)], capture_output=True, text=True, env=dict(e, KIT_STUCK_AFTER=""), timeout=30)
check(r.stderr == "" and len(list((kit / ".install/logs/stuck").glob("kit-chat-*"))) == 0, "a command that waits by design isn't watched", r.stderr)
cmd = put(tmp / "kit-errands", "import sys, time\nimport kit_opts\nkit_opts.ready()\ntime.sleep(1.0)\n")
r = subprocess.run([sys.executable, str(cmd), "places"], capture_output=True, text=True, env=dict(e, KIT_STUCK_AFTER="0.3"), timeout=30)
check("kit-errands has run 0.3 seconds, longer than its usual" in r.stderr and len(list((kit / ".install/logs/stuck").glob("kit-errands-*.txt"))) == 1, "every command starts the watch as it starts", r.stderr)
rc, out, err = run(home, "kit-errands", "places", KIT_STUCK_AFTER="off")
check(rc == 0 and err == "", "and it can be turned off for a run", out + err)

done("small ideas about Kit itself (1.9.7)")
