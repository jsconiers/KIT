"""kit_goback: what going back to an older Kit would lose sight of (1.9.0), before it's done.

  literals(files)         every word the code of a release uses as text: file names, and the names of fields in its records
  release(repo, version)  {path: text} of a release's shared code, from its tag in the clone or a release kit-update kept
  own(kit, version)       {path: text} of your own commands as they were with that version, from Kit's private history
  losing(kit, then, now)  [{"desk", "file", "whole", "fields": {name: how many records have it}}]

A field is one the older release can't keep when it's in your records, today's code names it, and the older code never does. A
file it never names is left where it is and not shown. Nothing is opened beyond Kit's own JSON records, and only names of fields
and counts come out. Standard library only.
"""
import json
import pathlib
import re
import subprocess

FIELD = re.compile(r"[a-z][a-z0-9_]{1,40}")
SKIP = {".git", ".install", "library", "releases", "node_modules"}
STATE_SKIP = {"undo", "logs", "cache", "tmp", "backups", "snapshots", "releases", "tests", "shared", "platform", "kit", "dist"}


_said = {}


def _constants(code):
    """Every text constant of compiled code, the names of keyword arguments among them."""
    todo = [code]
    while todo:
        x = todo.pop()
        if isinstance(x, str):
            yield x
        elif isinstance(x, (tuple, frozenset)):
            todo += x
        elif hasattr(x, "co_consts"):
            todo += x.co_consts


def literals(files):
    """(Read from the compiled code since 1.9.3, and once for a file two releases share: it took twelve seconds.)"""
    out = set()
    for name, text in files.items():
        if text not in _said:
            try:
                got = set(_constants(compile(text, name, "exec", dont_inherit=True)))
                got |= {w for s in got if len(s) < 200 for w in re.findall(r"[A-Za-z0-9_.-]+", s)}
            except (SyntaxError, ValueError):
                got = set(re.findall(r"[A-Za-z0-9_.-]+", text))
            _said[text] = got
        out |= _said[text]
    return out


def _python(name, text):
    return name.endswith(".py") or text.startswith("#!") and "python" in text.split("\n", 1)[0]


def _git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    return r.stdout if r.returncode == 0 else None


def _tree(repo, ref, *paths):
    listed = _git(repo, "ls-tree", "-r", "--name-only", ref, "--", *paths)
    out = {}
    for p in (listed or "").splitlines():
        if p.endswith((".json", ".png", ".docx", ".md", ".svg", ".woff2")):
            continue
        t = _git(repo, "show", f"{ref}:{p}")
        if t is not None and _python(p, t):
            out[p] = t
    return out


def folder(root, *subs):
    out = {}
    for sub in subs:
        d = pathlib.Path(root) / sub
        for p in sorted(d.iterdir()) if d.is_dir() else []:
            if p.is_file():
                try:
                    t = p.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                if _python(p.name, t):
                    out[f"{sub}/{p.name}"] = t
    return out


def release(repo, kit, version):
    kept = sorted((pathlib.Path(kit) / ".install/releases").glob(f"{version}-*"))
    if kept:
        return folder(kept[-1], "shared", "shared/bin")
    if pathlib.Path(repo).is_dir() and _git(repo, "rev-parse", "-q", "--verify", f"v{version}^{{commit}}"):
        return _tree(repo, f"v{version}", "shared")
    return None


def own(kit, version):
    for c in (_git(kit, "log", "--format=%H", "-60", "--", ".install/VERSION.json") or "").split():
        try:
            if json.loads(_git(kit, "show", f"{c}:.install/VERSION.json") or "{}").get("version") == version:
                return _tree(kit, c, ".install/bin")
        except ValueError:
            continue
    return None


def records(kit):
    """Kit's own JSON records: (name under Kit's folder, what's in it)."""
    kit = pathlib.Path(kit)
    for p in sorted(kit.rglob("*.json")):
        rel = p.relative_to(kit)
        if rel.parts[0] in SKIP - {".install"} or rel.parts[0] == ".install" and (len(rel.parts) < 3 or rel.parts[1] in STATE_SKIP) \
                or p.is_symlink() or p.stat().st_size > 5_000_000:
            continue
        try:
            yield rel.as_posix(), json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue


def fields(value, out=None):
    """{field: how many times it's there with something in it}, at any depth."""
    out = {} if out is None else out
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str) and FIELD.fullmatch(k) and v not in (None, "", [], {}):
                out[k] = out.get(k, 0) + 1
            fields(v, out)
    elif isinstance(value, list):
        for v in value:
            fields(v, out)
    return out


def losing(kit, then, now):
    out = []
    for rel, data in records(kit):
        parts = pathlib.PurePosixPath(rel).parts
        desk = ("Kit's own state" if parts[0] == ".install" else parts[0] if len(parts) > 1 else pathlib.PurePosixPath(rel).stem)
        # A file with a fixed name is known by it; one named for what it holds (author/books/TITLE.json), by its folder.
        word = parts[-1] if parts[-1] in now else next((w for w in reversed(parts[:-1]) if w in now), None)
        if word and word not in then:
            size = max([len(v) for v in ([data] + list(data.values()) if isinstance(data, dict) else [data])
                        if isinstance(v, (list, dict))] + [1])
            out.append({"desk": desk, "file": rel, "whole": True, "records": size, "fields": {}})
            continue
        new = {k: n for k, n in sorted(fields(data).items()) if k in now and k not in then}
        if new:
            out.append({"desk": desk, "file": rel, "whole": False, "records": max(new.values()), "fields": new})
    return out


def lines(found, version):
    """What to print, by desk."""
    if not found:
        return [f"Nothing in your records is newer than Kit {version} can read."]
    out = [f"Going back to Kit {version}: these records stay on disk, but that version doesn't show them, and may drop the "
           "newer fields when it next saves the file."]
    for desk in sorted({f["desk"] for f in found}):
        out.append(f"{desk}:")
        for f in (f for f in found if f["desk"] == desk):
            if f["whole"]:
                out.append(f"  {f['file']}: all of it ({f['records']} record{'s' if f['records'] != 1 else ''})")
            else:
                out.append(f"  {f['file']}: " + ", ".join(f"{k} (in {n})" for k, n in f["fields"].items()))
    out.append("Copy these files first if you may want them: kit-backup run")
    return out


def main(kit, repo, version):
    root = pathlib.Path(kit) / ".install"
    now = folder(root, "shared", "shared/bin", "bin")
    old = release(repo, kit, version)
    if old is None:
        return None
    mine = own(kit, version)
    if mine is None:          # no private history of that version: your own commands are taken as unchanged
        mine = folder(root, "bin")
    return losing(kit, literals({**old, **mine}), literals(now))
