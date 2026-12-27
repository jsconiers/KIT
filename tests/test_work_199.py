#!/usr/bin/env python3
"""Kit 1.9.9, the week's loose ends: a promise with no date, who is still waiting on a project that went quiet, and a role that got
no hours. Made-up promises, a made-up project and calendar, in throwaway Kits. Nothing here sends anything: the lines are drafts.

Run: python3 tests/test_work_199.py
"""
import datetime as dt
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, ev, new_kit, put, run, tmp  # noqa: E402,F401
import kit_commitments as kc  # noqa: E402
import kit_projectback as pb  # noqa: E402
import kit_roles  # noqa: E402

HEAD = "# Pending commitments\n\n| Id | Status | Action | Counterpart | Due | Source | Found |\n|---|---|---|---|---|---|---|\n"

# ---------- 32: a promise with no date ----------
print("a promise with no date")
home, kit = new_kit()
pend = put(kit / "briefs/pending-commitments.md", HEAD
           + "| C1 | proposed | [work] Send the capacity numbers | project manager | no date | mail 03-Nov | 03-Nov-2026 |\n"
           + "| C2 | confirmed | Review the draft | editor | 10-Dec-2026 | mail | 20-Nov-2026 |\n"
           + "| C3 | dropped | Call the vendor | vendor | no date | mail | 01-Nov-2026 |\n"
           + "| C4 | proposed | Renew the passport | self | no date | Claude session 28-Nov-2026 | 28-Nov-2026 |\n"
           + "| C5 | confirmed | Waiting on finance partner: send the run cost | finance partner | no date | chat | 30-Nov-2026 |\n"
           + "| C6 | done | Book the room | office manager | no date | mail | 02-Nov-2026 |\n")
rc, out, err = run(home, "kit-commitments", "undated")
check(rc == 0 and out.startswith("3 promises with no date, the oldest first:\n") and out.index("  C1  ") < out.index("  C4  ") < out.index("  C5  "), "the promises still standing that name no day, the oldest first", out + err)
check("C2" not in out and "C3" not in out and "C6" not in out, "one with a day, one dropped and one done aren't in it", out)
check("  C1  [work] Send the capacity numbers, to the project manager: found 03-Nov-2026 (28 days ago), proposed\n" in out
      and "        a day to propose: Wed 02-Dec-2026   (kit-commitments due C1 2026-12-02)\n" in out, "an old one: the next working day, since a week after it was found has passed", out)
check('        or let it go: "I said I\'d send the capacity numbers. I\'m not going to get to it, and I\'d rather tell you now than leave it open."   (kit-commitments mark C1 dropped)\n' in out,
      "and a line that lets it go, in your own voice, with the command that drops it", out)
check("  C4  Renew the passport: found 28-Nov-2026 (3 days ago), proposed\n        a day to propose: Mon 07-Dec-2026   (kit-commitments due C4 2026-12-07)\n        or let it go: (kit-commitments mark C4 dropped)\n" in out,
      "a newer one: a week after it was found, moved off the weekend; a promise to yourself needs no line to anyone", out)
