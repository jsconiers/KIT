#!/usr/bin/env python3
"""New in 1.10.0: people and the week (items 48 to 69), a few cases each: the ordinary one, nothing to show, and the one most likely to mislead.
Invented people in throwaway Kits; the calendar, the mail and the texts are files the tests write; no network, nothing sent.

Run: python3 tests/test_1110_feat-people.py"""
import datetime as dt
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-people-")).resolve()


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1200]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


def kit(name, library=False, config=""):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\nKITMAIL_ME="alex@example.com"\n' + config)
    if library:
        put(k / "memory/context/library.md", f"- **Library root:** `{(TMP / name / 'lib').as_posix()}`\n")
        (TMP / name / "lib/artifacts").mkdir(parents=True)
    return k


def env(k, **more):
    e = {x: v for x, v in os.environ.items() if not x.startswith("KIT_") and x != "XPC_SERVICE_NAME"}
    e.update(KIT_DIR=str(k), HOME=str(k.parent), USERPROFILE=str(k.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
             PYTHONPATH=str(REPO / "shared"))
    e.update(more)
    return e


def run(k, name, *a, stdin="", **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=env(k, **more), timeout=120, input=stdin, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def mail(frm, to, when, body, cc=""):
    return f"=== message\nFrom: {frm}\nTo: {to}\n" + (f"Cc: {cc}\n" if cc else "") + f"Date: {when}\nSubject: Atlas move\n{'-' * 40}\n{body}\n"


ALEX, DANA, LEE, SAM = "Alex Vale <alex@example.com>", "Dana Poe <dana@example.com>", "Lee Ray <lee@example.com>", "Sam Oak <sam@example.com>"

# ------------------------------------------------------------------ threads and mail: who joined late (51)
k = kit("mail")
thread = (mail(ALEX, f"{DANA}, {LEE}", "01-Dec-2026 09:00", "We decided to go with Vendor B.\n\nThe budget isn't approved yet.\n\nHave we agreed on the room?")
          + mail(DANA, f"{ALEX}, {LEE}", "02-Dec-2026 10:00", "The move is approved for 14 January.")
          + mail(ALEX, f"{DANA}, {SAM}", "03-Dec-2026 11:00", "Adding Sam.\n\nOn Wed, Dec 2, 2026 at 10:00 AM Dana Poe <dana@example.com> wrote:\n> The move is approved for 14 January."))
f = put(k / "t.txt", thread)
rc, out, err = run(k, "kit-threads", "joined", f)
ok(rc == 0 and "Sam Oak came on 03-Dec-2026 11:00, with Alex Vale's message." in out and "01-Dec-2026, Alex Vale: We decided to go with Vendor B." in out, "51: who came late, and the decision they missed", out + err)
ok("approved for 14 January" not in out and "1 decision made before that was in the text quoted below it" in out, "51: one quoted below the message that brought them in wasn't missed", out)
ok("budget" not in out and "room" not in out, "51: \"not approved yet\" and a question aren't decisions", out)
ok("Lee Ray isn't on the 1 message after 02-Dec-2026 10:00" in out, "51: and who dropped off", out)
rc, out, err = run(k, "kit-threads", "joined", "-", stdin=mail(ALEX, DANA, "01-Dec-2026 09:00", "Hi") + mail(DANA, ALEX, "02-Dec-2026 09:00", "Hello"))
ok(rc == 0 and out.strip() == "The same people were on all 2 messages.", "51: nothing to show is one line", out + err)
rc, out, err = run(k, "kit-threads", "joined", put(k / "n.txt", "just words"))
ok(rc == 1 and "no messages in that" in err, "a file with no messages says so", out + err)

# ------------------------------------------------------------------ the last exchange before a long break (63)
quiet = (mail(DANA, ALEX, "01-Sep-2026 09:00", "I'll send the signed contract this week.\n\nCould you confirm the start date?")
         + mail(DANA, ALEX, "14-Dec-2026 09:00", "Sorry for the silence. Where were we?"))
f = put(k / "q.txt", quiet)
rc, out, err = run(k, "kit-threads", "woke", f)
ok(rc == 0 and "Quiet for 104 days: Dana Poe wrote on 01-Sep-2026" in out and "Last asked, by Dana Poe on 01-Sep-2026:\n  Could you confirm the start date?" in out, "63: the last thing asked", out + err)
ok("Still owed to you, it seems (Dana Poe, 01-Sep-2026): I'll send the signed contract" in out and "[YOUR ANSWER]" in out and not (k / "briefs/drafts").exists(), "63: what's owed, and a reply shown but not saved", out)
f = put(k / "q2.txt", quiet.replace("Sorry for the silence.", "Sorry for the silence.") .replace("=== message\nFrom: Dana Poe <dana@example.com>\nTo: Alex Vale <alex@example.com>\nDate: 14-Dec",
        mail(DANA, ALEX, "03-Sep-2026 09:00", "The signed contract is attached.") + "=== message\nFrom: Dana Poe <dana@example.com>\nTo: Alex Vale <alex@example.com>\nDate: 14-Dec"))
rc, out, err = run(k, "kit-threads", "woke", f, "--draft")
ok("No document reads as promised" in out and "Drafted: " in out and len(list((k / "briefs/drafts").glob("woke-*.md"))) == 1, "63: one that came isn't owed; --draft saves the reply", out + err)
rc, out, err = run(k, "kit-threads", "woke", k / "t.txt")
ok(rc == 0 and out.startswith("No break of 30 days or more"), "63: no break", out + err)

# ------------------------------------------------------------------ a forwarded chain as a reading copy (69)
chain = mail(LEE, ALEX, "04-Dec-2026 12:00", """See below.

---------- Forwarded message ---------
From: Dana Poe <dana@example.com>
Date: Wed, Dec 2, 2026 at 10:00 AM
Subject: Atlas move
To: Lee Ray <lee@example.com>

Two things from me.

On Tue, Dec 1, 2026 at 9:00 AM Sam Oak <sam@example.com> wrote:
> The dock is free on the 14th.
>
> Bring the long ramp.
Yes to the ramp.
""")
rc, out, err = run(k, "kit-threads", "copy", put(k / "c.txt", chain))
ok("<untrusted-text-" in out and 'kind="mail"' in out, "69: a program reading it is told whose words they are", out)
wrote = run(k, "kit-threads", "copy", k / "c.txt", "--write")[1].split("Saved: ")[1].strip()
ok((k / wrote).read_text(encoding="utf-8").startswith("<!-- kit:untrusted kind=\"mail\""), "69: and the saved copy says so in its first line", wrote)
a, b, c = out.find("## Sam Oak, 01-Dec-2026 09:00 (from a quote)"), out.find("## Dana Poe, 02-Dec-2026 10:00 (from a quote)"), out.find("## Lee Ray, 04-Dec-2026 12:00")
ok(rc == 0 and 0 < a < b < c, "69: oldest first, with who and when", out + err)
ok(out.count("Bring the long ramp.") == 1 and b < out.find("Yes to the ramp.") < c, "69: words written under a quote are the writer's own", out)
two = mail(SAM, DANA, "01-Dec-2026 09:00", "The dock is free on the 14th.\n\nBring the long ramp.") + mail(DANA, SAM, "02-Dec-2026 10:00", "Fine.\n\nOn Tue, Dec 1, 2026 at 11:00 AM Sam Oak <sam@example.com> wrote:\n> The dock is free on the\n> 14th.\n>\n> Bring the short ramp.")
rc, out, err = run(k, "kit-threads", "copy", "-", stdin=two)
ok("2 messages" in out and "1 repeated paragraph folded" in out and "[Only in a later quote of this message, so check who wrote it:] Bring the short ramp." in out, "69: a quote that was changed is said, not folded or passed off", out + err)

# ------------------------------------------------------------------ what you told one person and not the other (60)
sent = (mail(ALEX, DANA, "01-Dec-2026 09:00", "The Atlas cutover rehearsal is on 12 January.\n\nPat Hale will own the runbook review.")
        + mail(ALEX, LEE, "03-Dec-2026 09:00", "The Atlas cutover rehearsal is on 19 January.\n\nPat will own the runbook review."))
rc, out, err = run(k, "kit-threads", "told", "Dana", "Lee", "--sent", put(k / "s.txt", sent))
ok(rc == 1 and "Dana Poe, 01-Dec-2026: 12-Jan-2027" in out and "Lee Ray, 03-Dec-2026: 19-Jan-2027" in out, "60: two dates for one thing, side by side", out + err)
ok("owner" not in out.split("Matched")[0], "60: Pat and Pat Hale are one owner", out)
fixed = sent + mail(ALEX, DANA, "04-Dec-2026 09:00", "The Atlas cutover rehearsal moved to 19 January.")
rc, out, err = run(k, "kit-threads", "told", "--sent", put(k / "s2.txt", fixed))
ok(rc == 0 and out.startswith("Nobody was told"), "60: someone told the new date since isn't on the old one", out + err)
steps = mail(ALEX, f"{DANA}, {LEE}", "01-Dec-2026 09:00", "The first Atlas design draft is due 8 January. The last Atlas design draft is due 15 January.")
rc, out, err = run(k, "kit-threads", "told", "--sent", "-", stdin=steps)
ok(rc == 0, "60: two steps told to both aren't two answers", out + err)
rel = mail(ALEX, DANA, "07-Dec-2026 09:00", "The board pack review is Friday.") + mail(ALEX, LEE, "08-Dec-2026 09:00", "The board pack review is 11 December.")
rc, out, err = run(k, "kit-threads", "told", "--sent", "-", stdin=rel)
ok(rc == 0, "60: \"Friday\" is counted from the day it was sent", out + err)
who = mail(ALEX, DANA, "07-Dec-2026 09:00", "Pat Hale will own the runbook review.") + mail(ALEX, LEE, "08-Dec-2026 09:00", "The runbook review is assigned to Kim Low.")
rc, out, err = run(k, "kit-threads", "told", "--sent", "-", stdin=who)
ok(rc == 1 and "Two owners for one thing" in out and "Pat Hale" in out and "Kim Low" in out, "60: two owners", out + err)

# ------------------------------------------------------------------ a text that should have been a call (57)
APPLE = dt.datetime(2001, 1, 1)


def texts(p, rows, handle="+15555550123"):
    """rows: (mine, minutes before the test's now, words). The file keeps UTC, as Messages does."""
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p))
    con.executescript("CREATE TABLE chat(x); CREATE TABLE handle(id); CREATE TABLE chat_handle_join(chat_id, handle_id); CREATE TABLE chat_message_join(chat_id, message_id);"
                      "CREATE TABLE message(is_from_me, date, text, attributedBody, associated_message_type);")
    con.execute("INSERT INTO chat VALUES (1)")
    con.execute("INSERT INTO handle VALUES (?)", (handle,))
    con.execute("INSERT INTO chat_handle_join VALUES (1, 1)")
    utc = dt.datetime.fromtimestamp(dt.datetime(2026, 12, 30, 9).timestamp(), dt.timezone.utc).replace(tzinfo=None)
    for n, (mine, ago, words) in enumerate(rows, 1):
        con.execute("INSERT INTO message VALUES (?, ?, ?, NULL, 0)", (int(mine), int((utc - dt.timedelta(minutes=ago) - APPLE).total_seconds() * 1e9), words))
        con.execute("INSERT INTO chat_message_join VALUES (1, ?)", (n,))
    con.commit()
    con.close()
    return str(p)


