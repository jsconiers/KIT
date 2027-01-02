#!/usr/bin/env python3
"""1.10, updates: one that was cut off, going back, the first run after one, missed runs, section times, and release checks that really ran.
Made-up Kits, clones and logs in a temporary folder; nothing is sent, installed or pushed."""
import datetime as dt
import errno
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parents[1]
SHARED, BIN = HERE / "shared", HERE / "shared/bin"
sys.path.insert(0, str(SHARED))
sys.path.insert(0, str(HERE / "tests"))
for k in [k for k in os.environ if k.startswith(("KIT_", "UPDATE_", "RELEASE_")) or k == "XPC_SERVICE_NAME"]:
    del os.environ[k]
import kit_attempts  # noqa: E402
import kit_firstrun as fr  # noqa: E402
import kit_halfway  # noqa: E402
import kit_missed  # noqa: E402
import kit_mornings  # noqa: E402
import kit_targeted as kt  # noqa: E402
import kit_updating as ku  # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-updates-")).resolve()
fails = passed = 0


def ok(cond, what, more=""):
    global fails, passed
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f"\n     {str(more)[-900:]}"))
    fails, passed = fails + (not cond), passed + bool(cond)


def put(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def load(name, p):
    loader = importlib.machinery.SourceFileLoader(name, str(p))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


def env_of(home, **more):
    return dict(os.environ, HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                GIT_AUTHOR_NAME="Pat", GIT_AUTHOR_EMAIL="pat@example.com", GIT_COMMITTER_NAME="Pat", GIT_COMMITTER_EMAIL="pat@example.com", PYTHONDONTWRITEBYTECODE="1", **more)


def git(repo, *a):
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(repo), *a], capture_output=True, encoding="utf-8", errors="replace", env=env_of(TMP))
    if r.returncode:
        raise SystemExit(f"git {a}: {r.stderr}")
    return r.stdout.strip()


# ---------------------------------------------------------------- a clone of two versions, and a Kit with the first
N = [0]


def world():
    """(home, kit, clone, the first version's commit): Kit 1.0.0 in, and 1.1.0 on GitHub, with a file changed and a command added."""
    N[0] += 1
    home = TMP / f"w{N[0]}"
    kit, far, clone = home / "Claude/Agents/kit", home / "far.git", home / "clone"
    inst = kit / ".install"
    shutil.copytree(SHARED, clone / "shared", ignore=shutil.ignore_patterns("__pycache__"))
    put(clone / "shared/zz_alpha.py", "X = 1\n")
    put(clone / "VERSION", "1.0.0\n")
    put(clone / "CHANGELOG.md", "# Changelog\n\n## [1.0.0] - 2026-01-01\n\n### Added\n- The start.\n")
    put(clone / "kit/KIT.md", "# Kit\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(clone)], check=True, env=env_of(home))
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(far)], check=True, env=env_of(home))
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "1.0.0")
    git(clone, "remote", "add", "origin", str(far))
    git(clone, "push", "-q", "-u", "origin", "main")
    first = git(clone, "rev-parse", "HEAD")
    shutil.copytree(clone / "shared", inst / "shared")
    put(inst / "VERSION.json", json.dumps({"version": "1.0.0", "commit": first, "repo": str(clone), "installed": "2026-01-01T08:00:00"}) + "\n")
    put(clone / "VERSION", "1.1.0\n")
    put(clone / "CHANGELOG.md", "# Changelog\n\n## [1.1.0] - 2026-02-01\n\n### Added\n- More.\n\n## [1.0.0] - 2026-01-01\n\n### Added\n- The start.\n")
    put(clone / "shared/zz_alpha.py", "X = 2\n")
    put(clone / "shared/zz_beta.py", "Y = 1\n")
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "1.1.0")
    git(clone, "push", "-q", "origin", "main")
    git(clone, "reset", "-q", "--hard", first)
    return home, kit, clone, first


def update(home, clone, *args, **more):
    r = subprocess.run([sys.executable, str(home / "Claude/Agents/kit/.install/shared/bin/kit-update"), *args], capture_output=True, encoding="utf-8", errors="replace",
                       stdin=subprocess.DEVNULL, env=env_of(home, KIT_REPO=str(clone), **more), timeout=120)
    return r.returncode, r.stdout + r.stderr


