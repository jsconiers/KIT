"""kit_profiles: a named set of settings switched on together, with the day it switches back (1.8.48), for `kit-settings
profile`. Kept in .install/state/settings-profiles.json.

  load(kit)                         {"profiles": {name: {key: value}}, "on": None or {"name", "until", "was", "set", "since"}}
  save(kit, name, values)           checks each value the way the settings page does, then keeps it
  switch_on(kit, name, until)       each setting that differs is changed, and what it was is remembered
  switch_off(kit)                   ([put back], [left alone because you changed it since])
  check(kit, today)                 switches one back when its day has passed; returns what switch_off did, or None

One is on at a time. Only the run settings the page can edit can be in one.
"""
import json
import os
import pathlib

import kit_settings as ks

STATE = ".install/state/settings-profiles.json"


def load(kit):
    try:
        d = json.loads((pathlib.Path(kit) / STATE).read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("profiles"), dict):
            d.setdefault("on", None)
            return d
    except (OSError, ValueError):
        pass
    return {"profiles": {}, "on": None}


def _save(kit, d):
    p = pathlib.Path(kit) / STATE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(p))


def _settings(kit):
    return {s["name"]: s for s in ks.collect(kit) if s["kind"] == "config"}


def _checked(kit, values):
    have = _settings(kit)
    for k, v in values.items():
        s = have.get(k)
        if not s:
            raise ValueError(f"no setting {k} (kit-settings find WORDS)")
        if not s["editable"] or s.get("secret"):
            raise ValueError(f"{k} can't be in a profile")
        try:
            ks.validate(s, v)
        except (ks.Invalid, ks.Refused) as x:
            raise ValueError(f"{k}: {x}")
    return have


def save(kit, name, values):
    if not name or len(name) > 40:
        raise ValueError("a profile needs a short name")
    if not values:
        raise ValueError("which settings? KEY=VALUE KEY=VALUE")
    _checked(kit, values)
    d = load(kit)
    if d["on"] and d["on"]["name"].lower() == name.lower():
        raise ValueError(f"{name} is on: switch it off before changing it")
    key = next((k for k in d["profiles"] if k.lower() == name.lower()), name)
    d["profiles"][key] = values
    _save(kit, d)


def remove(kit, name):
    d = load(kit)
    key = find(d, name)
    if d["on"] and d["on"]["name"] == key:
        raise ValueError(f"{key} is on: switch it off first")
    del d["profiles"][key]
    _save(kit, d)


def find(d, name):
    key = next((k for k in d["profiles"] if k.lower() == (name or "").strip().lower()), None)
    if not key:
        raise ValueError(f"no profile {name!r}" + (f" ({', '.join(d['profiles'])})" if d["profiles"] else ""))
    return key


def switch_on(kit, name, until, today):
    d = load(kit)
    key = find(d, name)
    if d["on"]:
        raise ValueError(f"{d['on']['name']} is on: switch it off first (kit-settings profile off)")
    if until and until < today:
        raise ValueError("that day has passed")
    have = _checked(kit, d["profiles"][key])
    was = {k: have[k]["value"] for k, v in d["profiles"][key].items() if have[k]["value"] != v}
    d["on"] = {"name": key, "until": until, "since": today, "was": was, "set": {k: d["profiles"][key][k] for k in was}}
    _save(kit, d)                                 # first: whatever happens next, what they were is known
    for k in was:
        ks.apply_edit(kit, have[k]["id"], d["profiles"][key][k], rebuild=False)
    return list(was)


def switch_off(kit):
    d = load(kit)
    if not d["on"]:
        raise ValueError("no profile is on")
    have, back, kept = _settings(kit), [], []
    for k, old in d["on"]["was"].items():
        s = have.get(k)
        if s and s["value"] == d["on"]["set"][k]:
            ks.apply_edit(kit, s["id"], old, rebuild=False)
            back.append(k)
        elif s and s["value"] != old:
            kept.append(k)
    d["on"] = None
    _save(kit, d)
    return back, kept


def check(kit, today):
    on = load(kit)["on"]
    if not on or not on.get("until") or on["until"] >= today:
        return None
    return (on["name"],) + switch_off(kit)
