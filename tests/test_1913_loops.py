#!/usr/bin/env python3
"""kit-commands loops (1.9.13): modules that import each other in a circle, on made-up trees and on Kit's own."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

INSTALL = pathlib.Path(__file__).resolve().parents[1]
CMD = INSTALL / "shared/bin/kit-commands"
fails = 0


def ok(cond, what, more=""):
    global fails
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f" {str(more)[-500:]}"))
    fails += not cond


def run(*a):
    r = subprocess.run([sys.executable, str(CMD), "loops", *map(str, a)], capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, PYTHONUTF8="1"), timeout=120)
    return r.returncode, r.stdout, r.stderr


with tempfile.TemporaryDirectory(prefix="kit-loops-") as t:
    t = pathlib.Path(t)
    (t / "shared").mkdir()
    for name, text in {"kit_aa": "import kit_bb\n", "kit_bb": "import kit_cc\n", "kit_cc": "X = 1\n"}.items():
        (t / f"shared/{name}.py").write_text(text, encoding="utf-8")
    c, o, e = run("--root", t)
    ok(c == 0 and "Traceback" not in e, "a tree with no circle passes", (c, o, e))
    (t / "shared/kit_cc.py").write_text("import kit_aa\n", encoding="utf-8")
    c, o, e = run("--root", t)
    ok(c == 1 and all(n in o for n in ("kit_aa", "kit_bb", "kit_cc")), "three modules in a circle are named, and it fails", (c, o, e))
    c, o, e = run("--root", t, "--json")
    ok(isinstance(json.loads(o), dict), "--json reads", (c, o, e))
    c, o, e = run("no_such_module", "--root", t)
    ok(c == 1 and "no_such_module" in e and "Traceback" not in e, "a module that isn't there is said, not a crash", (c, o, e))
c, o, e = run("--root", INSTALL)
ok(c == 0, "none of Kit's own modules import each other in a circle", (c, o, e))
sys.exit(1 if fails else 0)
