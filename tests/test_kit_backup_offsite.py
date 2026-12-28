#!/usr/bin/env python3
"""Tests kit-backup offsite (1.8.32) on every platform: the newest encrypted backups copied to a folder off this
computer, each checked against its original before it gets its name; older copies there removed (only Kit's own);
one copy re-checked against its original every few days and copied afresh when it no longer matches; --check
changing nothing; plain backups held back; a folder inside the backup folder refused; the status file the dashboard
reads; and BACKUP_OFFSITE="on" copying after each backup. Fake archives in a throwaway folder.
  python3 tests/test_kit_backup_offsite.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-backup"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-800:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
home = tmp / "home"
kit = home / "kit"
(kit / "memory").mkdir(parents=True)
(kit / "QUEUE.md").write_text("queue\n", encoding="utf-8")
bk = home / "bk"
bk.mkdir()
away = tmp / "OneDrive - Example" / "Kit backups"
ENV = dict(os.environ, KIT_DIR=str(kit), HOME=str(home), USERPROFILE=str(home), BACKUP_DIR=str(bk),
           BACKUP_ENCRYPT="off", PYTHONUTF8="1", BACKUP_OFFSITE_KEEP="2")
for k in ("BACKUP_OFFSITE", "BACKUP_OFFSITE_DIR", "BACKUP_OFFSITE_LABEL", "BACKUP_OFFSITE_VERIFY_DAYS"):
    ENV.pop(k, None)
STATUS = kit / ".install/logs/backup-offsite.json"


def run(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=300,
                       env=dict(ENV, **env))
    return r.returncode, r.stdout + r.stderr


def fake(stamp, size=2000, enc=True):
    p = bk / f"kit-backup-{stamp}.tar.gz{'.enc' if enc else ''}"
    p.write_bytes(os.urandom(size))
    return p


def status():
    return json.loads(STATUS.read_text(encoding="utf-8"))


try:
    code, out = run("offsite")
    ok(code == 2 and "BACKUP_OFFSITE_DIR" in out, "no folder set: says how, exit 2", out)
    code, out = run("offsite", "--to", bk / "copies")
    ok(code == 2 and "inside it" in out, "a folder inside the backup folder is refused", out)

    a1, a2, a3 = fake("20261201-123000"), fake("20261202-123000"), fake("20261203-123000")
    plain = fake("20261204-123000", enc=False)
    code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away))
    have = sorted(p.name for p in away.iterdir())
    ok(code == 0 and have == [a2.name, a3.name], "the newest 2 encrypted backups are copied, the plain one isn't",
       (code, out, have))
    ok((away / a3.name).read_bytes() == a3.read_bytes() and not list(away.glob("*.part")),
       "each copy matches its original, and no .part is left", out)
    st = status()
    ok(st["newest"] == a3.name and st["label"] == "OneDrive" and st["copies"] == 2 and st["copied_this_run"] == 2
       and st["newest_made"] == "2026-12-03T12:30:00" and st["newest_arrived"] and st["verified"] == dt.date.today().isoformat(),
       "the status file: newest copy, its date, when it arrived, the label from the path, the check", st)
    arrived = st["newest_arrived"]
    code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away))
    ok(code == 0 and "nothing new to copy" in out and status()["newest_arrived"] == arrived,
       "a second run copies nothing and keeps when the newest arrived", out)

    (away / "notes.txt").write_text("someone else's file")
    a4 = fake("20261205-123000")
    code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away), BACKUP_OFFSITE_LABEL="Team share")
    have = sorted(p.name for p in away.iterdir())
    ok(code == 0 and have == sorted([a3.name, a4.name, "notes.txt"]) and status()["label"] == "Team share",
       "a new backup is copied, the oldest copy removed, other files left alone, the label from the setting",
       (out, have))

    # The re-check: due again, and the older copy damaged since it was made.
    s = status()
    s["verified"] = (dt.date.today() - dt.timedelta(days=10)).isoformat()
    STATUS.write_text(json.dumps(s))
    (away / a3.name).write_bytes(os.urandom(a3.stat().st_size))   # damaged, the same size: only the re-check sees it
    code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away))
    st = status()
    ok(code == 0 and (away / a3.name).read_bytes() == a3.read_bytes() and st["repaired"] == a3.name
       and st["verified_copy"] == a3.name, "a copy that no longer matches its original is copied again", (out, st))
    log = (kit / ".install/logs/backup-offsite.log").read_text()
    ok("no longer matches the original; copying it again" in log, "the log says so", log)
    # 1.9.10 (review of 27-Dec-2026, No. 73): the newest copy is read again too, not only the oldest.
    s = status()
    s["verified"] = (dt.date.today() - dt.timedelta(days=10)).isoformat()
    STATUS.write_text(json.dumps(s))
    (away / a4.name).write_bytes(os.urandom(a4.stat().st_size))
    code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away))
    log = (kit / ".install/logs/backup-offsite.log").read_text()
    ok(code == 0 and (away / a4.name).read_bytes() == a4.read_bytes() and f"the copy of {a4.name} no longer matches" in log and status()["verified_copy"] == a3.name,
       "the newest copy, damaged since it was made, is found and copied again", (out, log[-400:]))
    code, out = run("offsite", "--to")
    ok(code != 0 and "--to needs a folder" in out, "offsite --to with no folder is refused", out)

    # The day the re-check comes due: seven days on, and not the day before (1.9.9: a mistake put here on purpose, eight for seven, went unnoticed).
    for days, due in ((6, False), (7, True)):
        s = status()
        s["verified"] = (dt.date.today() - dt.timedelta(days=days)).isoformat()
        STATUS.write_text(json.dumps(s))
        code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away))
        st = status()
        ok(code == 0 and (st["verified"] == dt.date.today().isoformat()) == due and ("checked against its original" in out) == due,
           f"checked {days} days ago: " + ("due again today" if due else "not due yet"), (out, st))

    before = sorted(p.name for p in away.iterdir())
    fake("20261206-123000")
    code, out = run("offsite", "--check", BACKUP_OFFSITE_DIR=str(away))
    ok(code == 1 and "not there yet: kit-backup-20261206-123000.tar.gz.enc" in out
       and sorted(p.name for p in away.iterdir()) == before, "--check reports what's missing and changes nothing", out)

    # 1.8.40 (N07): a backup the status record says failed its check isn't copied, and retires no good copy.
    good = sorted(bk.glob("*.enc"))[-1]
    bad_one = fake("20261208-123000")
    (kit / ".install/logs/backup-status.json").write_text(json.dumps({"newest": bad_one.name, "ok": False}))
    run("offsite", BACKUP_OFFSITE_DIR=str(away), BACKUP_OFFSITE_KEEP="1")
    have = sorted(p.name for p in away.glob("kit-backup-*"))
    ok(bad_one.name not in have and good.name in have,
       "keep one, and a newer backup that failed its check: the good copy stays, the failed one isn't copied", have)
    # 1.8.44 (N07): one already there from before is set aside, and never pushes out the good copy
    for by in ("status", "name"):
        (away / bad_one.name).write_bytes(b"bad")
        if by == "name":
            (kit / ".install/logs/backup-status.json").write_text("{}")
            os.rename(bad_one, str(bad_one) + ".failed")
        code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away), BACKUP_OFFSITE_KEEP="1")
        have = sorted(p.name for p in away.glob("kit-backup-*"))
        ok(code == 0 and good.name in have and bad_one.name not in have and bad_one.name + ".failed" in have
           and status()["newest"] == good.name, f"a failed copy already there (known by its {by}): set aside, the good "
           "one kept", (out, have))
    os.rename(str(bad_one) + ".failed", bad_one)
    bad_one.unlink()
    (kit / ".install/logs/backup-status.json").unlink()
    for p in bk.glob("*.enc"):
        p.unlink()
    # 1.8.40 (N28): a look (--check) with nothing to copy writes no failure into the status or the log.
    st_before, log_before = STATUS.read_bytes(), (kit / ".install/logs/backup-offsite.log").read_bytes()
    code, out = run("offsite", "--check", BACKUP_OFFSITE_DIR=str(away))
    ok(code == 1 and "no encrypted backups" in out and STATUS.read_bytes() == st_before
       and (kit / ".install/logs/backup-offsite.log").read_bytes() == log_before,
       "--check with nothing to copy says so and changes neither the status nor the log", out)
    code, out = run("offsite", BACKUP_OFFSITE_DIR=str(away))
    st = status()
    ok(code == 1 and "no encrypted backups" in out and st["last_error"] and st["failed_at"],
       "only plain backups: nothing copied, and the failure is noted for the dashboard", (out, st))
    code, out = run("offsite", "--check", BACKUP_OFFSITE_DIR="$HOME/away-from-home")
    ok("away-from-home" in out and str(home) in out and not (pathlib.Path.cwd() / "$HOME").exists(),
       "a folder written for the shell ($HOME/...) means the home folder", out)
    code, out = run("offsite", BACKUP_OFFSITE_DIR="relative/folder")
    ok(code == 2 and "must be a full path" in out and not pathlib.Path("relative/folder").exists(),
       "a relative folder is refused, nothing copied", out)
    blocker = tmp / "a-file"
    blocker.write_text("x")
    fake("20261207-123000")
    code, out = run("offsite", BACKUP_OFFSITE_DIR=str(blocker / "sub"))
    ok(code == 1 and "can't reach" in out, "a folder that can't be reached fails cleanly", out)

    # BACKUP_OFFSITE="on": a backup that checks out is copied right after; a failed copy is exit 1, the backup kept.
    shutil.rmtree(bk)
    bk.mkdir()
    code, out = run("--allow-plain", BACKUP_OFFSITE="on", BACKUP_OFFSITE_DIR=str(away))
    ok(code == 1 and "checked" in out and "only the off-computer copy didn't go" in out and list(bk.glob("kit-backup-*")),
       "with BACKUP_OFFSITE on, a plain backup is made and kept but not copied (exit 1)", out)
    if shutil.which("openssl"):
        code, out = run(BACKUP_OFFSITE="on", BACKUP_OFFSITE_DIR=str(away), BACKUP_ENCRYPT="on",
                        KIT_TEST_PHRASE="purple elephant riverbank", BACKUP_KEY_ENV="KIT_TEST_PHRASE")
        newest = sorted(bk.glob("*.enc"))[-1]
        ok(code == 0 and (away / newest.name).read_bytes() == newest.read_bytes(),
           "with BACKUP_OFFSITE on, an encrypted backup goes off the computer right after it checks out", out)
    else:
        print("skip encrypted backup with BACKUP_OFFSITE on (no openssl)")
    # 1.8.40 (N07): a backup that fails its check is set aside under a name no copier takes.
    import importlib.machinery
    import importlib.util
    os.environ.update(KIT_DIR=str(kit), HOME=str(home), BACKUP_DIR=str(bk), BACKUP_ENCRYPT="off")
    ld = importlib.machinery.SourceFileLoader("kb_n07", str(TOOL))
    kb = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(kb)
    kb.check = lambda archive: ["a planted problem"]
    before = sorted(p.name for p in bk.iterdir())
    import contextlib
    import io
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        rc = kb.make(encrypt=False, allow_plain=True)
    aside = [p.name for p in bk.glob("kit-backup-*.failed")]
    ok(rc == 1 and len(aside) == 1 and not [n for n in (p.name for p in bk.iterdir()) if n not in before
                                             and not n.endswith(".failed")]
       and "set aside" in said.getvalue() and all(p.name != aside[0][:-7] for p in kb.archives()),
       "a backup that fails its check is set aside (.failed), so neither copier counts it", said.getvalue()[-400:])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\nkit-backup offsite tests: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
