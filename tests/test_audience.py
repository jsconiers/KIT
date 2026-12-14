#!/usr/bin/env python3
"""kit_audience (1.8.25): with PUBLISH_PERSONAL off, the brief published for the phone carries only what's known to
be work. One fixture per kind of private section (a prayer list, premarital counseling, a clerk's records, grief
care, a hook that says nothing, a heading the old word list never knew), each with a made-up marker that must not
be published; a hook that declares itself work, and one that's mixed; the sections Kit builds as work; and the
hooks' declarations themselves. Made-up data only.

Run: python3 tests/test_audience.py
"""
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SHARED = HERE.parent / "shared"
sys.path.insert(0, str(SHARED))
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp())
home = tmp / "home"
kit = home / "Claude/Agents/kit"
od = tmp / "OneDrive - Example"
(kit / "briefs").mkdir(parents=True)
(kit / ".install/brief.d").mkdir(parents=True)
od.mkdir()
os.environ["KIT_DIR"] = str(kit)
os.environ["HOME"] = str(home)
import kit_audience as ka  # noqa: E402
import kit_inbox as ki  # noqa: E402

# The hooks and what each wrote (briefs/extra-HOOK.txt; the first line is its section's title in the brief).
hooks = {
    "63-premarital": ("#!/bin/zsh\n# Brief hook: premarital counseling.\n# kit-audience: care\n", "Premarital counseling"),
    "79-prayer": ("#!/bin/zsh\n# kit-audience: church\n", "Prayer list"),
    "78-clerk": ("#!/usr/bin/env python3\n# kit-audience: church\nprint('x')\n", "Clerk's records"),
    "64-grief": ("#!/bin/zsh\n# kit-audience: care\n", "Grief-care milestones"),
    "70-quiet": ("#!/bin/zsh\n# a hook that doesn't say who it's for\n", "Neighbors"),
    "71-odd": ("#!/bin/zsh\n# kit-audience: everyone\n", "Odd one"),
    "72-sprint": ("#!/bin/zsh\n# kit-audience: work\n", "Platform sprint board"),
    "73-mixed": ("#!/bin/zsh\n# kit-audience: mixed\n", "Loose threads"),
}
for name, (script, title) in hooks.items():
    (kit / ".install/brief.d" / name).write_text(script)
    (kit / "briefs" / f"extra-{name}.txt").write_text(f"{title}\nline\n")
(kit / "briefs/extra-ppmx-pulse.txt").write_text("Project pulse\nx\n")      # one of Kit's own, work
(kit / "briefs/extra-author.txt").write_text("Book sales\nx\n")             # one of Kit's own, personal
(kit / "briefs/extra-nobody.txt").write_text("Mystery section\nx\n")        # no hook and not Kit's: private

check(ka.hook_audience(kit / ".install/brief.d/63-premarital") == "care", "a hook declares its audience in a comment")
check(ka.hook_audience(kit / ".install/brief.d/78-clerk") == "church", "in a Python hook too")
check(ka.hook_audience(kit / ".install/brief.d/70-quiet") == "", "a hook that doesn't say: nothing declared")
check(ka.hook_audience(kit / ".install/brief.d/71-odd") == "private", "an unknown audience counts as private")
ex = ka.extra_sections(kit)
check(ex.get("Premarital counseling") == "care" and ex.get("Neighbors") == "private" and ex.get("Project pulse") == "work"
      and ex.get("Book sales") == "personal" and ex.get("Mystery section") == "private",
      "extra sections: declared, Kit's own, or private", str(ex))
check(all(a in ka.AUDIENCES for a in ka.BUILTIN_EXTRAS.values()), "Kit's own list uses only known audiences")

(kit / "QUEUE.md").write_text("# Queue\n\n## Alex\n\n- [ ] **Work item** [work] (added 01-Dec-2026)\n\n## Done\n")
brief = kit / "briefs/2026-12-14.md"
brief.write_text("""# Kit brief: Mon 14-Dec-2026

Two problems in health.txt. [work] the audit's due Friday.

## To-dos

- Overdue: **Ship the WORKTODO deck** [work]
- Dentist (personal)
- Call PERSONALTODO about the roof

## Premarital counseling

- Ana and Ben: MARKER-PREMARITAL session 3 today [work]

## Prayer list (4)

- Pat: MARKER-PRAYER healing

## Clerk's records

- MARKER-CLERK transfer letter for Grace

## Grief-care milestones

### This week

- MARKER-GRIEF call the Ruiz family

## Neighbors

- MARKER-UNDECLARED Lee's fence

## Odd one

- MARKER-ODD

## Mystery section

- MARKER-MYSTERY [work]

## Book sales

- MARKER-BOOK 12 copies

## Platform sprint board

- WORKHOOK 3 stories left

## Loose threads

- WORKMIXED reply to the vendor [work]
- MARKER-MIXED call Mom

## Meeting actions

- A3 WORKACTION send the RFC (owner: architect)
- A4 MARKER-PASTORAL pastoral visit follow-up

## Commitments (2 proposed)

- WORKCOMMIT draft the vendor memo

## Project pulse

- WORKPULSE two projects behind

## Health check

- MARKER-HEALTH blood pressure log

## Calendar

- 09:00 WORKMEET standup [work]
- 18:00 MARKER-CAL choir rehearsal

## Phone approval

Code for this work list: **ABC123** (today only).
""")
cfg = {"ONEDRIVE_PUBLISH_DIR": str(od / "Kit"), "ONEDRIVE_ALLOWED_PREFIX": str(od)}
okp, msg = ki.publish(brief, "morning", cfg)
out = (od / "Kit/latest-morning.html").read_text()
check(okp, "published", msg)
for marker in ("MARKER-PREMARITAL", "MARKER-PRAYER", "MARKER-CLERK", "MARKER-GRIEF", "MARKER-UNDECLARED", "MARKER-ODD",
               "MARKER-MYSTERY", "MARKER-BOOK", "MARKER-MIXED", "MARKER-PASTORAL", "MARKER-HEALTH", "MARKER-CAL",
               "PERSONALTODO", "Dentist"):
    check(marker not in out, f"left out: {marker}")
for heading in ("Premarital counseling", "Prayer list", "Clerk", "Grief", "Neighbors", "Mystery section", "Book sales"):
    check(heading not in out, f"no heading either: {heading}")
for marker in ("Kit brief: Mon 14-Dec-2026", "WORKTODO", "the audit", "WORKHOOK", "WORKMIXED", "WORKACTION",
               "WORKCOMMIT", "WORKPULSE", "WORKMEET", "ABC123", "To-dos", "Calendar"):
    check(marker in out, f"published: {marker}")

# Personal publishing on: everything, as before.
okp, msg = ki.publish(brief, "morning", dict(cfg, PUBLISH_PERSONAL="on"))
out = (od / "Kit/latest-morning.html").read_text()
check("MARKER-PRAYER" in out and "MARKER-PREMARITAL" in out, "PUBLISH_PERSONAL=on publishes the whole brief")

# The filter alone: an extra with a title the model changed a little still matches; one it renamed is just mixed.
md = "# T\n\n## Prayer list:\n\n- MARKER-A [work]\n\n## Prayers this week\n\n- MARKER-B\n- WORKB [work]\n"
got = ka.work_only(md, {"Prayer list": "church"})
check("MARKER-A" not in got and "MARKER-B" not in got and "WORKB" in got,
      "a near-match title is still its section; a renamed one keeps only [work] lines", got)

shutil.rmtree(tmp, ignore_errors=True)
print()
print("audience tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
