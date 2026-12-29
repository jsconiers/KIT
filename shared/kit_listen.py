"""kit_listen: a throwaway Kit, with every program that runs in it listened to (1.9.12). Two checks stand on it: kit-privacy follow
(where one made-up name goes; kit_follow) and kit-privacy readers (which commands read a closed folder; kit_readers).

  Kit(install)          a home folder, a Kit and a library of its own under the system's scratch folder, with this install's commands in
                        it. .home, .kit, .lib, .root; close() takes it away, and so does leaving a `with`
  .run(words, inp="", on=None, keyboard=False)   one command, by its words (["kit-lent", "out", ...]), as if typed on the day ON: (exit code, what it
                        printed, what it said went wrong, [a hearing for each program that ran]). KEYBOARD: with a screen and keys
                        of its own (not on Windows), for a command that takes a yes only there
  many(jobs, n)         several calls at once

A hearing is kit_readtrace's trace with "name" (the command) and "refused" (what the program wasn't let do). A program in a throwaway
Kit is held as well as heard: it starts nothing but Kit's own Python commands and git, reaches no network, writes nothing outside the
throwaway folder, and opens none of your own Kit's records. So a command that would open your mail, a calendar or an app finds it
isn't there. A shell script can't be heard, so none is started. Standard library only.
"""
import concurrent.futures
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
LEFT_OUT = ("logs", "undo", "state", "cache", "tmp", "backups", "releases", "snapshots", "tests", "library", "halfway", "textback", "inbox", "letters-inbox", "quotecheck", "content", "sites", "slides", ".git",
            "__pycache__")                                # what an install keeps beside its code: records, copies, or not needed here
SITE = '''import os, sys
if os.environ.get("KIT_LISTEN_TO"):
    sys.path.insert(0, os.environ["KIT_LISTEN_CODE"])
    try:
        import kit_listen
        kit_listen.hear()
    finally:
        sys.path.remove(os.environ["KIT_LISTEN_CODE"])
'''
PYTHONS = ("python", "python3", "py")


def _python(name):
    name = os.path.basename(name).lower()
    name = name[:-4] if name.endswith(".exe") else name
    return name in PYTHONS or name.startswith("python3.") or name == os.path.basename(sys.executable).lower()


def _heard(cmd):
    """Whether CMD is a program that can be listened to: Python with its site folder, one of Kit's own Python commands, or git."""
    words = [os.fsdecode(w) if isinstance(w, (bytes, os.PathLike)) else str(w) for w in (cmd if isinstance(cmd, (list, tuple)) else [cmd])]
    if not words:
        return False
    if os.path.basename(words[0]) == "env" and len(words) > 1:
        words = words[1:]
    if _python(words[0]):
        for w in words[1:]:
            if not w.startswith("-") or w in ("-c", "-m"):
                break
            if not w.startswith("--") and any(c in w for c in "IES"):
                return False                              # it would start without the listener
        return True
    if os.path.basename(words[0]) in ("git", "git.exe"):
        return True
    try:
        with open(words[0], "rb") as f:
            return b"python" in f.readline(200) and f.name.startswith(os.environ.get("KIT_LISTEN_ROOT", "\0"))
    except OSError:
        return False


