"""kit_inspect: where each of Kit's settings comes from (kit-config inspect, 1.8.42). For every setting Kit knows that
isn't a credential: the value it actually uses and where that came from (the config file, an environment, or the
default), in each place Kit runs: the scheduled runs, your terminal, and Claude Code; and where those would
disagree. Read only: nothing is changed, and no credential is read or printed (a credential's key is left out, and a
value that looks like one is masked).

  inspect(kit, home=None, environ=None, user_env=None) -> dict
      {"settings": [...], "disagree": [...], "in_env": [...], "unknown": [...], "counts": {...}}

How each place reads a setting (the same rules Kit's runners follow):
  the scheduled runs, macOS   run.sh sources the config file after launchd has set the job's own environment (its
                              plist's EnvironmentVariables), so a line in the config file wins, even an empty one
                              (which means the default); a key the file doesn't have keeps the job's value
  the scheduled runs, Windows run.ps1 reads the config file itself, and Kit's Python commands it starts read your
                              Windows user environment first, so a user environment variable wins for them but not
                              for run.ps1: the inspector shows that as a disagreement of its own
  your terminal               Kit's commands read the environment first, then the config file: the environment your
                              shell's startup files export (~/.zshenv, ~/.zprofile, ~/.zshrc, ~/.bash_profile,
                              ~/.bashrc, ~/.profile), or this terminal's own when the inspector runs in one
  Claude Code                 the same, with the "env" in ~/.claude/settings.json (and the Kit folder's
                              .claude/settings.json and settings.local.json) first; this one's own environment when
                              the inspector runs inside Claude Code
A value that's empty counts as not set, and then the next place in line decides; with nothing set, the command's own
default applies (the config.example value, as shipped).
"""
import json
import os
import pathlib
import plistlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit_settings as ks  # noqa: E402
import kit_logs

STARTUP = (".zshenv", ".zprofile", ".zshrc", ".bash_profile", ".bashrc", ".profile")
EXPORT = re.compile(r"""^\s*export\s+([A-Z_][A-Z0-9_]*)=(.*?)\s*(?:#.*)?$""")
PLACES = ("scheduled", "terminal", "claude")
LABEL = {"scheduled": "the scheduled runs", "terminal": "your terminal", "claude": "Claude Code",
         "runner": "run.ps1 itself"}


def schema_keys(kit):
    """([the settings Kit knows], [the patterns a setting may match]): Kit's own and this Kit's private additions in
    .install/schema.d (kit_schema.config_schema), as the health check reads them. A key that matches a pattern
    (ALLOW_TOOLS_<RUN>, say) is a setting too."""
    try:
        import kit_schema
        schema, _bad = kit_schema.config_schema(kit)
    except Exception:            # the schema module can't be read: Kit's own file, with no private additions
        kit_logs.note()
        schema = {}
        for p in (pathlib.Path(kit) / ".install/shared/schema/config.schema.json", HERE / "schema/config.schema.json"):
            try:
                schema = json.loads(p.read_text(encoding="utf-8"))
                break
            except (OSError, ValueError):
                continue
    pats = []
    for pat in (schema.get("patternProperties") or {}):
        try:
            pats.append(re.compile(pat))
        except re.error:
            continue
    return list(schema.get("properties") or {}), pats


def _unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return v


def launchd_env(home):
    """{KEY: (value, job)} from Kit's launchd jobs (~/Library/LaunchAgents/com.*.kit.*.plist)."""
    out = {}
    folder = pathlib.Path(home) / "Library/LaunchAgents"
    for p in sorted(folder.glob("com.*.kit.*.plist")) if folder.is_dir() else []:
        try:
            with open(p, "rb") as f:
                data = plistlib.load(f)
        except (OSError, ValueError, plistlib.InvalidFileException):
            continue
        job = str(data.get("Label") or p.stem).split(".kit.")[-1]
        for k, v in (data.get("EnvironmentVariables") or {}).items():
            out.setdefault(str(k), (str(v), f"the {job} job's launchd environment"))
    return out


def windows_user_env():
    """{KEY: value} of the Windows user environment (HKCU\\Environment), or {} elsewhere."""
    if os.name != "nt":
        return {}
    try:
        import winreg
        out = {}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            i = 0
            while True:
                try:
                    name, value, _t = winreg.EnumValue(key, i)
                except OSError:
                    break
                out[str(name)] = str(value)
                i += 1
        return out
    except (ImportError, OSError):
        return {}


def shell_exports(home):
    """{KEY: (value, file)}: what a new terminal's startup files export (the last one wins, as the shell does)."""
    out = {}
    for name in STARTUP:
        p = pathlib.Path(home) / name
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for ln in lines:
            m = EXPORT.match(ln)
            if m:
                out[m.group(1)] = (_unquote(m.group(2)), f"exported in ~/{name}")
    return out


def claude_env(home, kit):
    out = {}
    for p, label in ((pathlib.Path(home) / ".claude/settings.json", "~/.claude/settings.json"),
                     (pathlib.Path(kit) / ".claude/settings.json", "the Kit folder's .claude/settings.json"),
                     (pathlib.Path(kit) / ".claude/settings.local.json", "the Kit folder's .claude/settings.local.json")):
        try:
            env = json.loads(p.read_text(encoding="utf-8")).get("env") or {}
        except (OSError, ValueError, AttributeError):
            continue
        for k, v in env.items() if isinstance(env, dict) else []:
            out[str(k)] = (str(v), f"the env in {label}")
    return out


def _pick(*sources):
    """The first source with a non-empty value: (value, where), or None."""
    for s in sources:
        if s and str(s[0]).strip() != "":
            return str(s[0]), s[1]
    return None


