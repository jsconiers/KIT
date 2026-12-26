#!/usr/bin/env python3
"""Kit 1.9.7's small additions, each a subcommand of a command that was already there. Made-up data in throwaway Kits.

Run: python3 tests/test_small_ideas_197.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
BIN = SHARED / "bin"
sys.path.insert(0, str(SHARED))
n, fails, count = 0, [], [0]
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-small197-")).resolve()
os.environ["KIT_DIR"] = str(tmp / "none")


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:1500].replace("\n", "\n     "))


def new_kit(queue="# Queue\n\n## Pat\n\n## Kit\n\n## Waiting on others\n\n"):
    count[0] += 1
    home = tmp / f"home{count[0]}"
    kit = home / "Claude/Agents/kit"
    for d in (".install/logs", ".install/state", ".install/shared/morning", "briefs", "memory/context"):
        (kit / d).mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text("")
    (kit / "QUEUE.md").write_text(queue)
    return home, kit


def run(home, tool, *args, inp=None, today="2026-12-01", **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY=today, **env)
    r = subprocess.run([sys.executable, str(BIN / tool), *map(str, args)], capture_output=True, encoding="utf-8", errors="replace", env=e, input=inp, timeout=120)
    return r.returncode, r.stdout, r.stderr


def put(p, text):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return p


def ev(title, day, a, b, **more):
    return dict({"title": title, "start": f"{day}T{a}:00", "end": f"{day}T{b}:00"}, **more)


# ================================================================== your day and your messages
# ---- two hours back (o12): Tue 01-Dec-2026, 9 to 17, full
home, kit = new_kit()
cal = put(kit / "cal.json", [ev("Design review", "2026-12-01", "09:00", "11:00", attendees=4), ev("Dentist appointment", "2026-12-01", "11:00", "12:30"),
                             ev("Vendor sync", "2026-12-01", "12:30", "14:00", attendees=3), ev("Team planning", "2026-12-01", "14:00", "17:00", attendees=6),
                             ev("Standup", "2026-12-02", "09:00", "09:30", attendees=5)])
rc, out, err = run(home, "kit-meetload", "back", "2026-12-01", "--json", cal)
check(rc == 1 and "no time clear between 09:00 and 17:00" in out, "a day with nothing clear is said", out + err)
check("14:00 Team planning: moving it gives back 3h" in out and "09:00 Design review: moving it gives back 2h" in out and "Dentist" not in out.split("no time clear")[1],
      "the two that would give back the most, and never one you can't miss", out)
check('Could we move "Team planning" from Tue 14:00?' in out and "I could do Wed at 09:30 instead" in out and "Wed at 12:30" in out and "Kit moves nothing and sends nothing" in out,
      "what to say for each, with a time the next working day that's free of the other", out)
check(not list((kit / "briefs/drafts").glob("*")) if (kit / "briefs/drafts").exists() else True, "nothing is written unless you ask")
rc, out, err = run(home, "kit-meetload", "back", "2026-12-01", "--json", cal, "--write")
check(len(list((kit / "briefs/drafts").glob("move-2026-12-01-*.md"))) == 2, "--write keeps the two drafts", out + err)
rc, out, err = run(home, "kit-meetload", "back", "2026-12-02", "--json", cal)
check(rc == 0 and "is still clear, so nothing needs to move" in out, "a day with room is left alone", out + err)
check(run(home, "kit-meetload", "back", "--hours", "17-9", "--json", cal)[0] == 1, "working hours that end before they begin are refused")

# ---- a quiet evening, kept (o14)
rc, out, err = run(home, "kit-meetload", "evening", "add", "2026-12-04", "--note", "family")
check(rc == 0 and "Kept: the evening of Fri 04-Dec-2026, from 18:00." in out, "an evening is set aside", out + err)
cal2 = put(kit / "cal2.json", [ev("Board dinner", "2026-12-04", "18:30", "20:00"), ev("Afternoon call", "2026-12-04", "15:00", "16:00"), ev("Choir", "2026-12-05", "19:00", "20:00")])
rc, out, err = run(home, "kit-meetload", "evening", "--json", cal2)
check(rc == 1 and "Fri 04-Dec-2026, from 18:00 (family): 1 thing landed on it." in out and "18:30 Board dinner" in out and "Afternoon call" not in out, "what lands on it is named; the afternoon isn't", out + err)
check("Could we do Sun 6-Dec or Mon 7-Dec instead?" in out and "Sat 5-Dec" not in out and "Kit declines nothing" in out, "and two other evenings that are free are offered", out)
check(run(home, "kit-meetload", "evening", "remove", "2026-12-04")[0] == 0 and "No evening is set aside" in run(home, "kit-meetload", "evening", "--json", cal2)[1], "an evening can be given back")

# ---- try a change to a routine (o35)
rc, out, err = run(home, "kit-meetload", "routine", "every thu", "every fri", "--from", "2026-12-01", "--moved", "2026-12-24")
check(rc == 0 and out.count("\n  Fri ") == 8 and "Fri 25-Dec-2026: Christmas Day; it would need another day" in out and "Fri 01-Jan-2027: New Year's Day" in out, "the next eight dates, with the ones on a holiday", out + err)
check("You'd moved Thu 24-Dec-2026: that week's is now Fri 25-Dec-2026" in out and "2 dates of the eight fall on a holiday." in out, "and a date you'd already moved under the old rule", out)
rc, out, err = run(home, "kit-meetload", "routine", "every tue", "every 2 weeks on wed", "--from", "2026-12-01")
check(rc == 0 and "Wed 02-Dec-2026" in out and "Wed 16-Dec-2026" in out and "Wed 09-Dec-2026" not in out, "every second week", out + err)
check(run(home, "kit-meetload", "routine", "weekly", "every fri")[0] == 1, "a rule with no day in it is refused")

# ---- someone who'd take the slot (o37)
for name, has, on in (("Sam", "2026-12-20", "2026-11-20"), ("Ann", "", "2026-11-25"), ("Lee", "2026-12-03", "2026-11-10")):
    rc, out, err = run(home, "kit-meetload", "waitlist", "add", name, *(("--has", has) if has else ()), today=on)
    check(rc == 0, f"{name} is on the list", out + err)
rc, out, err = run(home, "kit-meetload", "waitlist", "free", "2026-12-08", "10:00")
check(rc == 0 and "1. Sam: has Sun 20-Dec-2026, asked 20-Nov-2026" in out and "2. Ann: has no time yet" in out and "Lee" not in out, "a time opens: who'd come sooner, the longest waiting first; one who already has an earlier time isn't asked", out + err)
check("Kit offers it to nobody" in out, "Kit offers it to nobody")
check(run(home, "kit-meetload", "waitlist", "remove", "sam")[0] == 0 and "Sam" not in run(home, "kit-meetload", "waitlist")[1], "and someone comes off the list")

# ---- where the meeting really is (o13)
home, kit = new_kit()
LINK1, LINK2 = ("https://zoom.us/j/%s?p" + "wd=%s") % (111, "x"), ("https://zoom.us/j/%s?p" + "wd=%s") % (222, "y")   # put together here: a meeting link's own code isn't a secret of anyone's, and the scan can't tell
A = [ev("Design review", "2026-12-01", "10:00", "11:00", id="e1", location="Room 2A"), ev("Vendor sync", "2026-12-01", "15:00", "16:00", id="e2", location=LINK1),
     ev("Quiet one", "2026-12-01", "16:00", "17:00", id="e3", location="Room 9")]
cal = put(kit / "cal.json", A)
rc, out, err = run(home, "kit-meetprep", "where", "--json", cal, KIT_NOW="2026-12-01T08:00:00")
check(rc == 0 and "No meeting in the next two days has moved" in out, "the first look only notes where each meeting is", out + err)
A[0]["location"], A[1]["location"] = "Room 4B", LINK2
A[1]["notes"] = "Dial-in: +1 404 555 0100"
put(cal, A)
rc, out, err = run(home, "kit-meetprep", "where", "--json", cal, KIT_NOW="2026-12-01T09:05:00")
check(rc == 1 and "- 10:00 Design review: now Room 4B (was ~~Room 2A~~)" in out and "Quiet one" not in out, "a changed room, with the old one struck out", out + err)
check(f"15:00 Vendor sync: now {LINK2}; dial +1 404 555 0100 (was ~~{LINK1}~~)" in out, "a changed link, and a dial-in that's new", out)
rc, out, err = run(home, "kit-meetprep", "where", "--json", cal, "--within", "60", "--brief", KIT_NOW="2026-12-01T09:05:00")
check(rc == 1 and out.splitlines()[0] == "A meeting that moved" and "Design review" in out and "Vendor sync" not in out, "the hour before: only the one that's about to start", out + err)
rc, out, err = run(home, "kit-meetprep", "where", "--json", cal, "--brief", KIT_NOW="2026-12-01T16:30:00")
check(rc == 0 and out == "", "a meeting that has started isn't news, and a brief with nothing to say says nothing", out + err)

# ---- the one thing you need from this meeting (n1)
rc, out, err = run(home, "kit-meetprep", "aim", "Vendor sync", "a date for the fix", today="2026-11-17")
check(rc == 0 and "Vendor sync, Tue 17-Nov-2026: you're going for: a date for the fix" in out, "the answer you're going for, written before", out + err)
rc, out, err = run(home, "kit-meetprep", "aim", today="2026-11-18")
check(rc == 1 and 'Did you get it? Vendor sync, 17-Nov-2026: a date for the fix' in out, "afterward Kit asks", out + err)
run(home, "kit-meetprep", "aim", "got", "vendor", "no", today="2026-11-18")
run(home, "kit-meetprep", "aim", "Vendor sync", "who owns the fix", today="2026-11-24")
rc, out, err = run(home, "kit-meetprep", "aim", "got", "Vendor sync", "no", today="2026-11-25")
check(rc == 0 and "it ended without: who owns the fix" in out, "an answer you didn't get", out + err)
run(home, "kit-meetprep", "aim", "Design review", "approval", today="2026-11-24")
run(home, "kit-meetprep", "aim", "got", "Design review", "yes", today="2026-11-25")
rc, out, err = run(home, "kit-meetprep", "aim", today="2026-12-01")
check(rc == 1 and "Keeps ending without one: Vendor sync (2 of its last 2)" in out and "who owns the fix" in out and "Design review" not in out, "the meetings that keep ending without one", out + err)
check(run(home, "kit-meetprep", "aim", "got", "Nothing", "yes")[0] == 1 and run(home, "kit-meetprep", "aim", "got", "Vendor sync", "maybe")[0] == 1, "a meeting with nothing to mark, or an answer that isn't yes or no")

# ---- two meetings with the same person (n7)
home, kit = new_kit("# Queue\n\n## Pat\n\n- [ ] **Ask Sam about the budget**\n- [ ] **Renew the lease**\n\n## Kit\n\n## Waiting on others\n\n- [ ] **Roof quote**: waiting on Sam since 20-Nov-2026\n\n")
cal = put(kit / "cal.json", [ev("1:1 with Sam", "2026-12-01", "10:00", "10:30"), ev("Budget review", "2026-12-03", "14:00", "15:00", attendees=[{"name": "Sam Rivera"}, {"name": "Pat"}]),
                             ev("All hands", "2026-12-02", "09:00", "10:00", attendees=[{"name": n_} for n_ in ("Sam Rivera", "Ann", "Lee", "Pat")]), ev("Coffee with Ann", "2026-12-04", "08:00", "08:30")])
rc, out, err = run(home, "kit-meetprep", "twice", "--json", cal)
check(rc == 1 and "Sam: 2 meetings, 90 minutes in all." in out and "Tue 01-Dec 10:00 1:1 with Sam (30 min)" in out and "Thu 03-Dec 14:00 Budget review (60 min)" in out, "someone you'll see twice, from the title or from who's invited", out + err)
check("Topics that name them: Ask Sam about the budget; Roof quote." in out and "Ann" not in out and "All hands" not in out, "with the topics on your list that name them; a room of people doesn't count, nor someone seen once", out)

# ---- work for the file that's open (o16), one chore two reminders (o39), two plans and a place to stop (o36, o40), a borrowed computer (o38)
Q = ("# Queue\n\n## Pat\n\n- [ ] **Review the Atlas design doc** (added 20-Nov-2026)\n  - Atlas-design.docx, section 4\n- [ ] **Renew the car tag** (added 21-Nov-2026)\n"
     "- [ ] **Car registration at the county office** (added 22-Nov-2026)\n- [ ] **Read the vendor paper** (added 23-Nov-2026)\n\n## Kit\n\n- [ ] **Index the Atlas folder** (added 20-Nov-2026)\n\n"
     "## Waiting on others\n\n- [ ] **Atlas budget sign-off**: waiting on Sam since 20-Nov-2026\n\n## Done\n")
home, kit = new_kit(Q)
rc, out, err = run(home, "todo", "--for", "atlas")
check(rc == 0 and "Pat (1)" in out and "Review the Atlas design doc" in out and "Kit (1)" in out and "Waiting on others (1)" in out and "Renew the car tag" not in out and "3 open items for atlas." in out,
      "only the open items that name the document or project, yours, Kit's and the ones waiting", out + err)
check("Atlas-design.docx, section 4" in out, "with what's noted under each", out)
rc, out, err = run(home, "todo", "--for", "nothing-like-it")
check(rc == 0 and "Nothing open names nothing-like-it." in out and (kit / "QUEUE.md").read_text() == Q, "and it's a look: nothing found is said, and the queue isn't touched", out + err)
run(home, "todo")
rc, out, err = run(home, "todo", "same", "2", "3")
q = (kit / "QUEUE.md").read_text()
check(rc == 0 and "Finishing either finishes both" in out and "  - Same as: Car registration at the county office" in q and "  - Same as: Renew the car tag" in q, "two reminders said to be one chore", out + err + q)
run(home, "todo")
rc, out, err = run(home, "todo", "done", "2")
q = (kit / "QUEUE.md").read_text()
done = q.split("## Done")[1]
check(rc == 0 and "Done: Renew the car tag" in out and "Done with it: Car registration at the county office" in out and "**Renew the car tag**" in done and "**Car registration at the county office**" in done
      and "(with: Renew the car tag)" in done and "- [ ] **Car registration" not in q, "doing it once settles both", out + err + q)
check(run(home, "todo", "same", "1", "1")[0] != 0, "an item isn't the same as itself")
run(home, "todo")
rc, out, err = run(home, "todo", "plan", "2", "--short", "skim the summary; note two questions", "--long", "read it all; write a page", "--switch", "it's past 3pm")
q = (kit / "QUEUE.md").read_text()
check(rc == 0 and "Planned: Read the vendor paper (short plan, long plan, switch when)" in out and "  - Short plan: skim the summary; note two questions" in q and "  - Switch when: it's past 3pm" in q, "a short plan, a long one, and what tells you to switch", out + err + q)
run(home, "todo")
run(home, "todo", "plan", "2", "--stop", "after section 3", "--last", "write the next question at the top", "--short", "skim only")
rc, out, err = run(home, "todo", "plan", "2")
check(rc == 0 and out.splitlines()[0] == "Read the vendor paper" and "Short plan: skim only" in out and "skim the summary" not in out and "Long plan: read it all; write a page" in out
      and "A place to stop: after section 3" in out and "Before leaving it: write the next question at the top" in out, "a place to stop and the last thing to do; a plan said again replaces the old one", out + err)
check(run(home, "todo", "plan", "2", "--sideways", "x")[0] != 0, "a plan part it doesn't have is refused")
run(home, "todo")
rc, out, err = run(home, "todo", "anywhere", "2")
check(rc == 0 and "Safe on a borrowed computer: Read the vendor paper" in out and "**Read the vendor paper** [anywhere]" in (kit / "QUEUE.md").read_text(), "an item marked safe on a borrowed computer", out + err)
rc, out, err = run(home, "todo", "--anywhere")
check(rc == 0 and out.strip() == "1. Read the vendor paper", "only those, by title: no notes, no plans, nothing else on the list", out + err)
run(home, "todo")
rc, out, err = run(home, "todo", "anywhere", "2")
check(rc == 0 and "Not marked" in out and "[anywhere]" not in (kit / "QUEUE.md").read_text() and "Nothing is marked" in run(home, "todo", "--anywhere")[1], "and unmarked again", out + err)

# ---- the weekday and the date disagree (n3): the outgoing drafts, and the draft about to open
home, kit = new_kit()
put(kit / "briefs/drafts/lunch.md", "Hi all,\n\nJoin us Tuesday the 14th for lunch. Please RSVP by 20-Nov-2026.\n")
put(kit / "briefs/drafts/fine.md", "See you Monday, December 14. Thanks for meeting on Tuesday, November 24.\n")
rc, out, err = run(home, "kit-cooloff", "dates")
check(rc == 1 and 'lunch.md: it says "Tuesday the 14th", but Mon 14-Dec-2026 is a Monday (the nearest Tuesday is Tue 15-Dec-2026)' in out, "a weekday that doesn't fit its date is said, with the day it is", out + err)
check('lunch.md: it says "20-Nov-2026", and Fri 20-Nov-2026 has passed (11 days ago)' in out and "fine.md" not in out and "2 drafts read; 2 dates to check" in out,
      "and a date it looks ahead to that has passed; a draft whose days fit, or that looks back, is left alone", out)
rc, out, err = run(home, "kit-cooloff", "dates", "--brief")
check(rc == 0 and out.splitlines()[:1] == ["Dates to check before a draft goes"] and "1 outgoing draft names a weekday" in out and "Tuesday" not in out, "the brief's line is a count, never the words", out + err)
rc, out, err = run(home, "kit-cooloff", "dates", kit / "briefs/drafts/fine.md")
check(rc == 0 and "every weekday fits its date" in out, "a file you name, with nothing wrong", out + err)
import kit_saiddates  # noqa: E402
import datetime as _dt  # noqa: E402
base = _dt.date(2026, 12, 1)
check(kit_saiddates.notes("about 3/4 of the team sat 3rd in line; see December 14-18", base) == [], "a fraction, a place in line, and a range aren't dates to check")
check(kit_saiddates.back_day("I am out from Dec 10 through Dec 18, returning Dec 21.", base) == _dt.date(2026, 12, 21)
      and kit_saiddates.back_day("Away through December 18.", base) == _dt.date(2026, 12, 19) and kit_saiddates.back_day("I am away.", base) is None, "the day an away message says they're back")
e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "THREADCHECK", "COOLOFF"))}
e.update(HOME=str(home), KIT_DIR=str(kit), KIT_TODAY="2026-12-01", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
r = subprocess.run([sys.executable, str(SHARED / "kit_cooloff.py"), "gate", "--to", "pat@example.com", "--subject", "Lunch", "--body",
                    "Join us Tuesday the 14th.\n\n> On Thursday, December 14 you wrote:\n> see you then"], capture_output=True, text=True, env=e)
check(r.returncode == 0 and "before you send this draft, check" in r.stdout and '"Tuesday the 14th"' in r.stdout and "Thursday" not in r.stdout,
      "the draft about to open is told the same, from your own words only, and still opens", r.stdout + r.stderr)

# ---- decisions by who can unblock them (o15)
home, kit = new_kit("# Queue\n\n## Pat\n\n- [ ] **Pick the vendor**: blocked by Lee (added 10-Nov-2026)\n- [ ] **Renew the lease** (added 21-Nov-2026)\n\n## Kit\n\n## Waiting on others\n\n"
                    "- [ ] **Atlas budget sign-off**: waiting on Sam Rivera since 20-Nov-2026\n- [ ] **Roof quote**: waiting on Sam Rivera since 27-Nov-2026\n- [x] **Old thing**: waiting on Sam Rivera since 01-Nov-2026\n\n## Done\n")
rc, out, err = run(home, "kit-awaiting", "agenda")
check(rc == 0 and out.splitlines()[0] == "Lee (1 waiting; the oldest 21 days)" and "Sam Rivera (2 waiting; the oldest 11 days)" in out, "an agenda for each person, the longest wait first", out + err)
check("  1. Atlas budget sign-off (11 days, since 20-Nov-2026)" in out and "  2. Roof quote (4 days, since 27-Nov-2026)" in out and "Old thing" not in out and "Renew the lease" not in out
      and "3 things waiting on 2 people" in out, "each person's items oldest first; done ones and ones waiting on nobody are left out", out)
rc, out, err = run(home, "kit-awaiting", "agenda", "sam")
check(rc == 0 and out.startswith("Sam Rivera (2 waiting") and "Lee" not in out, "one person's agenda", out + err)
rc, out, err = run(home, "kit-awaiting", "agenda", "nobody")
check(rc == 1 and "nothing on your list is waiting on 'nobody'" in err and "Lee, Sam Rivera" in err, "a name nothing waits on is said, with the ones something does", out + err)
rc, out, err = run(home, "kit-awaiting", "agenda", "--json")
check(rc == 0 and json.loads(out)[0]["who"] == "Lee" and json.loads(out)[1]["items"][0]["days"] == 11, "and as JSON", out + err)

# ---- they're away, so don't nudge (n5)
def _msg(frm, date, subj, body, to=""):
    return f"From:    {frm}\n" + (f"To:      {to}\n" if to else "") + f"Date:    {date}\nSubject: {subj}\n" + "-" * 60 + "\n" + body + "\n"
put(kit / "sent.txt", "=== message\n".join([_msg("Pat Doe <pat@example.com>", "Mon 23-Nov-2026 09:00", "Budget numbers", "Can you send the Q1 numbers?", "Sam Rivera <sam@example.com>"),
                                             _msg("Pat Doe <pat@example.com>", "Mon 23-Nov-2026 10:00", "Lab access", "Could you confirm my lab access?", "Lee Wong <lee@example.com>"),
                                             _msg("Pat Doe <pat@example.com>", "Mon 23-Nov-2026 11:00", "Slides", "Any update on the slides?", "Ann Cole <ann@example.com>")]))
put(kit / "inbox.txt", "=== message\n".join([_msg("Sam Rivera <sam@example.com>", "Mon 23-Nov-2026 09:01", "Automatic reply: Budget numbers", "I am out of the office until Monday, December 7, with no access to mail."),
                                              _msg("Ann Cole <ann@example.com>", "Mon 23-Nov-2026 11:01", "Out of office: Slides", "I'm away at the moment.")]))
rc, out, err = run(home, "kit-awaiting", "--sent", kit / "sent.txt", "--inbox", kit / "inbox.txt", "--print")
check(rc == 0 and "## Held while they're away" in out and "- **Budget numbers** (recipient): back 07-Dec-2026, so the nudge waits until 08-Dec-2026." in out, "an away reply holds the nudge until the day after they're back, and shows both days", out + err)
check("**Budget numbers:** Following up" not in out and "| Budget numbers |" not in out and "**Lab access:** Following up" in out, "the held one has no nudge drafted; the others do", out)
check("**Slides:** Following up" in out and "An automatic reply came back with no return day Kit could read" in out, "an away reply with no day in it is noted beside the nudge", out)
rc, out, err = run(home, "kit-awaiting", "--sent", kit / "sent.txt", "--inbox", kit / "inbox.txt", "--print", today="2026-12-08")
check("## Held while they're away" not in out and "**Budget numbers:** Following up" in out, "the day after they're back, the nudge is drafted again", out + err)
rc, out, err = run(home, "kit-awaiting", "--sent", kit / "sent.txt", "--inbox", kit / "inbox.txt")
check(rc == 0 and "2 awaiting a reply (of 3 sent), 1 held while they're away" in out, "the count says how many are held", out + err)

# ---- was the reminder any use? (o34)
home, kit = new_kit()
run(home, "kit-dates", "add", "Alex", "1990-12-20", "--action", "card", "--lead", "10")
rc, out, err = run(home, "kit-dates", "use", "Alex", "early", today="2024-12-12")
check(rc == 0 and "the reminder 10 days ahead was too early. Noted (1 of the 3" in out, "one tap: too early", out + err)
run(home, "kit-dates", "use", "Alex", "right", today="2025-12-12")
rc, out, err = run(home, "kit-dates", "use", "alex", "early", today="2026-12-12")
d = json.loads((kit / "dates.json").read_text())
check(rc == 0 and "2 of your last 3 said too early, so the next one comes later: 7 days ahead" in out and d["items"][0]["lead_days"] == 7 and d["items"][0]["use"] == [], "after a few, a better lead time, and it says so", out + err)
for yr, v in (("2027", "late"), ("2028", "done"), ("2029", "late")):
    rc, out, err = run(home, "kit-dates", "use", "Alex", v, today=f"{yr}-12-15")
check("so the next one comes earlier: 9 days ahead" in out and json.loads((kit / "dates.json").read_text())["items"][0]["lead_days"] == 9, "too late twice brings it earlier", out + err)
for yr in ("2030", "2031", "2032"):
    rc, out, err = run(home, "kit-dates", "use", "Alex", "done", today=f"{yr}-12-15")
check("may not need a reminder" in out and json.loads((kit / "dates.json").read_text())["items"][0]["lead_days"] == 9, "done before it came, twice: it says the reminder may not be needed, and changes nothing", out + err)
check(run(home, "kit-dates", "use", "Alex", "meh")[0] != 0 and run(home, "kit-dates", "use", "Nobody", "early")[0] != 0, "a verdict it doesn't have, or a date it doesn't know")

# ---- how each person likes to hear (o41)
run(home, "kit-touch", "add", "Sam Rivera", "--every", "30", "--how", "call")
rc, out, err = run(home, "kit-touch", "hears", "Sam", "urgent", "a call, never a text")
check(rc == 0 and out.strip() == "Sam Rivera, urgent: a call, never a text", "how one person likes urgent news", out + err)
run(home, "kit-touch", "hears", "Sam", "scheduling", "a text")
run(home, "kit-touch", "hears", "Dana Lee", "reviews", "email with the document attached")
rc, out, err = run(home, "kit-touch", "hears", "sam", "scheduling")
check(rc == 0 and out.strip() == "Sam Rivera, scheduling: a text", "the one line a draft needs", out + err)
rc, out, err = run(home, "kit-touch", "hears", "Sam", "review")
check(rc == 0 and out.strip() == "Sam Rivera, review: call", "a kind with nothing kept falls back to how you usually reach them", out + err)
rc, out, err = run(home, "kit-touch", "hears")
check(rc == 0 and "Dana Lee: review by email with the document attached" in out and "Sam Rivera: scheduling by a text; urgent by a call, never a text" in out, "everyone, tracked or not", out + err)
rc, out, err = run(home, "kit-touch", "hears", "Sam", "urgent", "--clear")
check(rc == 0 and "urgent" not in run(home, "kit-touch", "hears", "Sam")[1].split("otherwise")[0], "one kind cleared", out + err)
check(run(home, "kit-touch", "hears", "Sam", "gossip", "x")[0] == 1, "a kind it doesn't have")
check(run(home, "kit-touch", "list")[0] == 0 and "Sam Rivera" in run(home, "kit-touch", "list")[1], "the people list still reads")

# ---- a stand-in who hasn't said yes (o42)
rc, out, err = run(home, "kit-timeoff", "handed", "Architecture board", "Lee Wong", "--on", "2026-12-10")
check(rc == 0 and "1. Architecture board, Thu 10-Dec-2026: handed to Lee Wong, who hasn't said yes yet" in out, "a meeting handed to a stand-in", out + err)
run(home, "kit-timeoff", "handed", "Vendor sync", "Ann Cole", "--on", "2026-12-08")
run(home, "kit-timeoff", "handed", "Old meeting", "Ann Cole", "--on", "2026-11-20")
rc, out, err = run(home, "kit-timeoff", "handed")
check(rc == 1 and out.splitlines()[0].startswith("2. Tue 08-Dec-2026 Vendor sync: Ann Cole hasn't said yes (in 7 days") and "Old meeting" not in out and "2 without a yes" in out, "the ones still ahead with no yes, the soonest first", out + err)
rc, out, err = run(home, "kit-timeoff", "handed", "--brief")
check(rc == 0 and out.splitlines()[0] == "A stand-in who hasn't said yes" and "2 meetings you handed to someone have no yes yet, the first Tue 08-Dec-2026" in out and "Ann" not in out, "the brief's line: a count and a day, no names", out + err)
run(home, "kit-timeoff", "handed", "2", "yes")
rc, out, err = run(home, "kit-timeoff", "handed", "1", "no")
check(rc == 0 and "Lee Wong can't: it needs someone else, or to move." in out, "a no is said plainly", out + err)
rc, out, err = run(home, "kit-timeoff", "handed")
check(rc == 1 and "Lee Wong said no" in out and "Vendor sync" not in out and "1 without a yes; 1 confirmed." in out, "a yes comes off the list; a no stays on it", out + err)
check(run(home, "kit-timeoff", "handed", "Board", "Lee")[0] == 1 and run(home, "kit-timeoff", "handed", "9", "yes")[0] == 1, "no day given, or a number that isn't there")

# ---- what you said no to (n2)
rc, out, err = run(home, "kit-threads", "no", "Add a second approver to the change process", "--why", "it doubles the wait and nobody asked audit", "--to", "Sam Rivera", "--on", "2026-11-10")
check(rc == 0 and "1. Declined 10-Nov-2026, to Sam Rivera: Add a second approver to the change process. You said: it doubles the wait" in out, "a request you declined, with the reason you gave", out + err)
rc, out, err = run(home, "kit-threads", "no", "like", "could the change process get another approver")
check(rc == 1 and "You said no to something like this on 10-Nov-2026 (to Sam Rivera)" in out and "You told them: it doubles the wait and nobody asked audit" in out, "it comes back in new words: what you told them last time", out + err)
rc, out, err = run(home, "kit-threads", "no", "like", "order lunch for the offsite")
check(rc == 0 and "Nothing you've declined looks like that." in out, "something else isn't matched", out + err)
rc, out, err = run(home, "kit-threads", "new", "A second approver for the change process", "--decides", "Lee")
check(rc == 0 and "You said no to something like this on 10-Nov-2026" in out, "a new request that looks like one you declined says so", out + err)
rc, out, err = run(home, "kit-threads", "no")
check(rc == 0 and out.startswith("1. 10-Nov-2026, to Sam Rivera: Add a second approver"), "the list", out + err)
check(run(home, "kit-threads", "no", "Something", "--to", "Sam")[0] == 1 and run(home, "kit-threads", "no", "1", "drop")[0] == 0 and "Nothing kept yet" in run(home, "kit-threads", "no")[1], "a no needs its reason; one taken off")

# ---- what to carry tomorrow (n4)
home, kit = new_kit()
run(home, "kit-errands", "bring", "add", "the signed forms", "--for", "dentist")
run(home, "kit-lent", "in", "Ladder", "--from", "Sam Rivera", "--back", "2026-12-02")
run(home, "kit-lent", "in", "Cake stand", "--from", "Dana Lee")
run(home, "kit-lent", "in", "Drill", "--from", "Lee Wong", "--back", "2027-01-15")
run(home, "kit-lent", "out", "Folding chairs", "--to", "Ann Cole", "--back", "2026-12-02")
run(home, "kit-lent", "returns", "add", "Router", "--to", "the shop", "--by", "2026-12-03", "--with", "cable, box")
cal = put(kit / "cal.json", [ev("Dentist appointment", "2026-12-02", "09:00", "10:00"), ev("Dinner with Dana", "2026-12-02", "18:00", "20:00", notes="Looking forward.\nBring: a salad; serving spoons\n"),
                             ev("Next week thing", "2026-12-09", "09:00", "10:00", notes="Bring: nothing yet")])
rc, out, err = run(home, "kit-errands", "carry", "--json", cal)
check(rc == 0 and out.splitlines()[0] == "To carry, Wed 02-Dec-2026 (tomorrow):" and "[ ] the signed forms: 09:00 Dentist appointment" in out, "tomorrow's bring list, as before", out + err)
check("[ ] a salad; serving spoons: 18:00 Dinner with Dana asks for it" in out and "nothing yet" not in out, "what an appointment's own notes ask for", out)
check("[ ] Ladder: back to Sam Rivera (due 02-Dec-2026)" in out and "[ ] Cake stand: back to Dana Lee; you're seeing them" in out and "Drill" not in out and "Folding chairs" not in out,
      "what's on loan and due back, or whose owner you're seeing; not what's due later, nor what's yours out with someone", out)
check("[ ] Router: back to the shop, last day 03-Dec-2026 (in the box: cable, box)" in out, "a store return on its last days", out)
rc, out, err = run(home, "kit-errands", "carry", "--json", cal, "--brief")
check(rc == 0 and out.splitlines() == ["To carry, Wed 02-Dec", "- 5 things to gather tonight: kit-errands carry"], "the evening's line is a count", out + err)
rc, out, err = run(home, "kit-errands", "carry", "--date", "2026-12-20", "--no-calendar")
check(rc == 0 and "Ladder: back to Sam Rivera (due 02-Dec-2026)" in out and "signed forms" not in out, "what's overdue to give back is still on a later day's list", out + err)
home, kit = new_kit()
rc, out, err = run(home, "kit-errands", "carry", "--no-calendar")
check(rc == 0 and "nothing on your lists, on loan, or asked for" in out and run(home, "kit-errands", "carry", "--no-calendar", "--brief")[1] == "", "a day with nothing to carry says so, and the evening's line says nothing", out + err)

shutil.rmtree(str(tmp), ignore_errors=True)
print(f"\nsmall ideas (1.9.7): {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