def now_in(kit):
    inst = kit / ".install"
    a = inst / "shared/zz_alpha.py"
    return (json.loads((inst / "VERSION.json").read_text(encoding="utf-8"))["version"], a.read_text(encoding="utf-8").strip(), (inst / "shared/zz_beta.py").exists(),
            (kit / fr.STATE).exists(), bool(kit_halfway.get(kt.JOB, kit)), (kit / ku.NOTES).exists())


OLD, NEW = ("1.0.0", "X = 1", False, False, False, False), ("1.1.0", "X = 2", True, True, False, True)
CUT = """
import os, sys
sys.path.insert(0, {shared!r})
import kit_version, kit_targeted, kit_firstrun
mod, name = {where!r}.split(".")
m = sys.modules[mod]
real = getattr(m, name)
def stop(*a, **k):
    real(*a, **k)
    os._exit(9)
setattr(m, name, stop)
sys.argv = ["kit-update"] + {args!r}
import runpy
runpy.run_path({tool!r}, run_name="__main__")
"""

print("an update that was cut off (228, 173)")
home, kit, clone, first = world()
ok(now_in(kit) == OLD, "the made-up Kit starts at 1.0.0", now_in(kit))
rc, out = update(home, clone, "--files", "--apply", "--yes")
ok(rc == 0 and now_in(kit) == NEW, "an update nothing stops ends whole, with its first run to come", (rc, out, now_in(kit)))
rc, out = update(home, clone, "--files-back")
ok(rc == 0 and now_in(kit) == OLD, "taken off by hand, nothing waits for its first run, and the next brief won't announce it", (rc, out, now_in(kit)))
rc, out = update(home, clone, "--files", "--apply", "--yes")
ok(rc == 0 and now_in(kit) == NEW, "and it can be put in again", (rc, out, now_in(kit)))

for where in ("kit_version.record", "kit_targeted.settle", "kit_firstrun.note"):
    for way in ("on", "back"):
        home, kit, clone, first = world()
        shared = kit / ".install/shared"
        script = home / "cut.py"
        put(script, CUT.format(shared=str(shared), where=where, args=["--files", "--apply", "--yes"], tool=str(shared / "bin/kit-update")))
        r = subprocess.run([sys.executable, str(script)], capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=env_of(home, KIT_REPO=str(clone)), timeout=120)
        if r.returncode != 9 or not kit_halfway.get(kt.JOB, kit):
            ok(False, f"the made-up power cut after {where}", (r.returncode, r.stdout, r.stderr))
            continue
        said = ku.state(kit)
        if way == "on":
            ok(said["step"] == "recorded" and "after Kit 1.1.0 was recorded" in said["said"], f"cut off after {where}: it says the new version is on record, not the old", said)
            rc, out = update(home, clone, "--files", "--apply", "--yes")
            ok(rc == 0 and now_in(kit) == NEW and not ku.state(kit)["said"], "  the update run again is whole, first run and all", (rc, out, now_in(kit)))
            rc, out = update(home, clone, "--files-back")
            ok(rc == 0 and now_in(kit) == OLD, "  and going back from that goes all the way", (rc, out, now_in(kit)))
        else:
            rc, out = update(home, clone, "--files-back", said["name"])
            ok(rc == 0 and now_in(kit) == OLD, "  or it goes back whole, the version with it", (rc, out, now_in(kit)))

home, kit, clone, first = world()
put(home / "wrong.py", CUT.format(shared=str(kit / ".install/shared"), where="kit_version.record", args=["--files", "--apply", "--yes"], tool=str(kit / ".install/shared/bin/kit-update"))
    .replace("    real(*a, **k)\n    os._exit(9)", f"    got = real(*a, **k)\n    open({str(kit / '.install/shared/zz_alpha.py')!r}, 'w').write('X = (\\n')\n    return got"))
r = subprocess.run([sys.executable, str(home / "wrong.py")], capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=env_of(home, KIT_REPO=str(clone)), timeout=120)
got = now_in(kit)
ok(r.returncode == 1 and "zz_alpha.py didn't read back as it was written" in r.stdout and "zz_alpha.py" in r.stdout.split("changed since")[-1] and got[0] == "1.0.0" and not got[2:][0] and not any(got[3:]),
   "each file is read again before an update is called done; one that isn't as written stops it, and the rest goes back", (r.returncode, r.stdout[-900:], r.stderr[-300:], got))

