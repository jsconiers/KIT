#!/usr/bin/env python3
"""Kit 1.10.2, work: a poll's last votes, moved meetings left behind, a room change everywhere, named choices to reply to, one invoice and several
deliveries, and support hours you're owed. Made-up records in throwaway Kits; no calendar, mail, model, or network.

Run: python3 tests/test_1102_work.py
"""
import importlib.util
import pathlib
import sys
import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import REPO, check, done, new_kit, put, run, tmp  # noqa: E402
import kit_calread  # noqa: E402
import kit_choices  # noqa: E402
import kit_deliveries  # noqa: E402
import kit_oldroom  # noqa: E402
import kit_poll  # noqa: E402
import kit_rowsin  # noqa: E402
import kit_supporthours  # noqa: E402

TODAY = "2026-12-01"                                             # a Tuesday


def go(home, tool, *a, today=TODAY, **env):
    r = run(home, tool, *[str(x) for x in a], today=today, **env)
    check("Traceback" not in r[2], f"{tool} {' '.join(str(x) for x in a)[:120]}: no traceback", r[2])
    return r


home, kit = new_kit()

print("284: the poll's last votes")
P = ("kit-meetload", "poll")
doodle = put(tmp / "doodle.csv", "Poll \"Board retreat\",,,,\n,December 2026,,,\n,Tue 8,,Wed 9,\n,9:00 AM,2:00 PM,9:00 AM,\nAna,OK,(OK),OK,\nBen,OK,,,\nCy,,OK,(OK),\nDee,OK,OK,,\nEli,,,,\nCount,3,2,1,\n")
rc, out, err = go(home, *P, doodle, "--invited", "7")
check(rc == 0 and "Tue 8 9:00 AM leads with 3 votes, from 4 replies" in out and "2  Tue 8 2:00 PM  (and 1 if need be)" in out and "0  Wed 9" not in out, "a count of yeses, if need be apart, and a day with no time of its own isn't a choice", (rc, out, err))
check("1 to tie and 2 to win" in out and "for Tue 8 2:00 PM" in out and "3 are still to answer" in out and "(1 by name): Eli." in out, "the fewest that could change it, and only the names the file has", out)
check("it would be Tue 8 9:00 AM and Tue 8 2:00 PM instead" in out, "what the if-need-bes would do", out)
check("enough to tie it, and not to pass it" in go(home, *P, doodle)[1], "one left can tie and not win")
out = go(home, *P, doodle, "--invited", "Ana; Ben; Cy; Dee; Eli; Flo")[1]
check("2 are still to answer" in out and "by name: Eli; Flo." in out, "names you give", out)
rc, out, err = run(home, *P, "-", inp="Name\tMon 3pm\tTue 4pm\nAna\tyes\tno\nBen\tno\tyes\n", today=TODAY)
check(rc == 0 and "Tied at 1 vote: Mon 3pm; Tue 4pm." in out and "leads" not in out and "One more reply that says yes to only one of them settles it." in out, "a tie is a tie, pasted in", (rc, out, err))
counts = put(tmp / "counts.csv", "Time,Votes\nMon,5\nTue,2\n")
out = go(home, *P, counts)[1]
check("3 to tie and 4 to win" in out and "doesn't say who else was asked" in out, "counts alone: it says it can't tell who's left", out)
rc, out, err = go(home, *P, put(tmp / "picks.csv", "Name,Choice\nAna,Tacos\nBen,Pizza\nCy,Pizza\nDee,Pizza\nEd,\n"))
check("2 to tie and 3 to win, each choosing it" in out and "Only 1 is still to answer, so new replies can't change it" in out and "by name: Ed" in out, "one choice each, and settled", out)
rc, out, err = go(home, *P, put(tmp / "spaces.txt", "Name      Mon    Tue\nAna    yes\nBen    yes   no\n"))
check(rc == 1 and "which choice a yes is under can't be told" in err, "an empty box lost in spaces is refused, not guessed", (rc, out, err))
check(go(home, *P, put(tmp / "hello.txt", "hello\n"))[0] == 1 and "Nobody has said yes" in go(home, *P, put(tmp / "blank.csv", "Name,Mon,Tue\nAna,,\nBen,,\n"))[1], "no poll, and a poll nobody has answered")
form = kit_poll.read([["Timestamp", "Name", "Mon", "Tue"], ["12/1/2026 9:00", "Ana", "yes", "no"], ["12/1/2026 9:00", "Ben", "yes", ""]])
check(form["options"] == ["Mon", "Tue"] and [n for n, _g in form["people"]] == ["Ana", "Ben"], "a form's export, where the time comes before the name", form)
mixed = kit_poll.read([["", "Mon", "Tue"], ["Ana", "x", "ok"], ["Ben", "ok", "x"], ["Cy", "perhaps later", "ok"]])
check(mixed["people"][0][1] == {"Mon": "unclear", "Tue": "yes"} and mixed["people"][2][1]["Mon"] == "unclear", "an x beside ok's may be a no: counted as neither", mixed)

