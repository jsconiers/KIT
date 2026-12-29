#!/usr/bin/env python3
"""What the overnight review of 1.9.11 found, a case or more each: a damaged history, list, or cache; two projects' minutes with one name;
a prune that took what wasn't collected; a royalty report that covers part of a month; a return by a role nobody required; and the hour
that comes twice in London. Invented data in throwaway Kits; no network.

Run: python3 tests/test_1912_fixes.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import types

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
fails = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1912-")).resolve()


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(words if isinstance(words, str) else json.dumps(words), encoding="utf-8")
    return p


def kit(name, library=False):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Alex Vale"\nIMPOSTER_ADDRESSES="alex@example.com"\n')
    if library:
        put(k / "memory/context/library.md", f"- **Library root:** `{TMP / name / 'lib'}`\n")
        (TMP / name / "lib/artifacts").mkdir(parents=True)
    return k


def run(k, name, *a):
    e = {x: v for x, v in os.environ.items() if not x.startswith("KIT_")}
    e.update(KIT_DIR=str(k), HOME=str(k.parent), KIT_TODAY="2026-12-29", KIT_NOW="2026-12-29T09:00:00", KIT_COVERAGE_TODAY="2026-12-29", PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=e, timeout=90,
                       stdin=subprocess.DEVNULL, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def module(name, k):
    os.environ["KIT_DIR"] = str(k)
    ld = importlib.machinery.SourceFileLoader("m_" + name.replace("-", "_") + k.parent.name, str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


BAD = '{"sbd": {"payments": {"2026-10": {"yes": 1, "KEEPME": 1},'

# ---- F0113: the coverage history
k = kit("cov", True)
put(TMP / "cov/lib/artifacts/payments/reviews/review-2026-12-02.md",
    "# Review\n\n## Secure by Design\n\n| Principle | Verdict | Notes |\n|---|---|---|\n| Least privilege | Yes | a |\n| Defense in depth | No | b |\n")
hist = put(k / "briefs/coverage-history.json", BAD)
for args in (("--trend",), ("--write",)):
    r = run(k, "kit-coverage", *args)
    ok(r[0] != 0 and hist.read_text() == BAD and "Nothing was changed" in r[2] and not (k / "briefs/coverage.md").exists(), f"kit-coverage {args[0]}: a damaged history stops it, and nothing is written", r)
hist.unlink()
r = run(k, "kit-coverage", "--write")
ok(r[0] == 0 and (k / "briefs/coverage.md").exists(), "with no history yet it goes on", r)

# ---- F0599, F0254, F0197: the same way of reading a damaged file
k = kit("wins", True)
seen = put(k / "memory/.accomplishments-seen.json", '{"keys": ["KEEPME"')
log = put(k / "memory/accomplishments.md", "# Log\n")
put(k / "briefs/kit-release-notes-2026-12-20.md", "from 1.0.0 (abcdef1) to 1.0.1 (abcdef2)\n")
for args in (("collect",), ("mark",)):
    r = run(k, "kit-wins", *args)
    ok(r[0] != 0 and "KEEPME" in seen.read_text() and log.read_text() == "# Log\n", f"kit-wins {args[0]}: a damaged list of what it took stops it", r)
seen.write_text('{"kyes": []}')
r = run(k, "kit-wins", "collect")
ok(r[0] != 0 and seen.read_text() == '{"kyes": []}', "and so does one with no keys in it", r)
seen.unlink()
r = run(k, "kit-wins", "collect")
ok(r[0] == 0 and "added 1" in r[1], "with no list yet it collects", r)

k = kit("imp")
caught = put(k / ".install/state/imposters.json", '[{"address": "KEEPME@example.com"')
mail = put(TMP / "imp/mail.txt", "From: Alex Vale <alexvale@example.com>\nSubject: Quick favor\n\nAre you free? I need gift cards today. Keep this between us.\n")
r = run(k, "kit-imposter", "check", mail)
ok(r[0] != 0 and "KEEPME" in caught.read_text() and "pretending to be you" in r[1] and "Don't answer it" in r[1] and "Nothing was changed" in r[2],
   "kit-imposter: a damaged list is kept, and the warning is still said", r)
r = run(k, "kit-imposter", "seen")
ok(r[0] != 0 and "Nothing caught yet" not in r[1], "kit-imposter seen: it isn't called an empty one", r)
m = module("kit-imposter", k)
m.scan = lambda hours: ([({"address": "alexvale@example.com", "subject": "Hi"}, {"asks": [], "level": "imposter", "why": []})], 1)
import contextlib  # noqa: E402
import io  # noqa: E402
out = io.StringIO()
with contextlib.redirect_stdout(out):
    try:
        rc = m.cmd_brief([])
    except SystemExit as e:
        rc = e
ok(rc == 0 and "alexvale@example.com" in out.getvalue() and "left as it was" in out.getvalue() and "KEEPME" in caught.read_text(), "the brief still warns of it", (rc, out.getvalue()))

k = kit("exp")
put(k / "expiry.json", {"items": [{"name": "Site", "check": "domain", "domain": "example.com", "kind": "domain"}, {"name": "Passport", "expires": "2027-01-10", "kind": "document"}]})
for words in ('{"Site": "2027-0', '{"Site": "soon"}', "[]"):
    put(k / ".install/logs/expiry-cache.json", words)
    got = [run(k, "kit-expiry", *a) for a in ((), ("brief",), ("--check",))]
    ok("Passport" in got[0][1] and "Passport" in got[1][1] and "not looked up yet" in got[0][1] and not any("kit-expiry:" in g[2] for g in got), f"kit-expiry goes on with a cache of {words}", got)

# ---- F0125: minutes with one name in two projects
k = kit("dec", True)
lib = TMP / "dec/lib"
put(k / "memory/context/decisions.md", "- **Folder:** `decisions/` in the library root.\n")
MIN = "# Weekly\n\n## Decisions\n\n- {}\n"
put(lib / "artifacts/alpha/meetings/2026-12-04.md", MIN.format("Adopt a managed message broker as the event platform"))
r = run(k, "kit-decisions", "--write")
put(lib / "artifacts/beta team/meetings/2026-12-04.md", MIN.format("Use mTLS between the gateway and the services"))
r = run(k, "kit-decisions", "--write")
adrs = lambda: sorted(p.name[:8] for p in (lib / "decisions").glob("ADR-*.md"))  # noqa: E731
ok("1 new architectural" in r[1] and "1 already recorded" in r[1] and adrs() == ["ADR-0001", "ADR-0002"], "kit-decisions: the second project's decision is drafted", r)
r = run(k, "kit-decisions", "--write")
ok("0 new architectural" in r[1] and "2 already recorded" in r[1] and len(adrs()) == 2, "and drafted once, in a folder with a space in its name too", r)
for p in (lib / "decisions").glob("ADR-*.md"):          # as an older Kit left them: only the name
    p.write_text(p.read_text().replace("source=artifacts/alpha/meetings/", "source=").replace("source=artifacts/beta team/meetings/", "source="))
r = run(k, "kit-decisions")
ok("already recorded in ADR-0001: Adopt" in r[1] and "already recorded in ADR-0002: Use mTLS" in r[1], "an ADR that recorded a bare name is matched by its project", r)
put(lib / "artifacts/gamma/meetings/2026-12-04.md", MIN.format("Move settlement to an active-active topology"))
r = run(k, "kit-decisions", "--project", "gamma")
ok("1 new architectural" in r[1], "and doesn't stand for a third project's minutes", r)
(lib / "artifacts/alpha/meetings/2026-12-04.md").rename(put(lib / "artifacts/alpha/meetings/old/x", "").parent / "2026-12-04.md")
r = run(k, "kit-decisions", lib / "artifacts/alpha/meetings/old/2026-12-04.md")
ok("already recorded in ADR-0001" in r[1], "minutes that moved within their project are still known", r)

# ---- F0391: what --prune may take
k = kit("pub", True)
lib = TMP / "pub/lib"
SHARING = "- **Kit id:** kit-fixture\n- **Owner role:** solutions architect\n- **Publish:** {}\n- **Classification:** internal.\n- **Default project:** general.\n"
put(k / "memory/context/sharing.md", SHARING.format("decision, lesson, artifact-pointer"))
put(k / "memory/context/knowledge.md", "- **Sharing:** team\n")
for n in ("one", "two"):
    put(k / f"lessons/{n}.md", f"share: team\n# Lesson {n}\n\nCheck the dates.\n")
note = put(k / "memory/decisions/2026-10-01-folders.md", "# Use folders\n\n**Decision:** folders.\n")
put(k / "memory/decisions/2026-10-02-held.md", "project: orion\n# Keep orion\n\n**Decision:** keep.\n")
put(lib / "decisions/ADR-0001-x.md", "# ADR-0001: X\n\n**Decision:** x\n")
put(lib / "CATALOG.md", "# Catalog\n\n| Accession | Title | Type | Status | Project | Location |\n|---|---|---|---|---|---|\n| LIB-1 | A | GDS | draft | p | a.md |\n")
out = TMP / "pub/out"
have = lambda: sorted(p.relative_to(out / "kit-fixture").as_posix() for p in out.rglob("*.json"))  # noqa: E731
pub = lambda *a: run(k, "kit-publish", "--kit-dir", k, "--outbox", out, *a)  # noqa: E731
r = pub()
every = have()
ok(r[0] == 0 and len(every) == 6, "kit-publish: six records to begin with", (r, every))
(k / "lessons/one.md").unlink()
r = pub("--types", "lesson", "--prune")
ok(have() == [x for x in every if x != "lesson/one.json"] and "kept     3 decision records: not a type this run collected" in r[1], "--types lesson --prune takes the lesson that's gone and no decision", (r, have()))
lib.rename(TMP / "pub/away")
note.unlink()
r = pub("--prune")
left = have()
ok("decision/adr-0001-x.json" in left and "artifact-pointer/lib-1.json" in left and "decision/2026-10-01-folders.json" not in left and "couldn't be read" in r[1],
   "with the library out of reach, what came from it stays, and a note of Kit's own that's gone is pruned", (r, left))
(TMP / "pub/away").rename(lib)
(lib / "CATALOG.md").rename(lib / "elsewhere.md")
(lib / "decisions").rename(lib / "adrs")
r = pub("--prune")
ok(have() == left, "nor with the catalog and the decisions folder missing from it", (r, have()))
(lib / "elsewhere.md").rename(lib / "CATALOG.md")
(lib / "adrs").rename(lib / "decisions")
put(k / "memory/context/legal-holds.json", {"orion": {"reason": "a matter"}})
(k / "memory/decisions/2026-10-02-held.md").unlink()
r = pub("--prune")
ok("decision/2026-10-02-held.json" in have() and "under a legal hold" in r[1], "a record under a legal hold stays", (r, have()))
put(k / "memory/context/legal-holds.json", "{")
(k / "lessons/two.md").unlink()
r = pub("--prune")
ok("lesson/two.json" in have() and "is damaged" in r[1], "and when the list of holds can't be read, every record does", (r, have()))
(k / "memory/context/legal-holds.json").unlink()
put(k / "memory/context/sharing.md", SHARING.format("lesson"))
r = pub("--prune")
ok(have() == [x for x in left if not x.startswith("lesson/")], "a type turned off is kept by a plain --prune", (r, have()))
bad = [pub("--off"), pub("--prune", "--off", "--types", "lesson")]
ok(all(x[0] != 0 for x in bad) and len(have()) == 3, "--off is refused without --prune, or with --types", bad)
r = pub("--prune", "--off")
ok(r[0] == 0 and have() == [], "and --prune --off takes it", (r, have()))


class SQL:
    kind = "sql"

    def __init__(self, rows):
        self.rows, self.removed = rows, []

    def scan(self, schemas, kit_id=None):
        return [(v, {"ref": ref}) for ref, v in self.rows.items()], []

    own_refs = lambda self: set(self.rows)  # noqa: E731
    remove_ref = lambda self, ref: self.removed.append(ref)  # noqa: E731
    publish = close = finish = lambda self, *a: None  # noqa: E731
    describe = lambda self: "fake"  # noqa: E731


m = module("kit-publish", k)
sql = SQL({"kit-fixture/lesson/old": {"source": "kit:lessons/old.md"}, "kit-fixture/decision/adr-0009-x": {"source": "library:decisions/ADR-0009-x.md"}})
with contextlib.redirect_stdout(io.StringIO()):
    m.publish_sql(types.SimpleNamespace(dry_run=False, prune=True, types="lesson"), k, m.settings(k), ["lesson"], "kit-fixture", "architect", sql)
ok(sql.removed == ["kit-fixture/lesson/old"], "the SQL way keeps to the same rule", sql.removed)

# ---- F0746: a royalty report that covers part of a month
k = kit("roy")
HEAD = "Royalty Date,Title,Marketplace,Format,Net Units Sold,Royalty,Currency\n"
rows = lambda: {(x["month"], x["format"], x["market"]): x["royalty"] for x in json.loads((k / "author/royalties/ledger.json").read_text())["rows"]}  # noqa: E731
imp = lambda name, words, *a: run(k, "kit-author", "royalties", "import", put(TMP / "roy" / name, words), "--platform", "kdp", *a)  # noqa: E731
imp("all.csv", HEAD + "2026-01-05,The Lamp,Amazon.com,ebook,10,30.00,USD\n2026-01-05,The Lamp,Amazon.co.uk,ebook,2,5.00,GBP\n2026-01-06,The Lamp,Amazon.com,paperback,4,12.00,USD\n2026-02-06,The Lamp,Amazon.com,ebook,1,3.00,USD\n")
r = imp("kenp.csv", HEAD + "2026-01-31,The Lamp,Amazon.com,KENP,900,4.10,USD\n")
ok(r[0] == 0 and len(rows()) == 5 and "Kept, because this report doesn't have them" in r[1] and "2026-01 The Lamp, paperback, Amazon.com: 12.00 USD on 4" in r[1] and "--whole" in r[1],
   "kit-author royalties: a report of page reads leaves the month's sales", (r, rows()))
r = imp("fix.csv", HEAD + "2026-01-05,The  lamp,Amazon.com,ebook,11,33.00,USD\n")
ok(rows()[("2026-01", "ebook", "Amazon.com")] == 33.0 and len(rows()) == 5 and "replaced 1 earlier total(s)" in r[1] and "Replaced:\n  2026-01 The Lamp, ebook, Amazon.com: 30.00 USD on 10" in r[1],
   "a corrected total replaces the one it corrects, and says which", (r, rows()))
r = imp("nomarket.csv", "Royalty Date,Title,Format,Net Units Sold,Royalty,Currency\n2026-01-06,The Lamp,paperback,5,15.00,USD\n")
ok(("2026-01", "paperback", "Amazon.com") not in rows() and rows()[("2026-01", "paperback", "all")] == 15.0, "a report with no marketplace doesn't count the same sales twice", (r, rows()))
r = imp("nomarket.csv", (TMP / "roy/nomarket.csv").read_text(), "--whole")
ok(r[0] == 0 and rows() == {("2026-01", "paperback", "all"): 15.0, ("2026-02", "ebook", "Amazon.com"): 3.0}, "--whole takes the rest of its months, the same file again included", (r, rows()))

# ---- F0949: returned by a role nobody required
k = kit("sign", True)
f = put(TMP / "sign/lib/artifacts/payments/drafts/Payments IA v0.1.md", "# IA\n\n## 1. Purpose\n\nWhy.\n\n## 2. Recovery\n\nThe RTO is 4 hours.\n")
run(k, "kit-signoff", "require", "payments", "CISO delegate", "--write")
run(k, "kit-signoff", "part", "payments", f.name, "--by", "ciso delegate", "--approve-rest", "--write")
run(k, "kit-signoff", "part", "payments", f.name, "--by", "ARB chair", "--approve", "Purpose", "--return", "Recovery", "--why", "say how", "--write")
r = run(k, "kit-signoff", "consent", "--by-section")
ok("To approve together (1 of 2): 1. Purpose" in r[1] and "- 2. Recovery: ARB chair, who isn't on the Required line, returned it for: say how; not a word has changed" in r[1]
   and "Roles: CISO delegate (the ledger's Required line)" in r[1], "a section another role returned is for discussion, and an approval of theirs isn't needed", r)
run(k, "kit-signoff", "part", "payments", f.name, "--by", "ARB chair", "--approve", "Recovery", "--write")
r = run(k, "kit-signoff", "consent", "--by-section")
ok("To approve together (2 of 2)" in r[1], "and once that role approves it, it's back on the list", r)

# ---- item 197: the hour that comes twice, and the one that's skipped
import kit_ics  # noqa: E402
UTC = dt.timezone.utc


def zone(name, std, day, spring, autumn):
    sign = lambda h: f"{'-' if h < 0 else '+'}{abs(h):02d}00"  # noqa: E731
    part = lambda kind, w, frm, to: {"_kind": kind, "DTSTART": f"2007{w[0]}", "RRULE": f"FREQ=YEARLY;{w[1]}", "TZOFFSETFROM": sign(frm), "TZOFFSETTO": sign(to)}  # noqa: E731
    return kit_ics.RuleZone(name, [part("DAYLIGHT", spring, std, day), part("STANDARD", autumn, day, std)])


EU = lambda s: ((f"0325T{s + 1:02d}0000", "BYMONTH=3;BYDAY=-1SU"), (f"1028T{s + 2:02d}0000", "BYMONTH=10;BYDAY=-1SU"))  # noqa: E731
US = (("0311T020000", "BYMONTH=3;BYDAY=2SU"), ("1104T020000", "BYMONTH=11;BYDAY=1SU"))
ZONES = {"Europe/London": (0, 1, *EU(0)), "Europe/Paris": (1, 2, *EU(1)), "Europe/Berlin": (1, 2, *EU(1)), "America/New_York": (-5, -4, *US), "America/Los_Angeles": (-8, -7, *US),
         "Australia/Sydney": (10, 11, ("1028T020000", "BYMONTH=10;BYDAY=1SU"), ("0325T030000", "BYMONTH=4;BYDAY=1SU")),
         "Pacific/Auckland": (12, 13, ("0930T020000", "BYMONTH=9;BYDAY=-1SU"), ("0401T030000", "BYMONTH=4;BYDAY=1SU"))}
at = lambda z, *u: dt.datetime(*u, tzinfo=UTC).astimezone(ZZ[z])  # noqa: E731
ZZ = {n: zone(n, *v) for n, v in ZONES.items()}
for n, u, want in (("Europe/London", (2026, 10, 25, 0, 30), "01:30 +0100 0"), ("Europe/London", (2026, 10, 25, 1, 30), "01:30 +0000 1"), ("Europe/London", (2026, 10, 25, 2, 0), "02:00 +0000 0"),
                   ("Europe/Paris", (2026, 10, 25, 1, 30), "02:30 +0100 1"), ("Europe/Berlin", (2026, 3, 29, 1, 0), "03:00 +0200 0"), ("America/New_York", (2026, 11, 1, 6, 30), "01:30 -0500 1"),
                   ("Australia/Sydney", (2027, 4, 3, 16, 30), "02:30 +1000 1"), ("Australia/Sydney", (2027, 4, 3, 15, 30), "02:30 +1100 0")):
    got = at(n, *u)
    ok(f"{got:%H:%M %z} {got.fold}" == want and got.astimezone(UTC) == dt.datetime(*u, tzinfo=UTC), f"{n}: {u} is {want}, and goes back to the same moment", (f"{got:%H:%M %z}", got.fold))
try:
    import zoneinfo
    known = {n: zoneinfo.ZoneInfo(n) for n in ZONES}
except Exception:  # noqa: BLE001 - Python 3.8, or a computer with no zone data: the cases above stand alone
    known = {}
off = []
for n, z in known.items():
    if n in ("Australia/Sydney", "Pacific/Auckland"):
        first = dt.datetime(2009, 1, 1, tzinfo=UTC)          # their rules since 2008
    else:
        first = dt.datetime(2008, 1, 1, tzinfo=UTC)
    for i in range(0, 366 * 48 * 3):
        u = first + dt.timedelta(days=365 * 17) + dt.timedelta(minutes=30 * i)
        a, b = u.astimezone(ZZ[n]), u.astimezone(z)
        w = u.replace(tzinfo=None)
        if (a.replace(tzinfo=None), a.fold, a.utcoffset()) != (b.replace(tzinfo=None), b.fold, b.utcoffset()) or any(
                w.replace(tzinfo=ZZ[n], fold=fo).utcoffset() != w.replace(tzinfo=z, fold=fo).utcoffset() for fo in (0, 1)):
            off.append((n, u, a, b))
ok(not off, f"every half hour of three years, each way, is as Python's own zones have it ({len(known)} zones)", off[:3])

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n1.9.12's fixes: {'all passed' if not fails else str(len(fails)) + ' failed: ' + '; '.join(fails)}")
sys.exit(1 if fails else 0)
