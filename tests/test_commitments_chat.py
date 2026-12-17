#!/usr/bin/env python3
"""Tests for kit-commitments chat (1.8.32): commitments in a pasted Teams, Slack, WhatsApp, or "Name: text" chat. Yours
(your "I'll ...", a request you said yes to, "I'll take it" after a request) and theirs ("Waiting on <role>: ..."),
dated from the chat's own day stamps; speakers by role, never by name, and names taken out of the actions; nothing
written without --write; confirmed "waiting on" ones point to kit-handoffs. Synthetic chats in a throwaway Kit.

  python3 tests/test_commitments_chat.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
KC = REPO / "shared/bin/kit-commitments"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kit-chat-"))
KIT = T / "kit"
(KIT / "briefs").mkdir(parents=True)
(KIT / "QUEUE.md").write_text("# Queue\n\n## Owner\n\n- [ ] **Renew the TLS certificate** (added 01-Dec-2026)\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-17")
for k in ("CHAT_NAMES", "OWNER_NAME"):
    ENV.pop(k, None)

TEAMS = """[12/16 10:32 AM] Jane Example
Can you send the network design deck by Friday?
[12/16 10:35 AM] Sam Owner
Will do.
[12/16 10:36 AM] Jane Example
Thanks! I'll get you the firewall rules tomorrow.
1 Like
[12/16 10:40 AM] Sam Owner
I'll also review the DR runbook next week. Let me know if Jane needs anything.
I'll renew the TLS certificate.
"""
SLACK = """Raj Patel  9:02 AM
could you look at the PPM capacity numbers before the steering committee on 23-Dec?
Sam Owner  9:05 AM
sure
Raj Patel  9:06 AM
great, I will send the agenda to sam.owner@example.com by EOD
(edited)
"""
WHATSAPP = """[16/12/2026, 18:02:11] Deacon Ray: I will call the caterer tomorrow
[16/12/2026, 18:05:40] Sam: ok. I'll print the programs by Thursday
"""
GENERIC = """Maria: Can you pick up the cake for Sunday?
You: I'll take it
Maria: I'll bring the plates Saturday. Do you need anything?
"""


def chat(text, *args, env=None):
    p = T / "chat.txt"
    p.write_text(text, encoding="utf-8")
    r = subprocess.run([sys.executable, str(KC), "chat", "--file", str(p), *args], capture_output=True, text=True,
                       env=env or ENV, timeout=60)
    return r.returncode, r.stdout, r.stderr


try:
    code, out, err = chat(TEAMS, "--me", "Sam Owner", "--roles", "Jane Example=project manager", "--json")
    d = json.loads(out)
    mine = {m["action"]: m for m in d["mine"]}
    theirs = {m["action"]: m for m in d["theirs"]}
    ok(code == 0 and d["messages"] == 4, "Teams: four messages, reactions left out", (out, err))
    ok("Send the network design deck by Friday" in mine and mine["Send the network design deck by Friday"]["due"]
       == "18-Dec-2026" and mine["Send the network design deck by Friday"]["role"] == "project manager",
       "a request you said yes to is yours, due the Friday after the chat's own day, by the asker's role", mine)
    ok("Review the DR runbook next week" in mine, "your own 'I'll also ...' is yours, without the 'also'", mine)
    ok("Waiting on project manager: Get you the firewall rules tomorrow" in theirs
       and theirs["Waiting on project manager: Get you the firewall rules tomorrow"]["due"] == "17-Dec-2026",
       "what they said they'd do is theirs, 'tomorrow' from the day they said it", theirs)
    ok(not any("know" in a.lower() for a in mine), "'let me know' isn't a commitment", mine)
    ok(len(d["new"]) == 3 and d["skipped"] == 1 and not d["written"],
       "one already on the list is skipped; nothing written without --write", d)
    ok("Jane" not in out and "Sam" not in out.replace("Sam Owner", ""), "no speaker's name in the result", out)
    ok(not (KIT / "briefs/pending-commitments.md").exists(), "no file written without --write")

    code, out, err = chat(SLACK, "--me", "Sam", "--roles", "Raj Patel=PMO lead", "--json")
    d = json.loads(out)
    acts = [m["action"] for m in d["mine"] + d["theirs"]]
    ok(any(a.startswith("[work] Look at the PPM capacity numbers") for a in acts)
       and any(a.startswith("[work] Waiting on PMO lead: Send the agenda to [address]") for a in acts),
       "Slack: a 'sure' to a request; a work chat tags both sides [work]; addresses masked", acts)
    ok(any(m["due"] == "17-Dec-2026" for m in d["theirs"]), "EOD is today", d["theirs"])

    code, out, err = chat(WHATSAPP, "--me", "Sam", "--personal", "--json")
    d = json.loads(out)
    ok([m["action"] for m in d["mine"]] == ["Print the programs by Thursday"] and d["mine"][0]["due"] == "17-Dec-2026"
       and [m["action"] for m in d["theirs"]] == ["Waiting on chat participant: Call the caterer tomorrow"],
       "WhatsApp: day-first dates read, a role when none is given, --personal tags nothing", d)

    code, out, err = chat(GENERIC, "--me", "nobody-here", "--json")
    ok(code == 0 and json.loads(out)["mine"][0]["action"] == "Pick up the cake for Sunday",
       "'Name: text' lines; 'You' is always you; 'I'll take it' takes the request before it", out)
    code, out, err = chat("Maria: hello\nTom: hi\n", "--me", "Sam")
    ok(code == 1 and "none of the messages is yours" in err, "no message of yours: says how to name yourself", err)
    code, out, err = chat("just some text\nwith no speakers\n", "--me", "Sam")
    ok(code == 1 and "no chat messages found" in err, "not a chat: says so", err)
    env = dict(ENV, CHAT_NAMES="Samuel Owner, Sam Owner")
    code, out, err = chat(TEAMS, env=env)
    ok(code == 0 and "commitments of yours" in out, "CHAT_NAMES names you when --me isn't given", (out, err))

    code, out, err = chat(TEAMS, "--me", "Sam Owner", "--roles", "Jane Example=project manager", "--write")
    pending = (KIT / "briefs/pending-commitments.md").read_text()
    ok(code == 0 and "| C1 | proposed | Send the network design deck by Friday | project manager |" in pending
       and "Jane" not in pending, "--write proposes them, by role", pending)
    cid = next(line.split("|")[1].strip() for line in pending.splitlines() if "Waiting on project manager" in line)
    r = subprocess.run([sys.executable, str(KC), "mark", cid, "confirmed"], capture_output=True, text=True, env=ENV)
    ok(r.returncode == 0 and 'kit-handoffs add "Get you the firewall rules tomorrow" --to "project manager"' in r.stdout
       and "--by 17-Dec-2026" in r.stdout, "a confirmed 'waiting on' points to kit-handoffs", r.stdout)
    code, out, err = chat(TEAMS, "--me", "Sam Owner", "--roles", "Jane Example=project manager", "--json")
    ok(json.loads(out)["new"] == [], "pasting the same chat again proposes nothing new", out)
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkit-commitments chat tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
