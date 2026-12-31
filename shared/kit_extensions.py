"""kit_extensions: your own commands and hooks against the shared code they call (1.8.46), for kit-schema extensions
and kit-update.

  check(kit, release)   [{"file", "uses": how many things it calls, "problems": [{"line", "what"}]}] for each file of
                        yours in KIT/.install (bin/, brief.d/, dryrun.d/, mcp/), against RELEASE: a shared/ folder, a
                        clone or an unpacked release that has one, or a release's zip
  lines(rows)           that, as a report: the first thing in each file that no longer fits

What it looks at, from the source alone (nothing is run): a kit_ module that isn't there; a function, class, or name
that module no longer has; an argument it doesn't take, or one it now needs; a kit- command that isn't there; and an
option the command no longer mentions. What it can't follow (a function passed around, a name built as it runs) it
leaves alone, so no finding is a good sign and not a promise: the self-test still runs yours for real. Standard library
only.
"""
import ast
import pathlib
import re
import tempfile
import zipfile

COMMAND = re.compile(r"(?<![\w./-])(?:[\w.$~{}/\"-]*/)?(kit-[a-z][a-z0-9-]*[a-z0-9])(?![\w-]|\.\w)")
OPTION = re.compile(r"(?<!\S)--[a-z][a-z0-9-]+")


ANY = "(no source to check)"


class Fail(Exception):
    pass


def shared_of(release, tmp):
    p = pathlib.Path(release).expanduser()
    if p.is_file() and zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            for n in z.namelist():
                parts = pathlib.PurePosixPath(n).parts
                if len(parts) > 2 and parts[1] == "shared" and ".." not in parts and not n.endswith("/") and not any(":" in x for x in parts):
                    dest = pathlib.Path(tmp).joinpath(*parts[1:])      # no colon (1.9.13): on Windows "C:evil" is another place altogether
                    if pathlib.Path(tmp).resolve() not in dest.resolve().parents:
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(n))
        p = pathlib.Path(tmp)
    for d in (p, p / "shared"):
        if (d / "bin").is_dir() and (d / "kit_daily.py").is_file():
            return d
    raise Fail(f"{release} isn't a Kit release (no shared/bin in it)")


class Module:
    """What one shared module offers: its top-level names, and how each function or class is called."""
    def __init__(self, path):
        self.names, self.calls, self.open = set(), {}, False
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        self.walk(tree.body)

    def walk(self, body):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.names.add(n.name)
                self.calls[n.name] = None if n.decorator_list and n.name in self.calls else n.args
            elif isinstance(n, ast.ClassDef):
                self.names.add(n.name)
                init = next((m for m in n.body if isinstance(m, ast.FunctionDef) and m.name == "__init__"), None)
                self.calls[n.name] = ("method", init.args) if init and not n.decorator_list else None
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                    for x in ast.walk(t):
                        if isinstance(x, ast.Name):
                            self.names.add(x.id)
                            self.calls.pop(x.id, None)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    self.open = self.open or a.name == "*"
                    self.names.add((a.asname or a.name).split(".")[0])
            elif isinstance(n, ast.Global):
                self.names |= set(n.names)
            else:
                for part in ("body", "orelse", "finalbody"):
                    self.walk(getattr(n, part, None) or [] if isinstance(getattr(n, part, None), list) else [])
                for h in getattr(n, "handlers", []) or []:
                    self.walk(h.body)
                for x in ([n.target] if isinstance(n, ast.For) else []) + [
                        i.optional_vars for i in getattr(n, "items", []) or [] if getattr(i, "optional_vars", None)]:
                    self.names |= {y.id for y in ast.walk(x) if isinstance(y, ast.Name)}
        if "__getattr__" in self.names:
            self.open = True


def misfit(name, args, call):
    """What's wrong with CALL to a function whose arguments are ARGS, or ""."""
    skip = 0
    if isinstance(args, tuple):
        args, skip = args[1], 1
    if any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords):
        return ""
    pos = [a.arg for a in getattr(args, "posonlyargs", []) + args.args][skip:]
    kwonly = [a.arg for a in args.kwonlyargs]
    given = {k.arg for k in call.keywords}
    if len(call.args) > len(pos) and not args.vararg:
        return f"{name} takes {len(pos)} argument(s), and this gives {len(call.args)}"
    posonly = {a.arg for a in getattr(args, "posonlyargs", [])}
    extra = sorted(given - (set(pos) - posonly) - set(kwonly))
    if extra and not args.kwarg:
        return f"{name} takes {extra[0]} only by its place" if extra[0] in posonly else f"{name} has no argument {extra[0]}"
    twice = [a for a in pos[:len(call.args)] if a in given and a not in posonly]
    if twice:
        return f"{name} is given {twice[0]} twice"
    need = pos[len(call.args):len(pos) - len(args.defaults)] if len(args.defaults) < len(pos) else []
    need += [a for a, d in zip(kwonly, args.kw_defaults) if d is None]
    missing = [a for a in need if a not in given or a in posonly]
    return f"{name} now needs {missing[0]}" if missing else ""


