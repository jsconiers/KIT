#!/usr/bin/env python3
"""One audience decision for every outbound field (1.8.41): once the run's sections are written, `kit-audience
record` decides, once, who each is for and what each place gets of it (briefs/audience-RUN.json), and both the
audience preview and publishing read that one record, so the preview shows exactly what goes. The three handoff
producers (work, church, personal) in every combination, with PUBLISH_PERSONAL off and on, with and without a hook
that gives one of their titles another audience (a conflict): the markers the preview shows under OneDrive must be
the markers published. A change in briefs/ after the record doesn't split them, and one file decision keeps Kit's
confidential folders (prayer requests among them) away from a second opinion and the model lane alike. Made-up data
only. python3 tests/test_audience_record.py"""
import datetime as dt
import itertools
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-audrec-"))
HOME = TMP / "home"
KIT = HOME / "Claude/Agents/kit"
OD = TMP / "OneDrive - Example"
for d in (KIT / "briefs", KIT / ".install/brief.d", KIT / ".install/shared/morning", OD):
    d.mkdir(parents=True, exist_ok=True)
os.environ.update(KIT_DIR=str(KIT), HOME=str(HOME))
sys.path.insert(0, str(SHARED))
import kit_audience as ka  # noqa: E402
import kit_inbox as ki  # noqa: E402
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:2500])


TODAY = dt.date.today()
BRIEF = KIT / "briefs" / f"{TODAY.isoformat()}.md"
SIDES = {"work": ("Handoffs", "WORKHANDOFF"), "church": ("Handoffs (church)", "CHURCHHANDOFF"),
         "personal": ("Handoffs (personal)", "PERSONALHANDOFF")}
MARKS = re.compile(r"\b(WORKHANDOFF|CHURCHHANDOFF|PERSONALHANDOFF|MINEHANDOFF|TITLEMARK)\b")
CLASH = KIT / ".install/brief.d/50-mine"


def env(**extra):
    return dict(os.environ, KIT_DIR=str(KIT), HOME=str(HOME), PYTHONDONTWRITEBYTECODE="1", **extra)


def tool(*args, **extra):
    return subprocess.run([sys.executable, str(SHARED / "bin" / args[0])] + list(args[1:]), capture_output=True,
                          text=True, env=env(**extra), timeout=120)


def setup(combo, clash, personal):
    b = KIT / "briefs"
    for f in list(b.glob("extra-*.txt")) + list(b.glob("audience-*.json")) + list(b.glob("preview-*.md")):
        f.unlink()
    if CLASH.exists():
        CLASH.unlink()
    for side in combo:
        title, mark = SIDES[side]
        (b / f"extra-handoffs-{side}.txt").write_text(f"{title}\n- {mark} check in with Sam\n", encoding="utf-8")
    sections = [(SIDES[s][0], SIDES[s][1]) for s in combo]
    if clash:   # a hook of yours that names its section "Handoffs" too, for you alone
        CLASH.write_text("#!/bin/sh\n# kit-audience: personal\necho Handoffs\n", encoding="utf-8")
        CLASH.chmod(0o755)
        (b / "extra-50-mine.txt").write_text("Handoffs\n- MINEHANDOFF my own list\n", encoding="utf-8")
        sections.append(("Handoffs", "MINEHANDOFF"))
    BRIEF.write_text("# Kit brief TITLEMARK\n\n" + "".join(f"## {t}\n\n- {m} check in with Sam\n\n" for t, m in sections),
                     encoding="utf-8")
    (KIT / ".install/shared/morning/config").write_text(
        f'ONEDRIVE_PUBLISH_DIR="{OD / "Kit"}"\nONEDRIVE_ALLOWED_PREFIX="{OD}"\nPUBLISH_PERSONAL="{"on" if personal else "off"}"\n',
        encoding="utf-8")


def previewed():
    """The markers the preview shows under OneDrive."""
    text = (KIT / "briefs/preview-morning.md").read_text(encoding="utf-8")
    part = text.split("## OneDrive", 1)[1].split("\n## ", 1)[0] if "## OneDrive" in text else ""
    return set(MARKS.findall(part)), text