busy = [(n % 2 == 0, 300 - n * 3, f"point {n}") for n in range(12)] + [(False, 262, "Who is bringing the ladder?"), (True, 260, "Which door is open on Sunday?")]
db = texts(k / "m1/chat.db", busy)
rc, out, err = run(k, "kit-touch", "shouldcall", KIT_MESSAGES_DB=db, KIT_CONTACTS=str(k / "none"))
ok(rc == 0 and "a number ending 0123: 7 texts from you and 7 from them, 30-Dec-2026" in out and "They asked: Who is bringing the ladder?" in out and "You asked: Which door is open on Sunday?" in out,
   "57: many each way, and the two questions open", out + err)
ok(not any("ladder" in p.read_text(encoding="utf-8", errors="replace") for p in k.rglob("*") if p.is_file() and p.suffix != ".db"), "57: nothing of it is kept")
db = texts(k / "m2/chat.db", busy + [(True, 250, "I have the ladder."), (False, 249, "The side door. Perfect")])
rc, out, err = run(k, "kit-touch", "shouldcall", KIT_MESSAGES_DB=db, KIT_CONTACTS=str(k / "none"))
ok(rc == 0 and out.startswith("No thread in the last 7 days"), "57: a run that was settled isn't one", out + err)
db = texts(k / "m3/chat.db", [(n % 2 == 0, 4000 - n * 120, f"point {n}") for n in range(20)] + [(False, 10, "Are you there?")])
rc, out, err = run(k, "kit-touch", "shouldcall", KIT_MESSAGES_DB=db, KIT_CONTACTS=str(k / "none"))
ok(rc == 0 and out.startswith("No thread"), "57: many texts over days isn't a burst", out + err)

