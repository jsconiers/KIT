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

One identity for what a number means (1.10.0): a row's words can be shared by two rows, or change. A list whose rows have no ids of
their own can ask for some. They're kept here beside the list, never in it, since the list may be a file you edit:

  follow(name, rows, key, kit=None)       an id for each of ROWS, the same as last time for a row that reads the same, or whose KEY(row)
                                          (what stays when the rest changes, a tuple, its title first) is one row's then and now. Any other row gets a new id, so
                                          one reworded by hand is a new row, and its old number says so rather than guess. "" for each
                                          when they can't be kept
  reads(name, i, row, key), put(name, rows, ids, key), over(name, *ids)
                                          a command changed a row's words; added a row; finished some
  tie(name, a, b), tied(name)             two rows are one thing; {id: {id it's tied to: digest() of its title, or of its last one}}
  show(..., ids=), pick(..., ids=, done=) go by the ids where the list was shown with them, and by the words where it wasn't
The ids are kept with a digest of each row, never its words: one taken out of the list, or made private, leaves none of them here.

A list on its way to a phone hasn't been shown (1.10.0). With KIT_SHOWN_FOR set to a word, show() puts the list by under that word, and
commit(word) makes it the one shown, once it went; drop(word) forgets it. With KIT_SHOWN_FOR="nobody" nothing is kept: a preview.

NAME says whose list and where it was seen ("todo Pat", "todo-text Pat", "tax-mileage 2026-11"): a list texted to a phone and one printed
at the keyboard are two lists. Kept in .install/state/shown/, readable only by you and out of Kit's history. Standard library only.
"""
import contextlib
import hashlib
import json
import os
import pathlib
import re
import time
import uuid

import kit_day
import kit_lock
import kit_save

FOLDER = ".install/state/shown"
NOBODY = "nobody"
HELD_DAYS = 2            # a list put by for a text that never went is swept up after this


class Gone(Exception):
    """A number that can't be followed to a row. .n, .row (what was shown there, or ""), .why."""

    def __init__(self, n, row, why):
        Exception.__init__(self, why)
        self.n, self.row, self.why = n, row, why


def _kit(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def _word():
    return re.sub(r"[^a-z0-9]", "", os.environ.get("KIT_SHOWN_FOR", "").lower())


def _file(name, kit=None, word=""):
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:60] or "list"
    return _kit(kit) / FOLDER / f"{f'held.{word}.' if word else ''}{slug}-{hashlib.sha256(str(name).encode('utf-8')).hexdigest()[:6]}.json"


def _folder(p):
    if not p.parent.is_dir():
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700 if os.name != "nt" else 0o777)
    if not (p.parent / ".gitignore").exists():
        kit_save.text(p.parent / ".gitignore", "*\n", 0o600)


def _held(word, kit=None):
    return sorted((_kit(kit) / FOLDER).glob(f"held.{word}.*.json")) if word else []


def holds(word, kit=None):
    """Whether a list is put by under WORD."""
    return bool(_held(word, kit))


def commit(word, kit=None):
    """The text with this list went: its numbers are the ones a later command goes by."""
    for p in _held(word, kit):
        os.replace(p, p.with_name(p.name[len(f"held.{word}."):]))


def drop(word, kit=None):
    """The text with this list will never go; and any list put by so long ago that nothing can still be sending it."""
    old = time.time() - HELD_DAYS * 86400
    for p in _held(word, kit) + _held("*", kit):
        try:
            if p.name.startswith(f"held.{word}.") or p.stat().st_mtime < old:
                p.unlink()
        except OSError:
            pass


def mark_of(rows):
    return hashlib.sha256(json.dumps(list(rows), ensure_ascii=False).encode("utf-8")).hexdigest()[:6]


def show(name, rows, kit=None, finished=(), ids=()):
    rows, word = [str(r) for r in rows], _word()
    if word == NOBODY:
        return mark_of(rows)
    p = _file(name, kit, word)
    try:
        _folder(p)
        kit_save.as_json(p, dict({"name": str(name), "at": kit_day.stamp(), "rows": rows}, **({"finished": sorted(set(finished))} if finished else {}),
                                 **({"ids": list(ids)} if any(ids) and len(ids) == len(rows) else {})), 0o600)
    except OSError:                       # a list that can't be kept is still a list that was shown: its numbers are places, as before
        pass
    return mark_of(rows)


def last(name, kit=None):
    word = _word()
    p = _file(name, kit, word) if word and word != NOBODY else None
    try:
        d = json.loads((p if p and p.exists() else _file(name, kit)).read_text(encoding="utf-8"))
        rows = [str(r) for r in d["rows"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    done, ids = (d.get(k) if isinstance(d.get(k), list) else [] for k in ("finished", "ids"))
    return {"at": str(d.get("at") or ""), "rows": rows, "mark": mark_of(rows), "finished": [n for n in done if isinstance(n, int)],
            "ids": [str(i) for i in ids] if len(ids) == len(rows) else [""] * len(rows)}


def short(row, most=60):
    row = " ".join(str(row).split())
    return row if len(row) <= most else row[:most - 1].rstrip() + "…"


def pick(name, n, now, alike=None, kit=None, ids=(), done=()):
    now, seen = [str(r) for r in now], last(name, kit)
    if not seen:
        if 1 <= n <= len(now):
            return n - 1
        raise Gone(n, "", f"there's no number {n}")
    rows = seen["rows"]
    if n < 1:
        raise Gone(n, "", f"there's no number {n}")
    known = len(ids) == len(now) and all(ids) and all(seen["ids"])
    if n > len(rows):                                           # past the end of what was shown: what's been added since follows on, in its order,
        new = [i for i, r in enumerate(now) if (ids[i] not in seen["ids"] if known else r not in rows)]     # so long as it was added at the end and nothing was changed in the middle
        if new and new == list(range(len(now) - len(new), len(now))) and n - len(rows) <= len(new):
            return new[n - len(rows) - 1]
        raise Gone(n, "", f"the list you were shown had {len(rows)}, so there's no number {n} to go by")
    want = rows[n - 1]
    mine = seen["ids"][n - 1] if len(ids) == len(now) else ""
    if n in seen["finished"] or mine and mine in done:          # 1.9.10 (W29): said twice, it used to go looking for something that read like it
        raise Gone(n, want, f"number {n} of the list you were shown ({short(want)}) is finished, and isn't on it any more")
    if mine and mine in ids:
        return list(ids).index(mine)
    same = [i for i, r in enumerate(now) if r == want]
    if len(same) == 1:
        return same[0]
    if same:                                                    # rows that read the same: the one in the same turn among them
        return same[min(sum(1 for r in rows[:n - 1] if r == want), len(same) - 1)]
    near = [i for i, r in enumerate(now) if alike(want, r)] if alike else []
    if len(near) == 1:
        return near[0]
    if near:
        raise Gone(n, want, f"number {n} of the list you were shown ({short(want)}) has changed, and more than one reads like it now")
    raise Gone(n, want, f"number {n} of the list you were shown ({short(want)}) isn't on it any more")


def number(name, n, now, again, error=None, alike=None, kit=None, says=None):
    try:
        return pick(name, n, now, alike, kit)
    except Gone as e:
        why = e.why
        if e.row and says:                    # a list kept as ids, so nothing private is copied here: SAYS(id) is the words for it
            why = why.replace(f"({short(e.row)})", f"({short(says(e.row))})")
        raise (error or ValueError)(f"{why[0].upper()}{why[1:]}. Nothing was changed: `{again}` shows the list as it is now, with its numbers.") from None


def reword(name, n, row, kit=None):
    seen = last(name, kit)
    if seen and 1 <= n <= len(seen["rows"]):
        seen["rows"][n - 1] = str(row)
        show(name, seen["rows"], kit, seen["finished"], seen["ids"])


def again(name, now, alike=None, kit=None, ids=(), done=()):
    """The number each row of NOW goes by, for a list shown a second time in part (1.9.10, W29): a row keeps the number it was first
    shown under, and one that's new takes the next number after them all. A text of what's due today used to count from the list as
    it stood, while "done 2" went by the list texted before it."""
    now, seen = [str(r) for r in now], last(name, kit)
    if not seen:
        show(name, now, kit, ids=ids)
        return list(range(1, len(now) + 1))
    out = [0] * len(now)
    for n in range(1, len(seen["rows"]) + 1):
        try:
            i = pick(name, n, now, alike, kit, ids, done)
        except Gone:
            continue
        if not out[i]:
            out[i] = n
    rows, theirs = list(seen["rows"]), list(seen["ids"])
    for i, r in enumerate(now):
        if not out[i]:
            rows.append(r)
            theirs.append(ids[i] if len(ids) == len(now) else "")
            out[i] = len(rows)
    if rows != seen["rows"]:
        show(name, rows, kit, seen["finished"], theirs)
    return out


def finish(name, n, kit=None):
    """Number N of the list that was shown is finished, or gone by your word: said again, it means nothing else (1.9.10)."""
    seen = last(name, kit)
    if seen and 1 <= n <= len(seen["rows"]):
        show(name, seen["rows"], kit, seen["finished"] + [n], seen["ids"])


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


# ------------------------------------------------------------------ ids for rows that have none of their own (1.10.0)
DONE_KEPT = 200


@contextlib.contextmanager
def _known(name, kit=None):
    """The ids kept for list NAME, to read and to change: {"rows": {id: _digests()}, "tied": [[id, id]], "gone": {id: _digests()}, "done":
    [ids]}. Saved at the end when they changed. A file that can't be read is kept beside the new one: rows then get new ids, and a number
    goes by the words it was shown with."""
    import kit_read
    p = _file(f"ids {name}", kit)
    _folder(p) if _word() != NOBODY else None
    lock = kit_lock.held(_kit(kit) / ".install/tmp/locks/shown-ids.lock", 5, "the numbers of a list") if _word() != NOBODY else contextlib.nullcontext()
    with lock:
        r = kit_read.json_file(p, {})
        if r.unreadable and _word() != NOBODY:
            kit_read.keep(p, _kit(kit))
        d = {k: r.data.get(k) if isinstance(r.data.get(k), type(v)) else v for k, v in (("rows", {}), ("tied", []), ("gone", {}), ("done", []))}
        for k in ("rows", "gone"):
            d[k] = {i: v for i, v in d[k].items() if isinstance(v, list) and len(v) == 3}
        was = json.dumps(d)
        yield d
        if json.dumps(d) != was and _word() != NOBODY:
            kit_save.as_json(p, d, 0o600)


def digest(words):
    return hashlib.sha256(str(words).encode("utf-8")).hexdigest()[:16]


def _digests(row, key):
    """[of the row, of its key, of its title]: enough to know it again, and none of its words."""
    k = key(str(row))
    return [digest(row), digest(json.dumps(k)), digest(k[0])]


def _pair(known, rows):
    """[id or ""] for ROWS, as digests: first the ones that read the same, as many now as then, in their order; then the one with a KEY no other has."""
    out, left = [""] * len(rows), dict(known)
    for by in (0, 1):
        mine, here = {}, {}
        for i, r in left.items():
            mine.setdefault(r[by], []).append(i)
        for n, r in enumerate(rows):
            if not out[n]:
                here.setdefault(r[by], []).append(n)
        for k, at in here.items():
            if len(at) == len(mine.get(k, ())) and (by == 0 or len(at) == 1):
                for n, i in zip(at, mine[k]):
                    out[n] = i
                    left.pop(i)
    return out, left


def _set(d, rows, ids, left):
    d["rows"] = dict(zip(ids, rows))
    d["gone"].update(left)
    d["tied"] = [t for t in d["tied"] if isinstance(t, list) and len(t) == 2 and (t[0] in d["rows"] or t[1] in d["rows"])]
    d["gone"] = {i: r for i, r in d["gone"].items() if any(i in t for t in d["tied"]) and i not in d["rows"]}


def follow(name, rows, key, kit=None):
    rows = [_digests(r, key) for r in rows]
    try:
        with _known(name, kit) as d:
            ids, left = _pair(d["rows"], rows)
            ids = [i or uuid.uuid4().hex[:10] for i in ids]
            _set(d, rows, ids, left)
            return ids
    except OSError:                       # the numbers still work, by the words of each row
        return [""] * len(rows)


def _change(name, kit, how):
    try:
        with _known(name, kit) as d:
            return how(d)
    except OSError:
        return None


def reads(name, i, row, key, kit=None):
    _change(name, kit, lambda d: d["rows"].update({i: _digests(row, key)}) if i in d["rows"] else None)


def put(name, rows, ids, key, kit=None):
    _change(name, kit, lambda d: _set(d, [_digests(r, key) for r in rows], ids, {i: r for i, r in d["rows"].items() if i not in ids}) if all(ids) else None)


def over(name, *ids, kit=None):
    def end(d):
        gone = {i: d["rows"].pop(i) for i in ids if i in d["rows"]}
        _set(d, list(d["rows"].values()), list(d["rows"]), gone)
        d["done"] = (d["done"] + [i for i in ids if i])[-DONE_KEPT:]
    _change(name, kit, end)


def done(name, kit=None):
    return _change(name, kit, lambda d: list(d["done"])) or []


def tie(name, a, b, kit=None):
    _change(name, kit, lambda d: d["tied"].append([a, b]) if a and b and [a, b] not in d["tied"] and [b, a] not in d["tied"] else None)


def tied(name, kit=None):
    def look(d):
        out = {}
        for a, b in (t for t in d["tied"] if isinstance(t, list) and len(t) == 2):
            for x, y in ((a, b), (b, a)):
                out.setdefault(x, {})[y] = (d["rows"].get(y) or d["gone"].get(y) or [""])[-1]
        return out
    return _change(name, kit, look) or {}
