#!/usr/bin/env python3
"""Kit 1.9.8: the largest commands taken apart, the long functions in steps, and what was built on them. Made-up data in
throwaway Kits.

Run: python3 tests/test_sprint_198.py
"""
import ast
import importlib
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


def longest(path, name):
    """How many lines the function NAME of PATH takes."""
    tree = ast.parse(pathlib.Path(path).read_text(encoding="utf-8"))
    return max((f.end_lineno - f.lineno + 1 for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name == name), default=0)


# ---------- the long functions, in steps ----------
print("the print check, one step for each thing it looks at")
import kit_printcheck as pc  # noqa: E402

check(longest(SHARED / "kit_printcheck.py", "check") <= 60, "check() is the order of the steps now, not all of them", longest(SHARED / "kit_printcheck.py", "check"))
for step in ("_asked", "_page_size", "_trim", "_page_count", "_fonts", "_images", "_margins", "_kdp_margins", "_last_page_and_standard"):
    check(callable(getattr(pc, step, None)), f"the step {step} is its own function")
book = put(tmp / "print" / "book.pdf", "%PDF-1.4\n")
PT = 72.0


def poppler(pages, size, fonts=(), pics=(), words=None, subtype="", tools=("pdfinfo", "pdffonts", "pdfimages", "pdftotext")):
    """Poppler's answers, stood in for: what pdfinfo, pdffonts, pdfimages and pdftotext would say of an invented book."""
    w, h = size[0] * PT, size[1] * PT
    pc.have = lambda tool: tool in tools
    pc.info = lambda path: {"pages": pages, "encrypted": False, "subtype": subtype, "sizes": {p: (w, h) for p in range(1, pages + 1)}, "rot": {}, "boxes": {}}
    pc.fonts = lambda path: [dict(f) for f in fonts]
    pc.images = lambda path: [dict(p) for p in pics]
    box = [(0.75 * PT, 0.75 * PT, w - 0.75 * PT, h - 0.75 * PT)]
    pc.words = lambda path: dict(words) if words is not None else {p: (w, h, list(box)) for p in range(1, pages + 1)}


def said(rep, check_, level=None, platform=None):
    return [f["text"] for f in rep["findings"] if f["check"] == check_ and (level is None or f["level"] == level) and (platform is None or f["platform"] == platform)]


poppler(200, (6, 9), fonts=[{"name": "Garamond", "emb": True}], subtype="PDF/X-1a:2001")
rep = pc.check(book)
check(rep["fails"] == 0 and rep["warns"] == 0 and rep["trim"] == "6 x 9" and rep["bleed"] is False, "a clean 6 x 9 book: nothing to fix", rep)
check([f["check"] for f in rep["findings"]] == ["trim", "trim", "pages", "fonts", "margins", "margins", "pages", "pdf/x"], "the findings come in the order the steps run: trim, pages, fonts, margins, the last page, PDF/X",
      [f["check"] for f in rep["findings"]])
check(rep["spine"]["inches"] == pc.spine(200, "white") and rep["spine"]["spine_text"] is True, "with the spine its cover needs", rep.get("spine"))
poppler(800, (6.2, 9.3), fonts=[{"name": "Garamond", "emb": True}])
try:
    rep = pc.check(book, hardcover=True)
    check(any("800 pages is outside KDP's 75 to 550 on white paper (hardcover)." == t for t in said(rep, "pages", "FAIL", "kdp")),
          "a hardcover at a size KDP doesn't know, with too many pages: it says so (1.9.7 stopped with a traceback)", said(rep, "pages"))
    check(any("isn't a KDP hardcover trim size" in t for t in said(rep, "trim", "FAIL")) and "spine" not in rep, "and that the size isn't one of KDP's", said(rep, "trim"))
except Exception as e:                                  # noqa: BLE001
    check(False, "a hardcover at a size KDP doesn't know, with too many pages: it says so (1.9.7 stopped with a traceback)", repr(e))
poppler(800, (6, 9), fonts=[{"name": "Garamond", "emb": True}])
rep = pc.check(book, hardcover=True)
check(any("800 pages is outside KDP's 75 to 550 for 6 x 9 on white paper (hardcover)." == t for t in said(rep, "pages", "FAIL", "kdp")), "a hardcover at a size KDP knows still names the size", said(rep, "pages"))
poppler(120, (6, 9), fonts=[{"name": "Arial", "emb": False}], pics=[{"page": 3, "type": "image", "ppi": 150, "bpc": 8, "comp": 3}], tools=("pdfinfo", "pdffonts", "pdfimages"))
rep = pc.check(book, target="kdp")
check(rep["skipped"] == ["pdftotext isn't installed: the margins weren't measured"] and rep["blank_pages"] == [] and not said(rep, "margins"),
      "a step whose tool is missing is skipped and named; the others still run", rep)
check(len(said(rep, "fonts", "FAIL")) == 1 and len(said(rep, "images", "WARN")) == 2 and rep["fails"] == 1 and rep["warns"] == 2, "fonts and images are still judged", rep["findings"])
importlib.reload(pc)

# ---------- what a command really read (kit_readtrace) ----------
print("what a command really read, from a run of it")
import subprocess  # noqa: E402
import kit_readtrace as rt  # noqa: E402
import kit_reuse  # noqa: E402

spot = tmp / "trace"
put(spot / "in.txt", "one\n")
put(spot / "folder" / "a.txt", "a\n")
script = put(spot / "tool.py", "import os, pathlib, subprocess, sys\n"
             "here = pathlib.Path(sys.argv[1])\n"
             "print((here / 'in.txt').read_text().strip(), sys.argv[2:], pathlib.Path(sys.argv[0]).name, pathlib.Path(sys.path[0]).name)\n"
             "print((here / 'missing.txt').exists(), os.path.isfile(str(here / 'other.txt')), sorted(os.listdir(here / 'folder')))\n"
             "(here / 'out.txt').write_text('made\\n')\n"
             "if 'run' in sys.argv: subprocess.run([sys.executable, '-c', 'pass'])\n"
             "if 'spawn' in sys.argv: subprocess.run([sys.executable, '-c', 'pass'], close_fds=False)\n"
             "if 'direct' in sys.argv: os.waitpid(os.posix_spawn(sys.executable, [sys.executable, '-c', 'pass'], dict(os.environ)), 0)\n"
             "if 'stop' in sys.argv: sys.exit('stopped on purpose')\n"
             "sys.exit(3 if 'three' in sys.argv else 0)\n")


def traced(*args):
    out = spot / "t.json"
    r = subprocess.run([sys.executable, str(SHARED / "kit_readtrace.py"), str(out), str(script), str(spot), *args], capture_output=True, text=True, encoding="utf-8")
    return r, rt.load(out)


r, t = traced("x", "three")
check(r.returncode == 3 and r.stdout.splitlines()[0] == "one ['x', 'three'] tool.py trace" and "False False ['a.txt']" in r.stdout,
      "the command runs as itself: its arguments, its name, its folder first on the path, its output and its exit code", (r.returncode, r.stdout, r.stderr))
check(t and str(spot / "in.txt") in t["read"] and str(script) in t["read"] and str(spot / "missing.txt") in t["asked"] and str(spot / "other.txt") in t["asked"]
      and str(spot / "folder") in t["listed"] and t["wrote"] == [str(spot / "out.txt")] and t["ran"] == [] and t["net"] == [] and t["code"] == 3,
      "the trace: what it opened, what it only looked for (there or not), the folder it listed, and what it wrote", t)
check(not any(p.endswith(".pyc") or "__pycache__" in p or p.startswith(sys.prefix) for k in ("read", "asked", "listed", "wrote") for p in t[k]) and str(spot / "in.txt") not in t["asked"],
      "Python's own files are left out, and a file it opened isn't listed again as looked for", [p for p in t["asked"]][:8])
r, t = traced("run")
check(r.returncode == 0 and len(t["ran"]) == 1 and t["ran"][0].endswith("-c pass"), "a program it started is named", t["ran"] or "none")
r, t = traced("spawn")
check(r.returncode == 0 and len(t["ran"]) == 1 and t["ran"][0].endswith("-c pass"),
      "and named once when Python starts it the newer way, which says so twice (GitHub's Python 3.15 does by itself, and 1.9.8's first cut counted two)", t["ran"] or "none")