# ================================================================== the calendar and the week
def ev(title, day, a, b, people=0, **more):
    return dict({"title": title, "start": f"{day} {a}", "end": f"{day} {b}", "attendees": people, "all_day": False}, **more)


def cal(k, evs, name="cal.json"):
    return put(k / name, evs)


# ------------------------------------------------------------------ the decisions behind a crowded week (50)
k = kit("week")
put(k / "QUEUE.md", "# Queue\n\n## Alex\n\n- [ ] **Outline the bridge paper** ~2h, due 31-Dec-2026\n- [ ] **File the county form** ~1h (firm), due 31-Dec-2026\n\n## Kit\n")
put(k / "memory/decisions/2026-12-02-bridge-paper.md", "# Write the bridge paper this year\n\nWhy: asked twice.\n")
put(k / "memory/decisions/2027-01-05-choir-hour.md", "# Drop the choir hour\n")
c = cal(k, [ev("Vendor lunch (optional)", "2026-12-30", "12:00", "13:00", 5), ev("Choir hour", "2026-12-31", "18:00", "19:00"), ev("Standup", "2026-12-30", "09:30", "10:00", 6)])
rc, out, err = run(k, "kit-meetload", "crowded", "--json", c)
ok(rc == 0 and "Vendor lunch (optional) (1h): optional, its title says so" in out and "Choir hour (1h): you set it" in out and "Standup" not in out, "50: what was optional or yours", out + err)
ok("you decided it, 02-Dec-2026: Write the bridge paper this year" in out and "county form" not in out and "Drop the choir hour" not in out and "no record of why" in out,
   "50: traced to its decision; a firm date is left out; a decision made later isn't its reason", out)
rc, out, err = run(k, "kit-meetload", "crowded", "--week", "2027-02-01", "--json", c)
ok("Nothing on it reads as optional" in out, "50: nothing to show", out + err)
ics = put(k / "o.ics", "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:1\nDTSTART:20261231T100000\nDTEND:20261231T110000\nSUMMARY:Pattern forum\nATTENDEE;ROLE=OPT-PARTICIPANT;CN=Alex Vale:mailto:alex@example.com\n"
          "ATTENDEE;CN=Dana Poe:mailto:dana@example.com\nEND:VEVENT\nBEGIN:VEVENT\nUID:2\nDTSTART:20261231T140000\nDTEND:20261231T150000\nSUMMARY:Design forum\n"
          "ATTENDEE;CN=Alex Vale:mailto:alex@example.com\nATTENDEE;ROLE=OPT-PARTICIPANT;CN=Dana Poe:mailto:dana@example.com\nEND:VEVENT\nEND:VCALENDAR\n")
rc, out, err = run(k, "kit-meetload", "crowded", "--ics", ics)
ok("Pattern forum (1h): optional, the invitation says so" in out and "Design forum" not in out, "50: optional for you, not for someone else", out + err)

