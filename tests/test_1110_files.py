#!/usr/bin/env python3
"""1.10, files: a delivery is what was sent, once, and a failed one says so (211, 227); a backup never clears away the one it just made, takes
turns with another, and finds a file renamed while it ran (225); what a stopped program left behind goes only when you name it, and a file set
aside is never written over (226, 172). Everything here is made up, in throwaway folders.

Run: python3 tests/test_1110_files.py"""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import time
import types

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-1110-")).resolve()
KIT = TMP / "kit"
for k in list(os.environ):
    if k.startswith(("KIT_", "BACKUP_", "XPC_")):
        del os.environ[k]
os.environ.update(HOME=str(TMP), USERPROFILE=str(TMP), KIT_DIR=str(KIT), KIT_HOME=str(KIT), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", KIT_LIBRARY_APP=str(TMP / "no-app"))
(KIT / "library").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
sys.path[:0] = [str(REPO / "shared")]
import kit_libbase as base  # noqa: E402
import kit_libconf as conf  # noqa: E402
import kit_libout as out  # noqa: E402
fails = []


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond or not detail else f": {str(detail)[:1500]}"))
    if not cond:
        fails.append(what)


def run(tool, *args):
    r = subprocess.run([sys.executable, str(REPO / "shared/bin" / tool), *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=str(TMP))
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return path


def holds(folder):
    return {p.name: p.read_bytes().decode("utf-8") for p in folder.iterdir() if p.is_file()} if folder.is_dir() else {}


def library(folder):
    base.CONFIG.write_text(json.dumps({"output": {"folder": str(folder)}, "collections": []}), encoding="utf-8")
    return conf.load_config()


# ---------------------------------------------------------------- one name, two files (211)
def one_name():
    folder = TMP / "Kit Output"
    library(folder)
    a, b = put(TMP / "a/report.txt", "first"), put(TMP / "b/report.txt", "second")
    r = run("kit-library", "deliver", a, b, "--no-date")
    ok(r[0] == 0 and holds(folder / "Other") == {"report.txt": "first", "report (2).txt": "second"}, "two files of one name are both delivered, each its own", (r, holds(folder / "Other")))
    r = run("kit-library", "deliver", put(TMP / "a/n.md", "one"), put(TMP / "b/N.md", "two"), "--as-md", "--no-date", "--sub", "md")
    ok(r[0] == 0 and sorted(holds(folder / "Other/md").values()) == ["one", "two"], "and two that differ only in capitals", (r, holds(folder / "Other/md")))
    r = run("kit-library", "deliver", put(TMP / "a/manifest.json", '{"mine": 1}'), put(TMP / "a/.arrived.json", '{"mine": 2}'), "--no-date", "--sub", "own")
    ok(r[0] == 0 and holds(folder / "Other/own") == {"manifest.json": '{"mine": 1}', ".arrived.json": '{"mine": 2}'}, "a file named as Kit names its own lists arrives as it is", (r, holds(folder / "Other/own")))
    r = run("kit-library", "deliver", a, b, "--no-date", "--replace")
    ok(r[0] == 1 and "one at a time" in r[2] and holds(folder / "Other")["report.txt"] == "first" and not list(base.OUTBOX.iterdir()),
       "two of one name with --replace are refused, since one would take the other's place, and nothing is left waiting", (r, holds(folder / "Other")))


def job(name, files, **more):
    j = base.OUTBOX / name
    for f, text in files.items():
        put(j / f, text)
    put(j / "manifest.json", json.dumps(dict({"kind": "other", "dir": "Other", "files": [{"file": f, "as": f} for f in files]}, **more)))
    return j


class Stopped(BaseException):
    pass


def retried():
    """The first try stops as the file is about to take its place; what the next one says arrived is what was sent."""
    real, n = out.publish, 0
    for replace in (True, False):
        for second in ("A", "B"):
            for part in ("there", "gone"):
                for how in (Stopped(), OSError(28, "No space left on device")):
                    n += 1
                    top = TMP / f"retry{n}"
                    a, b = top / "A/Other", top / "B/Other"
                    put(a / "report.txt", "his own")
                    j = job(f"job{n}", {"report.txt": "the new report"}, replace=replace)

                    def stop(*x, **k):
                        raise how
                    out.publish = stop
                    try:
                        out.flush(library(top / "A"))
                    except Stopped:
                        pass
                    out.publish = real
                    if part == "gone":
                        for p in a.glob(".*.part"):
                            p.unlink()
                    got = out.flush(library(top / second))
                    where = a if second == "A" else b
                    name = "report.txt" if replace or second == "B" else "report (2).txt"
                    want = {"A": {"report.txt": "his own"}, "B": {}}
                    want[second] = dict(want[second], **{name: "the new report"})
                    ok([p.resolve() for p in got] == [(where / name).resolve()] and holds(a) == want["A"] and holds(b) == want["B"] and not j.exists(),
                       f"a retry delivers what was sent (replace {replace}, folder {'changed' if second == 'B' else 'the same'}, working copy {part}, {type(how).__name__})", (got, holds(a), holds(b), j.exists()))


def stopped_anywhere():
    """Stopped before and after each step of the first try, with another output folder set by the second: it's in one place, and nothing else is anywhere."""
    names = [(out.shutil, "copyfile"), (out.kit_save, "text"), (os, "link"), (os, "rename"), (os, "replace")]
    count, at = [0], [0]

    def around(was):
        def f(*a, **k):
            count[0] += 1
            if count[0] == at[0]:
                raise Stopped()
            got = was(*a, **k)
            count[0] += 1
            if count[0] == at[0]:
                raise Stopped()
            return got
        return f
    was = [(m, n, getattr(m, n)) for m, n in names if hasattr(m, n)]
    bad, n = [], 0
    try:
        for m, name, f in was:
            setattr(m, name, around(f))
        while n < 100:
            n += 1
            top = TMP / f"stop{n}"
            j = job(f"stop{n}", {"r.txt": "the report"})
            count[0], at[0] = 0, n
            stopped = False
            try:
                out.flush(library(top / "A"))
            except Stopped:
                stopped = True
            at[0] = 0
            out.flush(library(top / "B"))
            left = [holds(top / d / "Other") for d in "AB"]
            if sorted(map(len, left)) != [0, 1] or {"r.txt": "the report"} not in left or j.exists():
                bad.append((n, left, j.exists()))
            if not stopped:
                break
    finally:
        for m, name, f in was:
            setattr(m, name, f)
    ok(n > 6 and not bad, f"stopped at any of {n - 1} steps and the folder changed: one copy, whole, and no working copy left in either folder", bad[:3])


# ---------------------------------------------------------------- a failed one says so (227)
def says_so():
    folder = TMP / "Says"
    cfg = library(folder)
    r = run("kit-library", "flush")
    ok(r == (0, "Nothing waiting to deliver.", ""), "with nothing waiting it says so, and that's a success", r)
    j = job("20261201-090000-aaaaaa", {"gone.pdf": "x"})
    (j / "gone.pdf").unlink()
    job("20261201-090000-bbbbbb", {"fine.txt": "fine"})
    put(base.OUTBOX / "20261201-090000-cccccc/manifest.json", "[1]")
    r = run("kit-library", "flush")
    ok(r[0] == 1 and "Delivered: " in r[1] and "fine.txt" in r[1] and "Nothing waiting" not in r[1] and "not delivered: gone.pdf" in r[2] and "cccccc" in r[2],
       "some fail and one goes: each is said, a damaged list doesn't stop the rest, and it isn't a success", r)
    r = run("kit-library", "flush", "--quiet")
    ok(r[0] == 1 and "gone.pdf" in r[2] and (j / "manifest.json").exists(), "with none that goes, too, and it stays in the outbox", r)
    r = run("kit-library", "deliver", put(TMP / "a/mine.txt", "mine"), "--no-date")
    ok(r[0] == 0 and holds(folder / "Other").get("mine.txt") == "mine" and "gone.pdf" in r[2], "a delivery that arrives is a success, though an older one still waits", r)
    put(folder / "Reports", "a file where the folder goes")
    r = run("kit-library", "deliver", TMP / "a/mine.txt", "--no-date", "--kind", "reports")
    ok(r[0] == 1 and "not delivered: mine.txt" in r[2], "one that can't arrive isn't", r)
    out.shutil.rmtree(base.OUTBOX)
    j = job("two", {"1.txt": "one", "2.txt": "two"})
    (j / "2.txt").unlink()
    failed = []
    out.flush(cfg, None, failed)
    ok([w for w, _why in failed] == ["2.txt"], "of a delivery that went in part, only what didn't arrive is called not delivered", failed)
    out.shutil.rmtree(base.OUTBOX)


def no_blank():
    """A disk without links, where the name is taken first and filled after."""
    if os.name == "nt":
        return
    top = TMP / "nolinks"
    cfg, j = library(top), job("blank", {"r.txt": "the report"})
    link, replace, opened = os.link, os.replace, os.open

    def nolink(*a, **k):
        raise OSError(45, "Operation not supported")

    def norepl(s, d, *a, **k):
        if str(d).startswith(str(top)):
            raise OSError(5, "Input/output error")
        return replace(s, d, *a, **k)

    def stopping(path, *a, **k):
        fd = opened(path, *a, **k)
        if str(path).endswith("r.txt"):
            os.close(fd)
            raise Stopped()
        return fd
    try:
        os.link, os.replace = nolink, norepl
        first = out.flush(cfg)
        ok(first == [] and "r.txt" not in holds(top / "Other"), "a name that couldn't be filled is given back, not left blank", holds(top / "Other"))
        os.replace, os.open = replace, stopping
        with contextlib.suppress(Stopped):
            out.flush(cfg)
        os.open = opened
        ok(holds(top / "Other").get("r.txt") == "", "(stopped between the two, it is left)", holds(top / "Other"))
        out.flush(cfg)
    finally:
        os.link, os.replace, os.open = link, replace, opened
    ok(holds(top / "Other") == {"r.txt": "the report"} and not j.exists(), "and the next try fills it, under its own name", holds(top / "Other"))


# ---------------------------------------------------------------- backups (225)
def backups():
    loader = importlib.machinery.SourceFileLoader("kit_backup_1110", str(REPO / "shared/bin/kit-backup"))
    kb = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(kb)
    config = KIT / ".install/shared/morning/config"
    note, real, clock = KIT / "note.md", kb.walk, kb.datetime

    def at(when):
        class D(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return when
        kb.datetime = types.SimpleNamespace(datetime=D, timedelta=datetime.timedelta, date=datetime.date, timezone=datetime.timezone)

    def make(where, keep, when):
        config.write_text(f'BACKUP_DIR="{(TMP / where).as_posix()}"\nBACKUP_KEEP="{keep}"\nBACKUP_REHEARSE_DAYS="off"\n', encoding="utf-8")
        at(when)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            return kb.make(encrypt=False, allow_plain=True), said.getvalue()

    def inside(where):
        got = {}
        for a in sorted((TMP / where).glob("kit-backup-*.tar.gz")):
            with tarfile.open(a) as t:
                got[a.name[11:26]] = {n[6:]: t.extractfile(n).read().decode("utf-8") for n in t.getnames() if n in ("files/note.md", "files/renamed.md", "files/later.md")}
        return got
    D = datetime.datetime
    for keep in (1, 2):
        for i, when in enumerate((D(2026, 12, 1, 11), D(2026, 12, 1, 11, 1), D(2026, 12, 1, 10, 30)), 1):
            note.write_text(f"version {i}", encoding="utf-8")
            r = make(f"back{keep}", keep, when)
        got = inside(f"back{keep}")
        st = json.loads(kb.STATUS.read_text(encoding="utf-8"))
        ok(r[0] == 0 and got.get("20261201-103000") == {"note.md": "version 3"} and len(got) == keep, f"after a clock is set back, the backup just made is kept (keeping {keep})", (r, got))
        ok("103000" in st["newest"] and st["ok"] is True, "and the record of backups names it", st)

    make("moved", 1, D(2026, 12, 1, 9))
    looks = []

    def walk(*a, **k):
        got = real(*a, **k)
        looks.append(1)
        if len(looks) == 1:
            note.rename(KIT / "renamed.md")
            (KIT / "later.md").write_text("new", encoding="utf-8")
        elif len(looks) == 2:
            (KIT / "renamed.md").rename(note)
        return got
    kb.walk = walk
    r = make("moved", 1, D(2026, 12, 2, 9))
    kb.walk = real
    ok(r[0] == 0 and inside("moved") == {"20261202-090000": {"note.md": "version 3", "later.md": "new"}}, "a file renamed while it ran, and renamed again, is in it", (r, inside("moved"), len(looks)))

    def refuses(*a, **k):
        looks.append(1)
        if len(looks) > 1:
            raise kb.Unreadable("a folder")
        return real(*a, **k)
    looks[:] = []
    kb.walk = refuses
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            r = make("moved", 1, D(2026, 12, 3, 9))
    except SystemExit as e:
        r = str(e)
    kb.walk, kb.datetime = real, clock
    ok("older backups were kept" in r and list(inside("moved")) == ["20261202-090000"] and not list((TMP / "moved").glob("*.part")), "a second look that can't be had gives it up, and the older one stays", r)

    for i in range(30):
        put(KIT / f"big/{i}.bin", os.urandom(40000))
    config.write_text(f'BACKUP_DIR="{(TMP / "two").as_posix()}"\nBACKUP_KEEP="14"\nBACKUP_REHEARSE_DAYS="off"\n', encoding="utf-8")
    ps = [subprocess.Popen([sys.executable, str(REPO / "shared/bin/kit-backup"), "--allow-plain"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", cwd=str(TMP)) for _ in range(3)]
    said = [p.communicate(timeout=100)[0] for p in ps]
    ok([p.returncode for p in ps] == [0, 0, 0] and len(list((TMP / "two").glob("kit-backup-*.tar.gz"))) == 3, "three started at once take turns, and leave three", said)


# ---------------------------------------------------------------- what a stopped program left behind (226, 172)
def left_behind():
    import kit_leftovers as kl
    home = TMP / "left/kit"
    home.mkdir(parents=True)
    os.environ.update(KIT_DIR=str(home), KIT_HOME=str(home))
    old = time.time() - 9000

    def left(name, text, of=None, newer=True, pid=999991):
        p = put(home / f".{name}.{pid}.tmp", text)
        os.utime(p, (old, old))
        if of is not None:
            put(home / name, of)
            os.utime(home / name, (old + (-60 if newer else 60),) * 2)
        return p
    files = {"utf16.txt": left("utf16.txt", "a note he wrote\n".encode("utf-16"), "a note\n"), "bom.json": left("bom.json", b"\xef\xbb\xbf" + b'{"a": 1}\n'),
             "latin.txt": left("latin.txt", "caf\xe9 at nine\n".encode("latin-1")), "cut16.csv": left("cut16.csv", "a,b\n1,2\n".encode("utf-16")[:-1]),
             "cut.json": left("cut.json", '{"a": ', "{}\n"), "stale.md": left("stale.md", "old\n", "new\n", newer=False), "empty.md": left("empty.md", " \n")}
    rows = {r["of"].name: r for r in kl.found(home)}
    ok({n: r["whole"] for n, r in rows.items()} == {"utf16.txt": None, "bom.json": True, "latin.txt": None, "cut16.csv": None, "cut.json": False, "stale.md": None, "empty.md": False},
       "a file in another encoding is never called half written", {n: (r["whole"], r["says"]) for n, r in rows.items()})
    ok(rows["utf16.txt"]["extra"] == ["a note he wrote"] and {n for n, r in rows.items() if r["spare"]} == {"stale.md", "empty.md"},
       "its lines are read, and nothing is lost only with an empty one and one older than its file", rows["utf16.txt"])
    for words in (("--clear",), ("--clear", "--yes")):
        r = run("kit-storage", "leftovers", *words)
        ok(all(p.exists() for p in files.values()) and all(x["id"] in r[1] for x in rows.values()) and "Nothing was deleted" in r[1] and r[0] == len(words) - 1,
           f"{' '.join(words)} with nothing named lists them all, by what would be lost, and deletes nothing", r)
    last = r[1].splitlines()[-1]
    ok(all(rows[n]["id"] in last for n in ("stale.md", "empty.md")) and rows["cut.json"]["id"] not in last, "and offers only the ones nothing is lost with", last)
    r = run("kit-storage", "leftovers", rows["stale.md"]["id"], rows["empty.md"]["id"], "--clear", "--yes")
    ok(r[0] == 0 and sorted(n for n, p in files.items() if not p.exists()) == ["empty.md", "stale.md"] and "stale.md" in r[1], "the ones you name go, each said by name, and no other", r)

    p = files["cut.json"]
    st, was = p.stat(), rows["cut.json"]
    p.write_text('{"b": ', encoding="utf-8")
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    r = run("kit-storage", "leftovers", was["id"], "--clear", "--yes")
    ok(r[0] == 1 and "not in the list" in r[2] and p.exists() and kl.clear(home, [was]) == [], "one that took its place, with the same size and time, isn't the one you named", r)

    for pid, v in ((999991, "draft 1"), (999992, "draft 2"), (999993, "draft 3")):
        left("plan.json", json.dumps(v), json.dumps("original"), pid=pid)
    clock = kl.time
    try:
        kl.time = types.SimpleNamespace(time=time.time, strftime=lambda f: "20261201-090000")
        for r in [r for r in kl.found(home) if r["of"].name == "plan.json"]:
            kl.keep(home, r)
    finally:
        kl.time = clock
    ok(sorted(json.loads(v) for n, v in holds_all(home).items() if n.startswith("plan.json")) == ["draft 1", "draft 2", "draft 3", "original"],
       "three put in place in one second: the original and each draft are still there", holds_all(home))
    if os.name != "nt" and os.geteuid():
        files["latin.txt"].chmod(0)
        try:
            row = next(r for r in kl.found(home) if r["of"].name == "latin.txt")
            r = run("kit-storage", "leftovers", row["id"], "--clear", "--yes")
        finally:
            files["latin.txt"].chmod(0o600)
        ok("can't be opened" in row["says"] and files["latin.txt"].exists() and "stayed" in r[1], "one that can't be opened is listed, and stays", (row, r))


def holds_all(folder):
    return {p.name: p.read_bytes().decode("utf-8", "replace") for p in folder.iterdir() if p.is_file()}


for part in (one_name, retried, stopped_anywhere, says_so, no_blank, backups, left_behind):
    part()
print("all passed" if not fails else f"{len(fails)} failed")
sys.exit(1 if fails else 0)
