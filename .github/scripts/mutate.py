#!/usr/bin/env python3
"""Do the tests notice? One small mistake at a time, put into a copy of Kit (1.9.8).

  python3 .github/scripts/mutate.py FILE... [--per-file 20] [--seed 1] [--tests 6] [--also TEST]... [--timeout 180]
                                    [--times RUN-LOG] [--json OUT] [--list]

For each FILE (a module in shared/, or a command in shared/bin), up to --per-file small mistakes are chosen from its own code: a
comparison turned round (== for !=, < for <=), "and" for "or", a "not" dropped, True for False, a small number one higher. Each is
written into a copy of the repository, alone, and the tests that name the file are run there (--tests of them at most, the quickest
first when --times gives a run's log; --also adds one by name). A mistake some test fails on was noticed. One that leaves every test
green wasn't, and it's listed with its line, what was changed, and the tests that stayed green: either the line doesn't matter, or
nothing checks what it does.

Nothing in the repository itself is changed: the copy is in the temporary folder, and it's removed at the end. A test that already
fails in the unchanged copy is left out, and said. --list shows the mistakes it would try and runs nothing. Standard library only.
"""
import argparse
import ast
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
SWAP = {ast.Eq: ("==", "!="), ast.NotEq: ("!=", "=="), ast.Lt: ("<", "<="), ast.LtE: ("<=", "<"), ast.Gt: (">", ">="), ast.GtE: (">=", ">"),
        ast.In: (" in ", " not in "), ast.NotIn: (" not in ", " in "), ast.Is: (" is ", " is not "), ast.IsNot: (" is not ", " is ")}
PLATFORM = re.compile(r"os\.name|sys\.platform|__name__|sys\.version|hexversion")


def _offsets(src):
    out, n = [0], 0
    for line in src.splitlines(keepends=True):
        n += len(line.encode("utf-8"))
        out.append(n)
    return out


