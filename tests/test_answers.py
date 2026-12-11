#!/usr/bin/env python3
"""Tests for kit-answers (1.8.18): answers found in pasted chats (by Q-ID), mail (inline replies under quoted
questions, and numbered replies to a quoted ask), and screenshots (tesseract, when installed); closed tickets
harvested from ServiceNow CSV and Jira JSON exports (by Q-ID or wording; open tickets skipped; resolution notes as
the answer, the ticket as the source, the assignment group as the role); addresses removed, credentials held, a Q-ID
open in two projects needs the project; list, apply (read-only without --yes; then the tracker first), drop.

  python3 tests/test_answers.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-answers"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-answers-"))
KIT, LIB = TMP / "kit", TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-11", PYTHONUTF8="1")
COLS = ["Q-ID", "Question", "Source", "Owner role", "Asked", "Due", "Status", "Answer", "Answer source",
        "Answer goes to", "Answered by (role)", "Answered"]


def tracker(project, rows):
    d = LIB / "artifacts" / project
    d.mkdir(parents=True, exist_ok=True)
    lines = [f"# Open questions: {project}", "", "## Questions", "", "| " + " | ".join(COLS) + " |",
             "|" + "---|" * len(COLS)]
    lines += ["| " + " | ".join(r + [""] * (len(COLS) - len(r))) + " |" for r in rows]
    (d / "questions.md").write_text("\n".join(lines) + "\n")
    return d / "questions.md"


ORD = tracker("Orders", [
    ["Q-001", "Which region hosts the DR copy?", "IA v0.3", "SRE", "01-Dec-2026", "", "asked", "", "", "6.2"],
    ["Q-002", "Is the vendor SOC 2 report current?", "IA v0.3", "Vendor management", "", "", "open", "", "", "8.1"],
    ["Q-003", "Which team owns the batch scheduler?", "IA v0.3", "Operations", "", "", "open", "", "", "5.1"],
])
LED = tracker("Ledger", [
    ["Q-001", "What is the agreed RPO for the ledger?", "GDS v1.0", "SRE", "09-Dec-2026", "", "asked", "", "", ""],
    ["Q-004", "Does the ledger hold card data?", "GDS v1.0", "Compliance", "15-Nov-2026", "", "asked", "", "", "7.3"],
])


def run(*a, stdin=None, env=None):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, input=stdin,
                       env=dict(ENV, **(env or {})), timeout=120, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def pending():
    rc, out, _ = run("list", "--json")
    return json.loads(out)


chat = TMP / "chat.txt"
chat.write_text("[10:42] Pat (SRE): Q-002 yes, it's current - renewed in October, copy from pat@example.com\n"
                "[10:43] Pat (SRE): and Q-1? that's East US 2, paired with Central US\n")
rc, out, err = run("propose", "--text", chat, "--project", "Orders", "--by", "Vendor management")
ps = pending()
ok(rc == 0 and [(p["project"], p["id"]) for p in ps] == [("Orders", "Q-002"), ("Orders", "Q-001")],
   "a pasted chat: answers by Q-ID", out + err)
ok(ps[0]["answer"] == "yes, it's current - renewed in October, copy from [address]" and "@" not in json.dumps(ps),
   "addresses removed", ps[0])
ok(ps[1]["answer"].startswith("that's East US 2") and ps[0]["by"] == "Vendor management"
   and ps[0]["source"] == "pasted text, 11-Dec-2026", "the answer after the ID; --by and the source", ps)
rc, out, _ = run("propose", "--text", chat, "--project", "Orders")
ok(rc == 1 and len(pending()) == 2, "the same answers again: no duplicates", out)

amb = TMP / "amb.txt"
amb.write_text("Q-001: done.\n")
rc, out, _ = run("propose", "--text", amb)
ok(rc == 1 and "Q-001 is open in 2 projects: give --project" in out, "a Q-ID open in two projects", out)
amb.write_text("For Ledger, Q-001: 15 minutes, agreed with the business.\n")
rc, out, _ = run("propose", "--text", amb)
ok(rc == 0 and pending()[-1]["project"] == "Ledger" and pending()[-1]["answer"].startswith("15 minutes"),
   "the project's name settles it", out)

mail = TMP / "reply.eml"
mail.write_text("From: Ops Lead <ops@example.com>\nTo: arch@example.com\nSubject: RE: Orders: open questions\n"
                "Date: Thu, 10 Dec 2026 09:30:00 -0500\nContent-Type: text/plain; charset=utf-8\n\n"
                "Answers inline.\n\n> Which team owns the batch scheduler?\nThe platform operations team; "
                "ticket queue OPS-BATCH.\n\n> Something else entirely?\nNot ours.\n")
rc, out, err = run("propose", "--mail", mail, "--project", "Orders", "--by", "Operations")
p = pending()[-1]
ok(rc == 0 and p["id"] == "Q-003" and p["answer"].startswith("The platform operations team")
   and p["source"] == 'mail "RE: Orders: open questions", 10-Dec-2026' and "by its wording" in p["how"],
   "a mail: the reply under a quoted question", (out, err, p))

ask = TMP / "toppost.eml"
ask.write_text("From: c@example.com\nSubject: RE: Ledger questions\nDate: Fri, 11 Dec 2026 08:00:00 -0500\n\n"
               "Hi,\n\n1. Yes, tokenised card numbers only, no full PANs.\n\nThanks\n\n"
               "> 1. Q-004: Does the ledger hold card data?\n")
rc, out, _ = run("propose", "--mail", ask, "--project", "Ledger", "--by", "Compliance")
p = pending()[-1]
ok(rc == 0 and p["id"] == "Q-004" and p["answer"].startswith("Yes, tokenised") and "number" in p["how"],
   "a numbered reply to a quoted ask", (out, p))

cred = TMP / "cred.txt"
cred.write_text("Q-003: use the service account, password: Hunter2Hunter2!\n")
n = len(pending())
rc, out, _ = run("propose", "--text", cred, "--project", "Orders")
ok(rc == 1 and len(pending()) == n and "credential-shaped" in out, "credential-shaped text held", out)

csvf = TMP / "closed.csv"
csvf.write_text("number,state,short_description,close_notes,assignment_group,closed_at\n"
                "INC0012345,Closed,Ledger Q-004 card data question,Confirmed with PCI team: tokens only.,Compliance,"
                "2026-12-09 14:22:01\n"
                "INC0012346,Resolved,Confirm agreed RPO for the ledger service,RPO agreed at 15 minutes by the "
                "business owner.,SRE,2026-12-10 10:00:00\n"
                "INC0012347,In Progress,Which region hosts the DR copy,Working on it,SRE,\n")
for p in pending():
    run("drop", p["n"])
rc, out, err = run("harvest", "--tickets", csvf, "--project", "Ledger")
ps = pending()
ok(rc == 0 and "from 3 tickets (1 not closed)" in out and [(p["id"], p["by"]) for p in ps] ==
   [("Q-004", "Compliance"), ("Q-001", "SRE")], "closed tickets: by Q-ID and by wording; open ones skipped",
   out + err)
ok(ps[0]["source"] == "ticket INC0012345, closed 09-Dec-2026" and ps[0]["answer"].startswith("Confirmed with PCI")
   and "Q-ID" in ps[0]["how"] and "much the same" in ps[1]["how"], "the ticket as the source", ps)
jira = TMP / "jira.json"
jira.write_text(json.dumps({"issues": [{"key": "ARCH-77", "fields": {
    "summary": "Orders Q-002 vendor SOC 2 status", "status": {"name": "Done"}, "resolutiondate": "2026-12-08T10:00:00",
    "components": [{"name": "Vendor management"}], "comment": {"comments": [{"body": "Report dated 30-Sep-2026 is "
                                                                                     "on file."}]}}}]}))
rc, out, _ = run("harvest", "--tickets", jira)
p = pending()[-1]
ok(rc == 0 and (p["project"], p["id"], p["by"]) == ("Orders", "Q-002", "Vendor management")
   and p["source"] == "ticket ARCH-77, closed 08-Dec-2026", "a Jira export", (out, p))

rc, out, _ = run("apply", "all")
ok(rc == 0 and "Read-only" in out and "| Q-004 | Does the ledger hold card data? |" in LED.read_text()
   and "asked |  |" in LED.read_text(), "apply without --yes changes nothing", out)
first = pending()[0]["n"]
rc, out, err = run("apply", first, "--yes")
led = LED.read_text()
ok(rc == 0 and f"recorded A{first}: Ledger Q-004 answered" in out and "Confirmed with PCI team: tokens only." in led
   and "| answered | Confirmed with PCI" in led and "ticket INC0012345, closed 09-Dec-2026" in led
   and "| Compliance | 11-Dec-2026 |" in led, "apply --yes: the tracker first", out + err + led)
ok("kit-questions sync --project \"Ledger\"" in out and "Answers to work into the next draft" in out,
   "then the sections and the sync check", out)
ok(all(p["n"] != first for p in pending()), "an applied proposal leaves the list", pending())
rc, out, _ = run("drop", "A99")
ok(rc == 2 and "no proposal A99" in _, "drop: an unknown proposal", _)
ok(oct(os.stat(KIT / ".install/state/answers/pending.json").st_mode & 0o777) == "0o600" or os.name == "nt",
   "the proposals are owner-only")

SHOT_TEXT = "Q-003: The platform operations team owns it."
FONTS = ["DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
         "/System/Library/Fonts/Helvetica.ttc", "C:/Windows/Fonts/arial.ttf", "Arial.ttf"]


def shot_font(ImageFont):
    """A font big and clean enough to read: Pillow's own bitmap font is too small for tesseract ("Q-003" comes back
    as "(0.003"), and macOS has no DejaVu Sans, so try the usual system fonts and Pillow's scalable default."""
    for name in FONTS:
        try:
            return ImageFont.truetype(name, 44)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=44)       # Pillow 10.1 and later, with FreeType
    except (TypeError, OSError, ImportError):
        return None


