#!/usr/bin/env python3
"""Tests kit-backup on every platform, Windows included: plain and encrypted backups made, checked, and restored;
the passphrase handed to openssl on its standard input, never on its command line; a backup encrypted before 1.8.6
still opening; and archives built to escape the restore folder refused before anything is written (1.8.6), the
encrypted ones too. Everything runs in a throwaway folder with a fake Kit.
  python3 tests/test_backup_restore.py
"""
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-backup"
WINDOWS = os.name == "nt"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-500:]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp()).resolve()
home = tmp / "home"
kit = home / "kit"
(kit / "memory").mkdir(parents=True)
(kit / "QUEUE.md").write_text("queue v1\n", encoding="utf-8")
(kit / "memory/a.md").write_text("note\n", encoding="utf-8")
(kit / "memory/deep/er").mkdir(parents=True)
(kit / "memory/deep/er/b.md").write_text("deeper\n", encoding="utf-8")
PHRASE = "purple elephant riverbank"
ENV = dict(os.environ, KIT_DIR=str(kit), HOME=str(home), USERPROFILE=str(home), BACKUP_DIR=str(home / "bk"),
           KIT_TEST_PHRASE=PHRASE, BACKUP_KEY_ENV="KIT_TEST_PHRASE", BACKUP_ENCRYPT="off", PYTHONUTF8="1")
GIT = shutil.which("git")
if GIT:
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "one"]):
        subprocess.run([GIT, *args], cwd=kit, check=True, capture_output=True)


def bk(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=300,
                       env=dict(ENV, **env))
    return r.returncode, r.stdout + r.stderr


def newest(suffix):
    return sorted((home / "bk").glob(f"kit-backup-*{suffix}"))[-1]


# ---- plain and encrypted round trips -------------------------------------------------------------------------
rc, out = bk()
ok(rc == 0 and "checked" in out, "a plain backup is made and checked", out)
plain = newest(".tar.gz")
rc, out = bk("restore", plain, "--to", tmp / "r-plain")
ok(rc == 0 and (tmp / "r-plain/memory/deep/er/b.md").read_text(encoding="utf-8") == "deeper\n",
   "it restores, folders and all", out)
if GIT:
    log = subprocess.run([GIT, "log", "--oneline"], cwd=tmp / "r-plain", capture_output=True, text=True).stdout
    ok(len(log.splitlines()) == 1, "and Kit's history with it", log)

ok(shutil.which("openssl") is not None, "openssl is on the PATH (encrypted backups need it)")
rc, out = bk("--encrypt")
ok(rc == 0 and "encrypted), checked" in out, "an encrypted backup is made and checked", out)
enc = newest(".tar.gz.enc")
ok(not tarfile.is_tarfile(enc), "its contents can't be read without the passphrase")
rc, out = bk("verify", enc)
ok(rc == 0 and "checks out" in out, "verify opens it with the passphrase", out)
rc, out = bk("restore", enc, "--to", tmp / "r-enc")
ok(rc == 0 and (tmp / "r-enc/QUEUE.md").read_text(encoding="utf-8") == "queue v1\n", "it restores decrypted", out)
rc, out = bk("restore", enc, "--to", tmp / "r-wrong", KIT_TEST_PHRASE="green meadow lantern")
ok(rc != 0 and "wrong passphrase" in out and not (tmp / "r-wrong").exists(),
   "a wrong passphrase is caught, and nothing is written", out)
rc, out = bk("restore", plain, "--to", tmp / "r-plain")
ok(rc != 0 and "isn't empty" in out, "it never restores over a folder that has something in it", out)

# A backup unpacked and packed again from inside its folder (tar -czf x.tar.gz .) names everything "./...": it still
# reads, and a file changed in it is caught by its checksum.
unpacked = tmp / "unpacked"
with tarfile.open(plain, "r:gz") as tf:
    tf.extractall(unpacked)
(unpacked / "files/QUEUE.md").write_text("queue v1\nchanged\n", encoding="utf-8")
repacked = tmp / "repacked.tar.gz"
with tarfile.open(repacked, "w:gz") as tf:
    tf.add(unpacked, arcname=".")
with tarfile.open(repacked, "r:gz") as tf:
    names = tf.getnames()
ok("." in names and "./MANIFEST.json" in names, "the repacked archive names its entries ./...", names[:4])
rc, out = bk("verify", repacked)
ok(rc != 0 and "checksum differs: QUEUE.md" in out and "unsafe" not in out,
   "verify reads a repacked backup and catches the changed file", out)
(unpacked / "files/QUEUE.md").write_text("queue v1\n", encoding="utf-8")
with tarfile.open(repacked, "w:gz") as tf:
    tf.add(unpacked, arcname=".")
rc, out = bk("restore", repacked, "--to", tmp / "r-repacked")
ok(rc == 0 and (tmp / "r-repacked/memory/deep/er/b.md").read_text(encoding="utf-8") == "deeper\n",
   "a repacked backup restores", out)