print("copies and notes (228)")


def small(name):
    kit_ = TMP / name / "kit"
    put(kit_ / "a.txt", "old a\n")
    put(kit_ / "b.txt", "old b\n")
    return kit_, [{"path": n, "to": str(kit_ / n), "kind": "package", "had": kt.sha(kt.read(kit_ / n)), "new": b"new\n", "exec": False, "what": "copy", "why": ""} for n in ("a.txt", "b.txt")]


k, rows = small("nomark")
put(k / ".install/halfway", "a file where the notes' folder goes\n")
try:
    kt.apply(rows, k)
    got = "went ahead"
except kt.Stop as e:
    got = str(e)
ok("no file was changed" in got and (k / "a.txt").read_text() == "old a\n" and not list((k / kt.BACKUPS).glob("update-*")), "with nowhere to note an update, none is begun", got)
k, rows = small("noback")
name = kt.apply(rows, k)["backup"]
shutil.rmtree(k / ".install/halfway", ignore_errors=True)
put(k / ".install/halfway", "in the way\n")
try:
    kt.put_back(k)
    got = "went ahead"
except kt.Stop as e:
    got = str(e)
ok("none was" in got and (k / "a.txt").read_text() == "new\n" and (k / "b.txt").read_text() == "new\n", "nor is one taken off: every file stays the new version's", got)

k = TMP / "ages/kit"
for n in ("", "-2", "-9", "-10", "-11"):
    put(k / kt.BACKUPS / f"update-20261230-090000{n}" / "files.json", json.dumps({"files": []}))
ok(kt.look_back(k)[0].name.endswith("-11"), "the eleventh update in one second is newer than the ninth", kt.look_back(k)[0].name)
kt.prune(k, 2)
ok(sorted(p.name[-3:] for p in (k / kt.BACKUPS).iterdir()) == ["-10", "-11"], "and the oldest are the ones cleared away", sorted(p.name for p in (k / kt.BACKUPS).iterdir()))
kt.prune(k, 1, but="update-20261230-090000-10")
ok(len(list((k / kt.BACKUPS).iterdir())) == 2, "never the one just made")

if os.name != "nt":
    k = TMP / "links/kit"
    for n in ("kit-one", "kit-two"):
        put(k / ".install/shared/bin" / n, "#!/bin/sh\n")
    put(k / kt.BACKUPS / "update-20261230-090000/files.json", json.dumps({"files": []}))
    real_link = pathlib.Path.symlink_to
    try:
        pathlib.Path.symlink_to = lambda self, to, *a: (_ for _ in ()).throw(OSError(errno.EACCES, "Permission denied")) if self.name == "kit-two" else real_link(self, to, *a)
        bad = []
        made, other = kt.links(k, TMP / "links", ["kit-one", "kit-two"], "update-20261230-090000", bad)
    finally:
        pathlib.Path.symlink_to = real_link
    ok(made == ["kit-one"] and bad and "kit-two" in bad[0], "one link that can't be made doesn't stop the update; it's named", (made, bad))
    shutil.rmtree(k / ".install/shared/bin")
    kt.put_back(k)
    ok(not os.path.lexists(str(TMP / "links/.local/bin/kit-one")), "and going back takes the one that was made away")

print("the first run (228, 229)")


def waits(name, parts, **more):
    k_ = TMP / name / "kit"
    put(k_ / fr.STATE, json.dumps(dict({"version": "2.0.0", "was": "1.9.0", "backup": "update-1", "at": "2026-12-01T09:00:00", "before": {"morning": parts}}, **more)))
    return k_


