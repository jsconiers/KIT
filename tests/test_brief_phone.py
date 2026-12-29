#!/usr/bin/env python3
"""Texts, the brief, and the phone (1.8.29): the sent-text copies and their weekly audit; every undelivered text in
one place (kit-unsent); why a section is missing (kit-sections); decisions waiting on one page (kit-approvals); the
phone inbox's to-do tags, prayer requests, and trade notes, and the Shortcuts that write them (kit-shortcuts); what
changed since the last brief that went (kit-changes); the audience preview (kit-audience); brief tuning from the
phone (kit-tuning, and text-back's skip/less/more); and the runner's three calls (kit-briefprep). Throwaway Kits and
made-up texts only.

Run: python3 tests/test_brief_phone.py
"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time


REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
BIN = SHARED / "bin"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)
        if detail:
            print("     " + str(detail)[:1200].replace("\n", "\n     "))


def fresh():
    # HOME is the throwaway one too: deliver.py finds Kit's folder under HOME, never the live one
    kit = pathlib.Path(tempfile.mkdtemp(prefix="kit-brief-phone-")) / "home/Claude/Agents/kit"
    for d in ("briefs", ".install/shared/morning", ".install/state", ".install/textback", ".install/brief.d",
              ".install/logs"):
        (kit / d).mkdir(parents=True, exist_ok=True)
    (kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
    (kit / "QUEUE.md").write_text("# Queue\n\n## Sprint\n\n## Alex\n\n- [ ] **Existing item** (added 01-Dec-2026)\n\n"
                                  "## Kit\n\n## Waiting on others\n\n## Someday\n\n## Done\n")
    return kit


def env(kit, **extra):
    # KIT_OSV_URL: the weekly brief asks whether Kit's packages have known problems, and here nothing is looked up (1.9.9: GitHub's
    # run with the network taken away heard this test ask for the service's name)
    e = dict(os.environ, KIT_DIR=str(kit), HOME=str(kit.parent.parent.parent), PYTHONUTF8="1", KIT_OSV_URL="http://127.0.0.1:9")
    for k in ("HELD_PAGES", "WORK_TERMS", "SENT_TEXTS_DAYS", "TUNING_MIN", "CHANGES", "KIT_TODAY", "KIT_NOW"):
        e.pop(k, None)
    e.update(extra)
    return e


def cmd(kit, name, *args, **extra):
    r = subprocess.run([sys.executable, str(BIN / name), *args], capture_output=True, text=True, timeout=120,
                       env=env(kit, **extra), cwd=str(kit))
    return r.returncode, r.stdout, r.stderr


def py(kit, code, **extra):
    r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(SHARED)!r})\n" + code],
                       capture_output=True, text=True, timeout=120, env=env(kit, **extra), cwd=str(kit))
    return r.returncode, r.stdout, r.stderr


# ---- A. The copies of sent texts, and the audit
kit = fresh()
rc, out, err = py(kit, """
import deliver, kit_texts
deliver.record_sent("Morning: 3 to-dos. [work] budget review moved.", "morning")
deliver.record_sent("Paid $1,250 on the card 4111 1111 1111 1111.", "morning")
deliver.record_sent("SPX +$450 at the 10:30 stop.", "alert")
deliver.record_sent("Call Ann Whitlock about the visit; ring 555-123-4567.", "morning")
print(len(kit_texts.sent(7)))
""")
log = kit / ".install/textback/sent-texts.jsonl"
ok(rc == 0 and out.strip() == "4" and log.exists() and oct(log.stat().st_mode & 0o777) == "0o600",
   "every text Kit sends is copied, owner-only, with its source", (out, err))
ok((kit / ".install/textback/sent.jsonl").exists(), "the hash ledger text-back relies on is still written")
(kit / "care").mkdir()
(kit / "care/care-list.md").write_text("# Care list\n\n## NG\n\n### Ann Whitlock (NG): hospital\n\n### Bo (NG): grief\n")
rc, out, err = cmd(kit, "kit-textaudit")
ok(rc == 0 and "4 texts sent in the last 7 days; 4 slips" in out, "the audit: four slips in four texts", out + err)
ok("[work]" in out and "No work content" in out, "a [work] line in a text is a slip", out)
ok("No account, card, or ID numbers" in out and "4111" not in out and "####" in out,
   "a card number is a slip, shown masked", out)
ok("No amounts in a text" in out and out.count("No amounts in a text") == 1, "an amount is a slip, but not in an alert",
   out)
ok("First names only" in out and "Whitlock" not in out and "W." in out, "a care-list surname is a slip, initial only",
   out)
ok("555" not in out and "phone number" not in out.lower().split("rule")[0], "a phone number isn't an account number",
   out)
rc, out, err = cmd(kit, "kit-textaudit", "brief")
ok(out.startswith("Sent-text audit\n") and "Should have been caught by:" in out, "the weekly review's section", out)
old = int(time.time()) - 20 * 86400
log.write_text(json.dumps({"t": old, "source": "x", "text": "old one"}) + "\n" + log.read_text())
py(kit, "import kit_texts; kit_texts.log_text('a new one', 'morning')")
ok("old one" not in log.read_text() and "a new one" in log.read_text(), "copies older than 14 days are trimmed")
# 1.8.40 (N22): trimmed every day even when nothing new is written, and never in a backup.
log.write_text(json.dumps({"t": old, "source": "x", "text": "quiet-fortnight one"}) + "\n" + log.read_text())
cmd(kit, "kit-unsent", "brief")
ok("quiet-fortnight one" not in log.read_text() and "a new one" in log.read_text(),
   "a quiet fortnight: the morning's kit-unsent trims the log with no new text")
r = py(kit, "import importlib.machinery, importlib.util, os, sys; "
            f"ld = importlib.machinery.SourceFileLoader('kb', {str(BIN / 'kit-backup')!r}); "
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('kb', ld)); ld.exec_module(m); "
            "print('\\n'.join(m.walk(m.KIT)))")
listed = r[1] if isinstance(r, tuple) else str(r)
ok(".install/textback/sent-texts.jsonl" not in listed and listed.strip(),
   "the sent-texts log is left out of backups", listed[-300:])
(kit / ".install/textback/state.json").write_text('{"last_rowid": 1}')
(kit / ".install/textback/state.tmp").write_text("{}")
r = py(kit, "import importlib.machinery, importlib.util; "
            f"ld = importlib.machinery.SourceFileLoader('kb', {str(BIN / 'kit-backup')!r}); "
            "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('kb', ld)); ld.exec_module(m); "
            "print('\\n'.join(m.walk(m.KIT)))")
listed = r[1] if isinstance(r, tuple) else str(r)
ok(".install/textback/state." not in listed and ".install/textback/sent.jsonl" in listed,
   "text-back's changing state file is left out of backups, and the rest of its folder isn't", listed[-300:])

# ---- B. kit-unsent: every text that didn't go
kit = fresh()
(kit / "briefs/unsent-morning.txt").write_text("Morning text that failed.\n")
(kit / "briefs/unsent-morning.receipt.json").write_text(json.dumps({"sides": {"work": {"state": "sent"},
                                                                              "personal": {"state": "failed"}}}))
(kit / "briefs/unsent-eod.txt").write_text("Evening wrap that failed.\n")
(kit / ".install/textback/state.json").write_text(json.dumps({"unsent": [{"reply": "r", "text": "what's today",
                                                                          "asked": time.time() - 3600}]}))
(kit / ".install/state/restday-held.jsonl").write_text(json.dumps({"held": "2026-12-12T09:00:00", "text": "held one",
                                                                   "kind": "rest day"}) + "\n")
rc, out, err = cmd(kit, "kit-unsent")
today = dt.date.today().isoformat()   # real clock: this part clears any made-up day, and kit-unsent names today's own run
ok(rc == 0 and "the morning run's text (the personal side didn't go)" in out
   and f"kit-replay {today} --resend" in out, "a failed morning text, the side that didn't go, and kit-replay", out + err)
ok("the eod run's text" in out and "kit-unsent resend eod --yes" in out, "any other run: kit-unsent resend", out)
ok("a text-back reply to \"what's today\"" in out and "every few minutes" in out, "a text-back reply that didn't go", out)
ok("1 held text" in out and "rest day or quiet hours end" in out, "texts held for the rest day", out)
rc, out, err = cmd(kit, "kit-unsent", "brief")
ok(out.startswith("Texts that didn't go\n") and "2 run texts" in out and "1 text-back reply" in out,
   "the brief's line", out)
rc, out, err = cmd(kit, "kit-unsent", "resend", "eod")
ok(rc == 0 and "Would send the eod run's kept text" in out and "--yes" in out
   and (kit / "briefs/unsent-eod.txt").exists(), "resend without --yes only says what it would do", out + err)
rc, out, err = cmd(kit, "kit-unsent", "resend", "weekly")
ok(rc == 2 and "no kept text for the weekly run" in err, "resend of a run with nothing kept", err)
for f in list((kit / "briefs").glob("unsent-*")) + [kit / ".install/textback/state.json",
                                                     kit / ".install/state/restday-held.jsonl"]:
    f.unlink()
rc, out, err = cmd(kit, "kit-unsent", "brief")
ok(rc == 0 and out == "", "nothing waiting: nothing in the brief", out)

# ---- C. kit-sections: why a section is missing
kit = fresh()
tsv = kit / "briefs/sections-morning.tsv"
(kit / "briefs/extra-prayer.txt").write_text("Wednesday prayer list\n- 3 new\n")
(kit / "briefs/extra-mba.txt").write_text("MBA application\n- essay due\n")
(kit / "briefs/extra-upkeep.txt").write_text("Home upkeep\n- filters\n")
tsv.write_text("prayer\tok\t\nmba\tok\t\nupkeep\tok\t\nold\tok\t\n")
rc, out, err = cmd(kit, "kit-sections", "keep", "morning")
ok(rc == 0 and "4 sections kept" in out, "keep: the sections of a brief that went", out + err)
for f in ("extra-prayer.txt", "extra-mba.txt", "extra-upkeep.txt"):
    (kit / "briefs" / f).unlink()
tsv.write_text("prayer\tempty\t\nmba\tfailed\texit 1\nupkeep\toff\t\nnewhook\ttimeout\tafter 60 s\n")
steps = kit / ".install/logs/steps"
steps.mkdir(parents=True)
(steps / f"{today}-morning.jsonl").write_text(
    json.dumps({"ts": "x", "mode": "morning", "step": "outlook", "status": "failed", "detail": "Outlook isn't running"})
    + "\n" + json.dumps({"ts": "x", "mode": "morning", "step": "weekly scorecard", "status": "skipped",
                         "detail": "no journal"}) + "\n"
    + json.dumps({"ts": "x", "mode": "morning", "step": "health", "status": "ok"}) + "\n")
brief = kit / f"briefs/{today}.md"
brief.write_text("# Morning brief\n\n## Calendar\n\n- 9:00 standup\n")
rc, out, err = cmd(kit, "kit-sections", "append", "morning", str(brief))
b = brief.read_text()
ok(rc == 0 and "## Not in this brief" in b, "append: the block at the brief's end", out + err)
ok("- Wednesday prayer list: nothing to report today." in b and "- MBA application: its hook failed (exit 1)." in b
   and "- Home upkeep: turned off (its hook isn't executable)." in b, "each missing section, with why", b)
ok("- old: its hook is gone from .install/brief.d." in b and "- newhook: its hook ran out of time (after 60 s)." in b,
   "a removed hook, and a new hook that timed out", b)
ok("- Calendar (Outlook): failed: Outlook isn't running." in b and "- Weekly scorecard: skipped: no journal." in b
   and "Health check" not in b, "a connector that failed and a step the model skipped; nothing for a step that went", b)
rc, out, err = cmd(kit, "kit-sections", "append", "morning", str(brief))
ok(brief.read_text().count("## Not in this brief") == 1, "appended once only")
kit2 = fresh()
(kit2 / f"briefs/{today}.md").write_text("# Morning brief\n")
rc, out, err = cmd(kit2, "kit-sections", "append", "morning", str(kit2 / f"briefs/{today}.md"))
ok("Not in this brief" not in (kit2 / f"briefs/{today}.md").read_text(), "nothing missing: nothing added", out)

# ---- D. kit-approvals: one page
kit = fresh()
(kit / "briefs/pending-commitments.md").write_text(
    "# Commitments\n\n| ID | Status | Action | Role | Due | Source | Found |\n|---|---|---|---|---|---|---|\n"
    "| C3 | proposed | Send the draft to Sam | owner | 18-Dec-2026 | sent mail | 14-Dec |\n"
    "| C4 | confirmed | Old one | owner | - | x | y |\n")
(kit / "briefs/pending-actions.md").write_text(
    "# Actions\n\n- [action] Book the room | owner: Alex | due: no date | project: general | source: [Notes] | id: A7\n"
    "- [action] Done one | owner: Alex | due: no date | project: general | source: [Notes] | id: A2 | dropped 01-Dec-2026\n")
(kit / ".install/state/toolwatch-held.json").write_text(json.dumps({"held": ["mcp__mailer__send_message"]}))
(kit / ".install/logs/ledger-problems.json").write_text(json.dumps(
    {"career/mba.json": {"path": "career/mba.json", "why": "isn't valid JSON", "desk": "kit-mba",
                         "since": "2026-12-14"}}))
(kit / "career").mkdir()
(kit / "career/mba.json").write_text("{broken")
(kit / ".install/textback/pending.json").write_text(json.dumps({"K7Q2": {"expires": time.time() + 600,
                                                                         "summary": "move the 3pm to Friday"}}))
(kit / "briefs/pending-lessons.md").write_text("<!-- kit-quality: a -->\n<!-- kit-quality: b -->\n")
rc, out, err = cmd(kit, "kit-approvals")
page = kit / "briefs/decisions-waiting.md"
ok(rc == 0 and page.exists() and oct(page.stat().st_mode & 0o777) == "0o600", "the page, owner-only", out + err)
ok("C3: Send the draft to Sam (due 18-Dec-2026): `kit-commitments mark C3 confirmed (or dropped)`" in out
   and "C4" not in out, "a commitment to confirm, with its command; a confirmed one isn't", out)
ok("A7: Book the room: `kit-actions approve A7" in out and "A2" not in out, "a meeting action to approve", out)
ok("mailer: send_message: `kit-toolwatch approve mailer send_message --yes`" in out, "a held tool", out)
ok("career/mba.json isn't valid JSON" in out and "(kit-mba stops)" in out and "career/mba.json.prev" in out,
   "a ledger Kit can't read, and how to put it back", out)
ok("move the 3pm to Friday: `text Kit the code K7Q2`" in out, "a change waiting for a text-back code", out)
ok("2 proposed lessons" in out, "lessons to approve", out)
rc, out, err = cmd(kit, "kit-approvals", "brief")
ok(out.startswith("Decisions waiting\n- Today's 3: career/mba.json isn't valid JSON") and "3 more can wait" in out and "for work" in out,
   "the brief asks the three most useful (1.9.6)", out)
rc, out, err = cmd(kit, "kit-approvals", "brief", ASK_A_DAY="0")
ok(out.startswith("Decisions waiting\n- 6 waiting for your yes (commitments to confirm: 1;"),
   "the brief's count line", out)

# ---- E. The phone inbox: to-do tags, prayer requests, trade notes; and the Shortcuts
kit = fresh()
rc, out, err = py(kit, f"""
import importlib.util
from importlib.machinery import SourceFileLoader
import kit_inbox as ki, kit_sync_core as core
class Device:
    def __init__(self, names):
        self.items = [{{"id": f"x://{{n}}", "name": name, "due": None, "done": False}} for n, name in enumerate(names)]
    def pull_open(self, l):
        return [{{"id": i["id"], "name": i["name"], "due": None}} for i in self.items if not i["done"]]
    def complete(self, l, ids):
        for i in self.items:
            if i["id"] in ids: i["done"] = True
        return ids
    def mirror(self, want, l):
        return []
