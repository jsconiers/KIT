#!/usr/bin/env python3
"""The review's confirmed findings in the Life page, the monitors, the PPM Express labels, work protection and the Mac's small scripts (1.10.2).
Invented records in throwaway Kits; nothing is sent, asked or looked up, and no Mac app is started. A case's number is the finding's.

Run: python3 tests/test_1102_fix5.py"""
import contextlib
import datetime as dt
import importlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
MAC = REPO / "platform/mac"
sys.path[:0] = [str(REPO / "shared"), str(REPO / "shared/morning")]
fails = []
HOLD = tempfile.TemporaryDirectory(prefix="kit-1102-fix5-")
TMP = pathlib.Path(HOLD.name).resolve()
K = TMP / "main/Claude/Agents/kit"
L = TMP / "main/library"
# The modules settle on a Kit's folder as they load, so it's a made-up one before the first of them is.
for name in [x for x in os.environ if x.startswith("KIT_")] + ["XPC_SERVICE_NAME", "OWNER_NAME"]:
    os.environ.pop(name, None)
os.environ.update(KIT_DIR=str(K), HOME=str(TMP / "main"), USERPROFILE=str(TMP / "main"), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
D = dt.date


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((words if isinstance(words, str) else json.dumps(words)).encode("utf-8"))
    return p


put(K / ".install/shared/morning/config", 'OWNER_NAME="Robin Vale"\n')
put(K / "memory/context/library.md", f"- **Library root:** `{L}`.\n")
import kit_daily as kd  # noqa: E402
if TMP not in kd.KIT.parents:
    sys.exit("this test would have used a real Kit's folder; nothing was run")


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:700]}"))
    if not cond:
        fails.append(what)


def said(f, *a, **k):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            r = f(*a, **k)
        except (Exception, SystemExit) as ex:  # noqa: BLE001
            r = ex
    return r, out.getvalue(), err.getvalue()


# ---- 292.4: how many times a standing task has come due
import kit_weekmore as wm  # noqa: E402
def upkeep(last):
    put(K / "upkeep.md", f"# Upkeep\n\n| Task | Every | Last done |\n|---|---|---|\n| Wash the windows | 2 weeks | {last} |\n")
    return wm._task(D(2026, 9, 30), D(2026, 12, 30))


r = upkeep("15-Nov-2026")                                             # 45 days: due on the 14th, 28th and 42nd
ok(r and "come due 3 times" in r[1], "292.4 a task counts every time it has come due", r)
ok(upkeep("01-Dec-2026") is None, "292.4 twice due is still not long enough to say")

# ---- 294.1: a hook that prints something and then fails
import life_dashboard as life  # noqa: E402
hooks = K / ".install/life.d"
put(hooks / "10-half.py", "import sys\nprint('Garden club')\nprint('12-Jan: seed swap')\nsys.exit(4)\n")
put(hooks / "20-title.py", "import sys\nprint('Choir')\nsys.exit(4)\n")
put(hooks / "30-good.py", "print('Chess')\nprint('Board four')\n")
got = {p["title"]: p for p in life.hook_panels()}
ok(got["Garden club"]["lines"] == ["12-Jan: seed swap"] and "10-half.py failed (exit 4)" in got["Garden club"]["note"], "294.1 what it printed stays, with the failure beside it", got)
ok("20-title" in got and "failed" in got["20-title"]["note"] and got["Chess"]["note"] == "", "294.1 a title alone is a failure, and a good hook has no note", got)
real, life.run = life.run, lambda a, timeout=60: (1, "(couldn't run: timed out)")
found, empty = life.hook_panels(), None
life.run = real
ok(all("failed" in p["note"] and "couldn't run" not in p["title"] for p in found), "294.1 a hook that ran out of time is named, not listed under nothing right now", found)

