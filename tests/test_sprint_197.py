#!/usr/bin/env python3
"""Kit 1.9.7: the shared parts every command stands on (one reader of the settings, one today, one opt, one lock, one list you choose
from, one note of work that was stopped, one check before a page is printed, one way to read a file and to call a program), and the
small additions built on them. Made-up data in throwaway Kits.

Run: python3 tests/test_sprint_197.py
"""
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
BIN = SHARED / "bin"
sys.path.insert(0, str(SHARED))
n, fails = 0, []
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-197-")).resolve()
os.environ["KIT_DIR"] = str(tmp / "none")
WIN = os.name == "nt"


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
    for d in (".install/logs", ".install/state", ".install/shared/morning", "briefs", "memory/context", "journal"):
        (kit / d).mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text("")
    (kit / "QUEUE.md").write_text("# Queue\n\n## Pat\n\n## Kit\n\n")
    return home, kit


def env_of(home, today="2026-12-01", **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "TERM_SESSION", "XPC_", "ASK_", "WRAP_"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY=today, **env)
    return e


def run(home, tool, *args, inp=None, today="2026-12-01", **env):
    r = subprocess.run([sys.executable, str(BIN / tool), *map(str, args)], capture_output=True, encoding="utf-8", errors="replace", env=env_of(home, today, **env), input=inp, timeout=120)
    return r.returncode, r.stdout, r.stderr


def code(home, text, today="2026-12-01", **env):
    r = subprocess.run([sys.executable, "-c", f"import sys\nsys.path.insert(0, {str(SHARED)!r})\n" + text], capture_output=True, encoding="utf-8", errors="replace", env=env_of(home, today, **env), timeout=120)
    return r.returncode, r.stdout, r.stderr


def put(p, text):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return p


# ------------------------------------------------------------------ the handbook: a move that saves nothing isn't offered
import kit_handbook  # noqa: E402
home, kit = new_kit()
small = "# K\n\n## What you keep\n\nIntro.\n\n**Queue (`QUEUE.md`).** Q.\n\n**Vendor evaluations (`v/`).** V one.\n\n## Loaded\n\n@x\n"
put(kit / "KIT.md", small)
rc, out, err = run(home, "kit-commands", "handbook")
check(rc == 0 and "nothing is moved" in out and "tokens less" not in out, "a part too short to be worth a page isn't offered", out + err)
rc, out, err = run(home, "kit-commands", "handbook", "--yes")
check((kit / "KIT.md").read_text() == small and not (kit / "desks").exists(), "nor moved on a yes", out + err)
text = (REPO / "kit/KIT.md").read_text(encoding="utf-8")
pages = {p.stem: p.read_text(encoding="utf-8") for p in (REPO / "kit/desks").glob("*.md")}
stale = re.sub(r"(- \*\*`desks/time\.md`\*\*[^\n]*?)\(kit-actions\)", r"\1(kit-nothing)", text, count=1)
check(stale != text and any("desks/time.md doesn't say" in x for x in kit_handbook.problems(stale, pages)) and not kit_handbook.problems(text, pages), "a line of the list that's behind its page is said")
home, kit = new_kit()
put(kit / "KIT.md", stale)
for name, body in pages.items():
    put(kit / "desks" / f"{name}.md", body)
rc, out, err = run(home, "kit-commands", "handbook")
check(rc == 1 and "its list of the pages is behind them" in out and "--yes writes the list again" in out and "tokens less" not in out, "and offered as what it is: the list written again", out + err)
rc, out, err = run(home, "kit-commands", "handbook", "--yes")
check(rc == 0 and "(kit-nothing)" not in (kit / "KIT.md").read_text() and run(home, "kit-commands", "handbook")[0] == 0, "done on a yes, and then they match", out + err)

# ------------------------------------------------------------------ one today, one opt, one flag
import kit_args  # noqa: E402
import kit_day  # noqa: E402
import kit_desk  # noqa: E402


class Mine(Exception):
    pass


opt = kit_args.taking(Mine)
a = ["x", "--note", "--yes", "--by", "fri"]
check(opt(a, "--note") == "--yes" and opt(a, "--by") == "fri" and a == ["x"] and opt(a, "--none", 7) == 7, "a command's own opt takes the word after its name, whatever it is")
try:
    opt(["--by"], "--by")
    check(False, "an option with nothing after it")
except Mine as e:
    check(str(e) == "--by needs a value", "an option with nothing after it is that command's own kind of error", e)
try:
    kit_desk.opt(["--note", "--yes"], "--note")
    check(False, "kit_desk's own opt refuses a value that's the next option")
except kit_desk.Fail:
    check(True, "kit_desk's own opt refuses a value that's the next option")
a = ["--yes", "x", "--yes"]
check(kit_args.flag(a, "--yes") and a == ["x"] and not kit_args.flag(a, "--yes"), "a flag given twice is taken once")
os.environ["KIT_TODAY"] = "2026-12-24"
check(kit_day.today() == dt.date(2026, 12, 24), "today is the day a test says")
del os.environ["KIT_TODAY"]
check(kit_day.today() == dt.date.today(), "or today")   # real clock: with no made-up day, kit_day's today is the clock's own
same = []
for p in sorted(SHARED.glob("*.py")) + sorted(BIN.iterdir()):
    try:
        src = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        continue
    if p.name in ("kit_day.py", "kit_args.py"):
        continue
    if re.search(r'def today\(\):\n    s = os\.environ\.get\("KIT_TODAY"\)\n    return dt\.date\.fromisoformat\(s\) if s else dt\.date\.today\(\)\n', src) \
            or re.search(r'def today\(\):\n    return dt\.date\.fromisoformat\(os\.environ\["KIT_TODAY"\]\) if os\.environ\.get\("KIT_TODAY"\) else dt\.date\.today\(\)\n', src) \
            or re.search(r'def opt\(argv, (name|flag), default=None\):\n    if \1 in argv:\n        i = argv\.index\(\1\)\n        if i \+ 1 >= len\(argv\):\n            raise \w+\(f"\{\1\} needs a value"\)\n', src) \
            or "def flag(argv, name):\n    if name in argv:\n        argv.remove(name)\n        return True\n    return False\n" in src:
        same.append(p.name)
