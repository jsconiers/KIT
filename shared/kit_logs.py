"""kit_logs: Kit's logs with a limit, repeats said once, and errors that used to vanish (1.9.3).

  trim(logs, limit, keep=2)   each .log, .err, and .out file past LIMIT bytes: its words go into NAME.1.gz (NAME.1.gz becomes
                              NAME.2.gz; KEEP of them) and the file starts again, empty, in place, so a program that has it open
                              goes on writing to it. [(name, bytes it had)]. Data files (.jsonl, .json) are never touched
  growth(kit, logs)           [(name, bytes now, bytes a day)] for each log growing fast, from the sizes kept each day
  Folder(say, every)          repeats folded: say(line) passes the first of its kind on, then only a count, at the 10th, the 100th,
                              and so on, and what's left over at the end. Two lines are of one kind when only numbers, IDs, and
                              addresses differ
  note(error, where="")       an error a command caught and went on from: one line in logs/quiet.jsonl, with where in the code it
                              happened and its kind, never its words (they can hold a name or a path). Never raises
  stuck(kit)                  [(name, days)] documents waiting over a day in the library's outbox, the oldest first
  noted(kit, days)            what note() kept: [{"where", "kind", "n", "last"}], most often first

Standard library only; Python 3.8.
"""
import datetime as dt
import gzip
import json
import os
import pathlib
import re
import shutil
import sys

ENDS = (".log", ".err", ".out")
FAST = 10_000_000                # bytes a day that's worth a line
QUIET_MAX = 2_000_000
_seen = set()


def _kit():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def limit_of(value="20"):
    """LOG_LIMIT_MB as bytes; 0 is no limit."""
    s = str(value or "20").strip().lower()
    return 0 if s in ("off", "no", "0") else (int(s) if s.isdigit() else 20) * 1_000_000


def files(logs):
    logs = pathlib.Path(logs)
    return sorted(p for p in logs.glob("*") if p.suffix in ENDS and p.is_file() and not p.is_symlink()) if logs.is_dir() else []


