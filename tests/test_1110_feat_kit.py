#!/usr/bin/env python3
"""1.10, five things for the whole of Kit: one log, one search with the closed desks left out, a correction or a rule that becomes a preference
only on a yes, and the page for the day this computer is gone. Invented data in throwaway Kits; no network, no model.

Run: python3 tests/test_1110_feat_kit.py"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-feat-")).resolve()
for x in [x for x in os.environ if x.startswith("KIT_") or x == "XPC_SERVICE_NAME"]:
    del os.environ[x]
os.environ.update(HOME=str(TMP), USERPROFILE=str(TMP), KIT_DIR=str(TMP / "main/kit"), KIT_TODAY="2026-12-28", KIT_NOW="2026-12-28T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True
DAY = "2026-12-28"
CANARY = "marigold"                                        # in every place that must never be shown


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return p


def kit(name, config=""):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\n' + config)
    put(k / "memory/context/library.md", f"- **Library root:** `{(TMP / name / 'lib').as_posix()}`\n")
    (TMP / name / "lib/artifacts").mkdir(parents=True)
    (k / ".install/state").mkdir(parents=True)
    shutil.copytree(REPO / "shared/data", k / ".install/shared/data")
    return k


def run(k, name, *a, cwd=None, **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, env=dict(os.environ, KIT_DIR=str(k), **more), timeout=120, stdin=subprocess.DEVNULL, encoding="utf-8",
                       cwd=str(cwd or TMP))
    return r.returncode, r.stdout, r.stderr


def tree(k):
    """Every file but the ones any command writes: its own errors, and what kit-undo keeps."""
    return {p.relative_to(k).as_posix(): p.read_bytes() for p in k.rglob("*") if p.is_file() and not p.relative_to(k).as_posix().startswith((".install/undo/", ".install/logs/"))}


# ---------------------------------------------------------------- 157: one log
K = kit("log")
rc, out, err = run(K, "kit-logs", "one")
ok(rc == 0 and "Nothing in Kit's records for 28-Dec-2026" in out, "one log: an empty day says so", out + err)
L = K / ".install/logs"
put(L / f"{DAY}.log", "".join(f"== Mon Dec 28 {t} EST 2026 {w}\n" for t, w in (("07:00:00", "start morning"), ("07:05:00", "end morning rc=0"), ("08:00:00", "start worklist"), ("08:02:00", "end worklist rc=1"), ("08:30:00", "start open"))))
put(L / "cost.jsonl", json.dumps({"date": f"{DAY}T07:04:00", "mode": "morning", "rc": 0, "cost_usd": 0.5, "model": "a-model"}) + "\n")
put(K / ".install/textback/sent-texts.jsonl", json.dumps({"t": f"{DAY}T07:06:00", "source": "morning", "text": f"call {CANARY}"}) + "\n" + json.dumps({"t": f"{DAY}T07:07:00", "source": f"{CANARY} 555!", "text": CANARY}) + "\n")
put(K / "audit/connectors-2026-12.jsonl", "".join(json.dumps(r) + "\n" for r in [
    {"time": f"{DAY}T09:01:00", "event": "pre", "agent": "gateway", "tool": "mcp__desk__search", "decision": "allow", "input": CANARY},
    {"time": f"{DAY}T09:02:00", "event": "pre", "agent": "gateway", "tool": "mcp__desk__delete", "decision": "deny", "reason": CANARY}]))
put(K / "audit/models-2026-12.jsonl", json.dumps({"ts": f"{DAY}T09:03:00", "action": "send", "model": "other-model", "outcome": "billing", "project": CANARY}) + "\n")
put(L / "lane-2026-12.jsonl", json.dumps({"at": f"{DAY}T09:04:00", "job": "summarize", "model": "small-model", "outcome": "ok", "files": [CANARY]}) + "\n" + json.dumps({"at": f"{DAY}T09:05:00", "job": "summarize", "model": "small-model", "outcome": "failed", "why": CANARY}) + "\n")
put(L / "quiet.jsonl", json.dumps({"at": f"{DAY}T09:06:00", "by": "kit-dates", "where": "kit_x.py:12", "kind": "ValueError", "message": CANARY}) + "\n")
put(K / ".install/undo/20261228-0907-a/entry.json", {"id": "20261228-0907-a", "at": f"{DAY}T09:07:00", "what": f"kit-errands {CANARY}", "scheduled": False,
                                                    "files": [{"path": f"care/{CANARY}.md", "before": None, "after": "x", "copy": None}, {"path": "QUEUE.md", "before": None, "after": "x", "copy": None}]})
was = tree(K)
rc, out, err = run(K, "kit-logs", "one")
ok(rc == 0, "one log: read whole", out + err)
for want in ("the morning run: done in 5 minutes", "! the worklist run: FAILED (exit 1)", "has no end in the log", "a model run on a-model, about $0.50", "the morning run's text (its words are not shown here)", "gateway: desk, 1 request",
             "refused by the guard", "a document to other-model: NOT done (billing)", "a summarize job to small-model: FAILED", "kit-dates: went on from ValueError", "kit-errands: changed QUEUE.md, 1 file in care/"):
    ok(want in out, f"one log says: {want}", out)
ok(CANARY not in out + err, "one log never shows a text's, a record's, a request's, or a document's words, or a file's name", out)
at = [x[2:7] for x in out.splitlines() if re.match(r"  \d\d:\d\d", x)]
ok(at == sorted(at) and len(at) > 8, "one log is in the order it happened", at)
rc, out, err = run(K, "kit-logs", "one", "--json", "--only", "failed")
got = json.loads(out)
ok({r["kind"] for r in got["rows"]} == {"ran", "asked", "sent", "error"} and all(r["failed"] for r in got["rows"]) and len(got["rows"]) == 5 and CANARY not in out, "one log: only what failed", out)
ok(tree(K) == was, "one log writes nothing")
with open(L / "cost.jsonl", "a", encoding="utf-8") as f:
    f.write('{"date": "2026-12-28T0')
rc, out, err = run(K, "kit-logs", "one")
ok(rc == 1 and "NOT READ: 1 line of .install/logs/cost.jsonl can't be read" in out, "one log: a damaged line is said, and exits 1", out + err)
ok(run(K, "kit-logs", "one", "--only", "texts")[0] == 2 or run(K, "kit-logs", "one", "--only", "texts")[0] == 1, "one log: a kind it doesn't know is refused")

# ---------------------------------------------------------------- 158: one search over every open desk
K = kit("find")
put(K / "QUEUE.md", "# Queue\n\n- [ ] Order the lantern oil\n- [ ] Something else\n")
put(K / "lent.json", {"things": [{"who": "Pat", "what": "the lantern"}, {"who": "Sam", "what": "a ladder"}]})
put(K / "memory/projects/harbor.md", "# Harbor\n\nThe lantern room is being rebuilt.\n")
for d in ("care", "money", "memory/personal", "letters", "journal", "church"):
    put(K / d / "note.md", f"The lantern and the {CANARY}.\n")
put(K / "mystery/x.md", f"lantern {CANARY}\n")
put(K / ".install/privacy.json", {"folders": {"garden": {"audience": "private", "what": "x"}, "songs": {"audience": "personal", "what": "y"}}})
put(K / "garden/a.md", f"lantern {CANARY}\n")
put(K / "songs/a.md", "A song about a lantern.\n")
put(K / "briefs/drafts/open.md", "The lantern draft.\n")
put(K / "briefs/drafts/closed.md", f"lantern {CANARY}\n")
put(K / "briefs/drafts/unsaid.md", f"lantern {CANARY}\n")
put(K / ".install/state/drafts-written.json", {"by:closed.md": "kit-threads", "by:open.md": "kit-touch"})
put(K / "briefs/2026-12-27.md", f"lantern {CANARY}\n")
link = True
try:
    os.symlink(K / "care/note.md", K / "songs/link.md")
except OSError:
    link = False
was = tree(K)
rc, out, err = run(K, "kit-library", "everywhere", "lantern")
ok(rc == 0 and all(w in out for w in ("QUEUE.md:3", "lent.json", "memory/projects/harbor.md:3", "songs/a.md", "briefs/drafts/open.md")), "everywhere: the open desks, a ledger, and a draft are found", out + err)
ok("ladder" not in out and "Something else" not in out, "everywhere shows the record that fits, not its neighbors", out)
ok(CANARY not in out + err, "everywhere: nothing from a closed, private, or undeclared folder, a closed desk's draft, or a link into one", out)
ok("Left out, and not looked in" in out and "2 drafts that came from a closed desk, or that Kit has no note of" in out, "everywhere says some were left out", out)
left = next(x for x in out.splitlines() if x.startswith("Left out"))
ok(not any(w in left for w in ("care", "money", "garden", "church", "mystery")), "everywhere doesn't name them", left)
rc, o2, err = run(K, "kit-library", "everywhere", CANARY)
ok(left in o2 and "Nothing found" in o2, "everywhere says the same whether or not a closed desk would have matched", o2)
ok("untrusted" in out, "everywhere marks what it found as text, not instructions", out)
ok("there's no catalog yet" in out, "everywhere says when the documents weren't searched", out)
ok(tree(K) == was, "everywhere writes nothing")
for why, env in (("a run nobody watches", {"KIT_RUN_ID": "x"}), ("a scheduled run", {"KIT_SCHEDULED": "1"}), ("a job a run started", {"KIT_UNATTENDED": "1"}), ("a texted question", {"KIT_LIBRARY_SAFE": "1"})):
    rc, out, err = run(K, "kit-library", "everywhere", "lantern", **env)
    ok(rc != 0 and "lantern room" not in out and "Nothing was searched" in out + err, f"everywhere is refused in {why}", out + err)
W = TMP / "work/deep/er"
W.mkdir(parents=True)
put(TMP / "work/.claude/settings.local.json", {"permissions": {"deny": ["Read(~/Claude/Agents/kit/briefs/**)"]}})
rc, out, err = run(K, "kit-library", "everywhere", "lantern", cwd=W)
ok(rc != 0 and "protected for work" in out + err and "lantern room" not in out, "everywhere is refused in a folder protected for work", out + err)
import protect_folder  # noqa: E402
import kit_watched  # noqa: E402
ok(kit_watched.RULE in protect_folder.RULES if hasattr(protect_folder, "RULES") else kit_watched.RULE in (REPO / "shared/protect_folder.py").read_text(encoding="utf-8"), "the rule that marks a work folder is still protect_folder's")
put(TMP / "work/.claude/settings.local.json", "{broken")
rc, out, err = run(K, "kit-library", "everywhere", "lantern", cwd=W)
ok(rc != 0 and "lantern room" not in out, "everywhere is refused when that can't be told", out + err)
put(K / "touch.json", "{broken")
rc, out, err = run(K, "kit-library", "everywhere", "lantern")
ok("touch.json isn't valid JSON" in out and (K / "touch.json").read_text(encoding="utf-8") == "{broken", "everywhere: a damaged record is said and left as it is", out + err)
# its documents: one open, one confidential, one in a closed folder
DOCS = TMP / "find/docs"
put(DOCS / "Lighthouse plan.md", "# Lighthouse plan\n\nThe lantern turns at dusk.\n")
put(DOCS / "secret/Terms.md", f"# Terms\n\nThe lantern {CANARY}.\n")
put(K / "library/collections.json", {"collections": [{"name": "plans", "label": "Plans", "folders": [str(DOCS)], "exclude": ["secret/**"]}, {"name": "shut", "label": "Shut", "folders": [str(DOCS / "secret")], "classification": "confidential"}], "output": {}})
rc, out, err = run(K, "kit-library", "index")
rc, out, err = run(K, "kit-library", "everywhere", "lantern")
ok("Lighthouse plan" in out and "Documents (" in out, "everywhere finds a cataloged document", out + err)
ok(CANARY not in out, "everywhere leaves a confidential document out", out)

# ---------------------------------------------------------------- 160: a correction becomes a preference
K = kit("habit")
for d, words in (("time", "Meetings, calendar holds, and agendas."), ("people", "Introductions and thank-you notes."), ("documents", "Drafts, figures, captions, and footnotes.")):
    put(K / f"desks/{d}.md", words + "\n")
put(K / "preferences/INDEX.md", "# Preferences\n\n@brief.md\n")
put(K / "preferences/brief.md", "# Brief\n\nKeep every agenda to one page.\n")
rc, out, err = run(K, "kit-edits", "offers")
ok(rc == 0 and "none has been noted yet" in out, "offers: nothing yet, said plainly", out + err)
CH = ("saw", "documents", "--was", "utilize", "--now", "use", "--in")
for n, piece in enumerate(("the harbor plan", "the harbor plan", "the ferry memo"), 1):
    rc, out, err = run(K, "kit-edits", *CH, piece)
    ok(rc == 0 and "Remember it?" not in out, f"saw: not offered after {n}, twice in one piece counting once", out + err)
rc, out, err = run(K, "kit-edits", *CH, "the dock note")
ok(rc == 0 and 'Write "use", not "utilize"' in out and "3 different pieces for documents" in out and "28-Dec-2026" in out, "saw: offered at the third piece, with an example", out + err)
ID = re.search(r"kit-edits keep (\w+)", out).group(1)
ok(not list((K / "preferences").glob("write*")), "an offer keeps nothing")
notes = (K / ".install/state/drafts/corrections.json").read_text(encoding="utf-8")
ok("harbor" not in notes and "ferry" not in notes, "what a correction was in isn't kept, only that they were different", notes)
was = tree(K)
rc, out, err = run(K, "kit-edits", "keep", ID)
ok(rc == 0 and "**Why:**" in out and "**How to apply:**" in out and "Nothing is kept yet" in out and tree(K) == was, "keep shows the whole page and keeps nothing", out + err)
MARK = re.search(r"--yes (\w+)", out).group(1)
rc, out, err = run(K, "kit-edits", "keep", ID, "--yes", "abc123")
ok("never shown" in out and tree(K) == was, "keep: a mark it wasn't shown with keeps nothing", out + err)
for env in ({"KIT_RUN_ID": "x"}, {"KIT_SCHEDULED": "1"}, {"KIT_UNATTENDED": "1"}, {"KIT_LIBRARY_SAFE": "1"}):
    for a in (("keep", ID, "--yes", MARK), ("no", ID), (*CH, "a fourth"), ("rule", "Always number the figures", "--yes", MARK)):
        rc, out, err = run(K, "kit-edits", *a, **env)
        ok(rc != 0 and "Nothing was changed" in out + err and tree(K) == was, f"{a[0]} is refused with {list(env)[0]}", out + err)
rc, out, err = run(K, "kit-edits", "keep", ID, "--yes", MARK)
new = [p for p in (K / "preferences").glob("*.md") if p.name not in ("INDEX.md", "brief.md")]
ok(rc == 0 and len(new) == 1 and "At this desk: documents." in new[0].read_text(encoding="utf-8"), "keep with its mark keeps one page", out + err)
ok((K / "preferences/INDEX.md").read_text(encoding="utf-8") == f"# Preferences\n\n@brief.md\n@{new[0].name}\n", "and one line in the index", (K / "preferences/INDEX.md").read_text(encoding="utf-8"))
ok("Nothing to offer" in run(K, "kit-edits", "offers")[1], "kept, so it isn't offered again")
rc, out, err = run(K, "kit-undo", "last", "--yes")
ok(rc == 0 and not new[0].exists() and new[0].name not in (K / "preferences/INDEX.md").read_text(encoding="utf-8"), "kit-undo takes the preference back", out + err)
for piece in "abc":
    run(K, "kit-edits", "saw", "people", "--was", "kindly note", "--in", piece)
ID = re.search(r"^(\w+)  You've", run(K, "kit-edits", "offers")[1].replace("Nothing", ""), re.M).group(1)
rc, out, err = run(K, "kit-edits", "no", ID)
ok(rc == 0 and ID not in run(K, "kit-edits", "offers")[1], "no: it isn't offered again", out + err)
A = put(TMP / "habit/a.md", "Hello Pat,\n\nWe will utilize the pier for the crossing on Friday. Please do not hesitate to call.\n\nBest regards,\nAlex\n")
B = put(TMP / "habit/b.md", "Hello Pat,\n\nWe will use the pier for the crossing on Friday.\n\nThanks,\nAlex\n")
rc, out, err = run(K, "kit-edits", "saw", "documents", "--draft", A, "--yours", B)
notes = (K / ".install/state/drafts/corrections.json").read_text(encoding="utf-8")
ok(rc == 0 and '"utilize"' in notes and "crossing" not in notes and "Pat" not in notes, "saw from two files keeps the few words, never the document", out + err + notes)
was = tree(K)
put(K / "care/n.md", CANARY)
rc, out, err = run(K, "kit-edits", "saw", "people", "--draft", K / "care/n.md", "--yours", B)
ok(rc != 0 and CANARY not in out + err and "closed" in out + err, "saw doesn't open a file in a closed folder", out + err)
(K / "care/n.md").unlink()
for a in (("--was", "Ruth Baker", "--now", "she"), ("--was", "4111 1111 1111 1111", "--now", "the card"), ("--was", "x", "--now", "password: hunter2")):
    rc, out, err = run(K, "kit-edits", "saw", "people", *a, "--in", "z")
    ok(rc != 0 and tree(K) == was, f"saw refuses {a[1] if a[1] != 'x' else 'a password'}", out + err)
ok(run(K, "kit-edits", "saw", "nowhere", "--was", "a", "--now", "b", "--in", "z")[0] != 0, "saw: a desk there isn't is refused")
put(K / ".install/state/drafts/corrections.json", "{broken")
rc, out, err = run(K, "kit-edits", *CH, "y")
ok(rc != 0 and (K / ".install/state/drafts/corrections.json").read_text(encoding="utf-8") == "{broken", "a damaged ledger stops it and is kept", out + err)
(K / ".install/state/drafts/corrections.json").unlink()

# ---------------------------------------------------------------- 163: say it once
was = tree(K)
rc, out, err = run(K, "kit-edits", "rule", "Put captions under figures")
ok(rc == 0 and "At this desk: documents." in out and "caption" in out and "No reason was given" in out and tree(K) == was, "rule: the desk its words belong to, shown and not kept", out + err)
rc, out, err = run(K, "kit-edits", "rule", "Never sound cheerful")
ok("At every desk." in out and "nothing in it points to one in particular" in out, "rule: no desk in particular is every desk, and says so", out + err)
rc, out, err = run(K, "kit-edits", "rule", "Keep an agenda to one page")
ok("close to it: preferences/brief.md" in out, "rule: says what's kept already that's close", out + err)
cmdline = ("rule", "Put captions under figures", "--why", "Readers look there first", "--desks", "documents,people")
rc, out, err = run(K, "kit-edits", *cmdline)
MARK = re.search(r"--yes (\w+)", out).group(1)
ok("these desks: documents, people" in out and "Readers look there first." in out, "rule: the desks and the reason you give", out + err)
rc, out, err = run(K, "kit-edits", "rule", "Put captions over figures", *cmdline[2:], "--yes", MARK)
ok("never shown" in out and tree(K) == was, "rule: another rule's mark keeps nothing", out + err)
rc, out, err = run(K, "kit-edits", *cmdline, "--yes", MARK)
page = K / "preferences/put-captions-under-figures.md"
ok(rc == 0 and page.is_file() and "@put-captions-under-figures.md" in (K / "preferences/INDEX.md").read_text(encoding="utf-8"), "rule: kept once with its mark", out + err)
ok("kept already" in run(K, "kit-edits", *cmdline, "--yes", MARK)[1] and len(list((K / "preferences").glob("put-*"))) == 1, "rule: said twice, it's one page")
rc, out, err = run(K, "kit-edits", "rule", "Check the figures twice", "--lesson")
MARK = re.search(r"--yes (\w+)", out).group(1)
run(K, "kit-edits", "rule", "Check the figures twice", "--lesson", "--yes", MARK)
ok((K / "lessons/check-the-figures-twice.md").read_text(encoding="utf-8").startswith("# Check") if (K / "lessons/check-the-figures-twice.md").is_file() else "--desks" in out, "rule --lesson: private unless you share it", out + err)
was = tree(K)
for r in ("The password is hunter2 for the desk", "Use account 12345678 for payments"):
    rc, out, err = run(K, "kit-edits", "rule", r)
    ok(rc != 0 and tree(K) == was, f"rule refuses: {r.split()[1]}", out + err)
ok("may name someone" in run(K, "kit-edits", "rule", "Always copy Ruth Baker on agendas")[1], "rule: a name is pointed out before it's kept")

# ---------------------------------------------------------------- 164: if this computer were gone
K = kit("gone", f'BACKUP_DIR="{(TMP / "gone/backups").as_posix()}"\nBACKUP_KEY_KEYCHAIN="kit-backup-key"\nBOARD_KEYCHAIN="sk-a8f3k2m9x7q1w5e4r6t8"\n')
rc, out, err = run(K, "kit-backup", "gone")
ok(rc == 0 and "There's no backup of Kit" in out and "NONE that Kit knows of" in out and out.count("not known") >= 4, "gone: with no backup, it says so, and not known for each date", out + err)
ok("Nothing saved" in out and not (K / "briefs").exists(), "gone: shown, not saved", out)
ok("kit-backup-key" in out and "sk-a8f3k2" not in out + err and "looks like a password or a key" in out, "gone: names where the passphrase is kept, and never prints what looks like a key", out)
ok("There's no dated page" in run(K, "kit-backup", "gone", "--brief")[1], "gone --brief asks when none was made")
import importlib.util  # noqa: E402
from importlib.machinery import SourceFileLoader  # noqa: E402
os.environ["KIT_DIR"] = str(K)
ld = SourceFileLoader("bk", str(REPO / "shared/bin/kit-backup"))
bk = importlib.util.module_from_spec(importlib.util.spec_from_loader("bk", ld))
ld.exec_module(bk)
import kit_gone  # noqa: E402
NAME = None
for cand in ("kit-backup-20261220-010000.zip", "kit-backup-2026-12-20-010000.zip", "kit-backup-20261220-010000.tar.gz", "kit-20261220-010000.zip", "kit-backup-2026-12-20-0100.tar.gz"):
    put(TMP / "gone/backups" / cand, "x")
    if bk.archives():
        NAME = bk.archives()[0].name
        break
    (TMP / "gone/backups" / cand).unlink()
ok(NAME, "the test's backup has a name kit-backup knows")
ST = K / ".install/logs/backup-status.json"
kit_gone._machine = lambda: None
rows = lambda: {r["what"].split(":")[0]: r for r in kit_gone.places(bk)[0]}  # noqa: E731
ok(rows()["Kit"]["checked"].startswith("not known") and rows()["Kit"]["newest"].startswith("20-Dec-2026"), "gone: a backup with no record of a check is not known, not fine", rows())
put(ST, {"newest": "an-older-one.zip", "checked": f"{DAY}T01:00:00", "ok": True})
ok("another backup" in rows()["Kit"]["checked"], "gone: an older backup's check isn't this one's", rows()["Kit"])
put(ST, {"newest": NAME, "checked": f"{DAY}T01:00:00", "ok": False, "rehearsal": {"at": "2026-12-01T01:00:00", "ok": True}})
ok("did NOT check out" in rows()["Kit"]["checked"] and "01-Dec-2026" in rows()["Kit"]["tried"] and any("didn't check out" in w for w in kit_gone.places(bk)[1]), "gone: a backup that failed its check is said", rows()["Kit"])
put(ST, "{broken")
ok("its record can't be read" in rows()["Kit"]["checked"], "gone: a damaged record is not known", rows()["Kit"])
put(ST, {"newest": NAME, "checked": f"{DAY}T01:00:00", "ok": True})
put(K / ".install/logs/backup-offsite.json", {"last_ok": "2026-11-01T01:00:00", "newest_made": "2026-11-01", "label": "Far Drive"})
r, w = rows(), kit_gone.places(bk)[1]
off = next(v for k, v in r.items() if "off this computer" in k)
ok("Far Drive" in off["where"] and "no copy there has been checked" in off["checked"] and any("two weeks" in x for x in w), "gone: an old copy elsewhere, never checked, says both", off)
was = tree(K)
for bad in ("correct horse 99 battery x7Kq2mZ9pL4vT8wR", "password: hunter2", "4111 1111 1111 1111"):
    rc, out, err = run(K, "kit-backup", "gone", "--passphrase-kept", bad, "--write")
    ok(rc != 0 and tree(K) == was and bad not in out + err, f"gone refuses a passphrase in place of its place ({bad[:9]})", out + err)
rc, out, err = run(K, "kit-backup", "gone", "--passphrase-kept", "the blue folder in the safe", "--write")
page = K / "briefs/if-this-computer-were-gone.html"
html = page.read_text(encoding="utf-8") if page.is_file() else ""
ok(rc == 0 and "28-Dec-2026" in html and "28-Jun-2027" in html and "the blue folder in the safe" in html and "kit-backup restore" in html, "gone --write: a dated page with the next one's date", out + err + html[:900])
ok("sk-a8f3k2" not in html, "gone: the page has no key on it")
ok(run(K, "kit-backup", "gone", "--brief")[1] == "", "gone --brief is quiet once it's made")
ok("last made on 28-Dec-2026" in run(K, "kit-backup", "gone", "--brief", KIT_TODAY="2027-07-02", KIT_NOW="2027-07-02T09:00:00")[1], "gone --brief asks again after six months")
import kit_producers  # noqa: E402
ok(any(p.run == ["kit-backup", "gone", "--brief"] for p in kit_producers.PRODUCERS), "the weekly review asks for it")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
