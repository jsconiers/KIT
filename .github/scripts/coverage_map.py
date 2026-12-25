#!/usr/bin/env python3
"""Which lines of Kit's shared code no test runs, the ones that delete, send, publish, or change something first (1.9.3).

  python3 .github/scripts/coverage_map.py --run [--jobs N] [--only NAME]...    run the tests with coverage on, then the map
  python3 .github/scripts/coverage_map.py --data FILE                          the map from a coverage.py data file

Kit's tests start its commands as programs of their own, so coverage starts in each one too. Needs the coverage package; the map is
Markdown, for the summary page GitHub shows. A line no test reaches isn't wrong; it's one nobody would hear from if it broke.
"""
import argparse
import ast
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
RISKY = [("deletes", re.compile(r"\.unlink\(|rmtree\(|os\.remove\(|os\.rmdir\(|git.*reset")),
         ("sends", re.compile(r"send_message|osascript|sendmail|--send\b|urlopen\(|\.Send\(")),
         ("publishes", re.compile(r"[\"']push[\"']|gh.*release|copytree\(|publish")),
         ("overwrites", re.compile(r"write_text\(|write_bytes\(|os\.replace\(|kit_save\.|kit_ledger\.save"))]


def run_tests(jobs, only):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-cov-"))
    rc = tmp / "coveragerc"
    rc.write_text(f"[run]\nparallel = True\ndata_file = {tmp}/data\nsource =\n    {ROOT / 'shared'}\ninclude =\n    */shared/*\n", encoding="utf-8")
    (tmp / "start").mkdir()
    (tmp / "start/sitecustomize.py").write_text("import coverage\ncoverage.process_startup()\n", encoding="utf-8")
    env = dict(os.environ, COVERAGE_PROCESS_START=str(rc), PYTHONPATH=os.pathsep.join([str(tmp / "start"), os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep))
    cmd = [sys.executable, str(ROOT / ".github/scripts/run_tests.py"), "--jobs", str(jobs), "--timeout", "2400"]
    for n in only:
        cmd += ["--only", n]
    r = subprocess.run(cmd, env=env, stdout=sys.stderr, cwd=str(ROOT))
    return tmp, r.returncode


def lines_run(data):
    """{path under shared/: lines run}; a copy of Kit in a test's temporary folder counts for the file it was copied from."""
    import coverage
    out = {}
    files = sorted(data.glob("data.*")) if data.is_dir() else [data]
    for f in files:
        d = coverage.CoverageData(basename=str(f), no_disk=False)
        try:
            d.read()
        except coverage.CoverageException:
            continue
        for p in d.measured_files():
            q = p.replace(os.sep, "/")
            if "/shared/" in q:
                out.setdefault(q.rsplit("/shared/", 1)[1], set()).update(d.lines(p) or [])
    return out


def code_lines(text):
    """The first line of each statement that does something, and the function it's in."""
    out = {}

    def walk(node, name):
        for ch in ast.iter_child_nodes(node):
            inner = ch.name if isinstance(ch, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) else name
            if isinstance(ch, ast.stmt) and not isinstance(ch, (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom, ast.Global, ast.Pass)) \
                    and not (isinstance(ch, ast.Expr) and isinstance(ch.value, ast.Constant)):
                out[ch.lineno] = name
            walk(ch, inner)
    walk(ast.parse(text), "")
    return out


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--data", type=pathlib.Path)
    ap.add_argument("--jobs", type=int, default=max(2, os.cpu_count() or 2))
    ap.add_argument("--only", action="append", default=[])
    a = ap.parse_args(argv)
    if not a.run and not a.data:
        ap.error("--run or --data")
    tmp, rc = run_tests(a.jobs, a.only) if a.run else (a.data, 0)
    try:
        ran = lines_run(tmp)
    finally:
        if a.run:
            shutil.rmtree(tmp, ignore_errors=True)
    rows, risky, total, hit = [], [], 0, 0
    for p in sorted((ROOT / "shared").rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if p.suffix != ".py" and not text.startswith("#!/usr/bin/env python3"):
            continue
        name, src = p.relative_to(ROOT / "shared").as_posix(), text.splitlines()
        code, got = code_lines(text), ran.get(p.relative_to(ROOT / "shared").as_posix(), set())
        miss = [n for n in code if n not in got]
        total, hit = total + len(code), hit + len(code) - len(miss)
        if code:
            rows.append((len(miss), name, len(code)))
        for n in miss:
            for kind, rx in RISKY:
                if rx.search(src[n - 1]):
                    risky.append((kind, name, n, code[n], src[n - 1].strip()[:90]))
                    break
    print(f"# What no test reaches\n\n{hit:,} of {total:,} lines run in a test ({100 * hit / max(1, total):.0f}%)." + (" Some tests failed, so this may be short." if rc else ""))
    print(f"\n## Lines that change something ({len(risky)})\n")
    for kind, _rx in RISKY:
        some = [r for r in risky if r[0] == kind]
        if some:
            print(f"\n**{kind.title()}** ({len(some)})\n")
            for _k, f, n, fn, line in some[:40]:
                print(f"- `{f}:{n}` {fn + ': ' if fn else ''}`{line.replace('`', chr(39))}`")
            if len(some) > 40:
                print(f"- and {len(some) - 40} more")
    print("\n## Files with the most untested\n\n| File | Not run | Lines |\n|---|---:|---:|")
    for m, f, n in sorted(rows, reverse=True)[:30]:
        print(f"| {f} | {m} | {n} |")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
