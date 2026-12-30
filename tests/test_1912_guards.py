#!/usr/bin/env python3
"""Kit's checks on itself (1.9.12): a made-up name followed through a throwaway Kit, and what following it found (a deleted document's
words, a person's prep pages, a removed date's gifts); who reads a closed folder; the read-only door; and every summary made again from
its rows. Invented data in throwaway Kits; no network.

Run: python3 tests/test_1912_guards.py            KIT_TEST_READERS=all hears every form of every command, not a sample"""
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_door  # noqa: E402
import kit_follow  # noqa: E402
import kit_listen  # noqa: E402
import kit_permreading  # noqa: E402
import kit_readers  # noqa: E402

fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


# ---- a made-up name, followed (161)
tab = kit_follow.table(REPO)
ok(not tab["bad"] and tab["places"] and all(set(r) <= {"what", "after", "why", "closed"} and r["what"] and r["why"] and r["after"] in kit_follow.KEEPS for r in tab["places"].values()),
   "each place a name may reach has what it is, when it's gone, and why", tab["bad"])
got = kit_follow.walk(tab, REPO)
ok(not got["failed"], "every step of the walk works", got["failed"])
ok(not got["bad"], "a made-up name reaches only the places on the list, and is gone from each when it should be", got["bad"])
reached = {r["place"] for r in got["places"]}
ok({"dates.json", ".install/undo/*", ".git", "~/kit-backups/*", "dashboard.html", ".install/library/index.db", "lent.json"} <= reached, "the walk gets as far as the undo, the history, the backup, and the pages", sorted(reached))
less = dict(tab, places={k: v for k, v in tab["places"].items() if k != "touch.json"}, put=["kit-touch add {NAME} --every 30d", "write {KIT}/feedback/x.md 'About {CLOSED}'", "write {KIT}/life.html '{CLOSED}'"], use=[], take=[])
got = kit_follow.walk(less, REPO)
bad = "\n".join(got["bad"])
ok("touch.json has the name" in bad and "life.html has a name that was only ever put in a closed folder" in bad and "life.html still" not in bad, "a place nobody declared fails, and so does a closed folder's name outside it", bad)

