"""kit_targeted: a targeted update (1.9.0), for `kit-update --files`: only the files a release changed are copied, each after its
checksum says nobody changed it here, and your own edits stay. The full installer isn't run.

  plan(repo, kit, home, base, ref)   what it would do, a row to a file: {"to", "what", "why", "new"}
      copy      the installed file is the one the last release shipped: replaced
      merge     you've changed it: the release's changes are worked into yours (git's three-way merge)
      clash     you both changed the same lines: yours is left, and the release's version goes beside it as NAME.new
      remove    the release dropped it, and yours is still the shipped one
      keep      dropped by the release, but changed here: left
  apply(plan, ...)                   checks every file again, saves each one's old version, then writes; {"backup", "done"}
  rules(kit)                         the permission rules this release would add to Claude Code's settings: named, never added here
  put_back(kit, id)                  the files of one update as they were

Which files: what the installer copies (kit/, shared/, platform/, tests/evals, and the manuals) goes to .install/; KIT.md, the agents,
and the other starter files also have a living copy in Kit's folder, and agents one in ~/.claude/agents, whose `model:` line stays as
it is there. Standard library only, plus git.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

DOCS = ("README.md", "INSTALL.md", "DESIGN.md", "VERSION", "CHANGELOG.md", "GOVERNANCE.md", "ONBOARDING.md", "DEPENDENCIES.md")
MODEL = re.compile(rb"(?m)^model:.*\n?")
BACKUPS = ".install/backups"


class Stop(Exception):
    pass


def _git(repo, *args, ok=(0,)):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=120)
    if r.returncode not in ok:
        raise Stop(f"git {args[0]} failed: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return r.stdout


def blob(repo, ref, path):
    r = subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{path}"], capture_output=True, timeout=60)
    return r.stdout if r.returncode == 0 else None


def need(repo, ref, path):
    """A file the change list says is there: one that can't be read stops the update, and is never taken for one the release dropped."""
    data = blob(repo, ref, path)
    if data is None:
        raise Stop(f"git can't read {path} at {ref[:12]}, which should be there. Nothing was changed; try `git fsck` in the clone")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def read(p):
    try:
        return pathlib.Path(p).read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None


def merge(mine, base, theirs):
    """(the merged bytes, True when lines clash)."""
    if any(b"\0" in x for x in (mine, base, theirs)):
        return mine, True
    with tempfile.TemporaryDirectory() as t:
        names = []
        for n, data in (("mine", mine), ("base", base), ("theirs", theirs)):
            p = os.path.join(t, n)
            with open(p, "wb") as f:
                f.write(data)
            names.append(p)
        r = subprocess.run(["git", "merge-file", "-p", *names], capture_output=True, timeout=60)
    return r.stdout, r.returncode != 0


def _render(data, owner, date, computer):
    for k, v in (("{{OWNER}}", owner), ("{{DATE}}", date), ("{{COMPUTER}}", computer)):
        data = data.replace(k.encode(), v.encode("utf-8"))
    return data


def _agent(mine, base, theirs):
    """An agent's text with your model line kept: compared, and merged, without it."""
    line = MODEL.search(mine)
    bare = [MODEL.sub(b"", x, count=1) for x in (mine, base, theirs)]
    if bare[0] == bare[2]:
        return mine, "same"
    if bare[0] == bare[1]:
        new, what = theirs, "copy"
    else:
        new, clash = merge(*bare)
        if clash:
            return mine, "clash"
        what = "merge"
    if line:
        if MODEL.search(new):
            new = MODEL.sub(lambda _m: line.group(0), new, count=1)
        else:                          # after the first line of the header, where Claude Code looks for it
            new = re.sub(rb"(?m)^(name:.*\n)", lambda m: m.group(1) + line.group(0), new, count=1)
    return new, what