# ---- 295.4: a shipped agent that can't be read
import monitor_drift  # noqa: E402
put(K / ".install/kit/agents/ada.md", "---\nname: ada\n---\nWords.\n")
put(K / "agents/ada.md", "---\nname: ada\n---\nWords.\n")
ok(monitor_drift.shipped_vs_live(K) == ([], []), "295.4 two that match")
put(K / "agents/bo.md", "x\n")
(K / ".install/kit/agents/bo.md").mkdir()                            # a folder can't be read as a file on any computer
r, _o, _e = said(monitor_drift.shipped_vs_live, K)
ok(isinstance(r, OSError) and "bo.md" in str(r), "295.4 a shipped copy that can't be read isn't called different", r)
(K / ".install/kit/agents/bo.md").rmdir()
put(K / ".install/kit/agents/cy.md", "x\n")
ok(monitor_drift.shipped_vs_live(K) == ([], ["cy"]), "295.4 one with no live copy is still missing")
(K / "agents/cy.md").mkdir()
r, _o, _e = said(monitor_drift.shipped_vs_live, K)
ok(isinstance(r, OSError), "295.4 a live copy that can't be read isn't called missing", r)

# ---- 295.5 and 297.1: a register that can't be read, and --only
import run_alerts  # noqa: E402
REG = L / "compliance/exception-register.md"
HEAD = "| ID | Policy | System | Expiry | Status |\n|---|---|---|---|---|\n"
put(REG, HEAD + "| EXC-001 | Patching | Ledger | 01-Dec-2026 | granted |\n")
put(K / "QUEUE.md", "# Queue\n\n## Robin Vale\n\n## Kit\n\n## Waiting on others\n\n")
todo = put(TMP / "todo.py", "")
(K / "briefs").mkdir()
ARGS = ["--kit", str(K), "--no-dashboard", "--todo", str(todo), "--now", "2026-12-30T09:00"]
r, out, err = said(run_alerts.main, ARGS + ["--only", "exceptions"])
ok("EXC-001" in out, "295.5 an expired exception is an alert", out + err)
put(REG, "The register moved.\n")
r, out, err = said(run_alerts.main, ARGS + ["--only", "exceptions"])
ok("EXC-001" in out and "no table with ID and Expiry" in err, "295.5 a register with no table leaves the alert open and says so", out + err)
put(K / "briefs/alerts.json", {"alerts": {"exceptions:expired:EXC-001": {"kind": "exceptions", "type": "expired", "reason": "EXC-001: expired"}, "cost:warn": {"kind": "cost", "level": "warn", "month": "2026-12", "reason": "over"}}})
r, out, err = said(run_alerts.main, ARGS + ["--only", "exceptions", "--out", str(TMP / "lines.txt")])
ok("EXC-001" in out and "Cost alert" not in out and "Cost alert" not in (TMP / "lines.txt").read_text(encoding="utf-8"), "297.1 --only prints and writes that kind alone", out)
ok("cost:warn" in json.loads((K / "briefs/alerts.json").read_text(encoding="utf-8"))["alerts"], "297.1 and the others stay open")

# ---- 296.1: two long titles that start alike
import monitor_waiting  # noqa: E402
LONG = "Confirmation from the network team that the change window for the "
def waiting(*titles):
    put(K / "QUEUE.md", "# Queue\n\n## Robin Vale\n\n## Waiting on others\n\n" + "".join(f"- [ ] **{t}**: Sam (added 01-Dec-2026)\n" for t in titles))
    return monitor_waiting.problems(str(K), None, dt.datetime(2026, 12, 30, 9))


one = waiting(LONG + "east site")
two = waiting(LONG + "east site", LONG + "west site", "The badge")
ok(len(two) == 3 and len({p["draft"] for p in two.values()}) == 3, "296.1 each has its own alert and draft", list(two))
ok(list(one) == ["waiting:" + monitor_waiting.slug(LONG)] and "waiting:the-badge" in two, "296.1 a title nothing else shares keeps the name it had", list(one))
ok(list(two) == list(waiting(LONG + "east site", LONG + "west site", "The badge")) and set(two) == set(waiting("The badge", LONG + "west site", LONG + "east site")), "296.1 and the names don't turn on the order")

# ---- 296.3: a --date that isn't one
import reg_watch  # noqa: E402
r, out, err = said(reg_watch.main, ["--prompt", str(TMP / "none"), "--out", str(TMP / "rw.txt"), "--date", "2026-13-40", "--when", "every-run"])
ok(isinstance(r, SystemExit) and r.code == 2 and "2026-13-40" in err and not out and not (TMP / "rw.txt").exists(), "296.3 a --date that isn't a day is refused, not read as today", (r, out, err))

