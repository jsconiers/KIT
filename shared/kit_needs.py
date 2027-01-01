"""kit_needs: what a command needs, read from its code (1.8.48), for kit-commands needs. Nothing is run.

  needs(name, shared)   {"command", "modules", "reads", "writes", "settings", "programs", "can_do_without", "commands"}

Files are the ones the code names under Kit's folder; a name made up as it runs shows as "...". It follows the shared modules
a command loads and the settings they read. It can miss what's put together at run time, so it's a list to start from.

Each file is read once for each version of it (1.9.8): a shared module that sixty commands load used to be read sixty times, which
made the settings page take nine seconds to open on an older Python. A command's answer is kept while none of its files has changed.
"""
import ast
import contextlib
import pathlib
import re

WRITES = re.compile(r"(?i)write|save|replace|unlink|dump|chmod|append|remove|rmtree|touch|store|rename|copy")
SHELL = {"python3", "python", "sh", "bash", "zsh", "cmd", "nice", "perl", "env"}
WHOLE = ("KIT", "kd.KIT", "q.KIT", "kq.KIT")


_LOADS = {}            # a shared module's file -> (its stamp, the modules it loads, the programs it can do without)
_ANSWERS = {}          # (the shared folder, a command) -> (the stamp of each file and folder it was read from, the answer)


def _tree(path):
    try:
        return ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return None


_STILL = []            # while a caller goes through many commands at once: {a file: its stamp}


@contextlib.contextmanager
def still():
    """Going through many commands in one go (1.10.1): each file is asked about once, not once for each command that loads it. On a slow
    disk `kit-sections unread` asked 6,000 times about 1,100 files."""
    _STILL.append({})
    try:
        yield
    finally:
        _STILL.pop()


def _stamp(path):
    """What says a file is the one read before: when it was last written, and its size. None when it isn't there."""
    held = _STILL[-1] if _STILL else {}
    if str(path) not in held:
        try:
            st = pathlib.Path(path).stat()
            held[str(path)] = (st.st_mtime_ns, st.st_size)
        except OSError:
            held[str(path)] = None
    return held[str(path)]


def _loads(path):
    """(the modules a shared module loads, the programs it can do without), or (None, None) when it can't be read."""
    stamp, had = _stamp(path), _LOADS.get(str(path))
    if had is None or had[0] != stamp:
        t = _tree(path)
        x = None
        if t is not None:
            x = Reader()
            x.visit(t)
        had = _LOADS[str(path)] = (stamp, None if x is None else frozenset(x.mods), None if x is None else frozenset(x.optional))
    return had[1], had[2]


def _name(n):
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        return (_name(n.value) + "." if _name(n.value) else "") + n.attr
    return ""


class Reader(ast.NodeVisitor):
    def __init__(self):
        self.paths, self.uses, self.mods, self.settings = {}, {}, set(), set()
        self.programs, self.optional, self.commands, self.nested = set(), set(), set(), []

    def path(self, n):
        """A path under Kit's folder that an expression names, or None."""
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
            left = self.path(n.left)
            if left is None:
                return None
            r = n.right
            part = r.value if isinstance(r, ast.Constant) and isinstance(r.value, str) else "".join(
                str(v.value) if isinstance(v, ast.Constant) else "..." for v in r.values) if isinstance(r, ast.JoinedStr) else "..."
            return f"{left}/{part}".lstrip("/")
        name = _name(n)
        if name in WHOLE or name.endswith(".KIT"):
            return ""
        if isinstance(n, ast.Call) and _name(n.func).split(".")[-1] in ("kit_dir", "kit") and not n.args:
            return ""
        return self.paths.get(name)

    def visit_Assign(self, node):
        got = self.path(node.value) if isinstance(node.value, (ast.BinOp, ast.Name, ast.Attribute)) else None
        if got:
            for t in node.targets:
                if isinstance(t, ast.Name):
                    self.paths[t.id] = got
        self.generic_visit(node)

    def visit_Import(self, node):
        self.mods |= {a.name for a in node.names if a.name.startswith("kit_")}

    def visit_ImportFrom(self, node):
        if (node.module or "").startswith("kit_"):
            self.mods.add(node.module)

    def note(self, n, writes):
        for x in ast.walk(n):
            p = self.path(x) if isinstance(x, (ast.BinOp, ast.Name, ast.Attribute)) else None
            if p:
                self.uses.setdefault(p, set()).add("w" if writes else "r")

    def visit_Call(self, node):
        fn = _name(node.func) or (node.func.attr if isinstance(node.func, ast.Attribute) else "")
        last = fn.split(".")[-1]
        first = node.args[0] if node.args else None
        text = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
        if last in ("setting", "number_setting", "Cfg") and text and re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", text):
            self.settings.add(text)
        if last == "which" and text and not text.startswith("kit"):
            self.optional.add(text)
        if last in ("run", "Popen", "check_output", "call", "check_call") and isinstance(first, (ast.List, ast.BinOp)):
            head = first
            while isinstance(head, ast.BinOp):
                head = head.left
            if isinstance(head, ast.List) and head.elts and isinstance(head.elts[0], ast.Constant) and isinstance(head.elts[0].value, str):
                prog = pathlib.PurePosixPath(head.elts[0].value).name
                if prog not in SHELL:
                    (self.commands if prog.startswith("kit-") or prog in ("todo", "kitcal", "kitmail") else self.programs).add(prog)
        mode = next((a.value for a in node.args[1:2] if isinstance(a, ast.Constant) and isinstance(a.value, str)), "")
        writes = bool(WRITES.search(last)) and last not in ("read_text",) or last == "open" and bool(re.search(r"[wax+]", mode))
        if isinstance(node.func, ast.Attribute):
            self.note(node.func.value, writes)
        for a in node.args:
            self.note(a, writes)
        self.generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and re.fullmatch(r"kit-[a-z0-9-]+", node.value):
            self.commands.add(node.value)


