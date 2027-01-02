#!/usr/bin/env python3
"""The review's confirmed findings in shared/, from kit-project to kit_day_more (1.10.2), by file. Invented records in throwaway Kits; nothing is sent, asked or
looked up. A case's number is the finding's.

Run: python3 tests/test_1102_fix2.py"""
import contextlib
import datetime as dt
import importlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import types
import wave
import xml.etree.ElementTree as ET
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
fails = []
HOLD = tempfile.TemporaryDirectory(prefix="kit-1102-fix2-")
TMP = pathlib.Path(HOLD.name).resolve()
K = TMP / "main/kit"
L = TMP / "main/library"
# The modules settle on a Kit's folder as they load, so it's a made-up one before the first of them is.
for name in [x for x in os.environ if x.startswith("KIT_")] + ["XPC_SERVICE_NAME", "OWNER_NAME"]:
    os.environ.pop(name, None)
os.environ.update(KIT_DIR=str(K), HOME=str(K.parent), USERPROFILE=str(K.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
D = dt.date


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(words if isinstance(words, bytes) else (words if isinstance(words, str) else json.dumps(words)).encode("utf-8"))
    return p


put(K / ".install/shared/morning/config", 'OWNER_NAME="Robin Vale"\n')
put(K / "memory/context/library.md", f"- **Library root:** `{L}`.\n")
(L / "artifacts").mkdir(parents=True)
import kit_daily as kd  # noqa: E402
if TMP not in kd.KIT.parents:
    sys.exit("this test would have used a real Kit's folder; nothing was run")


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:700]}"))
    if not cond:
        fails.append(what)