check("  C5  Waiting on finance partner: send the run cost: found 30-Nov-2026 (1 day ago), confirmed\n" in out and out.count("I said I'd") == 1, "what someone else promised you has a day to propose and no line of yours", out)
check(out.rstrip().endswith("The line is yours to say or not: Kit sends nothing.") and pend.read_text().count("no date") == 5, "it only reads: the list is as it was", out[-200:])
rows = kc.undated(kit, dt.date(2026, 12, 1))
check([r["id"] for r in rows] == ["C1", "C4", "C5"] and rows[0]["propose"] == "2026-12-02" and rows[1]["propose"] == "2026-12-07" and rows[2]["theirs"] is True and rows[1]["let_go"] == "", "the same rows from the function", rows)
sat = kc.undated(kit, dt.date(2026, 12, 4))               # a Friday: the next working day is Monday
check(sat[0]["propose"] == "2026-12-07", "the next working day after a Friday is the Monday", sat[0])
rc, out, err = run(home, "kit-commitments", "undated", "--json")
check(rc == 0 and [r["id"] for r in json.loads(out)] == ["C1", "C4", "C5"], "--json: the same list", out[:200] + err)
rc, out, err = run(home, "kit-commitments", "due", "C1", "2026-12-03")
check(rc == 0 and out.strip() == "C1: due 03-Dec-2026: [work] Send the capacity numbers" and "| C1 | proposed | [work] Send the capacity numbers | project manager | 03-Dec-2026 |" in pend.read_text(), "due gives one its day, written as the rest are", out + err)
log = [json.loads(ln) for ln in (kit / ".install/commitments/log.jsonl").read_text().splitlines()]
check(len(log) == 1 and log[0]["id"] == "C1" and log[0]["decision"] == "due 03-Dec-2026" and log[0]["was"] == "no date", "and it's logged beside your verdicts, with what it was", log)
rc, out, err = run(home, "kit-commitments", "undated")
check(rc == 0 and out.startswith("2 promises with no date") and "C1" not in out, "one with a day now is off the list", out)
rc, out, err = run(home, "kit-commitments", "due", "C4", "fri", KIT_SCHEDULED="1")
check(rc == 1 and "a scheduled run doesn't set a promise's day" in err and "| C4 | proposed | Renew the passport | self | no date |" in pend.read_text(), "a scheduled run can't set a day", err)
check(run(home, "kit-commitments", "due", "C9", "fri")[0] == 1 and run(home, "kit-commitments", "due", "C4", "the 40th")[0] == 2, "a number that isn't there, and a day that isn't one, are each refused")
home2, kit2 = new_kit()
rc, out, err = run(home2, "kit-commitments", "undated")
check(rc == 0 and out.strip() == "Every promise still standing has a day, or there are none.", "nothing to show: said in a line", out + err)

# ---------- 33: who is still waiting on a quiet project ----------
print("who is still waiting on a project that went quiet")
home, kit, lib = new_kit(library=True)
proj = lib / "artifacts/billing-migration"
put(proj / "README.md", "# Billing migration\n\nStages: intake, design, build\n")
put(proj / "design/gds.md", "# GDS\n")
put(proj / "status/2026-08-28.md", "# Status\n\nAmber: waiting on the capacity numbers before the design review.\nNext: book the review.\n")
old = time.mktime(dt.datetime(2026, 8, 30, 12).timetuple())
for x in proj.rglob("*"):
    if x.is_file():
        os.utime(x, (old, old))
put(kit / "briefs/pending-commitments.md", HEAD
    + "| C1 | proposed | [work] Send the capacity numbers for the billing migration | project manager | no date | mail 20-Aug | 20-Aug-2026 |\n"
    + "| C2 | confirmed | Review the billing-migration design | project manager | 05-Sep-2026 | mail | 22-Aug-2026 |\n"
    + "| C3 | dropped | Call the vendor about billing migration | vendor | no date | mail | 01-Aug-2026 |\n"
    + "| C4 | proposed | Renew the billing migration licence | self | no date | Claude session | 25-Aug-2026 |\n"
    + "| C5 | confirmed | [work] Waiting on finance partner: send the run cost for the billing migration | finance partner | 01-Sep-2026 | chat | 24-Aug-2026 |\n"
    + "| C6 | proposed | Send the agenda | board chair | no date | mail | 24-Aug-2026 |\n")
put(kit / "handoffs/work.json", {"handoffs": [{"id": "H1", "what": "Size the billing migration database", "to": "database administrator", "given": "2026-08-20", "by": "2026-09-01", "status": "open"},
                                              {"id": "H2", "what": "Billing migration test plan", "to": "test lead", "given": "2026-08-20", "by": "2026-09-01", "status": "done"}]})