# ---- 299.3: null in the code tables' file
from ppmx import codes  # noqa: E402
t = codes.load(str(put(TMP / "codes.json", {"KeyDate.Type": None, "idea.stage": None, "Status": {"7": "Blocked"}})))
row = codes.decode({"Type": 1, "Status": 7}, t, "KeyDate")
ok(row["Type"] == 1 and row["Status"] == "Blocked" and t["Idea.Stage"] is None and t["Status"][0] == "On Track", "299.3 null says a field isn't coded, over a table Kit has", row)

# ---- 300.5: protecting a folder whose .claude is a link, or that's typed in another case
if shutil.which("git"):
    import protect_folder  # noqa: E402

    def repo(name):
        (TMP / name / "sub").mkdir(parents=True)
        subprocess.run(["git", "-C", str(TMP / name), "init", "-q"], check=True, capture_output=True)
        return TMP / name

    def excluded(r):
        p = r / ".git/info/exclude"
        return p.read_text(encoding="utf-8") if p.exists() else ""
    a = repo("Plain")
    r, out, err = said(protect_folder.main, [str(a / "sub")])
    ok(r == 0 and "/sub/.claude/settings.local.json" in excluded(a), "300.5 a folder inside a repo is kept out by its own path", (r, out))
    r, out, err = said(protect_folder.main, [str(a / "sub")])
    ok(r == 0 and "already ignored" in out, "300.5 and once", out)
    subprocess.run(["git", "-C", str(a), "add", "-f", "sub/.claude/settings.local.json"], check=True, capture_output=True)
    r, out, err = said(protect_folder.main, [str(a / "sub")])
    ok("WARNING" in out and "is tracked by git" in out, "300.5 and one already in the repo is warned of, from a folder inside it", out)
    b = repo("Linked")
    (TMP / "elsewhere").mkdir()
    try:
        (b / ".claude").symlink_to(TMP / "elsewhere", target_is_directory=True)
    except OSError:
        print("ok   300.5 (no links here: skipped)")
    else:
        r, out, err = said(protect_folder.main, [str(b)])
        ok(r == 0 and "/.claude/settings.local.json" in excluded(b), "300.5 a linked .claude doesn't stop it", r)
    c = repo("Cased")
    if (TMP / "cased").exists():                                     # a disk that doesn't mind the case
        r, out, err = said(protect_folder.main, [str(TMP / "cased")])
        ok(r == 0 and "/.claude/settings.local.json" in excluded(c), "300.5 a folder typed in another case is kept out too", r)

# ---- 304.2: a to-do Outlook wouldn't take
spec = importlib.util.spec_from_loader("otb", importlib.machinery.SourceFileLoader("otb", str(MAC / "reminders/outlook_tasks_backend.py")))
otb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(otb)
import kit_sync_core as core  # noqa: E402
tasks = {1: ["Ticked", True], 2: ["Gone", False]}


class Fake(otb.OutlookTasksMacBackend):
    stuck = True

    def list_tasks(self, list_name, create=True):
        return [{"id": i, "name": n, "done": d, "due": None} for i, (n, d) in tasks.items()] if list_name != "Kit Inbox" else []

    def create_task(self, list_name, title, due=None):
        if self.stuck and title == "Refused":
            raise RuntimeError("Outlook got an error")
        tasks[max(tasks) + 1] = [title, False]

    def _update(self, list_name, task_id, action, due=None):
        if self.stuck and action == "delete":
            raise RuntimeError("Outlook got an error")
        tasks.pop(task_id, None)


