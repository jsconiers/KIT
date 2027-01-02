#!/usr/bin/env python3
"""A failure isn't shown as nothing there (1.10.2, items 336, 338 to 340, 347, 349, and 350): a calendar, a to-do list, a schedule, a budget check, or an
inbox that couldn't be read is said to be that; a search that stopped short says how far back it went; a research run begins, and says so when it
can't; a hung self-test keeps what it printed; an off-computer copy is matched, and not just measured; and the dashboard says when a morning has no
brief, or when the page itself is old. Made-up records in throwaway Kits, and every outside program is a fake.
Run: python3 tests/test_1102_wrong.py"""
import contextlib
import datetime as dt
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import plistlib
import subprocess
import sys
import tempfile
import types

HERE = pathlib.Path(__file__).resolve().parent
INSTALL = HERE.parent
SHARED = INSTALL / "shared"
sys.path[:0] = [str(SHARED), str(INSTALL / "platform/mac/mail")]
HOLD = tempfile.TemporaryDirectory(prefix="kit-1102w-", ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory(prefix="kit-1102w-")
TMP = pathlib.Path(HOLD.name).resolve()
KIT = TMP / "Claude/Agents/kit"
for d in ("briefs", "memory", ".install/logs", ".install/shared/bin", ".install/shared/morning"):
    (KIT / d).mkdir(parents=True)
os.environ.update(KIT_DIR=str(KIT), HOME=str(TMP), USERPROFILE=str(TMP), PYTHONUTF8="1", KIT_LAUNCH_DIR=str(TMP / "jobs"))
os.environ.pop("XPC_SERVICE_NAME", None)
(TMP / "jobs").mkdir()
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[-900:]}"))
    if not cond:
        fails.append(what)


def case(fn):
    """One that breaks is a failure of its own, and the rest still run."""
    try:
        fn()
    except (Exception, SystemExit) as e:  # noqa: BLE001
        ok(False, f"{fn.__name__} ran", f"{type(e).__name__}: {e}")


def load(path, name=None):
    ld = importlib.machinery.SourceFileLoader(name or "w02_" + path.name.replace("-", "_").replace(".", "_"), str(path))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


