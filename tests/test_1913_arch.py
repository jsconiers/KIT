#!/usr/bin/env python3
"""1.9.13's architecture ideas: two reviewers who ask for opposite things, a draft that went stale, a fallback that may be too small, what a
conversion throws away, the manual work nobody drew, waits for a first review, and every outside file format. Made-up documents only; no network.

Run: python3 tests/test_1913_arch.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as F  # noqa: E402
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1913-arch-"))
KIT, LIB = TMP / "kit", TMP / "library"
(KIT / "memory/context").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n', encoding="utf-8")
(LIB / "artifacts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n", encoding="utf-8")


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


def run(name, *a, today="2026-12-28", now="09:00:00", **more):
    e = {x: v for x, v in os.environ.items() if not x.startswith(("KIT_", "KITMAIL_", "EDITS_", "COOLOFF")) and x != "XPC_SERVICE_NAME"}
    e.update(KIT_DIR=str(KIT), HOME=str(TMP), USERPROFILE=str(TMP), KIT_TODAY=today, KIT_NOW=f"{today}T{now}", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **more)
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=e, timeout=90, stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


# ---------------------------------------------------------------- 76: two reviewers, opposite comments
print("two reviewers who ask for opposite things")
NSD = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
       'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml"')


def reviewed(path, paras, comments, empty=()):
    """PARAS: [(style or None, text)]; COMMENTS: [(paragraph number from 0, words it's on, author, text, done, parent)]. EMPTY: numbers of
    comments written as an element that closes itself."""
    body = []
    for n, (style, text) in enumerate(paras):
        spots = sorted([(text.index(on), i, on) for i, (p, on, *_r) in enumerate(comments) if p == n], key=lambda x: x[0])
        cuts = sorted({0, len(text)} | {s for s, _i, on in spots} | {s + len(on) for s, _i, on in spots})
        xml = f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else "<w:p>"
        for a, b in zip(cuts, cuts[1:] + [len(text)]):
            xml += "".join(f'<w:commentRangeEnd w:id="{i}"/><w:r><w:commentReference w:id="{i}"/></w:r>' for s, i, on in spots if s + len(on) == a and a)
            xml += "".join(f'<w:commentRangeStart w:id="{i}"/>' for s, i, on in spots if s == a)
            xml += f'<w:r><w:t xml:space="preserve">{F.esc(text[a:b])}</w:t></w:r>' if b > a else ""
        body.append(xml + "</w:p>")
    cms = "".join(f'<w:comment w:id="{i}" w:author="{F.esc(who)}" w:date="2026-12-{10 + i:02d}T10:00:00Z"' + ("/>" if i in empty else
                  f'><w:p w14:paraId="0B0000{i:02d}"><w:r><w:t>{F.esc(text)}</w:t></w:r></w:p></w:comment>') for i, (_p, _on, who, text, _d, _par) in enumerate(comments))
    ext = "".join(f'<w15:commentEx w15:paraId="0B0000{i:02d}"' + (f' w15:paraIdParent="0B0000{par:02d}"' if par is not None else "") + f' w15:done="{int(d)}"/>'
                  for i, (_p, _on, _w, _t, d, par) in enumerate(comments) if i not in empty)
    return F.docx(path, [], raw_body="".join(body), comments={"word/comments.xml": f'<?xml version="1.0"?><w:comments {NSD}>{cms}</w:comments>',
                                                              "word/commentsExtended.xml": f'<?xml version="1.0"?><w15:commentsEx {NSD}>{ext}</w15:commentsEx>'})


PARAS = [("Heading1", "Recovery"), (None, "The archive is restored from tape within 8 hours."), (None, "The vendor history is described here at some length."),
         ("Heading1", "Names"), (None, "Messages go through the broker on every order."), (None, "The hub keeps two nodes."), ("Heading1", "Costs"), (None, "The cost is not shown.")]
doc = reviewed(TMP / "Order hub GDS v0.3.docx", PARAS, [
    (1, "within 8 hours", "Security lead", "The RTO should be 4 hours.", False, None),
    (1, "8 hours", "Ana Ruiz", "RTO of 480 minutes is what we agreed.", False, None),
    (2, "vendor history", "Security lead", "Remove this, it isn't needed.", False, None),
    (2, "The vendor history is described here", "Lee Chen", "Please expand: say more about the vendor.", False, None),
    (4, "the broker", "Ana Ruiz", "Call it Order Broker.", False, None),
    (4, "the broker", "Lee Chen", "Should be \"Event Hub\" throughout.", False, None),
    (5, "two nodes", "Ana Ruiz", "Make it 3 nodes.", False, None),
    (5, "The hub", "Lee Chen", "We need 5 nodes here.", False, None),
    (7, "The cost", "Ana Ruiz", "Add the cost table.", False, None),
    (7, "The cost", "Lee Chen", "Don't add a cost table, leave it out.", True, None)])
rc, out, err = run("kit-comments", "opposed", doc, "--role", "AR=Operations manager")
ok(rc == 1 and "9 comments by 3 reviewers; 4 pairs may disagree (1 resolved left out" in out, "the pairs, and the resolved one left out", out + err)
ok("RTO: 4 hours or 480 minutes (on the same text)" in out and "Security lead, 2026-12-10, Recovery, paragraph 1, on \"within 8 hours\"" in out
   and "Operations manager, 2026-12-11" in out, "two RTOs, read as kit-iadrift two reads them, by role and with where", out)
ok("say more or cut it" in out and "LC (role not given)" in out and "Lee Chen" not in out, "expand it against remove it; a reviewer with no role by initials, never the name", out)
ok("the name: Order Broker or Event Hub" in out and "how many nodes: 3 nodes or 5 nodes (in the same paragraph)" in out, "two names, and two counts in one paragraph", out)
ok("Matched by wording: they may agree" in out, "said as may disagree, not as a fact", out)
rc, out, err = run("kit-comments", "opposed", doc, "--all", "--json")
j = json.loads(out)
ok(rc == 1 and any(p["may_disagree_on"] == "keep it or cut it" and p["first"]["comment"] == "Add the cost table." for p in j["pairs"]) and len(j["pairs"]) == 5, "--all reads the resolved ones; \"don't add\" is a cut", out + err)
calm = reviewed(TMP / "calm.docx", PARAS, [
    (1, "8 hours", "Ana Ruiz", "4 hours should be the RTO.", False, None), (1, "8 hours", "Lee Chen", "8 hours is too long; make it 240 minutes.", False, None),
    (2, "vendor history", "Ana Ruiz", "Add the year.", False, None), (2, "vendor history", "Lee Chen", "Remove the logo.", False, None),
    (4, "the broker", "Ana Ruiz", "Remove this.", False, None), (4, "the broker", "Ana Ruiz", "On second thought keep this.", False, None),
    (2, "vendor history", "Ana Ruiz", "Add the diagram.", False, None), (7, "The cost", "Lee Chen", "Remove the diagram.", False, None)])
rc, out, err = run("kit-comments", "opposed", calm)
ok(rc == 0 and "none that seem to ask for opposite things" in out, "the same answer in other units, different things added and cut, one person's second thought, and far-apart text: none", out + err)
deck = F.pptx(TMP / "deck.pptx", [("Status", ["Green"]), ("Plan", ["Two phases"])])
with zipfile.ZipFile(deck, "a") as z:
    P = 'xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main"'
    z.writestr("ppt/authors.xml", f'<p188:authorLst {P}><p188:author id="A1" name="PMO lead"/><p188:author id="A2" name="Legal counsel"/></p188:authorLst>')
    z.writestr("ppt/comments/modernComment_1_1.xml", f'<p188:cmLst {P} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">' + "".join(
        f'<p188:cm id="C{i}" authorId="{who}" created="2026-12-02T09:00:00"><p188:txBody><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p188:txBody></p188:cm>'
        for i, (who, t) in enumerate((("A1", "Too long, shorten the plan."), ("A2", "Needs more detail."), ))) + "</p188:cmLst>")
rc, out, err = run("kit-comments", "opposed", deck)
ok(rc == 1 and "longer or shorter (on the same slide)" in out and "PMO lead" in out and "Legal counsel" in out, "a deck's, on one slide", out + err)
rc, out, err = run("kit-comments", "opposed", doc, "--role", "AR")
ok(rc == 2 and "INITIALS=ROLE" in err, "a role with no name is refused", out + err)
rc, out, err = run("kit-comments", "opposed", TMP / "none.docx")
ok(rc == 2 and "no such file" in err, "a missing file: exit 2", err)

# F0087: a reworded comment keeps its decision and reply
PROJ = LIB / "artifacts/order-hub"
reviewed(PROJ / "drafts/Order hub IA v1.0.docx", PARAS, [(1, "8 hours", "Ana Ruiz", "RTO looks too long for trading.", False, None), (2, "vendor history", "Lee Chen", "Which vendor?", False, None),
                                                         (4, "the broker", "Lee Chen", "Is the broker resilient?", True, None)])
run("kit-comments", "harvest", "order-hub", "--write")
f = PROJ / "comments.md"
f.write_text(f.read_text(encoding="utf-8").replace("| new |  |  |", "| new | Keep 8 hours | Agreed with ops |", 1), encoding="utf-8")
reviewed(PROJ / "drafts/Order hub IA v1.1.docx", PARAS, [(1, "8 hours", "Ana Ruiz", "The RTO still looks too long for trading hours.", False, None), (2, "vendor history", "Lee Chen", "Spell out SLA here.", False, None),
                                                         (4, "the broker", "Lee Chen", "Is the broker resilient enough?", False, None)])
rc, out, err = run("kit-comments", "harvest", "order-hub", "--write", "--json", today="2026-12-29")
rows = json.loads(out)["rows"]
r = next((x for x in rows if "still looks" in x["Comment"]), {})
ok(r.get("Decision") == "Keep 8 hours" and r.get("Reply") == "Agreed with ops" and not any(x["Comment"].startswith("RTO looks") for x in rows), "a reworded comment keeps its Decision and Reply, in one row", rows)
ok({x["Comment"]: x["State"] for x in rows}.get("Which vendor?") == "gone" and next(x for x in rows if "SLA" in x["Comment"])["State"] == "new", "another question on the same text is new, and the old one is gone", rows)
ok(len([x for x in rows if "resilient" in x["Comment"]]) == 2, "a resolved comment isn't taken for a reworded one", rows)
before = f.read_text(encoding="utf-8")
rc, out, err = run("kit-comments", "harvest", "order-hub", "--write", today="2026-12-30")
ok("reworded" not in out and "Keep 8 hours" in f.read_text(encoding="utf-8"), "the next harvest finds it by its new words", out + err)

# F0088: an empty comment that closes itself takes only itself
doc = reviewed(TMP / "empty.docx", PARAS, [(1, "8 hours", "Ana Ruiz", "", False, None), (2, "vendor history", "Lee Chen", "Which vendor?", False, None)], empty=(0,))
sys.path.insert(0, str(REPO / "shared/bin"))
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("kit_comments_cmd", str(REPO / "shared/bin/kit-comments"))
kc = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
ld.exec_module(kc)
real = kc.word_comments
kc.word_comments = lambda z: [dict(c, done=c["id"] == "0") for c in real(z)]        # the empty one resolved, the next one open
gone, _ = kc.strip_word(doc, TMP / "stripped.docx")
kc.word_comments = real
left = zipfile.ZipFile(TMP / "stripped.docx").read("word/comments.xml").decode("utf-8")
ok(len(gone) == 1 and "Which vendor?" in left and 'w:id="0"' not in left, "stripping an empty comment leaves the next one", left)

# ---------------------------------------------------------------- 77: a target changed, and no decision found says why
print("a target that changed")
DES = LIB / "artifacts/order-hub/drafts"
one = "# Recovery\n\nThe RTO is {rto}. The RPO is {rpo}. Availability is {av}%.\n\n# Load\n\nThe hub handles {rate}.\n\n# Data\n\nLogs are retained for {keep}.\n"
v1, v2 = DES / "Order hub GDS v1.md", DES / "Order hub GDS v2.md"
v1.write_text(one.format(rto="4 hours", rpo="15 minutes", av="99.99", rate="60 orders per minute", keep="90 days"), encoding="utf-8")
v2.write_text(one.format(rto="8 hours", rpo="0.25 hours", av="99.9", rate="1 order per second", keep="1 year"), encoding="utf-8")
adrs = LIB / "decisions"
adrs.mkdir()


def adr(n, title, status, project, decision, date="12-Dec-2026"):
    (adrs / f"ADR-{n:04d}-x.md").write_text(f"# ADR-{n:04d}: {title}\n\n| Field | Value |\n|---|---|\n| Status | {status} |\n| Date decided | {date} |\n| Project | {project} |\n\n## Options considered\n\nAn RTO of 8 hours.\n\n## Decision\n\n{decision}\n", encoding="utf-8")


rc, out, err = run("kit-iadrift", "changed", v1, v2)
ok(rc == 1 and "3 targets changed, 3 with no decision found that says why" in out and "RTO: 4 hours then, 8 hours now" in out and "retention: 90 days then, 1 year now" in out, "the targets that changed", out + err)
ok("availability: 99.99% then, 99.9% now" in out, "99.99% and 99.9% are two answers", out)
ok("RPO" not in out and "throughput" not in out, "a value that only changed its unit isn't a change", out)
ok('then  4 hours  Recovery, paragraph 1: "The RTO is 4 hours.' in out and "no decision found, and none mentions it" in out and "no decision was made" not in out, "each with where it's stated", out)
adr(1, "Relax recovery", "accepted", "order-hub", "The recovery time objective moves from 4 hours to 8 hours.")
adr(2, "Keep logs longer", "proposed", "order-hub", "Log retention is 1 year.")
adr(3, "Payments uptime", "accepted", "payments", "Availability is 99.9%.")
rc, out, err = run("kit-iadrift", "changed", v1, v2)
ok(rc == 1 and "2 with no decision found" in out and "decision found: ADR-0001 (ADR-0001: Relax recovery, accepted, 12-Dec-2026)" in out, "a decision in force that names the design and the new value settles it", out + err)
ok("ADR-0002" in out and "its status is proposed" in out and "ADR-0003" in out and "it doesn't name this design" in out, "one only proposed, or for another system, is shown as the nearest and settles nothing", out)
adr(1, "Relax recovery", "superseded by ADR-0009", "order-hub", "The recovery time objective moves from 4 hours to 8 hours.")
(adrs / "ADR-0004-x.md").write_text("# ADR-0004: Hold recovery\n\n- Status: accepted\n\nFor the order hub we keep an RTO of 4 hours rather than 8 hours.\n", encoding="utf-8")
rc, out, err = run("kit-iadrift", "changed", v1, v2, "--json")
j = {r["target"]: r for r in json.loads(out)["changed"]}
ok(rc == 1 and not j["RTO"]["decision_found"] and j["RTO"]["nearest"]["id"] in ("ADR-0001", "ADR-0004"), "nor does a replaced one, or one that turned the new value down", out)
v3 = DES / "Order hub GDS v3.md"
v3.write_text(v2.read_text(encoding="utf-8").replace("1 order per second", "5 orders per second").replace("RTO is 8 hours", "RTO is 480 minutes"), encoding="utf-8")
rc, out, err = run("kit-iadrift", "changed", v2, v3)
ok(rc == 1 and "1 target changed" in out and "throughput (order): 1 order per second then, 5 orders per second now" in out, "a throughput", out + err)
rc, out, err = run("kit-iadrift", "changed", v1, v1)
ok(rc == 0 and "no target changed, of 5 targets both state" in out, "two copies of one version", out + err)
rc, out, err = run("kit-iadrift", "two", v1, v2)
ok("availability: THEY DISAGREE" in out, "kit-iadrift two sees 99.99% against 99.9% too", out + err)
import kit_rates  # noqa: E402
got = [(r["thing"], round(r["a_day"] / 86400, 3)) for r in kit_rates.rates("It takes 1,200 messages per minute, 50 TPS, 8 Mbps, 3.6 GB an hour, 2k card payments/hour, $500 a month, and 4 hours a day.")]
ok(got == [("message", 20.0), ("transaction", 50.0), ("byte", 1e6), ("byte", 1e6), ("payment", .556)], "rates are read in one unit, and money and hours aren't rates", got)

# ---------------------------------------------------------------- 47: a draft that went stale
print("a draft that went stale")
import datetime as dt  # noqa: E402
import kit_stale  # noqa: E402
W, T = dt.date(2026, 12, 15), dt.date(2026, 12, 28)          # a Tuesday, and the Monday after next


def said(text, written=W, base=T):
    return {r["said"].lower(): r["meant"] for r in kit_stale.moved(text, written, base)}


got = said("See you tomorrow. This morning I sent the file, and tonight I'll call.")
ok(got == {"tomorrow": "2026-12-16", "this morning": "2026-12-15", "tonight": "2026-12-15"}, "tomorrow, this morning, and tonight are read from the day it was written", got)
got = said("Can we meet Friday at 3, or on January 4? If not, December 21 works.")
ok(got == {"friday": "2026-12-18", "december 21": "2026-12-21"}, "a weekday and a proposed date that passed; one still ahead is left alone", got)
got = said("Next week is open, this month too, and in two weeks I travel. Next month is full.")
ok(got == {"next week": "2026-12-21", "in two weeks": "2026-12-29"}, "weeks and months count once they've turned", got)
got = said("Thanks for Friday. We met Monday. The desk opens on Fridays and every Tuesday. In today's world, Sunday school matters. Good Friday is a holiday. Last Thursday was hard.")
ok(got == {}, "what was behind already, what repeats, and a turn of phrase are left alone", got)
ok(said("Yes, that works.\n\nOn Tue, Dec 15, 2026, Sam wrote:\n> See you tomorrow") == {} and said("See you tomorrow", T, T) == {}, "not the quoted thread, and not a draft written today")
ok(said("Let's meet Monday.", W, dt.date(2026, 12, 21)) == {} and said("Let's meet Monday.", W, dt.date(2026, 12, 22)) == {"monday": "2026-12-21"}, "a weekday is good through its own day")
ok(said("Happy to talk next Tuesday.", W, dt.date(2026, 12, 22)) == {}, "next Tuesday isn't called passed too soon")
cool = KIT / ".install/state/cooloff"
cool.mkdir(parents=True)
rec = {"id": "C1", "held_at": "2026-12-22T10:00:00", "ready_at": "2026-12-23T10:00:00", "to": ["sam@example.com"], "cc": [], "subject": "Our call tomorrow", "body": "I can talk on Wednesday.", "score": 5, "reasons": ["blame"]}
(cool / "C1.json").write_text(json.dumps(rec), encoding="utf-8")
(cool / "C2.json").write_text(json.dumps(dict(rec, id="C2", subject="Budget", body="It stands.")), encoding="utf-8")
rc, out, err = run("kit-cooloff", "list")
ok(rc == 0 and out.count("went stale") == 2 and '"tomorrow" meant Wed 23-Dec-2026' in out and '"on Wednesday" meant Wed 23-Dec-2026' in out, "the list of held drafts says it", out + err)
rc, out, err = run("kit-cooloff", "show", "C1")
ok('Went stale: "tomorrow" meant Wed 23-Dec-2026; read today, it means Tue 29-Dec-2026' in out, "and rereading one does", out + err)
rc, out, err = run("kit-cooloff", "brief")
ok("C1 says a day that has moved on" in out and "Our call" not in out, "the brief's line names it by its ID only", out + err)
drafts = KIT / "briefs/drafts"
drafts.mkdir(parents=True)
(drafts / "note.md").write_text("To: a@example.com\nDate: tomorrow\n\nThe hall is ours this afternoon.\n", encoding="utf-8")
os.utime(drafts / "note.md", (dt.datetime(2026, 12, 20, 12).timestamp(),) * 2)
copies = KIT / ".install/state/drafts/2026-12"
copies.mkdir(parents=True)
(copies / "a.json").write_text(json.dumps({"made": "2026-12-24T09:00:00", "to": ["b@example.com"], "subject": "Boxes", "body": "I'll bring them tomorrow."}), encoding="utf-8")
(copies / "b.json").write_text("{broken", encoding="utf-8")


def kept():
    return {str(p): p.read_bytes() for d in (drafts, cool, copies) for p in d.rglob("*") if p.is_file()}


before = kept()
rc, out, err = run("kit-cooloff", "stale")
ok(rc == 1 and "note.md (written Sun 20-Dec-2026, 8 days ago)" in out and '"this afternoon" meant' in out and "3 drafts read; 2 say a day that has moved on. Nothing was changed." in out and "Boxes" not in out
   and '"tomorrow" meant Mon' not in out, "its own check, over the drafts waiting", out + err)
rc, out, err = run("kit-cooloff", "stale", "--opened")
ok(rc == 1 and "Boxes" in out and "1 draft couldn't be read, and was left out" in out and "Kit can't see whether a draft it opened has gone" in out, "--opened adds kitmail's copies, and says what it can't know", out + err)
ok(before == kept(), "it changes nothing")
f = TMP / "letter.txt"
f.write_text("See you Thursday.", encoding="utf-8")
rc, out, err = run("kit-cooloff", "stale", f, "--written", "2026-12-23")
rc2, out2, _e = run("kit-cooloff", "stale", f, "--written", "2026-12-26")
ok(rc == 1 and "meant Thu 24-Dec-2026" in out and rc2 == 0 and "none says a day that has moved on" in out2, "a file you name, from the day you say it was written", out + err + out2)
(KIT / "briefs/unsent-evening.txt").write_text("Church is at 11 tomorrow.\n", encoding="utf-8")
os.utime(KIT / "briefs/unsent-evening.txt", (dt.datetime(2026, 12, 25, 12).timestamp(),) * 2)
rc, out, err = run("kit-unsent")
rc2, out2, _e = run("kit-unsent", "resend", "evening")
ok('went stale: "tomorrow" meant Sat 26-Dec-2026' in out and "It went stale while it waited" in out2 and "Add --yes" in out2, "a run's text that waited says so in kit-unsent, and before it's sent again", out + err + out2)

# ---------------------------------------------------------------- 87: is the fallback big enough?
print("is the fallback big enough?")


def plan(text, *more):
    p = TMP / "plan.md"
    p.write_text(text, encoding="utf-8")
    return run("kit-recovery", "fallback", p, *more)


rc, out, err = plan("# Load\n\nThe hub normally takes 300 orders an hour.\n\n# Fallback\n\nIf the hub is down, orders are keyed by hand. The manual process clears 25 orders an hour. At least 1 order a minute must still go through.\n")
ok(rc == 1 and "orders: TOO SMALL: it does 0.42 orders a minute, and the least is 1 order a minute: 0.58 orders a minute are left undone (41.67% of it is done)" in out, "an hour against a minute, in one unit", out + err)
ok('fallback  25 orders an hour  Fallback, paragraph 1: "The manual process clears' in out and "nothing says the fallback's figure was ever tested or measured" in out and "300" not in out, "each with its passage, and that it was never measured", out)
rc, out, err = plan("# Standby\n\nThe standby handles 900 messages per second, measured in the June drill. It must carry at least 50,000 messages per minute.\n")
ok(rc == 0 and "messages: BIG ENOUGH" in out and "Never stated" not in out, "big enough, and measured", out + err)
rc, out, err = plan("# Fallback\n\nThe fallback does 40 orders an hour. It must settle at least 30 payments an hour.\n")
ok(rc == 1 and out.count("CAN'T BE TOLD") == 2 and "nothing says how many payments that is" in out and "TOO SMALL" not in out, "orders and payments aren't reconciled by guessing", out + err)
rc, out, err = plan("# Fallback\n\nEach clerk keys 12 orders an hour. At least 40 orders an hour must go. It has not been tested.\n")
ok(rc == 1 and "how many clerks work the fallback" in out and "the plan says it isn't tested" in out, "a rate for each person with no number of people", out + err)
rc, out, err = plan("# Fallback\n\nFour clerks work it. Each clerk keys 12 orders an hour. At least 40 orders an hour must go.\n")
ok(rc == 0 and "12 orders an hour for each clerk, by 4" in out and "it does 48 orders an hour" in out, "and with one", out + err)
rc, out, err = plan("# Fallback\n\nThe manual process clears 25 orders an hour. It has to do 400 orders a day.\n")
ok(rc == 1 and "DEPENDS" in out and "takes 16 hours to do 400 orders a day" in out and "how many hours a day the fallback works" in out, "a day against an hour is said in hours", out + err)
rc, out, err = plan("# Load\n\nAverage load is 60 requests per second. Peak load is 200 requests per second.\n\n# DR\n\nThe standby is sized at 50% of peak load. It must serve a minimum of 120 rps.\n", "--json")
j = json.loads(out)
ok(rc == 1 and j["rows"][0]["verdict"] == "too small" and "50% of peak load, stated as 200 requests per second" in j["rows"][0]["does"][0]["how"], "a share of the normal load", out + err)
rc, out, err = plan("# Fallback\n\nThe fallback is a spreadsheet kept by operations.\n")
ok(rc == 1 and "No throughput is stated for a fallback" in out and "a spreadsheet kept by operations" in out, "a fallback with no figures at all", out + err)
rc, out, err = plan("# Load\n\nThe hub does 5 orders a second.\n")
ok(rc == 1 and "no fallback is named" in out, "a plan with no fallback", out + err)

# ---------------------------------------------------------------- 88: what a conversion throws away
print("what a conversion throws away")
MAP = [["Source field", "Target field", "Rule", "Target length", "Sensitive"], ["id", "order_id", "copy", "", ""], ["customer", "cust", "", "10", ""], ["first", "full_name", "joined with a space", "", ""],
       ["last", "full_name", "", "", ""], ["placed", "placed_on", "date only", "", ""], ["state", "status", "open = O, held = O, done = D", "", ""], ["note", "-", "", "", ""], ["ref", "reference", "", "4", "yes"], ["price", "amount", "round to 2 decimals", "", ""]]
REC = [["id", "customer", "first", "last", "placed", "state", "note", "ref", "price", "extra"],
       ["1", "Acme", "Ana", "Ruiz", "2026-12-01", "done", "", "ZQ81", "4.50", ""],
       ["2", "Northern Supply", "Lee", "Chen", "2026-12-01T10:30:00", "open", "", "ZQ82", "4.5", ""],
       ["3", "Acme", "Mary Ann", "Oduya", "2026-12-01", "done", "call first", "SECRET99", "4.505", "x"],
       ["3", "Acme", "Mary Ann", "Oduya", "2026-12-01", "done", "call later", "SECRET98", "4.505", "x"]]
import csv  # noqa: E402


def table(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return path


m1, r1 = table(TMP / "map.csv", MAP), table(TMP / "records.csv", REC)
rc, out, err = run("kit-interface", "lost", m1, r1)
ok(rc == 1 and "10 input fields, 9 not carried whole" in out and "customer: shortened to 10 characters (lost in 1 of 4 records)" in out and "note: dropped (lost in 2 of 4 records)" in out
   and "extra: dropped: it isn't in the mapping" in out and "first: merged into full_name with last (lost in 2 of 4 records)" in out, "the fields dropped, shortened, and merged", out + err)
ok("4 sample records: 1 can be rebuilt from the output, 3 can't" in out and "record 1:" not in out, "which records can be rebuilt", out)
ok("customer cut to 10 characters ('Northern Supply' comes back as 'Northern S')" in out and "placed its time is dropped" in out and "state 2 of its codes become one" in out and "the separator ' ' is in the values too" in out and "price rounded to 2 decimals" in out, "and why not", out)
ok("SECRET" not in out and "ref cut to 4 characters (sensitive, not shown)" in out, "a sensitive field's values aren't shown", out)
ok("records 3, 4 are different and come out the same" in out, "two records that come out the same", out)
rc, js, err = run("kit-interface", "lost", m1, r1, "--json", "--sensitive", "customer")
ok(rc == 1 and "SECRET" not in js and "Northern" not in js and json.loads(js)["records"][0]["rebuilt"] == "yes", "nor in the JSON, nor for a field you name", js[:900] + err)
md = TMP / "map.md"
md.write_text("# Mapping\n\n" + "\n".join("| " + " | ".join(r) + " |" for r in [MAP[0], ["---"] * 5] + MAP[1:]) + "\n", encoding="utf-8")
word = F.docx(TMP / "map.docx", [("h1", "Mapping"), ("table", [["Who", "When"], ["ops", "now"]]), ("table", MAP)])
ok(run("kit-interface", "lost", md, r1)[1].splitlines()[1:] == out.splitlines()[1:] == run("kit-interface", "lost", word, r1)[1].splitlines()[1:], "the same mapping as a table in Markdown and in Word")
table(TMP / "m2.csv", [["Input", "Output", "Transformation"], ["a", "x", "look up in the rate table"], ["b + \"|\" + c", "y", ""], ["items[].sku", "sku", "first item only"], ["password", "pw", "hash"]])
(TMP / "r2.json").write_text(json.dumps([{"a": 1, "b": "p", "c": "q", "items": [{"sku": "k1"}]}, {"b": "p", "c": "q", "items": [{"sku": "k1"}, {"sku": "k2"}], "password": "hunter2"}, {"b": "p", "c": "q"}]), encoding="utf-8")
rc, out, err = run("kit-interface", "lost", TMP / "m2.csv", TMP / "r2.json")
ok(rc == 1 and "1 can be rebuilt from the output, 1 can't, 1 can't be told" in out and 'the rule "look up in the rate table" isn\'t one Kit can run' in out and "only the first of the list is kept" in out and "hunter2" not in out,
   "JSON records, a rule it can't run, a list cut to its first, and a password never shown", out + err)
table(TMP / "m3.csv", [["Name", "Kind"], ["a", "b"]])
rc, out, err = run("kit-interface", "lost", TMP / "m3.csv", r1)
ok(rc == 1 and "has no table with a column for the input field" in err, "a file with no mapping in it", out + err)

# ---------------------------------------------------------------- 82: the manual work nobody draws
print("the manual work nobody draws")
proc = TMP / "process.md"
proc.write_text("""# Order flow

The desk exports the day's trades from Order Hub to a spreadsheet, and emails the file to Settlement. A settlement analyst re-keys the order into the Ledger. The analyst phones the client to confirm the amount.
The feed posts prices to the Ledger automatically. The Ledger exports a CSV via the API. Orders are no longer retyped into the CRM.

If the ledger rejects it, the analyst corrects it by hand. At the end of the day operations upload the workbook to Reporting.

# Controls

Each order is checked by phone twice. The analyst types the allocation into the Portal for each order line.

# Summary

A settlement analyst re-keys the order into the Ledger.

# Options considered

Clerks could re-key orders into the Archive.
""", encoding="utf-8")
rc, out, err = run("kit-diagtext", "manual", proc)
ok(rc == 1 and "one transaction goes through at least 7 steps by hand (e-mailed file 1, spreadsheet 1, retyping 2, phone confirmation 3); 1 more only in some cases; 1 more done once for a whole batch" in out, "counted for one transaction, with the rest apart", out + err)
ok("spreadsheet from Order Hub" in out and "e-mailed file to Settlement" in out and "retyping to Ledger" in out and 'Order flow, paragraph 1: "A settlement analyst re-keys the order into the Ledger."' in out, "each with its ends and its sentence", out)
ok(out.count("re-keys the order") == 1 and "(also Summary, paragraph 1)" in out, "a step told twice is counted once", out)
ok("CRM" not in out and "via the API" not in out and "automatically" not in out and "Archive" not in out, "not what a machine does, what has ended, or an option", out)
spec = TMP / "flow-spec.json"
spec.write_text(json.dumps({"nodes": [{"id": "a", "label": "Order Hub"}, {"id": "b", "label": "Ledger"}, {"id": "c", "label": "Portal"}, {"id": "d", "label": "Fax desk"}], "edges": [{"from": "a", "to": "b", "label": "HTTPS"}, {"from": "c", "to": "d", "label": "manual copy"}]}), encoding="utf-8")
short = TMP / "short.md"
short.write_text("# Flow\n\nStaff retype each order from Order Hub into the Ledger. Clerks copy and paste the price from the Portal into the Ledger.\n", encoding="utf-8")
rc, out, err = run("kit-diagtext", "manual", short, spec)
ok(rc == 1 and "drawn as a line that doesn't say it's by hand" in out and "both ends are drawn, with no line between them" in out and 'Drawn and not in the text: Portal to Fax desk, "manual copy"' in out, "beside the diagram", out + err)
clean = TMP / "clean.md"
clean.write_text("# Flow\n\nThe hub calls the pricing API and checks the reply. Orders post to the ledger over a queue.\n", encoding="utf-8")
rc, out, err = run("kit-diagtext", "manual", clean)
ok(rc == 0 and "no work by hand is described" in out, "nothing by hand", out + err)

# ---------------------------------------------------------------- 85: a fairness check for project intake
print("a fairness check for project intake")
reg = TMP / "REGISTER.md"
HEAD = "| Number | Title | Requested by | Team | Type | Status | Received | First review |\n|---|---|---|---|---|---|---|---|\n"
LINES = [("D1", "Payments", "New system", "Open", "01-Oct-2026", "11-Oct-2026"), ("D2", "Payments", "New system", "Open", "01-Oct-2026", "21-Oct-2026"), ("D3", "payments", "Change", "Open", "01-Nov-2026", "not yet"),
         ("D4", "Risk", "Change", "Open", "01-Oct-2026", "03-Oct-2026"), ("D5", "Risk", "Change", "Closed", "01-Oct-2026", "05-Oct-2026"), ("D6", "Risk", "Change", "Open", "2026-10-01", "2026-10-07"),
         ("D7", "Data", "Change", "Open", "01-Oct-2026", ""), ("D8", "Data", "Change", "Withdrawn", "01-Oct-2026", ""), ("D9", "Data", "Change", "Open", "soon", ""), ("D10", "Risk", "Change", "Open", "05-Oct-2026", "01-Oct-2026")]
reg.write_text("# Register\n\n" + HEAD + "".join(f"| {n} | Secret title | Pat Quill | {t} | {k} | {s} | {a} | {b} |\n" for n, t, k, s, a, b in LINES), encoding="utf-8")
rc, out, err = run("kit-wsjf", "intake", "--register", reg, "--under", "3", today="2026-12-01")
ok(rc == 0 and "All: 7 requests, median 10 days, range 2 to 61 so far, 2 still waiting" in out and "1. Payments: 3 requests, median 20 days, range 10 to 30 so far, 1 still waiting (2 of 3 New system)" in out
   and "2. Risk: 3 requests, median 4 days, range 2 to 6 (3 of 3 Change)" in out, "counts, median, and range by team, with the ones still waiting", out + err)
ok("Fewer than 3, so not ranked:\n     Data: 1 request, median at least 61 days, range 61 to 61 so far, 1 still waiting" in out and "3. Data" not in out, "a small group is listed and not ranked", out)
ok("closed with no first review recorded: 1 (D8)" in out and "no date it came in that Kit can read: 1 (D9)" in out and "dated before it came in: 1 (D10)" in out, "what isn't counted is said", out)
rc, js, err = run("kit-wsjf", "intake", "--register", reg, "--json", today="2026-12-01")
ok("Pat" not in out + js and "Secret" not in out + js and json.loads(js)["still_waiting"] == 2 and not any(g["ranked"] for g in json.loads(js)["by_team"]), "no person or title, and five by default", js + err)
reg.write_text("| Number | Title | Status | Due |\n|---|---|---|---|\n| D1 | x | Open | 01-Jan-2027 |\n", encoding="utf-8")
rc, out, err = run("kit-wsjf", "intake", "--register", reg)
ok(rc == 1 and "has no table with both dates" in err, "a register without the dates says which columns it needs", out + err)

# ---------------------------------------------------------------- 190: every outside file format
print("every outside file format")
import kit_calread  # noqa: E402
import kit_doctext  # noqa: E402
import kit_filetypes as FT  # noqa: E402
import kit_imposter  # noqa: E402
import kit_libtext  # noqa: E402
import kit_revisions  # noqa: E402
import kit_vendor_import  # noqa: E402
INSTALL = pathlib.Path(FT.__file__).resolve().parent.parent
SAMPLES = INSTALL / "tests/fixtures/formats"
BY = {"kit_doctext": lambda p: " ".join(b.text for b in kit_doctext.blocks(p)), "kit_libtext": lambda p: kit_libtext.extract(str(p), p.suffix)[0], "kit_vendor_import": lambda p: str(kit_vendor_import.tables_in(p)),
      "kit_revisions": lambda p: str(kit_revisions.read(p)), "kit_imposter": lambda p: kit_imposter.parse(p.read_text(encoding="utf-8"))["subject"],
      "kit_calread": lambda p: " ".join(e.get("title", "") for e in kit_calread.from_ics(p, dt.date(2026, 11, 30), dt.date(2026, 12, 3)))}
kinds = FT.table(INSTALL)
for n, row in kinds.items():
    for s in row["samples"]:
        p = SAMPLES / s["file"]
        ok(s["version"].split(", words")[0].split(", as Excel")[0] == FT.version(p), f"{s['file']} is the version the table says", FT.version(p))
        if s.get("needs") and not shutil.which("pdftotext"):
            print(f"     {s['file']} not read: no pdftotext here")
            continue
        got = BY[s["by"]](p)
        ok(("Harbor bell" in got) == s["read"], f"{s['by']} {'reads' if s['read'] else 'still cannot read'} {s['file']}", got)
kept = {p.name for p in SAMPLES.iterdir()}
ok(kept == {s["file"] for r in kinds.values() for s in r["samples"]}, "every sample kept is in the table", kept)
ok(not FT.problems(INSTALL), "every format the code names is listed, for each file of code that names it", FT.problems(INSTALL))
toy = TMP / "toy"
(toy / "shared/bin").mkdir(parents=True)
(toy / "shared/bin/kit-new").write_text('#!/usr/bin/env python3\n"""kit-new: reads a .blend file."""\nif p.suffix == ".blend" or name.endswith("plan.docx"):\n    pass\n', encoding="utf-8")
bad = [x for x in FT.problems(toy) if x.startswith("shared/bin/kit-new")]
ok(bad == ["shared/bin/kit-new (line 3) names .blend, a format that isn't listed", "shared/bin/kit-new (line 3) names .docx, and isn't listed under word"], "a command that starts reading a format fails the check", bad)
who, saw = FT.commands(INSTALL), []
COPIES = {("kit-household", "pdf"), ("kit-household", "jpg")}        # a file of yours, kept as it came
for f in [INSTALL / "shared/data/leaves.json"] + sorted((INSTALL / "leaves.d").glob("*.json") if (INSTALL / "leaves.d").is_dir() else []):
    for c, e in json.loads(f.read_text(encoding="utf-8"))["commands"].items():
        for where in [x[0] for x in e.get("files") or []]:
            end = where.rsplit(".", 1)[-1]
            row = next((r for r in kinds.values() if end in r["endings"]), None)
            if row and c.startswith("kit-") and (c, end) not in COPIES and not (f.parent.name == "leaves.d" and end == "pdf") and c not in {x for g in row["make"] for x in who.get(g, [])}:
                saw.append((c, where))
ok(not saw, "every command the tests saw write one is listed as making it", saw)
rc, out, err = run("kit-formats", "files", "ics")
ok(rc == 0 and "read by:" in out and "kit-holds" in out and "vCalendar 1.0 as the oldest; then iCalendar 2.0" in out, "one format, by its ending", out + err)
rc, out, err = run("kit-formats", "files")
ok("contacts: contact cards (.vcf)\n  read by: nothing\n  made by: nothing\n  read in the tests: no sample is kept, so no version is claimed" in out, "a format nothing reads, and a version that can't be read, are said", out + err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails)}")
sys.exit(1 if fails else 0)
