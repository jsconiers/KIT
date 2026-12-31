#!/usr/bin/env python3
"""Two people's Kits in turn under one account (1.10, item 186): the first in the usual folder, the second in a folder of its own (KIT_DIR). What the second says and
keeps has nothing of the first's, and the first's is as it was after. Anything a command remembers between runs has to be in the Kit it's about, so a name of one
in the other, or in the home folder they share, is a cache that kept it. Made-up people, throwaway folders; no model, mail, or network.

A line that starts "lead" is a place still found in the usual folder whatever KIT_DIR says. It's printed, and doesn't fail the test.

Run: python3 tests/test_1110_owners.py"""
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

INSTALL = pathlib.Path(__file__).resolve().parent.parent
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-turns-")).resolve()
home = tmp / "home"
ONE, TWO = "Zebulon Quarrel", "Perpetua Ingleby"
KIT = {ONE: home / "Claude/Agents/kit", TWO: home / "second"}
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


def run(who, *args, code=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "GIT_CONFIG", "CLAUDE_CODE", "XPC_", "TERM_SESSION"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(KIT[who]), TZ="America/New_York", KIT_TODAY="2026-12-21", KIT_NOW="2026-12-21T09:00:00", PYTHONDONTWRITEBYTECODE="1",
             PYTHONUTF8="1", PYTHONPATH=str(INSTALL / "shared"))
    what = ["-c", code] if code else [str(INSTALL / "shared/bin" / args[0]), *map(str, args[1:])]
    r = subprocess.run([sys.executable, *what], capture_output=True, text=True, encoding="utf-8", errors="replace", env=e, timeout=180, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr


def files(under, but=()):
    return {p.relative_to(under).as_posix(): p.read_bytes() for p in sorted(under.rglob("*")) if p.is_file() and not any(b == p or b in p.parents for b in but)}


def png(w):
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, 4, 8, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + b"\x7f" * w) * 4)) + part(b"IEND", b"")


for who, kit in KIT.items():
    (kit / ".install/shared/morning").mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text(f'OWNER_NAME="{who}"\nREST_DAY="off"\n', encoding="utf-8")
    (kit / "QUEUE.md").write_text(f"# Queue\n\n## {who.split()[0]}\n\n## Kit\n\n## Waiting on others\n\n", encoding="utf-8")


def seed(who):
    return [("kit-dates", "add", who, "01/02"), ("kit-expiry", "add", who + "'s pass", "--date", "2026-12-30"), ("todo", "Call", who), ("kit-touch", "add", who), ("kit-lent", "out", "A ladder", "--to", who),
            ("kit-decision-journal", "add", "Hire " + who, "--chose", "yes", "--write"), ("kit-errands", "place", "add", who + "'s shop", "--hours", "Mon-Fri 9:00-17:00"), ("kit-feedback", "add-person", who)]


READS = [("kit-dates",), ("kit-dates", "brief"), ("kit-expiry",), ("kit-expiry", "brief"), ("todo",), ("kit-touch",), ("kit-touch", "list"), ("kit-lent",), ("kit-decision-journal", "list"), ("kit-errands", "places"),
         ("kit-feedback",), ("kit-feedback", "people"), ("kit-undo",), ("kit-queue",), ("kit-home",), ("kit-library",), ("kit-settings",), ("kit-storage",), ("kit-approvals",), ("kit-sessions",), ("kit-logs",)]

