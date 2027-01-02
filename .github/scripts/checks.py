#!/usr/bin/env python3
"""Kit's automated checks. GitHub Actions runs them on every push; they also run locally:

  python3 .github/scripts/checks.py

1. Shell: `zsh -n` or `bash -n` on every shell script (by shebang, or .sh).
2. Python: every .py file, and every script whose shebang is python, compiles.
3. PowerShell: every .ps1 and .psm1 parses (needs pwsh).
4. Job templates: every .plist and .plist.template parses, with its placeholders filled in.
5. JSON: every .json file parses.
6. Personal details: when SCAN_PATTERNS is set (a repository secret, one regular expression per
   line), no tracked file matches any of them. Matches are reported by file, line, and pattern
   number, never by the pattern itself. A match ending in ".md" is a Claude Code @-import of a
   file, not an address, and isn't counted. The copyright line in LICENSE, and in the license of
   each third-party file Kit ships (LICENSES below), names the copyright holder on purpose and isn't
   scanned; the rest of each license is. The fourth Gospel's name in a Bible
   reference (a chapter and verse, a numbered letter, or the name alone in quotes, as in the library's
   table of books) isn't a person's name and isn't counted either, as in export_public.py.
7. Command registry: `kit-commands check`: every command in shared/bin is registered in shared/commands.json,
   and the lists written from it (the README's command tables, the installers' command lists, kit_setup.py's
   rules, kit_permissions.py's RECORD_COMMANDS) are current; DEPENDENCIES.md mentions every command.

Exits 1 if anything fails.
"""
import ast
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True).stdout
FILES = [ROOT / f for f in listed.splitlines() if f and (ROOT / f).is_file()]
fails = []
counts = {}


def rel(p):
    return str(p.relative_to(ROOT))


def shebang(p):
    try:
        with open(p, "rb") as fh:
            first = fh.readline(200).decode(errors="ignore")
    except OSError:
        return ""
    return first if first.startswith("#!") else ""


shell, py, ps, plists, jsons = [], [], [], [], []
for p in FILES:
    sb, name = shebang(p), p.name
    if name.endswith((".ps1", ".psm1")):
        ps.append(p)
    elif name.endswith(".py") or "python" in sb:
        py.append(p)
    elif name.endswith(".sh") or re.search(r"\b(zsh|bash|sh)\b", sb):
        shell.append((p, "bash" if re.search(r"\b(bash|sh)\b", sb) and "zsh" not in sb else "zsh"))
    elif name.endswith((".plist", ".plist.template")):
        plists.append(p)
    elif name.endswith(".json"):
        jsons.append(p)

# 1. Shell
for p, sh in shell:
    if not shutil.which(sh):
        fails.append(f"{rel(p)}: {sh} isn't installed, so it wasn't checked")
        continue
    r = subprocess.run([sh, "-n", str(p)], capture_output=True, text=True)
    if r.returncode:
        fails.append(f"{rel(p)}: {r.stderr.strip()[:300]}")
counts["shell scripts"] = len(shell)

# 2. Python
for p in py:
    try:
        compile(p.read_text(encoding="utf-8"), str(p), "exec")
    except SyntaxError as e:
        fails.append(f"{rel(p)}:{e.lineno}: {e.msg}")
counts["Python files"] = len(py)

# 3. PowerShell
if ps:
    pwsh = shutil.which("pwsh")
    if not pwsh:
        fails.append("pwsh isn't installed, so the PowerShell files weren't checked")
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".ps1", delete=False) as tf:
            tf.write("$bad = 0\n"
                     "foreach ($f in $args) {\n"
                     "  $errs = $null\n"
                     "  [void][System.Management.Automation.Language.Parser]::ParseFile($f, [ref]$null, [ref]$errs)\n"
                     "  foreach ($x in $errs) { Write-Output (\"{0}:{1}: {2}\" -f $f, $x.Extent.StartLineNumber, $x.Message); $bad = 1 }\n"
                     "}\n"
                     "exit $bad\n")
        r = subprocess.run([pwsh, "-NoProfile", "-File", tf.name, *map(str, ps)], capture_output=True, text=True)
        os.unlink(tf.name)
        for line in (r.stdout + r.stderr).splitlines():
            if line.strip():
                fails.append(line.replace(str(ROOT) + os.sep, "").strip()[:300])
