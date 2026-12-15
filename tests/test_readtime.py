#!/usr/bin/env python3
"""Tests for kit-readtime (1.8.31): reading time and level for the whole document and each section of a Word and a
Markdown file, tables counted toward the time and left out of the level, an executive summary past a page flagged,
a section far denser than the rest flagged (and none when the sections read alike), the settings, --json, --write,
and the exit status. Synthetic documents only.

  python3 tests/test_readtime.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-readtime"
sys.path.insert(0, str(REPO / "tests"))
import docfixtures  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-readtime-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)


def run(*a, **env):
    e = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-15", PYTHONDONTWRITEBYTECODE="1", **env)
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=e, timeout=120)
    return r.returncode, r.stdout + r.stderr


plain = "We move the payments service to the new cluster. The team tests it first. Then we switch the traffic. "
dense = ("The asynchronous reconciliation architecture necessitates comprehensive idempotency guarantees across "
         "heterogeneous distributed persistence infrastructures, notwithstanding intermittent transactional "
         "inconsistencies attributable to eventual consistency characteristics, operational observability "
         "limitations, and organizational accountability ambiguities. ")
doc = TMP / "payments-gds.docx"
docfixtures.docx(doc, [("title", "Payments upgrade design"),
                       ("h1", "Executive summary"), ("p", plain * 20),
                       ("h1", "Background"), ("p", plain * 6),
                       ("h1", "Design"), ("p", plain * 8), ("table", [["Component", "Owner"], ["Gateway", "Platform team"]]),
                       ("h1", "Rollout"), ("p", plain * 7),
                       ("h1", "Data flows"), ("p", dense * 4)])
rc, out = run(doc)
ok(rc == 1 and out.startswith("Reading time and level: payments-gds.docx\n") and "The whole document:" in out
   and "words a minute; grade" in out, "the whole document's time and level", out)
lines = {ln.split()[0]: ln for ln in out.splitlines() if ln.startswith("  ") and ln.split()}
ok("Executive summary" in out and "Background" in out and "Data flows" in out and "Design" in out,
   "a row for each section", out)
summary_row = next(ln for ln in out.splitlines() if ln.strip().startswith("Executive summary"))
n = len(plain.split()) * 20
secs = round(n / 230 * 60)
ok(f" {n} " in summary_row and f"{secs // 60}m {secs % 60:02d}s" in summary_row,
   "a section's words and time (230 a minute)", summary_row)
ok("runs past a page" not in out, f"a {n}-word summary isn't past a page", out)
ok("\"Data flows\" is far denser than the rest: grade" in out and "words a sentence" in out
   and "\"Background\" is far denser" not in out, "the dense section is flagged, the others aren't", out)
rc, out = run(doc, "--page", "300")
ok(f"- The executive summary runs past a page: {n} words, about {n / 300:.1f} pages (a page is 300 words)" in out,
   "a summary past a page is flagged (--page)", out)
rc, out = run(doc, READTIME_PAGE_WORDS="300", READTIME_WPM="120")
ok(f"about {n / 300:.1f} pages (a page is 300 words)" in out and "at 120 words a minute" in out, "the settings", out)
rc, out = run(doc, "--json")
data = json.loads(out.split("\n", 0)[0]) if out.strip().startswith("[") else []
design = next((s for s in data[0]["sections"] if s["section"] == "Design"), {}) if data else {}
ok(data and design.get("words") == len(plain.split()) * 8 + 5 and design.get("prose_words") == len(plain.split()) * 8
   and data[0]["flags"],
   "--json: a table's words count toward the time, not the level", design)
easy = TMP / "notes.md"
easy.write_text("# Notes\n\n## One\n\n" + plain * 5 + "\n\n## Two\n\n" + plain * 5 + "\n\n## Three\n\n" + plain * 6 + "\n")
rc, out = run(easy)
ok(rc == 0 and "Nothing flagged." in out and "One" in out and "Three" in out, "sections that read alike: nothing flagged",
   out)
rc, out = run(easy, "--write")
saved = KIT / "briefs/readtime/2026-12-15-notes.md"
ok(rc == 0 and saved.exists() and "Reading time and level: notes.md" in saved.read_text(), "--write saves the report", out)
rc, out = run(TMP / "missing.docx")
ok(rc == 2 and "isn't there" in out, "a file that isn't there: exit 2", out)
bad = TMP / "broken.docx"
bad.write_bytes(b"not a zip")
rc, out = run(bad, easy)
ok(rc == 2 and "broken.docx can't be read" in out and "Reading time and level: notes.md" in out,
   "a file that can't be read is reported, and the others still are", out)
rc, out = run(easy, "--wpm", "0")
ok(rc == 2 and "above zero" in out, "bad numbers are refused", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-readtime tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
