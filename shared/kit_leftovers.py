"""kit_leftovers: files a stopped program left half made (1.9.5), for kit-storage leftovers.

  found(kit, now)         [{"id", "path", "of", "size", "age", "whole", "newer", "says", "extra", "closed", "spare"}]: temporary files in Kit's
                          folder that are an hour old, whose program is gone. ID goes by what's in it too, so one that took its place has
                          another. OF is the file it was going to be; WHOLE is whether it reads to its end (None: it can't be told, as with
                          text in an encoding Kit can't name); EXTRA the lines it has that the real one doesn't; SPARE that nothing is lost
                          with it: it's empty, or older than its file
  keep(kit, row)          it takes the place of the file it was for, whose old copy stays beside it as NAME.before-TIME
  clear(kit, rows)        they're deleted, and nothing here chooses them (1.10): the command deletes only what you name, on your yes, and never
                          one that changed since it was listed

A file is matched by the names Kit gives them: .NAME.PROGRAM.tmp and its kin. Anything else is left out. Standard library only.
"""
import codecs
import csv
import hashlib
import json
import os
import pathlib
import re
import time

import kit_runs

NAME = re.compile(r"^\.(?P<of>.+?)\.(?P<pid>\d+)(?:\.\d+)?(?:-\d+)?(?:\.(?:gz|kit-update|live\d+))?\.tmp$|^\.?(?P<of2>.+?)\.(?:tmp|kit-tmp)$")
SKIP = {".git", "node_modules", "library", "undo", "xfer", "__pycache__", "site-packages"}
HOUR = 3600


BOMS = ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"), (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16"))


def words(raw):
    """What the bytes say as text, in the encoding their first ones name (UTF-8 when they name none), or None when they don't read as that."""
    try:
        return raw.decode(next((name for mark, name in BOMS if raw.startswith(mark)), "utf-8"))
    except UnicodeDecodeError:
        return None


