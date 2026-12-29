#!/usr/bin/env python3
"""The release check tells the truth on the computer it runs on (1.9.12): the code checker GitHub uses, at its version, and Windows' own
code page where the locale here only comes near it."""
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "shared"))
import kit_releasecheck as rc  # noqa: E402

good = bad = 0


def check(ok, what, got=""):
    global good, bad
    good, bad = good + bool(ok), bad + (not ok)
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f" {got}"))


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-1912-release-"))
if os.name != "nt":
    clone, tools = tmp / "clone", tmp / "tools"
    (clone / ".github/workflows").mkdir(parents=True)
    tools.mkdir()
    (clone / ".github/workflows/checks.yml").write_text("run: pipx run ruff==9.8.7 check .\n", encoding="utf-8")
    was = os.environ["PATH"]
    os.environ["PATH"] = f"{tools}:/usr/bin:/bin"

    def tool(name, body):
        (tools / name).write_text("#!/bin/sh\n" + body, encoding="utf-8")
        (tools / name).chmod(0o755)
    cmd, why = rc.ruff(clone)
    check(cmd is None and "uv tool install ruff==9.8.7" in why, "no code checker here: said, with how to get GitHub's version", (cmd, why))
    tool("ruff", "echo ruff 1.0.0\n")
    cmd, why = rc.ruff(clone)
    check(cmd is None and "1.0.0" in why, "another version isn't taken for GitHub's", (cmd, why))
    tool("uv", '[ "$3" = --offline ] && [ "$4" = ruff@9.8.7 ] && exit 0\nexit 1\n')
    cmd, why = rc.ruff(clone)
    check(cmd and cmd[1:] == ["tool", "run", "--offline", "ruff@9.8.7"], "the copy uv keeps is used, and nothing is downloaded", (cmd, why))
    tool("ruff", "echo ruff 9.8.7\n")
    cmd, why = rc.ruff(clone)
    check(cmd == [str(tools / "ruff")], "the right version on the PATH comes first", (cmd, why))
    os.environ["PATH"] = was

win = HERE / ".github/scripts/winlike"
loc = rc.western()
if not win.is_dir() or not loc or sys.version_info < (3, 10):
    print("--   the code page: not tried here (it needs the repository's stand-in, a Latin-1 or Latin-9 locale, and Python 3.10)")
else:
    code = ("import pathlib, subprocess, sys\np = pathlib.Path(sys.argv[1])\np.write_text('\\u201chi\\u201d')\n"
            "print(p.read_bytes() == b'\\x93hi\\x94', p.read_text() == '\\u201chi\\u201d')\n"
            "r = subprocess.run([sys.executable, '-c', 'print(chr(0x2014))'], capture_output=True, text=True)\nprint(r.stdout == '\\u2014\\n')\n"
            "try:\n    p.write_text('\\u2192')\n    print('taken')\nexcept UnicodeEncodeError:\n    print('refused')\n")
    env = dict(os.environ, LC_ALL=loc, PYTHONCOERCECLOCALE="0", PYTHONUTF8="0", KIT_WINLIKE_CODEPAGE="cp1252", PYTHONPATH=str(win))
    r = subprocess.run([sys.executable, "-c", code, str(tmp / "x.txt")], env=env, capture_output=True, text=True, timeout=60)
    check(r.stdout.split() == ["True", "True", "True", "refused"], "curly quotes and dashes work as on Windows, and an arrow is refused, as there", r.stdout + r.stderr)

print(f"\n1.9.12 release check tests: {good} passed, {bad} failed")
sys.exit(1 if bad else 0)
