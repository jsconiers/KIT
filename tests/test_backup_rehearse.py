#!/usr/bin/env python3
"""Tests the restore rehearsal (kit-backup rehearse, 1.8.42): the newest backup restored into a throwaway folder and
checked against the Kit now (files, the to-do list, the ledgers, the history), counts only; the folder deleted after,
even when the restore fails, and a leftover from one that was cut off cleared; the result noted for the dashboard;
the backup job rehearsing every BACKUP_REHEARSE_DAYS ("off": only when asked); the weekly review's lines (this
week's result, or a failure until one passes). Everything runs in a throwaway folder with a fake Kit.
  python3 tests/test_backup_rehearse.py
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-backup"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-600:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
home = tmp / "home"
kit = home / "kit"
scratch_base = tmp / "t"
scratch_base.mkdir()
GIT = shutil.which("git")


def write(rel, text):
    p = kit / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


write("QUEUE.md", "# Queue\n\n## Pat\n- [ ] Call the roofer\n- [ ] Vendor memo [work]\n- [x] Done thing\n\n"
                  "## Kit\n- [ ] Tidy the brief\n")
write("money/budget.json", json.dumps({"last_id": 2, "records": [{"id": "B1", "amount": 10}, {"id": "B2", "amount": 5}]}))
write("trips/trips.json", json.dumps({"trips": [{"id": "T1", "where": "Somewhere"}]}))
write("church/empty.json", "")                     # unreadable now, and in the backup: the Kit's trouble, not the backup's
write(".install/state/sync.json", json.dumps({"runs": 3}))
write(".install/state/sync.json.prev", json.dumps({"runs": 2}))
write(".install/shared/schema/x.json", json.dumps({"installed": True}))   # an installed file, not a record
write("briefs/audience-morning.json", json.dumps({"sections": []}))     # a brief's output, not a record
write("memory/a.md", "note\n")


def git(*args):
    return subprocess.run([GIT, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=kit,
                          capture_output=True, text=True)


if GIT:
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "one")
    git("commit", "-q", "--allow-empty", "-m", "two")

PHRASE = "purple elephant riverbank"
ENV = dict(os.environ, KIT_DIR=str(kit), HOME=str(home), USERPROFILE=str(home), BACKUP_DIR=str(home / "bk"),
           KIT_TEST_PHRASE=PHRASE, BACKUP_KEY_ENV="KIT_TEST_PHRASE", BACKUP_ENCRYPT="off", PYTHONUTF8="1",
           TMPDIR=str(scratch_base), TEMP=str(scratch_base), TMP=str(scratch_base), BACKUP_REHEARSE_DAYS="off",
           KIT_POWER="ac")          # on battery, the rehearsal rightly waits for the charger
for k in list(ENV):
    if k.startswith("GIT_CONFIG"):
        ENV.pop(k)
STATUS = kit / ".install/logs/backup-status.json"


def bk(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=600,
                       env=dict(ENV, **env))
    return r.returncode, r.stdout + r.stderr


def tree_digest(root):
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith((".install/logs", ".git")) or not p.is_file():
            continue
        h.update(rel.encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def rehearsal():
    return json.loads(STATUS.read_text(encoding="utf-8")).get("rehearsal")


def set_rehearsed(days_ago, okay=True):
    data = json.loads(STATUS.read_text(encoding="utf-8"))
    r = data.get("rehearsal") or {"archive": "kit-backup-20261201-010101.tar.gz", "ok": okay, "files": 1}
    r["at"] = (dt.datetime.now() - dt.timedelta(days=days_ago)).isoformat(timespec="seconds")
    r["ok"] = okay
    if not okay:
        r["problems"] = ["1 ledger came back unreadable"]
    data["rehearsal"] = r
    STATUS.write_text(json.dumps(data), encoding="utf-8")


def leftovers():
    return [p for p in scratch_base.glob("kit-backup-restore-*")]


# ---- a rehearsal of the newest backup -------------------------------------------------------------------------
rc, out = bk()
ok(rc == 0 and "checked" in out and "rehearsal" not in out, "a backup is made, with no rehearsal while it's off", out)
before = tree_digest(kit)
rc, out = bk("rehearse")
ok(rc == 0 and "came back cleanly in a throwaway folder" in out, "kit-backup rehearse restores the newest backup", out)
ok("The to-do list: 3 open items came back (3 open now)." in out, "and counts the open to-dos against now", out)
ok("The ledgers: 3 came back readable, 3 the same as now and 0 changed since the backup; 1 don't read now either"
   in out, "and the ledgers: desks' and Kit's own, not installed files or briefs; one unreadable now as well", out)
if GIT:
    ok("The history: 2 commits" in out and "today's own" in out, "and the history, today's own", out)
ok("BACKUP_REHEARSE_DAYS" in out, "and says when the next one is", out)
ok(not leftovers(), "the throwaway folder is deleted after", leftovers())
ok(tree_digest(kit) == before, "and nothing in the Kit is touched")
r = rehearsal()
ok(r and r["ok"] is True and r["files"] >= 8 and r["ledgers"] == 3 and r["queue"] == 3,
   "the result is noted in backup-status.json for the dashboard", r)
ok("Call the roofer" not in json.dumps(r) and "Somewhere" not in json.dumps(r), "counts only, never contents", r)
rc, out = bk("rehearse", "--json")
ok(rc == 0 and json.loads(out)["report"]["queue_sections"] == {"Pat": 2, "Kit": 1}, "--json has the detail", out)

# ---- the Kit moves on: what changed since the backup ----------------------------------------------------------
write("money/budget.json", json.dumps({"last_id": 3, "records": [{"id": "B1", "amount": 10}, {"id": "B3", "amount": 7}]}))
write("vehicles/log.json", json.dumps({"entries": []}))
write("QUEUE.md", (kit / "QUEUE.md").read_text(encoding="utf-8") + "- [ ] One more\n")
if GIT:
    git("commit", "-qam", "three")
rc, out = bk("rehearse")
ok(rc == 0 and "1 changed since the backup; 1 started since" in out, "a ledger changed and one started since are counted",
   out)
ok("(4 open now)" in out, "and the to-dos open now", out)
if GIT:
    ok("1 behind today's" in out, "and how far the backup's history is behind today's", out)

# ---- the weekly review's lines, and the backup job's own rehearsal --------------------------------------------
rc, out = bk("rehearse", "--brief", BACKUP_REHEARSE_DAYS="30")
ok(rc == 0 and out.startswith("Restore rehearsal\n- Passed on ") and "came back cleanly" in out,
   "the weekly review says how this week's rehearsal went, without running another", out)
at = rehearsal()["at"]
set_rehearsed(10)
rc, out = bk("rehearse", "--brief", BACKUP_REHEARSE_DAYS="30")
ok(rc == 0 and out.strip() == "", "a passed one older than a week, and none due: nothing in the review", out)
rc, out = bk("rehearse", "--auto", BACKUP_REHEARSE_DAYS="30")
ok(rc == 0 and "the next is due in 20 days" in out, "--auto when it isn't due says when it is", out)
set_rehearsed(31)
at = rehearsal()["at"]
rc, out = bk("rehearse", "--brief", BACKUP_REHEARSE_DAYS="30")
ok(rc == 0 and out.strip() == "" and rehearsal()["at"] == at, "the weekly review never rehearses itself", out)
set_rehearsed(38)
rc, out = bk("rehearse", "--brief", BACKUP_REHEARSE_DAYS="30")
ok("The last restore rehearsal was 38 days ago" in out and "kit-backup rehearse runs one now" in out,
   "a rehearsal a week past due is said (the backup job may not be running)", out)
rc, out = bk("rehearse", "--auto", BACKUP_REHEARSE_DAYS="30")
ok(rc == 0 and "came back cleanly" in out and rehearsal()["at"] > at, "--auto rehearses one that's due", out)
set_rehearsed(3)
rc, out = bk(BACKUP_REHEARSE_DAYS="2")
ok(rc == 0 and "kit-backup: restore rehearsal: passed" in out, "the backup job rehearses when it's due", out)
rc, out = bk(BACKUP_REHEARSE_DAYS="2")
ok(rc == 0 and "rehearsal" not in out, "and not again until it's due", out)
set_rehearsed(400)
rc, out = bk(BACKUP_REHEARSE_DAYS="off")
ok(rc == 0 and "rehearsal" not in out, '"off": the backup job never rehearses by itself', out)
rc, out = bk("rehearse", "--brief", BACKUP_REHEARSE_DAYS="off")
ok(rc == 0 and out.strip() == "", '"off": and the weekly review says nothing of an old one', out)

# ---- a backup that doesn't come back cleanly ------------------------------------------------------------------
write("trips/trips.json", "")                        # empty when the backup is made ...
rc, out = bk()
write("trips/trips.json", json.dumps({"trips": []}))  # ... and fixed since, so it's the backup's trouble
rc, out = bk("rehearse")
ok(rc == 1 and "FAILED" in out and "1 ledger came back unreadable" in out and "trips/trips.json" in out,
   "a ledger that came back unreadable fails the rehearsal, and the terminal names it", out)
ok(rehearsal()["ok"] is False and "trips" not in json.dumps(rehearsal()), "the noted result: failed, counts only",
   rehearsal())
set_rehearsed(9, okay=False)
rc, out = bk("rehearse", "--brief", BACKUP_REHEARSE_DAYS="30")
ok(rc == 0 and "FAILED on" in out, "a failed one is said again in the weekly review until one passes", out)

newest = sorted((home / "bk").glob("kit-backup-*.tar.gz"))[-1]
broken = home / "bk" / "broken" / newest.name
broken.parent.mkdir()
data = bytearray(newest.read_bytes())
data[len(data) // 2] ^= 0xFF
broken.write_bytes(bytes(data))
rc, out = bk("rehearse", broken)
ok(rc == 1 and "FAILED" in out, "an archive that doesn't check out fails the rehearsal", out)
ok(not leftovers(), "and its throwaway folder is deleted too", leftovers())

# ---- an encrypted backup --------------------------------------------------------------------------------------
if shutil.which("openssl"):
    time.sleep(1.1)                                   # a backup's name is its second: this one is the newest
    rc, out = bk("--encrypt")
    ok(rc == 0 and "encrypted), checked" in out, "an encrypted backup is made", out)
    rc, out = bk("rehearse")
    ok(rc == 0 and "came back cleanly" in out and ".enc" in out, "and rehearsed with the passphrase", out)
    rc, out = bk("rehearse", KIT_TEST_PHRASE="green meadow lantern")
    ok(rc == 1 and "FAILED" in out and "green meadow" not in out and PHRASE not in out,
       "a wrong passphrase fails the rehearsal, and no passphrase is ever printed", out)

# ---- a throwaway folder left by a rehearsal that was cut off --------------------------------------------------
past = time.time() - 3 * 3600


def folder(name, **who):
    """A folder in the temporary directory, three hours old, with WHO as its owner record (none: no record)."""
    d = scratch_base / name
    (d / "kit").mkdir(parents=True)
    if who:
        (d / "owner.json").write_text(json.dumps(dict({"made_by": "kit-backup rehearse", "kit": str(kit), "at": (
            dt.datetime.now() - dt.timedelta(hours=3)).isoformat(timespec="seconds")}, **who)), encoding="utf-8")
    os.utime(d, (past, past))
    return d


gone = subprocess.Popen([sys.executable, "-c", "pass"])
gone.wait()
old = folder("kit-backup-restore-cutoff", pid=gone.pid)
fresh = folder("kit-backup-restore-running", pid=os.getpid())
# 1.8.43 (review R17): only a rehearsal's own folder is ever cleared
keep = [folder("kit-rehearse-board"), folder("kit-backup-restore-norecord"),
        folder("kit-backup-restore-otherkit", pid=gone.pid, kit="/somewhere/else")]
rc, out = bk("rehearse")
ok(not old.exists(), "a leftover from a rehearsal that was cut off is cleared by the next", out)
ok(fresh.exists(), "one whose rehearsal is still running is left alone, however old")
ok(all(d.exists() for d in keep), "and so are another command's folder, one with no record, and another Kit's", keep)
for d in keep:
    shutil.rmtree(d, ignore_errors=True)
shutil.rmtree(fresh, ignore_errors=True)

rc, out = bk("rehearse", tmp / "nope.tar.gz")
ok(rc != 0, "a named archive that isn't there is refused", out)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nrestore rehearsal tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
