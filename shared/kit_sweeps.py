"""kit_sweeps: one kind of fault looked for in the whole of Kit's code (1.10.1), for `kit-commands sweep`.

  status    a program is started and its exit code is dropped, so one that failed passes for one that didn't
  clocks    the time between two local times, or a local time turned into a count of seconds, by code that doesn't say which hour it
            means on the night the clocks go back
  empty     a damaged JSON file is caught and answered as if it held nothing, without a word
  readers   a command that takes a file format apart itself, beside the part of Kit that reads it
  limits    a call to an outside system with no time limit

  files(install)            (name, text, tree) of each Python file and command of Kit's, your own desks' with them
  look(install, kind)       {"looked", "fine": {why: how many}, "faults": [...], "left": [...], "stale": [...]}. A place is fault, or fine by
                            the code itself, or fine by the list with its reason; "left" is a fault that's known and not fixed yet, and
                            "stale" a line of the list that no longer fits the code
  listed(install)           the list: shared/data/sweeps.json, with your desks' (.install/guards.d/*.json, "sweeps") added

It reads the syntax, not the words, so a comment or a string isn't a place. A place is known by its file and function, not its line, and
"x2" after it is how many are there: a third is a new one, and fails. tests/test_1101_checks.py runs it over this code, and plants one of each
kind to see it caught. What it can't see: a shell or PowerShell script, a program started by a helper of a command's own, and whether a
reason in the list is a good one. Read only. Standard library only.
"""
import ast
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
USAGE = "kit-commands sweep [status | clocks | empty | readers | limits | calls | guards | before] [--all] [--json] [--root DIR]"
TOPS = ("shared", "platform", "bin", "brief.d", "wrap.d", "textback.d")
SKIP = {"__pycache__", "tests", "templates", "fixtures"}


def files(install):
    install = pathlib.Path(install)
    for top in TOPS:
        base = install / top
        for p in sorted(base.rglob("*")) if base.is_dir() else ():
            if not p.is_file() or p.suffix not in ("", ".py") or SKIP & set(p.relative_to(install).parts):
                continue
            try:
                text = p.read_text(encoding="utf-8")
                if p.suffix or "python" in text.split("\n", 1)[0]:
                    yield p.relative_to(install).as_posix(), text, ast.parse(text)
            except (UnicodeDecodeError, SyntaxError):              # another check's fault to name
                continue


