"""kit_libcatalog: the library's catalog (.install/library/index.db), and reading the folders into it (1.9.13; moved out of kit-library, word for word).
A folder macOS won't let a scheduled job read raises NeedsApp, and run_in_app hands the work to KitLibrary.app.
"""
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import time

import kit_door
import kit_libbase as base
import kit_libconf as conf
from kit_libsearch import find_refs
from kit_libtext import DOC_EXTS, NAME_ONLY_EXTS, NeedsApp, extract, pdf_texts

MEDIA_EXTS = {".mp3", ".m4a", ".wav", ".aac", ".aif", ".aiff", ".flac", ".mp4", ".m4v", ".mov", ".wmv", ".avi",
              ".mkv", ".mpg", ".mpeg", ".3gp", ".webm"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".gif", ".tif", ".tiff", ".bmp", ".webp"}
# Folders that are really one file. The ones in DOC_EXTS are cataloged; the rest are skipped whole.
PACKAGES = {".scriv", ".rtfd", ".pages", ".key", ".numbers", ".vellum", ".app", ".photoslibrary", ".bundle",
            ".band", ".logicx", ".imovielibrary", ".fcpbundle", ".musiclibrary", ".lrdata", ".sparsebundle",
            ".framework", ".plugin", ".kext", ".xcodeproj", ".playground", ".dsym"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (
  id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, collection TEXT NOT NULL, rel TEXT NOT NULL,
  area TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, ext TEXT NOT NULL, kind TEXT NOT NULL,
  size INTEGER, mtime REAL, added REAL, indexed REAL, chars INTEGER DEFAULT 0, status TEXT,
  tags TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS docs_collection ON docs(collection);
CREATE TABLE IF NOT EXISTS refs (doc INTEGER NOT NULL, book TEXT NOT NULL, chapter INTEGER NOT NULL,
  v1 INTEGER, v2 INTEGER);
CREATE INDEX IF NOT EXISTS refs_passage ON refs(book, chapter);
CREATE INDEX IF NOT EXISTS refs_doc ON refs(doc);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(title, rel, tags, body,
  tokenize = 'porter unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def connect(create=True):
    if (not create or kit_door.on()) and not base.DB.exists():
        raise base.Fail("there's no catalog yet: run kit-library index")
    if kit_door.on():                                    # read-only here (1.9.12)
        at, uri = kit_door.database(base.DB)
        return sqlite3.connect(at, timeout=60, uri=uri)
    base.STATE.mkdir(parents=True, exist_ok=True)
    os.chmod(base.STATE, 0o700)
    db = sqlite3.connect(str(base.DB), timeout=60)
    db.execute("PRAGMA busy_timeout=60000")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA secure_delete=ON")                # what's taken out is written over, not only marked free (1.9.12)
    db.executescript(SCHEMA)
    for p in (base.DB, pathlib.Path(str(base.DB) + "-wal"), pathlib.Path(str(base.DB) + "-shm")):
        if p.exists():
            os.chmod(p, 0o600)
    return db


def meta(db, key, value=None):
    if value is None:
        row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None
    db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, str(value)))


def tagstr(tags):
    return (" " + " ".join(tags) + " ") if tags else ""


def store(db, rec, text, status, refs):
    """Add or replace one document: its row, its searchable text, and its passages."""
    now = time.time()
    row = db.execute("SELECT id, added FROM docs WHERE path=?", (rec["path"],)).fetchone()
    vals = (rec["collection"], rec["rel"], rec["area"], rec["title"], rec["ext"], rec["kind"], rec["size"],
            rec["mtime"], now, len(text), status, tagstr(rec["tags"]))
    if row:
        doc = row[0]
        db.execute("UPDATE docs SET collection=?, rel=?, area=?, title=?, ext=?, kind=?, size=?, mtime=?, indexed=?, "
                   "chars=?, status=?, tags=? WHERE id=?", vals + (doc,))
        db.execute("DELETE FROM fts WHERE rowid=?", (doc,))
        db.execute("DELETE FROM refs WHERE doc=?", (doc,))
    else:
        cur = db.execute("INSERT INTO docs(collection, rel, area, title, ext, kind, size, mtime, indexed, chars, "
                         "status, tags, path, added) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         vals + (rec["path"], now))
        doc = cur.lastrowid
    db.execute("INSERT INTO fts(rowid, title, rel, tags, body) VALUES (?,?,?,?,?)",
               (doc, rec["title"], rec["rel"], " ".join(rec["tags"]), text))
    db.executemany("INSERT INTO refs(doc, book, chapter, v1, v2) VALUES (?,?,?,?,?)", [(doc,) + r for r in refs])
    return doc


def forget(db, doc_ids):
    for doc in doc_ids:
        db.execute("DELETE FROM docs WHERE id=?", (doc,))
        db.execute("DELETE FROM fts WHERE rowid=?", (doc,))
        db.execute("DELETE FROM refs WHERE doc=?", (doc,))
    if doc_ids:                                          # the word index keeps a removed document's words until its parts are put together (1.9.12)
        db.execute("INSERT INTO fts(fts) VALUES('optimize')")


def retag(db, cfg):
    """Recompute every document's tags from the configuration (no file is read)."""
    changed = 0
    for doc, path, tags in db.execute("SELECT id, path, tags FROM docs").fetchall():
        new = tagstr(conf.tags_for(cfg, path))
        if new != tags:
            db.execute("UPDATE docs SET tags=? WHERE id=?", (new, doc))
            db.execute("UPDATE fts SET tags=? WHERE rowid=?", (new.strip(), doc))
            changed += 1
    return changed


def kind_of(ext, coll):
    if ext in DOC_EXTS:
        return "document"
    if ext in MEDIA_EXTS:
        return "media"
    if ext in IMAGE_EXTS and coll.get("images"):
        return "image"
    return None


def package_stats(path):
    size, newest = 0, os.stat(path).st_mtime
    for dp, _, fns in os.walk(path):
        for f in fns:
            try:
                st = os.stat(os.path.join(dp, f))
            except OSError:
                continue
            size += st.st_size
            newest = max(newest, st.st_mtime)
    return size, newest


def walk(cfg, coll, folder, other_folders, unread):
    """Each file to catalog in one folder of a collection: dicts with path, rel, area, ext, kind, size,
    mtime. Skips hidden files, exclusions, folders that belong to a more specific collection, and the
    insides of packages (a Scrivener project is one document). A folder inside that can't be read is added to UNREAD: what's in it isn't known,
    so nothing cataloged from it is gone (1.9.13)."""
    def refused(e, at=None):
        if not isinstance(e, FileNotFoundError):              # one deleted meanwhile is gone
            unread.add(at or e.filename)

    try:
        os.listdir(folder)
    except PermissionError:
        raise NeedsApp(str(folder))

    def item(full, rel, ext, size, mtime):
        parts = rel.split(os.sep)
        return {"path": full, "rel": rel, "area": parts[0] if len(parts) > 1 else "", "ext": ext,
                "kind": kind_of(ext, coll), "size": size, "mtime": mtime,
                "title": base.clean_title(os.path.splitext(parts[-1])[0])}

    for dp, dns, fns in os.walk(folder, onerror=refused):
        keep = []
        for d in sorted(dns):
            full = os.path.join(dp, d)
            rel = os.path.relpath(full, folder)
            if d.startswith(".") or full in other_folders or conf.excluded(cfg, coll, rel):
                continue
            ext = os.path.splitext(d)[1].lower()
            if ext in PACKAGES:
                if ext in DOC_EXTS:
                    try:
                        size, mtime = package_stats(full)
                    except OSError as e:
                        refused(e, full)
                        continue
                    yield item(full, rel, ext, size, mtime)
                continue
            keep.append(d)
        dns[:] = keep
        for f in sorted(fns):
            if f.startswith("."):
                continue
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, folder)
            ext = os.path.splitext(f)[1].lower()
            if not kind_of(ext, coll) or conf.excluded(cfg, coll, rel):
                continue
            try:
                st = os.stat(full)
            except OSError as e:
                refused(e, dp)
                continue
            yield item(full, rel, ext, st.st_size, st.st_mtime)


def IndexLock():
    """One index run at a time, by Kit's one lock (kit_lock; 1.9.7): a second one is told at once, and which program has it."""
    import kit_lock
    base.STATE.mkdir(parents=True, exist_ok=True)
    return kit_lock.Job(base.LOCK, "another index run is going; try again when it finishes", base.Fail)


def text_now(db, ident):
    """(a document's text, a line to say or ""): the catalog's, unless the file has changed since it was cataloged (1.10). Then the file is
    read again here, for this answer only (the next index keeps it); one that can't be read now, or a PDF, gives the catalog's words and
    says they're from before the change."""
    row = db.execute("SELECT d.path, d.ext, d.size, d.mtime, f.body FROM docs d LEFT JOIN fts f ON f.rowid = d.id WHERE d.id = ?", (ident,)).fetchone()
    if not row:
        return "", ""
    path, ext, size, mtime, body = row
    try:
        st = os.stat(path)
        size_now, at = package_stats(path) if os.path.isdir(path) else (st.st_size, st.st_mtime)
    except FileNotFoundError:
        return body or "", "the file isn't there now: these are its words as they were cataloged"
    except OSError:
        return body or "", ""
    if size_now == size and abs((mtime or 0) - at) < 0.001:
        return body or "", ""
    if ext != ".pdf" and ext not in NAME_ONLY_EXTS:
        try:
            text, status = extract(path, ext)
        except (OSError, base.Fail, NeedsApp):
            text, status = "", "error"
        if status == "ok" and text:
            return text, "the file has changed since it was cataloged, so it was read again"
    return body or "", f"the file has changed since it was cataloged: these are its words as of {base.day(mtime)} (kit-library index reads it again)"


def as_text(path):
    """False for a name the catalog can't hold: one with bytes that aren't UTF-8, which a disk outside macOS and Windows will keep (a file
    brought from an older system)."""
    try:
        str(path).encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def index_items(db, cfg, items, started, deadline, say):
    """Read the text of each item and store it. Returns how many were read; stops at the deadline."""
    done = 0
    odd = [it for it in items if not as_text(it["path"])]
    if odd:                                     # one such name used to stop the whole index with a traceback (1.9.7)
        items = [it for it in items if as_text(it["path"])]
        line = (f"left out: {len(odd)} file{'s' if len(odd) != 1 else ''} whose name{'s have' if len(odd) != 1 else ' has'} bytes this computer can't read as text "
                f"(the first: {ascii(os.path.basename(odd[0]['path']))}). Renamed, {'they are' if len(odd) != 1 else 'it is'} read like any other")
        say("  " + line)
        base.log("index: " + line)
    pdfs = [it for it in items if it["ext"] == ".pdf"]
    others = [it for it in items if it["ext"] != ".pdf"]

    def keep(it, text, status):
        nonlocal done
        c, _, _ = conf.owner(cfg, it["path"])
        it = dict(it, collection=c["name"] if c else it.get("collection", "?"), tags=conf.tags_for(cfg, it["path"]))
        refs = []
        if c and c.get("scripture"):
            refs = find_refs(it["title"], strict=False) + [r for r in find_refs(text) if r]
            refs = list(dict.fromkeys(refs))[:500]
        store(db, it, text, status, refs)
        done += 1
        if done % 50 == 0:
            db.commit()
            say(f"  {done} read ({time.time() - started:.0f}s)")

    for it in others:
        if deadline and time.time() > deadline:
            return done, True
        if it["kind"] != "document" or it["ext"] in NAME_ONLY_EXTS:
            keep(it, "", "name-only")
            continue
        text, status = extract(it["path"], it["ext"])
        keep(it, text, status)
    for i in range(0, len(pdfs), 10):
        if deadline and time.time() > deadline:
            return done, True
        group = pdfs[i:i + 10]
        got = pdf_texts([it["path"] for it in group], ocr=cfg.get("ocr"), deadline=deadline)
        for it in group:
            text, status = got.get(it["path"], ("", "error:no-output"))
            keep(it, text, status)
    db.commit()
    return done, False


def index_paths(db, cfg, paths):
    """Catalog particular files now (a delivery, say), if they're inside a collection."""
    items = []
    for p in paths:
        p = str(pathlib.Path(p).resolve())
        c, folder, rel = conf.owner(cfg, p)
        if not c or not os.path.exists(p):
            continue
        ext = os.path.splitext(p)[1].lower()
        if not kind_of(ext, c):
            continue
        st = os.stat(p)
        parts = rel.split(os.sep)
        items.append({"path": str(p), "rel": rel, "area": parts[0] if len(parts) > 1 else "", "ext": ext,
                      "kind": kind_of(ext, c), "size": st.st_size, "mtime": st.st_mtime,
                      "title": base.clean_title(os.path.splitext(parts[-1])[0])})
    return index_items(db, cfg, items, time.time(), None, lambda m: None)[0]


def run_in_app(argv):
    """Run kit-library ARGS inside KitLibrary.app (which holds the folder permission); relay its output."""
    if base.IN_APP:
        raise base.Fail("KitLibrary.app can't read that folder either: open System Settings > Privacy & Security > "
                   "Files and Folders and turn on Documents for KitLibrary")
    if not base.APP.exists():
        raise base.Fail(f"this needs folder permission, and KitLibrary.app isn't built ({base.tilde(base.APP.parent)}/build.sh)")
    with tempfile.TemporaryDirectory(prefix="kit-library-") as tmp:
        out, err, code = (os.path.join(tmp, n) for n in ("out", "err", "code"))
        # Only an index takes long. A copy that isn't done in a few minutes is waiting on something nobody sees, usually a
        # permission question on the Mac's screen, and it held a scheduled run up for its whole limit (1.9.2; it was 4 hours).
        limit = 4 * 3600 if argv[:1] == ["index"] else 180
        try:
            r = subprocess.run(["/usr/bin/open", "-W", "-n", "-g", "--stdout", out, "--stderr", err, str(base.APP), "--args",
                                *argv, "--exit-code-to", code], capture_output=True, text=True, timeout=float(os.environ.get("KIT_APP_LIMIT") or limit))
        except subprocess.TimeoutExpired:
            base.log(f"{argv[0]}: KitLibrary.app didn't answer in {limit} s")
            raise base.Fail(f"KitLibrary.app didn't finish the {argv[0]} in {limit // 60} minutes. Look for a question from macOS on this Mac's "
                       "screen about KitLibrary and a folder. Nothing is lost: what's to deliver stays in Kit's outbox, and "
                       "goes with the next delivery (kit-library flush)")
        o = pathlib.Path(out).read_text(errors="replace", encoding="utf-8") if os.path.exists(out) else ""
        e = pathlib.Path(err).read_text(errors="replace", encoding="utf-8") if os.path.exists(err) else ""
        said = pathlib.Path(code).read_text(encoding="utf-8").strip() if os.path.exists(code) else ""
    if o:
        print(o, end="" if o.endswith("\n") else "\n")
    if e:
        print(e, end="" if e.endswith("\n") else "\n", file=sys.stderr)
    if not o and not e and r.returncode:
        raise base.Fail(f"KitLibrary.app didn't run ({(r.stderr or '').strip()[:120]})")
    return int(said) if said.isdigit() else 1                 # its own exit code: `open` gives open's, and words on both sides hid an error (1.9.13). None is a run that broke off


def exit_code_to(argv):
    """Takes run_in_app's own option out of ARGV: the file the caller reads this run's exit code from, or None. Only a new file named "code" in a
    folder run_in_app made will do, since the app may write where the caller mayn't."""
    if not base.IN_APP or argv[-2:-1] != ["--exit-code-to"]:
        return None
    at = pathlib.Path(argv.pop())
    argv.pop()
    return at if at.name == "code" and at.parent.name.startswith("kit-library-") and not at.exists() else None


def doc_row(db, ident):
    if str(ident).lstrip("#").isdigit():
        row = db.execute("SELECT * FROM docs WHERE id=?", (int(str(ident).lstrip("#")),)).fetchone()
    else:
        row = db.execute("SELECT * FROM docs WHERE path=?", (str(base.expand(ident).resolve()),)).fetchone()
    if not row:
        raise base.Fail(f"no document {ident} in the catalog")
    cols = [d[0] for d in db.execute("SELECT * FROM docs LIMIT 0").description]
    return dict(zip(cols, row))
