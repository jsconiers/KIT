#!/usr/bin/env python3
"""Tests kit-meetprep --reviews, review-invite readiness (1.8.17): review meetings in the next N days found on the
calendar (kitmail's or kitcal's events), matched to their project by name, with the draft's readiness score, its
sign-offs, and its cover check; meetings that aren't reviews, are declined, or are too far out left out; --brief
naming only the reviews that aren't ready, with [work] and no addresses; --json-out; the readiness section in a
meeting's prep pack; and the real tools on a project with no review yet. Synthetic projects and calendars only.

  python3 tests/test_review_readiness.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as fx  # noqa: E402

fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1200]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-review-ready-"))
kit, lib = tmp / "kit", tmp / "lib"
(kit / "memory/context").mkdir(parents=True)
(kit / "briefs").mkdir()
(kit / "memory/context/library.md").write_text(f"**Library root:** `{lib.as_posix()}`\n")
for p in ("payments-hub/drafts", "ledger-modernization/drafts", "fresh-start/drafts"):
    (lib / "artifacts" / p).mkdir(parents=True)

# A copy of kit-meetprep beside stand-in tools, so each project's readiness is known.
sh = tmp / "shared"
(sh / "bin").mkdir(parents=True)
shutil.copy(REPO / "shared/bin/kit-meetprep", sh / "bin/kit-meetprep")
shutil.copy(REPO / "shared/kit_daily.py", sh / "kit_daily.py")
kitbase.base(sh)
shutil.copy(REPO / "shared/kit_apps.py", sh / "kit_apps.py")
STUBS = {
    "kit-review-loop": r'''
import json, pathlib, sys
proj = pathlib.Path(sys.argv[2]).name
draft = str(pathlib.Path(sys.argv[2]) / "drafts" / ("Payments hub GDS v0.3.docx" if proj == "payments-hub" else "Ledger IA v1.0.docx"))
r = {"payments-hub": {"score": 62, "verdict": "not ready", "headline": "Not ready: 62/100 (2 must fix)"},
     "ledger-modernization": {"score": 91, "verdict": "ready", "headline": "Ready for ARB: 91/100"}}.get(proj)
print(json.dumps(dict(r, draft=draft)) if r else "")
''',
    "kit-signoff": r'''
import json, pathlib, sys
proj = pathlib.Path(sys.argv[2]).name
docs = {"payments-hub": [{"document": "Payments hub GDS", "latest": "0.3", "approved": False,
                          "approved_latest_by": ["domain owner"], "still_needed": ["CISO delegate"],
                          "latest_edited_since_approval": False}],
        "ledger-modernization": [{"document": "Ledger IA", "latest": "1.0", "approved": True,
                                  "approved_latest_by": ["ARB chair"], "still_needed": [],
                                  "latest_edited_since_approval": False}]}.get(proj, [])
print(json.dumps({"project": proj, "required": [], "documents": docs}))
''',
    "kit-cover": r'''
import json, sys
f = sys.argv[1]
print(json.dumps({"file": f, "fail": ["version: the cover says 0.2; the file name says 0.3"] if "Payments" in f else [],
                  "warn": [], "ok": [], "info": []}))
''',
}
for name, code in STUBS.items():
    (sh / "bin" / name).write_text("#!/usr/bin/env python3\n" + code)
fx.docx(lib / "artifacts/payments-hub/drafts/Payments hub GDS v0.3.docx", [("title", "Payments hub GDS")])
fx.docx(lib / "artifacts/ledger-modernization/drafts/Ledger IA v1.0.docx", [("title", "Ledger IA")])

NOW = dt.datetime(2026, 12, 11, 8, 0)
cal = tmp / "cal.json"


def ev(subject, day, hour=10, **kw):
    s = NOW.replace(hour=hour) + dt.timedelta(days=day)
    return dict({"subject": subject, "start": s.isoformat(), "end": (s + dt.timedelta(hours=1)).isoformat(),
                 "has_attendees": True, "my_response": "accepted"}, **kw)


cal.write_text(json.dumps([
    ev("ARB review: Payments hub GDS (sam@example.com)", 6),
    ev("Ledger modernization design review", 3, hour=14),
    ev("Architecture review board: Mystery platform", 2),
    ev("Payments hub weekly sync", 1),                                # not a review
    ev("Design review: Payments hub", 4, my_response="declined"),     # declined
    ev("ARB review: Payments hub GDS", 20),                           # too far out
]))
env = dict(os.environ, KIT_DIR=str(kit), KIT_NOW=NOW.isoformat(), KIT_TODAY=NOW.date().isoformat(), PYTHONUTF8="1")


def run(tool, *a, extra=None):
    r = subprocess.run([sys.executable, str(tool), *map(str, a)], capture_output=True, text=True,
                       env=dict(env, **(extra or {})), timeout=180, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


MP = sh / "bin/kit-meetprep"
rc, out, err = run(MP, "--reviews", "--json", cal, "--json-out")
res = json.loads(out) if rc == 0 and out.strip() else {}
recs = res.get("reviews", [])
ok([r["title"][:24] for r in recs] == ["Architecture review boar", "Ledger modernization des",
                                      "ARB review: Payments hub"], "the reviews in the next 14 days, in order",
   (rc, err, recs))
by = {r["project"]: r for r in recs}
ok(None in by and by[None]["title"].startswith("Architecture review board"), "a review with no project matched", recs)
ph = by.get("payments-hub", {}).get("readiness", {})
ok(ph.get("score") == 62 and ph.get("ready") is False and ph.get("signoff", {}).get("still_needed") == ["CISO delegate"]
   and ph.get("cover", {}).get("fail") == 1, "a project that isn't ready: score, sign-off, cover", ph)
ld = by.get("ledger-modernization", {}).get("readiness", {})
ok(ld.get("ready") is True and ld.get("signoff", {}).get("approved") is True, "a project that is ready", ld)
ok("sam@example.com" not in out and "[address]" in out, "addresses masked", out[:400])
rc, out, _ = run(MP, "--reviews", "--json", cal)
ok("Review readiness: 3 review meetings in the next 14 days" in out and "Not ready: 62/100 (2 must fix)" in out
   and "still needed: CISO delegate" in out and "cover: 1 to fix" in out and "Ready for ARB: 91/100" in out
   and "Name the project in the invite" in out and "Thu 17-Dec 10:00 (in 6 days)" in out, "the report", out)
rc, out, _ = run(MP, "--reviews", "--json", cal, "--brief")
ok(out.startswith("[work] Reviews coming up that aren't ready") and "Payments hub" in out and "Ledger" not in out
   and "Mystery" not in out and out.count("[work]") == 2, "--brief: only what isn't ready", out)
rc, out, _ = run(MP, "--reviews", "--json", cal, "--days", "3")
ok("2 review meetings in the next 3 days" in out, "--days", out)
# ---- the review board's calendar (1.8.49)
(sh / "bin/kit-review-loop").write_text("#!/usr/bin/env python3\n" + STUBS["kit-review-loop"].replace(
    '"headline": "Not ready: 62/100 (2 must fix)"}', '"headline": "Not ready: 62/100 (2 must fix)", "open": {"must fix": 2, "should fix": 4, "nit": 9}, '
    '"missing": ["threat model"], "stale": [], "notes": {"reviewer": "x"}}').replace(
    '"headline": "Ready for ARB: 91/100"}', '"headline": "Ready for ARB: 91/100", "open": {"must fix": 0, "should fix": 0, "nit": 1}, "missing": [], '
    '"stale": [], "notes": {"reviewer": "x"}}'))
(lib / "artifacts/fresh-start/drafts/Fresh GDS v0.1.docx").write_bytes((lib / "artifacts/ledger-modernization/drafts/Ledger IA v1.0.docx").read_bytes())
boards = tmp / "boards.json"
boards.write_text(json.dumps([ev("Architecture review board", 7), ev("Architecture review board", 21), ev("Lunch", 8)]))
(kit / "memory/context/board-dates.md").write_text("# Board\n\n- 15-Jan-2027 Architecture review board; papers 13-Jan-2027\n")
rc, out, err = run(MP, "--board", "--json", boards, "--json-out")
got = json.loads(out) if out.startswith("{") else {}
ok([(b["date"], b["papers"]) for b in got.get("boards", [])] == [("2026-12-18", "2026-12-11"), ("2027-01-01", "2026-12-25"), ("2027-01-15", "2027-01-13")],
   "the dates, from the calendar and the file, and when papers are due", (got.get("boards"), err))
rows = {r["project"]: r for r in got.get("drafts", [])}
ok(rows["ledger-modernization"]["board"] == "2026-12-18" and rows["ledger-modernization"]["need"] == 0, "a ready draft makes the next one", rows)
ph = rows["payments-hub"]
ok(ph["need"] == 6.25 and ph["ready_by"] == "2026-12-22" and ph["board"] == "2027-01-01", "the time left, from what the review found", ph)
ok(any("sign-off from CISO delegate" in w for w in ph["blocking"]) and "2 must fix" in ph["blocking"], "what's blocking it", ph)
ok(rows["fresh-start"]["blocking"][0] == "its first review", "one nobody has reviewed", rows["fresh-start"])
rc, out, err = run(MP, "--board", "--json", boards)
ok("payments-hub can't make this one" in out and "ready now" in out and "start by" in out, "the page", out + err)
(kit / "memory/context/board-dates.md").unlink()
rc, out, err = run(MP, "--board", "--json", boards, "--weeks", "1")
ok(out.count("Architecture review board") == 1, "--weeks", out)
quiet = tmp / "quiet.json"
quiet.write_text(json.dumps([ev("Ledger modernization design review", 3)]))
rc, out, _ = run(MP, "--reviews", "--json", quiet, "--brief")
ok(rc == 0 and out == "", "--brief says nothing when every review is ready", out)

# kitcal's events (title, attendees count), when no file is given.
if os.name != "nt":
    binp = tmp / "path"
    binp.mkdir()
    kc = binp / "kitcal"
    kc.write_text("#!/bin/sh\ncat " + str(tmp / "kitcal.json") + "\n")
    kc.chmod(0o755)
    s = NOW.replace(hour=11) + dt.timedelta(days=2)
    (tmp / "kitcal.json").write_text(json.dumps([{"title": "GDS review: Payments hub", "start": s.isoformat(),
                                                  "end": (s + dt.timedelta(hours=1)).isoformat(), "attendees": 5}]))
    rc, out, err = run(MP, "--reviews", "--json-out", extra={"PATH": f"{binp}{os.pathsep}{os.environ['PATH']}"})
    r2 = json.loads(out)["reviews"] if out.strip() else []
    ok(len(r2) == 1 and r2[0]["project"] == "payments-hub" and "kitcal" in json.loads(out)["note"],
       "kitcal's calendar when no file is given", (out, err))

# The prep pack for a review meeting carries the readiness.
pk = tmp / "pack.json"
pk.write_text(json.dumps([ev("ARB review: Payments hub GDS", 0, hour=9)]))
rc, out, err = run(MP, "--json", pk, "--minutes", "120")
packs = list((kit / "briefs/meetprep").glob("*.md"))
txt = packs[0].read_text() if packs else ""
ok("## Review readiness (payments-hub)" in txt and "- Not ready: 62/100 (2 must fix)" in txt
   and "still needed: CISO delegate" in txt, "the meeting's prep pack", (out, err, txt))

# The real tools, on a project with a draft and no review yet.
rc, out, err = run(REPO / "shared/bin/kit-meetprep", "--reviews", "--json-out", "--json", cal)
real = {r["project"]: r for r in json.loads(out)["reviews"]} if out.strip() else {}
rr = real.get("payments-hub", {}).get("readiness", {})
ok(rr.get("ready") is False and (rr.get("headline") or "").startswith("Not ready") and rr.get("cover") is not None,
   "the real tools: not ready before the first review, cover checked", (rr, err))

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nreview readiness tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
