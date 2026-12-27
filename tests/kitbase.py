"""What several tests need of a throwaway Kit (1.9.3).

  base(shared)     the small modules the rest of Kit's code stands on, copied into SHARED (a throwaway .install/shared): a test that
                   copies one module by name calls this too
  FOUNDATION       their names
  outlook(folder)  the Outlook reader with its parts, copied into FOLDER (a throwaway .install/platform/mac/mail)
  parts(src, dest) the parts that sit beside the commands of a folder (every _name.py in SRC), copied into DEST: a test that copies
                   one command by name calls this too, since a command's working parts may be in a file of their own (1.9.8)
  who(install)     the one file that names an install's owner and churches, and its reader, copied into a throwaway INSTALL when
                   the install this test runs from has them (1.9.8). base() and parts() do it, so few tests need to ask
"""
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent / "shared"
FOUNDATION = ("kit_save.py", "kit_logs.py", "kit_day.py", "kit_mdtable.py", "kit_closed.py", "kit_calread.py", "kit_recur.py", "kit_runconfig.py", "kit_shown.py",
              "kit_call.py", "kit_lock.py", "kit_args.py", "kit_discreet.py", "kit_read.py", "kit_libtext.py", "kit_libsearch.py", "kit_ics.py", "kit_same.py", "kit_amounts.py")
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
