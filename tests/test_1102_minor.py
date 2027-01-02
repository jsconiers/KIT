#!/usr/bin/env python3
"""The small faults of 1.10.2 (items 334, 335, 337, 343 to 346, 348, 351 and 352), a case or more each. Invented data in throwaway Kits; PPM Express is a
fake on this computer, and nothing else is reached.

Run: python3 tests/test_1102_minor.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
fails = []
HOLD = tempfile.TemporaryDirectory(prefix="kit-1102-")
TMP = pathlib.Path(HOLD.name).resolve()
# The modules loaded here settle on a Kit's folder as they load, so it's a made-up one before the first of them is: never this computer's own.
os.environ.update(KIT_DIR=str(TMP / "small/kit"), HOME=str(TMP / "small"), USERPROFILE=str(TMP / "small"))
import kit_daily as kd  # noqa: E402
import kit_undo  # noqa: E402
if TMP not in kd.KIT.parents or TMP not in pathlib.Path(kit_undo.folder(None)).parents:
    sys.exit("this test would have used a real Kit's folder; nothing was run")


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:900]}"))
    if not cond:
        fails.append(what)


def put(p, words):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(words if isinstance(words, bytes) else (words if isinstance(words, str) else json.dumps(words)).encode("utf-8"))
    return p


def kit(name, config=""):
    k = TMP / name / "kit"
    put(k / ".install/shared/morning/config", 'OWNER_NAME="Robin Vale"\n' + config)
    return k


def env(k, **more):
    e = {x: v for x, v in os.environ.items() if not x.startswith(("KIT_", "PPMX_")) and x not in ("XPC_SERVICE_NAME", "OWNER_NAME")}
    e.update(KIT_DIR=str(k), HOME=str(k.parent), USERPROFILE=str(k.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
             PYTHONPATH=str(REPO / "shared"), **more)
    return e


def run(k, name, *a, stdin="", **more):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / name), *map(str, a)], capture_output=True, text=True, env=env(k, **more), timeout=120, input=stdin, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def module(name, k):
    ld = importlib.machinery.SourceFileLoader("m1102_" + name.replace("-", "_"), str(REPO / "shared/bin" / name))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


# ---------------------------------------------------------------- 343: shared content, checked all the way
k = kit("plugin")
deny = put(TMP / "deny.txt", "acmeinternal\n")
M = TMP / "plugin/market"
R = M / "plugins/pack"
put(M / ".claude-plugin/marketplace.json", {"name": "team", "owner": {"name": "architect"}, "plugins": [{"name": "pack", "source": "./plugins/pack"}]})
put(R / ".claude-plugin/plugin.json", {"name": "pack", "version": "1", "description": "d", "author": {"name": "architect"}})
put(R / "skills/a/SKILL.md", "---\nname: a\ndescription: b\n---\nwords\n")
put(R / "skills/a/logo.png", b"\x89PNG\0\0\0")
put(R / "LICENSE", "All rights reserved\n")
rc, out, err = run(k, "kit-plugin", "check", M, "--denylist", deny)
win = os.name == "nt"                                       # there every file counts as one that runs
ok(win or rc == 0, "343: words, a picture and a license still pass", out + err)
ok("logo.png" in out and "not scanned" in out, "343: a file it can't scan is named", out)
put(M / "README.md", "Made in /Users/robin/plugins for AcmeInternal\n")
put(M / "docs/more.txt", "AcmeInternal again\n")
rc, out, err = run(k, "kit-plugin", "check", M, "--denylist", deny)
ok(rc == 1 and "marketplace: README.md:1: a home-directory path" in out and "README.md:1: matches the public denylist" in out and re.search(r"docs.more\.txt:1", out),
   "343: the files beside the plugins are checked too", out + err)
put(M / "README.md", "Plain words\n")
put(M / "docs/more.txt", "Plain words\n")
put(M / ".git/config", "url = /Users/robin/repo\n")
put(R / "skills/a/SKILL.md", "---\nname: a\ndescription: b\n---\nAcmeInternal\n")
rc, out, err = run(k, "kit-plugin", "check", M, "--denylist", deny)
ok(rc == 1 and out.count("matches the public denylist") == 1 and "repo" not in out, "343: a plugin's file is named once, and git's own folder isn't what's shared", out + err)
put(R / "skills/a/SKILL.md", b"---\nname: a\ndescription: b\n---\nx\0y AcmeInternal\n")
ok("SKILL.md:5: matches the public denylist" in run(k, "kit-plugin", "check", M, "--denylist", deny)[1], "343: a stray NUL doesn't hide a file's words")
put(R / "skills/a/SKILL.md", "---\nname: a\ndescription: b\n---\nwords\n")
for name, body in (("run.rb", "puts 1\n"), ("run.ts", "let a = 1\n"), ("RUN.BAT", "echo hi\n"), ("tool", "echo hi\n"), ("notes.txt", "#!/usr/bin/env ruby\nputs 1\n"), ("pic.svg", "<svg><script>x()</script></svg>")):
    f = put(R / "skills/a" / name, body)
    if not win:
        os.chmod(f, 0o644)
    rc, out, err = run(k, "kit-plugin", "check", M, "--denylist", deny)
    ok(rc == 1 and name in out and "need a person's review" in out, f"343: {name} needs a person's review", out + err)
    f.unlink()
market = json.loads((M / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
market["plugins"].append({"source": "./plugins/pack"})
put(M / ".claude-plugin/marketplace.json", market)
rc, out, err = run(k, "kit-plugin", "list", "--marketplace", M)
ok(rc == 0 and "(no name)" in out and "2 plugin(s)" in out, "352: a marketplace entry with no name is listed as that", out + err)

# ---------------------------------------------------------------- 346: calendar holds
k = kit("holds")
put(k / "memory/context/calendar.md", "- **Working hours and time zone:** 09:00-17:00 America/New_York\n")
long = "Deep work on the resilience review of the market data platform, with the notes from both sites and the plan"
rc, out, err = run(k, "kit-holds", "propose", "--block", f"2027-01-05 10:00 60m {long}", "--block", "2027-01-06 14:00 60m Short one")
shown = run(k, "kit-holds", "list")[1]
ok("2027-01-05 10:00 | Hold: " + long in shown and "2027-01-06 14:00 | Hold: Short one" in shown, "346: each hold's own time, and its whole title", shown)
A = ("pair", "Vendor call", "--first", "2027-01-12 10:00", "--fallback", "2027-01-13 15:00")
rc, out, err = run(k, "kit-holds", *A)
rc2, out2, err2 = run(k, "kit-holds", *A)
ok(rc == 0 and rc2 == 0 and "Already a pair" in out2 and run(k, "kit-holds", "pairs")[1].count("Vendor call") == 1, "346: a pair drafted twice is one pair, and nothing is refused", out2 + err2)
run(k, "kit-holds", "propose", "--block", "2027-01-19 10:00 60m Board prep")
rc, out, err = run(k, "kit-holds", "pair", "Board prep", "--first", "2027-01-19 10:00", "--fallback", "2027-01-20 15:00")
ok(rc == 0 and "Board prep" in run(k, "kit-holds", "pairs")[1], "346: one time was drafted already, and the pair is kept", out + err)
busy = put(TMP / "busy.json", [{"title": "Taken", "start": "2027-01-27T15:00:00", "end": "2027-01-27T16:00:00"}])
rc, out, err = run(k, "kit-holds", "pair", "Lab visit", "--first", "2027-01-26 10:00", "--fallback", "2027-01-27 15:00", "--calendar-json", busy)
shown = run(k, "kit-holds", "list")[1].split("## Skipped")[0]
ok(rc == 1 and "Lab visit" not in shown and "Board prep" in shown, "346: a refused pair's hold isn't listed", shown)

# ---------------------------------------------------------------- 345: who has heard, and who said what
k = kit("threads")
T = k / "threads/threads.json"
run(k, "kit-threads", "new", "More test servers", "--decides", "the board")
run(k, "kit-threads", "link", "1", "Servers", "--with", "Alice Poe", "--said", "yes, 300 servers")
run(k, "kit-threads", "link", "1", "Re: Servers", "--with", "Bob Lee", "--said", "yes, 400 servers")
was = T.read_bytes()
rc, out, err = run(k, "kit-threads", "link", "1", "Servers", "--said", "yes, 500 servers")
ok(rc == 1 and "Alice Poe, Bob Lee" in err and T.read_bytes() == was, "345: two people on one subject, and it asks whose answer it is", out + err)
rc, out, err = run(k, "kit-threads", "link", "1", "Servers", "--with", "bob lee", "--said", "yes, 500 servers")
d = json.loads(T.read_text(encoding="utf-8"))["requests"][0]["links"]
ok(rc == 0 and [c["said"] for c in d] == ["yes, 300 servers", "yes, 500 servers"], "345: with a name, it goes to that person", d)
run(k, "kit-threads", "settle", "1", "Approved: 200 servers")
rc, out, err = run(k, "kit-threads", "tell", "1")
ok(out.count("Drafted for") == 2 and "Drafts only" in out and "heard 1" in out, "345: the drafts are made, and it says what to do when one has gone", out + err)
rc, out, err = run(k, "kit-threads", "tell", "1")
ok("Everyone heard" not in out and out.count("Already drafted for") == 2 and "Drafted for" not in out, "345: a draft isn't counted as told", out + err)
ok("still to tell" in run(k, "kit-threads", "brief")[1] and "once it has gone" in run(k, "kit-threads", "1")[1], "345: the brief and the request still have them")
rc, out, err = run(k, "kit-threads", "heard", "1", "Alice")
ok(rc == 0 and "Still to tell: Bob Lee" in out and "closed" not in out, "345: one has heard, and one hasn't", out + err)
ok(run(k, "kit-threads", "heard", "1", "Carol")[0] == 1, "345: nobody by that name is told")
ok("closed" in run(k, "kit-threads", "heard", "1", "all")[1] and "None open" in run(k, "kit-threads")[1], "345: everyone has heard, and it closes")
rc, out, err = run(k, "kit-threads", "settle", "1", "Approved: 300 servers")
ok("To tell: Alice Poe, Bob Lee" in out, "345: a new outcome is news to those who heard the old one", out + err)
old = {"requests": [{"id": 1, "what": "Older", "decides": "Lee", "on": "2026-12-01", "record": [], "outcome": "Yes, 4", "settled": "2026-12-20", "closed": "",
                     "links": [{"title": "S", "with": "Dana Poe", "said": "No", "on": "2026-12-02", "told": "2026-12-21"}]},
                    {"id": 2, "what": "Shut", "decides": "Lee", "on": "2026-12-01", "record": [], "outcome": "Yes", "settled": "2026-12-20", "closed": "2026-12-21",
                     "links": [{"title": "S", "with": "Dana Poe", "said": "No", "on": "2026-12-02", "told": "2026-12-21"}]}]}
put(T, old)
rc, out, err = run(k, "kit-threads", "1")
ok(rc == 0 and "Tell Dana Poe" in out and "Drafted 21-Dec-2026" in out, "345: 1.10.1's record reads, and its draft is called a draft", out + err)
ok("Shut" not in run(k, "kit-threads")[1], "345: one that closed under 1.10.1 stays closed")

# ---------------------------------------------------------------- 348: PPM Express, compared with like
import fake_ppmx as F  # noqa: E402

fake, _state, BASE = F.start()
k = kit("ppmx", f'PPMX_BASE_URL="{BASE}"\n')
W = k / "briefs/ppmx"


def pulse(day, *a):
    return run(k, "kit-ppmx", "pulse", *a, PPMX_TOKEN="token-alex-0001", PPMX_TOKEN_KEYCHAIN="off", PPMX_CACHE_SECONDS="0", PPMX_TODAY=day)


rc, out, err = pulse("2026-10-20", "--save")
ok(rc == 0 and (W / "pulse-2026-10-20.json").exists(), "348: the usual pulse is saved as before", out + err)
rc, out, err = pulse("2026-10-26", "--scope", "mine", "--save")
ok(rc == 0 and "the first pulse" in out and not (W / "pulse-2026-10-26.json").exists() and len(list(W.glob("scope-2026-10-26-*.json"))) == 1, "348: your own work is kept apart, and compared with nothing else", out + err)
rc, out, err = pulse("2026-11-02")
ok(rc == 0 and "compared with 20-Oct-2026" in out and "new project" not in out, "348: the full pulse is compared with the last full one", out + err)
rc, out, err = pulse("2026-11-02", "--scope", "mine")
ok("compared with 26-Oct-2026" in out, "348: and your own with your own", out + err)
snap = json.loads((W / "pulse-2026-10-20.json").read_text(encoding="utf-8"))
put(W / "pulse-2026-10-27.json", dict(snap, scope="mine", projects={}))                      # as 1.10.1 would have saved it
ok("compared with 20-Oct-2026" in pulse("2026-11-04")[1], "348: one 1.10.1 saved under the full one's name is passed over too")
rc, out, err = pulse("2026-11-04", "--since", "2026-10-27")
ok(rc == 2 and "no snapshot from 2026-10-27" in err, "348: --since a day of another scope says so", out + err)

from ppmx import tools as PT  # noqa: E402
from ppmx.client import PPMXError  # noqa: E402


class Asked:
    """A PPM Express that makes what it's sent, or doesn't, and never answers."""
    def __init__(self, rows, makes):
        self.data, self.makes = rows, makes

    def get(self, *_a, **_k):
        return [dict(r) for r in self.data]

    def send(self, _t, _m, _n, body, *_a, **_k):
        if self.makes:
            self.data.append({"id": "new-1", "Name": body["attributes"]["Name"]})
        raise PPMXError(None, "no answer", True)


def create(rows, makes):
    s = type("S", (), {"writes": True, "today": None, "my_name": ""})()
    try:
        PT.Context(Asked(rows, makes), s, {}, "t").write("POST", "projects", {"attributes": {"Name": "Atlas"}})
    except PPMXError as e:
        return str(e)


got = create([{"id": "old-1", "Name": "Atlas"}], False)
ok("old-1" in got and "there before" in got and "may well have been made" not in got, "348: an older one of that name isn't offered as the new one", got)
got = create([{"id": "old-1", "Name": "Atlas"}], True)
ok("new-1" in got and "old-1" not in got and "may well have been made" in got, "348: the one that wasn't there before is", got)
ok("none of that name" in create([], False), "348: none at all says so")
fake.shutdown()

# ---------------------------------------------------------------- 334: a schedule in a workbook or a CSV file
import zipfile  # noqa: E402

import kit_doctext as D  # noqa: E402
import kit_xlsx  # noqa: E402

k = kit("timeline")


def timeline(name, body, *a):
    return run(k, "kit-timeline", put(TMP / "sched" / name, body), *a)


def book(name, rows, dated, from_1904=False, title=None):
    """A workbook as Excel writes one: dates as numbers of days, with only the cell's style to say so. ROWS start at row 1; None is a blank cell."""
    p = TMP / "sched" / name
    kit_xlsx.write(p, [kit_xlsx.Sheet("Plan", [""], [])])
    cells = "".join(f'<row r="{n}">' + "".join(
        (f'<c r="{kit_xlsx.col_name(i)}{n}" s="{dated}"><v>{v}</v></c>' if isinstance(v, int) else f'<c r="{kit_xlsx.col_name(i)}{n}"><f>A1</f></c>' if v == "=" else
         f'<c r="{kit_xlsx.col_name(i)}{n}" t="inlineStr"><is><t>{v}</t></is></c>') for i, v in enumerate(row) if v is not None) + "</row>" for n, row in enumerate(rows, 1) if row)
    with zipfile.ZipFile(p) as z:
        parts = {n: z.read(n).decode("utf-8") for n in z.namelist()}
    parts["xl/worksheets/sheet1.xml"] = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + cells + "</sheetData></worksheet>"
    parts["xl/styles.xml"] = ('<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="2"><numFmt numFmtId="164" formatCode="ddd\\ d/m/yy;@"/>'
                              '<numFmt numFmtId="165" formatCode="0 &quot;days&quot;"/></numFmts><cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs></styleSheet>')
    if from_1904:
        parts["xl/workbook.xml"] = parts["xl/workbook.xml"].replace("<sheets>", '<workbookPr date1904="1"/><sheets>')
    with zipfile.ZipFile(p, "w") as z:
        for n, x in parts.items():
            z.writestr(n, x)
    return p


