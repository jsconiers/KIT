"""kit_stuck: what a command was doing when it passed its usual time (1.9.7). kit_opts.ready() starts the watch as a command starts.

  watch(name)        when NAME has run longer than usual, what it's waiting on is saved in .install/logs/stuck/, and a person at the
                     screen is told so, once. The command isn't stopped
  usual(name)        the seconds a command usually finishes in: KIT_STUCK_AFTER when it's set (0 or off: no watch), else LONG's, else 300

What's saved is the waiting kind (a program it started, an answer over the network, another Kit command's lock, its own work) and the
places in Kit's own code it had reached: file names, line numbers, and function names. Never a value, an argument, or a line of
anything it was reading, so no private word can be in it. A command that's waiting for you to type isn't stuck, and nothing is saved.
The newest twenty are kept. Standard library only.
"""
import datetime as dt
import os
import pathlib
import sys
import threading
import traceback

LONG = {"kit-selftest": 3600, "kit-backup": 1800, "kit-library": 1800, "kit-docsite": 900, "kit-release": 3600, "kit-rehearse": 900, "kit-run": 3600, "kit-evals": 3600,
        "kit-second-opinion": 900, "kit-lane": 900, "kit-update": 900, "kit-commands": 900, "kit-audio-brief": 900, "kit-homelab": 900, "kit-upgrades": 900,
        "kit-preread": 900, "kit-sync-doctor": 900, "kit-replay": 900}
NEVER = {"kit-chat", "kit-textback", "kit-hook", "kit-mcp-watch"}       # these wait by design: a conversation, a watch that never ends
KINDS = (("you to type", ("getpass.py", ":input", ":readline")), ("a program it started", ("subprocess.py", ":communicate", ":_try_wait")),
         ("an answer over the network", ("socket.py", "ssl.py", "client.py", "request.py")), ("another Kit command to finish (a lock)", ("kit_lock.py", "kit_queue.py:locked")))


def usual(name):
    said = os.environ.get("KIT_STUCK_AFTER", "").strip().lower()
    if said:
        try:
            return 0 if said in ("off", "no") else max(0.0, float(said))
        except ValueError:
            return 0
    return 0 if name in NEVER else LONG.get(name, 300)


def waiting(frames, line=""):
    """(what it's waiting on, [file:line function]) from the main thread's stack, innermost last. LINE is the source of the innermost
    line, read to tell a pause or a wait for typing (which leave no place of their own); it's never kept."""
    words = [f"{os.path.basename(f.filename)}:{f.name}" for f in frames[-18:]]
    low = (line or "").lower()
    if any(m in low for m in ("input(", "stdin.read", "getpass(", "readline(")):
        kind = "you to type"
    elif "sleep(" in low:
        kind = "its own pause"
    else:
        kind = next((k for k, marks in KINDS if any(m in w for w in words for m in marks)), "its own work (nothing outside)")
    return kind, [f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in frames]


def _fire(name, limit, main, kit):
    try:
        frame = sys._current_frames().get(main)
        if frame is None:
            return
        import linecache
        stack = traceback.StackSummary.extract(traceback.walk_stack(frame), lookup_lines=False)      # places only: no line of source is read into it
        stack.reverse()
        kind, where = waiting(stack, linecache.getline(frame.f_code.co_filename, frame.f_lineno))
        if kind == "you to type":
            return
        d = pathlib.Path(kit) / ".install/logs/stuck"
        d.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(d, 0o700)
        p = d / f"{name}-{dt.datetime.now():%Y%m%d-%H%M%S}.txt"
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"{name} had run {limit:g} seconds, longer than its usual, at {dt.datetime.now():%Y-%m-%d %H:%M:%S}.\nWaiting on: {kind}\n\nWhere it was (Kit's own code and Python's; no values):\n"
                    + "\n".join("  " + w for w in where) + "\n")
        for old in sorted(d.glob("*.txt"), key=lambda f: f.stem[-15:])[:-20]:      # by when, not by name (1.10.2): a command early in the alphabet lost its newest
            old.unlink()
        if sys.stderr.isatty() or os.environ.get("CLAUDECODE") or os.environ.get("KIT_STUCK_SAY"):
            print(f"{name} has run {limit:g} seconds, longer than its usual: it's waiting on {kind}. What it was doing is saved in "
                  f".install/logs/stuck/{p.name} (places in the code only, none of your words). It hasn't been stopped.", file=sys.stderr)
    except Exception:  # noqa: BLE001 - quiet: a watch that can't write its note must never be what breaks the command
        pass


def watch(name, kit=None):
    limit = usual(name)
    if not limit:
        return None
    t = threading.Timer(limit, _fire, (name, limit, threading.main_thread().ident, kit or os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit"))))
    t.daemon = True
    t.start()
    return t