counts["PowerShell files"] = len(ps)

# 4. Job templates
for p in plists:
    text = p.read_text(encoding="utf-8").replace("{{USER}}", "runner").replace("{{HOME}}", "/Users/runner")
    try:
        plistlib.loads(text.encode())
    except Exception as e:  # noqa: BLE001
        fails.append(f"{rel(p)}: doesn't parse ({e})")
counts["job templates"] = len(plists)

# 5. JSON
for p in jsons:
    try:
        json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        fails.append(f"{rel(p)}: {e}")
counts["JSON files"] = len(jsons)

# 5a. Errors caught without a word (1.9.3): in the shared code, a handler for every kind of error says so (kit_logs.note()), prints,
# raises, uses the error, or has "quiet:" and a reason beside it. A brief section that quietly came back empty hid behind one.
def says_nothing(node, lines):
    if not (node.type is None or ast.unparse(node.type) in ("Exception", "BaseException")):
        return False
    body = [x for y in node.body for x in ast.walk(y)]
    if node.name and any(isinstance(x, ast.Name) and x.id == node.name for x in body) or any(isinstance(x, ast.Raise) for x in body):
        return False
    text = "\n".join(lines[node.lineno - 1:node.end_lineno])
    return not re.search(r"kit_logs\.note\(|\bprint\(|sys\.exit|exc_info|quiet: \w", text)


TREES = {}
if sys.version_info >= (3, 9):                 # (ast.unparse)
    for p in py:
        if rel(p).startswith("shared/"):
            text = p.read_text(encoding="utf-8")
            TREES[rel(p)] = tree = ast.parse(text)
            for n in ast.walk(tree):
                if isinstance(n, ast.ExceptHandler) and says_nothing(n, text.split("\n")):
                    fails.append(f"{rel(p)}:{n.lineno}: this catches every error and says nothing; call kit_logs.note(), or put 'quiet:' and why beside it")

# 5c. What Python 3.8 doesn't have (1.9.3): the oldest Kit promises to run on. A line that asks sys.version_info first is fine.
# Since 1.9.9 the tests and the platform folders are read too, a file has to be Python 3.8 can read at all, and two dicts joined with |
# (3.9) fail here: 1.9.8 had one in a module and one in a test, and only a full run on 3.8 found them.
NEWER = {"is_relative_to": "3.9", "removeprefix": "3.9", "removesuffix": "3.9", "with_stem": "3.9", "randbytes": "3.9", "lcm": "3.9",
         "readlink": "3.9 on a path", "hardlink_to": "3.10", "pairwise": "3.10", "bit_count": "3.10", "batched": "3.12"}
ALL_TREES = dict(TREES)
if sys.version_info >= (3, 9):
    for p in py:
        name = rel(p).replace(os.sep, "/")
        if name not in ALL_TREES and name.startswith(("tests/", "platform/", ".github/")):
            ALL_TREES[name] = ast.parse(p.read_text(encoding="utf-8"))
    for p in py:
        try:
            ast.parse(p.read_text(encoding="utf-8"), feature_version=(3, 8))
        except SyntaxError as e:
            fails.append(f"{rel(p)}:{e.lineno}: Python 3.8 can't read this ({e.msg}), and Kit runs on 3.8")


def _a_dict(x):
    return isinstance(x, (ast.Dict, ast.DictComp)) or isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "dict"


for f, tree in ALL_TREES.items():
    lines = (ROOT / f).read_text(encoding="utf-8").split("\n")
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and "version_info" not in lines[n.lineno - 1]:
            name, owner = n.func.attr, getattr(n.func.value, "id", "")
            if name in NEWER and not (name == "readlink" and owner == "os"):
                fails.append(f"{f}:{n.lineno}: {name}() needs Python {NEWER[name]}, and Kit runs on 3.8")
            if name == "write_text" and any(k.arg == "newline" for k in n.keywords):
                fails.append(f"{f}:{n.lineno}: write_text(newline=) needs Python 3.10, and Kit runs on 3.8; use kit_save.text()")
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) and (_a_dict(n.left) or _a_dict(n.right)) \
                or isinstance(n, ast.AugAssign) and isinstance(n.op, ast.BitOr) and _a_dict(n.value):
            fails.append(f"{f}:{n.lineno}: two dicts joined with | need Python 3.9, and Kit runs on 3.8; write dict(a, **b) or {{**a, **b}}")