print("285: moved meetings left behind")
S = ("kit-meetload", "strays")


def event(uid, title, start, end, *more):
    return "\n".join(["BEGIN:VEVENT", f"UID:{uid}", f"SUMMARY:{title}", f"DTSTART:{start}", f"DTEND:{end}", *more, "END:VEVENT"]) + "\n"


def cal(name, *events):
    return put(tmp / name, "BEGIN:VCALENDAR\n" + "".join(events) + "END:VCALENDAR\n")


STRAY = event("t@x", "Team sync", "20261209T140000", "20261209T143000", "RECURRENCE-ID:20261208T100000", "LOCATION:Room 204")
LIVE = event("t@x", "Team sync", "20261218T100000", "20261218T103000", "RECURRENCE-ID:20261217T100000")
LONE = event("b@x", "Budget review", "20261211T100000", "20261211T103000", "RECURRENCE-ID:20261210T100000")
NEW = event("t@x", "Team sync", "20261203T100000", "20261203T103000", "RRULE:FREQ=WEEKLY;BYDAY=TH", "DESCRIPTION:Meet in Room 204\\nBring notes")
OLD = event("t@x", "Team sync", "20261124T100000", "20261124T103000", "RRULE:FREQ=WEEKLY;BYDAY=TU")
new, old = cal("new.ics", NEW, STRAY, LIVE, LONE), cal("old.ics", OLD, STRAY)
rc, out, err = go(home, *S, "--ics", new)
check(rc == 1 and "- Wed 09-Dec-2026 14:00 Team sync: it stands for Tue 08-Dec-2026 10:00, and its series no longer has that date." in out and "Now it's on Thu 10:00, next Thu 03-Dec-2026 10:00." in out, "left behind, and where the series is now", (rc, out, err))
check("was before isn't known" in out and "- Can't tell: Fri 11-Dec-2026 10:00 Budget review" in out, "the before not known is said, and a series that isn't there is can't tell", out)
check("18-Dec" not in out, "a date moved on purpose inside the new series isn't a stray", out)
check("Before, it was on Tue 10:00 (the older file)." in go(home, *S, "--ics", new, "--before", old)[1], "what it was, from an older export")
rc, out, err = go(home, *S, "--ics", old)
check(rc == 0 and "No date of a repeating meeting in the next 90 days looks left behind" in out, "a move inside a series still on that day: nothing", (rc, out, err))
ENDED = event("t@x", "Team sync", "20261101T100000", "20261101T103000", "RRULE:FREQ=WEEKLY;BYDAY=TU;UNTIL=20261130T235959")
NEXT = event("n@x", "Team sync", "20261203T100000", "20261203T103000", "RRULE:FREQ=WEEKLY;BYDAY=TH")
rc, out, err = go(home, *S, "--ics", cal("ended.ics", ENDED, STRAY, NEXT))
check(rc == 1 and "no longer has that date" in out and "Now it's on Thu 10:00" in out, "the old series ended and a new one took its name", (rc, out, err))


