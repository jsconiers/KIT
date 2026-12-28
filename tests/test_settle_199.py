#!/usr/bin/env python3
"""Kit 1.9.9, the second half of settling 1.9.8: mistakes put on purpose into what a release changed (and the part of its notes that
says which no test noticed), the table of what Kit does without each optional program, your allow list beside what each command was
seen to do, the reading forms that took a new command to make, a week of mornings timed, and a record that moves only on your yes.
Throwaway Kits, a made-up clone, made-up logs. The parts that need the repository's own tools say so and pass in an install.

Run: python3 tests/test_settle_199.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kitbase  # noqa: E402
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401

SCRIPTS = REPO / ".github" / "scripts"
GIT = shutil.which("git")

# ---------- 13: mistakes on purpose, in what a release changed ----------
print("mistakes on purpose: only where the release wrote, and the part for its notes")
if not (SCRIPTS / "mutate.py").is_file() or not GIT:
    print("skip  needs the repository and git: .github/scripts/mutate.py isn't part of an install")
else:
    R = tmp / "clone"
    ENV = dict(os.environ, GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="kit-test", GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="kit-test", PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_NOSYSTEM="1",
               HOME=str(tmp / "clone-home"), PYTHONUTF8="1")
    ENV.pop("KIT_DIR", None)

    def sh(*a, cwd=R, timeout=600):
        return subprocess.run(list(a), cwd=str(cwd), capture_output=True, encoding="utf-8", errors="replace", env=ENV, timeout=timeout, stdin=subprocess.DEVNULL)

    for d in (".github/scripts", "shared/bin", "tests", "platform/mac", "platform/windows", "kit", "docs", "clone-home"):
        (R / d if d != "clone-home" else tmp / d).mkdir(parents=True)
    put(R / "kit/KIT.md", "# Kit\n")
    put(R / "platform/mac/install.sh", "#!/bin/bash\n")
    put(R / "platform/windows/install.ps1", "# install\n")
    shutil.copy2(SCRIPTS / "mutate.py", R / ".github/scripts/mutate.py")
    kitbase.command(R, "kit-release")                    # with everything it loads, before the tag: none of it is what "the release" changed
    put(R / "shared/small.py", "def big(n):\n    return n > 10\n")
    put(R / "tests/test_small.py", 'import pathlib\nimport sys\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "shared"))\nimport small\n'
                                   'assert small.big(11) and not small.big(10)\nif hasattr(small, "tiny"):\n    assert small.tiny(0) and not small.tiny(1)\nprint("small: passed")\n')
    put(R / "VERSION", "0.1.0\n")
    put(R / ".gitignore", "dist/\n__pycache__/\n")
    put(R / "CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n### Added\n- A way to tell the tiny from the rest.\n\n## [0.1.0] - 2026-11-03\n\n### Added\n- The first one.\n")
    sh(GIT, "init", "-q", "-b", "main")
    sh(GIT, "add", "-A")
    sh(GIT, "commit", "-q", "-m", "first")
    sh(GIT, "tag", "v0.1.0")
    # the release: a line a test checks, a line nothing checks, and a new file no test names
    put(R / "shared/small.py", "def big(n):\n    return n > 10\n\n\ndef tiny(n):\n    return n < 1\n\n\ndef unchecked(n):\n    return n == 3\n")
    put(R / "shared/other.py", "def both(a, b):\n    return a and b\n")
    r = sh(sys.executable, ".github/scripts/mutate.py", "--since", "v0.1.0", "--list")
    check(r.returncode == 0 and "shared/small.py: 4 of 4 places" in r.stdout and "return n > 10" not in r.stdout and "line 6:" in r.stdout and "line 10:" in r.stdout
          and "shared/other.py: 1 of 1 places; tests: NONE NAME IT" in r.stdout and "kit-release" not in r.stdout,
          "--since lists only the lines the release wrote: not the line that was there before, and not a file it didn't touch", r.stdout + r.stderr)
    sys.path.insert(0, str(SCRIPTS))
    import mutate  # noqa: E402
    laid = [s[4] for s in mutate.sites("import json\nimport sys\nsys.path.insert(0, 'shared')\n\n\ndef save(d, n):\n    if n > 3:\n        return json.dumps(d, indent=1)\n"
                                       "    return json.dumps(d, indent=2, sort_keys=True) + str(7)\n")]
    check(laid == ["> became >=", "3 became 4", "True became False", "7 became 8"],
          "how a saved file is laid out is no place for a mistake, nor where in Python's list a folder goes: indent=1 and sys.path.insert(0, ...) are left alone, the rest isn't", laid)
    r = sh(sys.executable, ".github/scripts/mutate.py", "--since", "v0.1.0", "--json", str(tmp / "m.json"), "--notes", str(tmp / "m.md"))
    doc = json.loads((tmp / "m.json").read_text()) if (tmp / "m.json").exists() else {}
    rows = {f["file"]: f for f in doc.get("files", [])}
    small = rows.get("shared/small.py", {})
    check(r.returncode == 0 and doc.get("since") == "v0.1.0" and doc.get("clean") is False and small.get("tried") == 4 and small.get("noticed") == 2
          and sorted((m["line"], m["what"]) for m in small.get("missed", [])) == [(10, "3 became 4"), (10, "== became !=")],
          "the two mistakes in the line a test checks are noticed, and the two in the line nothing checks aren't", (r.stdout[-900:], r.stderr[-300:]))
    check(rows.get("shared/other.py", {}).get("tried") == 0 and [m["green"] for m in rows.get("shared/other.py", {}).get("missed", [])] == [[]], "a new file no test names is listed as that, with nothing run", rows.get("shared/other.py"))
    notes = (tmp / "m.md").read_text() if (tmp / "m.md").exists() else ""
    check(notes.startswith("### Mistakes on purpose\n\n5 small mistakes planned for the lines changed since v0.1.0, one at a time: 2 a test noticed; 2 ran against a test that stayed green; "
                           "1 had no test to run against.") and "No test noticed these 2:" in notes and doc.get("endings", {}).get("adds_up") is True and doc["endings"]["planned"] == 5
          and "- `shared/small.py` line 10: == became != (`return n == 3`)" in notes and "tried against nothing" in notes and "- `shared/other.py` line 2: and became or" in notes.split("tried against nothing")[1],
          "the part for the notes counts them and names each one no test noticed", notes)
    check((R / "shared/small.py").read_text().count("n == 3") == 1 and "n < 1" in (R / "shared/small.py").read_text() and sh(GIT, "status", "--porcelain").stdout.count("\n") == 2,
          "the clone itself is as it was: the mistakes went into a copy", sh(GIT, "status", "--porcelain").stdout)
    r = sh(sys.executable, ".github/scripts/mutate.py", "--since", "v0.1.0", "--minutes", "0.000001", "--json", str(tmp / "m2.json"))
    doc2 = json.loads((tmp / "m2.json").read_text()) if (tmp / "m2.json").exists() else {}
    check(r.returncode == 0 and "minutes are up: " in r.stdout and "of the 5 mistakes weren't tried" in r.stdout and doc2.get("untried", 0) >= 3 and doc2.get("tried", 9) <= 1 and doc2.get("minutes") == 0.000001,
          "when the minutes are up it stops, and says how many it didn't get to", r.stdout[-500:] + r.stderr[-300:])
    # of the tests that name a file, the ones the release itself added go first (by name alone its own came last, and were left out of the six);
    # not the ones it only changed: 1.9.9 changed the two slowest tests Kit has, and for a while every mistake waited on both
    put(R / "tests/test_zz_new.py", "# small\nprint('passed')\n")
    put(R / "tests/test_small.py", (R / "tests/test_small.py").read_text() + "# touched\n")
    put(R / "tests/test_aa_old.sh", "# small\necho passed\n")
    was_root, mutate.ROOT = mutate.ROOT, R
    try:
        fresh = mutate.new_tests("v0.1.0")
        order = mutate.tests_for(R / "shared/small.py", (), None, 2, fresh)
        plain = mutate.tests_for(R / "shared/small.py", (), None, 2)
    finally:
        mutate.ROOT = was_root
    check(fresh == {"test_zz_new.py", "test_aa_old.sh"} and order == ["test_aa_old.sh", "test_zz_new.py"] and plain == ["test_aa_old.sh", "test_small.py"],
          "the tests a release added are the ones the tag doesn't have: not one it only changed", (fresh, order, plain))
    sh(GIT, "add", "tests/test_aa_old.sh")
    sh(GIT, "commit", "-q", "-m", "an old test", "--", "tests/test_aa_old.sh")
    sh(GIT, "tag", "-f", "v0.1.1")
    mutate.ROOT = R
    try:
        fresh = mutate.new_tests("v0.1.1")
        order = mutate.tests_for(R / "shared/small.py", (), None, 2, fresh)
        plain = mutate.tests_for(R / "shared/small.py", (), None, 2)
    finally:
        mutate.ROOT = was_root
    check(fresh == {"test_zz_new.py"} and order == ["test_zz_new.py", "test_aa_old.sh"] and plain == ["test_aa_old.sh", "test_small.py"],
          "and of the tests that name a file they're run first: with room for two, the new one and then by name, where by name alone the new one was left out", (fresh, order, plain))
    sh(GIT, "tag", "-d", "v0.1.1")
    sh(GIT, "reset", "-q", "--soft", "HEAD~1")
    sh(GIT, "rm", "-q", "--cached", "tests/test_aa_old.sh")
    for name in ("test_zz_new.py", "test_aa_old.sh"):
        (R / "tests" / name).unlink()
    put(R / "tests/test_small.py", (R / "tests/test_small.py").read_text().replace("# touched\n", ""))
    # a mistake is also tried against the tests that name the function it's in: with room for one test a file, the first by name checks
    # nothing, and the one written for unchecked() is found for the two mistakes in unchecked() (tiny's name says too little to look for)
    put(R / "tests/test_aa_first.py", "# small\nprint('passed')\n")
    put(R / "tests/test_zz_unchecked.py", 'import pathlib\nimport sys\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "shared"))\nimport small\n'
                                          'assert small.unchecked(3) and not small.unchecked(4) and not small.unchecked(2)\nprint("passed")\n')
    r = sh(sys.executable, ".github/scripts/mutate.py", "--since", "v0.1.0", "--minutes", "5", "--tests", "1", "--json", str(tmp / "m3.json"))
    doc3 = json.loads((tmp / "m3.json").read_text()) if (tmp / "m3.json").exists() else {}
    small3 = {f["file"]: f for f in doc3.get("files", [])}.get("shared/small.py", {})
    check(r.returncode == 0 and small3.get("tests") == ["test_aa_first.py"] and small3.get("tried") == 4 and small3.get("noticed") == 2
          and sorted(m["line"] for m in small3.get("missed", [])) == [6, 6] and "(test_zz_unchecked.py)" in r.stdout,
          "a mistake is also tried against the tests that name the function it's in: the one written for it notices, where the one test the file had room for checks nothing",
          (small3, r.stdout[-700:], r.stderr[-300:]))
    for name in ("test_aa_first.py", "test_zz_unchecked.py"):
        (R / "tests" / name).unlink()
    r = sh(sys.executable, ".github/scripts/mutate.py", "--since", "HEAD", "--list")
    sh(GIT, "stash", "-u", "-q")
    r2 = sh(sys.executable, ".github/scripts/mutate.py", "--since", "v0.1.0", "--list")
    sh(GIT, "stash", "pop", "-q")
    check("shared/small.py" in r.stdout and "none of Kit's code in shared/ or platform/ differs from v0.1.0" in r2.stdout, "what isn't committed yet counts as changed, and a tree like the tag has nothing to try", r.stdout + r2.stdout)
    # kit-release mistakes: the part goes under Unreleased, once, and isn't counted as a change
    r = sh(sys.executable, "shared/bin/kit-release", "mistakes", "--minutes", "2", "--repo", str(R))
    check(r.returncode == 0 and "The part for the release's notes:" in r.stdout and "nothing was written" in r.stdout and "Mistakes on purpose" not in (R / "CHANGELOG.md").read_text(),
          "kit-release mistakes shows the part and writes nothing", r.stdout[-700:] + r.stderr[-300:])
    r = sh(sys.executable, "shared/bin/kit-release", "mistakes", "--minutes", "2", "--write", "--repo", str(R))
    log = (R / "CHANGELOG.md").read_text()
    check(r.returncode == 0 and log.count("### Mistakes on purpose") == 1 and log.index("### Added") < log.index("### Mistakes on purpose") < log.index("## [0.1.0]") and "- The first one." in log
          and "2 a test noticed" in log, "--write puts it under Unreleased, after what changed and before the release below", log)
    sh(sys.executable, "shared/bin/kit-release", "mistakes", "--minutes", "2", "--write", "--repo", str(R))
    check((R / "CHANGELOG.md").read_text().count("### Mistakes on purpose") == 1 and (R / "CHANGELOG.md").read_text().count("No test noticed these 2") == 1, "tried again, the part is replaced, not said twice")
    sh(GIT, "add", "-A")
    sh(GIT, "commit", "-q", "-m", "the release's work")
    r = sh(sys.executable, "shared/bin/kit-release", "0.2.0", "--dry-run", "--no-zip", "--repo", str(R))
    check(r.returncode == 0 and "1 change(s) from the changelog's Unreleased" in r.stdout and "became" not in r.stdout and "no mistakes on purpose were tried" not in r.stdout,
          "the release counts one change: the lines about mistakes aren't changes, and aren't in the commit message", r.stdout[-900:] + r.stderr[-300:])
    put(R / "CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n### Added\n- A way to tell the tiny from the rest.\n\n## [0.1.0] - 2026-11-03\n\n### Added\n- The first one.\n")
    sh(GIT, "commit", "-q", "-am", "without the part")
    r = sh(sys.executable, "shared/bin/kit-release", "0.2.0", "--dry-run", "--no-zip", "--repo", str(R))
    check(r.returncode == 0 and "no mistakes on purpose were tried for this release" in r.stdout, "a release cut without the part says its notes won't have it", r.stdout[-600:] + r.stderr[-300:])
    r = sh(sys.executable, "shared/bin/kit-release", "mistakes", "--minutes", "0", "--repo", str(R))
    r2 = sh(sys.executable, "shared/bin/kit-release", "mistakes", "--repo", str(tmp))
    check(r.returncode == 1 and "more than 0" in r.stderr and r2.returncode == 1 and "isn't a clone of Kit with its own tools" in r2.stderr, "no minutes, or a folder that isn't a clone, is refused in a sentence", r.stderr + r2.stderr)

# ---------- 14: what Kit does without each optional program, as a table ----------
print("without each optional program: the table a person reads")
if not (SCRIPTS / "without.py").is_file():
    print("skip  needs the repository: .github/scripts/without.py isn't part of an install")
else:
    sys.path.insert(0, str(SCRIPTS))
    import without  # noqa: E402
    report = [{"program": "pandoc", "tests": ["test_a.py", "test_b.py"], "kit_programs": 14, "crashed": {}, "hung": [], "said": ["kit-docx"], "only_with": ["test_b.py"]},
              {"program": "pdftotext", "tests": ["test_c.py"], "kit_programs": 3, "crashed": {"kit-read": ["ended KeyError"]}, "hung": ["test_c.py"], "said": [], "only_with": []},
              {"program": "say", "tests": [], "kit_programs": 0}, {"program": "git", "tests": ["test_d.py"], "kit_programs": 9, "crashed": {}, "hung": [], "said": [], "only_with": []}]
    md = without.markdown(report, away=["osascript"])
    check("| `pandoc` | 2 | 14 | Kit said so and stopped |" in md and "| `pdftotext` | 1 | 3 | **a crash or a hang** |" in md and "| `say` | 0 | 0 | no test names it |" in md and "| `git` | 1 | 9 | Kit went on |" in md,
          "one row a program: went on, said so, crashed, or no test names it", md)
    check("- Without `pdftotext`, `kit-read` ended in an uncaught error (KeyError): a traceback where a sentence belongs." in md and "- Without `pdftotext`, `test_c.py` didn't finish." in md
          and "- Only with `pandoc` there do these tests pass: `test_b.py`." in md and md.rstrip().endswith("4 programs taken away in turn; 1 left a crash or a hang. Not on this computer, so not tried: `osascript`."),
          "under the table: each crash, each hang, the tests that need the program, the count, and what this computer couldn't try", md)
    wf = REPO / ".github/workflows/nightly.yml"
    text = wf.read_text(encoding="utf-8") if wf.is_file() else ""
    check("schedule:" in text and "workflow_dispatch" in text and "without.py" in text and "--markdown" in text and "GITHUB_STEP_SUMMARY" in text
          and not [ln for ln in text.splitlines() if "uses:" in ln and "@" in ln and not __import__("re").search(r"@[0-9a-f]{40}\b", ln)],
          "the nightly workflow runs it on a schedule, shows the table, and names each action by its commit", text[:600])
    kept = REPO / "tests/WITHOUT.md"
    check(kept.is_file() and "| Taken away | Tests run |" in kept.read_text(encoding="utf-8") and "taken away in turn" in kept.read_text(encoding="utf-8"), "tests/WITHOUT.md keeps the table made for this release")

# ---------- 15: your allow list, beside what each command was seen to do ----------
print("the allow list beside the evidence")
import kit_commands  # noqa: E402
import kit_permevidence as pe  # noqa: E402
import kit_permreading as pr  # noqa: E402
import kit_policy_drift as pd  # noqa: E402

TABLE = {"kit-made": {"runs": 10, "files": [], "uses": {"": {"runs": 2}, "list": {"runs": 3}, "add": {"runs": 2, "wrote": True}, "export": {"runs": 1, "named": True},
                                                       "send": {"runs": 1, "ran": ["osascript", "python"]}, "home": {"runs": 1, "outside": True, "wrote": True}}}}
REGISTRY = [{"name": "kit-made", "session": {"allow": ["list *"], "ask": ["add *"], "reads": ["list"]}}]
ALLOW = ["Bash(kit-made list *)", "Bash(kit-made list --json)", "Bash(kit-made add *)", "Bash(kit-made export *)", "Bash(kit-made send *)", "Bash(kit-made home *)", "Bash(kit-made gone *)",
         "Bash(ls *)", "Read(~/x)"]
r = pe.report(ALLOW, TABLE, REGISTRY)
kinds = {x["rule"]: k for k, rows in r["by"].items() for x in rows}
check(r["rules"] == 9 and r["kits"] == 7 and kinds == {"Bash(kit-made list *)": "only read", "Bash(kit-made list --json)": "only read", "Bash(kit-made add *)": "wrote its records",
                                                     "Bash(kit-made export *)": "wrote where pointed", "Bash(kit-made send *)": "can send", "Bash(kit-made home *)": "wrote elsewhere",
                                                     "Bash(kit-made gone *)": "not seen"}, "each rule for one of Kit's commands gets the kind the tests saw, by the words it's for; other rules are left out", kinds)
check(r["could_be_one"] == [{"rule": "Bash(kit-made list --json)", "covered_by": "Bash(kit-made list *)"}] and r["no_such_form"] == ["Bash(kit-made gone *)"],
      "a rule inside another of yours is named with the one that covers it, and a rule for a way of asking no command has is named too", (r["could_be_one"], r["no_such_form"]))
check(pe.seen(TABLE["kit-made"], "send") == ("can send", 1, ["osascript", "python"]) and pe.seen(TABLE["kit-made"], "")[0] == "can send" and pe.seen({}, "list")[0] == "not seen"
      and pe.seen({"uses": {"x": {"runs": 2, "ran": ["python", "git"]}}}, "x")[0] == "only read", "a rule for the whole command is as strong as the strongest thing any run of it did; python and git send nothing")
home, kit = new_kit()
settings = put(home / ".claude/settings.json", {"permissions": {"allow": ALLOW, "ask": ["Bash(kit-made add *)"], "deny": []}})
before = settings.read_bytes()
put(kit / ".install/leaves.d/mine.json", {"commands": TABLE})
rc, out, err = run(home, "kit-permissions", "evidence")
check(rc == 0 and out.startswith("7 of your 9 allow rules are for Kit's own commands.") and "Can send (1): started a program that can send something or reach another computer." in out
      and "  Bash(kit-made send *): 1 run, started osascript" in out and "Only read (2):" in out and "Wrote where pointed (1):" in out and "Not seen (1):" in out
      and "Bash(kit-made list --json)  is inside  Bash(kit-made list *)" in out and "1 rule for a way of asking that no command has now" in out and out.rstrip().endswith("adds the ones that only read).")
      and settings.read_bytes() == before, "kit-permissions evidence says it in that order, the ones that can send first, and changes nothing", out + err)
rc, out, err = run(home, "kit-permissions", "evidence", "--json")
doc = json.loads(out) if rc == 0 else {}
check(doc.get("kits") == 7 and [x["rule"] for x in doc["by"]["can send"]] == ["Bash(kit-made send *)"] and settings.read_bytes() == before, "--json gives the same as data", out[:300] + err)
settings.unlink()
rc, out, err = run(home, "kit-permissions", "evidence")
check(rc != 0 and "settings.json isn't there, so there's no allow list" in err, "with no settings file it says so", out + err)

# ---------- 16: the two reading forms that took a new command ----------
print("reading forms that only read until told to write")
reg = kit_commands.load()
so, co, ba = (kit_commands.find(reg, n) for n in ("kit-signoff", "kit-commitments", "kit-boardasks"))
check(so["session"]["reads"] == ["part *"] and "part *--write*" in so["session"]["ask"] and co["session"]["reads"][:2] == ["others", "others *"] and "others *--write*" in co["session"]["ask"]
      and ba is not None and ba["session"]["reads"] == ["", "*"] and ba["session"]["ask"] == ["add *", "drop *", "import *--write*"] and (BIN / "kit-boardasks").is_file(),
      "the registry lists them: part and others read until --write, and the board's questions have a command of their own")
forms, _bad = pr.known(tmp / "no-kit", reg)
rule = {(n, p): x for n, p, x in forms}
part, others, board = rule[("kit-signoff", "part *")], rule[("kit-commitments", "others *")], rule[("kit-boardasks", "*")]
asks = {x: pr.asks_with([x], forms, (), reg) for x in (part, others, board, rule[("kit-commitments", "others")], rule[("kit-boardasks", "")])}
check(len(asks[part]) == 1 and len(asks[others]) == 1 and len(asks[board]) == 3 and not asks[rule[("kit-commitments", "others")]] and not asks[rule[("kit-boardasks", "")]],
      "each reading rule comes with the ask rules it would otherwise let through, and a rule for the bare word needs none", asks)
for cmd, how in (("kit-signoff part design.md", "slips"), ("kit-signoff part design.md --write", "caught"), ("kit-signoff part design.md 3 --write --role security", "caught"),
                 ("kit-commitments others", "slips"), ("kit-commitments others --days 30", "slips"), ("kit-commitments others --write", "caught"), ("kit-commitments mark 3 done", "mode"),
                 ("kit-boardasks", "slips"), ("kit-boardasks most", "slips"), ("kit-boardasks close design.md", "slips"), ("kit-boardasks add \"Who pays?\" --board arb", "caught"),
                 ("kit-boardasks drop 2", "caught"), ("kit-boardasks import notes.md", "slips"), ("kit-boardasks import notes.md --write", "caught"), ("kit-signoff add design.md", "mode")):
    got = pd.classify(cmd, [a for x in asks.values() for a in x], [], [part, others, rule[("kit-commitments", "others")], board, rule[("kit-boardasks", "")]])[0]
    check(got == how, f"with those rules, `{cmd}` {'runs without asking' if how == 'slips' else 'asks first' if how == 'caught' else 'is left to the session, as before'}", got)
home, kit = new_kit()
settings = put(home / ".claude/settings.json", {"permissions": {"allow": ["Bash(ls *)"], "ask": [], "deny": []}})
rc, out, err = run(home, "kit-permissions", "reading", "--all")
n = next((ln.split(".")[0].strip() for ln in out.splitlines() if ln.strip().endswith(part)), "")
rc, out, err = run(home, "kit-permissions", "reading", "--add", n)
check(rc == 0 and f"  {part}" in out and "1 ask rule, so that one told to write still asks first" in out and asks[part][0] in out and "Nothing was changed" in out
      and json.loads(settings.read_text())["permissions"] == {"allow": ["Bash(ls *)"], "ask": [], "deny": []}, "kit-permissions reading shows the reading rule with its ask rule, and adds neither without a yes", out + err)
rc, out, err = run(home, "kit-permissions", "reading", "--add", n, "--yes")
perms = json.loads(settings.read_text())["permissions"]
check(rc == 0 and perms["allow"] == ["Bash(ls *)", part] and perms["ask"] == asks[part], "on your yes both go in: the rule that lets it read, and the rule that keeps a write asking", (out + err, perms))
rc, out, err = run(home, "kit-permissions", "reading", "--add", n, "--yes", KIT_SCHEDULED="1")
check(rc != 0 and "a scheduled run doesn't change your allow list" in err and json.loads(settings.read_text())["permissions"] == perms, "a scheduled run can't", out + err)
# the board's questions through the new command, as through the old one
home, kit, lib = new_kit(library=True)
design = put(lib / "projects/payments/gds.md", "# Payments in two regions\n\nThe ledger replicates to a second region. Failover is manual.\n")
rc, out, err = run(home, "kit-boardasks", "add", "Who pays for the second region?", "--board", "arb", "--of", str(design))
rc2, out2, err2 = run(home, "kit-boardasks")
rc3, out3, err3 = run(home, "kit-rehearse", "asked")
check(rc == 0 and rc2 == 0 and rc3 == 0 and "Who pays for the second region?" in out2 and out2.replace("kit-boardasks", "kit-rehearse asked") == out3,
      "kit-boardasks keeps the same questions kit-rehearse asked does", (out + err, out2 + err2, out3 + err3))
check("kit-boardasks" in run(home, "kit-boardasks", "drop")[2] and "kit-rehearse asked" not in run(home, "kit-boardasks", "drop")[2] and "kit-rehearse asked" in run(home, "kit-rehearse", "asked", "drop")[2],
      "and each names itself in what it says", run(home, "kit-boardasks", "drop")[2] + run(home, "kit-rehearse", "asked", "drop")[2])

# ---------- 17: a week of mornings, timed ----------
print("a week of mornings before a release, and a week after")
import kit_mornings  # noqa: E402


def stamp(d, hms):
    return f"== {d:%a %b} {d.day:2d} {hms} EST {d.year}"


def morning(kit, d, start="07:47:10", end="07:54:10", rc=0, ahead=None, after=12, steps=True):
    lines = [stamp(d, "02:30:00") + " start selftest", stamp(d, "02:41:00") + " end selftest rc=0", stamp(d, "07:45:02") + " Outlook check: ok"]
    if ahead:
        lines += [f"kit-briefprep: the calendar: read at 07:46:01 in {ahead[0]} s, 6 events.", f"kit-briefprep: the inbox: read at 07:46:04 in {ahead[1]} s, 11 messages."]
    lines += [stamp(d, start) + " start morning ", stamp(d, end) + f" end morning rc={rc}", "== delivered"]
    put(kit / f".install/logs/{d}.log", "\n".join(lines) + "\n")
    if steps:
        e = dt.datetime.combine(d, dt.time.fromisoformat(end))
        rows = [("outlook", f"{d}T07:45:20"), ("health", f"{d}T07:45:50"), ("model", e.isoformat()), ("delivery", (e + dt.timedelta(seconds=after)).isoformat())]
        put(kit / f".install/logs/steps/{d}-morning.jsonl", "".join(json.dumps({"ts": t, "mode": "morning", "step": s, "status": "ok", "detail": ""}) + "\n" for s, t in rows))


home, kit = new_kit()
put(kit / ".install/VERSION.json", {"version": "1.9.8", "commit": "abc", "installed": "2026-12-10 06:10", "history": [{"version": "1.9.7", "commit": "x", "installed": "2026-11-28 09:00"}]})
day0 = dt.date(2026, 12, 1)
for i in range(16):
    d = day0 + dt.timedelta(days=i)
    late = d >= dt.date(2026, 12, 10)
    if i == 12:
        morning(kit, d, "07:47:25", "08:17:25", rc=142, ahead=(3.5, 2.1))          # one that was stopped at its limit
    else:
        morning(kit, d, "07:47:25" if late else "07:47:10", "07:52:05" if late else "07:54:10", ahead=(3.5, 2.1) if late else None)
rc, out, err = run(home, "kit-reliability", "mornings", today="2026-12-17")
check(rc == 0 and out.startswith("Mornings before and after Kit 1.9.8 (10-Dec-2026): 7 before, 7 after.") and "  the model             7m 00s    4m 40s   33% shorter" in out
      and "  reading ahead              -        6s" in out and "  the whole run         9m 20s    7m 15s   22% shorter" in out
      and out.rstrip().endswith("The model's part got shorter: 7m 00s before, 4m 40s after, 33% less."), "seven before and seven after, part by part, as medians, and the verdict in a sentence", out + err)
rc, out, err = run(home, "kit-reliability", "mornings", "--each", today="2026-12-17")
check("  2026-12-13* before" in out and "model 30m 00s" in out and "<- from here on" in out.split("2026-12-10")[1].splitlines()[0] and "the model             7m 00s    4m 40s" in out
      and "By the run's own record of its steps (before, after):" in out, "--each lists every morning, marks the day the release came, and the one that was stopped is left out of the medians", out + err)
rc, out, err = run(home, "kit-reliability", "mornings", "--json", today="2026-12-17")
doc = json.loads(out) if rc == 0 else {}
check(doc.get("day") == "2026-12-10" and len(doc.get("before", [])) == 7 and len(doc.get("after", [])) == 7 and doc.get("counted") == [7, 6] and doc["parts"]["model"] == [420, 280]
      and doc["parts"]["ahead"][1] == 5.6 and doc["name"] == "Kit 1.9.8" and doc["verdict"][0].startswith("The model's part got shorter"),
      "--json gives the medians in seconds, each morning, and how many on each side ran to the end", out[:600] + err)
rc, out, err = run(home, "kit-reliability", "mornings", "--since", "2026-12-15", today="2026-12-17")
check(rc == 0 and "7 before, 2 after so far" in out and "Too few mornings after 15-Dec-2026 to say yet (2 that ran to the end; 3 are needed" in out, "two mornings are too few to say, and it says so instead", out + err)
rc, out, err = run(home, "kit-reliability", "mornings", "--release", "1.9.3", today="2026-12-17")
check(rc == 1 and "no record of when 1.9.3 was installed" in err and "--since DATE" in err, "a release this Kit has no install day for asks for the day", out + err)
# the model's part no shorter: what to try
home, kit = new_kit()
put(kit / ".install/VERSION.json", {"version": "1.9.8", "commit": "abc", "installed": "2026-12-10 06:10"})
for i in range(16):
    d = day0 + dt.timedelta(days=i)
    late = d >= dt.date(2026, 12, 10)
    morning(kit, d, "07:47:25" if late else "07:47:10", "07:54:20" if late else "07:54:10", ahead=(40.0, 21.0) if late else None)
rc, out, err = run(home, "kit-reliability", "mornings", today="2026-12-17")
check(rc == 0 and "The model's part is no shorter: 7m 00s before, 6m 55s after." in out and "  reading ahead              -    1m 01s" in out and "Reading ahead did happen every one of those mornings" in out
      and "To try: " in out and "kit-tasks wasted" in out, "when the model's part is no shorter it says so, with what reading ahead took and what to try next", out + err)
for i in range(9, 16):                                  # the same week, with reading ahead not happening
    d = day0 + dt.timedelta(days=i)
    morning(kit, d, "07:47:25", "07:54:20")
rc, out, err = run(home, "kit-reliability", "mornings", today="2026-12-17")
check(rc == 0 and "Reading ahead happened on 0 of those 7 mornings. To try: `kit-briefprep ahead morning`" in out and "BRIEF_AHEAD" in out, "and when reading ahead never happened, that is what it says to look at", out + err)
home, kit = new_kit()
rc, out, err = run(home, "kit-reliability", "mornings")
check(rc == 1 and "VERSION.json" in err, "a Kit with no version record says what's missing", out + err)
check(kit_mornings.hm(59) == "59s" and kit_mornings.hm(60) == "1m 00s" and kit_mornings.hm(3725) == "62m 05s" and kit_mornings.hm(None) == "-", "times are said as a person says them")
rc, out, err = run(home, "kit-reliability", "--help")
check(rc == 0 and "kit-reliability mornings" in out, "the help lists it")

# ---------- 18: a record moves only when you're there ----------
print("a record moves only when you're there")
import kit_moves  # noqa: E402

OLD_EXPIRY = {"warn_days": 30, "items": [{"name": "Domain", "kind": "renewal", "expires": "2027-03-01", "cost": 18.5}, {"name": "Licence", "kind": "license", "expires": "2027-06-01", "cost": 250},
                                         {"name": "Passport", "kind": "document", "expires": "2031-05-12"}]}
home, kit = new_kit()
amounts = kit / "money" / "amounts.json"
put(kit / "expiry.json", OLD_EXPIRY)
rc, out, err = run(home, "kit-update", "--moves")
check(rc == 0 and out.startswith("1 record waits for your yes.") and "What 2 renewals cost is still kept in expiry.json" in out and "    yes: kit-expiry move --yes" in out and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY,
      "kit-update --moves lists what waits, with how to say yes, and moves nothing", out + err)
rc, out, err = run(home, "kit-expiry", "move")
check(rc == 0 and "beside the names and dates: Domain, Licence." in out and "Nothing was moved. `kit-expiry move --yes` moves them." in out and "18" not in out and "250" not in out and "$" not in out
      and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY, "kit-expiry move names the renewals whose cost would move, and never a figure", out + err)
rc, out, err = run(home, "kit-expiry", "add", "Gym", "--date", "2027-02-01", "--cost", "40")
rows = {i["name"]: i for i in json.loads((kit / "expiry.json").read_text())["items"]}
check(rc == 0 and rows["Domain"]["cost"] == 18.5 and rows["Licence"]["cost"] == 250 and "cost" not in rows["Gym"] and json.loads(amounts.read_text())["expiry.json"] == {"items": {"Gym": {"cost": 40.0}}},
      "while it waits, a new renewal's cost goes behind the closed folder as it has since 1.9.8, and the old ones stay where they were", (rows, out + err))
rc, out, err = run(home, "kit-expiry", "cost", "Domain", "20")
rows = {i["name"]: i for i in json.loads((kit / "expiry.json").read_text())["items"]}
check(rc == 0 and rows["Domain"]["cost"] == 20.0 and "Domain" not in json.loads(amounts.read_text())["expiry.json"]["items"] and "The year: $310" in run(home, "kit-expiry", "year")[1],
      "a cost changed while it waits is changed where it is, and the year still adds all of them up", (rows, out + err))
check(run(home, "kit-expiry", "year", today="2026-12-02")[2].count("still kept in expiry.json") == 1 and run(home, "kit-expiry", "year", today="2026-12-02")[2] == "", "a command you run says it waits once a day, not every time")
rc, out, err = run(home, "kit-expiry", "move", "--yes")
rows = {i["name"]: i for i in json.loads((kit / "expiry.json").read_text())["items"]}
check(rc == 0 and not any("cost" in i for i in rows.values()) and json.loads(amounts.read_text())["expiry.json"]["items"] == {"Domain": {"cost": 20.0}, "Licence": {"cost": 250}, "Gym": {"cost": 40.0}}
      and "The year: $310" in run(home, "kit-expiry", "year")[1], "your yes moves them all, and nothing is lost on the way", (rows, amounts.read_text(), out + err))
check("\nDone. Kit moved what 2 renewals cost to money/amounts.json" in out and "(Said once.)" not in out and out.rstrip().endswith("The list as it was is kept with them, as money/expiry.json.before-move."),
      "and says what it did in the words of a thing you asked for, not of a notice said once (a mistake put here on purpose went unnoticed)", out)
rc, out, err = run(home, "kit-update", "--moves")
check(rc == 0 and out.startswith("Nothing waits:") and "Moved on your yes:\n  01-Dec-2026: what 2 renewals cost, from expiry.json to money/amounts.json" in out, "after which nothing waits, and the yes is on record with its day", out + err)
note = json.loads((kit / ".install/state/moves.json").read_text())
check(note["amounts:expiry.json"]["agreed"] == "2026-12-01" and "$" not in json.dumps(note) and "250" not in json.dumps(note) and "18.5" not in json.dumps(note), "the note of it holds the day and the count, never an amount", note)
put(kit / "expiry.json", OLD_EXPIRY)                    # the list put back from an old copy
rc, out, err = run(home, "kit-expiry", "year", today="2026-12-09")
check("still kept in expiry.json" in err and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY, "a list put back from an old copy waits again: an old yes doesn't move a new list", out[-200:] + err)
# the other list that waits: one amount is said as one, two as two (a mistake put here on purpose went unnoticed)
ONE_OWED = {"things": [], "returns": [], "owed": [{"id": 1, "what": "Gym", "from": "Gym Co", "kind": "refund", "promised": "2026-12-20", "amount": 86.0, "statement": "", "on": "2026-11-30", "came": "", "got": None}],
            "last_id": 1}
home, kit = new_kit()
put(kit / "lent.json", ONE_OWED)
rc, out, err = run(home, "kit-lent", "move")
check(rc == 0 and out.startswith("1 amount you're owed or were refunded is kept in lent.json, beside the names and dates: ") and "86" not in out and "Nothing was moved. `kit-lent move --yes` moves them." in out
      and json.loads((kit / "lent.json").read_text()) == ONE_OWED, "kit-lent move says one amount as one, names whose it is and never the figure, and moves nothing", out + err)
two = dict(ONE_OWED, owed=ONE_OWED["owed"] + [dict(ONE_OWED["owed"][0], id=2, what="Deposit", amount=120.0)], last_id=2)
put(kit / "lent.json", two)
rc, out, err = run(home, "kit-lent", "move", "--yes")
check(rc == 0 and out.startswith("2 amounts you're owed or were refunded are kept in lent.json") and "Done. Kit moved 2 amounts you're owed or were refunded to money/amounts.json" in out
      and "(Said once.)" not in out and not any("amount" in r for r in json.loads((kit / "lent.json").read_text())["owed"]), "two as two, and on your yes they move, said as a thing you asked for", out + err)
# kit_moves itself
home, kit = new_kit()
os.environ["KIT_DIR"], os.environ["KIT_TODAY"] = str(kit), "2026-12-01"
try:
    first, again = kit_moves.due(kit, "made:up"), kit_moves.due(kit, "made:up")
    brief, brief2 = kit_moves.due(kit, "made:up", "brief"), kit_moves.due(kit, "made:up", "brief")
    os.environ["KIT_TODAY"] = "2026-12-02"
    day2, brief3 = kit_moves.due(kit, "made:up"), kit_moves.due(kit, "made:up", "brief")
    os.environ["KIT_TODAY"] = "2026-12-08"
    week = kit_moves.due(kit, "made:up", "brief")
    check((first, again, brief, brief2, day2, brief3, week) == (True, False, True, False, True, False, True), "due(): once a day in a session and once a week in a brief, each on its own count",
          (first, again, brief, brief2, day2, brief3, week))
    was = dict(os.environ)
    os.environ.pop("KIT_SCHEDULED", None)
    os.environ.pop("XPC_SERVICE_NAME", None)
    there = kit_moves.here()
    os.environ["KIT_SCHEDULED"] = "1"
    away = kit_moves.here()
    os.environ.pop("KIT_SCHEDULED")
    os.environ["XPC_SERVICE_NAME"] = "com.example.kit.morning"
    away2 = kit_moves.here()
    os.environ.pop("XPC_SERVICE_NAME")
    for k in ("KIT_SCHEDULED", "XPC_SERVICE_NAME"):
        if k in was:
            os.environ[k] = was[k]
    check(there and not away and not away2, "here(): a scheduled run isn't you being there, by either sign of one")
    if os.name != "nt":
        check(oct((kit / ".install/state/moves.json").stat().st_mode & 0o777) == "0o600", "the note is yours alone")
finally:
    os.environ["KIT_DIR"] = str(tmp / "none")
    os.environ.pop("KIT_TODAY", None)
reg = kit_commands.load()
for name in ("kit-expiry", "kit-lent"):
    e = kit_commands.find(reg, name)
    yes = kit_commands.rules(e, "ask")
    check("move" in e["session"]["reads"] and len(yes) == 1 and pd.classify(f"{name} move --yes", yes, [], [f"Bash({name} *)", f"Bash({name})"])[0] == "caught"
          and pd.classify(f"{name} move", yes, [], [f"Bash({name} *)"])[0] == "slips", f"the registry has {name} move read without asking and move --yes ask first: the yes is yours", (e["session"], yes))

done("1.9.9, settling 1.9.8")
