#!/usr/bin/env python3
"""Kit 1.9.3: logs with a limit, errors that say so, one date, table, and file-saving way, one list of closed folders, runs that share
nothing going together, a run followed and stopped, a session undone, records that change shape both ways, the check after an
upgrade, cost by section, the kit command, and one way with options. Made-up data in throwaway Kits.

Run: python3 tests/test_sprint_193.py
"""
import datetime as dt
import gzip
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
BIN = SHARED / "bin"
WIN = os.name == "nt"
sys.path.insert(0, str(SHARED))
import kit_closed  # noqa: E402
import kit_day  # noqa: E402
import kit_formats  # noqa: E402
import kit_logs  # noqa: E402
import kit_mdtable  # noqa: E402
import kit_opts  # noqa: E402
import kit_pool  # noqa: E402
import kit_runs  # noqa: E402
import kit_save  # noqa: E402

n, fails = 0, []


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:1500].replace("\n", "\n     "))


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-193-")).resolve()
home = tmp / "home"
kit = home / "Claude/Agents/kit"
logs = kit / ".install/logs"
for d in (logs, kit / "briefs", kit / ".install/shared/morning", home / ".claude"):
    d.mkdir(parents=True)
shutil.copy(SHARED / "morning/run-shares", kit / ".install/shared/morning/run-shares")
(kit / ".install/shared/morning/config").write_text("")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "PARALLEL", "CLAUDE", "TERM_SESSION", "XPC_"))}
ENV.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(kit), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_OSV_URL="http://127.0.0.1:9")
os.environ["KIT_DIR"] = str(kit)


def run(tool, *args, **env):
    r = subprocess.run([sys.executable, str(BIN / tool), *args], capture_output=True, encoding="utf-8", errors="replace", env=dict(ENV, **env), stdin=subprocess.DEVNULL, timeout=120)
    return r.returncode, r.stdout + r.stderr


