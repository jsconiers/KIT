"""kit_twoinstalls: installs of one version that should match (1.10), for `kit-release check`.

  compare(clone, commit, old, top, env, say)   Kit as COMMIT has it, put in four ways, each in a made-up home of its own under TOP:
        once                         by the installer, on a computer that never had Kit: what the others are held to
        twice                        by the installer, and then again over it
        upgraded                     the release before (OLD, a tag) by its own installer, then `kit-update --files`, and its rules
        reinstalled                  the release before, with this one's installer over it, as `kit-update --reinstall` does
    [(way, "ok" | "FAILED" | "not tried", detail)], a row for each but the first. Every file, link and program's mark in the home is
    compared. A home's own path and a date are evened out first; any other difference is explained by a line of WHY, or fails the check
  differences(way, a, b)             (the ones WHY doesn't explain, the reasons for the rest) between two homes

It starts installers, so only in homes it made itself, and only on a Mac. Nothing is sent or fetched. Standard library only.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

IN = "Claude/Agents/kit/"
UPGRADES = ("upgraded", "reinstalled")
# (the ways it's true of, the files, why they differ). A file here is one that says how Kit got in, never one that says what Kit is.
WHY = [
    (("twice", *UPGRADES), rf"{IN}\.install/(?:backups|snapshots|undo)(?:/.*)?", "what was kept before each change"),
    (("twice", *UPGRADES), rf"{IN}\.install/state/(?:shown|permission-changes\.json)(?:/.*)?", "which rules each install added"),
    (UPGRADES, rf"{IN}briefs/kit-release-notes\.md", "what's new since the release before"),
    (("upgraded",), rf"{IN}\.install/halfway(?:/\.gitignore)?", "the folder of an update's note while it's under way"),
    (("upgraded",), rf"{IN}\.install/state/first-run\.json", "its first run is still to come"),
    (("upgraded",), rf"{IN}\.install/tests/[^/]+", "tests that 1.9.13 and earlier copied along"),
    (("upgraded",), rf"{IN}\.install/DEPENDENCIES\.md", "a manual an update brings and the installer doesn't"),
    (("upgraded",), rf"{IN}briefs/policy-drift\.json", "the rule check's last answer, from before the update's rules"),
]
RULES = (".claude/settings.json", IN + ".install/manifest.json")      # lists of rules, which mean the same in any order
CONFIG = IN + ".install/shared/morning/config"
EXAMPLE_NAME = b'OWNER_NAME="Alex"'                    # what the settings' example called everybody before 1.10.2
DATES = re.compile(rb"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d)?)?|\d\d-[A-Z][a-z]{2}-\d{4}")


def _what(p, home):
    if p.is_symlink():
        return "a link to " + os.readlink(str(p)).replace(str(home), "~")
    if p.is_dir():
        return "a folder"
    raw = p.read_bytes().replace(str(home).encode(), b"~")
    if p.name == "VERSION.json":                         # what was in before it is each home's own
        d = json.loads(raw.decode("utf-8"))
        raw = json.dumps([d.get("version"), d.get("commit")]).encode()
    if p.relative_to(home).as_posix() in RULES:
        raw = json.dumps(_any_order(json.loads(raw.decode("utf-8"))), sort_keys=True).encode()
    return bool(p.stat().st_mode & 0o111), DATES.sub(b"DATE", raw)


def _any_order(d):
    """D with each list of words in it sorted: nothing of a list is lost, one that has a rule more still differs."""
    if isinstance(d, dict):
        return {k: _any_order(v) for k, v in d.items()}
    if isinstance(d, list):
        return sorted(d) if all(isinstance(x, str) for x in d) else [_any_order(x) for x in d]
    return d


def _yours(f, a, b):
    """Why an update left a file as it did, by what the two hold, or None. The settings are yours, so one that's new isn't written into them: it
    goes by its default until you set it, and so does the name the example gave before 1.10.2 (the installer says to set your own). That holds
    only when what's there is the fresh file with some new lines not in it."""
    if not (isinstance(a, tuple) and isinstance(b, tuple)):
        return None
    if f == CONFIG:
        fresh, mine = iter(a[1].splitlines()), b[1].splitlines()
        return "a new setting isn't written into yours" if a[0] == b[0] and all(line in fresh for line in mine if line != EXAMPLE_NAME) else None
    return "a script in platform/ that an update marks as a program" if f.startswith(IN + ".install/platform/") and a[1] == b[1] and a[1][:2] == b"#!" else None


