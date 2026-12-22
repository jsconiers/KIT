#!/usr/bin/env python3
"""Tests for kit-meetprep --quorum (1.8.46): required roles against accepted invitations from an .ics export, a
delegate with and without a recorded authority, "2 of" groups, a missing approver, yeses written down in quorum.md, a
calendar that gives no replies (can't tell, never "ready"), the brief's lines, and no names printed. Made-up people.

  python3 tests/test_quorum.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-quorum-"))
KIT = TMP / "kit"
(KIT / "memory/context").mkdir(parents=True)
Q = KIT / "memory/context/quorum.md"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    P, F = P + bool(cond), F + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {str(detail)[:1500]}"))


def run(*args):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin/kit-meetprep"), "--quorum", *args], capture_output=True,
                       text=True, timeout=60, env=dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-21",
                                                       KIT_NOW="2026-12-21T08:00:00", HOME=str(TMP), PATH="/usr/bin:/bin"))
    return r.returncode, r.stdout, r.stderr


def ics(**answers):
    who = {"chair": ("Doe, Pat", "chair@example.com"), "ciso": ("Kim Roe", "ciso@example.com"),
           "deputy": ("Lee Poe", "deputy@example.com"), "net": ("Ana Moe", "net@example.com"),
           "sto": ("Bo Zoe", "sto@example.com"), "idm": ("Cy Joe", "idm@example.com")}
    people = "".join(f'ATTENDEE;CN="{who[k][0]}";ROLE=REQ-PARTICIPANT;PARTSTAT={v}:mailto:{who[k][1]}\n'
                     for k, v in answers.items())
    f = TMP / "board.ics"
    f.write_text("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:1\nSUMMARY:Architecture review board: December\n"
                 "DTSTART:20261223T150000\nDTEND:20261223T160000\n" + people + "END:VEVENT\nEND:VCALENDAR\n")
    return str(f)


rc, out, err = run("--json", "/dev/null")
ok(rc == 1 and "no meetings in" in err, "no quorum.md: it says where it goes", out + err)
Q.write_text("""# Quorum

## Meetings
- Architecture review board: ARB chair, CISO, 2 of (Network, Storage, Identity)

## Roles
- ARB chair: Pat Doe
- CISO: ciso@example.com; delegate: deputy@example.com (authority: memo of 1-Dec-2026)
- Network: net@example.com
- Storage: sto@example.com
- Identity: idm@example.com
""")
rc, out, err = run("--ics", ics(chair="ACCEPTED", ciso="ACCEPTED", net="ACCEPTED", sto="ACCEPTED", idm="DECLINED"))
ok(rc == 0 and "it can decide" in out, "everyone needed has accepted", out + err)
ok(not any(n in out for n in ("Pat", "Kim", "@")), "roles only, no names or addresses", out)
rc, out, err = run("--ics", ics(chair="ACCEPTED", ciso="DECLINED", deputy="ACCEPTED", net="ACCEPTED", sto="ACCEPTED"))
ok(rc == 0 and "CISO: yes (by a delegate); authority: memo of 1-Dec-2026" in out, "a delegate with a recorded authority",
   out + err)
Q.write_text(Q.read_text().replace(" (authority: memo of 1-Dec-2026)", ""))
rc, out, err = run("--ics", ics(chair="ACCEPTED", ciso="DECLINED", deputy="ACCEPTED", net="ACCEPTED", sto="ACCEPTED"))
ok(rc == 1 and "Needed: CISO: no authority recorded for the delegate" in out and "it can't decide" in out,
   "the same delegate with none: flagged", out + err)
rc, out, err = run("--ics", ics(ciso="ACCEPTED", net="ACCEPTED", sto="TENTATIVE", idm="NEEDS-ACTION"))
ok(rc == 1 and "ARB chair: not invited" in out and "2 of (Network, Storage, Identity): 1 so far" in out
   and "Storage: tentative" in out and "Identity: no reply" in out, "a missing approver, and a group short by one", out)
rc, out, err = run("--ics", ics(ciso="ACCEPTED", net="ACCEPTED"), "--brief")
ok(rc == 0 and out.startswith("Decision meetings without a quorum [work]\n- [work] Architecture review board, Wed 23-Dec"),
   "the brief's lines are work", out + err)
cal = TMP / "cal.json"
cal.write_text(json.dumps([{"title": "Architecture review board", "start": "2026-12-23T15:00:00",
                            "end": "2026-12-23T16:00:00", "attendees": 6}]))
rc, out, err = run("--json", str(cal), "--json-out")
m = json.loads(out)["meetings"][0]
ok(rc == 1 and not m["ready"] and m["unsure"], "a calendar with a head count only: can't tell, and never ready", m)
Q.write_text(Q.read_text() + "\n## Said yes\n- 23-Dec-2026 Architecture review board: ARB chair, CISO, Network, Storage\n")
rc, out, err = run("--json", str(cal))
ok(rc == 0 and "it can decide" in out, "yeses written down count for that day", out + err)
cal.write_text(cal.read_text().replace("2026-12-23", "2026-12-24"))
rc, out, err = run("--json", str(cal))
ok(rc == 1 and "can't tell yet" in out, "and only for that day", out + err)
shutil.rmtree(TMP, ignore_errors=True)
# ---- what the 1.8.46 review found (1.8.47): every delegate looked at, and a yes for one meeting only
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import datetime as dt  # noqa: E402
sys.path.insert(0, str(REPO / "shared"))
os.environ["KIT_DIR"] = str(KIT)
ld = importlib.machinery.SourceFileLoader("mp", str(REPO / "shared/bin/kit-meetprep"))
mp = importlib.util.module_from_spec(importlib.util.spec_from_loader("mp", ld))
ld.exec_module(mp)
RULES = """## Meetings
- Board: Chair, CISO
## Roles
- Chair: chair@example.com
- CISO: ciso@example.com; {}
## Said yes
{}
"""
D = ["delegate: Lee Poe", "delegate: Ana Moe (authority: memo)"]


def board(order, said, at="09:00", alone=True, came=("Lee Poe", "Ana Moe")):
    m, r, s = mp.quorum_rules(RULES.format("; ".join(order), said))
    e = {"start": dt.datetime.fromisoformat(f"2026-12-22T{at}"), "replies": [
        {"email": "chair@example.com", "name": "", "response": "declined"}] + [
        {"email": "", "name": n, "response": "accepted"} for n in came]}
    return mp.quorum(e, "Board", m["Board"], r, s, alone)


YES = "- 22-Dec-2026 09:00 Board: Chair"
ok(board(D, YES)["ready"] and board(D[::-1], YES)["ready"], "the order of the delegates changes nothing", board(D, YES))
ok(not board(D, YES, "16:00", False)["ready"], "a yes for 09:00 isn't one for 16:00")
r = board(D, "- 22-Dec-2026 Board: Chair", "16:00", False)
ok(not r["ready"] and "doesn't say which" in r["missing"][-1], "two that day and no time: neither is counted, and it says so", r)
ok(board(D, "- 22-Dec-2026 Board: Chair")["ready"], "one that day: the date is enough")
r = board(D, YES + ", CISO delegate", came=())
ok(not r["ready"] and r["unsure"] and "which delegate" in str(r["missing"]), "a delegate with no name, when only some may", r)
ok(board(D, YES + ", CISO delegate Ana Moe", came=())["ready"]
   and not board(D, YES + ", CISO delegate Lee Poe", came=())["ready"], "named: that one's authority decides")

print(f"\nquorum tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