check(not same, "no command keeps its own copy of today, opt or flag", same)

# ------------------------------------------------------------------ one lock
import kit_lock  # noqa: E402
home, kit = new_kit()
lock = kit / ".install/tmp/locks/job.lock"
HOLD = f"import sys, time\nsys.path.insert(0, {str(SHARED)!r})\nimport kit_lock\nwith kit_lock.Job({str(lock)!r}, 'busy'):\n    print('held', flush=True)\n    time.sleep(30)\n"
h = subprocess.Popen([sys.executable, "-c", HOLD], stdout=subprocess.PIPE, text=True, env=env_of(home))
h.stdout.readline()
try:
    with kit_lock.Job(lock, "another index run is going; try again when it finishes", Mine):
        check(False, "a second job of the same kind")
except Mine as e:
    check("another index run is going" in str(e) and "(program " in str(e), "a second job of a kind is told at once, and which program has the first", e)
check(kit_lock.busy(lock), "busy() says so, and takes nothing")
began = time.time()
rc, out, err = code(home, f"import kit_lock\nprint(kit_lock.take(open({str(lock)!r}, 'a+'), 3, 'the library index'))")
check(out.strip() == "False" and "Waiting for the library index" in err and "has it" in err and 2.5 < time.time() - began < 30, "a wait says what it waits for after two seconds, and gives up at its limit", out + err)   # stopwatch: the lock is held for good and the limit is 3 seconds; under 30 means it gave up at its limit
h.kill()
h.wait()
check(not kit_lock.busy(lock), "a lock goes when its program does")
with kit_lock.Job(lock, "busy"):
    check(kit_lock.busy(lock) if not WIN else True, "held while the block runs")
check(not kit_lock.busy(lock), "and let go after it")
if not WIN:                                    # how Windows is asked for the lock, tried here with a stand-in for its module
    import types
    asked = []
    fake = types.ModuleType("msvcrt")
    fake.LK_NBLCK, fake.LK_UNLCK = 2, 0
    fake.locking = lambda fd, how, size: asked.append((how, os.lseek(fd, 0, os.SEEK_CUR), size))
    sys.modules["msvcrt"] = fake
    try:
        other = kit / ".install/tmp/locks/windows.lock"
        with open(other, "a+", encoding="utf-8") as f:
            kit_lock._windows(f, fake.LK_NBLCK)
            kit_lock.note(f)
            by = kit_lock.who(f)                   # read through the same open file, which now holds what it read
            kit_lock._windows(f, fake.LK_NBLCK)
            kit_lock._windows(f, fake.LK_UNLCK)
            at = (f.tell(), os.lseek(f.fileno(), 0, os.SEEK_CUR))
        check(asked == [(2, kit_lock.LOCK_AT, 1), (2, kit_lock.LOCK_AT, 1), (0, kit_lock.LOCK_AT, 1)] and "(program " in by and at == (0, 0) and other.stat().st_size < 200,
              "on Windows what's locked is one byte far past the holder's note, which stays readable; the file is left at its start and no longer", (asked, by, at, other.stat().st_size))
    finally:
        del sys.modules["msvcrt"]
home, kit = new_kit()
f = put(kit / "desk/rows.json", {"rows": []})
HOLD2 = f"import sys, time\nsys.path.insert(0, {str(SHARED)!r})\nimport kit_ledger\nwith kit_ledger.locked({str(f)!r}, wait=30):\n    print('held', flush=True)\n    time.sleep(30)\n"
h = subprocess.Popen([sys.executable, "-c", HOLD2], stdout=subprocess.PIPE, text=True, env=env_of(home))
h.stdout.readline()
rc, out, err = code(home, f"import kit_ledger\ntry:\n    with kit_ledger.locked({str(f)!r}, desk='kit-x', wait=3):\n        print('got it')\nexcept kit_ledger.LedgerBusy as e:\n    print('BUSY', e)")
h.kill()
h.wait()
check("BUSY" in out and f"Waiting for {pathlib.Path('desk/rows.json')}, which another Kit command is saving" in err and "It gives up in 1 second." in err,
      "a desk's record waits the same way: a word after two seconds, then its limit", out + err)
src = (BIN / "kit-library").read_text(encoding="utf-8") + (SHARED / "kit_ledger.py").read_text(encoding="utf-8") + (SHARED / "kit_queue.py").read_text(encoding="utf-8") + (BIN / "kit-cost").read_text(encoding="utf-8")
check("fcntl" not in src and "msvcrt" not in src, "the index, the records, the to-do list and the cost ledger all take Kit's one lock")

# ------------------------------------------------------------------ a number is the row you saw (M05)
import kit_shown  # noqa: E402
home, kit = new_kit()
kit_shown.show("x", ["a", "b", "c"], kit)
try:
    kit_shown.number("x", 2, ["a", "c"], "kit-x list", Mine, kit=kit)
    check(False, "a row that's gone")
except Mine as e:
    check(str(e) == "Number 2 of the list you were shown (b) isn't on it any more. Nothing was changed: `kit-x list` shows the list as it is now, with its numbers.", "a number whose row is gone says so, in the command's own kind of error", e)
