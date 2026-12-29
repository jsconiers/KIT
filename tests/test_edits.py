#!/usr/bin/env python3
"""Tests for kit-edits, learn from your edits (1.8.15): record keeps a draft (readable only by you; kitmail draft's own
arguments read), old copies are pruned, learn pairs drafts with what was sent (subject, a recipient in common, after
the draft) and proposes lessons that show up in enough edits (greeting, sign-off, a sentence always cut, a word
swapped, shorter), quoted replies and signatures left out, no addresses in a lesson, --write saves them once, approve
adds them to memory/mail-style.md, drop, list, and compare. Synthetic mail only; nothing is read or sent.

  python3 tests/test_edits.py
"""
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-edits"
P = Fl = 0


def ok(cond, name, detail=""):
    global P, Fl
    if cond:
        P += 1
        print("ok  ", name)
    else:
        Fl += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-edits-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')


def run(*a, now="2026-12-10T09:00:00", stdin=None):
    env = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=now[:10], KIT_NOW=now, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env, timeout=60,
                       input=stdin)
    return r.returncode, r.stdout, r.stderr


DRAFTS = [
    ("sam@example.com", "Ledger cutover", "Hi Sam,\n\nI wanted to utilize this note to confirm the ledger cutover is on "
     "12-Dec. Please do not hesitate to reach out if you have any questions.\n\nBest regards,\nAlex"),
    ("pat@example.com", "Firewall change window", "Hi Pat,\n\nCould you utilize the Saturday window for the firewall "
     "change? Please do not hesitate to reach out if you have any questions.\n\nBest regards,\nAlex"),
    ("lee@example.com", "Review board date", "Hi Lee,\n\nThe review board moved to 15-Dec! We can utilize the extra "
     "week for the cost section. Please do not hesitate to reach out if you have any questions.\n\nBest regards,\nAlex"),
]
for i, (to, subj, body) in enumerate(DRAFTS):
    rc, out, err = run("record", "--to", to, "--subject", subj, "--body", body, now=f"2026-12-0{i + 1}T09:00:00")
ok(rc == 0 and "kept a copy of the draft \"Review board date\"" in out, "record keeps a draft", out + err)
kept = sorted((KIT / ".install/state/drafts/2026-12").glob("*.json"))
ok(len(kept) == 3, "one copy per draft, by month", kept)
ok((KIT / ".install/state/drafts/.gitignore").read_text() == "*\n", "kept out of Kit's folder history")
if os.name != "nt":
    ok(all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in kept)
       and stat.S_IMODE((KIT / ".install/state/drafts").stat().st_mode) == 0o700, "readable only by you")
rc, out, _ = run("record", "--quiet", "--from-kitmail", "--to", "kim@example.com", "--subject", "Kitmail draft",
                 "--body", "Hi Kim,\n\nTesting.\n\nThanks,\nAlex", now="2026-12-04T09:00:00")
j = json.loads(sorted((KIT / ".install/state/drafts/2026-12").glob("*kitmail-draft*.json"))[0].read_text())
ok(rc == 0 and out == "" and j["to"] == ["kim@example.com"] and j["subject"] == "Kitmail draft",
   "kitmail draft's own arguments are read, quietly", j)
rc, out, _ = run("record", "--to", "x@example.com", "--subject", "Off", "--body", "Not kept")
n_before = len(list((KIT / ".install/state/drafts").rglob("*.json")))
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\nKITMAIL_RECORD="off"\n')
rc, out, _ = run("record", "--to", "x@example.com", "--subject", "Off again", "--body", "Not kept")
ok(rc == 0 and "KITMAIL_RECORD is off" in out and len(list((KIT / ".install/state/drafts").rglob("*.json"))) == n_before,
   "KITMAIL_RECORD=off in the config keeps no copy", out)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
for f in (KIT / ".install/state/drafts").rglob("*off*.json"):
    f.unlink()
old = KIT / ".install/state/drafts/2026-08"
old.mkdir()
(old / "x.json").write_text(json.dumps({"made": "2026-08-01T09:00:00", "to": [], "subject": "Old", "body": "Old"}))
run("record", "--to", "a@example.com", "--subject", "Prune", "--body", "Body", now="2026-12-05T09:00:00")
ok(not (old / "x.json").exists(), "copies older than EDITS_KEEP_DAYS (90) are removed")

SENT = [("sam@example.com", "Ledger cutover", "02-Dec-2026 10:00",
         "Hello Sam,\n\nI wanted to use this note to confirm the ledger cutover is on 12-Dec.\n\nBlessings,\nAlex"),
        ("pat@example.com", "RE: Firewall change window", "03-Dec-2026 11:00",
         "Hello Pat,\n\nCould you use the Saturday window for the firewall change?\n\nBlessings,\nAlex\n\n"
         "> Please do not hesitate to reach out if you have any questions."),
        ("lee@example.com", "Review board date", "04-Dec-2026 12:00",
         "Hello Lee,\n\nThe review board moved to 15-Dec. We can use the extra week for the cost section.\n\n"
         "Blessings,\nAlex"),
        ("other@example.com", "Ledger cutover", "02-Dec-2026 10:05", "A different person, same subject."),
        ("sam@example.com", "Unrelated", "04-Dec-2026 13:00", "Something else.")]
