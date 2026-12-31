#!/usr/bin/env python3
"""The overnight review's findings in the shared commands that held up (1.10): failures that were passed over, damaged files that were read as
empty and saved over, and answers that were wrong. Invented data in throwaway Kits; no network, no model, no real program but Python and git.

Run: python3 tests/test_1110_night_cmd2.py"""
import datetime as dt
import importlib.machinery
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
import zipfile
import zlib
from contextlib import redirect_stderr, redirect_stdout

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-c2-")).resolve()


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


def kit(name, library=False, config=""):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\n' + config)
    if library:
        put(k / "memory/context/library.md", f"- **Library root:** `{(TMP / name / 'lib').as_posix()}`\n")
        (TMP / name / "lib/artifacts").mkdir(parents=True)
    return k


def env(k, **more):
    e = {x: v for x, v in os.environ.items() if not x.startswith("KIT_") and x != "XPC_SERVICE_NAME"}
    e.update(KIT_DIR=str(k), HOME=str(k.parent), USERPROFILE=str(k.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
             PYTHONPATH=str(REPO / "shared"), **more)
    return e


def run(k, name, *a, stdin="", **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=env(k, **more), timeout=120, input=stdin, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def module(name, k):
    os.environ["KIT_DIR"] = str(k)
    ld = importlib.machinery.SourceFileLoader("m1110_" + name.replace("-", "_"), str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


def said(fn, *a, **kw):
    """(what it gave or the exit it asked for, what it printed, what it said on standard error)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            got = fn(*a, **kw)
        except SystemExit as e:
            got = e
        except Exception as e:  # noqa: BLE001 - the old code's traceback is a failed check here, not the end of the test
            got = e
    return got, out.getvalue(), err.getvalue()


def swap(m, **new):
    """M's names set to NEW; gives the old ones back to a second call."""
    old = {k: getattr(m, k) for k in new}
    for k, x in new.items():
        setattr(m, k, x)
    return old


def fake_run(rc=0, out="", err="", raises=None):
    def go(*_a, **_k):
        if raises:
            raise raises
        return subprocess.CompletedProcess([], rc, out, err)
    return types.SimpleNamespace(run=go, TimeoutExpired=subprocess.TimeoutExpired, SubprocessError=subprocess.SubprocessError, DEVNULL=subprocess.DEVNULL)


for name in ("HOME", "USERPROFILE"):
    os.environ[name] = str(TMP)
os.environ.pop("XPC_SERVICE_NAME", None)
os.environ.update(KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00")
K = kit("one", library=True)
LIB = TMP / "one" / "lib"
BAD = "{ not json"

# ------------------------------------------------------------------ damaged files stop the command and are kept
for cmd, rel, args in (("kit-actions", None, ["propose"]), ("kit-holds", None, ["pairs"])):
    m = module(cmd, K)
    p = put(m.STATE if cmd == "kit-actions" else m.PAIRS, BAD)
    got, out, err = said(m.load_state if cmd == "kit-actions" else m.load_pairs)
    ok(isinstance(got, SystemExit) and p.read_text(encoding="utf-8") == BAD, f"{cmd}: its damaged list stops it and is kept", got)
    p.unlink()
m = module("kit-ppmx", K)
p = put(m.WORK_DIR / "actions-x.json", BAD)
got, _o, _e = said(m.load_proposals, "x")
ok(isinstance(got, SystemExit) and "actions-x.json" in str(got), "kit-ppmx: a damaged proposals file is named", got)
put(p, {"no": 1})
ok(isinstance(said(m.load_proposals, "x")[0], SystemExit), "kit-ppmx: so is one with no proposals in it")
prop = {"n": 1, "kind": "create", "tool": "create_task", "args": {"name": "a"}}
put(m.SENT, {"rows": [{"attempt": "z"}, {"attempt": "y", "is": m.mark_of(prop)}]})
got = said(m.sent_before, prop, "d")[0]
ok(isinstance(got, dict) and got.get("attempt") == "y", "kit-ppmx: a sent record with a part missing still counts as sent", got)
put(TMP / "afile", "x")
m.audit_folder = lambda: TMP / "afile" / "in"
log = m.audit_logger(types.SimpleNamespace(audit=False))
_g, _o, err = said(lambda: (log({"a": 1}), log({"a": 2})))
ok(err.count("can't be written") == 1, "kit-ppmx: an audit log that can't be written is said, once", err or _g)
m = module("kit-timeline", K)
p = put(m.LATEST, BAD)
draft = put(LIB / "artifacts/plan/drafts/plan.md", "# Plan\n\nThe design is due 05-Jan-2027.\n")
rc, out, err = run(K, "kit-timeline", draft, "--write")
ok(rc and p.read_text(encoding="utf-8") == BAD and "Traceback" not in err, "kit-timeline: a damaged timeline-latest.json is kept", out + err)
p.unlink()
rc, out, err = run(K, "kit-timeline", draft, "--calendar-json", put(TMP / "cal.json", BAD))
ok(rc == 2 and "cal.json" in err, "kit-timeline: a calendar it can't read stops it", (rc, out, err))

# ------------------------------------------------------------------ the watchdog
m = module("kit-mcp-watch", K)
put(m.STATE, {"sessions": {"a": "soon", "b": 3, "c": "2026-12-30T08:00:00"}, "said": []})
ok(said(m.load_state)[0] == {"sessions": {"c": "2026-12-30T08:00:00"}, "said": {}}, "kit-mcp-watch: a time it can't read is left out, and the rest stays", said(m.load_state))
old, new = (m.now() - dt.timedelta(days=90)).isoformat(), m.now().isoformat()
put(m.LOG, f'{{"time": "{old}"}}\n{{"time":"{new}"}}\nhalf a li\n')
m.prune()
ok(m.LOG.read_text(encoding="utf-8").splitlines() == [f'{{"time":"{new}"}}', "half a li"], "kit-mcp-watch: only what's old goes from its log", m.LOG.read_text(encoding="utf-8"))

# ------------------------------------------------------------------ holds, notes, and lists
m = module("kit-facts", K)
proj = LIB / "artifacts/plan"
rows = [{**{f: "" for f in m.FIELDS}, "key": "RTO", "value": "4"}]
m.write_sheet(proj, rows)
sheet = m.sheet_path(proj)
lines = sheet.read_text(encoding="utf-8").splitlines()
lines = [ln + (" Mine |" if ln.startswith("| Key") else "---|" if ln.startswith("|--") else " keep me |" if ln.startswith("| RTO") else "") for ln in lines] + ["", "Under the table."]
put(sheet, "\n".join(lines) + "\n")
m.write_sheet(proj, rows)
text = sheet.read_text(encoding="utf-8")
ok("Mine" in text and "keep me" in text and "Under the table." in text, "kit-facts: columns and words of your own stay when it saves", text)
m = module("kit-glossary", K)
p = TMP / "latin.md"
p.write_bytes(b"# Caf\xe9\n")
got = said(m.insert_md, p, TMP / "out.md", [], "Glossary")[0]
ok(isinstance(got, m.Stop) and "UTF-8" in str(got), "kit-glossary: a file that isn't UTF-8 is refused in words", repr(got))

# ------------------------------------------------------------------ interfaces, traces, triage, touch
m = module("kit-interface", K)
gone = ("customer", "breaks", "", "is gone")
ok(hasattr(m, "touches") and m.touches("customer.id", ("customer.id", "meaning", "", "")) and not m.touches("id", ("customer_id", "breaks", "", "")) and m.touches("customer.id", gone)
   and m.touches("lines.sku", ("order.lines[].sku", "breaks", "", "")), "kit-interface: a field is matched by whole names, and through what held it")
m = module("kit-trace", K)
a, b, c = (put(TMP / "v" / n, "x") for n in ("gds-v1.9.md", "gds-v1.10.md", "gds-v2.0.md"))
ok(m.version(b) > m.version(a) and m.version(c)[0] == (2,), "kit-trace: v1.10 comes after v1.9")
m = module("kit-triage", K)
mail = {"subject": "Can you send the plan?", "sender": "bo@example.com", "body": "Can you send the plan?", "head": {"to": "samuel@example.com, notsam@example.com", "cc": "Sam <sam@example.com>"}}
ok(m.classify(mail, "sam@example.com", [], [])[0] == "read-later", "kit-triage: your address isn't found inside another's", m.classify(mail, "sam@example.com", [], []))
m = module("kit-touch", K)
ok(m.zone("UTC-0:30").utcoffset(None) == -dt.timedelta(minutes=30) and isinstance(said(m.zone, "UTC+99")[0], m.Fail), "kit-touch: UTC-0:30 is behind, and UTC+99 is refused")
run(K, "kit-touch", "call", "Alex Green", "--about", "hello", "--promised", "the deck")
run(K, "kit-touch", "call", "Alex Green", "--about", "hello again")
_rc, kept, _e = run(K, "kit-touch", "calls", "--json")
run(K, "kit-touch", "call", "Alex Green", "--about", "hello again", "--promised", "")
_rc, out, err = run(K, "kit-touch", "calls", "--json")
ok("the deck" in kept and "hello again" in out and "the deck" not in out, 'kit-touch: --promised "" takes the promise off, and leaving it out keeps it', kept + out + err)

# ------------------------------------------------------------------ failures that were passed over
m = module("kit-render", K)
old = swap(m, run=lambda *_a, **_k: subprocess.CompletedProcess([], 1, "", "damaged"), shutil=types.SimpleNamespace(which=lambda n: n, copy2=shutil.copy2))
ok(m.blank_pages(TMP / "x.pdf") is None and isinstance(said(m.pdf_fonts, TMP / "x.pdf")[0], m.RenderError), "kit-render: a check that failed isn't a clean one")
swap(m, **old)
seen = []
old = swap(m, render_one=lambda src, out, *_a: seen.append(out) or {"file": str(src), "pdf": "", "engine": "", "pages": 1, "images": [], "sheet": None, "checks": {"notes": [], "blank": []}})
one, two = put(TMP / "r1/deck.pdf", "%PDF"), put(TMP / "r2/deck.pdf", "%PDF")
said(m.main, [str(one), str(two), "--out", str(TMP / "rout")])
ok(len(seen) == 2 and seen[0] != seen[1], "kit-render: two files with one name get a folder each", seen)
del seen[:]
got = said(m.main, [str(one), str(TMP / "none.pdf")])[0]
ok(got == 2 and not seen, "kit-render: a name that isn't there is found before anything is drawn", (got, seen))
swap(m, **old)
m = module("kit-patterns", K)
old = swap(m, subprocess=fake_run(raises=subprocess.TimeoutExpired("x", 60)))
ok(said(m.approval, draft)[0] is None, "kit-patterns: a sign-off check that takes too long is no record", said(m.approval, draft)[0])
swap(m, **old)
m = module("kit-tasks", K)
old = swap(m, subprocess=fake_run(out="PID PPID\n 10 1\n\n 11 10\n"))
ok(os.name == "nt" or said(m.family, 10)[0] == [11, 10], "kit-tasks: a line of ps it can't read doesn't stop a stop", said(m.family, 10)[0])
swap(m, **old)
m = module("kit-metrics", K)
old = swap(m, subprocess=fake_run(raises=OSError("no opener")))
got, _o, err = said(m.main, ["--open", "--out", str(TMP / "m.html")])
ok(got == 1 and "couldn't be opened" in err, "kit-metrics: a page that didn't open is said", (got, err))
swap(m, **old)
m = module("kit-onepager", K)
old = swap(m, subprocess=fake_run(raises=subprocess.TimeoutExpired("x", 120)), shutil=types.SimpleNamespace(which=lambda n: n))
ok(isinstance(said(m.pdf_lines, TMP / "x.pdf")[0], SystemExit), "kit-onepager: a PDF that takes too long is a message")
swap(m, **old)
m = module("kit-evals", K)
old = swap(m, subprocess=fake_run(out="a warning, and no JSON"))
got = said(m.live_case, "x", {"brief": "b", "expect": {}}, None)[0]
ok(isinstance(got, tuple) and got[0][0][1] is False, "kit-evals: an answer that isn't JSON is a failed run", got)
swap(m, **old)
if os.name != "nt":
    m = module("kit-wrap", K)
    for n, words in (("good", "echo Garden; echo '- water it'"), ("broken", "echo Half; exit 3")):
        put(m.HOOKS / n, "#!/bin/sh\n" + words + "\n").chmod(0o755)
    got = said(m.run_hooks, dt.date(2026, 12, 31))[0]
    ok([x[0] for x in got] == ["Garden", "Left out of this wrap"] and "broken stopped (exit 3)" in str(got), "kit-wrap: a hook that failed is named", got)

# ------------------------------------------------------------------ answers that were wrong
m = module("kit-recovery", K)
one, two = m.design([("This design has no second region.", "1")]), m.design([("It runs in two regions.", "1")])
ok(one["regions"] == 1 and two["regions"] == 2, 'kit-recovery: "no second region" isn\'t a second region', (one["regions"], two["regions"]))
rc, out, err = run(K, "kit-sizing", "users=100", "retention_days=365.5")
ok(rc and "whole number" in err, "kit-sizing: a fraction of a day is refused, not cut", (rc, out[:200], err))
ok(run(K, "kit-sizing", "users=5000", "req_per_user_hour=12", "years=2.0")[0] == 0, "kit-sizing: 2.0 is a whole number")
m = module("kit-whatsnew", K)
got = said(m.releases, put(TMP / "CH.md", "## [1.2.0] - 2026-13-45\n### Added\n- Lost.\n## [1.1.0] - 2026-12-01\n### Added\n- A thing.\n"))[0]
ok(isinstance(got, list) and [r["version"] for r in got] == ["1.1.0"] and "Lost" not in str(got), "kit-whatsnew: a heading with an impossible date is passed over", got)
rc, out, err = run(K, "kit-refarch", "--file", TMP / "not-there.md")
ok(rc == 2 and "Traceback" not in err, "kit-refarch: a demand that isn't there is a usage message", (rc, err))
rc, out, err = run(K, "kit-privacy", "page", "--out")
ok(rc == 2 and not (K / "briefs/privacy-map.md").exists(), "kit-privacy: --out with no file writes nothing", (rc, out, err))
rc, out, err = run(K, "kit-settings", "email", "bob")
ok(rc and "no command" not in err and "@" in err, "kit-settings: a bad address isn't called a missing command", err)
rc, out, err = run(K, "kit-cost", "tasks", "--month", "2027-03")
ok(rc and "hasn't begun" in err, "kit-cost: a month to come is refused", (rc, out, err))
rc, out, err = run(K, "kit-spcheck", "before", draft)
m = module("kit-spcheck", K)
rec = m.record_path(draft)
put(rec, {"at": "x"})
rc, out, err = run(K, "kit-spcheck", "after", draft)
ok(rc == 2 and "no record" in err, "kit-spcheck: a record with no identity counts as none", (rc, err))
run(K, "kit-threads", "new", "Move the date", "--decides", "Bo Reed")
rc, out, err = run(K, "kit-threads", "settle", "1", "Yes")
ok("closed" in out, "kit-threads: a request with nobody to tell says that it closed", out + err)
put(K / ".install/state/power.json", "")
import kit_power  # noqa: E402
put(K / kit_power.STATE, {"waiting": {"library": {"cmd": ["kit-library", "index"]}}})
rc, out, err = run(K, "kit-power", "brief")
ok(rc == 0 and "the library's index" in out, "kit-power: a job with no time is still listed in the brief", (rc, out, err))

# ------------------------------------------------------------------ kit-run stays where it was put
m = module("kit-run", K)
t = object.__new__(m.Tools)
t.kit, t.write_roots = K, []
t.approver = types.SimpleNamespace(ask=lambda *_a: None)
got = said(t.t_write_file, str(K / "briefs/x.md"), "x")[0]
ok(isinstance(got, m.Refused) and not (K / "briefs/x.md").exists(), "kit-run: an agent whose folders come to nothing isn't let into briefs/", repr(got))
t.write_roots = [K / "briefs"]
p = put(K / "briefs/y.md", "first")
said(t.t_write_file, str(p), "second")
said(t.t_write_file, str(p), "third")
baks = {x.read_text(encoding="utf-8") for x in (K / ".install/backups/kit-run").glob("*-y.md")}
ok(baks == {"first", "second"}, "kit-run: two saves in one second keep two copies", baks)
_g, _o, err = said(lambda: [m.Audit(TMP / "afile", "r", "a", {})(e) for e in ("start",)])
ok("can't be written" in err, "kit-run: an audit log that can't be written is said", err or _g)

# ------------------------------------------------------------------ the rest, each by its own command
m = module("kit-audit-export", K)
ok(m.frontmatter(put(TMP / "a.md", "---\nname: x\nbody: y\n")) == {}, "kit-audit-export: a header with no end isn't one")
m = module("kit-letter", K)
ok(all(isinstance(said(m.png_size, b"\x89PNG\r\n\x1a\n" + x)[0], ValueError) for x in (b"", bytes(16))), "kit-letter: a signature with no size is refused")
m = module("kit-legibility", K)
import xml.etree.ElementTree as ET  # noqa: E402
flat = ET.fromstring('<m><mxCell vertex="1" value="a" style="fontSize=9"><mxGeometry x="5" width="0"/></mxCell></m>')
ok(said(m.drawio_measure, [flat])[0] is None, "kit-legibility: a diagram with no width isn't measured", said(m.drawio_measure, [flat])[0])
p = TMP / "bad.docx"
with zipfile.ZipFile(p, "w") as z:
    z.writestr("word/document.xml", "<w:document")
rc, out, err = run(K, "kit-legibility", p)
ok(rc == 2 and "Traceback" not in err, "kit-legibility: a damaged document is a message", (rc, err))
m = module("kit-quality", K)
rc, out, err = run(K, "kit-quality", "--no-write", "--min", "0", "--root", LIB)
ok("(>= 0 in 90 days)" in out, "kit-quality: --min 0 is taken as given", out + err)
m = module("kit-offline", K)
put(m.TOP / ".old-2026-12-31/files/a.txt", "x")
rc, out, err = run(K, "kit-offline", "list")
ok((m.TOP / "2026-12-31/files/a.txt").is_file() and "31-Dec" in out, "kit-offline: list puts back a day left half moved", out + err)
m = module("kit-diaglint", K)


def cut(_p):
    raise zlib.error("incomplete or truncated stream")


m.load = cut
got = said(m.lint_file, TMP / "d.vsdx", {})[0]
ok(isinstance(got, dict) and "couldn't read" in str(got), "kit-diaglint: a damaged drawing is a finding", repr(got)[:300])

m = module("kit-review-loop", K)
note = put(proj / "red-team/red-team-2026-12-30.md", "the new one")
copy = put(proj / "reviews/red-team-2026-12-30.md", "the first one")
os.utime(copy, (1, 1))
import kit_claude  # noqa: E402
was, kit_claude.ask_claude = kit_claude.ask_claude, lambda *_a, **_k: (0, "")
m.notes_since = lambda *_a: [note]
said(m.one_run, "red-team", proj, draft, None)
kit_claude.ask_claude = was
ok(copy.read_text(encoding="utf-8") == "the new one", "kit-review-loop: a second run the same day takes the place of the first one's copy", copy.read_text(encoding="utf-8"))
m = module("kit-upkeep", K)
m.status = lambda *_a: [{"task": "Filters", "state": "due", "due": dt.date(2026, 12, 30)}]
put(m.LIST, "x")
old = swap(m, subprocess=fake_run(rc=1, err="the queue is in use"), describe=lambda r: r["task"])
_g, out, err = said(m.cmd_due, types.SimpleNamespace(days=7, todos=True, brief=True))
ok("the queue is in use" in err, "kit-upkeep: a to-do that didn't get on the list is said, with why", out + err)
swap(m, **old)
run(K, "kit-vendors", "new", "obs", "--title", "Monitoring", "--vendors", "Acme Corp")
rc, out, err = run(K, "kit-vendors", "score", "obs", "Acme Corp", "--file", put(TMP / "s.csv", "ID,Score\nSEC-01,2\nSEC-01,4\n"))
ok("1 score(s) saved" in out and "scored twice" in out, "kit-vendors: a question scored twice in a file is said", out + err)
ev = next(LIB.rglob("eval.json"))
put(ev, BAD)
rc, out, err = run(K, "kit-vendors", "due")
ok("eval.json can't be read" in err, "kit-vendors: due names a sheet it can't read", out + err)
rc, out, err = run(K, "kit-precheck", proj, draft, "--json", "--write")
ok(list((proj / "reviews").glob("*precheck*")) and isinstance(json.loads(out), dict), "kit-precheck: --write saves with --json too", out[:300] + err)
a, b = put(TMP / "h1/plan.md", "# A\n\nThe owner is TBD.\n"), put(TMP / "h2/plan.md", "# B\n\nThe date is TBD.\n")
rc, out, err = run(K, "kit-holes", a, b)
ok("in 2 documents" in out, "kit-holes: two documents with one name are two", out + err)
m = module("kit-airegister", K)
rc, out, err = run(K, "kit-airegister", "list", "--json")
ok("No register yet" in err and json.loads(out) in ([], {"systems": []}) or "No register yet" in err, "kit-airegister: with --json too, no register is said", out + err)
m = module("kit-lifecycle", K)
put(TMP / "radar/os-aliases.json", BAD)
got = said(m.os_aliases, TMP / "radar")[0]
ok(isinstance(got, ValueError) and "os-aliases.json" in str(got), "kit-lifecycle: a damaged alias file is named", got)
steps = "draft 1h; soak wait 1440h; fix 1h"
rc, out, err = run(K, "kit-meetload", "start", "it", "--due", "2027-01-20", "--steps", steps, "--json", put(TMP / "none.json", "[]"))
ok("the latest safe start was" in out, "kit-meetload: a long wait given in hours has room before it", out + err)
m = module("kit-docs", K)
repo = TMP / "code dir"
put(repo / "VERSION", "1.0")
put(repo / "caf\u00e9 plan.txt", "x")
git = ["git", "-C", str(repo), "-c", "user.name=Alex Vale", "-c", "user.email=alex@example.com", "-c", "commit.gpgsign=false"]
for a in (["init", "-q"], ["add", "."], ["commit", "-qm", "first"]):
    subprocess.run(git + a, check=True, capture_output=True, env=env(K))
clean = m.code_state({"code_repo": str(repo)})
put(repo / "caf\u00e9 plan.txt", "y")
os.utime(repo / "caf\u00e9 plan.txt", (2000000000, 2000000000))
ok(clean["uncommitted"] == 0 and m.code_state({"code_repo": str(repo)})["uncommitted"] == 2000000000, "kit-docs: nothing changed is nothing changed, and a file with an accent in its name counts", clean)
m = module("kit-pages", K)
said(m.emit, [], types.SimpleNamespace(json=True, write=True), "plan", proj)
ok(list((proj / "reviews").glob("*pages*")), "kit-pages: --write saves with --json too")
m = module("kit-pbc", K)
row = {"id": "PBC-0001", "control_ids": ["AC-2"], "audit": "a", "item": "i", "requester": "", "due": "", "owner": "", "status": "open"}
m.find = lambda _a: (TMP / "a b" / "tracker.md", row)
got, out, err = said(m.cmd_gather, types.SimpleNamespace(start="2026-01-01", end="2026-03-31", map=None, zip=False, dry_run=True))
ok(got == 0 and ("'" in out or '"' in out), "kit-pbc: the command it shows can be pasted when a path has a space", out)
put(m.folder(TMP / "a b/tracker.md", row) / "evidence-x/controls.json", BAD)
got = said(m.cmd_draft, types.SimpleNamespace())[0]
ok(isinstance(got, SystemExit) and "gather it again" in str(got), "kit-pbc: a damaged evidence list is named", got)
m = module("kit-teammap", K)
put(TMP / "who.csv", "System,Who,Notes\nLedger,Alex Vale,\nVault " + "sk-" + "a1" * 14 + ",Bo Reed,\n")
got, out, err = said(m.cmd_import, types.SimpleNamespace(file=str(TMP / "who.csv")))
ok("row 3" in out or "row 3" in str(got), "kit-teammap: a row left out for a credential is named by number", (got, out, err))
m = module("kit-peer-lessons", K)
x = {"n": 1, "status": "waiting", "rec": {"id": "k:lesson:a", "kit_id": "k", "owner_role": "architect", "body": {"title": "T", "rule": "R", "why": "W", "how_to_apply": "H"}}}
m.rows, m.today = lambda *_a: [x], lambda: dt.date(2026, 12, 29)
put(m.LESSONS / "t.md", m.lesson_text(x))
m.today = lambda: dt.date(2026, 12, 30)
got, out, err = said(m.cmd_accept, types.SimpleNamespace(ident="1", name="t", yes=True, cache=None), {"decisions": {}})
ok(got == 0 and "@t.md" in (m.LESSONS / "INDEX.md").read_text(encoding="utf-8"), "kit-peer-lessons: an accept that stopped halfway can be finished the next day", (got, out))
m = module("kit-memo", K)
late = put(m.DIR / "said/2026-01-01-aaaaaa.txt", "Something else")
os.utime(late, (4000000000, 4000000000))
got, out, err = said(m.main, ["said", "I'll send the deck by Friday"])
ok(any("deck" in x["text"] for x in m.load()["memos"]), "kit-memo: what you just said is what it reads", out + err)
m = module("kit-connect", K)
put(K / "memory/context/connector-guard.json", {"audit_dir": str(TMP / "audit")})
put(TMP / "audit/a.jsonl", {"time": "2026-12-30T09:00:00", "tool": "t", "event": "post"})
got = said(m.audit_outcome, "t", dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))[0]
ok(got == "ok", "kit-connect: a time with no zone in the audit log is read", repr(got))
m = module("kit-csf", K)
put(TMP / "csf.md", "| ID | Status |\n|---|---|\n| GV.OC-01 | sort of |\n")
m.parse = lambda _p: ("", [{"line": 3, "id": "GV.OC-01", "category": "", "status_raw": "sort of", "evidence": "", "gap": "", "owner": "", "note": ""}])
got = said(m.analyse, TMP / "csf.md", {"GV": "Govern"}, {"GV.OC-01": {"function": "GV", "name": "Context"}})[0]
ok(isinstance(got, dict) and got["blank"] == [] and len(got["bad_status"]) == 1, "kit-csf: a status it doesn't know isn't called blank", got)
m = module("kit-audio-brief", K)
m.personal_text = lambda _on: ["This is a sentence of the brief."] * 2000
got = said(m.script, dt.date(2026, 12, 30), False)[0]
ok(isinstance(got, str) and got.endswith("That's your brief.") and len(got) < m.LIMIT + 200, "kit-audio-brief: a long one ends at a sentence and says there's more", str(got)[-90:])
m = module("kit-edits", K)
put(m.STATE / "2020-01-01/a.json", {"made": "2020-01-01T09:00:00"})


def busy(*_a, **_k):
    raise PermissionError(13, "in use")


was, pathlib.Path.unlink = pathlib.Path.unlink, busy
got = said(m.prune)[0]
pathlib.Path.unlink = was
ok(got is None, "kit-edits: an old draft that can't go now doesn't stop the new one", got)
m = module("kit-lane", K)
old = swap(m, read_input=lambda _a: ("words", "text"), audience_of=lambda *_a: "personal")
was, m.kl.run = m.kl.run, lambda *_a, **_k: {"text": "The answer", "lane": "x", "model": "y", "seconds": 1}
got = said(m.main, ["run", "summarize", "--text", "words", "--json", "--out", str(TMP / "lane.txt")])
m.kl.run = was
swap(m, **old)
ok((TMP / "lane.txt").is_file() and "The answer" in got[1], "kit-lane: --out saves with --json too", got)
m = module("kit-selfeval", K)
old = swap(m, subprocess=fake_run(rc=1, err="Kit Output is full"))
got, out, err = said(m.main, ["--from", "2026-10-01", "--to", "2026-12-30", "--write", "--deliver"])
swap(m, **old)
ok(got == 1 and "Kit Output is full" in out, "kit-selfeval: a delivery that failed is a failed run", (got, out, err))
m = module("kit-cmdb", K)


def stop(*_a, **_k):
    raise m.Stop("no CSV there")


old = swap(m, projects=lambda: [proj], load_cites=lambda _p: {"cites": [{}]}, setting=lambda _n: "x", take_snapshot=stop, snapshots=lambda: [], check=lambda *_a: [])
_g, out, _e = said(m.cmd_brief, None)
swap(m, **old)
ok("no CSV there" in out, "kit-cmdb: the brief says when the export couldn't be read", (_g, out))
m = module("kit-hooks", K)
hook = put(TMP / "hooks/one", "#!/bin/sh\n")
put(m.BRIEFS / "extra-one.txt", "yesterday's")
seen = []
old = swap(m, hooks=lambda: [hook], alone=lambda _p: False, record=seen.append,
           kit_pool=types.SimpleNamespace(jobs=lambda *_a: 1, Task=lambda *_a: None, run=lambda *_a: [types.SimpleNamespace(value=None, error=OSError("broke"))]))
got = said(m.run, "morning")
swap(m, **old)
ok(not (m.BRIEFS / "extra-one.txt").exists() and any(x.get("status") == "failed" for x in seen), "kit-hooks: a hook that broke leaves no old section, and is on the record", (got, seen))

# the shared parts behind them (the lead's: F0190, F0291, F0293, F0294)
import kit_usage  # noqa: E402
k = kit("usage")
kit_usage.record("evals", {"profile": "p", "provider_name": "claude-code", "model": "m"}, {"input_tokens": 5}, kit=k, cost=0.42)
row = json.loads((k / ".install/logs/cost.jsonl").read_text(encoding="utf-8").splitlines()[-1])
ok(row["cost_usd"] == 0.42, "kit_usage: what the provider said it cost is what's kept", row)
import kit_libword  # noqa: E402
page = kit_libword.md_to_html('[click](x"onmouseover="alert(1))\n', "T")
ok('"onmouseover=' not in page and "&quot;onmouseover" in page, "kit_libword: a quote in a link's address stays in the address", page[-300:])
import kit_libbase as lb  # noqa: E402
import kit_libout as lo  # noqa: E402
if hasattr(os, "symlink") and os.name != "nt":
    root, away = TMP / "out", TMP / "away"
    root.mkdir()
    away.mkdir()
    (root / "link").symlink_to(away)
    was, lb.OUTBOX = lb.OUTBOX, TMP / "outbox"
    put(lb.OUTBOX / "j1/manifest.json", {"dir": "link/new", "files": [], "kind": "other"})
    failed = []
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        try:
            lo._flush({}, root, [], failed)
        except Exception as e:  # noqa: BLE001 - how it's refused isn't what's asked here
            failed.append(e)
    ok(not (away / "new").exists(), "kit_libout: a delivery that leads outside Kit Output makes no folder there", failed)
    lb.OUTBOX = was

send, doc = TMP / "send", TMP / "Example.txt"
put(send / "a folder/inside.txt", "kept")
put(send / "1-old.txt", "old")
doc.write_text("words", encoding="utf-8")
for old in (send / "a folder", send / "1-old.txt"):
    os.utime(old, (1, 1))
lo.SEND = send
lo.catalog = type("Catalog", (), {"connect": staticmethod(lambda create: type("DB", (), {"close": lambda self: None})()),
                                  "doc_row": staticmethod(lambda db, i: {"id": 7, "path": str(doc), "title": "Example", "collection": "other", "tags": "", "ext": ".txt"})})
lo.conf = type("Conf", (), {"load_config": staticmethod(lambda: {}), "work_reason": staticmethod(lambda *a: ""), "text_closed_reason": staticmethod(lambda *a: "")})
got = None
with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
    try:
        got = lo.cmd_fetch(["7"])
    except OSError as e:
        got = e
ok(got == 0 and (send / "7-Example.txt").exists() and (send / "a folder/inside.txt").exists() and not (send / "1-old.txt").exists(),
   "kit_libout: a folder left in the send folder doesn't stop a document going, and an old copy is cleared", got)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