def tree(home):
    home, out = pathlib.Path(home), {}
    for d, folders, files in os.walk(str(home)):
        folders[:] = [x for x in folders if x != "__pycache__"]
        for n in folders + files:
            p = pathlib.Path(d) / n
            out[p.relative_to(home).as_posix()] = _what(p, home)
    return out


def differences(way, a, b):
    a, b, bad, why = tree(a), tree(b), [], []
    for f in sorted(set(a) | set(b)):
        if a.get(f) == b.get(f):
            continue
        reason = next((w for ways, rx, w in WHY if way in ways and re.fullmatch(rx, f)), None) or (_yours(f, a.get(f), b.get(f)) if way == "upgraded" else None)
        if reason is None:
            bad.append(f + (" is missing" if f not in b else " is extra" if f not in a else " differs"))
        elif reason not in why:
            why.append(reason)
    return bad, why


class Failed(Exception):
    pass


def compare(clone, commit, old, top, env, say=lambda _x: None):
    ways = ("twice", *UPGRADES)
    if sys.platform != "darwin":
        return [(w, "not tried", "the installer here is the Mac's") for w in ways]
    if not (pathlib.Path(clone) / "platform/mac/install.sh").is_file():
        return [(w, "not tried", "this copy has no installer") for w in ways]
    top = pathlib.Path(top) / "two"
    top.mkdir()

    def run(what, home, *cmd, **more):
        r = subprocess.run([str(x) for x in cmd], env=dict(env, HOME=str(home), USERPROFILE=str(home), **more), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
        if r.returncode:
            raise Failed(f"{what} stopped: " + " / ".join((r.stdout + r.stderr).strip().splitlines()[-3:])[:300])
        return r.stdout

    def installer(source, way):
        home = top / way
        home.mkdir(exist_ok=True)
        say(f"    {way}: {'the release before' if source == before else 'the installer'}")
        run("the installer", home, "bash", source / "platform/mac/install.sh")
        return home

    git = lambda *a: run("git", top, "git", *a, EMAIL="tests@example.com")  # noqa: E731
    now, before, far, rows = top / "now", top / "before", top / "far.git", []
    try:
        for d, ref in ((now, commit), (before, old)):
            if ref:
                git("clone", "-q", "--no-hardlinks", clone, d)
                git("-C", d, "checkout", "-q", "-B", "main", ref)
        once = installer(now, "once")
    except (Failed, OSError) as e:
        return [(w, "FAILED", str(e)) for w in ways]
    for way in ways:
        if way in UPGRADES and not old:
            rows.append((way, "not tried", "there's no release before this one"))
            continue
        try:
            home = installer(before if way in UPGRADES else now, way)
            if way == "upgraded":
                git("clone", "-q", "--bare", now, far)
                git("-C", before, "remote", "set-url", "origin", far)
                git("-C", before, "fetch", "-q", "origin")
                git("-C", before, "branch", "-q", "--set-upstream-to=origin/main", "main")
                tool = home / IN / ".install/shared/bin/kit-update"
                run("the update", home, sys.executable, tool, "--files", "--apply", "--yes", KIT_REPO=str(before))
                run("the update's rules", home, sys.executable, tool, "--files", "--rules", "--yes", KIT_REPO=str(before))
            else:
                installer(now, way)
            bad, why = differences(way, once, home)
            rows.append((way, "FAILED" if bad else "ok", f"{len(bad)} not explained: {', '.join(bad[:5])}" + (" and more" if len(bad) > 5 else "") if bad else
                         "the same" + (f" but for {'; '.join(why)}" if why else "")))
        except (Failed, OSError, ValueError) as e:
            rows.append((way, "FAILED", str(e)))
    shutil.rmtree(str(top), ignore_errors=True)
    return rows