OKS = {"a": "ok", "b": "ok", "c": "ok", "d": "ok"}
real_parts = fr.parts
try:
    seen_now = {}
    fr.parts = lambda *a, **kw: dict(seen_now)
    k = waits("three", OKS)
    seen_now.update({"a": "failed"})
    one = fr.after(k, "morning", lambda n: (True, ""), lambda w: "", "on", "2026-12-02")
    ok("Everything else ran" not in one and (k / fr.STATE).exists() and "3 more parts" in (k / fr.NOTICE).read_text(encoding="utf-8"), "one part failed and three left nothing: it keeps watching", one)
    seen_now.clear()
    seen_now.update({"b": "ok", "c": "ok"})
    two = fr.after(k, "morning", lambda n: (True, ""), lambda w: "", "on", "2026-12-03")
    ok("this time: d)" in two and (k / fr.STATE).exists(), "the next run fills in two of them, and the last is still waited for", two)
    seen_now.clear()
    seen_now.update({"d": "ok", "a": "ok"})
    three = fr.after(k, "morning", lambda n: (True, ""), lambda w: "", "on", "2026-12-04")
    ok("every part that worked before still works" in three and not (k / fr.STATE).exists(), "when all have been seen, and the one that failed works again, it's settled", three)
    gone = []
    k = waits("bad", OKS)
    seen_now.clear()
    seen_now.update({"a": "failed", "b": "failed", "c": "failed"})
    fr.after(k, "morning", lambda n: gone.append(n) or (True, ""), lambda w: "", "on", "2026-12-02")
    ok(gone == ["update-1"], "three that fail in one run still go back at once, a missing fourth or not", gone)
finally:
    fr.parts = real_parts
k = waits("retry", OKS, going_back={"at": "2026-12-02T08:00:00", "why": "a, b, c", "tries": 1})
gone = []
back = lambda n: gone.append(n) or (True, "")  # noqa: E731
one = fr.after(k, "morning", back, lambda w: "two visits", "on", "2026-12-03")
ok(not gone and "two visits" in one and "two visits" in fr.waiting(k), "a cut-off going back asks again what the older version can't read, and waits", (gone, one))
fr.after(k, "morning", back, lambda w: "", "on", "2026-12-04")
ok(gone == ["update-1"], "and finishes once nothing would be lost", gone)
k = waits("stay", OKS, going_back={"at": "x", "why": "a", "tries": 1, "lost": "two visits"})
ok(fr.stay(k) == "2.0.0" and not (k / fr.STATE).exists() and fr.stay(k) == "", "or you keep the version, and it's dropped")
k = waits("forget", OKS)
ok(not fr.forget(k, "update-2") and (k / fr.STATE).exists() and fr.forget(k, "update-1") and not (k / fr.STATE).exists(), "taking off another update leaves this one's wait alone")

print("missed runs (230)")
DAY = dt.date(2026, 12, 30)
stamp = lambda h, m: f"Wed Dec 30 {h:02}:{m:02}:00 EST 2026"  # noqa: E731


def log(k_, *lines):
    put(k_ / f".install/logs/{DAY}.log", "".join(f"== {w} {t}\n" for w, t in lines))


k = TMP / "tests/kit"
log(k, (stamp(5, 30), "start morning [Test]"), (stamp(5, 40), "end morning rc=0"))
ok(kit_attempts.said(k, DAY, "morning") == [], "a test run's lines aren't the morning's", kit_attempts.said(k, DAY, "morning"))
log(k, (stamp(5, 30), "start morning [Test]"), (stamp(5, 40), "end morning rc=0"), (stamp(8, 0), "morning run skipped: Kit is paused"))
ok(len(kit_attempts.said(k, DAY, "morning")) == 1, "a real skip after one still is")
log(k, (stamp(5, 30), "start morning [Test]"), (stamp(8, 0), "start morning "), (stamp(8, 9), "end morning rc=0"))
ok(kit_attempts.said(k, DAY, "morning") == ["start morning "], "and so is a real run after a test that never ended", kit_attempts.said(k, DAY, "morning"))

now = dt.datetime(2026, 12, 30, 8, 15)
for bad, good in (("soon", False), (42, False), (None, False), ({"a": 1}, False), ("2027-05-01T08:00:00", False), ("2026-12-30T08:01:00", True), ("2026-12-30T08:01:00Z", False)):
    got = kit_missed._first_seen(bad, now)
    ok((got == dt.datetime(2026, 12, 30, 8, 1)) if good else got is None or isinstance(got, dt.datetime) and got.tzinfo is None, f"first missed at {bad!r}: read, or counted from now", got)

