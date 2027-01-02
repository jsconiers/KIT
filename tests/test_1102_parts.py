#!/usr/bin/env python3
"""Two splits (1.10.2). Item 306: what a text's words ask for is read apart from doing it (kit_textwords), so it's tried here with no Kit at all. Item 309:
the checks apart from their reports (kit_releasecheck.Copy, kit_auditchecks): each planned check ends passed, failed or not run, with why, and one that
stopped, was skipped, or gave no answer never reads as passed. And two faults in kit-audit: a log folder written another way, and a report asked for in a
file that can't be written. Made-up records in throwaway folders; GitHub and the other Pythons are stand-ins.
Run: python3 tests/test_1102_parts.py"""
import argparse
import contextlib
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
import types

SHARED = pathlib.Path(__file__).resolve().parent.parent / "shared"
sys.path.insert(0, str(SHARED))
HOLD = tempfile.TemporaryDirectory(prefix="kit-1102p-")
TMP = pathlib.Path(HOLD.name).resolve()
os.environ.update(HOME=str(TMP), USERPROFILE=str(TMP), KIT_DIR=str(TMP / "no-kit"), PYTHONUTF8="1", EMAIL="tests@example.com", GIT_CONFIG_GLOBAL=os.devnull,
                  GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t")
os.environ.pop("XPC_SERVICE_NAME", None)
n = [0, 0]


def ok(cond, what, detail=""):
    n[not cond] += 1
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or detail == "" else f": {str(detail)[-900:]}"))


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_") + "_1102p", str(SHARED / "bin" / name))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def put(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


# ------------------------------------------------------------------ 306: the words, with no Kit
def words():
    import kit_textwords as w
    src = (SHARED / "kit_textwords.py").read_text(encoding="utf-8")
    ok({x for line in src.splitlines() if line.startswith(("import ", "from ")) for x in line.split()[1:2]} == {"datetime", "re"}, "reading needs nothing of Kit's")
    W = str.split
    for got, want, what in (
        (w.done(W("3")), 3, "a to-do by its number"), (w.done(W("three")), None, "a word isn't a number"), (w.done([]), None, "nor is nothing"),
        (w.done(W("-1")), None, "nor one below nothing"), (w.done(W("0")), 0, "nought is read, and the list says there's none"),
        (w.todo(W("me to call the bank")), {"words": W("call the bank"), "force": False}, "'me to' is how it's said"),
        (w.todo(W("force pay rent")), {"words": W("pay rent"), "force": True}, "force"), (w.todo([]), None, "no words"),
        (w.todo(W("comprar café")), {"words": W("comprar café"), "force": False}, "letters that aren't English stay as they are"),
        (w.date(W("Blake 11-14 birthday card")), {"name": "Blake", "on": "11-14", "what": "birthday", "action": "card", "work": False}, "a date"),
        (w.date(W("add Sam Rivera 2021-03-01 work anniversary note")), {"name": "Sam Rivera", "on": "2021-03-01", "what": "work anniversary", "action": "note", "work": True}, "a work date"),
        (w.date(W("11-14 birthday")), None, "a date with no name"), (w.date(W("Blake soon")), None, "a name with no date"),
        (w.touch(W("add Sam every 14 days")), {"do": "add", "words": W("Sam days"), "every": "14"}, "who to keep up with, and how often"),
        (w.touch(W("later Sam")), {"do": "snooze", "words": ["Sam"]}, "later"), (w.touch([]), {"do": "list"}, "the list"),
        (w.find(W("more")), {"more": True}, "the next page"), (w.find(W("grace in Sermons")), {"more": False, "query": ["grace", "--in", "sermons"]}, "a collection"),
        (w.find(W("in sermons")), {"more": False, "query": ["in sermons"]}, "too few words to name one"), (w.sermons(W("on grace")), "grace", "a subject"),
        (w.sermons(W("about")), None, "no subject"), (w.approve(W("AB12")), None, "a code with nothing to approve"), (w.days(W("x"), "14"), "14", "the usual days")):
        ok(got == want, f"words: {what}", got)
    cals = {"home": "Home", "work": "Work"}
    day = {"title": " Lunch \n out", "date": "2027-03-04", "start": "12:00", "calendar": "WORK"}
    ev, why = w.event(day, cals)
    ok(ev and not why and (ev["title"], ev["start"], ev["end"], ev["cal"]) == ("Lunch out", "12:00", "13:00", "Work"), "an event, an hour long when no end is given", ev)
    ok(w.event(dict(day, calendar="Private"), cals)[0]["cal"] == "Home", "a calendar texts may not change is never the one proposed")
    ok(w.event(dict(day, end="11:00"), cals) == (None, "backwards") and w.event(dict(day, date="soon"), cals) == (None, "unclear") and w.event({}, cals) == (None, "unclear"), "one that can't be proposed says why")
    ours = [{"id": "a"}]
    ok(w.move({"id": "a", "date": "2027-03-04", "start": "9:05"}, ours) == ({"id": "a"}, "09:05", None) and w.move({"id": "b", "date": "2027-03-04", "start": "9:05"}, ours) is None, "only an event that was offered can be moved")
    d = w.draft({"to": ["a@example.com", "not one", 5, "b@example.com", "c@example.com", "d@example.com"], "subject": "x" * 200, "body": None})
    ok(d["to"] == ["a@example.com", "b@example.com", "c@example.com"] and len(d["subject"]) == 140 and d["body"] == "", "a draft: whole addresses, three at most", d)


