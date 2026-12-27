#!/usr/bin/env python3
"""What each command may leave behind, from real runs of the tests (1.9.8).

  python3 .github/scripts/leaves.py run [--jobs 2] [--log FILE] [-- COMMAND ...]
        run the tests (or COMMAND) with every Kit program they start listened to (leaves_site/sitecustomize.py), and write what each
        program wrote, one line a run, to FILE (default: leaves.jsonl in the temporary folder)
  python3 .github/scripts/leaves.py table LOG... [--out shared/data/leaves.json] [--only NAME,NAME | --not NAME,NAME] [--programs DIR]...
        add the lines up: for each command, the files it changed and how. Names in a path that came from the tests' made-up data
        (a date, a number, a title) are written as DATE, N, or *. Only Kit's own programs get a row (the files of shared/bin, shared,
        and platform, and of each --programs folder): a test's stand-in for another program doesn't

How a file was changed is what a stop halfway turns on:
  replaced   a new file was made beside it and put in place in one step: a stop leaves the old file or the new one, whole
  in place   it was opened and written over at its own name: a stop mid-write leaves half of it
  appended   lines were added at its end: a stop can leave part of the last line
  removed    it was taken away
  made       a file that wasn't there before, written at its own name
  database   a SQLite file: its own journal makes a stopped change whole or absent
A row marked "fails" was also seen in a run that ended with an error: the command had already changed it when it stopped.

`kit-commands leaves NAME` shows a command's rows; tests/test_leaves_198.py holds the table to what real runs do, and fails when a
record is written in place.

  python3 .github/scripts/leaves.py crashes LOG...
        (1.9.9) the runs that ended in an uncaught error, a traceback where a sentence belongs: each command, what it was asked, the
        error, and how many times. `run` and `table --out` say the same at their end. Until 1.9.9 these sat in the log unread, and
        most weren't there at all: the commands' own way of saying errors kept the listener from hearing of them. A test may mean
        one (it stands a command up without a part it loads, and goes on without it); any other is a fault to fix

  python3 .github/scripts/leaves.py writes [--all]
        (1.9.9) the listener finds only what a test makes a command write. This reads the code itself: every place in shared/ and
        platform/ that writes a whole file at its own name (write_text, write_bytes, open to write) and not through kit_save. One that
        is a temporary file, a page or copy made again by asking, or has "in place:" and why beside it, is fine; any other is listed,
        and the checks fail on it. --all lists the fine ones too, each with why

Standard library only.
"""
import collections
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
QUIET = re.compile(r"^K/\.install/(logs|undo|tmp|cache)(?:/|$)")
TMPNAME = re.compile(r"(?:^|/)\.[^/]+\.\d+\.\d+(?:-\d+)?\.tmp$|\.tmp\d*$|\.tmp\.[^/]*$|(?:^|/)\.~[^/]*$|\.part$")
WORDS = {"replace": "replaced", "write": "in place", "append": "appended", "remove": "removed", "new": "made", "sql": "database", "moved": "replaced"}


def norm(p):
    p = re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", p)
    p = re.sub(r"\d{8}-\d{6}", "STAMP", p)
    p = re.sub(r"(?<![A-Za-z])[0-9a-f]{12,}(?![A-Za-z])", "HEX", p)
    p = re.sub(r"\d+", "N", p)
    return re.sub(r"@(?:DATE|STAMP|HEX|N)(?:-(?:DATE|STAMP|HEX|N))*", "@*", p)          # a name, an at sign, and a date would read as someone's address


def run_summary(ev):
    """{path: set(how)} for one run, a temporary name folded into the file it became."""
    made, how = set(), collections.defaultdict(set)
    for e in ev:
        k = e[0]
        if k in ("x", "w", "n"):
            made.add(e[1])
            how[e[1]].add("write" if k == "w" else "new")          # n (1.9.9): opened to write where no file was, so nothing was written over
        elif k == "u":
            how[e[1]].add("write")
        elif k == "a":
            how[e[1]].add("append")
        elif k in ("cp", "cn"):
            how[e[2]].add("write" if k == "cp" else "new")
            made.add(e[2])
        elif k == "mv":
            src, dst = e[1], e[2]
            if src in made:
                how[dst] = {"replace"}
                how.pop(src, None)
                made.discard(src)
            else:
                how[dst].add("moved")
                how.pop(src, None)
        elif k == "rm":
            if e[1] in made:
                made.discard(e[1])
                how.pop(e[1], None)
            else:
                how[e[1]].add("remove")
        elif k == "rmtree":
            how[e[1].rstrip("/") + "/"].add("remove")
        elif k == "sql":
            how[e[1]] = {"sql"}
    return {p: ({"left"} if TMPNAME.search(p) and hs <= {"new", "write"} else hs) for p, hs in how.items()}


