#!/usr/bin/env python3
"""Tests for kit-audio-brief: the spoken script (counts by default; --named adds personal to-dos, dates, and
renewals), what it always leaves out ([work], pastoral care, long numbers, paths and links), a stale personal text
refused, the length cap, the audio through fake say/afconvert/espeak programs (the AIFF fallback too), the folder
kept out of history, pruning, Kit Output delivery, the config keys, and the morning runs' hook (AUDIO_BRIEF, off by
default). Synthetic Kit folder; no real speech engine is needed.

  python3 tests/test_audio_brief.py
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-audio-brief"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-audio-"))
KIT = TMP / "kit"
BIN = TMP / "fakebin"
BIN.mkdir()
(KIT / "briefs").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
CONFIG = KIT / ".install/shared/morning/config"
CONFIG.write_text('OWNER_NAME="Alex"\n')
PERSONAL = KIT / "briefs/latest-text-personal.txt"
PERSONAL.write_text("Kit · Thu 10-Dec\nPersonal to-dos: 1 overdue, 2 due today\n"
                    "Trading: chop regime · wait; see https://example.com/x\n2 dates this week\n"
                    "Pastoral follow-ups: 2 due\nUpkeep: 2 due (personal)\nFull brief: briefs/2026-12-10.md\n")
(KIT / "QUEUE.md").write_text(
    "# Queue\n\n## You\n\n- [ ] **Renew passport photo**: due 04-Dec-2026 (added 01-Nov-2026)\n"
    "- [ ] **Call the dentist**: due 10-Dec-2026\n- [ ] **Review the GDS** [work]: due 10-Dec-2026\n"
    "- [ ] **Pick up the dry cleaning**: due 12-Dec-2026\n- [ ] **Pay card 4111 1111 1111 1111**: due 10-Dec-2026\n"
    "- [ ] **Move the files in ~/Documents/old to the archive**: due 11-Dec-2026\n"
    "- [ ] **Plan the spring trip**: due 30-Dec-2026\n- [ ] **No date at all**\n\n## Kit\n\n- [ ] **Kit's own**: due 10-Dec-2026\n\n"
    "## Done\n\n- [x] **Old one**: You, done 01-Dec-2026\n")
# kit-dates and kit-expiry stand-ins beside a copy of the tool, so --named reads their briefs
SHARED = TMP / "shared"
(SHARED / "bin").mkdir(parents=True)
shutil.copy(TOOL, SHARED / "bin/kit-audio-brief")
shutil.copy(REPO / "shared/kit_daily.py", SHARED / "kit_daily.py")
shutil.copy(REPO / "shared/kit_spoken.py", SHARED / "kit_spoken.py")     # how a line is said aloud (1.9.7: its own module)
kitbase.base(SHARED)
(SHARED / "bin/kit-dates").write_text(
    "import sys\nprint('TOMORROW Fri 11-Dec: Sam\\'s birthday (son). Action: card. Draft needed: briefs/cards/x.md')\n"
    "print('[work] Mon 14-Dec (in 4 days): Dana\\'s work anniversary.')\n")
(SHARED / "bin/kit-expiry").write_text("print('Renew Sat 12-Dec-2026 (in 2 days): Car registration. Online at https://dmv.example')\n")
LIB_SEEN = TMP / "library-args.txt"
(SHARED / "bin/kit-library").write_text(
    "import sys, pathlib\npathlib.Path(%r).write_text(' '.join(sys.argv[1:]))\n" % str(LIB_SEEN))
COPY = SHARED / "bin/kit-audio-brief"


def fake(name, body):
    p = BIN / name
    p.write_text("#!/bin/sh\n" + body)
    p.chmod(0o755)


# say: writes the -o file (fails when asked for AAC if SAY_NO_AAC is set); afconvert: copies; espeak: writes -w
fake("say", 'all="$*"; out=""; aac=""\nwhile [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift;; --data-format=aac) aac=1;; '
            'esac; shift; done\n[ -n "$aac" ] && [ -n "$SAY_NO_AAC" ] && exit 1\n'
            'head -c 4000 /dev/zero > "$out"\necho "$all" > "$out.args"\n')
fake("afconvert", 'eval last=\\${$#}\nhead -c 3000 /dev/zero > "$last"\n')
fake("espeak", 'out=""\nwhile [ $# -gt 0 ]; do case "$1" in -w) out="$2"; shift;; esac; shift; done\n'
               'head -c 5000 /dev/zero > "$out"\n')


def run(*args, tool=TOOL, today="2026-12-10", **env):
    e = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=today, HOME=str(TMP), PATH=f"{BIN}:{os.environ['PATH']}")
    e.update(env)
    r = subprocess.run([sys.executable, str(tool), *map(str, args)], capture_output=True, text=True, timeout=60,
                       env=e)
    return r.returncode, r.stdout + r.stderr


code, out = run("--script")
ok(code == 0 and out.startswith("Good morning. Here's your personal brief for Thursday, December 10."),
   "counts: the greeting with the spoken date", out)
ok("Personal to-dos: 1 overdue, 2 due today." in out and "2 dates this week." in out and "Upkeep: 2 due." in out,
   "counts: the personal text's lines", out)
ok("https" not in out and "example.com" not in out and "Full brief" not in out and "briefs/" not in out,
   "links, paths, and the Full brief line are left out", out)
ok("Pastoral" not in out, "a pastoral line is never spoken", out)
ok("Trading: chop regime, wait." in out, "the middle dot becomes a pause; a link goes with its 'see'", out)
ok("dentist" not in out and "passport" not in out, "counts mode names no to-dos", out)

code, out = run("--script", "--named")
ok("Overdue: Renew passport photo, due December 4." in out, "named: overdue with its date", out)
ok("Due today: Call the dentist." in out, "named: due today", out)
ok("Coming up: " in out and "Pick up the dry cleaning, Saturday" in out and "spring trip" not in out,
   "named: the next three days only", out)
ok("Review the GDS" not in out and "Kit's own" not in out and "Old one" not in out,
   "named: no [work], Kit's, or done items", out)
ok("4111" not in out and "Pay card" not in out, "a line with a long number is dropped whole", out)
ok("Move the files to the archive, Friday" in out, "a path inside a to-do is left out, with its preposition", out)
ok(out.rstrip().endswith("That's your brief."), "it ends", out)

code, out = run("--script", "--named", tool=COPY)
ok("Dates: Tomorrow, Friday, December 11: Sam's birthday (son). Action: card. A draft is needed" in out,
   "named: personal dates from kit-dates, spoken", out)
ok("Dana" not in out, "named: [work] dates left out", out)
ok("Renewals: Renew Saturday, December 12 (in 2 days): Car registration. Online." in out and "dmv" not in out,
   "named: renewals, without the link", out)

CONFIG.write_text('OWNER_NAME="Alex"\nAUDIO_BRIEF_DETAIL="named"\n')
code, out = run("--script")
ok("Due today: Call the dentist." in out, "AUDIO_BRIEF_DETAIL=named in the config", out)
code, out = run("--script", "--counts")
ok("dentist" not in out, "--counts wins over the config", out)
CONFIG.write_text('OWNER_NAME="Alex"\n')

PERSONAL.write_text("Kit · Thu 10-Dec-2026\nPersonal to-dos: 3 due today\nFull brief: briefs/2026-12-10.md\n")
code, out = run("--script")
ok(code == 0 and "3 due today" in out, "a date line with the year still counts as today's", out)
PERSONAL.write_text("Personal to-dos: 4 due today\n")
code, out = run("--script", today=__import__("datetime").date.today().isoformat())   # real clock: the file was written a moment ago, so the day this run is told has to be the real one
ok(code == 0 and "4 due today" in out, "no date line: written today counts", out)
PERSONAL.write_text("Kit · Thu 10-Dec\nPersonal to-dos: 1 overdue, 2 due today\nFull brief: briefs/2026-12-10.md\n")
code, out = run("--script", today="2026-12-11")
ok(code == 1 and "no personal text for 11-Dec-2026" in out, "yesterday's personal text is refused", out)
code, out = run("--script", "--named", today="2026-12-11")
ok(code == 0 and "Friday, December 11" in out and "Personal to-dos: 1 overdue" not in out,
   "named still speaks the to-dos without a fresh text", out)

big = "\n".join(f"- [ ] **Errand number {i} with a fairly long description to pad it out**: due 10-Dec-2026"
                for i in range(80))
q = (KIT / "QUEUE.md").read_text()
(KIT / "QUEUE.md").write_text(q.replace("## Kit", big + "\n\n## Kit"))
code, out = run("--script", "--named")
ok(len(out) <= 2800 and "more on your list" in out, "the length cap ends with how many more", len(out))
(KIT / "QUEUE.md").write_text(q)

PERSONAL.write_text("Kit · Thu 10-Dec\nNothing today.\nFull brief: briefs/2026-12-10.md\n")
code, out = run("--script")
ok("Nothing personal on the list today." in out, "a quiet day says so", out)
PERSONAL.write_text("Kit · Thu 10-Dec\nPersonal to-dos: 2 due today\nFull brief: briefs/2026-12-10.md\n")

code, out = run(KIT_AUDIO_ENGINE="say")
audio = KIT / "briefs/audio/brief-2026-12-10.m4a"
ok(code == 0 and audio.exists() and "briefs/audio/brief-2026-12-10.m4a" in out, "say: an m4a", out)
ok((KIT / "briefs/audio/.gitignore").read_text() == "*\n", "the audio folder keeps itself out of history")
code, out = run("--voice", "Samantha", "--rate", "190", KIT_AUDIO_ENGINE="say")
args = (KIT / "briefs/audio/brief-2026-12-10.m4a.args").read_text()
ok("-v Samantha" in args and "-r 190" in args, "voice and rate reach say", args)
code, out = run("--voice", "x; rm -rf /", KIT_AUDIO_ENGINE="say")
ok(code == 1 and "use a name from kit-audio-brief voices" in out, "an odd voice name is refused", out)
code, out = run("--rate", "900", KIT_AUDIO_ENGINE="say")
ok(code == 1 and "80 to 400" in out, "an odd rate is refused", out)
for f in (KIT / "briefs/audio").glob("brief-*"):
    f.unlink()
code, out = run(KIT_AUDIO_ENGINE="say", SAY_NO_AAC="1")
ok(code == 0 and audio.exists() and not (KIT / "briefs/audio/brief-2026-12-10.aiff").exists(),
   "say without AAC: AIFF, then afconvert to m4a", out)
code, out = run(KIT_AUDIO_ENGINE="espeak")
wav = KIT / "briefs/audio/brief-2026-12-10.wav"
ok(code == 0 and wav.exists() and not audio.exists(), "espeak: a wav, replacing the day's earlier file", out)
for day in range(1, 10):
    (KIT / f"briefs/audio/brief-2026-12-0{day}.wav").write_bytes(b"x" * 2000)
code, out = run("--keep", "3", KIT_AUDIO_ENGINE="espeak")
left = sorted(p.name for p in (KIT / "briefs/audio").glob("brief-*.wav"))
ok(left == ["brief-2026-12-08.wav", "brief-2026-12-09.wav", "brief-2026-12-10.wav"], "--keep prunes the oldest", left)
code, out = run("--deliver", tool=COPY, KIT_AUDIO_ENGINE="espeak")
seen = LIB_SEEN.read_text() if LIB_SEEN.exists() else ""
ok(code == 0 and "deliver" in seen and "--kind other --sub Audio brief --name Morning brief.wav --no-date --replace"
   in seen and "Kit Output > Other > Audio brief" in out, "--deliver hands it to kit-library", seen + out)
code, out = run(KIT_AUDIO_ENGINE="none")
ok(code == 1 and "no speech engine here" in out, "no engine: says so", out)

ex = (REPO / "shared/morning/config.example").read_text()
ok('AUDIO_BRIEF="off"' in ex and 'AUDIO_BRIEF_DETAIL="counts"' in ex, "config.example: the keys, off by default")
sh = (REPO / "platform/mac/morning/run.sh").read_text()
ps = (REPO / "platform/windows/morning/run.ps1").read_text()
ok('"${AUDIO_BRIEF:-off}" = "on"' in sh and "kit-audio-brief" in sh, "run.sh: the hook, off by default")
ok('(Cfg "AUDIO_BRIEF" "off") -eq "on"' in ps and "kit-audio-brief" in ps, "run.ps1: the same hook")
ok(sh.index("kit-audio-brief") < sh.index('decide send "${sa[@]}"'), "run.sh: the audio is made before the text goes")
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-audio-brief tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
