#!/usr/bin/env python3
"""The overnight findings in the shared commands, first lot (item 200), that held up: records that can't be read, partial answers, dates and
names. Invented data in throwaway Kits; the network, the clock's sleep, and kitmail are fakes; no model.

Run: python3 tests/test_1110_night_cmd1.py"""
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
from contextlib import redirect_stderr, redirect_stdout

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
os.environ.pop("XPC_SERVICE_NAME", None)
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-cmd1-")).resolve()
LIB = TMP / "lib"


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


def fails_as(fn, *kinds):
    """What FN said when it raised one of KINDS, else None."""
    try:
        fn()
    except kinds as e:
        return str(e) or type(e).__name__
    except Exception:  # noqa: BLE001 - some other way of stopping isn't the one asked for
        return None
    return None


K = TMP / "home/kit"
put(K / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\n')
put(K / "memory/context/library.md", f"- **Library root:** `{LIB.as_posix()}`\n")
(LIB / "artifacts").mkdir(parents=True)
ENV = {x: v for x, v in os.environ.items() if not x.startswith("KIT_")}
ENV.update(KIT_DIR=str(K), HOME=str(K.parent), USERPROFILE=str(K.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1",
           PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(REPO / "shared"))
for k in [k for k in os.environ if k.startswith("KIT_")]:
    del os.environ[k]
os.environ.update({k: ENV[k] for k in ("KIT_DIR", "HOME", "USERPROFILE", "KIT_TODAY", "KIT_NOW")})


def run(name, *a, **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=dict(ENV, **more), timeout=120,
                       stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def module(name):
    ld = importlib.machinery.SourceFileLoader("n1_" + name.replace("-", "_"), str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


def quiet(fn, *a, **k):
    o, e = io.StringIO(), io.StringIO()
    with redirect_stdout(o), redirect_stderr(e):
        try:
            rc = fn(*a, **k)
        except SystemExit as x:
            rc = x.code
        except Exception as x:  # noqa: BLE001 - a stack of code is what several of these used to end in
            rc = f"CRASH {type(x).__name__}: {x}"
    return rc, o.getvalue(), e.getvalue()


# ---- records that are there and can't be read: said, and kept as they are
D = LIB / "decisions"
put(K / "memory/context/decisions.md", "- **Folder:** `decisions/`\n")
put(D / "ADR-0001-use-one-queue.md", "# ADR-0001: Use one queue\n\nStatus: accepted\nDate: 01-Dec-2026\n")
led = put(D / "principles-ledger.json", '{"adrs": {"ADR-0009": {"applies": ["P1"]}')
rc, out, err = run("kit-principles", "tag", "ADR-0001", "--applies", "P1")
ok(rc and "can't be read" in err and led.read_text(encoding="utf-8").startswith('{"adrs": {"ADR-0009"'), "kit-principles: a tag doesn't write over a ledger it can't read", (rc, out, err))

SNAP = put(K / ".install/cache/tickets-snapshot.json", '{"checked": "2026-12-29", "tickets": {"INC1": ')
put(K / "briefs/tickets-today.json", [])
rc, out, err = run("kit-tickets", "diff")
ok("can't be read" in out and SNAP.read_text(encoding="utf-8").endswith('{"INC1": '), "kit-tickets: an unreadable last check isn't a first check, and is kept", (rc, out, err))

ti = module("kit-tradeinsights")
put(ti.SETUPS_FILE, '{"trades": {"2026-12-01 10:15": "fade"},')
rc, out, err = run("kit-tradeinsights", "conditions", "2026-12-14", "trend")
ok(rc and "2026-12-01" in ti.SETUPS_FILE.read_text(encoding="utf-8"), "kit-tradeinsights: a day's conditions don't write over tags it can't read", (rc, out, err))

q = module("kit-questions")
P = LIB / "artifacts/atlas"
HEAD = "# Open questions: atlas\n\n## Questions\n\n| " + " | ".join(q.COLS) + " |\n|" + "---|" * len(q.COLS) + "\n"
ROW = "| Q-001 | Which port? | ia.md | DBA team |  |  | open |  |  |  |  |  |\n"
qf = put(P / "questions.md", HEAD + ROW + "| new | Who owns the backups? | call | Ops |  |  | open |  |  |  |  |  |\n")
rc, out, err = run("kit-questions", "answer", "Q-001", "1433", "--source", "the DBA team", "--project", "atlas", "--write")
ok(rc and "Who owns the backups?" in qf.read_text(encoding="utf-8"), "kit-questions: a row typed in without a Q-ID isn't dropped by the next save", (rc, out, err))
qf.write_bytes((HEAD + ROW).encode("utf-8") + b"| Q-\xff02 | Who signs? | call | Ops |  |  | open |  |  |  |  |  |\n")
rc, out, err = run("kit-questions", "answer", "Q-001", "1433", "--source", "the DBA team", "--project", "atlas", "--write")
ok(rc and b"Who signs?" in qf.read_bytes(), "kit-questions: a tracker with bytes that aren't text stops the command", (rc, out, err))
put(qf, HEAD + ROW.replace("DBA team", "unassigned"))
rc, out, err = run("kit-questions", "answer", "Q-001", "1433", "--source", "a call", "--project", "atlas", "--write")
ok(rc == 0 and "unassigned" not in run("kit-questions", "map")[1] and "1433" in qf.read_text(encoding="utf-8"), "kit-questions: \"unassigned\" isn't a role that answers", (rc, out, err))

fb = module("kit-feedback")
quiet(fb.ensure)
put(fb.NOTES, '{"id": 1, "who": "Sam"}\n{"id": 2, "who": "Sa\n')
rc, out, err = quiet(fb.save_notes, [{"id": 1, "who": "Sam"}, {"id": 3, "who": "Lee"}])
got = fb.NOTES.read_text(encoding="utf-8")
ok('"id": 3' in got and '{"id": 2, "who": "Sa' in got and "can't be read" in err, "kit-feedback: a line it can't read is kept by a save", (rc, got, err))

dj = module("kit-decision-journal")
put(dj.JOURNAL, "# Decisions\n\n## Something I typed myself\n\nwords that matter\n")
rc, out, err = quiet(dj.main, ["add", "Move the queue", "--chose", "one\n## two", "--option", "two", "--why", "cost", "--expect", "less", "--confidence", "70", "--look-back", "6m", "--write"])
ok(rc and "words that matter" in dj.JOURNAL.read_text(encoding="utf-8"), "kit-decision-journal: a heading it can't read stops the save", (rc, out, err))

ip = module("kit-inplace")
rec = ip.record_path(TMP / "plan.docx")
put(rec, "{")
got = fails_as(lambda: ip.load_record(TMP / "plan.docx"), ip.Refused)
ok(got and "begin" in got, "kit-inplace: a record it can't read is said, with what to run", got)
rc, out, err = run("kit-inplace", "status")
ok("Traceback" not in err and "can't be read" in err, "kit-inplace status: one bad record doesn't hide the others", (rc, out, err))

bu = module("kit-bundle")
put(bu.LOG, '{"at": "2026-12-01T09:00:00", "source": "plan.docx", "version": "1.0", "copies": []}\n{"at": "2026-12-0')
rc, out, err = run("kit-bundle", "log")
ok("can't be read" in err and "plan.docx 1.0" in out, "kit-bundle log: a line cut short is said, not all of them hidden", (rc, out, err))

rm = module("kit-roadmap")
put(TMP / "radar/lifecycle/summary.json", "[1")
rc, out, err = quiet(rm.from_lifecycle, TMP / "radar")
ok(rc == [] and "can't be read" in err, "kit-roadmap: a lifecycle summary it can't read is said", (rc, err))

sh = module("kit-stakeholders")
put(P / "raci.md", f"{sh.RACI_MARK}\n<!-- kit-stakeholders drafted {{\"x\": -->\n\n| Deliverable | Sponsor |\n|---|---|\n| Design approval | A |\n")
rc, out, err = quiet(sh.recorded_raci, P)
ok(rc == [] and "can't be read" in err, "kit-stakeholders: a damaged record of what was drafted is said", (rc, err))

sp = module("kit-sysprofile")
for words in ("null", '["server-01", {"name": "Orion"}]'):
    inv = put(TMP / "inventory.json", words)
    rc, out, err = quiet(sp.inventory_hits, inv, sp.matcher(["Orion"]), TMP)
    ok(isinstance(rc, list) and len(rc) == ("Orion" in words), f"kit-sysprofile: an inventory of {words[:12]} doesn't stop the profile", rc)

ex = module("kit-exceptions")
rc, out, err = run("kit-exceptions", "due", "--register", put(TMP / "register.md", "# Exceptions\n\nnothing in a table\n"))
ok(rc and "table" in out + err, "kit-exceptions due: a register with no table isn't \"nothing due\"", (rc, out, err))

# ---- an answer that didn't come, or came in part
sb = module("kit-sandbox")
os.environ["KIT_DOCS_DIR"] = "/elsewhere"
got = sb.env_for(TMP, {"day": "2026-12-30"})
del os.environ["KIT_DOCS_DIR"]
ok("KIT_DOCS_DIR" not in got and got["KIT_DIR"] == str(TMP), "kit-sandbox: this shell's other Kit folders don't reach the sandbox")
real = sb.subprocess.run
sb.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Traceback\nOSError: no config")
got = fails_as(lambda: sb.places(TMP, {"day": "2026-12-30"}, {}), sb.Stop)
sb.subprocess.run = real
ok(got and "nothing was compared" in got, "kit-sandbox try: a preview that didn't run isn't \"no difference\"", got)

up = module("kit-upgrades")


class Short(io.BytesIO):
    """osv.dev answering for none of the packages asked about."""


import urllib.request  # noqa: E402
real_open, urllib.request.urlopen = urllib.request.urlopen, lambda *a, **k: Short(b'{"results": []}')
rc, out, err = quiet(up.cmd_packages, ["--online"])
urllib.request.urlopen = real_open
ok("No known security problems" not in out and "CRASH Fail" in str(rc), "kit-upgrades: an answer for some of the packages isn't \"no known problems\"", (rc, out, err))

xp = module("kit-expiry")
real = xp.subprocess.run
xp.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 6, "", "could not resolve")
got = fails_as(lambda: xp.domain_expiry("example.com"), RuntimeError)
xp.subprocess.run = real
ok(got and "exit 6" in got, "kit-expiry: a lookup the network stopped is said as that", got)


def hangs(*a, **k):
    raise subprocess.TimeoutExpired("todo", 60)


xp.subprocess.run = hangs
rc, out, err = quiet(xp.queue_todo, {"name": "Library card", "kind": "membership"}, dt.date(2027, 1, 5), 6)
xp.subprocess.run = real
ok(rc is False and "Library card" in err, "kit-expiry: one to-do that couldn't be added doesn't stop the rest", (rc, err))

vp = module("kit-viewpoints")
real, vp.subprocess.run, which, vp.shutil.which = vp.subprocess.run, hangs, vp.shutil.which, lambda n: "/x/pdftotext"
rc, out, err = quiet(vp.read_doc, put(TMP / "d.pdf", "x"))
ok("couldn't read" in str(rc) and "CRASH" not in str(rc), "kit-viewpoints: a PDF that takes too long is an unreadable document", rc)
vp.lint_rules_set = lambda: True
rc, out, err = quiet(vp.run_lint, [TMP / "a.drawio"])
vp.subprocess.run, vp.shutil.which = real, which
ok(isinstance(rc, tuple) and rc[0] is None, "kit-viewpoints: a lint that takes too long leaves the pages to be written", rc)

put(TMP / "market/.claude-plugin/marketplace.json", {"name": "m", "owner": {"name": "x"}, "plugins": []})
rc, out, err = run("kit-plugin", "check", TMP / "market", "--claude", PATH=str(TMP / "nothing"))
ok("isn't on this computer's PATH" in out, "kit-plugin check --claude: says when claude's own validator didn't run", (rc, out, err))

rc, out, err = run("kit-version", "notes-shown", "--date")
ok(rc == 2 and "needs a value" in err, "kit-version notes-shown: a flag with nothing after it is said", (rc, err))

# ---- dates, days, and the clock
rd, slept, clock = module("kit-restday"), [], [1000.0]


class Rest:
    weekly_wait, day = True, "sat"
    problem = staticmethod(lambda: "")
    current = staticmethod(lambda t: (t, t + dt.timedelta(hours=2), "rest day"))


def sleep(n):
    slept.append(n)
    clock[0] += n + (3600 if len(slept) == 2 else 0)       # the Mac slept for an hour in the second one


real, rd.time = rd.time, type("T", (), {"time": staticmethod(lambda: clock[0]), "sleep": staticmethod(sleep)})
rc, out, err = quiet(rd.cmd_wait, type("A", (), {"max_hours": 8.0, "dry_run": False})(), Rest())
rd.time = real
ok(rc == 0 and max(slept) <= 300 and sum(slept) <= 3700, "kit-restday wait: time the Mac slept counts", (rc, len(slept), sum(slept)))

rv = module("kit-revisit")
c = {"kind": "threshold", "metric": "orders per day", "op": ">", "value": 50000, "n": 1}
ms = {"measures": {"orders per day": [{"value": 40000, "on": "2026-12-01"}, {"value": 60000, "on": "2026-12-01"}]}}
ok(rv.check(c, ms, dt.date(2026, 12, 30), ([], None))[0], "kit-revisit: the later of two measures on one day counts")



rows = [{"id": f"R{n}", "thing": f"Lamp {n}", "to": "a store", "by": "2026-12-01", "with": [], "refund": 0, "sent": sent, "packed": "", "refunded": "", "got": None, "receipt": ""}
        for n, sent in ((1, "2026-12-02"), (2, "2026-12-08"), (3, "2026-12-05"))]
put(K / "lent.json", {"things": [], "returns": rows})
rc, out, err = run("kit-lent", "brief")
ok("Lamp 1, sent back to a store 4 weeks ago" in out and "Lamp 2, sent back to a store three weeks ago" in out and "Lamp 3" not in out,
   "kit-lent brief: a refund that hasn't come is asked about again each week", (rc, out, err))

gl = put(K / "memory/context/oneonone.md", "- **Manager:** the director\n- **Last 1:1:** 01-Dec-2026. Bring the budget next time.\n- **Rhythm:** weekly\n")
rc, out, err = run("kit-oneonone", "--done")
ok("30-Dec-2026" in gl.read_text(encoding="utf-8") and "Bring the budget next time." in gl.read_text(encoding="utf-8"), "kit-oneonone --done: only the day changes", (rc, gl.read_text(encoding="utf-8")))

# ---- names and subjects
hm = module("kit-heatmap")
long = "Atlas cutover: the firewall change, the certificate, and the order of the steps that night"
mail = [{"subject": s, "head": {"from": "Dana Poe <dana@example.com>"}, "body": "Can you confirm the order?", "when": dt.datetime(2026, 12, d, 9)} for s, d in ((long, 20), ("Re: " + long, 22))]
got = hm.mail_owed(mail, [], set(), "Alex Vale", dt.date(2026, 12, 30))
ok(isinstance(got, list) and len(got) == 1 and got[0]["age"] == 10, "kit-heatmap: a long subject and its reply are one thread", got)

aw = module("kit-awaiting")
sent = [{"subject": "Atlas dates", "body": "Can you confirm the dates?", "when": dt.datetime(2026, 12, 10, 9), "head": {"to": "Joann Poe <joann@example.com>"}, "sender": "me"}]
auto = [{"subject": "Automatic reply: Lunch", "body": "I'm away.", "when": dt.datetime(2026, 12, 10, 10), "sender": "ann@example.com", "head": {}}]
rc, out, err = quiet(aw.find, sent, auto, 3, dt.date(2026, 12, 30))
ok(isinstance(rc, list) and len(rc) == 1 and not rc[0].get("away"), "kit-awaiting: Ann being away doesn't make Joann away", rc)

run("kit-oncall", "service", "Support", "--hours", "Mon-Fri 07:00-19:00", "--zone", "UTC")
run("kit-oncall", "cover", "Desk", "--for", "Support", "--hours", "Mon-Fri 07:00-19:00", "--zone", "UTC")
run("kit-oncall", "service", "support", "--hours", "Mon-Fri 08:00-18:00", "--zone", "UTC")
rc, out, err = run("kit-oncall")
ok("Desk:" in out, "kit-oncall: a service entered again in small letters keeps its support", (rc, out, err))
run("kit-oncall", "remove", "service", "support")
ok(not json.loads((K / "oncall.json").read_text(encoding="utf-8"))["covers"], "kit-oncall: and takes it along when it's removed")

put(LIB / "demands/REGISTER.md", "| Demand | Project | Owner |\n|---|---|---|\n| D-1 | non-repayments | Sponsor |\n| D-2 | payments 2027 | Security team |\n")
m = sh.Map()
sh.read_register(LIB, "payments", m)
src = str({r: v["sources"] for r, v in m.r.items()})
ok("D-2" in src and "D-1" not in src, "kit-stakeholders: \"payments\" isn't \"repayments\"", src)

notes = put(TMP / "ops.txt", "2026-12-20 09:00 Orders stopped\n2026-12-20 09:05 I think the queue filled\n")
run("kit-incidents", "new", "INC-1", "Orders stopped")
run("kit-incidents", "add", "INC-1", "Operators", notes)
rc, out, err = run("kit-incidents", "mark", "INC-1", "1", "view")
run("kit-incidents", "add", "INC-1", "Operators", notes)
found = [json.loads(p.read_text(encoding="utf-8")) for p in LIB.rglob("*.json") if "incidents" in str(p)]
kinds = [e["kind"] for d in found if isinstance(d, dict) for x in d.get("incidents", []) for e in x["events"]]
ok(kinds[:1] == ["view"], "kit-incidents: a mark you made stays when the same source is added again", (rc, out, err, kinds))

# ---- files
one, two = put(TMP / "a/summary.md", "# One\n\nWords about apples.\n"), put(TMP / "b/summary.md", "# Two\n\nWords about pears.\n")
rc, out, err = run("kit-readtime", "--write", one, two)
ok(len(list((K / "briefs/readtime").glob("*summary*.md"))) == 2, "kit-readtime --write: two files of one name get a page each", (rc, out, err))

tc = module("kit-templatecheck")
put(TMP / "drafts/Atlas IA v1.0.md", "")
found, skipped = tc.walk_drafts([TMP / "drafts"], {"IA"}, set(), None)
ok(skipped.get("empty") == 1 and not skipped["cloud-only"], "kit-templatecheck: an empty draft is called empty", skipped)
rc, out, err = run("kit-templatecheck", "scan", TMP / "drafts", TMP / "no such folder")
ok("no such folder, so it wasn't scanned" in err, "kit-templatecheck scan: a folder that isn't there is named", (rc, out, err))

pp = module("kit-printpatch")
(TMP / "x.patch").write_bytes(b"+one\n+two")
run("kit-printpatch", "print", TMP / "x.patch", "--text", "-o", TMP / "x.txt")
real_parse = pp.parse
pp.parse = lambda text: dict(real_parse(text), ends=None)          # the cover's line about the last newline wasn't read
res = pp.check((TMP / "x.txt").read_text(encoding="utf-8"))
ok(res["patch"] == b"+one\n+two" and res["sha256_ok"], "kit-printpatch: a patch with no last newline is rebuilt when that line of the cover is missing", res)

nc = module("kit-notecoach")
real, nc.slide_texts = nc.slide_texts, lambda z, part: (_ for _ in ()).throw(KeyError(part))
nc.dtx.slide_parts, nc.dtx.slide_notes = lambda z: ["ppt/slides/slide1.xml"], lambda z, p: ""
import zipfile  # noqa: E402
with zipfile.ZipFile(TMP / "deck.pptx", "w") as z:
    z.writestr("x", "x")
rc, out, err = quiet(nc.coach, TMP / "deck.pptx")
ok(isinstance(rc, dict) and rc["flagged"] == 1, "kit-notecoach: a slide it can't read is a finding, not an empty slide", rc)

XML = ('<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><UserObject id="a" label="Orders"><mxCell vertex="1" parent="1" style="rounded=0"/></UserObject>'
       '<UserObject id="b" label="Queue"><mxCell vertex="1" parent="1" style="rounded=0"/></UserObject>'
       '<object id="e" label="HTTPS"><mxCell edge="1" parent="1" source="a" target="b"/></object></root></mxGraphModel>')
rc, out, err = quiet(module("kit-diagram-diff").read_drawio, put(TMP / "d.drawio", XML))
ok("Orders" in str(rc) and "HTTPS" in str(rc), "kit-diagram-diff: shapes and lines in either kind of wrapper are read", rc)
rc, out, err = quiet(module("kit-diagtext").read_drawio, TMP / "d.drawio")
ok("Orders" in str(rc) and "HTTPS" in str(rc), "kit-diagtext: and there too", rc)

rc, out, err = run("kit-drawio", put(TMP / "spec.json", {"nodes": [{"id": "a", "label": "A", "x": "ten", "y": 0}], "edges": []}), "-o", TMP / "o.drawio")
ok(rc and "must be a number" in err and "Traceback" not in err, "kit-drawio: a place that isn't a number is named", (rc, err))

co = module("kit-cooloff")
(co.kc.STATE / "C").mkdir(parents=True)       # Windows takes "C/.." away without looking for it; here it has to be there
put(co.kc.STATE.parent / "secret.json", {"id": "x", "to": "a@example.com", "subject": "Hi", "body": "words", "ready_at": "2026-12-31T09:00:00", "held_at": "2026-12-30T09:00:00"})
rc, out, err = run("kit-cooloff", "show", "C/../../secret")
ok(rc and "no held draft" in out + err and "example.com" not in out, "kit-cooloff: an ID isn't a way to another file", (rc, out, err))

rc, out, err = run("kit-commands", "usage", "--retire-days", "0")
ok(rc == 2 and "1 or more" in err, "kit-commands usage: no days at all is refused", (rc, out[:200], err))

ds = module("kit-toolwatch")
real = ds.load
ds.load = lambda: {"events": [{"date": "2026-12-30", "what": "back", "server": "files", "tool": "read_file", "state": "ok"}], "servers": {}, "held": []}
rc, out, err = quiet(ds.cmd_brief, ["morning"])
ds.load = real
ok("files: offers read_file again" in out, "kit-toolwatch brief: a tool that came back is named", (rc, out, err))

shutil.rmtree(TMP, ignore_errors=True)
print()
print("1.10.0 night, shared commands 1: " + ("all passed" if not fails else f"{len(fails)} FAILED: " + "; ".join(fails)))
sys.exit(1 if fails else 0)