if shutil.which("tesseract"):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        ImageFont = None
        print("skip a screenshot: no Pillow")
    font = shot_font(ImageFont) if ImageFont else None
    if ImageFont and not font:
        print("skip a screenshot: no font big enough to read (and this Pillow has no scalable default)")
    if font:
        img = Image.new("RGB", (1400, 160), "white")
        ImageDraw.Draw(img).text((20, 50), SHOT_TEXT, fill="black", font=font)
        shot = TMP / "shot.png"
        img.save(shot)
        seen = subprocess.run([shutil.which("tesseract"), str(shot), "-", "--psm", "6"], capture_output=True,
                              text=True, timeout=120).stdout
        if "Q-003" not in seen or "operations team" not in seen:
            # tesseract's reading, not kit-answers, is what's off here: say what it read, and don't count it
            print(f"skip a screenshot: this tesseract read the test image as {' '.join(seen.split())[:80]!r}")
        else:
            for p in pending():
                run("drop", p["n"])
            rc, out, err = run("propose", "--image", shot, "--project", "Orders")
            p = (pending() or [{}])[-1]
            ok(rc == 0 and p.get("id") == "Q-003" and "operations team" in p.get("answer", "")
               and p.get("source") == "screenshot shot.png", "a screenshot read with tesseract", (out, err, p))
rc, _, err = run("propose", "--image", TMP / "x.png", "--project", "Orders", env={"PATH": "/nonexistent"})
ok(rc == 2 and "tesseract" in err, "no tesseract: says how else", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-answers tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
