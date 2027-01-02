#!/usr/bin/env python3
"""The review's confirmed findings in the commands from kit-acronyms to kit-privacy (1.10.2), a case or more each, by command. Invented data in
throwaway Kits; the calendar and every model are fakes; no network.

Run: python3 tests/test_1102_fix1.py"""
import contextlib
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

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
import docfixtures as F  # noqa: E402

fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1102-")).resolve()
WIN = os.name == "nt"


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


K, LIB = TMP / "home/kit", TMP / "home/lib"
ART = LIB / "artifacts"
CONFIG = put(K / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\n')
put(K / "memory/context/library.md", f"- **Library root:** `{LIB.as_posix()}`\n")
ART.mkdir(parents=True)
for x in [x for x in os.environ if x.startswith("KIT_")] + ["XPC_SERVICE_NAME", "OUTLOOK_RETRY_WAITS"]:
    os.environ.pop(x, None)
os.environ.update(KIT_DIR=str(K), HOME=str(K.parent), USERPROFILE=str(K.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1",
                  PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True


def run(name, *a, stdin="", **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=dict(os.environ, **more), timeout=120,
                       input=stdin, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def module(name):
    ld = importlib.machinery.SourceFileLoader("f1_" + name.replace("-", "_"), str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    sys.modules[ld.name] = m
    ld.exec_module(m)
    return m


def said(fn, *a):
    """(what it gave or how it stopped, what it printed)"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            got = fn(*a)
        except BaseException as e:  # noqa: BLE001 - how it stops is what's looked at
            got = f"{type(e).__name__}: {e}"
    return got, out.getvalue()


def project(name, **files):
    for n, words in files.items():
        put(ART / name / "drafts" / n, words)
    return ART / name


def age(p, days):
    t = p.stat().st_mtime - days * 86400
    os.utime(p, (t, t))
    return p


# ---- kit-acronyms (90.2)
ac = module("kit-acronyms")
p = put(TMP / "a.md", "# Hosts\n\n| Item | Owner |\n|---|---|\n| VDI | owner: Sam |\n| KMS | v2 |\n\n## Acronyms\n\n| Short | Long |\n|---|---|\n| QZB | Quiet Zone Board |\n\n"
        "# Other\n\n| Acronym | Meaning |\n|---|---|\n| RKT | The desk upstairs |\n\n# Loose\n\n| KDS | Key Distribution Service |\n|---|---|\n\nThe RKT, the QZB and the KDS.\n")
got = {r["acronym"]: r for r in (lambda r: r["acronyms"] if isinstance(r, dict) else r)(ac.check(p)[0] if isinstance(ac.check(p), tuple) else ac.check(p))}
ok(got.get("VDI", {}).get("meaning") is None and "VDI" in got and "KMS" in got, "acronyms: first in an ordinary row is a use, and the next cell isn't its meaning", got)
ok([got[a]["meaning"] for a in ("QZB", "RKT", "KDS")] == ["Quiet Zone Board", "The desk upstairs", "Key Distribution Service"],
   "acronyms: a row that defines one still does, by its heading, its section, or its words", got)

# ---- kit-answers (93.3, 93.5)
an = module("kit-answers")
q = {"id": "Q-012", "project": "hub", "question": "Which region is the billing service deployed in?"}
ans = lambda s: [x[1] for x in an.find_answers(s, [q], "a mail")]  # noqa: E731
ok(ans("Q-012 the billing service is deployed in the East region") == ["the billing service is deployed in the East region"], "answers: a short answer in the question's words counts", ans("Q-012 the billing service is deployed in the East region"))
ok(not any(ans("Q-012 Which region is the billing service deployed in?")) and not any(ans("Q-012: billing service, which region deployed again?")), "answers: the question said again still doesn't")
ok(an._iso("05/Mar/24 2:15 PM") == dt.date(2024, 3, 5) and an._iso("2024-03-05 10:00") == dt.date(2024, 3, 5) and an._iso("soon") is None, "answers: Jira's own day is read")

# ---- kit-audit-export (98.3, 98.5)
ae = module("kit-audit-export")
put(K / "memory/context/compliance.md", "- **Control map:** `audit/map.md`\n")
put(K / "audit/map.md", "| x |\n")
lib_note = K / "memory/context/library.md"
note = lib_note.read_text(encoding="utf-8")
lib_note.write_text("none\n", encoding="utf-8")
seen = []
ae.load_control_map = lambda mp: (seen.append(mp), sys.exit("seen"))
said(ae.main, ["--controls", "--out", str(TMP / "pack0")])
lib_note.write_text(note, encoding="utf-8")
ok(seen == [K / "audit/map.md"], "audit-export: with no library, a relative control map is looked for in Kit's folder", seen)
ae.build = lambda *a: (put(TMP / "pack1/x.txt", "x"), [])[1]
ae.finish = lambda *a: None


class Full(zipfile.ZipFile):
    def write(self, *a, **k):
        raise OSError(28, "No space left on device")


real = zipfile.ZipFile
zipfile.ZipFile = Full
got = said(ae.main, ["--out", str(TMP / "pack1"), "--zip"])
zipfile.ZipFile = real
ok("the pack is made, but its zip isn't (No space" in str(got[0]) and (TMP / "pack1/x.txt").exists() and not (TMP / "pack1.zip").exists(), "audit-export: a zip that can't be written is said, and no part of it stays", got)

# ---- kit-cmdb (103.4)
good, broken = project("good"), project("broken")
for x in (good, broken):
    x.mkdir(parents=True, exist_ok=True)
put(good / "cmdb-counts.json", {"cites": [{"id": "C1", "label": "hosts", "count": 10, "query": "class=server", "as_of": "2026-01-01"}]})
put(broken / "cmdb-counts.json", "{")
cm = module("kit-cmdb")
looked = []
cm.check = lambda p_, snaps: looked.append(p_.name) or []
got = said(cm.cmd_brief, None)
ok(got[0] == 0 and looked == ["good"] and "CMDB counts [work]: can't read" in got[1], "cmdb: one damaged file is said, and the other projects are still checked", (got, looked))

# ---- kit-comments (104.4, 104.6)
W_ = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
hub = project("hub")
(hub / "drafts").mkdir(parents=True)
F.docx(hub / "drafts/Plan v1.docx", [("p", "Fine")])
put(hub / "drafts/Notes v1.docx", "not a zip")
rc, out, err = run("kit-comments", "harvest", "hub")
ok(rc == 0 and "from 1 document:" in out and "Notes v1.docx wasn't read" in err, "comments: a document that can't be read is named, and not counted", (out, err))
d = json.loads(run("kit-comments", "harvest", "hub", "--json")[1])
ok([pathlib.Path(x).name for x in d["unreadable"]] == ["Notes v1.docx"] and len(d["documents"]) == 1, "comments: and in the JSON", d)

# ---- kit-commitments (105.2)
import kit_commitments as kcm  # noqa: E402
co = module("kit-commitments")
kcm.session_messages, kcm.loose_ends = (lambda *a: []), (lambda m: [])
co.kc.new_proposals, wrote = (lambda f: ([], [], 0)), []
co.kc.write_pending = wrote.append
got = said(co.main, ["sweep", "--write", "--json"])
ok(json.loads(got[1])["written"] is False and not wrote, "commitments: nothing new, so nothing written, and the JSON says so", got)

# ---- kit-cooloff (107.4)
held = {"id": "C1", "held_at": "2026-12-29T09:00:00", "to": ["a@example.com"], "subject": "Re: the plan", "body": "Hello", "score": 5, "reasons": []}
box = K / ".install/state/cooloff"
put(box / "C1.json", held)
put(box / "C2.json", dict(held, id="C2", ready_at="2999-01-01T09:00:00"))
opened = put(TMP / "opened.py", "import pathlib, sys\npathlib.Path(sys.argv[1]).write_text('opened')\n")
mail = {"KIT_COOLOFF_KITMAIL": " ".join([sys.executable, str(opened), str(TMP / "opened.txt")])}
for bad, name in ((None, "none"), ("soon", "a word"), (5, "a number")):
    put(box / "C1.json", held if bad is None else dict(held, ready_at=bad))
    rc, out, err = run("kit-cooloff", "release", "C1", **mail)
    ok(rc == 1 and "a time its file doesn't say" in out and not (TMP / "opened.txt").exists() and (box / "C1.json").exists(), f"cooloff: a held draft whose time is {name} stays held", (rc, out, err))
rc, out, err = run("kit-cooloff", "list")
ok(rc == 0 and "C1" in out and "C2" in out and "ready to reread" not in out, "cooloff: and the list still lists them both", (out, err))
rc, out, err = run("kit-cooloff", "brief")
ok(rc == 0 and "2 still cooling (next" in out and "C1 has no time to be ready in the file, so it stays held" in out, "cooloff: the brief's line too", (out, err))

# ---- kit-cost (108.2, 108.4)
claude = TMP / "claude"
turns = [{"sessionId": "S", "timestamp": f"2026-12-08T12:{10 + i}:00Z", "entrypoint": "sdk-cli", "type": "assistant", "message": {
    "id": f"m{i}", "model": "claude-opus-5-5", "usage": {"input_tokens": 1000, "output_tokens": 0}, "content": [
        {"type": "tool_use", "id": f"t{i}", "name": "Write", "input": {"file_path": (ART / "hub/drafts" / n).as_posix(), "content": "x"}}]}}
    for i, n in enumerate(("Deck v2.md", "Deck v3.md", "Memo v1.md"))]
done = [{"sessionId": "S", "timestamp": "2026-12-08T12:20:00Z", "entrypoint": "sdk-cli", "type": "user", "message": {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}} for i in range(3)]
f = put(claude / "projects/-work/S.jsonl", "".join(json.dumps(x) + "\n" for x in turns + done))
stamp = dt.datetime(2026, 12, 8, 16).timestamp()
os.utime(f, (stamp, stamp))
put(K / ".install/logs/cost.jsonl", json.dumps({"date": "2026-12-02T07:00:00", "mode": "morning", "cost_usd": 0.6, "models": {
    "claude-opus-5-5": {"cost_usd": 0.015, "input_tokens": 1000, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0}}}) + "\n")
envc = {"CLAUDE_CONFIG_DIR": str(claude), "KIT_COST_TODAY": "2026-12-10"}
rows = {d["document"]: d for d in json.loads(run("kit-cost", "tasks", "--json", **envc)[1])["documents"]}
ok(rows["Deck"]["runs"] == 1 and rows["Deck"]["sessions"] == 1 and rows["Deck"]["versions"] == ["2", "3"], "cost: two versions in one run are one run", rows)
ok(rows["Deck"]["cost"] == rows["Memo"]["cost"] == 0.0225, "cost: and the document has one share of it", rows)
for month in ("2024-13", "foo", "2024-00"):
    rc, out, err = run("kit-cost", "tasks", "--month", month, **envc)
    ok(rc == 1 and "--month is like 2026-12" in err and "Traceback" not in err, f"cost: --month {month} is refused in words", err)

# ---- kit-cover (109.1, 109.2)
h = [["Version", "Review date", "Date", "Description"], ["1.2", "01-Jan-2026", "02-Nov-2026", "Draft"], ["1.3", "02-Jan-2026", "10-Dec-2026", "Fixes"]]
g = F.docx(TMP / "good.docx", [("title", "Hub IA"), ("p", "Version: 1.3"), ("p", "Date: 10-Dec-2026"), ("p", "Document History"), ("table", h), ("h1", "Purpose"), ("p", "Retire it.")],
           core={"title": "Hub IA", "version": "1.3"})
b = F.docx(TMP / "bad.docx", [("p", "x")])
cr = module("kit-cover")
whole = cr.check


def damaged(path):
    if path.name == "bad.docx":
        raise KeyError("word/document.xml")
    return whole(path)


cr.check = damaged
got = said(cr.main, [str(b), str(TMP / "gone.docx"), str(g)])
ok(got[0] == 2 and "can't read bad.docx" in got[1] and "no such file" in got[1] and "kit-cover: good.docx" in got[1], "cover: a file it can't read is named, and the rest are checked", got)
ok("the cover's date matches the newest Document History row (10-Dec-2026)" in run("kit-cover", g)[1], "cover: the column headed Date, not the review date before it", run("kit-cover", g))
got = said(cr.main, [str(b), "--json"])
ok(got[0] == 2 and got[1].count("\n") == 1, "cover: nothing read, nothing printed but why", got)

# ---- kit-coverage (110.4, 110.5)
cv = module("kit-coverage")
for cell, want in (("Advanced", 2), ("Stage 2 (Advanced)", 2), ("Advanced (2)", 2), ("Initial/Advanced", 1), ("to be agreed", None)):
    put(ART / "zt/standards/zt-zero-trust-v1.md", f"| Field | Value |\n|---|---|\n| Target stage | {cell} |\n\n| Area | Stage |\n|---|---|\n| Identity | Traditional |\n")
    got = cv.read_zt(ART / "zt")
    ok(got["target"] == (None if want is None else cv.ZT_NAMES[want]) and bool(got["below_target"]) == (want is not None),
       f"coverage: a target of \"{cell}\"", got)
got = said(cv.trend, LIB, "zt", 3, {"sbd": {"zt": {"last month": {}, "2026-13": {}}}})
ok(not isinstance(got[0], str), "coverage: a month typed wrong in the history is passed over", got)

# ---- kit-derive (115.3)
dv = module("kit-derive")
real_scratch = TMP / "state/m.json"
spec = {"path": put(TMP / "copy.docx", "x")}
dv.build, dv.state_path, dv.show_plan, dv.load_state = (lambda *a: (b"data", 0, 0)), (lambda m: real_scratch), (lambda r: None), (lambda m: {"copies": {}})
dv.plan = lambda *a: [{"copy": "team", "exists": True, "edited_since_push": [], "would_change": ["Design"], "would_add": [], "would_remove": [], "baseline": True}]


def slow(*a):
    raise subprocess.TimeoutExpired("kit-inplace", 600)


dv.inplace = slow
got = said(dv.cmd_push, TMP / "master.docx", {"team": spec}, None, True, False)
ok("TimeoutExpired" in str(got[0]) and (TMP / "state/scratch").is_dir() and not list((TMP / "state/scratch").iterdir()), "derive: no copy of the document is left behind when a step runs out of time", got)

# ---- kit-diaglint, kit-diagtext (116.2, 117.2, 117.3, 117.6)
dl = module("kit-diaglint")
fold = TMP / "diagrams"
put(fold / "one.xml", "<mxfile/>")
real_open = open


def shut(p_, *a, **k):
    if str(p_).endswith("one.xml"):
        raise PermissionError(13, "Permission denied")
    return real_open(p_, *a, **k)


dl.open = shut
ok([x.name for x in dl.gather([str(fold)])] == ["one.xml"], "diaglint: an .xml that can't be opened is on the list, where the read error is said", dl.gather([str(fold)]))
doc, bad = put(TMP / "doc.md", "# Design\n\nThe gateway.\n"), put(TMP / "bad.drawio", "<mxfile><diagram")
rc, out, err = run("kit-diagtext", doc, bad)
ok(rc and "can't read bad.drawio as a diagram" in out + err and "doc.md" not in out + err, "diagtext: a damaged diagram is the one that's blamed", (out, err))
rc, out, err = run("kit-diagtext", "manual", doc, bad)
ok(rc and "Traceback" not in err and "bad.drawio" in out + err, "diagtext: and in manual, with no traceback", (out, err))

# ---- the newest draft (117.6, 133.4)
pr = project("newest", **{"Hub IA v1.10.md": "x", "Hub IA v1.9.md": "x", "Hub GDS v0.2.md": "x", "Hub GDS v0.1.md": "x", "Loose.md": "x", "Loose v3.md": "x"})
dr = pr / "drafts"
for n, days in (("Hub IA v1.10.md", 9), ("Hub IA v1.9.md", 5), ("Hub GDS v0.2.md", 3), ("Hub GDS v0.1.md", 0), ("Loose.md", 6), ("Loose v3.md", 8)):
    age(dr / n, days)
ho, dg = module("kit-holes"), module("kit-diagtext")
ok([x.name for x in ho.documents([str(pr)])[0]] == ["Hub GDS v0.2.md", "Hub IA v1.10.md", "Loose.md"], "holes: the highest version, whatever time a copy gave an old one", ho.documents([str(pr)])[0])
ok(dg.newest_draft(pr).name == "Hub GDS v0.2.md", "diagtext: the document saved last, at its newest version", dg.newest_draft(pr))

# ---- kit-holes (133.5)
rc, out, err = run("kit-holes", "newest", "--json", "--write")
ok(json.loads(out)["total"] == 0 and "Saved: " in err and list((pr / "reviews").glob("*-holes-*.md")), "holes: --json --write saves the report, and says where beside the JSON", (out, err))

# ---- kit-docsite (120.3)
ds = module("kit-docsite")
site = TMP / "site"
put(site / "docs/index.md", "x")
ds.site_dir, ds.find_tool = (lambda x: site), (lambda: (None, None))
arg = type("A", (), {"dir": None, "json": True})
ok(json.loads(said(ds.cmd_status, arg)[1])["generated"] == 0, "docsite: no generated page, so none counted")
for n in ("docs/kit/index.md", "docs/kit/kit-readme.md", "docs/reference/glossary.md"):
    put(site / n, "x")
ok(json.loads(said(ds.cmd_status, arg)[1])["generated"] == 3, "docsite: and each of them once")

# ---- kit-exceptions (125.1, 125.2, 125.3)
reg = put(TMP / "reg/bad.md", "| Name | Policy |\n|---|---|\n| one | two |\n")
for a in (["exit"], ["exit", "EXC-0001"], ["propose-close", "EXC-0001"], ["due"]):
    rc, out, err = run("kit-exceptions", *a, "--register", reg)
    ok(rc and "has no table with ID and Expiry columns" in out + err, f"exceptions: {a[0]} on a register it can't read says so", (rc, out, err))
reg = put(TMP / "reg/good.md", "| ID | Policy and section | System or design | Status | Granted | Expiry | Approver (role) |\n|---|---|---|---|---|---|---|\n"
          "| EXC-0001 | Logging standard | DOC-1 | granted | 01-Jan-2026 | 01-Oct-2027 | risk lead |\n")
x = lambda *a: run("kit-exceptions", "exit", "EXC-0001", *a, "--register", reg)  # noqa: E731
x("--add", "TLS 1.0 endpoints = 0")
x("--met", "1", "--evidence", "scan 44")
listed = next(p for p in (TMP / "reg").rglob("EXC-0001.md"))
ok("Evidence: scan 44" in listed.read_text(encoding="utf-8"), "exceptions: met, with its evidence")
x("--unmet", "1")
text = listed.read_text(encoding="utf-8")
ok("- [ ] TLS" in text and "Evidence: (earlier evidence, from before it was reopened) scan 44" in text, "exceptions: reopened, the evidence is kept and said to be old", text)
x("--add", "every host on the patch")
ok(listed.read_text(encoding="utf-8").count("(earlier evidence") == 1 and json.loads(x("--json")[1])["conditions"][0]["evidence"] == "scan 44", "exceptions: said once, and read back as it was")
x("--met", "1", "--evidence", "scan 45")
ok("Evidence: scan 45" in listed.read_text(encoding="utf-8") and "earlier" not in listed.read_text(encoding="utf-8"), "exceptions: new evidence takes its place")

# ---- kit-expiry (126.4)
put(K / "expiry.json", {"items": [{"name": "Passport card", "expires": "15-Jan-2027", "every": "1y"}]})
rc, out, err = run("kit-expiry", "renewed", "Passport card")
ok(rc == 0 and "next 15-Jan-2028" in out, "expiry: a date typed by hand in another form is still read", (rc, out, err))

# ---- kit-facts (127.2, 127.3)
for n in ("0", "-1", "x"):
    rc, out, err = run("kit-facts", "library", "set", "Sites", "4", "--valid-days=" + n)
    ok(rc == 2 and "1 or more" in err and "expires" not in out, f"facts: --valid-days {n} is refused", (rc, out, err))
ok("expires 31-Dec-2026" in run("kit-facts", "library", "set", "Sites", "4", "--valid-days", "1")[1], "facts: and 1 is a day")

# ---- kit-feedback (128.4, 128.6)
fb = module("kit-feedback")
fb.load_people = lambda *a: {"people": [{"name": "Sam Poe"}]}
for code, want in (("import sys; sys.exit(1)", True), ("print('{')", True), ("print('[]')", False),
                   ("print('[{\"title\": \"1:1 Sam\", \"start\": \"2026-12-30T10:00:00\"}]')", False)):
    cal = put(TMP / "cal.py", code)
    fb.calendar_command = lambda kit: [sys.executable, str(cal)]
    fb.ONE_ON_ONE = __import__("re").compile("1:1")
    got = said(fb.cmd_brief, [])
    ok(("couldn't be checked: the calendar didn't answer" in got[1]) == want and got[0] == 0, f"feedback: the calendar gives {code[:20]!r}", got)
if not WIN:
    fb = module("kit-feedback")
    fb.DIR.mkdir(mode=0o700, exist_ok=True)
    (fb.DIR / "gone").symlink_to(TMP / "nowhere")
    got = said(fb.cmd_check, [])
    ok(got[0] == 0 and got[1].startswith("ok "), "feedback: a link to something gone doesn't stop the check", got)

# ---- kit-fitness (129.4)
ft = module("kit-fitness")
ok([ft.judge(t, v, "latency")[0] for t, v in (("<= 300 milliseconds", "280 ms"), ("<= 300 msec", "0.4 s"), ("<= 5 percent", "4%"), ("< 5%", "5 percent"))] == [True, False, True, False],
   "fitness: units in words", [ft.judge("<= 300 milliseconds", "280 ms", "latency")])

# ---- kit-glossary (130.5, 130.6)
gl = project("gloss", **{"One.md": "The Key Management Service (KMS) is here.\n"})
put(gl / "drafts/Two.docx", "not a zip")
rc, out, err = run("kit-glossary", "build", "gloss")
ok("Couldn't read: " in out and "Two.docx" in out and "add KMS" in out, "glossary: build names what it couldn't read", (out, err))
put(gl / "glossary.md", "# Glossary: gloss\n\n| Term | Meaning | Also written | Avoid | Source |\n|---|---|---|---|---|\n| KMS | Key Management Service | | | |\n")
ok("nothing new to add from 1 document\n" in run("kit-glossary", "build", "gloss")[1], "glossary: and doesn't count it", run("kit-glossary", "build", "gloss"))
gm = module("kit-glossary")
gm.MOST = 1
with contextlib.redirect_stderr(io.StringIO()):
    res = gm.check(gl)
ok(res["not_checked"] == 1 and "Not checked: 1 more document;" in gm.render(res) and "the documents it read use the terms" in gm.render(res), "glossary: check says how many it didn't read", gm.render(res))

# ---- kit-golive (131.5, 131.6)
go = module("kit-golive")
at = lambda s: dt.datetime.fromisoformat(s)  # noqa: E731
for text, near, want in (("23:50", "2027-01-17 00:10", "2027-01-16 23:50"), ("00:20", "2027-01-16 23:50", "2027-01-17 00:20"), ("08:00", "2027-01-17 00:10", "2027-01-17 08:00"),
                         ("22:05", "2027-01-16 22:00", "2027-01-16 22:05")):
    ok(go.stamp(text, at(near)) == at(want), f"golive: {text} after {near[11:]}", go.stamp(text, at(near)))
rb = put(TMP / "book.md", "# Cutover\n\n1. Stop the feeds - 15m, rollback 10m\n2. Move the data - 30m, rollback 20m\n")
rc, out, err = run("kit-golive", "tabletop", rb, "--seed", "abc")
ok(rc and "--seed is a whole number" in out + err, "golive: a seed that isn't a number is refused", (rc, out, err))
ok(run("kit-golive", "tabletop", rb, "--seed", "-7")[0] == 0, "golive: and a number isn't")

# ---- kit-hooks (134.1)
hk = module("kit-hooks")
put(K / "hooks/slow.py", "")
hk.hooks = lambda: [K / "hooks/slow.py"]
row = lambda status, ms: {"hook": "slow.py", "status": status, "run_ms": ms, "rc": 3, "at": "2026-12-29T07:00:00"}  # noqa: E731
for rows, want in (([row("failed", 99000)] * 7, ["failing"]), ([row("ok", 99000)] * 7, ["over"]), ([row("failed", 10)] * 7, ["failing"]), ([row("ok", 10)] * 7, [])):
    hk.runs = lambda days=None, r=rows: r
    ok([k for k, _n, _l in hk.findings()] == want, f"hooks: {rows[0]['status']} in {rows[0]['run_ms']} ms", hk.findings())

# ---- kit-inplace (137.2, 137.3, 137.4, 138.5)
ip = module("kit-inplace")
os.environ["KIT_INPLACE_STATE"] = str(TMP / "inplace")
doc = F.docx(TMP / "lib2/Hub.docx", [("p", "Version: 1.2")]) if (TMP / "lib2").mkdir() is None else None
ns = lambda **k: type("A", (), dict({"file": str(doc), "version": None, "json": True}, **k))  # noqa: E731


def full(*a, **k):
    pathlib.Path(a[1]).write_bytes(b"half")
    raise OSError(28, "No space left on device")


copy2, copyfile = shutil.copy2, shutil.copyfile
shutil.copy2 = full
got = said(ip.cmd_begin, ns())
shutil.copy2 = copy2
ok(str(got[0]).startswith("Refused: Hub.docx: no archive copy could be made") and not list((TMP / "lib2").rglob("*.kit-partial")), "inplace: begin on a full disk refuses in words, with no part left", got)
ok(said(ip.cmd_begin, ns())[0][0] == 0, "inplace: begun")
new = F.docx(TMP / "new.docx", [("p", "Version: 1.2.0")])
was = doc.read_bytes()
shutil.copyfile = full
got = said(ip.cmd_write, ns(src=str(new)))
shutil.copyfile = copyfile
ok("wasn't touched" in str(got[0]) and str(got[0]).startswith("Refused") and doc.read_bytes() == was, "inplace: with no room for the copy, the document isn't touched", got)
ok(said(ip.cmd_write, ns(src=str(new)))[0][0] == 0 and "version inside the document is still 1.2.0" in str(said(ip.cmd_check, ns())[0]), "inplace: 1.2 to 1.2.0 is no bump", said(ip.cmd_check, ns()))

# ---- kit-lane (138.2)
ln = module("kit-lane")
ln.kl.run = lambda *a, **k: {"text": "the answer", "lane": "home", "model": "m", "seconds": 1}
got = said(ln.main, ["run", "summarize", "--input", str(put(TMP / "in.txt", "words")), "--audience", "work", "--json", "--out", str(TMP / "answer.txt")])
if got[1].startswith("{"):
    ok(json.loads(got[1])["out"] == str(TMP / "answer.txt") and (TMP / "answer.txt").read_text(encoding="utf-8") == "the answer\n", "lane: --json says where the answer went", got)
else:
    ok(False, "lane: the run", got)

# ---- kit-legibility (139.1, 139.2, 139.3)
lg = module("kit-legibility")
svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 300">{}<text x="1" y="1" {}>Gateway</text></svg>'
for name, more, attr, want in (("a comment, and a rule nothing uses", "<!-- font-size: 4px --><style>.old{font-size:3px} .b, #c {font-size:2px}</style><metadata>font-size:1px</metadata>", 'font-size="12"', 12),
                               ("a rule in use", "<style>/* .x{font-size:1px} */ .a{font-size:5px}</style>", 'class="a b"', 5), ("a style of its own", "", 'style="font-size:9px"', 9),
                               ("a rule for every text", "<style>text{font-size:8px}</style>", "", 8), ("no size at all", "", "", 16)):
    got = lg.svg_measure(svg.format(more, attr))
    ok(got and got["min_font"] == want, f"legibility: {name}", got)
import struct  # noqa: E402
import zlib  # noqa: E402
chunk = lambda t, d_: struct.pack(">I", len(d_)) + t + d_ + struct.pack(">I", zlib.crc32(t + d_))  # noqa: E731
pic = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 800, 400, 8, 2, 0, 0, 0)) + chunk(b"tEXt", b"Comment\x00made from <svg") + chunk(b"IDAT", b"") + chunk(b"IEND", b"")
got = lg.measure(pic, "image1.png", 468, 9)
ok(got["kind"] == "PNG" and got["status"] == "estimated", "legibility: a PNG that mentions <svg is a PNG", got)
cell = '<mxfile><diagram><mxGraphModel><root><mxCell id="2" vertex="1" style="fontSize=20" value="&lt;span style=&quot;font-size:{}&quot;&gt;Gate&lt;/span&gt;"><mxGeometry x="0" y="0" width="100" height="40"/></mxCell></root></mxGraphModel></diagram></mxfile>'
ok([lg.drawio_measure(lg.mxfile_models(cell.format(s)))[0] for s in ("0.5em", "50%", "8px", "2em")] == [10, 10, 8, 20], "legibility: a draw.io label's em and % are of its cell's size")

# ---- kit-letter (140.1)
letter = put(TMP / "letter.md", "---\nto: Pat\n---\n\nDear Pat,\n\nThank you.\n")
rc, out, err = run("kit-letter", "build", letter, "--out", TMP / "nowhere/l.docx")
ok(rc == 1 and "couldn't write" in err and "Traceback" not in err, "letter: a folder that isn't there is said", (rc, out, err))

# ---- kit-lifecycle (140.3)
lc = module("kit-lifecycle")
eol = put(TMP / "eol.json", [{"product": "Java", "cycle": None, "eol": "2024-12-01"}, {"product": "Go", "version": "1.2"}, {"product": "Zed", "cycle": 0}])
ok([e["cycle"] for e in lc.load_eol(eol)] == ["", "1.2", "0"], "lifecycle: a null cycle is none", lc.load_eol(eol))

# ---- kit-meals (142.2)
me = module("kit-meals")
need = lambda t: {"thing": t, "aisle": "produce", "n": None, "unit": ""}  # noqa: E731
d = {"meals": [{"name": "Soup", "needs": [need("onions"), need("rice")]}, {"name": "Stew", "needs": [need("onion"), need("black bean")]}],
     "plan": {"2026-12-30": {"what": "Soup"}, "2026-12-31": {"what": "Stew"}}, "have": [], "opened": []}
me.load = lambda *a: d
me.desk.save = lambda *a: None
got = said(me.cmd_have, ["onion, Black beans, eggs"])
ok("Left off the list: onion, black beans. Not on this week's list: eggs" in got[1] and me.groceries(d) == {"produce": [("rice", "", ["Soup"])]}, "meals: what you have counts whether it's one or several", (got, me.groceries(d)))

# ---- kit-mcp-watch (142.3, 142.4)
hook = lambda when: run("kit-mcp-watch", "fail", stdin=json.dumps({"session_id": "S", "tool_name": "mcp__notes__get", "error": "Not connected"}), KIT_NOW=when, UNTRUSTED_LABELS="off")  # noqa: E731
first, back = hook("2026-12-30T09:00:00")[1], hook("2026-12-30T08:10:00")[1]
ok("stale" in first and "stale" in back, "mcp-watch: a clock set back doesn't quiet the next warning", (first, back))
ok("stale" not in hook("2026-12-30T08:20:00")[1], "mcp-watch: ten minutes later is still quiet")
ok("open about 9 hours" in hook("2026-12-30T17:20:00")[1], "mcp-watch: and the session's age counts from then")

# ---- kit-meetload (144.6)
ml = module("kit-meetload")
ev = lambda day, a, b: {"title": "Ledger review", "s": dt.datetime(2026, 12, day, a), "e": dt.datetime(2026, 12, day, b)}  # noqa: E731
wh = ml.working_hours() if "working_hours" in dir(ml) else None
start, end = dt.date(2026, 12, 7), dt.date(2026, 12, 14)
pro = {"ledger": {"titles": ["Ledger"], "priority": "", "rank": None, "numbers": []}}
sat = ml.time_map([ev(12, 9, 17)], [], start, end, "work", wh, pro, [])
ok(sat["projects"][0]["hours"] == 8 and sat["projects"][0]["share"] == 0 and "in" not in sat["projects"][0], "meetload: a Saturday isn't a share of working hours", sat)
both = ml.time_map([ev(8, 10, 12), ev(12, 9, 17)], [], start, end, "work", wh, pro, [])
ok(both["projects"][0]["share"] == round(200 / both["working_hours"]), "meetload: a Tuesday is", both)

# ---- kit-metrics (145.3)
mt = module("kit-metrics")
mt.read_json_lines = lambda p_: [{"cost_usd": "lots", "date": "2026-12-01"}, {"cost_usd": 2, "date": "2026-12-02"}]
ok(said(mt.cost)[0]["by_month"] == {"2026-12": 2}, "metrics: a cost that isn't a number is no cost, and the page is still made", said(mt.cost))

# ---- kit-onepager (146.4)
op = module("kit-onepager")
rows = ["| Risk | Impact |", "|---|---|", "| One | Workflow stops |", "| Two | Very low |", "| Three | High-impact outage |", "| Four | Low |"]
lines = next((x for x in (rows, [op.__dict__["Line"](r) for r in rows] if "Line" in op.__dict__ else rows)), rows)
got = said(op.top_risks, lines, 4)[0]
ok([r.split(";")[0] for r in got] == ["Three", "Four", "Two", "One"], "onepager: a rating is a word of its own, not letters in another", got)

# ---- kit-outlook (147.4)
ou = module("kit-outlook")
for raw, want in (("30s 90s", ou.DEFAULT_WAITS), ("5 x 10", [5, 10]), ("", []), ("0", [0]), (None, ou.DEFAULT_WAITS)):
    ou.setting = lambda name, default=None, r=raw: r
    ok(ou.waits() == want, f"outlook: retry waits of {raw!r}", ou.waits())

# ---- kit-patterns (147.5)
pa = module("kit-patterns")
pa.approval = lambda p_: None
src1 = project("stream", **{"Stream GDS v1.md": "the design"}) / "drafts/Stream GDS v1.md"
spare = put(LIB / "published/Stream GDS v1.md", "the design")
card = {"name": "stream", "source": str(src1), "kind": "GDS", "version": "1", "tags": [], "fields": {}}
for how in ("new", "old"):
    src1.write_text("the design", encoding="utf-8")
    words = pa.render(card, None, pa.sha256(src1))
    ok("| Source file | artifacts/stream/drafts/Stream GDS v1.md |" in words, "patterns: a new card says which file it's from", words[:400])
    put(pa.folder() / "stream.md", words if how == "new" else "\n".join(x for x in words.splitlines() if "Source file" not in x))
    arg = type("A", (), {"json": True})
    ok(said(pa.cmd_check, arg)[1].strip() == "[]", f"patterns: a {how} card that matches", said(pa.cmd_check, arg))
    src1.write_text("another design", encoding="utf-8")
    ok("has changed since" in said(pa.cmd_check, arg)[1], f"patterns: a {how} card whose source changed, with an untouched copy elsewhere", said(pa.cmd_check, arg))

# ---- kit-precedent (150.3)
pc = module("kit-precedent")
base = {"number": "", "title": "Payments design", "kind": "", "version": "", "date": "", "status": "", "project": "", "note": "", "text": "x", "path": "", "source": "s", "superseded": False}


def old_ones(*rows):
    got = pc.merge([dict(base, number=f"DOC-{i}", **r) for i, r in enumerate(rows, 1)])
    return [d["number"] for d in got if d["superseded"]]


ok(old_ones({"date": "2026-10-05"}, {"version": "0.3", "date": "2025-01-05"}) == ["DOC-2"], "precedent: an old draft with a number doesn't supersede a later document with none")
ok(old_ones({"version": "1.0", "date": "2026-10-05"}, {"version": "1.2", "date": "2025-01-05"}) == ["DOC-1"], "precedent: two versions still go by version")
ok(old_ones({}, {"version": "0.3", "date": "2025-01-05"}) == [], "precedent: with nothing to compare, neither is called old")

# ---- kit-precheck (150.4, 150.5)
pk = module("kit-precheck")
pj = project("pre", **{"Hub GDS v1.md": "x"})
for code, out, want in ((2, "kit-holes: Hub.docx can't be read: Unreadable: x", "unavailable"), (1, "kit-holes: can't read Hub.docx: a part of it is damaged", "unavailable"),
                        (2, "kit-holes: no template to compare with", "skipped"), (1, "kit-holes: 2 to fix\n  - \"the log can't be read at night\" has no owner", "fix"), (0, "", "pass")):
    pk.run = lambda args, c=code, o=out: (c, o)
    got = {r["check"]: r for r in pk.precheck(pj, pj / "drafts/Hub GDS v1.md", "GDS", None)}["holes"]
    ok(got["result"] == ("fix" if want == "fix" else want), f"precheck: exit {code}, {out[:40]!r}", got)
pk = module("kit-precheck")
bad = put(pj / "drafts/Broken GDS v2.docx", "not a zip")
d = json.loads(run("kit-precheck", "pre", bad.name, "--json")[1])
ok({c["check"]: c["result"] for c in d["checks"] if c["check"] in ("holes", "acronyms", "reading")} == dict.fromkeys(("holes", "acronyms", "reading"), "unavailable")
   and not d["ready_for_review"], "precheck: a draft nothing can read isn't checked, and isn't ready", d)

# ---- kit-preview (151.2, 151.4)
pv = module("kit-preview")
import kit_claude  # noqa: E402
asked = []
kit_claude.ask_claude = lambda *a, **k: (asked.append(k), (0, "# Brief\n- a\n"))[1]
put(K / ".install/shared/morning/prompt.md", "Read QUEUE.md.\n")
put(K / "QUEUE.md", "# Queue\n")
got = said(pv.cmd_prompt, type("A", (), {"run": "morning", "against": None, "with_": str(put(TMP / "p.md", "Read QUEUE.md, changed.\n")), "model": None, "yes": True}))
ok(len(asked) == 2 and all(tuple(k["extra_args"]) == ("--setting-sources", "project,local") and "Read(~/Documents/**)" in k["deny"] and "Bash" in k["deny"] for k in asked),
   "preview: your own allow rules don't load, and your folders are closed", (got, asked))
trial = lambda i: {"id": i, "changes": {"X": "1"}, "desks": [], "until": "2027-01-05", "days": 7}  # noqa: E731
saved, ran = [], []
pv.TRIALS = put(TMP / "trials.json", "{}")
pv.load, pv.save = (lambda: {"trials": [trial("V1"), trial("V2")]}), saved.append


def compare(t):
    ran.append(t["id"])
    if t["id"] == "V1":
        raise OSError(28, "No space left on device")
    return ""


pv.compare = compare
got = said(pv.cmd_brief, None)
ok(got[0] == 0 and ran == ["V1", "V2"] and "2026-12-30 couldn't be compared" in saved[0]["trials"][0]["left_out"], "preview: one trial's bad day is noted, and the next still runs", (got, ran, saved))

# ---- kit-principles (152.1, 152.2)
adr = LIB / "decisions"
put(adr / "ADR-0001-keep.md", "# Keep it\n\nDate: 2026-12-01\n")
pp = module("kit-principles")
none = type("A", (), {"adr": "ADR-0001", "applies": None, "waives": None, "why": None})
got = said(pp.cmd_tag, adr, none)
ok("nothing to tag ADR-0001 with" in str(got[0]) and not (adr / "principles-ledger.json").exists(), "principles: nothing to tag with, nothing saved", got)
put(adr / "principles-ledger.json", {"adrs": {"ADR-0001": {"applies": ["P2", "Px"], "waives": ["P10", "P9"]}}})
got = said(pp.merged, adr)
ok(got[0]["ADR-0001"]["tags"]["applies"] == ["P2"] and got[0]["ADR-0001"]["tags"]["waives"] == ["P9", "P10"] and "Px" in got[1], "principles: an entry that isn't a number is passed over, and said", got)

# ---- kit-privacy (153.2)
(K.parent / "other").mkdir()
(K / "hobby").mkdir()
for place in ("../other", "hobby/../../other", ".", "hobby/.."):
    rc, out, err = run("kit-privacy", "declare", place, "private")
    ok(rc == 1 and "isn't a place inside Kit's folder" in out and not (K / ".install/privacy.json").exists(), f"privacy: {place} can't be declared", (rc, out, err))
ok(run("kit-privacy", "declare", "hobby/", "private")[0] == 0 and "hobby" in json.loads((K / ".install/privacy.json").read_text(encoding="utf-8"))["folders"], "privacy: a folder of Kit's can")

# ---- kit-bundle (100.2)
bu = module("kit-bundle")
ready = put(TMP / "ready.docx", "same")
copies = [put(TMP / f"c{i}.docx", "same") for i in (1, 2)]
rows = [{"name": p_.name, "path": str(p_), "action": "in place", "kind": "a Word document", "content": str(ready), "ino": i, "doc_id": None, "version": "1", "blocker": None,
         "begun": True, "archive": None} for i, p_ in enumerate(copies)]
bu.ip.cmd_write = lambda a_: None
bu.ip.doc_id = lambda p_: None
bu.describe = lambda p_: {"ino": 0, "doc_id": None, "sha256": bu.ip.sha256(pathlib.Path(p_)), "version": "2", "version_from": "x", "size": 4}
bu.append_log = lambda pl, r: None
got = said(bu.publish, {"version": "2", "source": {"path": str(ready), "sha256": "y"}, "pdf": None, "rows": rows})
ok(got[0] == (1, "1 of 2 published. Written, but it doesn't check out: c2.docx (see its line above)"), "bundle: a copy that changed isn't counted as published", got)

shutil.rmtree(TMP, ignore_errors=True)
print()
print("1.10.2, first list: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
