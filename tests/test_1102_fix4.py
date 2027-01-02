#!/usr/bin/env python3
"""The review's findings in 1.10.2, kit_stuck.py to kit_vendor_import.py: a case or more each. Invented records in throwaway Kits. The trading files are read over
made-up journals only: nothing here places an order or reaches a broker.

Run: python3 tests/test_1102_fix4.py"""
import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import sqlite3
import sys
import threading
import time
import types
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import SHARED, check, done, new_kit, put, run, tmp  # noqa: E402
DAY = "2026-12-30"


def quiet(fn, *a):
    """(what FN gave, what it printed, what it said on the side)"""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        got = fn(*a)
    return got, out.getvalue(), err.getvalue()


# ---------- kit_stuck (278.1): the newest twenty are kept, whatever the command's name
import kit_stuck  # noqa: E402
home, kit = new_kit()
notes = kit / ".install/logs/stuck"
for n in range(20):
    put(notes / f"kit-zebra-202501{n + 1:02d}-090000.txt", "old")
quiet(kit_stuck._fire, "kit-apple", 1, threading.main_thread().ident, kit)
left = sorted(p.name for p in notes.glob("*.txt"))
check(len(left) == 20 and any(x.startswith("kit-apple-") for x in left) and "kit-zebra-20250101-090000.txt" not in left, "the oldest note goes, not the one just made by a command early in the alphabet", left)

# ---------- kit_stale (278.3): a draft that can't be read is counted, and the rest are read
home, kit = new_kit()
put(kit / "briefs/drafts/a.md", "See you soon.\n")
(kit / "briefs/drafts/b.md").mkdir()                          # a folder by a draft's name: it can't be read on any system
put(kit / "briefs/drafts/c.md", "And again.\n")
rc, out, err = run(home, "kit-cooloff", "stale", today=DAY)
check(rc == 0 and "1 draft couldn't be read" in out and "2 drafts read" in out, "one draft that can't be read doesn't stop the look at the others", out + err)

# ---------- kit_still (278.4): tickets that can't be read aren't tickets that stood still
import kit_daily as kd  # noqa: E402
import kit_still  # noqa: E402
home, kit = new_kit()
project = {"name": "Harbor", "status": "On track", "status_code": 0, "progress": "40", "finish": "2027-03-01"}
for day in ("2026-12-01", "2026-12-08", "2026-12-15", "2026-12-28"):
    put(kit / f"briefs/ppmx/pulse-{day}.json", json.dumps({"projects": {"7": project}, "key_dates": {}}))
was, kd.KIT = kd.KIT, kit
for words, said in ("{not json", True), ('{"tickets": {}}', False), (None, False):
    snap = kit / ".install/cache/tickets-snapshot.json"
    snap.unlink() if snap.exists() else None
    if words is not None:
        put(snap, words)
    rc, out, err = quiet(kit_still.cmd, [], kit / "briefs/ppmx", {})
    check("Harbor" in out and ("the saved tickets can't be read" in out) == said, f"tickets {words!r}: what wasn't checked is said, and only then", out + err)
kd.KIT = was

# ---------- kit_targeted.rules (280.4): "couldn't be worked out" isn't "nothing to add"
home, kit = new_kit()
put(home / ".claude/settings.json", "{not json")
rc, out, err = run(home, "kit-update", "--files", "--rules", KIT_HOME=str(home), KIT_INSTALL=str(kit / ".install"))
check(rc == 1 and "couldn't be worked out" in out and "already has every rule" not in out, "settings that can't be read: the rules couldn't be worked out, and it says so", out + err)
import kit_targeted as kt  # noqa: E402
check(kt.rules(SHARED, home / ".claude/settings.json", kit / "none.json") is None, "and the part says None")
put(home / ".claude/settings.json", "{}")
got = kt.rules(SHARED, home / ".claude/settings.json", kit / "none.json")
check(isinstance(got, dict) and got["added"], "settings that read give the rules as before", got)

