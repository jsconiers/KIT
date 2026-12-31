"""kit_textrules: kit-textback's second part (1.9.13): what a text asks for, and whether it may.

  understand(rest, commands, plugins)   (what to run, its words) for the text after "Kit", or None for a question
  propose(kind, args, summary)          a change waits here for its code: SUMMARY, and the "kit yes CODE" that goes ahead with it
  cmd_yes, cmd_no                       "kit yes CODE" runs what waits, once; "kit no" drops it

A text that would change something outside Kit's own notes (your calendar, a Mail draft, a costly job) gets a short code back; nothing
happens until you text "kit yes CODE". Codes are random, work once, and last PENDING_MINUTES. Plug-ins add their own kinds through ACTIONS.
"""
import json
import re
import time

import kit_save  # a whole file in one step (1.9.8)
import kit_textbase as base

PHRASES = [(re.compile(r"^(what'?s|whats) (on )?(for )?today\b|^my day\b", re.I), "today"),
           (re.compile(r"^(what'?s|whats) (on )?(for )?tomorrow\b", re.I), "tomorrow"),
           (re.compile(r"^(what'?s|whats) (on )?(for )?(this|my) week\b|^my week\b", re.I), "week")]
PENDING_MINUTES = 15
CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def pending_load():
    """The codes still good. A list that can't be read is said in the log and kept beside the new one, as the state is (1.9.12)."""
    import kit_read
    r = kit_read.json_file(base.PENDING, {})
    if r.unreadable:
        kept = None if base.DRY else kit_read.keep(base.PENDING, base.KIT)
        base.log(f"the list of waiting codes can't be read ({r.why}), so no code from before now works" + (f"; it's kept as {kept.name}" if kept else ""))
    return {k: v for k, v in r.data.items() if isinstance(v, dict) and v.get("expires", 0) > time.time()}


def pending_save(p):
    base.STATE_DIR.mkdir(parents=True, exist_ok=True)
    kit_save.text(base.PENDING, json.dumps(p, indent=1), 0o600)    # in one step, and yours alone from the first byte (1.9.8)


def propose(kind, args, summary):
    import secrets
    if base.DRY:
        return f"{summary}\n(test: a code would be saved here; nothing was.)"
    with base.turn("codes"):                  # from the read to the save: a job's proposal while another was confirmed was lost (1.10.0)
        p, code = pending_load(), ""
        while not code or code in p:
            code = "".join(secrets.choice(CODE_CHARS) for _ in range(4))
        p[code] = {"kind": kind, "args": args, "summary": summary, "expires": time.time() + PENDING_MINUTES * 60}
        pending_save(p)
    return f"{summary}\nTo go ahead, text: kit yes {code} (good for {PENDING_MINUTES} minutes)."


def cmd_yes(args, ctx):
    if not args:
        return "Which code? Like: kit yes K7QD"
    # The code may arrive split up by dictation ("yes K 7 QD"): take characters until there are four.
    code, used = "", 0
    for a in args:
        if len(code) >= 4:
            break
        code += re.sub(r"[^A-Za-z0-9]", "", a).upper()
        used += 1
    code = code[:4]
    if base.DRY:
        item = pending_load().get(code)
        return f"(test: would confirm: {item['summary']})" if item else "(test: no such code; nothing was confirmed)"
    with base.turn("codes"):                  # let go before the change itself, which may take a while and propose another
        p = pending_load()
        item = p.pop(code, None)
        pending_save(p)
    if not item:
        return "I don't have that code: codes work once and last 15 minutes. Text the request again."
    fn = ctx.get("actions", {}).get(item["kind"])
    if not fn:
        return "I can't do that kind of change anymore."
    base.log(f"confirmed {item['kind']}: {item['summary'][:80]}")
    return fn(item["args"], [a.lower() for a in args[used:]], ctx)


def cmd_no(args, ctx):
    if base.DRY:
        return "(test: would drop the waiting codes; nothing was dropped)"
    with base.turn("codes"):
        p = pending_load()
        gone = [c for c in [a.upper().strip(".,!?") for a in args] if p.pop(c, None)] if args else list(p)
        if not args:
            p = {}
        pending_save(p)
    return "Dropped." if gone else "Nothing to drop."


def understand(rest, commands, plugins):
    """What REST asks for: (the command, its words), a plug-in's before Kit's own; None when it's a question for Claude."""
    if not rest.strip("?!. "):                # "Kit ?" on its own went to Claude as a question (1.9.13)
        return commands["help"], []
    for rx, word in PHRASES:
        if rx.search(rest):
            return commands[word], []
    words = rest.split()
    first = words[0].lower().rstrip(":,.?!")
    for plugin in plugins:
        fn = getattr(plugin, "COMMANDS", {}).get(first)
        if fn:
            return fn, words[1:]
    return (commands[first], words[1:]) if first in commands else None