def targets(path, kit, home):
    """Where a file of the repository lives once it's installed: [(path, 'package' | 'live' | 'agent')]."""
    kit, home = pathlib.Path(kit), pathlib.Path(home)
    top = path.split("/", 1)[0]
    if path in DOCS:
        return [(kit / ".install" / path, "package")]
    if path.startswith("tests/evals/") or path.startswith("tests/") and any((kit / ".install/tests").glob("*.py")):          # 1.10: an ordinary install has tests/evals alone, and was given each test that changed
        return [(kit / ".install" / path, "package")]
    if top not in ("kit", "shared", "platform"):
        return []
    out = [(kit / ".install" / path, "package")]
    if top == "kit":
        rel = path[4:]
        if re.fullmatch(r"agents/[^/]+\.md", rel):
            out += [(kit / rel, "agent"), (home / ".claude" / rel, "agent")]
        else:
            out.append((kit / rel, "live"))
    return out


def plan(repo, kit, home, base, ref="HEAD", owner="", date="", computer="Mac"):
    repo, rows = pathlib.Path(repo), []
    listed = _git(repo, "diff", "--name-status", "--no-renames", "-z", base, ref).decode("utf-8").split("\0")
    changed = list(zip(listed[1::2], listed[0::2]))
    for path, status in changed:
        old = None if status[:1] == "A" else need(repo, base, path)
        new = None if status[:1] == "D" else need(repo, ref, path)
        for to, kind in targets(path, kit, home):
            a, b = old, new
            if kind != "package":
                a, b = (x and _render(x, owner, date, computer) for x in (old, new))
            mine = read(to)
            row = {"path": path, "to": str(to), "kind": kind, "had": sha(mine), "new": None,
                   "exec": path.startswith(("shared/bin/", "platform/")) and bool(new) and new[:2] == b"#!"}
            if b is None:
                if mine is None:
                    continue
                same = mine == a
                if kind != "package":          # a starter file of yours is never taken away
                    continue
                row.update(what="remove" if same else "keep", why="" if same else "the release dropped it, but it's been changed here")
            elif mine == b:
                continue
            elif mine is None:
                if kind != "package" and a is not None:     # you took it away: it stays away
                    continue
                row.update(what="copy", why="new", new=b)
            elif kind == "agent":
                text, what = _agent(mine, a if a is not None else b"", b)
                if what == "same" or text == mine and what != "clash":
                    continue
                row.update(what=what, new=b if what == "clash" else text, why="your model line stays" if MODEL.search(mine) else "")
            elif mine == a:
                row.update(what="copy", new=b, why="")
            else:
                text, clash = merge(mine, a or b"", b)
                if text == mine and not clash:      # two versions that can't be merged are never "nothing to do" (1.9.3: a binary was)
                    continue
                row.update(what="clash" if clash else "merge", new=b if clash else text, why="you've changed the same lines" if clash else "with your changes kept")
            if row["what"] == "clash":
                row["beside"] = str(beside(to, row["new"]))
                row["beside_had"] = sha(read(row["beside"]))
            rows.append(row)
    return rows


def beside(to, new):
    """Where the release's version goes when yours stays: NAME.new, or NAME.new2... when that one holds something else (1.9.3)."""
    to = pathlib.Path(to)
    for n in range(1, 100):
        p = to.with_name(to.name + (".new" if n == 1 else f".new{n}"))
        if read(p) in (None, new):
            return p
    raise Stop(f"{to.name} has ninety-nine .new files beside it: take some away")