S = dt.date(1899, 12, 30)
DAY = {n: (dt.date(2027, 1, n) - S).days for n in (4, 8, 11, 22, 30)}
ROWS = [["Hall works"], None, ["Task", "Start", "End", "Duration"], ["Measure", DAY[4], DAY[8], "5 days"], ["Paint", DAY[11], DAY[22], "1 week"]]
WRONG = '11-Jan-2027 to 22-Jan-2027 is 1.7 weeks, not 1 ("1 week")'
for style in (1, 2):
    rc, out, err = run(k, "kit-timeline", book(f"s{style}.xlsx", ROWS, style))
    ok(rc == 1 and WRONG in out and "Plan, table row 5" in out, f"334: a workbook's own dates, in format {style}, under a title", out + err)
late = [[v - 1462 if isinstance(v, int) else v for v in r] if r else r for r in ROWS]
ok(WRONG in run(k, "kit-timeline", book("mac.xlsx", late, 1, True))[1], "334: a workbook that counts its days from 1904")
rc, out, err = run(k, "kit-timeline", book("plain.xlsx", ROWS, 3))
ok(rc == 2 and "nothing was checked" in err and "holds up" not in out, "334: plain numbers aren't taken for dates, and it says nothing was checked", out + err)
rc, out, err = run(k, "kit-timeline", book("sum.xlsx", ROWS[:4] + [["Paint", DAY[11], "=", "1 week"]], 1))
ok(rc == 0 and "1 row of a schedule not checked" in out and "no answer saved" in out and "every date" not in out, "334: a row whose end was never worked out is named", out + err)
rc, out, err = timeline("us.csv", "Task,Start,End,Duration\nMeasure,1/4/2027,1/8/2027,5 days\nPaint,1/11/2027,1/22/2027,1 week\n")
ok(rc == 1 and WRONG in out and "read month first." in out, "334: a CSV file's dates in figures, with the 22nd to say which is the month", out + err)
rc, out, err = timeline("eu.csv", "Task;Start;End;Duration\nMeasure;04.01.2027;08.01.2027;5 days\nPaint;11.01.2027;22.01.2027;1 week\n")
ok(rc == 1 and WRONG in out and "read day first." in out, "334: and the other way round, with semicolons", out + err)
rc, out, err = timeline("either.csv", "Task,Start,End\nMeasure,1/4/2027,1/8/2027\n")
ok(rc == 0 and "nothing in the file says which it is" in out and "every date" not in out, "334: when nothing tells them apart, it says so", out + err)
ok(WRONG in timeline("short.csv", "Task,Start,End,Duration\nPaint,11-Jan-27,22-Jan-27,1 week\n")[1], "334: Excel's own short dates")
ok(WRONG in timeline("wide.csv", "Task\tStart\tEnd\tDuration\nPaint\t11-Jan-2027\t22-Jan-2027\t1 week\n".encode("utf-16"))[1], "334: Excel's Unicode text")
rc, out, err = timeline("none.md", "# Plan\n\nWe start when the hall is free.\n", "--json")
ok(rc == 2 and "no date in none.md" in err and json.loads(out)["checked"] is False, "334: a document with no dates isn't one whose dates hold up", out + err)
ok("no words Kit can read" in timeline("blank.txt", "\n")[2], "334: nor is an empty one")
rc, out, err = timeline("old.xls", b"\xd0\xcf\x11\xe0\0\0\0\0 04-Jan-2027")
ok(rc == 2 and "save it as .xlsx" in err, "334: a kind it can't read says what to save it as", out + err)
rc, out, err = timeline("torn.xlsx", b"PK\x03\x04 torn")
ok(rc == 2 and "can't be read" in err and "Traceback" not in err, "334: a workbook that breaks off says so", out + err)
rc, out, err = timeline("slash.md", "# Schedule\n\nGo-live is 04-Jan-2028. Training is 1/4/2028.\n")
ok("1 date written like 1/4/2027 not read" in out, "334: a date in figures in a document is said not to be read", out + err)

