"""What several tests need of a throwaway Kit (1.9.3).

  base(shared)     the small modules the rest of Kit's code stands on, copied into SHARED (a throwaway .install/shared): a test that
                   copies one module by name calls this too
  FOUNDATION       their names
"""
import pathlib
import shutil

HERE = pathlib.Path(__file__).resolve().parent.parent / "shared"
FOUNDATION = ("kit_save.py", "kit_logs.py", "kit_day.py", "kit_mdtable.py", "kit_closed.py", "kit_calread.py", "kit_recur.py", "kit_runconfig.py", "kit_shown.py",
              "kit_call.py", "kit_lock.py", "kit_args.py", "kit_discreet.py", "kit_read.py", "kit_libtext.py", "kit_libsearch.py")


def base(shared):
    pathlib.Path(shared).mkdir(parents=True, exist_ok=True)
    for f in FOUNDATION:
        shutil.copy(HERE / f, pathlib.Path(shared) / f)
