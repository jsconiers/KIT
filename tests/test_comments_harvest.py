#!/usr/bin/env python3
"""Tests kit-comments harvest, the comment harvester (1.8.17): every thread in a project's latest documents gathered
into PROJECT/comments.md, by initials, with the text it's on and its replies; states new, open, replied, resolved,
and gone across harvests; the owner's Decision and Reply kept; older versions and archive folders left out; FILE to
limit it; the preview writing nothing; --json. Synthetic documents only.

  python3 tests/test_comments_harvest.py
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
import docfixtures as F  # noqa: E402

TOOL = REPO / "shared/bin/kit-comments"
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


NSD = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
       'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml"')


def word_doc(path, comments):
    """COMMENTS: [(id, author, text, on, done, parent id or None)]."""
    body, cms, ext = [], [], []
    for i, author, text, on, done, parent in comments:
        if on:
            body.append(f'<w:p><w:commentRangeStart w:id="{i}"/><w:r><w:t>{on}</w:t></w:r><w:commentRangeEnd '
                        f'w:id="{i}"/><w:r><w:commentReference w:id="{i}"/></w:r></w:p>')
        cms.append(f'<w:comment w:id="{i}" w:author="{author}" w:date="2026-12-0{i + 1}T10:00:00Z"><w:p '
                   f'w14:paraId="0A00000{i}"><w:r><w:t>{text}</w:t></w:r></w:p></w:comment>')
        par = f' w15:paraIdParent="0A00000{parent}"' if parent is not None else ""
        ext.append(f'<w15:commentEx w15:paraId="0A00000{i}"{par} w15:done="{1 if done else 0}"/>')
    parts = {"word/comments.xml": f'<?xml version="1.0"?><w:comments {NSD}>{"".join(cms)}</w:comments>',
             "word/commentsExtended.xml": f'<?xml version="1.0"?><w15:commentsEx {NSD}>{"".join(ext)}'
                                          '</w15:commentsEx>'}
    return F.docx(path, [], comments=parts, raw_body="".join(body) or "<w:p/>")


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-comments-harvest-"))
KIT, LIB = TMP / "kit", TMP / "library"
PROJ = LIB / "artifacts/payments-hub"
(KIT / "memory/context").mkdir(parents=True)
(PROJ / "drafts").mkdir(parents=True)
(PROJ / "archive").mkdir()
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB.as_posix()}`\n")
ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONUTF8="1")


def run(*a, today="2026-12-10"):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True,
                       env=dict(ENV, KIT_TODAY=today), timeout=120, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


# v1.2 (older) and v1.3 (latest) of the IA, a copy in archive/, and the GDS.
word_doc(PROJ / "drafts/Payments hub IA v1.2.docx", [(0, "Sam Patel", "Old comment", "Old text", False, None)])
word_doc(PROJ / "drafts/Payments hub IA v1.3.docx", [
    (0, "Sam Patel", "Which host is retired?", "Retire the legacy host.", False, None),
    (1, "Patel, Sam", "And the DR site?", "DR runs in the second region.", False, None),
    (2, "Lee Chen", "The transfer host, per 3.1.", "", False, 1),
    (3, "Ana Ruiz", "RPO looks too long.", "RPO is 4 hours.", True, None),
    (4, "Ana Ruiz", "Spell out PCI.", "PCI scope", False, None)])
word_doc(PROJ / "archive/Payments hub IA v1.0.docx", [(0, "Old Reviewer", "Archived", "x", False, None)])
word_doc(PROJ / "drafts/Payments hub GDS v0.2.docx", [(0, "Ana Ruiz", "Name the queue product.", "A queue", False, None)])

rc, out, err = run("harvest", "payments-hub")
ok(rc == 0 and "5 threads from 2 documents: 4 new, 1 resolved" in out and "nothing written" in out
   and not (PROJ / "comments.md").exists(), "the preview: the latest versions only, nothing written", (out, err))
rc, out, err = run("harvest", "payments-hub", "--json")
rows = {r["Comment"]: r for r in json.loads(out)["rows"]}
ok(set(rows) == {"Which host is retired?", "And the DR site?", "RPO looks too long.", "Spell out PCI.",
                "Name the queue product."},
   "threads, replies under them, nothing from older versions or archive/", list(rows))
dr = rows["And the DR site?"]
ok(dr["By"] == "SP" and dr["Replies"] == "LC: The transfer host, per 3.1." and dr["On"] == "DR runs in the second region."
   and dr["Document"] == "Payments hub IA" and dr["State"] == "new", "by initials, the reply, the text it's on", dr)
ok(rows["RPO looks too long."]["State"] == "resolved" and rows["Which host is retired?"]["By"] == "SP",
   "a thread already resolved is listed as resolved, not new", rows["RPO looks too long."])
rc, out, _ = run("harvest", "payments-hub", "--write")
text = (PROJ / "comments.md").read_text()
ok(rc == 0 and text.startswith("# Review comments: payments-hub") and "| ID | Document | By | Date | On | Comment |"
   in text and text.count("| C-") == 5 and "Sam Patel" not in text and "Lee Chen" not in text,
   "written, with initials, never names", text)

# You decide one; the documents move on: a thread resolved, one gone, a new one, a reply added.
idq = re.search(r"\| (C-\w+) \| Payments hub IA \| SP \| [^|]* \| Retire the legacy host\. \|", text).group(1)
text = re.sub(r"(\| " + idq + r" \|.*?\| )new( \| )( \| )( \|)", r"\1new\2Keep: the transfer host\3Answered in 3.1\4",
              text)
(PROJ / "comments.md").write_text(text)
word_doc(PROJ / "drafts/Payments hub IA v1.4.docx", [
    (0, "Sam Patel", "Which host is retired?", "Retire the legacy host.", True, None),
    (1, "Patel, Sam", "And the DR site?", "DR runs in the second region.", False, None),
    (2, "Lee Chen", "The transfer host, per 3.1.", "", False, 1),
    (3, "Sam Patel", "Thanks, clear now.", "", False, 1),
    (4, "Ana Ruiz", "Add the cost line.", "Costs", False, None)])
rc, out, err = run("harvest", "payments-hub", today="2026-12-12")
rc, js, _ = run("harvest", "payments-hub", "--write", "--json", today="2026-12-12")
rows = {r["Comment"]: r for r in json.loads(js)["rows"]}
ok(rows["Which host is retired?"]["State"] == "resolved" and rows["Which host is retired?"]["Decision"] ==
   "Keep: the transfer host" and rows["Which host is retired?"]["Reply"] == "Answered in 3.1",
   "resolved, and your Decision and Reply kept", rows["Which host is retired?"])
ok(rows["And the DR site?"]["State"] == "replied" and "SP: Thanks, clear now." in rows["And the DR site?"]["Replies"],
   "a reply added: replied", rows["And the DR site?"])
ok(rows["Spell out PCI."]["State"] == "gone" and rows["RPO looks too long."]["State"] == "resolved"
   and rows["Add the cost line."]["State"] == "new" and rows["Name the queue product."]["State"] == "open",
   "gone; a resolved thread stays resolved when it's stripped; new; open", {k: v["State"] for k, v in rows.items()})
ok("  new      C-" in out and "resolved C-" in out and "replied  C-" in out and "gone     C-" in out
   and "2 open with no decision yet" in out and "Name the queue" not in out, "what changed (new turning open is "
   "quiet)", out)
ok(rows["Which host is retired?"]["Updated"] == "2026-12-12" and rows["Name the queue product."]["Updated"] == "2026-12-10"
   and rows["RPO looks too long."]["Updated"] == "2026-12-10", "Updated moves only when a row changes",
   {k: v["Updated"] for k, v in rows.items()})

# One document only: the others' rows aren't marked gone.
rc, out, _ = run("harvest", "payments-hub", "Payments hub GDS v0.2.docx", "--json")
st = {r["Comment"]: r["State"] for r in json.loads(out)["rows"]}
ok(st["Add the cost line."] == "new" and st["Name the queue product."] == "open", "FILE limits the harvest", st)
rc, _, err = run("harvest", "nowhere")
ok(rc == 2 and "no project folder" in err, "an unknown project", err)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-comments harvest tests: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
