"""kit_settings_changed: what you've changed from the defaults, since when, and why; and the settings that no longer do anything
(1.9.7), for `kit-settings changed`. The settings page marks a changed setting; this says the rest.

  rows(kit, today=None)     each run setting that isn't as Kit ships it: {"name", "value" (hidden for a credential), "default",
                            "since", "how", "why", "area", "line"}. SINCE is the day the settings page or a profile changed it, when
                            that's on record; else the day Kit first saw that value ("" for a value already there when Kit began
                            noting them: HOW then says "before DAY"). WHY is, in this order: what you said with `kit-settings why`, a
                            profile that's on and set it, and the note after the value on its line of the config
  dead(kit, where=None)     the settings on a line of the config that nothing reads: {"name", "line", "why"}. A name counts as read
                            when one of Kit's programs has it whole, or builds it from its start (RUN_WINDOW_ and a run's name).
                            Left out: a line that starts "export" (every program a run starts gets it), and a name another
                            program is known by (a proxy, a key, the language)
  why(kit, key, text)       keep a reason ("" takes it away); kept beside the settings, never in the config
  seen(kit)                 what Kit has noted: {KEY: {"mark", "since", "first"}}

What Kit has seen is in .install/state/settings-seen.json: a mark of each value (never the value), the day it was first seen, and
your reasons. Only names, days and reasons are kept. Standard library only.
"""
import hashlib
import pathlib
import re

import kit_read
import kit_runconfig
import kit_save
import kit_settings
import kit_day

STATE = ".install/state/settings-seen.json"
OTHERS = re.compile(r"^(?:PATH|HOME|LANG|LC_\w+|TZ|TMPDIR|SHELL|USER|\w*_PROXY|ANTHROPIC_\w+|CLAUDE_\w+|OPENAI_\w+|AWS_\w+|AZURE_\w+|GOOGLE_\w+|PYTHON\w+|NODE_\w+|SSL_\w+|REQUESTS_\w+)$", re.I)
LOG_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2}) \d\d:\d\d:\d\d \S+ ([A-Z][A-Z0-9_]*)(?: \([^)]*\))?: .* -> .*; (.*)$")


def _mark(value):
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]


def seen(kit):
    d = kit_read.data(pathlib.Path(kit) / STATE, {}, what="so when each setting changed starts again from today", kit=kit)
    d.setdefault("keys", {})
    d.setdefault("why", {})
    return d


def _keep(kit, d):
    p = pathlib.Path(kit) / STATE
    kit_read.keep(p, kit)
    kit_save.as_json(p, d, 0o600)


def _notes(kit):
    """{KEY: the note after its value on its line}: `QUIET_HOURS="21:00-07:00"   # the baby` gives "the baby"."""
    out = {}
    text = kit_read.text_file(kit_runconfig.path(kit)).data or ""
    for line in text.lstrip("\ufeff").splitlines():
        m = kit_runconfig.LINE.match(line)
        if not m:
            continue
        raw = m.group(2).strip()
        if raw[:1] in ("\"", "'"):
            end = raw.find(raw[0], 1)
            rest = raw[end + 1:] if end > 0 else ""
        else:
            rest = raw[len(re.split(r"\s+#", raw, maxsplit=1)[0]):] if not raw.startswith("#") else raw
        note = rest.strip().lstrip("#").strip()
        out[m.group(1)] = note[:200]
    return out


def _page_edits(kit):
    """{KEY: the last day the settings page wrote it}, from its log."""
    out = {}
    text = kit_read.text_file(kit_settings.log_path(kit)).data or ""
    for line in text.splitlines():
        m = LOG_LINE.match(line)
        if m and not m.group(3).lower().startswith(("refused", "not ", "failed")):
            out[m.group(2)] = m.group(1)
    return out


