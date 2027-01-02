"""kit_releasecheck: a release tried the way GitHub tries it, before anything is pushed (1.9.4), for `kit-release check`.

  run(repo, ref="HEAD", quick=False, only=(), say=print)
        a clean copy of what's committed at REF, in a folder of its own, and in it each of these, in GitHub's own surroundings (a
        scheduled job's few settings, no Kit of yours, nothing uncommitted): {"commit", "rows": [(what, state, detail)], "ok"}
          files        nothing the copy would lack: files in shared/, tests/, platform/, kit/, or .github/ that git doesn't know
          checks       .github/scripts/checks.py
          lint         the code checker, the version the workflow names: ruff on the PATH, or the copy uv keeps
          registry     kit-commands check, and the examples in the help
          standalone   the PPM Express server with nothing of Kit's beside it
          installs     (1.10) this version put in twice over, and as an upgrade from the release before two ways, each held to one put
                       in fresh: a row for each, with every difference explained (kit_twoinstalls; on a Mac)
          tests        every test file, on this Python
          oldest       the same, on Python 3.8 (KIT_PY38, python3.8, or one uv keeps)
          windows      the files GitHub's Windows job runs, where text is read in Windows' own code page (cp1252) unless a program says otherwise
          ways         (1.9.9) what changed since the release before, run the other ways a release is run, a row for each: as an
                       install has the tests (no .github, docs or dist), with the network taken away, with Windows' line ends
                       stood in for (the tests its job runs), and on the newest other Python here (.github/scripts/ways.py;
                       KIT_PYTHONS names more Pythons)
        A state is "ok", "FAILED", or "not tried", with why. QUICK leaves the rounds of tests out
  Copy          the clean copy, and a method for each check, which hands back its rows and prints nothing (1.10.2)
  ended(what, check)   the rows one check ended with: one that stopped, or gave no answer, is FAILED with why, never left out
  verdict(got)  (the line that sums a run up, the exit code)
  oldest_python(), western()   the Python 3.8 and the locale here, or None

What can't be tried here is said, never counted as passed. Standard library only.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

TESTS = ("tests", "oldest", "windows", "ways")
# The ways of ways.py that a round above already runs in full: this Python as a scheduled job, the oldest Python, and Windows' code page.
WAYS_DONE = ("this", "scheduled", "windows-codepage")
ALL = ("files", "checks", "lint", "registry", "standalone", "installs", *TESTS)
TOPS = ("shared", "tests", "platform", "kit", ".github")


def oldest_python():
    said = [os.environ.get("KIT_PY38"), shutil.which("python3.8")]
    uv = shutil.which("uv")
    if uv:
        r = subprocess.run([uv, "python", "find", "--no-python-downloads", "3.8"], capture_output=True, text=True)
        said.append(r.stdout.strip() if r.returncode == 0 else None)
    said += [str(p) for p in pathlib.Path("~/.local/share/uv/python").expanduser().glob("cpython-3.8*/bin/python3.8")]
    for p in said:
        if p and os.path.exists(p):
            r = subprocess.run([p, "-c", "import sys; print(sys.version_info[:2] == (3, 8))"], capture_output=True, text=True)
            if r.stdout.strip() == "True":
                return p
    return None


def ruff(clone):
    """(the command that runs the code checker, "") or (None, why not). It's the version checks.yml names, so this Mac and GitHub can't
    disagree: a ruff here of that version, or the one uv has kept. Nothing is downloaded."""
    text = (pathlib.Path(clone) / ".github/workflows/checks.yml").read_text(encoding="utf-8")
    m = re.search(r"ruff==([\d.]+)", text)
    want = m.group(1) if m else ""
    here, uv = shutil.which("ruff"), shutil.which("uv")
    if here:
        said = subprocess.run([here, "--version"], capture_output=True, text=True, errors="replace").stdout.split()
        if not want or said[-1:] == [want]:
            return [here], ""
    if uv and want:
        cmd = [uv, "tool", "run", "--offline", f"ruff@{want}"]
        if subprocess.run([*cmd, "--version"], capture_output=True, text=True, errors="replace").returncode == 0:
            return cmd, ""
    return None, f"ruff {want} isn't here" + (f" (this one is {said[-1] if said else 'unknown'})" if here else "") + f": uv tool install ruff=={want}, or uv tool run ruff@{want} once"


def western():
    """A locale whose encoding isn't UTF-8, for telling which files are read without saying how."""
    if os.name == "nt" or not shutil.which("locale"):
        return None
    try:
        have = subprocess.run(["locale", "-a"], capture_output=True, text=True, errors="replace").stdout.split()
    except OSError:
        return None
    return next((x for x in have if re.fullmatch(r"(?i)en_US\.(?:cp1252|iso-?8859-?15?)", x)), None)