def hear():
    """In a program of a throwaway Kit, as it starts: listen, hold it to the throwaway folder, and leave the hearing at its end."""
    import atexit

    import kit_readtrace
    root, mine = os.path.realpath(os.environ["KIT_LISTEN_ROOT"]), os.environ.get("KIT_LISTEN_NOT", "")
    refused, said, code = [], [False], [0]

    def no(what, err):
        if len(refused) < 200:
            refused.append(what)
        raise err

    def within(p, top):
        return p == top or p.startswith(top.rstrip(os.sep) + os.sep)

    def hold(event, args):
        if said[0]:
            return
        if event == "subprocess.Popen":
            cmd = args[1] if len(args) > 1 and args[1] else [args[0]]
            if not _heard(cmd):
                first = os.path.basename(str(cmd[0] if isinstance(cmd, (list, tuple)) else cmd).split(" ")[0])
                no(f"start {first}", FileNotFoundError(2, "there's no such program in a throwaway Kit", first))
        elif event in ("os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile"):
            by = sys._getframe(1).f_code
            if os.path.basename(by.co_filename) != "subprocess.py":
                no(f"start {os.path.basename(str(args[0]))}", FileNotFoundError(2, "there's no such program in a throwaway Kit"))
        elif event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"):
            no("reach the network", ConnectionRefusedError(61, "a throwaway Kit reaches no network"))
        elif event == "sqlite3.connect":
            p = str(args[0])
            p = p[5:].split("?")[0] if p.startswith("file:") else p
            if p and p != ":memory:" and not within(os.path.realpath(p), root):
                no(f"open {p}", PermissionError(13, "a throwaway Kit keeps to its own folder", p))
        elif event == "open" or event in ("os.rename", "os.remove", "os.rmdir", "os.mkdir", "os.truncate", "os.link", "os.symlink", "os.chmod", "os.utime", "os.listdir", "os.scandir"):
            looks = event in ("os.listdir", "os.scandir")
            if event == "open":
                mode, flags = (list(args) + [None, None, None])[1:3]
                looks = not (any(c in mode for c in "wax+") if isinstance(mode, str) else bool((flags or 0) & kit_readtrace.WRITE_FLAGS))
            ways = args[1:2] if event in ("os.link", "os.symlink") else args[:2] if event == "os.rename" else args[:1]
            for p in ways:
                if p is None or isinstance(p, int):
                    continue
                real = os.path.realpath(os.fsdecode(p))
                if looks:
                    if mine and within(real, mine) and not within(real, os.path.join(mine, ".install")) and not within(real, root):
                        no("read your own Kit", PermissionError(13, "a throwaway Kit doesn't read your own", real))
                elif not within(real, root) and not real.startswith("/dev/"):
                    no(f"write {real}", PermissionError(13, "a throwaway Kit keeps to its own folder", real))

    def leave():
        got = kit_readtrace.result(code[0])
        said[0] = True
        name = os.path.basename(sys.argv[0] or "") if sys.argv and sys.argv[0] not in ("-c", "-m", "") else "python"
        got.update(name=name, words=[str(w) for w in sys.argv[1:]], refused=sorted(set(refused)))
        try:
            fd, at = tempfile.mkstemp(suffix=".json", dir=os.environ["KIT_LISTEN_TO"])
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(got, f)
        except OSError:
            pass                                          # the throwaway folder went first: there's nobody left to tell

    atexit.register(leave)                                # the first one registered is the last to run: the undo's own work is heard too
    kit_readtrace.start()
    sys.addaudithook(hold)


def _copy(src, dest):
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", "*.app", "config", "models.env", "node_modules")
    shutil.copytree(src, dest, ignore=skip, symlinks=True)


def nested():
    """Stop a throwaway Kit's command from making throwaway Kits of its own."""
    if os.environ.get("KIT_LISTEN_TO"):
        raise SystemExit("this is a throwaway Kit already, so nothing was run in another")


