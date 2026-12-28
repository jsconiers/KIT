"""kit_shown: a list you choose from by number keeps the numbers you saw (1.9.7).

A command prints a numbered list, and a later one names a row by its number: finish to-do 3, leave out drive 2. In between, the list can
change: one is finished and the rest move up, an appointment is added, a text arrives hours later. The number then reached whatever
stood in that place at that moment. A command that shows a list saves it here, and the one that takes a number asks which row that
number was.

  show(name, rows, kit=None)              the list just printed, in its order: each row a line of text that tells it from the others.
                                          Returns its mark, six letters, for a command that prints one
  last(name, kit=None)                    {"at", "rows", "mark"} as last shown, or None
  pick(name, n, now, alike=None, kit=None)
                                          where in NOW (the list as it stands, rows of the same kind) the row shown as number N is: its
                                          place, counted from 0. With no list shown yet, N is a place in NOW. Gone when the list that
                                          was shown has no N, or that row isn't in NOW any more (ALIKE(shown, row) may find it under
                                          changed words, when exactly one row fits). A number past the end of what was shown is one
                                          added at the end since, in order
  number(name, n, now, again, error=None, alike=None, kit=None, says=None)
                                          pick(), said the way a command says it: the place, or ERROR (the command's own kind) with one
                                          line that says what was shown as N and that `AGAIN` shows the list as it is now. A list kept as
                                          ids (so nothing private is copied here) gives SAYS(id), the words to name a row by
  reword(name, n, row, kit=None)          the row shown as N reads ROW now: a command that edits a row says so, so its number still finds it
  changes(name, now, kit=None)            ([rows shown that aren't in NOW], [rows in NOW that weren't shown]); None with no list shown
  forget(name, kit=None)

NAME says whose list and where it was seen ("todo Pat", "todo-text Pat", "tax-mileage 2026-11"): a list texted to a phone and one printed
at the keyboard are two lists. Kept in .install/state/shown/, readable only by you and out of Kit's history. Standard library only.
"""
import hashlib
import json
import os
import pathlib
import re

import kit_day
import kit_save

FOLDER = ".install/state/shown"


class Gone(Exception):
    """A number that can't be followed to a row. .n, .row (what was shown there, or ""), .why."""

    def __init__(self, n, row, why):
        Exception.__init__(self, why)
        self.n, self.row, self.why = n, row, why


def _kit(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def _file(name, kit=None):
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:60] or "list"
    return _kit(kit) / FOLDER / f"{slug}-{hashlib.sha256(str(name).encode('utf-8')).hexdigest()[:6]}.json"


def mark_of(rows):
    return hashlib.sha256(json.dumps(list(rows), ensure_ascii=False).encode("utf-8")).hexdigest()[:6]


def show(name, rows, kit=None, finished=()):
    rows, p = [str(r) for r in rows], _file(name, kit)
    try:
        if not p.parent.is_dir():
            p.parent.mkdir(parents=True, exist_ok=True, mode=0o700 if os.name != "nt" else 0o777)
        if not (p.parent / ".gitignore").exists():
            kit_save.text(p.parent / ".gitignore", "*\n", 0o600)
        kit_save.as_json(p, dict({"name": str(name), "at": kit_day.stamp(), "rows": rows}, **({"finished": sorted(set(finished))} if finished else {})), 0o600)
    except OSError:                       # a list that can't be kept is still a list that was shown: its numbers are places, as before
        pass
    return mark_of(rows)


