#!/usr/bin/env python3
"""Going back, and why (1.9.0): kit-undo, kit-why, what an older version would lose (kit-update --losing), and the targeted update
(kit-update --files): copies checked first, your edits merged or left alone, model lines kept, rules only named, and all of it put
back. Every Kit here is made up, in a throwaway folder; no network."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHARED = ROOT / "shared"
sys.path.insert(0, str(SHARED))
passed, failed = 0, []


def check(ok, what, extra=""):
    global passed
    print(("ok   " if ok else "FAIL ") + what)
    if ok:
        passed += 1
    else:
        failed.append(what)
        print("     " + str(extra)[:1500].replace("\n", "\n     "))


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
home, kit = tmp / "home", tmp / "home/Claude/Agents/kit"
(kit / ".install/shared/morning").mkdir(parents=True)
CFG = kit / ".install/shared/morning/config"
CFG.write_text('OWNER_NAME="Sam"\n', encoding="utf-8")
# A test under launchd carries XPC_SERVICE_NAME, by which kit_undo knows a scheduled run (1.9.2).
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "GIT_", "UNDO", "XPC_"))}
ENV.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(kit), PYTHONIOENCODING="utf-8", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)


def run(tool, *args, env=None, shared=SHARED):
    r = subprocess.run([sys.executable, str(shared / "bin" / tool), *args], capture_output=True, text=True, encoding="utf-8",
                       env={**ENV, **(env or {})}, stdin=subprocess.DEVNULL, timeout=180)
    return r.returncode, r.stdout + r.stderr


# ---- undo
Q = kit / "QUEUE.md"
Q.write_text("# Queue\n\n## Sam\n\n## Kit\n\n## Done\n", encoding="utf-8")
empty = Q.read_bytes()
run("todo", "Buy milk")
one = Q.read_bytes()
run("todo", "Buy bread")
run("kit-touch", "add", "Pat Sample", "--every", "30")
rc, o = run("kit-undo")
check(rc == 0 and o.count("\nU") == 2 and "kit-touch add: touch.json" in o.splitlines()[0], "each command is one entry, newest first", o)
rc, o = run("kit-undo", "last")
check("new, so it's taken away" in o and "Nothing was changed" in o and (kit / "touch.json").exists(), "last only says what it would do", o)
rc, o = run("kit-undo", "last", "--yes")
check(rc == 0 and not (kit / "touch.json").exists(), "a file a command made is taken away again", o)
rc, o = run("kit-undo", "last", "--yes")
check((kit / "touch.json").exists(), "the undo can be undone", o)
run("kit-undo", "last", "--yes")
ids = {e["what"]: e["id"] for e in reversed(json.loads(run("kit-undo", "list", "--all", "--json")[1]))}
newest = next(e["id"] for e in json.loads(run("kit-undo", "list", "--all", "--json")[1]) if e["what"] == "todo")
rc, o = run("kit-undo", newest, "--yes")
check(Q.read_bytes() == one, "an older change by its long ID: the queue before the bread", o)
Q.write_text(Q.read_text(encoding="utf-8") + "\nA line by hand\n", encoding="utf-8")
first = [e["id"] for e in json.loads(run("kit-undo", "list", "--all", "--json")[1]) if e["what"] == "todo"][-1]
rc, o = run("kit-undo", first, "--yes")
check("A line by hand" in Q.read_text(encoding="utf-8") and "--anyway" in o, "a file something changed since is left alone", o)
rc, o = run("kit-undo", first, "--yes", "--anyway")
check(Q.read_bytes() == empty, "--anyway puts it back all the same", o)
if os.name != "nt":
    modes = {p.stat().st_mode & 0o077 for p in (kit / ".install/undo").rglob("*")}
    check(modes == {0}, "the copies are readable only by you", modes)
n = len(json.loads(run("kit-undo", "list", "--all", "--json")[1]))
run("todo", "Quietly", env={"UNDO": "off"})
check(len(json.loads(run("kit-undo", "list", "--all", "--json")[1])) == n, 'UNDO="off" keeps nothing')
run("todo", "From a run", env={"KIT_SCHEDULED": "1"})
check("todo" not in run("kit-undo")[1].splitlines()[0] or n, "a scheduled run's change is listed apart")
rc, o = run("kit-undo", "forget", "all")
check(rc == 0 and "U1" not in run("kit-undo")[1], "forget drops the copies", o)

# ---- why
B = kit / "briefs"
B.mkdir(exist_ok=True)
import datetime as dt  # noqa: E402
day = dt.date.today().isoformat()
(B / "extra-errands.txt").write_text("Errands needed soon\n- Collect the parcel from the depot by Friday\n", encoding="utf-8")
(B / f"{day}.md").write_text("# Morning brief\n\n## Errands needed soon\n\n- Collect the parcel from the depot by Friday\n- Remember your "
                             "umbrella, it looks wet\n", encoding="utf-8")
rc, o = run("kit-why", "parcel from the depot")
check(rc == 0 and "kit-errands" in o and "word for word" in o, "a line traced to the desk that wrote it", o)
rc, o = run("kit-why", "umbrella")
check(rc == 0 and "model" in o, "a line the model added is said to be the model's", o)
rc, o = run("kit-why", "--json", "parcel")
check(json.loads(o)["producer"] == "errands", "--json", o)
check(run("kit-why", "zebra crossing")[0] == 1, "no such line")

# ---- a repository with two releases, and an install of the first
git = shutil.which("git")
repo, origin = tmp / "home/KIT", tmp / "origin.git"


def g(*args, cwd=None):
    r = subprocess.run([git, "-c", "user.email=a@example.com", "-c", "user.name=A", "-c", "commit.gpgsign=false", *args], cwd=str(cwd or repo),
                       capture_output=True, text=True, env=ENV)
    if r.returncode:
        raise SystemExit(f"git {args}: {r.stderr}")
    return r.stdout.strip()


repo.mkdir()
(repo / "shared").mkdir()
shutil.copytree(SHARED, repo / "shared", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "config"))
(repo / "kit/agents").mkdir(parents=True)
(repo / "kit/KIT.md").write_text("# Kit for {{OWNER}}\n\nOne.\n\nTwo.\n\nThree.\n", encoding="utf-8")
(repo / "kit/agents/scout.md").write_text("---\nname: scout\nmodel: small\n---\nLook around.\n", encoding="utf-8")
for n, t in (("alpha.py", "A = 1\n\n\nB = 1\n\n\nC = 1\n"), ("beta.py", "X = 1\n"), ("gone.py", "OLD = 1\n"), ("gone2.py", "OLD = 2\n")):
    (repo / "shared" / n).write_text(t, encoding="utf-8")
(repo / "VERSION").write_text("1.0.0\n")
(repo / "CHANGELOG.md").write_text("# Changelog\n\n## [1.0.0] - 2026-01-01\n\n- First.\n")
g("init", "-q", "-b", "main")
g("config", "core.autocrlf", "false")
g("add", "-A")
g("commit", "-q", "-m", "one")
g("tag", "v1.0.0")
first_sha = g("rev-parse", "HEAD")
g("clone", "-q", "--bare", str(repo), str(origin), cwd=tmp)
g("remote", "add", "origin", str(origin))
g("fetch", "-q", "origin")
shutil.rmtree(kit)
inst = kit / ".install"
shutil.copytree(repo / "shared", inst / "shared")
shutil.copytree(repo / "kit", inst / "kit")
CFG.write_text('OWNER_NAME="Sam"\n', encoding="utf-8")
shutil.copy(repo / "VERSION", inst / "VERSION")
shutil.copy(repo / "CHANGELOG.md", inst / "CHANGELOG.md")
(kit / "agents").mkdir()
(home / ".claude/agents").mkdir(parents=True)
(kit / "KIT.md").write_text("# Kit for Sam\n\nOne.\n\nMine.\n\nTwo.\n\nThree.\n", encoding="utf-8")
for a in (kit / "agents/scout.md", home / ".claude/agents/scout.md"):
    a.write_text("---\nname: scout\nmodel: large\n---\nLook around.\n", encoding="utf-8")
(home / ".claude/settings.json").write_text('{"permissions": {"allow": ["Bash(ls)"]}}', encoding="utf-8")
(inst / "VERSION.json").write_text(json.dumps({"version": "1.0.0", "commit": first_sha, "installed": "2026-01-01 08:00"}))
(inst / "shared/alpha.py").write_text("A = 1\n\n\nB = 1\n\n\nC = 'mine'\n", encoding="utf-8")
(inst / "shared/beta.py").write_text("X = 'mine'\n", encoding="utf-8")
(inst / "shared/gone2.py").write_text("OLD = 'mine'\n", encoding="utf-8")
# the second release, on "GitHub" only
work = tmp / "work"
g("clone", "-q", str(origin), str(work), cwd=tmp)
g("config", "core.autocrlf", "false", cwd=work)
(work / "shared/alpha.py").write_text("A = 2\n\n\nB = 1\n\n\nC = 1\n", encoding="utf-8")
(work / "shared/beta.py").write_text("X = 2\n", encoding="utf-8")
(work / "shared/gone.py").unlink()
(work / "shared/gone2.py").unlink()
(work / "shared/bin/kit-fresh").write_text("#!/usr/bin/env python3\nprint('fresh', {'newfield': 1})\n", encoding="utf-8")
(work / "kit/KIT.md").write_text("# Kit for {{OWNER}}\n\nOne.\n\nTwo.\n\nThree.\n\nFour.\n", encoding="utf-8")
(work / "kit/agents/scout.md").write_text("---\nname: scout\nmodel: small\n---\nLook around, twice.\n", encoding="utf-8")
(work / "VERSION").write_text("1.1.0\n")
(work / "CHANGELOG.md").write_text("# Changelog\n\n## [1.1.0] - 2026-02-01\n\n- Second.\n\n## [1.0.0] - 2026-01-01\n\n- First.\n")
g("add", "-A", cwd=work)
g("commit", "-q", "-m", "two", cwd=work)
g("push", "-q", "origin", "main", cwd=work)


def tree():
    return {p.relative_to(home).as_posix(): p.read_bytes() for base in (kit, home / ".claude") for p in sorted(base.rglob("*"))
            if p.is_file() and "backups" not in p.parts and "undo" not in p.parts and "__pycache__" not in p.parts and "snapshots" not in p.parts
            and not p.name.startswith("kit-release-notes")}


U = dict(ENV)
before = tree()
E2 = {"KIT_REPO": str(repo)}
rc, o = run("kit-update", "--files", env=E2)
check(rc == 0 and "1.0.0 -> 1.1.0" in o and "Nothing changed" in o and tree() == before, "--files says what it would do and changes nothing", o)
check("alpha.py: merged" in o and "beta.py: left as yours" in o and "gone.py: taken away" in o and "gone2.py: kept" in o,
      "a line for each file that isn't a plain copy", o)
rc, o = run("kit-update", "--files", "--apply", env=E2)
check(rc == 1 and tree() == before, "with no one at the keyboard it needs --yes", o)
(inst / "logs/.run.lock").mkdir(parents=True)
rc, o = run("kit-update", "--files", "--apply", "--yes", env=E2)
check(rc == 1 and "run" in o and tree() == before, "not while one of Kit's runs is going", o)
(inst / "logs/.run.lock").rmdir()
rc, o = run("kit-update", "--files", "--apply", "--yes", env=E2)
check(rc == 0 and "1.0.0 -> 1.1.0" in o, "it's done", o)
check((inst / "shared/alpha.py").read_text() == "A = 2\n\n\nB = 1\n\n\nC = 'mine'\n", "your edit and the release's are both there")
check((inst / "shared/beta.py").read_text() == "X = 'mine'\n" and (inst / "shared/beta.py.new").read_text() == "X = 2\n",
      "the same line changed twice: yours stays, the release's is beside it")
check(not (inst / "shared/gone.py").exists() and (inst / "shared/gone2.py").exists(), "a dropped file goes only when it's as it shipped")
live = (kit / "KIT.md").read_text(encoding="utf-8")
check("Mine." in live and "Four." in live and "{{OWNER}}" not in live, "KIT.md keeps your lines and gains the release's", live)
for a in (kit / "agents/scout.md", home / ".claude/agents/scout.md"):
    t = a.read_text(encoding="utf-8")
    check("model: large" in t and "twice" in t and t.count("model:") == 1, f"the agent is updated and keeps its model line ({a.parent.parent.name})", t)
check(json.loads((inst / "VERSION.json").read_text())["version"] == "1.1.0" and (kit / "briefs/kit-release-notes.md").exists(), "the version and the notes")
if os.name != "nt":
    link = home / ".local/bin/kit-fresh"
    check(link.is_symlink() and os.access(link.resolve(), os.X_OK), "a new command is linked and runs", o)
check(json.loads((home / ".claude/settings.json").read_text())["permissions"]["allow"] == ["Bash(ls)"] and "Not done" in o and "add allow" in o,
      "the rules it would add are named, not added", o)
rc, o = run("kit-update", "--losing", "1.0.0", env=E2)
check(rc == 0 and "Nothing in your records" in o, "nothing to lose yet", o)
(kit / "author").mkdir()
(kit / "author/things.json").write_text(json.dumps({"things": [{"newfield": "x"}, {"newfield": "y"}, {"newfield": ""}]}))
rc, o = run("kit-update", "--losing", "1.0.0", env=E2)
check("author:" in o and "newfield (in 2)" in o and "x" not in re.findall(r"\bx\b", o), "a field the older version never heard of, with a count and no value", o)
check(run("kit-update", "--losing", "0.1.0", env=E2)[0] == 1, "a version nobody has a copy of")
rc, o = run("kit-update", "--files", "--rules", "--yes", env=E2)
rules = json.loads((home / ".claude/settings.json").read_text())["permissions"]
check(rc == 0 and "Bash(ls)" in rules["allow"] and len(rules["allow"]) > 50 and rules["ask"], "--rules --yes adds them, yours kept", o)
rc, o = run("kit-update", "--files-back", env=E2)
after = tree()
same = {k for k in before if before[k] != after.get(k) and not k.endswith(("settings.json", "manifest.json"))}
check(rc == 0 and not same and not (inst / "shared/beta.py.new").exists() and not (inst / "shared/bin/kit-fresh").exists(),
      "--files-back: every file as it was", (o, same))
# a file changed between the look and the write stops all of it
import kit_targeted as kt  # noqa: E402
rows = [{"path": "a", "to": str(kit / "KIT.md"), "kind": "live", "had": "0" * 64, "new": b"x", "exec": False, "what": "copy", "why": ""}]
try:
    kt.apply(rows, kit)
    check(False, "a changed checksum stops it")
except kt.Stop as e:
    check("nothing was written" in str(e) and "Mine." in (kit / "KIT.md").read_text(encoding="utf-8"), "a changed checksum stops it", e)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\ngoing back tests: {passed} passed, {len(failed)} failed")
sys.exit(1 if failed else 0)