pwsh = shutil.which("pwsh")
ps1 = HERE / "platform/windows/morning/run.ps1"
if pwsh and ps1.is_file():
    text = ps1.read_text(encoding="utf-8")
    fn = text[text.index("function Read-Config"):]
    fn = fn[:fn.index("\n}") + 2]
    put(TMP / "cfg/config", 'SKIP_DAYS="1"\nskip_days="2"\n')
    r = subprocess.run([pwsh, "-NoProfile", "-Command", fn + f"\n$c = Read-Config '{TMP / 'cfg/config'}'\nWrite-Output $c['SKIP_DAYS'] $c['skip_days'] $c.ContainsKey('Skip_Days')"], capture_output=True, encoding="utf-8", timeout=120)
    ok(r.stdout.split() == ["1", "2", "False"], "the Windows runner reads a setting's name letter for letter", (r.stdout, r.stderr))
else:
    print("skip the Windows runner's settings: no pwsh here")

print("section times (231)")
k = TMP / "sections/kit"
row = lambda at, s, ms, run=None: json.dumps(dict({"at": f"2026-12-30T{at}", "section": s, "status": "ok", "run_ms": ms}, **({"run": run} if run else {})))  # noqa: E731
morning = {"day": "2026-12-30", "from": "2026-12-30T07:20:00", "to": "2026-12-30T08:10:00"}
f = k / ".install/logs/sections.jsonl"
put(f, "\n".join([row("07:05:00", "errands", 800000), row("08:01:00", "errands", 2000), row("09:00:00", "errands", 900000), "damaged", "[]", json.dumps({"at": 4})]) + "\n")
ok(kit_mornings.sections(k, [morning]) == [("errands", 2.0)], "rows from before 1.10 count by time: not the failed first try's, nor one after the end", kit_mornings.sections(k, [morning]))
put(f, "\n".join([row("08:01:00", "errands", 2000, "morning-20261230-080000"), row("08:02:00", "errands", 700000), row("08:03:00", "errands", 600000, "weekly-20261230-080000")]) + "\n")
ok(kit_mornings.sections(k, [morning]) == [("errands", 2.0)], "rows that name their run count by it", kit_mornings.sections(k, [morning]))
ok(kit_mornings.sections(k, []) == [], "no good morning, nothing timed")
prep = load("kit_briefprep_1110", BIN / "kit-briefprep")
ok('KIT_RUN_ID' in (BIN / "kit-briefprep").read_text(encoding="utf-8") and prep, "and the brief's prep writes the run's name")

print("release checks that really ran (232)")
rel = load("kit_release_1110", BIN / "kit-release")
R = lambda name, status="completed", concl="success": {"name": name, "status": status, "conclusion": concl}  # noqa: E731
V = lambda rows_, need="Checks": rel.jobs_verdict(rows_, need)[0]  # noqa: E731
ok([V([R("Checks")]), V([R("Checks"), R("Nightly", concl="skipped")]), V([R("Checks", concl="skipped")]), V([R("Checks", concl="neutral")]), V([R("Nightly")]), V([R("Nightly", concl="skipped")], ""),
    V([R("Checks", "in_progress", "")]), V([R("Checks", concl="failure")]), V([]), V(None)]
   == ["passed", "passed", "incomplete", "incomplete", "incomplete", "incomplete", "running", "failed", "none", "unknown"], "passed means the checks ran and succeeded, not that nothing failed")
home, kit, clone, first = world()
put(clone / ".github/workflows/checks.yml", "name: Checks\non: push\n")
git(clone, "add", "-A")
git(clone, "commit", "-qm", "checks")
ok(rel.jobs_needed(clone, "HEAD") == "Checks" and rel.jobs_needed(clone, first) == "", "the workflow a release waits for is the one its own commit has", rel.jobs_needed(clone, "HEAD"))
keep = rel.jobs_rows
try:
    rel.jobs_rows = lambda *a: [R("Nightly")]
    try:
        rel.jobs_gate(clone, {"repo": "acme/kit"}, "HEAD", "9.9.9")
        got = "went on"
    except rel.Stop as e:
        got = str(e)
    ok("Checks hasn't run" in got and "nothing was pushed" in got, "main doesn't move on another workflow's pass", got)
finally:
    rel.jobs_rows = keep

print("a clock put forward or back (187)")
import kit_runs  # noqa: E402

k = TMP / "clock/kit"
lock = k / ".install/logs/.run.lock"
for n, text in (("pid", str(os.getpid())), ("mode", "morning"), ("shares", "all")):
    put(lock / n, text + "\n")