import shutil, pathlib
k = pathlib.Path({str(kit)!r})
(k / ".install/shared/bin").mkdir(parents=True, exist_ok=True)
shutil.copy({str(BIN / "todo")!r}, k / ".install/shared/bin/todo")
shutil.copy({str(SHARED / "kit_queue.py")!r}, k / ".install/shared/kit_queue.py")
sys.path.insert(0, {str(pathlib.Path(__file__).resolve().parent)!r})
import kitbase
kitbase.base(k / ".install/shared")
todo = core.load_todo(k)
dev = Device(["todo: call the bank #work", "todo: order filters #home", "todo: refresh the runbook #kit",
              "pray: Ann (NG): surgery Friday", "trade: 10:42 SPX breakout, took it early"])
core.reconcile(todo, dev, "Alex", "Kit Inbox", "Kit: Alex", None, inbox=ki)
print(json.dumps([i["done"] for i in dev.items]))
""".replace("import kit_inbox", "import json, kit_inbox"))
q = (kit / "QUEUE.md").read_text()
ok(rc == 0 and json.loads(out.strip().splitlines()[-1]) == [True] * 5, "every phone line is filed and marked done",
   out + err)
ok("**call the bank** [work]" in q and "#work" not in q, "#work: tagged [work]", q)
ok("**order filters #home**" in q, "another tag stays in the title", q)
kit_part = q.split("## Kit")[1].split("##")[0]
ok("**refresh the runbook**" in kit_part and "#kit" not in q, "#kit: Kit's to-do", q)
pr = kit / ".install/inbox/prayer.jsonl"
ok(pr.exists() and "surgery Friday" in pr.read_text() and oct(pr.stat().st_mode & 0o777) == "0o600"
   and "surgery" not in q and not (kit / "briefs/requests.md").exists(),
   "a prayer request is kept for the prayer desk, owner-only, never a to-do or a request")
tn = kit / "journal/phone-notes.md"
ok(tn.exists() and "SPX breakout, took it early" in tn.read_text() and "SPX" not in q, "a trade note goes to the journal")
rc, out, err = cmd(kit, "kit-shortcuts")
ok(rc == 0 and "## Kit to-do" in out and "## Prayer request" in out and "## Trade note" in out
   and "## Receipt photo" in out and "list Kit Inbox" in out and "todo: [Provided Input]" in out,
   "four recipes, each writing a line the inbox reads", out[:300])
rc, out, err = cmd(kit, "kit-shortcuts", "check", "pray: Bo (VOH): new job")
ok("a prayer request" in out, "check: a dry run of the inbox's reading", out)
rc, out, err = cmd(kit, "kit-shortcuts", "check", "todo: plan the retreat #kit")
ok("a to-do for Kit: plan the retreat" in out, "check: #kit", out)
rc, out, err = cmd(kit, "kit-shortcuts", PRAYER_CHURCHES="NG,VOH")
ok("with NG, VOH" in out and "pray: [Provided Input 1] ([Menu Result])" in out, "PRAYER_CHURCHES offers the churches",
   out)

# 1.8.46 (R13): a text logged while another run trims the log is kept, once
kit = fresh()
log = kit / ".install/textback/sent-texts.jsonl"
log.write_text(json.dumps({"t": old, "source": "x", "text": "expired"}) + "\n")
rc, out, err = py(kit, """
import subprocess, time, json, kit_texts
real = kit_texts._must_read
def slow(path):
    rows = real(path)
    p = subprocess.Popen([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import kit_texts; "
                          "kit_texts.log_text('logged meanwhile', 'morning')" % sys.path[0]])
    time.sleep(1.5)
    slow.p = p
    return rows
