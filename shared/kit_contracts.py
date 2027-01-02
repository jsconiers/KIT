"""kit_contracts: the JSON each command promises to the ones that read it (1.8.49), kept as examples in shared/contracts.json and
tested before every release.

  shape(value)            the value's skeleton: {"key": shape}, [shape of its rows], or "text", "number", "true/false", "nothing"
  breaks(promised, now)   [what a reader would trip on]: a key that's gone, a value of another kind. A new key is fine
  callers(shared)         {command line's first words: [who reads it]}: every place in Kit's code or prompts that asks a Kit
                          command for JSON
  load(shared)            the examples: {"name", "run", "files", "config", "env", "exits", "shape"}; "program" names one it needs, and
                          "posix" says its stand-in (a file under bin/, which can be run) is a shell script
  run(entry, shared)      (exit code, the JSON it printed or None, what it said) in a throwaway Kit of its own

An example is a command run on invented records in kit-sandbox's throwaway Kit. Standard library only.
"""
import ast
import datetime as dt
import importlib.machinery
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess

FLAGS = {"--json", "--as-json", "--json-out"}
DAY = dt.date(2027, 1, 12)


def shape(v):
    if isinstance(v, bool):
        return "true/false"
    if v is None:
        return "nothing"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "text"
    if isinstance(v, list):
        out = None
        for x in v:
            out = shape(x) if out is None else merge(out, shape(x))
        return [out] if out is not None else []
    # A table keyed by names or dates is one shape for every row, not a promise of those keys
    if v and all(re.search(r"[^a-z0-9_]", str(k)) for k in v):
        out = None
        for x in v.values():
            out = shape(x) if out is None else merge(out, shape(x))
        return {"*": out}
    return {k: shape(x) for k, x in sorted(v.items())}


def merge(a, b):
    """The shape of a value that's sometimes A and sometimes B."""
    if a == b:
        return a
    if isinstance(a, dict) and isinstance(b, dict):
        if ("*" in a) != ("*" in b):
            keyed, plain = (a, b) if "*" in a else (b, a)
            each = keyed["*"]
            for v in plain.values():           # every row's shape counts, whichever way its table was written (1.10.2)
                each = merge(each, v)
            return {"*": each}
        return {k: merge(a[k], b[k]) if k in a and k in b else maybe(a.get(k, b.get(k))) for k in sorted(set(a) | set(b))}
    if isinstance(a, list) and isinstance(b, list):
        return a if not b else b if not a else [merge(a[0], b[0])]
    kinds = []
    for x in (a, b):
        kinds += x["or"] if isinstance(x, dict) and set(x) == {"or"} else [x]
    return {"or": sorted({json.dumps(k, sort_keys=True): k for k in kinds}.values(), key=lambda k: json.dumps(k, sort_keys=True))}


def maybe(a):
    return a if isinstance(a, dict) and set(a) == {"or"} and "missing" in a["or"] else merge(a, "missing")


def fits(want, got):
    return not breaks(want, got)


def breaks(want, got, at=""):
    here = at or "the whole answer"
    if isinstance(want, dict) and set(want) == {"or"}:
        some = got["or"] if isinstance(got, dict) and set(got) == {"or"} else [got]
        bad = [g for g in some if not any(fits(w, g) for w in want["or"])]
        closest = next((w for w in want["or"] if type(w) is type(bad[0]) and isinstance(w, (dict, list))), None) if bad else None
        return breaks(closest, bad[0], at) if closest is not None else [f"{here} is {name(bad[0])} now"] if bad else []
    if isinstance(got, dict) and set(got) == {"or"}:
        return [b for g in got["or"] for b in breaks(want, g, at)][:1]
    if isinstance(want, dict) and isinstance(got, dict):
        if "*" in want:
            rows = [got["*"]] if "*" in got else list(got.values())
            return [b for g in rows for b in breaks(want["*"], g, f"{at}.(each)".strip("."))]
        out = []
        for k, w in want.items():
            path = f"{at}.{k}".strip(".")
            if k not in got:
                if not (isinstance(w, dict) and set(w) == {"or"} and "missing" in w["or"]):
                    out.append(f"{path} is gone")
            else:
                out += breaks(w, got[k], path)
        return out
    if isinstance(want, list) and isinstance(got, list):
        return breaks(want[0], got[0], f"{at}[]") if want and got else []
    return [] if want == got else [f"{here} was {name(want)}, and is {name(got)} now"]


