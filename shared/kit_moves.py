"""kit_moves: a record moves only when you're there (1.9.9).

An update sometimes changes where a record is kept. 1.9.8 moved what a renewal costs out of a list a chat can read and into the
closed money/ folder, and it did that the first time any command read the list, a scheduled run included. A move like that is shown
now, and it waits: a command you run in a session says what would move, where to, and how to say yes; a scheduled run leaves the
record where it is and goes on working with it there. Nothing moves until you've said so.

  here()                     whether you're there: this isn't a scheduled run
  due(kit, key, where="session", days=None)
                             whether to say it now: once a day in a session and once a week in a brief, so no command says it twice
                             running. Asking counts as having said it
  agree(kit, key, what)      your yes, noted with its day and what moved (a sentence that counts and names, never an amount)
  state(kit)                 {key: {"agreed": day, "what": words, "said": {"session": day, "brief": day}}}

A module with a move of its own tells from the record itself whether it still waits (kit_amounts.moves counts the amounts a list
still carries), shows it when due(), offers a `move --yes` that does it and calls agree(), and answers waiting_moves(kit) for
`kit-update --moves` (add its name to MOVERS there). The note is .install/state/moves.json, yours alone. Standard library only.
"""
import json
import os
import pathlib

import kit_day
import kit_save


def _file(kit):
    return pathlib.Path(kit) / ".install" / "state" / "moves.json"


def state(kit):
    try:
        got = json.loads(_file(kit).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def _save(kit, got):
    try:
        _file(kit).parent.mkdir(parents=True, exist_ok=True)
        kit_save.text(_file(kit), json.dumps(got, indent=1) + "\n", 0o600)
        return True
    except OSError:
        return False


def here():
    return not (os.environ.get("KIT_SCHEDULED") or ".kit." in os.environ.get("XPC_SERVICE_NAME", ""))


def due(kit, key, where="session", days=None):
    days = (1 if where == "session" else 7) if days is None else days
    got = state(kit)
    row = got.setdefault(key, {})
    last, today = (row.get("said") or {}).get(where), kit_day.today()
    try:
        if last and 0 <= (today - kit_day.dt.date.fromisoformat(last)).days < days:
            return False
    except (TypeError, ValueError):
        pass
    row.setdefault("said", {})[where] = today.isoformat()
    _save(kit, got)
    return True


def agree(kit, key, what):
    got = state(kit)
    got[key] = dict(got.get(key) or {}, agreed=kit_day.today().isoformat(), what=what)
    return _save(kit, got)
