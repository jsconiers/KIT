#!/usr/bin/env python3
"""Tests for the draft-to-thread check (kit_threadcheck, 1.8.40): someone on the thread's last message left off the
draft, someone added who wasn't on the thread, you never counted (KITMAIL_ME, OWNER_NAME, --from, "Doe, Jane" as
Jane Doe), a question in the last message the draft doesn't touch, an attachment the draft promises, quoted lines
left out, the latest message picked by its date, nothing said for a clean reply, THREADCHECK=off, and the cool-off gate
printing it while the draft still opens. Synthetic addresses only.

  python3 tests/test_threadcheck.py
"""
import io
import os
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-threadcheck-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex Rivera"\nKITMAIL_ME="alex@example.com"\n')
os.environ.update(KIT_DIR=str(KIT))
for k in ("THREADCHECK", "KITMAIL_ME", "OWNER_NAME", "OWNER_FULL_NAME", "COOLOFF"):
    os.environ.pop(k, None)
sys.path.insert(0, str(REPO / "shared"))
import kit_threadcheck as tc  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


THREAD = """=== message 1
From: Pat Lee <pat@example.com>
To: Alex Rivera <alex@example.com>, Sam Ortiz <sam@example.com>
Cc: Rivera, Alex <alex.r@example.com>, Dana Wu <dana@example.com>
Date: Tue 03-Nov-2026 09:15
Subject: Cutover plan
----------------------------------------
Hi all,

Can you confirm the cutover window for the ledger migration?
Also, who owns the rollback runbook after go-live?
Thanks!

=== message 2
From: Sam Ortiz <sam@example.com>
To: Pat Lee <pat@example.com>
Date: Mon 02-Nov-2026 16:00
Subject: Cutover plan
----------------------------------------
Here's the first cut. Does Friday work?
"""


def draft(body, to=("pat@example.com",), cc=(), frm="", thread=THREAD):
    return {"to": list(to), "cc": list(cc), "subject": "Re: Cutover plan", "body": body, "from": frm,
            "thread": thread}


notes = tc.check(draft("Hi Pat,\n\nThe cutover window is Saturday 02:00 to 06:00 for the ledger migration. "
                       "Sam owns the rollback runbook after go-live.\n\nAlex",
                       to=("Pat Lee <pat@example.com>",), cc=("sam@example.com", "dana@example.com")))
ok(notes == [], "a reply to everyone that answers both questions: nothing to say", notes)

notes = tc.check(draft("Hi Pat,\n\nThe cutover window is Saturday 02:00 to 06:00.\n\nAlex"))
left = next((n for n in notes if n.startswith("left off:")), "")
ok("Sam Ortiz <sam@example.com>" in left and "Dana Wu <dana@example.com>" in left and "alex" not in left.lower(),
   "left off: the others on the last message; you aren't counted (your address, and Doe, Jane as your name)", notes)
q = next((n for n in notes if "unanswered" in n), "")
ok("a question in the thread may be unanswered: \u201cAlso, who owns the rollback runbook after go-live?\u201d" == q,
   "a question the draft doesn't touch; the one it answers isn't listed", notes)
ok(not any("Does Friday work" in n for n in notes), "only the latest message's questions (picked by its date)", notes)

notes = tc.check(draft("Hi Pat, see the attached plan. The cutover window is Saturday; Sam owns the rollback runbook.",
                       cc=("sam@example.com", "dana@example.com", "lee.k@example.com")))
ok(any(n.startswith("added: lee.k@example.com wasn't on the thread before") for n in notes),
   "added: someone who wasn't on the thread", notes)
ok(any("it says something is attached, but a Kit draft carries no attachment" in n for n in notes),
   "an attachment the draft promises", notes)

quoted = ("Sounds good, the cutover window is Saturday and Sam owns the rollback runbook.\n\n"
          "On Tue 03-Nov-2026, Pat Lee wrote:\n> Please find the attached schedule.\n> Can you confirm?")
notes = tc.check(draft(quoted, cc=("sam@example.com", "dana@example.com")))
ok(notes == [], "quoted lines in the draft are the thread's, not the draft's promise", notes)

