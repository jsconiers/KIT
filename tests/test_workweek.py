#!/usr/bin/env python3
"""The work week (1.8.29): the focus-time planner (kit-meetload focus: the week's three priorities as focus blocks
around meetings, FOCUS_AVOID hours, and the rest day, drafted as holds), meeting series declutter (kit-meetload
declutter: a recurring meeting declined or sat through without a part three times running, with a note drafted),
and the principles ledger (kit-principles: ADRs tagged with the principles they apply or waive, and the quarter's
most-waived). Throwaway Kits and made-up meetings only.

Run: python3 tests/test_workweek.py
"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
BIN = REPO / "shared/bin"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)
        if detail:
            print("     " + str(detail)[:1500].replace("\n", "\n     "))


def fresh(config=""):
    home = pathlib.Path(tempfile.mkdtemp(prefix="kit-workweek-"))
    kit = home / "Claude/Agents/kit"
    for d in ("briefs", ".install/shared/morning", "memory/context", "library"):
        (kit / d).mkdir(parents=True, exist_ok=True)
    (kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex Rivera"\n' + config)
    (kit / "memory/context/library.md").write_text(f"- **Library root:** `{kit / 'library'}`\n")
    (kit / "memory/context/calendar.md").write_text("- **Working hours and time zone:** 08:00-17:00\n")
    return home, kit


def run(home, kit, *args, **extra):
    env = dict(os.environ, KIT_DIR=str(kit), HOME=str(home), PYTHONUTF8="1", **extra)
    for k in ("FOCUS_AVOID", "REST_DAY"):
        if k not in extra:
            env.pop(k, None)
    r = subprocess.run([sys.executable, str(BIN / args[0]), *args[1:]], capture_output=True, text=True, timeout=180,
                       env=env, cwd=str(kit))
    return r.returncode, r.stdout, r.stderr


def ev(day, start, end, title, **kw):
    return dict({"title": title, "start": f"{day}T{start}:00", "end": f"{day}T{end}:00", "attendees": 3}, **kw)


# ---- the focus-time planner
home, kit = fresh('FOCUS_AVOID="Mon-Fri 09:30-11:30"\nREST_DAY="saturday"\nREST_DAY_BOUNDS="midnight"\n')
(kit / "QUEUE.md").write_text("# Queue\n\n## Sprint\n\n- [ ] **Ship the capacity model**\n- [ ] **Draft the DR runbook**\n"
                              "- [ ] **Talk outline for Saturday**\n- [ ] **Fourth thing**\n\n## Alex Rivera\n\n"
                              "## Kit\n\n## Waiting on others\n\n## Someday\n\n## Done\n")
# Friday 2027-01-08: it plans Monday 11 to Friday 15.
cal = [ev("2027-01-11", "08:00", "09:30", "Standup"), ev("2027-01-11", "13:00", "17:00", "Workshop"),
       ev("2027-01-12", "08:00", "17:00", "Offsite"), ev("2027-01-13", "11:30", "13:30", "Review"),
       ev("2027-01-14", "08:00", "12:00", "Planning"), ev("2027-01-15", "08:00", "17:00", "Training")]
(kit / "cal.json").write_text(json.dumps(cal))
rc, out, err = run(home, kit, "kit-meetload", "focus", "--json", str(kit / "cal.json"), "--profile", "work", "--dry-run",
                   KIT_TODAY="2027-01-08", FOCUS_AVOID="Mon-Fri 09:30-11:30")
ok(rc == 0 and "Focus blocks for the week's priorities (Ship the capacity model, Draft the DR runbook, Talk outline "
   "for Saturday)" in out, "the three priorities come from the Sprint section", out + err)
blocks = [ln.strip() for ln in out.splitlines() if ln.startswith("  ") and " for " in ln and ":" in ln]
ok(len(blocks) == 3, "three blocks", out)
busy = {"Mon 11-Jan": [("08:00", "09:30"), ("09:30", "11:30"), ("13:00", "17:00")],
        "Wed 13-Jan": [("09:30", "13:30")], "Thu 14-Jan": [("08:00", "12:00")]}
clash = []
for b in blocks:
    day, rest = b[:10], b[11:]
    start = rest[:5]
    endm = int(start[:2]) * 60 + int(start[3:]) + 120
    for a, z in busy.get(day, []):
        if int(a[:2]) * 60 + int(a[3:]) < endm and int(z[:2]) * 60 + int(z[3:]) > int(start[:2]) * 60 + int(start[3:]):
            clash.append(b)
    if day in ("Tue 12-Jan", "Fri 15-Jan"):
        clash.append(b)
ok(not clash, "no block over a meeting, the FOCUS_AVOID hours, or a full day", blocks)
# Only Wednesday and Thursday have two free hours, so two blocks share Thursday, back to back and not overlapping.
ok(sorted(b.split(": ", 1)[1] for b in blocks) == ["Draft the DR runbook", "Ship the capacity model",
                                                   "Talk outline for Saturday"]
   and "Thu 14-Jan 12:00" in out and "Thu 14-Jan 14:00" in out and "Wed 13-Jan 13:30" in out,
   "one block per priority, the longest stretches first, none overlapping", blocks)
rc, out, err = run(home, kit, "kit-meetload", "focus", "--json", str(kit / "cal.json"), "--profile", "work",
                   "--priorities", "Only this", KIT_TODAY="2027-01-08", FOCUS_AVOID="Mon-Fri 09:30-11:30")
ok(rc == 0 and "Focus: Only this" in (kit / "briefs/focus-plan-2027-01-08.txt").read_text()
   and list((kit / "briefs/holds").rglob("*.ics")), "without --dry-run: the plan, and holds drafted for you to save",
   out + err)
# The rest day: a Saturday's planned week never gets a block on it (weekdays only), and a Friday-night rest day
# with midnight bounds starts Saturday, so it leaves Friday alone.
home2, kit2 = fresh('REST_DAY="friday"\nREST_DAY_BOUNDS="midnight"\n')
(kit2 / "cal.json").write_text("[]")
rc, out, err = run(home2, kit2, "kit-meetload", "focus", "--json", str(kit2 / "cal.json"), "--profile", "work",
                   "--priorities", "A; B; C", "--dry-run", KIT_TODAY="2027-01-08", REST_DAY="friday")
ok(rc == 0 and "Fri 15-Jan" not in out and out.count(" for 2h00: ") == 3, "never on the rest day", out + err)

# ---- meeting series declutter
home, kit = fresh()
lib = kit / "library/artifacts/proj/meetings"
lib.mkdir(parents=True)
days = ["2026-12-03", "2026-12-10", "2026-12-17", "2026-12-24", "2026-12-31"]
cal = []
for i, d in enumerate(days):
    cal.append(ev(d, "10:00", "11:00", "Vendor sync", recurring=True, organizer="sam@example.com",
                  my_response="declined" if i >= 2 else "accepted"))
    cal.append(ev(d, "14:00", "15:00", "Platform weekly", recurring=True, organizer="kim@example.com"))
    cal.append(ev(d, "16:00", "17:00", "Architecture council", recurring=True))
    cal.append(ev(d, "09:00", "09:30", "Ops review", recurring=True, organizer="lee@example.com"))
    cal.append(ev(d, "11:30", "12:00", "Design sync", recurring=True))
    cal.append(ev(d, "12:30", "13:00", "Cost review", recurring=True))
    # The scribe's own form: attendees by role, and the owner's actions as "owner: owner".
    (lib / f"{d}-design-sync.md").write_text("# Design sync\n\nAttendees: PM, Architect, DBA\n\n## Actions\n\n"
                                            "- [action] Check the index plan | owner: DBA | due: no date | project: x | "
                                            "source: [Architect]\n")
    (lib / f"{d}-cost-review.md").write_text("# Cost review\n\nAttendees: PM, Architect\n\n## Actions\n\n"
                                            + ("- [action] Send the model | owner: owner | due: no date | project: x | "
                                               "source: [PM]\n" if i == 4 else "- [action] Re-run it | owner: PM | "
                                               "due: no date | project: x | source: [PM]\n"))
    (lib / f"{d}-ops-review.md").write_text("# Ops review\n\n## Attendees\n\n- Kim\n- Lee\n\n## Notes\n\n- Lee: "
                                           "paging is fine\n")
    (lib / f"{d}-platform-weekly.md").write_text(
        "# Platform weekly\n\nAttendees: Alex Rivera, Kim, Lee\n\n## Actions\n\n- Kim to patch the cluster\n")
    (lib / f"{d}-architecture-council.md").write_text(
        "# Architecture council\n\nAttendees: Alex, Lee\n\n## Decisions\n\n"
        + ("- Alex to write the ADR\n" if i == 3 else "- Lee to review\n"))
(kit / "cal.json").write_text(json.dumps(cal))
rc, out, err = run(home, kit, "kit-meetload", "declutter", "--json", str(kit / "cal.json"), "--weeks", "6",
                   KIT_TODAY="2027-01-02")
ok(rc == 0 and "Vendor sync: the last three, declined, declined, declined" in out, "declined three times running",
   out + err)
ok("Platform weekly: the last three, no part, no part, no part" in out,
   "sat through without a part three times (the attendee list doesn't count)", out)
ok("Architecture council" not in out, "a part in one of the last three: not listed", out)
ok("Ops review: the last three, skipped, skipped, skipped" in out,
   "skipped: the minutes' attendee list (a heading with bullets) names people, and not you", out)
ok("Design sync: the last three, no part, no part, no part" in out,
   "a list of roles isn't taken as skipped; with no action of yours and no mention, no part", out)
ok("Cost review" not in out, "an action you own (owner: owner) is a part", out)
rc, out, err = run(home, kit, "kit-meetload", "declutter", "--json", str(kit / "cal.json"), "--write",
                   KIT_TODAY="2027-01-02")
d = kit / "briefs/drafts/declutter-vendor-sync.md"
ok(rc == 0 and d.exists() and "To: sam@example.com" in d.read_text() and "step out of the series" in d.read_text()
   and "nothing was sent" in d.read_text() and "I haven't made the last three Vendor sync" in d.read_text(),
   "--write drafts the note to the organizer; nothing is sent", out + err)
d2 = kit / "briefs/drafts/declutter-platform-weekly.md"
ok(d2.exists() and "I've had no part in the last three Platform weekly" in d2.read_text()
   and d2.read_text().rstrip().split("\n")[-3] == "Alex", "the note signs with your first name", d2.read_text() if d2.exists() else "")

# ---- the principles ledger
home, kit = fresh()
(kit / "memory/context/decisions.md").write_text("- **Folder:** `decisions/`\n")
(kit / "memory/context/principles.md").write_text("# Principles\n\n- **P1** Cloud first: ...\n- **P2** Buy before build\n"
                                                  "- **P3** Secure by design\n")
dd = kit / "library/decisions"
dd.mkdir(parents=True)
(dd / "ADR-0001-queue.md").write_text("# ADR-0001 Queue\n\nDate: 2026-10-05\n\nPrinciples: applies P1; waives P2 "
                                      "(no product fits)\n")
(dd / "ADR-0002-cache.md").write_text("# ADR-0002 Cache\n\nDate: 2026-11-12\n")
(dd / "ADR-0003-auth.md").write_text("# ADR-0003 Auth\n\nDate: 2026-12-01\n")
(dd / "ADR-0004-old.md").write_text("# ADR-0004 Old\n\nDate: 2026-06-01\n\nPrinciples: waives P3\n")
rc, out, err = run(home, kit, "kit-principles", "tag", "ADR-0002", "--waives", "P2", "--applies", "P3", "--why",
                   "vendor lock-in", KIT_TODAY="2026-12-14")
ok(rc == 0 and "ADR-0002: applies P3; waives P2 (vendor lock-in)." in out
   and (dd / "ADR-0002-cache.md").read_text().count("Principles") == 0, "tag: kept in the ledger, the ADR unchanged",
   out + err)
rc, out, err = run(home, kit, "kit-principles", "tag", "ADR-0003", "--waives", "P2,P9", KIT_TODAY="2026-12-14")
ok("Not in your principles list: P9" in out, "a principle that isn't on the list is pointed out", out)
rc, out, err = run(home, kit, "kit-principles", KIT_TODAY="2026-12-14")
ok(rc == 0 and out.startswith("# Principles, 2026Q4") and "3 ADRs this quarter" in out, "the quarter's view", out + err)
ok("- P2 Buy before build: waived 3 times, applied 0: ADR-0001 (no product fits); ADR-0002 (vendor lock-in); ADR-0003"
   in out, "the most-waived first, with the ADRs and why", out)
ok("P3" in out.split("## Waived most")[1] and "ADR-0004" not in out, "an ADR from another quarter isn't counted", out)
rc, out, err = run(home, kit, "kit-principles", "report", "--quarter", "2026Q4", "--write", KIT_TODAY="2026-12-14")
ok(rc == 0 and (dd / "principles-2026Q4.md").exists(), "report --write saves the quarter as evidence", out + err)
rc, out, err = run(home, kit, "kit-principles", "brief", KIT_TODAY="2027-01-05")
ok(out.startswith("Principles waived most last quarter (2026Q4)\n- P2 Buy before build: waived 3 times"),
   "the first weekly review of a quarter: last quarter's most-waived", out + err)
rc, out, err = run(home, kit, "kit-principles", "brief", KIT_TODAY="2027-02-05")
ok(out == "", "not later in the quarter", out)

home2, kit2 = fresh()
rc, out, err = run(home2, kit2, "kit-principles", "brief", KIT_TODAY="2027-01-05")
ok(rc == 0 and out == "" and err == "", "no decisions folder: the weekly review's call says nothing", (out, err))
rc, out, err = run(home2, kit2, "kit-principles")
ok(rc == 1 and "no decisions folder" in err, "but asked directly, it says why", err)

print(f"\nwork week tests: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