class Release:
    def __init__(self, shared, own):
        self.shared, self.own, self.mods, self.text, self.listed = shared, own, {}, {}, None

    def registry(self):
        """The commands the release's own list names (some are made at install, so they have no file here)."""
        if self.listed is None:
            try:
                text = (self.shared / "commands.json").read_text(encoding="utf-8")
            except OSError:
                text = ""
            self.listed = set(re.findall(r'"name": "(kit-[a-z0-9-]+)"', text)) | {"kit-text"}
        return self.listed

    def module(self, name):
        if name not in self.mods:
            f = self.shared / f"{name}.py"
            try:
                self.mods[name] = Module(f) if f.is_file() else None
            except SyntaxError:
                self.mods[name] = None
        return self.mods[name]

    def command(self, name):
        """The command's source with that of the shared modules it uses, or None when there's no such command."""
        if name not in self.text:
            f = next((d / name for d in (self.shared / "bin", self.own) if (d / name).is_file()), None) or next(
                (p for d in (self.shared.parent / "platform", self.own.parent / "platform") if d.is_dir()
                 for p in sorted(d.rglob(name)) if p.is_file()), None) or next(
                # a tool of your own in a folder of its own beside bin/
                (p for p in sorted(self.own.parent.glob(f"*/{name}")) if p.is_file()), None)
            text = f.read_text(encoding="utf-8", errors="replace") if f else ANY if name in self.registry() else None
            for m in set(re.findall(r"\bkit_[a-z_]+\b", text or "")):
                g = self.shared / f"{m}.py"
                text += g.read_text(encoding="utf-8", errors="replace") if g.is_file() else ""
            self.text[name] = text
        return self.text[name]

    def argv(self, words, line, found):
        """A command as a list of words, checked: it's there, and it knows each option."""
        src = self.command(words[0])
        if src is None:
            found.append((line, f"there's no command {words[0]}"))
            return
        for w in words[1:] if src != ANY else []:
            w = w.split("=", 1)[0]
            if OPTION.fullmatch(w) and w != "--help" and not re.search(re.escape(w) + r"(?![\w-])", src) \
                    and not re.search(rf"[\"']{re.escape(w[2:])}[\"']", src):
                found.append((line, f"{words[0]} no longer has {w}"))
                return


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