# ------------------------------------------------------------------ 309: kit-release check
GOOD = {".github/scripts/checks.py": "print('fine')\n", ".github/scripts/run_tests.py": "print('ok   test_a.py')\n", "shared/ppmx/a.py": "X = 1\n", "shared/x.py": "Y = 1\n", "VERSION": "1.0.0\n"}


def repo(name, files):
    d = TMP / name
    for f, text in files.items():
        put(d / f, text)
    for c in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
        r = subprocess.run(["git", "-C", str(d), *c], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    return d


def release():
    import kit_releasecheck as rc
    said = []

    def rows(d, *only):
        got = rc.run(d, only=only, say=said.append)
        return got, {w: (s, why) for w, s, why in got["rows"]}
    good = repo("good", GOOD)
    got, r = rows(good, "files", "checks", "standalone", "tests")
    ok(got["ok"] and {s for s, _w in r.values()} == {"ok"} and r["tests"][1].startswith("1 files in"), "release: what passes, passes", r)
    ok(said == [rc.line(*x) for x in got["rows"]] and set(r) == {"files", "checks", "standalone", "tests"}, "each planned check has its line, and the line only says what the check ended with", said)
    got, r = rows(repo("nothing-ran", dict(GOOD, **{".github/scripts/run_tests.py": "print('no tests here')\n"})), "tests")
    ok(r["tests"][0] == "FAILED" and not got["ok"], "a round that ran no test file isn't a pass", r)
    bare = {k: v for k, v in GOOD.items() if "ppmx" not in k}
    got, r = rows(repo("no-server", dict(bare, **{"shared/ppmx/README.md": "x\n"})), "standalone")
    ok(r["standalone"][0] == "not tried", "nor is a server with no modules in it", r)
    real = rc.ruff
    rc.ruff = lambda _clone: 1 / 0
    try:
        got, r = rows(good, "lint", "standalone")
    finally:
        rc.ruff = real
    ok(r["lint"][0] == "FAILED" and "ZeroDivisionError" in r["lint"][1] and r["standalone"][0] == "ok" and not got["ok"], "a check that stops is FAILED, with why, and the ones after it still run", r)
    ok(rc.ended("x", lambda: []) == [("x", "FAILED", "it gave no answer")], "a check with no answer is never left out")
    bad = types.SimpleNamespace(returncode=128, stdout="", stderr="fatal: made up")
    ok(rc.Copy.files(types.SimpleNamespace(git=lambda *a: bad))[0][1] == "FAILED", "when git can't say what isn't committed, that isn't 'nothing'")
    ways = "import sys\nif sys.argv[1:] == ['--list']:\n    print('installed         py\\nno-network        py')\n    sys.exit(0)\nprint('installed         passed    3 passed')\n"
    got, r = rows(repo("ways", dict(GOOD, **{".github/scripts/ways.py": ways})), "ways")
    ok(r.get("installed", "-")[0] == "ok" and r.get("no-network", "-")[0] == "FAILED" and not got["ok"], "a way that was asked for and never answered is named", r)
    one = {"commit": "a" * 40, "ok": True, "whole": False}
    ok(rc.verdict(dict(one, rows=[("ways", "not tried", "x")]))[1] == 1 and "passes" not in rc.verdict(dict(one, rows=[("ways", "not tried", "x")]))[0], "when nothing could be tried, the release hasn't passed")
    ok(rc.verdict(dict(one, rows=[("files", "ok", ""), ("ways", "not tried", "x")])) == ("kit-release: aaaaaaa passes; not tried here: ways.", 0), "and one that could be is said as before")

    kr = load("kit-release")
    dest, need = {"repo": "example/kit"}, ["the checks"]
    api = types.SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"total_count": 1, "check_runs": [{"name": "other", "status": "completed", "conclusion": "success"}]}))
    kr.subprocess = types.SimpleNamespace(run=lambda *a, **k: api)
    kr.jobs_needed = lambda *_a: need[0]
    for found, want in ((None, "unread"), ([], "incomplete"), ([{"name": "the checks", "status": "completed", "conclusion": "success"}], "passed")):
        kr.jobs_rows = lambda *_a, found=found: found
        ok(kr.check_state("gh", dest, "a" * 40, TMP)[0] == want, f"GitHub's list of runs: {'no answer' if found is None else len(found)} is {want}")
    need[0], kr.jobs_rows = "", lambda *_a: None
    ok(kr.check_state("gh", dest, "a" * 40, TMP)[0] == "passed", "and a commit with no workflow of its own goes by its checks, as before")


