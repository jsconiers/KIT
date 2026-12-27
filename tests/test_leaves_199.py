#!/usr/bin/env python3
"""Kit 1.9.9: a row for every command, and every step of every run watched.

1.9.8's table of what each command may leave behind spoke for the commands the tests happened to make write. This holds it to
all of them: each registered command has rows (a test made it write, and the listener saw where), or a line in the registry that
says it leaves nothing, or only what you name, which the listening run must not contradict. The listener itself is tried on a
made-up program that does the things a stop halfway turns on: takes its record away and writes it again, empties it and fills it a
step later, writes where no file was, and removes a folder of its own.

The commands whose default place the older tests always pointed elsewhere are run here in a throwaway Kit, so the listening run
that makes the table sees where they really write.

Run: python3 tests/test_leaves_199.py
"""
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401
import kit_commands  # noqa: E402
import kit_leftbehind as lb  # noqa: E402

SITE = REPO / ".github" / "scripts" / "leaves_site"

# ---------- the commands that write somewhere of their own, in the place they use when nobody points them elsewhere ----------
print("where each of these writes when nothing points it elsewhere")
home, kit = new_kit()
rc, out, err = run(home, "kit-textback", "sent", "Your brief is ready")
tb = kit / ".install/textback"
check(rc == 0 and tb.is_dir() and any(f.suffix == ".jsonl" and "Your brief is ready" in f.read_text(encoding="utf-8") for f in tb.iterdir()), "kit-textback sent notes a text Kit sent in its own folder (.install/textback)",
      (out + err, sorted(f.name for f in tb.iterdir()) if tb.is_dir() else None))
letter = put(kit / "letters/made-up/letter.md", "Pat Example\n1 Example Street\n\nDecember 1, 2026\n\nDear Sir or Madam:\n\nPlease confirm by December 30, 2026.\n\nSincerely,\n{{SIGNATURE}}\nPat Example\n")
rc, out, err = run(home, "kit-letter", "build", str(letter))
check(rc == 0 and (letter.parent / "letter.docx").is_file() and not (letter.parent / "letter-signed.docx").exists(), "kit-letter build puts the Word file beside the letter, in Kit's letters folder, and signs nothing", out + err)
rc, out, err = run(home, "kit-shortcuts", "write")
check(rc == 0 and (kit / "briefs/shortcuts.md").is_file() and "Kit Inbox" in (kit / "briefs/shortcuts.md").read_text(encoding="utf-8"), "kit-shortcuts write makes its page in briefs/", out + err)
rc, out, err = run(home, "kit-audit", "--daily")
check((kit / "briefs/audit-status.json").is_file() and (kit / "briefs/audit.txt").is_file(), "kit-audit --daily writes its status for the brief in briefs/", (rc, out[-300:] + err[-300:]))
guard_cfg = put(kit / "memory/context/connector-guard.json", {"allowed_servers": ["wiki"]})
rc, out, err = run(home, "connector-guard", "pre", "gateway", inp=json.dumps({"session_id": "s1", "tool_name": "mcp__wiki__get_page", "tool_use_id": "toolu_A", "tool_input": {"id": 1}}),
                   KIT_CONNECTOR_GUARD_CONFIG=str(guard_cfg))
logs = sorted((kit / "audit").glob("connectors-*.jsonl")) if (kit / "audit").is_dir() else []
check(rc == 0 and len(logs) == 1 and '"toolu_A"' in logs[0].read_text(encoding="utf-8"), "the connector guard's audit log is in Kit's audit folder unless its config names another", (rc, out + err, logs))
doc = put(home / "Shared/Orders GDS.md", "# Orders\n\nThe design.\n")
rc, out, err = run(home, "kit-spcheck", "before", str(doc))
kept = sorted((kit / ".install/state/spcheck").glob("*.json")) if (kit / ".install/state/spcheck").is_dir() else []
check(rc == 0 and len(kept) == 1, "kit-spcheck before keeps the file's identity in Kit's state folder", (rc, out + err, kept))

# ---------- the listener, on a made-up program ----------
print("the listener: every step, as a stop there would find it")
if not SITE.is_dir():
    print("skip  needs the repository: .github/scripts/leaves_site isn't part of an install")