counts["Python files held to what 3.8 has"] = len(ALL_TREES)

# 5b. One list written out twice (1.9.3): a list of Kit's commands, sections, or folders in two files that share most of their
# names, so a name added to one and not the other goes unseen. TWICE names the pairs that are meant, with why.
TWICE = {
    ("kit-briefprep", "kit_audience.py"): "one is a test run's options for a few sections, the other who every section is for",
    ("kit_closed.py", "kit_privacy.py"): "one is the folders closed to texted questions and other models, the other what every folder holds and who may see it",
    ("kit_permissions.py", "kit_privacy.py"): "one is what no unattended run may change, the other what each file holds and who may see it",
}


def known_names():
    d = json.loads((ROOT / "shared/commands.json").read_text(encoding="utf-8"))
    names = {c["name"] for c in d["commands"] if "name" in c}
    names |= set(re.findall(r'^    P\("([a-z0-9-]+)"', (ROOT / "shared/kit_producers.py").read_text(encoding="utf-8"), re.M))
    names |= set(re.findall(r'^    "([a-z][\w./-]*)": \(', (ROOT / "shared/kit_privacy.py").read_text(encoding="utf-8"), re.M))
    return names | {n + "/" for n in names}


names, lists = known_names() if (ROOT / "shared/commands.json").is_file() else set(), []
for f, tree in TREES.items():
    for n in ast.walk(tree):
        items = n.elts if isinstance(n, (ast.Tuple, ast.List, ast.Set)) else n.keys if isinstance(n, ast.Dict) else []
        got = {x.value.rstrip("/") for x in items if isinstance(x, ast.Constant) and isinstance(x.value, str) and x.value in names}
        if len(got) >= 6:
            lists.append((f, n.lineno, got))
for i, (f, a, x) in enumerate(lists):
    for g, b, y in lists[i + 1:]:
        if f != g and len(x & y) >= 6 and len(x & y) >= .7 * min(len(x), len(y)):
            pair = tuple(sorted((os.path.basename(f), os.path.basename(g))))
            if pair not in TWICE:
                fails.append(f"{f}:{a} and {g}:{b}: {len(x & y)} of the same names in both ({', '.join(sorted(x & y)[:4])}, ...); keep one list, or say why in TWICE")
counts["lists compared"] = len(lists)

# 5d. Text read or written without saying UTF-8 (1.9.3): Windows uses another encoding, and a file read that way and saved again is garbled.
# kit_queue.py's one is on purpose: a list an older Kit wrote there.
for f, tree in TREES.items():
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and str(f).startswith("shared/") and not str(f).endswith("kit_queue.py"):
            said = {k.arg for k in n.keywords} & {"encoding", None}
            if not said and (n.func.attr == "read_text" and not n.args or n.func.attr == "write_text" and len(n.args) < 2):
                fails.append(f'{f}:{n.lineno}: {n.func.attr} without encoding="utf-8"')

# 5g. re.split, re.sub and re.subn given maxsplit, count or flags by position (1.9.8): deprecated since Python 3.13, and a command that does
# it prints a DeprecationWarning to whoever runs it (kit-publish did, on every run, for a year of Pythons).
BY_POSITION = {"split": 2, "sub": 3, "subn": 3}
for f, tree in TREES.items():
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "re" \
                and len(n.args) > BY_POSITION.get(n.func.attr, 99) and not any(isinstance(a, ast.Starred) for a in n.args):
            fails.append(f"{f}:{n.lineno}: re.{n.func.attr} is given {'maxsplit' if n.func.attr == 'split' else 'count'} by position: say it by name "
                         f"({'maxsplit' if n.func.attr == 'split' else 'count'}=...), or Python 3.13 and later warn whoever runs it")
counts["files looked at for re.split and re.sub arguments by position"] = len(TREES)

