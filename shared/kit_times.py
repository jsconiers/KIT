"""kit_times: how long things really took (1.8.47), for `todo done N --took 45m`, `kit-errands done E1 --took 20m --waited
10m`, and a day that fits. Kept in times.json in Kit's folder, readable only by you.

  record(what, took, est=None, waited=None, place="")
  typical(what)     {"minutes", "n", "short", "of"}: the middle time of five or more things like it, and how many of the
                    OF that had a first guess ran past it; None with fewer than five
  waits(place)      (the middle wait there, how many) with three or more, else None
  minutes_of("1h 30m")   90, or None

Two things are alike when they share most of the words that say what they are (kit_queue's rule for duplicates, looser).
"""
import datetime as dt
import json
import os
import pathlib
import re
import statistics

import kit_queue as kq

NEED, NEED_WAITS, KEEP, ALIKE = 5, 3, 1000, 0.5


def path():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit"))) / "times.json"


def minutes_of(text):
    m = re.fullmatch(r"(?i)\s*(?:(\d+(?:\.\d+)?)\s*h(?:rs?|ours?)?)?\s*(?:(\d+)\s*m?(?:ins?|inutes?)?)?\s*", text or "")
    if not m or not (m.group(1) or m.group(2)):
        return None
    n = round(float(m.group(1) or 0) * 60) + int(m.group(2) or 0)
    return n if 1 <= n <= 6000 else None


def load():
    try:
        rows = json.loads(path().read_text(encoding="utf-8"))
        return [r for r in rows if isinstance(r, dict) and r.get("what") and r.get("took")]
    except (OSError, ValueError, TypeError):
        return []


def record(what, took, est=None, waited=None, place=""):
    p = path()
    if p.exists() and not load() and p.stat().st_size > 5:
        raise OSError(f"{p} can't be read, so nothing is added to it")
    row = {"what": " ".join(what.split())[:160], "took": int(took), "day": (os.environ.get("KIT_TODAY") or dt.date.today().isoformat())}
    row.update({k: v for k, v in (("est", est), ("waited", waited), ("place", place)) if v})
    rows = (load() + [row])[-KEEP:]
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=0, ensure_ascii=False)
    os.replace(str(tmp), str(p))


def like(what, rows):
    mine = kq.dup_tokens(what)
    if not mine:
        return []
    out = []
    for r in rows:
        t = kq.dup_tokens(r["what"])
        if t and len(mine & t) / len(mine | t) >= ALIKE:
            out.append(r)
    return out


def typical(what, rows=None):
    got = like(what, load() if rows is None else rows)
    if len(got) < NEED:
        return None
    guessed = [r for r in got if r.get("est")]
    return {"minutes": int(statistics.median(r["took"] for r in got)), "n": len(got),
            "short": sum(1 for r in guessed if r["took"] > r["est"]), "of": len(guessed)}


def waits(place, rows=None):
    got = [r["waited"] for r in (load() if rows is None else rows) if r.get("waited") and r.get("place", "").lower() == place.lower()]
    return (int(statistics.median(got)), len(got)) if len(got) >= NEED_WAITS else None