import time  # noqa: E402

real = kit_runs._program
try:
    for age, began, what, want in ((4 * 3600, 0, "/bin/zsh /k/run.sh morning", True), (4 * 3600, 5000, "/bin/zsh /k/run.sh morning", False), (4 * 3600, 0, "/usr/bin/vim", False), (4 * 3600, None, None, False),
                                   (60, 0, "/bin/zsh /k/run.sh morning", True)):
        since = int(time.time()) - age
        put(lock / "started", f"{since}\n")
        kit_runs._program = lambda pid: (None if began is None else since + began, what)
        ok((len(kit_runs.going(k)) == 1) == want and kit_runs.held(lock) == want, f"a lock {age // 60} minutes old by the clock, its program {what!r} begun {began} s after: {'kept' if want else 'cleared'}")
finally:
    kit_runs._program = real
put(k / f".install/logs/{DAY}.morning.catchup.1", json.dumps({"at": "2026-12-30T09:30:00", "ok": False, "why": "x"}))
at = lambda h, m: dt.datetime(2026, 12, 30, h, m)  # noqa: E731
got = [kit_missed.may_try(k, "morning", DAY, at(8, 31))[0], kit_missed.may_try(k, "morning", DAY, at(9, 31))[0]]
ok(got == [2, 0], "a last try that's still to come, by a clock put back, doesn't hold the next one up; a minute-old one does", got)
fall = lambda t, z: f"Sun Nov  1 {t} {z} 2026"  # noqa: E731
f = k / ".install/logs/2026-11-01.log"
put(f, "".join(f"== {w} {t}\n" for w, t in ((fall("01:55:00", "EDT"), "morning: waiting for another run (weekly)"), (fall("01:05:00", "EST"), "start morning "), (fall("01:15:00", "EST"), "end morning rc=0"))))
a = kit_attempts.attempts(k, "2026-11-01", "morning")[0]
ok(a["waited"] == 10 and kit_attempts.apart(a["start"], a["end"]) == 600, "an hour put back while it waited: ten minutes, not -50", a["waited"])
put(f, "".join(f"== {w} {t}\n" for w, t in (("11/1/2026 1:55:00 AM", "start morning "), ("11/1/2026 1:05:00 AM", "end morning rc=0"))))
a = kit_attempts.attempts(k, "2026-11-01", "morning")[0]
ok(a["end"] and kit_attempts.apart(a["start"], a["end"]) == 0, "a line that names no zone is still read, and never gives less than nothing", a)

run_sh = HERE / "platform/mac/morning/run.sh"
if shutil.which("zsh") and run_sh.is_file() and os.name != "nt":
    text = run_sh.read_text(encoding="utf-8")
    fn = text[text.index("lock_stale() {"):]
    fn = fn[:fn.index("\n}") + 2]
    put(lock / "started", f"{int(time.time()) - 4 * 3600}\n")
    got = []
    for answer in (0, 1):
        put(k / ".install/shared/kit_runs.py", f"import sys\nsys.exit({answer} if sys.argv[1] == 'held' else 1)\n")
        got.append(subprocess.run(["zsh", "-c", f"KIT={str(k)!r}; LOCKDIR={str(lock)!r}\n{fn}\nlock_stale"], env=env_of(TMP)).returncode)
    ok(got == [1, 0], "the Mac runner keeps an old lock whose run is plainly going, and clears any other", got)
else:
    print("skip the Mac runner's lock: no zsh here")

print("installs that should match (162)")
import kit_twoinstalls as two  # noqa: E402
# the owner's name an update writes into new lines: the settings', never the example's (1.10.1)
upd = load("kit_update_named", SHARED / "bin/kit-update")
upd.INSTALL = pathlib.Path(tempfile.mkdtemp(prefix="kit-named-"))
named = []
for line in ('OWNER_NAME="Alex"', 'OWNER_NAME="Rosa Lind"', ""):
    put(upd.INSTALL / "shared/morning/config.example", 'OWNER_NAME="Alex"\n')
    put(upd.INSTALL / "shared/morning/config", line + "\n")
    was = os.environ.pop("KIT_OWNER", None)
    named.append((upd.owner_name(), upd.owner_env().get("KIT_OWNER")))
    if was is not None:
        os.environ["KIT_OWNER"] = was