class Scopes:
    """What a name is where it's used, and whether that use is behind a check for it (1.9.3: a check on something else, or a
    parameter of the same name in another function, hid what a release had taken away)."""
    def __init__(self, tree):
        self.up, self.binds, self.set_on = {}, {}, set()
        for n in ast.walk(tree):
            for c in ast.iter_child_nodes(n):
                self.up[c] = n
        for n in ast.walk(tree):
            if isinstance(n, FUNCTIONS):
                a = n.args
                self.binds.setdefault(n, set()).update(x.arg for x in getattr(a, "posonlyargs", []) + a.args + a.kwonlyargs + [v for v in (a.vararg, a.kwarg) if v])
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and not self.nothing(n):
                self.binds.setdefault(self.function(n), set()).add(n.id)

        for n in ast.walk(tree):                               # setting it on the module itself, never on something local with its name (1.9.4)
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and not self.rebound(n, n.value.id):
                self.set_on.add((n.value.id, n.attr))

    def function(self, n):
        n = self.up.get(n)
        while n is not None and not isinstance(n, FUNCTIONS):
            n = self.up.get(n)
        return n                                               # None: the file itself

    def nothing(self, n):
        """`kit_x = None`, for when it can't be imported: where it could be, it's still the module."""
        p = self.up.get(n)
        return isinstance(p, ast.Assign) and isinstance(p.value, ast.Constant) and p.value.value is None

    def rebound(self, n, name):
        f = self.function(n)
        while f is not None:
            if name in self.binds.get(f, ()):
                return True
            f = self.function(f)
        return name in self.binds.get(None, ())

    @staticmethod
    def asks(test, name, attr):
        """1 when TEST holds only if NAME has ATTR, -1 when it holds only if it hasn't, else 0."""
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            return -Scopes.asks(test.operand, name, attr)
        if isinstance(test, ast.BoolOp):
            want = 1 if isinstance(test.op, ast.And) else -1
            return want if any(Scopes.asks(v, name, attr) == want for v in test.values) else 0
        return int(isinstance(test, ast.Call) and isinstance(test.func, ast.Name) and test.func.id == "hasattr" and len(test.args) == 2
                   and isinstance(test.args[0], ast.Name) and test.args[0].id == name and isinstance(test.args[1], ast.Constant) and test.args[1].value == attr)

    def guarded(self, n, name, attr):
        if (name, attr) in self.set_on:
            return True
        at, p = n, self.up.get(n)
        while p is not None:
            if isinstance(p, (ast.If, ast.IfExp, ast.While)) and at is not p.test:
                body = p.body if isinstance(p.body, list) else [p.body]
                if self.asks(p.test, name, attr) == (1 if at in body else -1):
                    return True
            if isinstance(p, ast.BoolOp) and at in p.values:
                want = 1 if isinstance(p.op, ast.And) else -1
                if any(self.asks(v, name, attr) == want for v in p.values[:p.values.index(at)]):
                    return True
            if isinstance(p, ast.Try) and at in p.body and any(self.catches(h.type) for h in p.handlers):
                return True
            for part in ("body", "orelse", "finalbody"):       # if not hasattr(...): return, before it
                rows = getattr(p, part, None)
                if isinstance(rows, list) and at in rows and any(isinstance(s, ast.If) and self.asks(s.test, name, attr) == -1 and s.body
                                                                 and isinstance(s.body[-1], (ast.Return, ast.Raise, ast.Continue, ast.Break)) for s in rows[:rows.index(at)]):
                    return True
            if isinstance(p, FUNCTIONS) and at is not p:
                break
            at, p = p, self.up.get(p)
        return False

    @staticmethod
    def catches(kind):
        names = [kind] if not isinstance(kind, ast.Tuple) else kind.elts
        return kind is None or any(isinstance(k, ast.Name) and k.id in ("AttributeError", "Exception", "BaseException") for k in names)