# ---------- kit_textout (281.5): a list you've been shown since isn't put in doubt by a pause
import kit_textbase as base  # noqa: E402
import kit_textout as textout  # noqa: E402
base.STATE_DIR, base.PAUSED, base.DRY = tmp / "textstate", tmp / "no-pause", False
saved, base.save_state = base.save_state, lambda st: None
now = time.time()
for first, listed, unsure in ((now - 4000, now - 3900, False), (now - 3900, now - 4000, True)):
    st = {"unsent": [{"reply": "1. Mow", "text": "todo", "first": first, "asked": first, "last": now, "tries": 1, "shown": "todo", "maybe": True}], "listed_at": listed, "paused_look": now - 3000}
    before = textout.unsure_list(st)
    textout.resend_unsent(st, {})
    check(before == unsure and textout.unsure_list(st) == unsure and st["unsent"][0]["first"] > first + 2900, "after a pause, which list came last is as it was, and the time to keep trying still moves", st)
base.save_state = saved

# ---------- kit_tradefills (283.1): the earliest fill by the clock
import kit_tradefills as fills  # noqa: E402
for times, at in ((("2026-12-01 15:30:00Z", "2026-12-01T14:31:00Z"), 9 * 60 + 31), (("2026-12-01T14:30:00Z", "2026-12-01T09:20:00-05:00"), 9 * 60 + 20)):
    f = put(tmp / "orders.json", json.dumps([{"state": "filled", "legs": [{"position_effect": "open", "strike_price": "6000", "option_type": "call", "executions": [{"timestamp": t, "quantity": "1"} for t in times]}]}]))
    got = fills.record(f)["fills"]
    check(len(got) == 1 and got[0]["at"] == at, "two fills written two ways: the earliest is the opening", got)

# ---------- kit_tradereview (284.2), and --days beside --from (285.6)
home, kit = new_kit()
put(kit / "journal/2026-12-01.md", "# Journal\n\n## Trades\n\n| Open | Close | Contract | Qty | P&L |\n|---|---|---|---|---|\n| 09:35 | 09:45 | SPXW 6000C | 2 | $0.00 |\n| 10:05 | 10:20 | SPXW 6000P | 3 | +$40.00 |\n| 10:30 | 10:45 | SPXW 6000P | 1 | -$40.00 |\n")
rc, out, err = run(home, "kit-tradeinsights", "size", "--set", "2", today="2026-12-02")
check("after a loss" not in out and "after one that broke even: 1 trade, 3.0 on average" in out and "after a win: 1 trade" in out, "a trade that broke even isn't a loss", out + err)
for words in (("rule", "no new trade after 12:30"), ("rule", "tracked"), ("opens",)):
    for more in (("--from", "2026-11-01"), ("--month", "2026-11")):
        rc, out, err = run(home, "kit-tradeinsights", *words, *more, "--days", "30", today="2026-12-02")
        check(rc != 0 and f"--days and {more[0]} both say where to begin" in err, f"{' '.join(words)} {more[0]} with --days is asked about", out + err)
    rc, out, err = run(home, "kit-tradeinsights", *words, "--to", "2026-12-01", "--days", "30", today="2026-12-02")
    check(rc == 0 and not err, f"{' '.join(words)} --to with --days still counts back from it", out + err)

# ---------- kit_trademeets (284.3): an event is on each of its days
import kit_trademeets as meets  # noqa: E402
for ev, days in (({"start": "2026-12-07", "end": "2026-12-10", "all_day": True}, ["07", "08", "09"]), ({"start": "2026-12-07", "end": "2026-12-07", "all_day": True}, ["07"]),
                 ({"start": "2026-12-07T09:00:00", "end": "2026-12-09T17:00:00"}, ["07", "08", "09"]), ({"start": "2026-12-07T22:00:00", "end": "2026-12-08T00:00:00"}, ["07"]),
                 ({"start": "2026-12-07T09:00:00"}, ["07"]), ({"start": "", "end": "2026-12-09"}, [])):
    got = [f"{d:%d}" for d in meets._days(ev)]
    check(got == days, f"{ev}: on {days}", got)