def rows(kit, today=None):
    kit = pathlib.Path(kit)
    today = (today or kit_day.today()).isoformat()
    state = seen(kit)
    began = state.setdefault("began", today)
    first_time = not state["keys"]
    notes, edits = _notes(kit), _page_edits(kit)
    try:
        import kit_profiles
        on = kit_profiles.load(kit).get("on") or {}
    except ImportError:
        on = {}
    by_profile = set((on.get("set") or {}).keys()) if isinstance(on.get("set"), dict) else set(on.get("set") or [])
    out, live = [], set()
    gone = {d["name"] for d in dead(kit)}     # a setting nothing reads isn't a change to anything: it's listed with those
    for s in kit_settings.config_settings(kit):
        if s["status"] != "set" or s["name"] in gone:
            continue
        live.add(s["name"])
        mark = _mark(s["raw"])
        was = state["keys"].get(s["name"]) or {}
        if was.get("mark") != mark:
            was = {"mark": mark, "since": "" if first_time else today, "first": today}
            state["keys"][s["name"]] = was
        since, how = was.get("since") or "", ""
        if edits.get(s["name"]) and (not since or edits[s["name"]] >= since):
            since, how = edits[s["name"]], "the settings page"
        theirs = s["name"] in by_profile and (not isinstance(on["set"], dict) or on["set"][s["name"]] == s["value"])      # not one you set since (1.10.2)
        if theirs:
            since, how = str(on.get("since") or since)[:10], f"the {on.get('name')} profile" + (f", until {on['until']}" if on.get("until") else "")
        if not since:
            how = f"before {began}, when Kit began noting changes"
        why_ = state["why"].get(s["name"]) or (f"the {on.get('name')} profile is on" if theirs else "") or notes.get(s["name"], "")
        out.append({"name": s["name"], "value": kit_settings.MASK if s["secret"] else kit_settings.mask_text(s["raw"]), "default": None if s["secret"] else s.get("default"),
                    "since": since, "how": how, "why": why_, "area": s["area"], "line": s["line"]})
    for k in [k for k in state["keys"] if k not in live]:      # back at its default, or gone from the file: its next change starts afresh
        del state["keys"][k]
    _keep(kit, state)
    return sorted(out, key=lambda r: (r["since"] or "0", r["name"]), reverse=True)


def why(kit, key, text):
    state = seen(kit)
    text = " ".join(str(text or "").split())[:300]
    if text:
        state["why"][key] = text
    else:
        state["why"].pop(key, None)
    _keep(kit, state)
    return text


def _programs(where):
    """Every file of Kit's own that could read a setting: its shared code, its commands, the runners, and the desks kept apart."""
    out = []
    for top in where:
        top = pathlib.Path(top)
        if top.is_file():
            out.append(top)
        elif top.is_dir():
            out += [p for p in sorted(top.rglob("*")) if p.is_file() and p.suffix not in (".pyc", ".png", ".jpg", ".icns", ".db", ".zip", ".example", ".md", ".json")
                    and "__pycache__" not in p.parts and p.stat().st_size < 600_000]
    return out


def dead(kit, where=None):
    kit = pathlib.Path(kit)
    here = pathlib.Path(__file__).resolve().parent
    where = where or [here, here.parent / "platform", here.parent / "bin", kit / ".install/brief.d", kit / ".install/wrap.d", kit / ".install/textback.d"]
    cat = kit_settings.config_catalog(kit)
    lines = (kit_read.text_file(kit_runconfig.path(kit)).data or "").lstrip("\ufeff").splitlines()
    # A line that starts "export" hands its value to every program a run starts, and a name another program is known by (a proxy, a
    # key, the language) is that program's: Kit can't say nothing reads those, so it doesn't.
    asked = [(k, n) for k, _v, n in kit_settings.config_entries(kit) if k not in cat and not OTHERS.match(k)
             and not (0 < n <= len(lines) and lines[n - 1].lstrip().startswith("export "))]
    if not asked:
        return []
    names = sorted({k for k, _n in asked})
    whole = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(map(re.escape, names)) + r")(?![A-Za-z0-9_])")
    starts = {}
    for k in names:
        parts = k.split("_")
        for i in range(1, len(parts)):
            pre = "_".join(parts[:i]) + "_"
            if len(pre) >= 4:
                starts.setdefault(pre, set()).add(k)
    built = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(map(re.escape, sorted(starts, key=len, reverse=True))) + r")(?=[{$\"'+ ])") if starts else None
    read = set()
    for p in _programs(where):
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        read |= set(whole.findall(text))
        if built:
            for pre in set(built.findall(text)):
                read |= starts[pre]
        if len(read) == len(names):
            break
    last = {}
    for k, n in asked:
        last[k] = n
    return [{"name": k, "line": last[k], "why": "nothing of Kit's reads it: a setting from an older Kit, a name spelled another way, or a note to yourself"} for k in names if k not in read]
