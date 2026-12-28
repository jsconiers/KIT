"""kit_leftovers: files a stopped program left half made (1.9.5), for kit-storage leftovers.

  found(kit, now)         [{"id", "path", "of", "size", "age", "whole", "newer", "says", "extra", "closed"}]: temporary files in Kit's folder
                          that are an hour old, whose program is gone. OF is the file it was going to be; WHOLE is whether it reads to its
                          end (None: it can't be told); EXTRA the lines it has that the real one doesn't
  keep(kit, row)          it takes the place of the file it was for, whose old copy stays beside it as NAME.before-TIME
  clear(rows)             they're deleted. Only on your yes, and never one that changed since it was listed. One that's newer than its
                          file is held back unless it's known to be half written (1.9.7: a newer note went, since a note can't say it's whole)

A file is matched by the names Kit gives them: .NAME.PROGRAM.tmp and its kin. Anything else is left out. Standard library only.
"""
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


def whole(path, of):
    """True or False for a file that says where it ends (JSON, HTML, a table); None when it can't be told."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if not raw.strip():
        return False
    ext = pathlib.Path(of).suffix.lower()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return False if ext in (".json", ".jsonl", ".md", ".txt", ".html", ".csv", ".tsv") else None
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
        new = path.read_text(encoding="utf-8").splitlines()
        old = set(of.read_text(encoding="utf-8").splitlines()) if of.is_file() else set()
    except (OSError, UnicodeDecodeError):
        return []
    return [ln.strip() for ln in new if ln.strip() and ln not in old]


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
    return hashlib.sha256(f"{p.relative_to(kit)} {st.st_size} {st.st_mtime_ns}".encode()).hexdigest()[:6]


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
            ok, there = whole(p, of.name), of.is_file()
            newer = not there or st.st_mtime > of.stat().st_mtime
            extra = more(p, of) if newer and ok is not False else []
            says = ("half written" if ok is False else "whole, and newer than the file it was for" if ok and newer and there else "whole, and the file it was for isn't there" if ok and newer
                    else "older than the file it was for, so nothing is lost" if not newer
                    else "newer than the file it was for" + (f", with {len(extra)} line{'s' if len(extra) != 1 else ''} that one doesn't have" if extra else "") + "; it can't be told whether it's whole" if there
                    else "the file it was for isn't there, and it can't be told whether it's whole")
            out.append({"id": _id(kit, p, st), "path": p, "of": of, "size": st.st_size, "age": now - st.st_mtime, "whole": ok, "newer": newer, "says": says,
                        "extra": extra, "closed": closed(kit, p)})
    return sorted(out, key=lambda r: (not (r["whole"] is not False and r["newer"]), -r["age"]))


def same(kit, r):
    try:
        return _id(pathlib.Path(kit), r["path"], os.lstat(str(r["path"]))) == r["id"]
    except OSError:
        return False


def keep(kit, r):
    if not r["whole"]:
        raise ValueError("it doesn't read to its end, so it can't take the file's place. Open it and copy what you need")
    if not same(kit, r):
        raise ValueError("it changed since it was listed")
    import kit_save
    data, mode = r["path"].read_bytes(), 0o600
    old = None
    if r["of"].is_file():
        mode = r["of"].stat().st_mode & 0o777
        old = r["of"].with_name(f"{r['of'].name}.before-{time.strftime('%Y%m%d-%H%M%S')}")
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


def cmd(argv):
    """kit-storage leftovers [ID --keep | ID... --clear --yes | --clear --yes]"""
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
    if out:
        pick = pick or rows
        good = [r for r in pick if r["newer"] and r["whole"] is not False]      # newer, and not known to be half written: it may be all there is (1.9.7)
        if good and len(pick) > len(argv):
            pick = [r for r in pick if r not in good]
            print(f"{desk.plural(len(good), 'file')} may hold something the real one doesn't; name {'it' if len(good) == 1 else 'them'} to clear {'it' if len(good) == 1 else 'them'}: {', '.join(r['id'] for r in good)}")
        if not yes:
            print(f"Would delete {desk.plural(len(pick), 'file')}, {sum(r['size'] for r in pick) / 1e6:.1f} MB. Nothing was deleted: add --yes.")
            return 0
        import kit_undo
        kit_undo.none("half-made files aren't kept")
        gone = clear(kit, pick)
        print(f"Deleted {desk.plural(len(gone), 'file')}." + (f" {len(pick) - len(gone)} changed meanwhile and stayed." if len(gone) < len(pick) else ""))
        return 0
    print(f"{desk.plural(len(rows), 'file')} a stopped program left behind, {sum(r['size'] for r in rows) / 1e6:.1f} MB:")
    for r in rows[:40]:
        print(f"  {r['id']}  {r['path'].relative_to(kit)}, {r['size'] / 1000:.0f} KB, {r['age'] / 86400:.0f} days old: {r['says']}")
        for ln in [] if r.get("closed") else r.get("extra", [])[:3]:
            print(f"          + {ln[:100]}")
        if r.get("extra") and (r.get("closed") or len(r["extra"]) > 3):
            print("          " + ("(it's in a closed folder, so its lines aren't shown here: open it yourself)" if r["closed"] else f"and {len(r['extra']) - 3} more"))
    if len(rows) > 40:
        print(f"  and {len(rows) - 40} more")
    print("ID --keep puts a whole one in place (the old one stays beside it). --clear --yes deletes the ones nothing is lost with; one that's newer "
          "than its file and may be whole is deleted only when you name it.")
    return 0
