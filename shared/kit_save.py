"""kit_save: the one way Kit writes a whole file (1.9.3). 39 files used to do it each their own way.

  text(path, words, mode=None)    write WORDS (UTF-8, line ends as given) through a temporary file beside it, then put it in place in
  data(path, raw, mode=None)      one step: a reader sees the old file or the new one, never half of one. The temporary name is this
                                  program's own, so two runs saving one file can't take each other's. MODE says who may read it
                                  (0o600: only you); without one, a file that's there keeps its own. Returns the path
  mode_of(path, new=0o600)        who may read it now, or NEW when it isn't there yet
  as_json(path, obj, mode=None, **how)    the same for JSON (indent 1 unless you say otherwise), with a line end

A link is followed, so the file it names is the one replaced. If anything fails, the file is as it was and nothing is left behind.
kit-undo keeps the copy from before, as it does for every change. A desk's ledger is saved by kit_ledger, which also checks that
nothing changed it since it was read. Standard library only; the same on macOS and Windows.
"""
import json
import os
import pathlib
import time

import kit_door


def data(path, raw, mode=None):
    kit_door.check(path)                                     # read-only here: nothing is written (1.9.12)
    path = pathlib.Path(path)
    real = pathlib.Path(os.path.realpath(path)) if path.is_symlink() else path
    real.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        try:
            mode = real.stat().st_mode & 0o777
        except OSError:
            pass
    how = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    for n in range(20):                                       # a name nobody has: one that's there is another program's (1.9.4)
        tmp = real.with_name(f".{real.name}.{os.getpid()}.{time.monotonic_ns() % 1_000_000_007}{f'-{n}' if n else ''}.tmp")
        try:
            fd = os.open(str(tmp), how, 0o666 if mode is None else 0o600)
            break
        except FileExistsError:
            if n == 19:
                raise
    try:
        with open(fd, "wb") as f:
            f.write(raw)
        if mode is not None and os.name != "nt":
            os.chmod(tmp, mode)
        for again in (0.05, 0.2, 0.5, None):              # on Windows a reader can hold the old file for a moment
            try:
                os.replace(str(tmp), str(real))
                break
            except PermissionError:
                if os.name != "nt" or again is None:
                    raise
                time.sleep(again)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return path


def mode_of(path, new=0o600):
    """Who may read PATH now, or NEW for a file that isn't there yet."""
    try:
        return os.stat(path).st_mode & 0o777
    except OSError:
        return new


def text(path, words, mode=None):
    return data(path, words.encode("utf-8"), mode)


def as_json(path, obj, mode=None, **how):
    how.setdefault("indent", 1)
    return text(path, json.dumps(obj, **how) + "\n", mode)
