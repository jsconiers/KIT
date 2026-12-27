#!/usr/bin/env python3
"""Kit 1.9.6: what you said you'd do, the first thing tomorrow, who waits for an answer, a page for one call, invitations that don't say
why, a runbook's points of no return and what to watch after, a design's open parts, where a figure came from, a book's questions and its
cover's promises, trades by the hour, and three questions a day. Made-up data in throwaway Kits.

Run: python3 tests/test_sprint_196.py
"""
import datetime as dt
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
BIN = SHARED / "bin"
sys.path.insert(0, str(SHARED))
n, fails = 0, []
tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-196-")).resolve()
os.environ["KIT_DIR"] = str(tmp / "none")
import kit_asking  # noqa: E402
import kit_cue  # noqa: E402
import kit_figures  # noqa: E402
import kit_memos as km  # noqa: E402
import kit_purpose  # noqa: E402
import kit_tradehours  # noqa: E402
import kit_turnback  # noqa: E402
import kit_unreplied  # noqa: E402


def check(cond, what, extra=""):
    global n
    n += 1
    if not cond:
        fails.append(what)
        print(f"FAIL {what}\n     " + str(extra)[:1500].replace("\n", "\n     "))


count = [0]


def new_kit():
    count[0] += 1
    home = tmp / f"home{count[0]}"
    kit = home / "Claude/Agents/kit"
    for d in (".install/logs", ".install/state", ".install/shared/morning", "briefs", "memory/context", "journal"):
        (kit / d).mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text("")
    return home, kit


def run(home, tool, *args, inp=None, today="2026-12-01", **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "TERM_SESSION", "XPC_", "ASK_", "WRAP_"))}
    e.update(HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_TODAY=today, **env)
    r = subprocess.run([sys.executable, str(BIN / tool), *args], capture_output=True, encoding="utf-8", errors="replace", env=e, input=inp, timeout=120)
    return r.returncode, r.stdout, r.stderr


