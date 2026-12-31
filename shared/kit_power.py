"""kit_power: on battery, Kit's own optional heavy work waits (1.8.48; POWER_SAVER, on unless it says off).

  on_battery()            True, False, or None when it can't be told (a desktop: False)
  wait(kit, name, cmd)    True when a scheduled job should stand down now: it's noted as waiting, with the command that does
                          it. A command you run yourself never asks
  waiting(kit)            {name: {"since", "cmd"}}
  done(kit, name)         it ran: no longer waiting
"""
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
import kit_save

STATE = ".install/state/power.json"


def on_battery():
    said = os.environ.get("KIT_POWER", "").lower()           # for tests, and to say so yourself
    if said in ("battery", "ac"):
        return said == "battery"
    try:
        if sys.platform == "darwin":
            r = subprocess.run(["/usr/bin/pmset", "-g", "batt"], capture_output=True, text=True, timeout=10)
            return "'Battery Power'" in r.stdout if r.returncode == 0 else None
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                            ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]
            s = Status()
            if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
                return None
            return None if s.ac == 255 else s.ac == 0
        on = [p.read_text(encoding="utf-8").strip() for p in pathlib.Path("/sys/class/power_supply").glob("*/online")]
        return "1" not in on if on else False
    except (OSError, subprocess.SubprocessError, AttributeError):
        return None


def saver(kit):
    if os.environ.get("POWER_SAVER"):
        return os.environ["POWER_SAVER"].lower() != "off"
    try:
        text = (pathlib.Path(kit) / ".install/shared/morning/config").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return True
    m = re.search(r'^\s*POWER_SAVER="?([^"\n]*)"?', text, re.M)
    return not m or m.group(1).strip().lower() != "off"


def waiting(kit):
    try:
        d = json.loads((pathlib.Path(kit) / STATE).read_text(encoding="utf-8"))
        return {str(k): v for k, v in d["waiting"].items() if isinstance(v, dict) and isinstance(v.get("cmd"), list)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _save(kit, d):
    p = pathlib.Path(kit) / STATE
    p.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(p, json.dumps({"waiting": d}, indent=1) + "\n")


def _change(kit, change):
    """The list read, changed, and saved, one program at a time (1.10): two jobs due in the same minute each saved the list without
    the other. A lock that can't be had in a few seconds doesn't stop the job."""
    import kit_ledger
    path = pathlib.Path(kit) / STATE
    held = kit_ledger.locked(path, kit=pathlib.Path(kit), desk="power", wait=5)
    try:
        held.__enter__()
    except (OSError, kit_ledger.LedgerError):
        held = None
    try:
        d = waiting(kit)
        if change(d):
            _save(kit, d)
    except OSError:
        pass
    finally:
        if held is not None:
            held.__exit__(None, None, None)


def wait(kit, name, cmd):
    if not saver(kit) or not on_battery():
        return False
    _change(kit, lambda d: d.setdefault(name, {"since": dt.datetime.now().isoformat(timespec="seconds"), "cmd": cmd}) and True)
    return True


def done(kit, name):
    if name in waiting(kit):
        _change(kit, lambda d: d.pop(name, None) is not None)