class Code:
    """One file, with what a sweep asks of it."""

    def __init__(self, name, text, tree):
        self.name, self.text, self.tree, self.rows = name, text, tree, text.splitlines()
        self.up = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
        self.named = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        self.named.setdefault(t.id, []).append((self.within(n)[0], n.value))

    def within(self, node):
        """(the function NODE is in, or the file; its name for the list, as outer.inner, or "(top)")."""
        names, at, first = [], node, None
        while at in self.up:
            at = self.up[at]
            if isinstance(at, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append(at.name)
                first = first or (None if isinstance(at, ast.ClassDef) else at)
        return first or self.tree, ".".join(reversed(names)) or "(top)"

    def says(self, node):
        """The source of a function (or the file) without reading it again."""
        return self.text if node is self.tree else "\n".join(self.rows[node.lineno - 1:node.end_lineno])

    def strings(self, node, fn, deep=3):
        """Every string NODE is made of, following names back to where this function or the file sets them."""
        out = []
        for x in ast.walk(node):
            if isinstance(x, ast.Constant) and isinstance(x.value, str):
                out.append(x.value)
            elif isinstance(x, ast.Name) and deep:
                for at, value in self.named.get(x.id, []):
                    if at is fn or at is self.tree:
                        out += self.strings(value, fn, deep - 1)
        return out


def dotted(f):
    """a.b.c for a call's function, as far as it's names."""
    out = []
    while isinstance(f, ast.Attribute):
        out.append(f.attr)
        f = f.value
    return ".".join(reversed(out + [f.id])) if isinstance(f, ast.Name) else ""


# ------------------------------------------------------------------ status
STARTS = {"subprocess.run", "subprocess.call", "os.system", "kit_call.ran"}
CODES = {"returncode", "code", "check_returncode"}


def _holds(c, n):
    """(the function, the name a call's answer is given to, or "")."""
    p = c.up.get(n)
    t = p.targets[0] if isinstance(p, ast.Assign) else p.target if isinstance(p, ast.NamedExpr) else None
    return t.id if isinstance(t, ast.Name) else ""


def status(c):
    """(node, why it's fine, or "", what's wrong) for each program this file starts and waits for."""
    for n in ast.walk(c.tree):
        if not (isinstance(n, ast.Call) and dotted(n.func) in STARTS):
            continue
        check = next((k.value for k in n.keywords if k.arg == "check"), None)
        fn, p, name = c.within(n)[0], c.up[n], _holds(c, n)
        if isinstance(check, ast.Constant) and check.value is True:
            yield n, "an error stops it (check=True)", ""
        elif isinstance(p, ast.Expr):
            yield n, "", "what came of it is never looked at"
        elif isinstance(p, ast.Attribute):
            yield (n, "its exit code is read", "") if p.attr in CODES else (n, "", f"only its .{p.attr} is read, and the exit code isn't")
        elif name:
            read, whole = set(), False
            for x in ast.walk(fn):
                if isinstance(x, ast.Name) and x.id == name and isinstance(x.ctx, ast.Load):
                    q = c.up[x]
                    read, whole = (read | {q.attr}, whole) if isinstance(q, ast.Attribute) else (read, True)
            if read & CODES:
                yield n, "its exit code is read", ""
            elif whole:
                yield n, "its answer is handed on whole", ""
            else:
                yield n, "", ("only its " + " and ".join("." + r for r in sorted(read)) + " is read, and the exit code isn't") if read else "what came of it is never looked at"
        else:
            yield n, "its answer is handed on whole", ""


# ------------------------------------------------------------------ clocks
SAYS_WHICH = re.compile(r"\bfold\b|kit_occur\.|kit_zones\.|\bkz\.|kit_attempts\.apart|\bUTC\b|timezone\.utc|ZoneInfo")
CLOCK = re.compile(r"(?:^|\.)(?:now|utcnow|stamp)$")


def _is_now(c, node):
    return isinstance(node, ast.Call) and bool(CLOCK.search(dotted(node.func)) or isinstance(node.func, ast.Name) and node.func.id == "now")


def clocks(c):
    for n in ast.walk(c.tree):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and (n.func.attr in ("timestamp", "total_seconds") and not n.args or dotted(n.func) == "time.mktime")):
            continue
        fn, of = c.within(n)[0], n.func.value
        body = re.sub(r"(?m)#.*$", "", c.says(fn)) if fn is not c.tree else c.rows[n.lineno - 1]
        if SAYS_WHICH.search(body):
            yield n, "it says which hour it means, or counts in UTC", ""
        elif n.func.attr == "timestamp" and _is_now(c, of):
            yield n, "the clock's own now, which knows which hour it is", ""
        elif n.func.attr == "timestamp" and any(isinstance(x, ast.Call) and dotted(x.func).rsplit(".", 1)[-1] == "combine" and len(x.args) == 2 and isinstance(x.args[1], ast.Call)
                                                 and dotted(x.args[1].func).endswith("time") and not x.args[1].args for x in ast.walk(of)):
            yield n, "the start of a day", ""
        else:
            yield n, "", "a time between two local times" if n.func.attr == "total_seconds" else "a local time made into seconds"


# ------------------------------------------------------------------ empty
DAMAGE = {"ValueError", "JSONDecodeError", "json.JSONDecodeError", "Exception", "BaseException"}
OWN = re.compile(r"\.install(?:/|$)|(?:^|/)(?:cache|logs|state)(?:/|$)|^VERSION\.json$|^commands\.json$|^\.claude\.json$|^settings(?:\.local)?\.json$|^manifest\.json$")