def published(personal):
    cfg = {"ONEDRIVE_PUBLISH_DIR": str(OD / "Kit"), "ONEDRIVE_ALLOWED_PREFIX": str(OD),
           "PUBLISH_PERSONAL": "on" if personal else "off"}
    good, msg = ki.publish(str(BRIEF), "morning", cfg)
    html = (OD / "Kit/latest-morning.html").read_text(encoding="utf-8") if good else ""
    return set(MARKS.findall(html)), msg


# -- every combination: the preview shows what's published ---------------------------------------------------------
bad, wrong, cases = [], [], 0
for n in (1, 2, 3):
    for combo in itertools.combinations(SIDES, n):
        for clash in (False, True):
            for personal in (False, True):
                setup(combo, clash, personal)
                r = tool("kit-audience", "record", "--run", "morning")
                if r.returncode != 0:
                    bad.append((combo, clash, personal, "record", r.stderr))
                    continue
                r = tool("kit-audience", "preview", "--run", "morning", "--write")
                seen, text = previewed()
                went, msg = published(personal)
                cases += 1
                if seen != went:
                    bad.append((combo, clash, personal, sorted(seen), sorted(went)))
                want = {"TITLEMARK"} | ({SIDES[s][1] for s in combo} | ({"MINEHANDOFF"} if clash else set())
                                        if personal else ({"WORKHANDOFF"} if "work" in combo and not clash else set()))
                if went != want:
                    wrong.append((combo, clash, personal, sorted(went), sorted(want)))
ok(cases == 28 and not bad, f"in all {cases} cases the preview shows exactly what's published", bad[:3])
ok(not wrong, "and it's right: with PUBLISH_PERSONAL off only the work handoffs go, and not while another producer "
   "gives their title another audience; with it on, everything", wrong[:3])

# -- the record itself ----------------------------------------------------------------------------------------------
setup(("work", "church", "personal"), True, False)
tool("kit-audience", "record", "--run", "morning")
rec = json.loads((KIT / "briefs/audience-morning.json").read_text())
by = {pc["name"]: pc for pc in rec["pieces"]}
ok(set(by) == {"handoffs-work", "handoffs-church", "handoffs-personal", "50-mine"}
   and by["handoffs-work"]["producer"] == "Kit's handoffs-work" and by["50-mine"]["producer"] == "hook 50-mine"
   and by["50-mine"]["declared"] == "personal" and by["handoffs-work"]["source"] == "briefs/extra-handoffs-work.txt",
   "each piece: its producer, the audience it declares, and the file it came from", rec["pieces"])
ok(by["handoffs-work"]["decided"] == "conflict" and by["handoffs-work"]["decisions"]["onedrive"] == "none"
   and by["handoffs-church"]["decisions"] == {"phone": "whole", "work": "none", "onedrive": "none", "onedrive_all": "whole"},
   "and what each place gets: a conflict goes nowhere it could be wrong", [by["handoffs-work"], by["handoffs-church"]])
pv = tool("kit-audience", "preview", "--run", "morning").stdout
ok("Who each section is for (decided" in pv and "given different audiences by two producers" in pv,
   "the preview says who each section is for, and flags the conflict", pv[-1500:])
ok(oct((KIT / "briefs/audience-morning.json").stat().st_mode & 0o777) == "0o600" or os.name == "nt",
   "the record is owner-only")

# -- decided once: a change in briefs/ after the record doesn't split the preview from what's published ------------
setup(("work",), False, False)
tool("kit-audience", "record", "--run", "morning")
CLASH.write_text("#!/bin/sh\n# kit-audience: personal\necho Handoffs\n", encoding="utf-8")   # arrives after the record
(KIT / "briefs/extra-50-mine.txt").write_text("Handoffs\n- MINEHANDOFF my own list\n", encoding="utf-8")
tool("kit-audience", "preview", "--run", "morning", "--write")
seen, _ = previewed()
went, _ = published(False)
ok(seen == went == {"TITLEMARK", "WORKHANDOFF"}, "a section that appears after the record: both still go by the "
   "record", (seen, went))