def needs(name, shared):
    shared = pathlib.Path(shared)
    had = _ANSWERS.get((str(shared), name))
    if had is not None and all(_stamp(p) == stamp for p, stamp in had[0]):
        return None if had[1] is None else {k: list(v) if isinstance(v, list) else v for k, v in had[1].items()}
    read = [(shared, _stamp(shared)), (shared / "bin", _stamp(shared / "bin")), (shared / "bin" / name, _stamp(shared / "bin" / name))]
    got = _needs(name, shared, read)
    _ANSWERS[(str(shared), name)] = (read, got)
    return None if got is None else {k: list(v) if isinstance(v, list) else v for k, v in got.items()}


def _needs(name, shared, read):
    """The answer, worked out; READ gets each file it came from, with its stamp."""
    tree = _tree(shared / "bin" / name)
    if tree is None:
        return None
    r = Reader()
    r.visit(tree)
    for n in ast.walk(tree):                     # constants set after they're first used in a function above them
        if isinstance(n, ast.Assign):
            r.visit_Assign(n)
    r.visit(tree)
    out = {"command": name, "modules": set(r.mods), "settings": set(r.settings), "programs": set(r.programs),
           "optional": set(r.optional), "commands": {c for c in r.commands if c != name and (shared / "bin" / c).is_file()}
           | {c for c in r.commands if c in ("todo", "kitcal", "kitmail") and c != name}, "uses": dict(r.uses)}
    todo, seen = list(r.mods), set()
    while todo:
        m = todo.pop()
        if m in seen or _stamp(shared / f"{m}.py") is None:
            continue
        seen.add(m)
        read.append((shared / f"{m}.py", _stamp(shared / f"{m}.py")))
        mods, optional = _loads(shared / f"{m}.py")
        if mods is None:
            continue
        todo += sorted(mods)
        out["modules"] |= mods
        out["optional"] |= optional
    reads = sorted(p for p, how in out["uses"].items() if "w" not in how)
    writes = sorted(p for p, how in out["uses"].items() if "w" in how)
    keep = lambda ps: [p for p in ps if p.strip(".") and not any(q != p and q.startswith(p + "/") for q in ps)]  # noqa: E731
    return {"command": name, "modules": sorted(out["modules"]), "reads": keep(reads), "writes": keep(writes),
            "settings": sorted(out["settings"]), "programs": sorted(out["programs"] - out["optional"]),
            "can_do_without": sorted(out["optional"]), "commands": sorted(out["commands"])}


PLATFORM = re.compile(r"""os\.name\s*[!=]=|sys\.platform|platform\.system\(""")


def cost(name, root):
    """What keeping a command costs (1.9.3), counted in a clone or an installed Kit: its own lines and the shared code only it uses, the
    tests that run it, where it hooks in, and what's different on one system. None when it isn't written in Python."""
    root = pathlib.Path(root)
    shared = root / "shared"
    got = needs(name, shared)
    if got is None:
        return None
    read = lambda p: p.read_text(encoding="utf-8", errors="replace")  # noqa: E731
    lines = lambda t: sum(1 for x in t.splitlines() if x.strip() and not x.strip().startswith("#"))  # noqa: E731
    own = [shared / "bin" / name]
    texts = {p: read(p) for d in (shared / "bin", shared) for p in d.iterdir() if p.is_file() and p.suffix in ("", ".py", ".sh", ".ps1", ".zsh") and not p.name.startswith(".")}
    uses = lambda p, m: re.search(rf"\b{re.escape(m)}\b", texts.get(p, ""))  # noqa: E731
    todo, alone, common = list(got["modules"]), [], []
    for m in todo:
        f = shared / f"{m}.py"
        if not f.is_file():
            continue
        others = [p for p in texts if p not in own and p != f and uses(p, m) and (p.stem not in got["modules"])]
        (common if others else alone).append(m)
    own += [shared / f"{m}.py" for m in alone]
    whole = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
    tests = sorted(p.name for p in (root / "tests").glob("test_*.py") if whole.search(read(p))) if (root / "tests").is_dir() else []
    hooks = sorted(p.name for p, t in texts.items() if p not in own and p.name not in ("kit_commands.py", "kit_setup.py", "kit_permissions.py") and whole.search(
        "\n".join(x for x in t.splitlines() if not x.lstrip().startswith("#"))) and p.suffix in ("", ".sh", ".ps1", ".zsh", ".py"))
    where = [f.relative_to(root).as_posix() for d in ("docs", "kit", "agents", ".github") if (root / d).is_dir() for f in sorted((root / d).rglob("*"))
             if f.is_file() and f.suffix in (".md", ".yml") and whole.search(read(f))]
    return {"command": name, "lines": sum(lines(texts[p]) for p in own if p in texts), "own_modules": alone, "shared_modules": len(common), "tests": tests, "used_from": hooks,
            "platform_branches": sum(len(PLATFORM.findall(texts[p])) for p in own if p in texts), "settings": got["settings"], "programs": got["programs"] + got["can_do_without"],
            "writes": got["writes"], "documents": where}
