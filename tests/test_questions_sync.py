#!/usr/bin/env python3
"""Tests kit-questions sync, questions in lockstep (1.8.17): the tracker, the drafts' open-questions sections, and the
open-questions document compared; a question open in the tracker that a place leaves out, one answered but still
listed, one listed but not tracked, one worded differently (a warning, or counted with --strict); matching by Q-ID
whatever its padding, by the same words, or reworded; the latest draft picked from drafts/; Word files; --json;
exit codes; nothing written. Synthetic project only.

  python3 tests/test_questions_sync.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as F  # noqa: E402

TOOL = REPO / "shared/bin/kit-questions"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-questions-sync-"))
KIT, LIB = TMP / "kit", TMP / "library"
PROJ = LIB / "artifacts/payments-hub"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONUTF8="1")


def run(*a):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=ENV, timeout=120,
                       encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


HEAD = ("| Q-ID | Question | Source | Owner role | Asked | Due | Status | Answer | Answer source | Answer goes to | "
        "Answered by (role) | Answered |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")


def tracker(rows):
    (PROJ / "questions.md").write_text("# Open questions: payments-hub\n\n## Questions\n\n" + HEAD + "".join(
        f"| {i} | {q} | GDS v0.3 | SRE |  |  | {st} | {ans} |  |  |  | {when} |\n" for i, q, st, ans, when in rows))


tracker([("Q-001", "Which region hosts disaster recovery?", "open", "", ""),
         ("Q-002", "Is the HSM shared with the card platform?", "asked", "", ""),
         ("Q-003", "What is the peak transaction rate?", "answered", "1,200 a second", "08-Dec-2026"),
         ("Q-004", "Who owns the batch scheduler?", "open", "", "")])
# The older draft is ignored; the latest GDS's section 7 lists Q-1 (by ID, unpadded), the HSM question reworded,
# the answered Q-003, and a question nobody tracked; Q-004 is missing.
(PROJ / "drafts/Payments hub GDS v0.2.md").write_text("# GDS\n\n## 7 Open questions\n\n1. Anything?\n")
(PROJ / "drafts/Payments hub GDS v0.3.md").write_text(
    "# Payments hub GDS\n\n## 6 Deployment\n\nText.\n\n## 7 Open questions\n\n"
    "1. Q-1: Which region hosts disaster recovery? (SRE)\n"
    "2. Is the HSM shared with the card platform today? (Security)\n"
    "3. What is the peak transaction rate? (Product)\n"
    "4. Do we need a second message broker? (SRE)\n\n## 8 Appendix\n\nNone.\n")
# The open-questions document (Word) has every open question, worded as tracked.
F.docx(PROJ / "Payments hub open questions v2.docx", [
    ("title", "Payments hub: open questions"), ("h1", "Open questions"),
    ("table", [["Q-ID", "Question", "Owner"], ["Q-001", "Which region hosts disaster recovery?", "SRE"],
               ["Q-002", "Is the HSM shared with the card platform?", "Security"],
               ["Q-004", "Who owns the batch scheduler?", "Platform"]])])
# An IA with no open-questions section isn't compared (it would list every open question as missing).
(PROJ / "drafts/Payments hub IA v1.0.md").write_text("# Payments hub IA\n\n## 1 Purpose\n\nWhy.\n")
before = {p: p.read_bytes() for p in PROJ.rglob("*") if p.is_file()}

rc, out, err = run("sync", "--project", "payments-hub", "--json")
res = json.loads(out) if out.strip() else {}
oos = [(f["kind"], f.get("id"), f["where"].split()[1]) for f in res.get("out_of_step", [])]
ok(rc == 1 and [p["file"].endswith(n) for p, n in zip(res.get("places", []), ("GDS v0.3.md",
                                                                             "open questions v2.docx"))] == [True, True],
   "the latest draft and the open-questions document, exit 1 out of step", (rc, err, res.get("places")))
ok(("still listed", "Q-003", "draft") in oos, "answered in the tracker, still listed in the draft", oos)
ok(("missing", "Q-004", "draft") in oos and not any(k == "missing" and w == "open-questions" for k, _, w in oos),
   "open in the tracker, left out of the draft; the document has every open one", oos)
ok(any(k == "untracked" and "second message broker" in f["text"] for (k, _, _), f in zip(oos, res["out_of_step"])),
   "listed but not tracked, with the extract command", res.get("out_of_step"))
ok([w["id"] for w in res.get("warnings", [])] == ["Q-002"] and not any(i == "Q-001" for _, i, _ in oos),
   "Q-1 matched to Q-001; the HSM question worded differently, a warning", (res.get("warnings"), oos))
rc, out, _ = run("sync", "--project", "payments-hub")
ok(res.get("not_compared", [""])[0].endswith("IA v1.0.md") and not any("IA v1.0" in f["where"] for f in
                                                                       res.get("out_of_step", [])),
   "a draft with no open-questions section isn't compared", res.get("not_compared"))
ok("the draft Payments hub IA v1.0.md: no open-questions section, so not compared" in out and
   "Questions in lockstep: payments-hub" in out and "the tracker (questions.md): 4 questions, 3 open or asked" in out
   and "Q-003 is answered in the tracker (08-Dec-2026) but still listed as open in the draft Payments hub GDS v0.3.md"
   in out and "Out of step: bring them together before the build." in out, "the report", out)
ok(all(p.read_bytes() == b for p, b in before.items()), "nothing written")

# In step, then --strict.
(PROJ / "drafts/Payments hub GDS v0.3.md").write_text(
    "# Payments hub GDS\n\n## 7 Open questions\n\n1. Which region hosts disaster recovery?\n"
    "2. Is the HSM shared with the card platform today?\n3. Who owns the batch scheduler?\n")
rc, out, _ = run("sync", "--project", "payments-hub")
ok(rc == 0 and "In step." in out and "Worded differently (1)" in out, "in step, with a wording warning", out)
rc, out, _ = run("sync", "--project", "payments-hub", "--strict")
ok(rc == 1 and "(counted, --strict)" in out, "--strict counts the wording", out)
rc, out, _ = run("sync", "--project", "payments-hub", "--draft", PROJ / "drafts/Payments hub GDS v0.2.md", "--json")
r2 = json.loads(out)
ok(len(r2["places"]) == 2 and r2["places"][0]["file"].endswith("GDS v0.2.md"), "--draft picks the draft", r2["places"])
(PROJ / "questions.md").unlink()
rc, _, err = run("sync", "--project", "payments-hub")
ok(rc == 1 and "no tracker yet" in err, "no tracker", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-questions sync tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