rc, out, err = run(home, "kit-project", "quiet", "billing migration", "--waiting")
check(rc == 0 and out.startswith("billing-migration: quiet for 93 days (last moved 30-Aug-2026). 3 people it left waiting:\n"), "the heading: how long it's been quiet, and how many it left waiting", out + err)
check("  project manager: waiting on you for 2 things\n    you said you'd send the capacity numbers for the billing migration (promise C1, found 20-Aug-2026, no date)\n"
      "    you said you'd review the billing-migration design (promise C2, found 22-Aug-2026, due 05-Sep-2026)\n" in out, "someone you promised: what you said you'd do, from the promises that name it", out)
check("  database administrator: holding 1 thing for you\n    they have: size the billing migration database (handoff H1, since 20-Aug-2026, by 01-Sep-2026)\n" in out
      and "  finance partner: holding 1 thing for you\n    they have: send the run cost for the billing migration (promise C5, since 24-Aug-2026, by 01-Sep-2026)\n" in out,
      "and the ones holding something for you: an open handoff, and what they promised", out)
check(out.index("  project manager") < out.index("  database administrator") < out.index("  finance partner"), "the people waiting on you come first, then by how long it's been open")
check("vendor" not in out and "board chair" not in out and "test lead" not in out and "licence" not in out, "a dropped promise, one about something else, a handoff that's done, and a promise to yourself leave nobody waiting", out)
line = "    To say: Where billing-migration stands: nothing has moved on it since 30-Aug-2026 (93 days). The last status note (30-Aug-2026) said: Amber: waiting on the capacity numbers before the design review. "
check(line + "I still owe you: send the capacity numbers for the billing migration; review the billing-migration design (due 05-Sep-2026).\n" in out
      and line + "I'm still counting on: size the billing migration database (by 01-Sep-2026).\n" in out, "one line for each on where it stands: since when, the last status note, and what's open between you", out)
check(out.rstrip().endswith("Kit sends nothing.") and not (kit / "briefs/drafts").exists(), "nothing is written without --write, and nothing is ever sent", out[-100:])
rc, out, err = run(home, "kit-project", "quiet", "billing migration", "--waiting", "--write")
draft = kit / "briefs/drafts/quiet-billing-migration.md"
check(rc == 0 and "Draft: briefs/drafts/quiet-billing-migration.md\n" in out.replace("\\", "/") and draft.exists(), "--write keeps the lines as one draft", out[-200:] + err)
text = draft.read_text() if draft.exists() else ""
check(text.startswith("# Where billing-migration stands: a line for each person it left waiting\n\nDrafted 01-Dec-2026 from Kit's records. Nothing has been sent")
      and "\n## project manager\n\nWhere billing-migration stands:" in text and "\n## finance partner\n" in text and text.count("\n## ") == 3, "the draft: a heading for each person and their line", text[:400])
rc, out, err = run(home, "kit-project", "quiet", "billing migration", "--waiting", "--json")
j = json.loads(out)
check(rc == 0 and [(p["who"], len(p["on_you"]), len(p["on_them"])) for p in j["left_waiting"]] == [("project manager", 2, 0), ("database administrator", 0, 1), ("finance partner", 0, 1)] and j["unnamed"] == 0
      and j["project"] == "billing-migration", "--json: the page with the people on it", out[:300] + err)
rc, out, err = run(home, "kit-project", "quiet", "billing migration")
check(rc == 0 and "Where it stood" in out and "What was waiting" in out and "people it left waiting" not in out and out.rstrip().endswith("Nothing was changed."), "without --waiting it's the 1.9.8 page, as it was", out[:300] + err)
rc, out, err = run(home, "kit-project", "quiet", "billing migration", "--write")
check(rc == 1 and "--write goes with --waiting" in err, "--write alone is refused", err)
rc, out, err = run(home, "kit-project", "quiet", "nothing by this name", "--waiting")
check(rc == 1 and out.startswith('Nothing in Kit\'s records or the library names "nothing by this name"'), "a name nothing knows: said, exit 1", out + err)
put(kit / "briefs/pending-commitments.md", HEAD + "| C4 | proposed | Renew the billing migration licence | self | no date | Claude session | 25-Aug-2026 |\n")
put(kit / "handoffs/work.json", {"handoffs": []})
rc, out, err = run(home, "kit-project", "quiet", "billing migration", "--waiting", "--write")
check(rc == 0 and "Nobody is left waiting on it in Kit's records" in out and "Draft:" not in out and out.rstrip().endswith("Nothing was changed."), "nobody waiting: said in a line, and no draft is made", out + err)
page = {"asked": "x", "project": None, "names": [], "folder": None, "waiting": {"todos": [{"section": "Waiting on others", "title": "Waiting on the print shop: proofs", "due": "", "on": "2026-11-01"},
                                                                                         {"section": "Waiting on others", "title": "Proofs back", "due": "", "on": "2026-11-01"}], "done": [], "handoffs": [], "promises": []},
        "decision": None, "last_moved": "2026-11-01", "quiet_days": 30, "found": True}
