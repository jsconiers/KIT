#!/usr/bin/env python3
"""Three additions of 1.9.12: a list and its amounts saved as one change, stopped at every step; a diagram through its revisions; and a decision to
wait. Invented data in throwaway Kits; no network.

Run: python3 tests/test_1912_ideas.py"""
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1912-"))


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def kit(name):
    k = TMP / name
    (k / ".install/shared/morning").mkdir(parents=True)
    (k / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n', encoding="utf-8")
    return k


def env(k):
    e = {x: v for x, v in os.environ.items() if not x.startswith("KIT_") and x != "XPC_SERVICE_NAME"}      # somebody is there: a move isn't made in a scheduled run
    e.update(KIT_DIR=str(k), HOME=str(k.parent), KIT_TODAY="2026-12-28", KIT_NOW="2026-12-28T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_LEDGER_WAIT="20")
    return e


def run(k, name, *a):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=env(k), timeout=90,
                       stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def py(k, code, *a):
    r = subprocess.run([sys.executable, "-c", code, str(REPO / "shared"), *map(str, a)], capture_output=True, text=True, env=env(k), timeout=90, stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


# ---------------------------------------------------------------- a list and its amounts, saved as one change
print("a list and its amounts, stopped at every step")
# The command itself, killed (nothing it holds is tidied) just before or just after its Nth change to a file's name.
KILLER = """
import os, runpy, signal, sys
n, when, prog = int(sys.argv[1]), sys.argv[2], sys.argv[3]
seen = [0]
def step(real):
    def f(*a, **k):
        if not any(x in str(a[-1]) or x in str(a[0]) for x in ("expiry.json", "lent.json", "amounts")):
            return real(*a, **k)
        seen[0] += 1
        if seen[0] == n and when == "before":
            os.kill(os.getpid(), signal.SIGKILL)
        out = real(*a, **k)
        if seen[0] == n and when == "after":
            os.kill(os.getpid(), signal.SIGKILL)
        return out
    return f
os.replace, os.unlink = step(os.replace), step(os.unlink)
sys.argv = [prog] + sys.argv[4:]
sys.path.insert(0, os.path.dirname(prog))
runpy.run_path(prog, run_name="__main__")
"""
PAIR = """
import json, pathlib, sys
sys.path.insert(0, sys.argv[1])
import kit_amounts
kit, name = pathlib.Path(sys.argv[2]), sys.argv[3]
d = kit_amounts.join(kit, name, json.loads((kit / name).read_text()))
spec = {"expiry.json": ("items",), "lent.json": ("returns", "owed")}[name]
kept = json.loads((kit / "money/amounts.json").read_text()).get(name, {}) if (kit / "money/amounts.json").exists() else {}
ids = {r: sorted(kept.get(r, {})) for r in spec}
print(json.dumps([[d.get(r) or [] for r in spec], ids], sort_keys=True))
"""


def seen(k, name):
    """The pair as another program reads it: every row with its amounts, and whose amounts are kept."""
    rc, out, err = py(k, PAIR, k, name)
    return json.loads(out) if rc == 0 else [[[{"name": err[-600:]}]], rc]


def setup_expiry(k):
    run(k, "kit-expiry", "add", "Gym", "--date", "2027-03-01", "--cost", "1234", "--every", "1y")
    run(k, "kit-expiry", "add", "Domain", "--date", "2027-04-01", "--cost", "18.50")


def setup_old(k):
    (k / "expiry.json").write_text(json.dumps({"warn_days": 30, "items": [{"name": "Gym", "expires": "2027-03-01", "cost": 1234}, {"name": "Domain", "expires": "2027-04-01", "cost": 18.5}]}, indent=2))


def setup_lent(k):
    run(k, "kit-lent", "returns", "add", "Lamp", "--to", "Target", "--by", "2027-01-10", "--refund", "1234")
    run(k, "kit-lent", "returns", "add", "Chair", "--to", "Target", "--by", "2027-01-12", "--refund", "77")


CASES = (("a renewal added with its cost", "expiry.json", setup_expiry, ("kit-expiry", "add", "Passport", "--date", "2030-01-01", "--cost", "165")),
         ("the first cost there is", "expiry.json", lambda k: None, ("kit-expiry", "add", "Passport", "--date", "2030-01-01", "--cost", "165")),
         ("a renewal taken off", "expiry.json", setup_expiry, ("kit-expiry", "remove", "Gym")),
         ("a cost changed, and nothing in the list", "expiry.json", setup_expiry, ("kit-expiry", "cost", "Gym", "1300")),
         ("the costs moved on your yes", "expiry.json", setup_old, ("kit-expiry", "move", "--yes")),
         ("a refund that came, less than expected", "lent.json", setup_lent, ("kit-lent", "returns", "refunded", "1", "--got", "1200")),
         ("a return dropped", "lent.json", setup_lent, ("kit-lent", "returns", "drop", "1")))
for ci, (what, name, setup, cmd) in enumerate(CASES if os.name != "nt" else ()):
    base = kit(f"kill{ci}")
    setup(base)
    if not (base / name).exists():
        (base / name).write_text('{"warn_days": 30, "items": []}')
    was = seen(base, name)
    done = TMP / f"kill{ci}-done"
    shutil.copytree(base, done)
    run(done, *cmd)
    will = seen(done, name)
    bad, stops, undone, finished, moving = [], 0, 0, 0, setup is setup_old      # a moved list leaves no copy of itself outside the closed folder
    for n in range(1, 40):
        alive = 0
        for when in ("before", "after"):
            k = TMP / f"kill{ci}-{n}-{when}"
            shutil.copytree(base, k)
            r = subprocess.run([sys.executable, "-c", KILLER, str(n), when, str(REPO / "shared/bin" / cmd[0]), *cmd[1:]], env=env(k), capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
            if r.returncode != -signal.SIGKILL:
                alive += 1
                continue
            stops += 1
            loose = [p for p in k.rglob("*") if p.is_file() and not moving and "1234" in p.read_text(errors="replace") and not {"money", name} & set(p.parts) and p.stat().st_mode & 0o077]
            got = seen(k, name)
            undone, finished = undone + (got == was), finished + (got == will)
            left = [p.name for p in (k / "money").glob(".amounts-pending.json")]
            again = run(k, *cmd)
            outside = moving and [p.name for p in k.iterdir() if p.is_file() and "1234" in p.read_text(errors="replace")]
            if got not in (was, will) or left or loose or outside or again[0] not in (0, 1) or (again[0] == 1 and cmd[1] != "returns" and got == was) or "Traceback" in again[2]:
                bad.append((n, when, got, left, loose, outside, again))
            shutil.rmtree(k)
        if alive == 2:
            break
    ok(was != will and stops >= 4 and undone and finished and not bad, f"{what}: stopped at each of {stops} points, another program reads the pair as it was or as it would be, and the command runs again", bad[:2] or (stops, undone, finished))

# a read while a save is between its two files isn't a save that was stopped
HALF = """
import json, pathlib, sys, time
sys.path.insert(0, sys.argv[1])
import kit_amounts, kit_ledger
kit, sign = pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
f = kit / "expiry.json"
d = kit_amounts.join(kit, "expiry.json", kit_ledger.load(f, {}, desk="kit-expiry", for_update=True))
d["items"].append({"name": "Passport", "expires": "2030-01-01", "cost": 165})
def write(out):
    sign.write_text("between")
    time.sleep(3)
    kit_ledger.save(f, out, indent=2, desk="kit-expiry")
kit_amounts.save(kit, "expiry.json", d, write)
"""
k = kit("race")
setup_expiry(k)
setup_lent(k)
sign = TMP / "race.sign"
p = subprocess.Popen([sys.executable, "-c", HALF, str(REPO / "shared"), str(k), str(sign)], env=env(k), stdin=subprocess.DEVNULL)
for _ in range(1200):                                     # a busy computer takes its time to start it
    if sign.exists():
        break
    time.sleep(0.05)
r = run(k, "kit-lent", "returns", "add", "Vase", "--to", "Ikea", "--by", "2027-02-01", "--refund", "31")     # the other list's command, meanwhile
p.wait(90)
rows = {i["name"]: i.get("cost") for i in seen(k, "expiry.json")[0][0]}
ok(p.returncode == 0 and r[0] == 0 and rows == {"Gym": 1234, "Domain": 18.5, "Passport": 165}, "a command run while another is between its two files waits for it, and doesn't put the amounts back under it", (rows, r))
ok([x["refund"] for x in seen(k, "lent.json")[0][0]] == [1234, 77, 31], "and the two lists' changes both stay", seen(k, "lent.json"))

# plan, stage, commit: a change in between is a conflict
STEPS = """
import json, pathlib, sys
sys.path.insert(0, sys.argv[1])
import kit_amounts, kit_ledger
kit, which = pathlib.Path(sys.argv[2]), sys.argv[3]
f, a = kit / "expiry.json", kit / "money/amounts.json"
d = kit_amounts.join(kit, "expiry.json", kit_ledger.load(f, {}, desk="kit-expiry", for_update=True))
d["items"].append({"name": "Passport", "expires": "2030-01-01", "cost": 165})
if which == "reread":
    kit_ledger.release()
p = kit_amounts.plan(kit, "expiry.json", d)
kit_amounts.stage(kit, p)
note = kit / "money/.amounts-pending.json"
assert note.exists() and note.stat().st_mode & 0o077 == 0 or sys.platform == "win32"
assert "165" in note.read_text() and "165" not in a.read_text() and "Passport" not in f.read_text()
g = {"list": f, "amounts": a, "other": a}.get(which)
if g:
    raw = json.loads(g.read_text())
    if which == "list":
        raw["items"][0]["expires"] = "2027-03-09"
    elif which == "amounts":
        raw["expiry.json"]["items"]["Gym"]["cost"] = 1500
    else:
        raw["lent.json"] = {"returns": {"9": {"refund": 5}}}
    g.write_text(json.dumps(raw))
before = f.read_bytes(), a.read_bytes()
try:
    kit_amounts.commit(kit, p, lambda out: kit_ledger.save(f, out, indent=2, desk="kit-expiry"))
    print("saved")
except kit_ledger.LedgerConflict as e:
    print("conflict", (f.read_bytes(), a.read_bytes()) == before, note.exists(), str(e))
"""
for which, says in (("none", "saved"), ("list", "conflict True False "), ("amounts", "conflict True False "), ("other", "saved")):
    k = kit("steps-" + which)
    setup_expiry(k)
    r = py(k, STEPS, k, which)
    ok(r[0] == 0 and r[1].startswith(says) and (says == "saved" or "Nothing was saved" in r[1]),
       {"none": "a staged change changes neither file until it's committed", "list": "a row changed in the list after it was staged is a conflict, and neither file is changed",
        "amounts": "an amount changed after it was staged is a conflict too", "other": "a change to the other list's amounts isn't one"}[which], r)
    if which == "other":
        ok(json.loads((k / "money/amounts.json").read_text())["lent.json"]["returns"]["9"]["refund"] == 5, "and the other list's amounts are kept", r)


# a stopped save and a file that changed since
STOP = STEPS.split("g = {")[0] + """
if which.startswith("after"):
    kit_amounts._keep(kit, "expiry.json", p["now"])
if which == "after-list":
    kit_ledger.save(f, p["out"], indent=2, desk="kit-expiry")
"""


def stopped(name, how):
    k = kit(name)
    setup_expiry(k)
    r = py(k, STOP, k, how)
    if r[0]:
        ok(False, "the stop was made", r)
    return k


def costs(k):
    return {i["name"]: i.get("cost") for i in seen(k, "expiry.json")[0][0]}


k = stopped("damaged", "after-amounts")
good = (k / "expiry.json").read_text()
(k / "expiry.json").write_text(good[:50])
r = run(k, "kit-expiry", "year")
r2 = run(k, "kit-lent", "returns", "add", "Vase", "--to", "Ikea", "--by", "2027-02-01", "--refund", "31")
ok(r[0] != 0 and (k / "money/.amounts-pending.json").exists() and (k / "expiry.json").read_text() == good[:50], "a list that can't be read settles nothing: the note stays", r)
ok(r2[0] != 0 and "stopped part way" in r2[1] + r2[2] and not (k / "lent.json").exists(), "and the other list's command doesn't write its own note over it", r2)
(k / "expiry.json").write_text(good)
kept = (k / "money/amounts.json").read_text()
ok(costs(k) == {"Gym": 1234, "Domain": 18.5} and "Passport" not in (k / "money/amounts.json").read_text() and "Passport" in kept, "once the list reads again, the amounts go back with it", costs(k))

k = stopped("byhand", "after-amounts")
d = json.loads((k / "expiry.json").read_text())
d["items"][1]["expires"] = "2027-05-05"
(k / "expiry.json").write_text(json.dumps(d))
r = run(k, "kit-expiry", "year")
aside = k / "money/amounts-unsettled.json"
ok(r[0] == 0 and costs(k) == {"Gym": 1234, "Domain": 18.5} and aside.exists() and "Passport" in r[2] and "165" not in r[2], "a list changed by hand after a stop: the amounts of the save that never finished go back, both sets are kept inside the closed folder, and it's said with no amount", r)
ok(os.name == "nt" or aside.stat().st_mode & 0o077 == 0, "that copy is readable only by you")
k = stopped("byhand2", "after-list")
d = json.loads((k / "expiry.json").read_text())
d["items"][1]["expires"] = "2027-05-05"
(k / "expiry.json").write_text(json.dumps(d))
run(k, "kit-expiry", "year")
ok(costs(k) == {"Gym": 1234, "Domain": 18.5, "Passport": 165}, "and one that had finished with the list keeps the new row's amount", costs(k))

k = stopped("note", "after-amounts")
(k / "money/.amounts-pending.json").write_text('{"name": "expiry.json", "ha')
was = (k / "money/amounts.json").read_text()
r = run(k, "kit-expiry", "year")
ok(r[0] != 0 and "Nothing was changed" in r[1] + r[2] and (k / "money/amounts.json").read_text() == was, "a note that can't be read stops the command, and is kept as it is", r)

k = kit("older")                                  # a save 1.9.11 was stopped in, settled after the update
setup_expiry(k)
import hashlib  # noqa: E402
had = json.loads((k / "money/amounts.json").read_text())
(k / "money/.amounts-pending.json").write_text(json.dumps({"name": "expiry.json", "had": had, "list": hashlib.sha256((k / "expiry.json").read_bytes()).hexdigest()}))
now = json.loads(json.dumps(had))
del now["expiry.json"]["items"]["Gym"]
(k / "money/amounts.json").write_text(json.dumps(now))
ok(costs(k) == {"Gym": 1234, "Domain": 18.5} and not (k / "money/.amounts-pending.json").exists(), "a note 1.9.11 left is settled the way 1.9.11 would have", costs(k))

# ---------------------------------------------------------------- a diagram through its revisions
print("a diagram through its revisions")
import zipfile  # noqa: E402

D = TMP / "drawings"
D.mkdir()


def box(i, label, x, y, w=120, h=60, parent="1"):
    return f'<mxCell id="{i}" value="{label}" style="rounded=1;" vertex="1" parent="{parent}"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'


def line(i, a, b, label="", style=""):
    return f'<mxCell id="{i}" value="{label}" style="{style}" edge="1" parent="1" source="{a}" target="{b}"><mxGeometry relative="1" as="geometry"/></mxCell>'


def drawio(name, *cells, page="Main"):
    (D / name).write_text(f'<mxfile><diagram name="{page}"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(cells)}</root></mxGraphModel></diagram></mxfile>', encoding="utf-8")
    return D / name


def rev(*files):
    r = run(TMP / "older", "kit-diagram-diff", "revisions", *files, "--json")
    return json.loads(r[1])["steps"][-1]["pages"][0] if r[0] == 0 else {"error": r}


def quiet(c, *but):
    return {k: v for k, v in c.items() if v and k not in ("page",) + but}


BASE = [box("a", "Web", 0, 0), box("b", "App", 200, 0), box("c", "Orders DB", 400, 0), box("d", "Cache", 200, 200)]
LINES = [line("e1", "a", "b", "HTTPS"), line("e2", "b", "c", "SQL"), line("e3", "b", "d")]
one = drawio("v1.drawio", *BASE, *LINES)
c = rev(one, drawio("shift.drawio", *[box("a", "Web", 50, 30), box("b", "App", 250, 30), box("c", "Orders DB", 450, 30), box("d", "Cache", 250, 230)], *LINES))
ok(quiet(c) == {"shifted": "right and down"}, "a whole drawing shifted by one amount is no move, and it's said", c)
c = rev(one, drawio("shift-one.drawio", *[box("a", "Web", 50, 30), box("b", "App", 250, 30), box("c", "Orders DB", 450, 30), box("d", "Cache", 450, 230)], *LINES))
ok([m["name"] for m in c["moved"]] == ["Cache"] and c["moved"][0]["to"] == "right" and not quiet(c, "moved", "shifted"), "in a shifted drawing, the one box that went elsewhere is the one that moved", c)
c = rev(one, drawio("three.drawio", box("a", "Web", 0, 0), box("b", "App", 300, 0), box("c", "Orders DB", 500, 0), box("d", "Cache", 300, 200), *LINES))
ok([m["name"] for m in c["moved"]] == ["App", "Orders DB", "Cache"] and not c["shifted"], "most boxes moved the same way while one stayed: those moved, and the drawing isn't said to have shifted", c)
c = rev(one, drawio("wide.drawio", box("a", "Web", 0, 0, w=160), *BASE[1:], *LINES))
ok(not quiet(c), "a box stretched from one side hasn't moved", c)
c = rev(one, drawio("turn.drawio", *BASE, line("e1", "b", "a", "HTTPS"), line("e9", "c", "b", "SQL"), line("e3", "b", "d", "", "startArrow=classic;endArrow=none;")))
ok([(x["was"]["from"], x["now"]["from"]) for x in c["arrows_turned"]] == [("Web", "App"), ("App", "Orders DB"), ("App", "Cache")]
   and not quiet(c, "arrows_turned"), "an arrow turned round is told from one removed and one added: redrawn, under a new id, or by its arrowhead alone", c)
c = rev(one, drawio("same.drawio", *BASE, line("e1", "b", "a", "HTTPS", "startArrow=classic;endArrow=none;"), *LINES[1:]))
ok(not quiet(c), "an arrow drawn from the other end that still points the same way hasn't changed", c)
c = rev(one, drawio("heads.drawio", *BASE, line("e1", "a", "b", "HTTPS", "startArrow=classic;"), line("e2", "b", "c", "JDBC"), line("e3", "b", "a")))
ok(len(c["arrows_heads"]) == len(c["arrows_relabeled"]) == len(c["arrows_moved"]) == 1 and c["arrows_moved"][0]["now"]["to"] == "Web" and not quiet(c, "arrows_heads", "arrows_relabeled", "arrows_moved"),
   "arrowheads at both ends, a new label, and an arrow taken to another box are each said as that", c)
c = rev(one, drawio("ren.drawio", box("a", "Web", 0, 0), box("b", "Application", 200, 0), box("c", "Orders DB", 400, 0), box("zz", "Redis", 200, 200), line("e1", "a", "b", "HTTPS"), line("e2", "b", "c", "SQL"), line("e3", "b", "zz")))
ok([(q["was"], q["now"]) for q in c["ask"]] == [("App", "Application"), ("Cache", "Redis")] and not quiet(c, "ask"), "a new name under the old id, or in the same place, is a question, and nothing is claimed about it", c)
r = run(TMP / "older", "kit-diagram-diff", "revisions", one, D / "ren.drawio")
ok("Question: is \"Application\" the box that was \"App\"?" in r[1] and "enamed" not in r[1] and "0 changes in all, and 2 questions" in r[1], "and it's asked in words", r)
c = rev(one, drawio("reuse.drawio", box("a", "Web", 0, 0), box("b", "Queue", 600, 400), box("n", "App", 200, 0), box("c", "Orders DB", 400, 0), box("d", "Cache", 200, 200), line("e1", "a", "n", "HTTPS"), line("e2", "n", "c", "SQL"), line("e3", "n", "d")))
ok(c.get("added") == ["Queue"] and not quiet(c, "added"), "an old id given to a new box doesn't make it the old box, nor its arrows new", c)
zone = [box("z", "Data center", 0, 0, 500, 300), box("w", "West", 600, 0, 300, 300), box("k", "Core", 20, 40, parent="z"), box("m", "Edge", 200, 40, parent="z")]
two = drawio("zone1.drawio", *zone)
c = rev(two, drawio("zone2.drawio", box("z", "Data center", 0, 400, 500, 300), *zone[1:]))
ok([m["name"] for m in c["moved"]] == ["Data center"], "boxes that went along with the box they're in didn't move themselves", c)
c = rev(two, drawio("zone3.drawio", *zone[:3], box("m", "Edge", 30, 40, parent="w")))
ok([(m["name"], m["from_box"], m["to_box"]) for m in c["moved"]] == [("Edge", "Data center", "West")], "a box taken out of one box and put in another says so", c)
dup = [box("n1", "Node", 0, 0), box("n2", "Node", 200, 0), box("n3", "Node", 400, 0), box("s", "Switch", 0, 300)]
c = rev(drawio("dup1.drawio", *dup), drawio("dup2.drawio", box("q1", "Node", 0, 0), box("q3", "Node", 400, 0), box("s", "Switch", 0, 300)))
ok(c.get("removed") == ["Node"] and not quiet(c, "removed"), "three boxes with one name and then two: one is gone, and the ones left are where they were", c)
c = rev(drawio("t1.drawio", *BASE, box("t", "Version: 0.1", 0, 500)), drawio("t2.drawio", *BASE, box("t", "Version: 0.2", 0, 500), box("u", "Key vault", 600, 500)))
ok(c.get("added") == ["Key vault"] and not quiet(c, "added"), "a title block's version line isn't a box, and Key vault is", c)

gone = drawio("v2.drawio", *BASE[:3], *LINES[:2])
r = run(TMP / "older", "kit-diagram-diff", "revisions", one, gone, one.with_name("v1.drawio"))
ok(r[0] == 0 and "Removed: Cache" in r[1] and "Added: Cache" in r[1] and "Cache: not in" in r[1] and "Arrow removed: App -> Cache" in r[1], "three revisions: what went and came back is said once more at the end", r)

spec = D / "x-spec.json"
spec.write_text(json.dumps({"title": "X", "nodes": [{"id": k, "label": n, "x": x / 96, "y": y / 96, "w": 1.25, "h": 0.625} for k, n, x, y in (("a", "Web", 0, 0), ("b", "App", 200, 0), ("c", "Orders DB", 400, 0), ("d", "Cache", 200, 260))],
                            "edges": [{"from": "a", "to": "b", "label": "HTTPS"}, {"from": "c", "to": "b", "label": "SQL", "arrow": "start"}, {"from": "b", "to": "d"}]}))
c = rev(one, spec)
ok([(m["name"], m["to"]) for m in c["moved"]] == [("Cache", "down")] and not quiet(c, "moved"), "a diagram's -spec.json is read as the others are, its inches and its arrows' ends included", c)
NS = 'xmlns="http://schemas.microsoft.com/office/visio/2012/main"'


def vsdx(name, shapes, connects):
    """SHAPES: (id, words, x, y) in inches from the bottom left; or (id, words, x, y, shapes inside)."""
    def draw(s):
        inner = f"<Shapes>{''.join(draw(x) for x in s[4])}</Shapes>" if len(s) > 4 else ""
        return f'<Shape ID="{s[0]}"><Cell N="PinX" V="{s[2]}"/><Cell N="PinY" V="{s[3]}"/><Cell N="Width" V="{4 if inner else 1}"/><Cell N="Height" V="{4 if inner else 0.5}"/><Text>{s[1]}</Text>{inner}</Shape>'
    ends = {i: heads for i, _a, _b, heads in connects}
    body = "".join(map(draw, shapes)) + "".join(f'<Shape ID="{i}"><Cell N="BeginX" V="1"/>{h}</Shape>' for i, h in ends.items())
    link = "".join(f'<Connect FromSheet="{i}" FromCell="BeginX" ToSheet="{a}"/><Connect FromSheet="{i}" FromCell="EndX" ToSheet="{b}"/>' for i, a, b, _h in connects)
    with zipfile.ZipFile(D / name, "w") as z:
        z.writestr("visio/pages/page1.xml", f"<PageContents {NS}><Shapes>{body}</Shapes><Connects>{link}</Connects></PageContents>")
    return D / name


v1 = vsdx("v1.vsdx", [("1", "Firewall", 1, 8), ("2", "Router", 3, 8), ("5", "Site", 6, 5, [("6", "Core", 1, 1)])], [("3", "1", "2", "")])
c = rev(v1, vsdx("v2.vsdx", [("1", "Firewall", 1, 8), ("2", "Router", 3, 6), ("5", "Site", 7, 5, [("6", "Core", 1, 1)])], [("3", "1", "2", '<Cell N="BeginArrow" V="4"/><Cell N="EndArrow" V="0"/>')]))
ok([(m["name"], m["to"]) for m in c["moved"]] == [("Router", "down"), ("Site", "right")] and len(c["arrows_turned"]) == 1 and not quiet(c, "moved", "arrows_turned"),
   "Visio: down is down, a shape in a group goes with it, and an arrowhead at the other end is an arrow turned round", c)
bad = D / "bad.drawio"
bad.write_text("not a drawing")
r = run(TMP / "older", "kit-diagram-diff", "revisions", one, bad)
ok(r[0] == 1 and "can't read bad.drawio" in r[2] and "Traceback" not in r[2], "a file that isn't a drawing is said plainly", r)
ok(run(TMP / "older", "kit-diagram-diff", "revisions", one)[0] == 1 and "Restyled" in run(TMP / "older", "kit-diagram-diff", one, drawio("st.drawio", BASE[0].replace("rounded=1;", "shape=cylinder3;"), *BASE[1:], *LINES))[1], "one drawing isn't a series, and two files alone are compared as before")

# ---------------------------------------------------------------- a decision to do nothing
print("a decision to wait")
k = kit("wait")
lib = TMP / "wait-lib"
(lib / "decisions").mkdir(parents=True)
(k / "memory/context").mkdir(parents=True)
(k / "memory/context/library.md").write_text(f"- **Library root:** `{lib}`\n")
led = lib / "decisions/revisit-ledger.json"


def wait(*a, today=None):
    e = env(k)
    if today:
        e.update(KIT_TODAY=today, KIT_NOW=today + "T09:00:00")
    r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-revisit"), *a], capture_output=True, text=True, env=e, timeout=90, stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


ADD = {"--owner": "Lead architect", "--while": "the vendor still patches version 9", "--until": "the audit report is out"}
for gone, says in (("--owner", "who answers for it"), ("--while", "has to stay true"), ("--until", "reopens it")):
    r = wait("wait", "add", "Moving off the old queue", *[x for o, v in ADD.items() if o != gone for x in (o, v)])
    ok(r[0] == 1 and says in r[2] and "Nothing was written down" in r[2] and not led.exists(), f"a wait with no {gone[2:]} isn't one, and it says what's missing", r)
r = wait("wait", "add", "Moving off the old queue", *[x for p in ADD.items() for x in p], "--while", "orders per day < 50000", "--why", "It costs more than it saves this year")
ok(r[0] == 0 and "W1" in r[1] and "wait gone W1" in r[1] and "wait happened W1" in r[1], "a wait is written down, and what Kit can't see for itself is said", r)
r = wait("wait")
ok(r[0] == 0 and "DUE" not in r[1] and "no measure recorded yet" in r[1] and wait("wait", "due")[0] == 0 and wait("brief")[1] == "", "while it all holds, it isn't due and the weekly review says nothing", r)
wait("measure", "orders per day", "52k")
r = wait("wait", "due")
ok(r[0] == 1 and "DUE, no longer holds: orders per day < 50000 (orders per day was 52,000" in r[1] and "it happened" not in r[1], "a measure that breaks a condition makes it due by itself", r)
r = wait("brief")
ok(r[0] == 0 and "Decisions to wait, to look at again [work]" in r[1] and "- [work] W1 Moving off the old queue (Lead architect)" in r[1], "and the weekly review lists it, as work", r)
r = wait("wait", "add", "Another", "--owner", "Lead", "--while", "orders per day < 50000", "--until", "2027-06-30")
ok(r[0] == 1 and "doesn't hold now" in r[2] and "W2" not in led.read_text(), "a condition that has already failed can't be the reason to wait", r)
r = wait("wait", "add", "Another", "--owner", "Lead", "--while", "the team is four people", "--until", "2026-12-01")
ok(r[0] == 1 and "already come" in r[2], "nor a date that has come what reopens it", r)
r = wait("wait", "again", "W1", "--until", "2027-03-01")
ok(r[0] == 1 and "doesn't hold now" in r[2], "waiting again on a condition that's still broken is refused", r)
r = wait("wait", "again", "W1", "--until", "2027-03-01", "--while", "the vendor still patches version 9")
ok(r[0] == 0 and "still waiting" in r[1] and wait("wait", "due")[0] == 0, "looked at again and still waiting: on what holds now, until a new date", r)
ok(wait("wait", "due", today="2027-02-28")[0] == 0 and wait("wait", "due", today="2027-03-01")[0] == 1, "a date reopens it on the day")
r = wait("wait", "gone", "W1", "--note", "End of support moved up")
ok(r[0] == 0 and "End of support moved up" in wait("wait")[1] and wait("wait", "due")[0] == 1 and wait("wait", "gone", "W1")[0] == 1, "a condition you mark as gone makes it due, once", r)
r = wait("wait", "add", "Second region", "--owner", "Platform lead", "--while", "one site meets the target", "--while", "the lease runs until 2027-01-31", "--until", "a second outage in a quarter")
ok(wait("wait", "gone", "W2")[0] == 1 and wait("wait", "gone", "W2", "9")[0] == 1, "with two conditions, it asks which", r)
r = wait("wait", "happened", "w2")
ok(r[0] == 0 and "DUE, it happened: a second outage in a quarter" in wait("wait", "due")[1], "an event you mark as happened makes it due", r)
ok("the lease runs until 2027-01-31 (31-Jan-2027 has passed)" in wait("wait", today="2027-02-01")[1], "a condition with a date in it lapses the day after")
ok(wait("wait", "end", "W2")[0] == 1 and wait("wait", "end", "W2", "--decided", "Build the second region")[0] == 0 and "W2" not in wait("wait")[1] and "Build the second region" in wait("wait", "--all")[1]
   and wait("wait", "happened", "W2")[0] == 1, "a wait ends only with what was decided, and stays in the record")
ok(not [x for x in json.loads(led.read_text())["waits"] if x["id"] == "W1" and x.get("ended")] and "DUE" in wait("wait", "due")[1], "Kit ends none of them itself")
bad = led.read_text()[:-30]
led.write_text(bad)
r = wait("wait", "add", "More", *[x for p in ADD.items() for x in p])
ok(r[0] != 0 and led.read_text() == bad and "Nothing was changed" in r[1] + r[2], "a damaged ledger stops it and is left as it is", r)

shutil.rmtree(TMP, ignore_errors=True)
print(f"1.9.12 ideas: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