def general(paths):
    """PATHS (already DATE/N-normalised) with the names that are the tests' own data written as *: a folder beside others of its kind,
    a folder that reads like a title, and a file beside others of its kind."""
    kids = collections.defaultdict(set)
    for p in paths:
        parts = p.split("/")
        for i in range(1, len(parts) - 1):
            kids["/".join(parts[:i])].add(parts[i])
    out = {}
    for p in paths:
        parts = p.split("/")
        for i in range(2, len(parts) - 1):
            sibs = kids["/".join(parts[:i])]
            if (len(sibs) >= 2 and i >= 3) or parts[i].count("-") >= 2 or re.search(r"DATE|STAMP|HEX|(?<![A-Za-z])N(?![A-Za-z])", parts[i]):
                parts[i] = "*"
        out[p] = "/".join(parts)
    files = collections.defaultdict(set)
    for p, g in out.items():
        d, _, name = g.rpartition("/")
        files[(d, pathlib.PurePosixPath(name).suffix)].add(name)
    for p, g in list(out.items()):
        d, _, name = g.rpartition("/")
        ext = pathlib.PurePosixPath(name).suffix
        if d.count("/") >= 2 and (len(files[(d, ext)]) >= 2 or re.search(r"DATE|STAMP|HEX|(?<![A-Za-z])N(?![A-Za-z])|-.*-", name)) and ext:
            out[p] = f"{d}/*{ext}"
    return out


def programs(folders=()):
    """The names of Kit's own programs: the files of shared/bin, shared, and platform here, and of each folder given (a private desk's bin).
    A test's stand-in for gh or for a model has another name, and isn't one of them."""
    return set(program_files(folders))


def program_files(folders=()):
    """{name: its file} for the same."""
    out = {}
    for p in sorted((ROOT / "platform").rglob("*")):
        if p.is_file() and p.suffix in (".py", ".sh", ".ps1", ""):
            out[p.name] = p
    for d in [pathlib.Path(f) for f in folders] + [ROOT / "shared" / "morning", ROOT / "shared", ROOT / "shared" / "bin"]:
        for p in sorted(d.iterdir()) if d.is_dir() else []:
            if p.is_file() and not p.name.startswith((".", "_")):
                out[p.name] = p
    return out


_TEXT = {}


def use_of(cmd, args, files, _text=_TEXT):
    """The words a run began with that are the command's own (a subcommand, and the one under it): each is a word the command's file
    has in quotes, so a title or a name from the tests' made-up data isn't taken for one."""
    if cmd not in _text:
        try:
            _text[cmd] = files[cmd].read_text(encoding="utf-8", errors="replace") if cmd in files else ""
        except OSError:
            _text[cmd] = ""
    words = []
    for a in args or []:
        if len(words) < 2 and re.fullmatch(r"[a-z][a-z0-9-]{1,24}", a) and re.search(r"[\"']" + re.escape(a) + r"[\"']", _text[cmd]):
            words.append(a)
        else:
            break
    return " ".join(words)


KEPT = ("K/", "H/")                             # Kit's folder and the home folder; the library's own folder is read as K/LIBRARY (below)


def _lib(p):
    """A path in the library's folder where that lies outside Kit's (L/, 1.9.9), read as a folder of Kit's called LIBRARY: the desks
    that keep their records there had no rows at all."""
    return "K/LIBRARY/" + p[2:] if p.startswith("L/") else p