def flat(days, *more):
    return [{"title": "Team sync", "start": f"{d}T10:00:00", "end": f"{d}T10:30:00", "recurring": True} for d in days] + list(more)


moved = {"title": "Team sync", "start": "2026-12-09T14:00:00", "end": "2026-12-09T14:30:00", "recurring": True}
a, b = put(tmp / "a.json", flat(["2026-12-01", "2026-12-15", "2026-12-22"], moved)), put(tmp / "b.json", flat(["2026-12-03", "2026-12-10", "2026-12-17"], moved))
rc, out, err = go(home, *S, "--json", b)
check(rc == 0 and "doesn't say which dates were moved by themselves, so one can be missed" in out, "a calendar that can't say, says so", (rc, out, err))
rc, out, err = go(home, *S, "--json", b, "--before", a)
check(rc == 1 and "it's where the older copy had it, and the rest of the series has moved since" in out and "Before, it was on Tue 10:00" in out, "by an older copy", (rc, out, err))
put(kit / ".install/cache/calendar-2026-11-30.json", {"saved": "2026-11-30T07:00:00", "covers_from": "2026-11-30", "covers_to": "2026-12-14", "events": flat(["2026-12-01", "2026-12-08"])})
check("(a copy of the calendar Kit kept)" in go(home, *S, "--ics", new)[1], "the before, from the copy Kit keeps")

print("the calendar's reader: nothing new for the commands there were")
import datetime as dt  # noqa: E402
days = (dt.date(2026, 12, 1), dt.date(2026, 12, 31))
plain, more = kit_calread.read(*days, ics=str(new)), kit_calread.read(*days, ics=str(new), more=True)
extra = {"notes", "moved_from", "in_series"}
check(not any(extra & set(r) for r in plain) and [{k: v for k, v in r.items() if k not in extra} for r in more] == plain, "the same rows, and the new fields only when asked for", plain[:1])
got = {r["start"][:10]: (r.get("moved_from"), r.get("in_series")) for r in more if "moved_from" in r}
check(got == {"2026-12-09": ("2026-12-08 10:00", False), "2026-12-18": ("2026-12-17 10:00", True), "2026-12-11": ("2026-12-10 10:00", None)}, "moved from, and whether the series still has it", got)
check(next(r["notes"] for r in more if r["start"][:10] == "2026-12-03") == "Meet in Room 204 Bring notes", "the event's own notes")
odd = cal("odd.ics", event("t@x", "Team sync", "20261203T100000", "20261203T103000", "RRULE:FREQ=WEEKLY;BYSETPOS=2;BYDAY=TH,FR"), STRAY)
check(all(r.get("in_series") is None for r in kit_calread.read(*days, ics=str(odd), more=True)), "a rule Kit doesn't know: it can't say")
spec = importlib.util.spec_from_file_location("kitcal_win_1102", str(REPO / "platform/windows/calendar/kitcal.py"))
win = importlib.util.module_from_spec(spec)
spec.loader.exec_module(win)
at = dt.datetime(2026, 12, 9, 14, 0)
one = types.SimpleNamespace(Deleted=False, OriginalDate=dt.datetime(2026, 12, 8, 10, 0), AppointmentItem=types.SimpleNamespace(Start=at))
gone = types.SimpleNamespace(Deleted=True, OriginalDate=dt.datetime(2026, 12, 15, 10, 0))
rule = types.SimpleNamespace(Exceptions=types.SimpleNamespace(Count=2, Item=lambda i: [gone, one][i - 1]))
item = types.SimpleNamespace(RecurrenceState=win.OL_EXCEPTION, IsRecurring=True, Start=at, End=at + dt.timedelta(minutes=30), StartUTC=at, Subject="Team sync", Body="Room 204", EntryID="E1", AllDayEvent=False, Location="", Recipients=types.SimpleNamespace(Count=0),
                             Parent=types.SimpleNamespace(Name="Calendar", GetRecurrencePattern=lambda: rule))