ok(named == [("", None), ("Rosa Lind", "Rosa Lind"), ("", None)], "an update calls the owner what the settings say, and leaves the example's own name to the installer's way of asking", named)
shutil.rmtree(upd.INSTALL, ignore_errors=True)

for name, extra in (("once", ""), ("same", ""), ("off", "changed")):
    h = TMP / "homes" / name
    put(h / two.IN / ".install/VERSION.json", json.dumps({"version": "2.0.0", "commit": "c", "installed": f"2026-12-30 0{len(name)}:00", "history": [name]}))
    put(h / two.IN / "QUEUE.md", f"made 30-Dec-2026 in {h}\n{extra}")
    put(h / two.IN / ".install/state/alerts.json", "{}")
    put(h / two.IN / ".install/state/first-run.json", "{}") if name == "same" else None
O, S_, F_ = (TMP / "homes" / x for x in ("once", "same", "off"))
ok(two.differences("upgraded", O, S_) == ([], ["its first run is still to come"]), "two homes that differ by path, time and how Kit got in match, with the reason", two.differences("upgraded", O, S_))
ok(two.differences("twice", O, S_)[0] == [two.IN + ".install/state/first-run.json is extra"], "what's right after an upgrade isn't after two installs", two.differences("twice", O, S_))
ok(two.differences("twice", O, F_)[0] == [two.IN + "QUEUE.md differs"], "and a file that differs for no known reason is named")
CONF = two.IN + ".install/shared/morning/config"
for what, fresh, had, bad in (("in another order", ["a", "b"], ["b", "a"], []), ("with one missing", ["a", "b"], ["a"], [".claude/settings.json differs"])):
    put(O / ".claude/settings.json", json.dumps({"permissions": {"ask": fresh}})), put(S_ / ".claude/settings.json", json.dumps({"permissions": {"ask": had}}))
    ok(two.differences("upgraded", O, S_)[0] == bad, f"the same rules {what}: " + ("no difference" if not bad else "a difference"), two.differences("upgraded", O, S_))
put(S_ / ".claude/settings.json", json.dumps({"permissions": {"ask": ["a", "b"]}}))
for what, fresh, had, bad in (("a new setting left out of yours", "A=1\n# new\nB=2\n", "A=1\n", []), ("a setting that changed", "A=1\nB=2\n", "A=3\n", [CONF + " differs"]), ("one lost", "A=1\n", "A=1\nB=2\n", [CONF + " differs"]),
                              ("the name an earlier example gave everybody", 'OWNER_NAME="Pat"\nA=1\n', 'OWNER_NAME="Alex"\nA=1\n', []),
                              ("a name that's anything else", 'OWNER_NAME="Pat"\nA=1\n', 'OWNER_NAME="Lee"\nA=1\n', [CONF + " differs"])):
    put(O / CONF, fresh), put(S_ / CONF, had)
    ok(two.differences("upgraded", O, S_)[0] == bad, f"the settings: {what}", two.differences("upgraded", O, S_))
put(S_ / CONF, "A=1\n"), put(O / CONF, "A=1\n")
RUN = two.IN + ".install/platform/mac/morning/run.sh"
put(O / RUN, "#!/bin/zsh\n"), put(S_ / RUN, "#!/bin/zsh\n"), os.chmod(S_ / RUN, 0o700), os.chmod(O / RUN, 0o600)
if os.name != "nt":
    ok(two.differences("upgraded", O, S_)[0] == [] and two.differences("twice", O, S_)[0] != [], "a script marked as a program by an update is no difference; by the installer it is", two.differences("upgraded", O, S_))
    put(S_ / RUN, "#!/bin/zsh\nexit\n")
    ok(two.differences("upgraded", O, S_)[0] == [RUN + " differs"], "and one with other lines is")
one = TMP / "targets/kit"
put(one / ".install/tests/evals/a.json", "{}")
bare = kt.targets("tests/test_x.py", one, TMP)
put(one / ".install/tests/kitbase.py", "")
ok(bare == [] and len(kt.targets("tests/test_x.py", one, TMP)) == 1, "an update gives an install Kit's tests only when it has them", bare)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{passed} passed, {fails} failed")
sys.exit(1 if fails else 0)
