#!/usr/bin/env python3
"""Tests for the rules .github/scripts/checks.py got in 1.9.9, each tried on a small file that breaks it and one that doesn't, in a
throwaway repository: one today (5h), the real clock in a test that makes up a day (5i), a stopwatch in a test (5j), what
Python 3.8 lacks, now read in the tests too and with two dicts joined by | (5c), a whole file written at its own name (5k, with
the reader behind it, leaves.py writes), and a function that's kept reading a name its maker uses again (5l). Needs the repository's own checks, so in an install it says so and passes. Standard library
only.

  python3 tests/test_checks_rules.py
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
CHECKS = REPO / ".github/scripts/checks.py"
if not CHECKS.is_file():
    print("skip  needs the repository: .github/scripts/checks.py isn't part of an install")
    sys.exit(0)
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1200])


DAY = "KIT_" + "TODAY"          # in two parts, so this file isn't itself read as a test that makes up a day
FILES = {
    # 5h. one today
    "shared/kit_asks.py": "import datetime as dt\n\n\ndef when():\n    return dt.date.today()\n",
    "shared/kit_reads.py": f"import os\n\n\ndef when():\n    return os.environ.get(\"{DAY}\")\n",
    "shared/kit_fine.py": f"import kit_day\nNOTE = 'dt.date.today() and os.environ[\"{DAY}\"] in a script this writes out are its own'\n\n\ndef when():\n    return kit_day.today()\n",
    "shared/kit_day.py": f"import datetime as dt\nimport os\n\n\ndef today():\n    s = os.environ.get(\"{DAY}\")\n    return dt.date.fromisoformat(s) if s else dt.date.today()\n",
    "shared/bin/kit-child": f"#!/usr/bin/env python3\nimport os\nENV = dict(os.environ, {DAY}=\"2027-01-04\")\n",
    # 5c. what Python 3.8 lacks
    "shared/kit_joins.py": "A = {'a': 1}\nB = A | {'b': 2}\nC = dict(a=1) | A\nA |= {'c': 3}\nS = {1} | {2}\n",
    "shared/kit_newer.py": "def f(x):\n    match x:\n        case 1:\n            return 'one'\n    return 'other'\n",
    "tests/test_joins.py": "D = {'a': 1} | {'b': 2}\nprint('x'.removeprefix('x'))\n",
    # 5i. the real clock in a test that makes up a day
    "tests/test_clock.py": ("import datetime as dt\nimport os\nimport time\n"
                            f"ENV = dict(os.environ, {DAY}=\"2026-12-20\")\n"
                            "os.utime('a.txt', (time.time() - 5 * 86400,) * 2)\n"
                            "old = time.time() - 86400\nos.utime('b.txt', (old, old))\n"
                            "os.utime('c.txt', (time.time() + 60,) * 2)   # real clock: only so it's the newer of two\n"
                            "stamp = dt.datetime.now().isoformat()\n"
                            "# real clock: the record has to be newer than the run a moment ago\nlater = dt.datetime.now()\n"
                            "fixed = dt.datetime(2026, 12, 1).timestamp()\nos.utime('d.txt', (fixed, fixed))\n"),
    "tests/test_noday.py": "import os\nimport time\nos.utime('a.txt', (time.time() - 5 * 86400,) * 2)\n",
    # 5j. a stopwatch
    "tests/test_watch.py": ("import time\nt0 = time.monotonic()\ntook = time.monotonic() - t0\n"
                            "assert took < 1.7\nassert .38 < took < .75\nassert time.time() - t0 < 30\nassert 5 > took\n"
                            "assert took > .3\nassert took < 20   # stopwatch: the limit is 1 second, and under 20 means it gave up at it\n"
                            "n = 3\nassert n < 5\n"),
    # 5k. a whole file written at its own name
    "shared/kit_writes.py": ("import json\nimport pathlib\nimport tempfile\n\nSTATE = pathlib.Path('state.json')\n\n\n"
                             "def bump():\n    d = json.loads(STATE.read_text(encoding='utf-8'))\n    d['n'] = d.get('n', 0) + 1\n"
                             "    STATE.write_text(json.dumps(d), encoding='utf-8')\n\n\n"                                      # line 11: a record over itself
                             "def page(kit):\n    (kit / 'briefs' / 'page.html').write_text('<p>hello</p>', encoding='utf-8')\n\n\n"
                             "def scratch():\n    tmp = pathlib.Path(tempfile.mkdtemp()) / 'x'\n    tmp.write_text('x', encoding='utf-8')\n\n\n"
                             "def noted(p):\n    # in place" + ": the list you named, made again by asking\n    with open(p, 'w', encoding='utf-8') as f:\n        f.write('x')\n\n\n"
                             "def fresh(p):\n    with open(p, 'x', encoding='utf-8') as f:\n        f.write('x')\n\n\n"
                             "def bare(p):\n    with open(p, 'w', encoding='utf-8') as f:\n        f.write('x')\n\n\n"            # line 35
                             "def template(kit):\n    (kit / 'templates' / 'block.json').write_text('{}', encoding='utf-8')\n"),     # line 40: no temporary file, whatever its name holds
    # 5l. a function that's kept, and a name its maker uses again (how 1.9.8's kit_opts.ready() lost the way errors were said)
    "shared/kit_keeps.py": ("import sys\n\n\n"
                            "def ready(argv):\n    said = sys.excepthook\n\n    def hook(kind, err, tb):\n        said(kind, err, tb)\n"            # line 7: hook reads said
                            "    sys.excepthook = hook\n    said = [a for a in argv if a.startswith('--')]\n    return said\n\n\n"                   # line 10: and said is a list now
                            "def held(argv):\n    before = sys.excepthook\n\n    def hook(kind, err, tb, _before=before):\n        _before(kind, err, tb)\n"
                            "    sys.excepthook = hook\n    before = len(argv)\n    return before\n\n\n"                                              # held by value: fine
                            "def tally(rows):\n    out = []\n\n    def add(r):\n        out.append(r)\n    for r in rows:\n        add(r)\n"
                            "    out = sorted(out)\n    return out\n\n\n"                                                                              # called and done with before the name moves on: fine
                            "def later(rows):\n    def pick(r):\n        return r[key]\n    key = 'name'\n    return sorted(rows, key=pick)\n\n\n"   # set once, after it's made: what it means
                            "def counter():\n    n = 0\n\n    def more():\n        nonlocal n\n        n += 1\n        return n\n    n = 10\n    return more\n\n\n"   # it says nonlocal: it means the maker's
                            "def newest(rows):\n    best = None\n\n    def top():      # reads it late" + ": whoever asks wants the newest one found so far\n        return best\n"
                            "    for r in rows:\n        best = r\n    return top\n"),                                                                      # it says so beside its def
}
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-checks-rules-"))
(TMP / ".github/scripts").mkdir(parents=True)
shutil.copy(CHECKS, TMP / ".github/scripts/checks.py")
shutil.copy(CHECKS.with_name("leaves.py"), TMP / ".github/scripts/leaves.py")
for rel, text in FILES.items():
    (TMP / rel).parent.mkdir(parents=True, exist_ok=True)
    (TMP / rel).write_bytes(text.encode("utf-8"))
subprocess.run(["git", "init", "-q", str(TMP)], check=True)
subprocess.run(["git", "-C", str(TMP), "add", "-A"], check=True)
r = subprocess.run([sys.executable, str(TMP / ".github/scripts/checks.py")], capture_output=True, text=True, cwd=str(TMP))
out = (r.stdout + r.stderr).replace("\\", "/")
said = [ln.strip() for ln in out.splitlines()]


def lines_of(rel, words):
    return sorted(int(ln.split(":")[1]) for ln in said if ln.startswith(rel + ":") and words in ln)


ok(r.returncode == 1, "a tree that breaks the rules fails", out[-600:])
if sys.version_info >= (3, 9):                       # the rules read the code as a tree, which the oldest Python can't unparse
    ok(lines_of("shared/kit_asks.py", "asks the clock for the date") == [5], "5h: a file of Kit's own that asks the clock for the date", out)
    ok(lines_of("shared/kit_reads.py", "reads " + DAY + " itself") == [5], "5h: and one that reads the made-up day itself", out)
    ok(not [ln for ln in said if ln.startswith(("shared/kit_fine.py:", "shared/kit_day.py:", "shared/bin/kit-child:")) and ("the clock" in ln or "itself" in ln)],
       "5h: kit_day may, a script a command writes out is its own, and giving a child a made-up day isn't reading one", out)
    ok(lines_of("shared/kit_joins.py", "two dicts joined") == [2, 3, 4], "5c: two dicts joined with |, three ways, and two sets left alone", out)
    ok(lines_of("tests/test_joins.py", "two dicts joined") == [1] and lines_of("tests/test_joins.py", "removeprefix") == [2], "5c: the tests are held to Python 3.8 too", out)
    ok(len(lines_of("shared/kit_newer.py", "Python 3.8 can't read this")) == 1, "5c: a file Python 3.8 can't read at all", out)
    ok(lines_of("tests/test_clock.py", "dated from the real clock") == [5, 7], "5i: a file dated from the real clock, in one step or two, in a test that makes up a day", out)
    ok(lines_of("tests/test_clock.py", "a date from the real clock") == [9], "5i: and a date taken from it; a note beside it, or the line above, lets it stand", out)
    ok(not [ln for ln in said if ln.startswith("tests/test_noday.py:")], "5i: a test that makes up no day may use the clock", out)
    ok(lines_of("tests/test_watch.py", "holds what it timed under a limit") == [4, 5, 6, 7], "5j: what was timed held under a limit, four ways", out)
    ok("stopwatch:' and why" in out and "real clock:' and why" in out, "each says how to let one stand: the word, and why")
    ok(lines_of("shared/kit_writes.py", "writes a whole file at its own name") == [11, 35, 40],
       "5k: a record written over itself, a bare open to write, and a name that only looks temporary", out)
    ok("'in place:' and why" in out, "5k: and it says how to let one stand")
    ok(lines_of("shared/kit_keeps.py", "reads said, which ready() sets again on line 10") == [7] and "hook() is set on something" in out,
       "5l: a function given to Python to keep, reading a name its maker then uses for something else (1.9.8's kit_opts did, and every error was answered with one of its own)", out)
    ok(len([ln for ln in said if ln.startswith("shared/kit_keeps.py:")]) == 1 and "_said=said" in out,
       "5l: held by value, called and done with, set once after it's made, said to be the maker's own, or noted as meant: each is fine, and the one that isn't is told how to hold it", out)
    ok("'reads it late:' and why" in out, "5l: and it says how to let one stand")
    w = subprocess.run([sys.executable, str(TMP / ".github/scripts/leaves.py"), "writes", "--all"], capture_output=True, text=True, cwd=str(TMP))
    told = {int(ln.split(":")[1]): ln for ln in w.stdout.replace("\\", "/").splitlines() if ln.startswith("shared/kit_writes.py:")}
    ok(w.returncode == 1 and sorted(told) == [11, 15, 20, 25, 30, 35, 40], "leaves.py writes reads every one of them, and fails while one has no reason", w.stdout[-900:] + w.stderr[-300:])
    ok("made again by asking" in told.get(15, "") and "temporary" in told.get(20, "") and "it says: the list you named" in told.get(25, "") and "made new" in told.get(30, ""),
       "each one that's fine says why: a page, a temporary file, the reason beside it, a new file that can't replace one", w.stdout[-900:])
    ok(told.get(11, "").rstrip().endswith("STATE") and "7 places" in w.stdout and "3 with nothing to say why" in w.stdout, "and the count at the end says how many are left", w.stdout[-400:])
print(f"\nchecks rules tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