def _nothing(v):
    """Whether an expression is an empty answer: None, "", 0, [], {}, or a row of them."""
    if v is None or isinstance(v, ast.Constant):
        return v is None or v.value in (None, "", 0)
    if isinstance(v, ast.Tuple):
        return all(_nothing(x) for x in v.elts)
    if isinstance(v, ast.Dict):
        return all(_nothing(x) for x in v.values)
    if isinstance(v, (ast.List, ast.Set)):
        return not v.elts
    return isinstance(v, ast.Call) and dotted(v.func) in ("dict", "list", "set") and not v.args and not v.keywords


def _quiet(body):
    return all(isinstance(b, (ast.Pass, ast.Continue)) or isinstance(b, (ast.Return, ast.Assign)) and _nothing(b.value) for b in body)


def _line_of_many(c, t, h, reads):
    """Whether what's read is the line a loop is at, and a bad one is passed over for the next."""
    at = t
    while at in c.up and not isinstance(at, (ast.For, ast.FunctionDef)):
        at = c.up[at]
    return isinstance(at, ast.For) and isinstance(at.target, ast.Name) and isinstance(h.body[-1], (ast.Pass, ast.Continue)) \
        and all(r.args and isinstance(r.args[0], ast.Name) and r.args[0].id == at.target.id for r in reads)


def empty(c):
    for t in ast.walk(c.tree):
        if not isinstance(t, ast.Try):
            continue
        reads = [x for b in t.body for x in ast.walk(b) if isinstance(x, ast.Call) and dotted(x.func) in ("json.loads", "json.load")]
        if not reads:
            continue
        for h in t.handlers:
            kinds = {ast.unparse(x) if hasattr(ast, "unparse") else dotted(x) for x in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type])} if h.type else {"Exception"}
            if not kinds & DAMAGE:
                continue
            fn = c.within(t)[0]
            if not _quiet(h.body):
                yield h, "it says so, or answers with more than nothing", ""
            elif re.search(r"quiet: \w", "\n".join(c.rows[h.lineno - 1:h.end_lineno])):
                yield h, "its reason is beside it (quiet:)", ""
            elif _line_of_many(c, t, h, reads):
                yield h, "one line of a file of lines: the rest are still read", ""
            elif all(any(isinstance(x, ast.Name) and x.id == "sys" or isinstance(x, ast.Attribute) and x.attr == "stdin" for x in ast.walk(r)) for r in reads):
                yield h, "what it was handed, not a file", ""
            elif any(OWN.search(s) for r in reads for s in c.strings(r, fn)):
                yield h, "Kit's own note, cache or install file, which Kit makes again or checks elsewhere", ""
            else:
                yield h, "", "a file that can't be read is answered as an empty one"


# ------------------------------------------------------------------ readers
# format: (the part that reads it for everyone, what taking it apart looks like in the syntax)
FORMATS = {
    "word, powerpoint or excel": ("kit_doctext.blocks, kit_libtext", re.compile(r"^(?:word|ppt|xl)/")),
    "calendar": ("kit_ics, kit_calread", re.compile(r"^BEGIN:VEVENT")),
    "pdf": ("kit_libtext, kit_doctext.blocks", re.compile(r"^pdftotext$")),
}
CALLS = {"csv.reader": "csv", "csv.DictReader": "csv", "email.message_from_string": "mail", "email.message_from_bytes": "mail", "email.message_from_file": "mail",
         "email.message_from_binary_file": "mail", "plistlib.load": "plist", "plistlib.loads": "plist"}
READER = {"csv": "kit_tables", "mail": "kit_threadread", "plist": "(none)"}
READS = {"read", "namelist", "open", "getinfo", "fromstring", "parse", "startswith", "search", "findall", "match", "fullmatch", "split", "run", "ran", "which", "get"}


def readers(c):
    """One place for each format a function takes apart. A string it only writes (a file it makes) isn't one."""
    seen = set()
    for n in ast.walk(c.tree):
        if not isinstance(n, ast.Call):
            continue
        name, last = dotted(n.func), n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
        kind = CALLS.get(name)
        if not kind and (last in READS or re.search(r"(?:^|_)(?:read|part|parse)", last)):
            words = [x.value for a in n.args for x in ast.walk(a) if isinstance(x, ast.Constant) and isinstance(x.value, str)]
            kind = next((k for k, (_who, rx) in FORMATS.items() if any(rx.search(w) for w in words)), None)
        if kind and (c.within(n)[1], kind) not in seen:
            seen.add((c.within(n)[1], kind))
            yield n, "", f"it takes {kind} apart itself; Kit's reader is {FORMATS[kind][0] if kind in FORMATS else READER[kind]}"