def whole(path, of):
    """True or False for a file that says where it ends (JSON, HTML, a table); None when it can't be told."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if not raw.strip():
        return False
    ext, text = pathlib.Path(of).suffix.lower(), words(raw)
    if text is None:                                     # another encoding, or bytes that aren't text: neither says it was cut off (1.10)
        return None
    if ext == ".json":
        try:
            json.loads(text)
            return True
        except ValueError:
            return False
    if ext == ".jsonl":
        try:
            rows = [json.loads(x) for x in text.splitlines() if x.strip()]
        except ValueError:
            return False
        # 1.9.10 (W04): every line reads, and the file doesn't end in a line break. A file written by another program can end so; that
        # alone isn't a sign it was cut off, so it's "can't be told", which is never cleared in bulk.
        return (True if text.endswith("\n") else None) if rows else None
    if ext in (".html", ".htm"):
        return "</html>" in text.lower()
    if ext in (".csv", ".tsv"):
        rows = list(csv.reader(text.splitlines(), delimiter="\t" if ext == ".tsv" else ","))
        if not rows or len({len(r) for r in rows if r}) != 1:
            return False
        return True if text.endswith("\n") else None       # as above (1.9.10): whole rows with no last line break may be all of it
    return None


def more(path, of):
    """The lines a file left behind has that the one it was for doesn't, for a file of text: [] when there are none or it isn't text."""
    try:
        new = words(path.read_bytes())
        old = words(of.read_bytes()) if of.is_file() else ""
    except OSError:
        return []
    old = set((old or "").splitlines())
    return [ln.strip() for ln in (new or "").splitlines() if ln.strip() and ln not in old]


def closed(kit, p):
    """Whether what's in it is kept off the screen: it's in one of Kit's closed folders, where a session's model would read it too."""
    import kit_closed
    rel = p.relative_to(kit).as_posix()
    if any(rel == f or rel.startswith(f + "/") for f in kit_closed.FOLDERS):
        return True
    try:                                                  # 1.9.10 (X02): and the folders you declared private yourself, in any spelling, as a chat's own check reads them
        return bool(kit_closed.folder_of(p, "chat", kit))
    except (ValueError, OSError):
        return True


def _id(kit, p, st):
    h = hashlib.sha256(f"{p.relative_to(kit)} {st.st_size} {st.st_mtime_ns}".encode())
    with open(p, "rb") as f:                                 # and by what's in it (1.10): another of the same size, its time put back, had the same one
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:6]


def _says(ok, newer, there, empty, extra):
    more = f", with {len(extra)} line{'s' if len(extra) != 1 else ''} that one doesn't have" if extra else ""
    if empty:
        return "empty, so nothing is lost"
    if not newer:
        return ("half written, and " if ok is False else "") + "older than the file it was for, so nothing is lost"
    if ok is False:
        return "half written, and " + (f"newer than the file it was for{more}" if there else "the file it was for isn't there")
    if ok:
        return "whole, and newer than the file it was for" if there else "whole, and the file it was for isn't there"
    return f"newer than the file it was for{more}; it can't be told whether it's whole" if there else "the file it was for isn't there, and it can't be told whether it's whole"


def found(kit, now=None):
    kit, now, out = pathlib.Path(kit), now or time.time(), []
    for d, dirs, files in os.walk(str(kit)):
        dirs[:] = [x for x in dirs if x not in SKIP and not os.path.islink(os.path.join(d, x))]
        for f in files:
            m = NAME.match(f)
            if not m or not f.endswith("tmp"):
                continue
            p = pathlib.Path(d) / f
            try:
                st = os.lstat(str(p))
            except OSError:
                continue
            if not os.path.isfile(str(p)) or p.is_symlink() or now - st.st_mtime < HOUR:
                continue
            if m.group("pid") and kit_runs.alive(m.group("pid")) and now - st.st_mtime < 86400:
                continue
            of = p.with_name(m.group("of") or m.group("of2"))
            ok = whole(p, of.name)
            try:
                there, newer = of.is_file(), st.st_mtime > of.stat().st_mtime
            except OSError:
                there = False
            newer = not there or newer
            extra = more(p, of) if newer else []
            try:
                ident, empty = _id(kit, p, st), ok is False and not p.read_bytes().strip()
                says, spare = _says(ok, newer, there, empty, extra), empty or not newer
            except OSError:                                  # listed, and never deleted from here: same() can't tell it's the one you saw
                ident, says, spare = hashlib.sha256(str(p).encode()).hexdigest()[:6], "it can't be opened, so nothing can be said about it", False
            out.append({"id": ident, "path": p, "of": of, "size": st.st_size, "age": now - st.st_mtime, "whole": ok, "newer": newer, "says": says,
                        "extra": extra, "closed": closed(kit, p), "spare": spare})
    return sorted(out, key=lambda r: (r["spare"], r["whole"] is False, -r["age"]))


def same(kit, r):
    try:
        return _id(pathlib.Path(kit), r["path"], os.lstat(str(r["path"]))) == r["id"]
    except OSError:
        return False


def keep(kit, r):
    if not r["whole"]:
        raise ValueError(("it can't be told whether it's whole" if r["whole"] is None else "it doesn't read to its end") + ", so it can't take the file's place. Open it and copy what you need")
    import kit_lock
    import kit_save
    with kit_lock.held(pathlib.Path(kit) / ".install/state/leftovers.lock", what="the files left behind"):      # two at once would each set aside the other's
        if not same(kit, r):
            raise ValueError("it changed since it was listed")
        data, mode = r["path"].read_bytes(), 0o600
        old = None
        if r["of"].is_file():
            mode = r["of"].stat().st_mode & 0o777
            stem, n = f"{r['of'].name}.before-{time.strftime('%Y%m%d-%H%M%S')}", 1
            old = r["of"].with_name(stem)
            while old.exists() or old.is_symlink():          # one kept in the same second is never written over (1.10): it may be the only copy
                n += 1
                old = r["of"].with_name(f"{stem}-{n}")
            kit_save.data(old, r["of"].read_bytes(), mode)
        kit_save.data(r["of"], data, mode)
        r["path"].unlink()
    return old


def clear(kit, rows):
    gone = []
    for r in rows:
        if same(kit, r):
            r["path"].unlink()
            gone.append(r)
    return gone


def show(kit, rows):
    """Each one's line: which it is, how old, and what's known of it; and what it has that its file doesn't, unless its folder is closed."""
    for r in rows:
        age = f"{r['age'] / 3600:.0f} hours" if r["age"] < 2 * 86400 else f"{r['age'] / 86400:.0f} days"
        print(f"  {r['id']}  {r['path'].relative_to(kit)}, {r['size'] / 1000:.0f} KB, {age} old: {r['says']}")
        for ln in [] if r.get("closed") else r.get("extra", [])[:3]:
            print(f"          + {ln[:100]}")
        if r.get("extra") and (r.get("closed") or len(r["extra"]) > 3):
            print("          " + ("(it's in a closed folder, so its lines aren't shown here: open it yourself)" if r["closed"] else f"and {len(r['extra']) - 3} more"))