check(kit_shown.number("x", 3, ["a", "c"], "kit-x list", Mine, kit=kit) == 1, "and one whose row moved up still finds it")
kit_shown.show("ids", ["id1", "id2"], kit)
try:
    kit_shown.number("ids", 1, ["id2"], "kit-x list", Mine, kit=kit, says=lambda i: "the first goal")
    check(False, "a list kept as ids")
except Mine as e:
    check("(the first goal)" in str(e) and "id1" not in str(e), "a list kept as ids names the row in words", e)
for a in ("Pat Lee",):
    rc, out, err = run(home, "kit-feedback", "add-person", a)
for text in ("Write the runbook", "Lead a review", "Present at the forum"):
    rc, out, err = run(home, "kit-feedback", "add", "Pat Lee", text, "--kind", "goal")
rc, out, err = run(home, "kit-feedback", "show", "Pat Lee")
check(rc == 0 and "1. Write the runbook" in out and "3. Present at the forum" in out, "three goals, shown with their numbers", out + err)
rc, out, err = run(home, "kit-feedback", "done", "Pat Lee", "1")
rc2, out2, err2 = run(home, "kit-feedback", "done", "Pat Lee", "3")
check(rc == 0 and "Done: Write the runbook" in out and rc2 == 0 and "Done: Present at the forum" in out2, "finishing 1 and then 3 finishes the third you saw, not what moved into its place", out + err + out2 + err2)
rc, out, err = run(home, "kit-feedback", "done", "Pat Lee", "1")
check(rc != 0 and "Write the runbook" in (out + err) and "isn't on it any more" in (out + err) and "Nothing was changed" in (out + err), "a number already finished is refused, with what it was", out + err)
rc, out, err = run(home, "kit-feedback", "show", "Pat Lee")
check("1. Lead a review" in out and "2. " not in out, "and looking again gives the numbers as they are now", out + err)
home, kit = new_kit()
run(home, "kit-dates", "add", "Robin Lake", "1990-12-12", "--action", "gift")
for idea in ("Trail vest", "Cookbook", "Tea set"):
    run(home, "kit-dates", "gift", "Robin Lake", idea)
rc, out, err = run(home, "kit-dates", "gifts", "Robin Lake")
check(rc == 0 and "1. Trail vest" in out and "3. Tea set" in out, "gift ideas, numbered", out + err)
rc, out, err = run(home, "kit-dates", "gift-remove", "Robin Lake", "1")
rc2, out2, err2 = run(home, "kit-dates", "gift-remove", "Robin Lake", "3")
check("Dropped for Robin Lake: Trail vest" in out and "Dropped for Robin Lake: Tea set" in out2, "dropping 1 and then 3 drops the third you saw", out + err + out2 + err2)
rc, out, err = run(home, "kit-dates", "gift-remove", "Robin Lake", "3")
check(rc != 0 and "Tea set" in (out + err) and "isn't on it any more" in (out + err), "and the same number again is refused", out + err)
home, kit = new_kit()
(home / ".claude/projects/p").mkdir(parents=True)
RULES = ["Bash(ls *)", "Bash(npm test)", "Bash(make *)", "mcp__mail"]
put(home / ".claude/settings.json", json.dumps({"permissions": {"allow": RULES, "ask": [], "deny": []}}, indent=2))
put(kit / ".install/manifest.json", {"settings": {"added": {"allow": [], "ask": [], "additionalDirectories": []}, "created_lists": []}})