# ------------------------------------------------------------------ limits, and the table of calls
NET = {"urllib.request.urlopen": 2, "urlopen": 2, "socket.create_connection": 1, "smtplib.SMTP": 2, "http.client.HTTPSConnection": 2, "HTTPSConnection": 2}
PROGRAMS = {"curl": "the web", "gh": "GitHub", "claude": "Claude", "yt-dlp": "a video site", "whois": "the domain registry", "ssh": "another computer", "osascript": "another app",
            "kitmail": "the mail app", "kitcal": "the calendar", "sqlcmd": "a database", "aws": "AWS", "ollama": "the home model",
            "kit-text": "the phone", "calendar": "the calendar", "kitcal_cmd": "the calendar", "mail": "the mail app"}      # the last three: what gives the command, as calendar_command()
GIT = {"push", "fetch", "clone", "ls-remote", "pull"}
WAITED = {"subprocess.run", "subprocess.call", "subprocess.check_output", "subprocess.check_call", "kit_call.ran", "kit_call.out", "kit_call.answer"}
LATE = {"TimeoutExpired", "TimeoutError", "SubprocessError", "URLError", "OSError", "Exception", "BaseException", "Failed", "timeout"}


def _first(c, x, fn, deep=3):
    """What the program itself comes from: a list's first item, a sum's left side, and a name followed back to what this function gave it."""
    if isinstance(x, (ast.List, ast.Tuple)) and x.elts:
        return [x.elts[0]]
    if isinstance(x, ast.BinOp):
        return _first(c, x.left, fn, deep)
    if isinstance(x, ast.Name) and deep:
        return [x] + [y for at, v in c.named.get(x.id, []) if at is fn for y in _first(c, v, fn, deep - 1)]
    return [x]


def _opener(n):
    """An address opened with an opener of Kit's own: x.open(req)."""
    return isinstance(n.func, ast.Attribute) and n.func.attr in ("open", "_open") and bool(n.args) and isinstance(n.args[0], ast.Name) and n.args[0].id == "req"


def _who(c, n, fn):
    """The outside system a call asks, or ""."""
    name = dotted(n.func)
    if name in NET or _opener(n):
        return "the web"
    if name not in WAITED and name.rsplit(".", 1)[-1] != "run" or not n.args:       # a run() of Kit's own is one too, when what it's given says which program
        return ""
    row = isinstance(n.args[0], (ast.List, ast.Tuple))      # a list's own words; a name is followed back to the list it was given
    words = [pathlib.PurePosixPath(w).name if "/" in w and " " not in w else w for w in c.strings(n.args[0], fn, 0 if row else 3)]
    if "git" in words and GIT & set(words):
        return "a git remote"
    if words and words[0] == "openssl" and "s_client" in words:
        return "the web"
    if words and words[0] == "open" and "-W" in words:      # an app of Kit's own, which asks Mail, the calendar or Messages
        return "another app"
    named = []
    for first in _first(c, n.args[0], fn):
        named += [pathlib.PurePosixPath(w).name for w in c.strings(first, fn)] + ([first.id.lower()] if isinstance(first, ast.Name) else []) + \
                 [dotted(x.func).rsplit(".", 1)[-1].replace("_command", "") for x in ast.walk(first) if isinstance(x, ast.Call)]
    return next((PROGRAMS[w] for w in named if w in PROGRAMS), "")