else:
    sys.path.insert(0, str(SITE.parent))
    import leaves  # noqa: E402
    work = tmp / "listen"
    k2 = work / "kit"
    (k2 / ".install").mkdir(parents=True)
    lib = work / "library"
    (lib / "operations").mkdir(parents=True)
    put(k2 / "memory/context/library.md", f"- **Library root:** `{lib}`\n")
    put(k2 / "record.json", '{"a": 1}')
    put(k2 / "list.json", '{"b": 2}')
    put(k2 / "page.json", '{"c": 3}')
    prog = put(work / "bin/kit-made", '''import json, os, pathlib, shutil, sys, tempfile
kit = pathlib.Path(os.environ["KIT_DIR"])
if sys.argv[1:2] == ["look"]:
    print((kit / "record.json").read_text())
    sys.exit(0)
if sys.argv[1:2] == ["export"]:
    pathlib.Path(sys.argv[2]).write_text("exported")
    sys.exit(0)
if sys.argv[1:2] != ["write"]:
    sys.exit("kit-made write LIBRARY | look | export FILE")
rec = kit / "record.json"
rec.unlink()                                             # the record is gone ...
(kit / "note.txt").write_text("a step in between")
rec.write_text('{"a": 2}')                               # ... and written again: a stop between the two would have lost it
lst = kit / "list.json"
open(lst, "w").close()                                   # emptied ...
(kit / "note.txt").write_text("another step")
lst.write_text('{"b": 3}')                               # ... and filled a step later
tmpf = kit / ".page.json.tmp"
tmpf.write_text('{"c": 4}')
os.replace(tmpf, kit / "page.json")                      # put in place in one step
(kit / "fresh.json").write_text("{}")                    # where no file was
shutil.copyfile(kit / "page.json", kit / "copy.json")    # a copy to a free name
lib = pathlib.Path(sys.argv[2])
(lib / "operations" / "register.json").write_text("{}")  # in the library
d = pathlib.Path(tempfile.mkdtemp(prefix="kit-made-"))
(d / "QUEUE.md").write_text("scratch")
(d / "sub").mkdir()
(d / "sub" / "x.txt").write_text("scratch")
shutil.rmtree(d)                                         # its own scratch folder, with files in it
sys.exit(3 if "--stop" in sys.argv else 0)
''')
    log = work / "log.jsonl"
    env = dict(os.environ, LEAVES_TRACE_LOG=str(log), PYTHONPATH=str(SITE), KIT_DIR=str(k2), HOME=str(work / "home"), USERPROFILE=str(work / "home"), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    (work / "home").mkdir()
    outside = work / "elsewhere"
    outside.mkdir()
    r1 = subprocess.run([sys.executable, str(prog), "write", str(lib)], env=env, cwd=str(work), capture_output=True, text=True, timeout=120)
    r2 = subprocess.run([sys.executable, str(prog), "look"], env=env, cwd=str(work), capture_output=True, text=True, timeout=120)
    r3 = subprocess.run([sys.executable, str(prog), "export", str(outside / "out.txt")], env=env, cwd=str(work), capture_output=True, text=True, timeout=120)
    put(k2 / "record.json", '{"a": 1}')
    r4 = subprocess.run([sys.executable, str(prog), "write", str(lib), "--stop"], env=env, cwd=str(work), capture_output=True, text=True, timeout=120)
    rows = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    check((r1.returncode, r2.returncode, r3.returncode, r4.returncode) == (0, 0, 0, 3) and len(rows) == 4 and [r["cmd"] for r in rows] == ["kit-made"] * 4 and [r["code"] for r in rows] == [0, 0, 0, 3],
          "each run of the program is one line, with how it ended", (r1.stderr[-400:], rows[:1]))
    first = rows[0] if rows else {"ev": [], "gaps": []}
    kinds = {(e[0], e[1]) for e in first["ev"]}
    check(("n", "K/fresh.json") in kinds and any(e[0] == "cn" and e[-1] == "K/copy.json" for e in first["ev"]) and ("w", "K/list.json") in kinds and ("w", "K/fresh.json") not in kinds
          and ("rm", "K/record.json") in kinds and ("n", "K/record.json") in kinds and any(e[0] == "mv" and e[-1] == "K/page.json" for e in first["ev"]),
          "a file written where none was is told from one written over, and a copy to a free name from a copy over a file", sorted(kinds)[:30])
    check(sorted(map(tuple, first.get("gaps", []))) == [("empty", "K/list.json"), ("gone", "K/record.json")], "a record gone between two steps, and one empty between two steps, are both noted; the one put in place in one step isn't",
          first.get("gaps"))
    check(any(e[1].startswith("L/operations/register.json") for e in first["ev"]) and not any(str(x).endswith(("QUEUE.md", "x.txt")) and not str(x).startswith("T/") for e in first["ev"] for x in e[1:]),
          "a file in the library is marked as the library's, and the files of a scratch folder it removes aren't mistaken for files where it was started", [e for e in first["ev"] if "QUEUE" in str(e) or "register" in str(e)])
    check(not rows[1]["ev"] and not rows[1].get("gaps") and [e[1] for e in rows[2]["ev"]] == [str(outside / "out.txt").replace(os.sep, "/")] or rows[2]["ev"][0][1].startswith("T/"),
          "a run that only reads has no steps, and one told where to write has that one place", (rows[1], rows[2]))
    # a run that ends in an uncaught error is written down as one, a command that says its errors Kit's way included (kit_opts.ready():
    # in 1.9.8 that kept the listener from hearing of it, and the run was written down as ended well)
    fell = put(work / "bin" / "kit-fell", f"import sys\nsys.path.insert(0, {str(SHARED)!r})\nimport kit_opts\nkit_opts.ready()\nraise KeyError('no such row')\n")
    log2 = work / "log2.jsonl"
    for words in (["add", "a thing", "again"], ["add", "a thing"], []):
        subprocess.run([sys.executable, str(fell)] + words, env=dict(env, LEAVES_TRACE_LOG=str(log2)), cwd=str(work), capture_output=True, text=True, timeout=120)
    subprocess.run([sys.executable, str(prog), "look"], env=dict(env, LEAVES_TRACE_LOG=str(log2)), cwd=str(work), capture_output=True, text=True, timeout=120)
    fallen = [json.loads(ln)["code"] for ln in log2.read_text(encoding="utf-8").splitlines()] if log2.exists() else []
    check(fallen == ["crash:KeyError"] * 3 + [0], "a command that ends in an uncaught error is written down as crashed, one that says its errors Kit's way included", fallen)
    check(leaves.crashes([str(log2)]) == [("kit-fell", "", "KeyError", 1), ("kit-fell", "add a thing", "KeyError", 2)] and leaves.crashes([str(log)]) == [],
          "and they're counted by command, what it was asked, and the error", leaves.crashes([str(log2)]))
    r = subprocess.run([sys.executable, str(SITE.parent / "leaves.py"), "crashes", str(log2)], capture_output=True, text=True, timeout=120)
    check(r.returncode == 0 and "3 runs ended in an uncaught error" in r.stdout and "  kit-fell add a thing: KeyError, 2 times" in r.stdout and "  kit-fell: KeyError\n" in r.stdout,
          "leaves.py crashes says them, so they aren't left in a log for somebody to read (one sat there unread through 1.9.8)", r.stdout + r.stderr)
    r = subprocess.run([sys.executable, str(SITE.parent / "leaves.py"), "table", str(log), "--out", str(work / "t.json")], capture_output=True, text=True, timeout=120)
    check(r.returncode == 0 and "no run ended in an uncaught error" in r.stdout, "and making the table says so either way", r.stdout + r.stderr)
    table = leaves.table([str(log)], own={"kit-made"}, files={"kit-made": prog})
    row = table.get("kit-made", {})
    files = {r[0]: r[1:] for r in row.get("files", [])}
    check(row.get("runs") == 4 and row.get("stopped") == 1 and row.get("steps", 0) >= 20 and files.get("record.json", [[]])[0] == ["made", "removed"] and "fails" in files.get("record.json", [])
          and files.get("page.json", [[]])[0] == ["replaced"] and files.get("list.json", [[]])[0] == ["in place"] and "LIBRARY/operations/register.json" in files,
          "the table adds them up: how each file was changed, whether a run that stopped had changed it, and how many steps were watched", row)
    check(sorted(map(tuple, ((g[0], tuple(g[1])) for g in row.get("gaps", [])))) == [("list.json", ("empty",)), ("record.json", ("gone",))], "and keeps the files that were missing or empty between two steps", row.get("gaps"))
    uses = row.get("uses", {})
    check(uses.get("write", {}).get("runs") == 2 and uses["write"].get("wrote") is True and uses.get("look") == {"runs": 1} and uses.get("export", {}).get("named") is True and "wrote" not in uses.get("export", {})
          and row.get("named") == 1, "what it did is kept by what it was asked to do: write wrote Kit's files, look wrote nothing, export wrote only where it was pointed", uses)
    halves = [r[0] for r in lb.halves(row)]
    check(lb.gaps(row) == [["list.json", ["empty"]], ["record.json", ["gone"]]] and "list.json" in halves and "page.json" not in halves and "record.json" not in halves and lb.did(row, "look") == {"runs": 1, "wrote": False, "outside": False, "named": False, "ran": []}
          and lb.did(row, "")["wrote"] and lb.did(row, "")["named"], "kit_leftbehind reads the same from a row: the gaps, the record written in place, and what one use of it did")
    said = "\n".join(lb.lines("kit-made", row))
    check("Between two of its steps record.json was gone: a stop there would have lost it." in said and "A stop mid-write could leave half of: " in said and "list.json" in said.split("could leave half of: ")[1].splitlines()[0], "and says so in words", said)
    reg = [{"name": "kit-made"}, {"name": "kit-reads", "leaves": "nothing: it prints"}, {"name": "kit-liar", "leaves": "nothing"}, {"name": "kit-points", "leaves": "nothing"}, {"name": "kit-quiet"},
           {"name": "kit-never"}, {"name": "kit-named", "leaves": "only what you name: a file"}, {"name": "kit-unsure"}]
    t2 = {"kit-made": row, "kit-reads": {"runs": 3, "files": []}, "kit-liar": {"runs": 2, "files": [["x.json", ["replaced"]]]}, "kit-points": {"runs": 2, "files": [], "named": 1},
          "kit-quiet": {"runs": 5, "files": []}, "kit-named": {"runs": 2, "files": [], "named": 2}, "kit-unsure": {"runs": 4, "files": [], "named": 1}}
    un = dict(lb.unsaid(t2, reg))
    check(sorted(un) == ["kit-liar", "kit-never", "kit-points", "kit-quiet", "kit-unsure"] and "saw it change x.json" in un["kit-liar"] and "1 of its runs wrote where they were pointed" in un["kit-points"]
          and "changed nothing, and nothing says whether it ever does" in un["kit-quiet"] and "never ran it" in un["kit-never"] and "wrote only where they were pointed" in un["kit-unsure"],
          "a command with no rows needs a line, and a line the listening run contradicts is called out", un)

# ---------- the table that ships ----------
print("the table: a row or a line for every registered command")
table = lb.load()
reg = kit_commands.load()
names = [e["name"] for e in kit_commands.commands(reg)]
un = lb.unsaid(table, lb.registry())
check(not un, "every registered command has rows from a listening run, or a line that says it leaves nothing or only what you name, which no run contradicts", un[:8])
lines = {e["name"]: e["leaves"] for e in kit_commands.commands(reg) if e.get("leaves")}
check(len(lines) >= 30 and all(v.startswith((lb.NOTHING, lb.NAMED)) and "\n" not in v and len(v) < 240 for v in lines.values()) and not kit_commands.problems(reg, REPO),
      "each such line begins with one of the two, in a sentence, and the registry's own checks pass with them", [k for k, v in lines.items() if not v.startswith((lb.NOTHING, lb.NAMED))])
steps = sum(int(e.get("steps") or 0) for e in table.values())
check(len(table) >= 200 and steps >= 50000 and all("uses" in e for e in table.values()), "the listening run watched every step of every run: tens of thousands of them, each kept by what the command was asked to do", (len(table), steps))
check(not {n: lb.gaps(e) for n, e in table.items() if lb.gaps(e)}, "no record was missing or empty between two steps of any run", {n: lb.gaps(e) for n, e in table.items() if lb.gaps(e)})
check(not {n: [r[0] for r in lb.halves(e)] for n, e in table.items() if lb.halves(e)}, "and none is written in place", {n: [r[0] for r in lb.halves(e)] for n, e in table.items() if lb.halves(e)})
for name, where in (("kit-textback", ".install/textback/"), ("kit-shortcuts", "briefs/shortcuts.md"), ("connector-guard", "audit/"), ("kit-spcheck", ".install/state/spcheck/"), ("kit-derive", ".install/state/derive/"),
                    ("kit-audit", "briefs/audit"), ("kit-letter", "letters/"), ("kit-boardasks", "LIBRARY/operations/")):
    check(any(r[0].startswith(where) for r in lb.rows(table.get(name, {"files": []}))), f"{name} has its rows now: {where}", [r[0] for r in lb.rows(table.get(name, {"files": []}))][:6])
bad = json.loads(json.dumps(reg))
next(e for e in bad["commands"] if e.get("name") == "kit-cover")["leaves"] = "probably nothing"
check(any("leaves" in p for p in kit_commands.problems(bad, REPO)), "a line that begins any other way is refused by the registry's own check", kit_commands.problems(bad, REPO)[:3])

print("asking")
home, kit = new_kit()
rc, out, err = run(home, "kit-commands", "leaves", "--missing")
check(rc == 0 and out.strip() == "Every registered command has a row with what it changes, or a line that says it never writes.", "kit-commands leaves --missing says so when nothing is missing", out + err)
rc, out, err = run(home, "kit-commands", "leaves")
check(rc == 0 and "steps of writing were watched, each as a stop there would have found it. No record was missing or empty between two of them." in out and "kit-commands leaves --missing" in out, "kit-commands leaves gives the count of steps and of gaps", out + err)
rc, out, err = run(home, "kit-commands", "leaves", "kit-cover")
check(rc == 0 and "The registry says it leaves nothing: it reads the document" in out, "a command that never writes answers with its line and the runs behind it", out + err)
rc, out, err = run(home, "kit-commands", "leaves", "kit-hook")
check(rc == 0 and "the tests never ran it where it could be listened to. The registry says it leaves nothing" in out, "and one the listener can't hear (a shell script) answers with its line alone", out + err)
rc, out, err = run(home, "kit-commands", "leaves", "kit-no-such")
check(rc != 0 and "no rows for 'kit-no-such'" in err, "a name that isn't a command's is refused", out + err)

done("1.9.9 a row for every command")
