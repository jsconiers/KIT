"""kit_examples: the manuals held against the commands they describe (1.9.5), and what a simple question waits for.

  examples(root)            [{"file", "line", "text", "why"}]: a command in a manual that isn't Kit's, a subcommand its code never names,
                            or an option it doesn't have. Each command's own code is read; nothing is run
  timings(names, tries)     {command: {"ms", "loads"}}: its --help, the quickest of a few tries, and Kit's own modules it loads first
  slower(now, before)       [(command, was, is)]: half as slow again as before, and 60 ms more at least

Standard library only.
"""
import os
import pathlib
import re
import subprocess
import sys
import time

import kit_opts

MANUALS = ("README.md", "INSTALL.md", "DEPENDENCIES.md", "GOVERNANCE.md", "ONBOARDING.md", "DESIGN.md", "kit/KIT.md", "KIT.md")
CODE = re.compile(r"`([^`\n]+)`")
CALL = re.compile(r"^(?:[A-Z_]+=\S+\s+)*(kit-[a-z0-9]+(?:-[a-z0-9]+)*)(?:\s+(.*))?$")
WORD = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


def manuals(root):
    root = pathlib.Path(root)
    out = [root / m for m in MANUALS if (root / m).is_file()]
    for d in ("kit/desks", "desks", "docs"):
        out += sorted((root / d).glob("*.md")) if (root / d).is_dir() else []
    return out


def shown(path):
    """[(line number, a command as a manual shows it)]: code in a line, and the lines of a fenced block."""
    out, fence = [], False
    for n, ln in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if ln.lstrip().startswith("```"):
            fence = not fence
        elif fence:
            out.append((n, ln.strip().lstrip("$ ")))
        else:
            out += [(n, c.strip()) for c in CODE.findall(ln)]
    return out


def quoted(path, seen={}):  # noqa: B006 - read once for a file
    """Every word a command's code has in quotes: its subcommands are among them. Its own modules' too."""
    key = str(path)
    if key not in seen:
        shared, todo, done, words = pathlib.Path(path).resolve().parent.parent, [pathlib.Path(path).resolve()], set(), set()
        while todo:
            p = todo.pop()
            if p in done:
                continue
            done.add(p)
            text = kit_opts._read(p)
            words |= set(re.findall(r"""["']([a-z0-9][\w -]*)["']""", text))
            for n in re.findall(r"\b(?:import|from)\s+(_?[a-z][a-z0-9_]*)", text):
                for d in (p.parent, shared):
                    if (d / f"{n}.py").is_file():
                        todo.append(d / f"{n}.py")
        seen[key] = {w for x in words for w in [x, *x.split()]}
    return seen[key]


def names_in(root):
    """Every kit- name Kit's code uses for something that isn't a command: a Keychain entry, a program it builds, a folder."""
    out = set()
    for d in ("shared", "platform", ".install/platform"):
        for p in (pathlib.Path(root) / d).rglob("*") if (pathlib.Path(root) / d).is_dir() else []:
            if p.is_file() and p.suffix in ("", ".py", ".sh", ".ps1", ".swift", ".template") and "__pycache__" not in p.parts:
                out |= set(re.findall(r"(?<![\w-])kit-[a-z0-9]+(?:-[a-z0-9]+)*", kit_opts._read(p)))
    return out


def examples(root, bins=None, extra=()):
    root = pathlib.Path(root)
    where = {}
    for d in bins or [root / "shared/bin"]:
        if pathlib.Path(d).is_dir():
            where.update({p.name: p for p in pathlib.Path(d).iterdir() if p.is_file() and p.name.startswith("kit-")})
    out, options, others = [], {}, names_in(root)
    for f in manuals(root):
        for n, text in shown(f):
            m = CALL.match(re.split(r"\s+(?:\||&&|;|>|#|--)\s+|\s*&&\s*", text)[0])
            if not m or re.search(r"[*…]", m.group(1)):
                continue
            name, rest = m.group(1), re.sub(r'"[^"]*"|\'[^\']*\'', " X ", m.group(2) or "")
            row = {"file": str(f.relative_to(root)), "line": n, "text": text[:120]}
            tried = re.match(r"\s*(kit-[a-z0-9-]+)(?=\s|$)(.*)", rest) if name == "kit-try" else None
            if tried:                                     # what's tried is the command that's checked (1.9.13)
                name, rest = tried.groups()
            if name not in where:
                if name not in extra and (rest.strip() or name not in others):     # a login's or a folder's name, in the code too
                    out.append(dict(row, why=f"{name} isn't a command here"))
                continue
            p = where[name]
            if name not in options:
                options[name] = kit_opts.known(str(p)) | {"--help"}
            for o in re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", rest):
                if o not in options[name]:
                    out.append(dict(row, why=f"{name} has no option {o}"))
            first = rest.split()[0] if rest.split() else ""
            first = first.strip("[]()").split("|")[0]
            if WORD.fullmatch(first) and "." not in first and first not in quoted(p) and "/" not in first:
                out.append(dict(row, why=f"{name} never names {first!r}"))
    return out


def timings(paths, tries=3):
    out = {}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for p in paths:
        p, best, loads, costly = pathlib.Path(p), None, [], []
        for i in range(tries):
            t = time.monotonic()
            r = subprocess.run([sys.executable, *(["-X", "importtime"] if i == 0 else []), str(p), "--help"], capture_output=True, encoding="utf-8", errors="replace",
                               stdin=subprocess.DEVNULL, env=env, timeout=60)
            took = (time.monotonic() - t) * 1000
            if i == 0:
                loads = [m.group(1) for m in re.finditer(r"(?m)^import time:.*\|\s+(kit_\w+)\s*$", r.stderr)]
                costly = heaviest(r.stderr)
            else:
                best = took if best is None else min(best, took)
        out[p.name] = {"ms": round(best), "loads": loads, "costly": costly}
    return out


def heaviest(importtime, most=3):
    """[(module, ms)]: the parts that took longest to load, each with everything it loads itself, from Python's own account of a
    start (-X importtime), top-level imports only (1.9.10). So the slowest commands can say what makes them slow."""
    rows = []
    for m in re.finditer(r"(?m)^import time:\s+(\d+)\s+\|\s+(\d+)\s+\|(\s+)(\S+)\s*$", importtime or ""):
        if len(m.group(3)) <= 1 and m.group(4) not in ("site", "encodings", "sitecustomize"):
            rows.append((m.group(4), round(int(m.group(2)) / 1000, 1)))
    return sorted(rows, key=lambda r: -r[1])[:most]


def slower(now, before):
    return sorted(((n, before[n]["ms"], x["ms"]) for n, x in now.items() if n in before and x["ms"] > before[n]["ms"] * 1.5 and x["ms"] - before[n]["ms"] >= 60),
                  key=lambda r: r[1] - r[2])