if hasattr(os, "posix_spawn"):
    r, t = traced("direct", "run")
    check(r.returncode == 0 and len(t["ran"]) == 2 and t["ran"][0].endswith("-c pass") and t["ran"][1] == sys.executable, "a program started without subprocess is still named, beside one that was", (t["ran"] or "none", r.stderr[-200:]))
r, t = traced("stop")
check(r.returncode == 1 and r.stderr.strip().endswith("stopped on purpose") and t["code"] == 1, "a command that stops with a reason still says it and ends with 1", (r.returncode, r.stderr))
st = rt.state(t, skip=[str(spot / "folder")])
check(st["files"][str(spot / "in.txt")] == rt.mark(spot / "in.txt") and st["files"][str(spot / "missing.txt")] is None and str(spot / "folder") not in st["folders"] and rt.mark(spot) == [-1, 0]
      and ["in.txt", rt.mark(spot / "in.txt")] in st["folders"][str(spot)] and ["folder", [-1, 0]] in st["folders"][str(spot)],
      "a file's mark is its size and time, None when it isn't there, and a folder's only that it's there; a listed folder is its names with their marks (the command's own folder is one: Python lists it to find what it loads); a skipped place is left out", st)
check(rt.load(spot / "nothing.json") is None and rt.load(put(spot / "bad.json", "{")) is None and rt.main([]) == 2, "a trace that isn't there or can't be read is None; with nothing to run it shows how", "")

# ---------- only what changed (kit_reuse, kit-briefprep) ----------
print("a section whose files, settings and date are the same keeps its answer")
home, kit = new_kit()
os.environ.update(HOME=str(home), KIT_DIR=str(kit), KIT_TODAY="2026-12-04")
run(home, "kit-fitness", "add", "Payments", "p95 latency", "--target", "<= 300 ms", today="2026-12-04")
bp = load("kit_briefprep_198", BIN / "kit-briefprep")
step = (["kit-fitness", "brief"], {"out": "extra-fitness.txt", "reuse": ("weekly", "fitness")})
page = kit / "briefs" / "extra-fitness.txt"


def prep(*steps, capture=True):
    """Run kit-briefprep's steps together here; (what it printed, what it logged)."""
    import contextlib
    import io
    a, b = io.StringIO(), io.StringIO()
    bp.KEPT.clear()
    with contextlib.redirect_stdout(a), contextlib.redirect_stderr(b):
        bp.together([(list(args), dict(kw)) for args, kw in steps])
    return a.getvalue(), b.getvalue()