def table(logs, only=(), skip=(), own=None, files=None):
    seen = collections.defaultdict(lambda: collections.defaultdict(lambda: {"how": set(), "fails": False}))
    runs, stopped, steps = collections.Counter(), collections.Counter(), collections.Counter()
    gaps = collections.defaultdict(lambda: collections.defaultdict(set))
    ran = collections.defaultdict(set)
    uses = collections.defaultdict(lambda: collections.defaultdict(lambda: {"runs": 0, "wrote": False, "outside": False, "named": False, "ran": set()}))
    named = collections.Counter()
    files = files or {}
    for log in logs:
        for line in open(log, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            cmd = r["cmd"]
            if (only and cmd not in only) or cmd in skip or (own is not None and cmd not in own):
                continue
            ok = r["code"] == 0
            runs[cmd] += 1
            stopped[cmd] += not ok
            steps[cmd] += len(r["ev"])
            ran[cmd] |= set(r.get("ran") or [])
            use = uses[cmd][use_of(cmd, r.get("args"), files)]          # the same, by what it was asked to do (1.9.9): what a rule for that one use lets through
            use["runs"] += 1
            use["ran"] |= set(r.get("ran") or [])
            scratch = {e[1].split("/")[1] for e in r["ev"] if e[0] == "mkdir" and e[1].startswith("T/") and e[1].count("/") == 1}      # the scratch folders this run made itself
            pointed = False
            for p, hs in run_summary([[e[0]] + [_lib(x) for x in e[1:]] for e in r["ev"]]).items():
                if p.endswith(".prev") or "/.install/tmp/locks/" in p:
                    continue
                if hs != {"left"} and not QUIET.search(p) and not TMPNAME.search(p):      # what this use of the command wrote, and where
                    if p.startswith("K/"):
                        use["wrote"] = True
                    elif p.startswith("H/"):
                        use["outside"] = True
                    elif not (p.startswith("T/") and (p.count("/") == 1 or p.split("/")[1] in scratch)):
                        pointed = True                    # a place it was pointed at: a file you named, a folder a test gave it
                if not p.startswith(KEPT) or hs == {"left"} and QUIET.search(p):
                    continue
                key = norm(p)
                seen[cmd][key]["how"] |= hs
                seen[cmd][key]["fails"] |= not ok
            if pointed:
                use["named"] = True
                named[cmd] += 1
            for what, p in r.get("gaps") or []:           # a file missing or empty between two steps of one run (1.9.9)
                p = _lib(p)
                if p.startswith(KEPT) and not TMPNAME.search(p) and not QUIET.search(p) and "/.install/tmp/locks/" not in p:
                    gaps[cmd][norm(p)].add(what)
    out = {}
    for cmd in sorted(runs):
        rows = collections.defaultdict(lambda: {"how": set(), "fails": False})
        quiet = [p for p in seen[cmd] if QUIET.search(p)]
        loud = [p for p in seen[cmd] if not QUIET.search(p)]
        names = general(loud + [p for p in gaps[cmd] if p not in seen[cmd]])

        def shown(g):
            return "~/" + g[2:] if g.startswith("H/") else g[2:]
        for p in loud:
            g = shown(names[p])
            rows[g]["how"] |= {WORDS.get(h, h) for h in seen[cmd][p]["how"]}
            rows[g]["fails"] |= seen[cmd][p]["fails"]
        del quiet                                         # Kit's own logs, undo copies, scratch and caches: every command, so said once
        files = []
        for g in sorted(rows):
            hs = rows[g]["how"]
            if "replaced" in hs and "made" in hs:
                hs = hs - {"made"}
            files.append([g, sorted(hs)] + (["fails"] if rows[g]["fails"] else []))
        out[cmd] = {"runs": runs[cmd], "stopped": stopped[cmd], "steps": steps[cmd], "files": files}
        between = collections.defaultdict(set)
        for p, whats in gaps[cmd].items():
            between[shown(names[p])] |= whats
        if between:
            out[cmd]["gaps"] = [[g, sorted(between[g])] for g in sorted(between)]
        if ran[cmd]:
            out[cmd]["ran"] = sorted(ran[cmd])
        if named[cmd]:
            out[cmd]["named"] = named[cmd]
        most = sorted(uses[cmd].items(), key=lambda kv: (-kv[1]["runs"], kv[0]))[:40]
        out[cmd]["uses"] = {k: dict({"runs": u["runs"]}, **({"wrote": True} if u["wrote"] else {}), **({"outside": True} if u["outside"] else {}), **({"named": True} if u["named"] else {}),
                                    **({"ran": sorted(u["ran"])} if u["ran"] else {}))
                            for k, u in sorted(most)}
    return out


# ---- writes: the code read for every whole file written at its own name (1.9.9) ----
# Files whose own business it is, each with why.
OWN_WRITES = {
    "shared/kit_save.py": "the one-step save itself",
    "shared/kit_undo.py": "the copy it keeps before a change, under a name of its own",
    "shared/kit_targeted.py": "an update's own files: each is written beside the old one and put in place by its own step",
    "shared/kit_setup.py": "the installer runs before Kit's modules are in place, and has a one-step save of its own",
    "shared/bin/kit-audit-export": "every file goes into a pack this run makes new, outside Kit's folder: it stops when the folder is there",
}
A_TEMPORARY = re.compile(r"(?<![A-Za-z])te?mp(?!l)|mkdtemp|mkstemp|TemporaryDirectory|NamedTemporaryFile|scratch|\.part\b|(?<![A-Za-z])lock(?![a-z])", re.I)
REMADE_BY_ASKING = re.compile(r"\.(?:html|pdf|png|jpg|jpeg|svg|docx|pptx|xlsx|ics|zip|csv|tsv|txt|log)\b|(?:^|/)files/|briefs(?:/|$)|drafts|offline|\.gitignore|preview|report|export"
                              r"|\.plist|\.sh\b|\.ps1\b|\.cmd\b|\.py\b")
A_RECORD = re.compile(r"\.jsonl?\b|\.install/state")
NOT_FILES = ("os", "io", "gzip", "bz2", "lzma", "zipfile", "tarfile", "codecs", "webbrowser", "wave", "shelve", "dbm", "socket", "urllib", "tokenize")


def crashes(logs):
    """[(command, what it was asked, the error, how many times)]: the runs in LOGS that ended in an uncaught error."""
    got = collections.Counter()
    for log in logs:
        with open(log, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                code = r.get("code")
                if isinstance(code, str) and code.startswith("crash:"):
                    got[(str(r.get("cmd")), " ".join(str(a) for a in (r.get("args") or [])[:2]), code[len("crash:"):])] += 1
    return sorted((c, a, e, n) for (c, a, e), n in got.items())


def say_crashes(logs, out=None):
    out = out or sys.stdout
    got = crashes(logs)
    if not got:
        print("leaves: no run ended in an uncaught error.", file=out)
        return got
    n = sum(g[3] for g in got)
    print(f"leaves: {n} run{'' if n == 1 else 's'} ended in an uncaught error, a traceback where a sentence belongs. A test may mean one; any other is a fault:", file=out)
    for cmd, asked, err, times in got:
        print(f"  {cmd}{' ' + asked if asked else ''}: {err}" + (f", {times} times" if times > 1 else ""), file=out)
    return got


def _write_mode(call, first):
    """The mode an open() call names, or "r"."""
    import ast
    m = call.args[first].value if len(call.args) > first and isinstance(call.args[first], ast.Constant) else None
    for k in call.keywords:
        if k.arg == "mode" and isinstance(k.value, ast.Constant):
            m = k.value.value
    return m if isinstance(m, str) else "r" if len(call.args) <= first and not any(k.arg == "mode" for k in call.keywords) else "?"


def _assigned(scope):
    """{name: [what it's given]} for the statements of SCOPE itself, not of the functions inside it."""
    import ast
    out = collections.defaultdict(list)
    todo = list(ast.iter_child_nodes(scope))
    while todo:
        n = todo.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        targets, value = [], None
        if isinstance(n, ast.Assign):
            targets, value = n.targets, n.value
        elif isinstance(n, ast.AnnAssign) and n.value is not None:
            targets, value = [n.target], n.value
        elif isinstance(n, (ast.With, ast.AsyncWith)):
            for item in n.items:
                if isinstance(item.optional_vars, ast.Name):
                    out[item.optional_vars.id].append(item.context_expr)
        elif isinstance(n, (ast.For, ast.AsyncFor)):
            targets, value = [n.target], n.iter
        for t in targets:
            for x in ast.walk(t):
                if isinstance(x, ast.Name):
                    out[x.id].append(value)
        todo.extend(ast.iter_child_nodes(n))
    return out


def raw_writes(root=None):
    """[{"file", "line", "how", "target", "why"}]: every whole file written at its own name in Kit's own code. WHY is why it's fine
    ("" when nothing says so). What a name stands for is read from the function the write is in, then from the file."""
    import ast
    root = pathlib.Path(root or ROOT)
    out = []
    for base in ("shared", "platform"):
        for p in sorted((root / base).rglob("*")):
            rel = p.relative_to(root).as_posix()
            if not p.is_file() or "__pycache__" in rel or not (p.suffix == ".py" or p.parent.name == "bin" and "." not in p.name):
                continue
            try:
                src = p.read_text(encoding="utf-8")
                tree = ast.parse(src)
            except (SyntaxError, UnicodeDecodeError, ValueError):
                continue
            lines = src.split("\n")
            inside = {}                                   # each call -> the function it is in
            for fn in ast.walk(tree):
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for x in ast.walk(fn):
                        if isinstance(x, ast.Call):
                            inside[id(x)] = fn             # the innermost wins: ast.walk reaches an inner function after its outer one
            scopes = {None: _assigned(tree)}

            def words(expr, fn, depth=0):
                got = []
                for x in ast.walk(expr):
                    if isinstance(x, ast.Constant) and isinstance(x.value, str):
                        got.append(x.value)
                    elif isinstance(x, ast.Attribute):
                        got.append(x.attr)
                    elif isinstance(x, ast.Name):
                        got.append(x.id)
                        if depth < 3:
                            if fn is not None and id(fn) not in scopes:
                                scopes[id(fn)] = _assigned(fn)
                            mine = scopes[id(fn)].get(x.id) if fn is not None else None
                            for v in (mine or scopes[None].get(x.id, []))[:4]:
                                got += words(v, fn, depth + 1)
                return got
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                f, tgt, how = n.func, None, ""
                if isinstance(f, ast.Attribute) and f.attr in ("write_text", "write_bytes"):
                    tgt, how = f.value, f.attr
                elif isinstance(f, ast.Name) and f.id == "open" and n.args and _write_mode(n, 1)[:1] in ("w", "x"):
                    tgt, how = n.args[0], "open " + _write_mode(n, 1)
                elif isinstance(f, ast.Attribute) and f.attr == "open" and not (isinstance(f.value, ast.Name) and f.value.id in NOT_FILES) \
                        and _write_mode(n, 0)[:1] in ("w", "x"):
                    tgt, how = f.value, ".open " + _write_mode(n, 0)
                if tgt is None or isinstance(tgt, ast.Name) and tgt.id.startswith("kit_"):        # kit_ledger.write_text is that module's own save
                    continue
                if isinstance(tgt, ast.Call) and isinstance(tgt.func, ast.Name) and tgt.func.id in ("int", "fd") or isinstance(tgt, ast.Name) and tgt.id == "fd":
                    continue                                  # a file already opened by number: os.open made it, and says how
                target = ast.unparse(tgt) if hasattr(ast, "unparse") else ""
                said = " ".join(words(tgt, inside.get(id(n))))
                beside = lines[n.lineno - 1:getattr(n, "end_lineno", n.lineno)]
                at = n.lineno - 2
                while at >= 0 and lines[at].lstrip().startswith("#"):          # the comment lines just above are about it too
                    beside.append(lines[at])
                    at -= 1
                note = next((x.split("in place:", 1)[1].strip() for x in beside if "in place:" in x), "")
                why = OWN_WRITES.get(rel) or (note and "it says: " + note) or ("x" in how.split()[-1] and how != "write_text" and "made new: it stops when the name is taken") \
                    or A_TEMPORARY.search(said) and "a temporary file" or (REMADE_BY_ASKING.search(said) and not A_RECORD.search(said)) and "a page or copy made again by asking" or ""
                out.append({"file": rel, "line": n.lineno, "how": how, "target": target[:80], "why": why})
    return out


def main(argv):
    if argv[:1] == ["writes"]:
        got = raw_writes()
        left = [w for w in got if not w["why"]]
        for w in (got if "--all" in argv else left):
            print(f"{w['file']}:{w['line']}: {w['how']} {w['target']}" + (f"  ({w['why']})" if w["why"] else ""))
        print(f"{len(got)} places write a whole file at its own name and not through kit_save; {len(left)} with nothing to say why that's fine"
              + (": each needs kit_save (text, data, as_json), or 'in place:' and why beside it." if left else "."))
        return 1 if left else 0
    if argv[:1] == ["run"]:
        rest = argv[1:]
        own = rest[rest.index("--") + 1:] if "--" in rest else None
        rest = rest[:rest.index("--")] if "--" in rest else rest
        log = rest[rest.index("--log") + 1] if "--log" in rest else os.path.join(tempfile.gettempdir(), "leaves.jsonl")
        jobs = rest[rest.index("--jobs") + 1] if "--jobs" in rest else "2"
        env = dict(os.environ, LEAVES_TRACE_LOG=os.path.abspath(log), PYTHONPATH=os.pathsep.join([str(HERE / "leaves_site")] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])))
        if os.path.exists(log):
            os.remove(log)
        cmd = own or [sys.executable, str(HERE / "run_tests.py"), "--jobs", jobs]
        rc = subprocess.run(cmd, env=env, cwd=str(ROOT)).returncode
        print(f"leaves: what each run wrote is in {log}")
        if os.path.isfile(log):
            say_crashes([log])
        return rc
    if argv[:1] == ["crashes"]:
        gone = [f for f in argv[1:] if not os.path.isfile(f)]
        if gone or not argv[1:]:
            print("leaves: " + ("no log at " + ", ".join(gone) if gone else "crashes needs a log") + " (leaves.py run --log FILE makes one)", file=sys.stderr)
            return 2
        say_crashes(argv[1:])
        return 0
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    if argv[:1] == ["table"]:
        rest = argv[1:]
        opts = {}
        more = []
        for name in ("--programs", "--out", "--only", "--not"):
            if rest[-1:] == [name]:
                print(f"leaves: {name} needs a value after it", file=sys.stderr)
                return 2
        while "--programs" in rest:                       # a private desk's folder of commands, so its names count as Kit's too
            i = rest.index("--programs")
            more.append(rest[i + 1])
            del rest[i:i + 2]
        for name in ("--out", "--only", "--not"):
            if name in rest:
                i = rest.index(name)
                opts[name] = rest[i + 1]
                del rest[i:i + 2]
        if not rest:
            print(__doc__)
            return 2
        gone = [f for f in rest if not os.path.isfile(f)]
        if gone:
            print("leaves: no log at " + ", ".join(gone) + " (leaves.py run --log FILE makes one)", file=sys.stderr)
            return 2
        files = program_files(more)
        got = table(rest, set(filter(None, opts.get("--only", "").split(","))), set(filter(None, opts.get("--not", "").split(","))), set(files), files)
        doc = {"about": "What each command changed in real runs of the tests, and how (.github/scripts/leaves.py). replaced: put in place in one step. in place: written over at its own name, "
                        "so a stop mid-write leaves half of it. fails: also changed in a run that ended with an error. Paths are from Kit's folder; ~ is the home folder; LIBRARY is "
                        "the library's folder when it lies outside Kit's; DATE, N and * stand for the tests' own made-up names. steps: how many steps of writing were watched. gaps: a "
                        "file that was missing or empty between two steps of one run. ran: the other programs it started. named: how many runs wrote where they were pointed, outside Kit's folder, the "
                        "library and the home folder. uses: the same by what it was asked to do (its first words): how many runs, whether one wrote in Kit's folder or the library (wrote), "
                        "in the home folder (outside), or where it was pointed (named), and what it started.",
               "made": dt.date.today().isoformat(), "runs": sum(v["runs"] for v in got.values()), "commands": got}
        text = json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
        if "--out" in opts:
            pathlib.Path(opts["--out"]).write_text(text, encoding="utf-8")
            print(f"leaves: {len(got)} programs, {doc['runs']} runs -> {opts['--out']}")
            say_crashes(rest)
        else:
            sys.stdout.write(text)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
