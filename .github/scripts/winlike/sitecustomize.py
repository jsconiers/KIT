"""A stand-in for how Windows writes text, for trying a test on a Mac or on Linux before GitHub's Windows job does (ways.py uses it).
With KIT_WINLIKE=1 and this folder on PYTHONPATH, a file opened as text with no newline given gets \\r\\n for each \\n written, as it
does there. A file whose text begins "#!" is left alone: a script a test writes for this computer's own shell, in a part of the test
that Windows never runs. It changes nothing about paths, permissions, or which programs exist. Standard library only."""
import builtins
import io
import os
import sys

if os.environ.get("KIT_WINLIKE") == "1":
    _real = io.open

    class _Text(io.TextIOWrapper):
        _first, _script = True, False

        def write(self, s):
            if self._first and s:
                self._first, self._script = False, s.startswith("#!")
            super().write(s if self._script else s.replace("\n", "\r\n"))
            return len(s)

    def _open(file, mode="r", buffering=-1, encoding=None, errors=None, newline=None, closefd=True, opener=None):
        if "b" in mode or newline is not None or not any(c in mode for c in "wax+"):
            return _real(file, mode, buffering, encoding, errors, newline, closefd, opener)
        raw = _real(file, mode.replace("t", "") + "b", -1 if buffering in (0, 1) else buffering, closefd=closefd, opener=opener)
        try:
            t = _Text(raw, encoding=encoding, errors=errors, newline=None, line_buffering=(buffering == 1))
        except Exception:
            raw.close()
            raise
        t.mode = mode
        return t

    builtins.open = io.open = _open
    os.linesep = "\r\n"
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(newline="\r\n")
        except Exception:  # noqa: BLE001 - a stream that can't be changed is left as it is
            pass