def trim(logs, limit, keep=2):
    done = []
    for p in files(logs) if limit else []:
        try:
            size, mode = p.stat().st_size, p.stat().st_mode & 0o777
            if size <= limit:
                continue
            tmp = p.with_name(f".{p.name}.{os.getpid()}.gz.tmp")
            with open(p, "rb") as src, gzip.GzipFile(filename="", mode="wb", fileobj=open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb"), compresslevel=6) as out:
                raw = out.fileobj
                shutil.copyfileobj(src, out, 1 << 20)
                read = src.tell()
            raw.close()
            for n in range(keep - 1, 0, -1):
                old = p.with_name(f"{p.name}.{n}.gz")
                if old.exists():
                    os.replace(old, p.with_name(f"{p.name}.{n + 1}.gz"))
            os.chmod(tmp, mode)
            os.replace(tmp, p.with_name(f"{p.name}.1.gz"))
            with open(p, "r+b") as f:                     # in place: the program that has it open appends to the same file
                f.seek(read)
                rest = f.read()                           # what came in while it was being copied
                f.seek(0)
                f.write(rest)
                f.truncate()
            done.append((p.name, size))
        except OSError as e:
            note(e)
    return done


def growth(kit, logs=None, today=None, save=True):
    kit = pathlib.Path(kit)
    state, today = kit / ".install/state/log-sizes.json", today or dt.date.today()
    try:
        was = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        was = {}
    now, fast = {}, []
    for p in files(logs or kit / ".install/logs"):
        size = p.stat().st_size
        rows = [r for r in was.get(p.name, []) if r[0] < today.isoformat() and r[1] <= size][-7:]       # a smaller one was trimmed
        if rows:
            days = max(1, (today - dt.date.fromisoformat(rows[0][0])).days)
            rate = (size - rows[0][1]) / days
            if rate >= FAST:
                fast.append((p.name, size, int(rate)))
        now[p.name] = rows + [[today.isoformat(), size]]
    if save:
        try:
            state.parent.mkdir(parents=True, exist_ok=True)
            tmp = state.with_name(f".{state.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(now), encoding="utf-8")
            os.replace(tmp, state)
        except OSError as e:
            note(e)
    return sorted(fast, key=lambda r: -r[2])


KIND = re.compile(r"https?://\S+|\b[0-9a-f]{8,}(?:-[0-9a-f]{4,})*\b|\d+(?:[.,:]\d+)*", re.I)


class Folder:
    def __init__(self, say, most=2000):
        self.say, self.most, self.n, self.first = say, most, {}, {}

    def __call__(self, line):
        if not line.strip():
            self.say(line)
            return
        k = KIND.sub("#", line.rstrip("\n"))
        n = self.n[k] = self.n.pop(k, 0) + 1
        if len(self.n) > self.most:                       # forget the one seen longest ago
            self._left(next(iter(self.n)))
        if n == 1:
            self.first[k] = line.rstrip("\n")
            self.say(line)
        elif n >= 10 and str(n).strip("0") == "1":
            self.say(f"(the same line, {n:,} times so far: {self.first[k][:120]})\n")

    def _left(self, k):
        n, first = self.n.pop(k), self.first.pop(k, "")
        if n > 1 and not (n >= 10 and str(n).strip("0") == "1"):
            self.say(f"(the same line, {n:,} times in all: {first[:120]})\n")

    def end(self):
        for k in list(self.n):
            self._left(k)


def note(error=None, where=""):
    try:
        error = error if error is not None else sys.exc_info()[1]
        kind, tb = type(error).__name__, getattr(error, "__traceback__", None)
        if not where:
            caught = sys._getframe(1)
            where = f"{os.path.basename(caught.f_code.co_filename)}:{caught.f_code.co_name}"
            while tb is not None and tb.tb_next is not None:
                tb = tb.tb_next
            if tb is not None and tb.tb_frame is not caught:
                where += f" (from {os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno})"
        if (where, kind) in _seen:                        # once a run is enough
            return
        _seen.add((where, kind))
        logs = _kit() / ".install/logs"
        if not logs.is_dir():
            return
        p = logs / "quiet.jsonl"
        with open(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"), "by": os.path.basename(sys.argv[0] or "")[:60], "where": where, "kind": kind}) + "\n")
        if p.stat().st_size > QUIET_MAX:
            tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
            tmp.write_text("\n".join(p.read_text(encoding="utf-8", errors="replace").splitlines()[-5000:]) + "\n", encoding="utf-8")
            os.replace(tmp, p)
    except Exception:  # noqa: BLE001 - quiet: this is where the others are told; it can't tell on itself
        pass


def stuck(kit, days=1):
    out, now = [], dt.datetime.now().timestamp()
    for m in pathlib.Path(kit).glob(".install/library/outbox/*/manifest.json"):
        try:
            d = json.loads(m.read_text(encoding="utf-8-sig"))
            old = (now - float(d.get("created") or m.stat().st_mtime)) / 86400
            if old >= days:
                out += [(str(f.get("as") or f.get("file")), int(old)) for f in d.get("files", [])]
        except (OSError, ValueError, TypeError, AttributeError):
            out.append((m.parent.name, days))
    return sorted(out, key=lambda x: -x[1])


def noted(kit, days=7):
    by, first = {}, (dt.datetime.now() - dt.timedelta(days=days)).isoformat()
    try:
        text = (pathlib.Path(kit) / ".install/logs/quiet.jsonl").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    for ln in text.splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if isinstance(r, dict) and str(r.get("at", "")) >= first:
            x = by.setdefault((r.get("where", ""), r.get("kind", "")), {"where": r.get("where", ""), "kind": r.get("kind", ""), "by": set(), "n": 0, "last": ""})
            x["n"] += 1
            x["last"] = max(x["last"], r["at"])
            x["by"].add(r.get("by", ""))
    return sorted((dict(x, by=sorted(x["by"])) for x in by.values()), key=lambda x: (-x["n"], x["where"]))