kit_texts._must_read = slow
kit_texts.expire()
slow.p.wait()
kit_texts._must_read = real
print([r["text"] for r in kit_texts.sent(7)])
""")
ok(out.strip() == "['logged meanwhile']", "an append during a trim isn't lost", out + err)
ok(not list(log.parent.glob("*.tmp")), "and no temporary file is left")

# ---- F. kit-changes: since the last brief that went
kit = fresh()
q0 = ("# Queue\n\n## Sprint\n\n## Alex\n\n- [ ] **Existing item** (added 01-Dec-2026)\n"
      "- [ ] **File the report** [work]: due 18-Dec-2026 (added 01-Dec-2026)\n\n## Kit\n\n## Waiting on others\n\n"
      "- [ ] **Quote from the vendor** (added 01-Dec-2026)\n\n## Someday\n\n## Done\n")
(kit / "QUEUE.md").write_text(q0)
cache = kit / ".install/cache"
cache.mkdir(parents=True)


def calendar(day, events):
    (cache / f"calendar-{day}.json").write_text(json.dumps({"saved": f"{day}T06:00", "covers_from": day,
                                                            "covers_to": day, "events": events}))


calendar(today, [{"uid": "m1", "title": "Design review", "start": f"{today}T13:00:00", "end": f"{today}T14:00:00"}])
rc, out, err = cmd(kit, "kit-changes", "check", "--write")
ok(rc == 0 and "No brief to compare with yet" in out and not (kit / "briefs/extra-changes.txt").exists(),
   "the first run has nothing to compare with", out + err)
rc, out, err = cmd(kit, "kit-changes", "promote")
(kit / "QUEUE.md").write_text(q0.replace("due 18-Dec-2026", "due 21-Dec-2026").replace(
    "## Kit\n\n", "## Kit\n\n- [ ] **Renew the domain**: due 20-Dec-2026 (added 14-Dec-2026)\n\n").replace(
    "## Waiting on others\n\n", "## Waiting on others\n\n- [ ] **Access from the platform team** [work] (added 14-Dec-2026)\n"))
calendar(today, [{"uid": "m1", "title": "Design review", "start": f"{today}T15:00:00", "end": f"{today}T16:00:00"}])
rc, out, err = cmd(kit, "kit-changes", "check", "--write", WRAP_CALENDAR_SIDE="work")
ex = (kit / "briefs/extra-changes.txt").read_text() if (kit / "briefs/extra-changes.txt").exists() else ""
ok(ex.startswith("Changed since the last brief\n"), "the block", ex or out + err)
ok("New deadline: File the report, due 21-Dec-2026 (was 18-Dec-2026) [work] (QUEUE.md, Alex, line" in ex,
   "a moved deadline, with its old date, its tag, and its line", ex)
ok("New deadline: Renew the domain, due 20-Dec-2026 (QUEUE.md, Kit, line" in ex, "a new deadline", ex)
ok("Moved: Design review, now" in ex and "15:00 (was" in ex and "13:00) [work] (the calendar)" in ex,
   "a moved meeting, tagged work when the calendar is the work side", ex)
ok("New blocker: Access from the platform team [work] (QUEUE.md, Waiting on others, line" in ex
   and "Quote from the vendor" not in ex, "a new blocker; an old one isn't news", ex)
rc, out, err = cmd(kit, "kit-changes", "check", "--write")
ok((kit / "briefs/extra-changes.txt").exists(), "a run that didn't deliver: the next one still compares with the last "
   "brief that went")
cmd(kit, "kit-changes", "promote")
rc, out, err = cmd(kit, "kit-changes", "check", "--write")
ok(not (kit / "briefs/extra-changes.txt").exists() and "Nothing changed" in out, "after it went: nothing new", out)
st = kit / ".install/state/brief-changes.json"
ok(oct(st.stat().st_mode & 0o777) == "0o600", "the state is owner-only")
# 1.8.40 (N16): two meetings with one title and no IDs: a move of the first is seen; two moved, said as uncertain.
two = [{"title": "Standup", "start": f"{today}T09:00:00", "end": f"{today}T09:15:00"},
       {"title": "Standup", "start": f"{today}T11:30:00", "end": f"{today}T11:45:00"}]
calendar(today, two)
cmd(kit, "kit-changes", "check", "--write")
cmd(kit, "kit-changes", "promote")
calendar(today, [dict(two[0], start=f"{today}T10:00:00", end=f"{today}T10:15:00"), two[1]])
rc, out, err = cmd(kit, "kit-changes", "check", "--write")
ex = (kit / "briefs/extra-changes.txt").read_text() if (kit / "briefs/extra-changes.txt").exists() else ""
ok("Moved: Standup, now" in ex and "10:00 (was" in ex and "09:00)" in ex,
   "of two Standups with no IDs, a move of the first is reported", ex or out + err)
calendar(today, [dict(two[0], start=f"{today}T11:30:00"), dict(two[1], start=f"{today}T12:00:00")])
rc, out, err = cmd(kit, "kit-changes", "check", "--write")
ex = (kit / "briefs/extra-changes.txt").read_text() if (kit / "briefs/extra-changes.txt").exists() else ""
ok("Changed: Standup" in ex and "isn't certain" in ex and "now 11:30-" in ex and "12:00-" in ex and "(was 09:00-" in ex,
   "both moved: one line, said as uncertain", ex or out + err)


# 1.8.46 (N16): a changed end, a series whose days share an ID, a title with a bar in it
def cal_moves(was, now):
    ev = lambda rows: [dict({"title": t, "start": f"{d}T{a}:00", "end": f"{d}T{b}:00"}, **({"uid": u} if u else {}))  # noqa: E731
                       for t, d, a, b, u in rows]
    calendar(today, ev(was))
    cmd(kit, "kit-changes", "check", "--write")
    cmd(kit, "kit-changes", "promote")
    calendar(today, ev(now))
    got = cmd(kit, "kit-changes", "check")[1]
    return [ln for ln in got.splitlines() if "(the calendar)" in ln]


for name, uid in (("with no ID", ""), ("sharing a series ID", "series-1")):
    a, b = ("Sync", today, "09:00", "09:30", uid), ("Sync", today, "14:00", "14:30", uid)
    got = cal_moves([a, b], [a, ("Sync", today, "14:00", "15:00", uid)])
    ok(len(got) == 1 and "now 14:00-15:00 (was 14:00-14:30)" in got[0], f"two meetings {name}: a longer second one", got)
    got = cal_moves([a, b], [("Sync", today, "10:00", "10:30", uid), b])
    ok(len(got) == 1 and "Moved: Sync, now" in got[0] and "10:00 (was" in got[0], f"two meetings {name}: the first moved",
       got)
    ok(not cal_moves([a, b], [a, b]), f"two meetings {name}: nothing changed, nothing said")
for uid in ("", "bar-1"):
    got = cal_moves([("IT | Standup", today, "09:00", "09:15", uid)], [("IT | Standup", today, "09:30", "09:45", uid)])
    ok(len(got) == 1 and "Moved: IT | Standup, now" in got[0], "a title with a bar in it", got)
stp = kit / ".install/state"
old = [p for p in stp.rglob("*.json") if "\"baseline\"" in p.read_text() and "\"todos\"" in p.read_text()]
if old:
    d = json.loads(old[0].read_text())
    d["baseline"]["calendar"] = {"sync|" + str(today) + "#1": {"title": "Sync", "start": f"{today}T01:00", "end": ""}}
    old[0].write_text(json.dumps(d))
    rc, out, err = cmd(kit, "kit-changes", "check")
    ok(rc == 0 and "(the calendar)" not in out, "a state saved before 1.8.46 is read, with no moves made up", out + err)

# ---- G. kit-audience preview
kit = fresh()
cfg = kit / ".install/shared/morning/config"
cfg.write_text('OWNER_NAME="Alex"\nDELIVERY_PERSONAL="imessage"\nDELIVERY_WORK="teams"\n'
               'ONEDRIVE_PUBLISH_DIR="/tmp/x"\nPUBLISH_PERSONAL="off"\n')
(kit / ".install/brief.d/50-prayer").write_text("#!/bin/sh\n# kit-audience: church\necho x\n")
(kit / ".install/brief.d/60-mystery").write_text("#!/bin/sh\necho x\n")
(kit / "briefs/extra-50-prayer.txt").write_text("Wednesday prayer list\n- Ann: surgery recovery and strength\n")
(kit / "briefs/extra-60-mystery.txt").write_text("Mystery desk\n- something\n")
(kit / f"briefs/{today}.md").write_text(
    "# Morning brief\n\n## Meetings today\n\n- 9:00 Design review\n\n## To-dos\n\n- File the report [work]\n"
    "- Order filters\n\n## Wednesday prayer list\n\n- Ann: surgery recovery and strength\n\n## Mystery desk\n\n"
    "- something\n")
(kit / "briefs/latest-text.txt").write_text("Morning: design review at 9.\n")
(kit / "briefs/latest-text-personal.txt").write_text("Order filters. [work] File the report.\n")
(kit / "briefs/latest-text-work.txt").write_text("Design review at 9. Pray for Ann's surgery recovery and strength.\n")
(kit / "church/prayer/lists").mkdir(parents=True)
(kit / f"church/prayer/lists/{today}-NG.md").write_text("# Prayer list\n\n- Ann: surgery; call 555-123-4567\n")
rc, out, err = cmd(kit, "kit-audience", "preview", "--run", "morning")
ok(rc == 0 and "## Your phone (DELIVERY_PERSONAL: imessage)" in out and "## Work channels (DELIVERY_WORK: teams)" in out
   and "## OneDrive (only what is known to be work)" in out and "## Church handouts made today" in out,
   "each place", out[:600] + err)
ok("a [work] line in the phone's text" in out, "flagged: a [work] line in the phone's text", out)
ok("looks like it's from a church section (\"Wednesday prayer list\")" in out, "flagged: a church line in the work text",
   out)
ok("hook 60-mystery doesn't say who its section is for" in out and "50-prayer doesn't" not in out,
   "flagged: an unlabeled hook", out)
ok(f"{today}-NG.md: a phone number" in out and "555" not in out.split("## Flagged")[1], "flagged: a phone number in a "
   "handout, masked", out)
od = out.split("## OneDrive")[1].split("##")[0]
ok("Meetings today" in od and "File the report [work]" in od and "Order filters" not in od and "prayer" not in od,
   "OneDrive: only what's known to be work", od)
rc, out, err = cmd(kit, "kit-audience", "preview", "--write")
pv = kit / "briefs/preview-morning.md"
ok(rc == 0 and pv.exists() and oct(pv.stat().st_mode & 0o777) == "0o600" and "flagged" in out, "--write keeps it",
   out)

# ---- H. Brief tuning from the phone
kit = fresh()
(kit / "briefs/extra-upkeep.txt").write_text("Home upkeep\n- filters\n")
rc, out, err = py(kit, f"""
from importlib.machinery import SourceFileLoader
import importlib.util
loader = SourceFileLoader("tb", {str(BIN / "kit-textback")!r})
spec = importlib.util.spec_from_loader("tb", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
for t in ("Kit, skip upkeep", "Kit skipped upkeep", "kit less home upkeep", "Kit, more calendar", "Kit more"):
    print(m.handle(t, {{"plugins": []}}))
""")
lines = out.strip().splitlines()
ok(rc == 0 and lines[0].startswith("Noted: skipped Home upkeep (1 time") and lines[2].startswith(
    "Noted: less of Home upkeep (1 time") and lines[3].startswith("Noted: more of Calendar"),
   "text-back: skip, less, more SECTION are noted, the section matched by its title", out + err)
ok(lines[4] == "Nothing held.", "text-back: more alone is the next page of held texts", out)
tally = kit / ".install/state/brief-tuning.jsonl"
ok(tally.exists() and oct(tally.stat().st_mode & 0o777) == "0o600" and "filters" not in tally.read_text(),
   "only section names and counts are kept, owner-only")
rc, out, err = cmd(kit, "kit-tuning", "brief", "--no-mark")
ok("Brief tuning\n- One line for Home upkeep (skipped 2 times, less 1 time in 30 days): kit-tuning yes P1" in out,
   "three about a section: a proposal (one line: fewer than three skips)", out + err)
rc, out, err = cmd(kit, "kit-tuning", "yes", "P1")
pt = kit / "briefs/brief-tuning.txt"
ok(rc == 0 and pt.exists() and "Keep \"Home upkeep\" to one line." in pt.read_text(),
   "yes: the brief's prompt carries it", out + err + (pt.read_text() if pt.exists() else ""))
rc, out, err = cmd(kit, "kit-tuning", "brief")
ok(out == "", "an accepted change isn't proposed again", out)
rc, out, err = cmd(kit, "kit-tuning", "drop", "upkeep")
ok("Took back" in out and not pt.exists(), "drop: taken back, and the prompt's instruction is gone", out)

# ---- I. kit-briefprep: the runner's three calls
kit = fresh()
(kit / "briefs/unsent-eod.txt").write_text("x\n")
(kit / "briefs/sections-morning.tsv").write_text("")
rc, out, err = cmd(kit, "kit-briefprep", "before", "morning", "--test")
ok(rc == 0 and (kit / "briefs/extra-unsent.txt").exists() and (kit / "briefs/extra-approvals.txt").exists()
   and not (kit / ".install/state/brief-changes.json").exists(), "before: the sections, and a test run keeps no state",
   out + err)
rc, out, err = cmd(kit, "kit-briefprep", "before", "weekly")
ok((kit / "briefs/extra-text-audit.txt").exists() is False and rc == 0, "before weekly: no texts, no audit section",
   out + err)
# 1.8.31: a handoff due a check-in is its side's section; a test run drafts nothing
(kit / "handoffs").mkdir()
(kit / "handoffs/work.json").write_text(json.dumps({"last_id": 1, "handoffs": [{
    "id": "W1", "what": "Send the runbook", "to": "release manager", "given": "2026-01-01", "by": "2026-01-02",
    "check": "2026-01-01", "status": "open", "checked": []}]}))
rc, out, err = cmd(kit, "kit-briefprep", "before", "morning", "--test")
hw = kit / "briefs/extra-handoffs-work.txt"
ok(rc == 0 and hw.exists() and hw.read_text().startswith("Handoffs\n") and "[work] W1 Send the runbook" in hw.read_text()
   and not (kit / "handoffs/drafts").exists() and not (kit / "briefs/extra-handoffs-church.txt").exists(),
   "before: the work handoffs section, and a test run drafts nothing", out + err + (hw.read_text() if hw.exists() else ""))
(kit / f"briefs/{today}.md").write_text("# Morning brief\n")
rc, out, err = cmd(kit, "kit-briefprep", "after-model", "morning", str(kit / f"briefs/{today}.md"))
ok(rc == 0 and (kit / "briefs/preview-morning.md").exists(), "after-model: the preview is written", out + err)
rc, out, err = cmd(kit, "kit-briefprep", "delivered", "morning")
ok(rc == 0, "delivered: runs", out + err)

print(f"\nbrief and phone tests: {'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