def python_file(rel, tree, local):
    found, uses, mods, names = [], 0, {}, {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.startswith("kit_") and a.name not in local:
                    uses += 1
                    if rel.module(a.name) is None:
                        found.append((n.lineno, f"there's no module {a.name}"))
                    else:
                        mods[a.asname or a.name] = a.name
        elif isinstance(n, ast.ImportFrom) and (n.module or "").startswith("kit_") and n.module not in local:
            m = rel.module(n.module)
            uses += 1
            if m is None:
                found.append((n.lineno, f"there's no module {n.module}"))
                continue
            for a in n.names:
                if a.name != "*" and a.name not in m.names and not m.open:
                    found.append((n.lineno, f"{n.module} has no {a.name}"))
                elif a.name != "*":
                    names[a.asname or a.name] = (m, f"{n.module}.{a.name}", a.name)
    see = Scopes(tree)
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in mods and not see.rebound(n, n.value.id):
            name = mods[n.value.id]
            m = rel.module(name)
            uses += 1
            if n.attr not in m.names and not m.open and not see.guarded(n, n.value.id, n.attr) and not n.attr.startswith("__"):
                found.append((n.lineno, f"{name} has no {n.attr}"))
        if isinstance(n, ast.Call):
            f, sig, label = n.func, None, ""
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in mods \
                    and not see.rebound(n, f.value.id) and not see.guarded(f, f.value.id, f.attr):
                sig, label = rel.module(mods[f.value.id]).calls.get(f.attr), f"{mods[f.value.id]}.{f.attr}"
            elif isinstance(f, ast.Name) and f.id in names and not see.rebound(n, f.id):
                m, label, real = names[f.id]
                sig = m.calls.get(real)
            why = misfit(label, sig, n) if sig else ""
            if why:
                found.append((n.lineno, why))
        if isinstance(n, (ast.List, ast.Tuple)):          # [sys.executable, str(BIN / "kit-x"), "--opt", ...]
            words = []
            for e in n.elts:
                s = [x.value for x in ast.walk(e) if isinstance(x, ast.Constant) and isinstance(x.value, str)]
                hit = next((x.rsplit("/", 1)[-1] for x in s if re.fullmatch(r"(?:.*/)?kit-[a-z][a-z0-9-]*", x)), None)
                if not words:
                    if hit and (isinstance(e, ast.Constant) or len(n.elts) > 1):
                        words = [hit]
                elif isinstance(e, ast.Constant) and isinstance(e.value, str):
                    words.append(e.value)
            first = n.elts[0] if n.elts else None
            runs = words and (any(isinstance(x, ast.Attribute) and x.attr == "executable" for x in ast.walk(first))
                              or isinstance(first, ast.Constant) and first.value == words[0]) and len(n.elts) > 1
            if runs and (rel.command(words[0]) is not None or any(w.startswith("-") for w in words[1:])
                         or not isinstance(first, ast.Constant)):
                uses += 1
                rel.argv(words, n.lineno, found)
    return uses, found


def shell_file(rel, text):
    found, uses, carry = [], 0, ""
    for i, ln in enumerate(text.splitlines(), 1):
        ln, carry = carry + ln, ""
        if ln.rstrip().endswith("\\"):
            carry = ln.rstrip()[:-1] + " "
            continue
        code = re.sub(r"(?:^|\s)#.*$", "", ln)
        for seg in re.split(r"\|\||&&|[;|]|\$\(|`", code):
            m = COMMAND.search(seg)
            before = seg[:m.start()] if m else ""
            if not m or not re.fullmatch(r"\s*(?:(?:if|then|else|do|while|until|exec|command|env|!|\w+=\S*|\"?\$\{?\w+\}?\"?|"
                                         r"python3?|/\S+/python3?|perl\s+-e\s+'[^']*'|\S*timeout|\d+)\s+)*\"?", before):
                continue
            uses += 1
            tail = re.sub(r"[\"']", "", seg[m.end():])
            rel.argv([m.group(1)] + tail.split(), i, found)
    return uses, found


def check(kit, release):
    kit = pathlib.Path(kit).expanduser()
    own = kit / ".install"
    with tempfile.TemporaryDirectory(prefix="kit-ext-") as tmp:
        rel = Release(shared_of(release, tmp), own / "bin")
        out = []
        files = [p for d in ("bin", "brief.d", "mcp") for p in sorted((own / d).rglob("*")) if (own / d).is_dir()]
        local = {p.stem for p in files if p.suffix == ".py"}
        for p in files:
            if not p.is_file() or p.name.startswith(".") or "__pycache__" in p.parts or p.stat().st_size > 2_000_000:
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            first = text.split("\n", 1)[0]
            name = p.relative_to(own).as_posix()
            if p.suffix == ".py" or "python" in first:
                try:
                    uses, found = python_file(rel, ast.parse(text), local)
                except SyntaxError as e:
                    uses, found = 0, [(e.lineno or 1, "this Python can't read it")]
            elif first.startswith("#!") or p.suffix in (".sh", ".zsh"):
                uses, found = shell_file(rel, text)
            else:
                continue
            seen, probs = set(), []
            for line, what in sorted(found):
                if what not in seen:
                    seen.add(what)
                    probs.append({"line": line, "what": what})
            out.append({"file": name, "uses": uses, "problems": probs})
        import json
        for p in sorted((own / "dryrun.d").glob("*.json")) if (own / "dryrun.d").is_dir() else []:
            found, uses = [], 0
            try:
                for x in json.loads(p.read_text(encoding="utf-8")):
                    for step in [x.get("run")] + list(x.get("setup") or []):
                        if step:
                            uses += 1
                            rel.argv([str(w) for w in step], 1, found)
            except (OSError, ValueError, AttributeError, TypeError) as e:
                found.append((1, f"can't be read ({type(e).__name__})"))
            out.append({"file": p.relative_to(own).as_posix(), "uses": uses,
                        "problems": [{"line": ln, "what": w} for ln, w in found]})
    return out


def lines(rows):
    bad = [r for r in rows if r["problems"]]
    if not rows:
        return ["No commands or hooks of your own here."]
    out = [f"{len(rows)} file(s) of your own, {sum(r['uses'] for r in rows)} calls to Kit's shared code: "
           + (f"{len(bad)} won't fit" if bad else "everything fits")]
    for r in bad:
        p = r["problems"][0]
        more = len(r["problems"]) - 1
        out.append(f"  {r['file']}, line {p['line']}: {p['what']}" + (f" (and {more} more)" if more else ""))
    return out
