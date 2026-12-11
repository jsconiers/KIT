#!/usr/bin/env python3
"""Tests kit-coverage --trend, Secure by Design month by month (1.8.17): a score per design per month from every dated
review note (yes plus half of partial, over the answers), a month without a new review keeping the last score, the
change since the month before, the portfolio's average, other reviewers' copies not counted, this month kept in
briefs/coverage-history.json so a replaced note doesn't lose a month, --months, --project, --json, and the library
left untouched. Synthetic notes only.

  python3 tests/test_coverage_trend.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-coverage"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-coverage-trend-"))
kit, lib = tmp / "kit", tmp / "lib"
(kit / "memory/context").mkdir(parents=True)
(kit / "memory/context/library.md").write_text(f"- **Library root:** `{lib.as_posix()}`.\n")
art = lib / "artifacts"
for d in ("payments-hub/reviews", "ledger/reviews", "empty/reviews"):
    (art / d).mkdir(parents=True)


def note(path, answers):
    rows = "\n".join(f"| {i + 1} | Question {i + 1} | {a} | |" for i, a in enumerate(answers))
    path.write_text("# Review\n\n## Secure by Design\n\n| # | Question (short) | Answer | Evidence |\n"
                    f"|---|---|---|---|\n{rows}\n")


# payments-hub: Sep 50%, Oct none (kept), Nov 75%, Dec 100%. Two notes in Nov: the later one counts.
note(art / "payments-hub/reviews/payments-hub-gds-review-v1-2026-09-12.md", ["yes", "no", "partial", "partial"])
note(art / "payments-hub/reviews/payments-hub-gds-review-v2-2026-11-03.md", ["yes", "no", "no", "no"])
note(art / "payments-hub/reviews/payments-hub-gds-review-v3-2026-11-20.md", ["yes", "yes", "partial", "partial"])
note(art / "payments-hub/reviews/payments-hub-gds-review-v4-2026-12-02.md", ["yes", "yes", "yes", "yes"])
# The standards checker's copy is never read as the reviewer's answers.
note(art / "payments-hub/reviews/payments-hub-standards-check-v9-2026-12-05.md", ["no", "no", "no", "no"])
# ledger: 50% in Nov, 25% in Dec.
note(art / "ledger/reviews/ledger-review-v1-2026-11-15.md", ["yes", "no"])
note(art / "ledger/reviews/ledger-review-v2-2026-12-01.md", ["partial", "no"])
before = {p: p.read_bytes() for p in art.rglob("*.md")}

env = dict(os.environ, KIT_DIR=str(kit), KIT_COVERAGE_TODAY="2026-12-10", PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=env,
                       timeout=120, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


rc, out, err = run("--trend", "--months", "4", "--json")
t = json.loads(out) if rc == 0 else {}
ok(t.get("months") == ["2026-09", "2026-10", "2026-11", "2026-12"], "the last four months", (rc, err, out[:300]))
rows = {r["design"]: r for r in t.get("designs", [])}
ph = [m["score"] for m in rows.get("payments-hub", {}).get("months", [])]
ok(ph == [50, 50, 75, 100], "a score a month, the last one kept when there's no new review", ph)
ok([m["new_review"] for m in rows["payments-hub"]["months"]] == [True, False, True, True], "new reviews marked",
   rows["payments-hub"]["months"])
ok([m["score"] for m in rows.get("ledger", {}).get("months", [])] == [None, None, 50, 25], "before the first review: none",
   rows.get("ledger"))
ok("empty" not in rows, "a design with no review left out", list(rows))
ok([p["score"] for p in t["portfolio"]] == [50, 50, 62, 62], "the portfolio's average", t["portfolio"])
hist = json.loads((kit / "briefs/coverage-history.json").read_text())
ok(hist["sbd"]["payments-hub"]["2026-12"] == {"yes": 4, "partial": 0, "no": 0}
   and hist["sbd"]["ledger"]["2026-12"] == {"yes": 0, "partial": 1, "no": 1}, "this month kept in Kit's briefs folder",
   hist)
rc, out, _ = run("--trend", "--months", "4")
ok("| payments-hub | 50%* | 50% | 75%* | 100%* | up 25 |" in out and "| ledger | — | — | 50%* | 25%* | down 25 |" in out
   and "Down since the month before: ledger." in out, "the table", out)

# A note replaced later: the history keeps the month.
(art / "ledger/reviews/ledger-review-v2-2026-12-01.md").unlink()
note(art / "ledger/reviews/ledger-review-v3-2027-01-04.md", ["yes", "yes"])
env["KIT_COVERAGE_TODAY"] = "2027-01-10"
rc, out, _ = run("--trend", "--months", "3", "--json")
led = {r["design"]: r for r in json.loads(out)["designs"]}["ledger"]["months"]
ok([m["score"] for m in led] == [50, 25, 100] and led[1]["new_review"] is False, "the history fills a replaced note's month",
   led)
rc, out, _ = run("--trend", "--project", "ledger", "--json")
ok([r["design"] for r in json.loads(out)["designs"]] == ["ledger"], "--project", out[:300])
ok(all(p.read_bytes() == b for p, b in before.items() if p.exists()), "the library's notes left as they were")
rc, out, _ = run("--trend")
ok(rc == 0 and len(out.split("\n")[6].split("|")) == 10, "six months by default", out)

shutil.rmtree(tmp, ignore_errors=True)
print(f"\nkit-coverage --trend tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
