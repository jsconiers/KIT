"""Helpers for the tests of Kit 1.9.7's small additions: a throwaway Kit, a command run in it, and a count of what passed.

  from small197 import check, new_kit, run, put, ev, done, SHARED, BIN
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
BIN = SHARED / "bin"
BINS = [BIN]                     # a private desk's test adds its own folder of commands in front
sys.path.insert(0, str(SHARED))
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-small197-")).resolve()
os.environ["KIT_DIR"] = str(tmp / "none")
state = {"n": 0, "fails": [], "kits": 0}


def check(cond, what, extra=""):
    state["n"] += 1
    if not cond:
        state["fails"].append(what)
        print(f"FAIL {what}\n     " + str(extra)[:1800].replace("\n", "\n     "))


def new_kit(queue="# Queue\n\n## Pat\n\n## Kit\n\n## Waiting on others\n\n", library=False):
    """(home, kit) or, with library=True, (home, kit, lib): a Kit of its own, and a library it points at."""
    state["kits"] += 1
    home = tmp / f"home{state['kits']}"
    kit = home / "Claude/Agents/kit"
    for d in (".install/logs", ".install/state", ".install/shared/morning", "briefs", "memory/context"):
        (kit / d).mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text("")
    (kit / "QUEUE.md").write_text(queue)
    if not library:
        return home, kit
    lib = home / "library"
    (lib / "artifacts").mkdir(parents=True)
    (kit / "memory/context/library.md").write_text(f"- **Library root:** `{lib}`\n")
    return home, kit, lib


def run(home, tool, *args, inp=None, today="2026-12-01", **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION"))}          # XPC_: the macOS job runs the tests as a scheduled run would be, and a command asked here is asked by you
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY=today, **env)
    path = next((b / tool for b in BINS if (b / tool).exists()), BIN / tool)
    said = [str(a) if os.name == "nt" else str(a).encode("utf-8", "surrogateescape") for a in args]          # the command runs with UTF-8, so it's asked in UTF-8 (Windows hands arguments over in Unicode)
    r = subprocess.run([sys.executable, str(path), *said], capture_output=True, encoding="utf-8", errors="replace", env=e, input=inp, timeout=180)
    return r.returncode, r.stdout, r.stderr


def put(p, text):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return p


def ev(title, day, a, b, **more):
    return dict({"title": title, "start": f"{day}T{a}:00", "end": f"{day}T{b}:00"}, **more)


def done(name):
    shutil.rmtree(str(tmp), ignore_errors=True)
    print(f"\n{name}: {state['n'] - len(state['fails'])} passed, {len(state['fails'])} failed")
    sys.exit(1 if state["fails"] else 0)
