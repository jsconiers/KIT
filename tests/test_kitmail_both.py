#!/usr/bin/env python3
"""Tests for kitmail with Apple Mail and Outlook together (KITMAIL_APP="both", 1.8.38): platform/mac/mail/
kitmail_both.py against a stand-in kitmail that answers as each app, then the real kitmail wrapper under zsh with the
Outlook kitmail and a stand-in osascript (Apple Mail's half can't run here, so it fails, as it should, gracefully).

Run: python3 tests/test_kitmail_both.py
"""
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "platform/mac/mail/kitmail_both.py"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


T = pathlib.Path(tempfile.mkdtemp(prefix="kitmail-both-"))
HOME = T / "home"
INST = HOME / "Claude/Agents/kit/.install"
(INST / "shared/morning").mkdir(parents=True)
CONFIG = INST / "shared/morning/config"
CALLS = T / "calls.jsonl"
FIX = T / "fixture.json"
STARTED = T / "outlook-started"

# The stand-in kitmail: answers as the app KITMAIL_APP names, from the fixture, and logs each call.
FAKE = T / "fake_kitmail.py"
FAKE.write_text(f'''#!{sys.executable}
import json, os, sys
app = os.environ.get("KITMAIL_APP", "")
args = sys.argv[1:]
open({str(CALLS)!r}, "a").write(json.dumps([app] + args) + "\\n")
fx = json.load(open({str(FIX)!r}))
cmd = args[0] if args else ""
if app == "outlook" and cmd == "check":
    state = "yes" if os.path.exists({str(STARTED)!r}) else fx.get("outlook_open", "yes")
    if state == "yes":
        print("kitmail: Outlook 16.92 answered: 1 account(s), 1 calendar(s)")
        sys.exit(0)
    if state == "error":
        print("kitmail: macOS hasn't let Kit control Outlook (System Settings > Privacy & Security > Automation)",
              file=sys.stderr)
        sys.exit(1)
    print("kitmail: Outlook isn't open (kitmail never starts it)")
    sys.exit(1)
if fx.get(app + "_fail"):
    print("kitmail: " + fx[app + "_fail"], file=sys.stderr)
    sys.exit(1)
if cmd in ("accounts", "inbox", "search"):
    items = fx[cmd][app]
    if "--limit" in args:
        items = items[:int(args[args.index("--limit") + 1])]
    print(json.dumps(items))
    sys.exit(0)
if cmd == "read":
    mid = args[args.index("--id") + 1]
    m = fx["read"][app].get(mid)
    if m is None:
        print("kitmail: no such message", file=sys.stderr)
        sys.exit(1)
    print("OUTLOOK-TEXT " + m["subject"] if "--text" in args else json.dumps(m))
    sys.exit(0)
if cmd == "calendar":
    print(json.dumps([{{"subject": "Seminar", "start": "2026-12-18T18:00"}}]))
    sys.exit(0)
if cmd == "sent-dump":
    print("=== message 1\\nFrom: me\\n" + "-" * 40 + "\\nsent body")
    sys.exit(0)
print("kitmail: unknown command", file=sys.stderr)
sys.exit(1)
''')
FAKE.chmod(FAKE.stat().st_mode | stat.S_IXUSR)
OPENER = T / "fake_open.py"
OPENER.write_text(f"import sys\nopen({str(STARTED)!r}, 'w').write(' '.join(sys.argv[1:]))\n")


def msg(mid, account, frm, subject, when, read=False):
    return {"id": mid, "account": account, "from": frm, "subject": subject, "received": when, "read": read,
            "flagged": False}


BASE = {
    "accounts": {"mail": [{"name": "iCloud", "emails": ["pat@example.com"], "enabled": True}],
                 "outlook": [{"name": "School", "emails": ["pat.school@example.com"], "enabled": True}]},
    "inbox": {"mail": [msg("iCloud|101", "iCloud", "Sam Lee <sam@example.com>", "Dinner Friday", "2026-12-18 09:30"),
                       msg("iCloud|102", "iCloud", "Bank <alerts@example.com>", "Statement ready",
                           "2026-12-17 07:00", True)],
              "outlook": [msg("5001", "School", "Registrar <reg@example.com>", "Spring registration",
                              "2026-12-18 10:15"),
                          msg("5002", "School", "Dr. Kim <kim@example.com>", "Thesis draft notes",
                              "2026-12-17 16:45")]},
    "search": {"outlook": [msg("5003", "School", "Dr. Kim <kim@example.com>", "Draft schedule", "2026-12-10 12:00")]},
    "read": {"mail": {"iCloud|101": {"from": "Sam Lee <sam@example.com>", "to": ["pat@example.com"],
                                     "subject": "Dinner Friday", "received": "2026-12-18 09:30",
                                     "body": "Are we still on for Friday?"}},
             "outlook": {"5001": {"from": "Registrar <reg@example.com>", "to": ["pat.school@example.com"],
                                  "subject": "Spring registration", "received": "2026-12-18 10:15",
                                  "body": "Registration opens Monday.", "untrusted": True}}},
}
BASE["inbox"]["mail"].append(msg("iCloud|103", "iCloud", "Coach <coach@example.com>", "Draft roster for spring",
                                 "2026-12-12 08:00", True))


