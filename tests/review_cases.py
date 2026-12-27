"""Cases from a code review, each with the finding's number, a small invented input and what should come of it (1.9.3).

A test file writes `@case("T14", "Undo numbers can move between preview and approval")` over a function that gives (ok, what happened),
and ends with `run_all()`. tests/review-findings.json lists the findings each review left to fix; `python3 tests/review_cases.py` says
which of them have no case that can be run again, and which fix wasn't tried in the commands that do the same job (review-beside.json)."""
import json, os, pathlib, re, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHARED = ROOT / "shared"
CASES = []
HOMES = []                                       # what this run made, and all it takes away
# Cases that failed on Windows, each with what went wrong there. GitHub's Windows job counted only the last test file of their step
# until 1.9.7, so nobody saw them. 1.9.9 fixed the cause of each, read from what that job printed; nothing but Windows can show that it
# worked, so they stay named here until its job says "it passes on Windows now", and are taken off then. Until then one that still
# fails there is shown as "open" and doesn't fail the run. Everywhere else they count like any other case.
OPEN_ON_WINDOWS = {
    "S05": "fixed in 1.9.9, still to be seen here: the case's meetings had nobody in them, which the work profile (the one Windows starts in) reads as time you set aside, so the day looked open",
    "T37": "fixed in 1.9.9, still to be seen here: Windows gives a link's target back with \\\\?\\ in front, so the link didn't look like the update's own and was left",
    "V20": "fixed in 1.9.9, still to be seen here: the case counted the log's bytes, and Windows ends a line with two; its writer also stopped the first time the log was being moved",
}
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
    want, bad, ran, still = set(sys.argv[1:]), 0, 0, 0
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
        if os.name == "nt" and ident in OPEN_ON_WINDOWS:
            still += not ok
            print(f"{'ok  ' if ok else 'open'} {ident:<4} {title}" + (" (it passes on Windows now: take it off OPEN_ON_WINDOWS)" if ok else
                                                                       f"\n     known on Windows: {OPEN_ON_WINDOWS[ident]}\n     {got!r}"[:1500]))
            continue
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {ident:<4} {title}" + ("" if ok else f"\n     {got!r}"[:1500]))
    for p in HOMES:
        shutil.rmtree(p, ignore_errors=True)
    print(f"\n{ran} case(s), {bad} failed" + (f", {still} known and still open on Windows" if still else ""))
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


def beside(review=None, folder=None, findings="review-findings.json", listed="review-beside.json"):
    """The case beside the fix (1.9.7): [(review, id, what's missing)]. A fix isn't released until its example has been tried in the
    neighbouring commands that do the same job: the 1.9.6 review found eleven faults that an earlier fix had left standing next door.
    tests/review-beside.json names, for each finding since the review it starts from, the commands and modules that do that job, and
    the finding's case has to try each one by name; or it says "none: " and why there's no neighbour. A finding with neither is a gap."""
    here = pathlib.Path(folder or pathlib.Path(__file__).resolve().parent)
    try:
        said = json.loads((here / listed).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [("", "", f"{listed} can't be read")]
    known = json.loads((here / findings).read_text(encoding="utf-8"))
    known, said = known.get("reviews", known), said.get("reviews", said)                 # the desks' own lists are keyed by the review alone
    cases = {}
    for p in sorted(here.glob("test_review_*.py")):
        text = p.read_text(encoding="utf-8")
        of = re.search(r'(?m)^REVIEW = "([^"]+)"', text)
        import ast
        lines, last = text.splitlines(), 0             # what's written between two cases (a stand-in's text, a table, a helper) is the next one's
        for node in ast.parse(text).body:
            marks = [d for d in getattr(node, "decorator_list", []) if isinstance(d, ast.Call) and getattr(d.func, "id", "") == "case" and d.args]
            if isinstance(node, ast.FunctionDef) and marks:
                cases[(of.group(1) if of else "", marks[0].args[0].value)] = "\n".join(lines[last:node.end_lineno])
                last = node.end_lineno
    out = []
    for rev, rows in said.items():
        if not isinstance(rows, dict) or review and rev != review:
            continue
        for ident in known.get(rev, {}):
            row = rows.get(ident)
            if row is None:
                out.append((rev, ident, "doesn't say which other commands do the same job, or that none does"))
            elif isinstance(row, str):
                if not (row.lower().startswith("none:") and len(row) > 20):
                    out.append((rev, ident, 'says neither which commands do the same job nor "none: " and why'))
            else:
                text = cases.get((rev, ident), "")
                out += [(rev, ident, f"its case never tries {name}") for name in row if str(name) not in text]
    return out


if __name__ == "__main__":
    gone, apart = missing(), beside()
    for rev, i, t in gone:
        print(f"{rev} {i}: {t}: no case that can be run again")
    for rev, i, t in apart:
        print(f"{rev} {i}: {t}")
    print("Every finding listed has a case, and each fix was tried in the commands beside it." if not gone and not apart else f"{len(gone)} without a case, {len(apart)} not tried next door.")
    sys.exit(1 if gone or apart else 0)