check(win.original_start(item) == dt.datetime(2026, 12, 8, 10, 0), "Windows: the date a changed one stands for, a deleted one passed over")
item.RecurrenceState = win.OL_OCCURRENCE
check(win.original_start(item) is None, "Windows: an ordinary date stands for itself")

print("287: a room change, everywhere")
R = ("kit-meetload", "oldroom")
home, kit = new_kit("# Queue\n\n## Pat\n- [ ] Print the agenda for Design review (Room 204)\n- [ ] Return the key to Room 204\n- [ ] Design review: book Room 2045\n- [x] Design review in Room 204\n\n## Kit\n\n## Waiting on others\n\n")
cal1 = put(tmp / "cal.json", [{"id": "d1", "title": "Design review", "start": "2026-12-03T10:00:00", "end": "2026-12-03T11:00:00", "location": "Room 12 Annex", "notes": "Come to Rm. 204, second floor"},
                              {"id": "d2", "title": "Design review", "start": "2026-12-10T10:00:00", "end": "2026-12-10T11:00:00", "location": "Room 204"},
                              {"id": "c", "title": "Choir", "start": "2026-12-04T10:00:00", "end": "2026-12-04T11:00:00", "location": "Hall"}])
rc, out, err = go(home, *R, "--json", cal1)
check(rc == 0 and "No meeting in the next 60 days is known to have changed its room" in out, "nothing on record", (rc, out, err))
put(kit / ".install/state/meeting-places.json", {"d1": {"first": "Room 204; https://x.example/j", "now": "Room 12 Annex", "start": "2026-12-03T10:00:00"}})
put(kit / "briefs/2026-12-01.md", "# Brief\n10:00 Design review in room 204\n")
put(kit / "briefs/2026-11-30.md", "Design review in room 204\n")
papers = tmp / "papers"
put(papers / "agenda.md", "# Design review agenda\nWhere: Room 204\n")
put(papers / "broken.docx", "not a Word file")
put(papers / "map.png", "x")
before = {p: p.read_bytes() for p in kit.rglob("*") if p.is_file()}
rc, out, err = go(home, *R, "design review", "--in", papers, "--json", cal1)
check(rc == 1 and "now Room 12 Annex; before, Room 204 (where it was when Kit first saw it)." in out, "the old room from what Kit keeps, without its link", (rc, out, err))
check(all(x in out for x in ("the calendar, Thu 03-Dec-2026, its notes", "the calendar, Thu 10-Dec-2026, its place", "QUEUE.md, line 4", "briefs/2026-12-01.md, line 2", "agenda.md, line 2: Where: Room 204")), "its notes, its other date, the to-do, today's brief, the agenda", out)
check("Names the room, and not this meeting: QUEUE.md, line 5" in out and "2045" not in out and "line 7" not in out and "11-30" not in out, "another use of the room is told apart; Room 2045, a done to-do, and a brief that's past are not it", out)
check("broken.docx" in out.split("Not looked at:")[1] and "1 file in" in out and "your mail" in out, "what wasn't looked at", out)
check({p: p.read_bytes() for p in before} == before, "nothing was changed")
plain_cal = put(tmp / "plain.json", [{"title": "Choir", "start": "2026-12-04T10:00:00", "end": "2026-12-04T11:00:00", "location": "Hall"}])
rc, out, err = go(home, *R, "choir", "--was", "Room 9", "--json", plain_cal)
check(rc == 0 and "Nothing Kit looked at still has the old room." in out and "the notes on the calendar (this calendar's answer doesn't give them)" in out, "clean, and a calendar with no notes is said", (rc, out, err))
check(kit_oldroom.spots("Room 12 Annex\nroom 12\nRoom 12B\nRoom 12.5", "Room 12", "Room 12 Annex") == [(2, "room 12")], "the new room's own name isn't the old one")