def fixture(**changes):
    fx = json.loads(json.dumps(BASE))
    fx.update(changes)
    FIX.write_text(json.dumps(fx))


ENV = dict(os.environ, HOME=str(HOME), KITMAIL_WRAPPER=str(FAKE), KITMAIL_OPEN=f"{sys.executable} {OPENER}",
           KITMAIL_START_POLL="0.05", KITMAIL_START_WAIT="5", PYTHONUTF8="1")
for k in ("KITMAIL_APP", "KITMAIL_DRAFT_APP", "KITMAIL_START_OUTLOOK"):
    ENV.pop(k, None)


def run(*args, **env):
    for p in (CALLS, STARTED):
        if p.exists():
            p.unlink()
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, encoding="utf-8",
                       env=dict(ENV, **env), timeout=60)
    calls = [json.loads(x) for x in CALLS.read_text().splitlines()] if CALLS.exists() else []
    return r.returncode, r.stdout, r.stderr, calls


try:
    CONFIG.write_text("")
    fixture()
    code, out, err, _ = run("help")
    ok(code == 0 and "Apple Mail and classic Outlook together" in out, "help", out[:200])

    # ---- inbox: both apps, newest first, each message with its app
    code, out, err, calls = run("inbox", "--hours", "48", "--limit", "3")
    got = json.loads(out) if code == 0 else []
    ok(code == 0 and [m["id"] for m in got] == ["5001", "iCloud|101", "5002"],
       "one inbox, newest first, cut to --limit", (out, err))
    ok([m["app"] for m in got] == ["outlook", "mail", "outlook"], "each message says its app", got)
    asked = {c[0]: c[1:] for c in calls if c[1] == "inbox"}
    ok(asked.get("mail") == ["inbox", "--hours", "48", "--limit", "3"] == asked.get("outlook"),
       "each app is asked the same", calls)
    ok(err.strip() == "kitmail: only the newest 3 are listed; --limit 12 lists more", "nothing on standard error when both answer but that the list was cut", err)
    code, out, err, calls = run("inbox", "--unread")
    ok(all("--unread" in c for c in calls if c[1] == "inbox"), "--unread reaches both", calls)

    code, out, err, _ = run("inbox", "--text")
    lines = out.splitlines()
    ok(code == 0 and len(lines) == 5 and lines[0].startswith("*  1  18-Dec 10:15  Registrar")
       and lines[0].endswith("Spring registration") and lines[3].startswith("   4  17-Dec 07:00  Bank"),
       "--text: the Outlook kitmail's listing lines", out)
    last = INST / "cache/kitmail-last-both.json"
    ok(last.exists() and json.loads(last.read_text())["2"] == ["mail", "iCloud|101"]
       and oct(last.stat().st_mode & 0o777) == "0o600", "--text keeps each number's app and ID, for you only",
       last.read_text() if last.exists() else "")

    # ---- read: from the app the message belongs to
    code, out, err, calls = run("read", "2")
    m = json.loads(out) if code == 0 else {}
    ok(code == 0 and m.get("subject") == "Dinner Friday" and m.get("app") == "mail" and m.get("untrusted") is True,
       "read N from the last listing, in its app", (out, err))
    ok(["mail", "read", "--id", "iCloud|101"] in calls, "Apple Mail is asked by the message's ID", calls)
    code, out, err, _ = run("read", "1")
    ok(code == 0 and json.loads(out).get("app") == "outlook", "an Outlook number goes to Outlook", (out, err))
    code, out, err, _ = run("read", "--id", "iCloud|101", "--text")
    ok(code == 0 and out.startswith("From: Sam Lee <sam@example.com>\nTo: pat@example.com\nDate: ")
       and "Note: the text below came from outside Kit" in out and "-" * 40 + "\nAre we still on for Friday?" in out,
       "an Apple Mail message as text, the way the Outlook kitmail shows one", out)
    code, out, err, calls = run("read", "--id", "5001", "--text")
    ok(code == 0 and out.startswith("OUTLOOK-TEXT Spring registration") and
       ["outlook", "read", "--id", "5001", "--text"] in calls, "Outlook's own text for its messages", (out, calls))
    code, out, err, _ = run("read", "--id", "not an id")
    ok(code == 1 and "isn't a message ID" in err, "an ID from neither app", err)
    code, out, err, _ = run("read", "9")
    ok(code == 1 and "no message 9" in err, "a number the last listing doesn't have", err)
    code, out, err, _ = run("read", "--id", "iCloud|999")
    ok(code == 1 and "Apple Mail: no such message" in err, "a message the app can't find", err)

    # ---- Outlook closed, failing, or started
    fixture(outlook_open="no")
    code, out, err, calls = run("inbox")
    ok(code == 0 and [m["app"] for m in json.loads(out)] == ["mail", "mail", "mail"],
       "Outlook closed: Apple Mail's alone", (out, err))
    ok("Outlook's inbox is left out: Outlook isn't open" in err and "KITMAIL_START_OUTLOOK" in err,
       "and it says why on standard error", err)
    ok(not [c for c in calls if c[0] == "outlook" and c[1] != "check"], "Outlook isn't asked for mail, or started",
       calls)
    code, out, err, _ = run("read", "--id", "5001")
    ok(code == 1 and "that message is Outlook's: Outlook isn't open" in err,
       "reading an Outlook message waits for Outlook", err)
    code, out, err, _ = run("calendar", "--from", "today")
    ok(code == 1 and "calendar is Outlook's" in err, "Outlook's commands say so when it's closed", err)
    code, out, err, calls = run("inbox", KITMAIL_START_OUTLOOK="on")
    ok(code == 0 and "5001" in out and STARTED.exists() and "-g -b com.microsoft.Outlook" in STARTED.read_text(),
       "KITMAIL_START_OUTLOOK=on opens it in the background, then reads it", (out, err))
    CONFIG.write_text('KITMAIL_START_OUTLOOK="on"\n')
    code, out, err, calls = run("inbox")
    ok(code == 0 and "5001" in out, "the setting comes from Kit's config too", err)
    CONFIG.write_text("")
    fixture(outlook_open="error")
    code, out, err, _ = run("inbox")
    ok(code == 0 and "hasn't let Kit control Outlook" in err and "5001" not in out,
       "Outlook refusing: said, and left out", err)
    fixture(mail_fail="Mail: the operation couldn't be completed")
    code, out, err, _ = run("inbox")
    ok(code == 0 and [m["app"] for m in json.loads(out)] == ["outlook", "outlook"]
       and "Apple Mail's inbox is left out: Mail: the operation" in err, "Apple Mail failing: Outlook's alone", err)
    fixture(mail_fail="Mail: broken", outlook_open="no")
    code, out, err, _ = run("inbox")
    ok(code == 1 and "no mail read: Apple Mail: Mail: broken; Outlook: Outlook isn't open" in err and not out.strip(),
       "neither answering: exit 1", (out, err))
    fixture()

    # ---- accounts and search
    code, out, err, _ = run("accounts")
    accts = json.loads(out) if code == 0 else []
    ok([(a["name"], a["app"]) for a in accts] == [("iCloud", "mail"), ("School", "outlook")],
       "accounts, each with its app", out)
    code, out, err, calls = run("search", "draft", "--days", "10", "--text")
    lines = out.splitlines()
    ok(code == 0 and len(lines) == 2 and "Draft roster for spring" in lines[0] and "Draft schedule" in lines[1],
       "search: Outlook's, and Apple Mail's inbox subjects (case aside), newest first", (out, err))
    ok(["mail", "inbox", "--hours", "240", "--limit", "2000"] in calls
       and ["outlook", "search", "draft", "--folder", "inbox", "--days", "10", "--limit", "50"] in calls,
       "Apple Mail's from its inbox over the days asked; Outlook's from its own search", calls)
    code, out, err, calls = run("search", "draft", "--folder", "sent")
    ok(code == 0 and [m["id"] for m in json.loads(out)] == ["5003"] and "Outlook's sent items only" in err
       and not [c for c in calls if c[0] == "mail"], "--folder sent: Outlook's alone, and said", (out, err, calls))
    fixture(outlook_open="no")
    code, out, err, calls = run("search", "draft", "--folder", "sent")
    ok(code == 1 and out.strip() == "" and "no sent mail searched" in err and "KITMAIL_START_OUTLOOK" in err,
       "--folder sent with Outlook closed: a failure that says why, not an empty success (1.8.40)", (code, out, err))
    fixture()
    code, out, err, _ = run("search", "--folder", "trash", "x")
    ok(code == 1 and "--folder is inbox, sent, or all" in err, "a folder kitmail doesn't know", err)
    code, out, err, _ = run("search")
    ok(code == 1 and "needs words" in err, "search with nothing to look for", err)

    # ---- a message both apps have (an account set up in each) is listed once, as Apple Mail's (1.8.39)
    twins = json.loads(json.dumps(BASE))
    SHARED_ACCT = {"name": "Shared", "emails": ["PAT@example.com"], "enabled": True}   # iCloud's address, in Outlook
    twins["accounts"]["outlook"].append(SHARED_ACCT)
    twins["inbox"]["outlook"] += [
        msg("5010", "Shared", "SAM LEE <SAM@example.com>", "dinner   FRIDAY", "2026-12-18 09:31"),
        msg("5011", "Shared", "Bank <alerts@example.com>", "Statement ready", "2026-12-17 07:05"),
        msg("5012", "Shared", "Sam Lee <sam@example.com>", "Dinner Saturday", "2026-12-18 09:30")]
    twins["search"]["outlook"].append(msg("5013", "Shared", "Coach <coach@example.com>", "Draft roster for spring",
                                          "2026-12-12 08:01"))
    FIX.write_text(json.dumps(twins))
    code, out, err, _ = run("inbox")
    ids = [m["id"] for m in json.loads(out)] if code == 0 else []
    ok("5010" not in ids and "iCloud|101" in ids, "Outlook's copy of a message Apple Mail has is dropped (same sender "
       "and subject, case and spacing aside, a minute apart)", ids)
    ok("5011" in ids and "5012" in ids and len(ids) == 7, "five minutes apart, or another subject: not a copy", ids)
    code, out, err, _ = run("search", "draft", "--days", "10")
    ok(code == 0 and [m["id"] for m in json.loads(out)] == ["iCloud|103", "5003"], "search drops the copies too",
       (out, err))
    # 1.8.40 (N14): one to one, and by account
    two = json.loads(json.dumps(BASE))
    two["accounts"]["outlook"].append(SHARED_ACCT)
    two["inbox"]["outlook"] += [
        msg("5020", "Shared", "Notify <noreply@example.com>", "Your code", "2026-12-18 09:00"),
        msg("5021", "Shared", "Notify <noreply@example.com>", "Your code", "2026-12-18 09:01"),
        msg("5022", "School", "Alerts <alerts@example.com>", "Storm closing", "2026-12-18 08:00")]
    two["inbox"]["mail"] += [msg("iCloud|120", "iCloud", "Notify <noreply@example.com>", "Your code", "2026-12-18 09:00"),
                             msg("iCloud|121", "iCloud", "Alerts <alerts@example.com>", "Storm closing",
                                 "2026-12-18 08:00")]
    FIX.write_text(json.dumps(two))
    code, out, err, _ = run("inbox")
    ids = [m["id"] for m in json.loads(out)] if code == 0 else []
    ok(code == 0 and len([i for i in ("5020", "5021") if i in ids]) == 1 and "iCloud|120" in ids,
       "one Apple Mail message stands for one Outlook copy: of two notifications a minute apart, one stays", ids)
    ok("5022" in ids and "iCloud|121" in ids,
       "a message in an account only Outlook has is never taken for a copy, whatever the sender and time", ids)
    twins["mail_fail"] = "Mail: broken"
    FIX.write_text(json.dumps(twins))
    code, out, err, _ = run("inbox")
    ok(code == 0 and "5010" in [m["id"] for m in json.loads(out)], "with Apple Mail out, Outlook's copy stays",
       (out, err))
    fixture()

    # ---- Outlook's own commands
    code, out, err, _ = run("calendar", "--from", "today", "--to", "+2d")
    ok(code == 0 and json.loads(out)[0]["subject"] == "Seminar", "calendar is Outlook's", (out, err))
    code, out, err, _ = run("sent-dump", "--days", "3")
    ok(code == 0 and "sent body" in out and "Outlook's sent mail only" in err, "sent-dump: Outlook's, and said", err)
    fixture(outlook_open="no")
    code, out, err, _ = run("check")
    ok(code == 1 and "isn't open" in out, "check is Outlook's own, open or not", (out, err))
    fixture()

    # ---- which app a draft opens in
    def pick(*args, **env):
        code, out, err, calls = run("pick-app", *args, **env)
        return code, out.strip(), err, calls
    ok(pick("--to", "x@example.com", "--app", "outlook")[1] == "outlook", "--app names the app")
    code, out, err, _ = pick("--app", "gmail")
    ok(code == 1 and "--app is mail or outlook" in err, "an app kitmail doesn't know", err)
    ok(pick("--from", "pat@example.com")[1] == "mail", "--from an Apple Mail account: Apple Mail")
    code, out, err, calls = pick("--from", "Pat School <PAT.SCHOOL@example.com>")
    ok(out == "outlook", "--from an Outlook account (as Name <address>, any case): Outlook", (out, err))
    code, out, err, _ = pick("--from", "nobody@example.com")
    ok(code == 1 and "neither Apple Mail nor Outlook" in err, "--from an address neither app has", err)
    fixture(outlook_open="no")
    ok(pick("--from", "nobody@example.com")[1] == "outlook",
       "not Apple Mail's, and Outlook closed: Outlook (it checks the address when the draft opens)")
    fixture(mail_fail="Mail: broken")
    code, out, err, _ = pick("--from", "pat@example.com")
    ok(code == 1 and "can't tell which app sends from pat@example.com" in err and "--app mail" in err,
       "Apple Mail not answering: it says so instead of guessing", (code, out, err))
    fixture()
    ok(pick("--to", "x@example.com")[1] == "mail", "neither: KITMAIL_DRAFT_APP's default, Apple Mail")
    CONFIG.write_text('KITMAIL_DRAFT_APP="outlook"\n')
    ok(pick("--to", "x@example.com")[1] == "outlook", "KITMAIL_DRAFT_APP from Kit's config")
    CONFIG.write_text('KITMAIL_DRAFT_APP="gmail"\n')
    code, out, err, _ = pick("--to", "x@example.com")
    ok(code == 1 and "KITMAIL_DRAFT_APP is mail or outlook" in err, "a KITMAIL_DRAFT_APP kitmail doesn't know", err)
    CONFIG.write_text("")
    code, out, err, _ = run("draft", "--to", "x@example.com")
    ok(code == 1 and "goes through the kitmail command" in err, "drafts aren't opened here", err)
    code, out, err, _ = run("inbox", "--hours", "zero")
    ok(code == 1 and "whole number" in err, "bad numbers", err)
    code, out, err, _ = run("inbox", "--bogus")
    ok(code == 1 and "didn't understand: --bogus" in err, "arguments it doesn't know", err)
    code, out, err, _ = run("archive")
    ok(code == 1 and "unknown command" in err, "a command it doesn't know", err)

    # ---- the real kitmail wrapper, with KITMAIL_APP="both" in Kit's config, and the Outlook kitmail
    zsh = shutil.which("zsh")
    if not zsh:
        print("skip the wrapper (no zsh here)")
    else:
        H2 = T / "home2"
        I2 = H2 / "Claude/Agents/kit/.install"
        plat = I2 / "platform/mac/mail"
        plat.mkdir(parents=True)
        shutil.copy2(REPO / "platform/mac/mail/kitmail_both.py", plat / "kitmail_both.py")
        kitbase.outlook(plat)
        (I2 / "shared/morning").mkdir(parents=True)
        shutil.copy2(REPO / "shared/kit_schema.py", I2 / "shared/kit_schema.py")
        kitbase.base(I2 / "shared")
        shutil.copytree(REPO / "shared/schema", I2 / "shared/schema")
        for d in ("mail", "calendar"):
            (I2 / d).mkdir()
            (I2 / d / "config.json").write_text(json.dumps({"exclude": []}))
        US, RS, GS = "\x1f", "\x1e", "\x1d"
        OPEN = T / "outlook-open"
        SLOG = T / "scripts.log"
        osa = T / "fake_osascript.py"
        osa.write_text(f'''import os, sys
script = sys.stdin.read()
open({str(SLOG)!r}, "a").write(script + "\\n=====\\n")
key = next((l[len("-- kitmail: "):].strip() for l in script.splitlines() if l.startswith("-- kitmail: ")), "?")
if key == "check":
    sys.stdout.write("16.92{US}1{US}1" if os.path.exists({str(OPEN)!r}) else "NOT-RUNNING")
elif key == "accounts":
    sys.stdout.write("School{US}pat.school@example.com{RS}")
elif key == "list inbox":
    sys.stdout.write("5001{US}School{GS}pat.school@example.com{US}Registrar <reg@example.com>{US}{US}"
                     "Spring registration{US}2026-12-18 10:15{US}false{US}not flagged{RS}")
elif key == "draft":
    sys.stdout.write("opened")
''')
        cfg = I2 / "shared/morning/config"
        cfg.write_text('KITMAIL_APP="both"\nKITMAIL_RECORD="off"\n')
        wenv = dict(os.environ, HOME=str(H2), KITMAIL_OSASCRIPT=f"{sys.executable} {osa}", KITMAIL_RECORD="off",
                    KITMAIL_FAST="off", PYTHONUTF8="1")
        for k in ("KITMAIL_APP", "KITMAIL_WRAPPER", "KITMAIL_DRAFT_APP", "KITMAIL_START_OUTLOOK", "KIT_DIR"):
            wenv.pop(k, None)

        def km(*args, stdin=None, **env):
            r = subprocess.run([zsh, str(REPO / "platform/mac/mail/kitmail"), *args], input=stdin,
                               capture_output=True, text=True, env=dict(wenv, **env), timeout=120)
            return r.returncode, r.stdout, r.stderr

        OPEN.write_text("open")
        code, out, err = km("accounts")
        accts = json.loads(out) if code == 0 and out.strip() else []
        ok(code == 0 and {"name": "School", "emails": ["pat.school@example.com"], "enabled": True, "app": "outlook"}
           in accts, "the wrapper with \"both\": Outlook's accounts, through the Outlook kitmail", (out, err))
        ok("Apple Mail's accounts are left out" in err,
           "and Apple Mail, which can't answer here, is said to be missing", err)
        code, out, err = km("inbox", "--hours", "24")
        ok(code == 0 and [m["id"] for m in json.loads(out)] == ["5001"] and json.loads(out)[0]["app"] == "outlook",
           "the wrapper's inbox", (out, err))
        SLOG.unlink()
        code, out, err = km("draft", "--to", "reg@example.com", "--subject", "Re: Spring registration", "--app",
                            "outlook", stdin="Thanks, I'll register Monday.")
        scripts = SLOG.read_text().split("\n=====\n") if SLOG.exists() else []
        drafts = [s for s in scripts if "-- kitmail: draft" in s]
        ok(code == 0 and drafts and "register Monday" in drafts[-1], "a draft with --app outlook opens in Outlook, "
           "--app dropped and the piped body kept", (out, err))
        cfg.write_text('KITMAIL_APP="both"\nKITMAIL_RECORD="off"\nKITMAIL_DRAFT_APP="outlook"\n')
        SLOG.unlink()
        code, out, err = km("draft", "--to", "reg@example.com", "--subject", "Question", "--body", "Hello")
        ok(code == 0 and any("-- kitmail: draft" in s for s in SLOG.read_text().split("\n=====\n")),
           "KITMAIL_DRAFT_APP=\"outlook\" sends a draft with neither --app nor --from there", (out, err))
        OPEN.unlink()
        code, out, err = km("inbox")
        ok(code == 1 and "no mail read" in err, "Outlook closed and Apple Mail unable: nothing read, exit 1",
           (out, err))
        (plat / "kitmail_both.py").unlink()
        code, out, err = km("inbox")
        ok(code == 1 and "kitmail_both.py isn't installed" in err, "\"both\" without kitmail_both.py: said", err)
    # Which account is which isn't known (a lookup failed): nothing is taken for a copy (1.8.46).
    import importlib.util
    spec = importlib.util.spec_from_file_location("kmb", str(REPO / "platform/mac/mail/kitmail_both.py"))
    kmb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kmb)
    row = {"account": "Exchange", "from": "Pat <pat@example.com>", "subject": "Same", "received": "2026-12-01 09:00"}
    pair = [("mail", [dict(row, id="1")]), ("outlook", [dict(row, id="2")])]
    ok([len(r) for _a, r in kmb.without_twins(pair, None)] == [1, 1], "accounts unknown: both are shown, none lost")
    ok([len(r) for _a, r in kmb.without_twins(pair, {"Exchange": "Exchange"})] == [1, 0],
       "the same account by address: Outlook's copy is dropped", kmb.without_twins(pair, {"Exchange": "Exchange"}))
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"\nkitmail both tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