notes = tc.check(draft("Please find attached the slides.", thread=""))
ok(len(notes) == 1 and "attached" in notes[0], "without a thread, only the attachment is checked", notes)

mine = tc.me("")
ok(tc.is_me(("Rivera, Alex", "alex.r@example.com"), mine) and tc.is_me(("", "alex@example.com"), mine)
   and not tc.is_me(("Pat Lee", "pat@example.com"), mine), "you: KITMAIL_ME's address, OWNER_NAME either way round")

own = """From: Alex Rivera <alex@example.com>
To: Pat Lee <pat@example.com>
Date: Wed 04-Nov-2026 10:00
Subject: Cutover plan
----------------------------------------
Can anyone think of a reason not to start Saturday?
"""
notes = tc.check(draft("Following up on my note.", thread=own))
ok(not any("unanswered" in n for n in notes), "your own message's questions aren't yours to answer", notes)

buf = io.StringIO()
os.environ["THREADCHECK"] = "off"
ok(tc.report(draft("See attached."), buf) == [] and buf.getvalue() == "", "THREADCHECK=off says nothing")
os.environ.pop("THREADCHECK")

tf = TMP / "thread.txt"
tf.write_text(THREAD, encoding="utf-8")
env = dict(os.environ, KIT_DIR=str(KIT), COOLOFF="on")
r = subprocess.run([sys.executable, str(REPO / "shared/kit_cooloff.py"), "gate", "--to", "pat@example.com",
                    "--subject", "Re: Cutover plan", "--body", "Pat, the attached has the window: Saturday 02:00.",
                    "--thread", str(tf)], capture_output=True, text=True, env=env, timeout=60)
ok(r.returncode == 0 and "kitmail: before you send this draft, check:" in r.stdout and "left off:" in r.stdout
   and "attached" in r.stdout and "who owns the rollback runbook" in r.stdout,
   "the gate says what it found and still lets the draft open (exit 0)", r.stdout + r.stderr)

# 1.8.46: crossed replies
from datetime import datetime  # noqa: E402
DRAFT = """Hi Pat,

Who owns the rollback runbook for the cutover?

The cutover window is Saturday 02:00, and I'll have the firewall rules in by Friday.

Thanks for the lab notes, they were clear.
"""
THREAD = """From: Pat Lee <pat@example.com>
To: alex@example.com
Date: 21-Dec-2026 09:00
Subject: Cutover plan

What window works for you?
=== message
From: Alex Rivera <alex@example.com>
To: pat@example.com
Date: 21-Dec-2026 10:30
Subject: Re: Cutover plan

The cutover window moved to Monday 01:00 on my side.
=== message
From: Pat Lee <pat@example.com>
To: alex@example.com
Date: 21-Dec-2026 11:00
Subject: Re: Cutover plan

Dana owns the rollback runbook for the cutover. The cutover window is now Sunday 03:00. Can you confirm?
"""
c = tc.crossed(DRAFT, THREAD, datetime(2026, 12, 21, 10, 0))
ok(c["new"] == 1 and len(c["answered"]) == 1 and "Dana owns" in c["answered"][0][1]
   and [(n, w) for n, _s, _t, w in c["outdated"]] == [(3, "it gives another date or figure")],
   "a message that landed: the question it answers, the paragraph it dates; your own message isn't news", c)
ok(tc.crossed(DRAFT, THREAD, datetime(2026, 12, 21, 12, 0)) == {"new": 0, "answered": [], "outdated": []},
   "nothing newer: nothing said")
df, tf2 = TMP / "draft.txt", TMP / "thread2.txt"
df.write_text(DRAFT)
tf2.write_text(THREAD)
r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-cooloff"), "crossed", "--draft", str(df), "--thread",
                    str(tf2), "--since", "21-Dec-2026 10:00"], capture_output=True, text=True, env=env, timeout=60)
ok(r.returncode == 1 and "You ask: \u201cWho owns the rollback runbook" in r.stdout and "Your paragraph 3" in r.stdout
   and df.read_text() == DRAFT, "kit-cooloff crossed shows both sides, and leaves the draft alone", r.stdout + r.stderr)

import shutil  # noqa: E402
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nthread check tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
