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
        on = [p.read_text().strip() for p in pathlib.Path("/sys/class/power_supply").glob("*/online")]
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
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"waiting": d}, indent=1) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(p))


def wait(kit, name, cmd):
    if not saver(kit) or not on_battery():
        return False
    d = waiting(kit)
    d.setdefault(name, {"since": dt.datetime.now().isoformat(timespec="seconds"), "cmd": cmd})
    try:
        _save(kit, d)
    except OSError:
        pass
    return True


def done(kit, name):
    d = waiting(kit)
    if d.pop(name, None) is not None:
        try:
            _save(kit, d)
        except OSError:
            pass
