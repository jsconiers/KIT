"""kit_pool: several of Kit's own steps at once, safely (1.9.2). The brief's hooks and sections ran one after another; most
wait on a file or a connector, so they now share a few lanes.

  jobs(kit, value=None)     how many at once: the PARALLEL setting. "auto" (the default) is half the computer's cores, from 2 to
                            4, and 2 on battery; a number is that many (1 to 16); "off" or 1 is one after another, as before
  usual(kit)                {section: its usual seconds}, from what the brief's sections took lately (logs/sections.jsonl)
  Clock(kit)                a run's time, taken apart (1.9.3): .spent() has wall, asleep (the computer slept), working (the seconds its
                            programs really ran, over every core), and battery at the start; spent_said() puts it in words when a
                            run took far longer than its work
  run(tasks, jobs, limit)   [Done], in the order of TASKS however they finished; the ones with a longer SIZE start first (1.9.3). A Task is (name, fn, group):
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
import kit_logs


class Task:
    def __init__(self, name, fn, group="", size=0.0):
        self.name, self.fn, self.group, self.size = name, fn, group, size


class Done:
    def __init__(self, name):
        self.name, self.value, self.error, self.skipped, self.start, self.took = name, None, None, False, 0.0, 0.0


def on_battery():
    try:
        import kit_power
        return bool(kit_power.on_battery())
    except Exception:  # noqa: BLE001 - not knowing is the same as being plugged in
        kit_logs.note()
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


def usual(kit, log="sections.jsonl", key="section", keep=10):
    """The middle one of each section's last KEEP times, in seconds."""
    import json
    by = {}
    try:
        with open(os.path.join(str(kit), ".install/logs", log), encoding="utf-8", errors="replace") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                    by.setdefault(str(r[key]), []).append(float(r["run_ms"]) / 1000)
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        return {}
    return {k: sorted(v[-keep:])[len(v[-keep:]) // 2] for k, v in by.items()}


class Clock:
    def __init__(self, kit=None):
        self.t, self.up, self.cpu = time.time(), self._awake(), self._cpu()
        self.battery = on_battery()

    @staticmethod
    def _awake():
        """Seconds the computer has been awake: this clock stops while it sleeps (macOS, Linux; Windows has one of its own)."""
        if os.name == "nt":
            try:
                import ctypes
                n = ctypes.c_ulonglong()
                ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(n))
                return n.value / 1e7
            except (AttributeError, OSError):
                return time.monotonic()
        if hasattr(time, "CLOCK_UPTIME_RAW"):
            return time.clock_gettime(time.CLOCK_UPTIME_RAW)
        return time.monotonic()

    @staticmethod
    def _cpu():
        t = os.times()
        return t.user + t.system + t.children_user + t.children_system

    def wall(self):
        return time.time() - self.t

    def spent(self):
        wall = self.wall()
        return {"wall": round(wall), "asleep": max(0, round(wall - (self._awake() - self.up))), "working": round(self._cpu() - self.cpu), "battery": self.battery}

    def said(self):
        return spent_said(self.spent())


def spent_said(s, always=False):
    wall, asleep, working = s.get("wall", 0), s.get("asleep", 0), s.get("working", 0)
    awake = max(1, wall - asleep)
    out = []
    if asleep >= 60:
        out.append(f"{round(asleep / 60)} min of it asleep")
    if awake >= 600 and working < awake * .35 or always and working:
        out.append(f"{max(1, round(working / 60))} min of work in {round(awake / 60)} awake")
    if out and s.get("battery"):
        out.append("on battery")
    return ", ".join(out)


def run(tasks, jobs=2, limit=None):
    t0, tasks = time.monotonic(), list(tasks)
    done, busy, left = [Done(t.name) for t in tasks], set(), list(range(len(tasks)))
    turn = threading.Condition()

    def pick():
        """The longest task whose group is free, else None; an earlier one in a group always goes first. A group counts as long
        as all of its that are left, so what must go in turn starts early."""
        seen, best, sums = set(), None, {}
        for i in left:
            sums[tasks[i].group] = sums.get(tasks[i].group, 0) + tasks[i].size
        for i in left:
            g = tasks[i].group
            if not g or g not in busy and g not in seen:
                size = sums[g] if g else tasks[i].size
                if best is None or size > best[0]:
                    best = (size, i)
            seen.add(g)
        return best[1] if best else None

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