# 5h. One today (1.9.9). Kit's commands ask kit_day what day it is, so the day a test makes up is the day everywhere. The to-do list's
# own module asked the clock itself, and kit-queue hygiene printed the real day on a made-up one. A file of Kit's own that asks the clock
# for the date, or reads KIT_TODAY or KIT_NOW itself, fails here. OWN_CLOCK names the ones that must, each with why.
OWN_CLOCK = {"shared/kit_day.py": "the one today", "shared/clock/sitecustomize.py": "the pretend clock that kit-selftest dates runs Kit under",
             "shared/ppmx/tools.py": "the connector is a package of its own, with its own setting for the day",
             "shared/data/build_controls_data.py": "a build script's default for --date",
             "shared/morning/reg_watch.py": "it runs without the rest of Kit on its path, and takes --date",
             "platform/mac/mail/outlook_base.py": "the mail reader works without the rest of Kit, and has its own setting for the day",
             "shared/bin/connector-guard": "a hook that stands alone; the month names its audit log",
             "shared/bin/kit-release": "it runs from a clone with nothing else of Kit's loaded, dates a release by the clock, and takes --date",
             "shared/kit_costs.py": "each entry of the cost ledger is stamped by the clock, so its month is the clock's; KIT_COST_TODAY is its own made-up day",
             "shared/bin/kit-cost": "the same ledger, and the same KIT_COST_TODAY"}


def _asks_the_date(n):
    """date.today() however datetime was imported, or datetime.today()."""
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "today" and not n.args and \
        (isinstance(n.func.value, ast.Attribute) and n.func.value.attr in ("date", "datetime") or isinstance(n.func.value, ast.Name) and n.func.value.id in ("date", "datetime"))


looked = 0
for p in py:
    name = rel(p).replace(os.sep, "/")
    if not name.startswith(("shared/", "platform/")) or name in OWN_CLOCK:
        continue
    text = p.read_text(encoding="utf-8")
    looked += 1
    if "today()" in text or "KIT_TODAY" in text or "KIT_NOW" in text:                # the code itself: a script a command writes out is its own
        for n in ast.walk(ast.parse(text)):
            if _asks_the_date(n):
                fails.append(f"{name}:{n.lineno}: this asks the clock for the date; ask kit_day.today(), so a made-up day is the day here too, or say in OWN_CLOCK why it must")
            key = n.slice if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Attribute) and n.value.attr == "environ" else \
                n.args[0] if isinstance(n, ast.Call) and n.args and isinstance(n.func, ast.Attribute) and (n.func.attr == "getenv" or n.func.attr == "get" and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "environ") else None
            key = getattr(key, "value", key) if type(key).__name__ == "Index" else key        # Python 3.8 wraps a subscript's key
            if isinstance(key, ast.Constant) and key.value in ("KIT_TODAY", "KIT_NOW"):
                fails.append(f"{name}:{n.lineno}: this reads {key.value} itself; ask kit_day (today, now, stamp, made_up), or say in OWN_CLOCK why it must")
counts["files looked at for a today of their own"] = looked

# 5i. A made-up day and the real clock (1.9.9). A test of 1.9.6 gave a file a date five days before the real today and ran a command on
# a made-up day; on 26-Dec-2026 the real day passed the made-up one and the test began to fail. In a test that makes up a day (it names
# KIT_TODAY or KIT_NOW), a date taken from the real clock fails here unless "real clock:" and why are beside it.
# 5j. No stopwatch (1.9.9). Two tests showed that things ran together by how long they took, and GitHub's Mac was slower than their
# limits. A test that holds what it timed under a limit fails here unless "stopwatch:" and why are beside it: a time limit that is
# itself the thing tested, held to several times what it takes.
CLOCKS = ("time", "monotonic", "perf_counter")


def _real_now(n):
    if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
        return False
    v = n.func.value
    if n.func.attr in ("now", "today", "utcnow") and (isinstance(v, ast.Attribute) and v.attr in ("date", "datetime") or isinstance(v, ast.Name) and v.id in ("date", "datetime")):
        return True
    return False


def _clock_call(n):
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in CLOCKS and isinstance(n.func.value, ast.Name) and n.func.value.id == "time"


def _noted(lines, n, word):
    """WORD beside it: on one of its own lines, or on a line of its own just above."""
    above = lines[n.lineno - 2] if n.lineno >= 2 else ""
    return any(word in x for x in lines[n.lineno - 1:getattr(n, "end_lineno", n.lineno)]) or above.lstrip().startswith("#") and word in above