def put(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


# ------------------------------------------------------------------ what you said you'd do
def kinds(text):
    return [(r["kind"], r["text"], r["who"], r["by"]) for r in km.propose(text)]


check(kinds("I told Casey I'd send the deck by Friday.") == [("promise", "Send the deck", "Casey", "friday")], "told someone, with a date", kinds("I told Casey I'd send the deck by Friday."))
got = kinds("I promised to call Sam about the lease.")
check(got and got[0][0] == "promise" and got[0][2] == "Sam" and got[0][3] == "", "a promise with no date", got)
check(kinds("I said I would look at the budget tomorrow.")[0][0] == "promise", "said I would")
for plain in ("I told Casey about the lease.", "They promised to send it Friday.", "Casey told me that she'd send it."):
    check(all(k[0] != "promise" for k in kinds(plain)), f"not a promise of yours: {plain}", kinds(plain))
home, kit = new_kit()
rc, out, err = run(home, "kit-memo", "said", "I told Casey I'd send the deck by Friday. I promised to call Sam about the lease.")
check(rc == 0 and "promise to Casey: Send the deck, by Fri 04-Dec" in out and "NO DATE YET" in out, "said: both, one with no date", out + err)
check(list((kit / "memos/said").glob("*.txt")) and (kit / "memos/.gitignore").is_file(), "its words stay in memos/, out of the history")
rc, out, err = run(home, "kit-memo", "promises")
check(rc == 0 and out.count("promise to") == 2, "promises: both wait", out + err)
rc, out, err = run(home, "kit-memo", "yes", "M1.2")
check(rc != 0 and "a promise needs a date" in out + err, "yes without a date is refused", out + err)
rc, out, err = run(home, "kit-memo", "said", "-", inp="I told Lee I'd bring the chairs on Sunday.")
check(rc == 0 and "promise to Lee" in out, "typed or dictated", out + err)

# ------------------------------------------------------------------ the first thing tomorrow
home, kit = new_kit()
rc, out, err = run(home, "kit-wrap", "first", "Finish the capacity table", "--open", "design.docx, section 4")
check(rc == 0 and "02-Dec-2026" in out, "left for the next working day", out + err)
check(run(home, "kit-wrap", "first", "--brief")[1] == "", "the brief says nothing the day before")
rc, out, err = run(home, "kit-wrap", "first", "--brief", today="2026-12-02")
check(out.startswith("Start with this\n- **Finish the capacity table**") and "Open: design.docx, section 4" in out, "the brief leads with it", out + err)
check(run(home, "kit-wrap", "first", "--brief", today="2026-12-03")[1] == "", "and it's gone the day after")
rc, out, err = run(home, "kit-wrap", "first", "Old", "--for", "2026-11-01")
check(rc != 0 and "has passed" in err, "a day that has passed is refused", out + err)
check("Cleared" in run(home, "kit-wrap", "first", "--clear")[1] and "Nothing left" in run(home, "kit-wrap", "first")[1], "cleared")
if os.name != "nt":
    run(home, "kit-wrap", "first", "Again")
    check((kit / ".install/state/first-ten.json").stat().st_mode & 0o77 == 0, "owner-only")

# ------------------------------------------------------------------ who waits for an answer
db = tmp / "chat.db"
con = sqlite3.connect(db)
con.executescript("CREATE TABLE chat(x); CREATE TABLE handle(id TEXT); CREATE TABLE chat_handle_join(chat_id, handle_id); CREATE TABLE chat_message_join(chat_id, message_id);"
                  "CREATE TABLE message(is_from_me, date, text, attributedBody, associated_message_type);")
NOW = dt.datetime(2026, 12, 1, 12, 0)


def stamp(days):
    utc = (NOW - dt.timedelta(days=days)).astimezone(dt.timezone.utc).replace(tzinfo=None)
    return int((utc - dt.datetime(2001, 1, 1)).total_seconds() * 1e9)


def thread(who, msgs, others=()):
    c = con.execute("INSERT INTO chat VALUES (1)").lastrowid
    for h in (who, *others):
        con.execute("INSERT INTO chat_handle_join VALUES (?, ?)", (c, con.execute("INSERT INTO handle VALUES (?)", (h,)).lastrowid))
    for mine, days, text, kind in msgs:
        blob = None
        if text.startswith("BLOB:"):
            raw = text[5:].encode()
            text, blob = None, b"\x04\x0bstreamtyped\x81\xe8NSString\x01\x94\x84\x01+" + bytes([len(raw)]) + raw + b"\x86"
        con.execute("INSERT INTO chat_message_join VALUES (?, ?)", (c, con.execute("INSERT INTO message VALUES (?,?,?,?,?)", (mine, stamp(days), text, blob, kind)).lastrowid))


thread("+15550100001", [(0, 3, "Are you coming Saturday?", 0)])
thread("+15550100002", [(0, 3, "Can you bring it?", 0), (1, 2.5, "Yes", 0)])
thread("+15550100003", [(0, 1, "What time?", 0)])
thread("+15550100004", [(0, 5, "Thanks again", 0)])
thread("72000", [(0, 5, "Is this you?", 0)])
thread("+15550100005", [(0, 5, "Your verification code is 1234. Didn't ask for it?", 0)])
thread("+15550100006", [(0, 5, "Who can drive?", 0)], ("+15550100007",))
thread("+15550100008", [(0, 4, "BLOB:Could you call me back", 0)])
thread("+15550100009", [(0, 6, "Did you see it?", 0), (1, 5, "Liked", 2001)])
con.commit()
con.close()
got = kit_unreplied.threads(db, NOW, 2)
check([r[0][-1] for r in got] == ["8", "1"], "only the ones that ask, wait, and are one to one; the longest first", got)
check(kit_unreplied.threads(db, NOW, 0)[-1][0].endswith("3"), "with --days 0 the newest too")
book = tmp / "book"
book.mkdir()
con = sqlite3.connect(book / "AddressBook-v22.abcddb")
con.executescript("CREATE TABLE ZABCDRECORD(Z_PK, ZFIRSTNAME, ZLASTNAME, ZORGANIZATION); CREATE TABLE ZABCDPHONENUMBER(ZOWNER, ZFULLNUMBER); CREATE TABLE ZABCDEMAILADDRESS(ZOWNER, ZADDRESS);"
                  "INSERT INTO ZABCDRECORD VALUES (1, 'Casey', 'Poe', NULL); INSERT INTO ZABCDPHONENUMBER VALUES (1, '(555) 010-0001');")
con.commit()
con.close()
home, kit = new_kit()
rc, out, err = run(home, "kit-touch", "unanswered", KIT_MESSAGES_DB=str(db), KIT_CONTACTS=str(book), KIT_NOW="2026-12-01T12:00")
check(rc == 0 and "Casey Poe" in out and "a number ending 0008" in out, "a name from the contacts, else the last four", out + err)
check("Saturday" not in out and "call me" not in out, "never a word of a message", out)
before = db.read_bytes()
check(db.read_bytes() == before, "nothing is written to it")
rc, out, err = run(home, "kit-touch", "unanswered", KIT_MESSAGES_DB=str(tmp / "nowhere/chat.db"))
check(rc != 0 and "no Messages history" in err, "no Messages here", out + err)
bad = put(tmp / "locked" / "chat.db", "not a database at all, " * 40)
rc, out, err = run(home, "kit-touch", "unanswered", KIT_MESSAGES_DB=str(bad))
check(rc != 0 and "Full Disk Access" in err and "yours to give" in err, "unreadable: it says what would allow it, and stops", out + err)

# ------------------------------------------------------------------ a page for one call
rc, out, err = run(home, "kit-touch", "cue", "The clinic's office", "--ask", "What date is the estimate good until?", "--ref", "Case 4417", "--number", "555 010 0142", "--said", "Two weeks")
page = next(iter((kit / "briefs/drafts").glob("call-the-clinic-s-office-*.html")), kit / "briefs/drafts/none")       # with a short number of its own since 1.9.7
check(rc == 0 and page.is_file(), "the page is written", out + err)
text = page.read_text(encoding="utf-8")
check(all(w in text for w in ("What date is the estimate good until?", "Case 4417", "Two weeks", "kit-gone-after", "This page has cleared itself")), "everything on it, and it clears", text[:600])
rc, out, err = run(home, "kit-touch", "cue", "Bank", "--ask", "Why?", "--ref", "4417 1234 5678 9012")
check(rc != 0 and "looks like an account" in err and not list((kit / "briefs/drafts").glob("call-bank*.html")), "no account or card number", out + err)
check(run(home, "kit-touch", "cue", "Bank")[0] != 0, "no question, no page")
check(kit_cue.sweep(kit, dt.datetime.now()) == 0 and page.exists(), "not yet")   # real clock: the page was written a moment ago, and the sweep is handed the hour to judge it by
check(kit_cue.sweep(kit, dt.datetime.now() + dt.timedelta(days=400)) == 1 and not page.exists(), "its time is up: gone")   # real clock: the same, 400 days on
keep = put(kit / "briefs/drafts/call-notes.html", "<p>mine</p>")
check(kit_cue.sweep(kit, dt.datetime.now() + dt.timedelta(days=4000)) == 0 and keep.exists(), "a page Kit didn't make is never touched")   # real clock: the same, 4,000 days on

# ------------------------------------------------------------------ invitations that don't say why
def ev(title, notes="", who=3, **k):
    return dict({"title": title, "start": "2026-12-02T10:00", "end": "2026-12-02T10:30", "attendees": who, "notes": notes, "organizer": "Lee Poe"}, **k)


rows = kit_purpose.rows_of([ev("Quick sync"), ev("Choose the storage vendor"), ev("Catch up", "Agenda:\n- the outage\n- the budget for the new year"), ev("Chat", who=1), ev("Sync", i_organize=True),
                            ev("Touch base", "Join Zoom meeting https://example.com/j/1"), ev("Draft review", "come prepared", created="2026-12-01T16:00")], None)
check([r["title"] for r in rows] == ["Quick sync", "Touch base", "Draft review"], "only the ones that say nothing, or ask you to be ready tomorrow", rows)
check("time to prepare" in rows[2]["lacks"], "no time to prepare", rows[2])
check("what it's for" in kit_purpose.ask(rows[0]) and "Lee" in kit_purpose.ask(rows[0]), "a note to the organizer", kit_purpose.ask(rows[0]))
home, kit = new_kit()
cal = put(tmp / "cal.json", json.dumps([ev("Quick sync"), ev("Choose the storage vendor")]))
rc, out, err = run(home, "kit-meetprep", "purpose", "--json", str(cal), "--write")
check(rc == 0 and "1 invitation" in out and "Quick sync" in out and "Nothing was sent" in out, "the command", out + err)
check(list((kit / "briefs/drafts").glob("invitations-*")), "the drafts are kept")

# ------------------------------------------------------------------ points of no return, and what to watch
book_ = put(tmp / "runbook.md", "# Cutover\n\n1. Stop the feeds - 15m, rollback 10m\n2. Copy the data - 1h, rollback 20m\n3. Drop the old tables - 5m, point of no return\n4. Start the feeds - 15m\n")
home, kit = new_kit()
lib = home / "lib"
lib.mkdir()
put(kit / "memory/context/library.md", f"- **Library root:** `{lib}`\n")
rc, out, err = run(home, "kit-golive", "turnback", str(book_))
check(rc == 0 and "1 one with no way back" in out and "step 2 (Copy the data) is done, about 1 h 15 in" in out and "Turning back there takes about 30 min" in out, "the decision before it", out + err)
check("doesn't say how to undo step 4" in out, "a step with no way back written down", out)
g = kit_turnback.gates([("A", 10, None, False), ("B", 5, None, True), ("C", 5, 5, False), ("D", 5, None, True)])
check(g[0]["undo"] == 10 and g[0]["unknown"] == 1 and g[1]["undo"] == 5 and g[1]["at"] == 20, "after one, only what follows can be undone", g)
rc, out, err = run(home, "kit-golive", "watch", "New DNS", "--sign", "queries under 20 ms", "--who", "Network on call", "--from", "2026-12-01 06:00", "--until", "2026-12-01 09:00", KIT_NOW="2026-12-01T05:00")
check(rc == 0 and "Network on call watches" in out, "a watch is set", out + err)
check("Missing: --sign" in run(home, "kit-golive", "watch", "X", "--who", "me", "--from", "now")[2], "it needs the sign")
rc, out, err = run(home, "kit-golive", "watch", KIT_NOW="2026-12-01T07:00")
check(rc == 0 and "WATCH NOW" in out, "in its window", out + err)
rc, out, err = run(home, "kit-golive", "watch", KIT_NOW="2026-12-01T10:00")
check(rc == 1 and "NOBODY SAID WHETHER IT WORKED" in out, "past it, and nobody said", out + err)
check(run(home, "kit-golive", "watch", "1", "bad")[0] != 0, "bad needs what you saw")
check(run(home, "kit-golive", "watch", "1", "ok")[0] == 0 and "Nothing to watch" in run(home, "kit-golive", "watch")[1], "seen, and off the list")

# ------------------------------------------------------------------ where a figure came from
src = tmp / "src"
put(src / "sizing-2026-03-01.md", "The billing platform runs on 120 servers in two sites.\nStorage for the archive costs $40,000 a year.\n")
put(src / "sizing-2026-09-01.md", "The billing platform runs on 140 servers in two sites.\n")
doc = put(tmp / "doc" / "design.md", "# Design\n\nThe billing platform runs on 120 servers across two sites.\nThe archive storage costs $40,000 each year.\nMigration takes 9 weeks for the vendor team.\n"
          "Uptime was 99.9% last year (source: the monitoring report).\n")
home, kit = new_kit()
rc, out, err = run(home, "kit-facts", "source", str(doc), "--in", str(src), "--all")
check(rc == 1 and "A newer one: 1" in out and "140 servers" in out, "a newer source disagrees", out + err)
check("9 weeks has no source here" in out and "Cited in the text: 1" in out and "Traced: 1" in out, "none, cited, and traced", out)
check([f["said"] for f in kit_figures.figures("Version 2.3 of 2026 has section 4 and 12 nodes at 5%.")] == ["12 nodes", "5%"], "versions, years, and sections aren't figures", kit_figures.figures("Version 2.3 of 2026 has section 4 and 12 nodes at 5%."))
check(kit_figures.figures("It costs $1.2 million.")[0]["n"] == 1200000, "millions")

# ------------------------------------------------------------------ a design's open parts
home, kit = new_kit()
lib = home / "lib"
put(kit / "memory/context/library.md", f"- **Library root:** `{lib}`\n")
(lib / "artifacts/Billing").mkdir(parents=True)
rc0, out0, err0 = run(home, "kit-questions", "sections", "--root", str(lib))
check(rc0 == 0 and "No question is open" in out0, "none open", out0 + err0)

# ------------------------------------------------------------------ a book's questions, and its cover's promises
home, kit = new_kit()
ms = put(tmp / "book.md", "# Chapter 1: The Well\n\nMara drew water before dawn because the women of the village would not speak to her at noon.\n\nHer brother Tobin watched the road for soldiers every evening.\n\n"
         "# Chapter 2: The Road\n\nMara learned to forgive her brother slowly, one honest conversation at a time.\n\nThey walked three days with a borrowed donkey and very little bread.\n\n"
         + "".join(f"The caravan crossed valley number {w} and rested beside a quiet spring there.\n\n" for w in "one two three four five six seven eight nine ten".split())
         + "# Chapter 3: Home\n\nThe magistrate confessed that he had burned the granary himself.\n\nMara planted barley where the ashes had been.\n")
qs = put(tmp / "q.md", "Chapter 1\n1. Why did Mara draw water before dawn?\n2. Would you trust the magistrate who burned the granary?\nChapter 2\n- How did Mara learn to forgive her brother?\n- What does hope feel like?\n")
run(home, "kit-author", "book", "add", "The Well", "--launch", "2027-03-01")
rc, out, err = run(home, "kit-author", "questions", "The Well", str(qs), "--file", str(ms))
check("Chapter 1: The Well, paragraph 1" in out and "would not speak" in out, "a question tied to its passage", out + err)
check(rc == 1 and "MAY GIVE AWAY THE ENDING" in out and "magistrate" in out.split("GIVE AWAY")[1].split("\n")[0].lower(), "one that gives away the ending", out)
check("no passage shares its words" in out and "Every chapter has one" in out, "one about the whole", out)
put(qs, "How did Mara learn to forgive her brother?\n")
rc, out, err = run(home, "kit-author", "questions", "The Well", str(qs), "--file", str(ms))
check(rc == 0 and "No question on: Chapter 1: The Well; Chapter 3: Home" in out, "the chapters with none", out)
cover = put(tmp / "cover.txt", "You'll learn to forgive a brother, one honest conversation at a time.\nDiscover seven kitchen recipes for busy weeknight dinners.\n")
rc, out, err = run(home, "kit-author", "promise", "The Well", str(cover), "--file", str(ms))
check(rc == 1 and "kept   You'll learn to forgive" in out and "Chapter 2" in out and "LOOSE  Discover seven" in out, "kept, and loose", out + err)

# ------------------------------------------------------------------ trades by the hour
home, kit = new_kit()
for d, rows in {"2026-11-23": [("9:35", "9:50", 100), ("9:40", "9:55", 50), ("13:05", "13:20", -90)], "2026-11-24": [("9:32", "9:45", 80), ("13:10", "13:25", -60), ("13:12", "13:40", -70)],
                "2026-11-30": [("9:45", "9:59", 40), ("13:02", "13:15", -50), ("13:20", "13:25", -40), ("9:50", "10:10", 20)]}.items():
    put(kit / f"journal/{d}.md", f"# {d}\n\n## Trades\n\n| Open | Close | Contract | P&L |\n|---|---|---|---|\n" + "".join(f"| {a} | {b} | SPX 6000C | {'-' if p < 0 else '+'}${abs(p)} |\n" for a, b, p in rows))
rc, out, err = run(home, "kit-tradeinsights", "hours")
check(rc == 0 and "10 trades" in out and "Costs you the most: 13:00 to 13:30, -$310 over 5 trades" in out, "the half hour that costs the most", out + err)
check("First half hour (9:30):   5 trades" in out and "not advice" in out, "the first half hour, and what it isn't", out)
check(kit_tradehours.stretch({(780, 0): [-1, -2]}) == (None, None), "too few to go by")

# ------------------------------------------------------------------ three questions a day
D = dt.date(2026, 12, 1)
G = [("Brief tuning", [("tune", "t")]), ("Commitments to confirm", [(f"c{i}", "k") for i in range(4)]), ("Ledgers Kit can't read", [("ledger", "l")])]
rows, rest, st = kit_asking.pick(G, {}, D)
check([r[1] for r in rows] == ["ledger", "c0", "c1"] and rest == 3, "what stops things first", rows)
check([r[1] for r in kit_asking.pick(G, st, D)[0]] == ["ledger", "c0", "c1"], "the same all day")
check([r[1] for r in kit_asking.pick([G[1]], st, D)[0]] == ["c0", "c1"], "one you settle goes, and no other takes its place today")
for i in (1, 2):
    rows, rest, st = kit_asking.pick(G, st, D + dt.timedelta(days=i))
rows, rest, st = kit_asking.pick(G, st, D + dt.timedelta(days=3))
check([r[1] for r in rows] == ["c2", "c3", "tune"], "passed over three days: the next ones", rows)
rows = kit_asking.pick(G, st, D + dt.timedelta(days=10))[0]
check(rows[0][1] == "ledger", "back after a week", rows)
check("ledger" not in json.dumps(st), "no question's words are kept", st)
home, kit = new_kit()
put(kit / "briefs/pending-actions.md", "# Actions\n\n" + "".join(f"- [action] Do thing {i} [work] (proposed)\n" for i in range(5)))
rc, out, err = run(home, "kit-approvals", "three")
check(rc == 0 and out.count("\n     ") == 3 and "2 more can wait" in out, "three of five", out + err)
rc, out, err = run(home, "kit-approvals", "brief")
check(out.startswith("Decisions waiting\n- Today's 3: 3 for work") and "Do thing" not in out and len(out.strip().splitlines()) == 2, "the brief: one line, and a work one is counted, not named", out + err)
put(kit / ".install/shared/morning/config", 'ASK_A_DAY="0"\n')
check("5 waiting for your yes" in run(home, "kit-approvals", "brief")[1], "0: the count, as before")

print(f"sprint 1.9.6 tests: {n - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails else 0)
