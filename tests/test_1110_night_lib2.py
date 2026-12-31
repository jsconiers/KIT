#!/usr/bin/env python3
"""The 1.10 review of the shared modules (night-lib2): a case for each fault that held up. Invented data in throwaway Kits; the calendar and
Outlook are fakes; no network, and nothing is sent.

Run: python3 tests/test_1110_night_lib2.py"""
import datetime as dt
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import types
from contextlib import redirect_stderr, redirect_stdout

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "shared/morning"), str(REPO / "shared/ppmx"), str(REPO / "tests")]
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-")).resolve()
os.environ.pop("XPC_SERVICE_NAME", None)
os.environ.update(KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", KIT_DIR=str(TMP / "here/kit"), PYTHONDONTWRITEBYTECODE="1")
D, T = dt.date, dt.datetime


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


def kit(name, config=""):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\nOWNER_EMAIL="alex@example.com"\n' + config)
    return k


def env(k):
    e = {x: v for x, v in os.environ.items() if not x.startswith("KIT_") and x != "XPC_SERVICE_NAME"}
    e.update(KIT_DIR=str(k), HOME=str(k.parent), USERPROFILE=str(k.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(REPO / "shared"))
    return e


def run(k, name, *a, stdin=""):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=env(k), timeout=120, input=stdin, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def py(k, code):
    """CODE in a Python of its own, with Kit's shared modules and KIT_DIR; what it printed last, as JSON."""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env(k), timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8")
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"failed": r.stdout + r.stderr}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def quiet(fn, *a, **kw):
    """(what FN returned, or the SystemExit or error it raised, what it printed)."""
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        try:
            got = fn(*a, **kw)
        except (Exception, SystemExit) as e:  # noqa: BLE001 - the error is what's looked at
            got = e
    return got, out.getvalue()


# ---------------------------------------------------------------- dates and repeats
print("dates and repeats")
import kit_day  # noqa: E402
import kit_day_more  # noqa: E402
import kit_recur  # noqa: E402
ok(kit_day.within("due 14-jan-2027, or 15-FEB-2027") == D(2027, 1, 14) and kit_day.within("99-xyz-2027") is None, "a written date is read in small letters or capitals too")
ok(len(kit_day_more._next("FREQ=WEEKLY;INTERVAL=1;BYDAY=TU", D(2026, 12, 30), 40)) == 40, "forty of a weekly meeting are forty, not fifteen")
year = lambda r: kit_recur.dates(kit_recur.parse(r), D(2026, 1, 5), D(2026, 12, 31))  # noqa: E731
ok([year("FREQ=MONTHLY;" + bad) for bad in ("BYDAY=MO,XX", "BYMONTHDAY=5,x", "BYMONTH=13", "BYDAY=1MO,TU;BYSETPOS=a")] == [None] * 4, "a repeat with a part written wrong is one Kit can't read, not other dates")
ok(len(year("FREQ=MONTHLY;BYDAY=1MO,") or []) == 12 and len(year("FREQ=MONTHLY;BYMONTHDAY=-1") or []) == 12 and len(year("FREQ=WEEKLY;BYDAY= MO, WE;BYMONTH=1") or []) == 8, "one with a stray comma or space still reads")

# ---------------------------------------------------------------- files that can't be read
print("files that can't be read")
import kit_read  # noqa: E402
import kit_schema  # noqa: E402
k = kit("read")
p = put(k / ".install/state/x.json", "[1, 2]")
put(p.parent / ".gitignore", "*.tmp")
kept = kit_read.keep(p, k)
ok(kept and kept.read_text(encoding="utf-8") == "[1, 2]", "a list where a record belongs is kept beside the new one")
ok((p.parent / ".gitignore").read_text(encoding="utf-8").split() == ["*.tmp", "*.unreadable"], "the line that keeps the copy out of history is a line of its own")
ok(kit_read.keep(put(k / ".install/state/y.json", "{}"), k) is None, "a sound record isn't copied")
name = sorted(kit_schema.setup_schema(k)[0]["$defs"])[0]
(k / "memory/context").mkdir(parents=True)
ok(kit_schema.check_setup(k) == [], "setup files that aren't there are no problem")
(k / "memory/context" / name).write_bytes(b"- **Name:** \xff\xfe\n")
ok([x for x in kit_schema.check_setup(k) if name in str(x) and "can't be read" in str(x)], "a setup file that isn't text is a problem", kit_schema.check_setup(k))
ok(kit_schema.exclusions_problem("mail", k) is None, "no exclusions file is no exclusions")
try:
    (k / ".install/mail").mkdir(parents=True)
    os.symlink(str(k / "gone.json"), str(k / ".install/mail/config.json"))
    ok("can't be read" in str(kit_schema.exclusions_problem("mail", k)), "an exclusions file that's a link to nothing stops the command")
except (OSError, NotImplementedError):
    print("skip a link to nothing: this computer doesn't make links")

import kit_doctext  # noqa: E402
real = kit_doctext.subprocess.run, kit_doctext.shutil.which
kit_doctext.shutil.which = lambda x: x
said = {}
kit_doctext.subprocess.run = lambda *a, **kw: types.SimpleNamespace(**said)
said.update(returncode=1, stdout="", stderr="Command Line Error: Incorrect password")
got = [quiet(kit_doctext.blocks, TMP / "a.pdf")[0]]
said.update(returncode=1, stderr="Syntax Error: Couldn't read xref table")
got.append(quiet(kit_doctext.blocks, TMP / "a.pdf")[0])
said.update(returncode=0, stdout="Words here", stderr="")
got.append(quiet(kit_doctext.blocks, TMP / "a.pdf")[0])
kit_doctext.subprocess.run, kit_doctext.shutil.which = real
ok(isinstance(got[0], kit_doctext.Unreadable) and "password" in str(got[0]) and isinstance(got[1], kit_doctext.Unreadable) and got[2][0].text == "Words here", "a locked or damaged PDF is said to be one, not read as empty", got)

import kit_spid  # noqa: E402
was = {"os": {"ino": 1, "dev": 1}, "sync": {}, "file": {"doc_id": "DOC-1"}, "whole": True}
now = {"os": {"ino": 2, "dev": 1}, "sync": {}, "file": {}, "whole": False}
ok(kit_spid.compare(was, now)["verdict"] == "unknown" and kit_spid.compare(was, dict(now, whole=True))["verdict"] == "different", "a file caught half saved isn't called a different document")
ok(kit_spid.identity(put(TMP / "half.docx", "PK")).get("whole") is False, "a half-written file is known for one")

import monitor_library  # noqa: E402
gone = TMP / "shut"
r = quiet(monitor_library.listing, str(gone), None)[0]
ok(isinstance(r, monitor_library.CantOpen), "a published folder that can't be opened is said, not taken for an empty one", r)
k = kit("lib")
put(k / "memory/context/library.md", f"- **Library root:** `{(TMP / 'lib').as_posix()}`\n\n## Published libraries\n\n- **GDS:** `{(TMP / 'lib/pub').as_posix()}`, index `published/gds-index.md`\n")
(TMP / "lib/pub").mkdir(parents=True)
real = monitor_library.os.scandir


def shut(d):
    if str(d).endswith("pub"):
        raise PermissionError(1, "Operation not permitted")
    return real(d)


monitor_library.os.scandir = shut
got, out = quiet(monitor_library.problems, str(k), None)
monitor_library.os.scandir = real
ok(got is None and "can't open" in out, "an open library alert isn't cleared by a folder Kit isn't let into", (got, out))

# ---------------------------------------------------------------- the to-do list and the CMDB in an outage
print("what an outage was read from")
k = kit("outage")
(k / "QUEUE.md").mkdir()
r = run(k, "kit-recovery", "outage", "Payments")
ok("to-do list couldn't be read" in r[1] and "your to-do list and" not in r[1], "a to-do list that can't be read is said, not taken for an empty one", r)
k = kit("cmdb", f'CMDB_LINKS="{(TMP / "links").as_posix()}"\n')
(TMP / "links").mkdir()
r = run(k, "kit-recovery", "outage", "Payments")
ok("no .csv in" in r[2] and "Traceback" not in r[2], "a links folder with no export in it says so", r)
put(TMP / "links/export.csv", "Colour,Size\nred,3\n")
r = run(k, "kit-recovery", "outage", "Payments")
ok("nothing from the CMDB's export.csv" in r[1], "an export Kit can't read links in is named", r)

# ---------------------------------------------------------------- privacy, and what other programs say
print("privacy, and what other programs say")
import kit_settings  # noqa: E402
ok(kit_settings.holds_secret({"a": {"b": [{"token": "zq"}]}}) and not kit_settings.holds_secret({"a": {"token_env": "X", "token": "", "secret": False}}), "a credential's key is found at any depth, and a name of one isn't one")
k = kit("mask")
put(k / "memory/context/guard.json", {"servers": {"wiki": {"site": "x", "password": "hunter2"}}, "plain": {"deep": {"size": 3}}})
rows = {s["name"]: s for s in kit_settings.json_settings(k)}
ok(rows["guard.json: servers.wiki"]["secret"] and not rows["guard.json: plain.deep"]["secret"], "a password two levels down is masked, and a size isn't", rows)
import codes  # noqa: E402
t = codes.load(str(put(TMP / "codes.json", {"overallstatus": {"0": "Green"}, "New": {"1": "One"}})))
ok(codes.table_for(t, "OverallStatus")[0] == "Green" and codes.table_for(t, "OverallStatus")[2] == "Critical" and codes.table_for(t, "new") == {1: "One"}, "a field in the codes file is matched in any case")
import kit_mcp_client  # noqa: E402
c = kit_mcp_client.__dict__[next(n for n, v in vars(kit_mcp_client).items() if isinstance(v, type) and hasattr(v, "request"))]
c = c.__new__(c)
import threading  # noqa: E402
c.name, c.timeout, c._cv, c._lines, c._send, c._next_id = "x", 5, threading.Condition(), ["7", "[1]", '{"id": 1, "result": "yes"}'], lambda m: None, lambda: 1
ok(quiet(c.request, "tools/list")[0] == "yes", "a server's stray number or list is passed over")

# ---------------------------------------------------------------- restoring settings
print("restoring settings")
import kit_config  # noqa: E402
k = kit("restore")
real = kit_config.plan_restore, kit_config.snapshot, kit_config.kit_save.text
a, b = put(k / "a.txt", "old"), put(k / "b.txt", "old")
kit_config.plan_restore = lambda *x: {"changes": [("a.txt", a, "old", "new"), ("b.txt", b, "old", "new")], "permissions": None, "diff": "", "unplaced": []}
kit_config.snapshot = lambda *x, **kw: {"id": "S9"}


def full(path, *x, **kw):
    if path == b:
        raise OSError(28, "No space left on device")
    return real[2](path, *x, **kw)


kit_config.kit_save.text = full
got = quiet(kit_config.restore, k, "S1", commit=False)[0]
kit_config.plan_restore, kit_config.snapshot, kit_config.kit_save.text = real
ok(isinstance(got, kit_config.Error) and all(x in str(got) for x in ("b.txt", "a.txt", "kit-config restore S9")), "a restore that stops part way says what was written and how to go back", got)

# ---------------------------------------------------------------- the author's desk
print("the author's desk")
k = kit("author")
for title in ("The Long Road", "Second Light"):
    run(k, "kit-author", "add", title)
got = py(k, """import json, pathlib
from kit_author_base import *
import kit_author_base as base, kit_author_stock as s, kit_author_freeze as fz, kit_author_pace as pc, kit_author_dashboard as dash, kit_author_after as aft, io, contextlib
out = {}
def call(fn, *a):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        try: r = fn(*a)
        except base.Fail as e: r = "Fail: " + str(e)
    return [r, b.getvalue()]
books = {"books": [{"title": "The Long Road"}, {"title": "Second Light"}]}
for m in (s, fz, pc): m.books = lambda: books
s._left = lambda d, t: {"left": 50}
led = {"tables": [{"name": "Fair", "date": "2026-12-29", "bring": [["The Long Road", 5, 15.0]], "pay": "", "sold": [], "follow": []}], "orders": [], "moves": []}
moved = []
s.sales, s.save_sales, s._move = lambda: led, lambda d: None, lambda d, t, k, n, **kw: moved.append([t, n, kw.get("got")])
out["free"] = call(s.cmd_table, ["Fair", "--sold", "The Long Road=2; Second Light=1"]) + [list(moved)]
out["priced"] = call(s.cmd_table, ["Fair", "--sold", "The Long Road=2; Second Light=1@10"]) + [list(moved)]
o = {"id": "O1", "book": "The Long Road", "to": "Sam", "n": 1, "price": 18.0, "shipping": 0.0, "address": "", "message": "", "state": "shipped", "paid": "2026-12-01", "day": "2026-12-01", "shipped": "2026-12-02"}
led["orders"] = [o, dict(o, id="O2", state="cancelled", shipped="")]
out["cancel"] = call(s.cmd_order, ["O1", "cancel"]) + [o["state"]]
out["ship"] = call(s.cmd_order, ["O2", "shipped"])
out["spark"] = dash.spark([-50, 100])
dash.checklist = lambda b: [(0, 0, "b", dt.date(2026, 12, 20), False), (0, 0, "a", dt.date(2026, 12, 1), False)]
out["late"] = [x[1] for x in dash.milestones({})[3]]
out["ways"] = [sorted(aft.ways("Don't cut a word, I loved it")), sorted(aft.ways("Cut this, it drags"))]
root = pathlib.Path(os.environ["KIT_DIR"]) / "fz"; root.mkdir(parents=True)
fz.freeze_dir = lambda b: root
fz.freezes = lambda b: [(root / "x.json", {"milestone": "Edited", "date": "2026-12-01", "paragraphs": [], "file": "m.md"})]
fz.labelled = lambda f: [("One", 1, "Some words here.")]
call(fz.cmd_freeze, ["The Long Road", "changes", "--write"])
f = next(root.glob("changes-*.md")); f.write_text(f.read_text(encoding="utf-8").replace("[ ]", "[x]"), encoding="utf-8")
call(fz.cmd_freeze, ["The Long Road", "changes", "--write"]); call(fz.cmd_freeze, ["The Long Road", "changes", "--write"])
out["freeze"] = [sorted(p.name for p in root.glob("changes-*.md")), "[x]" in f.read_text(encoding="utf-8")]
goals = {"goals": {"The Long Road": {"target": 5}, "Second Light": {"target": 6}}}
kept = []
pc.pace_data, pc.keep_pace = lambda change=False: goals, lambda d: kept.append(1)
def report(t, g, w=None):
    if g["target"] == 5: raise base.Fail("the manuscript isn't there")
    return {"t": t}
pc.pace_report, pc.pace_text = report, lambda r: "on track"
out["pace"] = call(pc.cmd_pace, []) + [len(kept)]
out["one"] = call(pc.cmd_pace, ["The Long Road"])
print(json.dumps(out, default=str))""")
ok("Nothing was noted" in str(got.get("free", [""])[0]) and got["free"][2] == [], "a book sold with no price isn't put down as sold for nothing", got.get("free", got))
ok(got.get("priced", [0, 0, []])[2] == [["The Long Road", 2, 30.0], ["Second Light", 1, 10.0]], "one with a price is noted", got.get("priced"))
ok("can't be cancelled" in str(got.get("cancel")) and got["cancel"][2] == "shipped" and "is cancelled" in str(got.get("ship")), "an order that's shipped can't be cancelled, nor a cancelled one shipped", (got.get("cancel"), got.get("ship")))
ok(got.get("spark", "")[:1] != got.get("spark", "x")[-1:] and got.get("late") == ["a", "b"], "a month below zero is the lowest bar, and the first thing late is first", (got.get("spark"), got.get("late")))
ok(got.get("ways") == [["loved it"], ["less of it"]], "a reader who says don't cut it still loved it", got.get("ways"))
ok(len(got.get("freeze", [[]])[0]) == 2 and got["freeze"][1], "a second list of changes the same day doesn't write over the ticked one", got.get("freeze"))
ok("Second Light: on track" in got.get("pace", ["", ""])[1] and "isn't there" in got["pace"][1] and got["pace"][2] == 1 and "Fail" in str(got["one"][0]), "one manuscript that can't be read doesn't stop the others", got.get("pace"))
bible = {"entries": [{"name": "Mira", "kind": "person", "aliases": [], "facts": {}, "ages": {"book": 40}}], "files": []}
f = put(TMP / "book.md", "# One\n\nMira, 31 years old, walked home. Mira was 31 years old.\n")
got = py(k, f"import json, io, contextlib, kit_author_bible as b\no = io.StringIO()\nwith contextlib.redirect_stdout(o):\n    b.bible_check('s', {bible!r}, [{str(f)!r}])\nprint(json.dumps(o.getvalue()))")
ok(isinstance(got, str) and "the text says 31; the bible says 40" in got, "an age that disagrees with the bible is said, without a crash", got)
r = run(k, "kit-author", "sample", put(TMP / "sample.md", "# Chapter One\n\nHere is a start. Figure 7 shows the rest.\n"))
ok("figure 7" in r[1].lower(), "a sentence that begins with a missing figure is caught too", r)

# ---------------------------------------------------------------- work, money, and people
print("work, money, and people")
import kit_moneymore  # noqa: E402
k = kit("money")
ex = types.SimpleNamespace(KIT=k)
os.environ["KIT_DIR"] = str(k)
quiet(kit_moneymore.cmd_benefits, ex, ["add", "Eye exam", "--last", "2027-06-30"])
quiet(kit_moneymore.cmd_benefits, ex, ["used", "Eye exam", "--amount", "40"])
got = quiet(kit_moneymore.cmd_benefits, ex, [])
ok("$40 used so far" in got[1], "part of a benefit with no worth noted leaves it open", got)
d = json.loads((k / "money/benefits.json").read_text(encoding="utf-8"))
d["rows"].append(dict(d["rows"][0], id=9, what="Old credit", last="2025-05-01", used=0.0))
put(k / "money/benefits.json", d)
got = quiet(kit_moneymore.cmd_benefits, ex, [])
ok("0 things that run out this year" in got[1] and "1 already ran out" in got[1], "one that ran out last year isn't one of this year's", got)
quiet(kit_moneymore.cmd_benefits, ex, ["used", "Eye exam"])
ok("Eye exam" not in quiet(kit_moneymore.cmd_benefits, ex, [])[1], "used with no amount is all of it")
k = kit("work")
for role in ("Data Lead", "Platform Lead"):
    run(k, "kit-wins", "goal", "new", role, "--needs", put(TMP / "needs.txt", "Run a team\n"))
r = run(k, "kit-wins", "goal", "drop", "--role", "Data Lead")
left = [g["name"] for g in json.loads((k / "career/goals.json").read_text(encoding="utf-8"))["goals"]]
ok(r[0] == 0 and left == ["Platform Lead"], "goal drop --role drops that role", r)
put(k / "decisions/waiting.json", {"rows": [{"id": 1, "what": "Pick a vendor", "since": "2027-01-20", "done": "", "low": 100, "high": 200, "sure": "low", "effort": "1d", "days": 1, "blocks": "", "basis": ""}]})
r = run(k, "kit-wsjf", "waiting", "settled", "Pick a vendor")
ok("after 0.0 weeks" in r[1] and "-" not in r[1].split("estimated")[-1], "a wait is never less than none", r)
snap = put(TMP / "pulse.json", {"projects": {"P1": {"name": "HR"}, "P2": {"name": "ERP"}}, "key_dates": {"P1/1": {"name": "Go-live", "date": "2027-01-20", "project": "P1"}, "P2/1": {"name": "Go-live", "date": "2027-01-20", "project": "P2"}}})
cal = put(TMP / "ev.json", [{"title": "HR design review", "start": "2027-01-12T10:00", "end": "2027-01-12T11:00"}, {"title": "Enterprise review", "start": "2027-01-12T10:00", "end": "2027-01-12T11:00"}])
r = run(k, "kit-meetprep", "unreviewed", "--snapshot", snap, "--json", cal)
ok("HR: Go-live" not in r[1] and "ERP: Go-live" in r[1], "a project with a short name is matched to its review by the whole word", r)
import kit_inscribe  # noqa: E402
ok(quiet(kit_inscribe.dress, "Thank you.", "T", "Ann", "  ")[0] == "Ann,\nThank you.", "a personal line of spaces is none")
import kit_intro  # noqa: E402
d = {"intros": [{"id": 1, "a": "Ann Reed", "b": "Joann Poe", "why": "x", "state": "asking", "said": {}}]}
got = quiet(kit_intro.cmd_intro, ["1", "yes", "Ann"], lambda: d, lambda x: None)
ok(d["intros"][0]["said"] == {"a": "yes"}, "Ann's answer is Ann's, with a Joann beside", got)
import kit_tradehours  # noqa: E402
ti = types.SimpleNamespace(read_days=lambda a, b: [{"date": D(2026, 12, 27), "trades": [{"open": 600, "close": 610, "pnl": -10}] * 5}])
got = quiet(kit_tradehours.cmd, ti, [])
ok(got[0] == 0 and "Sun " in got[1] and "of one day: Sun" in got[1], "Sunday is Sunday, and doesn't stop the report", got)

# ---------------------------------------------------------------- Kit itself
print("Kit itself")
import kit_selfmore  # noqa: E402
old = TMP / "Users/al"
code = (REPO / "shared/kit_selfmore.py").read_text(encoding="utf-8")


def under(folder, path):
    """The command's own test of a path under --from, taken from its source, since it lives inside the command."""
    a = code.index("    def under(p):")
    ns = {"os": os, "olds": [folder]}
    exec("if 1:\n" + code[a:code.index("\n\n", a)], ns)      # noqa: S102 - Kit's own lines, cut out to be tried alone
    return ns["under"](path)


ok(under(str(old), str(old / "x")) and under(str(old), str(old)) and not under(str(old), str(old) + "ex/x"), "a folder whose name only begins the same isn't the old one")
k = kit("month")
kit_selfmore.desk.kit, real = (lambda: k), kit_selfmore.desk.kit
import kit_logs  # noqa: E402
real2 = kit_logs.noted
kit_logs.noted = lambda *a: [{"where": "kit-todo-more:x", "n": 4, "kind": "ValueError"}, {"where": "kit-todo:y", "n": 1, "kind": "ValueError"}]
import kit_commands as kc  # noqa: E402
real3 = kc.commands, kc.load
kc.commands, kc.load = lambda x: [{"name": "kit-todo"}, {"name": "kit-todo-more"}], lambda *a: {}
kit_selfmore._seen = lambda names, w: (k / "seen.json", {"first": {"kit-todo": "2026-12-20", "kit-todo-more": "2026-12-20"}, "verdicts": {}})
kit_selfmore._used = lambda a, b: {}
got = quiet(kit_selfmore.cmd_firstmonth, ["--json"])
kit_selfmore.desk.kit, kit_logs.noted = real, real2
kc.commands, kc.load = real3
try:
    errs = {x["name"]: x["errors"] for x in json.loads(got[1])}
except ValueError:
    errs = got
ok(errs == {"kit-todo": 1, "kit-todo-more": 4}, "a command isn't given another's errors for having the start of its name", errs)
k = kit("doc")
put(k / ".install/shared/morning/config", 'TEXTBACK="on"\n')
put(k / ".install/textback/state.json", {"last_check": None})
put(k / "expiry.json", "{}")
put(k / ".install/shared/bin/kit-expiry", "import sys\nsys.exit(1)\n")
got = py(k, "import json, os, pathlib, doctor\nrows = []\ndoctor.KIT = pathlib.Path(os.environ['KIT_DIR'])\ndoctor.add = lambda *a: rows.append(a)\ndoctor.check_textback(); doctor.check_expiry()\nprint(json.dumps(rows))")
ok(isinstance(got, list) and "hasn't run yet" in got[0][2] and "couldn't be checked" in got[1][2] and got[1][0] == "warn", "doctor: a loop that never ran, and a list that couldn't be checked, are said", got)

win = load(REPO / "platform/windows/calendar/kitcal.py", "kitcal_win_lib2")


class Ev:
    Parent, Subject, Location, EntryID = None, "Lunch", "", "E1"

    def __init__(self, people=0):
        self.Start, self.End, self.saved, self.people = T(2027, 1, 4, 10), T(2027, 1, 4, 11), 0, people

    @property
    def Recipients(self):
        if self.people is None:
            raise RuntimeError("busy")
        return types.SimpleNamespace(Count=self.people)

    def Save(self):
        self.saved += 1


def find(ev):
    win.allowed_calendars, win.query = lambda *a: ["c"], lambda *a: [ev]
    win.event_entry_id = lambda c: "E1"
    return quiet(win.find_event, None, "E1|" + win.show(ev.Start), set())


ok(find(Ev(0))[0].__class__ is Ev and isinstance(find(Ev(2))[0], SystemExit), "an event of your own is found, and one with attendees refused", find(Ev(0)))
got = find(Ev(None))
ok(isinstance(got[0], SystemExit) and "didn't say" in got[1], "an event Outlook won't count the attendees of is left alone", got)
ev = Ev()
win.find_event, win.guard_future_recurring = lambda *a: ev, lambda *a: None
got = quiet(win.cmd_move, None, win.Args(["--id", "x", "--start", "2027-01-04 12:00", "--end", "2027-01-04 11:00"]), None, set())
ok(isinstance(got[0], SystemExit) and ev.saved == 0 and "--end has to be after" in got[1], "a move that ends before it starts is refused", got)
added = []
win.calendar_named = lambda *a: types.SimpleNamespace(Name="c", Items=types.SimpleNamespace(Add=lambda: added.append(1) or Ev()))
win.ensure_writable = lambda *a: None
got = quiet(win.cmd_add, None, win.Args(["--title", "x", "--start", "2027-01-04 12:00", "--end", "2027-01-04 13:00", "--alert", "soon"]), None, set())
ok(isinstance(got[0], SystemExit) and not added and "--alert" in got[1], "an alert that isn't a number is said before anything is added", got)

for hook in sorted((REPO / "brief.d").glob("*-library")) if (REPO / "brief.d").is_dir() else []:
    home = TMP / "hook"
    tool = home / "Claude/Agents/kit/.install/shared/bin/kit-library"
    seen = []
    for words, rc in (("fail 3 deliveries are stuck", 1), ("", 1), ("ok fine", 0)):
        put(tool, f"import sys\nprint({words!r})\nsys.exit({rc})\n")
        e = dict(env(home), HOME=str(home), USERPROFILE=str(home))
        seen.append(subprocess.run([sys.executable, str(hook), "morning"], capture_output=True, text=True, env=e, timeout=60, encoding="utf-8").stdout)
    ok("Catalog: 3 deliveries are stuck" in seen[0] and "didn't work" in seen[1] and not seen[2], "the brief says a catalog that failed its check", seen)

if shutil.which("zsh") and shutil.which("pgrep"):
    text = (REPO / "platform/mac/research/kit-research").read_text(encoding="utf-8")
    pat = text.split('pgrep -f "', 1)[1].split('"', 1)[0]
    r = subprocess.run(["zsh", "-c", f'name=BRK-B-2026-12-30; print -r -- "{pat}"'], capture_output=True, text=True, encoding="utf-8")
    ok(r.stdout.strip("\n") == "run_ta.py BRK-B 2026-12-30 ", "research status looks for its own ticker and day", r)

shutil.rmtree(str(TMP), ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall good")
sys.exit(1 if fails else 0)
