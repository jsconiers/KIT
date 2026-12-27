#!/usr/bin/env python3
"""Tests for the 1.8.46 review's fixes made in 1.8.48: a text logged while the log is being trimmed (R13), a rehearsal
that runs past a day (R17), composite inventory keys (R24), a kept queue row and its namesake (S13), merging into a settled
item (S14), calls that can't bind (S15), a move to a day with the minutes but not the stretch (S05), and a proposal
counted only for the side that got it (N12). Made-up data.

  python3 tests/test_review_1846_fixes.py
"""
import ast
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-fixes48-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/logs").mkdir()
(KIT / "briefs").mkdir()
CONFIG = KIT / ".install/shared/morning/config"
CONFIG.write_text('OWNER_NAME="Sam"\n', encoding="utf-8")
os.environ.update(KIT_DIR=str(KIT), HOME=str(TMP))
sys.path.insert(0, str(REPO / "shared"))
import kit_extensions  # noqa: E402
import kit_ledger  # noqa: E402
import kit_queue as kq  # noqa: E402
import kit_texts  # noqa: E402
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n     {str(detail)[:1500]}"))


def run(tool, *args, **env):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8", **env), timeout=60)
    return r.returncode, r.stdout, r.stderr


def tool(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), str(REPO / "shared/bin" / name))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    sys.dont_write_bytecode = True
    loader.exec_module(mod)
    return mod


# ---- R13: the writer's turn doesn't come while another run is trimming
log = kit_texts.sent_log()
log.parent.mkdir(parents=True)
old = {"t": int(time.time()) - 60 * 86400, "source": "x", "text": "old"}
log.write_text(json.dumps(old) + "\n", encoding="utf-8")
real_read, real_locked = kit_texts._read, kit_ledger.locked


def busy(*a, **k):
    raise kit_ledger.LedgerBusy("busy")


def read_then_other(path):
    rows = real_read(path)
    if path == log and kit_texts._read is read_then_other:
        kit_texts._read, kit_ledger.locked = real_read, busy
        kit_texts.log_text("new one", "test")            # the other writer, down the busy path
        kit_ledger.locked = real_locked
    return rows


kit_texts._read = read_then_other
kit_texts.expire()
ok([r["text"] for r in kit_texts.sent(7)] == ["new one"], "a text logged while the log is trimmed is kept",
   (log.read_text(encoding="utf-8"), os.listdir(log.parent)))
kit_texts.expire()
ok([json.loads(ln)["text"] for ln in log.read_text(encoding="utf-8").splitlines()] == ["new one"]
   and not list(log.parent.glob(".sent-texts-*")), "once, in the log, after a second trim", os.listdir(log.parent))

# ---- R17: only a rehearsal that has ended is swept
kb = tool("kit-backup")
live, dead, other = (TMP / (kb.REHEARSE_PREFIX + x) for x in ("live", "dead", "other"))
for d in (live, dead, other):
    d.mkdir()
held = kb._own(live)
kb._own(dead).close()
for d in (live, dead):
    who = json.loads((d / kb.REHEARSE_OWNER).read_text(encoding="utf-8"))
    who["at"] = (dt.datetime.now() - dt.timedelta(hours=25)).isoformat(timespec="seconds")   # real clock: how old a rehearsal's record is, by the clock's own hour; no made-up day is in this part
    (d / kb.REHEARSE_OWNER).write_text(json.dumps(who), encoding="utf-8")
ok([kb._abandoned(d) for d in (live, dead, other)] == [False, True, False],
   "25 hours old: the live one stays, the one that ended goes, and one with no record stays")
held.close()

