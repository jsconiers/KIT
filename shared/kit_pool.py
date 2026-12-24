"""kit_pool: several of Kit's own steps at once, safely (1.9.2). The brief's hooks and sections ran one after another; most
wait on a file or a connector, so they now share a few lanes.

  jobs(kit, value=None)     how many at once: the PARALLEL setting. "auto" (the default) is half the computer's cores, from 2 to
                            4, and 2 on battery; a number is that many (1 to 16); "off" or 1 is one after another, as before
  run(tasks, jobs, limit)   [Done], in the order of TASKS however they finished. A Task is (name, fn, group):
                              fn(left)   does the work and returns a value; LEFT is the seconds it may still take, or None
                              group      tasks in one group take turns, in order (two steps that write the same list)
                            LIMIT seconds for all of it: a task that hasn't started by then is skipped and named, never lost
                            quietly. An exception in one is kept in its Done and stops nothing else.

Done has name, value, error, skipped, start and took (seconds from the beginning of the run). Threads: each task is a program of
its own, so Python's one-at-a-time rule doesn't hold them up. Standard library only; the same on macOS and Windows.
"""
import os
import threading
import time


class Task:
    def __init__(self, name, fn, group=""):
        self.name, self.fn, self.group = name, fn, group


class Done:
    def __init__(self, name):
        self.name, self.value, self.error, self.skipped, self.start, self.took = name, None, None, False, 0.0, 0.0


def on_battery():
    try:
        import kit_power
        return bool(kit_power.on_battery())
    except Exception:  # noqa: BLE001 - not knowing is the same as being plugged in
        return False


def jobs(kit=None, value=None):
    said = os.environ.get("PARALLEL") or ""
    if not said:
        if value is None:
            import kit_producers
            value = kit_producers.reader(kit or os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
        said = value("PARALLEL", "auto")
    said = str(said).strip().lower()
    if said in ("off", "no", "false", "0", "1"):
        return 1
    if said.isdigit():
        return min(16, int(said))
    return 2 if on_battery() else max(2, min(4, (os.cpu_count() or 2) // 2))


def run(tasks, jobs=2, limit=None):
    t0, tasks = time.monotonic(), list(tasks)
    done, busy, left = [Done(t.name) for t in tasks], set(), list(range(len(tasks)))
    turn = threading.Condition()

    def pick():
        """The first task whose group is free, else None; an earlier one in a group always goes first."""
        seen = set()
        for i in left:
            g = tasks[i].group
            if not g or g not in busy and g not in seen:
                return i
            seen.add(g)
        return None

    def work():
        while True:
            with turn:
                i = pick()
                while i is None and left:
                    turn.wait()
                    i = pick()
                if i is None:
                    return
                left.remove(i)
                if tasks[i].group:
                    busy.add(tasks[i].group)
            d, began = done[i], time.monotonic()
            d.start = began - t0
            rest = None if limit is None else limit - d.start
            try:
                if rest is not None and rest <= 0:
                    d.skipped = True
                else:
                    d.value = tasks[i].fn(rest)
            except Exception as e:  # noqa: BLE001 - one step's trouble is its own
                d.error = e
            finally:
                d.took = time.monotonic() - began
                with turn:
                    busy.discard(tasks[i].group)
                    turn.notify_all()

    n = max(1, min(int(jobs), len(tasks) or 1))
    if n == 1:
        work()
        return done
    lanes = [threading.Thread(target=work, daemon=True) for _ in range(n)]
    for x in lanes:
        x.start()
    for x in lanes:
        x.join()
    return done