timed = 0
for f, tree in ALL_TREES.items():
    if not f.startswith("tests/"):
        continue
    text = (ROOT / f).read_text(encoding="utf-8")
    lines = text.split("\n")
    from_clock = {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) and any(_clock_call(x) or _real_now(x) for x in ast.walk(n.value)) for t in n.targets if isinstance(t, ast.Name)}
    if re.search(r"KIT_(?:TODAY|NOW)\b", text):
        for n in ast.walk(tree):
            if _real_now(n) and not _noted(lines, n, "real clock:"):
                fails.append(f"{f}:{n.lineno}: a date from the real clock in a test that makes up a day; use a fixed date, or put 'real clock:' and why beside it")
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "utime" and not _noted(lines, n, "real clock:") \
                    and any(_clock_call(x) or _real_now(x) or isinstance(x, ast.Name) and x.id in from_clock for a in n.args[1:] for x in ast.walk(a)):
                fails.append(f"{f}:{n.lineno}: a file dated from the real clock in a test that makes up a day; use a fixed date, or put 'real clock:' and why beside it")
    spans = {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.BinOp) and isinstance(n.value.op, ast.Sub) and _clock_call(n.value.left)
             for t in n.targets if isinstance(t, ast.Name)}

    def _span(x):
        return isinstance(x, ast.Name) and x.id in spans or isinstance(x, ast.BinOp) and isinstance(x.op, ast.Sub) and _clock_call(x.left)

    def _number(x):
        return isinstance(x, ast.Constant) and isinstance(x.value, (int, float)) and not isinstance(x.value, bool)

    for n in ast.walk(tree):
        if isinstance(n, ast.Compare):
            sides = [n.left] + list(n.comparators)
            for a, op, b in zip(sides, n.ops, sides[1:]):
                if (isinstance(op, (ast.Lt, ast.LtE)) and _span(a) and _number(b) or isinstance(op, (ast.Gt, ast.GtE)) and _number(a) and _span(b)) and not _noted(lines, n, "stopwatch:"):
                    timed += 1
                    fails.append(f"{f}:{n.lineno}: this holds what it timed under a limit, and a slow machine is late and still right; show it another way "
                                 "(what each part noted as it began and ended), or put 'stopwatch:' and why beside it")
counts["tests looked at for a stopwatch and for the real clock on a made-up day"] = len([f for f in ALL_TREES if f.startswith("tests/")])

# 5k. A whole file written at its own name (1.9.9). The listener (leaves.py) sees a record written in place only when a test makes the
# command write it; 1.9.8 fixed the seven it found. This reads the code itself: every write_text, write_bytes and open-to-write in
# shared/ and platform/ that isn't through kit_save. One is fine when it's a temporary file, a page or copy made again by asking, a
# new file that can't replace one, or has "in place:" and why beside it. Any other is a record that a stop halfway leaves half written.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leaves as _leaves  # noqa: E402
_writes = _leaves.raw_writes(ROOT)
for w in _writes:
    if not w["why"]:
        fails.append(f"{w['file']}:{w['line']}: {w['how']} {w['target']} writes a whole file at its own name: save it with kit_save (text, data, as_json), "
                     "or say 'in place:' and why beside it (python3 .github/scripts/leaves.py writes --all lists them)")
counts["whole-file writes read for a record written in place"] = len(_writes)