print("288: named choices to reply to")
C = ("kit-awaiting", "choices")
home, kit = new_kit()
rc, out, err = go(home, *C)
check(rc == 0 and out.startswith("No question is out for a choice."), "nothing out: one line", (rc, out, err))
rc, out, err = go(home, *C, "ask", "When should the board meet?", "--from", "Tuesday at 3, Wednesday morning, or skip it", "--to", "Ana Ruiz; Ben; Cy; Dee; Eli; Flo", "--by", "2026-12-04")
check(rc == 0 and "A. Tuesday at 3\nB. Wednesday morning\nC. skip it" in out and "you send it" in out and (kit / "briefs/drafts/choices-1-when-should-the-board-meet.md").is_file(), "loose words into lettered choices, drafted", (rc, out, err))
chat = put(tmp / "chat.txt", "Ana Ruiz: B\nBen: A good idea, let me check\nCy: I can't do A\nDee: Wednesday morning works for me\nEli: option a or b\nZed: A\n")
rc, out, err = go(home, *C, "tally", "1", chat)
check(rc == 0 and "A. Tuesday at 3: 0" in out and "B. Wednesday morning: 2 (Ana Ruiz; Dee)" in out, "two clear answers, one by its words", (rc, out, err))
check(out.count("Not clear, so not counted") == 3 and "No reply, which isn't a yes: Flo" in out and "Zed chose too, and isn't one of the people you asked" in out, "a no, two at once, and \"A good idea\" aren't votes; nor is silence, nor a stranger", out)
mail = put(tmp / "mail.txt", "From: Cy Young <cy@example.com>\nDate: Wed 02-Dec-2026 08:00\nSubject: Re: When should the board meet?\n\nA\n\n=== message 2 ===\nFrom: Cy Young <cy@example.com>\nDate: Thu 03-Dec-2026 08:00\nSubject: Re: When should the board meet?\n\nSorry, B please.\n\nThanks,\nCy\n"
           "=== message 3 ===\nFrom: Flo <flo@example.com>\nDate: Thu 03-Dec-2026 08:00\nSubject: Lunch orders\n\nB\n")
out = go(home, *C, "tally", "1", mail, today="2026-12-04")[1]
check("B. Wednesday morning: 3 (Ana Ruiz; Cy; Dee)" in out and "Cy changed their answer: the last one counts" in out and "Flo: it reads as B, under another subject" in out, "the last of two dated answers, and one about something else", out)
out = go(home, *C, "said", "1", "ben", "C")[1]
check("C. skip it: 1 (Ben)" in out and "Ben: you gave their answer yourself" in go(home, *C, "tally", "1", chat)[1], "what you heard yourself stands", out)
pick = lambda t: kit_choices.pick(t, ["Tuesday at 3", "Wednesday morning", "skip it"])[0]  # noqa: E731
check([pick(t) for t in ("b", "(B)", "I vote for C", "A works for me", "I'd go with b, thanks")] == ["B", "B", "C", "A", "B"], "plain answers")
check(not any(pick(t) for t in ("Yes", "Either", "not B", "B?", "A/B", "A, B", "Anything but C", "Plan A is out", "A is fine but only after 4", "A or whatever", "Vitamin C helps", "Option B, not A", "Tuesday")), "unclear ones stay unclear")
(kit / "threads/choices.json").write_text("{broken", encoding="utf-8")
rc, out, err = go(home, *C, "said", "1", "Ana", "A")
check(rc == 1 and (kit / "threads/choices.json").read_text(encoding="utf-8") == "{broken" and (kit / "threads/.gitignore").read_text(encoding="utf-8") == "*\n", "a damaged record stops it and is kept, out of the history", (rc, out, err))
home, kit = new_kit()
go(home, *C, "ask", "Which?", "--option", "red", "--option", "blue", "--to", "Ana; Ben")
check("Nobody has clearly chosen yet." in go(home, *C)[1] and go(home, *C, "ask", "Which?", "--from", "red", "--to", "Ana")[0] == 1, "no replies chooses nothing, and one option is no choice")
go(home, *C, "said", "1", "Ana", "A")
check("Tied so far: A and B, with 1 each" in go(home, *C, "said", "1", "Ben", "B")[1], "a tie is a tie")

