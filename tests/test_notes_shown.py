#!/usr/bin/env python3
"""The release notes appear in one morning brief, then are marked shown (1.8.41). The run's model used to copy the
notes and replace them with "Shown in the brief for DATE.", and an unattended run may not copy files in briefs/
(it needs approval), so the same notes came back every morning. Now `kit-version notes-shown`, which
`kit-briefprep delivered morning` runs once the brief went, does it: only when the brief has its "What changed in
Kit" section; a dated copy beside the earlier ones (a second the same day keeps the first); nothing for notes
already shown; and the morning prompt no longer asks the model to touch the file. Made-up notes only.

Run: python3 tests/test_notes_shown.py
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-version"
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-notes-"))
kit = tmp / "kit"
briefs = kit / "briefs"
briefs.mkdir(parents=True)
notes = briefs / "kit-release-notes.md"
NOTES = "# What changed in Kit\n\nUpdated 2026-12-21 13:17: 1.0.1 (abc1234) to 1.0.2 (def5678).\n\n- A new thing.\n"


def run(*args, day="2026-12-22"):
    env = dict(os.environ, KIT_DIR=str(kit), KIT_TODAY=day, HOME=str(tmp))
    r = subprocess.run([sys.executable, str(TOOL), "notes-shown", *args], capture_output=True, text=True, env=env,
                       timeout=60)
    return r.returncode, r.stdout + r.stderr


notes.write_text(NOTES)
(briefs / "2026-12-22.md").write_text("# Morning brief\n\n## To-dos\n\n- one\n")
rc, out = run()
check(rc == 0 and "no \"What changed in Kit\" section" in out and notes.read_text() == NOTES,
      "a brief that didn't show them leaves the notes waiting", out)
(briefs / "2026-12-22.md").write_text("# Morning brief\n\n## What changed in Kit (1.0.1 to 1.0.2)\n\n- A new thing.\n")
rc, out = run()
check(rc == 0 and "marked shown (kept as kit-release-notes-2026-12-22.md)" in out, "a brief that showed them", out)
check(notes.read_text() == "Shown in the brief for 2026-12-22.\n", "the notes become one line, so they appear once")
check((briefs / "kit-release-notes-2026-12-22.md").read_text() == NOTES, "and the dated copy keeps them")
rc, out = run()
check("no release notes waiting" in out and len(list(briefs.glob("kit-release-notes-*.md"))) == 1,
      "run again: nothing to do", out)
notes.write_text(NOTES.replace("1.0.2", "1.0.3"))
rc, out = run()
check((briefs / "kit-release-notes-2026-12-22-2.md").exists()
      and (briefs / "kit-release-notes-2026-12-22.md").read_text() == NOTES,
      "a second update the same day keeps the first day's copy", out)
notes.write_text(NOTES)
(briefs / "2026-12-23.md").write_text("# Morning brief\n\n### What changed in Kit\n- x\n")
rc, out = run("--date", "2026-12-23")
check("kept as kit-release-notes-2026-12-23.md" in out, "--date names the brief (a heading of any level)", out)
notes.unlink()
rc, out = run()
check(rc == 0 and "no release notes waiting" in out, "no notes at all: nothing to do", out)

# kit-briefprep runs it once the morning brief went (never on a test run); the prompt leaves the file to Kit.
bp = (REPO / "shared/bin/kit-briefprep").read_text(encoding="utf-8")
body = bp.split("def delivered(mode, test):", 1)[1].split("\ndef ", 1)[0]
check('run(["kit-version", "notes-shown"])' in body and body.index("if test:") < body.index("notes-shown"),
      "kit-briefprep delivered morning runs it, and a test run doesn't")
prompt = (REPO / "shared/morning/prompt.md").read_text(encoding="utf-8")
check("Leave the file as it is" in prompt and "copy the file to briefs/kit-release-notes" not in prompt,
      "the morning prompt no longer asks the model to copy or replace the notes")

shutil.rmtree(tmp, ignore_errors=True)
print()
print("release notes tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