people, unnamed = pb.left_waiting(page, kit, dt.date(2026, 12, 1))
check([p["who"] for p in people] == ["the print shop"] and people[0]["on_them"][0]["what"] == "proofs" and unnamed == 1, "a to-do under Waiting on others names who; one that names nobody is counted, not guessed", (people, unnamed))

# ---------- 34: a role that got no hours ----------
print("a role that got no hours")
home, kit = new_kit()
put(kit / "memory/context/roles.md", "- work: 40 a week: standup, review, [Work]\n- study: 6 a week: class, reading\n- family: 10 a week: dinner, school run\n- gym: workout\n- rest: 0 a week: nap\n")
EVENTS = [ev("Standup", d, "09:00", "09:30") for d in ("2026-11-17", "2026-11-24", "2026-12-01")]
EVENTS += [ev("Class: statistics", "2026-11-10", "18:00", "20:00"), ev("Family dinner", "2026-11-28", "18:00", "19:30"), ev("Board meeting", "2026-12-02", "18:30", "20:00"), ev("Choir", "2026-12-03", "19:00", "20:00")]
cal = put(kit / "cal.json", EVENTS)
rc, out, err = run(home, "kit-meetload", "roles", "--quiet", "--json", str(cal))
check(rc == 0 and out.startswith("study: nothing on the calendar for three weeks running (since 16-Nov-2026), against 6 h a week; the last thing it had was on 10-Nov-2026.\n"), "a role with nothing three weeks running, its target, and when it last had something", out + err)
check('  The one evening that could take it: Fri 04-Dec-2026, 18:00 to 21:00 is clear. `kit-meetload evening add 2026-12-04 --from 18:00 --note "study"` keeps it.\n' in out,
      "the one evening that could take it: the first clear one, past the two with something on them", out)
check("gym: nothing on the calendar for three weeks running (since 16-Nov-2026).\n  The one evening that could take it: Sat 05-Dec-2026" in out, "a second role gets the next clear evening, not the same one", out)
check("work:" not in out and "family:" not in out and "rest:" not in out and out.rstrip().endswith("Kit adds nothing to the calendar."), "a role that had something isn't listed, and a role you give 0 hours isn't either; nothing is added", out)
put(kit / ".install/shared/morning/config", 'REST_DAY="saturday"\nREST_DAY_BOUNDS="midnight"\n')          # midnight to midnight, so the answer is the same in any time zone
check(run(home, "kit-meetload", "evening", "add", "2026-12-06", "--note", "kept")[0] == 0, "an evening set aside (kit-meetload evening)")
rc, out, err = run(home, "kit-meetload", "roles", "--quiet", "--json", str(cal))
check(rc == 0 and "study: nothing on the calendar" in out and "The one evening that could take it: Fri 04-Dec-2026, 18:00 to 21:00" in out and "could take it: Mon 07-Dec-2026" in out and "Sat 05-Dec" not in out and "Sun 06-Dec" not in out,
      "Saturday evening is inside the rest day, and the evening you set aside stays yours: neither is offered", out + err)
