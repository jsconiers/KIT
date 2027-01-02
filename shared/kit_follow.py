"""kit_follow: follow an invented record through Kit, for `kit-privacy follow` (1.9.12).

Made-up names go into a throwaway Kit (kit_listen), by the same commands you'd use: a date, a call, a loan, a to-do, a note. The
pages, the brief's pieces, the search index, the history, and a backup are made. Then every file is searched for them: its
contents, its own name, inside zips, archives, and Word files, in a database, and in every version of Kit's git history. Then the
record is taken out, the pages are made again, and the time passes that the undo and the keep periods give it; and it's searched again.

  walk(table)              the whole of it: {"places": [{"place", "what", "why", "keeps", "closed", "files", "still", "swept", "ok"}],
                           "bad": [what's wrong, in words], "failed": [steps that didn't work], "unreached": [...]}
  table(install)           what shared/data/follow.json says, with your own desks' part (.install/guards.d/*.json, "follow") added:
                           "put", "use" and "take" are the commands, "places" each place a name may reach, and when it's gone from there
  search(root, words)      {path from ROOT: how it was found} for every file with one of WORDS in it
  lines(result)            the screen

A place nobody has declared is a failure, and so is one that should have lost the name and hasn't. It never touches your own Kit: the
name is made up, the folder is the system's scratch folder, and it goes when the walk ends. Standard library only.
"""
import datetime as dt
import fnmatch
import gzip
import io
import json
import os
import pathlib
import re
import shlex
import subprocess
import tarfile
import zipfile

import kit_listen

NAME = "Quil" "lon Mar" "rowby"                            # nobody's, and in pieces so this file isn't one of the places it's found
NAMES = {"NAME": NAME,                                    # goes in records that can be taken out, and has to be gone after
         "KEPT": "Otto" "line Far" "rowgate",             # goes in the ones Kit keeps on purpose (a decision, a handoff that's done)
         "CLOSED": "Thess" "aly Brack" "enwold"}          # goes only in a closed folder (care, feedback, letters), and may be in few places outside it
USAGE = "kit-privacy follow [--json]"
KEEPS = ("gone", "swept", "kept")                         # gone: when the undo's days are over; swept: when kit-retention sweep has run on your yes
DEEP = 4


def table(install):
    out = {"put": [], "use": [], "take": [], "places": {}, "bad": []}
    files = [pathlib.Path(__file__).resolve().parent / "data" / "follow.json"]
    extra = pathlib.Path(install) / "guards.d"
    files += sorted(extra.glob("*.json")) if extra.is_dir() else []
    for f in files:
        try:
            got = json.loads(f.read_text(encoding="utf-8-sig"))
            got = got if f.name == "follow.json" else got.get("follow") or {}
            for k in ("put", "use", "take"):
                if not all(isinstance(x, str) for x in got.get(k) or []):
                    raise ValueError(f"{k} isn't a list of commands")
            for where, row in (got.get("places") or {}).items():
                if row["after"] not in KEEPS or not str(row["what"]).strip() or not str(row["why"]).strip():
                    raise ValueError(f"{where} needs what, why, and after (gone, swept, or kept)")
            for k in ("put", "use", "take"):
                out[k] += got.get(k) or []
            out["places"].update(got.get("places") or {})
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            out["bad"].append(f"{f.name} can't be used: {e or type(e).__name__}")
    return out


