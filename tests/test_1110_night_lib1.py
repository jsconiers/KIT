#!/usr/bin/env python3
"""Kit 1.10.0, the night review's findings in the shared modules: a damaged file or an odd line that stopped a page or was read as empty, a
match on part of a word, two programs saving one list, and failures nobody was told of. Made-up records; no network, mail, or calendar.

Run: python3 tests/test_1110_night_lib1.py"""
import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import subprocess
import sys
import threading
import types
import wave

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402

HOME = tmp / "home"
KIT = HOME / "Claude/Agents/kit"
LIB = HOME / "library"
for d in (".install/shared/morning", ".install/cache", ".install/logs", "briefs", "memory/context", "agents"):
    (KIT / d).mkdir(parents=True)
os.environ.update(HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(KIT), KIT_TODAY="2026-12-15")
for k in ("XPC_SERVICE_NAME", "KIT_AUDIO_DECODER", "KIT_SCHEDULED"):
    os.environ.pop(k, None)
sys.path.insert(0, str(SHARED / "morning"))
put(KIT / "memory/context/library.md", f"- **Library root:** `{LIB}`\n")
put(KIT / "QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **Call the bank** (due 15-Dec-2026)\n\n## Kit\n")


def said(fn, *a, **k):
    """(what it returned or raised, what it printed, what it printed as an error)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            r = fn(*a, **k)
        except (Exception, SystemExit) as e:  # noqa: BLE001 - the test looks at what it was
            r = e
    return r, out.getvalue(), err.getvalue()


# ---- mail listings: one impossible date
import kit_daily as kd  # noqa: E402
page = f"* 1  31-Feb 09:12  {'Ann Ames':<28}  First\n  2  14-Dec 10:00  {'Bo Birch':<28}  Second\n"
r, _o, _e = said(kd.parse_listing, page, dt.date(2026, 12, 15))
check(isinstance(r, list) and [m["when"] for m in r] == [None, dt.datetime(2026, 12, 14, 10)], "a listing with an impossible day keeps every message", r)
r, _o, _e = said(kd.parse_messages, "From: Ann\nDate: 31-Feb-2027 09:00\nSubject: Hi\n" + "-" * 30 + "\nbody\n")
check(isinstance(r, list) and len(r) == 1 and r[0]["when"] is None and r[0]["subject"] == "Hi", "a message with an impossible Date is kept without a time", r)

# ---- your own questions, in a file that can't be read
import kit_disagree  # noqa: E402
own = KIT / kit_disagree.OWN_FILE
own.parent.mkdir(parents=True, exist_ok=True)
check(kit_disagree.load_own(KIT) == ([], []), "no file of your own questions is no questions")
own.write_bytes(b"- Backup window: backup, window: hours \xff\xfe\n")
r, _o, _e = said(kit_disagree.load_own, KIT)
check(isinstance(r, tuple) and r[0] == [] and len(r[1]) == 1 and "whole file" in r[1][0], "one that can't be read is said, not taken as empty", r)
own.unlink()

# ---- the dashboard
import dashboard  # noqa: E402
dashboard.KIT, dashboard.kcal = KIT, types.SimpleNamespace(run_calendar=lambda *a, **k: ("events", [
    {"title": "Odd one", "start": "sometime", "end": ""}, {"title": "Stand-up", "start": "2026-12-15T09:00:00", "end": "2026-12-15T09:15:00"}]))
r, _o, _e = said(dashboard.schedule)
check(isinstance(r, str) and "Odd one" in r and "Stand-up" in r and "09:15" in r.replace("9:15", "09:15"), "one event with an odd time doesn't take the others off the page", r)
put(KIT / "agents/good.md", "---\ndescription: >\n  Does good. More.\n---\n")
(KIT / "agents/odd.md").write_bytes(b"---\ndescription: >\n  Caf\xe9 desk. More.\n---\n")
r, _o, _e = said(dashboard.staff)
check(isinstance(r, str) and "Does good" in r and "odd" in r, "a staff file that isn't UTF-8 doesn't stop the page", r)
sp = {"name": "S1", "start": dashboard.TODAY, "end": dashboard.TODAY + dt.timedelta(days=5), "carry": []}
real = dashboard.kit_queue.sprint, dashboard.kit_queue.sprint_points
dashboard.kit_queue.sprint, dashboard.kit_queue.sprint_points = (lambda lines: sp), (lambda s: (10, 4))
hist = KIT / ".install/cache/sprint-history.json"
name = next(n for n in dir(dashboard) if n.startswith("sprint") and callable(getattr(dashboard, n)))
for bad in ('{"S0|2026-11-01": {"2026-11-02": 9}', "[1]"):
    hist.write_text(bad, encoding="utf-8")
    said(getattr(dashboard, name))
    check(hist.read_text(encoding="utf-8") == bad, "a damaged sprint history isn't started over", hist.read_text(encoding="utf-8"))
hist.unlink()
said(getattr(dashboard, name))
check(hist.is_file() and "S1" in hist.read_text(encoding="utf-8"), "a history that isn't there yet is begun")
dashboard.kit_queue.sprint, dashboard.kit_queue.sprint_points = real
os.environ["KIT_SCHEDULED"] = "1"
was = dashboard.subprocess
dashboard.subprocess = types.SimpleNamespace(run=lambda *a, **k: subprocess.CompletedProcess(a, 3, b"", b"no template\n"), DEVNULL=-3, SubprocessError=subprocess.SubprocessError)
_r, _o, e = said(dashboard.home_page)
check("home page wasn't rebuilt (no template)" in e, "a home page that wasn't made is said in the log", e)
dashboard.subprocess = was
os.environ.pop("KIT_SCHEDULED")

# ---- the home page's settings
import kit_home  # noqa: E402
(KIT / ".install/shared/morning/config").write_bytes(b'OWNER_NAME="Pat"\n# caf\xe9\n')
r, _o, _e = said(kit_home.todos, KIT, dt.date(2026, 12, 15))
check(isinstance(r, tuple) and any("Call the bank" in str(x) for x in r[1]), "a settings file with an odd byte doesn't stop the home page", r)
put(KIT / ".install/shared/morning/config", "")

# ---- names that are part of another word
import kit_archmore  # noqa: E402
LIB.mkdir(parents=True)
put(LIB / "radar/suppliers.json", {"Acme": "WidgetOne; WidgetTwo"})
r, _o, e = said(kit_archmore._suppliers, "")
check("widgettwo" in r.get("Acme", []) and "w" not in r["Acme"] and not e, "a supplier's products written as one line are read as products", r.get("Acme"))
put(LIB / "radar/suppliers.json", '{"Acme": ["WidgetOne"],}')
r, _o, e = said(kit_archmore._suppliers, "")
box = {"comps": {str(n): {"id": str(n), "name": w} for n, w in enumerate(("ADNS gateway (test)", "DNS resolver (test)"))}, "page": "Production", "file": "x.drawio"}
import kit_archsys  # noqa: E402
real, kit_archsys.pages = kit_archsys.pages, lambda f: [box]
said(kit_archmore.cmd_env, ["clear", "DNS"])
_r, o, e2 = said(kit_archmore.cmd_env, ["x.drawio"])
kit_archsys.pages = real
check("ADNS gateway" in o and "DNS resolver" not in o, "a cleared service doesn't pass over a box that only has its letters", o + e2)
check("suppliers.json" in e and "can't be read" in e, "a suppliers list that can't be read is said", e)

sheet = put(tmp / "duties.csv", "service owner,backup owner,service,duty,owner\nOps,Net,Payroll,Patching,Core\n")
r, o, e = said(kit_archsys.cmd_duties, ["from", str(sheet)])
kept = [json.loads(p.read_text(encoding="utf-8"))["rows"] for p in LIB.rglob("duties.json")]
check(r == 0 and kept and kept[0][0]["service"] == "Payroll" and kept[0][0]["owner"] == "Core" and "Net" in kept[0][0].values(), "a column that is the word is taken before one that holds it", (r, kept, e))

import kit_conform  # noqa: E402
way = next(m for m in kit_conform.METRICS if m[3] == "differs")[0]
r = kit_conform.compare_targets({way: [(90.0, "90", "ref")]}, {way: [(90.0, "90", "one"), (30.0, "30", "two")]})
check(r[0]["status"] == "different" and r[0]["gds"] == "30", "a second figure that differs isn't hidden by a first that matches", r)

import kit_housemore as hm  # noqa: E402
jobs = {"turns": {"Trash": {"people": ["Sam", "Samantha", "Lee"], "last": "", "on": ""}}}
hh = types.SimpleNamespace(load=lambda *a: jobs, save=lambda d: None)
r, _o, _e = said(hm.cmd_turn, hh, ["did", "Trash", "Sa"])
check(isinstance(r, hm.desk.Fail) and not jobs["turns"]["Trash"]["last"], "a name that fits two people isn't given to the first", r)
said(hm.cmd_turn, hh, ["did", "Trash", "sam"])
check(jobs["turns"]["Trash"]["last"] == "Sam", "the whole name is that person", jobs)

# ---- a time zone whose rules have ended
import kit_ics  # noqa: E402
z = kit_ics.RuleZone("Old", [
    {"_kind": "DAYLIGHT", "DTSTART": "20000326T010000", "RRULE": "FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU;UNTIL=20100401T000000Z", "TZOFFSETFROM": "+0200", "TZOFFSETTO": "+0400"},
    {"_kind": "STANDARD", "DTSTART": "20001029T010000", "RRULE": "FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU;UNTIL=20101101T000000Z", "TZOFFSETFROM": "+0400", "TZOFFSETTO": "+0300"}])
check(z.utcoffset(dt.datetime(2026, 7, 1, 9)) == dt.timedelta(hours=3), "a zone stays where its last change left it", z.utcoffset(dt.datetime(2026, 7, 1, 9)))

# ---- approval codes
import kit_inbox  # noqa: E402
now = dt.datetime(2026, 12, 15, 8)
old = kit_inbox.issue_code("worklist", KIT, dt.date(2026, 12, 14))
new = kit_inbox.issue_code("worklist", KIT, dt.date(2026, 12, 15))
r = kit_inbox.handle_approval(f"approve {old} 1", KIT, now)
check(not r[0] and "expired" in r[1], "yesterday's code is expired, not unknown", r)
slow = kit_inbox._load_codes


def dawdle(kit=None):
    got = slow(kit)
    threading.Event().wait(0.2)
    return got


kit_inbox._load_codes, got = dawdle, []
ts = [threading.Thread(target=lambda: got.append(kit_inbox.handle_approval(f"approve {new} 1", KIT, now))) for _ in range(2)]
[t.start() for t in ts]
[t.join() for t in ts]
kit_inbox._load_codes = slow
check(sorted(g[0] for g in got) == [False, True], "one code brought twice at once is accepted once", got)

# ---- jobs waiting for power
import kit_power  # noqa: E402
kit_power.saver, kit_power.on_battery = (lambda kit: True), (lambda: True)
first = kit_power.waiting


def dawdle2(kit):
    d = first(kit)
    threading.Event().wait(0.2)
    return d


kit_power.waiting = dawdle2
ts = [threading.Thread(target=kit_power.wait, args=(KIT, n, ["x"])) for n in ("backup", "sync")]
[t.start() for t in ts]
[t.join() for t in ts]
kit_power.waiting = first
check(set(first(KIT)) == {"backup", "sync"}, "two jobs that stand down together are both on the list", first(KIT))
kit_power.done(KIT, "backup")
check(set(first(KIT)) == {"sync"}, "and one that ran comes off it", first(KIT))

# ---- the settings file, when a change to it stops halfway
import kit_prune  # noqa: E402
st = put(HOME / ".claude/settings.json", {"permissions": {"allow": ["Bash(a)", "Bash(b)"]}})
swap = kit_prune.os.replace


def refuse(a, b, *k, **kw):
    if pathlib.Path(b).name == "settings.json":
        raise OSError("disk full")
    return swap(a, b, *k, **kw)


kit_prune.os.replace = refuse
r, _o, _e = said(kit_prune.take_out, st, KIT / "man.json", ["Bash(a)"], tmp / "bak/settings.json")
kit_prune.os.replace = swap
check(isinstance(r, OSError) and [p.name for p in st.parent.iterdir()] == ["settings.json"], "a change that stops halfway leaves no copy of the settings behind", (r, list(st.parent.iterdir())))

# ---- a budget
import kit_costs  # noqa: E402
real = kit_costs.setting
kit_costs.setting = lambda key, default="", kit=None: "50$"
check(said(kit_costs.number, "COST_BUDGET_MONTHLY", 0.0)[0] == 50.0, "a budget of 50$ is 50")
kit_costs.setting = lambda key, default="", kit=None: "fifty"
r, _o, e = said(kit_costs.number, "COST_BUDGET_MONTHLY", 0.0)
check(r == 0.0 and "COST_BUDGET_MONTHLY" in e, "a budget that isn't a number is said", (r, e))
kit_costs.setting = real

# ---- hooks with nothing to say
import kit_retire  # noqa: E402
rows = [{"hook": h, "at": f"2026-{m:02d}-{d:02d}T07:00:00", "status": s} for h, s in (("10-broken", "failed"), ("20-quiet", "empty")) for m in (9, 11) for d in range(1, 26)]
put(KIT / ".install/logs/hooks.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
for h in ("10-broken", "20-quiet"):
    os.chmod(put(KIT / ".install/brief.d" / h, "#!/bin/sh\n"), 0o755)
r = [x[0] for x in kit_retire.hooks(KIT, HOME, 60, dt.date(2026, 12, 15))]
check("20-quiet" in r and "10-broken" not in r, "a hook that only fails isn't one with nothing to say", r)

# ---- back on a day that's gone
import kit_saiddates  # noqa: E402
check(kit_saiddates.back_day("I'm away. I'll be back on 14 December.", dt.date(2026, 12, 20)) == dt.date(2026, 12, 14), "back on the 14th, read on the 20th, isn't next year",
      kit_saiddates.back_day("I'm away. I'll be back on 14 December.", dt.date(2026, 12, 20)))

# ---- the evening for a quiet role
home, kit = new_kit()
put(kit / "memory/context/roles.md", "- study: 6 a week: class, reading\n")
put(kit / "evenings.json", '{"rows": [{"day": "2026-12-16"')
cal = put(home / "cal.json", [])
rc, out, err = run(home, "kit-meetload", "roles", "--quiet", "--json", str(cal), today="2026-12-15")
check("Not checked" in out and "evenings.json" in out, "evenings that can't be read are said beside the one it offers", out + err)
rc, out, err = run(home, "kit-meetload", "worth", "2", "yes", "--on", "2026-12-14", today="2026-12-15")
check(rc and "--on" in out + err, "a number off the list with --on is refused", out + err)

# ---- small ones
import kit_sectioncost  # noqa: E402
(KIT / kit_sectioncost.LOG).parent.mkdir(parents=True, exist_ok=True)
good = json.dumps({"date": "2026-12-14", "mode": "morning", "run": "r1", "wrote": {}, "given": {}}).encode()
(KIT / kit_sectioncost.LOG).write_bytes(b'{"date": "2026-12-13", "x\xff\n' + good + b"\n")
check(("2026-12-14", "morning") in kit_sectioncost.rows(KIT), "one damaged line doesn't hide the days after it")
brief = put(KIT / "briefs/2026-12-15.md", "## Today\n\nwords here\n")
r, _o, _e = said(kit_sectioncost.keep, KIT, "morning", brief, "2026-12-15")
check(r is None and ("2026-12-15", "morning") in kit_sectioncost.rows(KIT), "nor stop today's being kept", r)

import kit_steps  # noqa: E402
f = put(tmp / "steps.txt", "skipped\tCalendar\tno answer\nbroken\tMail\tnot a status\n")
r, _o, e = said(kit_steps.import_file, KIT, "2026-12-15", "morning", f)
check(r == 1 and "broken" in e and "1 line" in e, "a step line Kit can't record is said before its file goes", (r, e))

import kit_template  # noqa: E402
r, _o, e = said(kit_template.render, "Cost $$total for $name", {"name": "x"})
check(r == "Cost $total for x" and "unknown" not in e, "a plain dollar sign isn't an unknown placeholder", e)

import kit_traderule as tr  # noqa: E402
twin = {"close": 600, "open": 590, "pnl": -10.0, "qty": 1, "side": "call", "setup": ""}
r = tr.judge({"kind": "losses", "n": 2, "row": False}, {"date": dt.date(2026, 12, 14), "trades": [dict(twin), dict(twin), dict(twin, open=605, close=610)]})
check([x["verdict"] for x in r] == ["kept", "kept", "stopped"], "two trades alike in everything are two trades", [x["verdict"] for x in r])

import kit_extras  # noqa: E402
plug = HOME / "plug"
put(plug / "commands/fine.md", "x")
try:
    os.symlink(str(plug / "nowhere"), str(plug / "commands/gone.md"))
    linked = True
except OSError:                                           # Windows, without the right to make a link
    linked = False
real = kit_extras.plugins
kit_extras.plugins = lambda kit, home: {"p": plug}
r, _o, _e = said(kit_extras.listing, KIT, HOME)
kit_extras.plugins = real
check(not linked or isinstance(r, dict) and {"p:fine", "p:gone"} <= {x["name"] for x in r[kit_extras.SKILLS]}, "a plugin command that can't be opened doesn't hide the rest", r)

import kit_second_opinion as so  # noqa: E402
real = so.audit_folder
so.audit_folder = lambda kit=None: put(tmp / "afile", "x")
r, _o, e = said(so.audit, {"action": "send"}, KIT)
so.audit_folder = real
check(r is None and "couldn't be written" in e, "an audit line that wasn't written is said", (r, e))

home, kit, lib = new_kit(library=True)
for n, f in enumerate(("Payments Platform.md", "payments platform.md")):
    design = put(home / str(n) / f, "# Payments\n\nWe chose one region.\n")
    rc, out, err = run(home, "kit-boardasks", "add", "What happens when the region is lost?", "--board", "ARB", "--of", str(design))
kept = [json.loads(x.read_text(encoding="utf-8")) for x in lib.rglob("*.json")] + [json.loads(x.read_text(encoding="utf-8")) for x in kit.glob("*.json")]
check([len(k["rows"]) for k in kept if isinstance(k, dict) and k.get("rows")] == [1], "one design's name in other capitals is that design", (out + err, kept))

# ---- audio
import kit_audiocheck as au  # noqa: E402
os.environ["KIT_AUDIO_DECODER"] = "/Opt/My Tools/FFmpeg"
which = au.shutil.which
au.shutil.which = lambda t: t if t == "/Opt/My Tools/FFmpeg" else None
check(au._decoder() == "/Opt/My Tools/FFmpeg", "a decoder's path keeps its capitals", au._decoder())
au.shutil.which = which
os.environ.pop("KIT_AUDIO_DECODER")
wav = put(tmp / "chapter.wav", "this isn't a WAV")


def fake(path, out, tool):
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\x10\x00" * 44100)


real, au.decode = au.decode, fake
r = au.check_file(wav, "ffmpeg")
au.decode = real
check(any(f["level"] == "NOTE" and "copy made with ffmpeg" in f["text"] for f in r["findings"]), "levels read from a decoded copy say so", r["findings"])
r = au.check_file(put(tmp / "part.flac", "x"), None)
check(any("length" in s for s in r["skipped"]), "a file whose length wasn't read says its limit wasn't checked", r["skipped"])

# ---- the author's desk: the checklist, and a delivery that failed
home, kit = new_kit()
run(home, "kit-author", "book", "add", "A Book", "--launch", "2027-02-01")
rc, out, err = run(home, "kit-author", "launch", "A Book", "add", "Thank the readers twice", "--offset", "-7")
rc2, out, err = run(home, "kit-author", "launch", "A Book", "add", "thank the readers twice", "--offset", "-3")
check(rc == 0 and rc2 and "on the checklist already" in out + err, "an item worded like one already there is refused", (rc, rc2, out + err))
import kit_author_royalties as ar  # noqa: E402
ar.ledger = lambda: {"rows": [{"month": "2026-11", "currency": "USD", "title": "A Book", "format": "ebook", "units": 1, "royalty": 1.0, "platform": "kdp"}], "imports": []}
ar.dashboard_html, ar.write = (lambda *a: "x"), (lambda *a, **k: None)
ar.subprocess = types.SimpleNamespace(run=lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "kit-library: no Kit Output folder\n"), SubprocessError=subprocess.SubprocessError)
fn = next(getattr(ar, n) for n in dir(ar) if n.startswith("cmd_royalt"))
r, o, _e = said(fn, ["--deliver"])
check(isinstance(r, ar.Fail) and "wasn't delivered: kit-library: no Kit Output folder" in str(r), "a dashboard that wasn't delivered isn't reported as delivered", (r, o))

# ---- the connector guard's check, and PPM Express
import monitor_guard as mg  # noqa: E402
good = put(HOME / "bin/connector-guard", "x")
text = "---\nname: a\nhooks:\n" + "".join(f"  {ev}:\n    - hooks:\n        - command: '\"{good}\" {arg} a'\n" + (f"        - command: '\"{HOME}/gone/connector-guard\" {arg} a'\n" if ev == "PreToolUse" else "") for ev, arg in mg.HOOKS) + "---\n"
put(KIT / ".install/kit/agents/a.md", text)
put(HOME / ".claude/agents/a.md", text)
r = mg.hook_problems(KIT, HOME)
check(any("PreToolUse points at a missing script" in x and "gone" in x for x in r.get("a", [])), "a guard hook that can't run is reported beside one that can", r)

from ppmx import server_stdio, tools  # noqa: E402
asked, seen = iter(["", "tok"]), []
disp = types.SimpleNamespace(handle=lambda m, token, note: seen.append(token))
call = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {}}) + "\n"
r, _o, e = said(server_stdio.serve, disp, lambda: next(asked), io.StringIO(call * 2), io.StringIO())
check(seen == ["", "tok"], "a token set after the server started is used", (seen, r, e))


class Ctx:
    settings = types.SimpleNamespace(work_max_projects=5, work_seconds=60, page_size=25, max_rows=200)
    tables = {}

    def me(self):
        return {"id": "u1", "name": "Alex", "names": ["alex"], "how": []}

    def rows(self, name, **parts):
        if name == "projects":
            return [{"id": "1", "name": "One"}]
        raise tools.PPMXError(429, "slow down") if not isinstance(name, int) else None


r, _o, _e = said(tools.t_my_work, Ctx(), {})
check(isinstance(r, dict) and r["complete"] is False and "rate limit" in json.dumps(r), "a scan the rate limit stopped on the last project isn't complete", r)

# ---- Outlook: two meetings with one title and one start
sys.path.insert(0, str(REPO / "platform/mac/mail"))
import outlook_events as oe  # noqa: E402
evs = [{"subject": "Stand-up", "start": "2026-12-15T09:00:00", "end": f"2026-12-15T{e}:00", "_start": dt.datetime(2026, 12, 15, 9), "_end": None, "recurring": False, "_ical": "", "_record": ""}
       for e in ("09:15", "09:15", "10:00")]
feed = iter(evs)
oe.exclusions, oe.osascript, oe.records = (lambda *a: []), (lambda s: ""), (lambda *a: [["1"] + [""] * 30] * 3)
oe.script_calendar, oe.identity, oe.event_of = (lambda *a: ""), (lambda *a: None), (lambda f, me: next(feed))
r, _o, _e = said(oe.calendar_days, 0, 1, dt.date(2026, 12, 15))
check(isinstance(r, list) and [x["end"][11:16] for x in r] == ["09:15", "10:00"], "two meetings that end apart are both kept, and a copy isn't", r)

# ---- the settings page, a failing tool on the Life page, and Windows' PATH
import kit_settings_page as sp_  # noqa: E402
row = {"about": "New desk", "on": True, "lines": 0, "said": "", "audience": "brand-new", "used": "", "why": "", "switch": "", "yours": True, "runs": ["morning"]}
r, _o, _e = said(sp_.desks_panel, [row], [])
check(isinstance(r, str) and "Only you" in r, "a desk with an audience the page doesn't know doesn't stop it", r)
import life_dashboard as life  # noqa: E402
life.todos, life.hook_panels, life.TOOLS, life.tool, life.run = (lambda: None), (lambda: []), [("Coming up", ["kit-dates"])], (lambda n: "x"), (lambda a: (1, "Traceback"))
r = life.panels()
check(not r[1] and r[0] and "kit-dates didn't work" in r[0][0]["note"], "a tool that fails isn't shown as nothing to say", r)
ps = (REPO / "platform/windows/install.ps1").read_text(encoding="utf-8")
check('-split ";"' in ps and '-notlike "*$binDir*"' not in ps, "the Windows PATH is looked at entry by entry")

done("test_1110_night_lib1")
