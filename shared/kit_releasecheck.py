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


def run(repo, ref="HEAD", quick=False, only=(), say=print):
    repo = pathlib.Path(repo).resolve()
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)  # noqa: E731
    commit = git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}").stdout.strip()
    if not commit:
        raise ValueError(f"no commit {ref} in {repo}")
    todo = [x for x in ALL if (not only or x in only) and not (quick and x in TESTS)]
    top, rows = pathlib.Path(tempfile.mkdtemp(prefix="kit-release-check-")).resolve(), []
    clone, home = top / "KIT", top / "home"
    home.mkdir()
    awake, mark = Awake(), [(time.time(), time.monotonic())]

    def row(what, state, detail=""):
        nap, mark[0] = awake.slept(mark[0]), (time.time(), time.monotonic())
        if nap:
            detail = f"{detail}; " * bool(detail) + f"this computer slept {max(1, round(nap / 60))} min of it (or its clock was changed)" + (": run this one again before you believe it" if state == "FAILED" else "")
        rows.append((what, state, detail))
        say(f"  {what:<11} {state}" + (f": {detail}" if detail else ""))

    def did(what, r, good=""):
        row(what, "ok" if r.returncode == 0 else "FAILED", good if r.returncode == 0 else last(r))

    def tests(what, python, *more, **env):
        t0 = time.monotonic()
        r = subprocess.run([python, ".github/scripts/run_tests.py", *more], cwd=str(clone), env=clean_env(home, **env), capture_output=True, text=True, errors="replace")
        n = len(re.findall(r"(?m)^ok\b", r.stdout))
        did(what, r, f"{n} files in {round((time.monotonic() - t0) / 60)} min")
    try:
        r = subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(repo), str(clone)], capture_output=True, text=True, env=clean_env(home, EMAIL="tests@example.com"))   # with no email git makes one up, and may ask the network this computer's name
        if r.returncode == 0:
            r = subprocess.run(["git", "-C", str(clone), "checkout", "-q", commit], capture_output=True, text=True, env=clean_env(home, EMAIL="tests@example.com"))
        if r.returncode:
            raise ValueError(f"a clean copy couldn't be made: {r.stderr.strip()[:200]}")
        py = sys.executable
        for what in todo:
            if what == "files":
                gone = [f for f in git("ls-files", "--others", "--exclude-standard", "--", *TOPS).stdout.splitlines()]
                row(what, "FAILED" if gone else "ok", f"not committed, so nobody else would have them: {', '.join(gone[:6])}" + (" and more" if len(gone) > 6 else "") if gone else "")
            elif what == "checks":
                did(what, subprocess.run([py, ".github/scripts/checks.py"], cwd=str(clone), env=clean_env(home), capture_output=True, text=True, errors="replace"))
            elif what == "lint":
                tool, why = ruff(clone)
                if tool:                  # uv looks for what it keeps from this home, so this one isn't given the empty one
                    did(what, subprocess.run([*tool, "check", "--no-cache", "."], cwd=str(clone), capture_output=True, text=True, errors="replace"))
                else:
                    row(what, "not tried", why)
            elif what == "registry":
                r = subprocess.run([py, "shared/bin/kit-commands", "check", "--root", "."], cwd=str(clone), env=clean_env(home), capture_output=True, text=True, errors="replace")
                if r.returncode == 0:
                    r = subprocess.run([py, "shared/bin/kit-commands", "contracts", "--root", "."], cwd=str(clone), env=clean_env(home), capture_output=True, text=True, errors="replace")
                did(what, r)
            elif what == "standalone":
                alone = top / "alone"
                shutil.copytree(clone / "shared/ppmx", alone / "ppmx")
                names = sorted(p.stem for p in (alone / "ppmx").glob("*.py") if p.stem not in ("__init__", "__main__"))
                did(what, subprocess.run([py, "-c", "import importlib\n" + "\n".join(f"importlib.import_module('ppmx.{n}')" for n in names)], cwd=str(alone), env=clean_env(home),
                                         capture_output=True, text=True, errors="replace"), f"{len(names)} modules")
            elif what == "installs":
                import kit_twoinstalls
                for name, state, detail in kit_twoinstalls.compare(clone, commit, since(git, commit), top, clean_env(home)):
                    row(name, state, detail)
            elif what == "tests":
                tests(what, py, "--as-scheduled", KIT_TEST_READERS="all")   # 1.9.12: every form of every command heard, where the suite hears a sample
            elif what == "oldest":
                old = oldest_python()
                if old:
                    tests(what, old, PATH=os.pathsep.join([str(_shim(top, old)), os.environ.get("PATH", "")]))
                else:
                    row(what, "not tried", "there's no Python 3.8 here: uv python install 3.8, or KIT_PY38 names one")
            elif what == "windows":
                loc, files = western(), windows_files(clone)
                if loc and files:
                    tests(what, py, *[x for f in files for x in ("--only", f)], LC_ALL=loc, KIT_TEST_LOCALE="1", PYTHONCOERCECLOCALE="0",
                          KIT_WINLIKE_CODEPAGE="cp1252", PYTHONPATH=str(clone / ".github/scripts/winlike"))
                else:
                    row(what, "not tried", "this computer has no Western European locale" if files else "the workflow names no files for it")
            elif what == "ways":
                for name, state, detail in other_ways(clone, home, top, py, since(git, commit)):
                    row(name, state, detail)
    finally:
        awake.done()
        shutil.rmtree(top, ignore_errors=True)
    return {"commit": commit, "rows": rows, "ok": not any(s == "FAILED" for _w, s, _d in rows), "whole": set(todo) == set(ALL) and all(s == "ok" for _w, s, _d in rows)}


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
    if a.json:
        print(json.dumps(got, indent=1))
    else:
        skipped = [w for w, s, _d in got["rows"] if s == "not tried"]
        print(f"kit-release: {got['commit'][:7]} " + ("passes" if got["ok"] else "does NOT pass") + (f"; not tried here: {', '.join(skipped)}" if skipped else "")
              + ("" if got["whole"] or not got["ok"] or skipped else "; that wasn't all of it") + ".")
    return 0 if got["ok"] else 1