# ---- the passphrase goes to openssl on its standard input, never on its command line ---------------------------
loader = importlib.machinery.SourceFileLoader("kit_backup", str(TOOL))
kb = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_backup", loader))
loader.exec_module(kb)
seen = []
real_run = subprocess.run


def recording_run(cmd, *a, **kw):
    seen.append((list(cmd), kw.get("input"), sorted(kw)))
    return real_run(cmd, *a, **kw)


kb.subprocess.run = recording_run
src = tmp / "plain.bin"
src.write_bytes(b"secret notes " * 100)
kb.encrypt_file(src, tmp / "x.enc", PHRASE.encode())
kb.decrypt_file(tmp / "x.enc", tmp / "x.out", PHRASE.encode())
kb.subprocess.run = real_run
cmds = [c for c, _, _ in seen if c and c[0] == "openssl"]
ok((tmp / "x.out").read_bytes() == src.read_bytes() and len(cmds) == 2, "the module round trip works", seen)
ok(all("-pass" in c and c[c.index("-pass") + 1] == "stdin" for c in cmds), "openssl is told -pass stdin", cmds)
ok(not any(PHRASE in " ".join(c) for c in cmds), "the passphrase is never in openssl's arguments")
ok(all(inp == PHRASE.encode() + b"\n" for c, inp, _ in seen if c and c[0] == "openssl"),
   "the passphrase goes on openssl's standard input")
ok(all("pass_fds" not in kws for _, _, kws in seen), "no file-descriptor passing (Windows can't do it)")

# A backup encrypted the way Kit did before 1.8.6 (the passphrase read from a descriptor up to the line break) has
# the same key: make one with the passphrase given straight to openssl, and the new code opens it.
def old_way(args, s, d, secret, iterations=kb.ITERATIONS):
    cmd = ["openssl", "enc", *args, "-" + kb.CIPHER, "-pbkdf2", "-iter", str(iterations), "-md", "sha256",
           "-pass", "pass:" + secret.decode(), "-in", str(s), "-out", str(d)]
    real_run(cmd, check=True, capture_output=True)


new_way = kb._openssl
kb._openssl = old_way
kb.encrypt_file(src, tmp / "old.enc", PHRASE.encode())
kb._openssl = new_way
kb.decrypt_file(tmp / "old.enc", tmp / "old.out", PHRASE.encode())
ok((tmp / "old.out").read_bytes() == src.read_bytes(), "a backup encrypted before 1.8.6 opens with 1.8.6")


# ---- archives built to escape the restore: refused at verify and at restore, nothing written ---------------------
def sha(b):
    return hashlib.sha256(b).hexdigest()


def crafted(name, entries, manifest_files, encrypt=False, symlink=None):
    """An archive with these (arcname, bytes) entries and a manifest listing manifest_files (rel -> bytes)."""
    out = tmp / "crafted" / name
    out.mkdir(parents=True)
    arch = out / ("kit-backup-20261129-160000.tar.gz")
    manifest = {"made": "2026-11-29T16:00:00-05:00", "kit": "x", "git": None,
                "files": {rel: sha(data) for rel, data in manifest_files.items()}}
    with tarfile.open(arch, "w:gz") as t:
        for arcname, data in [("MANIFEST.json", json.dumps(manifest).encode())] + entries:
            info = tarfile.TarInfo(arcname)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
        if symlink:
            info = tarfile.TarInfo(symlink[0])
            info.type, info.linkname = tarfile.SYMTYPE, symlink[1]
            t.addfile(info)
    if encrypt:
        kb.encrypt_file(arch, out / (arch.name + ".enc"), PHRASE.encode())
        arch.unlink()
        arch = out / (arch.name + ".enc")
    return out, arch


def refused(label, entries, manifest_files, why, encrypt=False, symlink=None):
    out, arch = crafted(label, entries, manifest_files, encrypt, symlink)
    rc1, o1 = bk("verify", arch)
    rc2, o2 = bk("restore", arch, "--to", out / "restore-here")
    beside = sorted(p.name for p in out.iterdir() if p.name not in (arch.name, "restore-here"))
    inside_ = list((out / "restore-here").rglob("*")) if (out / "restore-here").exists() else []
    ok(rc1 == 1 and why in o1 and rc2 != 0 and "nothing was restored" in o2 and not beside and not inside_,
       f"refused: {label}", (o1, o2, beside, inside_))


NOTE = b"a normal note\n"
EVIL = b"written by a crafted archive\n"
refused("the manifest climbs out, its file at the archive's top", [("files/notes/a.md", NOTE), ("escaped.txt", EVIL)],
        {"notes/a.md": NOTE, "../escaped.txt": EVIL}, "not part of a Kit backup")
refused("the manifest climbs out, with nothing extra in the archive", [("files/notes/a.md", NOTE)],
        {"notes/a.md": NOTE, "../escaped.txt": EVIL}, "unsafe path in the manifest")
