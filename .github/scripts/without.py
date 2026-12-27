#!/usr/bin/env python3
"""When something optional is missing: each optional program taken away in turn, and what Kit does without it (1.9.8).

  python3 .github/scripts/without.py [PROGRAM...] [--tests 8] [--timeout 300] [--times RUN-LOG] [--json OUT] [--markdown OUT] [--list]

Kit looks for programs it can do without: pdftotext, pandoc, git, a text-to-speech voice, a shell. For each PROGRAM (default: every
one Kit's code looks for that this computer has), the tests that name it, or name a file of Kit's that does, are run twice with every
Kit program they start listened to (leaves_site/sitecustomize.py): once as the computer is, once with PROGRAM gone from the PATH.
What matters is what Kit's own programs did the second time:

  went on        ended as it does when the program is there
  said so        ended with an error exit it doesn't have otherwise: it stopped, and (one hopes) said why
  CRASHED        ended in an uncaught error it doesn't have otherwise: a traceback where a sentence belongs
  the test       a test that passes only with the program there, which is only worth knowing

A program is taken away by putting a folder of links in front of each PATH folder that has it, with every other name in that folder
kept. Nothing on the computer is changed. --list shows the programs and the tests it would run. --markdown writes the table for a
person to read (1.9.9): .github/workflows/nightly.yml runs every program each night on GitHub and shows it, and tests/WITHOUT.md
keeps the one made for each release. Standard library only.
"""
import argparse
import collections
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ALSO = ("pandoc", "soffice", "libreoffice", "ffmpeg", "dot", "mmdc", "node", "npx", "zip", "unzip", "gpg", "age", "sqlite3", "pdfimages", "zsh", "perl")
NEVER = {"python", "python3", "python3.8", "bash", "sh", "claude", "kitcal", "kitmail", "connector-guard", "security", "cmdkey", "powershell", "locale", "say", "afconvert", "uv"}


def looked_for():
    """The programs Kit's code asks the PATH for: shutil.which("NAME") anywhere in shared/ and platform/, and the ones in ALSO."""
    got = collections.Counter()
    for base in (ROOT / "shared", ROOT / "platform"):
        for f in base.rglob("*"):
            if f.is_file() and (f.suffix == ".py" or f.parent.name == "bin") and "__pycache__" not in f.parts:
                try:
                    text = f.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                for name in re.findall(r"which\([\"']([A-Za-z0-9_.+-]+)[\"']", text):
                    got[name] += 1
                for name in ALSO:
                    if re.search(rf"[\"']{re.escape(name)}[\"']", text):
                        got[name] += 1
    return [n for n, _c in got.most_common() if n not in NEVER]


def users(program):
    """Kit's own files that name PROGRAM in quotes."""
    out = []
    for base in (ROOT / "shared", ROOT / "platform"):
        for f in sorted(base.rglob("*")):
            if f.is_file() and (f.suffix == ".py" or f.parent.name == "bin") and "__pycache__" not in f.parts:
                try:
                    if re.search(rf"[\"']{re.escape(program)}[\"']", f.read_text(encoding="utf-8")):
                        out.append(f)
                except (OSError, UnicodeDecodeError):
                    continue
    return out


def tests_for(program, times, most):
    stems = {f.name[:-3] if f.suffix == ".py" else f.name for f in users(program)}
    words = [re.compile(r"(?<![\w-])" + re.escape(s) + r"(?![\w-])") for s in sorted(stems)]
    direct = re.compile(r"(?<![\w-])" + re.escape(program) + r"(?![\w-])")
    found = []
    for t in sorted((ROOT / "tests").glob("test_*")):
        if t.suffix not in (".py", ".sh"):
            continue
        text = t.read_text(encoding="utf-8", errors="replace")
        if direct.search(text):
            found.append((0, times.get(t.name, 30.0), t.name))
        elif any(w.search(text) for w in words):
            found.append((1, times.get(t.name, 30.0), t.name))
    return [n for _a, _b, n in sorted(found)[:most]]


def path_without(program, scratch):
    """A PATH on which PROGRAM can't be found: each folder that has it stands behind a folder of links to everything else in it."""
    out = []
    for i, d in enumerate(os.environ.get("PATH", "").split(os.pathsep)):
        if not d or not os.path.isdir(d):
            continue
        if not os.path.exists(os.path.join(d, program)):
            out.append(d)
            continue
        shadow = pathlib.Path(scratch) / f"p{i}"
        shadow.mkdir(parents=True, exist_ok=True)
        for name in os.listdir(d):
            if name != program and not (shadow / name).exists():
                try:
                    os.symlink(os.path.join(d, name), shadow / name)
                except OSError:
                    pass
        out.append(str(shadow))
    return os.pathsep.join(out)