sent = "".join(f"=== message\nFrom: Alex <alex@example.com>\nTo: {to}\nDate: {when}\nSubject: {subj}\n" + "-" * 30
               + f"\n{body}\n" for to, subj, when, body in SENT)
(TMP / "sent.txt").write_text(sent)
rc, out, err = run("learn", "--sent", TMP / "sent.txt")
ok(rc == 0 and "5 kept drafts, 5 sent messages, 3 pairs matched" in out,
   "drafts pair with what was sent: same subject, a recipient in common", out + err)
lines = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("L")]
ok(lines[:5] == ["L1  Open with \"Hello {name},\", not \"Hi {name},\" (3 of your edits)",
                 "L2  Sign off with \"Blessings,\", not \"Best regards,\" (3 of your edits)",
                 "L3  Write shorter: what you sent was about 43% shorter than Kit's drafts (3 of your edits)",
                 "L4  Leave out \"please do not hesitate to reach out if you have any questions\" (3 of your edits)",
                 "L5  Write \"use\", not \"utilize\" (3 of your edits)"], "the lessons, in order", lines)
ok(len(lines) == 5 and "exclamation" not in out, "one edit isn't a lesson (--min 2)", lines)
ok("@" not in out, "no addresses in a lesson")
rc, out, _ = run("learn", "--sent", TMP / "sent.txt", "--min", "1", "--json")
j = json.loads(out)
ok(any(x["text"] == "Use fewer exclamation marks" for x in j["lessons"]), "--min 1 and --json", j["lessons"])
ok(not (KIT / "briefs/pending-style-lessons.md").exists(), "nothing saved without --write")
run("learn", "--sent", TMP / "sent.txt", "--write")
rc, out, _ = run("learn", "--sent", TMP / "sent.txt", "--write")
pend = (KIT / "briefs/pending-style-lessons.md").read_text()
ok(pend.count("**L") == 5 and "Saved 0 new proposals" in out, "--write saves them once", pend)
ok("- **L2**: Sign off with \"Blessings,\", not \"Best regards,\" (3 of your edits: Review board date; Firewall "
   "change window; Ledger cutover)" in pend, "each proposal says which drafts it came from", pend)

rc, out, _ = run("approve", "L1", "L5")
ok("nothing written" in out and not (KIT / "memory/mail-style.md").exists(), "approve shows, then --write")
rc, out, _ = run("approve", "L1", "L5", "--write")
style = (KIT / "memory/mail-style.md").read_text()
ok(style.startswith("# Mail style\n\nHow Alex writes mail") and "- Write \"use\", not \"utilize\" (learned 10-Dec-2026 "
   "from 3 of your edits)" in style, "approved lessons go in the mail style, with the owner's name", style)
ok((KIT / "briefs/pending-style-lessons.md").read_text().count("**L") == 3, "and leave the waiting list")
rc, out, _ = run("drop", "L2", "--write")      # the ones left keep their numbers (1.9.11)
rc, out, _ = run("list")
ok("Your mail style" in out and "2 lessons" in out and "Waiting for your yes: 2" in out, "drop and list", out)
rc, out, err = run("approve", "L9", "--write")
ok(rc == 2 and "no proposal L9" in err, "an unknown proposal", err)
rc, out, _ = run("learn", "--sent", TMP / "sent.txt", "--write")
ok("Saved 0 new proposals" in out, "approved lessons aren't proposed again", out)

(TMP / "d.txt").write_text(DRAFTS[0][2])
(TMP / "s.txt").write_text(SENT[0][3])
rc, out, _ = run("compare", TMP / "d.txt", TMP / "s.txt")
ok("Greeting: \"Hi {name},\" -> \"Hello {name},\"" in out and "~ \"utilize\" -> \"use\"" in out
   and "- Please do not hesitate" in out, "compare one pair", out)
rc, out, err = run("learn", "--sent", TMP / "missing.txt")
ok(rc == 2 and "no such file" in err, "a missing sent file", err)
(TMP / "empty.txt").write_text("nothing here")
rc, out, err = run("learn", "--sent", TMP / "empty.txt")
ok(rc == 2 and "no messages" in err, "a file with no messages", err)
rc, out, err = run("record", "--subject", "x")
ok(rc == 2 and "subject and a body" in err, "a draft needs a body", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-edits tests: {P} passed, {Fl} failed")
sys.exit(1 if Fl else 0)