(KIT / "briefs/audience-morning.json").unlink()
tool("kit-audience", "preview", "--run", "morning", "--write")
seen, text = previewed()
went, _ = published(False)
ok(seen == went == {"TITLEMARK"} and "No record for this run today" in text,
   "without a record both decide from briefs/ as it is now, and still agree", (seen, went))
rec = ka.write_record(KIT, "morning", TODAY - dt.timedelta(days=1))
ok(ka.load_record(KIT, "morning") is None and ka.extras_for(KIT, "morning") == ka.extra_sections(KIT),
   "yesterday's record isn't today's decision")

# -- the brief's runner writes it ------------------------------------------------------------------------------------
src = (SHARED / "bin/kit-briefprep").read_text(encoding="utf-8")
before = src.split("def before(", 1)[1].split("\ndef ", 1)[0]
ok(before.rstrip().endswith("return 0") and before.index('["kit-audience", "record", "--run", mode]')
   > max(before.index("together(steps"), before.index("for args, kw in last")),
   "kit-briefprep before records it after every section is written")

# -- one file decision: a second opinion and the model lane refuse the same folders --------------------------------
import kit_second_opinion as so  # noqa: E402
for rel in ("church/prayer/requests.md", "care/notes.md", "journal/2026-12.md", "letters/2026-credit-dispute/a.md",
            ".install/shared/morning/config"):
    p = KIT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("A private note.\n", encoding="utf-8")
outside = TMP / "draft.md"
outside.write_text("A draft of mine.\n", encoding="utf-8")
ok(so.protected(KIT / "church/prayer/requests.md", KIT) and ka.file_decision(KIT / "church/prayer/requests.md", KIT)
   and so.PROTECTED is ka.PROTECTED_FOLDERS, "prayer requests are on the one list, and the second opinion uses it")
ok(all(so.protected(KIT / rel, KIT) == ka.file_decision(KIT / rel, KIT) is not None for rel in (
    "care/notes.md", "journal/2026-12.md", "letters/2026-credit-dispute/a.md", ".install/shared/morning/config"))
   and ka.file_decision(outside, KIT) is None, "the second opinion and the file decision agree; a file of yours outside "
   "Kit's folder is yours to send")
cfg_models = KIT / ".install/shared/models.json"
for rel in ("church/prayer/requests.md", "care/notes.md"):
    r = tool("kit-lane", "run", "summarize", "--input", str(KIT / rel))
    ok(r.returncode == 2 and "confidential folders" in r.stderr, f"kit-lane refuses {rel.split('/')[0]}/ before any "
       "model is asked", r.stdout + r.stderr)
r = tool("kit-lane", "transcribe", str(KIT / "care/notes.md"))
ok(r.returncode == 2 and "confidential folders" in r.stderr, "and a recording kept there", r.stderr)

# -- 1.8.44 (N01): a private handoff nested under a work section stays out, and the work after it comes back --------
nested = """# Brief

## Commitments [work]
Intro WORK1
### Handoffs (church)
- CHURCHMARK visit
#### Notes
- CHURCHMARK2 detail
### Due this week
- WORK2 the deck
### Prayer list (private)
- PRIVMARK
### Risks
- WORK3
## Handoffs (personal)
### Commitments
- PERSMARK
## Commitments
- WORK4
"""
for ex in ({"Handoffs (church)": "church", "Handoffs (personal)": "personal", "Commitments [work]": "work",
            "Commitments": "work"}, {"Commitments [work]": "work", "Commitments": "work"}):
    got = ka.work_only(nested, ex)
    ok("MARK" not in got and all(f"WORK{i}" in got for i in (1, 2, 3, 4)) and "Handoffs" not in got,
       "each heading's audience holds at its own depth" + ("" if len(ex) > 2 else ", by its title when none declares it"),
       got)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\naudience record tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
