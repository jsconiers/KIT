"""Saved, then read back (1.10.2): every record Kit keeps, written by Kit's own command on made-up words, read by Kit, and written again.

A row of a table is (file, [commands that write it], the command that writes it again, the command that shows it, {more}). For each:
  1. the commands run in a throwaway Kit, and the words given are in the file exactly: letters of other alphabets, both kinds of quotes (a desk
     that keeps only a first name on purpose is held to that much: F)
  2. the command that reads it shows those words
  3. a later Kit's fields are put in by hand, one on the whole file and one on every record in it (an empty one among them), the command that
     writes it again runs, and everything that was there is still there: a number that went up or a date that moved isn't a loss
  4. it's still shown
  5. a JSON record cut short is left as it was, or set aside whole, by the command that writes it again: never read as empty and saved over

In a command, {A} and {B} are names, {N} a note, {H} the home folder, {K} Kit's, {L} the library's. Without a command to write it again, the last
one runs once more with {B} for {A}. {more} can hold "files" ({path from home: text} put there first), "says" (which of A, B, N and F the file holds;
AN unless it says), "shows" (which the reader shows; A), "moves" (fields that command is meant to change), "tables" (parts kept by name, "" for the whole file, so it's their rows a later Kit's field goes on), "env", and "rc" (exit codes that are
fine beside 0).

names_in(folders) finds every JSON record's name in the code itself, and covered() fails on a new one that has neither a row nor a reason.
"""
import ast
import concurrent.futures
import copy
import json
import os
import pathlib
import re
import shlex
import sys

import small197
from small197 import new_kit, run

A, B = "Zoë O'Neil-Łuczak \"Ōta\" 日本", "Ngũgĩ Ñandú"
N = "“Curly” and \"plain\": l'été, ½ of it — 5 < 6 & עברית 🙂"
LATER = {"said": "l'été “later” 日本", "empty": "", "none": None, "list": [], "deep": {"n": 1.5, "yes": False}}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ].*)?")


def words(line, home, kit, lib, swap=False):
    say = {"{A}": B if swap else A, "{B}": B, "{N}": N, "{H}": str(home), "{K}": str(kit), "{L}": str(lib)}
    out = []
    for w in shlex.split(line):
        for k, v in say.items():
            w = w.replace(k, v)
        out.append(w)
    return out


def texts(x):
    if isinstance(x, dict):
        return [t for k, v in x.items() for t in [str(k)] + texts(v)]
    if isinstance(x, list):
        return [t for v in x for t in texts(v)]
    return [x] if isinstance(x, str) else []


def read(p):
    """The records of a file: a JSON value, a list of JSON lines, or a list of lines."""
    raw = p.read_text(encoding="utf-8")
    if p.suffix == ".json":
        return json.loads(raw)
    return [json.loads(ln) for ln in raw.splitlines() if ln.strip()] if p.suffix == ".jsonl" else raw.splitlines()


def later(x, tables=(), at=None):
    """X as a later Kit might have saved it: one more field on the whole of it and on every record in a list, or in a table of records."""
    if isinstance(x, list):
        return [later(v, tables, at or "[]") if isinstance(v, (dict, list)) else v for v in x]
    out = {k: later(v, tables, str(k)) if isinstance(v, (dict, list)) else v for k, v in x.items()}
    if (at or "") not in tables and (at is None or x) and all(re.fullmatch(r"_?[a-z][a-z0-9_]*", str(k)) for k in x):      # one keyed by names or dates is a table: its rows take a field, and it doesn't
        out["from_a_later_kit"] = copy.deepcopy(LATER)
    return out


def same(a, b):
    return a == b or type(a) in (int, float) and type(b) in (int, float) and b > a or isinstance(a, str) and isinstance(b, str) and bool(DATE.fullmatch(a)) and bool(DATE.fullmatch(b))


