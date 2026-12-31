#!/usr/bin/env python3
"""What the tests can skip, why, where it does run, and the last release that ran it (1.9.13).

  python3 .github/scripts/skips.py [list]        each skip the tests can print, where it runs, and the last release known to have run it
  python3 .github/scripts/skips.py check         (GitHub's checks run it) fails on a skip .github/skips.json doesn't list, one it lists that no
                                                 test prints any more, one that runs nowhere without a reason, and more of them than its budget
  python3 .github/scripts/skips.py seen RELEASE LOG...
                                                 reads the logs of that release's jobs (one file a job, as `gh api .../jobs/ID/logs` gives them)
                                                 and records RELEASE beside each skip whose test ran there and didn't skip it

"on": "windows" in the file marks a skip only Windows can come to: elsewhere its test goes another way, and not printing it proves nothing.
Nor does another skip of the same part (the words before the colon) in the same test.

A skip is a line a test prints that starts with "skip". "ok   skipped jobs are listed" is a check that passed, and a test that says it
skipped something that way is told to say "skip" (1.10). A release is recorded only from a test that ran to its end and passed: not from
one that failed, ran out of time, or skipped the whole of itself, nor from a step whose log stops before the next one begins.

It's known by its test's name and its first words, up to the first
part the test fills in. The budget is a number in the file: a new skip means raising it, in the same change, where a reviewer sees it.
Repository only. Standard library only.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FILE = ROOT / ".github/skips.json"
PY = re.compile(r"""print\(f?(["'])(skip\b(?:\\.|(?!\1).)*)""")
SH = re.compile(r"""\becho +(["'])(skip\b(?:\\.|(?!\1).)*)""")
AS_OK = re.compile(r"""(?:print\(f?|\becho +)(["'])(ok +skipped\b(?:\\.|(?!\1).)*)""")      # printed outright, so it's no check's own words
STAMP = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ")
COLOR = re.compile(r"\x1b\[[0-9;]*m")


def words(text):
    """The part of a skip that's the same every time: up to the first thing filled in, 70 characters at most."""
    text = re.split(r"\{|\$", text.replace("\\'", "'").replace('\\"', '"').replace("\\n", " "))[0]
    return " ".join(text.split())[:70].strip()


def in_tests(root=ROOT):
    out = {}
    for p in sorted((root / "tests").glob("test_*")):
        if p.suffix not in (".py", ".sh"):
            continue
        for m in (PY if p.suffix == ".py" else SH).finditer(p.read_text(encoding="utf-8", errors="replace")):
            out.setdefault((p.name, words(m.group(2))), 0)
            out[(p.name, words(m.group(2)))] += 1
    return out


def said_as_ok(root=ROOT):
    return [f"tests/{p.name} prints a skip as a pass (\"{words(m.group(2))}\"): start it with \"skip\""
            for p in sorted((root / "tests").glob("test_*")) if p.suffix in (".py", ".sh")
            for m in AS_OK.finditer(p.read_text(encoding="utf-8", errors="replace"))]


def load(path=FILE):
    return json.loads(path.read_text(encoding="utf-8"))


def problems(found, doc):
    listed, out = {(x["test"], x["says"]): x for x in doc["skips"]}, []
    for test, says in sorted(set(found) - set(listed)):
        out.append(f"tests/{test} can skip something .github/skips.json doesn't list: \"{says}\". Add it, with where it does run, and raise the budget")
    for test, says in sorted(set(listed) - set(found)):
        out.append(f".github/skips.json lists a skip tests/{test} no longer prints: \"{says}\". Take it out, and lower the budget")
    for (test, says), x in sorted(listed.items()):
        if not x.get("runs") and not x.get("nowhere"):
            out.append(f".github/skips.json: \"{says}\" (tests/{test}) runs nowhere: say why in \"nowhere\", or where it does in \"runs\"")
    if len(found) > doc["budget"]:
        out.append(f"the tests can skip {len(found)} things and the budget is {doc['budget']} (.github/skips.json)")
    return out


def ran(log):
    """{test: the skips it printed} for each test a job's log shows was run to its end, passed, and wasn't skipped whole (1.10, R49: a
    FAIL line, which is also what a test that ran out of time gets, and a step that died, both counted as having run)."""
    out, at, mine, failed = {}, None, [], False
    whole, skips = set(), []

    def end():
        if at and not failed:
            said = {" ".join(ln.split()) for ln in mine if re.match(r"skip\b", ln)}
            if mine and re.match(r"skip\b", mine[-1]) and not any(re.match(r"ok\b", ln) for ln in mine):
                whole.add(at)
            out.setdefault(at, set()).update(said)

    for line in log.splitlines():
        line = COLOR.sub("", STAMP.sub("", line))
        m = re.match(r"##\[group\]Run (?:python3?|bash|zsh) (?:\S*/)?(test_\S+\.(?:py|sh))\s*$", line)
        if m or line.startswith(("##[group]", "Post job cleanup")):          # the next step began, so the one before it ended
            end()
            at, mine, failed = m.group(1) if m else None, [], False         # a step of its own, whose lines are the test's
        elif line.startswith("##[error]"):
            failed = True
        elif re.match(r"ok +test_\S+\.(?:py|sh) +[\d.]+s", line):             # a line of run_tests.py
            out.setdefault(line.split()[1], set())
        elif re.match(r"SKIPPED test_\S+(?: \(all of it\))?: ", line):
            test, said = line[8:].split(": ", 1)
            if test.endswith(" (all of it)"):
                whole.add(test.split()[0])
            skips.append((test.split()[0], said))
        elif at and line.strip() and not line.startswith("##["):
            mine.append(line)
    for test, said in skips:                              # beside a test that passed; one that failed has no place to put them
        if test in out:
            out[test].add(said)
    return {t: x for t, x in out.items() if t not in whole}


def _didnt_skip(x, said):
    part = x["says"].split(":")[0] if ":" in x["says"] else x["says"]
    return not any(" ".join(s.split()).startswith((x["says"], part)) for s in said)


def seen(release, logs, doc):
    """Records RELEASE beside each skip that some job didn't take. A job's log that doesn't list its skips proves nothing, and isn't used."""
    n = 0
    for x in doc["skips"]:
        for log in logs:
            if x.get("on") == "windows" and "C:\\" not in log:
                continue
            told = ran(log)
            if "What was skipped:" not in log and not re.search(r"##\[group\]Run (?:python3?|bash|zsh) \S*" + re.escape(x["test"]), log):
                continue
            if x["test"] in told and _didnt_skip(x, told[x["test"]]):
                x["last"] = release
                n += 1
                break
    return n


def main(argv):
    if argv[:1] == ["check"]:
        found = in_tests()
        bad = said_as_ok() + problems(found, load())
        print("\n".join(bad) if bad else f"Skips: {len(found)}, each listed with where it runs.")
        return 1 if bad else 0
    if argv[:1] == ["seen"] and len(argv) > 2:
        doc = load()
        n = seen(argv[1], [pathlib.Path(p).read_text(encoding="utf-8", errors="replace") for p in argv[2:]], doc)
        FILE.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{n} of {len(doc['skips'])} ran in {argv[1]}.")
        return 0
    if argv and argv != ["list"]:
        print(__doc__)
        return 2
    doc = load()
    for x in sorted(doc["skips"], key=lambda x: (bool(x.get("last")), x["test"])):
        print(f"{x['test']}: {x['says']}\n    runs: {', '.join(x['runs']) or 'nowhere: ' + x['nowhere']}; last known to have run: {x.get('last') or 'not recorded yet'}")
    print(f"\n{len(doc['skips'])} skips; the budget is {doc['budget']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