# ---------------------------------------------------------------- 335: a table in a PDF
import shutil  # noqa: E402

GOOD = ["Schedule", "Task               Start         End           Duration", "Measure the hall   04-Jan-2027   08-Jan-2027   5 days", "",
        "Paint the hall     11-Jan-2027   TBD           1 week", "Hang the lamps     25-Jan-2027   30-Jan-2027   6 days", "", "The end."]
kept, loose = D.pdf_tables(GOOD)
ok(len(kept) == 1 and not loose and kept[0][:2] == (1, 5) and kept[0][2][2] == ["Paint the hall", "11-Jan-2027", "TBD", "1 week"], "335: rows that line up are kept as rows", (kept, loose))


def unsure(lines, what):
    kept, loose = D.pdf_tables(lines)
    ok(not kept and loose, "335: not kept, and said: " + what, (kept, loose))


unsure(GOOD[:3] + ["and the stairs"] + GOOD[4:], "a cell over two lines")
unsure(GOOD[:4] + ["Paint the hall     11-Jan-2027                 1 week"] + GOOD[5:6], "an empty cell")
unsure(GOOD[2:3] + GOOD[4:6], "no headings, as when it goes on from the page before")
unsure(["Task               Start         End", *GOOD[2:3], "Paint the hall, 11-Jan-2027      22-Jan-2027   1 week", GOOD[5]], "columns with no clear space between them")
unsure(["Name      From         To", "Ada       04-Jan-      08-Jan-", "Lovell    2027         2027"], "a date broken over two lines")
for what, lines in (("three columns of prose", ["The harbor was quiet      and nobody had seen      the bell since 1912", "when the boats came       in from the north with  a cargo of salt and",
                                                 "rope for the winter       season that was still   to come that year."]),
                    ("a list of contents", ["1.1   The harbor   3", "1.2   The bell     14", "1.3   The boats    29", "1.4   The salt     41"]),
                    ("contents with dots", ["1.1   The harbor ........   3", "1.2   The bell ..........   14", "1.3   The boats .........   29"]),
                    ("plain lines", ["Go-live: 04-Jan-2027", "Owner: the board"])):
    ok(D.pdf_tables(lines) == ([], []), "335: left as it was: " + what, D.pdf_tables(lines))


