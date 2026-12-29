#!/usr/bin/env python3
"""What the review of 1.9.10 found, a case or more each: a register whose heading isn't known, and a team's own column in one; approvals with
one wrong number among them; a proposal's number after another is taken; the plugin scan by what a file holds and not its name; a ticked
reminder when the sync stops part-way; the author's files when one is damaged. Invented data in throwaway Kits; no network.

Run: python3 tests/test_1911_fixes.py"""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import types

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1911-"))


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def kit(name):
    k = TMP / name
    (k / ".install/shared/morning").mkdir(parents=True)
    (k / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n', encoding="utf-8")
    return k


def run(k, name, *a):
    e = {x: v for x, v in os.environ.items() if not x.startswith("KIT_")}
    e.update(KIT_DIR=str(k), HOME=str(k.parent), KIT_TODAY="2026-12-28", KIT_NOW="2026-12-28T09:00:00", PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=e, timeout=90,
                       stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


# ---- the AI register
k = kit("reg")
reg = TMP / "register.md"
ADD = ("add", "A second one", "--model", "M", "--data", "none", "--tier", "low", "--owner", "Lead", "--register", reg, "--write")
other = "# Ours\n\n| Number | Name | Vendor |\n|---|---|---|\n| 1 | Triage | Contoso |\n"
reg.write_text(other)
r = run(k, "kit-airegister", *ADD)
ok(r[0] != 0 and reg.read_text() == other and "nothing was added" in r[1] + r[2], "a register whose heading isn't known is left as it is, and it's said", r)
reg.write_text("# Reg\n\n| ID | Use case | Cost centre | Model | Data | Risk tier | NIST AI RMF controls | Owner | Status | Reviewed | Notes |\n"
               "|---|---|---|---|---|---|---|---|---|---|---|\n| AI-0001 | Triage | CC-77 | M | tickets | low | GOVERN 1.6 | Lead | proposed | | see \\| this |\n")
r = run(k, "kit-airegister", "set", "AI-0001", "--status", "approved", "--register", reg, "--write")
row = next(x for x in reg.read_text().splitlines() if x.startswith("| AI-0001"))
if r[0] != 0:                                    # the word for a live one is the command's own
    r = run(k, "kit-airegister", "set", "AI-0001", "--owner", "Head of data", "--register", reg, "--write")
    row = next(x for x in reg.read_text().splitlines() if x.startswith("| AI-0001"))
ok(r[0] == 0 and "CC-77" in row and "see \\| this" in row and row.count("|") == 13 and row != "", "a team's own column, and a cell not being changed, stay", (r, row))
r = run(k, "kit-airegister", *ADD)
ok(r[0] == 0 and "CC-77" in reg.read_text() and "AI-0002" in reg.read_text(), "a row is added beside the old one", r)
reg.unlink()
r = run(k, "kit-airegister", *ADD)
ok(r[0] == 0 and "AI-0001" in reg.read_text(), "with no register yet, one starts from the template", r)

# ---- approvals
k = kit("act")
Q = "# Queue\n\n## Alex\n\n- [ ] **An old thing** (added 01-Dec-2026)\n\n## Kit\n\n## Waiting on others\n\n## Done\n"
(k / "QUEUE.md").write_text(Q)
mins = TMP / "minutes.md"
mins.write_text("# Board 10-Nov-2026\n\nProject: orders\n\n## Actions\n\n- [action] Book the window | owner: owner | due: 10-Jan-2027 | project: orders | source: [PM]\n"
                "- [action] Order the parts | owner: owner | due: no date | project: orders | source: [PM]\n")
r0 = run(k, "kit-actions", "extract", mins)
if not (k / "briefs/pending-actions.md").exists():
    r0 = run(k, "kit-actions", "propose", mins)
log = lambda: [p for p in k.rglob("*.jsonl") if "approved" in p.read_text()]
r = run(k, "kit-actions", "approve", "A1", "A99")
ok((k / "briefs/pending-actions.md").exists() and r[0] != 0 and (k / "QUEUE.md").read_text() == Q and not log() and "added to" not in r[1],
   "one wrong number: nothing is added, logged, or said to be", (r0, r))
r = run(k, "kit-actions", "approve", "A1", "A2")
q = (k / "QUEUE.md").read_text()
ok(r[0] == 0 and "Book the window" in q and "Order the parts" in q and len(log()) == 1 and "2 approved" in r[1], "the right ones are added and logged", r)

# ---- mail lessons keep their numbers
k = kit("edits")
(k / "briefs").mkdir()
pend = k / "briefs/pending-style-lessons.md"
pend.write_text("# Waiting\n\n" + "".join(f"- **L{i}**: Lesson {w} (3 of your edits)\n" for i, w in enumerate(("one", "two", "three"), 1)))
run(k, "kit-edits", "approve", "L1", "--write")
run(k, "kit-edits", "approve", "L2", "--write")
style = (k / "memory/mail-style.md").read_text()
ok("Lesson one" in style and "Lesson two" in style and "Lesson three" not in style and "**L3**: Lesson three" in pend.read_text(),
   "approving L1 and then L2 adds the first two, and the third is still L3", style)

# ---- the plugin scan
sys.path.insert(0, str(REPO / "shared/bin"))
import importlib.machinery  # noqa: E402
ld = importlib.machinery.SourceFileLoader("kit_plugin_cmd", str(REPO / "shared/bin/kit-plugin"))
kp = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_plugin_cmd", ld))
ld.exec_module(kp)
plug = TMP / "plug"
(plug / "bin").mkdir(parents=True)
KEY = "AKIA" + "Q3EXAMPLE7KIT9ZZ"
for n in ("x.sh", "bin/deploy", ".env", "x.mjs"):
    (plug / n).write_text(f"key={KEY}\n")
(plug / "wide.txt").write_bytes(f"key={KEY}\n".encode("utf-16"))
(plug / "logo.png").write_bytes(b"\x89PNG\r\n\0\0" + KEY.encode())
(plug / "fine.rb").write_text("puts 1\n")
got = kp.scan_files(plug, [])
ok(all(any(p.startswith(f"{n}:1:") for p in got) for n in ("x.sh", "bin/deploy", ".env", "x.mjs", "wide.txt")), "a key is found in any file that's text", got)
ok(any(p.startswith(".env: an environment file") for p in got) and not any("logo.png" in p or "fine.rb" in p for p in got),
   "an environment file is a problem whatever it holds; a picture and a clean file aren't", got)

# ---- a ticked reminder
import kit_sync_core as core  # noqa: E402
import reminders_sync as rs  # noqa: E402


class Phone:
    """The reminders app: what a stop at a chosen moment leaves."""
    def __init__(self):
        self.items, self.fail_clear = [{"id": "r1", "name": "Pay the bill", "done": True}], False

    def pull_open(self, name):
        return []

    def complete(self, name, ids):
        return list(ids)

    def mirror(self, want, name):
        self.named = [i["id"] for i in self.items if i["done"]]
        return [i["name"] for i in self.items if i["done"]]

    def clear_done(self, name):
        if self.fail_clear:
            raise RuntimeError("no answer")
        self.items = [i for i in self.items if i["id"] not in self.named]


home = TMP / "sync"
home.mkdir()
(home / "QUEUE.md").write_text("# Queue\n\n## Alex\n\n- [ ] **Pay the bill** (added 01-Dec-2026)\n- [ ] **Other** (added 01-Dec-2026)\n\n## Kit\n\n## Done\n")
old = {n: os.environ.get(n) for n in ("KIT_DIR", "KIT_TODAY")}
os.environ.update(KIT_DIR=str(home), KIT_TODAY="2026-12-28")
ld = importlib.machinery.SourceFileLoader("todo_1911", str(REPO / "shared/bin/todo"))
todo = importlib.util.module_from_spec(importlib.util.spec_from_loader("todo_1911", ld))
ld.exec_module(todo)
phone, done = Phone(), todo.done


def stop(*a, **kw):
    raise OSError("stopped part-way")


def sync():
    try:
        return core.reconcile(todo, phone, "Alex", "Kit Inbox", "Kit: Alex", None, inbox=None)
    except (OSError, RuntimeError) as ex:
        return ex


import contextlib  # noqa: E402
import io  # noqa: E402
with contextlib.redirect_stdout(io.StringIO()):
    todo.done = stop
    a = sync()
    kept = [i["id"] for i in phone.items]
    todo.done = done
    phone.fail_clear = True
    b = sync()
    q1 = (home / "QUEUE.md").read_text()
    phone.fail_clear = False
    c = sync()
q2 = (home / "QUEUE.md").read_text()
ok(isinstance(a, OSError) and kept == ["r1"], "a sync stopped before the to-do is checked off leaves the tick on the phone", (a, kept))
ok(isinstance(b, RuntimeError) and "- [ ] **Pay the bill**" not in q1, "checked off here even when the phone can't clear it, and it's said", (b, q1))
ok(c == [] and phone.items == [] and q2 == q1, "the next sync clears it and checks nothing off twice", (c, phone.items))
for n, v in old.items():
    os.environ.pop(n, None) if v is None else os.environ.__setitem__(n, v)

NODE = shutil.which("node")
if NODE:
    stand_in = """
var DB = [{i:'a',n:'Ticked',c:true},{i:'b',n:'Open',c:false},{i:'c',n:'Gone',c:false}];
function rem(o){ var f=function(){return o}; return {id:function(){return o.i}, name:function(){return o.n}, completed:function(){return o.c}, dueDate:function(){return null}, o:o}; }
var LIST = {name:function(){return 'L'}, exists:function(){return true}, reminders:function(){return DB.map(rem)}};
LIST.reminders.push = function(o){ DB.push(o) };
function ensure(app, n){ return LIST; }
function Application(){ return {delete:function(r){ DB = DB.filter(function(x){return x!==r.o}) }, Reminder:function(p){ return {i:'new',n:p.name,c:false} }}; }
"""
    js = lambda s: s.replace(rs.JS_COMMON, "")
    prog = (stand_in + "var M=(function(){" + js(rs.JS_MIRROR) + ";return run})(); var C=(function(){" + js(rs.JS_CLEAR) + ";return run})();"
            "var said=M([JSON.stringify([{title:'Ticked'},{title:'Open'},{title:'Fresh'}]),'L']);"
            "var mid=DB.map(function(x){return x.n}); C(['L',JSON.stringify(['a','b'])]); console.log(JSON.stringify([JSON.parse(said),mid,DB.map(function(x){return x.n})]));")
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=60)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr
    ok(got == [[{"id": "a", "name": "Ticked"}], ["Ticked", "Open", "Fresh"], ["Open", "Fresh"]],
       "the app's own scripts: a ticked one is named and kept, not made again, and only a ticked one is cleared", got)
else:
    print("ok   (no node here, so the app's own scripts weren't run)")
calls = []
rs_jxa, rs.jxa = rs.jxa, lambda script, *a, **kw: calls.append((script, a)) or ([{"id": "a", "name": "Ticked"}] if script == rs.JS_MIRROR else ["a"])
b = rs.AppleRemindersBackend()
ok(b.mirror([], "L") == ["Ticked"] and b.clear_done("L") == ["a"] and calls[-1][0] == rs.JS_CLEAR and json.loads(calls[-1][1][1]) == ["a"] and b.clear_done("L") == [],
   "the backend clears exactly what the mirror named, once", calls)
rs.jxa = rs_jxa

# ---- the author's files
k = kit("author")
led = k / "author/royalties/ledger.json"
led.parent.mkdir(parents=True)
rep = TMP / "report.csv"
rep.write_text("Title,Format,Units,Royalty,Currency,Month\nThe Lamp,ebook,3,6.00,USD,2026-11\n")
for bad in ('{"rows": [{"platform": "kdp"', ""):
    led.write_text(bad)
    r = run(k, "kit-author", "royalties", "import", rep, "--platform", "kdp")
    ok(r[0] != 0 and led.read_text() == bad and "Nothing was changed" in r[1] + r[2], "a damaged royalty ledger stops the import and is left as it is", r)
pace = k / "author/pace.json"
pace.write_text("{ not json")
r = run(k, "kit-author", "pace")
ok(r[0] != 0 and pace.read_text() == "{ not json", "a damaged pace file too", r)

shutil.rmtree(TMP, ignore_errors=True)
print(f"1.9.11 fixes: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