try:
    # ---- logs with a limit -----------------------------------------------------------------------------------------------
    big = logs / "noisy.err"
    writer = open(big, "a", encoding="utf-8")                                # a program that has it open, as launchd does
    writer.write("same old error\n" * 100000)
    writer.flush()
    (logs / "cost.jsonl").write_text("{}\n" * 900000)
    small = logs / "small.log"
    small.write_text("fine\n")
    if not WIN:
        os.chmod(big, 0o600)
    got = kit_logs.trim(logs, 1_000_000)
    check([g[0] for g in got] == ["noisy.err"] and big.stat().st_size == 0, "a log past the limit starts again; data files and small logs don't", got)
    check(gzip.open(logs / "noisy.err.1.gz", "rt").read().count("\n") == 100000 and small.read_text() == "fine\n", "its words are in the compressed copy")
    check(WIN or (logs / "noisy.err.1.gz").stat().st_mode & 0o777 == 0o600, "only you can read the copy, as with the log")
    writer.write("after\n")
    writer.flush()
    check(big.read_text() == "after\n", "the program that has it open goes on writing to it", big.read_text()[:50])
    for _ in range(3):
        writer.write("x" * 1_100_000)
        writer.flush()
        kit_logs.trim(logs, 1_000_000)
    writer.close()
    check(sorted(p.name for p in logs.glob("noisy.err*")) == ["noisy.err", "noisy.err.1.gz", "noisy.err.2.gz"], "two older copies are kept", sorted(logs.iterdir()))
    check(kit_logs.limit_of("off") == 0 and kit_logs.limit_of("") == 20_000_000 and kit_logs.trim(logs, 0) == [], "no limit when it's off")
    day = dt.date(2027, 3, 1)
    kit_logs.growth(kit, logs, day)
    big.write_text("y" * 25_000_000)
    fast = kit_logs.growth(kit, logs, day + dt.timedelta(days=1))
    check([f[0] for f in fast] == ["noisy.err"] and 24_000_000 < fast[0][2] < 26_000_000, "a log growing fast is named, with how fast", fast)
    big.unlink()
    shown = []
    f = kit_logs.Folder(shown.append)
    for i in range(2000):
        f(f"2026-12-23 16:15:{i % 60:02d} 401 Unauthorized for https://example.com/a?ids={i:08x}\n")
    f("something else\n")
    f.end()
    check(shown[0].endswith("ids=00000000\n") and len(shown) == 6 and "1,000 times so far" in shown[3] and "something else\n" in shown and "2,000 times in all" in shown[5], "2,000 of one line become its first and a count", shown)
    rc, o = run("kit-logs", "quiet", "--", sys.executable, "-c", "import sys\nfor i in range(50): print('tick', i)\nprint('bad', file=sys.stderr)\nsys.exit(3)")
    check(rc == 3 and o.count("tick") == 3 and "50 times in all" in o and "bad" in o, "kit-logs quiet folds a program's repeats and keeps its exit code", o)

    # ---- errors that say something ---------------------------------------------------------------------------------------
    def careless():
        try:
            {}["a private word"]
        except Exception:  # noqa: BLE001
            kit_logs.note()
    careless()
    careless()
    rows = kit_logs.noted(kit)
    check(len(rows) == 1 and rows[0]["kind"] == "KeyError" and "careless" in rows[0]["where"] and rows[0]["n"] == 1, "an error a command went on from is noted once a run, with where", rows)
    check("private word" not in (logs / "quiet.jsonl").read_text(), "and never what it said")
    rc, o = run("kit-logs", "errors")
    check(rc == 0 and "KeyError" in o, "kit-logs errors lists it", o)

    # ---- one way to read a date, a table, a list of folders, and to save a file --------------------------------------------
    t = dt.date(2026, 12, 24)                                                # a Thursday
    for text, want, past in (("Friday", "2026-12-25", False), ("fri", "2026-12-18", True), ("next friday", "2027-01-01", False), ("last friday", "2026-12-18", False),
                             ("today", "2026-12-24", False), ("thursday", "2026-12-24", False), ("in 2 weeks", "2027-01-07", False), ("3 days ago", "2026-12-21", False),
                             ("1/14", "2027-01-14", False), ("1/14", "2026-01-14", True), ("14-Jan-2027", "2027-01-14", False), ("Jan 14, 2027", "2027-01-14", False),
                             ("January 14th", "2027-01-14", False), ("Mon 19-Oct-2026", "2026-10-19", False), ("29-Feb", "2028-02-29", False), ("29-Feb", "2024-02-29", True), ("next week", "2026-12-28", False)):
        got = kit_day.read(text, t, past)
        check(str(got) == want, f"{text!r}{' looking back' if past else ''} is {want}", got)
    check(all(kit_day.read(x, t) is None for x in ("", "feb 30", "march", "13/40", "soon", "a 14-Jan-2027 thing")), "what isn't a date is None")
    check(kit_day.read("thursday", t, today_counts=False) == dt.date(2026, 12, 31) and kit_day.read("1-Dec", t, back=60) == dt.date(2026, 12, 1), "today's own weekday, and a date a little gone")
    check(kit_day.within("due 2027-01-14, or 3-Feb-2027") == dt.date(2027, 1, 14) and kit_day.whole("1/14") is None, "a date inside a text, and one that must have its year")
    same = {tool: run(tool, *args)[1] for tool, args in (("kit-lent", ("out", "Drill", "--to", "Sam", "--back", "soonish")), ("kit-handoffs", ("add", "X", "--work", "--to", "Sam", "--by", "soonish", "--done", "it works")))}
    check(all("not a date: 'soonish' (like 14-Jan-2027" in o for o in same.values()), "one message for a date that isn't one", same)
    tb = kit_mdtable.tables("## A\n| **Name** | B\\|C |\n|---|:-:|\n| x \\| y | 2 |\n| z |\n\n```\n| not | one |\n|--|--|\n```\n")
    check(len(tb) == 1 and tb[0].heading == "A" and tb[0].dicts() == [{"name": "x | y", "b|c": "2"}, {"name": "z", "b|c": ""}] and tb[0].lines == [4, 5], "a table, its escaped bars, a short row, and none in a code block", [x.rows for x in tb])
    check(kit_mdtable.cells(kit_mdtable.row(["a|b", "c\nd"])) == ["a|b", "c d"] and kit_mdtable.cells("| a \\| b |", raw=True) == ["a \\| b"], "a row written and read back")
    check(set(kit_closed.MODELS_MAY) < set(kit_closed.FOLDERS) and "care" in kit_closed.TO_MODELS and "letters" not in kit_closed.TO_MODELS and "letters/signature" in kit_closed.TO_MODELS, "one list of closed folders, with its exceptions")
    for name in ("shared/bin/kit-textback", "shared/bin/kit-library", "shared/kit_permissions.py", "shared/kit_audience.py"):
        check("= kit_closed." in (REPO / name).read_text(encoding="utf-8"), f"{name} uses it")
    p = tmp / "s/a.txt"
    kit_save.text(p, "one\n", 0o600)
    kit_save.text(p, "two\n")
    check(p.read_bytes() == b"two\n" and (WIN or p.stat().st_mode & 0o777 == 0o600) and [x.name for x in p.parent.iterdir()] == ["a.txt"], "a file saved whole keeps who can read it, and leaves nothing behind")
    if not WIN:
        (tmp / "link").symlink_to(p)
        kit_save.text(tmp / "link", "three\n")
        check((tmp / "link").is_symlink() and p.read_text() == "three\n", "through a link, the file it names")
    try:
        kit_save.text(p, "\ud800")
    except UnicodeEncodeError:
        pass
    check(p.read_text() == ("two\n" if WIN else "three\n") and len(list(p.parent.iterdir())) == 1, "a save that fails changes nothing")

    # ---- the longest first, and where a run's time went -------------------------------------------------------------------
    order, lock = [], threading.Lock()

    def job(name):
        def go(_left):
            with lock:
                order.append(name)
            time.sleep(.02)
        return go
    done = kit_pool.run([kit_pool.Task(x, job(x), g, s) for x, g, s in (("a", "", 1), ("b", "", 5), ("c1", "c", 3), ("c2", "c", 4), ("d", "", 2))], 1)
    check(order == ["c1", "b", "c2", "d", "a"] and [d.name for d in done] == ["a", "b", "c1", "c2", "d"], "the longest starts first, one group's in turn, and the answers keep their order", order)
    (logs / "sections.jsonl").write_text("".join(json.dumps({"section": "x", "run_ms": m}) + "\n" for m in (1000, 9000, 2000)))
    check(kit_pool.usual(kit) == {"x": 2.0}, "a section's usual time is the middle one", kit_pool.usual(kit))
    check("75 min of it asleep" in kit_pool.spent_said({"wall": 5159, "asleep": 4500, "working": 600}) and kit_pool.spent_said({"wall": 400, "asleep": 0, "working": 390}) == "", "why a run took long, and nothing when it didn't")

    # ---- runs that share nothing -----------------------------------------------------------------------------------------
    check(kit_runs.shares(kit, "journal") == {"journal"} and kit_runs.shares(kit, "mine") == {"all"}, "what a run writes; one that isn't listed shares everything")
    (kit / ".install/run-shares").write_text("mine: essays\n")

    def lock_for(name, mode, shares, pid):
        d = logs / name
        d.mkdir()
        for f, v in (("mode", mode), ("shares", shares), ("pid", str(pid)), ("started", str(int(time.time()) - 60))):
            (d / f).write_text(v + "\n")
        return d
    (tmp / "standin").mkdir(exist_ok=True)
    (tmp / "standin/run.sh").write_text("import time\ntime.sleep(120)\n")          # a run is known by its program since 1.9.7, so one stands in
    standin = subprocess.Popen([sys.executable, str(tmp / "standin/run.sh")])
    time.sleep(.3)
    lock_for(".run.lock", "morning", "brief calendar", standin.pid)
    check(kit_runs.in_the_way(kit, "mine") is None and kit_runs.in_the_way(kit, "journal") is None and kit_runs.in_the_way(kit, "open").mode == "morning"
          and kit_runs.in_the_way(kit, "morning") is not None and kit_runs.in_the_way(kit, "unlisted") is not None, "a run waits only for one it shares something with")
    lock_for(".run.lock.gone", "gone", "x", 999999)
    rc, o = run("kit-tasks")
    check("Going: the morning run" in o and "gone run's lock was left behind" in o, "kit-tasks shows each run going", o)
    for d in (".run.lock", ".run.lock.gone"):
        shutil.rmtree(logs / d)
    standin.kill()
    standin.wait()
    # ---- follow and stop
    if not WIN:
        child = tmp / "child.txt"
        (tmp / "grand.py").write_text(f"import time, pathlib\ntime.sleep(4)\npathlib.Path({str(child)!r}).write_text('x')\n")
        (tmp / "run.sh").write_text(f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, {str(tmp / 'grand.py')!r}])\ntime.sleep(60)\n")
        r = subprocess.Popen([sys.executable, str(tmp / "run.sh")])
        lock_for(".run.lock.weekly", "weekly", "brief", r.pid)
        today = dt.date.today().isoformat()
        (logs / "steps").mkdir(exist_ok=True)
        (logs / f"steps/{today}-weekly.jsonl").write_text(json.dumps({"ts": f"{dt.datetime.now():%Y-%m-%dT%H:%M:%S}", "mode": "weekly", "step": "health", "status": "ok", "detail": ""}) + "\n")
        half = kit / f"briefs/.x.md.{r.pid}.77.tmp"
        half.write_text("half")
        time.sleep(.5)
        rc, o = run("kit-tasks", "follow", "weekly", "--for", "0")
        check("  health: ok" in o and "Still going" in o, "follow: a run's steps", o)
        rc, o = run("kit-tasks", "stop")
        check(r.poll() is None and "Nothing was stopped" in o, "stop only says so without --yes", o)
        threading.Thread(target=r.wait, daemon=True).start()
        rc, o = run("kit-tasks", "stop", "weekly", "--yes")
        time.sleep(4.2)
        check(rc == 0 and not kit_runs.alive(r.pid) and not child.exists() and not (logs / ".run.lock.weekly").exists() and not half.exists(), "stop ends the run and what it started, and lets its lock go", o)
        check("stopped by you" in (logs / f"{today}.log").read_text(), "and the log says who")
        check("No run is going" in run("kit-tasks", "stop", "--yes")[1], "with nothing going, nothing is stopped")

    # ---- a whole session undone -------------------------------------------------------------------------------------------
    A, B = {"CLAUDE_CODE_SESSION_ID": "a"}, {"CLAUDE_CODE_SESSION_ID": "b"}
    run("kit-lent", "out", "Drill", "--to", "Sam", **A)
    time.sleep(.01)
    run("kit-lent", "out", "Ladder", "--to", "Ann", **A)
    run("kit-dates", "add", "Fair", "2027-05-02", **A)
    lent = (kit / "lent.json").read_text()
    rc, o = run("kit-undo", "session")
    check("lent.json: new" in o and "kit-undo session 1 --yes" in o and (kit / "lent.json").read_text() == lent, "a session's changes, one line a file, and nothing done yet", o)
    run("kit-memo", "help", **B)
    run("kit-expiry", "add", "Passport", "2028-01-01", **B)
    rc, o = run("kit-undo", "session", "2", "--yes")
    check(rc == 0 and not (kit / "lent.json").exists() and (kit / "expiry.json").exists(), "the session before is put back in one step, and the later one's stay", o)
    run("kit-expiry", "add", "Badge", "2028-02-01", KIT_SCHEDULED="1", KIT_RUN_ID="morning-20270101-060000")
    rc, o = run("kit-undo", "session", "--run", "morning")
    check("expiry.json" in o, "a scheduled run's changes, by the run", o)

    # ---- records that change shape both ways ------------------------------------------------------------------------------
    (kit / "things.json").write_text(json.dumps({"things": ["a", "b"]}))
    (kit / "other.json").write_text(json.dumps({"things": ["c"]}))
    plug = kit / ".install/formats.d"
    plug.mkdir()
    (plug / "t.py").write_text('''import json, kit_formats as kf
def up(t):
    return json.dumps({"things": [{"name": x} for x in json.loads(t)["things"]]})
def down(t):
    d = json.loads(t)["things"]
    [kf.lost("notes") for x in d if x.get("note")]
    return json.dumps({"things": [x["name"] for x in d]})
def bad(t):
    if '"c"' in t: raise ValueError("no")
    return t.replace("a", "z")
STEPS = [kf.Step(1000, "1.9.3", "things get names", ["things.json"], up, down)]
''')
    rc, o = run("kit-formats", "up")
    check("Nothing was changed" in o and json.loads((kit / "things.json").read_text())["things"] == ["a", "b"], "a step is shown first", o)
    rc, o = run("kit-formats", "up", "--yes")
    check(rc == 0 and json.loads((kit / "things.json").read_text())["things"][0] == {"name": "a"} and list((kit / ".install/backups/formats").glob("*/things.json")), "then done, with a copy kept", o)
    check("in the shape" in run("kit-formats", "up", "--yes")[1], "and done once")
    (kit / "things.json").write_text(json.dumps({"things": [{"name": "a", "note": "n"}]}))
    rc, o = run("kit-formats", "down", "0", "--yes")
    check(json.loads((kit / "things.json").read_text())["things"] == ["a"] and "couldn't be carried back: notes" in o, "backward, saying what's lost", o)
    s = (plug / "t.py").read_text()
    (plug / "t.py").write_text(s.replace('["things.json"], up', '["things.json", "other.json"], bad'))
    rc, o = run("kit-formats", "up", "--yes")
    check(rc == 1 and json.loads((kit / "things.json").read_text())["things"] == ["a"] and not kit_formats.done(kit), "a step that fails on one file changes none", o)
    shutil.rmtree(plug)

    # ---- after an upgrade ------------------------------------------------------------------------------------------------
    V = {"system": "27.1", "python": "3.15.1", "claude": "3.0.0"}
    rc, o = run("kit-upgrades", "brief", KIT_VERSIONS=json.dumps(V))
    check(rc == 0 and o.strip() == "", "the first look only remembers", o)
    rc, o = run("kit-upgrades", "brief", KIT_VERSIONS=json.dumps(dict(V, system="27.2", claude="")))
    check("went from 27.1 to 27.2" in o and "Kit checked itself" in o and "Claude Code" not in o.split("\n")[1], "a new version is checked and said once; one that can't be read isn't a change", o)
    check(run("kit-upgrades", "brief", KIT_VERSIONS=json.dumps(dict(V, system="27.2")))[1].strip() == "", "and only once")
    if not WIN:
        rc, o = run("kit-upgrades", "python", "use", sys.executable)
        check(rc == 0 and (kit / ".install/python/python3").exists() and "which you chose" in run("kit-upgrades", "python")[1], "a named Python", o)
        check(run("kit-upgrades", "python", "use", "/no/such/python")[0] == 1 and run("kit-upgrades", "python", "use", "first")[0] == 0, "one that isn't there, and back to the first")
        for f in ("run.sh", "preflight.sh"):
            check(".install/python:" in (REPO / "platform/mac/morning" / f).read_text(), f"{f} uses it")

    class Osv(http.server.BaseHTTPRequestHandler):
        asked = None

        def do_POST(self):
            Osv.asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            body = json.dumps({"results": [{"vulns": [{"id": "PYSEC-0"}]} if q["package"]["name"] == "PyYAML" else {} for q in Osv.asked["queries"]]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Osv)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    rc, o = run("kit-upgrades", "packages", "--online", "--brief", KIT_OSV_URL=f"http://127.0.0.1:{srv.server_port}/", no_proxy="127.0.0.1")
    check("PyYAML" in o and "PYSEC-0" in o and "docx" not in o and {k for q in Osv.asked["queries"] for k in q} == {"package", "version"}, "a package with a known problem, from names and versions only", o)
    srv.shutdown()
    check(run("kit-upgrades", "packages", "--online", "--brief")[1].strip() == "", "and nothing in the brief when nobody answers")

    # ---- documents that never arrived -------------------------------------------------------------------------------------
    job_dir = kit / ".install/library/outbox/20270101-000000-abc"
    job_dir.mkdir(parents=True)
    (job_dir / "manifest.json").write_text(json.dumps({"created": time.time() - 3 * 86400, "dir": "X", "files": [{"file": "a.docx", "as": "Plan.docx"}]}))
    rc, o = run("kit-library", "outbox", "--brief")
    check("1 finished document waiting" in o and "3 days" in o and "Plan.docx" in o, "a delivery stuck for days is in the brief", o)

    # ---- about what each section costs ------------------------------------------------------------------------------------
    import kit_sectioncost as sc
    (kit / "briefs/2027-01-05.md").write_text("# Brief\n\n## Weather\n\n" + "word " * 100 + "\n\n## Markets: open\n\n" + "word " * 300 + "\n")
    (kit / "briefs/extra-markets.txt").write_text("## Markets\n" + "given " * 2000)
    sc.keep(kit, "morning", kit / "briefs/2027-01-05.md", "2027-01-05")
    rows, tot = sc.table(kit, [{"date": "2027-01-05", "mode": "morning", "cost_usd": 2.0, "models": {"m": {"input_tokens": 20000, "output_tokens": 5000, "cache_read_tokens": 0, "cache_write_tokens": 0}}}])
    check(rows[0]["section"] == "Markets" and rows[0]["usd"] > rows[1]["usd"] > 0 and rows[0]["file"] == "markets" and abs(sum(r["usd"] for r in rows) + tot["whole"] - 2.0) < 1e-6, "the parts add up to the run's cost", (rows, tot))
    check("word word" not in (kit / sc.LOG).read_text(), "only counts and titles are kept")

    # ---- one word, and one way with options -------------------------------------------------------------------------------
    rc, o = run("kit", "dates", "list")
    check(rc == run("kit-dates", "list")[0] and o == run("kit-dates", "list")[1], "kit dates is kit-dates", o)
    check("golive" in run("kit")[1] and "Did you mean dates" in run("kit", "daets")[1] and run("kit", "daets")[0] == 2 and "golive" in run("kit", "find", "runbook")[1], "the list, a slip, and find")
    j = json.loads(run("kit", "--json", "tasks")[1])
    check(j["command"] == "kit-tasks" and j["exit"] == 0 and j["lines"], "any command's answer as JSON", j)
    check({"ready", "clock"} <= set(run("kit", "--complete", "golive ")[1].split()) and "dates" in run("kit", "--complete", "")[1].split() and "compdef" in run("kit", "completion", "zsh")[1], "Tab's words")
    rc, o = run("kit-pause", "--jsut-looking")
    check(rc == 2 and "no option --jsut-looking" in o and not (kit / ".install/PAUSED").exists(), "a mistyped option stops a command before it does anything", o)
    check(run("kit-wins", "help")[1] == run("kit-wins", "--help")[1], "NAME help is NAME --help")
    check("--yes" in kit_opts.known(str(BIN / "kit-lent")) | kit_opts.known(str(BIN / "kit-tasks")), "a command's options, its modules' too")
    for tool in ("kit-cost", "kit-alerts", "kit-permissions"):
        code = (BIN / tool).read_text(encoding="utf-8")
        main_ = code[code.rindex('if __name__ == "__main__":'):]
        check("sys.path.insert" in main_ or "\nsys.path.insert" in code, f"{tool} finds the shared code, so its changes can be undone")

    # ---- the checks themselves --------------------------------------------------------------------------------------------
    if (REPO / ".github/scripts/checks.py").exists():
        wf = (REPO / ".github/workflows/checks.yml").read_text(encoding="utf-8")
        check("@v" not in wf and wf.count("uses: ") >= 6 and '"3.8"' in wf and '"3.15"' in wf and "--as-scheduled" in wf and "ruff" in wf and "speed.py" in wf, "GitHub's steps are pinned, on the oldest and newest Python")
        r = subprocess.run([sys.executable, str(REPO / ".github/scripts/run_tests.py"), "--as-scheduled", "--only", "test_owner_name"], capture_output=True, text=True, env=ENV, cwd=str(REPO))
        check(r.returncode == 0, "a test in a scheduled job's surroundings", r.stdout + r.stderr)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print(f"1.9.3 tests: {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
