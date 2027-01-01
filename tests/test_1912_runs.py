#!/usr/bin/env python3
"""1.9.12, the runs and what they stand on, a case or more each: the Windows kitmail and an id whose account isn't there; claude's exit code
in run.ps1; a task ticked in Outlook when the sync stops part-way; one bad entry in RUN_USEFUL; the reader of each try at a run
(kit_attempts); what kit-textback keeps while it's paused, damaged, or run twice; a notice that may have gone; a resend's copy; the
end-of-run lock; both mail apps read together. Stand-ins and made-up data in throwaway Kits; nothing is sent and no model is called.

Run: python3 tests/test_1912_runs.py"""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1912-runs-"))


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def part(fn):
    """One part of the test; an error in it is one failure, and the rest still run."""
    try:
        fn()
    except BaseException:  # noqa: BLE001
        ok(False, f"{fn.__name__} ran to its end", traceback.format_exc()[-900:])


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(REPO / path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


# ---- the Windows kitmail: an id's account
class Coll(list):
    Count = property(len)

    def Item(self, i):
        return self[i - 1]


def windows_kitmail():
    km = load("platform/windows/mail/kitmail.py", "kitmail_win")

    def account(name, store):
        inbox = types.SimpleNamespace(StoreID=store, Items=Coll())
        return types.SimpleNamespace(DisplayName=name, SmtpAddress=name.lower() + "@example.com", UserName=name,
                                     DeliveryStore=types.SimpleNamespace(GetDefaultFolder=lambda n: inbox, StoreID=store))
    opened = []

    def get(entry, store=None):
        opened.append(entry)
        return types.SimpleNamespace(Parent=types.SimpleNamespace(StoreID={"P1": "S-private"}.get(entry, "S-work")), Subject="Hello", Body="the text",
                                     SenderName="Sam", SenderEmailAddress="sam@example.com", ReceivedTime=None, Recipients=Coll(), Attachments=Coll())
    ns = types.SimpleNamespace(Accounts=Coll([account("Work", "S-work"), account("Private", "S-private")]), GetItemFromID=get)

    def read(mid):
        opened.clear()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                km.cmd_read(ns, ["private"], mid)
                rc = 0
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue() + err.getvalue()
    rc, said = read("Work|W1")
    ok(rc in (0, None) and "the text" in said, "Windows kitmail: a message in an account it reads opens", (rc, said))
    rc, said = read("Renamed|P1")
    ok(rc not in (0, None) and "the text" not in said and not opened and "matches that id" in said,
       "Windows kitmail: an id whose account isn't there opens nothing, and says why", (rc, said, opened))
    rc, said = read("Work|P1")
    ok(rc not in (0, None) and "the text" not in said and "off-limits" in said, "and one that names an open account can't bring a private one's message", (rc, said))


# ---- a task ticked in Outlook, and a sync that stops before it's checked off
def outlook_ticks():
    mac = load("platform/mac/reminders/outlook_tasks_backend.py", "otb_mac")
    tasks = {1: ["Ticked", True], 2: ["Open", False], 3: ["Gone", False]}

    def osa(script, *a):
        if script == mac.AS_LIST:
            return "".join(f"{i}\x1f{n}\x1f{'1' if d else '0'}\x1f\x1e" for i, (n, d) in tasks.items())
        if script == mac.AS_CREATE:
            tasks[max(tasks) + 1] = [a[1], False]
            return str(max(tasks))
        i, act = int(a[1]), a[2]
        if act == "delete":
            tasks.pop(i)
        elif act == "clear" and i in tasks and tasks[i][1]:
            tasks.pop(i)
        return "ok"
    mac._osa = osa
    b = mac.OutlookTasksMacBackend()
    want = [{"title": "Ticked", "due": None}, {"title": "Open", "due": None}]
    ok(b.mirror(want, "L") == ["Ticked"] and list(tasks.values()) == [["Ticked", True], ["Open", False]],
       "Outlook on the Mac: a ticked task is told of and stays, isn't made again, and one no longer wanted goes", tasks)
    ok(mac.OutlookTasksMacBackend().mirror(want, "L") == ["Ticked"], "a sync that stopped there finds the tick at the next one")
    b.clear_done("L")
    ok(list(tasks.values()) == [["Open", False]], "once it's checked off, the ticked one leaves Outlook", tasks)
    tasks[1] = ["Again", True]
    b.mirror(want, "L")
    tasks[1][1] = False
    b.clear_done("L")
    ok(tasks.get(1) == ["Again", False], "one un-ticked in between isn't deleted", tasks)
    ok("if todo flag of t is completed then delete t" in mac.AS_UPDATE and "my clean(name of t)" in mac.AS_LIST, "the AppleScript looks before it clears, and cleans each name")
    if shutil.which("osascript"):                # the handler alone, with no app asked for
        body = re.search(r"on clean\(t\).*?end clean", mac.AS_COMMON, re.S)
        r = subprocess.run(["osascript", "-e", (body.group(0) if body else "on clean(t)\nreturn t\nend clean")
                            + '\nreturn my clean("a" & (character id 31) & "b" & (character id 30) & "c d")'], capture_output=True, text=True)
        ok(r.stdout.strip() == "a b c d", "a separator in a task's name becomes a space", r)

    class Items(Coll):
        def Add(self, kind):
            t = Task("", False)
            self.append(t)
            return t

    class Task:
        n = 0

        def __init__(self, s, d):
            Task.n += 1
            self.EntryID, self.Subject, self.Complete, self.DueDate = f"E{Task.n}", s, d, None

        def Save(self):
            pass

        def Delete(self):
            folder.Items.remove(self)
    folder = types.SimpleNamespace(Name="L", Items=Items())
    folder.Items.extend([Task("Ticked", True), Task("Open", False), Task("Gone", False)])
    tasksf = types.SimpleNamespace(Folders=Coll([folder]))
    app = types.SimpleNamespace(GetNamespace=lambda n: types.SimpleNamespace(GetDefaultFolder=lambda n: tasksf))
    client = types.ModuleType("win32com.client")
    client.Dispatch = lambda n: app
    pkg = types.ModuleType("win32com")
    pkg.client = client
    com = types.ModuleType("pythoncom")
    com.CoInitialize = lambda: None
    sys.modules.update({"win32com": pkg, "win32com.client": client, "pythoncom": com})
    try:
        b = load("platform/windows/reminders/outlook_tasks_backend.py", "otb_win").OutlookTasksBackend()
        have = lambda: [(t.Subject, t.Complete) for t in folder.Items]  # noqa: E731
        ok(b.mirror(want, "L") == ["Ticked"] and have() == [("Ticked", True), ("Open", False)], "Outlook on Windows: a ticked task stays until it's checked off", have())
        b.clear_done("L")
        ok(have() == [("Open", False)], "and leaves after", have())
        again = Task("Again", True)
        folder.Items.append(again)
        b.mirror(want, "L")
        again.Complete = False
        b.clear_done("L")
        ok(("Again", False) in have(), "and one un-ticked in between isn't deleted", have())
    finally:
        for m in ("win32com", "win32com.client", "pythoncom"):
            sys.modules.pop(m, None)


# ---- RUN_USEFUL, an entry at a time; and each try at a run
DAY = dt.date(2026, 12, 28)                  # a Monday


def runs_kit(name, conf="", log="", steps="", mode="morning"):
    k = TMP / name
    for d in (".install/shared/morning", ".install/logs/steps", ".install/state"):
        (k / d).mkdir(parents=True)
    (k / ".install/shared/morning/config").write_text(conf + "\n", encoding="utf-8")
    (k / f".install/logs/{DAY}.log").write_text(log, encoding="utf-8")
    if steps:
        (k / f".install/logs/steps/{DAY}-{mode}.jsonl").write_text(steps, encoding="utf-8")
    return k


def job(mode, at):
    return {"id": f"com.x.kit.{mode}", "times": [{"at": at, "days": [1, 2, 3, 4, 5, 6, 7]}], "label": mode, "path": ""}


def at(clock, what):
    return f"== Mon Dec 28 {clock} EST 2026 {what}\n"


def step(clock, name, status="ok", detail="", **more):
    return json.dumps(dict({"ts": f"2026-12-28T{clock}", "step": name, "status": status, "detail": detail}, **more)) + "\n"


def run_useful():
    import kit_missed as km
    jobs = [job("morning", "07:00"), job("open", "09:45")]
    noon = dt.datetime(2026, 12, 28, 10, 30)
    for bad, named in (("morning=09:75", "09:75"), ("morning=25:00", "25:00"), ("mornin=14:00", "mornin"), ("morning", "'morning'")):
        k = runs_kit("useful-" + re.sub(r"\W", "", bad), f'RUN_USEFUL="{bad} open=11:15"')
        rows = {r["mode"]: r["until"].strftime("%H:%M") for r in km.missed(k, noon, jobs)}
        ok(rows == {"morning": "15:00", "open": "11:15"}, f"RUN_USEFUL with {bad}: that run keeps its own time, and the other entry still counts", rows)
        ok(len(km.useful(k)[1]) == 1 and named in km.useful(k)[1][0], "and the entry is named", km.useful(k)[1])
    k = runs_kit("useful-good", 'RUN_USEFUL="morning=14:00, open = 11:15"')
    ok(km.useful(k)[1] == [] and km.until(k)["morning"] == "14:00" and km.until(k)["open"] == "11:15", "good entries say nothing", km.useful(k))
    k = runs_kit("useful-once", 'RUN_USEFUL="morning=09:75"')
    early = dt.datetime(2026, 12, 28, 5, 0)
    said = [km.come_back(k, early, jobs) for _ in range(2)]
    ok("09:75" in said[0] and said[1] == "", "the catch-up says it once, not at every look", said)
    e = dict(os.environ, KIT_DIR=str(k), HOME=str(TMP / "nohome"), KIT_TODAY="2026-12-28", KIT_NOW="2026-12-28T05:00:00", PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-tasks"), "missed"], capture_output=True, text=True, env=e, timeout=60)
    ok(r.returncode == 0 and "09:75" in r.stderr, "and kit-tasks missed says it", (r.returncode, r.stdout, r.stderr))


def tries_at_a_run():
    import kit_missed as km
    import kit_mornings
    log = (at("07:00:00", "start morning ") + "claude is working\n" + at("07:30:00", "start morning [Test] ") + at("07:31:00", "end morning rc=0")
           + at("08:00:00", "morning: waiting for another run to finish (weekly)") + at("08:10:00", "start morning ") + at("08:25:00", "end morning rc=0"))
    st = (step("06:59:50", "dates") + step("07:05:00", "calendar", "failed", "no answer") + step("08:12:00", "calendar") + step("08:24:00", "model")
          + step("08:24:30", "delivery", "delivered") + step("11:00:00", "calendar", "failed", "a replay", replay=True))
    k = runs_kit("tries", "", log, st)
    (k / ".install/VERSION.json").write_text(json.dumps({"version": "1.9.11", "installed": "2026-12-28 08:05", "history": [{"version": "1.9.10", "installed": "2026-12-20 10:00"}]}), encoding="utf-8")
    before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in k.rglob("*") if p.is_file()}
    import kit_attempts
    got = kit_attempts.attempts(k, DAY, "morning")
    ok([(a["outcome"], a["test"], a["rc"], a["release"]) for a in got] == [("unfinished", False, None, "1.9.10"), ("ok", True, 0, "1.9.10"), ("ok", False, 0, "1.9.11")],
       "each try apart: one that stopped, a test, and the one that ran; with the release each ran on", [(a["outcome"], a["test"], a["rc"], a["release"]) for a in got])
    ok(len({a["id"] for a in got}) == 3 and got[0]["end"] is None and got[2]["end"] == dt.datetime(2026, 12, 28, 8, 25) and got[2]["waited"] == 10,
       "each has its own id, start, and end, and the wait is the one's that waited", got)
    ok([[s[1] for s in a["steps"]] for a in got] == [["dates", "calendar"], [], ["calendar", "model", "delivery"]], "a step is its own try's, and a replay's is no try's",
       [[s[1] for s in a["steps"]] for a in got])
    li = km.life(k, "morning", DAY)
    ok(li["started"] == dt.datetime(2026, 12, 28, 8, 10) and all(s[2] != "failed" for s in li["steps"]) and li["sent"] == "delivered", "kit-tasks life: the last real try, not the parts of an earlier one", li)
    ok({p: (p.stat().st_mtime_ns, p.read_bytes()) for p in k.rglob("*") if p.is_file()} == before, "reading them writes nothing")
    # A stopped real run and a test after it: the test's end isn't the real one's.
    k = runs_kit("stopped", "", at("07:00:00", "start morning ") + at("09:00:00", "start morning [Test] ") + at("09:02:00", "end morning rc=0"))
    ok(km.life(k, "morning", DAY)["ended"] is None, "a morning that never ended isn't ended by a later test", km.life(k, "morning", DAY))
    # Another run's time limit isn't the morning's.
    k = runs_kit("others", "", at("07:00:00", "start morning ") + at("07:05:00", "worklist run hit its time limit (600 s)") + at("07:20:00", "end morning rc=0"), step("07:19:00", "model"))
    m = kit_mornings.one(k, k / f".install/logs/{DAY}.log")
    ok(kit_attempts.attempts(k, DAY, "morning")[0]["outcome"] == "ok" and m, "another run's time limit isn't this one's", m)
    # A run whose name begins another's.
    k = runs_kit("names", "", at("09:45:00", "start open-x "))
    ok([r["mode"] for r in km.missed(k, dt.datetime(2026, 12, 28, 10, 30), [job("open", "09:45")])] == ["open"], "open-x beginning doesn't stand for open")


def two_jobs_apart():
    import kit_missed as km
    k = runs_kit("two")
    jobs, now, started = [job("morning", "07:00"), job("open", "09:45")], dt.datetime(2026, 12, 28, 10, 0), []
    was = km.start
    km.start = lambda r: (started.append(r["mode"]), (r["mode"] == "open", "no such job"))[1]
    try:
        for i in range(40):                  # half an hour apart at first is enough for every wait between tries
            km.come_back(k, now + dt.timedelta(minutes=2 * i), jobs)
    finally:
        km.start = was
    n = {m: started.count(m) for m in ("morning", "open")}
    ok(n["morning"] == km.TRIES and n["open"] >= 1, "two overdue runs: one that can't be started uses its own tries, and the other still gets its own", (n, started))


# ---- kit-textback
def textback():
    if os.name == "nt":
        return
    k = TMP / "tb"
    (k / ".install/platform/mac/textback/KitMessages.app").mkdir(parents=True)
    os.environ["KIT_DIR"] = str(k)
    try:
        tb = load("shared/bin/kit-textback", "kit_textback_1912")
    finally:
        os.environ.pop("KIT_DIR")
    sent = []
    tb.textout.deliver = lambda reply, st, cfg: sent.append(reply) or reply
    now = time.time()
    tb.base.PAUSED.parent.mkdir(parents=True, exist_ok=True)
    tb.base.PAUSED.write_text("")
    st = {"unsent": [{"text": "kit today", "reply": "Kit: the day", "first": now - 3600, "asked": now - 3600, "last": 0, "tries": 1}]}
    tb.textout.resend_unsent(st, {})
    ok(not sent and st["unsent"], "textback: nothing goes while Kit is paused")
    # Paused for 30 hours; then it's on again.
    st["unsent"][0].update(first=now - 31 * 3600, asked=now - 31 * 3600)
    if "paused_look" in st:
        st["paused_look"] = now - 30 * 3600
    tb.base.PAUSED.unlink()
    tb.textout.resend_unsent(st, {})
    day = dt.datetime.fromtimestamp(now - 31 * 3600).strftime("%d-%b %H:%M")
    ok(len(sent) == 1 and day in sent[0], "a reply held by a long pause still goes, and says the day it answers", (sent, day))
    sent.clear()
    st = {"unsent": [{"text": "x", "reply": "Kit: old", "first": now - 13 * 3600, "asked": now - 13 * 3600, "last": 0, "tries": 1}]}
    tb.textout.resend_unsent(st, {})
    ok(not sent and not st.get("unsent"), "one that failed for 12 hours with no pause is still given up")
    # The waiting codes, damaged.
    tb.base.PENDING.parent.mkdir(parents=True, exist_ok=True)
    tb.base.PENDING.write_text('{"ABCD": {"expires": 99')
    said = []
    tb.base.log = lambda m: said.append(m)
    ok(tb.textrules.pending_load() == {} and any("can't be read" in m for m in said), "a damaged list of codes is said", said)
    ok(any("ABCD" in p.read_text(errors="replace") for p in tb.base.PENDING.parent.glob(tb.base.PENDING.name + "*")) and list(tb.base.PENDING.parent.glob(tb.base.PENDING.name + ".unreadable*")),
       "and kept as it was", list(tb.base.PENDING.parent.iterdir()))
    # claude not starting leaves no file behind.
    td = TMP / "tb-tmp"
    td.mkdir()
    was, tempfile.tempdir = tempfile.tempdir, str(td)
    real, tb.base.run = tb.base.run, lambda *a, **kw: (1, "", "")
    tb.textdo.ask_command = lambda *a: [str(TMP / "no-such-claude")]
    try:
        with contextlib.suppress(OSError):
            tb.textdo.ask("what's next?", tb.context({"TEXTBACK": "on"}))
    finally:
        tempfile.tempdir, tb.base.run = was, real
    ok(not list(td.glob("kit-textback-*")), "a question claude couldn't be started for leaves no temporary file", list(td.iterdir()))
    # `once` beside the watcher.
    import kit_lock
    looks = []
    tb.check = lambda *a, **kw: looks.append(1) or True
    tb.read_config = lambda: {"TEXTBACK": "on"}
    err = io.StringIO()
    with kit_lock.Job(tb.base.STATE_DIR / ".look.lock", "another look"), contextlib.redirect_stderr(err):
        rc = tb.main(["once"])
    ok(rc == 1 and not looks and "did nothing" in err.getvalue(), "once beside the watcher does nothing and says so", (rc, looks, err.getvalue()))
    ok(tb.main(["once"]) == 0 and looks == [1], "and alone it looks")


# ---- both mail apps together
def both_apps():
    kb = load("platform/mac/mail/kitmail_both.py", "kitmail_both_1912")
    kb.LAST = TMP / "cache/last-both.json"

    def broken(*a):
        raise kb.Fail("accounts can't be read")
    kb.ask = broken
    err = io.StringIO()
    got = [("mail", [{"id": "1"}]), ("outlook", [{"id": "2"}])]
    with contextlib.redirect_stderr(err):
        pairs = kb.pairs_for(got) if hasattr(kb, "pairs_for") else kb.shared_accounts()
    ok(pairs is None and "listed twice" in err.getvalue(), "both apps: accounts that can't be read are said, since a message may show twice", err.getvalue())
    kb.LAST.parent.mkdir(parents=True)
    other = kb.LAST.with_suffix(".tmp")
    other.write_text("another listing, half written")
    with contextlib.redirect_stdout(io.StringIO()):
        kb.show([{"app": "mail", "id": "a|1", "from": "Sam", "subject": "Hi", "received": "2026-12-28 09:00"}], True)
    ok(other.exists() and json.loads(kb.LAST.read_text()) == {"1": ["mail", "a|1"]} and (os.name == "nt" or oct(kb.LAST.stat().st_mode & 0o777) == "0o600"),
       "two listings at once don't share a temporary file", list(kb.LAST.parent.iterdir()))


# ---- the runners
STUB = '''import json, os


def install(channels):
    def make(name):
        def ch(ctx):
            plan = json.load(open(os.environ["STUB_PLAN"]))
            res = plan.get(ctx.get("side") or "all", True)
            open(os.environ["STUB_LOG"], "a").write(json.dumps([ctx.get("side") or "all", res, ctx["text"]]) + "\\n")
            return res
        return ch
    for n in ("local", "imessage", "outlook-drafts", "outlook-review", "sms"):
        channels[n] = make(n)
'''
CONF = 'DELIVERY_PERSONAL="imessage"\nDELIVERY_WORK="sms"\nDELIVERY="sms"\nPHONE_APPROVALS="off"\nOUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\nRUN_ALERTS="off"\n'
TODAY = dt.date.today().isoformat()                       # real clock: run.sh and run.ps1 name the day's files by it


class Runner:
    def __init__(self, name, kind):
        self.kind, self.home = kind, TMP / name
        self.kit = self.home / "Claude/Agents/kit"
        sh = self.kit / ".install/shared"
        shutil.copytree(REPO / "shared", sh, ignore=shutil.ignore_patterns("__pycache__", "ppmx", "*.pyc"))
        src = (sh / "deliver.py").read_text(encoding="utf-8")
        mark = 'if __name__ == "__main__":'
        (sh / "deliver.py").write_text(src.replace(mark, "import deliver_stub  # noqa: E402\ndeliver_stub.install(CHANNELS)\n\n\n" + mark), encoding="utf-8")
        (sh / "deliver_stub.py").write_text(STUB, encoding="utf-8")
        for d in ("briefs", ".install/logs"):
            (self.kit / d).mkdir(parents=True, exist_ok=True)
        self.conf(CONF)
        self.bin = self.home / ".local/bin"
        self.bin.mkdir(parents=True)
        self.tool("claude", 'cat > /dev/null 2>&1 < /dev/null\n[ -n "$FAKE_FAIL" ] && { echo \'{"type":"result","is_error":true,"total_cost_usd":0.01,"usage":{}}\'; exit 3; }\necho "Kit test" > "$KIT_DIR/briefs/worklist-text.txt"\n'
                            'echo \'{"type":"result","result":"done","total_cost_usd":0.01,"usage":{}}\'\n')
        if os.name == "nt":                                # a script PowerShell finds by its name, as npm's own claude is there
            (self.bin / "claude.ps1").write_text('if ($env:FAKE_FAIL) { \'{"type":"result","is_error":true,"total_cost_usd":0.01,"usage":{}}\'; exit 3 }\n', encoding="utf-8")
        self.tool("python", f'exec "{sys.executable}" "$@"\n')
        self.plan, self.log = self.home / "plan.json", self.home / "sent.jsonl"
        self.sends(personal=True, work=True)

    def conf(self, text):
        (self.kit / ".install/shared/morning/config").write_text(text, encoding="utf-8")

    def tool(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/bash\n" + body, encoding="utf-8")
        p.chmod(0o755)

    def sends(self, **plan):
        self.plan.write_text(json.dumps(plan))
        self.log.write_text("")

    def sent(self):
        return [tuple(json.loads(x)[:2]) for x in self.log.read_text().splitlines()]

    def run(self, mode, timeout=240, **env):
        e = {x: v for x, v in os.environ.items() if not x.startswith("KIT_") and x.lower() not in ("https_proxy", "http_proxy")}
        e.update(HOME=str(self.home), USERPROFILE=str(self.home), KIT_DIR=str(self.kit), STUB_PLAN=str(self.plan), STUB_LOG=str(self.log), PYTHONDONTWRITEBYTECODE="1",
                 PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}", **env)
        cmd = ["zsh", str(REPO / "platform/mac/morning/run.sh"), mode] if self.kind == "run.sh" else ["pwsh", "-NoProfile", "-File", str(REPO / "platform/windows/morning/run.ps1"), mode]
        try:
            return subprocess.run(cmd, capture_output=True, text=True, env=e, cwd=str(self.kit), timeout=timeout, stdin=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired:
            return "too long"

    def logtext(self):
        return "".join(p.read_text(encoding="utf-8", errors="replace") for p in (self.kit / ".install/logs").glob("20*.log"))


def runner(kind):
    r = Runner(kind.replace(".", "-"), kind)
    logs = r.kit / ".install/logs"
    # claude's own exit code
    r.run("worklist", FAKE_FAIL="1")
    rows = [json.loads(x) for x in (logs / "cost.jsonl").read_text().splitlines()] if (logs / "cost.jsonl").exists() else []
    ok("end worklist rc=3" in r.logtext() and [x.get("rc") for x in rows if x.get("mode") == "worklist"][-1:] == [3],
       f"{kind}: a claude that fails is recorded as failed, with its own code", (r.logtext()[-500:], rows))
    if os.name == "nt":
        print(f"skip the runner on Windows: the rest of {kind}'s cases (their stand-ins are the Mac's; PowerShell runs them there)")
        return r
    # A notice that may have gone: Messages didn't answer in time.
    r.conf(CONF + 'COST_BUDGET_MONTHLY="1"\n')
    (logs / "cost.jsonl").write_text(json.dumps({"date": f"{TODAY[:7]}-01T08:00:00", "mode": "morning", "cost_usd": 96}) + "\n")
    all_sent = []
    if kind == "run.ps1":                    # there a notice no channel takes is put in a file, and counts as told
        plans, want = ("uncertain", True), [[("personal", "uncertain")], []]
    else:
        plans, want = (False, "uncertain", True), [[("personal", False)], [("personal", "uncertain")], []]
    for plan in plans:
        r.sends(personal=plan)
        r.run("worklist")
        all_sent.append(r.sent())
    ok(all_sent == want and (logs / f"{TODAY}.cost-notice").exists(),
       f"{kind}: a budget notice that may have gone isn't sent twice, and one that didn't is tried again", all_sent)
    (logs / "cost.jsonl").unlink()
    r.conf(CONF)
    # A resend with only the job left.
    b = r.kit / "briefs"
    for side in ("", "-work", "-personal"):
        (b / f"weekly-text{side}.txt").write_text(f"The evening{side}\n")
    r.sends(personal=False, work=False)
    e = dict(os.environ, HOME=str(r.home), KIT_DIR=str(r.kit), STUB_PLAN=str(r.plan), STUB_LOG=str(r.log))
    subprocess.run([sys.executable, str(r.kit / ".install/shared/deliver.py"), "--mode", "weekly", "--text", str(b / "weekly-text.txt"), "--job", str(b / "unsent-weekly.job.json")], env=e,
                   capture_output=True, cwd=str(r.kit))
    again = dict(KIT_REPLAY_RESEND="1", KIT_REPLAY_RUN="weekly", KIT_REPLAY_DATE=TODAY)
    r.sends(personal=True, work=False)
    r.run("replay", **again)
    ok((b / "unsent-weekly.job.json").exists() and not list(b.glob("resent-weekly*")), f"{kind}: a resend that went in part keeps its job, and no copy yet", sorted(p.name for p in b.iterdir()))
    r.sends(personal=True, work=True)
    r.run("replay", **again)
    kept = {p.name: p.read_text().strip() for p in b.glob("resent-weekly*")}
    ok(kept == {f"resent-weekly-{TODAY}-work.txt": "The evening-work", f"resent-weekly-{TODAY}-personal.txt": "The evening-personal"} and not (b / "unsent-weekly.job.json").exists(),
       f"{kind}: a resend from the job alone leaves a copy of what went", (kept, r.logtext()[-600:]))
    return r


def trial(r):
    """A trial week's comparison (1.9.13) comes last in a morning's run, once the brief went, with the run's lock let go."""
    logs, seen, state = r.kit / ".install/logs", r.home / "trial-seen", r.kit / ".install/state"
    (r.kit / ".install/shared/bin/kit-preview").write_text("#!/usr/bin/env python3\nimport pathlib, sys\n"
        f"held = [p.name for p in pathlib.Path({str(logs)!r}).glob('.run.lock*') if p.is_dir()]\n"
        f"open({str(seen)!r}, 'a').write(' '.join(sys.argv[1:]) + ' ' + str(held) + '\\n')\n", encoding="utf-8")
    state.mkdir(exist_ok=True)

    def go(trials):
        for f in [seen, *logs.glob(f"{TODAY}*done*")]:
            if f.exists():
                f.unlink()
        (state / "trials.json").write_text(json.dumps(trials), encoding="utf-8")
        r.sends(personal=True, work=True)
        r.run("morning", KIT_TEST_END_WAIT="5")
        return [x for x in seen.read_text().splitlines() if x.startswith("version")] if seen.exists() else []
    got = go({"trials": [{"id": 1, "version": "9.9.9"}]})
    ok(got == ["version run []"], f"{r.kind}: a trial version is asked once, after the brief, with no lock held", (got, r.logtext()[-900:]))
    got = go({"trials": [{"id": 1, "section": "dates"}]})
    ok(got == [], f"{r.kind}: with no version on trial, nothing is asked", got)


def run_sh():
    if not shutil.which("zsh"):
        return
    r = runner("run.sh")
    import fcntl
    g = r.kit / ".install/logs/.run.end.guard"
    dash = r.kit / "dashboard.html"
    if dash.exists():
        dash.unlink()
    with open(g, "a") as f:
        fcntl.lockf(f, fcntl.LOCK_EX)
        rc = r.run("worklist", timeout=60, KIT_TEST_END_WAIT="1")
    ok(rc == 0 and "another run was still finishing" in r.logtext() and not dash.exists(), "run.sh: when the end-of-run lock can't be had, the shared parts are left to the next run, and it's said",
       (rc, dash.exists(), r.logtext()[-500:]))
    trial(r)
    src = (REPO / "platform/mac/morning/run.sh").read_text(encoding="utf-8")
    take = "\n".join(x for x in src.splitlines() if re.match(r'\s*(BP_LIMIT=\$\{|\[\[ "\$BP_LIMIT" ==)', x))
    got = [subprocess.run(["zsh", "-c", f"MODE={m}\nBRIEF_PREP_LIMIT={v}\n{take}\necho $BP_LIMIT"], capture_output=True, text=True).stdout.strip()
           for m, v in (("weekly", "lots"), ("morning", "lots"), ("weekly", "5"), ("weekly", "300"), ("weekly", ""))]
    ok(got == ["900", "220", "900", "300", "900"], "run.sh: a mistyped BRIEF_PREP_LIMIT is the run's own limit", got)


def run_ps1():
    if not shutil.which("pwsh"):
        print("skip run.ps1: no pwsh here")
        return
    r = runner("run.ps1")
    # Two runs ending together (1.9.13): with the end-of-run file held by another, the shared parts are left to the next run.
    dash, guard = r.kit / "dashboard.html", r.kit / ".install/logs/.run.end.guard"
    if dash.exists():
        dash.unlink()
    hold = "$f = [System.IO.File]::Open($env:HOLD, 'OpenOrCreate', 'ReadWrite', 'None'); 'held'; [Console]::Out.Flush(); [void][Console]::In.ReadLine(); $f.Dispose()"
    other = subprocess.Popen(["pwsh", "-NoProfile", "-Command", hold], env=dict(os.environ, HOLD=str(guard)), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    said = other.stdout.readline().strip()
    rc = r.run("worklist", timeout=120, KIT_TEST_END_WAIT="1")
    other.communicate("\n", timeout=60)
    ok(said == "held" and rc == 0 and "another run was still finishing" in r.logtext() and not dash.exists() and not list((r.kit / ".install/logs").glob(".run.lock/*")),
       "run.ps1: when the end-of-run file can't be had, the shared parts are left to the next run, and the run's own lock is let go", (said, rc, dash.exists(), r.logtext()[-500:]))
    said = r.logtext().count("another run was still finishing")
    for done in (r.kit / ".install/logs").glob("*worklist*done*"):          # or it says today's is done, and does nothing
        done.unlink()
    r.run("worklist", timeout=120, KIT_TEST_END_WAIT="1")
    ok(r.logtext().count("another run was still finishing") == said and dash.exists(), "run.ps1: and once it's free, the next run does them", (dash.exists(), r.logtext()[-500:]))
    if os.name != "nt":
        trial(r)
    src = (REPO / "platform/windows/morning/run.ps1").read_text(encoding="utf-8-sig")
    take = "\n".join(x for x in src.splitlines() if re.match(r"\s*(\$bpOwn = |\$bpSaid = |\$bpLimit = 0|if \(-not \[int\]::TryParse\(\$bpSaid)", x))
    r = subprocess.run(["pwsh", "-NoProfile", "-Command", "function Cfg($k, $d) { 'lots' }\nforeach ($Mode in 'weekly', 'morning') {\n" + take + "\n$bpLimit }"], capture_output=True, text=True)
    ok(r.stdout.split() == ["900", "220"], "run.ps1: a mistyped BRIEF_PREP_LIMIT is the run's own limit", (r.stdout, r.stderr[-300:]))


for p in (windows_kitmail, outlook_ticks, run_useful, tries_at_a_run, two_jobs_apart, textback, both_apps, run_sh, run_ps1):
    part(p)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
