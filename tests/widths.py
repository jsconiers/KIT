"""Kit's reading forms on a screen 40, 80, and 120 across (1.10.2). What readable means is written down in shared/kit_width.py (unreadable).

  on_screen(cmd, across, env, cwd)    what a program prints on a terminal of its own that wide (not on Windows, which has no such thing to borrow)
  python3 tests/widths.py [--jobs 2] [WORDS ...]
                                      every reading form there is (or the commands named), in a throwaway Kit with made-up records: how many aren't
                                      readable at each width, and which. Some minutes for all of them; the tests try a few
"""
import os
import pathlib
import subprocess
import sys

INSTALL = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(INSTALL / "shared")]
WIDTHS = (40, 80, 120)


def on_screen(cmd, across, env, cwd):
    import fcntl
    import pty
    import struct
    import termios
    me, it = pty.openpty()
    fcntl.ioctl(it, termios.TIOCSWINSZ, struct.pack("HHHH", 50, across, 0, 0))
    p = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=it, stderr=subprocess.DEVNULL, cwd=str(cwd), env=env, close_fds=True)
    os.close(it)
    got = b""
    while True:
        try:
            part = os.read(me, 65536)
        except OSError:                       # Linux says so this way when the program has closed its end
            break
        if not part:
            break
        got += part
    os.close(me)
    p.wait(timeout=120)
    return got.decode("utf-8", "replace").replace("\r\n", "\n")


def main(argv):
    import kit_listen
    import kit_readers
    import kit_width
    jobs = int(argv.pop(argv.index("--jobs") + 1)) if "--jobs" in argv else 2
    want = [a for a in argv if a != "--jobs"]
    with kit_listen.Kit(INSTALL) as k:
        failed = kit_readers.fill(k, INSTALL)
        if failed:
            print("made-up records that weren't saved:", failed)
        forms = [f for f in kit_readers.forms(INSTALL) if not want or f[0] in want]

        def one(f):
            tool = k.command(f[0])
            if tool is None:
                return f, None
            cmd = [sys.executable, str(tool)] + f[1:]
            if not pathlib.Path(tool).read_bytes().startswith(b"#!/usr/bin/env python3"):
                return f, None
            whole = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=k.env(None), cwd=str(k.home), encoding="utf-8", errors="replace", timeout=120).stdout
            return f, {n: kit_width.unreadable(on_screen(cmd, n, k.env(None), k.home), n) for n in WIDTHS} if kit_width.tables(whole) else {}
        rows = kit_listen.many([lambda f=f: one(f) for f in forms], jobs)
    print(f"{len(forms)} reading forms; {sum(1 for _f, r in rows if r)} print a table; {sum(1 for _f, r in rows if r is None)} can't be run this way")
    for n in WIDTHS:
        bad = {}
        for f, r in rows:
            if r and r[n]:
                bad.setdefault(f[0], " ".join(f[1:]) + ": " + r[n][0])
        print(f"\n{n} across: {len(bad)} commands aren't readable")
        for name, why in sorted(bad.items()):
            print(f"  {name} {why[:130]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
