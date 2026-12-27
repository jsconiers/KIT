#!/usr/bin/env python3
"""kit-release check (1.9.4): a clean copy of what's committed, tried the way GitHub does. Against a small invented repository."""
import json, os, pathlib, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shared"))
import kit_releasecheck as rc

n = [0, 0]


def check(ok, name, detail=""):
    n[not ok] += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": {str(detail)[-900:]}"))


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "KIT_"))}
env.update(HOME=str(tmp), GIT_CONFIG_NOSYSTEM="1")
os.environ.clear()
os.environ.update(env)
repo = tmp / "repo"


def put(name, text):
    p = repo / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def git(*a):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *a], capture_output=True, text=True)


def states(**how):
    got = rc.run(repo, say=lambda x: None, **how)
    return got, {w: s for w, s, _d in got["rows"]}


try:
    put(".github/scripts/checks.py", "print('all checks passed')\n")
    put(".github/scripts/run_tests.py", "import os, sys\nopen(os.path.join(os.path.dirname(sys.argv[0]), 'x'), 'w').close()\n"
        "print('ok   test_a.py'); print('args', sys.argv[1:], sys.version_info[:2], os.environ.get('LC_ALL'), 'KIT_DIR' in os.environ)\nsys.exit(os.path.exists('fail'))\n")
    put(".github/workflows/checks.yml", "jobs:\n  mac:\n    steps:\n      - run: python tests/test_m.py\n  windows-install:\n    steps:\n      # tests/test_w3.py runs on the Mac and on Linux until its helper has been tried here\n      - run: |\n          python tests/test_w1.py\n          python tests/test_w2.py\n  ppmx:\n    steps:\n      - run: python tests/test_p.py\n")
    put("shared/bin/kit-commands", "print('fine')\n")
    put("shared/ppmx/__init__.py", "")
    put("shared/ppmx/a.py", "import json\n")
    put("shared/keep.py", "x = 1\n")
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    os.environ["KIT_DIR"] = "/somewhere/live"
    check(rc.windows_files(repo) == ["test_w1.py", "test_w2.py"], "the Windows job's files, and no other job's, nor one a note there only names", rc.windows_files(repo))
    got, s = states(only=("files", "checks", "registry", "standalone", "tests"))
    check(got["ok"] and not got["whole"] and set(s.values()) == {"ok"}, "a sound commit passes, and part of it isn't all of it", got)

    put("shared/new.py", "y = 2\n")
    got, s = states(only=("files",))
    check(s == {"files": "FAILED"} and "shared/new.py" in got["rows"][0][2], "a file nobody committed is named", got)
    (repo / "shared/new.py").unlink()

    put("shared/ppmx/a.py", "import keep\n")
    got, s = states(only=("standalone",))
    check(s["standalone"] == "ok", "it's the commit that's tried, never what's only in the folder", got)
    git("commit", "-q", "-am", "leans on the rest of Kit")
    got, s = states(quick=True)
    check(s["standalone"] == "FAILED" and not got["ok"] and not set(s) & set(rc.TESTS), "the server can't lean on the rest of Kit; --quick leaves the tests out", got)
    git("revert", "--no-edit", "HEAD")

    old_oldest, old_western = rc.oldest_python, rc.western
    rc.oldest_python, rc.western = lambda: None, lambda: None
    got, s = states(only=("oldest", "windows"))
    check(s == {"oldest": "not tried", "windows": "not tried"} and got["ok"] and not got["whole"], "what can't be tried is said, and isn't a pass of everything", got)
    rc.oldest_python, rc.western = old_oldest, old_western

    # the other ways a release is run (1.9.9), from the copy's own ways.py: a stand-in that says what it was asked
    got, s = states(only=("ways",))
    check(s == {"ways": "not tried"} and got["ok"] and not got["whole"], "a copy with no ways.py says so", got)
    put(".github/scripts/ways.py", "import sys\na = sys.argv[1:]\n"
        "if a == ['--list']:\n    print('this              py\\npython 3.8        py38\\npython 3.98       py398\\npython 3.99       py399\\nscheduled         py\\ninstalled         py\\n"
        "no-network        not here: it needs Linux\\nwindows-text      py\\nwindows-codepage  py')\n    sys.exit(0)\n"
        "print('asked', a)\nprint()\n"
        "print('python 3.99       passed    3 passed, 0 failed, in 1 s')\nprint('installed         FAILED    2 passed, 1 failed, in 1 s: test_x.py')\n"
        "print('no-network        left out  it needs Linux with unshare and strace')\nprint('windows-text      passed    nothing changed')\nsys.exit(1)\n")
    git("add", "-A")
    git("commit", "-q", "-m", "ways")
    got, s = states(only=("ways",))
    check(s == {"python 3.99": "ok", "installed": "FAILED", "no-network": "not tried", "windows-text": "ok"} and not got["ok"],
          "each other way is a row of its own: passed, failed, or not tried here; the ways a round already ran in full aren't asked again, and of the other Pythons only the newest", got)
    check(any("test_x.py" in d for _w, _s, d in got["rows"]) and any("unshare" in d for _w, _s, d in got["rows"]), "with what failed, and why one couldn't be tried", got["rows"])
    git("tag", "v0.9.0", "HEAD~1")
    seen = []
    real = rc.subprocess.run
    rc.subprocess.run = lambda cmd, *a, **k: (seen.append([str(c) for c in cmd]) if isinstance(cmd, list) else None) or real(cmd, *a, **k)
    states(only=("ways",))
    rc.subprocess.run = real
    ran = [c for c in seen if any(x.endswith("ways.py") for x in c) and "--list" not in c]
    check(len(ran) == 1 and ran[0][ran[0].index("--since") + 1] == "v0.9.0" and [ran[0][i + 1] for i, x in enumerate(ran[0]) if x == "--only"] == ["python 3.99", "installed", "no-network", "windows-text"],
          "what changed is counted from the release before", ran)
    git("tag", "v0.9.1")
    seen.clear()
    rc.subprocess.run = lambda cmd, *a, **k: (seen.append([str(c) for c in cmd]) if isinstance(cmd, list) else None) or real(cmd, *a, **k)
    states(only=("ways",))
    rc.subprocess.run = real
    ran = [c for c in seen if any(x.endswith("ways.py") for x in c) and "--list" not in c]
    check(len(ran) == 1 and ran[0][ran[0].index("--since") + 1] == "v0.9.0", "and for a commit that is a release itself, from the one before it", ran)
    git("tag", "-d", "v0.9.0")
    git("tag", "-d", "v0.9.1")
    git("rm", "-q", ".github/scripts/ways.py")
    git("commit", "-q", "-m", "no ways")

    put("fail", "x")
    git("add", "fail")
    git("commit", "-q", "-m", "breaks")
    r = subprocess.run([sys.executable, str(ROOT / "shared/bin/kit-release"), "check", "--repo", str(repo), "--only", "tests", "--only", "checks"], capture_output=True, text=True)
    check(r.returncode == 1 and "tests       FAILED" in r.stdout and "does NOT pass" in r.stdout, "the command says so, with exit 1", r)
    r = subprocess.run([sys.executable, str(ROOT / "shared/bin/kit-release"), "check", "--repo", str(repo), "--only", "checks", "--json"], capture_output=True, text=True)
    check(r.returncode == 0 and json.loads(r.stdout)["rows"][0][:2] == ["checks", "ok"], "--json", r)
    r = subprocess.run([sys.executable, str(ROOT / "shared/bin/kit-release"), "check", "--repo", str(repo), "--ref", "none"], capture_output=True, text=True)
    check(r.returncode == 1 and "no commit none" in r.stderr, "a commit that isn't there", r)
    check(git("status", "--porcelain").stdout == "" and not list(pathlib.Path(tempfile.gettempdir()).glob("kit-release-check-*/KIT/fail")), "nothing is left behind", git("status", "--porcelain").stdout)

    put("VERSION", "1.0.0\n")
    put("CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n### Added\n- One thing.\n\n## [1.0.0] - 2026-01-01\n\n- First.\n")
    put("kit/KIT.md", "x\n")
    git("add", "-A")
    git("commit", "-q", "-m", "a release to be")
    git("config", "user.name", "t")
    git("config", "user.email", "t@example.com")
    r = subprocess.run([sys.executable, str(ROOT / "shared/bin/kit-release"), "1.0.1", "--check", "--repo", str(repo), "--no-zip"], capture_output=True, text=True)
    check(r.returncode == 1 and "nothing was cut or pushed" in r.stderr and not git("tag").stdout and (repo / "VERSION").read_text() == "1.0.0\n", "--check stops a release that doesn't pass", r)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"\nrelease check tests: {n[0]} passed, {n[1]} failed")
sys.exit(bool(n[1]))
