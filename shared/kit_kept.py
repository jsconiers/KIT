"""kit_kept: which answers Kit may use again instead of asking, for how long, and which are read afresh every time (1.10).

Each place that keeps an answer has one row here, and `kit-storage kept` prints them. A new one has to be declared: a test reads Kit's
code for a file under .install/cache and for a list kept in memory between calls, and fails on one that's in neither table.

  FILES      [(where under .install, what's kept, how long it may be used, what makes it be read again)]
  MEMORY     {"module:name": what it holds}: kept only while one command runs, or until the file it came from changes
  FRESH      [(what's never kept, why)]

  kept_in(path)   the names a file of code keeps something under between calls, for that test

What it can't tell: whether what's kept is right, only when it stops being used. Standard library only.
"""
import ast

FILES = [
    ("cache/calendar-*.json", "the calendar as it was when a run last read it", "that day, and the days it covers; only when the calendar doesn't answer, with the time it was read",
     "the next run the calendar answers"),
    ("cache/ahead", "the calendar and the inbox list the night job read", "that morning only, with the time it was read", "the morning's own read, first"),
    ("cache/hooks", "each hook's last good answer", "3 days, with its date, while the hook runs by itself", "the hook's next good run; one written by an earlier version of the hook is never used"),
    ("cache/team.db", "the records other Kits share", "until the next sync; kit-team status says when the last was", "kit-team sync, and the team page as it's made"),
    ("cache/tickets-snapshot.json", "your tickets at the last check, to say what changed", "until the next check, with its date", "kit-tickets"),
    ("logs/expiry-cache.json", "the dates looked up for certificates and domains", "until the next lookup", "kit-expiry --live; an item that now names another site or domain starts again"),
    ("library", "the words of each cataloged document", "while the file has the size and time it had. A search goes by the last index; showing one that's changed since reads it again, or says the words are older", "kit-library index"),
    ("state/reuse", "a brief section's words", "the same day, while every file it read is as it was", "any change to one of them, the settings, or Kit's version (kit-briefprep reuse)"),
]
# In .install/cache and not an answer: Kit's own notes, which nothing else can give again.
NOTES = {"cache/phone-codes.json": "the codes a list was texted with", "cache/queue-ignore.json": "the queue proposals you said to leave",
         "cache/queue-auto.json": "the day each proposal was first made", "cache/sprint-history.json": "the points left, a day at a time",
         "cache/mcp-watch-state.json": "what the watchdog has said this session", "cache/kitmail-last.json": "which message each number of the last mail list was",
         "cache/kitmail-last-both.json": "the same, with both mail apps read"}
MEMORY = {
    "kit_libconf:text_closed": "the folders closed to texts", "kit_schema:_CACHE": "Kit's own schemas", "kit_scenes:_BOOKS": "the books of the Bible",
    "kit_setup:_OWNER": "your name, for the templates", "kit_policy_drift:_SEEN": "a rule's pattern, ready to match", "kit_goback:_said": "the words in a release's code, by the code itself",
    "kit_examples:seen": "the words in a command's code", "kit-drift:cache": "a file's digest", "kit-revisit:_PR": "the principles", "kit-revisit:_NAMES": "a product's other names",
    "kit_discreet:_own_short": "the short names of your churches and places", "kit-sessions:_IGNORED": "the folders .gitignore leaves out",
    "kit_needs:_LOADS": "what a module loads, until the file changes", "kit_needs:_ANSWERS": "what a command needs, until a file it was read from changes",
    "kit_runconfig:_seen": "the settings, until the file changes",
    "client:_cache": "PPM Express's answers, a minute (PPMX_CACHE_SECONDS), dropped by any change made through Kit", "client:_me": "who a PPM Express token is, ten minutes",
    "tools:_me": "who's asking PPM Express, for one question",
    "kit_closed:_DECLARED": "the folders closed to everyone, until one of the files that says so changes",
    "kit_author_explained:_rx": "a term, ready to look for", "kit_author_explained:_shapes": "the ways a term is explained, ready to look for", "kit_author_explained:_start": "a term's first word",
    "kit_libpassage:_plain": "a word without its accents", "kit_libpassage:alike": "whether two words are the same but for a slip",
}
FRESH = [
    ("your records (the queue, the desks' lists)", "read by each command, and checked again as it saves: a change made since stops the save"),
    ("the mailbox and the calendar, when you ask", "a kept calendar is only for a run that gets no answer, and says so"),
    ("git: what's changed, which version is here", "asked each time; whether GitHub has a newer one is as of the last fetch, and kit-version says so"),
    ("a model's answer", "asked again each time; one that was saved as a document is dated, and says when the draft is newer"),
    ("known security problems (kit-upgrades)", "looked up each time"),
]


def lines():
    out = ["Used again, and until when:"]
    for where, what, long, again in FILES:
        out += [f"  .install/{where}", f"      {what[:1].upper()}{what[1:]}", f"      Good for: {long}", f"      Read again: {again}"]
    out += ["", "Read afresh every time:"] + [f"  {what[:1].upper()}{what[1:]}: {why}" for what, why in FRESH]
    return out + ["", "Anything else a command keeps, it keeps only while it runs, or until the file it came from changes."]


def kept_in(path):
    """The names a file of code keeps something under between calls: an empty list or None at the top that a function fills, an argument
    that starts as an empty list, and Python's own keeper."""
    tree, tops, out = ast.parse(path.read_text(encoding="utf-8")), set(), set()
    for n in tree.body:
        if isinstance(n, ast.Assign):
            v = n.value
            if isinstance(v, (ast.Dict, ast.List)) and not (v.keys if isinstance(v, ast.Dict) else v.elts) or isinstance(v, ast.Constant) and v.value is None:
                tops |= {t.id for t in n.targets if isinstance(t, ast.Name)}
        if isinstance(n, (ast.Assign, ast.FunctionDef)) and any(getattr(x, "attr", getattr(x, "id", "")) in ("lru_cache", "cache") for x in ast.walk(n if isinstance(n, ast.Assign) else ast.Tuple(n.decorator_list, ast.Load()))):
            out |= {n.name} if isinstance(n, ast.FunctionDef) else {t.id for t in n.targets if isinstance(t, ast.Name)}
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        ours = {g for n in ast.walk(fn) if isinstance(n, ast.Global) for g in n.names}
        for n in ast.walk(fn):
            for t in n.targets if isinstance(n, ast.Assign) else []:
                for x in t.elts if isinstance(t, ast.Tuple) else [t]:
                    if isinstance(x, ast.Subscript) and isinstance(x.value, ast.Name) and x.value.id in tops:
                        out.add(x.value.id)
                    elif isinstance(x, ast.Name) and x.id in ours & tops:
                        out.add(x.id)
                    elif isinstance(x, ast.Attribute) and x.attr in ("_cache", "_me"):
                        out.add(x.attr)
        for a, d in zip(fn.args.args[len(fn.args.args) - len(fn.args.defaults):], fn.args.defaults):
            if isinstance(d, (ast.Dict, ast.List)):
                out.add(a.arg)
    return {f"{path.stem if path.suffix == '.py' else path.name}:{x}" for x in out}
