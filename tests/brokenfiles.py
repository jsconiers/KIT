#!/usr/bin/env python3
"""Broken files on purpose (1.9.7): each desk is given a record that's damaged, one that's empty (half-written), and a disk that's
full, and must lose nothing. The harness; tests/test_broken_files.py runs it on Kit's own commands, and the desks kept apart have
their own test that runs it on theirs.

A desk here is a command whose record is read by a function named load() and saved by one named save(). Each is loaded as a module in
a throwaway Kit, and for each record file it writes:

  damaged, empty   the record is replaced by half a record, then by nothing. load() may stop the command (the usual way: the desks'
                   ledgers do), or go on; if it goes on and save() follows, the damaged bytes must still be on the disk afterwards, in
                   the file or in a copy kept beside it. A desk that reads a damaged record as an empty one and saves over it fails
  full disk        with a good record in place, the disk takes no more than one byte of any file. save() must say so (raise), the
                   record must be as it was, and nothing half-written may be left beside it

A desk that fails moves to the one reader (kit_ledger for a record, kit_read for a note Kit keeps). Not on Windows: there's no way to
fill a disk for one program there.

  main(bins, names=())    try every desk in the folders BINS (only NAMES, when given); the exit status
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

DRIVER = r'''
import importlib.machinery, importlib.util, json, os, pathlib, sys
path, mode = sys.argv[1], sys.argv[2]
kit = pathlib.Path(os.environ["KIT_DIR"])
SKIP = (".install/logs", ".install/tmp", ".install/state/shown", "__pycache__", ".install/audit", ".install/undo")


def files():
    out = {}
    for p in kit.rglob("*"):
        rel = p.relative_to(kit).as_posix()
        if p.is_file() and not any(s in rel for s in SKIP) and not rel.endswith(".lock"):
            out[rel] = p.read_bytes()
    return out


def desk():
    loader = importlib.machinery.SourceFileLoader("desk_under_test", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    return m


out = {}
try:
    m = desk()
except BaseException as e:                    # noqa: BLE001 - a command that can't be loaded as a module is reported, not judged
    print(json.dumps({"loaded": False, "why": f"{type(e).__name__}: {e}"[:200]}))
    sys.exit(0)
if mode == "find":
    before = files()
    try:
        d = m.load()
        if d is None:                         # a desk with nothing to save until something is planned: there's no record to break yet
            print(json.dumps({"loaded": False, "why": "load() gives nothing to save on an empty Kit"}))
            sys.exit(0)
        m.save(d)
    except BaseException as e:                # noqa: BLE001
        print(json.dumps({"loaded": False, "why": f"load() and save() didn't run on an empty Kit: {type(e).__name__}: {e}"[:200]}))
        sys.exit(0)
    after = files()
    print(json.dumps({"loaded": True, "records": sorted(r for r in after if r not in before and r.endswith(".json"))}))
    sys.exit(0)
if mode == "broken":
    stopped = saved = ""
    try:
        d = m.load()
    except BaseException as e:                # noqa: BLE001 - stopping is one right answer
        stopped = type(e).__name__
    if not stopped:
        try:
            m.save(d)
            saved = "saved"
        except BaseException as e:            # noqa: BLE001
            saved = type(e).__name__
    print(json.dumps({"stopped": stopped, "save": saved}))
    sys.exit(0)
if mode == "full":
    import resource
    d = m.load()
    resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))       # the disk takes one byte of any file, and no more
    said = ""
    try:
        m.save(d)
    except BaseException as e:                # noqa: BLE001
        said = type(e).__name__
    print(json.dumps({"said": said}))
'''
n, fails, notes = 0, [], []


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:900].replace("\n", "\n     "))


def desks(bins):
    out = []
    for top in bins:
        for p in sorted(top.iterdir()):
            if not p.is_file() or p.name.startswith(("_", ".")) or p.suffix:
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if text.startswith("#!") and "python" in text.split("\n", 1)[0] and re.search(r"(?m)^def load\(\)", text) and re.search(r"(?m)^def save\(\w+\)", text):
                out.append(p)
    return out


def go(driver, tool, mode, kit):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE"))}
    env.update(HOME=str(kit.parents[2]), KIT_DIR=str(kit), PYTHONDONTWRITEBYTECODE="1", KIT_TODAY="2026-12-01", PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(driver), str(tool), mode], capture_output=True, text=True, env=env, timeout=120)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"loaded": False, "why": (r.stderr or r.stdout).strip()[-300:]}


def new_kit(tmp, name):
    kit = tmp / name / "Claude/Agents/kit"
    (kit / ".install/shared/morning").mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text("")
    return kit


def everything(kit):
    return {p: p.read_bytes() for p in kit.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


# A copy written again from the record at every save: nothing is lost when it's replaced. Each with why.
DERIVED = {("kit-toolwatch", ".install/state/toolwatch-held.json"): "the held list alone, written again from toolwatch.json at each save"}
HALF = b'{"half": "a record that breaks off", "rows": [1, 2'
def main(bins, names=()):
    if os.name == "nt":
        print("broken files: not on Windows (no way to fill a disk for one program)")
        return 0
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-broken-")).resolve()
    driver = tmp / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8")
    tried = 0
    for tool in desks([pathlib.Path(b) for b in bins]):
        if names and tool.name not in names:
            continue
        tried += one(driver, tmp, tool)
    for line in notes:
        print("note " + line)
    print(f"\nbroken files: {tried} desk(s) tried, {n - len(fails)} passed, {len(fails)} failed")
    return 1 if fails else 0


def one(driver, tmp, tool):
    kit = new_kit(tmp, tool.name)
    found = go(driver, tool, "find", kit)
    if not found.get("loaded") or not found.get("records"):
        notes.append(f"{tool.name}: not tried ({found.get('why') or 'its record is not a JSON file'})")
        return 0
    for rel in found["records"]:
        if (tool.name, rel) in DERIVED:
            continue
        rec = kit / rel
        good = rec.read_bytes()
        for what, raw in (("damaged", HALF), ("empty", b"")):
            rec.write_bytes(raw)
            got = go(driver, tool, "broken", kit)
            kept = [p for p, b in everything(kit).items() if b == raw and (p == rec or p.parent == rec.parent)] if raw else [rec] if rec.exists() and rec.read_bytes() == raw else []
            lost = got.get("save") == "saved" and not kept
            check(not lost, f"{tool.name}: a {what} {rel} isn't read as an empty one and saved over", got)
            check(bool(got.get("stopped")) or got.get("save") != "saved" or bool(kept), f"{tool.name}: with a {what} {rel}, the command stops, or keeps what was there", got)
            for p in rec.parent.iterdir():                     # back to a good record for the next try
                if p.name.endswith((".unreadable", ".tmp")):
                    p.unlink()
            rec.write_bytes(good)
        before = {p.name for p in rec.parent.iterdir()}
        got = go(driver, tool, "full", kit)
        left = sorted({p.name for p in rec.parent.iterdir()} - before)
        check(rec.read_bytes() == good, f"{tool.name}: a full disk leaves {rel} as it was", got)
        check(bool(got.get("said")), f"{tool.name}: a save that can't be written says so", got)
        check(not [x for x in left if not x.endswith((".prev", ".lock"))] and all(((rec.parent / x).stat().st_size == 0 or x.endswith(".lock") or (rec.parent / x).read_bytes() == good) for x in left),
              f"{tool.name}: a full disk leaves nothing half-written beside {rel}", left)
    return 1