# 5l. A function that's kept, and a name its maker uses again (1.9.9). 1.9.8's kit_opts.ready() made a function to say a command's errors
# and gave it to Python (sys.excepthook). That function read `said`, the way errors were said before; further down, ready() used the
# name `said` again, for a list. A function reads a name when it's called, not when it's made, so every error of a command's own was
# answered with "'list' object is not callable" in front of it, and the tests' listener was never told a command had crashed. A
# function made inside another that outlives the call (it's returned, set on something, or handed to a call), and reads a name its
# maker sets both before it and again after it, fails here. Hold the value where the function is made: def hook(..., _before=before).
# One that means to find the later value says "reads it late:" and why beside its def.
def _bound(fn):
    """{name: [lines]}: what FN itself gives a value to, not counting the functions made inside it."""
    out = {}

    def add(t, line):
        if isinstance(t, ast.Name):
            out.setdefault(t.id, []).append(line)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for e in t.elts:
                add(e, line)
        elif isinstance(t, ast.Starred):
            add(t.value, line)

    def walk(n):
        for c in ast.iter_child_nodes(n):
            if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out.setdefault(c.name, []).append(c.lineno)
                continue
            if isinstance(c, ast.Lambda):
                continue
            if isinstance(c, ast.Assign):
                for t in c.targets:
                    add(t, c.lineno)
            elif isinstance(c, ast.AugAssign) or isinstance(c, ast.AnnAssign) and c.value is not None:
                add(c.target, c.lineno)
            elif isinstance(c, (ast.For, ast.AsyncFor)):
                add(c.target, c.lineno)
            elif isinstance(c, (ast.With, ast.AsyncWith)):
                for it in c.items:
                    if it.optional_vars is not None:
                        add(it.optional_vars, c.lineno)
            elif isinstance(c, ast.NamedExpr):
                add(c.target, c.lineno)
            elif isinstance(c, ast.ExceptHandler) and c.name:
                out.setdefault(c.name, []).append(c.lineno)
            elif isinstance(c, (ast.Import, ast.ImportFrom)):
                for al in c.names:
                    out.setdefault((al.asname or al.name).split(".")[0], []).append(c.lineno)
            walk(c)
    walk(fn)
    return out


def _made_inside(fn):
    for c in ast.iter_child_nodes(fn):
        if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield c
        elif not isinstance(c, (ast.Lambda, ast.ClassDef)):
            yield from _made_inside(c)


def _kept(maker, name):
    """How the function NAME, made inside MAKER, outlives the call: 'returned', 'set on something', 'handed to a call', or ''."""
    for n in ast.walk(maker):
        if isinstance(n, ast.Return) and n.value is not None and any(isinstance(x, ast.Name) and x.id == name for x in ast.walk(n.value)):
            return "returned"
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Name) and n.value.id == name and any(isinstance(t, (ast.Attribute, ast.Subscript)) for t in n.targets):
            return "set on something"
        if isinstance(n, ast.Call) and any(isinstance(x, ast.Name) and x.id == name for x in list(n.args) + [k.value for k in n.keywords]):
            return "handed to a call"
    return ""