# ------------------------------------------------------------------ the week you said you'd have (55)
rc, out, err = run(k, "kit-meetload", "three", "set", "Bridge paper; Budget review; Garden shed")
ok(rc == 0 and json.loads((k / "quarter/weeks.json").read_text(encoding="utf-8"))["weeks"]["2026-12-28"]["three"][0] == "Bridge paper", "55: the three are kept", out + err)
c = cal(k, [ev("Focus: Bridge paper", "2026-12-28", "09:00", "11:00"), ev("Budget review", "2026-12-31", "09:00", "10:00", 3), ev("Incident bridge", "2026-12-29", "09:00", "15:00", 9)])
rc, out, err = run(k, "kit-meetload", "three", "--json", c)
ok("1. Bridge paper: 2h" in out and "2. Budget review: nothing on the calendar; 1h still to come" in out and "3. Garden shed: nothing on the calendar" in out, "55: which got their hours; one still ahead isn't counted as had", out + err)
ok("What took the most of the rest: Incident bridge (6h)" in out, "55: what took them, and one shared word isn't a match", out)
rc, out, err = run(k, "kit-meetload", "three", "--week", "last", "--json", c)
ok(rc == 0 and out.startswith("No three were set"), "55: a week with none", out + err)

# ------------------------------------------------------------------ before you say yes (56)
put(k / "memory/context/roles.md", "- work: 10 a week: review, incident\n- writing: 4 a week: paper, chapter\n")
c = cal(k, [ev("Incident review", "2026-12-30", "09:00", "16:00", 4), ev("All hands", "2026-12-31", "09:00", "14:00", 40)])
rc, out, err = run(k, "kit-meetload", "before", "Chapter for the journal", "--takes", "3h", "--by", "2026-12-31", "--json", c)
ok(rc == 1 and "Open until then: 3h you can use, less 3h for 2 to-dos due, leaves nothing" in out and "Outline the bridge paper (2h, due 31-Dec-2026)" in out and "and that's still 1h short" in out,
   "56: what it would push out, and what's still short", out + err)
ok("File the county form" not in out and "draw from writing: 0m on this week's calendar of the 4h you set, 3h with this." in out, "56: never a firm one; the role it draws from", out)
rc, out, err = run(k, "kit-meetload", "before", "A chat", "--takes", "30m", "--by", "2027-01-08", "--json", c)
ok(rc == 0 and "It fits" in out and "Which role it draws from can't be told" in out, "56: one that fits, with no role guessed", out + err)

# ------------------------------------------------------------------ where the day went (58)
plan = [ev("Focus: paper", "2026-12-30", "09:00", "11:00", id="a"), ev("Gym", "2026-12-30", "12:00", "13:00", id="b"), ev("Reading", "2026-12-30", "15:00", "16:00", id="c"), ev("Planned call", "2026-12-30", "15:30", "16:00", 2, id="p")]
put(k / ".install/cache/calendar-2026-12-30.json", {"saved": "2026-12-30T06:45", "covers_from": "2026-12-30", "covers_to": "2026-12-30", "events": plan})
put(k / "quarter/given.json", {"days": {"2026-12-08": [{"title": "Focus: paper", "kind": "given", "minutes": 120}], "2026-11-08": [{"title": "Gym", "kind": "given", "minutes": 60}] }})
now = [ev("Urgent sync", "2026-12-30", "09:30", "10:30", 5, id="z"), ev("Gym", "2026-12-30", "12:00", "12:30", id="b"), plan[2], plan[3]]
rc, out, err = run(k, "kit-meetload", "went", "--keep", "--json", cal(k, now))
ok(rc == 0 and "09:00-11:00 Focus: paper: gone; Urgent sync is there now" in out and "Gym: cut to 30m" in out and "15:00-16:00 Reading: kept" in out, "58: each block and what became of it; a clash planned that morning took nothing", out + err)
ok("Given away most this month: Focus: paper, 2 of 2 times planned." in out and "2026-12-30" in (k / "quarter/given.json").read_text(encoding="utf-8"), "58: the one given away most, this month only", out)
rc, out, err = run(k, "kit-meetload", "went", "2026-12-20", "--json", cal(k, now))
ok(rc == 0 and out.startswith("No copy of the calendar was saved"), "58: a day with no plan to look at", out + err)
put(k / "quarter/given.json", {"days": {"2026-12-08": [{"title": "Focus: paper", "kind": "given", "minutes": 120}]}})
rc, out, err = run(k, "kit-wrap", "--calendar-json", cal(k, now))
ok(rc == 0 and "## Where the day went" in out and "- 09:00-11:00 Focus: paper: gone" in out and "2026-12-30" not in (k / "quarter/given.json").read_text(encoding="utf-8"), "58: the evening wrap says it, and keeps nothing when it only prints", out + err)
rc, out, err = run(k, "kit-wrap", "--write", "--calendar-json", cal(k, now))
texts = "".join(p.read_text(encoding="utf-8") for p in (k / "briefs").glob("eod-text*.txt"))
ok(rc == 0 and "2026-12-30" in (k / "quarter/given.json").read_text(encoding="utf-8") and texts and "Focus" not in texts, "58: --write keeps the day, and no short text names a block", texts + err)
rc, out, err = run(k, "kit-wrap", "--no-calendar")
ok(rc == 0 and "Where the day went" not in out, "58: nothing about it with the calendar left out", out + err)