def run(path, *args, **env):
    r = subprocess.run([sys.executable, str(path), *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=120,
                       stdin=subprocess.DEVNULL, env=dict(os.environ, **env))
    return r.returncode, r.stdout, r.stderr


def said(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
        got = fn(*a, **k)
    return got, out.getvalue(), err.getvalue()


# ---- 338: what couldn't be read isn't nothing
def meetings():
    tool = SHARED / "bin/kit-meetprep"
    rc, out, err = run(tool, "--json", TMP / "none.json")
    ok(rc == 1 and "no meeting was prepared for" in err and "can't be read" in err, "a prep pack: a calendar that can't be read stops it", (rc, out, err))
    (TMP / "empty.json").write_text("", encoding="utf-8")
    rc, out, err = run(tool, "--json", TMP / "empty.json")
    ok(rc == 1 and "is empty" in err, "a prep pack: an empty answer isn't an empty day", (rc, out, err))
    (TMP / "day.json").write_text("[]", encoding="utf-8")
    rc, out, err = run(tool, "--json", TMP / "day.json")
    ok(rc == 0 and not err.strip(), "a prep pack: a day with nothing on it is still fine", (rc, out, err))
    rc, out, err = run(tool, "--reviews", "--json", TMP / "empty.json")
    ok(rc == 1 and "weren't checked" in err, "reviews: a calendar that wasn't read is said, and the exit says so", (rc, out, err))
    rc, out, err = run(tool, "--reviews", "--brief", "--json", TMP / "empty.json")
    ok(rc == 0 and "Not checked" in out, "reviews in the brief: not checked, and why", (rc, out, err))


def quorum():
    (KIT / "memory/context").mkdir(parents=True, exist_ok=True)
    (KIT / "memory/context/quorum.md").write_text("# Quorum\n\n## Meetings\n- Board: Chair\n- Board review: Chair\n\n## Roles\n- Chair: Pat Doe\n\n"
                                                  "## Said yes\n- 23-Dec-2026 Board: Chair\n", encoding="utf-8")
    (TMP / "two.json").write_text(json.dumps([{"title": t, "start": f"2026-12-23T{h}:00:00", "end": f"2026-12-23T{h}:30:00"} for t, h in (("Board", "09"), ("Board review", "15"))]), encoding="utf-8")
    _, out, err = run(SHARED / "bin/kit-meetprep", "--quorum", "--json", TMP / "two.json", "--json-out", KIT_TODAY="2026-12-21", KIT_NOW="2026-12-21T08:00:00")
    got = {m["title"]: m["ready"] for m in json.loads(out)["meetings"]}
    ok(got.get("Board") is True, "a quorum: a yes for the Board counts on a day with a Board review too", (got, out, err))


def wrap():
    w = load(SHARED / "bin/kit-wrap")
    day = dt.date(2026, 12, 1)

    def ask(text):
        p = TMP / "cal.json"
        p.write_text(text, encoding="utf-8")
        return w.events_for(day, day, types.SimpleNamespace(no_calendar=False, calendar_json=str(p)))
    ok(ask("[]")[0] == [], "the wrap: an empty list is a day with nothing on it", ask("[]"))
    ok(ask("")[0] is None and "gave nothing" in ask("")[1], "the wrap: no answer at all isn't", ask(""))
    ok(ask('{"error": "no access"}')[0] is None, "the wrap: nor is an answer that isn't a list", ask('{"error": "no access"}'))
    if os.name != "nt":
        cmd = TMP / "cal.sh"
        cmd.write_text("#!/bin/sh\necho '[]'\nexit 3\n", encoding="utf-8")
        os.chmod(cmd, 0o755)
        (KIT / ".install/shared/morning/config").write_text(f'CALENDAR_JSON_CMD="{cmd}"\n', encoding="utf-8")
        got = w.events_for(day, day, types.SimpleNamespace(no_calendar=False, calendar_json=None))
        ok(got[0] is None, "the wrap: a calendar command that ended badly isn't an empty day, whatever it printed first", got)
        (KIT / ".install/shared/morning/config").write_text("", encoding="utf-8")
    import kit_cooloff
    real = kit_cooloff.held
    kit_cooloff.held = lambda *a, **k: [{"id": "A", "ready_at": "not a time"}, {"id": "B", "ready_at": "2020-01-01T08:00:00"}]
    try:
        u = w.unfinished(day, day + dt.timedelta(days=1))
    finally:
        kit_cooloff.held = real
    ok(u["ready"] == ["B"] and any("can't be read" in x[0] for x in u["file"]), "the wrap: one damaged held draft is named, and the others still count", u)


def stakeholders():
    s = load(SHARED / "bin/kit-stakeholders")
    page = {"role": "Network lead", "recognised": True, "projects": [], "on_them": [], "on_you": [], "decisions": [], "last_minutes": [], "points": [], "unread": ["questions", "decisions"]}
    text = s.prep_text(page)
    ok("couldn't be read" in text and "couldn't all be read" in text and "None in the last 30 days" not in text and "in what could be read" in text,
       "a stakeholder's page: questions and decisions that couldn't be read aren't shown as none", text)
    proj = TMP / "proj"
    proj.mkdir()
    (proj / "raci.md").write_text("| Deliverable | Architect | Network lead |\n|---|---|---|\n| **Design** | A | R |\n| Test plan | R | A |\n", encoding="utf-8")
    real, s.drafted_cells = s.drafted_cells, lambda text: {"Design": {"Architect": "A", "Network lead": "R"}, "Test plan": {"Architect": "R", "Network lead": "A"}}
    mark = s.RACI_MARK
    (proj / "raci.md").write_text(mark + "\n\n" + (proj / "raci.md").read_text(encoding="utf-8"), encoding="utf-8")
    try:
        got = s.recorded_raci(proj)
    finally:
        s.drafted_cells = real
    ok(got == [], "a RACI row whose name was made bold: Kit's own letters in it still aren't a confirmation", got)


def texts():
    import kit_textbase as base
    base.at(KIT)
    import kit_textdo as td
    real = base.run
    base.run = lambda cmd, *a, **k: (1, "", "QUEUE.md isn't valid")
    try:
        ok(td.owner_items() is None and td.todo_due(dt.date(2026, 12, 1)) is None, "by text: a to-do list that couldn't be read isn't an empty one")
        got = td.cmd_tomorrow("", {})
        lines = "\n".join(td.today_lines(dt.date(2026, 12, 1), {}))
        ok("couldn't read your to-do list" in str(got), "by text: and tomorrow says so too", got)
        ok("couldn't read your to-do list" in lines and "Dates: couldn't read them" in lines, "by text: today says what it couldn't read", lines)
    finally:
        base.run = real
    was, lines = base.BIN, td.today_lines
    base.BIN = TMP / "fakebin"                 # never the real folder: BIN is this code's own
    base.BIN.mkdir()
    cost = base.BIN / "kit-cost"
    cost.write_text("raise SystemExit(1)\n", encoding="utf-8")

    def far_enough(*a):
        raise InterruptedError          # past the budget check: the rest would ask a model
    td.today_lines = far_enough
    try:
        with contextlib.suppress(InterruptedError):
            td.ask("what's on today?", {"cfg": {}})
    finally:
        td.today_lines, base.BIN = lines, was
    kept = base.LOG.read_text(encoding="utf-8") if base.LOG.exists() else ""
    ok("no answer from kit-cost (exit 1)" in kept, "by text: a budget check with no answer goes in the log", kept)


def schedule():
    import kit_schedule as ks
    jobs = TMP / "jobs"
    (jobs / "com.example.kit.morning.plist").write_bytes(plistlib.dumps({"Label": "com.example.kit.morning", "ProgramArguments": ["x"], "StartCalendarInterval": {"Hour": 7, "Minute": 45}}))
    (jobs / "com.example.kit.eod.plist").write_text("<plist><dict>broken", encoding="utf-8")
    got = {j["id"]: j for j in ks.jobs()}
    bad = got.get("com.example.kit.eod", {})
    ok(len(got) == 2 and "can't be read" in bad.get("unread", ""), "the schedule: a job whose file is damaged is there, and said", got)
    import kit_call
    real, real_ran = subprocess.run, kit_call.ran
    answer = types.SimpleNamespace(returncode=1, code=1, stdout="", out="", stderr="ERROR: Access is denied.\n", err="ERROR: Access is denied.\n")
    subprocess.run = kit_call.ran = lambda *a, **k: answer
    try:
        try:
            r = ks._windows()
        except getattr(ks, "Stop", ()) as x:
            r = str(x)
    finally:
        subprocess.run = real
        kit_call.ran = real_ran
    ok(isinstance(r, str) and "Access is denied" in r, "the schedule on Windows: a Task Scheduler that won't say isn't a computer with no jobs", r)
    if sys.platform != "darwin":
        return
    good = jobs / "com.example.kit.morning.plist"
    ctl = TMP / "launchctl"
    ctl.write_text('#!/bin/sh\n[ "$1" = bootout ] && { echo "Operation not permitted" >&2; exit 1; }\nexit 5\n', encoding="utf-8")
    os.chmod(ctl, 0o755)
    os.environ["KIT_LAUNCHCTL"] = str(ctl)
    before, j, sleep = good.read_bytes(), got["com.example.kit.morning"], ks.time.sleep
    ks.time.sleep = lambda s: None
    try:
        names = set()
        for _ in range(2):
            try:
                ks.save(j, "07:45", "08:10", TMP / "state")
                why = "it was taken"
            except ValueError as x:
                why = str(x)
        names = list((TMP / "state").rglob("*morning*"))
    finally:
        ks.time.sleep = sleep
        os.environ.pop("KIT_LAUNCHCTL")
    ok("didn't let go" in why and "Operation not permitted" in why and good.read_bytes() == before, "a new time: a job launchd didn't let go of keeps its old time, and that's said", why)
    ok(len(names) == 2, "a new time: two changes in one second each keep their own copy", names)


# ---- 338 and 340: mail
def mail():
    import outlook_base as ob
    rows = [["#failed", "Inbox", "Work" + ob.US.join(["", ""])[:0], "AppleEvent timed out."], ["1", "a", "b"]]
    good, failed = ob.without_failed(rows, (), "mail")
    ok(good == [["1", "a", "b"]] and failed == ["Inbox (AppleEvent timed out)"], "Outlook: a folder that couldn't be read is a failure, and no message", (good, failed))
    _, _, err = said(ob.say_failed, failed, "mail", False)
    ok("may not be all" in err, "Outlook: what was read still shows, with a line that it may not be all", err)
    try:
        ob.say_failed(failed, "mail", True)
        ok(False, "Outlook: with nothing read at all it's an error")
    except ob.Fail as x:
        ok("couldn't be read" in str(x), "Outlook: with nothing read at all it's an error", x)
    import kitmail_both as kb
    was, kb.SEARCH_SCAN = kb.SEARCH_SCAN, 3
    try:
        msgs = [{"received": f"2026-11-0{n} 08:00", "subject": "x"} for n in (5, 3, 4)]
        _, _, err = said(kb.say_short, msgs, 90)
        ok("newest 3 messages were searched" in err and "03-Nov-2026" in err and "90 days" in err, "a search that read only the newest mail says how far back it went", err)
        _, _, err = said(kb.say_short, msgs[:2], 90)
        ok(err == "", "a search that read it all says nothing of the kind", err)
    finally:
        kb.SEARCH_SCAN = was
    _, _, err = said(kb.say_cut, [("mail", [1, 2, 3])], 2)
    ok(err.strip(), "a list cut at its limit says so", err)
    _, _, err = said(kb.say_cut, [("mail", [1, 2])], 2)
    ok(not err.strip(), "a list that just fills its limit isn't called cut", err)
    _, _, err = said(kb.as_list, "outlook", 0, "[]", "kitmail: some of Outlook's mail couldn't be read, so what's here may not be all: Inbox\nother")
    ok("couldn't be read" in err and "other" not in err, "both apps: what Outlook's half couldn't read is passed on", err)


def outlook_mail():
    import kitmail_outlook as ko
    asked, real = [], ko.message
    ko.message = lambda mid: asked.append(mid) or {"from": "a", "to": "b", "subject": "s", "received": "r", "body": "b"}
    try:
        with contextlib.suppress(SystemExit, ko.Fail):
            _, _, err = said(ko.main, ["read", "--id", "5", "7"])
    finally:
        ko.message = real
    ok(asked != ["7"] and (asked == [] or "7" in err), "Outlook: a number beside --id is said, not passed over", (asked, err))
    m = {"id": "1", "account": "w", "from": "Ann", "subject": "one\ntwo", "received": "2026-11-05 08:00", "read": True, "flagged": False}
    _, out, _ = said(ko.show_listing, [m], True)
    ok("one two" in out, "Outlook: a subject with a line break in it is one line of the list", out)


def windows_mail():
    km = load(INSTALL / "platform/windows/mail/kitmail.py", "w02_winmail")
    tool = KIT / ".install/shared/bin/kit-edits"
    tool.write_text("raise SystemExit(1)\n", encoding="utf-8")
    _, _, err = said(km.record_draft, ["a@example.com"], "Hello", "Body")
    ok("no copy of this draft was kept" in err, "Outlook on Windows: a draft whose copy wasn't kept says so", err)
    tool.write_text("", encoding="utf-8")
    _, _, err = said(km.record_draft, ["a@example.com"], "Hello", "Body")
    ok(err == "", "Outlook on Windows: one that was kept says nothing", err)


# ---- 339: a research run
def research():
    lab, log = TMP / "lab", TMP / "notices.txt"
    (lab / "tradingagents/graph").mkdir(parents=True)
    for f, text in (("__init__.py", ""), ("default_config.py", "DEFAULT_CONFIG = {}\n"), ("graph/__init__.py", ""),
                    ("graph/trading_graph.py", "class TradingAgentsGraph:\n    def __init__(self, *a, **k): pass\n"
                                               "    def propagate(self, *a, **k): return ({'market_report': 'Made up.'}, 'HOLD \\\\ \"maybe\"')\n")):
        (lab / "tradingagents" / f).write_text(text, encoding="utf-8")
    env = {"PYTHONPATH": str(lab)}
    if os.name != "nt":
        fake = TMP / "osascript"
        fake.write_text(f'#!/bin/sh\nfor last; do :; done\nprintf "%s\\n" "$last" >> "{log}"\n', encoding="utf-8")
        os.chmod(fake, 0o755)
        env["KIT_RESEARCH_OSASCRIPT"] = str(fake)
    else:
        env["KIT_RESEARCH_OSASCRIPT"] = str(TMP / "nothing-here")
    out = TMP / "report.md"
    rc, o, err = run(SHARED / "research/run_ta.py", "EXMP", "2026-12-01", out, **env)
    ok(rc == 0 and out.exists() and "Made up." in out.read_text(encoding="utf-8") and out.read_text(encoding="utf-8").startswith("<!-- kit:untrusted"),
       "a research run begins, and its report is written and marked as outside text", (rc, o, err))
    if os.name != "nt":
        ok(log.exists() and 'HOLD \\ "maybe"' in log.read_text(encoding="utf-8"), "its notice keeps a quote and a backslash as they are", log.exists() and log.read_text(encoding="utf-8"))
    (lab / "tradingagents/default_config.py").write_text("raise ImportError('no such part')\n", encoding="utf-8")
    rc, o, err = run(SHARED / "research/run_ta.py", "EXMP", "2026-12-01", TMP / "second.md", **env)
    ok(rc != 0 and not (TMP / "second.md").exists(), "one that can't begin ends badly", (rc, err))
    if os.name != "nt":
        ok("couldn't start" in log.read_text(encoding="utf-8"), "and says it couldn't start", log.read_text(encoding="utf-8"))


# ---- 336: the budget
def budget():
    import kit_claude as kc
    tool = TMP / "cost.py"
    kc.COST = tool
    for text, code, stop, warned in (("ok 10%", 0, False, False), ("warn 85%", 1, False, False), ("stop 97%", 2, True, False), ("", 1, False, True), ("stop", 1, False, True)):
        tool.write_text(f"print({text!r})\nraise SystemExit({code})\n", encoding="utf-8")
        got, _, err = said(kc.budget_stopped, "textback")
        ok(got is stop and ("goes ahead unchecked" in err) is warned, f"the budget: {text or 'no answer'}, exit {code}", (got, err))
    log = TMP / "budget.log"
    said(kc.budget_stopped, "textback", log)
    ok("goes ahead unchecked" in log.read_text(encoding="utf-8"), "the budget: and it's in the run's own log when it has one")


# ---- 349: a self-test that hangs
def selftest():
    tests = TMP / "tests"
    tests.mkdir()
    (tests / "test_hangs.py").write_text('import sys, time\nprint("got as far as caf\\u00e9")\nprint("and a warning", file=sys.stderr)\ntime.sleep(60)\n', encoding="utf-8")
    st = load(SHARED / "bin/kit-selftest")
    got = st.run_one(tests / "test_hangs.py", 3)
    text = str(got)
    ok("got as far as caf" in text and "and a warning" in text and "no result after 3 s" in text, "a self-test that hung keeps what it had printed", text)


# ---- 347: the copy off this computer
def backups():
    bk, away = TMP / "bk", TMP / "OneDrive - Example/backups"
    bk.mkdir()
    away.mkdir(parents=True)
    env = dict(BACKUP_DIR=str(bk), BACKUP_OFFSITE_KEEP="2", BACKUP_ENCRYPT="off")
    a, b, odd = (bk / f"kit-backup-{s}.tar.gz.enc" for s in ("20261201-080000", "20261202-080000", "20261340-080000"))
    for p in (a, b, odd):
        p.write_bytes(os.urandom(3000))
    (away / b.name).write_bytes(b"\0" * 3000)                    # the right name and size, and not the backup
    kb = load(SHARED / "bin/kit-backup")
    names = [p.name for p in kb.newest_first(bk)]
    ok(names == [b.name, a.name, odd.name], "backups: one with an impossible date in its name isn't the newest", names)
    rc, out, err = run(SHARED / "bin/kit-backup", "offsite", "--to", away, **env)
    ok(rc == 0 and (away / b.name).read_bytes() == b.read_bytes() and (away / a.name).exists() and not (away / odd.name).exists(),
       "backups: a file of the same size that isn't this backup is copied over", (rc, out, err))
    st = json.loads((KIT / ".install/logs/backup-offsite.json").read_text(encoding="utf-8"))
    ok(set(st.get("matched", "").split()) == {a.name, b.name}, "backups: and which copies were matched is kept", st)
    rc, out, err = run(SHARED / "bin/kit-backup", "offsite", "--to", away, **env)
    ok(rc == 0 and "nothing new to copy" in out, "backups: the next time there's nothing to copy", (rc, out, err))
    ok(hashlib.sha256((away / a.name).read_bytes()).digest() == hashlib.sha256(a.read_bytes()).digest(), "backups: the other copy matches too")


# ---- 350 and 336: the dashboard
def dashboard():
    page = KIT / "dashboard.html"
    today = dt.date.today()       # real clock: the page is built by another program, for the day it is now
    (KIT / "QUEUE.md").write_text("# Queue\n\n## You\n\n## Kit\n", encoding="utf-8")
    cfg = KIT / ".install/shared/morning/config"
    old = KIT / "briefs/latest-text.txt"
    old.write_text("Yesterday's words", encoding="utf-8")
    when = (dt.datetime.now() - dt.timedelta(days=1)).timestamp()       # real clock: a day older than the page built now
    os.utime(old, (when, when))       # real clock: the same

    def build():
        rc, out, err = run(SHARED / "dashboard.py")
        return page.read_text(encoding="utf-8") if page.exists() else "", rc, err
    cfg.write_text('SKIP_DAYS=""\n', encoding="utf-8")
    text, rc, err = build()
    ok(rc == 0 and "No brief yet today." in text and "Yesterday&#x27;s words" in text, "the dashboard: today's brief is missing, and it says so above the older one", (rc, err))
    log = KIT / f".install/logs/{today:%Y-%m-%d}.log"
    log.write_text("== x start morning \n== x end morning rc=1\n== delivery failed: the failure notice couldn't be sent (exit 1)\n", encoding="utf-8")
    ok("ended without one" in build()[0], "the dashboard: and that the morning run ended without one")
    log.write_text("", encoding="utf-8")
    cfg.write_text(f'SKIP_DAYS="{today.isoweekday()}"\n', encoding="utf-8")
    ok("No brief yet today." not in build()[0], "the dashboard: a day with no brief is no fault")
    cfg.write_text('SKIP_DAYS=""\n', encoding="utf-8")
    (KIT / f"briefs/{today:%Y-%m-%d}.md").write_text("# Brief\n", encoding="utf-8")
    ok("No brief yet today." not in build()[0], "the dashboard: nor is a day whose brief is there")
    tool = KIT / ".install/shared/bin/kit-cost"
    tool.write_text("raise SystemExit(1)\n", encoding="utf-8")
    ok("It couldn't be checked: no answer" in build()[0], "the dashboard: a budget that couldn't be checked has a banner")
    tool.write_text('print(\'{"level": "ok", "pct_used": 3}\')\n', encoding="utf-8")
    text = build()[0]
    ok("couldn't be checked: no answer" not in text and "not-rebuilt" not in text, "the dashboard: one that's fine has none")
    queue = (KIT / "QUEUE.md").read_bytes()
    (KIT / "QUEUE.md").write_bytes(b"\xff\xfe\x00 not text")
    for _ in range(2):
        text, rc, err = build()
    ok(rc != 0 and text.count('id="not-rebuilt"') == 1 and "This page is old" in text, "the dashboard: a page that couldn't be rebuilt says it's old, once", (rc, err, text[:900]))
    (KIT / "QUEUE.md").write_bytes(queue)
    text, rc, err = build()
    ok(rc == 0 and "not-rebuilt" not in text, "the dashboard: and the next good one is clean again", (rc, err))


for fn in (meetings, quorum, wrap, stakeholders, texts, schedule, mail, outlook_mail, windows_mail, research, budget, selftest, backups, dashboard):
    case(fn)
print("all passed" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
