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
record is written in place. Standard library only.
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
        if k in ("x", "w"):
            made.add(e[1])
            how[e[1]].add("new" if k == "x" else "write")
        elif k == "u":
            how[e[1]].add("write")
        elif k == "a":
            how[e[1]].add("append")
        elif k == "cp":
            how[e[2]].add("write")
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
    out = set()
    for d in [ROOT / "shared" / "bin", ROOT / "shared", ROOT / "shared" / "morning"] + [pathlib.Path(f) for f in folders]:
        out |= {p.name for p in d.iterdir() if p.is_file() and not p.name.startswith((".", "_"))} if d.is_dir() else set()
    out |= {p.name for p in (ROOT / "platform").rglob("*") if p.is_file() and p.suffix in (".py", ".sh", ".ps1", "")}
    return out


def table(logs, only=(), skip=(), own=None):
    seen = collections.defaultdict(lambda: collections.defaultdict(lambda: {"how": set(), "fails": False}))
    runs, stopped = collections.Counter(), collections.Counter()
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
            for p, hs in run_summary(r["ev"]).items():
                if not p.startswith(("K/", "H/")) or p.endswith(".prev") or "/.install/tmp/locks/" in p or hs == {"left"} and QUIET.search(p):
                    continue
                key = norm(p)
                seen[cmd][key]["how"] |= hs
                seen[cmd][key]["fails"] |= not ok
    out = {}
    for cmd in sorted(runs):
        rows = collections.defaultdict(lambda: {"how": set(), "fails": False})
        quiet = [p for p in seen[cmd] if QUIET.search(p)]
        loud = [p for p in seen[cmd] if not QUIET.search(p)]
        names = general(loud)
        for p in loud:
            g = names[p]
            g = "~/" + g[2:] if g.startswith("H/") else g[2:]
            rows[g]["how"] |= {WORDS.get(h, h) for h in seen[cmd][p]["how"]}
            rows[g]["fails"] |= seen[cmd][p]["fails"]
        del quiet                                         # Kit's own logs, undo copies, scratch and caches: every command, so said once
        files = []
        for g in sorted(rows):
            hs = rows[g]["how"]
            if "replaced" in hs and "made" in hs:
                hs = hs - {"made"}
            files.append([g, sorted(hs)] + (["fails"] if rows[g]["fails"] else []))
        out[cmd] = {"runs": runs[cmd], "stopped": stopped[cmd], "files": files}
    return out


def main(argv):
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
        return rc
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
        got = table(rest, set(filter(None, opts.get("--only", "").split(","))), set(filter(None, opts.get("--not", "").split(","))), programs(more))
        doc = {"about": "What each command changed in real runs of the tests, and how (.github/scripts/leaves.py). replaced: put in place in one step. in place: written over at its own name, "
                        "so a stop mid-write leaves half of it. fails: also changed in a run that ended with an error. Paths are from Kit's folder; ~ is the home folder; "
                        "DATE, N and * stand for the tests' own made-up names.",
               "made": dt.date.today().isoformat(), "runs": sum(v["runs"] for v in got.values()), "commands": got}
        text = json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
        if "--out" in opts:
            pathlib.Path(opts["--out"]).write_text(text, encoding="utf-8")
            print(f"leaves: {len(got)} programs, {doc['runs']} runs -> {opts['--out']}")
        else:
            sys.stdout.write(text)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