# ---- in turn: the first, the second with nothing of its own yet, the second, the first again
bad = [(a, r) for a, r in ((a, run(ONE, *a)) for a in seed(ONE)) if r[0]]
ok(not bad, "the first person's records are made", bad[:2])
before = [run(ONE, *a)[1] for a in READS]
ok(sum(ONE in t for t in before) >= 8, "and the first's own commands show them", [a for a, t in zip(READS, before) if ONE in t])
empty = [run(TWO, *a)[1] for a in READS]
ok(not [a for a, t in zip(READS, empty) if ONE in t], "a second Kit with nothing in it shows nothing of the first's", [a for a, t in zip(READS, empty) if ONE in t])
bad = [(a, r) for a, r in ((a, run(TWO, *a)) for a in seed(TWO)) if r[0]]
ok(not bad, "the second person's records are made", bad[:2])
second = [run(TWO, *a)[1] for a in READS]
ok(sum(TWO in t for t in second) >= 8 and not [a for a, t in zip(READS, second) if ONE in t], "the second's commands show the second's, and only those", [a for a, t in zip(READS, second) if ONE in t])
again = [run(ONE, *a)[1] for a in READS]
ok(sum(ONE in t for t in again) >= 8 and not [a for a, t in zip(READS, again) if TWO in t], "and the first's, run again, only the first's", [a for a, t in zip(READS, again) if TWO in t])
for who, other in ((ONE, TWO), (TWO, ONE)):
    held = [n for n, b in files(KIT[who]).items() if other.encode() in b]
    ok(not held, f"no file in the {'first' if who == ONE else 'second'}'s Kit has the other's name", held)
shared = [n for n, b in files(home, KIT.values()).items() if ONE.encode() in b or TWO.encode() in b]
ok(not shared, "and the home folder they share has neither's", shared)

# ---- a signature is one person's: the second's letter was signed with the first's (1.10)
sig = KIT[ONE] / "letters/signature/signature.png"
sig.parent.mkdir(parents=True)
sig.write_bytes(png(9))
letter = KIT[TWO] / "letters/one/letter.md"
letter.parent.mkdir(parents=True)
letter.write_text("Dear Sir,\n\n{{SIGNATURE}}\n\nPerpetua", encoding="utf-8")
r = run(TWO, "kit-letter", "sign", letter)
ok(r[0] == 1 and "no saved signature" in r[1] and not letter.with_name("letter-signed.docx").exists(), "a letter in the second's Kit is never signed with the first's signature", r)
mine = KIT[TWO] / "letters/signature/signature.png"
mine.parent.mkdir(parents=True)
mine.write_bytes(png(11))
r = run(TWO, "kit-letter", "sign", letter)
made = letter.with_name("letter-signed.docx")
inside = [zipfile.ZipFile(made).read(n) for n in zipfile.ZipFile(made).namelist() if n.endswith(".png")] if made.exists() else []
ok(r[0] == 0 and inside == [png(11)], "with a signature of its own, that's the one in the file", r)

# ---- the diagram finisher's settings, the same way
r = run(TWO, code=f"import importlib.machinery, importlib.util\nl = importlib.machinery.SourceFileLoader('v', {str(INSTALL / 'shared/bin/vsdx-finish')!r})\nm = importlib.util.module_from_spec(importlib.util.spec_from_loader('v', l))\nl.exec_module(m)\nprint(m.DEFAULT_CONFIG)")
ok(r[0] == 0 and pathlib.Path(r[1].strip()) == KIT[TWO] / "memory/context/vsdx-finish.json", "the diagram finisher reads the settings of the Kit it's run for", r)

# ---- for the lead: found in the usual folder whatever KIT_DIR says
for name in ("deliver", "dashboard", "reminders_sync", "doctor"):
    r = run(TWO, code=f"import {name}\nprint({name}.KIT)")
    where = r[1].strip().splitlines()[-1] if r[1].strip() else ""
    if r[0] or pathlib.Path(where) != KIT[TWO]:
        print(f"lead shared/{name}.py works on {'the first' if where == str(KIT[ONE]) else where[:200]}'s Kit when it's run for the second's")

shutil.rmtree(tmp, ignore_errors=True)
print("\ntwo Kits under one account: " + ("all passed" if not fails else f"{len(fails)} failed: " + "; ".join(fails)))
sys.exit(1 if fails else 0)