def last(name, kit=None):
    try:
        d = json.loads(_file(name, kit).read_text(encoding="utf-8"))
        rows = [str(r) for r in d["rows"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    done = d.get("finished") if isinstance(d.get("finished"), list) else []
    return {"at": str(d.get("at") or ""), "rows": rows, "mark": mark_of(rows), "finished": [n for n in done if isinstance(n, int)]}


def _short(row, most=60):
    row = " ".join(str(row).split())
    return row if len(row) <= most else row[:most - 1].rstrip() + "…"


def pick(name, n, now, alike=None, kit=None):
    now, seen = [str(r) for r in now], last(name, kit)
    if not seen:
        if 1 <= n <= len(now):
            return n - 1
        raise Gone(n, "", f"there's no number {n}")
    rows = seen["rows"]
    if n < 1:
        raise Gone(n, "", f"there's no number {n}")
    if n > len(rows):                                           # past the end of what was shown: what's been added since follows on, in its order,
        new = [i for i, r in enumerate(now) if r not in rows]   # so long as it was added at the end and nothing was changed in the middle
        if new and new == list(range(len(now) - len(new), len(now))) and n - len(rows) <= len(new):
            return new[n - len(rows) - 1]
        raise Gone(n, "", f"the list you were shown had {len(rows)}, so there's no number {n} to go by")
    want = rows[n - 1]
    if n in seen["finished"]:                                   # 1.9.10 (W29): said twice, it used to go looking for something that read like it
        raise Gone(n, want, f"number {n} of the list you were shown ({_short(want)}) is finished, and isn't on it any more")
    same = [i for i, r in enumerate(now) if r == want]
    if len(same) == 1:
        return same[0]
    if same:                                                    # rows that read the same: the one in the same turn among them
        return same[min(sum(1 for r in rows[:n - 1] if r == want), len(same) - 1)]
    near = [i for i, r in enumerate(now) if alike(want, r)] if alike else []
    if len(near) == 1:
        return near[0]
    if near:
        raise Gone(n, want, f"number {n} of the list you were shown ({_short(want)}) has changed, and more than one reads like it now")
    raise Gone(n, want, f"number {n} of the list you were shown ({_short(want)}) isn't on it any more")


def number(name, n, now, again, error=None, alike=None, kit=None, says=None):
    try:
        return pick(name, n, now, alike, kit)
    except Gone as e:
        why = e.why
        if e.row and says:                    # a list kept as ids, so nothing private is copied here: SAYS(id) is the words for it
            why = why.replace(f"({_short(e.row)})", f"({_short(says(e.row))})")
        raise (error or ValueError)(f"{why[0].upper()}{why[1:]}. Nothing was changed: `{again}` shows the list as it is now, with its numbers.") from None


def reword(name, n, row, kit=None):
    seen = last(name, kit)
    if seen and 1 <= n <= len(seen["rows"]):
        seen["rows"][n - 1] = str(row)
        show(name, seen["rows"], kit, seen["finished"])


def again(name, now, alike=None, kit=None):
    """The number each row of NOW goes by, for a list shown a second time in part (1.9.10, W29): a row keeps the number it was first
    shown under, and one that's new takes the next number after them all. A text of what's due today used to count from the list as
    it stood, while "done 2" went by the list texted before it."""
    now, seen = [str(r) for r in now], last(name, kit)
    if not seen:
        show(name, now, kit)
        return list(range(1, len(now) + 1))
    out = [0] * len(now)
    for n in range(1, len(seen["rows"]) + 1):
        try:
            i = pick(name, n, now, alike, kit)
        except Gone:
            continue
        if not out[i]:
            out[i] = n
    rows = list(seen["rows"])
    for i, r in enumerate(now):
        if not out[i]:
            rows.append(r)
            out[i] = len(rows)
    if rows != seen["rows"]:
        show(name, rows, kit, seen["finished"])
    return out


def finish(name, n, kit=None):
    """Number N of the list that was shown is finished, or gone by your word: said again, it means nothing else (1.9.10)."""
    seen = last(name, kit)
    if seen and 1 <= n <= len(seen["rows"]):
        show(name, seen["rows"], kit, seen["finished"] + [n])


def changes(name, now, kit=None):
    seen = last(name, kit)
    if not seen:
        return None
    now = [str(r) for r in now]
    return [r for r in seen["rows"] if r not in now], [r for r in now if r not in seen["rows"]]


def forget(name, kit=None):
    try:
        _file(name, kit).unlink()
    except OSError:
        pass
