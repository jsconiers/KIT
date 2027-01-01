#!/usr/bin/env python3
"""kit_trialoff: a command switched off for a month before it's taken out (kit-commands retire; 1.10.1).

What's switched off is the name you type, never the program: the name on your PATH (a link on a Mac, a .cmd on Windows) leads here
instead, and `kit NAME` asks here first. Whoever types it is told how to get it back, and that it was wanted is counted. Kit's own code
starts its programs by their files, so a name Kit's code uses is refused, and nothing of Kit's stops working.

  state(kit)                  {name: {"since", "until", "tried": [days], "out": day or absent}}
  blocked(name, kit)          its row when the name is switched off or taken off, else None
  start(...), back(...), out(...)     begin a trial, put the name back, take it off for good (its program stays where it is)
  again(kit)                  after an install, which links every name: the ones switched off go off again
  over(kit, today)            the trials whose month is up

Run under a command's name (or as: kit_trialoff.py NAME), it says that name is switched off and ends with 3. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import sys

HERE = pathlib.Path(os.path.realpath(__file__)).parent
sys.path.insert(0, str(HERE))
# What you'd need to get a name back, or to stop or mend Kit: never switched off.
KEEP = {"kit", "todo", "kit-commands", "kit-pause", "kit-update", "kit-undo", "kit-backup", "kit-config", "kit-settings", "kit-permissions", "kit-version"}
WIN = os.name == "nt"


def home_kit():
    return pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


def _file(kit):
    return pathlib.Path(kit) / ".install/state/switched-off.json"


def state(kit):
    try:
        d = json.loads(_file(kit).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return d if isinstance(d, dict) else {}                 # a damaged one raises: what was off isn't forgotten and saved over


def _save(kit, d):
    import kit_save
    _file(kit).parent.mkdir(parents=True, exist_ok=True)
    kit_save.as_json(_file(kit), d, 0o600, indent=1)


def _turn(kit):
    import kit_lock
    return kit_lock.held(pathlib.Path(kit) / ".install/tmp/locks/switched-off.lock", 10, "the list of names switched off")


def blocked(name, kit=None):
    try:
        return state(kit or home_kit()).get(name)
    except (OSError, ValueError):
        return None                                         # a list that can't be read never keeps a command from you


def names_dir(kit):
    return pathlib.Path(kit) / ".install/platform/windows/bin" if WIN else pathlib.Path.home() / ".local/bin"


def _program(kit, name):
    return next((p for p in (pathlib.Path(kit) / ".install/shared/bin" / name, pathlib.Path(kit) / ".install/bin" / name) if p.is_file()), None)


def _ours(kit, at):
    """Whether what holds the name on the PATH is Kit's own: another program of that name is never touched."""
    if WIN:
        try:
            return str(pathlib.Path(kit) / ".install").lower() in at.read_text(encoding="utf-8", errors="replace").lower()
        except OSError:
            return False
    return at.is_symlink() and str(pathlib.Path(kit).resolve() / ".install") in os.path.realpath(at)


def _point(kit, name, on):
    """Lead the name on the PATH to its program (ON) or here. False when the name isn't there, or isn't Kit's."""
    at = names_dir(kit) / (name + (".cmd" if WIN else ""))
    if not (at.exists() or at.is_symlink()) or not _ours(kit, at):
        return False
    to = _program(kit, name) if on else pathlib.Path(kit) / ".install/shared/kit_trialoff.py"
    if to is None:
        return False
    if WIN:
        import kit_save
        py = "py -3" if "py -3" in at.read_text(encoding="utf-8", errors="replace") else "python"
        kit_save.data(at, f'@echo off\r\nsetlocal\r\nset PYTHONUTF8=1\r\n{py} "{to}" {"" if on else name + " "}%*\r\n'.encode("ascii", "replace"))
    else:
        if not on:                                          # a program to run from now on: an update puts it in as a plain file
            os.chmod(str(to), to.stat().st_mode | 0o100)
        new = at.with_name(f".{name}.{os.getpid()}.new")
        os.symlink(str(to), str(new))
        os.replace(str(new), str(at))                       # in one step: the name is never missing
    return True


def start(kit, name, today, days):
    with _turn(kit):
        d = state(kit)
        d[name] = {"since": today.isoformat(), "until": (today + dt.timedelta(days=days)).isoformat(), "tried": []}
        _save(kit, d)
        return _point(kit, name, False)


def back(kit, name):
    with _turn(kit):
        d = state(kit)
        if d.pop(name, None) is not None:
            _save(kit, d)
        return _point(kit, name, True)                      # even when the list doesn't have it: an undo can put the list back and not the name


def out(kit, name, today):
    with _turn(kit):
        d = state(kit)
        d[name]["out"] = today.isoformat()
        _save(kit, d)
        _point(kit, name, False)


def again(kit):
    return [n for n in sorted(state(kit)) if _point(kit, n, False)]


def needed(kit, name, calls, home=None):
    """What would miss the name, in words, or "": CALLS are the files of Kit's own that name it."""
    if name in KEEP:
        return "you'd need it to mend, stop, or put back the rest"
    if calls:
        return "Kit's own code uses it: " + ", ".join(sorted(calls)[:4]) + (", ..." if len(calls) > 4 else "")
    import re
    home = pathlib.Path(home or pathlib.Path.home())
    word = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
    jobs = home / "Library/LaunchAgents"
    for p in (sorted(jobs.glob("*.plist")) if jobs.is_dir() else []) + [home / ".claude/settings.json"]:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if p.suffix == ".json":
            try:
                text = json.dumps(json.loads(text.lstrip("\ufeff")).get("hooks") or {})       # a permission rule names it and doesn't run it
            except (ValueError, AttributeError):
                return f"{p} can't be read, so Kit can't tell whether a hook of yours runs it"
        if word.search(text):
            return f"{p.name} runs it"
    return ""


def over(kit, today):
    return {n: r for n, r in state(kit).items() if "out" not in r and r["until"] <= today.isoformat()}


def say(name, row):
    how = f"Put it back: kit-commands retire back {name} --yes"
    return (f"{name} was taken off on {row['out']}, after its trial. {how}" if "out" in row else
            f"{name} is switched off until {row['until']}, to see whether anyone misses it. {how}")


def tried(kit, name, today):
    """Count that the name was wanted. One that can't be counted is still answered."""
    try:
        with _turn(kit):
            d = state(kit)
            if name in d:
                d[name].setdefault("tried", []).append(today.isoformat())
                d[name]["tried"] = d[name]["tried"][-60:]
                _save(kit, d)
    except (OSError, ValueError, RuntimeError):
        pass


def main(argv):
    kit = home_kit()
    name = pathlib.Path(argv[0]).name
    if name == "kit_trialoff.py":
        if argv[1:] == ["--again"]:
            try:
                off = again(kit)
            except (OSError, ValueError) as e:
                print(f"note: the list of names switched off can't be read ({type(e).__name__}), so every command is on")
                return 0
            if off:
                print("still switched off, as you asked: " + ", ".join(off))
            return 0
        name = argv[1] if len(argv) > 1 else ""
    row = blocked(name, kit)
    if not row:
        print(f"{name or 'kit_trialoff'}: this name isn't switched off in Kit's list, but it leads here. Put it back: kit-commands retire back {name} --yes", file=sys.stderr)
        return 3
    import kit_day
    tried(kit, name, kit_day.today())
    print(say(name, row), file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