def windows_files(repo):
    """The test files of the Windows job, from the workflow itself: the ones its steps run, not one a note there only names (1.9.9:
    three that the job leaves to the Mac and Linux were counted as its own)."""
    text = (pathlib.Path(repo) / ".github/workflows/checks.yml").read_text(encoding="utf-8")
    m = re.search(r"(?ms)^  windows-install:\n(.*?)(?=^  [\w-]+:\s*$|\Z)", text)
    run = "\n".join(ln for ln in m.group(1).splitlines() if not ln.lstrip().startswith("#")) if m else ""
    return sorted(set(re.findall(r"tests/(test_\w+\.py)", run)))


def clean_env(home, **more):
    keep = ("USER", "LOGNAME", "SHELL", "TMPDIR", "SYSTEMROOT", "TZ", "LANG")
    e = {k: os.environ[k] for k in keep if k in os.environ}
    path = os.environ.get("PATH", "")
    return dict(dict(e, HOME=str(home), USERPROFILE=str(home), PATH=path, PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_NOSYSTEM="1"), **more)


def last(r):
    lines = [ln for ln in (r.stdout + "\n" + r.stderr).splitlines() if ln.strip()]
    bad = [ln.strip() for ln in lines if re.match(r"\s*(?:FAIL|Traceback|error)", ln)]
    return "; ".join(bad[:4])[:400] or (lines[-1].strip()[:200] if lines else "it said nothing")


class Awake:
    """Keeps this computer from going to sleep by itself while the check runs, and counts how long it slept anyway: a closed lid still
    puts it to sleep (1.9.13). A test that watches the clock fails after a sleep for that alone, once 14,000 s into a check that takes
    minutes. The count is the wall clock less a clock that stops in a sleep, which Windows hasn't got: there it's always 0."""

    def __init__(self):
        self.t, self.keeper = (time.time(), time.monotonic()), None
        tool = shutil.which("caffeinate") if sys.platform == "darwin" else None
        if tool:
            try:
                self.keeper = subprocess.Popen([tool, "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass

    def slept(self, since=None):
        a = since or self.t
        gap = (time.time() - a[0]) - (time.monotonic() - a[1])
        return round(gap) if gap >= 60 else 0                       # a small step is the clock being set right

    def done(self):
        if self.keeper:
            self.keeper.terminate()
            self.keeper.wait()


def ok(what, r, good=""):
    """The row of a check that is one program: what it said, when it didn't pass."""
    return [(what, "ok", good) if r.returncode == 0 else (what, "FAILED", last(r))]


class Copy:
    """A clean copy of COMMIT in the folder TOP, with a home of its own, and each of ALL as a method: [(what, state, detail)]."""

    def __init__(self, git, commit, top):
        self.git, self.commit, self.top, self.clone, self.home, self.py = git, commit, top, top / "KIT", top / "home", sys.executable
        self.home.mkdir()

    def make(self, repo):
        env = clean_env(self.home, EMAIL="tests@example.com")          # with no email git makes one up, and may ask the network this computer's name
        r = subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(repo), str(self.clone)], capture_output=True, text=True, env=env)
        if r.returncode == 0:
            r = subprocess.run(["git", "-C", str(self.clone), "checkout", "-q", self.commit], capture_output=True, text=True, env=env)
        if r.returncode:
            raise ValueError(f"a clean copy couldn't be made: {r.stderr.strip()[:200]}")

    def ran(self, *cmd, cwd=None, env=None):
        return subprocess.run([str(c) for c in cmd], cwd=str(cwd or self.clone), env=env or clean_env(self.home), capture_output=True, text=True, errors="replace")

    def round(self, what, python, *more, **env):
        """Every test file the clone's own runner finds, one way."""
        t0 = time.monotonic()
        r = self.ran(python, ".github/scripts/run_tests.py", *more, env=clean_env(self.home, **env))
        n = len(re.findall(r"(?m)^ok\b", r.stdout))
        if r.returncode == 0 and not n:
            return [(what, "FAILED", "no test file was seen to run")]
        return ok(what, r, f"{n} files in {round((time.monotonic() - t0) / 60)} min")

    def files(self):
        r = self.git("ls-files", "--others", "--exclude-standard", "--", *TOPS)
        if r.returncode:
            return [("files", "FAILED", f"git couldn't say what isn't committed: {last(r)}")]
        gone = r.stdout.splitlines()
        return [("files", "FAILED", f"not committed, so nobody else would have them: {', '.join(gone[:6])}" + (" and more" if len(gone) > 6 else ""))] if gone else [("files", "ok", "")]

    def checks(self):
        return ok("checks", self.ran(self.py, ".github/scripts/checks.py"))

    def lint(self):
        tool, why = ruff(self.clone)
        # uv looks for what it keeps from this home, so this one isn't given the empty one
        return ok("lint", self.ran(*tool, "check", "--no-cache", ".", env=dict(os.environ))) if tool else [("lint", "not tried", why)]

    def registry(self):
        r = self.ran(self.py, "shared/bin/kit-commands", "check", "--root", ".")
        return ok("registry", r if r.returncode else self.ran(self.py, "shared/bin/kit-commands", "contracts", "--root", "."))

    def standalone(self):
        alone = self.top / "alone"
        shutil.copytree(self.clone / "shared/ppmx", alone / "ppmx")
        names = sorted(p.stem for p in (alone / "ppmx").glob("*.py") if p.stem not in ("__init__", "__main__"))
        if not names:
            return [("standalone", "not tried", "this copy's shared/ppmx has no modules")]
        return ok("standalone", self.ran(self.py, "-c", "import importlib\n" + "\n".join(f"importlib.import_module('ppmx.{n}')" for n in names), cwd=alone), f"{len(names)} modules")

    def installs(self):
        import kit_twoinstalls
        return kit_twoinstalls.compare(self.clone, self.commit, since(self.git, self.commit), self.top, clean_env(self.home))

    def tests(self):
        return self.round("tests", self.py, "--as-scheduled", KIT_TEST_READERS="all")   # 1.9.12: every form of every command heard, where the suite hears a sample

    def oldest(self):
        old = oldest_python()
        if not old:
            return [("oldest", "not tried", "there's no Python 3.8 here: uv python install 3.8, or KIT_PY38 names one")]
        return self.round("oldest", old, PATH=os.pathsep.join([str(_shim(self.top, old)), os.environ.get("PATH", "")]))

    def windows(self):
        loc, files = western(), windows_files(self.clone)
        if not loc or not files:
            return [("windows", "not tried", "this computer has no Western European locale" if files else "the workflow names no files for it")]
        return self.round("windows", self.py, *[x for f in files for x in ("--only", f)], LC_ALL=loc, KIT_TEST_LOCALE="1", PYTHONCOERCECLOCALE="0",
                          KIT_WINLIKE_CODEPAGE="cp1252", PYTHONPATH=str(self.clone / ".github/scripts/winlike"))

    def ways(self):
        return other_ways(self.clone, self.home, self.top, self.py, since(self.git, self.commit))