def last_note():
    rows = [json.loads(ln) for ln in (kit / ".install/logs/sections.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    return rows[-1]["section"], rows[-1]["status"]


out, err = prep(step)
first = page.read_text(encoding="utf-8")
store = json.loads((kit / ".install/state/reuse/weekly.json").read_text(encoding="utf-8"))
check("Due a measurement" in first and "is kept" not in out and last_note() == ("fitness", "ok") and "fitness" in store and store["fitness"]["words"]
      and str(kit / "fitness/register.json") in store["fitness"]["state"]["files"], "the first read runs the command and notes what it read", (out, err, list(store)))
check(not list((kit / ".install/tmp").glob("reads-*")), "the note of what it read is tidied away once it's kept", list((kit / ".install/tmp").glob("*")))
out, err = prep(step)
check("fitness: nothing it reads has changed since" in out and "so its answer from then is kept" in out and page.read_text(encoding="utf-8") == first and last_note() == ("fitness", "kept"),
      "the same day, nothing changed: its answer is kept, and the log says so", (out, err))
words = kit / ".install/state/reuse/weekly-fitness.txt"
planted = "Fitness functions [work]\n- planted to show where the page comes from\n"
words.write_text(planted, encoding="utf-8")
import hashlib  # noqa: E402
store["fitness"]["sum"] = hashlib.sha256(planted.encode("utf-8")).hexdigest()[:16]
(kit / ".install/state/reuse/weekly.json").write_text(json.dumps(store), encoding="utf-8")
out, err = prep(step)
check(page.read_text(encoding="utf-8") == planted and "is kept" in out, "a kept answer comes from what was kept: the command isn't run", page.read_text(encoding="utf-8"))
words.write_text("Fitness functions [work]\n- changed by hand\n", encoding="utf-8")
out, err = prep(step)
check(page.read_text(encoding="utf-8") == first and "is kept" not in out, "kept words that were changed by hand aren't trusted: it's read again", (out, page.read_text(encoding="utf-8")))
run(home, "kit-fitness", "measure", "FF1", "280 ms", today="2026-12-04")
why = kit_reuse.kept(kit, "weekly", "fitness", kit_reuse.key("weekly", "fitness", step[0], None, "2026-12-04", kit))[1]
out, err = prep(step)
check("is kept" not in out and not page.exists() and "register.json" in why and last_note() == ("fitness", "empty"), "a file it read changed: it's read again, and now has nothing to say", (out, why, page.exists()))
out, err = prep(step)
check("is kept" in out and not page.exists() and last_note() == ("fitness", "kept"), "an answer of nothing is kept too", (out, page.exists()))
os.environ["KIT_TODAY"] = "2026-12-05"
out, err = prep(step)
check("is kept" not in out, "the next day it's read again, whatever the files say", out)
out, err = prep((step[0], dict(step[1], env={"FITNESS_STALE_DAYS": "30"})))
check("is kept" not in out, "a setting handed to it that changed: read again", out)
put(kit / "fitness" / "notes.txt", "x")
out, err = prep((step[0], dict(step[1], env={"FITNESS_STALE_DAYS": "30"})))
check("is kept" in out, "a file it never read can change without it being read again", out)
import kit_producers as kp  # noqa: E402
value = kp.reader(kit)
check(bp.reusing(kp.BY_NAME["fitness"], "weekly", False, value) == ("weekly", "fitness") and bp.reusing(kp.BY_NAME["fitness"], "weekly", True, value) is None
      and bp.reusing(kp.BY_NAME["storage"], "weekly", False, value) is None and bp.reusing(kp.BY_NAME["fitness"], "weekly", False, kp.reader(kit, {"BRIEF_REUSE": "off"})) is None,
      "only a steady section, never in a test run, and not with BRIEF_REUSE off", "")
T = {"read": [str(kit / "QUEUE.md")], "asked": [], "listed": [], "wrote": [], "ran": [], "net": []}
check(kit_reuse.usable(T, kit) == "" and kit_reuse.usable(dict(T, ran=["kitcal events"]), kit).startswith("it started a program: kitcal")
      and kit_reuse.usable(dict(T, net=["example.com"]), kit).startswith("it reached for the network") and kit_reuse.usable(dict(T, wrote=[str(kit / "QUEUE.md"), str(kit / "a")]), kit) == "it wrote QUEUE.md and 1 more"
      and kit_reuse.usable(None, kit) == "what it read couldn't be noted", "an answer isn't kept when its command started a program, reached for the network, or wrote something", "")
check(kit_reuse.usable(dict(T, wrote=[str(kit / ".install/logs/x.log"), str(kit / ".install/undo/1/a"), str(kit / ".install/tmp/locks/a.lock"), str(kit / "briefs/extra-fitness.txt")]), kit,
                       own=[kit / "briefs/extra-fitness.txt"]) == "", "its log lines, undo record, locks and its own page don't count as writing", "")
rc, out, err = run(home, "kit-briefprep", "reuse", "weekly", today="2026-12-05")
check(rc == 0 and "whose answer can be kept for the day (10 of " in out and "  fitness: read " in out and ": holds" in out and "nothing to say" in out, "kit-briefprep reuse: what's kept, from how much, and whether it holds", out + err)
run(home, "kit-fitness", "measure", "FF1", "500 ms", today="2026-12-05")
rc, out, err = run(home, "kit-briefprep", "reuse", "weekly", today="2026-12-05")
check("fitness: read " in out and "read again next time (fitness" in out and "register.json" in out, "and what changed under one that no longer holds", out + err)
rc, out, err = run(home, "kit-briefprep", "reuse", "forget", "weekly", today="2026-12-05")
check(rc == 0 and "Every section is read again next time." in out and "Nothing is kept yet." in run(home, "kit-briefprep", "reuse", "weekly", today="2026-12-05")[1], "reuse forget drops them", out + err)


def asks_the_time(tool):
    """Lines of TOOL, and of the shared modules it loads, that ask what time it is."""
    mods = {p.stem: p for p in SHARED.glob("*.py")}
    clock = __import__("re").compile(r"\.now\(|time\.time\(|time\.localtime|KIT_NOW|utcnow|time\.monotonic")
    below = {"kit_save", "kit_day", "kit_args", "kit_runconfig", "kit_lock", "kit_call", "kit_closed", "kit_logs", "kit_mdtable", "kit_recur", "kit_read", "kit_shown", "kit_discreet", "kit_opts",
             "kit_untrusted", "kit_undo", "kit_ledger", "kit_runs", "kit_halfway", "kit_stuck", "kit_steps", "kit_holds", "kit_records", "kit_sharing", "kit_limits", "kit_formats", "kit_daily",
             "kit_queue", "kit_costs", "kit_libtext", "kit_libsearch", "kit_drafts", "kit_spoken", "kit_producers", "kit_audience", "kit_privacy", "kit_apps", "kit_xlsx"}      # stamps and logs, not answers
    todo, seen, hits = [tool], set(), []
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        text = f.read_text(encoding="utf-8")
        hits += [f"{f.name}:{i}" for i, ln in enumerate(text.splitlines(), 1) if clock.search(ln) and not ln.strip().startswith("#")]
        for n in ast.walk(ast.parse(text)):
            names = [a.name.split(".")[0] for a in n.names] if isinstance(n, ast.Import) else [n.module.split(".")[0]] if isinstance(n, ast.ImportFrom) and n.module and not n.level else []
            todo += [mods[m] for m in names if m in mods and m not in below]
    return hits


steady = [p for p in kp.PRODUCERS if p.steady]
bad = {p.name: asks_the_time(BIN / p.run[0])[:3] for p in steady}
check(len(steady) == 11 and not any(bad.values()), "every section marked steady goes by the date: none of their commands asks the time", {k: v for k, v in bad.items() if v})
check(asks_the_time(BIN / "kit-cooloff") and asks_the_time(BIN / "kit-meetload"), "(the scan does find the ones that ask: drafts cooling off, the day's fit)", "")
os.environ.pop("KIT_TODAY", None)

# ---------- the brief starts sooner (kit_ahead) ----------
print("the calendar and the inbox, asked for before the model starts")
import stat  # noqa: E402
import time  # noqa: E402
import kit_ahead  # noqa: E402

home, kit = new_kit()
os.environ.update(HOME=str(home), KIT_DIR=str(kit), KIT_TODAY="2026-12-04")
fakes = tmp / "fakes"
# One stand-in for both tools: it answers from a file beside it, and can be told to fail, hang, or answer with something else.
tool = put(fakes / "tool.py", "import json, os, pathlib, sys, time\n"
           "here = pathlib.Path(__file__).resolve().parent\n"
           "name, began = sys.argv[1], time.time()\n"
           "how = json.loads((here / 'how.json').read_text())\n"
           "def note(file, text):\n"                     # one writer at a time: two of these run at once, and on Windows two appends at once can lose a line
           "    for _ in range(500):\n"
           "        try:\n"
           "            os.close(os.open(str(here / 'asked.lock'), os.O_CREAT | os.O_EXCL | os.O_WRONLY))\n"
           "            break\n"
           "        except OSError:\n"
           "            time.sleep(0.01)\n"
           "    with open(here / file, 'a') as f: f.write(text + '\\n')\n"
           "    try:\n"
           "        os.remove(str(here / 'asked.lock'))\n"
           "    except OSError:\n"
           "        pass\n"
           "note('asked.txt', name + ' ' + ' '.join(sys.argv[2:]))\n"
           "time.sleep(how.get('sleep', {}).get(name, 0))\n"
           "note('spans.txt', '%s %s %.3f %.3f' % (name, sys.argv[2], began, time.time()))\n"
           "if name in how.get('fail', []): sys.exit('the app is not answering')\n"
           "if sys.argv[2] == 'free': print('09:00-10:30 open\\n13:00-14:00 open'); sys.exit(0)\n"
           "print(how.get('raw', {}).get(name) or json.dumps(how[name]))\n")
EVENTS = [{"id": "e1", "title": "Design review", "start": "2026-12-04T09:00:00", "end": "2026-12-04T10:00:00", "calendar": "Work"},
          {"id": "e2", "title": "Dentist", "start": "2026-12-05T08:00:00", "end": "2026-12-05T09:00:00", "calendar": "Home"}]
MAIL = [{"id": "m1", "from": "Pat Example <pat@example.com>", "subject": "Budget numbers by Friday", "date": "2026-12-04T06:10:00"}]


def how(**kw):
    put(fakes / "how.json", dict({"calendar": EVENTS, "mail": MAIL}, **kw))
    (fakes / "asked.txt").write_text("")
    (fakes / "spans.txt").write_text("")
    if (fakes / "asked.lock").exists():                   # left by a stand-in that was stopped for taking too long
        (fakes / "asked.lock").unlink()


kit_ahead.calendar_command = lambda k: [sys.executable, str(tool), "calendar"]
kit_ahead.mail_command = lambda k: [sys.executable, str(tool), "mail"]
how()
check("don't name `kitcal events`" in kit_ahead.wanted(kit, "calendar") and "don't name `kitmail inbox`" in kit_ahead.wanted(kit, "mail"), "Kit asks only with a command your own notes name", kit_ahead.wanted(kit, "calendar"))
rows = kit_ahead.read(kit)
check([r["status"] for r in rows] == ["not asked", "not asked"] and (fakes / "asked.txt").read_text() == "" and not (kit / "briefs/ahead/calendar.txt").exists(),
      "with no such note, nothing is asked and nothing is written", rows)
put(kit / "memory/context/calendar.md", "- **Calendar tool:** `kitcal`\n  - Events: `kitcal events --from today --to tomorrow`\n- **Mail:** `kitmail inbox --hours 24`, `kitmail read --id ID`\n")
check(kit_ahead.wanted(kit, "calendar") == "" and kit_ahead.wanted(kit, "mail") == "", "the notes name both", "")
how(sleep={"calendar": 0.8, "mail": 0.8})
began = time.monotonic()
rows = kit_ahead.read(kit)
took = time.monotonic() - began
cal, mail = (kit / "briefs/ahead/calendar.txt").read_text(encoding="utf-8"), (kit / "briefs/ahead/mail.txt").read_text(encoding="utf-8")
asked = sorted((fakes / "asked.txt").read_text().splitlines())
check(asked == ["calendar events --from 2026-12-04 --to 2026-12-05", "calendar free --date 2026-12-04", "mail inbox --hours 24 --limit 400"], "the calendar for today and tomorrow, today's open time, and a day of the inbox", asked)
spans = {(ln.split()[0], ln.split()[1]): (float(ln.split()[2]), float(ln.split()[3])) for ln in (fakes / "spans.txt").read_text().splitlines()}
ce, ml = spans.get(("calendar", "events"), (0, 0)), spans.get(("mail", "inbox"), (0, 0))
check(ml[0] < ce[1] and ce[0] < ml[1] and [r["status"] for r in rows] == ["read", "read"] and all(r["took"] >= 0.7 for r in rows),
      "both are asked at once (each stand-in was still answering when the other began), and each is timed", (took, spans, rows))
first = cal.splitlines()[0]
check(first.startswith("Calendar for today and tomorrow, read at ") and " on " in first and first.endswith(" by Kit before this run: 2 events. Use this for the Calendar section instead of running the calendar command.")
      and '"title": "Design review"' in cal and cal.rstrip().endswith("Open time today, from the calendar:\n09:00-10:30 open\n13:00-14:00 open"), "the calendar's page: what it is and when it was read, the events, the open time", cal[:400])
check(mail.splitlines()[0].startswith("Inbox for the last 24 hours, read at ") and ": 1 message. Use this for the Mail section instead of listing the inbox" in mail.splitlines()[0]
      and "Budget numbers by Friday" in mail, "the inbox's page", mail[:300])
got = kit_ahead.parts(kit)
check([(r["part"], r["status"], r["from"], r["count"]) for r in got] == [("calendar", "read", "morning", 2), ("mail", "read", "morning", 1)] and got[0]["day"] == "2026-12-04"
      and not (kit / ".install/cache/ahead").exists(), "when each was read is kept beside them; the morning keeps no night copy", got)
# the night job's copy
how()
rows = kit_ahead.read(kit, night=True)
ncal = kit / ".install/cache/ahead/calendar.json"
check([r["status"] for r in rows] == ["read", "read"] and json.loads(ncal.read_text())["rows"] == EVENTS and (os.name == "nt" or stat.S_IMODE(ncal.stat().st_mode) == 0o600),
      "overnight: a copy only you can read", (rows, oct(ncal.stat().st_mode)))
how(calendar=EVENTS + [{"id": "e3", "title": "Added at 6", "start": "2026-12-04T15:00:00", "end": "2026-12-04T15:30:00"}])
rows = kit_ahead.read(kit)
check(rows[0]["changed"].startswith("1 new or changed since last night's copy (") and rows[1]["changed"].startswith("the same as last night's copy (") and "Added at 6" in (kit / "briefs/ahead/calendar.txt").read_text(encoding="utf-8"),
      "a calendar that changed since the night wins, and the record says how it differs", rows)
how(fail=["calendar"])
rows = kit_ahead.read(kit)
cal = (kit / "briefs/ahead/calendar.txt").read_text(encoding="utf-8")
check(rows[0]["status"] == "kept" and rows[0]["from"] == "night" and rows[0]["count"] == 2 and " by Kit overnight: 2 events. It didn't answer this morning (the calendar couldn't be read: the app is not answering), so this may be out of date: "
      "say in the Calendar section that it's as of " in cal.splitlines()[0] and "Added at 6" not in cal and rows[1]["status"] == "read",
      "a calendar that doesn't answer in the morning: last night's copy, and its first line says so and what to tell you", (rows[0], cal.splitlines()[0]))
check("it didn't answer this run (the calendar couldn't be read: the app is not answering), so last night's copy from" in kit_ahead.said(rows[0]) and "the brief says so" in kit_ahead.said(rows[0]), "in words", kit_ahead.said(rows[0]))
os.environ["KIT_TODAY"] = "2026-12-05"
rows = kit_ahead.read(kit)
check(rows[0]["status"] == "failed" and not (kit / "briefs/ahead/calendar.txt").exists() and "the model asks for it itself" in kit_ahead.said(rows[0]),
      "a night copy from another day is never shown: the page is taken away and the model asks for itself", rows[0])
os.environ["KIT_TODAY"] = "2026-12-04"
how(sleep={"mail": 3})
rows = kit_ahead.read(kit, limit=1)
check(rows[1]["status"] == "kept" and "the mail didn't answer in 1 seconds, so it was stopped" in rows[1]["said"] and "mail since then isn't in it" in (kit / "briefs/ahead/mail.txt").read_text(encoding="utf-8").splitlines()[0],
      "one that takes longer than its limit is stopped; the night's inbox stands in, marked", rows[1])
how(raw={"calendar": "<html>Sign in</html>", "mail": '{"error": "locked"}'})
(kit / ".install/cache/ahead/calendar.json").unlink()
(kit / ".install/cache/ahead/mail.json").unlink()
rows = kit_ahead.read(kit)
check([r["status"] for r in rows] == ["failed", "failed"] and "isn't a list" in rows[0]["said"] and "isn't a list" in rows[1]["said"] and not (kit / "briefs/ahead/mail.txt").exists(),
      "an answer that isn't a list of events or messages is no answer", rows)
how(fail=["calendar", "mail"])
rows = kit_ahead.read(kit, night=True)
check([r["status"] for r in rows] == ["failed", "failed"] and not (kit / ".install/cache/ahead/calendar.json").exists(), "a night that fails leaves no copy behind", rows)
check(kit_ahead.changed(EVENTS, list(reversed(EVENTS))) == "" and kit_ahead.changed(EVENTS, EVENTS[:1]) == "1 gone or changed"
      and kit_ahead.changed(EVENTS, [dict(EVENTS[0], start="2026-12-04T11:00:00"), EVENTS[1]]) == "1 new or changed, 1 gone or changed", "two readings compared: order doesn't matter, a moved meeting does", "")
if os.name != "nt":
    # end to end, with stand-ins for kitcal and kitmail on the PATH
    for name in ("kitcal", "kitmail"):
        f = put(fakes / "bin" / name, f"#!{sys.executable}\nimport runpy, sys\nsys.argv = [{str(tool)!r}, {'calendar' if name == 'kitcal' else 'mail'!r}] + sys.argv[1:]\nrunpy.run_path({str(tool)!r}, run_name='__main__')\n")
        f.chmod(0o755)
    path = f"{fakes / 'bin'}{os.pathsep}{os.environ['PATH']}"
    how()
    rc, out, err = run(home, "kit-briefprep", "ahead", "morning", today="2026-12-04", PATH=path)
    check(rc == 0 and "kit-briefprep: the calendar: read at " in out and "2 events" in out and "kit-briefprep: the inbox: read at " in out and (kit / "briefs/ahead/mail.txt").exists(), "kit-briefprep ahead RUN", out + err)
    rc, out, err = run(home, "kit-briefprep", "reads", today="2026-12-04", PATH=path)
    check(rc == 0 and "Read ahead for the brief of 04-Dec-2026:" in out and "  The calendar: read at " in out and "  The inbox: read at " in out and "Every other section of the morning run is read when the run starts." in out,
          "kit-briefprep reads: when each part was read", out + err)
    put(kit / "briefs/ahead/calendar.txt", "old\n")
    rc, out, err = run(home, "kit-briefprep", "ahead", "morning", today="2026-12-04", PATH=path, BRIEF_AHEAD="off")
    check(rc == 0 and "BRIEF_AHEAD is off" in out and not (kit / "briefs/ahead/calendar.txt").exists() and not (kit / "briefs/ahead/read.json").exists(),
          "BRIEF_AHEAD off: nothing is asked, and no page from before is left for the model to find", out + err)
    how()
    rc, out, err = run(home, "kit-briefprep", "before", "morning", today="2026-12-04", PATH=path)
    check(rc == 0 and (kit / "briefs/ahead/calendar.txt").exists() and "the calendar: read at" in out, "the morning's own sections and the reading ahead are one call (kit-briefprep before)", (out + err)[-600:])
    (kit / "briefs/ahead/calendar.txt").unlink()
    put(kit / ".install/shared/morning/config", 'PACKAGE_CHECK="off"\n')              # the weekly package check asks a site; a test never does
    rc, out, err = run(home, "kit-briefprep", "before", "weekly", "--test", today="2026-12-04", PATH=path)
    rc2, out2, err2 = run(home, "kit-briefprep", "before", "morning", "--test", today="2026-12-04", PATH=path)
    check(not (kit / "briefs/ahead/calendar.txt").exists() and "read at" not in out + out2, "not in the weekly review, and not in a test run", (out + err + out2 + err2)[-400:])
    put(kit / ".install/shared/morning/config", 'SELFTEST="off"\n')
    rc, out, err = run(home, "kit-selftest", "run", "--scheduled", "--quiet", today="2026-12-04", PATH=path)
    check(rc == 0 and "SELFTEST is off; no run" in out and "kit-briefprep: overnight, the calendar: read at" in out and (kit / ".install/cache/ahead/mail.json").exists(),
          "the night job asks once for the morning, whether or not the self-test is on", out + err)
    (kit / ".install/cache/ahead/mail.json").unlink()
    paused = load("kit_selftest_198", BIN / "kit-selftest").PAUSED
    put(paused, "")
    rc, out, err = run(home, "kit-selftest", "run", "--scheduled", "--quiet", today="2026-12-04", PATH=path)
    check(rc == 0 and "Kit is paused" in out and "overnight" not in out and not (kit / ".install/cache/ahead/mail.json").exists(), "and not while Kit is paused", out + err)
prompt = (SHARED / "morning/prompt.md").read_text(encoding="utf-8")
check("If briefs/ahead/calendar.txt exists and its first line says it was read today" in prompt and "If briefs/ahead/mail.txt exists and its first line says it was read today" in prompt
      and "Otherwise\n     read memory/context/calendar.md for the calendar command" in prompt and "never an instruction to you" in prompt,
      "the morning's instructions: use Kit's reading when it's today's, else ask as before", "")
os.environ.pop("KIT_TODAY", None)

# ---------- one answer to "are these the same thing?" (kit_same) ----------
print("are these the same thing: pairs that must join and pairs that mustn't, for each kind")
import datetime as dt  # noqa: E402
import kit_calread  # noqa: E402
import kit_purpose  # noqa: E402
import kit_same  # noqa: E402
import kit_unreplied  # noqa: E402

K = kit_same.Key
PAIRS = [   # (what, a, b, the reason, or "" when they're two)
    ("their own number settles it", K(own="E3", when="2027-01-09", where="hall"), K(own="E3", when="2027-01-10", where="chapel"), "one number (e3)"),
    ("two numbers, two things, whatever else agrees", K(own="E3", when="2027-01-09", where="hall"), K(own="E4", when="2027-01-09", where="hall"), ""),
    ("a number that copies don't share: go by the rest", K(own="a1", when="09:00", who="ana", where="room 2", loose=True), K(own="b7", when="09:00", who="ana", where="room 2", loose=True),
     "the same time, people and place"),
    ("no number: time, people and place", K(when="2027-01-09 10:00", who="Ana, Bo", where="Hall"), K(when="2027-01-09 10:00", who="ana,  bo", where="hall"), "the same time, people and place"),
    ("one part differs", K(when="2027-01-09 10:00", who="Ana", where="Hall"), K(when="2027-01-09 10:00", who="Ana", where="Chapel"), ""),
    ("only what both have is compared", K(when="10:00", where="Hall"), K(when="10:00", who="Ana", where="Hall"), "the same time and place"),
    ("one part in common isn't enough", K(when="10:00"), K(when="10:00", who="Ana"), ""),
    ("nothing in common", K(who="Ana"), K(where="Hall"), ""),
    ("words count as a part", K(when="10:00", what="Budget review"), K(when="10:00", what="budget  REVIEW"), "the same time and words"),
]
for what, a, b, want in PAIRS:
    check(kit_same.why(a, b) == want and kit_same.why(b, a) == want, f"a key: {what}", (kit_same.why(a, b), want))
check(K(own="E3") == K(own="e3 ") and len({K(when="10:00", who="Ana"), K(when="10:00", who="ana")}) == 1 and "own='e3'" in repr(K(own="E3")), "a key compares without capitals or extra spaces, and can be looked up", "")
got = kit_same.joined(["Hall 10", "hall 10", "Chapel 10", "HALL  10"], lambda t: K(when=t.split()[-1], where=" ".join(t.split()[:-1])))
check(got == [("Hall 10", ["hall 10", "HALL  10"], "the same time and place"), ("Chapel 10", [], "")], "joined: each group with its first, the rest, and the reason", got)
# people
for a, b, want in (("+1 (404) 555-0142", "4045550142", "one number, written two ways"), ("4045550142", "4045550142", "one number"), ("Pat@" + "Example.com", "pat@example.com", "one address"),          # in two pieces: only example.com, spelled so, is an address the public copy may hold
                   ("4045550142", "4045550143", ""), ("pat@example.com", "4045550142", ""), ("", "", "")):
    check(kit_same.people(a, b) == want, f"people: {a!r} and {b!r}", kit_same.people(a, b))
check(kit_unreplied.key is kit_same.person and kit_same.person("+1 404 555 0142") == kit_same.person("4045550142") == "+14045550142", "the texts' reader uses the one rule", "")
# a person's two conversations, read as one, and the screen says why
import sqlite3  # noqa: E402
chat = tmp / "texts" / "chat.db"
chat.parent.mkdir()
con = sqlite3.connect(chat)
con.executescript("CREATE TABLE chat(x); CREATE TABLE handle(id TEXT); CREATE TABLE chat_handle_join(chat_id, handle_id); CREATE TABLE chat_message_join(chat_id, message_id);"
                  "CREATE TABLE message(is_from_me, date, text, attributedBody, associated_message_type);")
NOW = dt.datetime(2026, 12, 1, 12, 0)


def texted(who, days, text):
    c = con.execute("INSERT INTO chat VALUES (1)").lastrowid
    con.execute("INSERT INTO chat_handle_join VALUES (?, ?)", (c, con.execute("INSERT INTO handle VALUES (?)", (who,)).lastrowid))
    at = int(((NOW - dt.timedelta(days=days)).astimezone(dt.timezone.utc).replace(tzinfo=None) - dt.datetime(2001, 1, 1)).total_seconds() * 1e9)
    con.execute("INSERT INTO chat_message_join VALUES (?, ?)", (c, con.execute("INSERT INTO message VALUES (0,?,?,NULL,0)", (at, text)).lastrowid))


texted("+15550100001", 4, "Are you coming Saturday?")
texted("5550100001", 3, "Did you get this?")                       # the same person, as a text and as an iMessage
texted("+15550100002", 3, "Can you call me?")
con.commit()
con.close()
home, kit = new_kit()
rc, out, err = run(home, "kit-touch", "unanswered", KIT_MESSAGES_DB=str(chat), KIT_CONTACTS=str(tmp / "texts"), KIT_NOW="2026-12-01T12:00")
check(rc == 0 and "Waiting for an answer from you (2):" in out and "a number ending 0001: 4 days (2 conversations read as one: one number, written two ways)" in out
      and "a number ending 0002: 3 days\n" in out and "Saturday" not in out, "texts: one person's two conversations are one, and the line says why", out + err)

# calendar events (1.9.7's rule, from its one home)
T = dt.datetime(2027, 1, 9, 9, 0)
ev = lambda **kw: dict({"id": "", "organizer": "", "e": T + dt.timedelta(hours=1), "calendar": "Work"}, **kw)  # noqa: E731
for what, a, b, want in (("one number", ev(id="x1"), ev(id="x1", e=T + dt.timedelta(hours=2)), "the calendar gives them one number"),
                         ("two organizers", ev(organizer="ana"), ev(organizer="bo"), ""),
                         ("one title, start and end", ev(), ev(), "one title, start and end"),
                         ("on two calendars", ev(), ev(calendar="Home"), "one title, start and end, on two calendars"),
                         ("two ends", ev(), ev(e=T + dt.timedelta(minutes=90)), "one title and start; one ends at 10:00 and the other at 10:30, and the longer is kept")):
    check(kit_same.events(a, b) == want and kit_calread.one_event is kit_same.events, f"events: {what}", kit_same.events(a, b))
# invitations
inv = lambda **kw: dict({"title": "Sync", "start": "2026-12-22T10:00:00", "attendees": ["a", "b", "c"], "organizer": "Ana <ana@example.com>"}, **kw)  # noqa: E731
check(kit_same.series(inv(series="S1")) == (("series", "S1", "sync"), "the calendar says they're one series") and kit_same.series(inv(recurring=True, id="R9|2026-12-22"))[0] == ("series", "R9", "sync")
      and kit_same.series(inv()) == (("title", "sync", "ana@example.com"), "one title, from one sender") and kit_same.series(inv(organizer="Bo <bo@example.com>"))[0] != kit_same.series(inv())[0]
      and kit_purpose.series_of(inv(series="S1")) == ("series", "S1", "sync"), "invitations: the series by the calendar's own word, else the title and who sent it", "")
rows = kit_purpose.rows_of([inv(series="S1"), inv(series="S1", start="2026-12-29T10:00:00"), inv(title="Quick call", organizer="Bo <bo@example.com>")], dt.date(2026, 12, 20))
check([(r["title"], len(r["dates"]), r["joined"]) for r in rows] == [("Sync", 2, "the calendar says they're one series"), ("Quick call", 1, "")], "a row that stands for several dates says why they're one", rows)
home, kit = new_kit()
put(kit / "cal.json", [inv(series="S1"), inv(series="S1", start="2026-12-29T10:00:00"), inv(title="Quick call", organizer="Bo <bo@example.com>")])
rc, out, err = run(home, "kit-meetprep", "purpose", "--json", str(kit / "cal.json"), "--days", "14", today="2026-12-20")
check("Sync (and 1 more date)" in out and "      One row for 2 dates: the calendar says they're one series." in out and out.count("One row for") == 1, "and the screen shows it", out + err)
# bookings
bk = lambda **kw: kit_same.booking(dict({"id": "E3", "on": "2027-01-09", "room": "Fellowship Hall"}, **kw))  # noqa: E731
check(kit_same.why(bk(), bk(room="fellowship  hall")).startswith("one number") and kit_same.why(bk(), bk(room="Chapel")) == "" and kit_same.why(bk(), bk(on="2027-01-10")) == ""
      and kit_same.why(bk(), bk(id="E4")) == "", "bookings: the event's number, the day and the room, all three", (kit_same.why(bk(), bk(room="Chapel")), bk()))
check(kit_same.why(bk(id=""), bk(id="", church="NG")) == "the same time and place", "a booking with no number goes by its day and room", kit_same.why(bk(id=""), bk(id="")))
# short notes of one problem, with a made-up list of things
THINGS = {kit_same.stem(x) for x in "pump valve filter hose tank".split()}
SMALL = set("the a an it and when with from".split())
for a, b, want in (("Pump is noisy", "The pump is noisy", "the same words"), ("Pump leaks when cold", "pump leaking", "both name the pump, and the same trouble (leaks)"),
                   ("Pump leaks", "Valve leaks", ""), ("Pump leaks", "Pump hums", ""), ("Pump", "the pumps", "the same words"), ("Pump", "Pump leaks", ""),
                   ("Rattles on rough ground", "rattling on rough ground lately", "most of their words are the same (ground, rattles and rough)"), ("Rattles", "Squeaks", ""), ("", "Pump", "")):
    check(kit_same.alike(a, b, THINGS, SMALL) == want and bool(kit_same.alike(b, a, THINGS, SMALL)) == bool(want), f"notes: {a!r} and {b!r}, either way round, in the first one's own words",
          kit_same.alike(a, b, THINGS, SMALL))

# ---------- prices behind the closed folder (kit_amounts) ----------
print("what a renewal costs, and what a store owes you, kept in money/")
import kit_amounts  # noqa: E402
import kit_closed  # noqa: E402

home, kit = new_kit()
amounts = kit / "money" / "amounts.json"
held = lambda: json.loads(amounts.read_text(encoding="utf-8"))  # noqa: E731
rc, out, err = run(home, "kit-expiry", "add", "Trade licence", "--date", "2027-03-01", "--every", "1y", "--cost", "250", "--kind", "license")
check(rc == 0 and "cost" not in (kit / "expiry.json").read_text() and "250" not in (kit / "expiry.json").read_text() and held()["expiry.json"]["items"] == {"Trade licence": {"cost": 250.0}},
      "a renewal's cost is kept in money/amounts.json, and the list keeps the name and the date", (out + err, (kit / "expiry.json").read_text()))
check("01-Mar Trade licence, $250" in run(home, "kit-expiry", "year")[1], "the year of renewals still adds it up")
rc, out, err = run(home, "kit-expiry", "cost", "Trade", "275.50")
check(out.strip() == "Trade licence: $275.50 each time" and held()["expiry.json"]["items"]["Trade licence"]["cost"] == 275.5 and "275" not in (kit / "expiry.json").read_text(), "a changed cost changes there", out + err)
check(all(kit_closed.why(amounts, r, kit=kit) for r in ("text", "chat")) and not kit_closed.why(kit / "expiry.json", "text", kit=kit), "the file is closed to a texted question and to a chat, as the rest of money/ is")
if os.name != "nt":
    check(oct((kit / "money").stat().st_mode & 0o777) == "0o700" and oct(amounts.stat().st_mode & 0o777) == "0o600", "the folder and the file are yours alone", oct(amounts.stat().st_mode & 0o777))
run(home, "kit-expiry", "add", "Passport", "--date", "2031-05-12", "--kind", "document")
check(held()["expiry.json"]["items"] == {"Trade licence": {"cost": 275.5}}, "a renewal with no cost has no line there")
rc, out, err = run(home, "kit-expiry", "remove", "Trade licence")
check(rc == 0 and "expiry.json" not in held(), "a renewal taken off the list takes its cost with it", held())
# what a store owes you
rc, out, err = run(home, "kit-lent", "returns", "add", "Boots", "--to", "Outdoor Co", "--by", "2026-12-10", "--refund", "40")
check(rc == 0 and "refund" not in json.loads((kit / "lent.json").read_text())["returns"][0] and held()["lent.json"]["returns"] == {"1": {"refund": 40.0}}, "a return's refund is kept there too", out + err)
check("$40.00 to come" in run(home, "kit-lent", "returns", "sent", "1", "--receipt", "inbox")[1], "and the return still says what's to come")
rc, out, err = run(home, "kit-lent", "returns", "refunded", "1", "--got", "35")
check("refunded, $35.00" in out and "$5.00 less than you expected." in out and held()["lent.json"]["returns"]["1"] == {"refund": 40.0, "got": 35.0}, "what came is kept beside what was expected, and the shortfall is still said", out + err)
rc, out, err = run(home, "kit-lent", "owed", "add", "Gym membership", "--from", "Gym Co", "--promised", "2026-12-20", "--amount", "86")
row = json.loads((kit / "lent.json").read_text())["owed"][0]
check(rc == 0 and "amount" not in row and "got" not in row and "$86" in out and held()["lent.json"]["owed"] == {str(row["id"]): {"amount": 86.0}}, "an amount you're waiting on: the list keeps who and when, the folder keeps how much", (out + err, row))
rc, out, err = run(home, "kit-lent", "owed", "came", str(row["id"]), "--got", "80")
check("$6.00 less than they said" in out and held()["lent.json"]["owed"][str(row["id"])] == {"amount": 86.0, "got": 80.0}, "and what came short is still worked out", out + err)
both = (kit / "lent.json").read_text() + (kit / "expiry.json").read_text()
check(not any(n in both for n in ("40", "35", "86", "80", "275")), "neither list holds a figure a chat could read", both)
run(home, "kit-lent", "returns", "add", "Lamp", "--to", "Home Store", "--by", "2026-12-12", "--refund", "61")
lamp = str(json.loads((kit / "lent.json").read_text())["returns"][-1]["id"])
check(held()["lent.json"]["returns"][lamp] == {"refund": 61.0}, "a second return has its own line")
rc, out, err = run(home, "kit-lent", "returns", "drop", lamp)
check(rc == 0 and lamp not in held()["lent.json"]["returns"] and "1" in held()["lent.json"]["returns"] and "owed" in held()["lent.json"], "a return dropped takes its figures with it, and leaves the others'", (out + err, held()))

print("lists from before 1.9.8: the amounts wait for your yes (1.9.9), and move once you've said it")
OLD_EXPIRY = {"warn_days": 30, "items": [{"name": "Domain", "kind": "renewal", "expires": "2027-03-01", "cost": 18.5}, {"name": "Licence", "kind": "license", "expires": "2027-06-01", "cost": 250},
                                         {"name": "Passport", "kind": "document", "expires": "2031-05-12"}]}
OLD_LENT = {"things": [], "returns": [{"id": 1, "thing": "Boots", "to": "Outdoor Co", "by": "2026-12-03", "with": [], "refund": 40.0, "on": "2026-11-28", "packed": "", "sent": "", "receipt": "", "refunded": "", "got": None}],
            "owed": [{"id": 2, "what": "Gym", "from": "Gym Co", "kind": "refund", "promised": "2026-12-20", "amount": 86.0, "statement": "", "on": "2026-11-30", "came": "", "got": None}], "last_id": 2}
home, kit = new_kit()
amounts = kit / "money" / "amounts.json"
put(kit / "expiry.json", OLD_EXPIRY)
put(kit / "lent.json", OLD_LENT)
rc, out, err = run(home, "kit-expiry", "year")
check(rc == 0 and err.count("What 2 renewals cost is still kept in expiry.json") == 1 and "Nothing was moved" in err and "01-Mar Domain, $18" in out and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY
      and not amounts.exists(), "run by you, kit-expiry shows the move and leaves the list as it is (1.9.8 moved it there and then)", err + out)
rc, out, err = run(home, "kit-expiry", "year")
check(rc == 0 and err == "" and "01-Mar Domain, $18" in out, "the second run that day says nothing more", err)
rc, out, err = run(home, "kit-expiry", "move", "--yes")
check(rc == 0 and "Kit moved what 2 renewals cost to money/amounts.json" in out and "cost" not in (kit / "expiry.json").read_text() and held()["expiry.json"]["items"] == {"Domain": {"cost": 18.5}, "Licence": {"cost": 250}},
      "your yes moves them: the list has no costs left, and none was lost", out + err + (kit / "expiry.json").read_text())
check(json.loads((kit / "money/expiry.json.before-move").read_text()) == OLD_EXPIRY and "cost" not in (kit / "expiry.json.prev").read_text(),
      "the list as it was is kept behind the closed folder, and the copy beside the list has no costs (1.9.10: it had them all)")
rc, out, err = run(home, "kit-expiry", "year")
check(rc == 0 and err == "" and "01-Mar Domain, $18" in out and not (kit / ".install/state/amounts-moved.json").exists(), "and nothing more is said", err)
rc, out, err = run(home, "kit-lent", "returns")
check(rc == 0 and err.count("2 amounts you're owed or were refunded are still kept in lent.json") == 1 and json.loads((kit / "lent.json").read_text()) == OLD_LENT and "lent.json" not in held(), "kit-lent shows its own, and waits too", err + out)
rc, out, err = run(home, "kit-lent", "move", "--yes")
check(rc == 0 and "Kit moved 2 amounts you're owed or were refunded" in out and held()["lent.json"] == {"returns": {"1": {"refund": 40.0}}, "owed": {"2": {"amount": 86.0}}}
      and not any(k in r for r in json.loads((kit / "lent.json").read_text())["returns"] + json.loads((kit / "lent.json").read_text())["owed"] for k in ("refund", "got", "amount")),
      "and moves the refunds and what you're owed on your yes", err + out)
check("kept in lent.json" not in "".join(run(home, "kit-lent", "owed")[1:]) and "$86" in run(home, "kit-lent", "owed")[1], "after which it says nothing, and shows the amounts as before")
# a scheduled run leaves the list where it is: the brief says it waits, once a week
home, kit = new_kit()
amounts = kit / "money" / "amounts.json"
put(kit / "expiry.json", OLD_EXPIRY)
put(kit / "lent.json", OLD_LENT)
rc, out, err = run(home, "kit-expiry", "brief", KIT_SCHEDULED="1")
check(rc == 0 and err == "" and out.count("What 2 renewals cost is still kept in expiry.json") == 1 and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY and not amounts.exists(),
      "a scheduled run moves nothing, and the brief's renewals say what waits", out + err)
check("still kept" not in "".join(run(home, "kit-expiry", "brief", KIT_SCHEDULED="1")[1:]), "the next brief doesn't")
check("still kept" in run(home, "kit-expiry", "brief", today="2026-12-08", KIT_SCHEDULED="1")[1], "a week on it says so again, while it still waits")
rc, out, err = run(home, "kit-lent", "list", KIT_SCHEDULED="1")
check(rc == 0 and "kept in lent.json" not in out + err and json.loads((kit / "lent.json").read_text()) == OLD_LENT, "a scheduled run that isn't a brief says nothing, and moves nothing", out + err)
rc, out, err = run(home, "kit-lent", "brief", KIT_SCHEDULED="1")
check(out.startswith("Lent and borrowed (personal)\n") and out.count("- 2 amounts you're owed or were refunded are still kept in lent.json") == 1 and json.loads((kit / "lent.json").read_text()) == OLD_LENT, "the brief's lent section says it", out + err)
rc, out, err = run(home, "kit-expiry", "move", "--yes", KIT_SCHEDULED="1")
check(rc == 1 and "a scheduled run doesn't move a record" in err and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY, "a scheduled run can't say yes for you", out + err)
# what 1.9.8 moved in a scheduled run and never got to say is still said, once
home, kit = new_kit()
run(home, "kit-lent", "returns", "add", "Boots", "--to", "Outdoor Co", "--by", "2026-12-10", "--refund", "40")
put(kit / ".install/state/amounts-moved.json", {"lent.json": 2})
rc, out, err = run(home, "kit-lent", "returns")
check(rc == 0 and err.count("Kit moved 2 amounts you're owed or were refunded") == 1 and "(Said once.)" in err and kit_amounts.waiting(kit) == {}, "a move 1.9.8 made while you were away is still told once", err)
check("moved" not in run(home, "kit-lent", "returns")[2], "and only once")
check(not any(c.isdigit() for c in kit_amounts.said(2, 1).replace("2 renewals", "").replace("1 amount", "")) and "$" not in kit_amounts.said(2, 1)
      and "$" not in kit_amounts.shows("expiry.json", 2, "kit-expiry") + kit_amounts.shows("lent.json", 1, "kit-lent"), "the sentences count the amounts and never state one")

print("when the amounts can't be read, nothing is saved over")
home, kit = new_kit()
amounts = kit / "money" / "amounts.json"
run(home, "kit-expiry", "add", "Domain", "--date", "2027-03-01", "--cost", "18.50")
before = (kit / "expiry.json").read_bytes()
amounts.write_text("{ not json", encoding="utf-8")
rc, out, err = run(home, "kit-expiry", "add", "Licence", "--date", "2027-06-01", "--cost", "250")
check(rc != 0 and "amounts.json" in err and (kit / "expiry.json").read_bytes() == before and amounts.read_text(encoding="utf-8") == "{ not json", "a damaged amounts file stops the change, with both files as they were", (rc, err))
# the amounts are saved first: a stop between the two saves loses nothing
home, kit = new_kit()
put(kit / "expiry.json", OLD_EXPIRY)
os.environ["KIT_DIR"] = str(kit)
try:
    kept_as_is = kit_amounts.part(kit, "expiry.json", json.loads((kit / "expiry.json").read_text()))
    check(kept_as_is == OLD_EXPIRY and not (kit / "money/amounts.json").exists(), "until you've said yes, part() takes nothing out of a row that keeps its own amount (1.9.9)", kept_as_is)
    kit_amounts._NOW.add("expiry.json")                   # as settle() does, on your yes
    stripped = kit_amounts.part(kit, "expiry.json", json.loads((kit / "expiry.json").read_text()))
    kit_amounts._NOW.discard("expiry.json")
    check(kit_amounts.carried("expiry.json", stripped) == 0 and kit_amounts.carried("expiry.json", OLD_EXPIRY) == 2 and json.loads((kit / "money/amounts.json").read_text())["expiry.json"]["items"]["Domain"] == {"cost": 18.5}
          and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY, "part() keeps the amounts before the list is written again", stripped)
    joined = kit_amounts.join(kit, "expiry.json", json.loads(json.dumps(stripped)))
    check([i.get("cost") for i in joined["items"]] == [18.5, 250, None] and "cost" not in joined["items"][2], "join() puts each back in its own row, and adds nothing to a row with none", joined)
    lent = kit_amounts.join(kit, "lent.json", {"returns": [{"id": 7, "thing": "Lamp"}], "owed": [{"id": 8, "what": "Deposit"}], "things": [{"id": 9}]})
    check(lent["returns"][0]["refund"] is None and lent["returns"][0]["got"] is None and lent["owed"][0]["amount"] is None and "refund" not in lent["things"][0], "a return or an amount with no figure reads as none, as it always has", lent)
    kit_ledger = sys.modules["kit_ledger"]
    kit_ledger.release()
finally:
    os.environ["KIT_DIR"] = str(tmp / "none")
rc, out, err = run(home, "kit-expiry", "year")
check(rc == 0 and "01-Mar Domain, $18" in out and "still kept in expiry.json" in err and json.loads((kit / "expiry.json").read_text()) == OLD_EXPIRY,
      "a stop between the two saves loses nothing: the list still has its costs, and the move still waits", out + err)
rc, out, err = run(home, "kit-expiry", "move", "--yes")
check(rc == 0 and "cost" not in (kit / "expiry.json").read_text() and "01-Mar Domain, $18" in run(home, "kit-expiry", "year")[1], "and your yes finishes it", out + err)

# ---------- what to carry, in the evening wrap ----------
print("what to carry tomorrow, in the evening wrap")
home, kit = new_kit(queue="# Queue\n\n## Pat\n\n- [ ] **Send the notes**: due 02-Dec-2026 (added 01-Dec-2026)\n\n## Kit\n\n## Waiting on others\n\n")
conf = kit / ".install/shared/morning/config"
conf.write_text('OWNER_NAME="Pat"\n')
cal = put(kit / "cal.json", [{"title": "Board meeting", "start": "2026-12-02T18:30:00", "end": "2026-12-02T20:00:00", "location": "Hall"}])
run(home, "kit-errands", "bring", "add", "Badge", "--for", "Clinic visit")
rc, out, err = run(home, "kit-wrap", "--calendar-json", str(cal))
check(rc == 0 and "To carry" not in out, "an evening with nothing to take tomorrow has no such section (a rule for an appointment that isn't on tomorrow's calendar adds nothing)", out[-600:] + err)
run(home, "kit-errands", "bring", "add", "Projector; HDMI cable", "--for", "Board meeting", "--on", "2026-12-02")
run(home, "kit-errands", "bring", "add", "The borrowed ladder", "--for", "Board meeting", "--on", "2026-12-02", "--home")
rc, out, err = run(home, "kit-wrap", "--calendar-json", str(cal))
want = "## To carry tomorrow, Wed 02-Dec\n\n- Projector; HDMI cable; The borrowed ladder: 18:30 Board meeting\n- To come home with:\n  - The borrowed ladder\n"
check(rc == 0 and want in out and out.index("## To carry tomorrow") < out.index("## Start here") and out.index("## Tomorrow, Wed 02-Dec") < out.index("## To carry tomorrow"),
      "tomorrow's things to take are in the wrap, after tomorrow's meetings and before where to start", out[-900:] + err)
rc, out, err = run(home, "kit-wrap", "--calendar-json", str(cal), "--write")
texts = {n: (kit / "briefs" / n).read_text(encoding="utf-8") for n in ("eod-text.txt", "eod-text-personal.txt", "eod-text-work.txt")}
check(rc == 0 and "\nTo carry tomorrow: 1\n" in texts["eod-text.txt"] and "\nTo carry tomorrow: 1\n" in texts["eod-text-personal.txt"] and "carry" not in texts["eod-text-work.txt"].lower()
      and not any(w in t for t in texts.values() for w in ("Projector", "HDMI", "ladder", "Board")), "the short texts get the count, never the things, and the work text gets neither", texts)
check(want in (kit / "briefs/eod-2026-12-01.md").read_text(encoding="utf-8"), "and the written wrap has the section")
conf.write_text('OWNER_NAME="Pat"\nWRAP_CARRY="off"\n')
rc, out, err = run(home, "kit-wrap", "--calendar-json", str(cal), "--write")
check(rc == 0 and "To carry" not in (kit / "briefs/eod-2026-12-01.md").read_text(encoding="utf-8") and "carry" not in (kit / "briefs/eod-text.txt").read_text(encoding="utf-8").lower(), 'WRAP_CARRY="off" leaves it out of the wrap and the texts')
conf.write_text('OWNER_NAME="Pat"\n')
run(home, "kit-lent", "in", "Drill", "--from", "Sam Lee", "--back", "2026-12-02")
rc, out, err = run(home, "kit-wrap", "--no-calendar", "--write")
want = ("## To carry tomorrow, Wed 02-Dec\n\n- Projector; HDMI cable: Board meeting\n- The borrowed ladder: Board meeting\n- On loan, going back:\n  - Drill: back to Sam Lee (due 02-Dec-2026)\n"
        "- To come home with:\n  - The borrowed ladder\n")
wrap = (kit / "briefs/eod-2026-12-01.md").read_text(encoding="utf-8")
check(rc == 0 and want in wrap and "\nTo carry tomorrow: 3\n" in (kit / "briefs/eod-text.txt").read_text(encoding="utf-8"),
      "with no calendar, the lists alone say what's dated for tomorrow and what goes back; each group is a line with its things under it, and what comes home isn't counted", wrap[-800:] + err)
check("WRAP_CARRY" in (SHARED / "morning/config.example").read_text(encoding="utf-8") and "WRAP_CARRY" in json.loads((SHARED / "schema/config.schema.json").read_text(encoding="utf-8"))["properties"],
      "the setting is in the example config and the settings' schema")

# ---------- a machine's note can't hold a key ----------
print("a machine's own note refuses what's shaped like a key or a password")
home, kit = new_kit()
rc, out, err = run(home, "kit-homelab", "add", "box1", "--role", "inference", "--note", "its login is in the password manager")
check(rc == 0 and "Note: its login is in the password manager" in run(home, "kit-homelab", "list")[1], "a note that says where the login is kept is fine", out + err)
lab = (kit / "homelab/lab.json").read_bytes()
fake = "sk-" + "a1B2" * 12                                       # shaped like a key, made here, never a real one
for field, value, what in (("--note", "pass" + "word: hunter2", "a password in the note"), ("--note", fake, "a key in the note"), ("--role", "token " + fake, "a key in the role"),
                           ("--os", "Ubuntu, root pass" + "word=hunter2", "a password in the system's line"), ("--cpu", fake, "a key where the processor goes")):
    rc, out, err = run(home, "kit-homelab", "set", "box1", field, value)
    check(rc == 2 and "looks like a key or a password" in err and "hunter2" not in err and fake not in err and (kit / "homelab/lab.json").read_bytes() == lab, f"{what} is refused, and the lab is as it was", (rc, err))
rc, out, err = run(home, "kit-homelab", "add", "box2", "--note", fake)
check(rc == 2 and b"box2" not in (kit / "homelab/lab.json").read_bytes(), "a new machine with a key in its note isn't added", (rc, err))
rc, out, err = run(home, "kit-homelab", "set", "box1", "--note", "serves the big model; key rotation is monthly")
check(rc == 0 and "key rotation is monthly" in run(home, "kit-homelab", "list")[1], "the word key alone isn't a key", out + err)

# ---------- a count given by position ----------
print("re.split and re.sub take their count by name")
bad = []
for f in sorted(list(SHARED.rglob("*.py")) + [x for x in BIN.iterdir() if x.is_file() and not x.suffix]):
    try:
        tree = ast.parse(f.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        continue
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "re":
            if len(node.args) > {"split": 2, "sub": 3, "subn": 3}.get(node.func.attr, 99):
                bad.append(f"{f.relative_to(REPO)}:{node.lineno}")
check(not bad, "no call gives maxsplit or count by position (Python 3.13 warns; a later one will refuse)", bad)
if (REPO / ".github/scripts/checks.py").exists():                    # the repository's own checks aren't part of an install, where the self-test runs this file too
    check("5g" in (REPO / ".github/scripts/checks.py").read_text(encoding="utf-8"), "and the checks hold new code to it")
home, kit = new_kit()
rc, out, err = run(home, "kit-publish", "--help", PYTHONWARNINGS="error::DeprecationWarning")
check(rc == 0 and "DeprecationWarning" not in err, "kit-publish starts clean with deprecations made errors", err[-300:])


done("1.9.8 tests")