def choose(kit, rows, yes):
    """--clear with nothing named (1.10): what there is, by what would be lost with it, and how to say which. It deletes nothing, with --yes or without."""
    import kit_desk as desk
    for title, some in (("These may be all there is of what's in them:", [r for r in rows if not r["spare"] and r["whole"] is not False]),
                        ("Half written, but newer than anything in their place:", [r for r in rows if not r["spare"] and r["whole"] is False]),
                        ("Nothing is lost with these:", [r for r in rows if r["spare"]])):
        if some:
            print(title)
            show(kit, some)
    spare = [r["id"] for r in rows if r["spare"]]
    print("Nothing was deleted: name the ones to delete." + (f" For {desk.plural(len(spare), 'file')} nothing is lost with: kit-storage leftovers {' '.join(spare)} --clear --yes" if spare else
          " kit-storage leftovers ID --clear --yes"))
    return 1 if yes else 0


def cmd(argv):
    """kit-storage leftovers [ID --keep | --clear | ID... --clear --yes]"""
    import kit_desk as desk
    kit = desk.kit()
    put, out, yes = desk.flag(argv, "--keep"), desk.flag(argv, "--clear"), desk.flag(argv, "--yes")
    rows = found(kit)
    pick = [r for r in rows if r["id"] in argv]
    bad = [a for a in argv if a not in {r["id"] for r in rows}]
    if bad:
        raise desk.Fail(f"not in the list: {', '.join(bad)}")
    if put:
        if len(pick) != 1 or out:
            raise desk.Fail("kit-storage leftovers ID --keep, one at a time")
        try:
            old = keep(kit, pick[0])
        except (ValueError, OSError) as e:
            raise desk.Fail(str(e))
        print(f"{pick[0]['of'].relative_to(kit)} is now what was left behind." + (f" What was there is {old.name}, beside it." if old else ""))
        return 0
    if not rows:
        print("Nothing half made was left behind.")
        return 0
    if out and not pick:
        return choose(kit, rows, yes)
    if out:
        show(kit, pick)
        if not yes:
            print(f"Would delete {desk.plural(len(pick), 'file')}, {sum(r['size'] for r in pick) / 1e6:.1f} MB. Nothing was deleted: add --yes.")
            return 0
        import kit_undo
        kit_undo.none("half-made files aren't kept")
        gone = clear(kit, pick)
        print(f"Deleted {desk.plural(len(gone), 'file')}." + (f" {len(pick) - len(gone)} changed meanwhile and stayed." if len(gone) < len(pick) else ""))
        return 0
    print(f"{desk.plural(len(rows), 'file')} a stopped program left behind, {sum(r['size'] for r in rows) / 1e6:.1f} MB:")
    show(kit, rows[:40])
    if len(rows) > 40:
        print(f"  and {len(rows) - 40} more: --clear lists them all")
    print("ID --keep puts a whole one in place (the old one stays beside it). --clear sorts them by what would be lost and deletes nothing; "
          "ID ... --clear --yes deletes the ones you name.")
    return 0