# ------------------------------------------------------------------ a weekday counts from the day it was said (kit-threads' conflicts)
import kit_promises  # noqa: E402
ok(kit_promises.facts("By Friday", dt.date(2026, 11, 3))["dates"] == [dt.date(2026, 11, 6)], "Friday in a message of the 3rd is the 6th, whenever it's read", kit_promises.facts("By Friday", dt.date(2026, 11, 3)))

# ------------------------------------------------------------------ three things to stop (59)
k = kit("stop")
c = cal(k, [ev("Status sync", f"2026-12-{d:02d}", "10:00", "11:00", 8, recurring=True) for d in (1, 8, 15, 22)])
rc, out, err = run(k, "kit-meetload", "stop", "--json", c)
ok(rc == 0 and "A meeting: none stands out" in out and "A report: no part" in out and "A task: none that repeats" in out, "59: with no answers and no hours, it names nothing", out + err)
put(k / "meeting-worth.json", {"asked": {}, "answers": [{"key": "status sync", "title": "Status sync", "day": f"2026-12-{d:02d}", "answer": a, "minutes": 60, "note": ""} for d, a in ((1, "no"), (8, "no"), (15, "some"))]})
put(k / "upkeep.md", "| Task | Every | Months | Last done | Notes |\n|---|---|---|---|---|\n| Test the smoke alarms | 1 month |  | 01-Jan-2026 |  |\n| Polish the brass | 1 month |  | 01-Jul-2026 |  |\n")
rc, out, err = run(k, "kit-meetload", "stop", "--json", c)
ok("A meeting: Status sync. Why: 2 of your 3 answers called it not worth the time. It costs 4h in the last quarter." in out, "59: the meeting your own answers name, and its cost", out + err)
ok("A task: Polish the brass" in out and "smoke" not in out, "59: a safety check is never one to stop", out)

# ------------------------------------------------------------------ decisions before someone goes on leave (68)
k = kit("leave")
put(k / "threads/threads.json", {"requests": [{"id": 1, "what": "Which vendor for Atlas", "decides": "Dana Poe", "on": "2026-12-10", "links": [{"title": "Vendor choice", "with": "Lee", "said": "", "on": "2026-12-11"}], "closed": ""},
                                             {"id": 2, "what": "Old question", "decides": "Dana Poe", "on": "2026-11-10", "links": [], "closed": "2026-11-12"}]})
put(k / "QUEUE.md", "# Queue\n\n## Alex\n\n- [ ] **Sign the lease** waiting on Dana Poe since 15-Dec-2026\n- [ ] **Move the desk** waiting on Dan Ray since 15-Dec-2026\n")
c = cal(k, [dict(ev("Dana Poe: PTO", "2027-01-04", "", ""), start="2027-01-04", end="2027-01-08", all_day=True), dict(ev("Company holiday", "2027-01-01", "", ""), start="2027-01-01", end="2027-01-01", all_day=True)])
rc, out, err = run(k, "kit-timeoff", "before", "--json", c)
ok(rc == 0 and "Dana Poe, away from Mon 04-Jan-2027 to 08-Jan-2027, 5 days from now" in out and "Which vendor for Atlas\n    From kit-threads 1, asked 2026-12-10: Vendor choice, 2026-12-11" in out, "68: what only they settle, and where it came from", out + err)
ok("Sign the lease" in out and "Move the desk" not in out and "Old question" not in out and "Company" not in out, "68: not another Dan's, nor a closed one, nor a holiday", out)
rc, out, err = run(k, "kit-timeoff", "before", "Lee", "--json", c)
ok(rc == 0 and out.startswith("The calendar has no leave for Lee"), "68: nobody away", out + err)

# ------------------------------------------------------------------ when you'll both be there (49)
k = kit("where")
put(k / "memory/context/places.md", "## Places\n- Main office: main office, 100 Oak St\n- Annex: annex\n\n## Drives\n- Main office to Annex: 40\n")
mine = cal(k, [ev("Forum", "2027-01-05", "09:00", "10:00", 4, location="100 Oak St", my_response="accepted"), ev("Review", "2027-01-05", "11:00", "12:00", 4, location="Main office", my_response="accepted"),
               ev("Planning", "2027-01-04", "09:00", "09:30", 4, location="Main office", my_response="tentative"), ev("Planning, part two", "2027-01-04", "11:30", "12:00", 4, location="Main office", my_response="tentative")])
theirs = cal(k, [ev("Desk day", "2027-01-05", "08:00", "10:15", 2, location="Main office"), ev("Wrap", "2027-01-05", "11:30", "12:30", 2, location="Main office"), ev("Desk", "2027-01-04", "09:00", "09:30", 2, location="Main office"),
                 ev("Desk", "2027-01-04", "11:30", "12:00", 2, location="Main office")], "their.json")
rc, out, err = run(k, "kit-touch", "both", "Dana", "Poe", "--theirs", theirs, "--json", mine)
ok(rc == 0 and out.startswith("Next: Tue 05-Jan-2027, 10:15 to 11:00, at Main office.") and "04-Jan" not in out, "49: one place, both free, and never from a tentative one", out + err)
rc, out, err = run(k, "kit-touch", "both", "Dana", "--json", mine)
ok(rc == 0 and out.startswith("Nothing confirmed on your calendar"), "49: nothing to show", out + err)
mine = cal(k, [ev("Lunch with Dana", "2027-01-05", "12:00", "13:00", 1, location="Main office"), ev("Dana at Annex?", "2027-01-04", "12:00", "13:00", 1)])
rc, out, err = run(k, "kit-touch", "both", "Dana", "--json", mine)
ok("at Main office: Lunch with Dana. You're clear after it. Whether Dana is, your calendar can't say." in out and "04-Jan" not in out, "49: without their calendar, it doesn't say they're free; a place in a title isn't one", out + err)