def _limit(n):
    name = dotted(n.func)
    at = next((k.value for k in n.keywords if k.arg in ("timeout", "limit")), None)
    spot = NET.get(name, 1)
    if at is None and (name in NET or name.startswith("kit_call.")) and len(n.args) > spot:
        at = n.args[spot]
    if at is None:
        return "60 seconds" if name.startswith("kit_call.") else "" if name in WAITED or name in NET else f"{name}'s own"
    return f"{at.value:g} seconds" if isinstance(at, ast.Constant) and isinstance(at.value, (int, float)) else "" if isinstance(at, ast.Constant) else (ast.unparse(at) if hasattr(ast, "unparse") else "set as it runs")


def _again(c, n, fn):
    """Whether the call stands in a loop that goes round a number of times, or until something: a try, not one for each item."""
    at = n
    while at in c.up and at is not fn:
        at = c.up[at]
        if isinstance(at, ast.While):
            return "yes"
        if isinstance(at, ast.For):
            rows = [at.iter] + [x for where, v in c.named.get(getattr(at.iter, "id", ""), []) if where is fn for x in ast.walk(v)]       # the waits may have a name
            if any(isinstance(x, ast.Call) and dotted(x.func) == "range" or isinstance(x, (ast.Tuple, ast.List)) and len(x.elts) > (x is not at.iter)
                   and all(isinstance(y, ast.Constant) and isinstance(y.value, (int, float)) for y in x.elts) for x in rows):
                return "yes"
    return "no"


def _told(c, n, fn):
    """Whether being too slow is said: here, by whoever called this, or not at all."""
    at = n
    while at in c.up and at is not fn:
        was, at = at, c.up[at]
        if isinstance(at, ast.Try) and was in at.body:
            for h in at.handlers:
                kinds = [dotted(x).rsplit(".", 1)[-1] for x in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type])] if h.type else ["Exception"]
                if set(kinds) & LATE:
                    return "no" if _quiet(h.body) else "yes"
    return "the caller does, or it ends there"


ALTERS = {"push", "create", "edit", "delete", "upload", "add", "move", "draft", "send", "kit-text", "POST", "PATCH", "PUT", "DELETE"}


def _alters(c, n, fn, who):
    """Whether what the call is given could change something there: a word of its own for it, a request with data or a method, a script (which can
    do anything), or words that come from whoever called."""
    if not n.args:
        return False
    words = set(c.strings(n.args[0], fn))
    if "git" in words:
        return "push" in words
    if who == "another app" or words & ALTERS:
        return True
    if who == "the web":
        given = [n.args[0]] + [v for at, v in c.named.get(getattr(n.args[0], "id", ""), []) if at is fn]
        return any(len(x.args) > 1 or any(k.arg in ("data", "method") and getattr(k.value, "value", "") not in (None, "GET", "HEAD") for k in x.keywords) for v in given for x in ast.walk(v) if isinstance(x, ast.Call) and dotted(x.func).endswith("Request"))
    a = getattr(fn, "args", None)
    passed = {x.arg for x in a.args + a.kwonlyargs + ([a.vararg] if a.vararg else [])} if a else set()
    return any(isinstance(x, ast.Name) and x.id in passed for x in ast.walk(n.args[0]))


def _words(nodes):
    """What a failure is told in: the sentences in NODES, the longest three, each name in them as {}."""
    got = []
    for x in (x for b in nodes for x in ast.walk(b)):
        if isinstance(x, ast.JoinedStr):
            s = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in x.values)
        elif isinstance(x, ast.Constant) and isinstance(x.value, str):
            s = x.value
        else:
            continue
        s = " ".join(s.split())
        if re.search(r"[A-Za-z]\w* \S", s) and "@" not in s and not any(s in g for g in got):       # words, and not one name or a path
            got.append(s)
    return " / ".join(sorted(got, key=len, reverse=True)[:3])


