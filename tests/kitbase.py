"""What several tests need of a throwaway Kit (1.9.3).

  base(shared)     the small modules the rest of Kit's code stands on, copied into SHARED (a throwaway .install/shared): a test that
                   copies one module by name calls this too
  FOUNDATION       their names
  outlook(folder)  the Outlook reader with its parts, copied into FOLDER (a throwaway .install/platform/mac/mail)
  parts(src, dest) the parts that sit beside the commands of a folder (every _name.py in SRC), copied into DEST: a test that copies
                   one command by name calls this too, since a command's working parts may be in a file of their own (1.9.8)
  who(install)     the one file that names an install's owner and churches, and its reader, copied into a throwaway INSTALL when
                   the install this test runs from has them (1.9.8). base() and parts() do it, so few tests need to ask
  needs(file)      every file of Kit's own that FILE loads, FILE first: read from its import lines, and theirs (1.9.9)
  command(install, *names)
                   each command (or a path under the package, such as "shared/deliver.py") with everything it loads, copied into
                   INSTALL (a throwaway .install) at the same places. A test that copies one command into a throwaway Kit asks
                   this, in place of a list of the command's parts that a split module leaves behind: two tests broke that way
                   in 1.9.8, and two more when a module began to ask Kit's one today
  beside(shared, *names)
                   the same into a folder that stands for shared/ on its own

From a shell test:  python3 tests/kitbase.py copy INSTALL NAME...   (and `needs NAME` prints the list)
"""
import ast
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent / "shared"
FOUNDATION = ("kit_save.py", "kit_logs.py", "kit_day.py", "kit_mdtable.py", "kit_closed.py", "kit_calread.py", "kit_occur.py", "kit_slots.py", "kit_recur.py", "kit_runconfig.py", "kit_shown.py",
              "kit_call.py", "kit_lock.py", "kit_args.py", "kit_discreet.py", "kit_read.py", "kit_libtext.py", "kit_libsearch.py", "kit_libbase.py", "kit_libconf.py", "kit_libcatalog.py", "kit_libtags.py", "kit_libword.py", "kit_libout.py", "kit_ics.py", "kit_same.py", "kit_amounts.py", "kit_moves.py", "kit_ledger.py", "kit_door.py")
# The Outlook reader and the parts beside it (1.9.8): a test that puts it in a throwaway install copies them all.
OUTLOOK = ("kitmail_outlook.py", "outlook_base.py", "outlook_script.py", "outlook_events.py")


def base(shared):
    pathlib.Path(shared).mkdir(parents=True, exist_ok=True)
    for f in FOUNDATION:
        shutil.copy(HERE / f, pathlib.Path(shared) / f)
    who(pathlib.Path(shared).parent)


def who(install):
    """The running test's own install (the folder above its tests) may keep who.json and bin/_who.py: a private install's desks ask
    them for the owner and the churches. A throwaway install gets a copy of both; the public tests have neither, and nothing happens."""
    src = pathlib.Path(sys.argv[0] or ".").resolve().parent.parent
    if not (src / "who.json").is_file() or not (src / "bin" / "_who.py").is_file():
        return
    install = pathlib.Path(install)
    (install / "bin").mkdir(parents=True, exist_ok=True)
    shutil.copy(src / "who.json", install / "who.json")
    shutil.copy(src / "bin" / "_who.py", install / "bin" / "_who.py")


def outlook(folder):
    pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
    for f in OUTLOOK:
        shutil.copy2(HERE.parent / "platform/mac/mail" / f, pathlib.Path(folder) / f)


def parts(src, dest):
    pathlib.Path(dest).mkdir(parents=True, exist_ok=True)
    for f in sorted(pathlib.Path(src).glob("_*.py")):
        shutil.copy(f, pathlib.Path(dest) / f.name)
    who(pathlib.Path(dest).parent)


def _roots():
    """(the package this file belongs to, the install the running test belongs to): the second has a private install's own bin."""
    here = HERE.parent
    mine = pathlib.Path(sys.argv[0] or ".").resolve().parent.parent
    return [here] + ([mine] if mine != here and (mine / "bin").is_dir() else [])


def _named(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [a.name.split(".")[0] for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            out.append(n.module.split(".")[0])
    return out


def needs(file):
    todo, seen, out = [pathlib.Path(file).resolve()], set(), []
    roots = [r.resolve() for r in _roots()]
    while todo:
        f = todo.pop(0)
        if f in seen or not f.is_file():
            continue
        seen.add(f)
        out.append(f)
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for name in _named(text):
            for d in [f.parent] + [r / "shared" for r in roots] + [r / "shared" / "bin" for r in roots] + [r / "bin" for r in roots]:
                q = (d / (name + ".py"))
                if q.is_file():
                    todo.append(q.resolve())
                    break
    return out


def _where(name):
    for r in _roots():
        for q in (r / name, r / "shared" / "bin" / name, r / "bin" / name, r / "shared" / name):
            if q.is_file():
                return q.resolve()
    raise FileNotFoundError(f"kitbase: no {name} in this package")


def command(install, *names):
    install, roots = pathlib.Path(install), [r.resolve() for r in _roots()]
    for name in names:
        for f in needs(_where(name)):
            root = next(r for r in roots if r == f or r in f.parents)
            dest = install / f.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
    who(install)


def beside(shared, *names):
    """The same into a folder that stands for shared/ on its own (its commands in SHARED/bin): what lies outside shared/ is left out."""
    shared, roots = pathlib.Path(shared), [r.resolve() for r in _roots()]
    for name in names:
        for f in needs(_where(name)):
            root = next(r for r in roots if r == f or r in f.parents)
            rel = f.relative_to(root)
            if rel.parts[0] != "shared":
                continue
            dest = shared.joinpath(*rel.parts[1:])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "copy":
        sys.argv[0] = str(pathlib.Path(sys.argv[0]).resolve())
        command(sys.argv[2], *sys.argv[3:])
    elif len(sys.argv) == 3 and sys.argv[1] == "needs":
        root = HERE.parent.resolve()
        print("\n".join(f.relative_to(root).as_posix() if root in f.parents else str(f) for f in needs(_where(sys.argv[2]))))      # with /, on Windows too: a shell reads it
    else:
        sys.exit("usage: kitbase.py copy INSTALL NAME... | kitbase.py needs NAME")

