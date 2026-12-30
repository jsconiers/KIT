#!/usr/bin/env python3
"""A backup taken while Kit is at work (1.9.13): a file rewritten, removed or added to between the listing and the archive doesn't fail it."""
import importlib.machinery
import importlib.util
import os
import pathlib
import sys
import tarfile
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "Claude/Agents/kit"
os.environ.update(HOME=str(TMP), USERPROFILE=str(TMP), KIT_DIR=str(KIT), KIT_HOME=str(KIT), BACKUP_DIR=str(TMP / "out"))
sys.path.insert(0, str(REPO / "shared"))
FAILED = 0


def ok(good, what, more=""):
    global FAILED
    FAILED += not good
    print(("ok   " if good else "FAIL ") + what + ("" if good else f": {more}"))


(KIT / "briefs").mkdir(parents=True)
STATE, GONE, NOTE, BIG = KIT / "briefs/state.json", KIT / "gone.txt", KIT / "QUEUE.md", KIT / "big.bin"
STATE.write_text('{"n": 1}')
GONE.write_text("soon removed")
NOTE.write_text("# Queue\n")
BIG.write_bytes(b"x" * 5000)
loader = importlib.machinery.SourceFileLoader("kit_backup_1913", str(REPO / "shared/bin/kit-backup"))
kb = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(kb)
kb.KIT = KIT
real = kb.walk


def walk(root, skip_under=None):
    files = real(root, skip_under=skip_under)
    STATE.write_text('{"n": 2, "more": "rewritten"}')          # as the live Kit does, just after the listing
    GONE.unlink(missing_ok=True)
    return files


kb.walk = walk
kb.WHOLE = 1000                                                                # so the big one goes in as a stream
if os.name != "nt":
    os.link(NOTE, KIT / "second-name.md")
try:
    made = kb.make(encrypt=False, allow_plain=True)
except SystemExit as e:
    made = None
    print("stopped:", e)
found = sorted((TMP / "out").glob("*.tar.gz")) or sorted(TMP.rglob("kit-backup-*.tar.gz"))
ok(len(found) == 1, "one backup is made", (made, [str(p) for p in TMP.rglob("kit-backup*")]))
if found:
    ok(kb.check(found[0]) == [], "and it checks out, though a file was rewritten and another removed", kb.check(found[0]))
    with tarfile.open(found[0]) as t:
        names = [n[2:] if n.startswith("./") else n for n in t.getnames()]
        ok(b"rewritten" in t.extractfile("files/briefs/state.json").read(), "it holds the file as it was when it went in")
        ok("files/gone.txt" not in names and "files/QUEUE.md" in names, "the one that was removed isn't in it, or in its list", names)
        ok(all(m.isreg() or m.isdir() for m in t.getmembers()), "and a file with two names is a file both times")
print("all passed" if not FAILED else f"{FAILED} failed")
sys.exit(1 if FAILED else 0)