def said(day, *cmds):
    with open(home / ".claude/projects/p/s.jsonl", "a", encoding="utf-8") as f:
        f.write("".join(json.dumps({"timestamp": f"{day}T09:00:00Z", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": x}}]}}) + "\n" for x in cmds))


said("2026-08-20", "echo hello")
rc, out, err = run(home, "kit-permissions", "prune", "--json", today="2026-12-20")
rows = [r["rule"] for r in json.loads(out)["proposals"] if r["kind"] == "unused"]
check(rows[:3] == ["Bash(ls *)", "Bash(npm test)", "Bash(make *)"], "three rules nothing has used", out + err)
said("2026-12-19", "ls -la")                                    # one of them is used after you looked
(kit / ".install/state/rule-use.json").unlink()
rc, out, err = run(home, "kit-permissions", "prune", "--remove", "2", today="2026-12-20")
check(rc == 0 and "Bash(npm test)" in out and "Bash(make *)" not in out, "a rule used since you looked moves the list up, and number 2 is still the rule you saw as 2", out + err)
rc, out, err = run(home, "kit-permissions", "prune", "--remove", "1", "--yes", today="2026-12-20")
check(rc == 2 and "Bash(ls *)" in err and "isn't on it any more" in err and json.loads((home / ".claude/settings.json").read_text())["permissions"]["allow"] == RULES, "and the one that's no longer proposed is refused: nothing is taken out", out + err)

# ------------------------------------------------------------------ one check before a page is printed (M08)
import kit_discreet  # noqa: E402
import kitbase  # noqa: E402
REFUSED = {"prayer meeting": ("Ruth Baker, healing", "Ruth in room 412 at the medical center", "Sister Ruth Baker's knee", "Ruth, at 12 Oak Street", "Ruth, call 404 555 0123 after"),
           "teaching": ("Mrs. Baker taught me to wait", "Ruth Baker taught me to wait", "In room 12 the family wanted quiet", "Record 55512345 showed it"),
           "text": ("Call Ruth about the biopsy", "Take the card to room 212", "Visit Ruth: chemo starts Monday", "Renew policy 4455667788"),
           "elders": ("Sister Ruth Baker: communion at home", "Communion at home for Ruth Baker", "Ruth: after her surgery")}
PASSES = {"prayer meeting": ("Ruth: healing after her surgery", "Sam's family, grieving", "Ruth, strength for the treatment", "a family, traveling mercies"),
          "teaching": ("With a stroke, speak slowly and wait", "Ask before you pray", "After a death, sit down first"),
          "text": ("Call Ruth", "Take Ruth the card", "Sermon is final", "Three calls to make after the meeting"),
          "elders": ("Ruth: communion at home", "Take Sam the bulletin")}
for who in REFUSED:
    check(all(kit_discreet.problems(x, who) for x in REFUSED[who]), f"a page for {kit_discreet.reader(who)}: what it never carries is refused", [x for x in REFUSED[who] if not kit_discreet.problems(x, who)])
    check(not any(kit_discreet.problems(x, who) for x in PASSES[who]), f"a page for {kit_discreet.reader(who)}: what it's for goes through", [(x, kit_discreet.problems(x, who)) for x in PASSES[who] if kit_discreet.problems(x, who)])
check("why" not in kit_discreet.AUDIENCES["prayer meeting"] and "says where (room 412)" in kit_discreet.problems("Ruth in room 412", "prayer meeting")[0] and "what to pray for" in kit_discreet.problems("Ruth in room 412", "prayer meeting")[0],
      "the prayer meeting may hear what to pray for, never where", kit_discreet.problems("Ruth in room 412", "prayer meeting"))
check(kit_discreet.first_name("O'Neil's family") == "a family" and kit_discreet.first_name("Mary-Ann's family") == "Mary-Ann's family", "a family named for what's more likely a surname is a family")
try:
    kit_discreet.reader("the paper")
    check(False, "a reader nobody has described")
except kit_discreet.Fail:
    check(True, "a reader nobody has described")
if not WIN:
    home, kit = new_kit()
    kitbase.base(kit / ".install/shared")
    hooks = kit / ".install/wrap.d"
    hooks.mkdir()
    put(hooks / "20-care", f"#!{sys.executable}\nprint('Care')\nprint('Two calls tomorrow')\nprint('Text: Call Ruth')\nprint('Text: Visit Sam: chemo starts Monday')\nprint('Text: Take the card to room 212')\n").chmod(0o755)
    rc, out, err = run(home, "kit-wrap", "--write", "--no-calendar")
    page = "".join(p.read_text(encoding="utf-8") for p in (kit / "briefs").glob("eod-2*.md"))
    text = "".join(p.read_text(encoding="utf-8") for p in (kit / "briefs").glob("eod-text*.txt"))
    check(rc == 0 and "Call Ruth" in text and "chemo" not in text and "room 212" not in text, "the wrap's text gets what to do, never why or where", out + err + text)
    check(page.count("One line was kept out of the text") == 2 and "it says why, and a text says only what to do" in page and "it says where" in page and "chemo" not in page and "212" not in page,
          "and its page says a line was kept out and what kind of thing was in it, without repeating it", page[-900:])

# ------------------------------------------------------------------ closed folders held shut where a file is opened (o9)
import kit_audience  # noqa: E402
import kit_closed  # noqa: E402
home, kit = new_kit()
for d in ("care", "library", "letters/2026-credit-x", "church/prayer", "garden"):
    (kit / d).mkdir(parents=True)
put(kit / "care/n.md", "QUAGGA a care note")
put(kit / "library/a.md", "an ordinary page")
put(kit / "garden/beds.md", "ZEBRAFISH the beds")
put(kit / "letters/2026-credit-x/l.md", "a credit letter")
if not WIN:
    os.symlink(kit / "care/n.md", kit / "library/link.md")
    os.symlink(kit / "care", kit / "library/carelink")
    check(kit_closed.why(kit / "library/link.md", "text", kit) == "Kit's care/ folder is closed to texts" and kit_closed.folder_of(kit / "library/carelink/n.md", "model", kit) == "care",
          "a link into a closed folder is closed where it leads")
    check(kit_audience.file_decision(kit / "library/link.md", kit) and not kit_audience.file_decision(kit / "library/a.md", kit), "so it never goes to another model, and an ordinary file may")
check(kit_closed.folder_of(kit / "Care/n.md", "model", kit) == "care" and kit_audience.file_decision(kit / "Care/n.md", kit) and kit_audience.file_decision(str(kit).upper() + "/care/n.md", kit),
      "other capitals don't open a door, in the folder's name or in Kit's own")
check(kit_audience.file_decision(kit / "Letters/2026-Credit-x/l.md", kit) == "credit letters never go to another model", "nor for a credit letter")
check(kit_closed.why(kit / "library/a.md", "text", kit) == "" and kit_closed.why(home / "elsewhere.md", "model", kit) == "", "what's open stays open, and a file outside Kit's folder is yours")
try:
    kit_closed.read_text(kit / "care/n.md", "text", kit)
    check(False, "reading through the gate")
except kit_closed.Closed as e:
    check(isinstance(e, PermissionError) and e.folder == "care" and e.reader == "text" and "QUAGGA" not in str(e), "check and read are one step, and the refusal says which folder", e)
check(kit_closed.read_text(kit / "library/a.md", "text", kit) == "an ordinary page", "an open file reads as it always did")
put(kit / ".install/privacy.json", {"folders": {"garden": {"audience": "private", "what": "the beds"}}})
check("garden" in kit_closed.closed_for("text", kit) and "garden" in kit_closed.closed_for("model", kit) and kit_closed.why(kit / "garden/beds.md", "chat", kit), "a folder you declared private is closed to all three")
try:
    kit_closed.closed_for("the neighbours", kit)
    check(False, "a reader nobody has described")
except ValueError:
    check(True, "a reader nobody has described is refused, not guessed at")
HOLD = f"""import kit_closed, os, pathlib, glob
kit = pathlib.Path({str(kit)!r})
print('before', (kit / 'care/n.md').read_text()[:6])
kit_closed.hold('text', kit)


def found(names):                             # a search is told the folder can't be read, and finds nothing: it never raises
    if names:
        return names
    raise kit_closed.Closed(kit / 'care', 'care', 'text')


for what, go in (('a closed file', lambda: open(kit / 'care/n.md').read()), ('by another name', lambda: open(str(kit / 'care') + '/../care/n.md').read()),
                 ('through a link', lambda: open(kit / 'library/link.md').read() if os.name != 'nt' else open(kit / 'care/n.md').read()),
                 ('its list of files', lambda: os.listdir(kit / 'care')), ('a search of it', lambda: found(list(pathlib.Path(kit / 'care').glob('*')) + glob.glob(str(kit / 'care/*')))),
                 ('one you declared', lambda: (kit / 'garden/beds.md').read_text()), ('writing there', lambda: open(kit / 'care/new.md', 'w'))):
    try:
        go()
        print('OPENED', what)
    except kit_closed.Closed as e:
        print('refused', what, '|', e)
print('open', (kit / 'library/a.md').read_text(), '|', (kit / '.install/privacy.json').exists() and len((kit / '.install/privacy.json').read_text()) > 5, kit_closed.held())
"""
rc, out, err = code(home, HOLD)
check(rc == 0 and out.startswith("before QUAGGA") and "OPENED" not in out and out.count("refused") == 7 and "QUAGGA" not in out.split("\n", 1)[1] and "ZEBRAFISH" not in out,
      "once a program holds for texts, every way into a closed folder is refused where the file is opened", out + err)
check("open an ordinary page | True ['text']" in out and not (kit / "care/new.md").exists(), "and what's open, and its own working files, still read", out + err)
if not WIN:
    LIBRARY = BIN / "kit-library"
    put(kit / "library/collections.json", {"version": 1, "output": {"folder": str(home / "Kit Output")}, "collections": [{"name": "pages", "folders": [str(kit / "library")]}]})
    env = dict(env_of(home), KIT_LIBRARY_APP=str(home / "no-app"))
    r = subprocess.run([sys.executable, str(LIBRARY), "index", "--quiet"], capture_output=True, text=True, env=env, timeout=120)
    r = subprocess.run([sys.executable, str(LIBRARY), "search", "QUAGGA", "--json"], capture_output=True, text=True, env=env, timeout=120)
    hits = json.loads(r.stdout).get("results", []) if r.returncode == 0 else []
    r2 = subprocess.run([sys.executable, str(LIBRARY), "search", "QUAGGA", "--json", "--safe"], capture_output=True, text=True, env=env, timeout=120)
    safe = json.loads(r2.stdout).get("results", []) if r2.returncode == 0 and r2.stdout.strip().startswith("{") else []
    check(not safe and "QUAGGA" not in r2.stdout, "a link in a library folder that leads into a closed one isn't found by a texted search", (hits, r2.stdout + r2.stderr))
    r3 = subprocess.run([sys.executable, str(LIBRARY), "search", "ordinary", "--json", "--safe"], capture_output=True, text=True, env=env, timeout=120)
    check(r3.returncode == 0 and "a.md" in r3.stdout, "and a texted search still finds what's open, with the hold on", r3.stdout + r3.stderr)

# ------------------------------------------------------------------ reading a file says what happened (M11)
import kit_read  # noqa: E402
home, kit = new_kit()
f = kit / ".install/state/x.json"
r = kit_read.json_file(f, {"n": 0})
check(r.missing and not r and r.data == {"n": 0} and r.why == "", "a file that was never written is missing, and gives a fresh copy of the default")
r.data["n"] = 5
check(kit_read.json_file(f, {"n": 0}).data == {"n": 0}, "a fresh copy each time")
for raw, why in (('{"a": 1, "b": [1, 2', "isn't whole JSON"), ("", "it's empty"), ("[1, 2]", "a list where a record belongs"), (b"\xff\xfe\x00bad", "isn't text")):
    f.write_bytes(raw if isinstance(raw, bytes) else raw.encode())
    r = kit_read.json_file(f, {})
    check(r.unreadable and why in r.why and r.data == {} and "[1, 2" not in r.why, f"a file that {why}: unreadable, with why, and never its contents", r)
put(f, '{"a": 3}')
data, state, why = kit_read.json_file(f, {})
check((data, state, why) == ({"a": 3}, "fine", "") and bool(kit_read.json_file(f)), "a whole file is fine")
put(kit / ".install/state/l.jsonl", '{"a": 1}\nnot a record\n\n{"b": 2}\n')
r = kit_read.jsonl(kit / ".install/state/l.jsonl")
check(r.fine and r.data == [{"a": 1}, {"b": 2}] and r.skipped == 1, "a file of lines: the records, and how many lines weren't one", (r, r.data, r.skipped))
put(kit / ".install/state/l.jsonl", "junk\nmore junk\n")
check(kit_read.jsonl(kit / ".install/state/l.jsonl").unreadable and kit_read.jsonl(kit / ".install/state/none.jsonl").missing, "lines with no record among them are unreadable; no file is missing")
put(f, '{"a": 2,')
rc, out, err = code(home, f"import kit_read\nprint(kit_read.data({str(f)!r}, {{}}, what='so every hook runs with the rest'))\nprint(kit_read.data({str(f)!r}, {{}}))\nprint(kit_read.problems())")
check(rc == 0 and out.splitlines()[0] == "{}" and err.count("Kit couldn't read .install/state/x.json") == 1 and "so every hook runs with the rest" in err and "kit doctor lists it" in err,
      "a reader that goes on either way says so once, with what it means here", out + err)
check(f"'path': {str(pathlib.Path('.install/state/x.json'))!r}" in out, "and it's on kit doctor's list", out)
kept = kit_read.keep(f, kit)
check(kept and kept.name == "x.json.unreadable" and kept.read_text() == '{"a": 2,' and "*.unreadable" in (f.parent / ".gitignore").read_text(), "before a new record is saved over it, the damaged one is kept beside it, out of Kit's history", kept)
put(f, '{"a": 9}')
rc, out, err = code(home, f"import kit_read\nprint(kit_read.data({str(f)!r}, {{}}), kit_read.problems(), kit_read.keep({str(f)!r}))")
check(out.strip() == "{'a': 9} [] None" and not err, "a file that reads again comes off the list, and isn't set aside", out + err)
# the check after an update: a damaged note of the update used to mean "no update", and the first run was never looked at
import kit_firstrun  # noqa: E402
home, kit = new_kit()
put(kit / kit_firstrun.STATE, '{"version": "9.9.9", "was": "9.9.8", "backup": "b1", "before": {"morning": {"10-a": "ok"')
said = kit_firstrun.after(kit, "morning", lambda b: (True, ""), lambda was: "")
notice = (kit / kit_firstrun.NOTICE).read_text() if (kit / kit_firstrun.NOTICE).exists() else ""
check("can't be read" in said and "nothing undone" in said and "can't be read" in notice and "wasn't compared" in notice, "a damaged note of an update is said, in the log and in the notice", (said, notice))
check((kit / (kit_firstrun.STATE + ".unreadable")).exists() and not (kit / kit_firstrun.STATE).exists() and kit_firstrun.after(kit, "morning", lambda b: (True, ""), lambda was: "") == "",
      "kept beside where it was, and said once")
put(kit / kit_firstrun.STATE, "{broken")
rc, out, err = run(home, "kit-update", "--first-run")
check(rc == 0 and "can't be read" in out and "No update is waiting" not in out, "and asking what's waiting doesn't answer \"nothing\"", out + err)
# a hook that runs on its own: a damaged record of which ones used to put them all back with the rest, silently
home, kit = new_kit()
put(kit / ".install/state/hooks.json", '{"isolated": {"40-slow": {"since": "2026-11-01"')
rc, out, err = run(home, "kit-hooks")
check("Kit couldn't read .install/state/hooks.json" in err and "so every hook runs with the rest" in err, "the hooks' record, damaged, is said", out + err)

# ------------------------------------------------------------------ commands other commands can call (M14)
import kit_costs  # noqa: E402
home, kit = new_kit()
put(kit / ".install/shared/morning/config", 'COST_BUDGET_MONTHLY="100"\nCOST_ESSENTIAL_MODES="morning"\nUSAGE_LIMIT_MONTHLY_USD="200"\n')
put(kit / ".install/logs/cost.jsonl", "".join(json.dumps({"date": f"2026-12-{d:02d}T07:00:00", "mode": m, "cost_usd": c, "models": {"big": {"cost_usd": c}}}) + "\n"
                                             for d, m, c in ((1, "morning", 40.0), (2, "weekly", 50.0), (3, "morning", 6.5))) + "not a line\n" + json.dumps({"date": "2026-11-30T07:00:00", "mode": "morning", "cost_usd": 9}) + "\n")
os.environ["KIT_COST_TODAY"] = "2026-12-10"
st = kit_costs.status(kit=kit)
check((st["month"], st["runs"], st["spend_usd"], st["pct_used"], st["level"], st["usage_limit_pct"]) == ("2026-12", 3, 96.5, 96.5, "stop", 48.2), "the month's spend, its share of the budget, and the level, asked of the module", {k: v for k, v in st.items() if k != "records"})
check(kit_costs.allowed("morning", kit=kit) == (True, "stop") and kit_costs.allowed("weekly", kit=kit) == (False, "stop") and kit_costs.allowed("", kit=kit)[0], "at the stop level only an essential run goes ahead")
check(kit_costs.status("2026-11", kit)["spend_usd"] == 9 and kit_costs.by_model(st["records"]) == {"big": {"runs": 3, "spend_usd": 96.5, "unpriced": 0}} and kit_costs.money(1234.5) == "$1,234.50", "another month, and the spend by model")
ls = kit_costs.limit_status(kit)
check(ls["active"] is False and ls["usage_limit_usd"] == 200 and "projected" in kit_costs.limit_brief(ls), "Claude's own limit beside the spend, and the line for the brief", (ls, kit_costs.limit_brief(ls)))
del os.environ["KIT_COST_TODAY"]
rc, out, err = run(home, "kit-cost", "check", "--mode", "weekly", "--json", KIT_COST_TODAY="2026-12-10")
got = json.loads(out)
check(rc == 2 and got["allowed"] is False and got["level"] == "stop" and got["spend_usd"] == 96.5 and "records" not in got, "and the command says the same, as it always did", out + err)
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
for tool, names in (("kit-cost", "entries status month_of cost num by_model model_spend models_from primary_model money limit_status limit_brief setting number today"),
                    ("kit-library", "extract pdf_texts redact read_text text_docx text_pptx rtf_to_text NeedsApp MAX_CHARS DOC_EXTS EXTRACT_EXTS PDFTEXT find_refs ref_label parse_ref fts_query search BOOKS CHAPTERS")):
    loader = importlib.machinery.SourceFileLoader("loaded_" + tool.replace("-", "_"), str(BIN / tool))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    os.environ["KIT_DIR"] = str(kit)
    loader.exec_module(mod)
    os.environ["KIT_DIR"] = str(tmp / "none")
    check(not [x for x in names.split() if not hasattr(mod, x)], f"{tool}, loaded by another command, still has every name it had", [x for x in names.split() if not hasattr(mod, x)])
import kit_libsearch  # noqa: E402
import kit_libtext  # noqa: E402
check(kit_libsearch.fts_query('grace "made perfect" OR roll* AND') == '"grace" "made perfect" OR "roll"*' and kit_libsearch.find_refs("See John 3:16-18 and 1 Cor 13.")[0][:3] == ("John", 3, 16), "a query that can't break the catalog, and the references a text cites, without the command")
(tmp / "a.txt").write_bytes(b"Card 4111 1111 1111 1111 and a word  \n\n\n\nmore")
(tmp / "b.txt").write_bytes(b"Card 4111 1111 1111 1111 and a word  \r\n\r\n\r\n\r\nmore\r\n")
check(kit_libtext.extract(str(tmp / "a.txt"), ".txt") == ("Card [number] and a word\n\nmore", "ok") and kit_libtext.extract("x.pages", ".pages") == ("", "name-only"),
      "a file's text, with long numbers taken out, without the command", kit_libtext.extract(str(tmp / "a.txt"), ".txt"))
check(kit_libtext.extract(str(tmp / "b.txt"), ".txt") == ("Card [number] and a word\n\nmore", "ok"), "and a file whose lines end the way Windows ends them reads as the same text",
      kit_libtext.extract(str(tmp / "b.txt"), ".txt"))

# ------------------------------------------------------------------ finish what was stopped (n63)
import kit_halfway  # noqa: E402
home, kit = new_kit()
rc, out, err = run(home, "kit-tasks", "stopped")
check(rc == 0 and "No job of Kit's ended halfway." in out, "nothing stopped: it says so, and that's a clean exit", out + err)
put(kit / "errands.json", {"errands": []})
os.environ["KIT_NOW"] = "2026-12-01T09:00:00"
kit_halfway.begin("kit-errands tidy", ["copy", "rows", "erase"], about="errands being tidied", finish=["kit-errands"], back=["kit-undo last --yes"], kit=kit)
kit_halfway.did("kit-errands tidy", "copy", kit)
kit_halfway.begin("kit-other thing", ["one"], about="a thing with nothing to run", kit=kit)
del os.environ["KIT_NOW"]
note = kit / ".install/halfway/kit-errands-tidy.json"
d = json.loads(note.read_text())
d["pid"] = 999999                             # the program that wrote it is gone
put(note, d)
other = kit / ".install/halfway/kit-other-thing.json"
d = json.loads(other.read_text())
d["pid"] = 999999
put(other, d)
rc, out, err = run(home, "kit-tasks", "stopped", KIT_NOW="2026-12-01T10:00:00")
check(rc == 1 and "1. kit-errands tidy (errands being tidied), since 2026-12-01 09:00:" in out and "done: copy; left: rows, erase" in out, "a job cut off after its first step: what's done and what's left", out + err)
check("to finish it: kit-errands   (kit-tasks stopped 1 finish --yes)" in out and "to put it back: kit-undo last --yes   (kit-tasks stopped 1 back --yes)" in out, "and the choice: the command that finishes it, or the one that puts it back", out)
check("2. kit-other thing" in out and "settles it when it next runs" in out and "2 jobs ended halfway. Nothing was changed." in out, "one with no command of its own says who settles it", out)
rc, out, err = run(home, "kit-tasks", KIT_NOW="2026-12-01T10:00:00")
check("2 jobs ended halfway (kit-errands tidy, kit-other thing): kit-tasks stopped" in out, "what's going now names them too", out + err)
rc, out, err = run(home, "kit-tasks", "stopped", "--json", KIT_NOW="2026-12-01T10:00:00")
got = json.loads(out)
check(rc == 1 and got[0]["left"] == ["rows", "erase"] and got[0]["finish"] == ["kit-errands"] and "note" not in got[0], "the same for a program", out)
rc, out, err = run(home, "kit-tasks", "stopped", "1", "finish", KIT_NOW="2026-12-01T10:00:00")
check(rc == 0 and "To finish kit-errands tidy: kit-errands. Add --yes and Kit runs it." in out and note.exists(), "finish shows the command first", out + err)
rc, out, err = run(home, "kit-tasks", "stopped", "2", "finish", "--yes", KIT_NOW="2026-12-01T10:00:00")
check(rc == 1 and "has no command to finish it" in err, "one with nothing to run can't be finished from here", out + err)
d = json.loads(note.read_text())
d["finish"] = ["rm -rf /tmp/x"]
put(note, d)
rc, out, err = run(home, "kit-tasks", "stopped", "1", "finish", "--yes", KIT_NOW="2026-12-01T10:00:00")
check(rc == 1 and "isn't one of Kit's own commands" in err and note.exists(), "a note that names anything but one of Kit's own commands is never run", out + err)
d["finish"] = ["kit-errands"]
put(note, d)
rc, out, err = run(home, "kit-tasks", "stopped", "1", "finish", "--yes", KIT_NOW="2026-12-01T10:00:00")
check("$ kit-errands" in out and "still listed (2 steps left)" in out and rc == 1, "the command is run, and a note it didn't settle is still listed", out + err)
rc, out, err = run(home, "kit-tasks", "stopped", "2", "forget", KIT_NOW="2026-12-01T10:00:00")
check(rc == 0 and "Add --yes" in out and other.exists(), "forgetting a note is shown first", out + err)
rc, out, err = run(home, "kit-tasks", "stopped", "2", "forget", "--yes", KIT_NOW="2026-12-01T10:00:00")
check(rc == 0 and not other.exists() and note.exists(), "and with --yes only that note goes", out + err)
rc, out, err = run(home, "kit-tasks", "stopped", "2", "forget", "--yes", KIT_NOW="2026-12-01T10:00:00")
check(rc == 1 and "isn't on it any more" in err, "its number isn't another job's afterwards", out + err)
note.write_text("{half a note")
rc, out, err = run(home, "kit-tasks", "stopped", KIT_NOW="2026-12-01T10:00:00")
check(rc == 1 and "its note can't be read" in out, "a note that can't be read is a job that stopped, not none", out + err)
put(kit / ".install/state/first-run.json", {"version": "9.9.9", "was": "9.9.8", "backup": "b1", "going_back": {"at": "2026-12-01T06:00:00", "why": "three parts failed", "tries": 1}})
rc, out, err = run(home, "kit-tasks", "stopped", KIT_NOW="2026-12-01T10:00:00")
check("going back after an update" in out and "kit-update --files-back b1" in out, "an update that began going back and didn't finish is on the list", out + err)

# ------------------------------------------------------------------ what you've changed from the defaults (n64)
home, kit = new_kit()
shutil.copy(REPO / "shared/morning/config.example", kit / ".install/shared/morning/config.example")
CFG = kit / ".install/shared/morning/config"
FAKE_KEY = "sk-" + "ant-" + "x" * 28          # put together here, so no file of the repo holds anything shaped like a key
put(CFG, 'QUIET_HOURS="21:00-08:00"   # the baby sleeps\nEOD="off"\nOLD_BRIEF_STYLE="long"\nRUN_WINDOW_EOD="17:00-19:00"\nMY_NOTE_TO_SELF="x"\nANTHROPIC_API_KEY="' + FAKE_KEY + '"\n'
         'export MY_TOOLS_HOME="/opt/tools"\nHTTPS_PROXY="http://proxy.example.com:8080"\n')
rc, out, err = run(home, "kit-settings", "changed", "--json", today="2026-12-01")
got = json.loads(out)
by = {r["name"]: r for r in got["changed"]}
check(rc == 0 and by["QUIET_HOURS"]["value"] == "21:00-08:00" and by["QUIET_HOURS"]["why"] == "the baby sleeps", "a changed setting, with the note after it on its line as the reason", out + err)
check(by["QUIET_HOURS"]["since"] == "" and "before 2026-12-01, when Kit began noting changes" in by["QUIET_HOURS"]["how"], "a value that was there before Kit began noting them says so, and claims no day", by["QUIET_HOURS"])
check("ANTHROPIC_API_KEY" not in by or "sk-ant" not in json.dumps(by["ANTHROPIC_API_KEY"]), "a credential's value is never shown", by.get("ANTHROPIC_API_KEY"))
dead = [d["name"] for d in got["no_longer"]]
check(dead == ["MY_NOTE_TO_SELF", "OLD_BRIEF_STYLE"], "the settings nothing reads are named; one whose name a program builds (RUN_WINDOW_ and a run) isn't among them", dead)
check("MY_TOOLS_HOME" not in dead and "HTTPS_PROXY" not in dead and "ANTHROPIC_API_KEY" not in dead, "nor a line that's exported to every program, nor a name another program is known by")
check("OLD_BRIEF_STYLE" not in by and "MY_NOTE_TO_SELF" not in by, "and a setting nothing reads isn't counted as a change")
seen = (kit / ".install/state/settings-seen.json").read_text()
check("21:00" not in seen and "sk-ant" not in seen and '"mark"' in seen, "what Kit notes is a mark of each value, never the value", seen[:300])
put(CFG, CFG.read_text().replace('EOD="off"', 'EOD="on"\nSKIP_DAYS="sat"'))
rc, out, err = run(home, "kit-settings", "changed", "--json", today="2026-12-09")
by = {r["name"]: r for r in json.loads(out)["changed"]}
check(by["SKIP_DAYS"]["since"] == "2026-12-09" and by["QUIET_HOURS"]["since"] == "" and json.loads(out)["changed"][0]["name"] == "SKIP_DAYS", "a change made since is dated the day Kit first saw it, and comes first", out + err)
rc, out, err = run(home, "kit-settings", "why", "skip_days", "the", "weekend is for rest")
check(rc == 0 and "SKIP_DAYS: the weekend is for rest" in out, "a reason, kept", out + err)
check(run(home, "kit-settings", "why", "NOT_A_SETTING", "x")[0] != 0, "a reason needs a setting")
rc, out, err = run(home, "kit-settings", "changed", today="2026-12-10")
check(rc == 0 and "SKIP_DAYS = sat" in out and "since 09-Dec-2026; why: the weekend is for rest" in out and "QUIET_HOURS = 21:00-08:00" in out and "why: the baby sleeps" in out, "the page of them: what, since when, why", out + err)
check("no reason given (kit-settings why OLD_BRIEF_STYLE" not in out and "2 settings in the config that no longer do anything" in out and "OLD_BRIEF_STYLE (line 4)" in out and "Nothing was changed" in out,
      "and the settings that no longer do anything, each with its line", out)
check('SKIP_DAYS' not in CFG.read_text().split("SKIP_DAYS")[0] and "weekend" not in CFG.read_text(), "a reason is never written into the config")
rc, out, err = run(home, "kit-settings", "why", "SKIP_DAYS")
check("no reason kept" in out and "no reason given (kit-settings why SKIP_DAYS" in run(home, "kit-settings", "changed", today="2026-12-10")[1], "and can be taken away", out + err)
put(CFG, "")
rc, out, err = run(home, "kit-settings", "changed", today="2026-12-11")
check(rc == 0 and "Every run setting is as Kit ships it." in out, "nothing changed: it says so", out + err)

shutil.rmtree(str(tmp), ignore_errors=True)
print(f"\n1.9.7 tests: {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