kept_fns = 0
for f, tree in ALL_TREES.items():
    for maker in ast.walk(tree):
        if not isinstance(maker, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        sets = None
        for fn in _made_inside(maker):
            how = _kept(maker, fn.name)
            if not how:
                continue
            kept_fns += 1
            sets = _bound(maker) if sets is None else sets
            a = fn.args
            own = set(_bound(fn)) | {x.arg for x in a.args + a.kwonlyargs + getattr(a, "posonlyargs", []) + [y for y in (a.vararg, a.kwarg) if y]}
            own |= {x for n in ast.walk(fn) if isinstance(n, (ast.Nonlocal, ast.Global)) for x in n.names}      # it says so itself: it means the maker's
            reads = {n.id for b in fn.body for n in ast.walk(b) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} - own
            for name in sorted(reads):
                before = [ln for ln in sets.get(name, []) if ln < fn.lineno]
                after = [ln for ln in sets.get(name, []) if ln > getattr(fn, "end_lineno", fn.lineno)]
                if before and after and not _noted((ROOT / f).read_text(encoding="utf-8").split("\n"), fn, "reads it late:"):
                    fails.append(f"{f}:{fn.lineno}: {fn.name}() is {how} and reads {name}, which {maker.name}() sets again on line {after[0]}: it will find the later one. "
                                 f"Hold it where the function is made (def {fn.name}(..., _{name}={name})), give the later one another name, or put 'reads it late:' and why beside it")
counts["functions that outlive their maker, read for a name it uses again"] = kept_fns

# 5e. One reader of Kit's settings (1.9.7): shared/kit_runconfig.py. About 85 files each read the config their own way, and disagreed about a
# note after a value, a line written twice and an indented one, so a setting could have two values in two commands. A function that takes
# the config's lines apart itself fails here. OWN_READERS are the ones that must: they edit the file, check it line by line, or keep a
# stricter rule on purpose.
OWN_READERS = {"shared/kit_runconfig.py": "the one reader", "shared/kit_settings.py": "the settings page edits lines in place, and shows a commented-out line",
               "shared/kit_config.py": "snapshots keep and merge whole lines", "shared/kit_schema.py": "the checker names the line a mistake is on",
               "shared/bin/kit-settings": "it writes the file", "shared/bin/kit-ppmx": "a PPMX_WRITES line it can't read counts as off, and a token line is never read",
               "shared/kit_secrets.py": "another file's format (a credential store's list)"}
READS_LINES = re.compile(r"\{(?:key|name|k|var|what)\}\s*=|re\.escape\((?:key|name)\) \+ r\"=|CONFIG_LINE\.match|=\(\.\*\)\$|\[A-Z_?\]\[A-Z0-9_\]\*\)\\?s?\*?=")
for p in py:
    name = rel(p).replace(os.sep, "/")
    if not name.startswith(("shared/", "platform/")) or name in OWN_READERS:
        continue
    text = p.read_text(encoding="utf-8")
    for m in re.finditer(r"^(?:def|    def) (\w+)\((.*?)\):\n((?:(?:[ \t]+.*)?\n)+)", text, re.M):
        body = m.group(3)
        if READS_LINES.search(body) and re.search(r"CONFIG|morning/config|config_text|\bcfg\b", body) and "kit_runconfig" not in body and re.search(r"re\.(?:search|match|findall|finditer|compile)", body):
            fails.append(f"{name}:{text[:m.start()].count(chr(10)) + 1}: {m.group(1)}() takes Kit's settings apart itself; use kit_runconfig (get, at, read, or parse), "
                         "or say in OWN_READERS why it must")
counts["files looked at for their own settings reader"] = len([p for p in py if rel(p).replace(os.sep, "/").startswith(("shared/", "platform/"))])

# 5f. Layers that point one way (1.9.7). Kit's shared modules stand in layers, and each may load only what's below it: files and time
# (what every command stands on), then records, then everything a desk shares. Two pairs of modules used to load each other (the two
# transports; the list of unreadable files and the ledgers), which is how a change at the bottom comes to need the top. Checked here:
#   - no module of shared/ loads one that, directly or through others, loads it back;
#   - a module of the bottom layer loads only the bottom layer, and one of the records layer only those two;
#   - a shared module that loads a command file as if it were a module is one of the ones that already did (LOADS_A_COMMAND): the
#     working parts of a command belong in a module with its own name (kit_costs, kit_libtext, kit_libsearch were the first out).
BOTTOM = {"kit_save", "kit_day", "kit_moves", "kit_args", "kit_runconfig", "kit_lock", "kit_call", "kit_closed", "kit_logs", "kit_mdtable", "kit_recur", "kit_read", "kit_shown",
          "kit_discreet", "kit_libtext", "kit_opts", "kit_untrusted", "kit_sharing", "kit_records", "kit_steps", "kit_holds", "kit_stuck", "kit_spoken", "kit_door", "kit_refusals", "kit_width"}
RECORDS = {"kit_ledger", "kit_runs", "kit_undo", "kit_halfway", "kit_queue", "kit_daily", "kit_formats", "kit_drafts", "kit_libsearch", "kit_costs", "kit_limits", "kit_amounts"}
LOADS_A_COMMAND = {"kit_auditchecks": "it goes by connector-guard's own lists of reading and writing words, so the two can't differ", "kit_canary": "it runs each command it watches", "kit_contracts": "it tries a command's output against its contract", "kit_sync_core": "the to-do list's own rules",
                   "doctor": "it asks two commands for their checks", "kit_archdocs": "kit-arch's parts were commands first", "kit_home": "the home page shows three commands' answers",
                   "reminders_sync": "the to-do list's own rules", "kit_archsys": "kit-arch's parts were commands first", "kit_settings_ui": "one page of the settings is a command's"}
shared_mods = {p.stem: p for p in (ROOT / "shared").glob("*.py")}
loads, by_path = {}, {}
for name, p in shared_mods.items():
    text = p.read_text(encoding="utf-8")
    got = set()
    for node in ast.walk(ast.parse(text)):
        names = [a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import) else [node.module.split(".")[0]] if isinstance(node, ast.ImportFrom) and node.module and not node.level else []
        got |= {n for n in names if n in shared_mods and n != name}
    loads[name] = got
    if "SourceFileLoader" in text and re.search(r"[\"'](?:kit-[a-z0-9-]+|todo)[\"']", text):
        by_path[name] = True
for name in sorted(by_path):
    if name not in LOADS_A_COMMAND:
        fails.append(f"shared/{name}.py loads a command file as if it were a module: move what it needs into a module with its own name, or say in LOADS_A_COMMAND why it must")
for name, got in sorted(loads.items()):
    up = sorted(got - BOTTOM) if name in BOTTOM else sorted(got - BOTTOM - RECORDS) if name in RECORDS else []
    if up:
        fails.append(f"shared/{name}.py is in the {'bottom' if name in BOTTOM else 'records'} layer and loads {', '.join(up)}, which {'is' if len(up) == 1 else 'are'} above it: "
                     "what both need belongs in a module below both")


def _loop(start):
    """A way from START back to itself through what each module loads, or None."""
    seen, stack = set(), [(start, [start])]
    while stack:
        at, way = stack.pop()
        for nxt in sorted(loads.get(at, ())):
            if nxt == start:
                return way + [start]
            if nxt not in seen:
                seen.add(nxt)
                stack.append((nxt, way + [nxt]))
    return None


told = set()
for name in sorted(loads):
    way = _loop(name)
    if way and not told & set(way):
        told |= set(way)
        fails.append("shared modules that load each other: " + " -> ".join(way) + ". What they both need belongs in a third, below them")
counts["shared modules looked at for which way their imports point"] = len(loads)

# 5g. What the tests can skip (1.9.13): .github/skips.json says where each skip does run, and how many there may be.
if (ROOT / ".github/skips.json").is_file():                 # a made-up repository in a test has none; tests/test_1913_release.py holds this one to having it
    sys.path.insert(0, str(ROOT / ".github/scripts"))
    import skips
    can_skip = skips.in_tests(ROOT)
    fails += skips.problems(can_skip, skips.load(ROOT / ".github/skips.json"))
    counts["things a test can skip, each listed with where it runs"] = len(can_skip)

# 6. Personal details
# The fourth Gospel and its letters in Bible references, not a person: a chapter and verse after the name,
# a numbered letter, or the name alone in quotes (the library's table of books). Spelled in two parts so
# this line doesn't match the scan itself.
GOSPEL = "Jo" + "hn"
BIBLE = re.compile(rf'\b[123]\s+{GOSPEL}\b|\b{GOSPEL}(?=\s+\d)|(?<="){GOSPEL}(?=")|(?<=\'){GOSPEL}(?=\')')
patterns = [line for line in os.environ.get("SCAN_PATTERNS", "").splitlines() if line.strip()]
# Licenses whose copyright line names the holder on purpose: Kit's own, and the license of each third-party file Kit
# ships (kit-docsite's offline-search shim, iframe-worker, MIT). Only that line is skipped, only in these files.
LICENSES = {"LICENSE", "shared/docsite/template/docs/assets/javascripts/iframe-worker-LICENSE.txt"}
if patterns:
    rxs = [re.compile(x) for x in patterns]
    scanned = 0
    for p in FILES:
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        for n, line in enumerate([rel(p)] + lines):
            if rel(p).replace(os.sep, "/") in LICENSES and line.startswith("Copyright "):
                continue   # names the copyright holder on purpose
            line = BIBLE.sub("BIBLE-BOOK", line)
            for i, rx in enumerate(rxs, 1):
                if any(not m.group(0).endswith(".md") for m in rx.finditer(line)):
                    fails.append(f"{rel(p)}:{n}: matches personal-details pattern #{i}")
    counts["files scanned for personal details"] = scanned
else:
    print("Personal-details scan skipped: SCAN_PATTERNS isn't set.")

# 7. Command registry
reg_check = subprocess.run([sys.executable, str(ROOT / "shared/bin/kit-commands"), "check", "--root", str(ROOT)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
if reg_check.returncode != 0:
    fails += [ln.strip()[:300] for ln in (reg_check.stderr or reg_check.stdout).splitlines() if ln.strip()] or \
        [f"kit-commands check failed (exit {reg_check.returncode})"]
else:
    counts["command registry (kit-commands check)"] = 1

for what, n in counts.items():
    print(f"checked {n} {what}")
if fails:
    print(f"\n{len(fails)} problem(s):")
    for f in fails:
        print("  " + f)
    sys.exit(1)
print("\nAll checks passed.")