rc, out, err = run(home, "kit-meetload", "roles", "--quiet", "--json", str(cal), "--as-json")
j = json.loads(out)
check(rc == 0 and j["weeks"] == 3 and j["from"] == "2026-11-16" and [(r["role"], r["last"], r["evening"]["day"]) for r in j["quiet"]] == [("study", "2026-11-10", "2026-12-04"), ("gym", "", "2026-12-07")], "--as-json: the same roles and evenings", out[:300] + err)
st = __import__("kit_restday").Settings({"REST_DAY": "saturday", "REST_DAY_BOUNDS": "sunset", "REST_DAY_LAT": "33.7", "REST_DAY_LON": "-84.4"})
inside = lambda t: st.current(t.astimezone()) is not None  # noqa: E731
w = st.window(dt.datetime(2026, 12, 5, 12).astimezone())
mid = (w[0] + (w[1] - w[0]) / 2).replace(tzinfo=None) if w else None
check(w is not None and kit_roles.free_evening([], mid.date(), 1, (mid.hour, mid.minute), 1, (), inside) is None and kit_roles.free_evening([], mid.date(), 1, (mid.hour, mid.minute), 1, ()) is not None,
      "free_evening(): an evening inside a rest day kept from sunset to sunset isn't offered, wherever this computer's clock is set", w)
rc, out, err = run(home, "kit-meetload", "roles", "--quiet", "--weeks", "1", "--from", "19:30", "--json", str(cal))
check(rc == 0 and "family: nothing on the calendar for a week (since 30-Nov-2026), against 10 h a week; the last thing it had was on 28-Nov-2026." in out and "19:30 to 22:30 is clear" in out, "--weeks 1 and --from: this week alone, and a later evening", out + err)
busy = put(kit / "busy.json", EVENTS + [ev("Late shift", (dt.date(2026, 12, 2) + dt.timedelta(days=i)).isoformat(), "17:00", "22:00") for i in range(14)])
rc, out, err = run(home, "kit-meetload", "roles", "--quiet", "--json", str(busy))
check(rc == 0 and "  No evening in the next two weeks is clear from 18:00, outside the rest day and the evenings you've set aside.\n" in out, "no clear evening in two weeks: said, not invented", out + err)
full = put(kit / "full.json", EVENTS + [ev("Class", "2026-12-01", "20:00", "21:00"), ev("Workout", "2026-11-18", "07:00", "08:00")])
rc, out, err = run(home, "kit-meetload", "roles", "--quiet", "--json", str(full))
check(rc == 0 and out.strip() == "Every role in roles.md had something on the calendar in the last 3 weeks (16-Nov-2026 to 06-Dec-2026).", "every role had something: said in a line", out + err)
check(run(home, "kit-meetload", "roles", "--quiet", "--ahead", "--json", str(cal))[0] == 1 and run(home, "kit-meetload", "roles", "--from", "19:00", "--json", str(cal))[0] == 1
      and run(home, "kit-meetload", "roles", "--quiet", "--from", "25:00", "--json", str(cal))[0] == 1, "--ahead with --quiet, --from without it, and an hour that isn't one are each refused")
rc, out, err = run(home, "kit-meetload", "roles", "--json", str(cal))
check(rc == 0 and out.startswith("Hours by role, ") and "nothing on the calendar for" not in out, "without --quiet it's the 1.9.8 count, as it was", out[:200] + err)
rule_list, _bad = kit_roles.rules((kit / "memory/context/roles.md").read_text())
got = kit_roles.quiet(EVENTS, rule_list, dt.date(2026, 11, 30), 3)
free = kit_roles.free_evening(EVENTS, dt.date(2026, 12, 2), 14, (18, 0), 3, {"2026-12-04"})
check([r["role"] for r in got] == ["study", "gym"] and free[0] == dt.date(2026, 12, 5), "the two functions: the quiet roles, and the first free evening past the days taken", (got, free))

# ---------- the help ----------
for tool, words in (("kit-commitments", ("kit-commitments undated", "kit-commitments due C3 DAY")), ("kit-project", ('--waiting [--write]',)), ("kit-meetload", ("kit-meetload roles --quiet",))):
    rc, out, err = run(home, tool, "--help")
    check(rc == 0 and all(w in out for w in words), f"{tool} --help names what's new", [w for w in words if w not in out])

done("1.9.9 the week's loose ends")