# ------------------------------------------------------------------ the price of moving a meeting (61)
c = cal(k, [ev("Prep: Vendor review", "2027-01-05", "09:00", "10:00"), ev("Vendor review", "2027-01-05", "14:00", "15:00", 4, location="Main office"), ev("Site walk", "2027-01-04", "15:00", "16:00", 3, location="Annex"),
            ev("Lunch", "2027-01-06", "12:00", "13:00"), ev("Design hour", "2027-01-07", "13:00", "16:00", 3, location="Main office")])
rc, out, err = run(k, "kit-meetload", "moving", "Vendor review", "--to", "2027-01-04 14:00", "--to", "2027-01-06 10:00", "--json", c)
first, second = out.split("Wed 06-Jan-2027 10:00")[0], out.split("Wed 06-Jan-2027 10:00")[1]
ok(rc == 0 and "its preparation, Tue 05-Jan-2027 09:00 (1h), would come after it" in first and "the drive from Main office to Annex (40m) would be 50m short" in first, "61: preparation and the drive", out + err)
ok("can't see whether it's free" in second and "drive" not in second.split("The least")[0] and "The least to undo: Wed 06-Jan-2027 10:00." in out, "61: the room has to be asked for again; the cheaper slot", out)
rc, out, err = run(k, "kit-meetload", "moving", "Vendor review", "--to", "2027-01-07 14:00", "--json", c)
ok("booked for the old time; you have it then for Design hour" in out, "61: a room you already have then", out + err)
rc, out, err = run(k, "kit-meetload", "moving", "Lunch", "--to", "2027-01-07 12:00", "--json", c)
ok(rc == 0 and "pushes nothing aside that Kit can see" in out, "61: nothing in the way", out + err)

# ------------------------------------------------------------------ a week across two time zones (66)
c = cal(k, [ev("Team call", "2027-03-15", "09:00", "10:00", 4), ev("Dinner", "2027-03-11", "18:00", "19:00")])
rc, out, err = run(k, "kit-meetload", "zones", "--home", "America/New_York", "--away", "America/Phoenix from 2027-03-12 14:00 to 2027-03-16 09:00", "--week", "2027-03-08", "--json", c, TZ="America/New_York")
ok(rc == 0 and "16:00 ** your clock changes: 16:00 at New York is 14:00 in Phoenix, 2h behind home" in out and "Sun 14-Mar-2027, Phoenix: 3h behind home" in out and "the clocks go forward 1h in New York" in out,
   "66: the moment it changes, and the gap that grows when only home's clocks move", out + err)
rc, out, err = run(k, "kit-meetload", "zones", "--home", "America/New_York", "--away", "America/Phoenix from 2027-03-12 14:00 to 2027-03-16 09:00", "--week", "2027-03-15", "--json", c, TZ="America/New_York")
if os.name != "nt":                                              # Windows doesn't take its zone from TZ
    ok("09:00 Team call: 06:00 in Phoenix, early or late there" in out, "66: a call at an odd hour there", out + err)
ok("12:00 ** you leave Phoenix: 09:00 there is 12:00 at New York, and you're back on New York time" in out, "66: and when it's over", out)
rc, out, err = run(k, "kit-meetload", "zones", "--away", "Nowhere/Town from 2027-03-12 14:00 to 2027-03-16 09:00", "--json", c)
ok(rc == 1 and "no time zone" in err or "can't look up" in err, "66: a zone it doesn't know isn't guessed", out + err)

# ================================================================== meetings and calls
# ------------------------------------------------------------------ office hours (52)
k = kit("calls", library=True)
rc, out, err = run(k, "kit-meetprep", "office")
ok(rc == 0 and out.strip() == "Nothing is waiting for office hours.", "52: nothing to show", out + err)
run(k, "kit-meetprep", "office", "add", "Dana", "Firewall change process", "--minutes", "15")
run(k, "kit-meetprep", "office", "add", "Sam", "My review rating", "--minutes", "20", "--private")
rc, out, err = run(k, "kit-meetprep", "office", "add", "Lee", "The firewall change form")
ok(rc == 0 and "Like Dana's: Firewall change process." in out, "52: a like one is said as it's added", out + err)
rc, out, err = run(k, "kit-meetprep", "office", "--for", "40")
ok("Together, 25m (Dana, Lee):" in out and "On their own" in out and "2. Sam: My review rating (20m)" in out and "That's 5m more than 40m." in out, "52: like ones together, the private one apart, and the time", out + err)
rc, out, err = run(k, "kit-meetprep", "office", "--sheet")
ok("private (20m)" in out and "Sam" not in out and "rating" not in out, "52: the sheet to share names no private one", out + err)