def run(tests, path, log, timeout):
    env = dict(os.environ, PATH=path, LEAVES_TRACE_LOG=str(log), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", KIT_OSV_URL="http://127.0.0.1:9",
               PYTHONPATH=os.pathsep.join([str(HERE / "leaves_site")] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])))
    env.pop("KIT_DIR", None)
    passed = {}
    for name in tests:
        t = ROOT / "tests" / name
        first = (t.read_text(encoding="utf-8", errors="replace").splitlines() or [""])[0]
        cmd = [sys.executable, str(t)] if t.suffix == ".py" else [shutil.which("zsh" if "zsh" in first else "bash") or "bash", str(t)]
        try:
            passed[name] = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL).returncode == 0
        except subprocess.TimeoutExpired:
            passed[name] = None
    ends = collections.defaultdict(collections.Counter)
    try:
        for line in open(log, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            code = r["code"]
            ends[r["cmd"]]["crash" if isinstance(code, str) and code.startswith("crash:") else "stopped" if code else "ok"] += 1
            if isinstance(code, str) and code.startswith("crash:"):
                ends[r["cmd"]][code] += 1
    except OSError:
        pass
    return passed, ends


def markdown(report, away=()):
    """The table for a person: one row a program, and under it what each of Kit's programs did without it."""
    def what(r):
        if not r["tests"]:
            return "no test names it"
        if r.get("crashed") or r.get("hung"):
            return "**a crash or a hang**"
        if r.get("said"):
            return "Kit said so and stopped"
        return "Kit went on"
    out = ["| Taken away | Tests run | Runs of Kit's programs | Without it |", "|---|---|---|---|"]
    for r in report:
        out.append(f"| `{r['program']}` | {len(r['tests'])} | {r.get('kit_programs', 0)} | {what(r)} |")
    notes = []
    for r in report:
        for c, kinds in sorted((r.get("crashed") or {}).items()):
            notes.append(f"- Without `{r['program']}`, `{c}` ended in an uncaught error ({', '.join(k[6:] for k in kinds)}): a traceback where a sentence belongs.")
        for t in r.get("hung") or []:
            notes.append(f"- Without `{r['program']}`, `{t}` didn't finish.")
        if r.get("said"):
            notes.append(f"- Without `{r['program']}`, these stopped with an error exit they don't have otherwise: " + ", ".join(f"`{c}`" for c in sorted(r["said"])) + ".")
        if r.get("only_with"):
            notes.append(f"- Only with `{r['program']}` there do these tests pass: " + ", ".join(f"`{t}`" for t in r["only_with"]) + ".")
    bad = sum(1 for r in report if r.get("crashed") or r.get("hung"))
    return ("\n".join(out) + "\n\n" + ("\n".join(notes) + "\n\n" if notes else "")
            + f"{len(report)} programs taken away in turn; {bad} left a crash or a hang."
            + (" Not on this computer, so not tried: " + ", ".join(f"`{p}`" for p in away) + "." if away else "") + "\n")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("programs", nargs="*")
    ap.add_argument("--tests", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--times")
    ap.add_argument("--json")
    ap.add_argument("--markdown")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    times = {}
    if a.times:
        for line in pathlib.Path(a.times).read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^(?:ok|FAIL)\s+(\S+)\s+([\d.]+)s", line)
            if m:
                times[m.group(1)] = float(m.group(2))
    programs = a.programs or looked_for()
    here = [p for p in programs if shutil.which(p)]
    away = [p for p in programs if p not in here]
    if away:
        print("Not on this computer, so nothing to take away: " + ", ".join(away))
    report = []
    for program in here:
        tests = tests_for(program, times, a.tests)
        if a.list:
            print(f"{program}: named by {len(users(program))} of Kit's files; tests: {', '.join(tests) or 'none names it'}")
            continue
        if not tests:
            report.append({"program": program, "tests": [], "crashed": {}, "said": {}, "only_with": []})
            print(f"{program}: no test names it or a file that uses it")
            continue
        scratch = pathlib.Path(tempfile.mkdtemp(prefix="kit-without-"))
        try:
            base_pass, base_ends = run(tests, os.environ.get("PATH", ""), scratch / "with.jsonl", a.timeout)
            gone_pass, gone_ends = run(tests, path_without(program, scratch / "path"), scratch / "without.jsonl", a.timeout)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        crashed = {c: sorted(k for k in gone_ends[c] if k.startswith("crash:") and gone_ends[c][k] > base_ends[c][k]) for c in gone_ends}
        crashed = {c: v for c, v in crashed.items() if v}
        said = {c: gone_ends[c]["stopped"] - base_ends[c]["stopped"] for c in gone_ends if gone_ends[c]["stopped"] > base_ends[c]["stopped"] and c not in crashed}
        only = sorted(t for t in tests if base_pass.get(t) and not gone_pass.get(t))
        hung = sorted(t for t in tests if gone_pass.get(t) is None and base_pass.get(t) is not None)
        row = {"program": program, "tests": tests, "crashed": crashed, "said": said, "only_with": only, "hung": hung, "kit_programs": sum(sum(v[k] for k in ("ok", "stopped", "crash")) for v in gone_ends.values())}
        report.append(row)
        print(f"{program}: {len(tests)} tests, {row['kit_programs']} runs of Kit's programs without it")
        for c, kinds in sorted(crashed.items()):
            print(f"  CRASHED  {c}: {', '.join(k[6:] for k in kinds)}")
        for c, n in sorted(said.items()):
            print(f"  said so  {c}: {n} more run{'s' if n != 1 else ''} ended with an error exit")
        if hung:
            print(f"  HUNG     {', '.join(hung)}")
        if only:
            print(f"  the test passes only with it: {', '.join(only)}")
        if not (crashed or said or hung or only):
            print("  went on: every program ended as it does with it there")
    if a.json and not a.list:
        pathlib.Path(a.json).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if a.markdown and not a.list:
        pathlib.Path(a.markdown).write_text(markdown(report, away), encoding="utf-8")
    bad = [r for r in report if r.get("crashed") or r.get("hung")]
    if not a.list:
        print(f"\n{len(report)} programs taken away in turn; {len(bad)} left a crash or a hang" + (": " + ", ".join(r["program"] for r in bad) if bad else "") + ".")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
