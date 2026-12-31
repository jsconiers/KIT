"""kit_watched: whether you're here to say yes (1.10). A form that reads across every desk, or changes what Kit remembers, asks this first,
so it holds whatever the allow rules say.

  nobody(cwd=None)      "" in a session or a terminal of yours, else what this is instead, in words: a texted question, a run nobody is
                        watching, a folder protected for work (protect_folder), or one where that can't be told

What it can't tell: a session you've walked away from. Claude Code's own ask rules are what stops that. Standard library only.
"""
import json
import os
import pathlib

import kit_closed

RULE = "Read(~/Claude/Agents/kit/briefs/**)"               # one of protect_folder's rules: a folder with it keeps your own records out


def nobody(cwd=None):
    import kit_undo
    if os.environ.get("KIT_LIBRARY_SAFE") == "1" or "text" in kit_closed.held():
        return "a texted question"
    if kit_undo.scheduled() or os.environ.get("KIT_RUN_ID") or os.environ.get("KIT_UNATTENDED"):
        return "a run nobody is watching"
    here = pathlib.Path(cwd or os.getcwd()).resolve()
    for d in [here] + list(here.parents):
        try:
            told = json.loads((d / ".claude/settings.local.json").read_text(encoding="utf-8-sig"))
            if RULE in (told.get("permissions") or {}).get("deny", []):
                return "a folder protected for work"
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError, AttributeError, TypeError):
            return f"a folder that may be protected for work ({d.name}/.claude/settings.local.json can't be read)"
    return ""
