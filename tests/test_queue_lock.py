#!/usr/bin/env python3
"""QUEUE.md has one writer at a time (shared/kit_queue.py: locked(), write(), queue_edit()).

Two `todo` adds started together, each slowed between its read and its write, both survive; so do a `todo` add
and a queue_edit() from another program. Also: the lock can be taken again by the process holding it, work queued
with after_unlock() waits for the outermost release, writes go through a temporary file of their own (none is left
behind, and QUEUE.md keeps its mode), and every program that changes the queue holds the lock. Runs in a
throwaway Kit.
"""
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time

import kitbase

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
SHARED = REPO / "shared"
PASS = FAIL = 0


def ok(cond, name, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))


QUEUE0 = ("# Queue\n\n## Alex\n\n- [ ] **Existing item** (added 01-Oct-2026)\n\n"
          "## Kit\n\n## Waiting on others\n\n## Done\n")

# Runs todo (or a queue_edit) with every read of QUEUE.md slowed down, so two programs started together would
# both read the same old copy if nothing kept them apart.
SLOW = r'''
import importlib.machinery, importlib.util, pathlib, sys, time
DELAY = float(sys.argv[1])
_read = pathlib.Path.read_text
def slow(self, *a, **k):
    out = _read(self, *a, **k)
    if self.name == "QUEUE.md":
        time.sleep(DELAY)
    return out
pathlib.Path.read_text = slow
kit = pathlib.Path(sys.argv[2])
if sys.argv[3] == "todo":
    loader = importlib.machinery.SourceFileLoader("todo", str(kit / ".install/shared/bin/todo"))
    spec = importlib.util.spec_from_loader("todo", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    mod.main(sys.argv[4:])
else:
    sys.path.insert(0, str(kit / ".install/shared"))
    import kit_queue as kq
    def change(lines):
        at = lines.index("## Kit") + 1
        return lines[:at] + ["", "- [ ] **" + sys.argv[4] + "** (added 01-Oct-2026)"] + lines[at:]
    kq.queue_edit(change)
'''


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    home = tmp / "home"
    kit = home / "Claude/Agents/kit"
    (kit / ".install/shared/bin").mkdir(parents=True)
    (kit / ".install/shared/morning").mkdir(parents=True)
    shutil.copy(SHARED / "bin/todo", kit / ".install/shared/bin/todo")
    shutil.copy(SHARED / "kit_queue.py", kit / ".install/shared/kit_queue.py")
    kitbase.base(kit / ".install/shared")
    (kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
    queue = kit / "QUEUE.md"
    slow = tmp / "slow.py"
    slow.write_text(SLOW)
    env = dict(os.environ, KIT_DIR=str(kit), HOME=str(home))

    def together(*argvs, delay=0.8):
        procs = [subprocess.Popen([sys.executable, str(slow), str(delay), str(kit), *a], env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for a in argvs]
        outs = [p.communicate(timeout=120) for p in procs]
        return [p.returncode for p in procs], outs

    # ---- two todo adds at once
    queue.write_text(QUEUE0)
    t0 = time.monotonic()
    rcs, outs = together(["todo", "Call the dentist"], ["todo", "Book the hall"])
    took = time.monotonic() - t0
    q = queue.read_text()
    ok(rcs == [0, 0], "two todo adds at once: both finish", str(outs))
    ok("**Call the dentist**" in q and "**Book the hall**" in q, "two todo adds at once: both survive", q)
    ok(q.count("**Existing item**") == 1, "two todo adds at once: nothing else changed")
    ok(took > 2.4, "two todo adds at once: the second waited for the first", f"{took:.1f}s")

    # ---- a todo add and another program's queue_edit at once
    queue.write_text(QUEUE0)
    rcs, outs = together(["todo", "Renew the permit"], ["edit", "Draft the agenda"])
    q = queue.read_text()
    ok(rcs == [0, 0] and "**Renew the permit**" in q and "**Draft the agenda**" in q,
       "todo and queue_edit at once: both survive", str(outs) + q)

    # ---- no shared temporary file, none left behind, and the mode kept
    left = [p.name for p in kit.iterdir() if p.name != "QUEUE.md" and "QUEUE" in p.name]
    ok(not left, "no temporary files left beside QUEUE.md", str(left))
    os.chmod(queue, 0o640)
    subprocess.run([sys.executable, str(kit / ".install/shared/bin/todo"), "Water the plants"], env=env,
                   capture_output=True, timeout=60)
    ok(stat.S_IMODE(os.stat(queue).st_mode) == 0o640 and "**Water the plants**" in queue.read_text(),
       "a write keeps QUEUE.md's mode", oct(stat.S_IMODE(os.stat(queue).st_mode)))
    src = (SHARED / "kit_queue.py").read_text()
    body = src.split("def write(", 1)[1].split("\ndef ", 1)[0]
    ok('with_suffix(".tmp")' not in body and "mkstemp" in body, "kit_queue.write uses a temporary file of its own")

    # ---- in one process: taking it again, after_unlock, queue_edit
    os.environ["KIT_DIR"] = str(kit)
    sys.path.insert(0, str(SHARED))
    import kit_queue as kq
    ran = []
    with kq.locked(queue):
        with kq.locked(queue):
            kq.after_unlock(lambda: ran.append("refresh"))
            ok(kq.holding(queue), "the lock can be taken again by the process holding it")
        ok(not ran, "after_unlock waits while the outer lock is held")
    ok(ran == ["refresh"] and not kq.holding(queue), "after_unlock runs once the outermost lock is released")
    kq.after_unlock(lambda: ran.append("now"))
    ok(ran[-1] == "now", "after_unlock runs at once when nothing is held")
    before = queue.read_text()
    ok(kq.queue_edit(lambda lines: None, queue) is None and queue.read_text() == before,
       "queue_edit writes nothing when the change returns None")
    kq.queue_edit(lambda lines: lines + ["- [ ] **Tail item**"], queue)
    ok(queue.read_text().rstrip().endswith("**Tail item**"), "queue_edit writes what the change returns")
    locks = list((kit / ".install/tmp/locks").glob("queue-*.lock"))
    ok(len(locks) == 1, "the lock lives in the Kit folder's .install/tmp/locks", str(locks))

    # ---- every program that changes the queue holds the lock from its read to its write
    for path, needle in ((SHARED / "bin/todo", "with kq.locked(QUEUE)"),
                         (SHARED / "kit_sync_core.py", "with _queue_lock(todo)"),
                         (SHARED / "bin/kit-actions", "with kq.locked()"),
                         (SHARED / "bin/kit-closure", "with kq.locked()"),
                         (SHARED / "bin/kit-queue", "with q.locked()"),
                         (SHARED / "morning/connector_health.py", "with _locked(kq, q)")):
        ok(needle in path.read_text(), f"{path.name} holds the queue's lock")
    todo_src = (SHARED / "bin/todo").read_text()
    ok("QUEUE.read_text()" not in todo_src and 'with_suffix(".tmp")' not in todo_src,
       "todo reads and writes only through kit_queue")

    shutil.rmtree(tmp)
    print(f"\nqueue lock tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