def ended(what, check):
    try:
        rows = list(check())
    except Exception as e:  # noqa: BLE001 - a check that stops hasn't passed, and the ones after it are still tried
        return [(what, "FAILED", f"it couldn't be finished: {type(e).__name__}: {e}"[:400])]
    return rows or [(what, "FAILED", "it gave no answer")]


def run(repo, ref="HEAD", quick=False, only=(), say=print):
    repo = pathlib.Path(repo).resolve()
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)  # noqa: E731
    commit = git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}").stdout.strip()
    if not commit:
        raise ValueError(f"no commit {ref} in {repo}")
    todo = [x for x in ALL if (not only or x in only) and not (quick and x in TESTS)]
    top, rows = pathlib.Path(tempfile.mkdtemp(prefix="kit-release-check-")).resolve(), []
    awake, mark = Awake(), (time.time(), time.monotonic())
    try:
        copy = Copy(git, commit, top)
        copy.make(repo)
        for what in todo:
            for name, state, detail in ended(what, getattr(copy, what)):
                nap, mark = awake.slept(mark), (time.time(), time.monotonic())
                rows.append((name, state, with_sleep(state, detail, nap)))
                say(line(*rows[-1]))
    finally:
        awake.done()
        shutil.rmtree(top, ignore_errors=True)
    return {"commit": commit, "rows": rows, "ok": not any(s == "FAILED" for _w, s, _d in rows), "whole": set(todo) == set(ALL) and all(s == "ok" for _w, s, _d in rows)}


# ------------------------------------------------------------------ the report: it says how each ended, and decides nothing
def with_sleep(state, detail, nap):
    if not nap:
        return detail
    return f"{detail}; " * bool(detail) + f"this computer slept {max(1, round(nap / 60))} min of it (or its clock was changed)" + (": run this one again before you believe it" if state == "FAILED" else "")


