"""kit_reuse: a brief section whose files, settings and date are the same as last time keeps its last answer (1.9.8).

Until now every section's command ran on every run. A section marked steady in kit_producers' table (its answer goes by the date, not
by the time of day) is run under kit_readtrace, which notes every file it read, looked for or listed, and whether it wrote anything,
started a program, or reached for the network. Its answer is kept only when it did none of those three; and it is used again, on the
same day, only while everything in that note is as it was: the same files with the same sizes and times, the same names in each
folder it listed, none that has appeared or gone. Anything else and the command runs again. The run's log says which.

  key(mode, name, cmd, env, day, kit)      what must be the same for an answer to be used again, beyond the files: the run, the command
                                           line, the settings handed to it, the date, and Kit's version
  usable(trace, kit, own=())               "" when the answer may be kept, else why not ("it started a program: kitcal events", ...)
  keep(kit, mode, name, key, trace, text, code, took)     remember the answer (TEXT is the section's words, or None when it had none)
  kept(kit, mode, name, key)               (record, "") when the answer may be used again, else (None, why not)
  forget(kit, mode=None)                   drop what's kept (kit-briefprep reuse forget)
  table(kit, mode)                         [{"name", "at", "status", "why"}] for kit-briefprep reuse: what's kept and whether it still holds

Kept in .install/state/reuse/RUN.json, with each answer's words beside it. BRIEF_REUSE="off" turns it off. Standard library only.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import tempfile

import kit_readtrace
import kit_save


def folder(kit):
    return pathlib.Path(kit) / ".install" / "state" / "reuse"


def passing(kit):
    """A function saying whether a path is one whose changes say nothing about a section's answer: Kit's logs, its undo records, its
    locks and scratch files, this store, and the system's scratch folder (but never the rest of a Kit that happens to live in it).
    What's read or written there is left out of the comparison."""
    kit = pathlib.Path(kit)
    own = [kit / ".install" / d for d in ("logs", "undo", "tmp", "state/reuse")]
    own = tuple({str(p) for p in own} | {os.path.realpath(str(p)) for p in own})
    whole = tuple({str(kit), os.path.realpath(str(kit))})
    scratch = tuple({tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir()), os.devnull})

    def leave(p):
        return _under(p, own) or (_under(p, scratch) and not _under(p, whole))
    return leave


def _under(p, roots):
    return any(p == r or p.startswith(r.rstrip(os.sep) + os.sep) for r in roots)


def version(kit):
    try:
        got = json.loads((pathlib.Path(kit) / ".install" / "VERSION.json").read_text(encoding="utf-8"))
        return f"{got.get('version', '')} {got.get('commit', '')}".strip()
    except (OSError, ValueError, AttributeError):
        return ""


def key(mode, name, cmd, env, day, kit):
    said = json.dumps([mode, name, [str(x) for x in cmd], sorted((env or {}).items()), str(day), version(kit)], ensure_ascii=False)
    return hashlib.sha256(said.encode("utf-8")).hexdigest()[:32]


def usable(trace, kit, own=()):
    """Why TRACE's answer can't be kept, or "". OWN: files the section is expected to write (its own page in briefs/)."""
    if not isinstance(trace, dict):
        return "what it read couldn't be noted"
    if trace.get("ran"):
        return "it started a program: " + str(trace["ran"][0])[:80]
    if trace.get("net"):
        return "it reached for the network: " + str(trace["net"][0])[:60]
    leave, own = passing(kit), tuple(str(p) for p in own)
    wrote = [p for p in trace.get("wrote", []) if not leave(p) and p not in own]
    if wrote:
        return "it wrote " + _short(wrote[0], kit) + (f" and {len(wrote) - 1} more" if len(wrote) > 1 else "")
    return ""


def _short(p, kit):
    kit = str(kit).rstrip(os.sep) + os.sep
    return p[len(kit):] if p.startswith(kit) else p