def sites(src):
    """[(line, start, end, new text, what)] for each small mistake that can be put into SRC: byte positions in its UTF-8 form."""
    tree = ast.parse(src)
    raw, off, out = src.encode("utf-8"), _offsets(src), []

    def at(node, end=False):
        return off[(node.end_lineno if end else node.lineno) - 1] + (node.end_col_offset if end else node.col_offset)

    skip = set()
    for node in ast.walk(tree):                           # the `if __name__ == "__main__":` block is how a command starts, not what it does
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and "__name__" in ast.unparse(node.test):
            skip |= {id(n) for n in ast.walk(node)}
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in SWAP:
            a, b = at(node.left, True), at(node.comparators[0])
            between = raw[a:b].decode("utf-8")
            old, new = SWAP[type(node.ops[0])]
            if PLATFORM.search(ast.get_source_segment(src, node) or "") or old.strip() not in between:
                continue
            i = between.index(old.strip())
            out.append((node.lineno, a + len(between[:i].encode()), a + len(between[:i].encode()) + len(old.strip()), new.strip(), f"{old.strip()} became {new.strip()}"))
        elif isinstance(node, ast.BoolOp) and len(node.values) >= 2:
            a, b = at(node.values[0], True), at(node.values[1])
            between = raw[a:b].decode("utf-8")
            old, new = ("and", "or") if isinstance(node.op, ast.And) else ("or", "and")
            m = re.search(rf"\b{old}\b", between)
            if m:
                s = a + len(between[:m.start()].encode())
                out.append((node.lineno, s, s + len(old), new, f"{old} became {new}"))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            a, b = at(node), at(node.operand)
            if raw[a:b].decode("utf-8").strip() == "not":
                out.append((node.lineno, a, b, "", "a not was dropped"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            out.append((node.lineno, at(node), at(node, True), str(not node.value), f"{node.value} became {not node.value}"))
        elif isinstance(node, ast.Constant) and type(node.value) is int and 0 <= node.value <= 100:
            seg = raw[at(node):at(node, True)].decode("utf-8")
            if seg.isdigit():
                out.append((node.lineno, at(node), at(node, True), str(node.value + 1), f"{node.value} became {node.value + 1}"))
    return sorted(set(out))


def mutate(src, site):
    raw = src.encode("utf-8")
    _line, a, b, new, _what = site
    out = (raw[:a] + new.encode("utf-8") + raw[b:]).decode("utf-8")
    ast.parse(out)
    return out


def tests_for(path, also=(), times=None, most=6):
    stem = path.name[:-3] if path.suffix == ".py" else path.name
    word = re.compile(r"(?<![\w-])" + re.escape(stem) + r"(?![\w-])")
    found = []
    for t in sorted((ROOT / "tests").glob("test_*")):
        if t.suffix in (".py", ".sh") and (t.name in also or t.stem in also or word.search(t.read_text(encoding="utf-8", errors="replace"))):
            found.append(t.name)
    found.sort(key=lambda n: (n not in also and n[:-3] not in also, (times or {}).get(n, 30.0), n))
    return found[:most + len(also)]


def read_times(log):
    out = {}
    for line in pathlib.Path(log).read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^(?:ok|FAIL)\s+(\S+)\s+([\d.]+)s", line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


def run_test(copy, name, timeout):
    t = copy / "tests" / name
    cmd = [sys.executable, str(t)] if t.suffix == ".py" else ["zsh" if "zsh" in (t.read_text(encoding="utf-8", errors="replace").splitlines() or [""])[0] else "bash", str(t)]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", KIT_OSV_URL="http://127.0.0.1:9")
    env.pop("KIT_DIR", None)
    try:
        r = subprocess.run(cmd, cwd=str(copy), capture_output=True, text=True, errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        return r.returncode == 0
    except subprocess.TimeoutExpired:
        return False


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--per-file", type=int, default=20)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tests", type=int, default=6)
    ap.add_argument("--also", action="append", default=[])
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--times")
    ap.add_argument("--json")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    times = read_times(a.times) if a.times else {}
    plan = []
    for f in a.files:
        p = (ROOT / f).resolve() if not os.path.isabs(f) else pathlib.Path(f)
        try:
            rel = p.relative_to(ROOT)
            src = p.read_text(encoding="utf-8")
            every = sites(src)
        except (OSError, ValueError, SyntaxError) as e:
            print(f"mutate: {f}: left out ({type(e).__name__})", file=sys.stderr)
            continue
        rnd = random.Random(f"{a.seed}:{rel.as_posix()}")
        chosen = sorted(rnd.sample(every, min(a.per_file, len(every))))
        plan.append((rel, src, chosen, len(every), tests_for(p, a.also, times, a.tests)))
    if a.list:
        for rel, src, chosen, n, tests in plan:
            print(f"{rel.as_posix()}: {len(chosen)} of {n} places; tests: {', '.join(tests) or 'NONE NAME IT'}")
            for s in chosen:
                print(f"  line {s[0]}: {s[4]}: {src.splitlines()[s[0] - 1].strip()[:110]}")
        return 0
    work = pathlib.Path(tempfile.mkdtemp(prefix="kit-mutate-"))
    copy = work / "kit"
    shutil.copytree(ROOT, copy, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__", "dist", ".ruff_cache", "node_modules"))
    report, started = [], time.time()
    try:
        for rel, src, chosen, n, tests in plan:
            good = [t for t in tests if run_test(copy, t, a.timeout)]
            row = {"file": rel.as_posix(), "places": n, "tried": 0, "noticed": 0, "missed": [], "tests": good, "left_out": [t for t in tests if t not in good]}
            report.append(row)
            print(f"\n{rel.as_posix()}: {len(chosen)} of {n} places, against {', '.join(good) or 'no test that names it'}" + (f" (already failing, left out: {', '.join(row['left_out'])})" if row["left_out"] else ""), flush=True)
            if not good:
                row["missed"] = [{"line": s[0], "what": s[4], "code": src.splitlines()[s[0] - 1].strip()[:160], "green": []} for s in chosen]
                continue
            for s in chosen:
                try:
                    (copy / rel).write_text(mutate(src, s), encoding="utf-8")
                except SyntaxError:
                    continue
                row["tried"] += 1
                by = next((t for t in good if not run_test(copy, t, a.timeout)), None)
                (copy / rel).write_text(src, encoding="utf-8")
                line = src.splitlines()[s[0] - 1].strip()[:120]
                if by:
                    row["noticed"] += 1
                    print(f"  noticed  line {s[0]}: {s[4]} ({by})", flush=True)
                else:
                    row["missed"].append({"line": s[0], "what": s[4], "code": line, "green": good})
                    print(f"  MISSED   line {s[0]}: {s[4]}: {line}", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    tried, noticed = sum(r["tried"] for r in report), sum(r["noticed"] for r in report)
    print(f"\n{noticed} of {tried} mistakes were noticed by a test, in {time.time() - started:.0f} s. The {tried - noticed} that weren't:")
    for r in report:
        for m in r["missed"]:
            print(f"  {r['file']}:{m['line']}: {m['what']}: {m['code']}" + (f"   [green: {', '.join(m['green'])}]" if m["green"] else "   [no test names this file]"))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({"seed": a.seed, "tried": tried, "noticed": noticed, "files": report}, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
