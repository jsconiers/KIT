#!/usr/bin/env python3
"""The low findings of the overnight review that held up (item 199), a case or more each: what could be lost, what was said wrong, and the rules
with a gap in them. Invented data in throwaway Kits; the calendar, launchctl, and every model are fakes; no network.

Run: python3 tests/test_1913_lows.py"""
import argparse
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
import zipfile
from contextlib import redirect_stderr, redirect_stdout

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1913-")).resolve()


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


def py(k, code, **more):
    """CODE in a Python of its own, with Kit's shared modules and KIT_DIR; what it printed last, as JSON."""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env(k, **more), timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8")
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"failed": r.stdout + r.stderr}


def module(name, k):
    os.environ["KIT_DIR"] = str(k)
    ld = importlib.machinery.SourceFileLoader("m13_" + name.replace("-", "_"), str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


# ---- F0600: a long item is known by the line it got
k = kit("wins", True)
long = "Drafted the payments design " + " ".join(f"part{n}" for n in range(60))
put(TMP / "wins/lib/decisions/INDEX.md", f"| Number | Title | Status | Date |\n|---|---|---|---|\n| ADR-0001 | {long} | Accepted | 01-Dec-2026 |\n")
run(k, "kit-wins", "collect")
log, seen = k / "memory/accomplishments.md", k / "memory/.accomplishments-seen.json"
was = log.read_text(encoding="utf-8")
seen.unlink()
run(k, "kit-wins", "collect")
ok("ADR-0001" in was and log.read_text(encoding="utf-8") == was, "wins: a long item isn't added twice when only the log is left", log.read_text(encoding="utf-8")[-500:])

# ---- F0735: a writing goal set while the brief counts
k = kit("pace")
pace = put(k / "author/pace.json", {"goals": {}})
got = py(k, """import json, pathlib, kit_author_pace as p
from kit_author_base import PACE
ms = pathlib.Path(PACE).parent / "m.md"; ms.parent.mkdir(parents=True, exist_ok=True); ms.write_text("one two three")
g = {"target": 9000, "deadline": "2027-03-01", "file": str(ms)}
PACE.write_text(json.dumps({"goals": {"First": g}}), encoding="utf-8")
real = p.count_manuscript
def slow(path):
    d = json.loads(PACE.read_text(encoding="utf-8")); d["goals"]["Second"] = {"target": 5, "deadline": "2027-02-01"}; d["goals"]["First"]["target"] = 7000
    PACE.write_text(json.dumps(d), encoding="utf-8")
    return real(path)
p.count_manuscript = slow
p.pace_brief("morning")
print(json.dumps(json.loads(PACE.read_text(encoding="utf-8"))["goals"]))""")
ok("Second" in got and got["First"]["target"] == 7000 and got["First"]["log"][0]["words"] == 3, "pace: the brief keeps the day's count and the goal set meanwhile", got)
got = py(k, """import json, kit_author_pace as p
from kit_author_base import PACE
PACE.write_text(json.dumps({"goals": {"Bare": {"target": 5, "deadline": "2027-02-01", "log": [{"on": "2026-12-01", "words": 2}]}}}), encoding="utf-8")
was = PACE.stat().st_mtime_ns; p.pace_brief("weekly"); print(json.dumps(PACE.stat().st_mtime_ns == was))""")
ok(got is True, "pace: nothing counted, nothing saved", got)

# ---- F0894: a job that can't be read
k = kit("job")
bad = put(k / ("briefs/unsent-personal" + "@2026-01-01-090000.job.json"), '{"job": 2, "sides": {"text": "KEEP')
os.utime(bad, (1, 1))
py(k, "import kit_job, os, pathlib; kit_job.set_aside(pathlib.Path(os.environ['KIT_DIR']) / 'briefs/unsent-personal.job.json'); print(1)")
r = run(k, "kit-unsent")
ok(bad.exists() and "can't be read" in r[1] and bad.name in r[1], "unsent: a set-aside job that can't be read is kept past the week, and listed", r)
ok("can't be read" in run(k, "kit-unsent", "brief")[1] and run(k, "kit-unsent", "resend", "personal@2026-01-01-090000", "--yes")[0] == 2, "unsent: the brief says it, and it can't be resent blind")

# ---- F1010, F1011: held texts
k = kit("rest")
got = py(k, """import json, kit_restday as r
rec = {"held": "2026-12-30T09:00:00", "until": "2026-12-30T18:00:00", "kind": "rest day", "source": "x", "text": "same"}
r.HELD.parent.mkdir(parents=True, exist_ok=True)
r.HELD.write_text((json.dumps(rec) + "\\n") * 2)
r.clear([rec]); one = len(r.held()); r.clear([rec]); print(json.dumps([one, len(r.held()), r.HELD.exists()]))""")
ok(got == [1, 0, False], "rest day: one held line goes for each one sent", got)
got = py(k, """import json, threading, time, kit_ledger, kit_restday as r
rec = {"held": "2026-12-30T09:00:00", "until": "2026-12-30T18:00:00", "kind": "rest day", "source": "x", "text": "first"}
r.HELD.parent.mkdir(parents=True, exist_ok=True); r.HELD.write_text(json.dumps(rec) + "\\n")
real, t = r.held, []
r.Settings.hold_window = lambda self, at=None: (r.now(), r.now(), "rest day")
def slow():
    rows = real(); t.append(threading.Thread(target=r.hold, args=("second",))); t[0].start(); time.sleep(.5); return rows
r.held = slow; r.clear([rec]); t[0].join(); print(json.dumps([x["text"] for x in real()]))""")
ok(got == ["second"], "rest day: a text held while the sent ones are cleared stays", got)

# ---- F1108: one waiting file that can't be read
k = kit("texts")
got = py(k, """import json, time, kit_texts as t
p = t.sent_log(); p.parent.mkdir(parents=True, exist_ok=True)
row = lambda i, x: json.dumps({"id": i, "t": int(time.time()), "source": "s", "text": x}) + "\\n"
(p.parent / ".sent-texts-aa.waiting").write_text(row("a", "good")); (p.parent / ".sent-texts-bb.waiting").write_text(row("b", "stuck"))
real = t._rows
def rows(path):
    if "bb" in path.name: raise PermissionError("no")
    return real(path)
t._rows = rows; t.log_text("new"); one = [r["text"] for r in real(p)]; left = [w.name for w in t._waiting(p)]
t._rows = real; t.log_text("later"); print(json.dumps([sorted(one), left, sorted(r["text"] for r in real(p)), len(t._waiting(p))]))""")
ok(got == [["good", "new"], [".sent-texts-bb.waiting"], ["good", "later", "new", "stuck"], 0], "texts: one waiting file that can't be read waits, and the rest go in", got)

# ---- F0530: a debt whose log can't be written
k = kit("debt", True)
r = run(k, "kit-techdebt", "add", "Old balancer", "--system", "Payments", "--write")
radar = TMP / "debt/lib/radar"
reg, was = radar / "tech-debt.md", (radar / "tech-debt.md").read_bytes()
(radar / "tech-debt-log.jsonl").unlink()
(radar / "tech-debt-log.jsonl").mkdir()
r = run(k, "kit-techdebt", "add", "Second thing", "--system", "Ledger", "--write")
ok(r[0] != 0 and "put back" in r[2] and "Traceback" not in r[2] and reg.read_bytes() == was, "techdebt: no log line, no change", r)

# ---- F0260: a write in place that fails half way
k = kit("inplace")
ki = module("kit-inplace", k)
doc, src = put(TMP / "inplace/a.txt", "the old words, all of them"), put(TMP / "inplace/b.txt", "new")
real, calls = ki.fill, []


def half(f, data):
    calls.append(1)
    if len(calls) == 1:
        with open(str(f), "r+b") as out:
            out.write(data[:2])
        raise OSError(28, "No space left on device")
    return real(f, data)


ki.fill = half
ki.require_record = lambda f: {"format": ki.RECORD_FORMAT, "archive": str(doc), "last_sha256": ki.sha256(doc)}
ki.item_check, ki.sync_stops, ki.lock_files, ki.state_dir = lambda *a: ("same", "", []), lambda f: [], lambda f: [], lambda: TMP / "inplace/state"
try:
    ki.cmd_write(argparse.Namespace(file=str(doc), src=str(src)))
    said = ""
except ki.Refused as e:
    said = str(e)
ok(doc.read_text(encoding="utf-8") == "the old words, all of them" and "put back" in said and "before-write" in said, "inplace: a write that fails is put back, and names the copy", said)

# ---- F0061: copies that differ after a failure
kb = module("kit-bundle", k)
rows = [{"name": n, "path": str(TMP / f"inplace/{n}"), "kind": "a Word file", "action": "new", "content": str(src), "blocker": "", "version": None} for n in ("one.docx", "two.docx")]
put(TMP / "inplace/two.docx", "already here")
kb.append_log = lambda *a: None
rc, said = kb.publish({"rows": rows, "pdf": None, "version": "2.0", "source": {"path": str(src), "sha256": "x"}})
ok(rc == 1 and "1 of 2 published" in said and "one.docx is at 2.0, and two.docx didn't get it" in said, "bundle: which copy is at which version is said", said)

# ---- F0581: a vendor's answers are private from the first byte
s = (REPO / "shared/bin/kit-vendors").read_text(encoding="utf-8")
ok("copyfile" not in s and "kit_save.data(copy, src.read_bytes(), 0o600)" in s, "vendors: the copy is made owner-only")

# ---- F0685: the day of a result
import kit_archmore as ka  # noqa: E402
day = lambda t: str(ka.result_day(t, ka.RESULT.search(t)))  # noqa: E731
ok(day("planned 2024-11-01, run 2025-03-04. Passed") == "2025-03-04" and day("planned 2024-11-01. Passed 2025-05-06") == "2025-05-06" and day("Passed, by the team") == "None",
   "trace: a result's day is the one by its verdict, not the first in the case", day("planned 2024-11-01, run 2025-03-04. Passed"))

# ---- F0305: a working connector whose tickets talk about errors
kw = module("kit-mcp-watch", k)
text = lambda s: {"content": [{"type": "text", "text": s}]}  # noqa: E731
kind = lambda r, ev="post": kw.classify(ev, {"tool_response": r, "error": r})[0]  # noqa: E731
quiet = [text("Fix login error: users get 401"), text('{"key": "OPS-1", "title": "Fix login error: users get 401"}'), text('{"error": null, "items": ["refresh token"]}'),
         {"error": None, "note": "refresh token failed"}, text('[{"title": "payments failed, please reconnect"}]')]
ok([kind(r) for r in quiet] == [None] * 5, "mcp-watch: a ticket about a login error isn't a lapsed sign-in", [kind(r) for r in quiet])
loud = [text("Error: 401 Unauthorized"), text("MCP error -32000: Connection closed"), text('{"error": "invalid_token", "message": "token expired"}'), text("Request failed with status code 401"), "Session not found"]
ok([kind(r) for r in loud] == ["sign-in", "stale", "sign-in", "sign-in", "stale"] and kind({"isError": True, "content": [{"type": "text", "text": "OPS: 401"}]}) == "sign-in",
   "mcp-watch: a bare error message still is", [kind(r) for r in loud])

# ---- F0912: more than 400 hits
import sqlite3  # noqa: E402
import kit_libsearch as kls  # noqa: E402
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE docs (id INTEGER PRIMARY KEY, path, collection, title, ext, mtime, tags, area, rel, status, kind)")
db.executemany("INSERT INTO docs VALUES (?,?,'c',?,'.docx',?,'','','','','')", [(i, f"/d/doc{i}.docx", f"Doc {i}", i) for i in range(1, 451)])
hits, total = kls.search({"collections": [{"name": "c"}]}, db, coll="c", limit=5, offset=440)
ok(total == 450 and len(hits) == 5, "library: every hit is counted, and the last page is there", (total, len(hits)))
db.close()

# ---- F0559: a call that came off the calendar
k = kit("touch")
kt = module("kit-touch", k)
kt.today = lambda: dt.date(2026, 12, 30)
data = {"people": [{"name": "Pat Doe", "every": 30, "planned": "2027-01-05"}, {"name": "Sam Roe", "every": 30, "planned": "2027-04-01"}]}
kt.load, kt.save = lambda: data, lambda d: None
kt.calendar_events = lambda a, b: []
with redirect_stdout(io.StringIO()):
    kt.cmd_scan([])
ok("planned" not in data["people"][0] and data["people"][1]["planned"] == "2027-04-01", "touch: a call taken off the calendar isn't planned; one past what was read is left", data)

# ---- F0613: a third item that's the same thing
k = kit("todo")
q = put(k / "QUEUE.md", "# Queue\n\n## Alex\n\n- [ ] **Alpha** (added 01-Dec-2026)\n  - Same as: Beta\n- [ ] **Beta** (added 01-Dec-2026)\n  - Same as: Alpha\n- [ ] **Gamma** (added 01-Dec-2026)\n"
        "- [ ] **Delta** (added 01-Dec-2026)\n\n## Kit\n\n## Waiting on others\n\n## Done\n")
run(k, "todo", "same", "3", "2")
r = run(k, "todo", "done", "1")
now = q.read_text(encoding="utf-8")
ok(all(f"- [x] **{x}**" in now for x in ("Alpha", "Beta", "Gamma")) and "- [ ] **Delta**" in now and now.count("- [ ]") == 1, "todo: everything said to be the same thing is finished with it", (r, now))

# ---- F0459, F0460: no fallback means none
kr = module("kit-run", k)
resolve = kr.kit_models.resolve_dispatch
prof = {"start": "home", "profile": "cl", "provider": {}, "provider_name": "claude", "model": "m", "source": "models.json agents -> fallback 'cl'", "notes": ["home may not take confidential"]}
put(k / "agents/planner.md", "---\nname: planner\ndescription: d\n---\nPlan.\n")
kr.kit_models.load, kr.kit_models.resolve_dispatch = lambda kit: {}, lambda cfg, **kw: dict(prof)
try:
    kr.run_agent("planner", "x", None, "confidential", no_fallback=True, kit=k)
    said = "ran"
except kr.Refused as e:
    said = str(e)
ok("home may not take" in said, "kit-run: --no-fallback holds for a profile from models.json", said)
prof.update(profile="home")
kept, asked = [], []


class Stop(Exception):
    pass


def tools(*a):
    kept.append(a[-1])
    raise Stop


kr.Tools = tools
for given, no in (("home", True), ("home", False), (None, True)):
    try:
        kr.run_agent("planner", "x", given, "internal", no_fallback=no, kit=k)
    except Stop:
        pass
kr.run_agent = lambda who, what, profile, *a, no_fallback, **kw: asked.append((profile, no_fallback))
for ask in kept:
    ask("helper", "y", 1)
ok(asked == [("home", True), (None, False), (None, True)], "kit-run: an agent it asks keeps to --no-fallback, and to the profile given with it", asked)
import kit_models  # noqa: E402
cfg = {"profiles": {"home": {"provider": "h", "model": "m"}, "cl": {"provider": "c", "model": "n"}}, "providers": {"h": {"kind": "openai"}, "c": {"kind": "anthropic"}}, "default_profile": "home", "_per_agent": {}}
real, kit_models.dispatch_refusal = kit_models.dispatch_refusal, lambda c, n, d: "no" if n == "home" else None
got = resolve(cfg)
kit_models.dispatch_refusal = real
ok(got["profile"] == "cl" and got.get("start") == "home", "models: a choice says where it started", got)

# ---- F0272, F0907: a work recording
import kit_lane as kl  # noqa: E402
audio = put(TMP / "lane/Budget call [work].m4a", "x")
kl.config, kl.choose = lambda kit=None: {}, lambda *a, **kw: (_ for _ in ()).throw(AssertionError("went on to a model"))
try:
    kl.transcribe(str(audio), "personal")
    said = ""
except (kl.Refused, AssertionError) as e:
    said = str(e)
ok("[work]" in said, "lane: a recording named [work] isn't transcribed as personal", said)
lane = module("kit-lane", kit("lanek"))
asked = []
lane.kl.transcribe = lambda a, who, **kw: asked.append(who) or {"text": "t", "model": "m", "seconds": 1}
quietly = argparse.Namespace(audio=str(audio), audience=None, language=None, out=None)
with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
    lane.cmd_transcribe(quietly)
    lane.cmd_transcribe(argparse.Namespace(**dict(vars(quietly), audio=str(put(TMP / "lane/memo.m4a", "x")))))
    rc = lane.cmd_transcribe(argparse.Namespace(**dict(vars(quietly), audience="personal")))
ok(asked == ["work", "personal"] and rc == 2, "lane: its name says whose it is, and --audience personal on it is refused", (asked, rc))

# ---- F0955: the address you allowed, and no other
k = kit("places")
run(k, "kit-privacy", "places", "allow", "example.org", "--why", "one API")
ok(run(k, "kit-privacy", "places", "check", "https://example.org/x")[0] == 0 and run(k, "kit-privacy", "places", "check", "https://api.example.org/x")[0] == 1,
   "places: a subdomain asks for itself")

# ---- F0465: what a sandbox's mark is worth
k = kit("sand")
put(k / ".kit-sandbox", {"made": "2026-12-30"})
other = TMP / "sand/other"
put(other / "record.md", "mine")
put(other / ".kit-sandbox", "")
r = [run(k, "kit-sandbox", "remove", d, "--yes") for d in (k, k.parent, other)]
put(k.parent / ".kit-sandbox", {"made": "2026-12-30"})
r.append(run(k, "kit-sandbox", "remove", k.parent, "--yes"))
ok(all(x[0] != 0 for x in r) and k.is_dir() and (other / "record.md").exists(), "sandbox: Kit's own folder, one that holds it, and one with an empty mark are never removed", r)
put(other / ".kit-sandbox", {"made": "2026-12-30T09:00:00", "day": "2026-12-30", "copied": []})
r = run(k, "kit-sandbox", "remove", other, "--yes")
ok(r[0] == 0 and not other.exists(), "sandbox: one it made is", r)

# ---- F0806: numbers on a call sheet
k = kit("cue")
card, ssn = "4111 1111 1111 " + "1111", "-".join(("123", "45", "6789"))
r = [run(k, "kit-touch", "cue", "Bank", "--ask", "Why?", *x) for x in (("--said", f"she read {card}"), ("--about", f"SSN {ssn}"), ("--ref", ssn), ("--promised", ssn.replace("-", " ")))]
ok(all(x[0] == 1 and "Social Security" in x[2] for x in r) and not list(k.rglob("call-*.html")), "cue: a card's or a Social Security number is refused wherever it's typed", r)
r = run(k, "kit-touch", "cue", "Bank", "--ask", "Why?", "--number", "+1 404 555 0100", "--ref", "CASE-20261", "--said", "call 404-555-0100 after 3")
ok(r[0] == 0, "cue: a phone number and a reference are fine", r)

# ---- F0020, F0019: answers with a dash, and a tracker that hangs
k = kit("answers", True)
put(TMP / "answers/lib/artifacts/orders/questions.md", "# Open questions: orders\n\n## Questions\n\n| Q-ID | Question | Source | Owner role | Asked | Due | Status | Answer | Answer source | Answer goes to | Answered by (role) | Answered |\n"
    + "|---" * 12 + "|\n| Q-001 | How much headroom? | IA | SRE | 01-Dec-2026 | | asked | | | | | |\n| Q-002 | Which flag? | IA | SRE | 01-Dec-2026 | | asked | | | | | |\n")
an = module("kit-answers", k)
folder = str(TMP / "answers/lib/artifacts/orders")
props = {"proposals": [{"n": n, "id": f"Q-00{n}", "answer": t, "source": "chat", "by": "SRE", "folder": folder, "project": "orders"} for n, t in ((1, "-5%"), (2, "-restart"))]}
saved = []
an.load, an.save = lambda: json.loads(json.dumps(props)), lambda d: saved.append(d)
os.environ.update(KIT_TODAY="2026-12-30", PYTHONUTF8="1")
real_run = subprocess.run


def hangs(cmd, **kw):
    if "Q-002" in cmd:
        raise subprocess.TimeoutExpired(cmd, 120)
    return real_run(cmd, **dict(kw, encoding="utf-8"))


an.subprocess = type("S", (), {"run": staticmethod(hangs), "TimeoutExpired": subprocess.TimeoutExpired})
out = io.StringIO()
with redirect_stdout(out):
    try:
        rc = an.cmd_apply(argparse.Namespace(ids=["all"], yes=True))
    except subprocess.TimeoutExpired:
        rc = "stopped"
ok(rc == 1 and "recorded A1" in out.getvalue() and "| -5% |" in (pathlib.Path(folder) / "questions.md").read_text(encoding="utf-8") and saved and [p["n"] for p in saved[0]["proposals"]] == [2],
   "answers: one that starts with a dash is recorded, and one that hangs doesn't keep the others on the list", (rc, out.getvalue(), saved))

# ---- F0218: a glossary table in a content control
kg = module("kit-glossary", k)
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
cell = lambda t: f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>"  # noqa: E731
table = f"<w:tbl><w:tr>{cell('Term')}{cell('Meaning')}</w:tr><w:tr>{cell('OLD')}{cell('gone')}</w:tr></w:tbl>"
body = f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Glossary</w:t></w:r></w:p><w:sdt><w:sdtPr/><w:sdtContent>{table}</w:sdtContent></w:sdt><w:p><w:r><w:t>End</w:t></w:r></w:p><w:sectPr/>'
styles = f'<w:styles {W}><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>'
src, dest = TMP / "g.docx", TMP / "g2.docx"
with zipfile.ZipFile(src, "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("word/styles.xml", styles)
    z.writestr("word/document.xml", f"<w:document {W}><w:body>{body}</w:body></w:document>")
kg.insert_docx(src, dest, [{"term": "KMS", "meaning": "Key service"}], "Glossary")
x = zipfile.ZipFile(dest).read("word/document.xml").decode("utf-8")
ok(x.count("<w:tbl>") == 1 and "KMS" in x and "OLD" not in x and x.index("KMS") < x.index("</w:sdtContent>"), "glossary: the table inside a content control is the one that's filled", x)

# ---- F0238: the lab, read without holding it
k = kit("lab")
lab = put(k / "homelab/lab.json", {"machines": [{"name": "Box", "services": [{"name": "s", "url": "http://127.0.0.1:9/v1", "kind": "openai"}]}]})
got = py(k, f"""import importlib.machinery, importlib.util, io, json, contextlib, argparse, kit_ledger
ld = importlib.machinery.SourceFileLoader("hl", {str(REPO / 'shared/bin/kit-homelab')!r}); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hl", ld)); ld.exec_module(m)
seen = []
def probe(svc, timeout):
    seen.append(kit_ledger.held(m.LAB)); d = json.loads(m.LAB.read_text()); d["machines"].append({{"name": "New"}}); m.LAB.write_text(json.dumps(d)); return False, [], "no answer"
m.probe = probe
with contextlib.redirect_stdout(io.StringIO()):
    m.cmd_list(argparse.Namespace(json=True)); seen.append(kit_ledger.held(m.LAB)); m.cmd_check(argparse.Namespace(name=None, timeout=1))
print(json.dumps([seen, json.loads(m.LAB.read_text())["machines"]]))""")
ok(isinstance(got, list) and got[0] == [False, False] and [m["name"] for m in got[1]] == ["Box", "New"] and got[1][0]["services"][0]["up"] is False and got[1][0]["services"][0].get("down_since"),
   "homelab: a list or a slow check doesn't hold the lab, and a machine added meanwhile stays", got)

put(lab, {"machines": [{"name": "Box", "speeds": [{"model": "m", "tps": 20, "on": "2026-12-01"}]}], "trials": []})
got = py(k, f"""import contextlib, importlib.machinery, importlib.util, io, json, kit_ledger, kit_labmore, kit_upkeepkit
ld = importlib.machinery.SourceFileLoader("hl", {str(REPO / 'shared/bin/kit-homelab')!r}); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hl", ld)); ld.exec_module(m)
real, seen = m.load, []
def load(*a, **kw):
    d = real(*a, **kw); seen.append(bool(kit_ledger.held(m.LAB))); return d
m.load = load
for fn in (kit_labmore.cmd_trials, kit_upkeepkit.cmd_best, kit_labmore.cmd_draw):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            fn(m, [])
    except (Exception, SystemExit):
        pass
print(json.dumps(seen))""")
ok(got == [False] * 3, "homelab: trials, best, and draw only read", got)

# ---- F0349: resuming after a hard pause
k = kit("pause")
kp = module("kit-pause", k)
kp.IS_MAC, kp.jobs = True, lambda: [pathlib.Path("/x/com.me.kit.morning.plist")]
kp.os = type("O", (), {"getuid": staticmethod(lambda: 501), "name": os.name})
ran = []
answer = {"bootstrap": 5, "print": 1}
kp.subprocess = type("S", (), {"run": staticmethod(lambda c, **kw: ran.append(c[1]) or type("R", (), {"returncode": answer[c[1]], "stderr": "Input/output error", "stdout": ""})())})
put(kp.MARKER, "an audit\n")
with redirect_stdout(io.StringIO()) as out:
    rc = kp.resume(True, False)
ok(rc == 0 and kp.MARKER.exists() and not ran and "still paused" in out.getvalue(), "pause: resume --hard without --yes changes nothing", out.getvalue())
with redirect_stdout(io.StringIO()) as out:
    rc = kp.resume(True, True)
ok(rc == 1 and "didn't load" in out.getvalue() and not kp.MARKER.exists(), "pause: a job that didn't load is said, with exit 1", (rc, out.getvalue()))
answer["print"] = 0
with redirect_stdout(io.StringIO()):
    rc = kp.resume(True, True)
ok(rc == 0, "pause: one that was loaded already isn't a failure")

# ---- F0664: two notes with one number
k = kit("about")
put(k / "memory/people/a.md", "- Likes tea in the morning\n")
put(k / "memory/people/b.md", "- Likes long walks\n")
got = py(k, """import contextlib, io, json, kit_aboutyou as a, kit_desk
a._id = lambda *x: "abcde"
try:
    a.cmd(["abcde", "changed"]); print(json.dumps("took one"))
except kit_desk.Fail as e:
    print(json.dumps(str(e)))""")
ok("2 notes have the number" in str(got) and "tea" in (k / "memory/people/a.md").read_text(encoding="utf-8"), "facts mine: a number two notes share changes neither", got)

# ---- F0724: a dashboard that wasn't delivered
got = py(kit("dash"), """import io, contextlib, json, types, kit_author_dashboard as d
from kit_author_base import Fail
d.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(returncode=1, stdout="", stderr="kit-library: the disk is full"))
try:
    with contextlib.redirect_stdout(io.StringIO()):
        rc = d.cmd_dashboard(["--deliver"])
    print(json.dumps(rc))
except Fail as e:
    print(json.dumps(str(e)))""")
ok("wasn't delivered" in str(got) and "disk is full" in str(got), "author: a dashboard that wasn't delivered says so", got)

# ---- F0794: a credential in a comment, and a line added above it
import kit_config as kc  # noqa: E402
tok = "ghp_" + "a" * 36
snap = kc.sanitize_text(f"# Audit\n- token {tok}\n- hours: 9\n")[0]
back = kc._merge_lines(snap, f"# Audit\n- a new line\n- token {tok}\n- hours: 10\n")
ok(back == f"# Audit\n- token {tok}\n- hours: 9\n", "config: a credential is put back though the lines moved", back.replace(tok, "TOKEN"))
two = kc._merge_lines(snap, f"- token {tok}\n- other {tok[:-1]}b\n")
ok(tok in two and tok[:-1] + "b" in two, "config: one added since isn't dropped")
k = kit("conf")
note = put(k / "memory/context/audit.md", f"# Audit\n- token {tok}\n- hours: 9\n")
sid = kc.snapshot(k, note="t")["id"]
note.write_text("# Audit\n- hours: 10\n", encoding="utf-8")
got = kc.plan_restore(k, sid)
ok(got["unplaced"] == ["memory/context/audit.md (1)"] and "add them yourself" in got["diff"], "config: one that's gone from the file is said", (got["unplaced"], got["diff"][-300:]))

# ---- F0847: a release zip with a drive in a name
import kit_extensions as kx  # noqa: E402
z = TMP / "rel.zip"
with zipfile.ZipFile(z, "w") as f:
    for n in ("k/shared/bin/kit-a", "k/shared/kit_daily.py", "k/shared/C:evil"):
        f.writestr(n, "x")
into = TMP / "rel"
into.mkdir()
ok(kx.shared_of(z, into) == into / "shared" and not [p for p in into.rglob("*") if "evil" in p.name], "extensions: a name with a colon in it isn't unpacked")

# ---- F0854: two things went wrong
import kit_formats as kf  # noqa: E402
k = kit("form")
put(k / "a.json", {"v": 1})


def stops(n):
    (k / "a.json").write_text('{"v": 9}', encoding="utf-8")
    raise OSError(28, "No space left on device")


try:
    kf._one(k, kf.Step(number=990, since="1.9.13", about="t", files=("a.json",), up=lambda t: '{"v": 2}\n', down=lambda t: t), "up", stops)
    said = ""
except kf.Fail as e:
    said = str(e)
ok("No space left" in said and "has changed since" in said, "formats: why it stopped and why it couldn't be put back are both said", said)

# ---- F0625: a draft whose piped words came late
if sys.platform == "darwin" and shutil.which("zsh"):
    s = (REPO / "platform/mac/mail/kitmail").read_text(encoding="utf-8")
    part = s[s.index('if [ "${1:-}" = "draft" ]; then\n  hasbody=0'):s.index("# inbox: the quick way first")]
    sh = put(TMP / "late.zsh", 'bodyf=""\n' + part + 'print -r -- "$@"\n')
    # the words are held back until it has answered, so a slow computer can't have them arrive in time
    p = subprocess.Popen(["zsh", str(sh), "draft", "--to", "a@example.com", "--subject", "Hi"], env=dict(os.environ, KITMAIL_STDIN_WAIT="0.3"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    late = subprocess.CompletedProcess(p.args, 0, p.stdout.read(), p.stderr.read())
    p.stdin.close()
    p.wait(30)
    fine = subprocess.run(["zsh", str(sh), "draft", "--to", "a@example.com", "--subject", "Hi"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    ok("has no body" in late.stderr and not fine.stderr, "kitmail: a draft that opens without the words piped to it says so", (late, fine))

# ---- F1649: the login check goes by the exit code
s = (REPO / "platform/windows/morning/preflight.ps1").read_text(encoding="utf-8")
ok("$rc -eq 0 -and $out -match" in s and '-match "RC=0"' not in s, "preflight: a login is fine by its exit code, not by words in the answer")

shutil.rmtree(TMP, ignore_errors=True)
print()
print("1.9.13 lows: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