def run(name, *a, stdin="", **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=dict(os.environ, **more), timeout=120, input=stdin, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def tool(name):
    ld = importlib.machinery.SourceFileLoader("fix2_" + name.replace("-", "_"), str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


def said(fn, *a, **k):
    """(what it gave back, or what stopped it; what it printed)"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            got = fn(*a, **k)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            got = e
    return got, out.getvalue() + (str(got) if isinstance(got, BaseException) else "")


@contextlib.contextmanager
def swap(where, name, new):
    old = getattr(where, name)
    setattr(where, name, new)
    try:
        yield
    finally:
        setattr(where, name, old)


def case(fn):
    """Each file's cases on their own: one that stops is a failure, and the rest still run."""
    try:
        fn()
    except (Exception, SystemExit) as e:  # noqa: BLE001
        ok(False, f"{fn.__name__} ran to its end", f"{type(e).__name__}: {e}")


def raiser(e):
    def go(*_a, **_k):
        raise e
    return go


# ================================================================ shared/bin
@case
def project():
    m = tool("kit-project")
    with swap(m.kit_save, "text", raiser(OSError(28, "No space left on device"))):
        got, out = said(m.main, ["new", sorted(m.TYPES)[0], "harbor", "--yes"])
    ok(got == 1 and "run this again" in out and not (L / "artifacts/harbor").exists(), "153.3: a project folder that couldn't be finished isn't left behind", out)
    got, out = said(m.main, ["new", sorted(m.TYPES)[0], "harbor", "--yes"])
    ok(got == 0 and (L / "artifacts/harbor/README.md").is_file(), "153.3: and the next run makes it", out)


@case
def recovery():
    m = tool("kit-recovery")
    for s, sec, want in (("The batch job lag is 2 days on weekends.", "Reports", None), ("Replication lag is up to 2 minutes.", "Data", 2), ("Lag is under 5 minutes.", "Replication", 5),
                         ("The standby may lag up to 3 minutes.", "Data", 3)):
        ok(m.design([(s, sec)])["lag"] == want, f"158.3: {s}", m.design([(s, sec)])["lag"])


@case
def refarch():
    m = tool("kit-refarch")
    with swap(m.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=3, stdout="", stderr="the index is damaged\n")):
        got, out = said(m.related_precedent, {"technologies": ["kafka"], "words": []}, None)
    ok(got == [] and "the index is damaged" in out, "158.5: a precedent search that failed is said", out)
    for when, want in (("2030-01-01", False), ("2026-06-01", True)):
        why = m.score_row({"title": "Kafka pattern", "modified": when, "file": "a.docx"}, {"technologies": ["kafka"], "words": ["kafka"]}, set(), D(2026, 12, 30))[1]
        ok(any("last 2 years" in w for w in why) == want and why, f"158.6: a document dated {when}", why)


@case
def rehearse():
    m = tool("kit-rehearse")
    doc = put(TMP / "design.md", "# Design\n\nThe service runs in two sites.\n")
    with swap(m, "rehearse", lambda *a: (0, "1. Why two sites?")), swap(m, "deliver", lambda p: (None, "no folder")), swap(m, "write_rehearsal", lambda *a: 1):
        got, out = said(m.main, [str(doc), "--deliver"])
    ok(got == 1 and "not delivered: no folder" in out, "159.2: a rehearsal that wasn't delivered doesn't end as if it was", (got, out))


@case
def retention():
    m = tool("kit-retention")
    hold = TMP / "holding"
    src = [put(TMP / "old" / n, n) for n in ("a.txt", "b.txt", "c.txt")]
    rows = [{"path": str(p), "mtime": 1, "root": str(p.parent), "rel": p.name} for p in src]
    put(m.REPORT, {"made": m.now().isoformat(), "eligible": rows})
    real = m.shutil.move
    with swap(m, "evaluate", lambda: ({}, rows, [])), swap(m, "holding_dir", lambda cfg: hold):
        with swap(m.shutil, "move", lambda a, b: raiser(OSError(13, "Permission denied"))() if a.endswith("b.txt") else real(a, b)):
            got, out = said(m.cmd_dispose, True)
        log = (hold / "LOG.md").read_text(encoding="utf-8") if (hold / "LOG.md").exists() else ""
        ok("moved 1 file(s)" in log and "stopped at b.txt" in log and "stopped at b.txt (Permission denied)" in out and m.REPORT.exists() and src[1].exists(),
           "160.6: what moved before a move failed is in the log, with the one that stopped it", (log, out))
        got, out = said(m.cmd_dispose, True) if m.REPORT.exists() else (None, "")
    ok(got != 0 or "moved" in out, "160.6: the report is still there to go on from", out)


@case
def roadmap():
    m = tool("kit-roadmap")
    item = {"id": "R1", "title": "Queue | bus", "theme": "t", "source": "radar", "note": "a\\|b", "horizon": 1, "start": "2027-01-01", "end": "2027-06-30"}
    got, out = said(m.to_markdown, [item], D(2027, 1, 1), D(2026, 12, 30))
    row = next((x for x in str(got).splitlines() if x.startswith("| R1")), "")
    ok(len(re.findall(r"(?<!\\)\|", row)) == 8 and "Queue \\| bus" in row and "a\\|b" in row and "\\\\|" not in row, "163.3: a | in a name stays in its cell", (row, out))


@case
def kitrun():
    m = tool("kit-run")
    plug = TMP / "plugins"
    for p in ("cache/team/foo-extra/1.2.0", "cache/team/foo/1.2.0", "cache/solo/bar/abc123", "marketplaces/big/plugins/baz", "cache/gem/other/2.0", "direct"):
        put(plug / p / "skills" / ("only" if p.endswith("foo-extra/1.2.0") else "s") / "SKILL.md", p)
    cfg = {"skills": {"dirs": [str(TMP / "none")], "plugins_dir": str(plug)}}
    for name, want in (("foo:s", "cache/team/foo/1.2.0"), ("foo-extra:only", "cache/team/foo-extra/1.2.0"), ("bar:s", "cache/solo/bar/abc123"), ("baz:s", "marketplaces/big/plugins/baz"),
                       ("direct:s", "direct"), ("foo:only", None), ("ba:s", None), ("gem:s", None), ("cache:s", None)):
        got, out = said(m.find_skill, cfg, name)
        where = got.relative_to(plug).as_posix().rsplit("/skills/", 1)[0] if isinstance(got, pathlib.Path) else None
        ok(where == want, f"164.5: {name} is " + (f"found in {want}" if want else "refused"), (got, out))

    class T(m.Tools):
        def __init__(self):
            self.mcp_tools, self.allowed, self.agent = {}, {"ask", "broken"}, "x"

        def t_ask(self, path):
            return path

        def t_broken(self):
            return None + 1

        def offers(self, name):
            return True
    seen, ran = [], []
    hooks = types.SimpleNamespace(run=lambda ev, *a, **k: ran.append(ev) or types.SimpleNamespace(block=False, updated_input=None, ask=False, updated_output=None, context=None, reason="", messages=[]))
    for name, args, want, hook in (("broken", {}, "allow", "PostToolUseFailure"), ("ask", {"wrong": 1}, "deny", None)):
        seen.clear(), ran.clear()
        msg = m.handle_call({"name": name, "input": args, "id": "1"}, T(), hooks, None, lambda *a, **k: seen.append(k))
        ok(seen[0]["decision"] == want and msg.get("is_error") and ("PostToolUseFailure" in ran) == bool(hook), f"164.2: {name}: a fault in a tool is a failure, wrong arguments a refusal", (seen, ran, msg))


@case
def sections():
    for a, want in ((["--run"], "takes a run's name: morning, weekly"), (["--run", "mornin"], "no run called mornin: morning, weekly")):
        rc, out, err = run("kit-sections", *a)
        ok(rc == 2 and want in err, f"166.2: kit-sections {' '.join(a)} asks for a run", out + err)
    ok(run("kit-sections", "--run", "weekly")[0] == 0, "166.2: and a run with nothing kept yet is still shown")


@case
def settings():
    m = tool("kit-settings")
    was = m.CONFIG.read_bytes()
    for v in ('a"b', "a\nb"):
        got, out = said(m.write, {"IMESSAGE_TO": v})
        ok(isinstance(got, SystemExit) and m.CONFIG.read_bytes() == was, f"168.1: {v!r} is refused, and nothing changed", out)
    got, out = said(m.write, {"IMESSAGE_TO": "robin@example.com"})
    ok('IMESSAGE_TO="robin@example.com"' in m.CONFIG.read_text(encoding="utf-8"), "168.1: an address is kept", out)
    m.CONFIG.write_bytes(was)


@case
def signoff():
    m = tool("kit-signoff")
    c = {"kind": "document", "document": "Atlas GDS", "version": "1.0", "file": "atlas-gds-v1.0.md", "sha256": "aa", "signed_by": ["Lead"], "signed_hash_matches": False, "edited_since": False,
         "unmatched": True, "known": True}
    pk = {"title": "T", "status": "Accepted", "decided": "", "decided_by": "", "adr": "a.md", "adr_sha256": "x", "decision": "", "cited": [c], "verdicts": None, "verdicts_unread": "it took too long",
          "disagreements": "", "signoffs": [], "required": [], "gaps": []}
    text = m.packet_md(L / "artifacts/atlas", pk)[0]
    ok("Lead (no SHA-256, so not matched to the file)" in text, "169.3: a sign-off with no fingerprint is said", text)
    ok("could not be read: it took too long" in text and "none found" not in text, "169.6: verdicts that couldn't be read aren't none", text)
    P = L / "artifacts/atlas"
    put(P / "atlas-gds-v1.0.md", "# GDS\n\nVersion: 1.0\n")
    put(P / "decisions/ADR-0001.md", "# ADR-0001: Go\n\nStatus: Accepted\n\n## Decision\n\nAtlas GDS v1.0 it is.\n")
    row = {"document": "atlas gds", "version": "1.0", "role": "Lead", "sha256": "", "date": "01-Dec-2026", "how": "mail"}
    for sha, want in (("", True), (m.sha256(P / "atlas-gds-v1.0.md"), False)):
        with swap(m, "read_ledger", lambda p, sha=sha: ([], [dict(row, sha256=sha)])), swap(m, "verdicts", lambda p: {"verdict": "ready", "headline": "ready"}), \
                swap(m, "doc_files", lambda *a: {"1.0": P / "atlas-gds-v1.0.md"}):
            got, out = said(m.packet, P, P / "decisions/ADR-0001.md")
        ok(isinstance(got, dict) and got["cited"] and any("no SHA-256" in g for g in got["gaps"]) == want, f"169.3: a gap line {'when' if want else 'only when'} there's no fingerprint", (got, out))


@case
def small_tools():
    rc, out, err = run("kit-sizing", "--file", put(TMP / "load.json", {"users": 100, "peak_factor": None}))
    ok(rc == 1 and "peak_factor takes a number, not None" in err, "170.3: a null in a workload file is said", out + err)
    m = tool("kit-storage")
    put(K / "briefs/one.md", "x" * 400)
    put(K / "briefs/kept/two.md", "y" * 300)
    with swap(m, "places", lambda: {"briefs": K / "briefs", "backups": K / "briefs/kept"}), swap(m, "size", lambda p: {K: 1000, K / "briefs": 700, K / "briefs/kept": 300}[p]), swap(m, "load", lambda: []):
        ok(m.sample()[-1]["sizes"]["the rest of Kit"] == 300, "170.4: a folder in another is taken away once")
    m = tool("kit-sync-doctor")
    put(m.LOGS / "sync.log", "2026-12-40 10:00 sync failed: Reminders didn't answer in time\n2026-12-28 10:00 sync failed: Reminders didn't answer in time\n")
    got, out = said(m.failures)
    ok(isinstance(got, list) and len(got) == 1, "170.6: a damaged date in the log is passed over", out)
    csvf = put(TMP / "cover.csv", "System,Who\nVault,password: hunter2secret\n")
    rc, out, err = run("kit-teammap", "import", csvf)
    ok(rc and "looks like a credential: row 2" in out + err, "173.5: why nothing came in", out + err)
    m = tool("kit-tickets")
    got = [(p, g) for p, _rx, g in m.load_rules(put(TMP / "routing.md", "## Rules\n- Payroll, /pay(roll|slip){1,2}/, CI/CD -> People\n- /a, b/ -> Two\n- Web, Mail -> Apps\n"))]
    ok(got == [("Payroll", "People"), ("/pay(roll|slip){1,2}/", "People"), ("CI/CD", "People"), ("/a, b/", "Two"), ("Web", "Apps"), ("Mail", "Apps")], "175.4: a comma inside /.../ is the pattern's own", got)


@case
def timeline():
    m = tool("kit-timeline")
    first, last = m.cadence("first Tuesday", D(2027, 1, 1), D(2027, 2, 28)), m.cadence("last Friday", D(2027, 1, 1), D(2027, 2, 28))
    ok(m.cadence("first Tuesday; last Friday", D(2027, 1, 1), D(2027, 2, 28)) == sorted(first + last), "176.2: both halves of a cadence count")
    ok(m.cadence("12-Jan-2027; not set", D(2027, 1, 1), D(2027, 2, 28)) == [D(2027, 1, 12)], "176.2: a half that isn't set adds nothing")
    for what, text, want in (("another phase's length isn't this one's", "Phase 1: 04-Jan-2027 to 12-Feb-2027 (6 weeks). Phase 2: 15-Feb-2027 to 26-Feb-2027.", 0),
                             ("nor in one sentence", "Build runs 04-Jan-2027 to 12-Feb-2027 (6 weeks), and testing 15-Feb-2027 to 26-Feb-2027.", 0),
                             ("a wrong length is still found", "Phase 1: 04-Jan-2027 to 12-Feb-2027 (6 weeks). Phase 2: 15-Feb-2027 to 26-Feb-2027 (6 weeks).", 1)):
        f = put(TMP / "plan.md", f"# Plan\n\n## Schedule\n\n{text}\n")
        rc, out, err = run("kit-timeline", f, "--json")
        n = sum(1 for x in (json.loads(out).get("findings") or json.loads(out).get("issues") or []) if x["check"] == "duration") if out.startswith("{") else out.count('"check": "duration"')
        ok(n == want, f"176.3: {what}", out + err)
    f = put(TMP / "golive.md", "# Plan\n\n## Schedule\n\nGo-live is 05-Mar-2027.\n")
    for what, ev, want in (("the Mac's last day off counts", {"end": "2027-03-05T00:00"}, True), ("Outlook's end is the day after", {"end": "2027-03-05T00:00", "show_as": "oof"}, False)):
        cal = put(TMP / "cal.json", [dict({"title": "PTO", "all_day": True, "start": "2027-03-01T00:00"}, **ev)])
        rc, out, err = run("kit-timeline", f, "--calendar-json", cal)
        ok(("your leave" in out) == want, f"176.1: {what}", out + err)


@case
def watch_touch_trace():
    m = tool("kit-toolwatch")
    with swap(m, "setting", lambda k, d="": "off" if k == "TOOLWATCH_EXTRAS" else d), swap(m, "servers", lambda: {}):
        ok("TOOLWATCH_EXTRAS is off" in said(m.scan, ["skills"])[1], "177.4: skills aren't watched, and it says so")
    run("kit-touch", "add", "Sam Poe", "--every", "30")
    run("kit-touch", "talked", "Sam Poe", "--date", "2026-12-20")
    run("kit-touch", "snooze", "Sam Poe", "9")
    f = next(iter(K.rglob("touch.json")))
    kept = lambda: '"snooze"' in f.read_text(encoding="utf-8")  # noqa: E731
    was = kept()
    run("kit-touch", "talked", "Sam Poe", "--date", "2026-12-01")
    older = kept()
    run("kit-touch", "talked", "Sam Poe", "--date", "2026-12-29")
    ok(was and older and not kept(), "178.2: an older talk doesn't end a snooze, and a new one does", (was, older, kept()))
    m = tool("kit-trace")
    ia = put(TMP / "ia.md", "# IA\n")
    with swap(m, "Doc", raiser(PermissionError(13, "Permission denied", str(ia)))):
        got, out = said(m.build, types.SimpleNamespace(project=None, ia=str(ia), gds=None, test_plan=None, change=None, poc=None, prefix=[]), None)
    ok(isinstance(got, SystemExit) and "couldn't read" in out and "ia.md" in out, "179.2: a file it may not read is named", (type(got), out))


@case
def triage_tuning():
    put(K / "memory/context/triage.md", "- **My name or address:** sam.jones@example.com. Used for the Cc check.\n- **Priority senders:** boss@example.com, lee@example.com. Names or addresses.\n")
    m = tool("kit-triage")
    ok(m.setup_names("Priority senders") == ["boss@example.com", "lee@example.com"], "180.5: an address in a list isn't cut at its dot", m.setup_names("Priority senders"))
    msg = {"n": 1, "subject": "Plan", "sender": "Ann <ann@example.com>", "body": "Can you review this?", "when": None, "head": {"cc": "Sam <sam.jones@example.com>", "to": "b@example.com"}}
    got, out = said(m.build, [msg])
    ok("read-later" in str(got) and "you're on Cc" in str(got), "180.5: mail you're only copied on isn't yours to answer", (got, out))
    m = tool("kit-tuning")
    prop = {"id": "P1", "change": "shorten", "section": "Mail", "why": "unread"}
    with swap(m.kt, "load_state", lambda: {"shown": "2026-12"}), swap(m.kt, "proposals", lambda write=False: [prop]), swap(m.kt, "save_state", lambda s: None):
        ok("P1" in said(m.main, ["brief", "--no-mark"])[1] and said(m.main, ["brief"])[1] == "", "180.6: --no-mark shows them again, and the brief itself doesn't")


@case
def viewpoints():
    m = tool("kit-viewpoints")
    link = lambda a, b, p: {"source": a, "target": b, "protocol": p}  # noqa: E731
    res = {"title": "T", "generated": "30-Dec-2026", "source": "a.md", "meta": {"classification": None}, "views": {"OV-1": {
        "actors": [], "system": {"name": "Payments"}, "external_systems": [{"name": "Ledger system"}, {"name": "Payments gateway"}, {"name": "Mail"}],
        "connections": [link("Payments", "Ledger", "HTTPS"), link("Payments", "Mail", "SMTP")]}}}
    label = [e["label"] for e in m.drawio_spec(res, "OV-1")["edges"]]
    ok(label == ["HTTPS", "", "SMTP"], "184.4: a name written a little differently keeps its protocol, and the system's own name lends none", label)
    doc = put(TMP / "pay-gds-v1.0.md", "# Payments design\n\n## Context\n\nPayments connects to the Ledger over HTTPS.\n")
    with swap(m.subprocess, "run", raiser(subprocess.TimeoutExpired("kit-drawio", 120))):
        got, out = said(m.main, [str(doc), "--project", "atlas", "--write"])
    ok(not isinstance(got, subprocess.TimeoutExpired) and "two minutes" in out, "185.1: a drawing that took too long is said, and the next goes on", (got, out))


@case
def new_order_wins():
    m = tool("kit-whatsnew")
    src = next(n for n in dir(m) if callable(getattr(m, n)) and getattr(getattr(m, n), "__code__", None) and "days" in getattr(m, n).__code__.co_names and "month" in getattr(m, n).__code__.co_names
               and "timedelta" in getattr(m, n).__code__.co_names)
    got, out = said(getattr(m, src), types.SimpleNamespace(days=31, month=None))
    ok(isinstance(got, tuple) and (got[1] - got[0]).days == 30, "185.2: the last 31 days are 31", (got, out))
    reg = put(L / "demands/REGISTER.md", "| Number | Title | Priority | Due |\n|---|---|---|---|\n| D1 | One | High | |\n| D2 | Two | Low | 01-Mar-2028 |\n")
    rc, out, err = run("kit-wsjf", "--register", reg, KIT_TODAY="2028-02-29", KIT_NOW="2028-02-29T09:00:00")
    ok(rc == 0 and "D1" in out, "186.1: it ranks on 29 February", out + err[-300:])
    rc, out, err = run("kit-wsjf", "explain", "--register", reg)
    ok(rc == 2 and "takes a demand's number" in err, "186.6: explain asks for the number", out + err)
    put(K / "QUEUE.md", "# Queue\n\n## Done\n- [x] **[work] Ship the plan**: Kit, done 31-Feb-2026\n")
    m = tool("kit-wins")
    got, out = said(m.from_queue)
    ok(got and got[0]["date"] == D(2026, 12, 30) and "Ship the plan" in out, "186.4: a day that can't be read is named", (got, out))
    seen = []
    with swap(m, "work_mode", lambda mode, patterns: seen.append(list(patterns))), swap(m.kd, "CONFIG", put(TMP / "config", "MONTH_REPORT_MODES='alpha beta'\n")), \
            swap(m, "_cost_tool", lambda: types.SimpleNamespace(entries=lambda: [{"mode": "alpha"}], month_of=lambda r: "2026-12", cost=lambda r: 0.0)):
        said(m.month_data, D(2026, 12, 1), D(2026, 12, 31))
    ok(seen and seen[0] == ["alpha", "beta"], "186.5: single quotes are read too", seen)


@case
def vsdx():
    m = tool("vsdx-finish")
    shape = lambda i, master, x: f'<Shape ID="{i}" Master="{master}"><Cell N="PinX" V="{x}"/><Cell N="PinY" V="5"/><Cell N="Width" V="2"/><Cell N="Height" V="1"/><Cell N="LocPinX" V="1"/><Cell N="LocPinY" V="0.5"/></Shape>'  # noqa: E731
    for page, want in ((11.0, 10.75), (0, 6.0)):
        root = ET.fromstring(f'<PageContents xmlns="{m.V[1:-1]}"><Shapes>{shape(1, 7, 5)}{shape(2, 8, 4)}</Shapes></PageContents>')
        vals = {"title": "T", "ref": "R", "author": "A", "date": "D", "version": "v1", "classification": "C"}
        cfg, args = m.load_settings(None, []), [True, True] + ([page] if "page_w" in m.finish_page.__code__.co_varnames else []) + [8.5, []]
        m.finish_page(root, cfg, {"7"}, {"8"}, vals, *args)
        right = [round(m.bbox(s)[2], 3) for s in root.iter(m.V + "Shape") if s.get("Master") in ("7", "8")]
        ok(all(abs(r - want) < .01 for r in right), f"187.1: on a page {page:g} wide, both go to {want:g}", right)


@case
def quality():
    for n, day in (("alpha", "01-Nov-2026"), ("beta", "01-Dec-2026"), ("gamma", "10-Dec-2026")):
        put(L / f"artifacts/{n}/reviews/r.md", f"# Review\n\nDate: {day}\n\n## Findings\n\n| ID | Severity | Category | Template | Section | Finding | Fix |\n|---|---|---|---|---|---|---|\n"
            "| F-01 | major | template | GDS | 4.2 Security | None named. | Name the standard. |\n")
    B = K / "briefs"
    rc, out, err = run("kit-quality")
    ok("1 new proposal(s)" in out and (B / "pending-lessons.md").exists(), "155.4: it's proposed once", out + err)
    for f in ("pending-lessons.md", "pending-template-changes.md"):
        put(B / f, "# Proposed\n")
    rc, out, err = run("kit-quality")
    ok(rc == 0 and "0 new proposal(s)" in out and "quality-key" not in (B / "pending-lessons.md").read_text(encoding="utf-8"), "155.4: one you deleted doesn't come back", out + err)
    kept = B / "quality-proposed.json"
    for bad in ("{broken", '{"keys": []}'):
        put(kept, bad)
        rc, out, err = run("kit-quality")
        ok(rc and kept.read_text(encoding="utf-8") == bad and "quality-key" not in (B / "pending-lessons.md").read_text(encoding="utf-8"), f"155.4: a damaged list ({bad}) stops it and is kept", out + err)
    (B / "quality-proposed.json").unlink()
    run("kit-quality", "--no-write")
    ok(not kept.exists(), "155.4: --no-write keeps nothing")


@case
def questions():
    m = tool("kit-questions")
    for owner, by, want, word in (("Network lead", "", "Network lead", "credited to Network lead, not SRE"), ("unassigned", "", "", "credited to nobody, not SRE"), ("Network lead", "DBA", "DBA", "")):
        row = {"id": "Q-001", "owner": owner, "answer": "old", "answer_source": "x", "answered_by": "SRE", "answered": "", "goes_to": "IA 3", "status": "answered"}
        with swap(m, "pick", lambda tr, ids, row=row: (row,)):
            got, out = said(m.cmd_answer, types.SimpleNamespace(id="Q-001", source="DBA mail", text="new", by=by, goes_to=None, json=False, write=False), {})
        ok(got == 0 and row["answered_by"] == want and (word in out if word else "--by" not in out.replace("add --write", "")), f"156.1: answered again, {by or 'no --by'}, owner {owner}", (row, out))


# ================================================================ shared/kit_*.py, a to c
@case
def a11y():
    import kit_a11y
    page = '<html lang="en"><head><title>t</title><style>%s</style></head><body><h1>x</h1></body></html>'
    for css, bad in (("input:focus{outline:none} .card:focus-visible{outline:2px solid}", True), ("input:focus{outline:none} input:focus-visible{outline:2px solid}", False),
                     ("a:focus,b:focus{outline:0} :focus-visible{outline:2px solid}", False), ("a:focus{outline:0}", True), ("a:focus:not(:focus-visible){outline:none}", False),
                     ("main h2:focus{outline:none}", False), ("a:focus{outline:0}a:focus-visible{outline:none}", True), ("@media print{a:focus{outline:none}} a:focus-visible{box-shadow:0 0 2px}", False)):
        ok(any("outline" in w for _l, w in kit_a11y.check(page % css)) == bad, f"188.2: {css}")


@case
def arch():
    doc = put(TMP / "a.md", "# IA\n\n## Assumptions\n\nIt is assumed that the vendor's Kerberos realm stays as it is now.\n")
    run("kit-revisit", "assumptions", "add", "Kerberos", "--owner", "SRE")
    rc, out, err = run("kit-revisit", "assumptions", "scan", doc)
    ok(rc == 0 and "0 not in the register" in out, "191.6: an assumption kept as one word isn't new each time", out + err)
    rc, out, err = run("kit-wins", "reuse", "remove", "7")
    ok(rc and "no reuse 7" in out + err, "192.4: a number that isn't there is said", out + err)
    reg = lambda a, b: put(TMP / "exc.md", "| ID | Policy | System | Reason | Status | Expiry | Evidence | Ticket |\n|---|---|---|---|---|---|---|---|\n"  # noqa: E731
                           f"| EXC-001 | Encryption | Atlas | {a} | {b} | 01-Mar-2027 | | |\n")
    rc, out, err = run("kit-exceptions", "normal", "--register", reg("renewed for another year", "renewed"))
    ok("renewed 2 times" not in out and not err.strip(), "193.6: one renewal told in two columns is one", out + err)
    rc, out, err = run("kit-exceptions", "normal", "--register", reg("renewed 2025, renewed 2026", "renewed"))
    ok("renewed 2 times" in out, "193.6: two in one column are two", out + err)
    names = {"P1": "Data Platform", "P2": "Data Migration", "P3": "Atlas ledger"}
    snap = put(TMP / "pulse.json", {"projects": {k: {"name": v} for k, v in names.items()}, "key_dates": {f"{k}/1": {"name": "Go-live", "date": "2027-01-20", "project": k} for k in names}})
    cal = put(TMP / "rev.json", [{"title": t, "start": "2027-01-10T10:00", "end": "2027-01-10T11:00"} for t in ("Data Migration design review", "Atlas design review")])
    rc, out, err = run("kit-meetprep", "unreviewed", "--snapshot", snap, "--json", cal)
    ok("Data Platform: Go-live" in out and "Data Migration: Go-live" not in out and "Atlas ledger: Go-live" not in out, "194.1: another project's review isn't this one's", out + err)
    for what in (["duties", "drop"], ["duties", "drop", "Nothing"], ["skills", "drop"], ["skills", "drop", "Nobody"]):
        rc, out, err = run("kit-teammap", *what)
        ok(rc and "0 dropped" not in out, f"195.5, 195.6: {' '.join(what)} says what's wrong", out + err)


@case
def audio():
    import kit_audiocheck as ac

    def wav(name, secs, channels=1, loud=9000):
        f = TMP / name
        with wave.open(str(f), "wb") as w:
            w.setnchannels(channels), w.setsampwidth(2), w.setframerate(44100)
            one = b"".join(int(loud if i % 100 < 50 else -loud).to_bytes(2, "little", signed=True) * channels for i in range(100))
            w.writeframes(one * int(441 * secs))
        return f
    got = ac.check_file(wav("short.wav", 0.3), None)
    ok(not any(x["check"] == "noise" for x in got["findings"]) and any("noise floor" in s for s in got["skipped"]), "197.4: a very short clip has no noise floor to fail", got)
    got = ac.check_file(wav("six.wav", 1, 6), None)
    ok(got["channels"] == "6 channels" and any(x["check"] == "channels" and x["level"] == "FAIL" for x in got["findings"]), "197.5: six channels aren't stereo", got["channels"])
    got = ac.check_file(wav("none.wav", 0), None)
    ok(any(x["level"] == "FAIL" and "no audio in it" in x["text"] for x in got["findings"]) and not any("length" in s for s in got["skipped"]), "197.6: a file with nothing in it fails", got)


@case
def author():
    import kit_author_after as after
    for t, want in (("Don't cut anything, but the middle is confusing", {"didn't work"}), ("Don't cut it, I loved it", {"loved it"}), ("Don\u2019t change a word, it never drags", set()), ("Cut the middle", {"less of it"})):
        ok(after.ways(t) == want, f"198.5: {t}", after.ways(t))
    with swap(after, "books", lambda: {"books": [{"title": "Lamp"}]}), swap(after, "proof_pages", lambda p: ["x"] * 9):
        for n in ("0", "ten", "-1"):
            ok("counted from 1" in said(after.cmd_index, ["Lamp", "--proof", "p.pdf", "--page-one", n])[1], f"198.3: --page-one {n} is refused")
    run("kit-author", "book", "add", "Lamp")
    run("kit-author", "bible", "Lamp", "add", "Eliah")
    one, two = put(TMP / "one/draft.md", "# One\n\nEliah was 17 years old.\n"), put(TMP / "two/draft.md", "# Two\n\nEliah was 15 years old.\n")
    rc, out, err = run("kit-author", "bible", "Lamp", "check", one, two)
    ok("Eliah: younger in a later manuscript (17 then 15" in out and "the text gives" not in out, "199.3: two files of one name are two manuscripts", out + err)
    import kit_author_rights as rights
    long = "\u201c" + " ".join(["word"] * 39) + "\u201d"
    verse = "\u201c" + " ".join(["verse"] * 30) + "\u201d"
    for what, text, n in (("another's words beside a verse", f"\u201cFor all have sinned\u201d (Romans 3:23, KJV). He wrote, {long} and sat down.", 1), ("the verse itself", f"{verse} (Romans 8:28, KJV).", 0),
                          ("a verse after its reference", f"As Romans 8:28 (KJV) says, {verse}", 0), ("both in one sentence", f"\u201cAll have sinned\u201d (Romans 3:23, KJV), and he wrote {long} too.", 1)):
        got = rights.scan_rights(put(TMP / "ms.md", f"# Chapter 1\n\n{text}\n"))
        ok(sum(1 for x in got["items"] if "quotation" in str(x)) == n, f"204.2: {what}", got["items"])
    import kit_author_royalties as roy
    led = K / "author/royalties/ledger.json"
    row = lambda cur, r: {"platform": "kdp", "month": "2026-11", "title": "Lamp", "format": "ebook", "market": "all", "currency": cur, "units": 2, "royalty": r}  # noqa: E731
    put(led, {"rows": [row("USD", 10.0), row("EUR", 4.5)], "imports": []})
    out = run("kit-author")[1]
    ok("$10.00 on 2 units and 4.50 EUR in other currencies" in out, "202.4: the overview names other currencies", out)
    out = run("kit-author", "brief", "weekly")[1]
    ok("$10.00 and 4.50 EUR in other currencies" in out, "202.4: so does the weekly review", out)
    rep = put(TMP / "sales.csv", "Royalty Date,Title,Units Sold,Royalty,Currency\n2026-10,Lamp,1,5.10 EUR,EUR\n2026-10,Lamp,1,2.00,USD\n2026-10,Lamp,1,,USD\n")
    rc, out, err = run("kit-author", "royalties", "import", rep)
    ok(rc == 0 and "1 row(s) had a royalty Kit couldn't read" in out and "2026-10 Lamp" in out, "205.2: a royalty that can't be read is said", out + err)
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(TMP / "bad.xlsx", "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets><sheet name="S" sheetId="1" r:id="r1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Target="worksheets/s.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{main}"><si><t>Title</t></si></sst>')
        z.writestr("xl/worksheets/s.xml", f'<worksheet xmlns="{main}"><sheetData><row r="1"><c r="A1" t="s"><v>9</v></c></row></sheetData></worksheet>')
    got, out = said(roy.xlsx_sheets, TMP / "bad.xlsx")
    ok(type(got).__name__ == "Fail" and "damaged" in out, "205.3: a damaged workbook is said", out)
    run("kit-author", "order", "Lamp", "--to", "Ann", "--n", "5")
    rc, out, err = run("kit-author", "order", "O1", "shipped")
    ok(rc == 0 and "You had 0 of Lamp on hand for an order of 5" in out, "206.2: shipping more than there are is said, and still kept", out + err)


@case
def buys_calls():
    import kit_buys
    ti = types.SimpleNamespace(JOURNAL=TMP / "journal", read_days=lambda a, b: [])
    said(kit_buys.cmd_satout, ti, ["add", "2026-12-29", "--why", "Tired", "--would", "breakout +120"])
    out = said(kit_buys.cmd_satout, ti, ["add", "2026-12-29", "--why", "Ill"])[1]
    ok("would have made +120" in out, "209.6: the setups it still has are in the line", out)
    ok("--stopped is a time" in said(kit_buys.cmd_satout, ti, ["add", "2026-12-29", "--stopped", "99:99"])[1], "209.5: 99:99 isn't a stop time")
    ok("HH:MM" in said(kit_buys.cmd_exits, ti, ["add", "2026-12-29", "25:99", "--rule", "+85"])[1], "209.5: nor 25:99 an exit")
    f = put(TMP / "exits.csv", "Date,Closed,Rule P&L\n2026-12-29,25:10,+85\n")
    ok("isn't a time of day" in said(kit_buys.cmd_exits, ti, ["import", str(f)])[1], "209.5: nor in a file")
    import kit_callmore
    call = lambda n: {"name": n, "title": "", "items": [{"what": "one", "minutes": 5}], "at": 0, "open": "", "on": "2026-12-29T10:00"}  # noqa: E731
    d, saved = {"cut": [call("Ann Smith"), call("Ann Jones"), call("Bo Lee")]}, []
    out = said(kit_callmore.cmd_resume, ["Ann", "--done"], lambda: d, saved.append)[1]
    ok("Ann Smith or Ann Jones" in out and not saved and len(d["cut"]) == 3, "210.3: two Anns, and it asks which", out)
    said(kit_callmore.cmd_resume, ["Bo", "--done"], lambda: d, saved.append)
    said(kit_callmore.cmd_resume, ["Ann Jones", "--done"], lambda: d, saved.append)
    ok([r["name"] for r in d["cut"]] == ["Ann Smith"], "210.3: one Bo, or a whole name, is enough", d)


@case
def claims():
    import kit_claims as kc
    (TMP / "claims").mkdir()
    st = kc.FolderStore(TMP / "claims")
    msg = kc.message("1.2.3", "k1")
    with swap(kc.json, "dump", raiser(OSError(28, "No space left on device"))):
        got, out = said(st.claim, "1.2.3", msg)
    ok(isinstance(got, OSError) and not (TMP / "claims/v1.2.3.json").exists() and st.claim("1.2.3", msg) is True, "211.3: a claim cut off part way isn't left as another Kit's", out)
    put(TMP / "repo/VERSION", "1.2.3\n")
    with swap(kc, "local_tags", lambda r: set()), swap(kc, "remote_tags", raiser(kc.ClaimError("no answer"))):
        nxt, why = kc.next_free(TMP / "repo", st, "origin")
    ok(nxt == "1.2.4" and "the tags on origin couldn't be read" in why, "211.4: the next version says what it couldn't see", why)
    with swap(kc, "local_tags", lambda r: set()), swap(kc, "remote_tags", lambda *a: set()):
        ok("couldn't be read" not in kc.next_free(TMP / "repo", st, "origin")[1], "211.4: and only then")


@case
def words():
    import kit_closedown
    for s, want in (("The vendor login was revoked; the final invoice is pending.", True), ("The login was revoked, pending confirmation.", False), ("The login was revoked; still pending confirmation.", False),
                    ("The login was removed but it is still open.", False), ("The server was wiped, but the invoice is outstanding.", True), ("The login is to be revoked; the invoice is paid.", False)):
        ok(kit_closedown._done(s) == want, f"212.5: {s}")
    import kit_cmdusage
    for line, want in (("python3 -W ignore kit-x --json", "kit-x"), ("bash -o pipefail kit-x", "kit-x"), ("bash -euo pipefail /a/kit-x", "kit-x"), ("python3 -X dev -u kit-x", "kit-x"), ("python3 kit-x -m 3", "kit-x"),
                       ("python3 -m json.tool", "python3"), ("bash -lc 'kit-y'", "bash"), ("zsh kit-x -c", "kit-x")):
        ok(kit_cmdusage.names_in(line) == [want], f"212.6: {line}", kit_cmdusage.names_in(line))
    import kit_contracts as kt
    keyed, plain = kt.shape({"a-b": {"n": 1}}), kt.shape({"x": {"n": 1}, "y": {"n": 1}, "z": {"n": 1}})
    both = [kt.merge(keyed, plain), kt.merge(plain, keyed)]
    ok(both[0] == both[1] == keyed, "216.6: a table keyed by name and a plain one are one shape", both)
    now = kt.merge(keyed, kt.shape({"x": {"n": "gone to text"}, "y": {"n": "t"}}))
    ok(kt.breaks(both[0], now), "216.6: and a field that changed kind in either is caught", now)


@case
def cooloff_covered():
    import kit_cooloff
    put(kit_cooloff.STATE / "C4.json", "{cut off")
    for a in ([], ["brief"], ["list"]):
        rc, out, err = run("kit-cooloff", *a) if a else (0, "C4.json can't be read", "")
        ok("C4.json can't be read" in out, f"216.3: a held draft that can't be read is said ({' '.join(a) or 'seen'})", out + err)
    rc, out, err = run("kit-cooloff", "list", "--json")
    ok(json.loads(out) == [] and "C4.json" in err, "216.3: --json stays JSON", out + err)
    ok((kit_cooloff.STATE / "C4.json").read_text(encoding="utf-8") == "{cut off", "216.3: and it's kept as it was")


@case
def day_more():
    import kit_day_more as dm
    for t in ("13pm", "0am", "15:00am"):
        ok("time of day" in said(dm._clock, t)[1], f"218.2: {t} isn't a time")
    ok([dm._clock(t).hour for t in ("12am", "12pm", "6pm", "18:00", "0:30")] == [0, 12, 18, 18, 0], "218.2: the rest read as before")
    off = dm.holidays(2027)
    ok(all(d in off for d in (D(2027, 7, 4), D(2027, 7, 5), D(2027, 6, 18), D(2027, 12, 24), D(2027, 12, 25), D(2027, 12, 31))), "218.6: a holiday's own day and its day off", sorted(off))
    out = said(dm.cmd_routine, None, ["every tue", "every mon", "--from", "2027-06-28"])[1]
    ok("Independence Day (the day off for it); it would need another day" in out, "218.6: a Monday routine over 5-Jul-2027 is flagged", out)
    cal = put(TMP / "empty.json", [])
    rc, out, err = run("kit-meetprep", "where", "--within", "abc", "--json", cal)
    ok(rc and "--within" in err + out, "218.4: --within is read with no meeting ahead", out + err)


print("\n" + (f"{len(fails)} failed" if fails else "all passed"))
sys.exit(1 if fails else 0)
