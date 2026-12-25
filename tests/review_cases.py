"""Cases from a code review, each with the finding's number, a small invented input and what should come of it (1.9.3).

A test file writes `@case("T14", "Undo numbers can move between preview and approval")` over a function that gives (ok, what happened),
and ends with `run_all()`. tests/review-findings.json lists the findings each review left to fix; `python3 tests/review_cases.py` says
which of them have no case that can be run again."""
import json, os, pathlib, re, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHARED = ROOT / "shared"
CASES = []
HOMES = []                                       # what this run made, and all it takes away
LOAD = """import sys
sys.path[:0] = [{shared!r}]
def cmd(name):
    import importlib.machinery, importlib.util
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_") + "_tried", {shared!r} + "/bin/" + name)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(m)
    return m
"""


def case(ident, title):
    def keep(f):
        CASES.append((ident, title, f))
        return f
    return keep


class Kit:
    """A Kit of its own, in a home of its own, on a Monday morning."""
    now = "2026-12-21T09:00:00"

    def __init__(self):
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="kitcase-")).resolve()
        HOMES.append(self.home)
        self.kit = self.home / "Claude/Agents/kit"
        for d in (self.kit / ".install/shared/morning", self.kit / ".install/shared/bin", self.kit / "briefs", self.home / ".claude"):
            d.mkdir(parents=True)
        self.put(".install/shared/morning/config", 'OWNER_NAME="Pat"\nREST_DAY="off"\n')
        self.put("QUEUE.md", "# Queue\n\n## Pat\n\n")

    def put(self, name, what):
        p = self.kit / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(what if isinstance(what, str) else json.dumps(what), encoding="utf-8")
        return p

    def env(self, **more):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "GIT_CONFIG", "CLAUDE_CODE", "XPC_", "TERM_SESSION"))}
        e.update(HOME=str(self.home), USERPROFILE=str(self.home), KIT_DIR=str(self.kit), TZ="America/New_York", KIT_TODAY=self.now[:10], KIT_NOW=self.now,
                 KIT_OSV_URL="http://127.0.0.1:9", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", **more)
        return e

    def run(self, name, *args, **more):
        """(exit, out, err) of one of Kit's commands."""
        r = subprocess.run([sys.executable, str(SHARED / "bin" / name), *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                           env=self.env(**more), timeout=180, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout, r.stderr

    def code(self, text, **more):
        """(exit, out, err) of some Python with Kit's shared folder on its path, and cmd(NAME) for one of its commands."""
        r = subprocess.run([sys.executable, "-c", (LOAD.format(shared=str(SHARED)) + text).encode("ascii", "backslashreplace").decode()], capture_output=True, text=True, encoding="utf-8",
                           env=self.env(**more), timeout=180, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout, r.stderr

    def holds(self, mark):
        """The files with MARK anywhere in them."""
        return sorted(p.relative_to(self.kit).as_posix() for p in self.kit.rglob("*") if p.is_file() and mark.encode() in p.read_bytes())


def run_all(kits=None):
    want, bad, ran = set(sys.argv[1:]), 0, 0
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")               # a case's own words may be in any alphabet
    odd = want - {c[0] for c in CASES}
    if odd:                                                       # nothing would have run for it, and that isn't a pass
        print(f"no case called {', '.join(sorted(odd))} here; it may be in another review's tests, or beside the desk it's about", file=sys.stderr)
        return 2
    for ident, title, f in CASES:
        if want and ident not in want:
            continue
        ran += 1
        try:
            ok, got = f()
        except Exception as e:                                   # a case that can't be set up is one that failed
            ok, got = False, repr(e)
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {ident:<4} {title}" + ("" if ok else f"\n     {got!r}"[:1500]))
    for p in HOMES:
        shutil.rmtree(p, ignore_errors=True)
    print(f"\n{ran} case(s), {bad} failed")
    return 1 if bad else 0


def missing():
    """[(review, id, title)] of the findings listed with no case in the tests."""
    have = {}
    for p in sorted(pathlib.Path(__file__).resolve().parent.glob("test_review_*.py")):
        text = p.read_text(encoding="utf-8")
        of = re.search(r'(?m)^REVIEW = "([^"]+)"', text)
        have.setdefault(of.group(1) if of else "", set()).update(re.findall(r'(?m)^@case\("([^"]+)"', text))
    known = json.loads((pathlib.Path(__file__).resolve().parent / "review-findings.json").read_text(encoding="utf-8"))["reviews"]
    return [(rev, i, t) for rev, rows in known.items() for i, t in rows.items() if i not in have.get(rev, set())]


if __name__ == "__main__":
    gone = missing()
    for rev, i, t in gone:
        print(f"{rev} {i}: {t}: no case that can be run again")
    print("Every finding listed has a case." if not gone else f"{len(gone)} without one.")
    sys.exit(1 if gone else 0)