def _in(raw, words, name="", deep=0):
    """How one of WORDS is in RAW: "words", "inside NAME", or ""."""
    low = raw.lower()
    if any(w.encode("utf-8") in low or w.encode("utf-16-le") in low for w in words):
        return "in its words"
    if deep >= DEEP:
        return ""
    try:
        if raw[:2] == b"\x1f\x8b":
            return _in(gzip.decompress(raw), words, name, deep + 1) and "inside the archive"
        if raw[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                for n in z.namelist():
                    if any(w in n.lower() for w in words) or _in(z.read(n), words, n, deep + 1):
                        return f"inside it ({n})"
        elif raw[257:262] == b"ustar":
            with tarfile.open(fileobj=io.BytesIO(raw)) as t:
                for m in t.getmembers():
                    f = t.extractfile(m) if m.isfile() else None
                    if any(w in m.name.lower() for w in words) or f and _in(f.read(), words, m.name, deep + 1):
                        return f"inside it ({m.name})"
    except (OSError, EOFError, ValueError, zipfile.BadZipFile, tarfile.TarError):
        pass
    return ""


UNREAD = "its history can't be read"


def _history(root, words):
    """The name in any version Kit's git history can reach, its messages included."""
    try:
        r = subprocess.run(["git", "-C", str(root), "log", "--all", "-m", "-p", "--text", "--format=%B"], capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return UNREAD
    return _in(r.stdout, words) if r.returncode == 0 else UNREAD      # a history with no commits yet reads, as nothing (1.10.2)


def search(root, words, skip=()):
    root, found = pathlib.Path(root), {}
    words = [w.lower() for w in words]
    for base, dirs, files in os.walk(str(root)):
        rel = pathlib.Path(base).relative_to(root).as_posix()
        rel = "" if rel == "." else rel + "/"
        if ".git" in dirs:
            dirs.remove(".git")
            how = _history(base, words)
            if how:
                found[rel + ".git"] = how
        dirs[:] = sorted(d for d in dirs if rel + d not in skip)
        for f in files:
            p = os.path.join(base, f)
            if any(w in (rel + f).lower() for w in words):
                found[rel + f] = "in its name"
                continue
            try:
                with open(p, "rb") as fh:
                    how = _in(fh.read(), words, f)
            except OSError:
                how = "it couldn't be read"
            if how:
                found[rel + f] = how
    return found


def place(rel):
    """A path in the throwaway home as the table names it: from Kit's folder, LIBRARY/ for the library, ~/ for the rest."""
    kit = "Claude/Agents/kit/"
    if rel.startswith(kit):
        return rel[len(kit):]
    return "LIBRARY/" + rel[len("library/"):] if rel.startswith("library/") else "~/" + rel


def declared(where, places):
    """The table's row for WHERE: its own name first, then the longest pattern that covers it."""
    if where in places:
        return where
    fits = [p for p in places if fnmatch.fnmatchcase(where, p)]
    return max(fits, key=len) if fits else None


def _who(root, found, k):
    """{place: [how, [which of the made-up names]]} from what a search found."""
    out = {}
    for rel, how in found.items():
        p = pathlib.Path(root) / rel
        have = []
        for key, name in NAMES.items():
            words = name.lower().split()
            try:
                inside = how != UNREAD and (_history(p.parent, words) if p.is_dir() else _in(p.read_bytes(), words))
            except OSError:                               # listed all the same, as one that couldn't be read (1.10.2)
                inside = ""
            if any(w in rel.lower() for w in words) or inside:
                have.append(key)
        out[place(rel)] = [how, have]
    return out


def _steps(k, steps, day, failed):
    fill = {"{LIBRARY}": k.lib.as_posix(), "{KIT}": k.kit.as_posix()}
    for key, name in NAMES.items():
        fill["{" + key + "}"], fill["{" + key + "FIRST}"] = name, name.split()[0]
    for s in steps:
        words = shlex.split(s)
        for a, b in fill.items():
            words = [w.replace(a, b) for w in words]
        if words[0] in ("write", "remove"):               # a file of yours, changed by hand: write PATH "WORDS\nMORE", remove PATH
            p = pathlib.Path(words[1])
            if words[0] == "remove":
                p.unlink()
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            # in place: a made-up file in a throwaway Kit, as a person's own editor would leave it
            p.write_text(" ".join(words[2:]).replace("\\n", "\n") + "\n", encoding="utf-8")
            continue
        inp, to = "", None
        if "<<" in words:                                 # what's typed when it asks: COMMAND << yes
            inp, words = " ".join(words[words.index("<<") + 1:]) + "\n", words[:words.index("<<")]
        elif ">" in words:                                # what a brief hook keeps of what it says: COMMAND > PATH
            to, words = pathlib.Path(words[-1]), words[:words.index(">")]
        code, out, err, _h = k.run(words, inp, on=day, keyboard=bool(inp))
        if to is not None:
            # in place: a throwaway Kit's own copy of what a hook said
            to.write_text(out, encoding="utf-8")
        if code:
            failed.append([s, code, (err or out).strip().splitlines()[-1][:200] if (err or out).strip() else ""])


def commit(k):
    """The day's commit of Kit's folder, as the scheduled runs make it."""
    for args in ((["init", "-q"],) if not (k.kit / ".git").exists() else ()) + (["add", "-A"], ["-c", "user.name=Kit", "-c", "user.email=kit@example.com", "commit", "-q", "-m", "Kit: the day's notes"]):
        try:
            subprocess.run(["git", "-C", str(k.kit), *args], capture_output=True, timeout=120, env=k.env())
        except (OSError, subprocess.TimeoutExpired):
            return


def age(k, days):
    """DAYS go by for the undo's copies, which carry their day in their folder's name."""
    undo = k.kit / ".install" / "undo"
    for d in sorted(undo.iterdir()) if undo.is_dir() else []:
        m = re.fullmatch(r"(\d{8}-\d{6})(\d+-\d+)", d.name)
        if m:
            d.rename(undo / ((dt.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S") - dt.timedelta(days=days)).strftime("%Y%m%d-%H%M%S") + m.group(2)))


def sweep(k, day, failed):
    """kit-retention sweep on DAY, with a yes to everything it proposes."""
    code, out, err, _h = k.run(["kit-retention", "sweep"], on=day)
    n, plan = len(re.findall(r"^\d+\. ", out, re.M)), re.search(r"--plan (\w+) --yes", out)
    if code == 0 and plan:
        code, out, err, _h = k.run(["kit-retention", "sweep", *[str(i + 1) for i in range(n)], "--plan", plan.group(1), "--yes"], on=day)
    if code:
        failed.append(["kit-retention sweep", code, (err or out).strip()[-200:]])


def walk(tab, install=None, days=15, years=3):
    every, mine, failed = " ".join(NAMES.values()).lower().split(), NAME.lower().split(), []
    with kit_listen.Kit(install) as k:
        ignore = k.install.parent / ".gitignore"          # an install that keeps its own list of what stays out of history
        (k.kit / ".gitignore").write_text(ignore.read_text(encoding="utf-8") if ignore.is_file() else ".install/\nbriefs/\n", encoding="utf-8")
        start = search(k.home, every)                     # nothing of it is there yet, or the search would find Kit's own words
        _steps(k, tab["put"], k.day, failed)
        _steps(k, tab["use"], k.day, failed)
        commit(k)
        now = _who(k.home, search(k.home, every), k)
        _steps(k, tab["take"], k.later(1), failed)
        _steps(k, tab["use"], k.later(1), failed)
        commit(k)
        late = _who(k.home, search(k.home, every), k)
        age(k, days)                                      # the undo's days pass, and the next command that changes something clears them
        _steps(k, ["todo Water the plants"], k.later(1 + days), failed)
        after = {place(p) for p in search(k.home, mine)}
        sweep(k, k.later(365 * years), failed)
        _steps(k, ["kit-lent out Rake --to Sam"], k.later(365 * years), failed)
        swept = {place(p) for p in search(k.home, mine)}
    places, rows, bad = tab["places"], {}, [f"{place(p)} had one of the names before the walk began" for p in start] + list(tab["bad"])
    for where in sorted(set(now) | set(late) | after | swept):
        key, (how, have) = declared(where, places), now.get(where) or late.get(where) or ["in its words", ["NAME"]]
        have = sorted(set(have) | set(late.get(where, ["", []])[1]))
        row = places.get(key) or {}
        r = rows.setdefault(key or where, {"place": key or where, "what": row.get("what", ""), "why": row.get("why", ""), "keeps": row.get("after"), "closed": bool(row.get("closed")), "files": 0, "still": [], "swept": []})
        r["files"] += 1
        if where in after:
            r["still"].append(where)
        if where in swept:
            r["swept"].append(where)
        if key is None:
            bad.append(f"{where} has the name ({how}), and nobody has said it may")
        elif "CLOSED" in have and not row.get("closed"):
            bad.append(f"{where} has a name that was only ever put in a closed folder ({how}), and nobody has said it may")
    for r in rows.values():
        left = r["still"] if r["keeps"] == "gone" else r["swept"] if r["keeps"] == "swept" else []
        r["ok"] = r["keeps"] is not None and not left
        if left:
            bad.append(f"{r['place']} still has the name after the record was taken out" + (f" and {days} days went by: " if r["keeps"] == "gone" else ", its keep period passed, and the sweep ran: ") + ", ".join(left)[:300])
    return {"places": sorted(rows.values(), key=lambda r: r["place"]), "bad": bad, "failed": failed, "unreached": sorted(p for p in places if p not in rows), "days": days}


def lines(got):
    out = [f"Made-up names went into a throwaway Kit, and reached {len(got['places'])} places in it.", ""]
    out += ["To look at:"] + [f"  {b}" for b in got["bad"]] if got["bad"] else ["Every one of them is meant to have a name, and each is gone when it should be."]
    if got["failed"]:
        out += ["", "Steps that didn't work, so what they'd have left wasn't looked at:"] + [f"  {s} (exit {c}): {why}" for s, c, why in got["failed"]]
    w = min(44, max([len(r["place"]) for r in got["places"]] + [5]))
    for keeps, head in (("gone", f"Gone once the record is taken out, the pages are made again, and the undo's {got['days'] - 1} days are over:"), ("swept", "Gone when its keep period is over and you say yes to kit-retention sweep:"),
                        ("kept", "Kept, and why:"), (None, "Not on the list:")):
        rows = [r for r in got["places"] if r["keeps"] == keeps]
        if rows:
            out += ["", head] + [f"  {r['place']:<{w}}  {r['what']}" + (f": {r['why']}" if keeps == "kept" else "") + (" (a closed folder's name may be here)" if r["closed"] else "") for r in rows]
    if got["unreached"]:
        out += ["", "On the list, and not reached this time: " + ", ".join(got["unreached"])]
    return out + ["", "The names are made up and the throwaway Kit is gone. None of your own records was opened."]


def cmd(argv, install):
    import kit_desk
    argv = list(argv)
    as_json = kit_desk.flag(argv, "--json")
    kit_desk.done(argv, USAGE)
    kit_listen.nested()
    got = walk(table(install), install)
    print(json.dumps(got, indent=1) if as_json else "\n".join(lines(got)))
    return 1 if got["bad"] or got["failed"] else 0