def pdf(name, pages):
    """A PDF of PAGES, each a list of lines set in a typewriter's letters."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Count %d /Kids [%s] >>" % (len(pages), " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))),
            "<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"]
    for i, lines in enumerate(pages):
        s = "BT /F1 9 Tf 40 760 Td 12 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
        objs += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>", f"<< /Length {len(s)} >>\nstream\n{s}\nendstream"]
    out, at = "%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        at.append(len(out))
        out += f"{n} 0 obj\n{o}\nendobj\n"
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{x:010d} 00000 n \n" for x in at) + f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF\n"
    return put(TMP / "sched" / name, out)


if shutil.which("pdftotext"):
    table = ["Task               Start         End           Duration", "Measure the hall   04-Jan-2027   08-Jan-2027   5 days", "Paint the hall     11-Jan-2027   22-Jan-2027   1 week", "Hang the lamps     25-Jan-2027   29-Jan-2027   5 days"]
    rc, out, err = run(k, "kit-timeline", pdf("t.pdf", [["Plan", "", *table]]))
    ok(rc == 1 and WRONG in out and "How it was read" not in out, "335: a PDF's schedule is checked start against end", out + err)
    f = pdf("w.pdf", [["Plan"], [*table[:2], "and the stairs", *table[2:]]])
    rc, out, err = run(k, "kit-timeline", f)
    ok(rc == 0 and "A table on page 2 of this PDF" in out and "every date" not in out, "335: one it can't be sure of is said, with its page", out + err)
    ok("A table on page 2" in run(k, "kit-timeline", "promises", f)[2], "335: promises says so too")
    b = D.blocks(pdf("p.pdf", [["One line", "and its end."], ["Another page."]]))
    ok([x.text for x in b] == ["One line and its end.", "Another page."] and not D.unkept(b), "335: words alone read as they did, page by page", b)
else:
    print("     PDFs not read: no pdftotext here")

# ---------------------------------------------------------------- 352: several files at once
good = put(TMP / "t/a.csv", "Item,Cost\nA,10\nB,20\nTotal,40\n")
rc, out, err = run(k, "kit-tables", good, TMP / "t/none.csv", put(TMP / "t/c.csv", "Item,Cost\nA,1\nB,2\nTotal,3\n"))
ok(rc == 2 and "no such file" in err and "a.csv: 1 table; 1 cell" in out and "c.csv" in out, "352: one missing file doesn't stop the others", out + err)

# ---------------------------------------------------------------- 337: one name for the owner
def install(name, config=None, queue=None, who="Rosa Lind"):
    """kit_setup's own copying step in a home of its own: (what it said, the settings after, the queue's owner heading)."""
    home = TMP / f"own-{name}"
    k = home / "Claude/Agents/kit"
    if config is not None:
        put(k / ".install/shared/morning/config", config)
    if queue:
        put(k / "QUEUE.md", f"# Queue\n\n## {queue}\n\n## Kit\n")
    e = {x: y for x, y in env(k).items() if x not in ("KIT_DIR", "KIT_OWNER", "KIT_SKILLS_DIR")}
    e.update(HOME=str(home), USERPROFILE=str(home), **({"KIT_OWNER": who} if who else {}))
    r = subprocess.run([sys.executable, str(REPO / "shared/kit_setup.py"), "scaffold"], capture_output=True, text=True, encoding="utf-8", env=e, stdin=subprocess.DEVNULL)
    f = k / ".install/shared/morning/config"
    return r.stdout + r.stderr, f.read_bytes().decode("utf-8") if f.exists() else "", (k / "QUEUE.md").read_text(encoding="utf-8")


said, conf, queue = install("new")
example = (REPO / "shared/morning/config.example").read_bytes().decode("utf-8")
ok(conf.count('OWNER_NAME="Rosa Lind"') == 1 and "## Rosa Lind" in queue and "call you Rosa Lind" in said, "337: a new install writes the name down, and the queue has the same one", (conf[:600], said[-600:]))
ok(conf == example.replace('OWNER_NAME=""', 'OWNER_NAME="Rosa Lind"') and len(example.splitlines()) > 500, "337: and its settings are the whole example, with the name filled in", conf[:600])
ok('OWNER_NAME="Alex"' not in (REPO / "shared/morning/config.example").read_text(encoding="utf-8"), "337: the example's settings name nobody")
mine = '# mine\r\nOWNER_NAME="Sam"\r\nDELIVERY="local"\r\n'
said, conf, queue = install("theirs", mine)
ok(conf == mine and "## Sam" in queue, "337: a name that's set wins over the installer's, and the settings aren't touched", (conf, queue[:200]))
said, conf, queue = install("blank", '# mine\r\nOWNER_NAME=""\r\nDELIVERY="local"\r\n')
ok(conf == '# mine\r\nOWNER_NAME="Rosa Lind"\r\nDELIVERY="local"\r\n', "337: an empty one is filled in where it stands", repr(conf))
said, conf, queue = install("before", 'DELIVERY="local"', "Mina", None)
ok(conf == 'DELIVERY="local"\nOWNER_NAME="Mina"\n', "337: an install from before keeps the name its queue has", repr(conf))
said, conf, queue = install("example", 'OWNER_NAME="Alex"\n')
ok(conf == 'OWNER_NAME="Alex"\n' and "call you Alex" in said and "Rosa Lind" in said, "337: the old example's name is asked about, not changed", said[-600:])
said, conf, queue = install("odd", None, None, '$(touch x)"')
ok(conf == "" and "doesn't know what to call you" in said, "337: nothing that a shell would run is written", (conf, said[-400:]))

# ---------------------------------------------------------------- 344: a sample packet and a short quotation beside a longer one
k = kit("packet")
LONG = "the sea was a wide and ancient road and every keeper of the lamps walked it alone in the dark until the last of them put out the light and went home"
ms = put(TMP / "ms.md", f'# Chapter 1\n\nThe pilot woke.\n\nHe read aloud, "{LONG}" and then "the tide is a patient and a careful thief" (Marlowe, 2016).\n')
run(k, "kit-author", "book", "add", "Harbor Light")
run(k, "kit-author", "rights", "Harbor Light", "scan", ms, "--write")
run(k, "kit-author", "rights", "Harbor Light", "set", "R1", "public-domain")
rc, out, err = run(k, "kit-author", "packet", "Harbor Light", ms, "--chapter", "1")
ok("short quotation: somebody's name or a citation is on it" in out, "344: a short signed quotation is said even beside a longer, cleared one", (rc, out, err))

# ---------------------------------------------------------------- 351: a lesson its Kit changed
import kit_records as kr  # noqa: E402
import kit_transport as kt  # noqa: E402
k = kit("peers")
put(k / "memory/context/sharing.md", "- **Kit id:** kit-mine. This Kit's id.\n")
put(k / "lessons/INDEX.md", "# Lessons\n")
SCH, TEAM = kr.load_schemas(), TMP / "team"


def share(local, title, rule, why="It went wrong once."):
    now = kr.now_iso()
    t = kt.FolderTransport(TEAM, "kit-alpha", "shared")
    t.publish({"schema": "lesson", "schema_version": kr.current_version(SCH, "lesson"), "id": f"kit-alpha:lesson:{local}", "kit_id": "kit-alpha", "owner_role": "solutions architect",
               "project": "general", "created": now, "updated": now, "classification": "internal", "source": "kit:lessons/x.md", "body": {"title": title, "rule": rule, "why": why, "how_to_apply": "Look first."}})
    t.finish()
    r = run(k, "kit-team", "sync", KIT_SHARED_ROOT=str(TEAM), KIT_TRANSPORT="folder")
    if r[0]:
        ok(False, "351: the team's cache fills", r)


def peer(*a):
    return run(k, "kit-peer-lessons", *a, KIT_SHARED_ROOT=str(TEAM), KIT_TRANSPORT="folder")


ID, L = "kit-alpha:lesson:dates", k / "lessons/peer-kit-alpha-check-the-date.md"
share("dates", "Check the date", "Check the date once.")
ok(peer("accept", ID, "--yes")[0] == 0 and "Check the date once." in L.read_text(encoding="utf-8"), "351: a lesson is taken")
first = L.read_bytes()
share("dates", "Check the date", "Check the date twice.")
rc, out, err = peer("accept", ID)
ok(rc == 0 and "It would replace" in out and "-Check the date once." in out and "+Check the date twice." in out and "--over-mine" not in out and L.read_bytes() == first, "351: a changed one is shown against yours, and nothing changes", (rc, out, err))
rc, out, err = peer("accept", ID, "--yes")
old = list((k / ".install/state/peer-lessons-replaced").glob("*.md"))
ok(rc == 0 and "twice" in L.read_text(encoding="utf-8") and len(old) == 1 and old[0].read_bytes() == first and (k / "lessons/INDEX.md").read_text(encoding="utf-8").count("@peer-") == 1, "351: --yes replaces it, keeps the old one, and lists it once", (rc, out, err, old))
mine = L.read_text(encoding="utf-8") + "\nMy own line.\n"
put(L, mine)
share("dates", "Check the date", "Check the date three times.")
rc, out, err = peer("accept", ID, "--yes")
ok(rc != 0 and "You've changed" in out + err and L.read_text(encoding="utf-8") == mine, "351: one you've edited isn't touched, and that's said", (rc, out, err))
rc, out, err = peer("accept", ID, "--yes", "--over-mine")
ok(rc == 0 and "three times" in L.read_text(encoding="utf-8") and any("My own line." in f.read_text(encoding="utf-8") for f in (k / ".install/state/peer-lessons-replaced").glob("*.md")), "351: --over-mine replaces it, and yours is kept", (rc, out, err))
rc, out, err = run(k, "kit-undo", "last", "--yes")
ok(rc == 0 and "My own line." in L.read_text(encoding="utf-8"), "351: and kit-undo puts it back", (rc, out, err))
share("link", "See this", "Read <https://example.com/a> first.")
ok("link left out" in peer("show", "kit-alpha:lesson:link")[1] + peer("accept", "kit-alpha:lesson:link")[1], "352 (15.5): a link in angle brackets is said to be left out")
share("mark", "share: team share: team Always", "share: team")
out = peer("accept", "kit-alpha:lesson:mark", "--yes")[1]
got = [f.read_text(encoding="utf-8") for f in (k / "lessons").glob("*always*.md")]
ok(len(got) == 1 and not got[0].lower().startswith("share:"), "352 (15.6): no title can mark a lesson as one to share from here", (out, got))

# ---------------------------------------------------------------- 352: the commands
import contextlib  # noqa: E402
import io  # noqa: E402


@contextlib.contextmanager
def patched(obj, **new):
    was = {n: getattr(obj, n) for n in new}
    for n, v in new.items():
        setattr(obj, n, v)
    try:
        yield
    finally:
        for n, v in was.items():
            setattr(obj, n, v)


def said_by(f, *a, **b):
    """(what it gave back or raised, what it printed, both streams)."""
    o = io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(o):
        try:
            got = f(*a, **b)
        except (Exception, SystemExit) as ex:  # noqa: BLE001
            got = ex
    return got, o.getvalue()


import types  # noqa: E402
k = kit("small")
os.environ.update(KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00")

m = module("kit-homelab", k)
put(k / "models.json", {"providers": {}, "profiles": {}})
row = ("lab", "http://10.0.0.5:1", ["p"], ["m"], "down", "http://10.0.0.6:1", ({"name": "Box"}, {"name": "llm"}))
with patched(m, address_plan=lambda d: [row], load=lambda change=True: {"machines": []}):
    got, out = said_by(m.cmd_kit_model, types.SimpleNamespace(apply=True))
ok("no longer has lab" in str(got) and not list((k / ".install").rglob("models.json.*")), "352 (9.3): a provider gone in between stops it, and no backup is left", (got, out))

m = module("kit-interface", k)
a, b = (m.walk_doc([{"n": x} for x in xs]) for xs in ([1, 2], [1, "1"]))
rows = m.compare(a, b)
ok([(r[1], r[2]) for r in rows] == [("breaks", "whoever reads it")] and "string" in rows[0][3], "352 (11.2): a field that's a number and sometimes text is said as both", rows)
ok(not m.compare(b, m.walk_doc([{"n": "1"}])), "352 (11.2): fewer types than before breaks nobody")


def api(top):
    return {"openapi": "3.0.0", "info": {"title": "t", "version": "1"}, "paths": {"/a": {"post": {
        "requestBody": {"content": {"application/json": {"schema": {"type": "object", "properties": {"n": {"type": "integer", "maximum": top}}}}}},
        "responses": {"200": {"description": "d", "content": {"application/json": {"schema": {"type": "object", "properties": {"n": {"type": "integer", "maximum": top}}}}}}}}}}}


rows = [r for r in m.compare(m.walk_doc(api(100)), m.walk_doc(api(50))) if r[1] == "breaks"]
ok(len(rows) == 1 and " returns" not in rows[0][0], "352 (11.4): a narrower answer breaks nobody, a narrower request does", rows)
put(k / "memory/context/library.md", f"- **Library root:** `{TMP / 'small/root'}`\n")
(TMP / "small/root/artifacts").mkdir(parents=True)
long = "The team that reads every order as it comes in from the many harbours " * 2
run(k, "kit-interface", "consumer", long, "--of", "Orders")
rc, out, err = run(k, "kit-interface", "consumer", "remove", long)
ok(rc == 0 and "Removed" in out, "352 (11.6): a long name can be taken off by the name it was given", (rc, out, err))

lib, lhome = TMP / "small/docs", k
for n in ("2024_notes.md", "2024-notes.txt", "2024_notes.txt"):
    put(lib / n, f"# {n}\n\nWords about harbours.\n")
put(k / "library/collections.json", {"collections": [{"name": "docs", "folders": [str(lib)]}]})
rc, out, err = run(k, "kit-library", "index")
ids = json.loads(run(k, "kit-library", "search", "harbours", "--json")[1] or "{}")
rows = ids.get("results") if isinstance(ids, dict) else ids
one = next((r["id"] for r in rows or [] if str(r.get("path", "")).endswith("2024_notes.md")), None)
out2 = run(k, "kit-library", "show", one or "1")[1]
ok(one and "2024_notes.txt" in out2 and "2024-notes.txt" not in out2, "352 (12.4): a name that differs at the underscore isn't another copy", (out, err, ids, out2))

m = module("kit-library", k)
put(lib / "late.md", "# Late\n")
with patched(m.catalog, index_items=lambda *a: (0, True)):
    got, out = said_by(m.cmd_index, ["--quiet"])
ok("time limit" in out, "352 (12.2): a quiet index that ran out of time before reading anything says so", (got, out))

m = module("kit-offline", k)
page = put(k / "day.html", "<p>Made 20-Dec-2026 10:00. Changes after that aren't here.</p>")
made = dt.datetime(2026, 12, 20, 10, 0).timestamp()
seen = []
for off in (0, -3 * 3600, 3 * 3600, -40 * 60):
    os.utime(str(page), (made + off, made + off))
    seen.append(m.untouched(page))
ok(seen == [True, True, False, False], "352 (14.2): a page made in a zone to the east is still Kit's; one saved later is yours", seen)

run(k, "kit-oncall", "service", "Payments", "--hours", "always", "--zone", "UTC")
run(k, "kit-oncall", "cover", "Desk", "--for", "Payments", "--hours", "Mon-Sun 06:00-18:00", "--zone", "UTC", "--holidays", "2027-01-01")
rc, out, err = run(k, "kit-oncall", "gaps", "Payments", "--from", "2026-12-31", "--weeks", "1")
line = next((x for x in out.splitlines() if "31-Dec-2026 18:00" in x), "")
ok("Desk is off" in line, "352 (14.4): a gap that runs into a holiday says so", (rc, out, err))

f = put(TMP / "a.pdf", "%PDF-1.4\n")
rc, out, err = run(k, "kit-pdfdiff", f, f, "--deck", "--plain", "--template", f)
ok(rc == 2 and "--plain" in err, "352 (15.4): --plain with --template is refused, not half done", (rc, out, err))

m = module("kit-release", k)
bad = put(TMP / "scan.txt", "ok-pattern\n(unclosed\n")
with patched(m, setting=lambda n: str(bad)):
    ok("isn't a pattern" in m.note_scan("some words"), "352 (19.3): a bad scan pattern is called that", m.note_scan("some words"))
with patched(m.shutil, which=lambda n: None):
    ok("isn't installed" in m.jobs_verdict(None)[1], "352 (20.5): a missing gh is named")
with patched(m.shutil, which=lambda n: "/x/gh"):
    ok("isn't installed" not in m.jobs_verdict(None)[1], "352 (20.5): and isn't when it's there")

rc, out, err = run(k, "kit-reportcard", "--month", "2026-13")
ok(rc == 2 and "YYYY-MM" in err and "Traceback" not in err, "352 (21.1): a month that isn't one is refused", (rc, err))

m = module("kit-templatecheck", k)
good = TMP / "scan/good"
good.mkdir(parents=True)
with patched(m, scan=lambda *a: {"templates": {"IA": "x"}, "problems": [], "counts": {"superseded": 0}}, scan_text=lambda r, w: ""):
    rc, out = said_by(m.scan_main, [str(good), str(TMP / "scan/gone")])
    ok(said_by(m.scan_main, [str(good)])[0] == 0, "352 (25.1): folders that are all there end well")
ok(rc == 2 and "no such folder" in out, "352 (25.1): a mistyped folder shows in the exit code", (rc, out))

m = module("kit-timeoff", k)
put(k / "briefs/timeoff-2026-12-01.md", "scribble\n")
got, out = said_by(m.leave_behind, dt.date(2026, 12, 30), [])
ok(got is None and "timeoff-2026-12-01.md" in out, "352 (27.3): a pack that can't be read is named", (got, out))

m = module("kit-tradeinsights", k)
day = {"date": dt.date(2026, 12, 1), "net": None, "rules": {}, "traded": True, "readable": True, "notes": [], "conditions": "",
       "trades": [dict(close=600 + n, open=None, contract="", side="call", pnl=p, qty=1, setup="") for n, p in enumerate((0.0, 10.0, -5.0, 7.0))]}
with patched(m, read_days=lambda a, b: [day]):
    got = m.analyse(dt.date(2026, 12, 1), dt.date(2026, 12, 2))
ok((got["after_win"]["trades"], got["after_loss"]["trades"]) == (1, 1), "352 (28.2): a trade after one that broke even follows neither a win nor a loss", (got["after_win"], got["after_loss"]))

put(k / "QUEUE.md", "# Queue\n\n## Robin Vale\n\n## Kit\n\n## Waiting on others\n")
for word in ("first", "second"):
    run(k, "todo", "sprint", "start", "One", "28-Dec-2026", "31-Dec-2026")
    run(k, "todo", "sprint", "add", f"The {word} thing", "M")
    out = run(k, "todo", "sprint", "close")
files = sorted((k / "briefs").glob("sprint-one*.md"))
ok(len(files) == 2 and any("first" in f.read_text(encoding="utf-8") for f in files), "352 (32.3): a second sprint of the same name and day doesn't replace the first's summary", (files, out))

ld = importlib.machinery.SourceFileLoader("m1102_winmail", str(REPO / "platform/windows/mail/kitmail.py"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
ld.exec_module(m)
put(TMP / "small/Claude/Agents/kit/.install/shared/bin/kit-edits", "")
with patched(subprocess, run=lambda *a, **b: types.SimpleNamespace(returncode=1)):
    got, out = said_by(m.record_draft, ["a@example.com"], "s", "b")
ok("no copy of this draft was kept" in out, "352 (40.6): a draft whose copy wasn't kept is said", (got, out))

# ---------------------------------------------------------------- 352: the parts the commands share
import kit_day  # noqa: E402,F401
import kit_job  # noqa: E402
import deliver  # noqa: E402

sent = []
deliver.CHANNELS["stub"] = lambda ctx: bool(sent.append((ctx.get("side"), ctx["text"]))) or True
conf = put(TMP / "d.conf", 'DELIVERY_PERSONAL="stub"\nDELIVERY_WORK="stub"\nPHONE_APPROVALS="off"\n')
text = put(TMP / "text.txt", "Kit\nA line\n")
for what, words in (("torn", '{"sides": {"work": {"sta'), ("empty", ""), ("a list", "[]"), ("with no sides", "{}"), ("a side with no state", '{"sides": {"work": {}}}')):
    rec = put(TMP / "rec.json", words)
    got, out = said_by(deliver.main, ["--mode", "morning", "--text", str(text), "--config", str(conf), "--only-failed", str(rec)])
    ok(got not in (0, 2, 3) and isinstance(got, int) and not sent and "nothing sent" in out and rec.read_text(encoding="utf-8") == words, f"352 (42.2): a receipt that's {what} sends nothing, says so, and stays as it is", (got, out, sent))
ok(deliver.sides_that_went(str(put(TMP / "rec.json", {"sides": {"work": {"state": "sent"}, "personal": {"state": "failed"}}}))) == {"work"}, "352 (42.2): a good receipt still leaves out the side that went")
rec = put(TMP / "rec.json", {"sides": {"work": {"state": "sent"}}})
deliver._merge_receipt(rec, {"personal": {"state": "failed", "channels": {}}}, None)
deliver._merge_receipt(rec, {"work": {"state": "sent", "channels": {}}}, None)
got = json.loads(rec.read_text(encoding="utf-8"))["sides"]
ok(got["personal"]["attempts"] == 1 and got["work"]["attempts"] == 2, "352 (42.3): a side's first try counts as one", got)
job = kit_job.new("morning")
kit_job.add_side(job, "all", "words")
job["sides"]["all"]["state"] = "uncertain"
kit_job.save(TMP / "j.json", job)


class Cut(BaseException):
    pass


def cut(*a, **b):
    raise Cut


if kit_job.needs_checking(job):
    with patched(deliver, later=cut):
        try:
            said_by(deliver.confirm, types.SimpleNamespace(confirm=str(TMP / "j.json"), side=None))
        except Cut:
            pass
    ok(kit_job.load(TMP / "j.json")["sides"]["all"]["state"] == "confirmed", "352 (41.1): your word that it came is saved before anything else")
else:
    ok(False, "352 (41.1): a side that needs checking", job)

import doctor  # noqa: E402
with patched(doctor, run=lambda *a, **b: (1, "Starting\nError: not signed in\n")):
    doctor.results.clear()
    doctor.check_servers()
ok("not signed in" in str(doctor.results) and "not connecting: '" not in str(doctor.results), "352 (44.2): when the list itself fails, the reason is given", doctor.results)

import kit_ahead  # noqa: E402
for at, want in (("2026-12-30T05:00:00", True), ("five o'clock", False), (None, False)):
    put(kit_ahead.night_folder(k) / "mail.json", {"day": "2026-12-30", "at": at, "rows": []})
    ok(bool(kit_ahead._night(k, "mail")) == want, f"352 (44.5): a night copy from {at} is {'used' if want else 'no copy'}")

import kit_chapters  # noqa: E402
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
cell = "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Selah</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>a rest</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
head = '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>One</w:t></w:r></w:p><w:p><w:r><w:t>Words first.</w:t></w:r></w:p>'
STYLES = f'<w:styles {NS}><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>'
para = '<w:p><w:r><w:rPr><w:i/></w:rPr><w:t>Selah</w:t></w:r><w:r><w:footnoteReference w:id="2"/></w:r></w:p>'
with zipfile.ZipFile(str(TMP / "c.docx"), "w") as z:
    z.writestr("word/document.xml", f"<w:document {NS}><w:body>{head}{cell}{para}</w:body></w:document>")
    z.writestr("word/styles.xml", STYLES)
    z.writestr("word/footnotes.xml", f'<w:footnotes {NS}><w:footnote w:id="2"><w:p><w:r><w:t>A pause.</w:t></w:r></w:p></w:footnote></w:footnotes>')
got = str(kit_chapters.read(TMP / "c.docx"))
clean = re.sub(r"<[^<>]* object at 0x\w+>", "", got)
with zipfile.ZipFile(str(TMP / "c2.docx"), "w") as z:
    z.writestr("word/document.xml", f"<w:document {NS}><w:body>{head}{cell.replace('Selah', 'Other')}{para}</w:body></w:document>")
    z.writestr("word/styles.xml", STYLES)
    z.writestr("word/footnotes.xml", f'<w:footnotes {NS}><w:footnote w:id="2"><w:p><w:r><w:t>A pause.</w:t></w:r></w:p></w:footnote></w:footnotes>')
ok(clean.replace("Selah", "Other", 1) == str(kit_chapters.read(TMP / "c2.docx")), "352 (47.4): a cell with a paragraph's words doesn't take its italics and note", (got, str(kit_chapters.read(TMP / "c2.docx"))))
ok("A pause." in got and "marked=['Selah']" in got, "352 (47.4): the paragraph has both", got)
f = put(TMP / "n.md", "# One\n\nA line[^1] and another[^2].\n\n[^1]: Write it as [^2]: and go on.\n[^2]: The second.\n")
got = str(kit_chapters.read(f))
ok(re.search(r"Write it as (\[\^2\])?: and go on\.", got) and "text='The second.'" in got, "352 (47.5): a note that quotes another's mark is whole", got)

import kit_coveredmore  # noqa: E402
got = kit_coveredmore.cite("apa", {"kind": "book", "author": "Pat Rivera", "year": "2025", "title": "", "publisher": "Example Press"})
ok("[title]" in got[0] and "title" in got[1], "352 (48.2): a missing title is listed with the blanks", got)

import kit_labmore  # noqa: E402
hl = module("kit-homelab", k)
put(k / "homelab/lab.json", {"machines": [{"name": "Box", "host": "10.0.0.9", "draw": {"watts": 200, "idle": 100}, "services": [], "gpus": [], "drivers": {}}]})
put(k / ".install/logs/lane-2026-12.jsonl", json.dumps({"lane": "personal", "outcome": "ok", "seconds": 60, "saved_usd": 0.1}) + "\n")
out = {}
for at in ("2026-12-30T00:00:00", "2026-12-30T18:00:00"):
    os.environ["KIT_NOW"] = at
    out[at] = said_by(kit_labmore.cmd_pays, hl, ["--kwh", "0.50", "--month", "2026-12"])
os.environ["KIT_NOW"] = "2026-12-30T09:00:00"
a, b = out.values()
ok("$36.00" not in a[1] and "$34.80 more" in a[1] and "$35.70 more" in b[1], "352 (50.1): today's hours so far are in this month's figure", out)

import kit_libmarks  # noqa: E402
import random  # noqa: E402
rnd, vocab, bad = random.Random(5), "sea lamp pier tide rope bell fog mast gull sand oar net".split(), 0
B = types.SimpleNamespace
for n in range(1500):
    ws = [rnd.choice(vocab) for _ in range(120)]
    i, size = rnd.randrange(0, 100), rnd.randrange(4, 9)
    bk = object.__new__(kit_libmarks.Book)
    bk.words, bk.where, bk.at = ws, ["p"] * len(ws), {}
    for j, w in enumerate(ws):
        bk.at.setdefault(w, []).append(j)
    with patched(kit_libmarks.Book, said=lambda self, a, b: " ".join(self.words[a:b])):
        got = kit_libmarks.places(" ".join(ws[i:i + size]), bk)
    bad += not got or got[0][0] != 1.0
ok(not bad, "352 (50.2): a highlight that's word for word in the book is found as it is", bad)

import sqlite3  # noqa: E402
import kit_libpassage  # noqa: E402
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE docs (id INTEGER PRIMARY KEY, path, collection, title, ext, mtime, tags, rel)")
db.execute("CREATE VIRTUAL TABLE fts USING fts5(title, rel, tags, body)")
for i in range(1, 5):
    db.execute("INSERT INTO docs VALUES (?, ?, 'c', ?, '.md', 0, '', ?)", (i, f"/d/{i}.md", f"T{i}", f"{i}.md"))
    db.execute("INSERT INTO fts (rowid, title, rel, tags, body) VALUES (?, ?, ?, '', 'lamps along the harbour wall')", (i, f"T{i}", f"{i}.md"))
with patched(kit_libpassage, READ=3):
    got = [kit_libpassage.find(db, "lamps along harbour wall".split(), ids)[1:] for ids in ([1, 2, 3], [1, 2, 3, 99], [1, 2, 3, 4])]
ok(got == [(3, False), (3, False), (3, True)], "352 (51.2): more are left only when there are", got)

put(lib / "std/Fog Signal Study.md", "Status: Withdrawn\n\nThe horns.\n")
put(lib / "std/Fog Signal Study.txt", "Status: Withdrawn\n\nThe horns.\n")
run(k, "kit-library", "index")
rc, out, err = run(k, "kit-library", "withdrawn", put(TMP / "guide.md", "# One\n\nFollow the Fog Signal Study here.\n"))
ok(rc == 1 and "names it" in out and "current one" not in out, "352 (51.4): two copies of a withdrawn document aren't a current one", (rc, out, err))

import kit_onelog  # noqa: E402
put(k / ".install/logs/2026-12-29.log", "== Tue Dec 29 07:00:00 EST 2026 start weekly\n== Tue Dec 29 07:01:00 EST 2026 end weekly rc=0\n== Tue Dec 29 08:09:00 EST 2026 end morning rc=1\n")
got = [(r["who"], r["what"], r["failed"]) for r in kit_onelog.rows(k, dt.date(2026, 12, 29), dt.date(2026, 12, 29))[0] if r["kind"] == "ran"]
ok(any("morning" in w and "start" in x and bad for w, x, bad in got) and sum("weekly" in w for w, _x, _b in got) == 1, "352 (53.2): a run whose start was torn out still has its row, and a whole one has one", got)

import kit_permissions  # noqa: E402
k2 = kit("holds")
ok(kit_permissions.held_tools(k2) == [], "352 (54.3): a Kit with no record yet holds nothing")
put(k2 / kit_permissions.TOOLWATCH_HELD_REL, {"held": ["mcp__a__b"]})
ok(kit_permissions.held_tools(k2) == ["mcp__a__b"], "352 (54.3): the copy answers for a record that's gone")
put(k2 / kit_permissions.TOOLWATCH_HELD_REL, '{"held": ["mcp__a')
got = said_by(kit_permissions.held_tools, k2)
ok(isinstance(got[0], kit_permissions.HoldsUnreadable), "352 (54.3): with the record gone and its copy damaged, no run starts", got)

run(k, "kit-privacy", "places", "allow", "files.example.org", "--why", "the forms")
rc, out, err = run(k, "kit-privacy", "places", "remove", "fils.example.org")
ok(rc == 1 and "isn't on your list" in err and "files.example.org" in err and "files.example.org" in run(k, "kit-privacy", "places")[1], "352 (55.4): a mistyped address isn't called removed", (rc, out, err))
ok(run(k, "kit-privacy", "places", "remove", "files.example.org")[0] == 0, "352 (55.4): the right one still is")

import kit_queue  # noqa: E402
if os.name != "nt":
    kit_queue.write(["# Queue"], TMP / "q/QUEUE.md") if (TMP / "q").mkdir() is None else None
    ok(oct((TMP / "q/QUEUE.md").stat().st_mode & 0o777) == "0o600", "352 (58.4): a list made again is yours alone")

log = put(TMP / "CHANGELOG.md", "# Changelog\n\n## 1.2.0\n\n- A thing.\n")
plan2 = put(TMP / "plan2.md", "# Plan\n\n4. Mend the harbour lamps: now.\n\n4. Paint the long pier: later.\n")
plan1 = put(TMP / "plan1.md", "# Plan\n\n1. Mend the harbour lamps: soon. Was 4.\n")
rc, out, err = run(k, "kit-release", "plan", plan1, "--changelog", log, "--earlier", plan2, "--json")
got = json.loads(out) if out.startswith("{") else {}
ok(got.get("earlier_twice") == [4] and [x["state"] for x in got.get("followed", [])] == ["same"], "352 (59.4): a number used twice on the earlier plan is said, and both titles count", (rc, out, err))

held = k / ".install/state/restday-held.jsonl"
ONE = json.dumps({"held": "2026-12-26T10:00:00", "until": "2026-12-26T18:00:00", "kind": "rest", "source": "x", "text": "first text"})
TORN = '{"held": "2026-12-26T11:00:00", "text": "the secret wor'
REST = f"""
import sys
sys.path.insert(0, {str(REPO / "shared")!r})
import kit_restday as r
got = r.held()
print([x["text"] for x in got])
r.clear(got)
"""
put(held, ONE + "\n" + TORN + "\n")
r = subprocess.run([sys.executable, "-c", REST], capture_output=True, text=True, encoding="utf-8", env=env(k), timeout=60)
aside = held.with_name(held.name + ".unreadable")
ok("first text" in r.stdout and "can't be read" in r.stderr and "secret" not in r.stderr and aside.exists() and TORN in aside.read_text(encoding="utf-8") and not (held.exists() and held.read_text(encoding="utf-8").strip()),
   "352 (60.4): a damaged held text is kept aside and said, and the others still go", (r.stdout, r.stderr, [p.name for p in held.parent.iterdir()]))
if os.name != "nt":
    ok(oct(aside.stat().st_mode & 0o777) == "0o600" if aside.exists() else False, "352 (60.4): what's kept aside is yours alone")
put(held, TORN + "\n")
r = subprocess.run([sys.executable, "-c", REST], capture_output=True, text=True, encoding="utf-8", env=env(k), timeout=60)
ok(aside.exists() and aside.read_text(encoding="utf-8").count(TORN) == 2 and "can't be read" in r.stderr, "352 (60.4): and so is a file with nothing readable in it", (r.stdout, r.stderr))

import kit_setup  # noqa: E402
src, dest = TMP / "sk/src", TMP / "sk/dest"
put(src / "one/SKILL.md", "first\n")
kit_setup.install_skills(src, dest)
put(src / "one/SKILL.md", "second\n")
real = os.replace


def stop(a, b, *c):
    if str(b) == str(dest / "one"):
        raise Cut
    return real(a, b, *c)


with patched(kit_setup.os, replace=stop):
    try:
        kit_setup.install_skills(src, dest)
    except Cut:
        pass
left = [f.read_text(encoding="utf-8") for f in dest.glob(".one*/SKILL.md")] + [f.read_text(encoding="utf-8") for f in dest.glob("one/SKILL.md")]
ok("first\n" in left, "352 (64.1): an install stopped at the swap still has the old skill", left)
kit_setup.install_skills(src, dest)
ok((dest / "one/SKILL.md").read_text(encoding="utf-8") == "second\n" and not list(dest.glob(".one*")), "352 (64.1): the next one finishes it, with nothing left over", list(dest.iterdir()))

import kit_turnback  # noqa: E402
steps = [(t, 10, None, False) for t in ("Turn off the cache", "Turn on the cache warmer", "Turn on the cache")]
got = kit_turnback.put_back(steps)
ok(dict(got) == {1: 3}, "352 (69.4): the step that names the same thing is the one that puts it back", got)
got = kit_turnback.put_back(steps[:2])
ok(dict(got) == {1: 2} and 1 in getattr(got, "near", ()), "352 (69.4): one that only looks like it is called that", (got, getattr(got, "near", None)))

if os.name != "nt":
    top = pathlib.Path(kit_undo.folder(str(k)))
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        gone = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True).stdout.strip()
        # real clock: a copy is called old by the day it is now
        old = (dt.datetime.now() - dt.timedelta(days=2)).strftime("%Y%m%d-%H%M%S") + "000000"
        for pid in (child.pid, gone):
            put(top / f"{old}-{pid}/copy", "x")
        import kit_runs  # noqa: E402
        # real clock: the program has to have started before the copy above
        with patched(kit_runs, _program=lambda pid: (dt.datetime.now().timestamp() - 3 * 86400, "")):
            kit_undo.prune(str(k))
        ok((top / f"{old}-{child.pid}").exists() and not (top / f"{old}-{gone}").exists(), "352 (69.3): a program still running keeps its copies; one that ended doesn't", [p.name for p in top.iterdir()])
    finally:
        child.kill()
        child.wait()

from ppmx import client as ppmx_client  # noqa: E402
clock = [1000.0]
c = object.__new__(ppmx_client.Client)
import threading  # noqa: E402
c._lock, c._clock, c._calls, c._sleep = threading.Lock(), lambda: clock[0], {}, lambda s: None
c.settings = types.SimpleNamespace(rate_per_minute=5)
for n in range(1001):
    c._pace(f"t{n}")
ok(len(c._calls) == 1001, "352 (72.3): callers in the last minute are all kept", len(c._calls))
clock[0] += 61
c._pace("new")
ok(len(c._calls) == 1, "352 (72.3): those quiet for a minute are forgotten", len(c._calls))

ps = (REPO / "platform/windows/install.ps1").read_text(encoding="utf-8-sig")
ok(re.search(r"\$trialPy --again \}\s*\n\s*if \(\$LASTEXITCODE -ne 0\)", ps), "352 (82.3): the Windows installer says when the switched-off names came back")
calls = json.loads((REPO / "shared/data/sweeps.json").read_text(encoding="utf-8"))
ok("the held texts again. One that timed out goes on" not in json.dumps(calls), "352 (40.1): the sweep no longer says a held text can arrive twice")

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(bool(fails))
