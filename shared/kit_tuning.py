#!/usr/bin/env python3
"""kit_tuning: brief tuning from the phone (1.8.29). Standard library only.

You reply to the morning text with what you skipped or wanted more of ("Kit, skip upkeep", "less trading", "more
calendar"); text-back calls record(), and Kit keeps the tally (.install/state/brief-tuning.jsonl, owner-only). Once a
month, proposals() turns what you said three times or more (TUNING_MIN) in the last 30 days into proposed changes to
the brief's sections; nothing changes until you say yes (kit-tuning yes P1), and what you said yes to goes into every
brief's prompt as a short instruction (briefs/brief-tuning.txt, added the way the quiet-day instruction is). Undo one
with kit-tuning drop SECTION. Only section names and counts are kept, never the brief's content.
"""
import datetime as dt
import json
import os
import pathlib
import re
import time

VERBS = {"skip": "skip", "skipped": "skip", "drop": "skip", "less": "less", "shorter": "less", "more": "more",
         "longer": "more"}
CORE = ["Calendar", "Meetings today", "To-dos", "Waiting on others", "Mail", "Dates", "Renewals", "Alerts",
        "Health", "Commitments", "Meeting actions", "Trading", "Market", "Weather"]


def kit_dir():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


def paths():
    k = kit_dir()
    return {"tally": k / ".install/state/brief-tuning.jsonl", "state": k / ".install/state/brief-tuning.json",
            "prompt": k / "briefs/brief-tuning.txt", "briefs": k / "briefs"}


def setting(key, default):
    try:
        import kit_texts
        return kit_texts.setting(key, default)
    except ImportError:
        return os.environ.get(key, default)


def _write(path, text, private=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def known_sections():
    """The brief's sections: Kit's core ones and the title (first line) of each extra section written lately."""
    titles = list(CORE)
    for p in sorted(paths()["briefs"].glob("extra-*.txt")):
        try:
            first = p.read_text(encoding="utf-8", errors="replace").strip().splitlines()[0]
        except (OSError, IndexError):
            continue
        t = re.sub(r"^[#\s*]+|[:*\s]+$", "", first).strip()
        if t and t not in titles:
            titles.append(t)
    return titles


def resolve(words):
    """The section a few words name: a known section whose title holds them all, else the words as said."""
    said = " ".join(str(words).split()).strip(" .!?")
    key = set(re.findall(r"[a-z0-9]+", said.lower()))
    if not key:
        return ""
    for t in known_sections():
        if key <= set(re.findall(r"[a-z0-9]+", t.lower())):
            return t
    return said[:60]


def load_tally():
    out = []
    try:
        for line in paths()["tally"].read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("section") and r.get("verb") in ("skip", "less", "more"):
                out.append(r)
    except OSError:
        pass
    return out


def record(verb, words, now=None):
    """Note one reply; returns the text-back answer."""
    verb = VERBS.get(str(verb).lower())
    section = resolve(words)
    if not verb or not section:
        return "Tell me the section, like: skip upkeep, less trading, more calendar."
    t = int(now or time.time())
    rows = [r for r in load_tally() if r.get("t", 0) >= t - 120 * 86400] + [{"t": t, "verb": verb, "section": section}]
    _write(paths()["tally"], "".join(json.dumps(r) + "\n" for r in rows))
    n = sum(1 for r in rows if r["section"] == section and r["verb"] == verb and r["t"] >= t - 30 * 86400)
    word = {"skip": "skipped", "less": "less of", "more": "more of"}[verb]
    return (f"Noted: {word} {section} ({n} time{'s' if n != 1 else ''} in 30 days). Once a month I'll propose "
            "changes to the brief for your yes.")


def load_state():
    try:
        st = json.loads(paths()["state"].read_text(encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(st):
    _write(paths()["state"], json.dumps(st, indent=1) + "\n")


def proposals(now=None, write=False):
    """[{"id", "section", "change", "why"}] from the last 30 days' tally, leaving out what's already accepted."""
    t = now or time.time()
    try:
        least = max(2, int(setting("TUNING_MIN", "3")))
    except ValueError:
        least = 3
    st = load_state()
    accepted = {(a["section"], a["change"]) for a in st.get("accepted", [])}
    counts = {}
    for r in load_tally():
        if r.get("t", 0) >= t - 30 * 86400:
            counts.setdefault(r["section"], {"skip": 0, "less": 0, "more": 0})[r["verb"]] += 1
    out = []
    for section, c in sorted(counts.items()):
        down, up = c["skip"] + c["less"], c["more"]
        if down >= least and down > up:
            change = "leave out" if c["skip"] >= least and c["skip"] >= c["less"] else "one line"
            why = (f"skipped {c['skip']} time{'s' if c['skip'] != 1 else ''}" if c["skip"] else "") + \
                  (", " if c["skip"] and c["less"] else "") + (f"less {c['less']} time{'s' if c['less'] != 1 else ''}"
                                                                if c["less"] else "")
        elif up >= least and up > down:
            change, why = "more detail", f"more {up} times"
        else:
            continue
        if (section, change) not in accepted:
            out.append({"section": section, "change": change, "why": why})
    for i, p in enumerate(out, 1):
        p["id"] = f"P{i}"
    if write:
        st["proposed"] = {"month": dt.date.fromtimestamp(t).strftime("%Y-%m"), "items": out}
        _write(paths()["state"], json.dumps(st, indent=1) + "\n")
    return out


def accept(pid):
    st = load_state()
    items = (st.get("proposed") or {}).get("items") or []
    hit = next((p for p in items if p["id"].lower() == str(pid).lower()), None)
    if not hit:
        raise KeyError(f"no proposal {pid} (kit-tuning shows them)")
    acc = [a for a in st.get("accepted", []) if a["section"] != hit["section"]]
    acc.append({"section": hit["section"], "change": hit["change"], "since": dt.date.today().isoformat()})
    st["accepted"] = acc
    st["proposed"]["items"] = [p for p in items if p is not hit]
    _write(paths()["state"], json.dumps(st, indent=1) + "\n")
    write_prompt(st)
    return hit


def drop(section):
    st = load_state()
    name = resolve(section)
    before = len(st.get("accepted", []))
    st["accepted"] = [a for a in st.get("accepted", []) if a["section"].lower() != name.lower()]
    _write(paths()["state"], json.dumps(st, indent=1) + "\n")
    write_prompt(st)
    return before != len(st["accepted"]), name


def write_prompt(st=None):
    """briefs/brief-tuning.txt: what you said yes to, as an instruction for the brief's prompt (gone when none)."""
    st = st if st is not None else load_state()
    acc = st.get("accepted", [])
    p = paths()["prompt"]
    if not acc:
        try:
            p.unlink()
        except OSError:
            pass
        return ""
    lines = ["Brief tuning (the owner said yes to these changes to the brief's sections; kit-tuning):"]
    for a in acc:
        lines.append({"leave out": f"- Leave out \"{a['section']}\" unless something in it needs him today.",
                      "one line": f"- Keep \"{a['section']}\" to one line.",
                      "more detail": f"- Give \"{a['section']}\" more detail than usual."}[a["change"]])
    text = "\n".join(lines) + "\n"
    _write(p, text, private=False)
    return text