put(K / "QUEUE.md", "# Queue\n\n## Robin Vale\n\n- [ ] **Ticked** (added 01-Dec-2026)\n- [ ] **Refused** (added 01-Dec-2026)\n- [ ] **Taken** (added 01-Dec-2026)\n\n## Kit\n\n## Done\n\n")
loader = importlib.machinery.SourceFileLoader("todo_mod", str(REPO / "shared/bin/todo"))
td = importlib.util.module_from_spec(importlib.util.spec_from_loader("todo_mod", loader))
loader.exec_module(td)
b = Fake()
r, out, err = said(core.reconcile, td, b, "Robin Vale", "Kit Inbox", "Kit: Robin Vale")
q = (K / "QUEUE.md").read_text(encoding="utf-8")
ok(isinstance(r, RuntimeError) and "2 to-do(s) not brought up to date" in str(r) and "Refused" not in str(r), "304.2 the sync says what Outlook wouldn't take, without the titles", r)
ok("- [ ] **Ticked**" not in q and ["Ticked", True] not in tasks.values() and ["Taken", False] in tasks.values(), "304.2 and the tick and the rest went through all the same", (q, tasks))
b.stuck = False
r, out, err = said(core.reconcile, td, b, "Robin Vale", "Kit Inbox", "Kit: Robin Vale")
ok(isinstance(r, list) and sorted(n for n, _d in tasks.values()) == ["Refused", "Taken"], "304.2 the next sync puts it right and says nothing", (r, tasks))

# ---- 301.5, 302.6, 304.4, 304.5: the Mac's scripts, with stand-ins for what they start
text = (MAC / "morning/com.USER.kit.meetprep.plist.template").read_text(encoding="utf-8")
ok('.install/python:' in text and text.index(".install/python:") < text.index("exec python3"), "304.5 the meeting packs' job finds Kit's Python as the other jobs do")
if sys.platform == "darwin" and shutil.which("zsh"):
    fake = put(TMP / "fake/open", "#!/bin/sh\nexit 0\n")
    claude = put(TMP / "fake/claude", '#!/bin/sh\n[ "$1" = mcp ] && { [ "$3" = good ] && echo "Status: Connected"; exit 0; }\necho \'{"result":"OK"}\'\n')
    for f in (fake, claude):
        f.chmod(0o755)
    for rel, args in (("calendar/kitcal", ["calendars"]), ("mail/kitmail", ["accounts"])):
        s = (MAC / rel).read_text(encoding="utf-8")
        ok(s.count("/usr/bin/open ") == 1, f"{rel}: the app is opened in one place")
        sh = put(TMP / "fake" / pathlib.Path(rel).name, s.replace("/usr/bin/open ", f"{fake} "))
        r = subprocess.run(["zsh", str(sh), *args], capture_output=True, text=True, env=dict(os.environ, KITMAIL_APP="mail"), timeout=60)
        ok(r.returncode == 1 and "ended without an answer" in r.stderr and not r.stdout, f"301.5, 302.6 {rel}: an app that says nothing is said", (r.returncode, r.stderr))
        put(fake, '#!/bin/sh\necho "no such app" >&2\nexit 1\n')
        r = subprocess.run(["zsh", str(sh), *args], capture_output=True, text=True, env=dict(os.environ, KITMAIL_APP="mail"), timeout=60)
        ok(r.returncode == 1 and "no such app" in r.stderr and "without an answer" not in r.stderr, f"{rel}: what open itself says still stands", r.stderr)
        put(fake, "#!/bin/sh\nexit 0\n")
    s = (MAC / "morning/preflight.sh").read_text(encoding="utf-8")
    put(K / ".install/shared/morning/config", 'OWNER_NAME="Robin Vale"\nPREFLIGHT_CONNECTORS="good quiet"\n')
    lines = [x for x in s.splitlines() if not x.startswith("export PATH=")]
    sh = put(TMP / "fake/preflight.sh", "\n".join(lines) + "\n")
    r = subprocess.run(["zsh", str(sh)], capture_output=True, text=True, timeout=60, env=dict(os.environ, PATH=f"{TMP / 'fake'}:/usr/bin:/bin", CLAUDE_CODE_OAUTH_TOKEN="made-up"))
    log = (K / ".install/logs/preflight.log").read_text(encoding="utf-8")
    ok("quiet connector check inconclusive: no status came back" in log and "good connector" not in log, "304.4 a connector that gives no answer is in the log", log + r.stderr)

print(f"\n{len(fails)} failed" if fails else "\nall passed: test_1102_fix5")
sys.exit(1 if fails else 0)