with kit_listen.Kit(REPO) as k:
    # a deleted document's words stayed in the search index's own tables, for anyone with the file
    (k.lib / "artifacts").mkdir(parents=True, exist_ok=True)
    doc = k.lib / "artifacts/zebrafish.md"
    doc.write_text("# Notes\n\nThe quokkaword meets the wombatword.\n", encoding="utf-8")
    k.run(["kit-library", "add", "Notes", str(k.lib / "artifacts")])
    a = k.run(["kit-library", "index"])
    db = k.kit / ".install/library/index.db"
    was = any(b"quokkaword" in p.read_bytes() for p in db.parent.glob("index.db*"))
    doc.unlink()
    b = k.run(["kit-library", "index"])
    ok(was and not any(b"quokkaword" in p.read_bytes() for p in db.parent.glob("index.db*")), "a deleted document's words leave the search index with it", (a[:3], b[:3], was))
    con = sqlite3.connect(str(db))
    ok(con.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "and the index is sound")
    con.close()

    # what was written from the notes about a person goes with the notes
    k.run(["kit-feedback", "add-person", "Quim Marsh"])
    k.run(["kit-feedback", "add", "Quim Marsh", "--saw", "Ran the review well", "--kind", "strength"])
    k.run(["kit-feedback", "add", "Quim Marsh", "Ran the review well"])
    fb = k.kit / "feedback"
    fb.mkdir(exist_ok=True)
    for n in ("prep-quim-marsh-2026-12-01.md", "review-quim-marsh-2026-06-02-to-2026-12-01.md", "360-quim-marsh-2026-12-01.md", "prep-quim-marshall-2026-12-01.md"):
        (fb / n).write_text("x\n", encoding="utf-8")
    if os.name != "nt":                                   # it asks at the keyboard
        r = k.run(["kit-feedback", "remove-person", "Quim Marsh", "--forget"], "no\n", keyboard=True)
        ok(len(list(fb.glob("*quim-marsh-*"))) == 3, "a no deletes nothing", r[:3])
        r = k.run(["kit-feedback", "remove-person", "Quim Marsh", "--forget"], "yes\n", keyboard=True)
        ok(not list(fb.glob("*quim-marsh-*")) and (fb / "prep-quim-marshall-2026-12-01.md").exists(), "--forget deletes the pages made from the notes, and nobody else's", (r[:3], sorted(p.name for p in fb.iterdir())))

    # a removed date's gifts
    k.run(["kit-dates", "add", "Quim Marsh", "1980-12-20"])
    k.run(["kit-dates", "gift", "Quim Marsh", "a kite"])
    r = k.run(["kit-dates", "remove", "Quim Marsh"])
    ok(r[0] == 0 and "--gifts" in r[1] and "kite" in (k.kit / "dates.json").read_text(encoding="utf-8"), "removing a date says its gift ideas are kept, and how to take them out", r[:3])
    r = k.run(["kit-dates", "remove", "Quim Marsh", "--gifts"])
    ok(r[0] == 0 and "Quim" not in (k.kit / "dates.json").read_text(encoding="utf-8"), "and --gifts takes them out after the date is gone", r[:3])

    # ---- who reads a closed folder (168)
    for f in ("care", "feedback", "work"):
        (k.home / "Docs" / f).mkdir(parents=True, exist_ok=True)
    (k.kit / "care").mkdir(exist_ok=True)
    (k.kit / "care/notes.md").write_text("The budget pays for 45 servers this year.\n", encoding="utf-8")
    (k.home / "plan.md").write_text("The budget pays for 45 servers this year.\n", encoding="utf-8")
    r = k.run(["kit-facts", "source", str(k.home / "plan.md"), "--all"])
    heard = kit_readers.closed_of(k, r[3][0])
    ok("care" not in heard and "Traced: 0" in r[1], "kit-facts source with a folder above Kit's doesn't read a closed one", (r[1], heard))
    r = k.run(["kit-facts", "source", str(k.home / "plan.md"), "--in", str(k.kit / "care"), "--all"])
    ok("Traced: 1" in r[1], "and does when you name it", r[:3])
    with zipfile.ZipFile(str(k.home / "costs.docx"), "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>The budget pays for 45 servers this year.</w:t></w:r></w:p></w:body></w:document>')
    r = k.run(["kit-facts", "source", str(k.home / "plan.md"), "--all"])
    ok("Traced: 1" in r[1] and "costs.docx" in r[1], "a Word file beside the document is read, where it used to end in an error", r[:3])

may, bad = kit_readers.table(REPO)
ok(may and not bad, "the list of who may read a closed folder can be used", bad)
ways = kit_readers.forms(REPO, os.environ.get("KIT_TEST_READERS") == "all")
if os.environ.get("KIT_TEST_READERS") != "all":
    ways = [w for w in ways if w[0] in may or len(w) == 1]        # everything on the list, every way, and every other command alone
got = kit_readers.listen(REPO, ways, 6)
j = kit_readers.judge(got["read"], may)
ok(len(got["heard"]) > 60 and not got["failed"], f"{len(ways)} ways of asking were heard", (got["failed"], got["unheard"][:20]))
ok(not j["undeclared"], "no command read a closed folder without a reason on the list", j["undeclared"])
ok(kit_readers.judge({"kit-x": {"care": ["kit-x", "care/a.md", True]}}, may)["undeclared"] and kit_readers.judge({"kit-a11y": {"care": ["x", "care/a.md", True]}}, may)["undeclared"]
   and not kit_readers.judge({"kit-a11y": {"care": ["x", "care", False]}}, may)["undeclared"], "one with no row fails, and so does one that may only see names and opened a file")

# ---- the read-only door (155)
def held(k):
    """Every file and folder of a throwaway home, with what's in it."""
    return {p.relative_to(k.home).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else "-" for p in k.home.rglob("*")}


LOGS = re.compile(r"Claude/Agents/kit/audit(/connectors-\d{4}-\d\d\.jsonl)?$")      # connector-guard's audit log is written behind the door too


def door(rows):
    with kit_listen.Kit(REPO) as k:
        kit_readers.fill(k, REPO)
        k.run(["kit-library", "index"])
        was, said, some = held(k), [], []
        for n, w in enumerate(rows, 1):
            r = k.run(w, timeout=60, cwd=k.home / "desk", KIT_READ_ONLY="1")
            some.append(" ".join(w))
            if "nothing was changed" in r[2]:
                said.append(" ".join(w))
            if n % 10 == 0 or n == len(rows):
                now, skip = held(k), LOGS.match if any(x.startswith("connector-guard ") for x in some) else lambda p: False
                diff = sorted(x for x in set(now) | set(was) if now.get(x) != was.get(x) and not skip(x))
                if diff:
                    said.append("CHANGED " + ", ".join(diff[:5]) + " by one of: " + "; ".join(some))
                was, some = now, []
        return said


reads = [kit_permreading.sample(name, pattern).split(" ") for name, pattern, _r in kit_permreading.known(REPO)[0]]
rows = kit_readers.forms(REPO, True) if os.environ.get("KIT_TEST_READERS") == "all" else reads
said = [s for part in kit_listen.many([lambda i=i: door(rows[i::6]) for i in range(6)], 6) for s in part]
ok(len(rows) > 60 and not [s for s in said if s.startswith("CHANGED")], f"behind the door, {len(rows)} ways of asking changed no file", said[:3])
ok(not [s for s in said if s in {" ".join(w) for w in reads}], "and no form that only reads is stopped by it", said[:5])

with kit_listen.Kit(REPO) as k:
    kit_readers.fill(k, REPO)
    k.run(["kit-library", "index"])
    was = held(k)
    for words in (["todo", "Call the plumber"], ["kit-dates", "add", "Quim Marsh", "1980-12-20"], ["kit-lent", "out", "Rake", "--to", "Sam"], ["kit-errands", "place", "add", "the shop", "--hours", "Mon-Fri 9:00-17:00"], ["kit-touch", "add", "Quim", "--every", "30d"], ["kit-backup"],
                  ["kit-undo", "last", "--yes"], ["kit-library", "index"], ["kit-settings", "delivery", "outlook-drafts"], ["kit-feedback", "add-person", "Quim"], ["dashboard.py"]):
        r = k.run(words, KIT_READ_ONLY="1")
        now = held(k)
        ok(now == was and "nothing was changed" in r[2] and "Traceback" not in r[2], f"{words[0]} changes nothing, and says so", (r[:3], [x for x in set(now) | set(was) if now.get(x) != was.get(x)][:5]))
        was = now
    r = k.run(["todo", "Call the plumber"], KIT_READ_ONLY="0")
    ok(r[0] == 0 and held(k) != was, "with the switch off, a command works as it always did", r[:3])

    def try_(code, **more):
        env = dict(k.env(), KIT_READ_ONLY="1", **more)
        for x in ("KIT_LISTEN_TO", "PYTHONPATH"):
            env.pop(x)
        r = subprocess.run([sys.executable, "-c", f"import sys, os, pathlib, subprocess, sqlite3, tempfile, urllib.request\nsys.path.insert(0, {str(k.install / 'shared')!r})\nimport kit_door\nkit_door.shut()\n"
                            f"K = pathlib.Path({str(k.kit)!r})\n{code}\nprint('did it')"], capture_output=True, text=True, env=env, timeout=60, cwd=str(k.home))
        return r.stdout + r.stderr
    for code, what in (("open(K / 'x.txt', 'w')", "a file opened to write"), ("os.open(str(K / 'x.txt'), os.O_CREAT | os.O_WRONLY)", "one opened by its flags"), ("os.remove(str(K / 'dates.json'))", "a file deleted"),
                       ("os.rename(str(K / 'dates.json'), str(K / 'd2.json'))", "one renamed"), ("sqlite3.connect(str(K / '.install/library/index.db'))", "a database opened to change it"),
                       ("subprocess.run(['osascript', '-e', '1'])", "another program started"), ("subprocess.run('echo hi', shell=True)", "a shell started"), ("os.system('echo hi')", "a line for the system"),
                       ("subprocess.run([sys.executable, '-c', 'print(1)'])", "Python with a line of its own"), ("subprocess.run([sys.executable, str(K / '.install/shared/bin/todo')], env={})", "one of Kit's with the switch taken away"),
                       ("subprocess.run(['git', 'commit', '-m', 'x'])", "git, to change something"), ("urllib.request.urlopen('http://127.0.0.1:9/', data=b'x')", "something sent"), ("os.kill(os.getppid(), 15)", "a program stopped"),
                       (f"os.symlink(str(K), {str(k.tmp / 'way')!r}); open({str(k.tmp / 'way/x.txt')!r}, 'w')", "a file reached through a link in the scratch folder")):
        out = try_(code)
        ok("did it" not in out and "nothing was changed" in out, f"refused: {what}", out[-400:])
    out = try_("tempfile.TemporaryFile().write(b'x'); subprocess.run(['git', '--version']) if 0 else None; os.kill(os.getppid(), 0); (K / 'briefs').mkdir(exist_ok=True); print(sqlite3.connect(':memory:'))")
    ok("did it" in out, "the scratch folder, a look at a program, and a folder that's there are let through", out[-400:])

    mine = k.home / ".claude/settings.json"
    mine.parent.mkdir()
    mine.write_text(json.dumps({"permissions": {"allow": ["Bash(rm *)", "Bash(kit-dates *)", "Edit(~/x/**)", "Read(~/x/**)", "mcp__made__up"]}}), encoding="utf-8")
    raw = mine.read_text(encoding="utf-8")
    r = k.run(["kit-permissions", "door", "--json"])
    got = json.loads(r[1])
    p = got["permissions"]
    ok(got["env"] == {"KIT_READ_ONLY": "1"} and p["defaultMode"] == "dontAsk" and {"Edit", "Write", "NotebookEdit", "Bash(rm *)", "mcp__made__up"} <= set(p["deny"]) and "Bash(kit-dates *)" not in p["deny"] and "Read(~/x/**)" not in p["deny"],
       "the settings deny what changes things, your own allow rules for them too, and leave Kit's commands to the switch", p["deny"])
    ok(any(d.endswith("/care/**)") for d in p["deny"]) and any(".ssh" in d for d in p["deny"]) and "Bash(kit-privacy places)" in p["allow"], "closed folders and credentials are closed, and the reading forms allowed", p["allow"][:6])
    r = k.run(["kit-permissions", "door", "--out", str(k.home / "door.json")])
    ok(r[0] == 0 and json.loads((k.home / "door.json").read_text(encoding="utf-8")) == got and "claude --settings" in r[1] and k.run(["kit-permissions", "door", "--out", str(k.home / "door.json")])[0] == 0, "--out writes them to a file you name, and again", r[:3])
    r = [k.run(["kit-permissions", "door", "--out", str(at)]) for at in (mine, k.home / "plan.txt")]
    (k.home / "other.json").write_text("{}", encoding="utf-8")
    r.append(k.run(["kit-permissions", "door", "--out", str(k.home / "other.json")]))
    ok(all(x[0] == 1 for x in r) and mine.read_text(encoding="utf-8") == raw and (k.home / "other.json").read_text(encoding="utf-8") == "{}", "never into .claude, nor over a file that isn't one", [x[:3] for x in r])
ok(kit_door.LOOKS and not kit_door.on(), "the door is open unless it's asked for")

# ---- every summary made again from the rows it sums (154)
def put(k, *lines):
    for words in lines:
        r = k.run(words)
        if "Traceback" in r[2] or r[0] == 2:
            ok(False, "a made-up record went in: " + " ".join(words[:3]), r[:3])


def said(k, *words):
    return k.run(list(words))[1]


def dollars(text):
    """Every amount in TEXT, in cents, so nothing is lost in adding them."""
    return [(-1 if a else 1) * (int(b.replace(",", "")) * 100 + int(c or 0)) for a, b, c in re.findall(r"(-?)\$(-?[\d,]+)(?:\.(\d\d))?", text)]


with kit_listen.Kit(REPO) as k:
    (k.home / "sales.csv").write_text("Period,Title,ISBN,Format,Market,Net Qty,Publisher Compensation,Currency\n2026-11,The Lamp,979,Paperback,US,5,22.50,USD\n2026-11,The Lamp,979,Hardcover,US,2,4.10,USD\n"
                                      "2026-10,The Road,978,Ebook,US,7,9.99,USD\n2026-10,The Road,978,Ebook,UK,3,5.05,GBP\n", encoding="utf-8")
    logs = k.kit / ".install/logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "cost.jsonl").write_text("".join(json.dumps({"date": d, "mode": m, "rc": 0, "cost_usd": c, "model": w}) + "\n" for d, m, c, w in (
        ("2026-12-01T07:00:00", "morning", 1.25, "sonnet"), ("2026-12-01T16:00:00", "eod", 0.5, "opus"), ("2026-12-02T16:00:00", "eod", 0.31, "opus"), ("2026-11-02T16:00:00", "eod", 9.0, "opus"))), encoding="utf-8")
    (k.kit / "journal").mkdir(exist_ok=True)
    trades = {"2026-11-02": (("09:45", "10:15", "600C", 120.5), ("10:30", "11:40", "601P", -80.25), ("12:05", "13:20", "602C", -45.1)), "2026-11-03": (("09:35", "09:55", "600C", 33.33), ("10:00", "10:20", "601P", 0.0))}
    for d, rows in trades.items():
        (k.kit / f"journal/{d}.md").write_text(f"# Trade journal {d}\n\n## Your trades\n\n| Open | Close | Contract | Qty | P&L |\n|---|---|---|---|---|\n"
                                              + "".join(f"| {a} | {b} | SPY {c} | 1 | {'-' if p < 0 else '+'}${abs(p):.2f} |\n" for a, b, c, p in rows), encoding="utf-8")
    put(k, ["kit-lent", "owed", "add", "Refund", "--from", "Store", "--promised", "2026-11-20", "--amount", "86.55"], ["kit-lent", "owed", "add", "Claim", "--from", "Insurer", "--promised", "2026-12-20", "--amount", "13.50"],
        ["kit-expiry", "add", "Domain", "--date", "2026-12-20", "--cost", "22.5"], ["kit-expiry", "add", "Card", "--date", "2026-12-22", "--cost", "22.5"], ["kit-expiry", "add", "Pass", "--date", "2027-03-01", "--cost", "40.25"],
        ["kit-expiry", "benefits", "add", "Eye exam", "--last", "2026-12-31", "--worth", "300"], ["kit-expiry", "benefits", "add", "Credit", "--last", "2026-12-15", "--worth", "49.50"],
        ["kit-household", "own", "Lamp", "--room", "Den", "--value", "45.5"], ["kit-household", "own", "Desk", "--room", "Den", "--value", "200"], ["kit-household", "own", "Bed", "--room", "Loft", "--value", "300.5"],
        ["kit-household", "part", "Furnace", "Filter", "--have", "0"], ["kit-household", "part", "Sink", "Washer", "--have", "3"],
        ["kit-techdebt", "add", "Old server", "--system", "Billing", "--risk", "high", "--write"], ["kit-techdebt", "add", "No tests", "--system", "Web", "--risk", "medium", "--target", "2026-11-01", "--write"],
        ["kit-exceptions", "add", "--policy", "PW-1", "--system", "A", "--reason", "Old", "--expiry", "2026-12-10", "--write"], ["kit-pbc", "add", "--audit", "SOX", "--item", "Access list", "--controls", "AC-1", "--due", "2026-11-20", "--write"],
        ["kit-author", "book", "add", "The Lamp"], ["kit-author", "book", "add", "The Road"], ["kit-author", "royalties", "import", str(k.home / "sales.csv")],
        ["kit-dates", "add", "Quim", "1980-12-20"], ["kit-dates", "gift", "Quim", "a kite", "--price", "25.5"], ["kit-dates", "bought", "Quim", "1"], ["kit-dates", "gift", "Quim", "a ball", "--price", "10.25"],
        ["kit-homelab", "add", "Box"], ["kit-homelab", "add", "Pi"], ["kit-homelab", "draw", "Box", "--watts", "850", "--idle", "90"], ["kit-homelab", "draw", "Pi", "--watts", "15", "--idle", "4"],
        ["kit-vendors", "new", "tool", "--title", "A tool", "--vendors", "Acme, Bolt"], ["kit-vendors", "score", "tool", "Acme", "SEC-01", "4"], ["kit-vendors", "score", "tool", "Acme", "RES-01", "1"], ["kit-vendors", "score", "tool", "Bolt", "SEC-01", "2"],
        ["kit-vendors", "score", "tool", "Bolt", "RES-01", "5"], ["todo", "Call the bank"], ["todo", "kit", "File the notes"])

    out = said(k, "kit-lent", "owed").splitlines()
    ok(sum(sum(dollars(x)) for x in out[:-1]) == dollars(out[-1])[0] and out[-1].startswith(f"{len(out) - 1} amounts") and f"; {sum('NEVER CAME' in x for x in out)} past" in out[-1], "kit-lent owed: the total, the count, and the late ones are the rows'", out)
    out = said(k, "kit-expiry", "benefits").splitlines()
    ok(sum(sum(dollars(x)) for x in out[:-1]) == dollars(out[-1])[0] and out[-1].startswith("2 things"), "kit-expiry benefits: what's unused is the rows'", out)
    out, d = said(k, "kit-expiry", "year"), json.loads(said(k, "kit-expiry", "year", "--json"))
    months = [x for x in out.splitlines() if re.match(r"[A-Z][a-z]{2} 20\d\d ", x)]
    ok(d["total"] == sum(m["total"] for m in d["months"]) == sum(i["amount"] or 0 for m in d["months"] for i in m["items"]) and sum(sum(dollars(x)) for x in months) == dollars(out.split("The year: ")[1])[0]
       == sum(sum(dollars(x)) for x in out.splitlines() if x.startswith("    ")) and [m["month"] for m in d["months"] if m["heavy"]][0] == max(d["months"], key=lambda m: m["total"])["month"], "kit-expiry year: the months are their bills, the year its months, and the heavy one is the most", out)
    out = said(k, "kit-household", "inventory").splitlines()
    rooms, things = [x for x in out if x[:1] != " " and "In all" not in x], [x for x in out if x[:1] == " "]
    ok(sum(sum(dollars(x)) for x in rooms) == sum(sum(dollars(x)) for x in things) == dollars(out[-1])[0], "kit-household inventory: each room and the whole are the things'", out)
    home = said(k, "kit-household")
    ok(f"Inventory: {len(things)} things" in home and dollars(home) == dollars(out[-1]) and f"{len(said(k, 'kit-household', 'parts').splitlines())} parts, {said(k, 'kit-household', 'parts').count('none on the shelf')} not on the shelf" in home, "kit-household: its counts are its lists'", home)
    d = json.loads(said(k, "kit-cost", "report", "--month", "2026-12", "--json"))
    ok(d["runs"] == sum(m["runs"] for m in d["by_mode"].values()) == sum(m["runs"] for m in d["by_model"].values()) == 3 and all(abs(d["spend_usd"] - t) < 1e-9 for t in (sum(m["spend_usd"] for m in d["by_mode"].values()), sum(d["by_day"].values()), sum(m["spend_usd"] for m in d["by_model"].values()), 2.06)),
       "kit-cost report: the month is its runs, its days, and its models", d)
    out, d = said(k, "kit-techdebt", "month"), json.loads(said(k, "kit-techdebt", "--json"))["items"]
    ok(f"Open now: {len(d)} ({sum(i['risk'] == 'high' for i in d)} high, {sum(i['risk'] == 'medium' for i in d)} medium" in out and f"{sum(bool(i.get('target_iso')) and i['target_iso'] < k.day for i in d)} past" in out
       and max(d, key=lambda i: i["score"])["id"] in out.split("Most pressing:")[1], "kit-techdebt month: how many are open, by risk, and the most pressing are the list's", out)
    out = said(k, "kit-exceptions", "normal")
    ok("0 exceptions read (1 more only proposed or revoked, and left out)" in out, "kit-exceptions normal: what it leaves out is said, so its count and the list's agree", out)
    out = said(k, "kit-pbc")
    ok(f"{sum('PBC-' in x for x in out.splitlines())} request(s)" in out, "kit-pbc: the count is the rows'", out)
    out = said(k, "kit-author", "royalties").splitlines()
    parts = {x.split(":")[0]: x for x in out[1:]}
    ok(all(sum(dollars(parts[p])) == dollars(out[0])[0] and sum(int(n) for n in re.findall(r"\((\d+)\)", parts[p])) == int(re.search(r"on (\d+) units", out[0]).group(1)) for p in ("By month", "By book", "By format")),
       "kit-author royalties: by month, book, and format all come to the total", out)
    out = said(k, "kit-dates", "gifts")
    ok("Spent in 2026: $25.50 on 1 gift" in out and "Ideas saved: 1" in out, "kit-dates gifts: what was spent is what was bought, and an idea isn't", out)
    out = said(k, "kit-homelab", "draw")
    ok("Together at full load: 865 W" in out and sum(int(n) for n in re.findall(r": (\d+) W at full", out)) == 865, "kit-homelab draw: together is each machine's", out)
    d = json.loads(said(k, "kit-tradeinsights", "--month", "2026-11", "--json"))
    pnl = [p for rows in trades.values() for *_x, p in rows]
    ok(d["overall"]["trades"] == len(pnl) and abs(d["overall"]["pnl"] - sum(pnl)) < .005 and d["overall"]["wins"] == sum(p > 0 for p in pnl), "kit-tradeinsights: the whole is the journals' trades", d["overall"])
    ok(all(sum(g["trades"] for g in d[by].values()) == len(pnl) and abs(sum(g["pnl"] for g in d[by].values()) - sum(pnl)) < .02 for by in ("by_time", "by_weekday", "by_side", "by_hold")), "and each way of sorting them has them all, once")
    out = said(k, "kit-vendors", "show", "tool")
    row = lambda name: [float(x) for x in re.findall(r"\d+\.\d", next(x for x in out.splitlines() if x.startswith(name)))]  # noqa: E731
    sec, res, tot = row("Security"), row("Resilience"), row("Weighted total")
    ok(all(abs(t - (s * 25 + r * 20) / 45) < .06 for s, r, t in zip(sec, res, tot)) and re.search(r"Rank\s+2\s+1", out), "kit-vendors show: the weighted total is its sections', and the rank its order", out)
    d = json.loads(said(k, "kit-privacy", "amounts", "--json"))
    out = said(k, "kit-privacy", "amounts")
    sure = [r for r in d["rows"] if r["sure"]]
    ok(f"money/: {sum(r['count'] for r in sure)}, by file" in out and all(f"({sum(r['count'] for r in part)})\n" in out for part in ([r for r in sure if r["open"]], [r for r in sure if not r["open"]], [r for r in d["rows"] if not r["sure"]]) if part),
       "kit-privacy amounts: each heading's count is its rows', the maybes apart", out)
    out = said(k, "todo")
    ok(all(int(n) == len(re.findall(r"(?m)^ +\d+\. ", body)) for n, body in re.findall(r"(?m)^\S[^\n]*\((\d+)\)\n((?:  [^\n]*\n)*)", out)) and "(1)" in out, "todo: each heading's count is its items'", out)

print()
print("all passed" if not fails else f"{len(fails)} failed: " + "; ".join(fails))
sys.exit(1 if fails else 0)