def inspect(kit, home=None, environ=None, user_env=None):
    kit = pathlib.Path(kit)
    home = pathlib.Path(home or pathlib.Path.home())
    environ = dict(os.environ if environ is None else environ)
    windows = os.name == "nt" if user_env is None else True
    user_env = windows_user_env() if user_env is None else dict(user_env)
    keys, pats = schema_keys(kit)
    props = set(keys)

    def known_key(k):
        return k in props or any(p.match(k) for p in pats)
    cat = ks.config_catalog(kit)
    entries = {}
    for key, val, line in ks.config_entries(kit):
        entries[key] = (val, f"the config file, line {line}")
    in_claude = bool(environ.get("CLAUDECODE"))
    jobs = launchd_env(home)
    shell = shell_exports(home)
    if not in_claude:                                  # this terminal: its own environment is the truest answer
        shell = {k: (v, "this terminal's environment") for k, v in environ.items() if known_key(k)}
    claude = claude_env(home, kit)
    if in_claude:
        for k, v in environ.items():
            if known_key(k) and k not in claude:
                claude[k] = (v, "Claude Code's environment here")
    # A key that matches a pattern (ALLOW_TOOLS_<RUN>) is a setting where it's set: in the file or an environment.
    sources = set(entries) | set(jobs) | set(shell) | set(claude) | (set(user_env) if windows else set())
    keys = keys + sorted(k for k in sources if k not in props and any(p.match(k) for p in pats))
    rows, disagree, in_env = [], [], []
    for key in keys:
        if ks.secret_key(key):
            continue
        conf = entries.get(key)
        default = cat.get(key, {}).get("default", "")
        dflt = (default, "the default" + (f" ({default})" if default else ""))
        if windows:
            sched = _pick(conf) or dflt
            runner = sched
            py = _pick((user_env.get(key), "your Windows user environment") if key in user_env else None,
                       conf) or dflt
            places = {"scheduled": py, "runner": runner}
        else:
            if conf is not None:                       # sourced after the job's environment: the file decides
                sched = _pick(conf) or dflt
            else:
                sched = _pick(jobs.get(key)) or dflt
            places = {"scheduled": sched}
        places["terminal"] = _pick(shell.get(key), conf) or dflt
        places["claude"] = _pick(claude.get(key), conf) or dflt
        shown = {p: (_mask(v), w) for p, (v, w) in places.items()}
        values = {v.strip() for v, _w in places.values()}
        row = {"key": key, "places": shown, "config": None if conf is None else _mask(conf[0]),
               "default": _mask(default), "description": cat.get(key, {}).get("desc", ""),
               "disagree": len(values) > 1}
        rows.append(row)
        if row["disagree"]:
            disagree.append(row)
        envs = [w for p, (v, w) in places.items() if "environment" in w or "env in" in w or "exported" in w]
        if envs:
            in_env.append(row)
    unknown = [(k, w) for k, (v, w) in entries.items() if not known_key(k) and not ks.secret_key(k)]
    return {"settings": rows, "disagree": disagree, "in_env": in_env, "unknown": unknown,
            "counts": {"settings": len(rows), "config": sum(1 for r in rows if r["config"] not in (None, "")),
                       "environment": len(in_env), "disagree": len(disagree)},
            "windows": windows, "inside_claude_code": in_claude}


def _mask(v):
    v = "" if v is None else str(v)
    return ks.MASK if v and ks.looks_secret(v) else v


def render(rep, keys=None, every=False):
    c = rep["counts"]
    out = [f"kit-config inspect: {c['settings']} settings Kit knows (credentials left out); {c['config']} set in the "
           f"config file, {c['environment']} set in an environment, the rest at their defaults."]

    def block(row):
        lines = [f"  {row['key']}"]
        order = ["scheduled", "runner", "terminal", "claude"] if "runner" in row["places"] else list(PLACES)
        for p in order:
            v, w = row["places"][p]
            lines.append(f"    {LABEL[p]:<20} {v if v != '' else '(empty)':<28} {w}")
        return lines
    if keys:
        want = {k.upper() for k in keys}
        found = [r for r in rep["settings"] if r["key"] in want]
        for r in found:
            out += block(r)
            if r["description"]:
                out.append(f"    {r['description']}")
        for k in sorted(want - {r["key"] for r in found}):
            out.append(f"  {k}: " + ("a credential, left out" if ks.secret_key(k) else "not a setting Kit knows"))
        return "\n".join(out)
    if rep["disagree"]:
        out.append(f"Where the scheduled runs, your terminal, and Claude Code would disagree ({len(rep['disagree'])}):")
        for r in rep["disagree"]:
            out += block(r)
    else:
        out.append("The scheduled runs, your terminal, and Claude Code agree on every setting.")
    quiet_env = [r for r in rep["in_env"] if not r["disagree"]]
    if quiet_env:
        out.append(f"Set in an environment, though they agree ({len(quiet_env)}):")
        for r in quiet_env:
            wheres = sorted({w for v, w in r["places"].values() if "environment" in w or "env in" in w
                             or "exported" in w})
            out.append(f"  {r['key']}: {'; '.join(wheres)}")
    if rep["unknown"]:
        out.append(f"Lines in the config file that aren't a setting Kit knows ({len(rep['unknown'])}; a typo, or an old "
                   "one?):")
        for k, w in rep["unknown"]:
            out.append(f"  {k} ({w.replace('the config file, ', '')})")
    if every:
        out.append("Every setting:")
        for r in rep["settings"]:
            v, w = r["places"]["terminal"]
            out.append(f"  {r['key']:<32} {v if v != '' else '(empty)':<24} {w}"
                       + ("  [disagree]" if r["disagree"] else ""))
    out.append("kit-config inspect KEY... shows one setting in each place; --all lists every one; --json.")
    return "\n".join(out)
