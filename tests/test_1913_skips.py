#!/usr/bin/env python3
"""The budget for what the tests skip (1.9.13): .github/scripts/skips.py, on made-up tests and logs, and this repository's own list."""
import importlib.util
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / ".github/scripts/skips.py"
if not TOOL.is_file():
    print("skip needs the repository: .github/scripts/skips.py isn't part of an install")
    sys.exit(0)
spec = importlib.util.spec_from_file_location("skips", str(TOOL))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)
fails = 0


def ok(cond, what, more=""):
    global fails
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f" {str(more)[-500:]}"))
    fails += not cond


WORD = "sk" + "ip"                      # so this file's own made-up lines aren't read as skips of its own
with tempfile.TemporaryDirectory(prefix="kit-skips-") as t:
    t = pathlib.Path(t)
    (t / "tests").mkdir()
    (t / "tests/test_a.py").write_text(f'print("{WORD} the sound: no player here")\nprint(f"{WORD} the store ({{why}})")\n', encoding="utf-8")
    (t / "tests/test_b.sh").write_text(f'echo "{WORD} the Mac part"\n', encoding="utf-8")
    found = S.in_tests(t)
A, B, C = ("test_a.py", f"{WORD} the sound: no player here"), ("test_a.py", f"{WORD} the store ("), ("test_b.sh", f"{WORD} the Mac part")
ok(set(found) == {A, B, C}, "each skip is found, in Python and in shell, up to what's filled in", found)
rows = [{"test": a, "says": b, "runs": ["a Mac"]} for a, b in (A, B, C)]
ok(S.problems(found, {"budget": 3, "skips": rows}) == [], "all listed and inside the budget: nothing said")
ok(any("doesn't list" in x for x in S.problems(found, {"budget": 3, "skips": rows[:2]})), "one that isn't listed fails")
ok(any("no longer prints" in x for x in S.problems({A: 1, B: 1}, {"budget": 3, "skips": rows})), "one listed and gone fails")
ok(any("budget is 2" in x for x in S.problems(found, {"budget": 2, "skips": rows})), "more than the budget fails")
ok(any("runs nowhere" in x for x in S.problems(found, {"budget": 3, "skips": rows[:2] + [dict(rows[2], runs=[])]})), "one that runs nowhere has to say why")
log = f"ok   test_a.py  1.2s\nok   test_b.sh  0.1s\n\nWhat was skipped:\nSKIPPED test_a.py: {WORD} the sound: no player here\n"
doc = {"budget": 3, "skips": json.loads(json.dumps(rows))}
ok(S.seen("1.2.3", [log], doc) == 2 and [x.get("last") for x in doc["skips"]] == [None, "1.2.3", "1.2.3"], "a release is recorded only beside what ran", doc)
doc = {"budget": 3, "skips": json.loads(json.dumps(rows))}
ok(S.seen("1.2.3", ["ok   test_a.py  1.2s\n"], doc) == 0, "a log that doesn't list its skips proves nothing", doc)
doc = {"budget": 1, "skips": [dict(rows[1], on="windows")]}
ok(S.seen("1.2.3", [log], doc) == 0, "a skip only Windows can come to isn't proved by another computer", doc)
# 1.10 (R49, R51): only a test that ran to its end and passed counts, and a skip is a line that says so first
three = lambda: {"budget": 3, "skips": json.loads(json.dumps(rows))}  # noqa: E731
none = "\nWhat was skipped: nothing\n"
ok(S.seen("1.2.3", [f"FAIL test_a.py  900.0s  ran out of time\nFAIL test_b.sh  0.1s{none}"], three()) == 0, "a test that failed or ran out of time proves nothing")
ok(S.seen("1.2.3", [f"ok   test_a.py  1.2s\nok   test_b.sh  0.1s{none}"], three()) == 3, "and one that passed and skipped nothing proves all of its own")
step = "##[group]Run python3 tests/test_a.py\nshell: bash\n##[endgroup]\nok   the sound\n"
ok(S.seen("1.2.3", [step], three()) == 0, "nor does a step whose log just stops")
ok(S.seen("1.2.3", [step + "##[error]Process completed with exit code 137.\n##[group]Run echo\n"], three()) == 0, "nor one that died")
ok(S.seen("1.2.3", [step + "##[group]Run echo\n"], three()) == 2, "a step that ended before the next began does")
ok(S.seen("1.2.3", [step.replace("ok   the sound", f"{WORD} needs the repository") + "Post job cleanup.\n"], three()) == 0, "a step that skipped the whole of itself proves nothing")
ok(S.seen("1.2.3", [f"ok   test_a.py  1.2s\n\nWhat was skipped:\nSKIPPED test_a.py (all of it): {WORD} needs the repository\n"], three()) == 0, "nor does a whole test skipped among the rest")
with tempfile.TemporaryDirectory(prefix="kit-skips-") as t:
    t = pathlib.Path(t)
    (t / "tests").mkdir()
    (t / "tests/test_a.py").write_text(f'print("ok   {WORD}ped: no zsh")\nok(True, "{WORD}ped jobs are listed")\n', encoding="utf-8")
    ok(S.in_tests(t) == {} and len(S.said_as_ok(t)) == 1, "a skip printed as a pass is a fault, and a check about skipping isn't", (S.in_tests(t), S.said_as_ok(t)))
spec = importlib.util.spec_from_file_location("run_tests", str(TOOL.with_name("run_tests.py")))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
ok(T.skips_in(f"ok   {WORD}ped jobs are listed\n{WORD} the sound: no player\n1 passed\n") == [("", f"{WORD} the sound: no player")], "run_tests.py lists a skip and not a check about one")
ok(T.skips_in(f"{WORD} needs the repository\n") == [(" (all of it)", f"{WORD} needs the repository")], "and says when it was the whole test")
got = S.said_as_ok() + S.problems(S.in_tests(), S.load())
ok(not got, "this repository's own skips are all listed, inside the budget", got)
sys.exit(1 if fails else 0)
