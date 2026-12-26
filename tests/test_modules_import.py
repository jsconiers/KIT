#!/usr/bin/env python3
"""Every module Kit's commands share is loaded with no command run (1.9.7), and must do nothing but define its names: print nothing,
write nothing, start no other program, open no connection, and take no time worth counting. A command that loads a module for one
function shouldn't get anything else with it.

Run: python3 tests/test_modules_import.py [NAME...]
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SHARED = HERE.parent / "shared"
SLOW = 1.5                                    # seconds; the slowest here is a tenth of that
# A module that has to do something when it's loaded, each with why. Nothing is here yet; one that needs to be is argued for in review.
ALLOWED = {}
DRIVER = r'''
import contextlib, importlib, io, json, os, pathlib, sys, time
shared, kit, names = sys.argv[1], pathlib.Path(os.environ["KIT_DIR"]), sys.argv[2:]
sys.path.insert(0, shared)
import platform, uuid                        # Python 3.8's own uuid runs "uname -p" when it's first loaded: that's Python's, and happens before the watch starts
platform.uname()
seen = []
sys.addaudithook(lambda e, a: seen.append((e, str(a[0])[:80] if a else "")) if e in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "socket.connect", "socket.getaddrinfo", "socket.bind") else None)


def files():
    return sorted(str(p.relative_to(kit.parents[2])) for p in kit.parents[2].rglob("*") if p.is_file() and "__pycache__" not in p.parts)


out = {}
for name in names:
    before, was = files(), len(seen)
    said = io.StringIO()
    t = time.time()
    try:
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            importlib.import_module(name)
        err = ""
    except BaseException as e:                # noqa: BLE001 - a module that can't be loaded alone is what this finds
        err = f"{type(e).__name__}: {e}"[:200]
    out[name] = {"secs": round(time.time() - t, 3), "said": said.getvalue()[:200], "wrote": [f for f in files() if f not in before][:5],
                 "ran": [f"{e} {a}".strip() for e, a in seen[was:] if e.startswith(("subprocess", "os."))][:3],
                 "net": [f"{e} {a}".strip() for e, a in seen[was:] if e.startswith("socket")][:3], "error": err}
print(json.dumps(out))
'''
n, fails = 0, []


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:600].replace("\n", "\n     "))


names = sorted(p.stem for p in SHARED.glob("*.py") if not sys.argv[1:] or p.stem in sys.argv[1:])
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-import-")).resolve()
kit = tmp / "home/Claude/Agents/kit"
(kit / ".install/shared/morning").mkdir(parents=True)
(kit / ".install/shared/morning/config").write_text("")
driver = tmp / "driver.py"
driver.write_text(DRIVER, encoding="utf-8")
env = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "CLAUDE"))}
env.update(HOME=str(tmp / "home"), USERPROFILE=str(tmp / "home"), KIT_DIR=str(kit), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
got = {}
for i in range(0, len(names), 40):            # in batches, each a fresh program, so one module's leftovers can't hide the next one's
    r = subprocess.run([sys.executable, str(driver), str(SHARED), *names[i:i + 40]], capture_output=True, text=True, env=env, timeout=600, cwd=str(tmp))
    try:
        got.update(json.loads(r.stdout.strip().splitlines()[-1]))
    except (ValueError, IndexError):
        check(False, f"the modules {names[i]} to {names[min(i + 39, len(names) - 1)]} could be loaded at all", (r.stdout + r.stderr)[-600:])
for name in names:
    g = got.get(name)
    if not g:
        continue
    ok = ALLOWED.get(name, ())
    check(not g["error"], f"{name} loads by itself", g["error"])
    check(not g["said"] or "said" in ok, f"{name} prints nothing when it's loaded", g["said"])
    check(not g["wrote"] or "wrote" in ok, f"{name} writes nothing when it's loaded", g["wrote"])
    check(not g["ran"] or "ran" in ok, f"{name} starts no other program when it's loaded", g["ran"])
    check(not g["net"] or "net" in ok, f"{name} opens no connection when it's loaded", g["net"])
    check(g["secs"] < SLOW or "slow" in ok, f"{name} loads in under {SLOW} seconds", g["secs"])
slowest = sorted(((g["secs"], m) for m, g in got.items()), reverse=True)[:3]
print(f"\nmodules: {len(got)} loaded with no command run; the slowest: " + ", ".join(f"{m} {s:.2f}s" for s, m in slowest))
print(f"modules import: {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
