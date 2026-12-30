"""kit_loops: Kit's modules that load each other, and the commands each one reaches (kit-commands loops, 1.9.13).

  graph(root)           ({module: the modules it loads}, {command: the modules it loads}), read from the code; nothing is run
  loops(loads)          the smallest loop through each knot of modules that load each other, shortest first
  touched(name, ...)    the commands a module reaches, directly or through others

Your own modules (.install/bin/_*.py) are read with Kit's. A module loaded inside a function counts: it's how a loop hides until the
day the function runs. One loaded by its path isn't seen (GitHub's check names those). Standard library only; Python 3.8 and later.
"""
import ast
import pathlib


def _names(text, known):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            out.add(n.module.split(".")[0])
    return out & known


def graph(root):
    root = pathlib.Path(root)
    files = {p.stem: p for d in ("shared", "bin") for p in sorted((root / d).glob("*.py"))}
    known = set(files)
    loads = {n: (_names(p.read_text(encoding="utf-8", errors="replace"), known) or set()) - {n} for n, p in files.items()}
    commands = {}
    for d in ("shared/bin", "bin"):
        for p in sorted((root / d).iterdir()) if (root / d).is_dir() else ():
            if not p.is_file() or p.suffix or p.name.startswith("."):
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            if "python" in text[:200].split("\n", 1)[0]:
                commands[p.name] = _names(text, known) or set()
    return loads, commands


def reach(start, loads):
    seen, stack = set(), list(start)
    while stack:
        at = stack.pop()
        if at not in seen:
            seen.add(at)
            stack.extend(loads.get(at, ()))
    return seen


def _shortest(start, loads):
    """The shortest way from START back to itself, or None."""
    ways, seen = [[start]], set()
    while ways:
        nxt = []
        for way in ways:
            for to in sorted(loads.get(way[-1], ())):
                if to == start:
                    return way + [start]
                if to not in seen:
                    seen.add(to)
                    nxt.append(way + [to])
        ways = nxt
    return None


def loops(loads):
    left, out = {n for n in loads if n in reach(loads[n], loads)}, []
    while left:
        knot = {n for n in left if n in reach(loads[min(left)], loads) and min(left) in reach(loads[n], loads)}
        out.append(min((_shortest(n, loads) for n in sorted(knot)), key=len))
        left -= knot
    return sorted(out, key=lambda w: (len(w), w))


def touched(name, loads, commands):
    return sorted(c for c, first in commands.items() if name in reach(first, loads))


def _some(names, n=6):
    return ", ".join(names[:n]) + (f", and {len(names) - n} more" if len(names) > n else "") if names else "none"


def cmd(argv):
    import json
    import kit_desk as desk
    usage, names, root, as_json, rest = "kit-commands loops [MODULE ...] [--json] [--root DIR]", [], None, False, list(argv)
    while rest:
        a = rest.pop(0)
        if a == "--json":
            as_json = True
        elif a == "--root" and rest:
            root = rest.pop(0)
        elif a.startswith("-"):
            desk.done([a], usage)
        else:
            names.append(a)
    root = pathlib.Path(root).expanduser() if root else pathlib.Path(__file__).resolve().parents[1]
    loads, commands = graph(root)
    if not loads:
        raise desk.Fail(f"there are no modules of Kit's in {root}.")
    unknown = [n for n in (x[:-3] if x.endswith(".py") else x for x in names) if n not in loads]
    if unknown:
        raise desk.Fail(f"no module of Kit's is called {', '.join(unknown)}.")
    names = [x[:-3] if x.endswith(".py") else x for x in names]
    found = loops(loads)
    if as_json:
        print(json.dumps({"modules": len(loads), "loops": [{"way": w, "commands": sorted({c for m in w for c in touched(m, loads, commands)})} for w in found],
                          "asked": {n: {"loads": sorted(loads[n]), "loaded_by": sorted(m for m in loads if n in loads[m]), "commands": touched(n, loads, commands)} for n in names}}, indent=1))
        return 1 if found else 0
    for n in names:
        reached = touched(n, loads, commands)
        print(f"{n}: loads {_some(sorted(loads[n]))}\n  loaded by {_some(sorted(m for m in loads if n in loads[m]))}\n  reaches {len(reached)} command{'' if len(reached) == 1 else 's'}: {_some(reached, 12)}")
    if found:
        print(f"{len(found)} loop{'' if len(found) == 1 else 's'} among {len(loads)} modules, the smallest way round each:")
        for w in found:
            reached = sorted({c for m in w for c in touched(m, loads, commands)})
            print(f"  {' -> '.join(w)}\n    reaches {_some(reached, 12)}")
        print("What they both need belongs in a third module, below them.")
    else:
        print(f"None of Kit's {len(loads)} modules load each other in a loop.")
    return 1 if found else 0