refused("an absolute path in the manifest", [("files/notes/a.md", NOTE)],
        {"notes/a.md": NOTE, str(tmp / "abs.txt").replace("\\", "/"): EVIL}, "unsafe path in the manifest")
refused("an entry with .. in it", [("files/notes/a.md", NOTE), ("files/../escaped.txt", EVIL)],
        {"notes/a.md": NOTE}, "unsafe entry")
refused("an entry with backslashes for folders", [("files/notes/a.md", NOTE), ("files\\..\\..\\escaped.txt", EVIL)],
        {"notes/a.md": NOTE}, "unsafe entry")
refused("a link", [("files/notes/a.md", NOTE)], {"notes/a.md": NOTE}, "not a file or a folder",
        symlink=("files/notes/link", "../../../escaped.txt"))
refused("encrypted, with a good passphrase, climbing out", [("files/notes/a.md", NOTE), ("escaped.txt", EVIL)],
        {"notes/a.md": NOTE, "../escaped.txt": EVIL}, "not part of a Kit backup", encrypt=True)

# A backslash in a name: on a Mac or Linux it's part of the file's name, restored as one file inside the folder;
# on Windows it would be a folder separator, so the archive is refused there.
out, arch = crafted("backslash name", [("files/notes/a.md", NOTE), ("files/notes\\..\\..\\b.md", EVIL)],
                    {"notes/a.md": NOTE, "notes\\..\\..\\b.md": EVIL})
rc, o = bk("restore", arch, "--to", out / "restore-here")
if WINDOWS:
    ok(rc != 0 and "nothing was restored" in o and not (out / "b.md").exists(), "Windows: a backslash name is refused",
       o)
else:
    ok(rc == 0 and (out / "restore-here" / "notes\\..\\..\\b.md").exists() and not (out / "b.md").exists(),
       "Mac and Linux: a backslash is part of the name, and it stays inside the folder", o)

# ---- a folder that can't be read (1.8.26): the backup stops and the older ones stay -----------------------------
# The walk itself: a listing error raises, while folders left out on purpose are never opened.
real_walk = kb.os.walk


def failing_walk(root, topdown=True, onerror=None, followlinks=False):         # the order Python 3.8 calls it back in
    for dirpath, dirnames, filenames in real_walk(root, topdown, onerror, followlinks):
        if pathlib.Path(dirpath).name == "deep":
            err = PermissionError(13, "Permission denied", str(pathlib.Path(dirpath, "er")))
            if onerror:
                onerror(err)
            dirnames[:] = [d for d in dirnames if d != "er"]
        yield dirpath, dirnames, filenames


kb.os.walk = failing_walk
try:
    kb.walk(kit)
    ok(False, "a folder that can't be listed stops the walk")
except kb.Unreadable as e:
    ok("er" in str(e) and "Permission denied" in str(e), "a folder that can't be listed stops the walk", e)
kb.os.walk = real_walk
(kit / ".install/logs").mkdir(parents=True, exist_ok=True)
(kit / ".install/logs/x.log").write_text("log\n")
ok("memory/deep/er/b.md" in kb.walk(kit) and not any(f.startswith(".install/logs") for f in kb.walk(kit)),
   "a folder left out on purpose is skipped, not an error")
if not WINDOWS and os.geteuid() != 0:
    before = sorted(p.name for p in (home / "bk").glob("kit-backup-*"))
    locked = kit / "memory/deep"
    os.chmod(locked, 0)
    try:
        rc, o = bk(BACKUP_ENCRYPT="off")
    finally:
        os.chmod(locked, 0o755)
    after = sorted(p.name for p in (home / "bk").glob("kit-backup-*"))
    ok(rc != 0 and "couldn't be read" in o and "older backups were kept" in o and after == before,
       "an unreadable folder: no backup is written and none is removed", o)

# ---- recovery points (1.8.31): the newest backup's made and checked dates, for the dashboard -------------------
status = kit / ".install/logs/backup-status.json"
rc, out = bk(BACKUP_DIR=str(home / "bk2"), BACKUP_ENCRYPT="off")
only = sorted((home / "bk2").glob("kit-backup-*"))[-1]
st = json.loads(status.read_text(encoding="utf-8")) if status.exists() else {}
stamp = only.name[11:26]
ok(rc == 0 and st.get("newest") == only.name and st.get("ok") is True and st.get("checked")
   and st.get("made") == f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}",
   "a backup notes the newest archive, when it was made (from its name), and that it checked out", st)
first_check = st.get("checked")
rc, out = bk("verify", repacked, BACKUP_DIR=str(home / "bk2"))
ok(json.loads(status.read_text(encoding="utf-8")).get("checked") == first_check,
   "checking another archive leaves the newest's record as it was")
rc, out = bk("verify", BACKUP_DIR=str(home / "bk2"))
st = json.loads(status.read_text(encoding="utf-8"))
ok(rc == 0 and st.get("newest") == only.name and st.get("ok") is True, "verify of the newest notes its check", st)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nbackup and restore tests: {'passed' if not fails else 'FAILED'}, {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
