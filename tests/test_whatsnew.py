#!/usr/bin/env python3
"""Tests for kit-whatsnew, the monthly "what Kit can do now" note (1.8.18): releases dated in the window (last month,
a named month, the last N days), each Added entry to its first sentence, the other sections counted, [Unreleased]
left out, your own additions from CHANGELOG.private.md marked personal; --brief names the new things; --write saves
briefs/whatsnew-YYYY-MM.md and keeps one already there; --json. A throwaway Kit folder.

  python3 tests/test_whatsnew.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-whatsnew"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-whatsnew-"))
KIT = TMP / "kit"
(KIT / ".install").mkdir(parents=True)
(KIT / ".install/CHANGELOG.md").write_text("""# Changelog

## [Unreleased]

### Added
- Something not released yet: it shouldn't show.

## [2.1.0] - 2026-12-02

### Added
- The widget counter, `kit-widgets`: counts the widgets. It also sorts them.
- Faster briefs: the brief starts sooner; and the
  second line continues here.

### Fixed
- A crash.
- Another crash.

## [2.0.1] - 2026-11-20

### Added
- The gadget list, `kit-gadgets`: every gadget in one place.

### Changed
- The gadget order.

## [2.0.0] - 2026-10-30

### Added
- October's thing: too old for November.
""")
(KIT / ".install/CHANGELOG.private.md").write_text("""# Private changes

## [2.0.1] - 2026-11-21

### Added
- The garden desk, `kit-garden`: planting dates and watering.
""")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-03", PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV,
                       timeout=60, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("--month", "last")
ok(rc == 0 and out.startswith("# What Kit can do now, November 2026") and "1 release (2.0.1), 1 new ability." in out
   and "- The gadget list, `kit-gadgets`: every gadget in one place" in out and "- Also: 1 changed" in out,
   "last month: its release, the new abilities, the rest counted", out + err)
ok("October" not in out and "widget" not in out and "not released" not in out, "only the window; no Unreleased", out)
ok("## Your own desks (personal)" in out and "- The garden desk, `kit-garden`: planting dates and watering "
   "(21-Nov-2026)" in out, "your own additions, marked personal", out)
rc, out, _ = run("--days", "31")
ok("2 releases (2.0.1, 2.1.0), 3 new abilities." in out and "- The widget counter, `kit-widgets`: counts the widgets"
   in out and "It also sorts" not in out and "- Faster briefs: the brief starts sooner; and the second line continues "
   "here" in out and "- Also: 2 fixed" in out, "the last 31 days; entries to their first sentence; continued lines",
   out)
rc, out, _ = run("--month", "2026-12", "--brief", "--write")
ok(out.startswith("What Kit learned in December 2026: 1 release, 2 new abilities.") and "- The widget counter, "
   "`kit-widgets`" in out and "- Faster briefs" in out and "whatsnew-2026-12.md" in out,
   "--brief names the new things and points at the saved note", out)
note = KIT / "briefs/whatsnew-2026-12.md"
note.write_text("my edits")
rc, out, _ = run("--month", "2026-12", "--write")
ok(note.read_text() == "my edits", "--write keeps a note already there", note.read_text())
rc, out, _ = run("--month", "2026-12", "--write", "--force")
ok(note.read_text().startswith("# What Kit can do now, December 2026"), "--force replaces it")
rc, out, _ = run("--month", "2026-09", "--brief")
ok(rc == 0 and out == "", "nothing in the window: the brief section is empty", out)
rc, out, _ = run("--month", "last", "--json")
d = json.loads(out)
ok([r["version"] for r in d["releases"]] == ["2.0.1"] and d["personal"][0]["entries"][0].startswith("The garden"),
   "--json", d)
rc, _, err = run("--month", "nope")
ok(rc != 0 and "--month is last" in err, "a bad month", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-whatsnew tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