def _worded(c, n, fn):
    """{"slow": ..., "failed": ...}: what's said when it was too slow or couldn't be reached, and when it answered with an error; "" when nothing is said here."""
    out, at, name, p = {"slow": "", "failed": ""}, n, _holds(c, n), c.up.get(n)
    code = p.targets[0].elts[0].id if isinstance(p, ast.Assign) and isinstance(p.targets[0], ast.Tuple) and p.targets[0].elts and isinstance(p.targets[0].elts[0], ast.Name) else ""      # rc, out, err = run(...)
    while at in c.up and at is not fn:
        was, at = at, c.up[at]
        if isinstance(at, ast.Try) and was in at.body and not out["slow"]:
            for h in at.handlers:
                kinds = {dotted(x).rsplit(".", 1)[-1] for x in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type])} if h.type else {"Exception"}
                if kinds & LATE:
                    out["slow"] = out["slow"] or _words(h.body)
                elif "HTTPError" in kinds:
                    out["failed"] = _words(h.body)
    for x in ast.walk(fn) if name or code else ():
        if isinstance(x, ast.If) and x.lineno >= n.lineno and not out["failed"] and any(isinstance(y, ast.Attribute) and y.attr in CODES and dotted(y.value) == name if name else isinstance(y, ast.Name) and y.id == code
                                                                                            for y in ast.walk(x.test)):
            good = isinstance(x.test, ast.Compare) and isinstance(x.test.ops[0], ast.Eq) and getattr(x.test.comparators[0], "value", None) == 0       # if it went: the words for when it didn't come after
            out["failed"] = _words(x.orelse or [y for y in ast.walk(fn) if isinstance(y, ast.stmt) and y.lineno > x.end_lineno] if good else x.body)
    return out


def twice(install):
    """{(file, where): (what asking twice would do, what it asks where the code doesn't show it)}: the judged part, for each place whose words say it could change something."""
    out = {}
    extra = pathlib.Path(install) / "guards.d"
    for f in [pathlib.Path(install) / "shared" / "data" / "sweeps.json"] + (sorted(extra.glob("*.json")) if extra.is_dir() else []):
        try:
            got = json.loads(f.read_text(encoding="utf-8-sig")) if f.is_file() else {}
            for g in (got if f.name == "sweeps.json" else got.get("sweeps") or {}).get("twice") or []:
                for entry in g["in"]:
                    m = ENTRY.match(entry)
                    out[(m.group(1), m.group(2))] = (g["say"], g.get("asks", ""))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise ValueError(f"{f.name} can't be used: {e or type(e).__name__}") from None
    return out


def calls(install, private=True):
    """[{"file", "line", "where", "asks", "limit", "again", "twice", "says", "slow", "failed"}]: each call to an outside system, from the code.
    "twice" is what asking again could repeat: "nothing, it only reads", the judgment kept in the list, or "" where nobody has judged it."""
    out, told = [], twice(install)
    out = []
    for name, text, tree in files(install):
        if not private and not name.startswith(("shared/", "platform/")):
            continue
        c = Code(name, text, tree)
        for n in ast.walk(tree):
            fn, where = c.within(n) if isinstance(n, ast.Call) else (None, "")
            say, asks = told.get((name, where), ("", ""))
            who = _who(c, n, fn) or (asks if dotted(n.func) in WAITED else "") if fn else ""
            if who:
                out.append({"file": name, "line": n.lineno, "where": where, "asks": who, "limit": _limit(n), "again": _again(c, n, fn),
                            "twice": say or ("" if _alters(c, n, fn, who) else "nothing, it only reads"), "says": _told(c, n, fn), **_worded(c, n, fn)})
    return sorted(out, key=lambda r: (r["file"], r["line"]))


def limits(c):
    for n in ast.walk(c.tree):
        if isinstance(n, ast.Call) and _who(c, n, c.within(n)[0]):
            yield (n, "it has a limit", "") if _limit(n) else (n, "", f"it asks {_who(c, n, c.within(n)[0])} with no time limit")


# ------------------------------------------------------------------ the list, and the answer
KINDS = {"status": (status, "programs started and waited for"), "clocks": (clocks, "times between two local times, or made into seconds"),
         "empty": (empty, "places that catch a damaged JSON file"), "readers": (readers, "places that take a file format apart"), "limits": (limits, "calls to an outside system")}
ENTRY = re.compile(r"^(\S+?\.?[\w-]*):(\S+?)(?: x(\d+))?$")