print("299: one invoice, several deliveries")
H = ("kit-household", "deliveries")
inv = put(tmp / "inv.csv", "Item No,Description,Qty,Unit Price,Amount\nC1,Folding chairs,10,$20,$200\nT6,6 ft table,2,$50,$100\nT8,8 ft table,2,$60,$120\n,Shipping,1,$30,$30\nTotal,,,,$450\n")
s1 = put(tmp / "s1.csv", "Packing slip PS-101\nDate: 2026-11-20\nItem No,Description,Ordered,Shipped,Back ordered\nC1,Folding chairs,10,6,4\nT6,6 ft table,2,2,0\n")
s2 = put(tmp / "s2.csv", "Packing slip PS-102\nItem No,Description,Ordered,Shipped\nC1,Folding chairs,10,2\nT8,8 ft table,2,4\n")
again = put(tmp / "again.csv", s1.read_text(encoding="utf-8"))
rc, out, err = go(home, *H, inv, s1, s2, again)
check(rc == 1 and "14 in all. 2 deliveries: 14 in all." in out and "The totals agree, and that hides what's below." in out and "Still waiting: Folding chairs: 2 of 10 (6 in s1.csv, 20-Nov-2026; 2 in s2.csv)." in out, "the total agrees and a line is still waiting, by what came and not what was ordered", (rc, out, err))
check("More than billed: 8 ft table: 2 over the 2." in out and "Left out, as not goods: Shipping." in out and "so it's counted once" in out, "too many of one, a charge that isn't goods, and one note given twice", out)
rc, out, err = go(home, *H, inv, put(tmp / "full.csv", "Item No,Description,Shipped\nC1,Folding chairs,10\nT6,6 ft table,2\nT8,8 ft table,2\n"))
check(rc == 0 and "Every line of goods has come in full." in out, "all of it came", (rc, out, err))
words, note = put(tmp / "i2.txt", "Invoice 77\n4 x Desk chair, black\n4 x Desk chair, blue\n2 x Lamp\nTotal $300\n"), put(tmp / "n2.txt", "Delivery note 5\n12 Main Street\n8 x Desk chair, black\n2 chair\n")
out = go(home, *H, words, note)[1]
check("Still waiting: Desk chair, blue: 4 of 4, none has come." in out and "Main Street" not in out and "Not matched: 2 chair (n2.txt): it says too little to be sure of" in out, "black isn't blue, a street isn't goods, and a bare \"chair\" isn't guessed", out)
out = go(home, *H, inv, put(tmp / "only.csv", "Item,Ordered\nFolding chairs,10\n"))[1]
check("Folding chairs: 10 of 10, none has come" in out and "no count on the note" in out, "a note of what was ordered isn't a delivery", out)
check("none has come" in go(home, *H, inv, put(tmp / "back.csv", "Item,Back ordered\nFolding chairs,10\n"))[1], "nor is what's on back order")
rc, out, err = go(home, *H, put(tmp / "hi.txt", "hi\n"), s1)
check(rc == 0 and "there's nothing to match a delivery to" in out, "no lines: one line", (rc, out, err))
check(kit_deliveries._fits({"code": "", "what": "6 ft table"}, {"code": "", "what": "8 ft table"}) == 0, "a 6 ft table isn't an 8 ft one")