# ---------- kit_unreplied (288.2): "the gate code is 4821" is a friend
import kit_unreplied as ur  # noqa: E402


def chat(name, *rows):
    c = sqlite3.connect(str(tmp / name))
    c.executescript("create table chat(ROWID integer primary key);create table handle(ROWID integer primary key,id text);create table chat_handle_join(chat_id,handle_id);"
                    "create table message(ROWID integer primary key,is_from_me,date,text,attributedBody,associated_message_type);create table chat_message_join(chat_id,message_id);"
                    "insert into chat values(1);insert into handle values(1,'+14045550100');insert into chat_handle_join values(1,1);")
    for i, words in enumerate(rows, 1):
        c.execute("insert into message values(?,0,?,?,null,0)", (i, int((dt.datetime(2026, 12, 20, 15, i) - dt.datetime(2001, 1, 1)).total_seconds() * 1e9), words))
        c.execute("insert into chat_message_join values(1,?)", (i,))
    c.commit()
    c.close()
    return len(ur.threads(tmp / name, dt.datetime(2026, 12, 25, 9), 2))


check(chat("friend.db", "The gate code is 4821", "Are you coming Saturday?") == 1, "a question beside a gate code is still waiting")
check(chat("bank.db", "Your verification code: 4821", "Did you ask for this?") == 0 and chat("shop.db", "Are you ready to order?", "Reply STOP to end") == 0, "a program's texts are still left out")
check(chat("only.db", "The code is 4821, can you try it?") == 0, "and a message that gives a code isn't itself the question")

# ---------- kit_unread (288.3): more of one section isn't a sign for every section that shares a word
import kit_tuning  # noqa: E402
import kit_unread  # noqa: E402
home, kit = new_kit()
was_tally, kit_tuning.load_tally = kit_tuning.load_tally, lambda: [{"t": time.mktime((2026, 12, 20, 9, 0, 0, 0, 0, -1)), "verb": "more", "section": "Personal decisions"}]
rows = [{"name": "decisions-personal", "about": "Personal decisions due a look back"}, {"name": "handoffs-personal", "about": "Personal things you've handed off"}, {"name": "homelab", "about": "The home lab"}]
os.environ["CLAUDE_CONFIG_DIR"] = str(home / ".claude")
got = kit_unread.signs(kit, 30, dt.date(2026, 12, 30), rows, home)
kit_tuning.load_tally = was_tally
check(sorted(got) == ["decisions-personal"], "\"more personal decisions\" is a sign for that section alone", got)

# ---------- kit_upkeepkit (289.1): a new model that gave no answer isn't better
import kit_upkeepkit as uk  # noqa: E402
home, kit = new_kit()
os.environ["KIT_DIR"] = str(kit)
agents = kit / "agents"
put(agents / "helper.md", "x")
NONE = {"usable": False, "passed": False, "misses": [], "why": "no such model"}
for name, old, new, want, settled in (("the old one missed", {"usable": True, "passed": False, "misses": ["a date"], "why": ""}, NONE, "0 better, 0 worse, 0 the same, 1 not compared", False),
                                      ("the old one passed", {"usable": True, "passed": True, "misses": [], "why": ""}, NONE, "0 better, 1 worse", False),
                                      ("the new one is better", {"usable": True, "passed": False, "misses": ["a date"], "why": ""}, {"usable": True, "passed": True, "misses": [], "why": ""}, "1 better, 0 worse", True)):
    led = put(kit / ".install/state/eval-models.json", json.dumps({"models": {"main": "older"}}))
    ev = types.SimpleNamespace(KIT=kit, agents_dir=lambda: agents, load_spec=lambda a: {"cases": [{"id": "c1"}]}, all_agents=lambda: ["helper"], parse_agent=lambda f: ("", "", "sys"), _estimate=lambda r, s: 0.0,
                               plan_compare=lambda a, s, p: ({}, [{"entry": {}, "cases": [{"id": "c1"}]}], []), run_one=lambda row, s, c, o, old=old, new=new: dict(old if row["model"] == "older" else new))
    uk.model_states = lambda _ev: {"main": "newer"}
    rc, out, err = quiet(uk.cmd_changed, ev, ["--yes"])
    now_on = json.loads(led.read_text(encoding="utf-8"))["models"]["main"]
    check(want in out and (now_on == "newer") == settled, f"{name}: {want}", out + err + now_on)

