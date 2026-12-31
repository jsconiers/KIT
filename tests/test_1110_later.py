#!/usr/bin/env python3
"""1.10, the later findings and the loose ends: files saved in the Strict format read the same in the commands that still read them directly, an event
with no end takes an hour, a yearly rule looks at the whole year, and what the review of shared/bin and shared/*.py found that held up.
Made-up files in throwaway folders; no network, calendar, text, or model.

Run: python3 tests/test_1110_later.py"""
import argparse
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "shared"), str(REPO / "tests")]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-later-")).resolve()
KIT = TMP / "kit"
for k in [k for k in os.environ if k.startswith(("KIT_", "XPC_", "WSJF_", "RELEASE_", "BACKUP_"))]:
    del os.environ[k]
os.environ.update(HOME=str(TMP), USERPROFILE=str(TMP), KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_NOSYSTEM="1",
                  GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="kit-test", GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="kit-test")
CONFIG = KIT / ".install/shared/morning/config"
CONFIG.parent.mkdir(parents=True)
CONFIG.write_text('OWNER_NAME="Pat"\n', encoding="utf-8")
(KIT / "memory/context").mkdir(parents=True)
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{TMP / 'library'}`\n", encoding="utf-8")
(KIT / "briefs").mkdir()
import docfixtures as F  # noqa: E402
import kit_archdocs  # noqa: E402
import kit_author_royalties  # noqa: E402
import kit_daily as kd  # noqa: E402
import kit_ledger  # noqa: E402
import kit_partsign  # noqa: E402
import kit_recur  # noqa: E402
import kit_setup  # noqa: E402
import kit_texts  # noqa: E402
import kit_xlsx  # noqa: E402
import kit_mdtable as mdtable  # noqa: E402
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1200]}"))
    if not cond:
        fails.append(what)


def run(tool, *args, **env):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, **env), timeout=120, cwd=str(TMP), stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr


def load(tool):
    ld = importlib.machinery.SourceFileLoader("later_" + tool.replace("-", "_"), str(REPO / "shared/bin" / tool))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
    ld.exec_module(m)
    return m


def strict(path):
    """Its twin, of the same name in a folder beside its own, with every part's addresses written the strict way."""
    out = path.parent.parent / "strict" / path.parent.name / path.name
    out.parent.mkdir(parents=True, exist_ok=True)

    def one(m):
        kind = m.group(2).replace(b"extended-properties", b"extendedProperties").replace(b"custom-properties", b"customProperties")
        return b"http://purl.oclc.org/ooxml/" + m.group(1) + b"/" + kind
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(out, "w") as b:
        for n in a.namelist():
            b.writestr(n, re.sub(rb"http://schemas\.openxmlformats\.org/(wordprocessingml|presentationml|drawingml|officeDocument|spreadsheetml)/2006/([\w/-]+)", one, a.read(n)))
    return out


def strict_files():
    d = TMP / "docs"
    d.mkdir()
    (TMP / "tracker").mkdir()
    ia = F.docx(d / "payments-ia-v1.docx", [("h1", "Purpose"), ("p", "The hub replaces two old gateways."), ("h1", "Requirements"),
                                          ("table", [["ID", "Requirement"], ["REQ-001", "The hub must fail over in an hour"]]),
                                          ("h1", "Open questions"), ("p", "Who owns the certificates?")])
    twin = strict(ia)
    for tool, words, want in (("kit-onepager", ["FILE", "--json"], "old gateways"), ("kit-trace", ["--ia", "FILE", "--json"], "REQ-001"),
                              ("kit-questions", ["extract", "FILE", "--project", TMP / "tracker"], "certificates")):
        got = []
        for p in (ia, twin):
            r = run(tool, *[p if w == "FILE" else w for w in words])
            got.append((r[0], r[1].replace("\\\\", "\\").replace(str(p), "FILE").replace(str(p.parent), "FOLDER")))
        ok(got[0] == got[1] and want in got[1][1], f"{tool}: the same of a strict file", got)
    book = TMP / "docs/report.xlsx"
    kit_xlsx.write(book, [kit_xlsx.Sheet("Sales", ["Title", "Units"], [["The Long Road", 12]])])
    a, b = kit_author_royalties.xlsx_sheets(book), kit_author_royalties.xlsx_sheets(strict(book))
    ok(a == b and "The Long Road" in str(b), "a sales report saved strict has its rows", b)
    g = load("kit-glossary")
    doc = F.docx(d / "design.docx", [("h1", "Purpose"), ("p", "The RTO is four hours.")])
    named = d / "named.docx"
    with zipfile.ZipFile(doc) as x, zipfile.ZipFile(named, "w") as y:                     # another program's file: its own name for Word's words
        for n in x.namelist():
            y.writestr(n, x.read(n).replace(b"xmlns:w=", b"xmlns:q=").replace(b"<w:", b"<q:").replace(b"</w:", b"</q:").replace(b" w:", b" q:") if n.endswith(".xml") else x.read(n))
    out = d / "with-terms.docx"
    try:
        g.insert_docx(strict(named), out, [{"term": "RTO", "meaning": "Recovery time objective", "definition": "Recovery time objective"}], "Glossary")
        with zipfile.ZipFile(out) as z:
            x = z.read("word/document.xml").decode("utf-8")
    except Exception as e:  # noqa: BLE001 - what the old code did is what the check is about
        x = repr(e)
    ok("Recovery time objective" in x and "<w:" not in x and "purl.oclc.org" in x, "kit-glossary writes its table into a strict file in the file's own terms", x[-900:])
    kb = load("kit-bundle")
    custom = {"_dlc_DocId": "KIT-1-2"}
    source, copy = F.docx(d / "s.docx", [("p", "One.")], custom=custom), F.docx(d / "c.docx", [("p", "Two.")], custom=custom)
    said = []
    kb.sp_item, was = (lambda p: None), kb.sp_item
    for a, b in ((source, strict(copy)), (strict(source), copy)):
        try:
            kb.for_copy(a, b, TMP / "carried.docx")
            said.append("built")
        except kb.Blocked as e:
            said.append(str(e))
        except Exception as e:  # noqa: BLE001
            said.append(repr(e))
    kb.sp_item = was
    ok(all("Strict Open XML" in s for s in said), "kit-bundle won't put one format's Document ID in a file of the other, and says what to do", said)


def calendar():
    got = lambda rule, first=dt.date(2026, 1, 1), stop=dt.date(2027, 12, 31): [x.isoformat() for x in kit_recur.dates(kit_recur.parse(rule), first, stop) or []]  # noqa: E731
    ok(got("FREQ=YEARLY;BYDAY=20MO") == ["2026-05-18", "2027-05-17"], "a yearly rule's 20th Monday is the year's", got("FREQ=YEARLY;BYDAY=20MO"))
    ok(got("FREQ=YEARLY;BYDAY=-1FR") == ["2026-12-25", "2027-12-31"], "and its last Friday", got("FREQ=YEARLY;BYDAY=-1FR"))
    ok(len(got("FREQ=YEARLY;BYMONTHDAY=13")) == 24, "a day of the month with no month is in every month", got("FREQ=YEARLY;BYMONTHDAY=13"))
    ok(got("FREQ=YEARLY;BYDAY=FR;BYMONTHDAY=13") == ["2026-02-13", "2026-03-13", "2026-11-13", "2027-08-13"], "both together: the year's Friday the 13ths", got("FREQ=YEARLY;BYDAY=FR;BYMONTHDAY=13"))
    ok(got("FREQ=YEARLY;BYMONTH=1,3;BYDAY=MO;BYSETPOS=-1") == ["2026-03-30", "2027-03-29"], "BYSETPOS picks from the year's, not each month's", got("FREQ=YEARLY;BYMONTH=1,3;BYDAY=MO;BYSETPOS=-1"))
    ok(got("FREQ=YEARLY;BYMONTH=11;BYDAY=4TH") == ["2026-11-26", "2027-11-25"] and got("FREQ=YEARLY", dt.date(2024, 2, 29), dt.date(2028, 12, 31)) == ["2024-02-29", "2028-02-29"],
       "(a month's fourth Thursday and a plain yearly date are as they were)")
    evs = TMP / "events.json"
    evs.write_text(json.dumps([{"title": "Design review", "start": "2026-12-11T10:00"}, {"title": "Vendor call", "start": "2026-12-11T14:00", "end": "to be set"}]), encoding="utf-8")
    busy = load("kit-holds").busy_events(str(evs))
    ok([(e["end"] - e["start"]).seconds for e in busy] == [3600, 3600], "kit-holds keeps an hour clear for an event with no end", busy)
    mp = load("kit-meetprep")
    got2 = mp.load_events(argparse.Namespace(json=str(evs)))
    ok([(e["end"] - e["start"]).seconds for e in got2] == [3600, 3600], "kit-meetprep gives it the hour too, and keeps one whose end is a word", got2)


def queue():
    q = KIT / "QUEUE.md"
    q.write_text("# Queue\n\n## Pat\n\n- [ ] **Read C:\\Work\\Q3 plans\\budget.xlsx on the train** [anywhere]\n- [ ] **Skim ~/My Files/pay letter.docx tonight** [anywhere]\n"
                 "- [ ] **Fix salaries.csv** [anywhere]\n\n## Kit\n\n## Waiting on others\n\n## Done\n", encoding="utf-8")
    r = run("todo", "--anywhere")
    ok("train" in r[1] and "Skim" in r[1] and not re.search(r"budget|Q3|Work|letter|Files|salaries", r[1]), "a borrowed computer sees no piece of a path or a file's name", r)
    run("todo", "sprint", "start", "One", "11-Dec-2026", "20-Dec-2026")
    run("todo", "sprint", "add", "Patch the gateway", "M")
    s = q.read_text(encoding="utf-8")
    line = next(ln for ln in s.splitlines() if "Patch the gateway" in ln)
    q.write_text(s.replace(line, line + " (roadmap: Edge)\nAsk the vendor about the freeze"), encoding="utf-8")
    r = run("todo", "sprint", "close")
    after = q.read_text(encoding="utf-8")
    ok("Ask the vendor about the freeze" in after, "closing a sprint keeps what you wrote under it", (r, after))
    r = run("todo", "sprint", "start", "One", "21-Dec-2026", "31-Dec-2026")
    after = q.read_text(encoding="utf-8")
    ok("(roadmap: Edge)" in after and after.count("Ask the vendor about the freeze") == 1 and after.count("Patch the gateway") == 1, "so does starting the next, and a carried item keeps its roadmap", (r, after))
    first = (KIT / "briefs/sprint-one.md").read_text(encoding="utf-8")
    run("todo", "sprint", "close")
    ok((KIT / "briefs/sprint-one.md").read_text(encoding="utf-8") == first and (KIT / "briefs/sprint-one-2026-12-21.md").exists(), "a second sprint of one name doesn't write over the first's summary",
       [p.name for p in (KIT / "briefs").iterdir()])


def small_commands():
    ws = load("kit-wsjf")
    ws.overrides = lambda: {"DM-1": {"size": 0.2}}
    reg = TMP / "register.md"
    reg.write_text("| # | Title | Status | Priority | Size |\n|---|---|---|---|---|\n| DM-1 | Patch it | Open | P2 | S |\n", encoding="utf-8")
    e = ws.score(reg)[0]
    ok(e["size"] == 0.5 and "0.5, the least" in e["why"]["size"], "a size under the least one says what it counts as", e)
    (TMP / "library/demands").mkdir(parents=True, exist_ok=True)
    shutil.copy(reg, TMP / "library/demands/REGISTER.md")
    on = run("kit-wsjf", "brief")
    CONFIG.write_text("OWNER_NAME=\"Pat\"\nWSJF_BRIEF='OFF'\n", encoding="utf-8")
    off = run("kit-wsjf", "brief")
    CONFIG.write_text('OWNER_NAME="Pat"\n', encoding="utf-8")
    ok(on[1].strip() and not off[1].strip(), "WSJF_BRIEF off counts however it's written", (on, off))
    ia, gds = TMP / "ia.md", TMP / "gds.md"
    ia.write_text("# Hub IA\n\n## 3. Requirements\n\nThe platform must run active-active.\n\n## 5. Recovery\n\nThe batch tier runs active-passive.\n", encoding="utf-8")
    gds.write_text("# Hub GDS\n\n## 4. Deployment\n\nThe service runs as a single node.\nThe service runs pilot light.\n", encoding="utf-8")
    r = run("kit-iadrift", "--ia", ia, "--gds", gds, "--json")
    items = [i for i in json.loads(r[1])["items"] if " and " in str(i.get("ia")) and i.get("ia_evidence")]
    ok(items and {e["section"][:1] for e in items[0]["ia_evidence"]} == {"3", "5"}, "kit-iadrift: an IA that says two things is quoted for both", r[1])
    (KIT / "briefs/pending-commitments.md").write_text("# Promises\n\n| ID | Status | What | To | Due | Source | Found |\n|---|---|---|---|---|---|---|\n"
                                                       "|C1|proposed|Send the port list|Network lead|11-Dec-2026|sent mail|10-Dec-2026|\n", encoding="utf-8")
    kw = load("kit-wrap")
    ok("Send the port list" in str(kw.unfinished(dt.date(2026, 12, 10), dt.date(2026, 12, 11))["promises"]), "kit-wrap counts a promise typed with no spaces round its bars")
    (KIT / "briefs/pending-commitments.md").write_bytes(b"| C1 | proposed | Caf\xe9 | x | y | z | w |\n")
    ok("can't be read" in str(kw.unfinished(dt.date(2026, 12, 10), dt.date(2026, 12, 11))["file"]), "and says so when the list can't be read")
    (KIT / "briefs/pending-commitments.md").unlink()
    h = run("kit-signoff", "--help")[1]
    ok('"unresolved"' in h, "kit-signoff's help names unresolved")


def architecture():
    docs = TMP / "library/artifacts/hub/drafts"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "hub-gds-v1.md").write_text("# Hub GDS\n\n## Recovery\n\nThe RTO is agreed later, and the RPO is 4 hours.\n", encoding="utf-8")
    r = run("kit-precedent", "assume", "RTO", "4 hours")
    ok("RTO of 4 hours: 0 documents" in r[1], "another subject's value isn't this one's", r)
    (docs / "hub-gds-v1.md").write_text("# Hub GDS\n\n## Recovery\n\nThe RTO and RPO are 4 hours.\n", encoding="utf-8")
    r = run("kit-precedent", "assume", "RTO", "4 hours")
    ok("RTO of 4 hours: 1 document" in r[1], "(two named together share one)", r)
    saved = {}
    desk, was = kit_archdocs.desk, (kit_archdocs.desk.load, kit_archdocs.desk.save)
    desk.load, desk.save = (lambda *a, **k: json.loads(json.dumps(saved or {"rows": []}))), (lambda p, d, prog: saved.update(d))
    for v in ("5", "Rev. 5", "6"):
        kit_archdocs.cmd_standards(["moved", "NIST SP 800-53", v])
    desk.load, desk.save = was
    ok(saved["rows"][0]["was"] == ["5"], 'a standard moved from "5" to "Rev. 5" hasn\'t moved', saved)
    proj = TMP / "project"
    proj.mkdir()
    row = lambda d, sec, v: f"| {d} | hub.docx | 1 | Security | {sec} | {v} |  | {'a' * 64} | hub.docx |"  # noqa: E731
    top = "| " + " | ".join(kit_partsign.HEAD) + " |\n" + "|" + "---|" * len(kit_partsign.HEAD) + "\n"
    (proj / kit_partsign.LEDGER).write_text("# Sign-offs\n\n" + top + row("05-Dec-2026", "Risks", "approved") + "\n\n" + row("06-Dec-2026", "Scope", "approved") + "\n"
                                            + row("01-Dec-2026", "Risks", "returned") + "\n", encoding="utf-8")
    rows = kit_partsign.read(proj, mdtable, kd)
    ok([r["section"] for r in rows] == ["Risks", "Risks", "Scope"], "a blank line among the sign-offs loses none of them", rows)
    ok([r["verdict"] for r in rows if r["section"] == "Risks"] == ["returned", "approved"], "and the ruling with the later date is the later one, wherever it's written", rows)


def interest():
    reg = TMP / "library/tech-debt"
    td = load("kit-techdebt")
    path = pathlib.Path(td.register_path(None))
    path.parent.mkdir(parents=True, exist_ok=True)
    a = run("kit-techdebt", "add", "Old batch server", "--system", "Hub", "--risk", "high", "--owner", "Platform lead", "--write")
    ident = re.search(r"TD-\d+", (path.read_text(encoding="utf-8") if path.exists() else "") + a[1])
    if not ident:
        return ok(False, "(a debt item to note against)", (a, reg))
    for what, on in (("the later one", "08-Dec-2026"), ("the earlier one", "01-Dec-2026")):
        run("kit-techdebt", "interest", "note", ident.group(0), what, "--hours", "2", "--on", on)
    r = run("kit-techdebt", "interest")
    ok("last: the later one" in r[1], "the last cost is the latest by its date, not the last typed", r)


def setup():
    dest = TMP / "skills"
    src = TMP / "skills-src"
    (src / "one").mkdir(parents=True)
    (src / "one/SKILL.md").write_text("first", encoding="utf-8")
    kit_setup.install_skills(src, dest)
    (src / "one/SKILL.md").write_text("second", encoding="utf-8")
    real = kit_setup.shutil.copytree

    def stops(a, b, **k):
        os.makedirs(b)
        raise OSError("the disk is full")
    kit_setup.shutil.copytree = stops
    try:
        kit_setup.install_skills(src, dest)
    except OSError:
        pass
    kit_setup.shutil.copytree = real
    left = (dest / "one/SKILL.md").read_text(encoding="utf-8") if (dest / "one/SKILL.md").exists() else "gone"
    again = kit_setup.install_skills(src, dest)
    ok(left == "first" and again[1] == ["one"] and (dest / "one/SKILL.md").read_text(encoding="utf-8") == "second" and [p.name for p in dest.iterdir()] == ["one"],
       "a skill whose copy stopped halfway is still there, and is Kit's to refresh the next time", (left, again))
    target = TMP / "settings-like.json"
    target.write_text("old", encoding="utf-8")
    os_replace = kit_setup.os.replace

    def no(*a):
        raise OSError("held")
    kit_setup.os.replace = no
    try:
        kit_setup.write_text_atomic(target, "new")
    except OSError:
        pass
    kit_setup.os.replace = os_replace
    ok(not list(TMP.glob(".settings-like.json*")) and target.read_text(encoding="utf-8") == "old", "a save that fails leaves no copy beside the file", list(TMP.glob(".settings-like.json*")))
    keep, keep2 = kit_setup.save_settings, kit_setup.MANIFEST

    def halt(*a, **k):
        raise KeyboardInterrupt
    kit_setup.save_settings = halt
    try:
        kit_setup.cmd_activate(argparse.Namespace())
    except KeyboardInterrupt:
        pass
    kit_setup.save_settings = keep
    ok(keep2.exists() and json.loads(keep2.read_text(encoding="utf-8"))["settings"]["added"]["allow"] and str(TMP) in str(keep2), "what the install adds is on record before it's added", keep2)
    kit_setup.cmd_activate(argparse.Namespace())
    man = json.loads(keep2.read_text(encoding="utf-8"))["settings"]["added"]["allow"]
    have = json.loads(kit_setup.SETTINGS.read_text(encoding="utf-8"))["permissions"]["allow"]
    ok(len(man) == len(set(man)) and set(man) == set(have), "and an install run again after a stop records each once", (len(man), len(set(man)), len(have)))


def other_encoding():
    """A starter file saved in another encoding is one you edited: the install keeps it, and goes on."""
    dest = TMP / "agent.md"
    dest.write_bytes("---\nname: x\n---\nCaf\u00e9\n".encode("latin-1"))
    said = []
    try:
        said.append(kit_setup._scaffold_agent(pathlib.Path("agents/x.md"), dest, "---\nname: x\n---\nKit's\n", "10-Dec-2026", {}))
    except UnicodeDecodeError as e:
        said.append(repr(e))
    pack, was = TMP / "pack", kit_setup.REPO
    (pack / "kit/memory").mkdir(parents=True)
    (pack / "kit/memory/notes.md").write_text("Kit's\n", encoding="utf-8")
    notes = kit_setup.KIT / "memory/notes.md"
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_bytes(b"Caf\xe9\n")
    kit_setup.REPO = pack
    try:
        kit_setup.cmd_scaffold(argparse.Namespace())
    except UnicodeDecodeError as e:
        said.append(repr(e))
    except Exception:  # noqa: BLE001 - this package has only the one file, so what comes after the starter files may stop
        pass
    kit_setup.REPO = was
    ok(said == ["kept"] and notes.read_bytes() == b"Caf\xe9\n", "a file you saved in another encoding is kept as yours, and doesn't stop the install", said)


def texts():
    log = kit_texts.sent_log()
    log.parent.mkdir(parents=True, exist_ok=True)
    # real clock: a sent text is looked for by how long ago it went
    row = json.dumps({"id": "a1", "t": dt.datetime.now().timestamp(), "source": "brief", "text": "Lunch moved"}) + "\n"
    log.write_text(row, encoding="utf-8")
    waiting = log.parent / (".sent-texts-x" + kit_texts.WAITING)
    waiting.write_text(row, encoding="utf-8")
    keep = kit_texts.expire
    kit_texts.expire = lambda: None                                 # as when another run holds the log
    ok([r["text"] for r in kit_texts.sent()] == ["Lunch moved"], "a text in the log and still waiting is one text", kit_texts.sent())
    kit_texts.expire = keep
    locked, rep = kit_ledger.locked, kit_texts.os.replace

    def busy(*a, **k):
        raise kit_ledger.LedgerBusy("busy")

    def no(*a):
        raise OSError("held")
    kit_ledger.locked, kit_texts.os.replace = busy, no
    kit_texts._rewrite({"id": "b2", "t": 1, "text": "private"})
    kit_ledger.locked, kit_texts.os.replace = locked, rep
    ok(not list(log.parent.glob("*.part")), "a text that couldn't be set aside leaves no copy behind", list(log.parent.glob("*.part")))


def release():
    kr = load("kit-release")
    bad = TMP / "release-1.7.0.json"
    said = []
    for text in ('{"steps": {"push"', "[]"):
        bad.write_text(text, encoding="utf-8")
        try:
            said.append(kr.earlier_record(bad, {"repo": "a/b", "url": ""}, "c0ffee"))
        except kr.Stop as e:
            said.append(str(e))
        except AttributeError as e:
            said.append(repr(e))
    ok(all("can't be read" in str(s) and "nothing pushed" in str(s) for s in said), "an earlier publish's record that can't be read stops this one", said)
    repo = TMP / "clone"
    for d in ("kit", "shared/bin", "docs"):
        (repo / d).mkdir(parents=True)
    git = lambda *a: subprocess.run(["git", *a], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", timeout=60).stdout  # noqa: E731
    shutil.copy2(REPO / "shared/bin/kit-release", repo / "shared/bin/kit-release")
    shutil.copy2(REPO / "shared/kit_runconfig.py", repo / "shared/kit_runconfig.py")
    (repo / "VERSION").write_text("1.6.3\n", encoding="utf-8")
    (repo / "docs/GUIDE.md").write_text("# Guide\n", encoding="utf-8")
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n### Added\n- A thing.\n\n## [1.6.3] - 2026-11-03\n\n### Fixed\n- An older fix.\n", encoding="utf-8")
    build = repo / "shared/build.py"
    build.write_text("import pathlib, sys\npathlib.Path('docs/new page.pdf').write_text('x')\nsys.exit(3)\n", encoding="utf-8")
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "start")
    r = subprocess.run([sys.executable, str(repo / "shared/bin/kit-release"), "1.7.0", "--no-zip", "--build-docs", f'"{sys.executable}" shared/build.py'], cwd=str(repo), capture_output=True,
                       text=True, encoding="utf-8", timeout=120)
    ok("--build-docs failed" in r.stderr and not (repo / "docs/new page.pdf").exists() and not git("status", "--porcelain", "--", "docs").strip(), "a documents build that fails leaves none of its new files",
       (r.stdout, r.stderr, git("status", "--porcelain")))
    claims = TMP / "claims"
    claims.mkdir()
    shutil.copytree(REPO / "shared", TMP / "whole/shared", ignore=shutil.ignore_patterns("__pycache__"))
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(TMP / "whole"), timeout=60)
    shutil.copy2(REPO / "VERSION", TMP / "whole/VERSION")
    r = subprocess.run([sys.executable, str(TMP / "whole/shared/bin/kit-release"), "claims", "--remote", str(TMP / "no-remote")], cwd=str(TMP / "whole"), capture_output=True, text=True,
                       encoding="utf-8", env=dict(os.environ, RELEASE_CLAIMS_DIR=str(claims)), timeout=120)
    ok("released from another clone may read as open" in r.stderr, "claims says when the remote's tags couldn't be read", r)


def offsite():
    kb = load("kit-backup")
    d = TMP / "archives"
    d.mkdir()
    now = dt.datetime.now()                              # real clock: which archive is dated ahead is told from the time it is
    names = [f"kit-backup-{now + dt.timedelta(days=n):%Y%m%d-%H%M%S}.tar.gz.enc" for n in (-3, 40, -1)]
    for n in names:
        (d / n).write_bytes(n.encode())
    there = TMP / "elsewhere"
    r = run("kit-backup", "offsite", "--to", there, BACKUP_DIR=str(d), BACKUP_OFFSITE_KEEP="2")
    got = sorted(p.name for p in there.glob("*.enc")) if there.is_dir() else []
    ok(got == [names[0], names[2]], "a backup dated ahead of today doesn't keep the real newest ones off the other copy", (got, r))
    ok(kb.made_at(names[0]) is not None, "(the date is read from the name)")


for part in (strict_files, calendar, queue, small_commands, architecture, interest, setup, other_encoding, texts, release, offsite):
    try:
        part()
    except Exception as e:  # noqa: BLE001 - one part that stops doesn't hide the others
        import traceback
        ok(False, f"{part.__name__} ran to its end", traceback.format_exc()[-700:] if e else "")
print("all passed" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