# ------------------------------------------------------------------ 309: kit-audit
NOW = dt.datetime(2026, 11, 5, 15, 0, tzinfo=dt.timezone.utc)


def call(i, **more):
    return dict({"time": (NOW - dt.timedelta(hours=3, minutes=i)).isoformat(), "event": "pre", "decision": "allow", "agent": "gateway", "session": "s1", "tool": "mcp__tickets__get_ticket", "tool_use_id": f"t{i}"}, **more)


def audit_kit(name, rows):
    kit = TMP / name
    put(kit / "memory/context/connector-guard.json", json.dumps({"allowed_servers": ["tickets"]}))
    put(kit / "agents/gateway.md", "---\nname: gateway\ntools: Read\n---\n")
    put(kit / "audit/connectors-2026-11.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
    return kit


def audit():
    ka = load("kit-audit")

    def run(kit, *more):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ka.main([*(more or ("--daily",)), "--kit-dir", str(kit), "--now", NOW.isoformat()])
        f = kit / "briefs/audit-status.json"
        st = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        return code, out.getvalue(), err.getvalue(), st, {c["check"]: c for c in st.get("checks", [])}
    kit = audit_kit("plain", [call(1), call(1, event="post", result_bytes=10)])
    _c, text, _e, st, ends = run(kit)
    ok(len(ends) == 19 and {c["state"] for c in ends.values()} <= {"passed", "failed", "not run"} and all(c["why"] for c in ends.values() if c["state"] != "passed"),
       "audit: each planned check ends passed, failed or not run, with why", ends)
    ok(ends["who called"]["state"] == "passed" and ends["searches that ignored their filter"]["state"] == "not run" and "checks" not in text, "a check with nothing to look at wasn't run", ends)
    # a write went through, and another record is of no tool at all: the second stopped the whole audit, and the first was never said
    kit = audit_kit("stops", [call(1, tool="mcp__tickets__delete_record"), call(1, event="post", result_bytes="many", tool="mcp__tickets__delete_record")])
    code, text, _e, st, ends = run(kit)
    ok(code == 0 and "CRITICAL: Write-like calls were allowed" in text and st["severity_counts"]["critical"] == 1, "one check that stops doesn't hide what the others found", text)
    ok(ends["large results"]["state"] == "not run" and "ValueError" in ends["large results"]["why"] and "A check couldn't finish. Large results" in text, "it's named, with why", (ends, text))
    ok("last_daily" not in st["state"] and "log_sizes" not in st["state"], "and the next run looks at this time again", st["state"])
    kit = audit_kit("lost", [call(1), call(1, event="post", result_bytes=10)])
    for body in ('{"state": {"log_si', "[]", '{"state": [1]}'):
        put(kit / "briefs/audit-status.json", body)
        _c, text, _e, st, ends = run(kit)
        ok(ends["the last run's record"]["state"] == "not run" and "WARNING: The last run's record can't be read" in text, f"a damaged record of the last run is said ({body})", text)
    ok(run(kit)[4]["the last run's record"]["state"] == "passed", "and the one after has it to go by")
    (kit / "agents/odd.md").mkdir()
    _c, text, _e, st, ends = run(kit)
    ok(ends["the agents' setup"]["state"] == "not run" and "Agent files that can't be read. odd.md" in text, "an agent that can't be read isn't one with nothing wrong", text)
    # the guard monitor's way in: a check that stops is its to say
    a = ka.Audit(argparse.Namespace(kit_dir=str(TMP / "stops"), out_dir=None, now=NOW.isoformat(), log_dir=None))
    a.load_setup()
    a.read_logs()
    try:
        a.check_window(NOW - dt.timedelta(days=2), NOW)
        ok(False, "check_window on its own lets a stop through")
    except ValueError:
        ok(True, "check_window on its own lets a stop through")

    # "Direct callers:" and then a paragraph took longer than anyone would wait
    kit = audit_kit("slow", [])
    put(kit / "memory/context/connectors.md", "**Direct callers:** the gateway and the intake triager, who ask it for a ticket when they need one\n\nThen more.\n")
    code = subprocess.run([sys.executable, str(SHARED / "bin/kit-audit"), "--daily", "--kit-dir", str(kit)], capture_output=True, text=True, timeout=30).returncode
    ok(code == 0, "the setup is read at once, however its callers are followed")

    # 96.3: the log folder kept with a slash or a dot more than it's written with now, and a log in it gone
    for odd in ("{0}/./connectors-2026-10.jsonl", "{1}/plain/../gone/audit/connectors-2026-10.jsonl"):
        kit = audit_kit("gone", [call(1)])
        put(kit / "briefs/audit-status.json", json.dumps({"state": {"log_sizes": {odd.format(kit / "audit", TMP): 500}}}))
        text = run(kit)[1]
        ok("CRITICAL: An audit log has disappeared" in text, f"a log that's gone is missed, however its folder was written ({odd[:9]}...)", text)
    put(kit / "briefs/audit-status.json", json.dumps({"state": {"log_sizes": {str(TMP / "elsewhere/connectors-2026-10.jsonl"): 500}}}))
    ok("disappeared" not in run(kit)[1], "and one in a folder that isn't the log's any more isn't")

    # 97.3: privileges --out
    plain = run(kit, "privileges")
    code, text, err, _s, _n = run(kit, "privileges", "--out", str(TMP / "no-such-folder" / "x.json"))
    ok(code == 1 and "couldn't write" in err and text == plain[1] and text, "a report that couldn't be written where you asked is still printed, and the exit is 1", (code, err))
    code, text, err, _s, _n = run(kit, "privileges", "--out", str(TMP / "x.json"))
    ok(code == 0 and not err and (TMP / "x.json").is_file(), "and one that could is 0")


for part in (words, release, audit):
    part()
print(f"\n1.10.2 parts tests: {n[0]} passed, {n[1]} failed")
HOLD.cleanup()
sys.exit(bool(n[1]))