def name(s):
    return "a list" if isinstance(s, list) else "a set of keys" if isinstance(s, dict) else s


# ---- who reads a command's JSON ------------------------------------------------------------------------------------
TOOL = re.compile(r"(?:.*/)?(kit-[a-z0-9-]+|todo)")


def _python(p):
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if p.suffix != ".py" and not (text.startswith("#!") and "python" in text.split("\n", 1)[0]):
        return None
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


def callers(shared, extra=()):
    shared, out = pathlib.Path(shared), {}
    files = [p for d in (shared, shared / "bin", shared / "morning") + tuple(extra) if pathlib.Path(d).is_dir()
             for p in sorted(pathlib.Path(d).iterdir()) if p.is_file()]
    for p in files:
        if p.suffix == ".md":
            for m in re.finditer(r"\b(kit-[a-z0-9-]+)((?: [a-z][a-z-]*)*)(?: \S+)*? (?:--json|--as-json|--json-out)\b", p.read_text(encoding="utf-8", errors="replace")):
                out.setdefault((m.group(1) + m.group(2)).strip(), set()).add(p.name)
            continue
        tree = _python(p)
        for n in ast.walk(tree) if tree else []:
            els = n.elts if isinstance(n, (ast.List, ast.Tuple)) else n.args if isinstance(n, ast.Call) else None
            if not els:
                continue
            if isinstance(n, (ast.List, ast.Tuple)):    # a table of commands isn't one command
                els = [x for x in els if not isinstance(x, (ast.List, ast.Tuple))]
            words = [c.value for x in els for c in ast.walk(x) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
            at = next((i for i, w in enumerate(words) if TOOL.fullmatch(w)), None)
            if at is None or not FLAGS & set(words) or p.name == TOOL.fullmatch(words[at]).group(1):
                continue
            line = [TOOL.fullmatch(words[at]).group(1)]
            for w in words[at + 1:]:
                if not re.fullmatch(r"[a-z][a-z-]*", w):
                    break
                line.append(w)
            out.setdefault(" ".join(line), set()).add(p.name)
    return {k: sorted(v) for k, v in sorted(out.items())}


def missing(entries, asked):
    """The command lines someone reads that no example covers."""
    have = [" ".join(e["run"]) for e in entries]
    return [(k, who) for k, who in asked.items() if not any((h + " ").startswith(k + " ") for h in have)]


def load(shared):
    return json.loads((pathlib.Path(shared) / "contracts.json").read_text(encoding="utf-8"))["examples"]


def written(doc):
    """contracts.json's text: an example to a block, its answer on one line."""
    rows = []
    for e in doc["examples"]:
        rows.append("  {\n" + ",\n".join(f"   {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in e.items()) + "\n  }")
    return "{\n \"about\": " + json.dumps(doc["about"]) + ",\n \"examples\": [\n" + ",\n".join(rows) + "\n ]\n}\n"


def sandbox(shared):
    path = pathlib.Path(shared) / "bin" / "kit-sandbox"
    loader = importlib.machinery.SourceFileLoader("kit_sandbox_tool", str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("kit_sandbox_tool", loader))
    loader.exec_module(mod)
    return mod


def run(entry, shared, box=None):
    box = box or sandbox(shared)
    scratch, kit, env = box.scratch_kit(entry, DAY)
    env["KIT_NOW"] = f"{DAY}T10:00:00"
    try:
        for step in entry.get("setup") or []:
            r = subprocess.run(box.argv_for(step, scratch), cwd=str(kit), env=env, capture_output=True, text=True, timeout=300)
            if r.returncode:
                return r.returncode, None, f"setup {' '.join(step[:3])}: {(r.stderr or r.stdout).strip()[-300:]}"
        r = subprocess.run(box.argv_for(entry["run"], scratch), cwd=str(kit), env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=300, stdin=subprocess.DEVNULL)
    finally:
        shutil.rmtree(str(scratch), ignore_errors=True)
    try:
        return r.returncode, json.loads(r.stdout), r.stderr.strip()
    except ValueError:
        return r.returncode, None, (r.stderr or r.stdout).strip()[-400:]