def _load(kit, mode):
    try:
        got = json.loads((folder(kit) / f"{mode}.json").read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def keep(kit, mode, name, key_, trace, text, code, took):
    """Remember NAME's answer for this run. Returns "" when kept, else why it wasn't."""
    why = usable(trace, kit, own=[pathlib.Path(kit) / "briefs" / f"extra-{name}.txt"])
    d = _load(kit, mode)
    if why:
        if d.pop(name, None) is not None:
            _save(kit, mode, d)
        return why
    state = kit_readtrace.state(trace, skip=passing(kit))
    words = folder(kit) / f"{mode}-{name}.txt"
    try:
        folder(kit).mkdir(parents=True, exist_ok=True)
        if text is None:
            if words.exists():
                words.unlink()
        else:
            kit_save.text(words, text)
        d[name] = {"key": key_, "at": dt.datetime.now().isoformat(timespec="seconds"), "code": code, "took": round(float(took), 3), "words": text is not None,
                   "sum": hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16], "state": state}
        _save(kit, mode, d)
    except OSError as e:
        return f"it couldn't be kept ({e.strerror or type(e).__name__})"
    return ""


def _save(kit, mode, d):
    folder(kit).mkdir(parents=True, exist_ok=True)
    kit_save.text(folder(kit) / f"{mode}.json", json.dumps(d, ensure_ascii=False) + "\n")


def differs(rec, kit=""):
    """The first thing that's no longer as REC found it, in words, or ""."""
    st = rec.get("state") or {}
    for p, was in (st.get("files") or {}).items():
        now = kit_readtrace.mark(p)
        if now != was:
            return _short(p, kit) + (" is new" if was is None else " is gone" if now is None else " changed")
    for p, was in (st.get("folders") or {}).items():
        now = kit_readtrace.names(p)
        if now != was:
            if was is None or now is None:
                return _short(p, kit) + (" is new" if was is None else " is gone")
            a, b = {n: m for n, m in was}, {n: m for n, m in now}
            new, gone = sorted(set(b) - set(a)), sorted(set(a) - set(b))
            what = f"has a new file ({new[0]})" if new else f"lost a file ({gone[0]})" if gone else "has a changed file (" + next(n for n in sorted(a) if a[n] != b.get(n)) + ")"
            return f"{_short(p, kit)}{os.sep} {what}"
    return ""


def kept(kit, mode, name, key_):
    """(record with its "text", "") when NAME's answer may be used again, else (None, why not)."""
    rec = _load(kit, mode).get(name)
    if not isinstance(rec, dict):
        return None, "nothing is kept for it yet"
    if rec.get("key") != key_:
        return None, "the day, the command, its settings or Kit's version changed"
    why = differs(rec, kit)
    if why:
        return None, why
    text = None
    if rec.get("words"):
        try:
            text = (folder(kit) / f"{mode}-{name}.txt").read_text(encoding="utf-8")
        except OSError:
            return None, "its kept answer is gone"
        if hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] != rec.get("sum"):
            return None, "its kept answer was changed by hand"
    return dict(rec, text=text), ""


def forget(kit, mode=None):
    n = 0
    d = folder(kit)
    for p in sorted(d.glob("*")) if d.is_dir() else []:
        if p.is_file() and (mode is None or p.name == f"{mode}.json" or p.name.startswith(f"{mode}-")):
            had = len(_load(kit, p.stem)) if p.suffix == ".json" else 0       # the answers are there; one with no words has no .txt (1.10.2)
            try:
                p.unlink()
                n += had
            except OSError:
                pass
    return n


def table(kit, mode):
    out = []
    for name, rec in sorted(_load(kit, mode).items()):
        why = differs(rec, kit) if isinstance(rec, dict) else "unreadable"
        out.append({"name": name, "at": (rec or {}).get("at", ""), "status": "holds" if not why else "read again next time", "why": why,
                    "files": len(((rec or {}).get("state") or {}).get("files") or {}), "folders": len(((rec or {}).get("state") or {}).get("folders") or {}),
                    "words": bool((rec or {}).get("words"))})
    return out