def put(path, data, execute=False, mode=None):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        mode = (path.stat().st_mode & 0o777) if path.exists() else 0o700 if execute else 0o600
    if execute:
        mode |= 0o100
    tmp = path.with_name(f".{path.name}.{os.getpid()}.kit-update.tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def apply(rows, kit, now=None, hold=False):
    """Every file is checked again first: one that changed since the plan stops all of it, before anything is written. With HOLD the
    note that an update is under way stays when the files are in place, for the caller to take away (unmark) once the version
    record and what follows are written too (1.9.10, W23: a stop between the two left new files, the old version, and no note)."""
    kit = pathlib.Path(kit)
    moved = [r["to"] for r in rows if sha(read(r["to"])) != r["had"]]
    if moved:
        raise Stop("changed while this was being worked out, so nothing was written: " + ", ".join(moved[:5]))
    stamp = (now or dt.datetime.now()).strftime("%Y%m%d-%H%M%S")
    root, n = kit / BACKUPS / f"update-{stamp}", 1
    (kit / BACKUPS).mkdir(parents=True, exist_ok=True, mode=0o700 if os.name != "nt" else 0o777)
    while True:                                           # 1.9.10: two updates in one second each get a folder of their own; mkdir decides, so neither takes the other's
        try:
            root.mkdir(mode=0o700 if os.name != "nt" else 0o777)
            break
        except FileExistsError:
            n += 1
            root = kit / BACKUPS / f"update-{stamp}-{n}"
    kept = []
    for i, r in enumerate(rows):
        to = pathlib.Path(r["to"])
        if r["what"] == "clash":
            to = beside(to, r["new"])         # looked at again now: one written since the plan isn't written over
        old = read(to)
        if r["what"] != "clash" and sha(old) != r["had"]:     # 1.9.10 (V09): saved after the check above and before its copy was taken; nothing is installed yet
            shutil.rmtree(root, ignore_errors=True)
            raise Stop(f"{to.name} was changed while this was being worked out, so nothing was written. That change is kept; try again")
        entry = {"to": str(to), "copy": None, "mode": None, "existed": old is not None, "before": sha(old), "after": None if r["what"] == "remove" else sha(r["new"])}
        if r["what"] == "keep":
            continue
        if old is not None:
            entry.update(copy=f"{i:04d}", mode=to.stat().st_mode & 0o777)
            put(root / entry["copy"], old, mode=0o600)
        kept.append((entry, r, to, sha(old)))
    put(root / "files.json", json.dumps({"made": stamp, "files": [e for e, _r, _t, _h in kept]}, indent=1).encode())
    # A stop of any kind puts everything back, not only a disk error (1.9.7): Control-C, or the system ending the program, used to leave
    # some files new and the rest old with nothing said. And a note is kept while the files are written (kit_halfway), so a stop nothing
    # can catch, a power cut, is found by the next kit-update, which says what to do.
    try:
        mark(kit, root.name, len(kept))
    except OSError as e:                      # 1.10: with nowhere to say an update is under way, one that's cut off couldn't be found again
        shutil.rmtree(root, ignore_errors=True)
        raise Stop(f"the note that an update is under way couldn't be written ({e.strerror or type(e).__name__}), so no file was changed. Look at .install/halfway, then try again") from None
    old_signals = _stops()
    try:
        for entry, r, to, had in kept:
            if sha(read(to)) != had:             # looked at again now: someone saved it while the ones before it were written (1.9.3)
                put_back(kit, root.name, noted=True)
                unmark(kit)
                raise Stop(f"{to.name} was changed while this was being installed. That change is kept, and everything else is back as it was; try again")
            if r["what"] == "remove":
                to.unlink()
            else:
                put(to, r["new"], r["exec"])
    except OSError as e:
        put_back(kit, root.name, noted=True)
        unmark(kit)
        raise Stop(f"couldn't write {to} ({e.strerror}); everything is back as it was") from None
    except (KeyboardInterrupt, SystemExit):
        put_back(kit, root.name, noted=True)
        unmark(kit)
        raise Stop("it was stopped while the files were being written, so everything is back as it was; run it again when you're ready") from None
    finally:
        _stops(old_signals)
    if not hold:
        unmark(kit)
    return {"backup": root.name, "done": len(kept)}


JOB = "kit-update files"


def _stops(old=None):
    """Being told to end (not only Control-C) raises, so the files can be put back first. With OLD, what was there before goes back."""
    import signal
    names = [n for n in ("SIGTERM", "SIGHUP") if hasattr(signal, n)]
    if old is not None:
        for n, h in old.items():
            try:
                signal.signal(getattr(signal, n), h)
            except (ValueError, OSError):
                pass
        return None

    def end(num, _frame):
        raise SystemExit(128 + num)
    was = {}
    for n in names:
        try:
            was[n] = signal.signal(getattr(signal, n), end)
        except (ValueError, OSError):            # not the main thread, or not a signal this system lets a program catch
            pass
    return was


def mark(kit, name, count):
    """The note that an update is under way. One that can't be written is the caller's to stop for: it's raised (1.10)."""
    try:
        import kit_halfway
    except ImportError:                          # an older Kit's shared folder, mid-update: the update itself still goes on
        return
    kit_halfway.begin(JOB, ["its files"], f"{count} files of an update were being written", back=[f"kit-update --files-back {name}"], kit=kit)


BACK_JOB = "kit-update files back"


def back_mark(kit, name, count):
    """Going back keeps a note while it writes, as an install does (1.9.10, X09): a disk error part-way left some files old, some new,
    the newer version on record and nothing to say so. One that can't be written is raised (1.10)."""
    try:
        import kit_halfway
    except ImportError:
        return
    kit_halfway.begin(BACK_JOB, ["its files"], f"{count} files of an update were being put back", back=[f"kit-update --files-back {name}"], kit=kit)


def back_unmark(kit):
    try:
        import kit_halfway
        kit_halfway.end(BACK_JOB, kit)
    except (ImportError, OSError):
        pass


def back_cut_off(kit):
    """The update that was being put back when everything stopped, or ""."""
    try:
        import kit_halfway
        note = kit_halfway.get(BACK_JOB, kit)
    except ImportError:
        return ""
    if not note or note.get("pid") == os.getpid():
        return ""
    return next((b.split()[-1] for b in note.get("back", []) if "--files-back" in b), "")


def unmark(kit):
    try:
        import kit_halfway
        kit_halfway.end(JOB, kit)
    except (ImportError, OSError):
        pass


def cut_off(kit):
    """The update whose files were being written when everything stopped: (its name, how many it had put in place, how many it hadn't), or
    None. Nothing is changed."""
    try:
        import kit_halfway
        note = kit_halfway.get(JOB, kit)
    except ImportError:
        return None
    if not note or note.get("pid") == os.getpid():
        return None
    try:
        import kit_runs
        if kit_runs.alive(note.get("pid")) and not kit_halfway._old(note.get("at"), hours=1):
            return None                          # an update is going right now
    except ImportError:
        pass
    name = next((b.split()[-1] for b in note.get("back", []) if "--files-back" in b), "")
    try:
        _root, record, todo, left = look_back(kit, name)
    except Stop:
        return name, None, None
    return name, len(todo), len(record["files"]) - len(todo) - len(left)


def age(p):
    """What puts updates in the order they were made: the second, then the number a second update in one second gets, as a number (1.10:
    as text, -10 came before -9, so the newest was passed over, and the first to be cleared away)."""
    m = re.fullmatch(r"update-(\d{8}-\d{6})(?:-(\d+))?", pathlib.Path(p).name)
    return (m.group(1), int(m.group(2) or 1)) if m else (pathlib.Path(p).name, 0)


def _named_in(job, kit):
    """The update a halfway note is about, whoever wrote it, or ""."""
    try:
        import kit_halfway
        note = kit_halfway.get(job, kit) or {}
    except ImportError:
        return ""
    return next((b.split()[-1] for b in note.get("back", []) if "--files-back" in b), "")


def _its_record(kit, root, e, cur, was):
    """Whether the version record CUR is the one this update wrote over its own copy WAS, while its note is still there: a stop between
    writing the record and remembering how it ended up made it look like a file changed since, and it stayed when the files went back
    (1.10). record() keeps what was installed before in "previous", so that says whose it is."""
    if pathlib.Path(e["to"]) != pathlib.Path(kit) / ".install/VERSION.json" or root.name not in (_named_in(JOB, kit), _named_in(BACK_JOB, kit)):
        return False
    try:
        old, new = json.loads(was.decode("utf-8-sig")), json.loads(cur.decode("utf-8-sig"))
        return bool(new["previous"]) and all(new["previous"].get(k) == old.get(k) for k in ("version", "commit", "installed"))
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def look_back(kit, name=None):
    """(its folder, its record, [what's put back], [what's left alone]) for one update, the newest without a name: every copy that's
    needed is there and whole, or it stops. Changes nothing."""
    kit = pathlib.Path(kit)
    all_ = sorted((p for p in (kit / BACKUPS).glob("update-*") if (p / "files.json").is_file()), key=age)
    root = next((p for p in all_ if p.name == name), None) if name else all_[-1] if all_ else None
    if not root:
        raise Stop("there's no targeted update to put back" + (f" called {name}" if name else ""))
    # Every copy that's needed is looked at before any file is changed (1.9.3): one that was gone took the working file with it.
    left, todo, bad = [], [], []
    try:
        record = json.loads((root / "files.json").read_text(encoding="utf-8"))
        record["files"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Stop(f"{root.name}'s own list can't be read, so nothing was changed") from None
    for e in record["files"]:
        cur, existed = read(e["to"]), e.get("existed", bool(e["copy"]))
        was = read(root / e["copy"]) if e["copy"] else None
        if existed and (was is None or e.get("before", sha(was)) != sha(was)):
            if sha(cur) != e.get("before"):
                bad.append(pathlib.Path(e["to"]).name + (" (its copy is gone)" if was is None else " (its copy is damaged)"))
        elif cur != was:
            if sha(cur) != e["after"] and _its_record(kit, root, e, cur, was):
                todo.append((pathlib.Path(e["to"]), was, e["mode"], sha(cur)))
            elif sha(cur) != e["after"]:
                left.append(e["to"])
            else:
                todo.append((pathlib.Path(e["to"]), was, e["mode"], e["after"]))
    if bad:
        raise Stop(f"{root.name} can't be put back whole, so nothing was changed: {', '.join(bad[:5])}")
    return root, record, todo, left


def version_in(kit, root, record):
    """The version an update's files were before it: from its own copy of the version record, not from the latest one."""
    for e in record["files"]:
        if pathlib.Path(e["to"]) == pathlib.Path(kit) / ".install/VERSION.json" and e.get("copy"):
            try:
                return json.loads((root / e["copy"]).read_text(encoding="utf-8")).get("version") or "0"
            except (OSError, ValueError, AttributeError):
                break
    raise Stop(f"{root.name} doesn't say which version it came from, so nothing was changed")


def put_back(kit, name=None, noted=False):
    """One update's files as they were (the newest, without a name): [what was left alone, since it changed after]. It keeps a note while it
    writes, and with nowhere to write one it stops before the first file (1.10, X09), unless NOTED: the update being put back has its own
    note, still there, which says the same."""
    root, record, todo, left = look_back(kit, name)
    try:
        back_mark(kit, root.name, len(todo))
    except OSError as e:
        if not noted:
            raise Stop(f"the note that files are being put back couldn't be written ({e.strerror or type(e).__name__}), so none was. Look at .install/halfway, then try again") from None
    for to, was, mode, after in todo:
        if sha(read(to)) != after:                       # 1.9.10 (X03): saved while the files before it were being put back. It's kept, and said
            left.append(str(to))
            continue
        if was is None:
            to.unlink()
        else:
            put(to, was, mode=mode)
    for k in record.get("links", []):                    # only one still pointing where this update pointed it
        at = pathlib.Path(k["at"])
        if at.is_symlink() and points_at(os.readlink(at), k["to"]) and not os.path.exists(k["to"]):
            at.unlink()
    back_unmark(kit)                                     # after the links too (1.10)
    return root.name, left


def points_at(got, to, windows=None):
    """Whether GOT, what the system says a link points at, is TO, the place this update pointed it. Windows hands a link's target
    back with \\\\?\\ in front, and holds C:\\Kit and c:/kit to be one place; until 1.9.9 the two were compared letter for letter, so
    on Windows the link of a new command stayed behind when its update was put back (review case T37)."""
    windows = os.name == "nt" if windows is None else windows
    if not windows:
        return str(got) == str(to)
    import ntpath

    def plain(p):
        p = str(p)
        p = "\\\\" + p[8:] if p[:8].upper() == "\\\\?\\UNC\\" else p[4:] if p.startswith("\\\\?\\") else p
        return ntpath.normcase(ntpath.normpath(p))
    return plain(got) == plain(to)


def settle(kit, name, path):
    """PATH was written again after apply() (the version record): remember how it ended up, so put_back knows it's unchanged."""
    f = pathlib.Path(kit) / BACKUPS / name / "files.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    for e in d["files"]:
        if e["to"] == str(path):
            e["after"] = sha(read(path))
    put(f, json.dumps(d, indent=1).encode())


def links(kit, home, names, backup=None, failed=None):
    """~/.local/bin/NAME for each command, to Kit's own copy; anything else already there is left alone. With BACKUP, the update they
    belong to, going back takes them away again: what's to be linked is written down before the first is made (1.10, R48: it was
    written after the last, so a stop between two left links that nothing took away). FAILED is a list for the ones that couldn't be made."""
    todo, made, other = [], [], []
    for n in names:
        at, to = pathlib.Path(home) / ".local/bin" / n, pathlib.Path(kit) / ".install/shared/bin" / n
        if not to.is_file():
            continue
        if at.is_symlink() or at.exists():
            if at.resolve() != to.resolve():
                other.append(n)
            continue
        todo.append((n, at, to))
    if backup and todo:
        f = pathlib.Path(kit) / BACKUPS / backup / "files.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        d["links"] = [{"at": str(at), "to": str(to)} for _n, at, to in todo]
        put(f, json.dumps(d, indent=1).encode())
    for n, at, to in todo:
        try:
            at.parent.mkdir(parents=True, exist_ok=True)
            at.symlink_to(to)
            made.append(n)
        except OSError as e:
            if failed is None:
                raise
            failed.append(f"{n} ({e.strerror or type(e).__name__})")
    return made, other


def rules(shared, settings, manifest):
    """The rules a release would add ({"added", "retired"}), worked out on a copy: nothing is changed. None when
    they couldn't be worked out."""
    code = ("import json,sys; sys.path.insert(0,sys.argv[1]); import kit_setup as k, contextlib, io\n"
            "s=json.loads(open(sys.argv[2],encoding='utf-8-sig').read()); m=k.new_manifest()\n"
            "try: m=json.loads(open(sys.argv[3],encoding='utf-8-sig').read())\n"
            "except OSError: pass\n"
            "with contextlib.redirect_stdout(io.StringIO()): c=k.merge_rules(s.setdefault('permissions',{}), m['settings'])\n"
            "print(json.dumps(c))")
    import sys
    try:
        r = subprocess.run([sys.executable, "-c", code, str(shared), str(settings), str(manifest)], capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def prune(kit, keep=5, but=""):
    """The newest KEEP updates stay, and BUT, the one just made, whatever the clock said when it was."""
    old = sorted((pathlib.Path(kit) / BACKUPS).glob("update-*"), key=age)[:-keep]
    for p in [p for p in old if p.name != but]:
        shutil.rmtree(p, ignore_errors=True)
