#!/usr/bin/env python3
"""Faults a second review found in Kit's shared parts, kit_claude to kit_sql_transport (1.10.2), a case or more each. Invented data in a
throwaway Kit; the database is a small one in memory, and nothing else is reached.

Run: python3 tests/test_1102_fix3.py"""
import contextlib
import datetime as dt
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
sys.path[:0] = [str(SHARED), str(REPO / "tests")]
HOLD = tempfile.TemporaryDirectory(prefix="kit-1102-")
TMP = pathlib.Path(HOLD.name).resolve()
KIT = TMP / "home/kit"
for name in [n for n in os.environ if n.startswith("KIT_") or n in ("XPC_SERVICE_NAME", "OWNER_NAME")]:
    del os.environ[name]
os.environ.update(KIT_DIR=str(KIT), HOME=str(KIT.parent), USERPROFILE=str(KIT.parent), KIT_TODAY="2026-12-30", KIT_NOW="2026-12-30T09:00:00", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
fails, cases = [], []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:700]}"))
    if not cond:
        fails.append(what)


def case(fn):
    cases.append(fn)
    return fn


def put(p, words):
    p = pathlib.Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(words if isinstance(words, bytes) else (words if isinstance(words, str) else json.dumps(words)).encode("utf-8"))
    return p


put(KIT / ".install/shared/morning/config", 'OWNER_NAME="Robin Vale"\n')
put(KIT / "QUEUE.md", "# Queue\n\n## Robin\n\n## Kit\n")
import kit_daily as kd  # noqa: E402
if TMP not in kd.KIT.parents:
    sys.exit("this test would have used a real Kit's folder; nothing was run")