# ---- R24: two keys that print alike
(KIT / "memory/context").mkdir(parents=True)
(TMP / "library").mkdir()
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{TMP / 'library'}`\n", encoding="utf-8")
a, b = TMP / "a.csv", TMP / "b.csv"
for order in (1, -1):
    rows = ["U / V,W,x", "U,V / W,x"]
    a.write_text("\n".join(["A,B,OS"] + rows) + "\n", encoding="utf-8")
    b.write_text("\n".join(["A,B,OS"] + ["U / V,W,y", "U,V / W,x"][::order]) + "\n", encoding="utf-8")
    rc, o, e = run("kit-cmdb", "diff", a, b, "--key", "A, B")
    ok("1 changed" in o and 'Changed "U / V" / W: OS x -> y' in o, f"one changed record, either order ({order})", o + e)

# ---- S13, S14: the queue
now = kq.fmt(kq.today())
ago = kq.fmt(kq.today() - dt.timedelta(days=9))
TWO = (f"# Queue\n\n## Sam\n\n- [ ] **Publish deck**: shipped {ago} (added {ago})\n  - client A\n"
       f"- [ ] **Publish deck**: shipped {ago} (added {ago})\n  - client B\n- [ ] **Tidy the shelf** (added {ago})\n\n## Done\n")
Q = KIT / "QUEUE.md"


def settled():
    h = json.loads(run("kit-queue", "hygiene", "--json")[1])
    return {json.dumps(e["item"].get("digest")): e for e in h["entries"] if e["kind"] == "settled"}, h["entries"]


Q.write_text(TWO, encoding="utf-8")
got, _all = settled()
first, second = sorted(got.values(), key=lambda e: e["item"]["occurrence"])
rc, o, e = run("kit-queue", "apply", f"{first['id']} keep")
left, _all = settled()
ok(rc == 0 and len(got) == 2 and [x["item"]["occurrence"] for x in left.values()] == [2], "keep A: B is still proposed", (o, e, left))
q = Q.read_text(encoding="utf-8")
Q.write_text(q.replace("  - client A", "  - client A, version 2"), encoding="utf-8")
ok(len(settled()[0]) == 2, "A changed since: it's asked about again")
ign = KIT / ".install/cache/queue-ignore.json"
ign.write_text(json.dumps(["settled||Sam||||Publish deck"]), encoding="utf-8")
ok(len(settled()[0]) == 2, "an old key by title alone doesn't hide two rows")
Q.write_text(TWO.replace(f"- [ ] **Publish deck**: shipped {ago} (added {ago})\n  - client B\n", ""), encoding="utf-8")
ok(len(settled()[0]) == 0, "and still counts for the only one")
ign.unlink()
for dry in (True, False):
    Q.write_text(TWO, encoding="utf-8")
    got, entries = settled()
    first, second = sorted(got.values(), key=lambda e: e["item"]["occurrence"])
    stale = next(e for e in entries if e["kind"] == "stale")
    rc, o, e = run("kit-queue", "apply", *(["--dry-run"] if dry else []), f"{stale['id']} merge into {second['id']}")
    ok(rc == 0 and "merged" in o and (Q.read_text(encoding="utf-8") == TWO) == dry, f"merge into a settled item (dry run: {dry})", o + e)
ok("client B\n  - Merged" in Q.read_text(encoding="utf-8"), "the second of the two, and not its namesake", Q.read_text(encoding="utf-8"))
Q.write_text(TWO, encoding="utf-8")
got, _all = settled()
hid = next(iter(got.values()))["id"]
rc, o, e = run("kit-queue", "apply", f"{hid} merge into {hid}")
ok(rc == 0 and "can't go into itself" in o and Q.read_text(encoding="utf-8") == TWO, "an item into itself: refused", o + e)
settled()
Q.write_text(TWO.replace("client B", "client B, edited"), encoding="utf-8")
rc, o, e = run("kit-queue", "apply", "H1 merge into H2")
ok(rc == 0 and "skipped merge" in o, "a target edited since the list: skipped", o + e)

# ---- N12: a work item counts only once the work side has gone
Q.write_text(f"# Queue\n\n## Sam\n\n- [ ] **Publish deck** [work]: shipped {ago} (added {ago})\n\n## Done\n", encoding="utf-8")
lock = KIT / ".install/logs/.run.lock"
lock.mkdir()
(lock / "mode").write_text("morning", encoding="utf-8")
AUTO = KIT / ".install/cache/queue-auto.json"
if AUTO.exists():
    AUTO.unlink()
settled()
shutil.rmtree(lock)
(KIT / f"briefs/{kq.today().isoformat()}.md").write_text("- H1 **Publish deck** [work]: drop\n", encoding="utf-8")
receipt = KIT / ".install/logs/delivery-morning.json"


def promoted(work):
    receipt.write_text(json.dumps({"mode": "morning", "date": kq.today().isoformat(), "test": False, "split": True,
                                   "time": (dt.datetime.now() + dt.timedelta(seconds=2)).isoformat(timespec="seconds"),   # real clock: the receipt has to be newer than the run that ended a moment ago
                                   "sides": {"personal": {"state": "sent"}, "work": {"state": work}}}), encoding="utf-8")
    run("kit-queue", "promote", "--run", "morning")
    s = json.loads(AUTO.read_text(encoding="utf-8"))
    return len(s["proposed"]), len(s.get("staged") or {})


x = promoted("failed")
ok(x == (0, 1), "only the personal side went: the work item stays staged", (x, AUTO.read_text(encoding="utf-8")))
ok(promoted("sent") == (1, 0), "after the work side goes: its count starts")
ok(promoted("sent") == (1, 0), "once")

# ---- S15: the checker against Python's own binding
DEFS = ["def f(a, b): pass", "def f(a, /, b): pass", "def f(a, /, **k): pass", "def f(a, *, c): pass",
        "def f(a, b=1, *, c=2): pass", "def f(a, *r, c=2): pass", "def f(a, /, b, *, c): pass"]
CALLS = ["f(1, 2)", "f(a=1, b=2)", "f(1, a=1)", "f(1, b=2)", "f(1, c=3)", "f(1, 2, b=2)", "f(1, 2, c=3)", "f()", "f(1, 2, 3)",
         "f(1, z=1)"]
wrong = []
for d in DEFS:
    ns = {}
    exec(d, ns)  # noqa: S102 - the code under test
    args = ast.parse(d).body[0].args
    for c in CALLS:
        call = ast.parse(c).body[0].value
        try:
            ns["f"](*[x.value for x in call.args], **{k.arg: k.value.value for k in call.keywords})      # a real call: some
            # Pythons' inspect.Signature.bind (3.12.4's) takes one that Python itself refuses (1.9.1)
            fits = True
        except TypeError:
            fits = False
        said = kit_extensions.misfit("f", args, call)
        if fits == bool(said):
            wrong.append((d, c, said))
ok(not wrong, f"{len(DEFS) * len(CALLS)} calls: the same answer as Python itself gives", wrong)

# ---- S05: a move goes to a day with the stretch
def day(d, *busy):
    return [{"title": "m", "start": f"{d}T{s}:00", "end": f"{d}T{e}:00", "attendees": 3} for s, e in busy]


def moves(todos, events):
    Q.write_text("# Q\n\n## Sam\n" + "\n".join(todos) + "\n\n## Done\n", encoding="utf-8")
    f = TMP / "ev.json"
    f.write_text(json.dumps(events), encoding="utf-8")
    p = json.loads(run("kit-meetload", "fit", "--date", "2026-12-21", "--profile", "personal", "--json", f, "--as-json",
                       KIT_TODAY="2026-12-21", KIT_NOW="2026-12-21T07:00:00", DAYFIT_USABLE_PCT="100")[1] or "{}")
    return {m["title"]: m["to"] for m in p.get("moves", [])}, p


mon = day("2026-12-21", ("09:00", "17:00"))
gaps = [(f"{h}:00", f"{h}:15") for h in range(10, 17)]
ask = "- [ ] **Write it** : due 21-Dec-2026 ~2h [unbroken]"
m, p = moves([ask], mon + day("2026-12-22", *gaps))
ok(m == {"Write it": "2026-12-23"}, "an hour at a time on Tuesday isn't two hours: Wednesday", p)
m, p = moves([ask, "- [ ] **Write more** : due 21-Dec-2026 ~2h [unbroken]"],
             mon + day("2026-12-22", ("11:00", "17:00")) + day("2026-12-23", ("11:00", "17:00")))
ok(sorted(m.values()) == ["2026-12-22", "2026-12-23"], "two that each need it don't share it", p)
m, p = moves([ask, "- [ ] **Already there** : due 22-Dec-2026 ~2h [unbroken]"],
             mon + day("2026-12-22", ("11:00", "12:00"), ("13:00", "14:00"), ("15:00", "16:00")))
ok(m == {"Write it": "2026-12-23"}, "what's due that day has its place first", p)
full = [x for i in range(22, 29) for x in day(f"2026-12-{i}", *gaps)]
m, p = moves([ask], mon + full)
ok(m == {} and p["unbroken"][0]["next"] is None and p["after"] == 120, "no day has it: no move, and the shortfall stands", p)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n1.8.46 review fixes (1.8.48) tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