# ---------- kit_upkeepkit slow (289.3): a run that went past midnight
home, kit = new_kit()
put(kit / ".install/logs/steps/2026-12-21-morning.jsonl", "".join(json.dumps({"ts": t, "mode": "morning", "step": s, "status": "ok", "detail": ""}) + "\n" for t, s in (("2026-12-21T23:50:00", "health"), ("2026-12-22T00:10:00", "model"))))
for by, want in (("23:55", "start it 15 min earlier"), ("00:05", "start it 5 min earlier"), ("00:30", "nothing needs to change")):
    rc, out, err = run(home, "kit-replay", "slow", "21-Dec-2026", "--by", by, today=DAY)
    check(want in out, f"done at 00:10, wanted by {by}: {want}", out + err)

# ---------- kit_vendor_claims (290.2 to 290.5)
home, kit, lib = new_kit(library=True)


def claims(*a):
    return run(home, "kit-vendors", "claims", *a, today="2026-04-05", PATH=str(home))


rc, out, err = claims("add", "Acme", "GA by end of March", "--promised", "2026-01-10")
check(rc == 0 and "due 31-Mar-2026" in out, "a month with no year is the one after it was promised", out + err)
rc, out, err = claims("add", "Acme", "GA by end of March")
check("due 31-Mar-2027" in out, "and with no such day, after today", out + err)
ledger = next(lib.rglob("claims.json"), None)
was = ledger.read_bytes()
for a in (("set", "1", "--due", "end of Q3"), ("add", "Acme", "Single sign-on", "--due", "soon"), ("add", "Acme", "Single sign-on", "--promised", "a while back")):
    rc, out, err = claims(*a)
    check(rc != 0 and "must be DD-Mmm-YYYY" in out + err and ledger.read_bytes() == was, f"claims {' '.join(a)}: refused, and nothing is changed", out + err)
rc, out, err = claims("set", "1", "--due", "2026-04-10")
check(rc == 0 and json.loads(ledger.read_text(encoding="utf-8"))["claims"][0]["due"] == "2026-04-10", "a date that reads is kept", out + err)
for name, words, said in (("cut off", '[{"start": "2026-04-', True), ("not a list", '{"start": "2026-04-07"}', True), ("empty", "", True), ("gone", None, True), ("none", "[]", False), ("a meeting", '[{"start": "2026-04-07", "title": "Acme review"}]', False)):
    f = home / f"cal-{name.replace(' ', '-')}.json"
    if words is not None:
        put(f, words)
    rc, out, err = claims("due", "--calendar", str(f))
    check(rc == 0 and ("can't be read, so meetings with a vendor weren't looked at" in err) == said and ("meeting 07-Apr-2026" in out) == (name == "a meeting"), f"a calendar that's {name}: said when it can't be read", out + err)
if os.name != "nt":                                           # kitcal itself, a stand-in that fails
    tool = put(home / ".local/bin/kitcal", "#!/bin/sh\nexit 3\n")
    tool.chmod(0o755)
    rc, out, err = claims("due")
    check("the calendar can't be read" in err, "the calendar's own failure is said", out + err)

# ---------- kit_vendor_import (290.6): a sheet's place written from above
import kit_vendor_import as vi  # noqa: E402
NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
for target in ("worksheets/sheet1.xml", "/xl/worksheets/sheet1.xml", "../xl/worksheets/sheet1.xml", "./worksheets/sheet1.xml"):
    f = tmp / "answers.xlsx"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {NS}><sheets><sheet name="A" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="{target}"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {NS}><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Yes</t></is></c></row></sheetData></worksheet>')
    got = vi.xlsx_tables(f)
    check(got == [[["Yes"]]], f"a sheet at {target} is read", got)

done("fixes of 1.10.2, the fourth set")