def lost(a, b, moves=(), at=""):
    """[what A had that B doesn't]"""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k, v in a.items() if k not in moves for x in (lost(v, b[k], moves, f"{at}.{k}") if k in b else [f"{at}.{k} is gone"])]
    if isinstance(a, list) and isinstance(b, list):
        left, out = list(b), []
        for i, v in enumerate(a):
            tries = [lost(v, w, moves, f"{at}[{i}]") for w in left]
            hit = next((j for j, t in enumerate(tries) if not t), None)
            if hit is None:
                out += min(tries, key=len) if tries else [f"{at}[{i}] is gone"]
            else:
                left.pop(hit)
        return out
    return [] if same(a, b) else [f"{at}: {str(a)[:60]!r} is now {str(b)[:60]!r}"]


def shown(out):
    """What a command printed, as words: JSON's own way of writing a letter undone, and a wrapped line joined."""
    try:
        return "\n".join([out] + texts(json.loads(out)))
    except ValueError:
        return out + "\n" + " ".join(out.split())


def trip(row):
    """(the row's file, [what went wrong])"""
    name, puts, again, show, more = (list(row) + [{}] * 5)[:5]
    more = more or {}
    home, kit, lib = new_kit(library=True)
    env, fine, moves = more.get("env", {}), {0} | set(more.get("rc", ())), more.get("moves", ())
    for p, text in more.get("files", {}).items():
        f = home / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text.replace("{H}", home.as_posix()).replace("{A}", A).replace("{N}", N), encoding="utf-8")

    def go(line, swap=False):
        w = words(line, home, kit, lib, swap)
        r = run(home, *w, **env)
        return r, [] if r[0] in fine and "Traceback" not in r[2] else [f"{' '.join(w)[:160]} ended with {r[0]}: {(r[2] or r[1]).strip()[-300:]}"]
    for line in puts:
        _r, bad = go(line)
        if bad:
            return name, bad
    there = sorted(p for p in (lib if name.startswith("LIBRARY/") else kit).glob(name.replace("LIBRARY/", "").split("#")[0]) if p.is_file())
    if len(there) != 1:
        return name, [f"the commands left {len(there)} files there: " + ", ".join(str(p.relative_to(home)) for p in sorted(home.rglob("*")) if p.is_file() and ".install" not in p.parts)[-500:]]
    f, said = there[0], {"A": A, "B": B, "N": N, "F": A.split()[0]}
    have = read(f)
    hay = texts(have)
    bad = [f"{w} isn't in the file as it was given" for w in more.get("says", "AN") if not any(said[w] in t for t in hay)]

    def reads(when):
        r, no = go(show)
        out = shown(r[1])
        return no + [f"{when}, {show} doesn't show {w}: {r[1][:300]}" for w in more.get("shows", "A") if said[w] not in out]
    if show:
        bad += reads("saved")
    if f.suffix in (".json", ".jsonl") and more.get("later", True):
        have = later(have, more.get("tables", ()))
        f.write_text(json.dumps(have, ensure_ascii=False, indent=1) + "\n" if f.suffix == ".json" else "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in have), encoding="utf-8")
    elif f.suffix not in (".json", ".jsonl") and more.get("line"):
        f.write_text(f.read_text(encoding="utf-8") + more["line"] + "\n", encoding="utf-8")
        have = read(f)
    before = f.read_bytes()
    _r, no = go(again or puts[-1], swap=not again)
    bad += no
    if not f.is_file():
        return name, bad + ["it's gone after the next save"]
    if f.read_bytes() == before:
        bad.append("the command that was to write it again didn't")
    bad += [f"lost when it was saved again: {x}" for x in lost(have, read(f), moves)[:4]]
    if show:
        bad += reads("with a later Kit's fields in it")
    if f.suffix == ".json":
        cut = f.read_bytes()[:-3]
        f.write_bytes(cut)
        r = run(home, *words(again or puts[-1], home, kit, lib, not again), **env)
        if not any(p.is_file() and p.read_bytes() == cut for p in f.parent.iterdir()):
            bad.append(f"cut short, it was read as empty and saved over: {(r[2] or r[1]).strip()[:200]}")
        if "Traceback" in r[2]:
            bad.append(f"cut short: {r[2].strip()[-200:]}")
    return name, bad


def trips(rows, n=None):
    with concurrent.futures.ThreadPoolExecutor(n or int(os.environ.get("JOBS") or 6)) as pool:
        return list(pool.map(trip, rows))


# ------------------------------------------------------------------ every record's name, from the code itself
NAME = re.compile(r"(?:[\w .{}/~*-]*/)?([\w.-]*\w\.jsonl?)")


def trees(folders):
    for d in folders:
        for f in sorted(pathlib.Path(d).iterdir()):
            if f.is_file() and not f.name.startswith("."):
                text = f.read_text(encoding="utf-8", errors="replace")
                if f.suffix == ".py" or text.startswith("#!/usr/bin/env python3"):
                    yield f, ast.parse(text)


def names_in(folders):
    """{"lent.json": [the files of code that name it]}: every JSON file named in the code, whole ("lent.json", "money/amounts.json") or through a
    function that makes the name from a word it's given (_book("pages") is pages.json). A name put together any other way isn't seen."""
    found, makers, all_trees = {}, {}, list(trees(folders))
    for _f, tree in all_trees:
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                given = [a.arg for a in fn.args.args]
                for s in ast.walk(fn):
                    if isinstance(s, ast.JoinedStr) and len(s.values) > 1 and isinstance(s.values[-1], ast.Constant) and s.values[-1].value == ".json" and isinstance(s.values[-2], ast.FormattedValue):
                        v = s.values[-2].value
                        if isinstance(v, ast.Name) and v.id in given and len(s.values) == 2:
                            makers[fn.name] = given.index(v.id)
    for f, tree in all_trees:
        for n in ast.walk(tree):
            m = NAME.fullmatch(n.value) if isinstance(n, ast.Constant) and isinstance(n.value, str) else None
            if m:
                found.setdefault(m.group(1), set()).add(f.name)
            if isinstance(n, ast.Call):
                name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else ""
                at = makers.get(name)
                if at is not None and len(n.args) > at and isinstance(n.args[at], ast.Constant) and isinstance(n.args[at].value, str) and re.fullmatch(r"[\w-]+", n.args[at].value):
                    found.setdefault(n.args[at].value + ".json", set()).add(f.name)
    return {k: sorted(v) for k, v in sorted(found.items())}


def covered(rows, without, folders, whose, elsewhere=()):
    """Every JSON name in the code has a row or a reason, no reason is for a name that's gone, and every row comes back whole. ELSEWHERE:
    names another table has. It goes by the file's name, so a second record of the same name in another folder isn't told from the first."""
    names = names_in(folders)
    have = {r[0].split("#")[0].split("/")[-1] for r in rows}
    why = {n: k for k, v in without.items() for n in v.split()}
    new = [f"{n} ({', '.join(f)})" for n, f in names.items() if n not in have and n not in why and n not in elsewhere]
    small197.check(not new, f"330: a record in {whose} that nothing here writes and reads back: give it a row in the table, or a reason it has none", "\n".join(new))
    gone = sorted(set(why) - set(names))
    small197.check(not gone, f"330: a reason for a name that isn't in {whose} any more", gone)
    small197.check(not set(why) & have, f"330: a name in {whose} with a row and a reason both", sorted(set(why) & have))
    run_ = rows
    if sys.version_info < (3, 9):                          # no table of time zones comes with this Python, so a command given one refuses it
        run_ = [r for r in rows if not any(" --zone " in c for c in r[1])]
        for r in rows:
            if r not in run_:
                print(f"skip 330: {r[0]} saved with a time zone (this Python has no zoneinfo)")
    for name, bad in trips(run_):
        small197.check(not bad, f"330: {name} saved, read back, and saved again with nothing lost", "\n".join(bad))
    print(f"330, {whose}: {len(rows)} rows for {len(have)} names; {len(why)} names with a reason instead (" + "; ".join(f"{len(v.split())} {k.split(':')[0]}" for k, v in without.items()) + ")")