print("303: support hours you're owed")
V = ("kit-vendors", "support")
contract = put(tmp / "contract.md", "Support agreement.\n\nThe Supplier will respond within 4 hours per incident. The Supplier will provide forty (40) hours of support per quarter. Unused hours do not roll over.\n")
reps = tmp / "reports"
put(reps / "a.txt", "Service Report No: SR-1\nService date: 2026-07-10\nPrinted: 2026-07-12\nTotal hours: 12.5\n")
put(reps / "a-copy.txt", (reps / "a.txt").read_text(encoding="utf-8"))
put(reps / "b.txt", "Service Report No: SR-5\nService date: 2026-08-06\nTotal hours: 30\n")
put(reps / "c.txt", "Service Report No: SR-4\nService date: 2026-10-06\nTime on site: 2 hours 30 minutes\n")
put(reps / "undated.txt", "Service Report No: SR-2\nDate of visit\nHours: 3\n")
put(reps / "two.txt", "Service Report No: SR-3\nService date: 2026-10-05\nTravel 1 hour\nRepair 30 hours\n")
put(reps / "bad.pdf", "x")
put(reps / "pic.png", "x")
rc, out, err = go(home, *V, "--contract", contract, "--from", "2026-07-01", "--reports", reps)
check(rc == 0 and 'The contract says: "The Supplier will provide forty (40) hours of support per quarter."' in out and "within 4 hours" not in out, "the contract's own sentence, and not its response time", (rc, out, err))
check("01-Jul-2026 to 30-Sep-2026: 42.5 of 40 used, over by 2.5 (10-Jul-2026 12.5; 06-Aug-2026 30)." in out and "31-Dec-2026, so far: 2.5 of 40 used, 37.5 left" in out, "each period, by the service date and not the printed one", out)
check(all(x in out for x in ("undated.txt: it has no service date", "two.txt: it gives 1 and 30 hours, and no one total", "bad.pdf: it couldn't be read", "pic.png: it's a kind of file", "the hours used may be more than that")), "what can't be counted is named", out)
check("(number SR-1), so it's counted once" in out and 'the contract says: "Unused hours do not roll over."' in out, "one report twice, and unused hours by the contract's words", out)
rc, out, err = go(home, *V, "--contract", contract, "--reports", reps)
check(rc == 1 and "Kit doesn't guess it" in err, "no start date: asked for", (rc, out, err))
rc, out, err = go(home, *V, "--contract", put(tmp / "two.md", "You get 10 hours of support per month and 100 hours of support per year.\n"), "--from", "2026-07-01", "--reports", reps)
check(rc == 1 and "more than one figure" in err and out.count("You get 10 hours") == 1, "two figures: quoted, and asked", (rc, out, err))
(tmp / "empty").mkdir()
rc, out, err = go(home, *V, "--hours", "10", "--per", "month", "--from", "2026-12-01", "--reports", tmp / "empty")
check(rc == 0 and "There are no reports there" in out and "0 of 10 used" in out, "no reports: what's owed, and no more", (rc, out, err))
check([x[:2] for x in kit_supporthours.owed("Annual fee $5,000 for 24 hours per day coverage. Support is 24 hours a day, 7 days a year.")] == [] and [x[:2] for x in kit_supporthours.owed("Includes 120 hours of remote support annually. Up to 12 (twelve) hours of support per calendar month.")] == [(120.0, "year"), (12.0, "month")], "hours a day aren't hours owed")
check([str(a) for a, _b in kit_supporthours.periods(dt.date(2026, 1, 31), None, "month", dt.date(2026, 4, 1))] == ["2026-01-31", "2026-02-28", "2026-03-31"], "months from the 31st don't drift")

check(kit_rowsin.cut("| a | b |\n|---|---|\n| 1 |  |") == [["a", "b"], ["1", ""]] and kit_rowsin.number("1,200.50") == 1200.5 and kit_rowsin.number("12-4") is None, "rows from what's pasted")
done("1.10.2 work")
