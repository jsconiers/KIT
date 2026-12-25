#!/usr/bin/env python3
"""Tests for the cool-off queue (1.8.33): the heat score (calm mail, a heated thread, Kit's own sharp words, a long
reply chain, acronyms that aren't shouting, quoted lines left to the thread file), the kitmail wrapper holding a
heated draft instead of opening it (owner-only, out of git) and passing a calm one on without its own flags,
--now and COOLOFF=off, and kit-cooloff list, show, brief (counts and IDs only), release (refused before it's ready;
reopened with --cooled; never a send), and drop.

  python3 tests/test_cooloff.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_cooloff as kc  # noqa: E402

TOOL = REPO / "shared/bin/kit-cooloff"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


CALM = "Hi Pat,\n\nThanks for the update. I'll send the numbers by Friday.\n\nAlex"
HEATED = ("This is UNACCEPTABLE. Per my last email, I have asked three times!! Why hasn't this been fixed? "
          "If it isn't sorted by Monday I'll escalate.")

s, kinds, why = kc.heat("Re: budget", CALM, "Could you send the numbers when you have them?")
ok(s == 0 and not why, "calm mail scores nothing", (s, why))
s, kinds, why = kc.heat("Re: budget", CALM, HEATED)
ok(s >= 4 and {"anger", "blame", "escalation", "shouting"} <= set(kinds), "a heated thread scores high, by kind",
   (s, kinds))
ok(all("UNACCEPTABLE" not in r and "escalate" not in r for r in why), "reasons name kinds and counts, never the words",
   why)
s, kinds, why = kc.heat("Re: invoice", "Frankly, with all due respect, this is not acceptable.", "")
ok(s >= 4, "Kit's own sharp words count", (s, why))
s, kinds, why = kc.heat("Build", "Why didn't the build run?", "")
ok(s < 4, "one stray word in the draft isn't enough", (s, why))
s, kinds, why = kc.heat("RE: RE: FW: RE: Q4 plan", CALM, "")
ok(0 < s < 4 and "long thread" in kinds, "a long reply chain adds a little, alone not enough", (s, kinds))
s, kinds, why = kc.heat("ARB", "The ARB and GDS review moves to Tuesday; the SLA is unchanged.", "")
ok(s == 0, "acronyms aren't shouting", (s, kinds))
s, kinds, why = kc.heat("Re: x", CALM + "\n\nOn Mon, Pat wrote:\n> This is UNACCEPTABLE!! Per my last email...", "")
ok(s == 0, "quoted lines in the draft are left to the thread file", (s, kinds))
ok(kc.clean_args(["--to", "a@example.com", "--thread", "/x", "--now", "--subject", "--now", "--body", "hi",
                  "--cooled"]) == ["--to", "a@example.com", "--subject", "--now", "--body", "hi"],
   "our own flags are taken out, a value that looks like one kept")

# The Mac wrapper, with the Outlook path and a stand-in osascript, so the whole chain runs here.
T = pathlib.Path(tempfile.mkdtemp(prefix="kit-cooloff-"))
HOME = T / "home"
INST = HOME / "Claude/Agents/kit/.install"
(INST / "shared/morning").mkdir(parents=True)
(INST / "platform/mac/mail").mkdir(parents=True)
shutil.copy2(REPO / "shared/kit_cooloff.py", INST / "shared/kit_cooloff.py")
kitbase.base(INST / "shared")
shutil.copy2(REPO / "platform/mac/mail/kitmail_outlook.py", INST / "platform/mac/mail/kitmail_outlook.py")
(INST / "shared/morning/config").write_text('KITMAIL_APP="outlook"\nKITMAIL_RECORD="off"\n')
LOG = T / "osa.log"
fake = T / "osa.py"
fake.write_text(f"import sys\nopen({str(LOG)!r}, 'a').write(sys.stdin.read() + '\\n=====\\n')\nprint('opened')\n")
ENV = dict(os.environ, HOME=str(HOME), KITMAIL_OSASCRIPT=f"{sys.executable} {fake}", KITMAIL_RECORD="off")
for k in ("KIT_DIR", "COOLOFF", "COOLOFF_HOURS", "COOLOFF_SCORE", "KITMAIL_APP"):
    ENV.pop(k, None)
THREAD = T / "thread.txt"
THREAD.write_text(HEATED)
BODY = T / "body.txt"
BODY.write_text(CALM)
STATE = INST.parent / ".install/state/cooloff"


def kitmail(*args, **env):
    r = subprocess.run(["zsh", str(REPO / "platform/mac/mail/kitmail"), *map(str, args)], capture_output=True,
                       text=True, env=dict(ENV, **env), timeout=60)
    return r.returncode, r.stdout + r.stderr


def cool(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True,
                       env=dict(ENV, KIT_DIR=str(HOME / "Claude/Agents/kit"), **env), timeout=60)
    return r.returncode, r.stdout + r.stderr


try:
    if shutil.which("zsh"):
        code, out = kitmail("draft", "--to", "pat@example.com", "--subject", "Re: budget", "--body-file", BODY,
                            "--thread", THREAD)
        held = sorted(STATE.glob("C*.json"))
        ok(code == 0 and "held as C1" in out and len(held) == 1 and not LOG.exists(),
           "a draft on a heated thread is held, not opened", (code, out))
        ok(oct(STATE.stat().st_mode & 0o777) == "0o700" and oct(held[0].stat().st_mode & 0o777) == "0o600"
           and (STATE / ".gitignore").read_text().strip().endswith("*"), "owner-only, and out of Kit's history")
        rec = json.loads(held[0].read_text())
        ok(rec["body"] == CALM and rec["to"] == ["pat@example.com"] and rec["app"] == "outlook",
           "it keeps the draft to reopen", rec)

        code, out = kitmail("draft", "--to", "pat@example.com", "--subject", "Lunch", "--body", "See you at noon.",
                            "--thread", THREAD.parent / "calm.txt")
        ok(code == 2 and "can't read the thread file" in out and not LOG.exists(), "a thread file that isn't there: "
           "nothing opened", out)
        (T / "calm.txt").write_text("Are you free Tuesday?")
        code, out = kitmail("draft", "--to", "pat@example.com", "--subject", "Lunch", "--body", "See you at noon.",
                            "--thread", T / "calm.txt")
        script = LOG.read_text() if LOG.exists() else ""
        ok(code == 0 and "make new outgoing message" in script and "calm.txt" not in script and "--thread" not in script,
           "a calm draft opens, without our own flags", (out, script[-300:]))
        LOG.unlink()
        code, out = kitmail("draft", "--to", "pat@example.com", "--subject", "Re: budget", "--body-file", BODY,
                            "--thread", THREAD, "--now")
        ok(code == 0 and LOG.exists() and len(list(STATE.glob("C*.json"))) == 1, "--now opens one at once", out)
        events = [json.loads(x)["event"] for x in (INST / "logs/cooloff.jsonl").read_text().splitlines()]
        ok(events == ["held", "opened at once"], "and it's logged", events)
        LOG.unlink()
        code, out = kitmail("draft", "--to", "pat@example.com", "--subject", "Re: budget", "--body-file", BODY,
                            "--thread", THREAD, COOLOFF="off")
        ok(code == 0 and LOG.exists(), "COOLOFF=off opens it", out)
        LOG.unlink()
    else:
        print("skip the wrapper (no zsh here)")
        kc.KIT = HOME / "Claude/Agents/kit"
        kc.STATE, kc.LOG = kc.KIT / ".install/state/cooloff", kc.KIT / ".install/logs/cooloff.jsonl"
        d = kc.parse_args(["--to", "pat@example.com", "--subject", "Re: budget", "--body", CALM])
        kc.hold(d, 9.0, ["anger in the thread (1)"], "outlook")

    code, out = cool("list")
    ok(code == 0 and "C1" in out and "pat@example.com" in out and "ready " in out, "list", out)
    code, out = cool("brief")
    ok("1 still cooling" in out and "budget" not in out and "pat@" not in out,
       "the brief: counts and IDs only", out)
    code, out = cool("show", "C1")
    ok("Thanks for the update" in out and "Why: heat" in out and "release C1" in out, "show, to reread", out)

    calls = T / "kitmail-calls.txt"
    fakemail = T / "fakemail.py"
    fakemail.write_text(f"import os, sys, pathlib\nargs = sys.argv[1:]\nbody = pathlib.Path(args[args.index('--body-file') + 1]).read_text()\n"
                        f"open({str(calls)!r}, 'a').write(repr(args) + ' app=' + os.environ.get('KITMAIL_APP', '') + '\\n' + body + '\\n')\n")
    MAIL = f"{sys.executable} {fakemail}"
    code, out = cool("release", "C1", KIT_COOLOFF_KITMAIL=MAIL)
    ok(code == 1 and "cooling off until" in out and not calls.exists(), "release is refused before it's ready", out)
    path = STATE / "C1.json"
    rec = json.loads(path.read_text())
    rec["ready_at"] = (dt.datetime.now() - dt.timedelta(minutes=5)).replace(microsecond=0).isoformat()
    path.write_text(json.dumps(rec))
    code, out = cool("brief")
    ok("1 ready to reread (C1)" in out, "once the day has passed, the brief says it's ready", out)
    code, out = cool("release", "C1", KIT_COOLOFF_KITMAIL=MAIL)
    sent = calls.read_text() if calls.exists() else ""
    ok(code == 0 and "'--cooled'" in sent and "'draft'" in sent and "Thanks for the update" in sent
       and not path.exists(), "release reopens it as a draft, with --cooled, and lets it go", (out, sent))
    ok(" app=outlook" in sent.split("\n")[0], "in the app it was held from (1.8.38: KITMAIL_APP=\"both\" picks per draft)",
       sent)
    ok("send" not in sent.split("\n")[0].replace("--", "") or "'send'" not in sent, "never a send")
    rec["id"] = "C7"
    (STATE / "C7.json").write_text(json.dumps(rec))
    code, out = cool("drop", "C7")
    ok(code == 0 and not (STATE / "C7.json").exists(), "drop", out)
    code, out = cool("check", "--subject", "Re: budget", "--thread", THREAD)
    ok(code == 1 and "would hold" in out, "check says when kitmail would hold one (exit 1)", out)
    code, out = cool("release", "C99")
    ok(code != 0 and "no held draft C99" in out, "an unknown ID", out)

    win = (REPO / "platform/windows/mail/kitmail.py").read_text()
    ok("kit_cooloff.gate(ARGS" in win and "rc == 3" in win, "the Windows kitmail holds the same way")
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\ncool-off tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
