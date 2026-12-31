#!/usr/bin/env python3
"""kit-author blurbs (1.8.33): the endorsement tracker. An ask (with its draft, signed by AUTHOR_NAME and dated to
the launch less 60 days), options in any order, a reply, a quote with a thank-you draft, approval for the cover or
the page, who to follow up (no reply after BLURB_FOLLOWUP_DAYS, a yes with no quote), the list, removal, the brief's
counts (never a name or a quote), and an owner-only folder kept out of Kit's history. Synthetic data only.

Run: python3 tests/test_blurbs.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
fails = []


def check(cond, what, extra=""):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)
        if extra:
            print("     " + str(extra)[:1500].replace("\n", "\n     "))


tmp = pathlib.Path(tempfile.mkdtemp())
kit = tmp / "kit"
for d in (".install/shared/bin", ".install/shared/morning", ".install/logs"):
    (kit / d).mkdir(parents=True, exist_ok=True)
shutil.copy(ROOT / "shared/bin/kit-author", kit / ".install/shared/bin/kit-author")
for _p in (ROOT / "shared").glob("kit_author_*.py"):          # its parts (1.9.0)
    shutil.copy(_p, kit / ".install/shared" / _p.name)
shutil.copy(ROOT / "shared/kit_doctext.py", kit / ".install/shared/kit_doctext.py")
shutil.copy(ROOT / "shared/kit_daily.py", kit / ".install/shared/kit_daily.py")          # which kit_doctext stands on
kitbase.base(kit / ".install/shared")
(kit / ".install/shared/morning/config").write_text('AUTHOR_NAME="Sam Writer"\n')
TOOL = kit / ".install/shared/bin/kit-author"
env = dict(os.environ, KIT_DIR=str(kit), KIT_TODAY="2026-12-10", PYTHONUTF8="1")
BLURBS = kit / "author/blurbs"


def run(*args, **kw):
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=dict(env, **kw),
                       timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


try:
    run("book", "add", "The Lamp and the Road", "--launch", "2027-04-20")
    rc, o, e = run("blurbs", "ask", "The Lamp", "Dr. Ada Example", "--role", "author of Quiet Streams", "--draft")
    check(rc == 0 and "Asked Dr. Ada Example for an endorsement of The Lamp and the Road" in o and "Draft:" in o,
          "ask, matched to the book, with a draft", o + e)
    drafts = sorted((BLURBS / "drafts").glob("*-ask.md"))
    text = drafts[0].read_text() if drafts else ""
    check(text.startswith("Dear Dr. Example,") and "Your work as author of Quiet Streams" in text
          and "Fri 19-Feb-2027" in text
          and text.rstrip().endswith("Sam Writer"), "the ask: the role, the date it's needed by, signed", text)
    rc, o, e = run("blurbs", "ask", "--role", "pastor", "--via", "letter", "The Lamp and the Road", "Ben Sample",
                   "--date", "2026-11-20")
    check(rc == 0 and "Asked Ben Sample" in o and "Fri 20-Nov-2026" in o, "options before the names", o + e)
    rc, o, e = run("blurbs", "ask", "The Lamp and the Road", "Cy Placeholder", "--date", "2026-11-01")
    rc, o, e = run("blurbs", "ask", "The Lamp and the Road", "Ben Sample")
    check(rc == 1 and "already asked" in e, "the same person isn't asked twice", e)
    rc, o, e = run("blurbs", "ask", "The Lamp and the Road", "Dee", "--via", "pigeon")
    check(rc == 1 and "--via" in e, "a bad --via is refused", e)

    rc, o, e = run("blurbs", "reply", "The Lamp and the Road", "Cy", "--yes", "--date", "2026-11-05")
    check(rc == 0 and "Cy Placeholder said yes" in o, "reply, by the start of a name", o + e)
    rc, o, e = run("blurbs", "due")
    check("Ben Sample (no reply in 20 days)" in o and "Cy Placeholder (said yes; no quote in" in o
          and "Ada" not in o, "due: no reply after 14 days, and a yes with no quote", o + e)
    rc, o, e = run("blurbs", "followed", "The Lamp and the Road", "Ben", "--date", "2026-12-08")
    rc, o, e = run("blurbs", "due", "--draft")
    check("Ben" not in o and "Cy Placeholder" in o and "draft " in o, "a follow-up resets the clock; --draft", o + e)
    fu = sorted((BLURBS / "drafts").glob("*-follow-up.md"))
    check(fu and "I wanted to follow up" in fu[0].read_text(), "the follow-up draft", fu)

    rc, o, e = run("blurbs", "approve", "The Lamp and the Road", "Cy")
    check(rc == 1 and "no quote" in e, "approval needs a quote first", e)
    rc, o, e = run("blurbs", "quote", "The Lamp and the Road", "Cy", "--text",
                   "A luminous walk through grief and grace.", "--thanks")
    check(rc == 0 and "kept (7 words, received)" in o and "Thank-you draft:" in o, "the quote and a thank-you", o + e)
    rc, o, e = run("blurbs", "approve", "The Lamp and the Road", "Cy", "--use", "cover")
    check(rc == 0 and "approved for the cover" in o, "approved for the cover", o + e)
    rc, o, e = run("blurbs", "reply", "The Lamp and the Road", "Ada", "--no")

    rc, o, e = run("blurbs")
    check("The Lamp and the Road: 3 asked, 1 yes, 1 no, 1 quote(s) in, 1 approved; needed by Fri 19-Feb-2027" in o
          and '"A luminous walk through grief and grace."' in o, "the list", o + e)
    data = json.loads((BLURBS / "blurbs.json").read_text())
    check((os.name == "nt" or (oct(BLURBS.stat().st_mode & 0o777) == "0o700"
                               and oct((BLURBS / "blurbs.json").stat().st_mode & 0o777) == "0o600"))
          and (BLURBS / ".gitignore").read_text() == "*\n", "owner-only, out of Kit's history")
    check({a["name"]: a["state"] for a in data["asks"]} == {"Dr. Ada Example": "no", "Ben Sample": "asked",
                                                            "Cy Placeholder": "approved"}, "the states", data)

    rc, o, e = run("brief", "weekly")
    check("Endorsements, The Lamp and the Road: 1 of 3 quotes in, 1 approved" in o and "Ben" not in o
          and "luminous" not in o, "the weekly brief: counts only", o + e)
    rc, o, e = run("brief", "morning", KIT_TODAY="2026-12-28")
    check("Endorsements, The Lamp and the Road: 1 to follow up" in o and "Ben" not in o, "the morning brief: counts",
          o + e)
    rc, o, e = run("blurbs", "remove", "The Lamp and the Road", "Ada")
    check(rc == 1 and "--yes" in e, "remove asks for --yes", e)
    rc, o, e = run("blurbs", "remove", "The Lamp and the Road", "Ada", "--yes")
    check(rc == 0 and "Removed Dr. Ada Example" in o, "remove", o + e)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
