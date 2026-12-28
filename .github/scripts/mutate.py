#!/usr/bin/env python3
"""Do the tests notice? One small mistake at a time, put into a copy of Kit (1.9.8).

  python3 .github/scripts/mutate.py FILE... [--per-file 20] [--seed 1] [--tests 6] [--also TEST]... [--timeout 180]
                                    [--times RUN-LOG] [--json OUT] [--list]
  python3 .github/scripts/mutate.py --since REF [--minutes 20] [--notes OUT.md] [the same options]
        (1.9.9) what a release added: the mistakes go only into the lines of shared/ and platform/ that differ from REF, one from
        each changed file in turn until the minutes are up, and the ones no test noticed are written as a part of the release's
        notes (kit-release mistakes runs this, and the release puts the part in). Of the tests that name a file, the ones the
        release itself added are run first: they're the ones written for its lines, and by name alone they came last. A mistake
        is also tried against the tests that name the function it's in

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
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and "__name__" in (ast.get_source_segment(src, node.test) or ""):      # not ast.unparse: Python 3.8 has none
            skip |= {id(n) for n in ast.walk(node)}
        elif isinstance(node, ast.Call):                  # how a saved file is laid out (json.dumps(..., indent=1)) is read by nothing, so a mistake
            skip |= {id(k.value) for k in node.keywords if k.arg == "indent"}      # there isn't one (1.9.9: half of what a release's first try missed was this)
            if node.args and (ast.get_source_segment(src, node.func) or "") == "sys.path.insert":
                skip.add(id(node.args[0]))                # nor is where in the list a folder of Kit's own goes: first or second, it's found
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


def tests_for(path, also=(), times=None, most=6, first=()):
    """The tests that name PATH's file, MOST of them at most: the ones in FIRST before the rest (the tests a release itself added,
    1.9.9: a release's own tests are named late in the alphabet, and its first try left them out of the six), then the quickest
    when TIMES says how long each takes, then by name. ALSO are run whether or not they name it."""
    stem = path.name[:-3] if path.suffix == ".py" else path.name
    word = re.compile(r"(?<![\w-])" + re.escape(stem) + r"(?![\w-])")
    found = []
    for t in sorted((ROOT / "tests").glob("test_*")):
        if t.suffix in (".py", ".sh") and (t.name in also or t.stem in also or word.search(t.read_text(encoding="utf-8", errors="replace"))):
            found.append(t.name)
    found.sort(key=lambda n: (n not in also and n[:-3] not in also, n not in first, (times or {}).get(n, 30.0), n))
    return found if most is None else found[:most + len(also)]


def new_tests(ref):
    """The names of the tests REF doesn't have: the ones a release added. Not the ones it only changed: a release touches many old
    tests for reasons of its own (1.9.9 touched the two slowest, three minutes each, and for a while each mistake waited on both)."""
    def git(*a):
        r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, errors="replace")
        return r.stdout if r.returncode == 0 else ""
    names = git("diff", "--name-only", "--diff-filter=A", ref, "--", "tests").split("\n") + git("ls-files", "--others", "--exclude-standard", "--", "tests").split("\n")
    return {pathlib.PurePosixPath(n.strip()).name for n in names if re.fullmatch(r"tests/test_[^/]+\.(?:py|sh)", n.strip())}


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
        LAST[0] = "ok" if r.returncode == 0 else "failed"
    except subprocess.TimeoutExpired:
        LAST[0] = "timeout"                                # not a test noticing anything: its own ending (1.9.10)
    return LAST[0] == "ok"


LAST = [""]                  # how the last test run ended: ok, failed or timeout
ENDINGS = (("noticed", "a test noticed"), ("missed", "ran against a test that stayed green"), ("no_test", "had no test to run against"), ("timed_out", "ran out of time in a test"),
           ("invalid", "couldn't be made without breaking the file"), ("untried", "weren't tried in the time"))


def tally(report, untried, planned):
    """How each planned mistake ended, and whether that adds up to the plan (1.9.10; the 1.9.9 review's X42). The notes of 1.9.9 said
    32 were tried and 22 noticed, and listed eleven as missed: the eleventh had no test to be tried against, and was written among
    the ones a test had failed to notice."""
    out = {"noticed": sum(r["noticed"] for r in report), "missed": sum(len([m for m in r["missed"] if m["green"]]) for r in report),
           "no_test": sum(len([m for m in r["missed"] if not m["green"]]) for r in report), "timed_out": sum(len(r.get("timed_out", [])) for r in report),
           "invalid": sum(r.get("invalid", 0) for r in report), "untried": untried}
    out["planned"], out["adds_up"] = planned, sum(out.values()) == planned
    return out


def changed_since(ref):
    """{file: the lines that differ from REF, or None for a file REF doesn't have}: Kit's own code in shared/ and platform/ that a
    release added or changed. A mistake is only put where the release wrote something."""
    def git(*a):
        r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, errors="replace")
        return r.stdout if r.returncode == 0 else ""
    out, cur = {}, None
    for line in git("diff", "-U0", "--no-color", ref, "--", "shared", "platform").splitlines():
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@") and cur:
            m = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)
            if m:
                start, n = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
                out.setdefault(cur, set()).update(range(start, start + n))
    for f in git("ls-files", "--others", "--exclude-standard", "--", "shared", "platform").split("\n"):
        if f.strip():
            out[f.strip()] = None

    def code(f):
        p = ROOT / f
        if not p.is_file() or "/data/" in f or "__pycache__" in f:
            return False
        if p.suffix == ".py":
            return True
        try:
            return p.suffix == "" and "python" in p.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
        except OSError:
            return False
    return {f: lines for f, lines in sorted(out.items()) if code(f)}


def notes(report, tried, noticed, untried, minutes, ref, planned=None):
    """The part of a release's notes that says what no test noticed (Markdown). Each ending is counted on its own, and the counts
    add up to what was planned (1.9.10)."""
    where = f"the lines changed since {ref}" if ref else "the files named"
    t = tally(report, untried, planned if planned is not None else 0)
    if planned is None:
        t["planned"] = sum(v for k, v in t.items() if k not in ("planned", "adds_up"))
        t["adds_up"] = True
    parts = [f"{t[k]} {words}" for k, words in ENDINGS if t[k]]
    out = ["### Mistakes on purpose", "",
           f"{t['planned']} small mistake{'' if t['planned'] == 1 else 's'} planned for {where}, one at a time" + (f", for {minutes:g} minutes" if minutes else "")
           + ": " + ("; ".join(parts) if parts else "none was tried") + "."
           + ("" if t["adds_up"] else f" (These don't add up to the {t['planned']} planned: the count is wrong somewhere.)")]
    missed = [(r["file"], m) for r in report for m in r["missed"] if m["green"]]
    if missed:
        out += ["", f"No test noticed {'this one' if len(missed) == 1 else 'these ' + str(len(missed))}: either the line doesn't matter, or nothing checks what it does.", ""]
        out += [f"- `{f}` line {m['line']}: {m['what']} (`{m['code'][:100].replace('`', chr(39))}`)" for f, m in missed]
    bare = [(r["file"], m) for r in report for m in r["missed"] if not m["green"]]
    if bare:
        out += ["", f"No test names the file, so {'this one was' if len(bare) == 1 else 'these ' + str(len(bare)) + ' were'} tried against nothing:", ""]
        out += [f"- `{f}` line {m['line']}: {m['what']}" for f, m in bare]
    slow = [(r["file"], m) for r in report for m in r.get("timed_out", [])]
    if slow:
        out += ["", "A test ran out of time on " + ("this one" if len(slow) == 1 else f"these {len(slow)}") + ", which isn't the same as noticing it:", ""]
        out += [f"- `{f}` line {m['line']}: {m['what']} ({', '.join(m['tests'])})" for f, m in slow]
    return "\n".join(out) + "\n"


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--since", metavar="REF")
    ap.add_argument("--minutes", type=float, default=0)
    ap.add_argument("--hours", type=float, default=0, help="the same in hours, for a night's run (1.9.10)")
    ap.add_argument("--per-file", type=int, default=20)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tests", type=int, default=6)
    ap.add_argument("--also", action="append", default=[])
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--times")
    ap.add_argument("--json")
    ap.add_argument("--notes")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    a.minutes = a.minutes or a.hours * 60
    times = read_times(a.times) if a.times else {}
    only = changed_since(a.since) if a.since else None
    fresh = new_tests(a.since) if a.since else set()
    if only is not None and not a.files and not only:
        print(f"mutate: none of Kit's code in shared/ or platform/ differs from {a.since}, so there's nothing to try.")
    if not a.files and only is None:
        ap.error("name the files to put mistakes into, or --since REF for what changed since then")
    plan = []
    for f in (a.files or sorted(only)):
        p = (ROOT / f).resolve() if not os.path.isabs(f) else pathlib.Path(f)
        try:
            rel = p.relative_to(ROOT)
            src = p.read_text(encoding="utf-8")
            every = sites(src)
        except (OSError, ValueError, SyntaxError) as e:
            print(f"mutate: {f}: left out ({type(e).__name__})", file=sys.stderr)
            continue
        if only is not None:
            lines = only.get(rel.as_posix(), set())
            every = [s for s in every if lines is None or s[0] in lines]
        rnd = random.Random(f"{a.seed}:{rel.as_posix()}")
        chosen = rnd.sample(every, min(a.per_file, len(every)))
        if chosen or only is None:
            named = tests_for(p, a.also, times, None, fresh)
            plan.append({"rel": rel, "src": src, "chosen": chosen if a.minutes else sorted(chosen), "n": len(every), "tests": named[:a.tests + len(a.also)], "named": named})
    if a.list:
        for f in plan:
            print(f"{f['rel'].as_posix()}: {len(f['chosen'])} of {f['n']} places; tests: {', '.join(f['tests']) or 'NONE NAME IT'}")
            for s in sorted(f["chosen"]):
                print(f"  line {s[0]}: {s[4]}: {f['src'].splitlines()[s[0] - 1].strip()[:110]}")
        return 0
    work = pathlib.Path(tempfile.mkdtemp(prefix="kit-mutate-"))
    copy = work / "kit"
    shutil.copytree(ROOT, copy, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__", "dist", ".ruff_cache", "node_modules"))
    started = time.time()
    deadline = started + a.minutes * 60 if a.minutes else None
    rows = {}
    # One mistake from each file in turn, so that when the time is up every file a release touched has had some (1.9.9); with no limit, a file at a time as before.
    turns = [(f, s) for i in range(max((len(f["chosen"]) for f in plan), default=0)) for f in plan if i < len(f["chosen"]) for s in [f["chosen"][i]]] if deadline \
        else [(f, s) for f in plan for s in f["chosen"]]
    untried = 0
    base = {}                                             # each test's own run in the unchanged copy, once: (it passed, how long it took)

    def passes(t):
        if t not in base:
            began = time.time()
            base[t] = (run_test(copy, t, a.timeout), time.time() - began)
        return base[t][0]

    def pick(f):
        """The tests for one file, chosen when its turn comes (1.9.9). A release touches a hundred files and the same few tests name
        most of them: each is tried once in the unchanged copy and not again for every file, and of the tests that name a file the
        ones already tried and quick go before the ones nobody has timed. The ones the release added still go first. 20 minutes
        tried 13 mistakes the first time; most of them went on trying the same tests in a copy nothing had changed."""
        if not deadline:
            return f["tests"]
        took = {t: v[1] for t, v in base.items() if v[0]}
        failed = {t for t, v in base.items() if not v[0]}
        names = [t for t in f["named"] if t not in failed or t in f["tests"]]
        names.sort(key=lambda n: (n not in a.also and n[:-3] not in a.also, n not in fresh, took.get(n, times.get(n, 30.0)), n))
        return names[:a.tests + len(a.also)]
    words, inside = {}, {}                                # each test's own text, and each file's lines by the function they're in: read once

    def near(f, line):
        """Up to three more tests for one mistake: the ones that name the function it's in (1.9.9). Six tests are tried for a file and
        thirty may name it, and the one written for this very function was often not among the six: a line that a test does check
        was then listed as one nothing checks. A name under six letters says too little (main, load, later) and is passed over."""
        if not deadline:
            return []
        rel = f["rel"]
        if rel not in inside:
            got = {}
            try:
                fns = [n for n in ast.walk(ast.parse(f["src"])) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            except SyntaxError:
                fns = []
            for n in sorted(fns, key=lambda n: -(getattr(n, "end_lineno", n.lineno) - n.lineno)):      # the widest first, so the innermost has the last word
                for ln in range(n.lineno, getattr(n, "end_lineno", n.lineno) + 1):
                    got[ln] = n.name
            inside[rel] = got
        name = inside[rel].get(line, "")
        if len(name) < 6:
            return []
        word, found = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])"), []
        for t in f["named"]:
            if t not in words:
                try:
                    words[t] = (ROOT / "tests" / t).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    words[t] = ""
            if word.search(words[t]):
                found.append(t)
        found.sort(key=lambda t: (base.get(t, (True, times.get(t, 30.0)))[1], t))
        return found[:3]
    try:
        for f in plan if not deadline else []:
            rows[f["rel"]] = None
        for n, (f, s) in enumerate(turns):
            rel, src = f["rel"], f["src"]
            if deadline and time.time() > deadline:
                untried = len(turns) - n
                print(f"\nThe {a.minutes:g} minutes are up: {untried} of the {len(turns)} mistakes weren't tried.", flush=True)
                break
            row = rows.get(rel)
            if row is None:
                mine = pick(f)
                good = [t for t in mine if passes(t)]
                good.sort(key=lambda t: (t not in fresh, base[t][1]))      # the release's own, then the quickest: a mistake that's noticed is noticed sooner
                row = rows[rel] = {"file": rel.as_posix(), "places": f["n"], "tried": 0, "noticed": 0, "missed": [], "timed_out": [], "invalid": 0, "tests": good, "left_out": [t for t in mine if t not in good]}
                print(f"\n{rel.as_posix()}: {len(f['chosen'])} of {f['n']} places, against {', '.join(good) or 'no test that names it'}"
                      + (f" (already failing, left out: {', '.join(row['left_out'])})" if row["left_out"] else ""), flush=True)
            good = [t for t in near(f, s[0]) if t not in row["tests"] and passes(t)] + row["tests"]      # while the copy is still unchanged
            line = src.splitlines()[s[0] - 1].strip()
            if not good:
                row["missed"].append({"line": s[0], "what": s[4], "code": line[:160], "green": []})
                continue
            try:
                (copy / rel).write_text(mutate(src, s), encoding="utf-8")
            except SyntaxError:
                row["invalid"] += 1
                continue
            row["tried"] += 1
            by, slow = None, []
            for t in good:
                if run_test(copy, t, a.timeout):
                    continue
                if LAST[0] == "timeout":
                    slow.append(t)
                    continue
                by = t
                break
            (copy / rel).write_text(src, encoding="utf-8")
            if by:
                row["noticed"] += 1
                print(f"  noticed  {rel.name} line {s[0]}: {s[4]} ({by})", flush=True)
            elif slow:
                row["timed_out"].append({"line": s[0], "what": s[4], "code": line[:120], "tests": slow})
                print(f"  TIMED OUT {rel.name} line {s[0]}: {s[4]} ({', '.join(slow)})", flush=True)
            else:
                row["missed"].append({"line": s[0], "what": s[4], "code": line[:120], "green": good})
                print(f"  MISSED   {rel.name} line {s[0]}: {s[4]}: {line[:120]}", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    report = [r for r in rows.values() if r is not None]
    for r in report:
        r["missed"].sort(key=lambda m: m["line"])
    tried, noticed = sum(r["tried"] for r in report), sum(r["noticed"] for r in report)
    print(f"\n{noticed} of {tried} mistakes were noticed by a test, in {time.time() - started:.0f} s. The {sum(len(r['missed']) for r in report)} that weren't:")
    for r in report:
        for m in r["missed"]:
            print(f"  {r['file']}:{m['line']}: {m['what']}: {m['code']}" + (f"   [green: {', '.join(m['green'])}]" if m["green"] else "   [no test names this file]"))
    doc = {"seed": a.seed, "tried": tried, "noticed": noticed, "untried": untried, "files": report, "endings": tally(report, untried, len(turns))}
    said = doc["endings"]
    print("Of the " + str(said["planned"]) + " planned: " + "; ".join(f"{said[k]} {w}" for k, w in ENDINGS) + "." + ("" if said["adds_up"] else " THESE DON'T ADD UP."))
    if a.since:
        doc["since"] = a.since
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        tree = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "shared", "platform"], capture_output=True, text=True).stdout.strip()
        doc["head"], doc["clean"] = head, not tree
    if a.minutes:
        doc["minutes"] = a.minutes
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    if a.notes:
        pathlib.Path(a.notes).write_text(notes(report, tried, noticed, untried, a.minutes, a.since, len(turns)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