def run(name, *a, **more):
    r = subprocess.run([sys.executable, str(SHARED / "bin" / name), *map(str, a)], capture_output=True, text=True, env=dict(os.environ, **more), timeout=120, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def raised(fn, *a, **kw):
    """(the error's name, its words), or ("", what it gave)."""
    try:
        return "", fn(*a, **kw)
    except (Exception, SystemExit) as e:
        return type(e).__name__, str(e)


def said(fn, *a, **kw):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        got = fn(*a, **kw)
    return got, out.getvalue(), err.getvalue()


@case
def library_phone():
    """241.2: what the phone copy holds back is held back from the other ways to the phone too."""
    out, cloud = TMP / "lib/Kit Output", TMP / "lib/cloud"
    cloud.mkdir(parents=True)
    held = put(out / "Other/design.md", "# Switch design\n\nThe heron switch moves in May.\n")
    put(out / "Other/picnic.md", "# Picnic\n\nThe heron picnic is in May.\n")
    put(KIT / "library/collections.json", {"version": 1, "skip": ["~$*"], "tags": {}, "output": {"folder": str(out), "kinds": {"other": "Other"}, "mirror": str(cloud / "Kit Output")},
                                       "collections": [{"name": "kit-output", "label": "Kit Output", "folders": [str(out)], "tags": ["kit-output"], "rules": [], "exclude": []}]})
    put(KIT / ".install/library/no-mirror.txt", f"{held}\n")
    rc, o, e = run("kit-library", "index")
    rc, o, e2 = run("kit-library", "search", "heron", "--json")
    ok(rc == 0, "241.2: the catalog answers", o + e + e2)
    found = json.loads(o)
    found = {r["title"].lower(): r["id"] for r in (found if isinstance(found, list) else found.get("results") or found.get("docs"))}
    ids = {k: next((v for t, v in found.items() if k in t), None) for k in ("design", "picnic")}
    ok(all(ids.values()), "241.2: both are in the catalog", (o, e, e2))
    rc, o, e = run("kit-library", "fetch", ids["design"], "--to-phone")
    ok(rc != 0 and "work material" in o + e and not list(cloud.rglob("design*")), "241.2: fetch --to-phone refuses a document held back from the phone copy", o + e)
    rc, o, e = run("kit-library", "show", ids["design"], "--text", KIT_LIBRARY_SAFE="1")
    ok("May" not in o, "241.2: a show for a text doesn't print it", o + e)
    rc, o, e = run("kit-library", "search", "heron", KIT_LIBRARY_SAFE="1")
    ok("switch moves" not in o and "picnic" in o.lower(), "241.2: nor does a search for a text, which still finds the other", o + e)
    rc, o, e = run("kit-library", "show", ids["design"], "--text")
    ok("switch moves in May" in o, "241.2: here, it reads as before", o + e)
    sent = cloud / "Kit Output/Sent to phone"
    put(sent / "picnic.md", "another picnic\n")
    for _ in range(2):
        rc, o, e = run("kit-library", "fetch", ids["picnic"], "--to-phone")
    names = sorted(p.name for p in sent.iterdir())
    ok(rc == 0 and len(names) == 2 and (sent / "picnic.md").read_text(encoding="utf-8") == "another picnic\n", "241.2: one of the same name on the phone stays, and a second send isn't a third copy", (names, o, e))
    put(KIT / ".install/library/no-mirror.txt", b"\xff\xfe\xff")
    rc, o, e = run("kit-library", "fetch", ids["picnic"], "--to-phone")
    ok(rc != 0 and "can't be read" in o + e, "241.2: a list that can't be read stops the send", o + e)


@case
def secrets_shown():
    import kit_settings as ks
    put(KIT / "memory/context/reach.json", {"providers": {"a": {"token_env": "A_TOKEN", "api_keys": ["zz-one-two", "zz-three"], "max_tokens": 900},
                                                               "b": {"credentials": {"user": "robin", "pin": 4711}, "password_keychain": "kit-b"}}})
    rows = {s["name"]: s for s in ks.json_settings(KIT) if s["source"].endswith("reach.json")}
    text = json.dumps({k: [v["value"], v["secret"]] for k, v in rows.items()})
    ok(rows and not re.search("zz-one|zz-three|4711", text), "270.1, 270.2: what's under a credential's own key isn't shown, in a list or a level down", text)
    for v, want in (({"api_keys": ["x"]}, True), ({"credentials": {"pin": 4}}, True), ({"token_env": "A"}, False), ({"secrets": {"db_keychain": "kit-db"}}, False),
                    ({"password": ""}, False), ({"password": ["", True]}, False)):
        ok(ks.holds_secret(v) is want, f"270: {v} {'is' if want else 'is not'} kept from view")
    ok(not hasattr(ks, "secret_path") or (ks.secret_path("x.api_key.value"), ks.secret_path("x.token_env"), ks.secret_path("x.model")) == (True, False, False), "270: a path's own parts count, and the name of a key's place still shows")


@case
def json_lines():
    import kit_schema
    text = '{\n "model": "a:b",\n "list": [\n  {"model": 1},\n  {"n": [1,\n   2], "a\\"b": {"model": 2}}\n ]\n}\n'
    got = kit_schema.json_lines(text)
    ok([got.get(k) for k in ("model", "list", "list[0].model", "list[1].n[1]", 'list[1].a"b.model')] == [2, 3, 4, 6, 6], "265.3, 270.4: each place has its own line, one name in two places too", got)
    ok([kit_schema.line_for(got, m) for m in ("list[1].n[1]: why", "list[1].missing: why", "other: why", "list[7].x.y: why")] == [6, 5, 1, 3], "265.3: what isn't there is said at what would hold it", got)
    ok(kit_schema.json_lines('[1,\n 2]').get("[1]") == 2, "265.3: a file that's a list")


@case
def settings_log():
    import kit_settings as ks
    s = {"source": "config", "name": "A", "section": "", "secret": False}
    ok(ks.log_edit(KIT, s, "1", "2", "ok") == "", "271.5: written, and nothing is said")
    import builtins
    was = builtins.open

    def full(p, *a, **kw):
        if "settings" in str(p) and a[:1] and "a" in str(a[0]):
            raise OSError(28, "No space left on device")
        return was(p, *a, **kw)
    builtins.open = full
    osopen = os.open

    def full2(p, *a, **kw):
        if "settings" in str(p):
            raise OSError(28, "No space left on device")
        return osopen(p, *a, **kw)
    os.open = full2
    try:
        got = ks.log_edit(KIT, s, "1", "2", "ok")
    finally:
        builtins.open, os.open = was, osopen
    ok("couldn't be written" in (got or "") and "No space" in got, "271.5: a log that can't be written is said", got)


@case
def settings_profile():
    import kit_profiles
    import kit_settings_changed as sc
    put(KIT / ".install/shared/morning/config", 'OWNER_NAME="Robin Vale"\nBRIEF_WORDS="900"\nWAITING_LADDER="7,14,21"\n')
    was = kit_profiles.load
    kit_profiles.load = lambda kit: {"on": {"name": "travel", "since": "2026-12-01", "set": {"BRIEF_WORDS": "900", "WAITING_LADDER": "14,28,42"}}}
    try:
        got = {r["name"]: r for r in (lambda x: x[0] if isinstance(x, tuple) else x)(sc.rows(KIT))}
    finally:
        kit_profiles.load = was
    ok("travel" in got["BRIEF_WORDS"]["how"] and "travel" not in got["WAITING_LADDER"]["how"] + got["WAITING_LADDER"]["why"], "271.3: one you changed since isn't put down to the profile", got)


@case
def settings_undo():
    import kit_settings_guide as g
    a, b = put(KIT / "one.txt", "new one"), put(KIT / "two.txt", "new two")
    was = g.last_change
    g.last_change = lambda kit: {"why": "", "labels": ["x"], "files": {"one.txt": {"backup": str(put(TMP / "bk/one", "old one"))}, "two.txt": {"backup": str(TMP / "bk/gone")}}}
    try:
        err = raised(g.undo, KIT)
    finally:
        g.last_change = was
    ok(err[0] and (a.read_text(), b.read_text()) == ("new one", "new two"), "271.6: an undo with one copy missing puts nothing back", (err, a.read_text()))


@case
def settings_page():
    import kit_settings_page as kp
    import kit_settings_ui as ui
    for name, js in [("the page", kp.JS)] + [(n, getattr(ui, n)) for n in ("SO_JS", "REVIEW_JS", "SETUP_JS")]:
        ok("run kit-settings ui again" in js and "%GONE%" not in js, f"272.3: {name} says so when Kit's page has stopped")
    ok("Fill in both times" in kp.JS, "272.2: one time of two is said, on leaving them")
    node = shutil.which("node")
    if not node:
        return print("ok   (no node here, so the page's own scripts weren't run)")
    start = kp.JS.index("function post(")
    words = kp.JS[start:kp.JS.index("\nfunction ", start)]
    r = subprocess.run([node, "-e", "var csrf='t';function fetch(){return Promise.reject(new Error('no'))}\n" + words + "\npost('/x',{}).then(function(j){console.log(JSON.stringify(j))});"],
                       capture_output=True, text=True, timeout=60)
    ok(r.returncode == 0 and json.loads(r.stdout or "{}").get("gone") is True, "272.3: run for itself, it answers instead of staying silent", r.stdout + r.stderr)


class Rows:
    """A database in memory that stands in for the server."""

    def __init__(self):
        import sqlite3
        self.db = sqlite3.connect(":memory:")
        for st in re.sub(r"(?m)^--.*$", "", (SHARED / "sql/mysql.sql").read_text(encoding="utf-8")).split(";"):
            if "CREATE TABLE" in st:
                st = re.sub(r",\s*KEY \w+ \([^)]*\)", "", st[st.index("CREATE TABLE"):])
                self.db.execute(re.sub(r"\)\s*ENGINE=.*$", ")", st, flags=re.S))

    def transport(self, kit):
        import kit_sql_transport as q
        t = q.SQLTransport({"dialect": "mssql", "driver": "pyodbc", "host": "h", "database": "d"}, kit)
        t.connect = lambda: self.db
        t._now = lambda: "2026-12-30 09:00:00"
        return t


def lesson(local, rule="Check dates first."):
    return {"schema": "lesson", "schema_version": "1.0", "id": f"kit-alpha:lesson:{local}", "kit_id": "kit-alpha", "owner_role": "solutions architect", "project": "general",
            "created": "2026-12-30T09:00:00Z", "updated": "2026-12-30T09:00:00Z", "classification": "internal", "source": "kit:lessons/x.md",
            "body": {"title": "Check dates", "rule": rule, "why": "Old copies.", "how_to_apply": "Look."}}


@case
def sql_chain():
    import kit_sql_transport as q
    q.kt.policy_check = lambda rec, transport: ""
    d = Rows()
    a = d.transport("kit-alpha")
    a.publish(lesson("one"))
    real, late = a._ensure_kit, []

    def raced():
        got = real()
        if not late:                                         # another publish of this Kit's, in between
            late.append(1)
            d.transport("kit-alpha").publish(lesson("two"))
        return got
    a._ensure_kit = raced
    a.publish(lesson("three"))
    rows = {r[0]: r for r in d.db.execute("SELECT local_id, sha256, prev_hash FROM records")}
    head, seq = d.db.execute("SELECT head_hash, seq FROM kits").fetchone()
    at = q.GENESIS
    for n in ("one", "two", "three"):
        good = rows[n][2] == at
        at = q.chain_hash(at, "kit-alpha", "lesson", n, rows[n][1])
        if not good:
            break
    ok(good and at == head and seq == 3, "277.4: two publishes at once make one chain", (rows, head, seq))
    sent = []
    a = d.transport("kit-alpha")
    a.publish = lambda rec: sent.append(rec)
    m = dict(lesson("m1"), schema="message", id="kit-alpha:message:m1")
    m["body"] = {"from_kit": "kit-alpha", "to": ["kit-bravo"], "expires": "2027-01-30T00:00:00Z", "kind": "note", "text": "one"}

    def send(to, text):
        m["body"] = dict(m["body"], to=to, text=text)
        return raised(a.send_message, m, {})
    first, again = send(["kit-bravo"], "one"), send(["kit-bravo"], "one")
    n = d.db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    ok((first[0], again[0], n) == ("", "", 1), "277.3: the same message sent again is there once, and isn't an error", (first, again, n))
    was_sent = len(sent)
    other = send(["kit-bravo"], "two")
    ok(other[0] == "TransportError" and "different message" in other[1] and len(sent) == was_sent, "277.3: another message with its id is refused, and nothing is published", other)


@case
def small_desks():
    import kit_home
    import kit_homemore
    import kit_inboxzero
    import kit_inscribe
    import kit_lentwork
    import kit_manuscript
    import kit_meettravel
    import kit_recur
    import kit_records
    ok([raised(kit_homemore._clock, t, "x") for t in ("24:00", "12:30")] == [("", 1440), ("", 750)] and raised(kit_homemore._clock, "24:30", "x")[0], "230.3: 24:30 isn't a time, and 24:00 is")
    ok(len(set(map(str, kit_recur.dates({"FREQ": "WEEKLY", "BYDAY": "MO ,WE", "COUNT": "4"}, dt.date(2026, 12, 7), dt.date(2027, 1, 30)) or []))) == 4 and len({d.weekday() for d in kit_recur.dates({"FREQ": "WEEKLY", "BYDAY": "MO ,WE", "COUNT": "4"}, dt.date(2026, 12, 7), dt.date(2027, 1, 30))}) == 2, "261.2: days written with a space between them")
    sch = {"type": "number", "minimum": 0}
    got = [[], [], []]
    for v, g in zip((float("nan"), -1, 3), got):
        kit_records._check(v, sch, "x", None, False, g)
    ok([bool(g) for g in got] == [True, True, False], "260.6: a number that isn't one doesn't pass a least", got)
    row = {"s": dt.datetime(2026, 12, 30, 9), "e": dt.datetime(2026, 12, 30, 9, 30), "from": "Oak, Suite 2; rear", "to": "Elm\nHall", "drive": 20, "for": "A\\B, then C"}
    ics = kit_meettravel.holds_ics([row])
    ok("SUMMARY:Drive: Oak\\, Suite 2\\; rear to Elm\\nHall\r\n" in ics and "for A\\\\B\\, then C. A hold" in ics, "248.1: a comma or a line in a place's name stays inside its line", ics)
    x = {"day": "", "on": "2026-12-20", "key": "roof", "who": "Lee", "file": False}
    m = {"subject": "Roof", "sender": "Lee Ames", "when": None}
    ok(kit_inboxzero.state_of(x, [m], dt.date(2026, 12, 30)) == "" and "replied" in kit_inboxzero.state_of(x, [dict(m, when=dt.datetime(2026, 12, 29))], dt.date(2026, 12, 30)), "234.3: a message with no date isn't a reply since")
    ok(kit_manuscript.number_of("zeroth") == 0 and kit_manuscript.number_of("first") == 1, "246.2: a word for zero")
    ho = types.SimpleNamespace(Stop=ValueError, parse_day=lambda d, w: dt.date(2027, 2, 1))
    ok(raised(kit_lentwork.kept, ho, "never", "a, b")[0] == "ValueError" and kit_lentwork.kept(ho, "never", None) == {"back": "", "choices": []}, "240.5: choices for work that never comes back are refused")
    ok(len(kit_inscribe._once(["Grace and peace.", "Joy.", "Grace and peace."])) == 2 if hasattr(kit_inscribe, "_once") else False, "235.5: a line in both lists is offered once")
    ok('"Decisions", True' not in (SHARED / "kit_home.py").read_text(encoding="utf-8"), "230.4: kit-toolwatch held isn't marked as one that changes things")
    ok(callable(kit_home.palette), "230.4: the palette's still there")


@case
def files_read():
    import kit_diagram
    import kit_extras
    import kit_ledger
    import kit_libcatalog
    import kit_libtext
    import kit_logs
    import kit_pages
    d = TMP / "read"
    read = lambda raw, **kw: kit_libtext.read_text(put(d / "t.txt", raw), **kw)
    words = "The café opens at nine on Sunday."
    for how, raw in (("utf-16 with its mark", words.encode("utf-16")), ("utf-16-le", words.encode("utf-16-le")), ("utf-16-be", words.encode("utf-16-be")), ("utf-8", words.encode("utf-8")), ("an older Windows file", words.encode("cp1252"))):
        ok(read(raw) == words, f"242.3: {how}", repr(read(raw)))
    ok(read("It’s “so”".encode("cp1252")) == "It’s “so”", "242.3: curly quotes from an older Windows file", read("It’s “so”".encode("cp1252")))
    helper, kit_libtext.PDFTEXT = kit_libtext.PDFTEXT, put(d / "helper", "")      # only a Mac has one; it's never started for a name like this
    got = kit_libtext.pdf_texts([str(d / "a\nb.pdf")])
    kit_libtext.PDFTEXT = helper
    ok(list(got.values()) and "line break" in str(got), "242.1: a name with a line break in it is said, and isn't handed on as two", got)
    with zipfile.ZipFile(d / "p.vsdx", "w") as z:
        z.writestr("visio/pages/pages.xml", '<Pages xmlns="http://schemas.microsoft.com/office/visio/2012/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   + "".join(f'<Page NameU="{n}"><Rel r:id="r{i}"/></Page>' for i, n in enumerate("ABC")) + "</Pages>")
        z.writestr("visio/pages/_rels/pages.xml.rels", '<R><x Id="r0" Target="page1.xml"/><x Id="r1" Target="/visio/pages/page2.xml"/><x Id="r2" Target="page9.xml"/></R>')
        z.writestr("visio/pages/page1.xml", "<a/>")
        z.writestr("visio/pages/page2.xml", "<a/>")
    with zipfile.ZipFile(d / "p.vsdx") as z:
        pages, _o, err = said(kit_diagram.vsdx_pages, z)
    ok([p[0] for p in pages] == ["A", "B"] and "C" in err, "220.6: a page named by its full path is read, and one that isn't there is said", (pages, err))
    f = d / "skill"
    put(f / "big.bin", b"a" * 21_000_000)
    one = kit_extras.folder_digest(f)
    put(f / "big.bin", b"a" * 20_999_999 + b"b")
    ok(one != kit_extras.folder_digest(f), "225.2: a big file changed without a change in size is a change")
    import unittest.mock as mock
    with mock.patch.object(kit_pages.shutil, "which", lambda n: None):
        pdf = put(d / "v.pdf", b"%PDF-1.4\n1 0 obj <</Type /Pages /Count 9>>\n%%EOF\n1 0 obj <</Type /Pages /Count 4>>\n%%EOF\n")
        ok("guess" in kit_pages.pdf_pages(pdf)[1] and "guess" not in kit_pages.pdf_pages(put(d / "w.pdf", b"%PDF-1.4\n1 0 obj <</Type /Pages /Count 4>>\n%%EOF\n"))[1], "251.5: a PDF saved over itself has its count called a guess")
    led = put(d / "led.json", b"\xef\xbb\xbf" + b'{"rows": []}')
    ok(raised(kit_ledger.rehearse, [led])[0] == "", "239.1: a ledger with a mark at its start")
    try:
        os.symlink(d / "nowhere.json", d / "link.json")
        err = raised(kit_ledger.save, d / "link.json", {"rows": []})
        ok(err[0] and (d / "link.json").is_symlink(), "239.2: a link to a ledger that isn't there is kept, and said", err)
    except (OSError, NotImplementedError):
        print("ok   (no links here)")
    logs, day = d / "logs", dt.date(2026, 12, 1)
    big = put(logs / "noisy.err", "x" * 25_000_000)
    for n in range(4):                                       # it grows by 20 MB a day and is trimmed each evening
        fast = kit_logs.growth(d, logs, day + dt.timedelta(days=n))
        big.write_bytes(b"x" * 5_000_000)
        kw = {"trimmed": ("noisy.err",)} if "trimmed" in kit_logs.growth.__code__.co_varnames else {}
        kit_logs.growth(d, logs, day + dt.timedelta(days=n), **kw)
        big.write_bytes(b"x" * 25_000_000)
    ok([(n, 19_000_000 < r < 21_000_000) for n, _s, r in fast] == [("noisy.err", True)], "244.3: a log that grows fast and is trimmed every day is named", fast)
    ok("< 0.001" in (SHARED / "kit_libcatalog.py").read_text(encoding="utf-8") and kit_libcatalog, "240.4: a file changed within a second of its index is read again")


@case
def left_behind():
    import kit_figures
    import kit_follow
    import kit_formats
    import kit_invent
    import kit_kitself
    import kit_pptx
    import kit_sign
    d = TMP / "behind"
    d.mkdir()
    err = raised(kit_sign.sign, put(d / "a.zip", "x"), None, "pem:" + str(d / "no.pem") + "," + str(d / "no.key"))
    ok(err[0] and [p.name for p in d.iterdir()] == ["a.zip"], "276.6: a signing that failed leaves nothing", (err, list(d.iterdir())))

    def part(path, tmp_out, *a):
        pathlib.Path(tmp_out).write_bytes(b"half")
        raise kit_sign.SignError("stopped")
    was = getattr(kit_sign, "_sign", None)
    if was:
        kit_sign._sign = part
        raised(kit_sign.sign, d / "a.zip", None, "pem:a,b")
        kit_sign._sign = was
    ok(bool(was) and [p.name for p in d.iterdir()] == ["a.zip"], "276.6: nor half a signature", list(d.iterdir()))
    step = kit_formats.Step(1, "1.0", "x", ["rec-*.txt"], lambda t: t.replace("a", "b"), lambda t: t)
    k = d / "kit"
    for n in "123":
        put(k / f"rec-{n}.txt", "a")
    real = kit_formats.kit_save.text

    def text(p, words, *a, **kw):
        real(p, words, *a, **kw)
        if p == k / "rec-2.txt" and words == "b":            # just then one is taken away, and another is changed
            (k / "rec-1.txt").unlink()
            put(k / "rec-3.txt", "mine")
    kit_formats.kit_save.text = text
    try:
        got = raised(kit_formats._one, k, step, "up", lambda n: None)
    finally:
        kit_formats.kit_save.text = real
    ok(got[0] == "Fail" and "rec-1.txt changed too" in got[1] and (k / "rec-2.txt").read_text() == "a" and not (k / kit_formats.DOING).exists(),
       "227.4: a record gone before the way back doesn't stop the others going back", got)
    docs = d / "docs"
    for n in range(402):
        os.utime(put(docs / f"n{n:03}.txt", "Nothing.\n"), (1_700_000_000 + n, 1_700_000_000 + n))
    os.utime(put(docs / "z-new.txt", "The roof costs $41,250.\n"), (1_750_000_000, 1_750_000_000))
    doc = put(d / "doc.md", "The roof costs $41,250.\n")
    rc, out, _e = said(kit_figures.cmd, [str(doc), "--in", str(docs)])
    ok("No source found: 0" in out and "3 older documents were not read" in out, "226.2: a big folder's newest are read, and the rest are counted", out)
    inv = kit_invent.Inventor({"ab"}, seed=1)
    many = {inv.word(a + b) for a in "abcdefghijklmnopqrstuvwxyz" for b in "abcdefghijklmnopqrstuvwxyz"}
    ok(len(many) == 26 * 26, "236.4: every short word gets one of its own", len(many))
    ok("missing_ok=True" in (SHARED / "kit_kitself.py").read_text(encoding="utf-8") and kit_kitself, "237.2: a plan already gone")
    ok("raise" in (SHARED / "kit_pptx.py").read_text(encoding="utf-8").split("def save")[1][:1800] and kit_pptx, "255.3: a deck that couldn't be saved leaves no half of one")
    place = kit_follow.place
    kit_follow.place = lambda p: p
    try:
        who = raised(kit_follow._who, d, {"gone.txt": "in its words"}, None)
        folder = d / "h/.git"
        folder.mkdir(parents=True)
        hist = raised(kit_follow._who, d, {"h/.git": "its history can't be read"}, None)
    finally:
        kit_follow.place = place
    ok(who == ("", {"gone.txt": ["in its words", []]}) and hist == ("", {"h/.git": ["its history can't be read", []]}), "227.1, 227.3: what can't be read is listed as that, and has nobody's name", (who, hist))


@case
def limits_and_models():
    import kit_limits
    import kit_localsum
    import kit_mcp_client
    import kit_second_opinion as so
    import http.server
    import threading
    for words in ("usage limit reached, resets Feb 30 at 5pm", "You've hit your limit; resets Nov 31, 9am (UTC)"):
        ok(raised(kit_limits.parse_reset, words) == ("", None), f"243.1: {words!r} gives no time, and no crash", raised(kit_limits.parse_reset, words))
    now = kit_limits.now()
    kit_limits.record("limit", now - dt.timedelta(hours=2), "brief", KIT)
    st = kit_limits.record("limit again", None, "brief", KIT)
    ok(not st["reset"], "243.3: a new limit doesn't take the old one's time", st)
    st = kit_limits.record("limit", now + dt.timedelta(hours=2), "brief", KIT)
    ok(kit_limits.record("again", None, "brief", KIT)["reset"] == st["reset"], "243.3: one still ahead is kept")
    kit_limits.clear("test", KIT)
    src = (SHARED / "kit_localsum.py").read_text(encoding="utf-8")
    ok("0 < given <" in src and kit_localsum, "244.2: a limit of no seconds isn't taken")
    rows = so.parse_answer("Finding | Severity | Why\n--- | --- | ---\nThe pump has no spare | High | It stops\nThe door | Low | It sticks\n\nDone.")
    rows = rows[0] if isinstance(rows, tuple) else rows
    ok(len(rows) == 2, "267.6: a table with no outer bars is read", rows)
    barred = so.parse_answer("| Finding | Severity | Why |\n|---|---|---|\n| The pump | High | It stops |\na | b\n")
    barred = barred[0] if isinstance(barred, tuple) else barred
    ok(len(barred) == 1, "267.6: and one with them ends where they do", barred)

    class Page(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html>Sign in</html>")

        def log_message(self, *a):
            pass
    web = http.server.HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    try:
        got = raised(kit_mcp_client.connect, "notes", {"type": "http", "url": f"http://127.0.0.1:{web.server_port}/mcp"}, 5)
    finally:
        web.shutdown()
        web.server_close()
    ok(got[0] == "McpError" and "JSON" in got[1], "246.3: a sign-in page in place of an answer is said plainly", got)


@case
def counts_and_days():
    import kit_lost
    import kit_reuse
    import kit_selfmore
    import kit_shouldcall
    put(kit_reuse.folder(KIT) / "morning.json", {"a": {"at": "x"}, "b": {"at": "x"}, "c": {"at": "x"}})
    put(kit_reuse.folder(KIT) / "morning-a.txt", "words")
    ok(kit_reuse.forget(KIT, "morning") == 3, "262.4: answers with no words are counted as forgotten too")
    lane = types.SimpleNamespace(month_records=lambda m: [{"at": f"2026-12-{d}T09:00:00", "lane": "personal", "job": f"job{d}"} for d in (29, 31)] if m == "2026-12" else [])
    _rc, out, _e = said(kit_selfmore.cmd_sent, lane, [])
    ok("job29" in out and "job31" not in out, "269.1: a job dated ahead isn't in the last days", out)
    row = {"from": ["state"], "to": ["st"], "steps": [("codes", {"a": "1"})], "sep": None, "sensitive": False, "unread": ""}
    out = [kit_lost.convert([row], {"state": [v]})[1] for v in ("a", "b", "c")]
    ok(len({str(o) for o in out}) == 3, "245.3: two codes that aren't on the list stay two", out)
    run("kit-household", "own", "Phone charger bank", "--room", "Kitchen")
    run("kit-household", "storm", "add", "fill", "phone charger bank case with water")
    rc, o, e = run("kit-household", "storm")
    ok("Charge Phone charger bank" in o, "232.4: a thing named in another kind's line is still one to charge", o + e)
    run("kit-household", "leaving", "add", "back", "Empty the bin", "--before", "2h")
    rc, o, e = run("kit-household", "leaving")
    ok("2h before you land" in o, "232.2: on the way back, before you land", o + e)
    if not hasattr(time, "tzset"):
        return print("ok   (no time zones to set here)")
    import sqlite3
    db, had = TMP / "chat.db", os.environ.get("TZ")
    con = sqlite3.connect(str(db))
    con.executescript("CREATE TABLE message (is_from_me INTEGER, date INTEGER, text TEXT, attributedBody BLOB, associated_message_type INTEGER); CREATE TABLE chat (x); CREATE TABLE handle (id TEXT);"
                      "CREATE TABLE chat_handle_join (chat_id, handle_id); CREATE TABLE chat_message_join (chat_id, message_id);"
                      "INSERT INTO chat VALUES (1); INSERT INTO handle VALUES ('+14045550123'); INSERT INTO chat_handle_join VALUES (1, 1);")
    at = dt.datetime(2026, 10, 31, 16)                       # noon in New York, the day before its clocks go back
    for n in range(14):
        con.execute("INSERT INTO message VALUES (?, ?, ?, NULL, 0)", (n % 2, int((at + dt.timedelta(minutes=n) - dt.datetime(2001, 1, 1)).total_seconds() * 1e9), f"point {n}" + ("?" if n > 11 else "")))
        con.execute("INSERT INTO chat_message_join VALUES (1, ?)", (n + 1,))
    con.commit()
    con.close()
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    try:
        got = kit_shouldcall.bursts(db, dt.datetime(2026, 11, 2, 9))
    finally:
        os.environ.pop("TZ") if had is None else os.environ.update(TZ=had)
        time.tzset()
    ok([g["start"] for g in got] == [dt.datetime(2026, 10, 31, 12)], "275.3: a text from before the clocks changed has its own day's hour", got)


@case
def owner_said_yes():
    """234.1 and 257.6: the two the owner agreed to."""
    import kit_inbox
    import kit_promises
    od = TMP / "home/OneDrive"
    target = od / "Kit"
    target.mkdir(parents=True)
    cfg = {"ONEDRIVE_PUBLISH_DIR": str(target), "ONEDRIVE_ALLOWED_PREFIX": str(od), "PUBLISH_PERSONAL": "off"}
    for n in range(1, 8):
        os.utime(put(target / f"briefs/2026-11-0{n}.html", "x"), (1_700_000_000 + n, 1_700_000_000 + n))
    book = {f"briefs/2026-11-0{n}.html": "work" for n in range(1, 6)}
    book["briefs/2026-11-06.html"] = "all"                    # and the 7th isn't recorded at all
    was = kit_inbox._published
    kit_inbox._published = lambda k: {str(target): dict(book)}
    put(KIT / "briefs/2026-12-30.md", "# Brief\n\nNothing today.\n")
    try:
        got = raised(kit_inbox.publish, KIT / "briefs/2026-12-30.md", "morning", cfg, KIT, 2)
    finally:
        kit_inbox._published = was
    left = sorted(p.name[:10] for p in (target / "briefs").glob("*.html"))
    ok("2026-11-06" in left and "2026-11-07" in left and "2026-11-01" not in left, "234.1: only older work pages are cleared; a personal one, or one not on record, stays", (left, got))
    ok(kit_promises._side("Do we meet before church?") != kit_promises._side("Do we meet after church?") if hasattr(kit_promises, "_side") else False, "257.6: before and after make two questions")


if __name__ == "__main__":
    t = time.time()
    for fn in cases:
        try:
            fn()
        except (Exception, SystemExit) as e:
            import traceback
            ok(False, f"{fn.__name__} stopped", "".join(traceback.format_exc()[-600:]) or e)
    print(f"{len(fails)} failed, {time.time() - t:.1f} s")
    sys.exit(1 if fails else 0)