class Kit:
    """INSTALL is the .install folder whose commands are tried (this one's, unless you say)."""

    def __init__(self, install=None, day="2026-12-01", owner="Pat"):
        self.install = pathlib.Path(install or HERE.parent).resolve()
        self.day = day
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="kit-throwaway-")).resolve()
        try:
            self._make(owner)
        except BaseException:
            self.close()
            raise

    def _make(self, owner):
        self.home, self.lib = self.root / "home", self.root / "home" / "library"
        self.kit = self.home / "Claude" / "Agents" / "kit"
        self.hearings, self.bin, self.tmp = self.root / "heard", self.root / "bin", self.root / "tmp"
        for d in (self.kit / "briefs", self.kit / "memory" / "context", self.lib / "artifacts", self.hearings, self.bin, self.tmp, self.root / "site"):
            d.mkdir(parents=True)
        at = self.kit / ".install"
        at.mkdir()
        for e in sorted(self.install.iterdir()):          # the code, and the small tables beside it: never the install's own records
            if e.name in LEFT_OUT or e.name.startswith(".") or e.name in ("privacy.json", "manifest.json"):
                continue
            if e.is_dir():
                _copy(e, at / e.name)
            elif e.suffix in (".json", "") and e.stat().st_size < 1_000_000:
                shutil.copy2(e, at / e.name)
        for d in ("logs", "state", "shared/morning"):
            (at / d).mkdir(parents=True, exist_ok=True)
        (at / "shared/morning/config").write_text(f'OWNER_NAME="{owner}"\nBACKUP_DIR="{self.home.as_posix()}/kit-backups"\n', encoding="utf-8")
        (self.kit / "QUEUE.md").write_text(f"# Queue\n\n## {owner}\n\n## Kit\n\n## Waiting on others\n\n", encoding="utf-8")
        (self.kit / "STATUS.md").write_text("# Status\n", encoding="utf-8")
        (self.kit / "memory/context/library.md").write_text(f"- **Library root:** `{self.lib}`\n", encoding="utf-8")
        if (self.install / "who.json").is_file():
            shutil.copy2(self.install / "who.json", self.kit / "memory/context/who.json")
        (self.root / "site" / "sitecustomize.py").write_text(SITE, encoding="utf-8")
        if os.name != "nt":
            for n in ("python3", "python"):
                (self.bin / n).write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
                (self.bin / n).chmod(0o755)

    def env(self, day=None, **more):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("KIT_", "UNDO", "CLAUDE", "XPC_", "TERM_SESSION", "PYTHON", "ANTHROPIC", "GIT_", "COVERAGE"))}
        own = pathlib.Path(os.path.realpath(os.path.expanduser(os.environ.get("KIT_LISTEN_OWN") or "~/Claude/Agents/kit")))
        e.update(HOME=str(self.home), USERPROFILE=str(self.home), KIT_DIR=str(self.kit), KIT_TODAY=day or self.day, KIT_NOW=f"{day or self.day}T09:00:00", KIT_MODEL_OFF="1", KIT_OSV_URL="http://127.0.0.1:9", PYTHONUTF8="1",
                 PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(self.root / "site"), TMPDIR=str(self.tmp), TEMP=str(self.tmp), TMP=str(self.tmp), PATH=str(self.bin) + os.pathsep + os.environ.get("PATH", ""),
                 GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", KIT_LISTEN_TO=str(self.hearings), KIT_LISTEN_CODE=str(HERE), KIT_LISTEN_ROOT=str(self.root), KIT_LISTEN_NOT=str(own))
        e.update(more)
        return e

    def command(self, name):
        for d in (".install/shared/bin", ".install/bin", ".install/shared"):
            if (self.kit / d / name).is_file():
                return self.kit / d / name
        return None

    def _at_keyboard(self, cmd, inp, env, timeout):
        """CMD run as if you were at the keyboard, for the few that won't take a yes any other way: (exit code, the screen)."""
        import pty
        import select
        me, it = pty.openpty()
        p = subprocess.Popen(cmd, stdin=it, stdout=it, stderr=it, cwd=str(self.home), env=env, close_fds=True)
        os.close(it)
        os.write(me, inp.encode("utf-8"))
        said, end = b"", time.monotonic() + timeout
        while time.monotonic() < end:
            if select.select([me], [], [], 0.2)[0]:
                try:
                    more = os.read(me, 65536)
                except OSError:                           # its end of the screen has closed
                    more = b""
                if not more:
                    break
                said += more
            elif p.poll() is not None:
                break
        else:
            p.kill()
        os.close(me)
        return p.wait(), said.decode("utf-8", "replace")

    def run(self, words, inp="", on=None, timeout=120, keyboard=False, cwd=None, **env):
        tool = self.command(words[0])
        if tool is None:
            return 127, "", f"{words[0]} isn't in this install", []
        to = pathlib.Path(tempfile.mkdtemp(prefix="run-", dir=str(self.hearings)))
        cmd = [sys.executable, str(tool), *[str(w) for w in words[1:]]]
        try:
            if keyboard and os.name != "nt":
                code, out = self._at_keyboard(cmd, inp, self.env(on, KIT_LISTEN_TO=str(to), **env), timeout)
                return code, out, "", self._heard(to)
            r = subprocess.run(cmd, input=inp, capture_output=True, encoding="utf-8", errors="replace", cwd=str(cwd or self.home), timeout=timeout,
                               env=self.env(on, KIT_LISTEN_TO=str(to), **env))
            code, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            code, out, err = 124, "", f"it took more than {timeout} seconds"
        return code, out, err, self._heard(to)

    def _heard(self, to):
        heard = []
        for f in sorted(to.glob("*.json")):
            try:
                heard.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        shutil.rmtree(str(to), ignore_errors=True)
        return heard

    def later(self, days):
        """The day DAYS after this Kit's own, as it's typed."""
        return (dt.date.fromisoformat(self.day) + dt.timedelta(days=days)).isoformat()

    def close(self):
        shutil.rmtree(str(self.root), ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def many(jobs, n=6):
    """Each of JOBS (functions of nothing) called, N at once; their answers in order."""
    with concurrent.futures.ThreadPoolExecutor(n) as pool:
        return [f.result() for f in [pool.submit(j) for j in jobs]]