# ------------------------------------------------------------------ the same topic, a third time (53)
m = TMP / "calls/lib/artifacts/atlas/meetings"
for day, more in (("2026-11-03", "- Backup vendor choice: waiting for the price from procurement.\n- Desk moves\n"), ("2026-11-17", "- Backup vendor choice\n- Badge printer lease\n"), ("2026-12-01", "- Choice of backup vendor: no owner for the test.\n- Badge printer lease\n"),
                  ("2026-12-08", "- Badge printer lease: waiting for legal.\n")):
    put(m / f"{day}-weekly.md", f"# Atlas weekly\n\n## Agenda\n\n{more}\n## Decisions\n\n" + ("- Renew the badge printer lease for a year.\n" if day == "2026-12-08" else "- Backup vendor choice deferred.\n" if day == "2026-11-17" else "None\n"))
rc, out, err = run(k, "kit-meetprep", "third")
ok(rc == 0 and "atlas: Backup vendor choice, on 3 meetings with no decision." in out and "03-Nov-2026: missing: Backup vendor choice: waiting for the price from procurement." in out
   and "17-Nov-2026: the minutes don't say what was missing" in out and "no owner for the test" in out, "53: three times, with what each said was missing; \"deferred\" isn't a decision", out + err)
ok("printer" not in out, "53: one that was decided at the third isn't on it", out)
rc, out, err = run(k, "kit-meetprep", "third", "--meetings", "4")
ok(rc == 0 and out.startswith("No topic was on 4 meetings"), "53: nothing to show", out + err)

# ------------------------------------------------------------------ where you were when the phone rang (54)
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def word(p, mark=True):
    def para(text, style="", at=False):
        return "<w:p>" + (f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else "") + f"<w:r><w:t>{text}</w:t></w:r>" + ('<w:bookmarkStart w:id="0" w:name="_GoBack"/><w:bookmarkEnd w:id="0"/>' if at else "") + "</w:p>"
    p.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("word/styles.xml", f'<w:styles {NS}><w:style w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>')
        z.writestr("word/document.xml", f"<w:document {NS}><w:body>" + para("Scope", "Heading1") + para("All sites.") + para("Recovery", "Heading1") + para("The standby takes over within", at=mark) + para("Costs", "Heading1") + para("To follow.") + "</w:body></w:document>")
    return p


old = put(k / "docs/old.md", "# Old\n\nDone here.\n")
os.utime(str(old), (1, 1))
word(k / "docs/design.docx")
rc, out, err = run(k, "kit-touch", "rang", "--in", k / "docs")
ok(rc == 0 and 'You were in design.docx, "Recovery", at "...The standby takes over within"; next came "Costs".' in out and "as Word saved it" in out, "54: the newest document, its section, and what came next", out + err)
rc, out, err = run(k, "kit-touch", "rang", word(k / "docs/none.docx", False))
ok(rc == 0 and "doesn't show where in it you were" in out, "54: a document with no mark isn't guessed", out + err)
rc, out, err = run(k, "kit-touch", "rang", put(k / "two.md", "# A\n\nThis one breaks off\n\n# B\n\nAnd so does this\n"))
ok("doesn't show where" in out, "54: two places that fit is no place", out + err)

# ------------------------------------------------------------------ a call that was cut off (64), and how a name sounds (65)
agenda = put(k / "agenda.md", "# Roof repair\n\n1. The leak ~5m\n2. The quote ~10m\n3. When to start ~5m\n")
rc, out, err = run(k, "kit-touch", "say", "Siobhán Ó Dálaigh", "shi-VAWN oh DAW-lee")
rc, out, err = run(k, "kit-touch", "cut", "Siobhán Ó Dálaigh", "--agenda", agenda, "--at", "2", "--open", "Does the price include the gutters?")
ok(rc == 0, "64: a cut-off call is kept", out + err)
rc, out, err = run(k, "kit-touch", "resume", "Siobhán Ó Dálaigh")
ok("you'd reached 2 of 3, The quote." in out and "Start with: Does the price include the gutters?" in out and "Then: When to start (5m as planned)." in out and "Say Siobhán Ó Dálaigh: shi-VAWN" in out, "64: the second call starts there, with the name's sound", out + err)
rc, out, err = run(k, "kit-touch", "cut", "Pat Hale", "--agenda", agenda, "--at", "4")
ok(rc == 1 and "at" in err, "64: a point the agenda doesn't have", out + err)
rc, out, err = run(k, "kit-touch", "resume", "Kim")
ok(rc == 1 and "no call with Kim was cut off" in err, "64: nobody by that name", out + err)
rc, out, err = run(k, "kit-touch", "say", "Siobhan")
ok(rc == 0 and "hasn't given you one, and Kit doesn't guess" in out, "65: another Siobhan isn't given this one's", out + err)
run(k, "kit-touch", "say", "\u674e\u660e", "lee ming")
rc, out, err = run(k, "kit-touch", "say", "\u738b\u82b3")
ok("doesn't guess" in out, "65: two names with no Latin letters aren't one", out + err)
rc, out, err = run(k, "kit-touch", "intro", "Siobhán Ó Dálaigh", "Pat Hale", "--why", "Both restore old houses")
ok(rc == 0 and "  Say Siobhán Ó Dálaigh: shi-VAWN oh DAW-lee" in out and "Say Pat" not in out, "65: shown before an introduction", out + err)