def listed(install):
    """{kind: {(file, where): [how many, why, left]}}. A list that can't be read stops it: without its reasons every place would be a fault."""
    out = {k: {} for k in KINDS}
    extra = pathlib.Path(install) / "guards.d"
    for f in [pathlib.Path(install) / "shared" / "data" / "sweeps.json"] + (sorted(extra.glob("*.json")) if extra.is_dir() else []):
        if not f.is_file():
            continue
        try:
            got = json.loads(f.read_text(encoding="utf-8-sig"))
            got = got if f.name == "sweeps.json" else got.get("sweeps") or {}
            for kind in KINDS:
                for g in got.get(kind) or []:
                    for entry in g["in"]:
                        m = ENTRY.match(entry)
                        if not m or not str(g.get("why") or g.get("left") or "").strip():
                            raise ValueError(f"{entry!r} isn't FILE:FUNCTION with a reason")
                        out[kind][(m.group(1), m.group(2))] = [int(m.group(3) or 1), g.get("why") or g["left"], "left" in g]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise ValueError(f"{f.name} can't be used: {e or type(e).__name__}") from None
    return out


def look(install, kind, code=None):
    find, have = KINDS[kind][0], listed(install)[kind]
    out, at = {"looked": 0, "fine": {}, "faults": [], "left": [], "stale": []}, {}
    for c in code if code is not None else [Code(*f) for f in files(install)]:
        for n, fine, wrong in find(c):
            out["looked"] += 1
            if fine:
                out["fine"][fine] = out["fine"].get(fine, 0) + 1
            else:
                at.setdefault((c.name, c.within(n)[1]), []).append({"file": c.name, "line": n.lineno, "where": c.within(n)[1], "what": wrong})
    for key, rows in sorted(at.items()):
        many, why, left = have.get(key, [0, "", False])
        rows.sort(key=lambda r: r["line"])
        for r in rows[:many] if len(rows) >= many else rows:
            if left:
                out["left"].append(dict(r, why=why))
            else:
                out["fine"][why] = out["fine"].get(why, 0) + 1
        for r in rows[many:]:
            out["faults"].append(dict(r, **({"and": f"the list has {many} there, for: {why}"} if many else {})))
    for key, (many, why, _left) in sorted(have.items()):
        found = len(at.get(key, []))
        if found < many:
            out["stale"].append(f"{key[0]}:{key[1]}: the list has {many} there and the code has {found}")
    return out


def cmd(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    root = pathlib.Path(desk.opt(argv, "--root") or HERE.parent).resolve()
    every, as_json = desk.flag(argv, "--all"), desk.flag(argv, "--json")
    kinds = [argv.pop(0)] if argv and argv[0] in KINDS else list(KINDS)
    desk.done(argv, USAGE)
    try:
        code = [Code(*f) for f in files(root)]
        got = {k: look(root, k, code) for k in kinds}
    except ValueError as e:
        raise desk.Fail(str(e)) from None
    bad = sum(len(g["faults"]) + len(g["stale"]) for g in got.values())
    if as_json:
        print(json.dumps(got, indent=1))
        return 1 if bad else 0
    for k, g in got.items():
        fine = sum(g["fine"].values())
        print(f"{k}: {g['looked']} {KINDS[k][1]}. {fine} fine, {len(g['left'])} known and left, {len(g['faults'])} new.")
        for why, n in sorted(g["fine"].items(), key=lambda x: -x[1]) if every else ():
            print(f"    {n}: {why}")
        for r in g["left"] if every else ():
            print(f"  left  {r['file']}:{r['line']} {r['where']}: {r['why']}")
        for r in g["faults"]:
            print(f"  NEW   {r['file']}:{r['line']} {r['where']}: {r['what']}" + (f" ({r['and']})" if r.get("and") else ""))
        for s in g["stale"]:
            print(f"  STALE {s}")
    if bad:
        print("A new one is fixed, or put in shared/data/sweeps.json with its reason (a desk of your own: .install/guards.d). A stale line comes off.")
    elif not every:
        print("Each reason, and what's left: --all. Read from the code; nothing was run.")
    return 1 if bad else 0