def line(what, state, detail):
    return f"  {what:<11} {state}" + (f": {detail}" if detail else "")


def verdict(got):
    skipped = [w for w, s, _d in got["rows"] if s == "not tried"]
    if skipped and len(skipped) == len(got["rows"]):                   # it said "passes" when nothing had been tried (1.10.2)
        return f"kit-release: {got['commit'][:7]} wasn't tried: {', '.join(skipped)} can't be tried here.", 1
    return (f"kit-release: {got['commit'][:7]} " + ("passes" if got["ok"] else "does NOT pass") + (f"; not tried here: {', '.join(skipped)}" if skipped else "")
            + ("" if got["whole"] or not got["ok"] or skipped else "; that wasn't all of it") + "."), 0 if got["ok"] else 1


def since(git, commit):
    """The tag of the release before COMMIT ("" when there's none): what changed is counted from there."""
    tag = git("describe", "--tags", "--abbrev=0", commit).stdout.strip()
    if tag and git("rev-parse", "--verify", "-q", f"{tag}^{{commit}}").stdout.strip() == commit:          # COMMIT is a release itself
        tag = git("describe", "--tags", "--abbrev=0", f"{commit}^").stdout.strip()
    return tag


def other_ways(clone, home, top, py, tag):
    """[(way, state, detail)] from the clone's own ways.py: what changed since TAG (every test when there's no tag), each way that no
    round above ran in full. Of the other Pythons, only the newest, and only when it's newer than this one or the oldest."""
    script = clone / ".github/scripts/ways.py"
    if not script.is_file():
        return [("ways", "not tried", "this copy has no .github/scripts/ways.py")]
    env = clean_env(home, KIT_WAYS_LOGS=str(top / "ways"), **({"KIT_PYTHONS": os.environ["KIT_PYTHONS"]} if os.environ.get("KIT_PYTHONS") else {}))
    r = subprocess.run([py, str(script), "--list"], cwd=str(clone), env=env, capture_output=True, text=True, errors="replace")
    names = [ln[:17].strip() for ln in r.stdout.splitlines() if ln.strip()]
    if r.returncode or not names:
        return [("ways", "FAILED", last(r))]
    newest = max((n for n in names if n.startswith("python ")), key=lambda n: tuple(int(x) for x in re.findall(r"\d+", n)), default=None)
    if newest and tuple(int(x) for x in re.findall(r"\d+", newest)) <= max(sys.version_info[:2], (3, 8)):
        newest = None
    want = [n for n in names if n not in WAYS_DONE and (not n.startswith("python ") or n == newest)]
    r = subprocess.run([py, str(script)] + (["--since", tag] if tag else ["--all"]) + [x for n in want for x in ("--only", n)], cwd=str(clone), env=env, capture_output=True,
                       text=True, errors="replace")
    rows = []
    for ln in r.stdout.splitlines():
        m = re.match(r"(.{17}) (passed|FAILED|left out)\s+(.*)", ln)
        if m and m.group(1).strip() in want:
            rows.append((m.group(1).strip(), {"passed": "ok", "FAILED": "FAILED", "left out": "not tried"}[m.group(2)], m.group(3).strip()))
    if not rows or (r.returncode and not any(s == "FAILED" for _n, s, _d in rows)):
        rows.append(("ways", "FAILED", last(r)))
    else:                                     # one it was asked for and said nothing of was left out of the list (1.10.2)
        rows += [(n, "FAILED", "ways.py gave no answer for it") for n in want if n not in [x for x, _s, _d in rows]]
    return rows


def _shim(top, python):
    """A folder where `python3` is this one, for the scripts that call it by name."""
    d = top / "py"
    d.mkdir(exist_ok=True)
    for n in ("python3", "python"):
        if not (d / n).exists():
            (d / n).symlink_to(python)
    return d


def main(argv, repo):
    import argparse
    ap = argparse.ArgumentParser(prog="kit-release check", description="Try what's committed the way GitHub does, before anything is pushed.")
    ap.add_argument("--quick", action="store_true", help="without the rounds of tests")
    ap.add_argument("--only", action="append", default=[], choices=ALL)
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--repo")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        got = run(pathlib.Path(a.repo).expanduser() if a.repo else repo, a.ref, a.quick, a.only, say=(lambda _x: None) if a.json else print)
    except (ValueError, OSError) as e:
        print(f"kit-release: {e}", file=sys.stderr)
        return 1
    said, code = verdict(got)
    print(json.dumps(got, indent=1) if a.json else said)
    return code