# ================================================================== reading and waiting
# ------------------------------------------------------------------ a brief by listening time (48)
k = kit("audio")
put(k / "briefs/latest-text-personal.txt", "Kit \u00b7 Wed 30-Dec\nPersonal to-dos: 2 overdue\nThe porch quote needs a decision today\n")
long_ones = "".join(f"- [ ] **Sort box number {n} in the garage, label what is in it, and carry it up to the loft before the weekend visitors come**: due 30-Dec-2026\n" for n in range(1, 31))
put(k / "QUEUE.md", f"# Queue\n\n## Alex\n\n{long_ones}- [ ] **Decide on the school**: due 08-Jan-2027\n- [ ] **Choose the firewall** [work]: due 30-Dec-2026\n\n## Kit\n")
rc, out, err = run(k, "kit-audio-brief", "--script", "--minutes", "2", "--named")
says, left = (out + "Left out,").split("Left out,")[:2]
ok(rc == 0 and says.index("The porch quote") < says.index("To decide: Decide on the school") < says.index("Due today: Sort box number 1 "), "48: the decisions come first", out + err)
ok(200 < len(says.split()) <= 340 and "Due today: Sort box number 30" in left and "didn't fit" in says, "48: two minutes is two minutes, and what was left out is listed", (len(says.split()), out))
ok("firewall" not in out, "48: work is never spoken", out)
rc, out, err = run(k, "kit-audio-brief", "--script", "--minutes", "10", "--named")
ok("Left out" not in out and "Sort box number 30" in out, "48: with room, nothing is left out", out + err)
rc, out, err = run(k, "kit-audio-brief", "--script", "--minutes", "5", "--counts")
ok("1 to-do is waiting for a decision." in out and "school" not in out, "48: counts still name no to-do", out + err)
put(k / "QUEUE.md", "# Queue\n\n## Alex\n\n## Kit\n")
put(k / "briefs/latest-text-personal.txt", "Kit \u00b7 Wed 30-Dec\nNothing today\n")
rc, out, err = run(k, "kit-audio-brief", "--script", "--minutes", "2")
ok(rc == 0 and "Nothing is waiting for a decision" in out, "48: nothing to show", out + err)

# ------------------------------------------------------------------ a reading queue for a poor connection (62)
k = kit("queue")
put(k / "QUEUE.md", "# Queue\n\n## Alex\n\n- [ ] **Decide the boiler replacement**: due 05-Jan-2027\n- [ ] **Read the club minutes**: due 02-Jan-2027\n\n## Kit\n")
put(k / "reading/pace.json", {"rows": [{"id": 1, "kind": "report", "words": 2000, "minutes": 20, "what": "", "on": "2026-12-01"}]})
put(k / "docs/club-minutes.md", "# Club minutes\n\n" + "word " * 1500)
put(k / "docs/options-boiler-replacement.md", "# Options\n\nSee https://example.com/a\n\n" + "word " * 3000)
put(k / "docs/.Long lease.pdf.icloud", "x")
rc, out, err = run(k, "kit-offline", "queue", "--in", k / "docs", "--for", "40m")
ok(rc == 0 and '1. options-boiler-replacement.md, about 30m: for "Decide the boiler replacement", due 05-Jan-2027 (1 link in it won\'t open)' in out, "62: the one a decision rests on first, at your own pace", out + err)
ok("If there's time left:\n- club-minutes.md, about 15m: no decision" in out and "Won't be there:\n- Long lease.pdf: it's only in iCloud" in out, "62: what doesn't fit, and what won't open", out)
rc, out, err = run(k, "kit-offline", "queue", "--in", k / "briefs", "--for", "40m")
ok(rc == 1 and "no folder" in err, "62: no folder", out + err)
(k / "empty").mkdir()
rc, out, err = run(k, "kit-offline", "queue", "--in", k / "empty", "--for", "40m")
ok(rc == 0 and "0 documents" in out, "62: nothing to show", out + err)

# ------------------------------------------------------------------ waiting on something in the mail (67)
k = kit("parcel")
put(k / "QUEUE.md", "# Queue\n\n## Alex\n\n- [ ] **Fit the porch light**: due 04-Jan-2027\n- [ ] **Test the hall sensor**: due 20-Jan-2027\n\n## Kit\n")
rc, out, err = run(k, "kit-errands", "parcel")
ok(rc == 0 and out.startswith("Nothing is on its way"), "67: nothing to show", out + err)
rc, out, err = run(k, "kit-errands", "parcel", "Wiring kit", "--due", "2027-01-02", "--for", "Fit the porch light; Test the hall sensor", "--meanwhile", "Paint the porch")
ok(rc == 0 and "Fit the porch light (due 04-Jan-2027, still all right)" in out, "67: a parcel and its jobs", out + err)
rc, out, err = run(k, "kit-errands", "parcel", "1", "slips", "2027-01-08")
ok('"Fit the porch light" is due 04-Jan-2027, before it comes' in out and "Test the hall sensor (due 20-Jan-2027, still all right)" in out and "can go on without it: Paint the porch" in out and "it was 02-Jan-2027" in out, "67: what's late when it slips, and what can go on", out + err)
rc, out, err = run(k, "kit-errands", "parcel", KIT_TODAY="2027-01-10", KIT_NOW="2027-01-10T09:00:00")
ok("2 days late" in out, "67: one that hasn't come says how late", out + err)
rc, out, err = run(k, "kit-errands", "parcel", "1", "came")
ok(rc == 0 and "Free to start: Fit the porch light; Test the hall sensor." in out and json.loads((k / "errands.json").read_text(encoding="utf-8"))["parcels"] == [], "67: it came", out + err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(bool(fails))
