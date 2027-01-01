#!/usr/bin/env python3
"""The checks Kit makes on its own code and record (1.10.1): five sweeps for faults that go wrong quietly, three tables made from the code,
how often each reviewer was right, what a release would interrupt, and a plan held against the record and the changelog. Each sweep runs over this
code and has to come back clean; then one of each kind is planted in made-up code, and has to be caught. Then the faults the sweeps found, each fixed.
Invented records in throwaway Kits; every outside program is a fake; no network.

Run: python3 tests/test_1101_checks.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1101c-")).resolve()
for name in [n for n in os.environ if n.startswith("KIT_")] + ["XPC_SERVICE_NAME"]:
    os.environ.pop(name, None)
os.environ.update(KIT_DIR=str(TMP / "here"), HOME=str(TMP), USERPROFILE=str(TMP), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
(TMP / "here/.install/shared/morning").mkdir(parents=True)
(TMP / "here/.install/shared/morning/config").write_text('OWNER_NAME="Alex Vale"\n', encoding="utf-8")
fails = []
BROKEN = '{"rows": [{"a": 1}, {"b'


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


def kit(name):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\n')
    return k


def run(k, name, *a, **more):
    e = dict(os.environ, KIT_DIR=str(k), HOME=str(k.parent), USERPROFILE=str(k.parent), PYTHONPATH=str(REPO / "shared"), **more)
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=e, timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def load(rel):
    path = REPO / "shared" / rel
    ld = importlib.machinery.SourceFileLoader("c1101_" + path.name.replace("-", "_").replace(".", "_"), str(path))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


def heard(fn, *a):
    """(what it answered or how it stopped, what it printed, what it said on stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            got = fn(*a)
        except SystemExit as x:
            got = x
    return got, out.getvalue(), err.getvalue()


class Ended:
    """A program that ended badly and said nothing."""
    returncode, stdout, stderr, out, err = 3, "", "", "", ""


def sweeps():
    import kit_sweeps as ks
    code = [ks.Code(*f) for f in ks.files(REPO)]
    for kind in ks.KINDS:
        g = ks.look(REPO, kind, code)
        ok(g["looked"] > 20 and not g["faults"], f"{kind}: {g['looked']} looked at, and none is new", [f"{r['file']}:{r['line']} {r['where']}: {r['what']}" for r in g["faults"]])
        ok(not g["stale"], f"{kind}: every line of the list fits the code", g["stale"])
    listed = json.loads((REPO / "shared/data/sweeps.json").read_text(encoding="utf-8"))
    ok(all(e.startswith(("shared/", "platform/")) for k in ks.KINDS for g in listed.get(k, []) for e in g["in"]), "the shared list names shared code only")

    plant = {
        "status": ('import subprocess\ndef go():\n    subprocess.run(["make", "it"])\n', 'import subprocess\ndef go():\n    r = subprocess.run(["make", "it"])\n    return r.returncode == 0\n'),
        "clocks": ("import datetime as dt\ndef took(a, b):\n    return (b - a).total_seconds()\n", "import datetime as dt\nimport kit_attempts\ndef took(a, b):\n    return kit_attempts.apart(a, b) or (b - a).total_seconds()\n"),
        "empty": ('import json\ndef rows(p):\n    try:\n        return json.loads(p.read_text())\n    except ValueError:\n        return []\n',
                  'import json\ndef rows(p):\n    try:\n        return json.loads(p.read_text())\n    except ValueError as e:\n        raise SystemExit(f"{p} can\'t be read: {e}")\n'),
        "readers": ('import zipfile\ndef text(p):\n    with zipfile.ZipFile(p) as z:\n        return z.read("word/document.xml")\n', 'import kit_doctext\ndef text(p):\n    return kit_doctext.blocks(p)\n'),
        "limits": ('import urllib.request\ndef ask(u):\n    return urllib.request.urlopen(u).read()\n', 'import urllib.request\ndef ask(u):\n    return urllib.request.urlopen(u, timeout=9).read()\n'),
    }
    for kind, (bad, good) in plant.items():
        t = TMP / "plant" / kind
        put(t / "shared/kit_new.py", bad)
        g = ks.look(t, kind)
        ok([(r["file"], r["line"] > 1) for r in g["faults"]] == [("shared/kit_new.py", True)], f"{kind}: a planted one is caught, with its line", g)
        where = g["faults"][0]["where"]
        put(t / "shared/data/sweeps.json", {kind: [{"why": "it's meant to be so", "in": [f"shared/kit_new.py:{where}"]}]})
        g = ks.look(t, kind)
        ok(not g["faults"] and g["fine"] == {"it's meant to be so": 1}, f"{kind}: with its reason in the list it's fine", g)
        put(t / "shared/kit_new.py", good)
        g = ks.look(t, kind)
        ok(not g["faults"] and len(g["stale"]) == 1, f"{kind}: a right one is quiet, and its old line in the list is named", g)
        put(t / "shared/data/sweeps.json", {kind: []})
        ok(not ks.look(t, kind)["faults"], f"{kind}: and it's quiet with no list at all")
    t = TMP / "plant/two"
    put(t / "shared/kit_new.py", 'import os\ndef go():\n    os.system("a")\n    os.system("b")\n')
    put(t / "shared/data/sweeps.json", {"status": [{"why": "one is meant", "in": ["shared/kit_new.py:go"]}]})
    g = ks.look(t, "status")
    ok(len(g["faults"]) == 1 and "the list has 1" in g["faults"][0]["and"], "a second one in the same function isn't covered by the first one's reason", g)
    put(t / "shared/data/sweeps.json", {"status": [{"left": "known, and for later", "in": ["shared/kit_new.py:go x2"]}]})
    g = ks.look(t, "status")
    ok(len(g["left"]) == 2 and not g["faults"] and not g["fine"], "one that's known and left isn't counted as fine", g)
    put(t / "shared/data/sweeps.json", {"status": [{"why": " ", "in": ["shared/kit_new.py:go x2"]}]})
    try:
        ks.look(t, "status")
        ok(False, "a line with no reason is refused")
    except ValueError as e:
        ok("sweeps.json" in str(e), "a line with no reason is refused", e)
    k = kit("cmd")
    rc, out, err = run(k, "kit-commands", "sweep", "status", "--root", t)
    ok(rc == 1 and "sweeps.json" in err, "the command stops on a list it can't use, and says which", (rc, out, err))
    put(t / "shared/data/sweeps.json", {})
    rc, out, err = run(k, "kit-commands", "sweep", "status", "--root", t)
    ok(rc == 1 and out.count("NEW ") == 2 and "shared/kit_new.py:3 go" in out, "the command names each new one and exits 1", (rc, out, err))


def tables():
    import kit_codetables as ct
    import kit_sweeps as ks
    t = TMP / "tables"
    put(t / "shared/commands.json", {"areas": [], "commands": []})
    put(t / "shared/data/leaves.json", {"commands": {"kit-alpha": {"files": [["notes/alpha.json", ["replaced", "removed"]], ["notes/alpha.json.prev", ["removed"]]]}, "kit-beta": {"files": [["notes/beta.json", ["replaced"]]]}}})
    put(t / "shared/bin/kit-alpha", '#!/usr/bin/env python3\n"""kit-alpha: made up.\n\n  kit-alpha drop ID --yes\n"""\nimport subprocess\nimport kit_undo\nkit_undo.watch("kit-alpha")\nsubprocess.run(["kit-text", "hello"], timeout=5)\n')
    put(t / "shared/bin/kit-beta", '#!/usr/bin/env python3\n"""kit-beta: made up."""\nimport kit_halfway\nkit_halfway.begin("kit-beta", [])\n')
    put(t / "shared/bin/kit-gamma", '#!/usr/bin/env python3\n"""kit-gamma: only reads."""\nprint("git push is only a word here")\n')
    put(t / "bin/kit-delta", "#!/bin/zsh\n# kit-delta: made up\n/usr/bin/curl -s https://example.invalid\ngit_push() { :; }\n")
    put(t / "bin/kit-epsilon", '#!/bin/zsh\nraise "this must never run"\n: ${EXAMPLE_ALLOW_LIVE:-0} ${KIT_READ_ONLY:-}\n')
    put(t / "guards.d/private.json", {"never_try": {"kit-epsilon": "it's a trading tool", "kit-zeta": "it's a trading tool"}})
    g = {r["command"]: r for r in ct.guards(t)}
    ok(set(g) == {"kit-alpha", "kit-epsilon", "kit-zeta"}, "guards: the ones that can send or delete, and the trading tools; not one that only reads", sorted(g))
    ok(any("text" in c for c in g["kit-alpha"]["can"]) and any("deletes 1 kind" in c for c in g["kit-alpha"]["can"]), "guards: what it can do: a text, and the one record it removes (an old copy isn't a record)", g["kit-alpha"])
    ok(any("--yes" in s for s in g["kit-alpha"]["stops"]) and any("put back" in s for s in g["kit-alpha"]["stops"]), "guards: what stops it", g["kit-alpha"])
    s = " ".join(g["kit-epsilon"]["stops"])
    ok("EXAMPLE_ALLOW_LIVE has to be set" in s and "door" in s and "weren't read" in s, "guards: a trading tool is read as text, and what wasn't read is said", s)
    ok("isn't in this copy" in " ".join(g["kit-zeta"]["stops"]), "guards: one that isn't here is said to be", g["kit-zeta"])
    b = {r["command"]: r for r in ct.before(t)}
    ok(b["kit-beta"]["intent"] and not b["kit-alpha"]["intent"] and "kit-undo" in " ".join(b["kit-alpha"]["first"]), "before: one notes its steps, one only has copies of its files", b)
    ok("kit-epsilon" not in b, "before: no row for a trading tool, since nothing of it was run or followed")
    public = TMP / "public"
    for sub in ("shared/commands.json", "shared/data/leaves.json", "shared/bin/kit-alpha"):
        put(public / sub, (t / sub).read_text(encoding="utf-8"))
    ok({r["command"] for r in ct.guards(public)} == {"kit-alpha"}, "guards: a public copy's table has no private command in it")
    put(t / "shared/kit_net.py", 'import urllib.request\ndef ask(u):\n    for _ in range(3):\n        try:\n            return urllib.request.urlopen(u, timeout=7).read()\n        except OSError:\n            pass\n')
    c = [r for r in ks.calls(t) if r["file"] == "shared/kit_net.py"]
    ok([(r["asks"], r["limit"], r["again"], r["says"]) for r in c] == [("the web", "7 seconds", "yes", "no")], "calls: its limit, that it tries again, and that it never says it was too slow", c)
    ok(c[0]["twice"].startswith("nothing") and (c[0]["slow"], c[0]["failed"]) == ("", ""), "calls: a plain read repeats nothing, and no words for a failure is said as none", c)
    put(t / "shared/kit_net.py", "import subprocess, urllib.request\nimport base\n"
        "def put(u):\n    req = urllib.request.Request(u, data=b'x', method='PATCH')\n    try:\n        return op.open(req, timeout=5)\n    except OSError as e:\n        raise ValueError(f'the board gave no answer ({e})')\n"
        "def add(t):\n    cmd = ['kitcal', 'add', '--title', t]\n    r = base.run(cmd, timeout=9)\n    if r.returncode:\n        return f'the calendar said no: {r}'\n"
        "def other(t):\n    rc, out, err = base.run(['kitcal', 'move', t])\n    if rc != 0:\n        return f'it did not move: {err}'\n"
        "def wait(t):\n    waits = (0,) if t else (0, 60, 120)\n    for w in waits:\n        base.run(['kitcal', 'events'])\n"
        "def look():\n    return base.run(['kitcal', 'events'])\n"
        "def mine(f):\n    return base.run(['ls', f])\n")
    c = {r["where"]: r for r in ks.calls(t) if r["file"] == "shared/kit_net.py"}
    ok(set(c) == {"put", "add", "look", "other", "wait"}, "calls: one through an opener or a run() of Kit's own is found, and a local program isn't", sorted(c))
    ok(c["put"]["twice"] == c["add"]["twice"] == "" and c["look"]["twice"].startswith("nothing"), "calls: one that can change something and nobody has judged is left blank", c)
    ok(c["wait"]["again"] == "yes" and c["look"]["again"] == "no", "calls: waits kept under a name are tries too", c)
    ok(c["put"]["slow"] == "the board gave no answer ({})" and c["add"]["failed"] == "the calendar said no: {}" and c["other"]["failed"] == "it did not move: {}", "calls: the words each failure is told in", c)
    put(t / "shared/data/sweeps.json", json.dumps({"twice": [{"say": "the event twice", "in": ["shared/kit_net.py:add"]}, {"say": "a list twice", "asks": "a board", "in": ["shared/kit_net.py:mine"]}]}))
    ok({r["where"]: r["twice"] for r in ks.calls(t)}["add"] == "the event twice", "calls: the judgment in the list is the one given")
    every = ks.calls(REPO)
    ok(len(every) > 50 and not [r for r in every if not r["twice"]], "calls: each one that could change something says what asking twice would repeat", [(r["file"], r["line"]) for r in every if not r["twice"]])
    ok(not {r["command"]: r for r in ct.before(REPO)}["kit-commands"]["intent"], "before: the words this looks for aren't taken for a command's own")
    gone = set(ks.twice(REPO)) - {(r["file"], r["where"]) for r in every}
    ok(not gone, "calls: and no judgment is kept for a call that's gone", sorted(gone))
    real = {r["command"] for r in ct.guards(REPO)}
    ok({"kit-ppmx", "kit-release", "kit-publish"} <= real, "guards: this Kit's own table has the ones that publish", sorted(real))
    k = kit("tables")
    for form, want in (("calls", "calls to an outside system"), ("guards", "can send, delete, or touch money"), ("before", "write down what they're about to do")):
        rc, out, err = run(k, "kit-commands", "sweep", form, "--root", t)
        ok(rc == 0 and want in out and "nothing was run" in out, f"kit-commands sweep {form}", (rc, out, err))
    ok("must never run" not in out, "the trading tool's file was never started")


def reviews():
    k = kit("reviews")
    rc, out, err = run(k, "kit-commands", "reviews")
    ok(rc == 0 and "held" in out and "missed" in out, "reviews: what comes with Kit, and what it can't say", (rc, out, err))
    a = ("reviews", "add", "a made-up reviewer", "--kind", "dates", "--claimed", "8", "--held", "2", "--part", "1")
    rc, out, err = run(k, "kit-commands", *a)
    mine = k / ".install/state/code-reviews.json"
    ok(rc == 0 and "Would keep" in out and not mine.exists(), "reviews add: nothing is kept without --write", (rc, out, err))
    rc, out, err = run(k, "kit-commands", *a, "--write")
    ok(rc == 0 and len(json.loads(mine.read_text(encoding="utf-8"))["reviews"]) == 1, "reviews add --write keeps it", (rc, out, err))
    rc, out, err = run(k, "kit-commands", "reviews")
    ok("a made-up reviewer: 3 of 8 held, 38%. Only 8, so this says little" in out and "[yours]" in out, "reviews: a small count is said to be one", out)
    rc, out, err = run(k, "kit-commands", *a[:7], "--held", "4", "--write")
    got = json.loads(mine.read_text(encoding="utf-8"))["reviews"]
    ok(len(got) == 1 and got[0]["held"] == 4 and "in the place of" in out, "reviews add: the same reviewer and kind again takes the old line's place", (out, got))
    rc, out, err = run(k, "kit-commands", "reviews", "add", "x", "--kind", "dates", "--claimed", "2", "--held", "2", "--part", "1", "--write")
    ok(rc != 0 and "more than" in err, "reviews add: more right than claimed is refused", (rc, out, err))
    mine.write_text(BROKEN, encoding="utf-8")
    rc, out, err = run(k, "kit-commands", *a, "--write")
    ok(rc != 0 and mine.read_text(encoding="utf-8") == BROKEN, "reviews add: a damaged record stops it, and is kept as it was", (rc, out, err))


def morning(k, day, start="07:00:00", end="07:20:00", rc=0):
    d = dt.date.fromisoformat(day)
    at = lambda t: f"== {d:%a %b} {d.day:2d} {t} EST {d.year}"  # noqa: E731
    put(k / f".install/logs/{day}.log", f"{at(start)} start morning \n{at(end)} end morning rc={rc}\n== delivered\n")


def release():
    k = kit("release")
    rc, out, err = run(k, "kit-release", "interrupts")
    ok(rc == 0 and "aren't known" in out and "Nothing on record would start over" in out, "interrupts: with no record it says so", (rc, out, err))
    put(k / ".install/VERSION.json", {"version": "9.1.0", "installed": "2026-12-22T20:00:00", "history": [{"version": "9.0.0", "installed": "2026-12-10T20:00:00"}]})
    for d in ("2026-12-22", "2026-12-23", "2026-12-26", "2026-12-28"):        # the 22nd ran before the install that evening; the 26th is a Saturday
        morning(k, d)
    morning(k, "2026-12-29", rc=1)
    put(k / ".install/state/trials.json", {"trials": [{"id": "t1", "changes": {"BRIEF_AHEAD": "on"}, "from": "2026-12-27", "until": "2027-01-03"}, {"id": "t0", "changes": {"X": "on"}, "until": "2026-12-20", "done": "2026-12-20"}]})
    put(k / ".install/state/first-run.json", {"version": "9.1.0", "was": "9.0.0"})
    rc, out, err = run(k, "kit-release", "interrupts")
    ok("has had 2 ordinary days" in out and "last 2026-12-28" in out, "interrupts: two ordinary days: not the install's own day, a Saturday, or a morning that failed", out)
    ok("9.1.0: 3 so far" in out and "t1" in out and "t0" not in out and "isn't judged yet" in out, "interrupts: the mornings timed, the trial that's on, and the first run still to be judged", out)
    put(k / ".install/state/trials.json", BROKEN)
    rc, out, err = run(k, "kit-release", "interrupts")
    ok(rc == 0 and "list of trials: it can't be read" in out, "interrupts: a damaged list of trials is said, not taken for none", out)

    text = ("# A plan\n\n## In what order\n\nEach stage ends the same way: every test passes, it's installed on this computer, and it runs through one ordinary weekday before the next one starts.\n\n"
            "9.1.0: 2 items, 6 points\n\nSprint one is the lamps (3 points): all of them. Done when those steps take half the time and the brief says the same things.\n\n"
            "Sprint two is the bells (3 points).\n\n9.2.0: 1 item, 3 points\n\nThe rest (3 points). Done when the neighbours like it.\n\n"
            "## Every open item\n\n12. A lamp for the hall. One lamp. Medium. Was 7.\n\n12. A bell. Small. Was 8.\n\n14. A rug. Small.\n\n"
            "## Built in 8.9.0 to 9.1.0, and off this list\n\n| Was | What | Where it is |\n| --- | --- | --- |\n| 3 | Lamps counted | kit-lamps count |\n| 4 | A bell that rings twice | kit-bells twice |\n| 14 | The gate says who opened it | the gate itself |\n")
    p = put(TMP / "plan.md", text)
    rc, out, err = run(k, "kit-release", "stages", p)
    ok(rc == 0 and "9.1.0, Sprint one is the lamps: " in out and "9.2.0, The rest: not done" in out, "stages: each stage, under its release", (rc, out, err))
    ok("yes        it's installed on this computer" in out and "yes        it runs through one ordinary weekday" in out, "stages: installed, and through an ordinary weekday", out)
    ok("can't tell the neighbours like it (nothing here can check this" in out and 'It has no "Done when" of its own' in out, "stages: what no program can judge is said, and a stage with no end of its own", out)
    ok("can't tell those steps take half the time" in out and "3 of each are needed" in out, "stages: too few mornings to say it's faster", out)
    log = put(TMP / "log.md", "# Changelog\n\n## [9.1.0] - 2026-12-22\n\n### Added\n\n- **Lamps.** `kit-lamps count` counts them.\n- **Rugs.** `kit-rugs` is new.\n\n## [8.9.0] - 2026-12-01\n\n### Fixed\n\n- The gate says who opened it, and when.\n\n"
                          "## [8.8.0] - 2026-11-01\n\n### Added\n\n- `kit-old` is from before the table begins.\n")
    was = put(TMP / "earlier.md", "7. A lamp for the porch. One lamp. Medium.\n\n9. Something else. Small.\n")
    rc, out, err = run(k, "kit-release", "plan", p, "--changelog", log, "--earlier", was)
    ok(rc == 0 and "2 are in it, 1 can't be found" in out and "never names kit-bells" in out, "plan: a row the changelog doesn't have", (rc, out, err))
    ok("9.1.0: **Rugs.**" in out and "kit-old" not in out, "plan: what the changelog added with no row, in the releases the table covers", out)
    ok("Used for two open items: 12." in out and "Both open and built: 14." in out, "plan: a number used twice, and one both open and built", out)
    ok("was 8, which isn't on the earlier list" in out and "1 of 2 followed back" in out, "plan: each Was number followed back", out)
    rc, out, err = run(k, "kit-release", "plan", TMP / "none.md")
    ok(rc == 1 and "there's no file" in err, "plan: a file that isn't there", (rc, err))
    try:
        import docfixtures  # noqa: F401
        import kit_releaseplan as rp
        doc = TMP / "plan.docx"
        docfixtures.docx(doc, [("h1", "Built in 8.9.0 to 9.1.0"), ("table", [["Was", "What", "Where it is"], ["3", "Lamps counted", "kit-lamps count"]])])
        ok(rp.plan(rp.read(doc), "")["built"] == [{"was": [3], "what": "Lamps counted", "where": "kit-lamps count"}], "plan: a Word file's table reads the same", rp.plan(rp.read(doc), "")["built"])
    except (ImportError, TypeError, ValueError, AttributeError) as e:
        ok(False, "plan: a Word file's table reads the same", repr(e))


def dropped():
    """What the status sweep found (316): a program that failed, taken for one that didn't."""
    h = load("bin/kit-holds")
    d = TMP / "holds"
    f = put(d / "one.ics", "BEGIN:VCALENDAR\n")
    h.latest_dir = lambda: d
    os.environ["KIT_HOLDS_OPENER"] = "a-made-up-opener"
    h.subprocess = type("S", (), {"run": staticmethod(lambda *a, **k: Ended)})
    got, out, err = heard(h.cmd_open, type("A", (), {"which": "all"}))
    ok(got == 1 and "didn't open" in err and str(f) in err and "opened" not in out, "kit-holds open: one that didn't open isn't called opened", (got, out, err))
    h.subprocess = type("S", (), {"run": staticmethod(lambda *a, **k: type("R", (), {"returncode": 0}))})
    got, out, err = heard(h.cmd_open, type("A", (), {"which": "all"}))
    ok(got == 0 and "opened one.ics" in out and not err, "kit-holds open: one that did is", (got, out, err))
    os.environ.pop("KIT_HOLDS_OPENER")

    fake = type("S", (), {"run": staticmethod(lambda *a, **k: Ended), "TimeoutExpired": subprocess.TimeoutExpired, "SubprocessError": subprocess.SubprocessError, "PIPE": -1, "STDOUT": -2, "DEVNULL": -3})
    c = load("bin/kit-connect")
    c.subprocess = fake
    got, _o, _e = heard(c.mcp_list, "claude")
    ok(got[0] is None and "failed" in got[2], "kit-connect: a list that failed isn't a list with nothing on it", got)
    o = load("bin/kit-offline")
    o.subprocess = type("S", (), {"run": staticmethod(lambda *a, **k: type("R", (), {"returncode": 1, "stdout": b"", "stderr": b""})), "SubprocessError": subprocess.SubprocessError})
    o.shutil = type("W", (), {"which": staticmethod(lambda x: x)})
    got, _o, _e = heard(o.links_in, put(TMP / "a.pdf", "not a pdf"))
    ok(got is None, "kit-offline: a PDF that couldn't be read isn't one with no links", got)
    dash = load("dashboard.py")
    dash.subprocess = fake
    got, _o, _e = heard(dash.health)
    ok(got and got[0][0] == "fail" and "no answer" in got[0][2], "dashboard: a health check that said nothing shows as failed, not as a clean one", got)

    g = load("bin/kit-grammar")
    g.subprocess, g.shutil = fake, type("W", (), {"which": staticmethod(lambda x: x)})
    try:
        heard(g.extract, "a.pdf")
        ok(False, "kit-grammar: a PDF that couldn't be read is an error, not a clean page")
    except ValueError as e:
        ok("couldn't read" in str(e), "kit-grammar: a PDF that couldn't be read is an error, not a clean page", e)
    k = kit("update")
    os.environ["KIT_DIR"] = str(k)
    u = load("bin/kit-update")
    u.KIT, u.subprocess = k, fake
    put(k / "KIT.md.new", "new\n")
    _got, out, _e = heard(u.show_kit_md)
    ok("couldn't compare" in out and "no difference" not in out, "kit-update: a comparison git couldn't make isn't no difference", out)
    os.environ["KIT_DIR"] = str(TMP / "here")
    w = load("bin/kit-wrap")
    program = put(TMP / "calendar.py", "import sys\nsys.exit(3)\n")
    w.setting = lambda key, *a: f'"{sys.executable}" "{program}"' if key == "WRAP_CALENDAR_CMD" else ""
    day = dt.date(2026, 12, 30)
    got, _o, _e = heard(w.events_for, day, day, type("A", (), {"no_calendar": False, "calendar_json": None}))
    ok(got == (None, "the calendar command failed"), "kit-wrap: a calendar that failed isn't a day with nothing on it", got)
    if os.name != "nt":
        import kit_schedule
        job = {"name": "Made-up run", "id": "example.made-up", "path": str(put(TMP / "jobs/example.plist", "the old time\n"))}
        had = kit_schedule.subprocess, kit_schedule.change, kit_schedule.time.sleep
        kit_schedule.subprocess, kit_schedule.change, kit_schedule.time.sleep = fake, (lambda *a: "the new time\n"), (lambda s: None)
        try:
            heard(kit_schedule.save, job, "a", "b", TMP / "jobs/state")
            said = ""
        except ValueError as e:
            said = str(e)
        kit_schedule.subprocess, kit_schedule.change, kit_schedule.time.sleep = had
        ok("isn't loaded" in said and pathlib.Path(job["path"]).read_text(encoding="utf-8") == "the old time\n", "kit_schedule: a job that took neither time is said not to be loaded", said)


def damaged():
    """What the empty sweep found (319): a file that can't be read, answered as one with nothing in it."""
    k = kit("damaged")
    os.environ["KIT_DIR"] = str(k)
    import kit_places
    import kit_profiles
    import kit_privacy
    import kit_coveredmore
    import kit_sameperson
    for rel, what, fn in ((kit_places.STATE, "the addresses you allowed", lambda: kit_places.allowed(k)),
                          ("memory/context/retention.json", "the rules for what's disposed of", lambda: kit_privacy._rules(k)),
                          ("author/books.json", "your books", lambda: kit_coveredmore.books(k)),
                          ("feedback/skills.json", "who knows what", lambda: kit_sameperson.holders(k))):
        _got, _o, err = heard(fn)
        ok(not err, f"{what}: with no file there's nothing to say", err)
        f = put(k / rel, BROKEN)
        _got, _o, err = heard(fn)
        ok("couldn't read" in err and f.read_text(encoding="utf-8") == BROKEN, f"{what}: a damaged file is said, and left as it is", err)
    f = put(k / kit_profiles.STATE, BROKEN)
    d, _o, err = heard(kit_profiles.load, k)
    heard(kit_profiles._save, k, d)
    ok("couldn't read" in err and [p for p in f.parent.iterdir() if p != f and p.is_file() and p.read_text(encoding="utf-8") == BROKEN], "settings profiles: a damaged list is said, and kept beside the new one", (err, list(f.parent.iterdir())))

    q = load("bin/kit-queue")
    q.IGNORE = put(k / ".install/state/made-up-ignored.json", '["a|b", ')
    got, _o, err = heard(q.ignored)
    ok(got == set() and "couldn't read" in err, "kit-queue: a damaged list of pairs that aren't duplicates is said", (got, err))

    pl = load("bin/kit-plugin")
    f = put(TMP / "market" / pl.BUILDS, BROKEN)
    got, _o, _e = heard(pl.build, type("A", (), {"name": "made-up", "marketplace": str(TMP / "market")}))
    ok(isinstance(got, SystemExit) and "can't be read" in str(got) and f.read_text(encoding="utf-8") == BROKEN, "kit-plugin: a damaged list of builds stops it before anything is built", got)

    # a proposal already made, in a list that can't be read: proposed again, it would be made twice
    os.environ["KIT_DIR"] = str(kit("ppmx"))
    x = load("bin/kit-ppmx")
    x.WORK_DIR = TMP / "ppmx/proposals"
    f = put(x.WORK_DIR / "actions-notes.json", BROKEN)
    x.ready = lambda env: (type("S", (), {})(), "a made-up token")
    x.Client = lambda s: None
    x.Context = lambda *a, **k: None
    x.tables_for = x.my_names = lambda *a: []
    x.project_map = lambda: {}
    x.audit_logger = lambda s: lambda row: None
    x.actions_mod = type("M", (), {"parse": staticmethod(lambda text: [{"what": "call"}]), "propose": staticmethod(lambda *a, **k: [])})
    got, _o, err = heard(x.cmd_actions, {}, [str(put(TMP / "notes.md", "- [action] call\n"))])
    ok(isinstance(got, SystemExit) and f.read_text(encoding="utf-8") == BROKEN, "kit-ppmx actions: a damaged list of what was proposed stops it, and is kept", (got, err))
    os.environ["KIT_DIR"] = str(TMP / "here")


def clocks():
    """What the clocks sweep found (317): how long something took, across the hour that comes twice."""
    text = (REPO / "shared/bin/kit-backup").read_text(encoding="utf-8")
    part = text[text.index("def run_rehearsal"):]
    ok("started = time.monotonic()" in part[:6000], "kit-backup: a rehearsal is timed by a clock that never goes back")
    import kit_onelog
    k = kit("night")
    zones = ("PDT", "PST")
    put(k / ".install/logs/2026-11-01.log", f"== Sun Nov  1 01:50:00 {zones[0]} 2026 start evening \n== Sun Nov  1 01:10:00 {zones[1]} 2026 end evening rc=0\n")
    day = dt.date(2026, 11, 1)
    got = [r["what"] for r in kit_onelog.rows(k, day, day)[0] if r["kind"] == "ran"]
    ok(got and "20 minutes" in got[0], "the one log: twenty minutes across the change is twenty, not one", got)


for part in (sweeps, tables, reviews, release, dropped, damaged, clocks):
    part()
print(f"{len(fails)} failed" if fails else "all passed")
sys.exit(1 if fails else 0)
