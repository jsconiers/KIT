"""kit_filetypes: the outside file formats Kit makes and reads (1.9.13), for `kit-formats files`.

  table(install)         {format: {"what", "endings", "read", "make", "named", "samples"}} from shared/data/filetypes.json, with your own
                         desks' part (.install/guards.d/*.json, "filetypes") added. read, make, and named are files of Kit's code; named
                         is one that only goes by the ending (a list, a copy, a search) and never opens the file
  scan(install)          {ending: {file of code: [line, ...]}}: each ending Kit's Python names, comments and help text left out
  problems(install)      what the code names and the table doesn't: a format nobody listed, or a file of code new to one that is
  commands(install)      {file of code: [the commands that use it]}: a command answers for itself and for each module it loads
  version(path)          what a sample says its own version is, from inside the file

The samples are in tests/fixtures/formats; tests/test_1913_arch.py reads each with the code that reads it for you, checks its version
against the file, and fails when a command starts reading a format that isn't listed. Read only. What it can't see: a format opened
with no ending named, a shell script, and the Swift and AppleScript helpers. A version nobody kept a sample of isn't claimed.
"""
import ast
import json
import pathlib
import re
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ENDING = re.compile(r"^\*?\.([a-z][a-z0-9]{1,8})$")


def _load(install):
    """(the formats, the endings that aren't an outside format, what couldn't be used)."""
    out, own, bad = {}, set(), []
    extra = pathlib.Path(install) / "guards.d"
    for f in [HERE / "data" / "filetypes.json"] + (sorted(extra.glob("*.json")) if extra.is_dir() else []):
        try:
            got = json.loads(f.read_text(encoding="utf-8-sig"))
            got = got if f.name == "filetypes.json" else got.get("filetypes") or {}
            for name, row in (got.get("formats") or {}).items():
                mine = out.setdefault(name, {"what": name, "endings": [], "read": [], "make": [], "named": [], "samples": []})
                for k, v in row.items():
                    mine[k] = v if k == "what" else mine[k] + [x for x in v if x not in mine[k]]
            own |= set(got.get("not_outside") or [])
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            bad.append(f"{f.name} can't be used: {e or type(e).__name__}")
    return out, own, bad


def table(install):
    return _load(install)[0]


def _code(install):
    install = pathlib.Path(install)
    for base in (install / "shared", install / "bin"):
        for p in sorted(base.rglob("*")) if base.is_dir() else []:
            if p.is_file() and p.suffix in ("", ".py") and "__pycache__" not in p.parts:
                try:
                    text = p.read_text(encoding="utf-8")
                    if p.suffix or "python" in text.split("\n", 1)[0]:
                        yield p.relative_to(install).as_posix(), ast.parse(text)
                except (OSError, UnicodeDecodeError, SyntaxError):
                    continue


def scan(install, known=()):
    alt = "|".join(sorted(map(re.escape, known), key=len, reverse=True))
    loose = re.compile(r"\.(" + alt + r")(?![a-z0-9(])|\.\((?:\?:)?[a-z0-9|?\[\]]*?\b(" + alt + r")\b") if alt else None
    out = {}
    for name, tree in _code(install):
        helps = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        for n in ast.walk(tree):
            if not isinstance(n, ast.Constant) or not isinstance(n.value, str) or id(n) in helps or len(n.value) > 400:
                continue
            m, found = ENDING.match(n.value), set()
            if m:
                found.add(m.group(1))
            elif loose and not re.search(r"\s\S+\s\S+\s", n.value):                    # a file's name or a pattern, not a sentence
                found = {a or b for a, b in loose.findall(n.value.lower())} - {"xml"}       # a part inside an Office file isn't an .xml file
            for e in found:
                out.setdefault(e, {}).setdefault(name, []).append(n.lineno)
    return out


def problems(install):
    formats, own, bad = _load(install)
    of = {e: f for f, r in formats.items() for e in r["endings"]}
    for e, files in sorted(scan(install, of).items()):
        if e in of:
            r = formats[of[e]]
            for f, at in sorted(files.items()):
                if f not in r["read"] + r["make"] + r["named"]:
                    bad.append(f"{f} (line {at[0]}) names .{e}, and isn't listed under {of[e]}")
        elif e not in own:
            f, at = sorted(files.items())[0]
            bad.append(f"{f} (line {at[0]}) names .{e}, a format that isn't listed")
    here = {n for n, _t in _code(install)}
    for name, r in formats.items():
        bad += [f"{name}: {f} is listed and isn't here" for f in r["read"] + r["make"] + r["named"] if f not in here]
    return bad


def commands(install):
    loads, isa = {}, {}
    for name, tree in _code(install):
        mods = set()
        for n in ast.walk(tree):
            mods |= {a.name for a in n.names} if isinstance(n, ast.Import) else {n.module} if isinstance(n, ast.ImportFrom) and n.module else set()
            m = re.match(r"(_?[a-z][a-z0-9_]+)(?:\.\w+)?$", n.value) if isinstance(n, ast.Constant) and isinstance(n.value, str) else None
            mods |= {m.group(1)} if m and "_" in m.group(1) else set()                 # a module loaded by its name: "kit_kitself.cmd_pack"
        loads[name], isa[name] = mods, "." not in name.rsplit("/", 1)[-1]
    out = {}
    for name in loads:
        stem = pathlib.PurePosixPath(name).stem
        out[name] = [name.rsplit("/", 1)[-1]] if isa[name] else sorted(c.rsplit("/", 1)[-1] for c, m in loads.items() if isa[c] and stem in m)
    return out


# ------------------------------------------------------------------ what a sample says of itself
def version(path):
    p = pathlib.Path(path)
    data = p.read_bytes()
    head = data[:2000].decode("latin-1")
    if data[:5] == b"%PDF-":
        return "PDF " + head[5:8]
    if data[:4] == b"\xd0\xcf\x11\xe0":
        return "Office 97-2003"
    if data[:2] == b"PK":
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            if "mimetype" in names:
                part = z.read("content.xml" if "content.xml" in names else next(n for n in names if n.endswith(".opf"))).decode("utf-8", "replace")
                m = re.search(r'(?:office:version|<package[^>]*\bversion)="([^"]+)"', part)
                return ("OpenDocument " if "content.xml" in names else "EPUB ") + (m.group(1) if m else "with no version")
            main = next((n for n in ("word/document.xml", "ppt/presentation.xml", "xl/workbook.xml", "visio/document.xml") if n in names), None)
            if not main:
                return "zip"
            if main.startswith("visio"):
                return "Visio 2013 file format"
            return "Office Open XML, " + ("strict" if b"purl.oclc.org" in z.read(main) else "transitional")
    m = re.search(r"BEGIN:V(?:CALENDAR|CARD)[\s\S]*?\nVERSION:([\d.]+)", head)
    if m:
        return ("iCalendar " if "VCALENDAR" in head and m.group(1) != "1.0" else "vCalendar " if "VCALENDAR" in head else "vCard ") + m.group(1)
    m = re.match(r"\{\\rtf(\d)", head)
    if m:
        return "RTF " + m.group(1)
    if "<mxfile" in head or "<mxGraphModel" in head:
        return "draw.io, " + ("plain" if "<mxGraphModel" in head else "packed")
    m = re.search(r"(?i)<!doctype html(?: public \"-//(?:w3c|ietf)//dtd x?html ([\d.]+))?", head)
    if m:
        return "HTML " + (m.group(1) or "5")
    m = re.search(r"(?im)^mime-version: *([\d.]+)", head)
    if m:
        return "MIME " + m.group(1)
    m = re.search(r"OFXHEADER:100[\s\S]*?VERSION:(\d+)|<\?OFX[^>]*\bVERSION=\"(\d+)\"", head)
    if m:
        return "OFX " + (m.group(1) or m.group(2))
    return "WAV" if data[:4] == b"RIFF" else "WebVTT" if head.lstrip("\xef\xbb\xbf").startswith("WEBVTT") else "no version of its own"


def cmd_files(argv):
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    install = HERE.parent                                      # the code that's running, whichever Kit's folder is in use
    as_json, check = desk.flag(argv, "--json"), desk.flag(argv, "--check")
    want = argv[0].lower().lstrip(".") if argv else ""
    if len(argv) > 1 or want.startswith("-"):
        raise desk.Fail("kit-formats files [FORMAT or ENDING] [--check] [--json]")
    if check:
        if want:
            raise desk.Fail("--check looks at every format Kit's code names, so it takes no FORMAT")
        bad = problems(install)
        if as_json:
            print(json.dumps({"formats_listed": len(table(install)), "all_listed": not bad, "problems": bad}, indent=1, ensure_ascii=False))
            return 1 if bad else 0
        print("\n".join(bad) if bad else "Every file format Kit's code names is listed.")
        return 1 if bad else 0
    formats, _own, bad = _load(install)
    who = commands(install)
    rows = {n: dict(r, read_by=sorted({c for f in r["read"] for c in who.get(f, [])}), made_by=sorted({c for f in r["make"] for c in who.get(f, [])})) for n, r in formats.items() if not want or want in (n, *r["endings"])}
    if not rows:
        raise desk.Fail(f"no format {want} is listed: " + ", ".join(formats))
    if as_json:
        print(json.dumps({"formats": rows, "problems": bad}, indent=1, ensure_ascii=False))
        return 0
    for n, r in rows.items():
        print(f"{n}: {r['what']} ({', '.join('.' + e for e in r['endings'])})")
        for k, label in (("read_by", "read by"), ("made_by", "made by")):
            print(f"  {label}: " + (", ".join(r[k] if want else r[k][:6]) + (f", and {len(r[k]) - 6} more" if len(r[k]) > 6 and not want else "") if r[k] else "nothing"))
        good = [s for s in r["samples"] if s["read"]]
        first = " as the oldest" if len({s["version"] for s in good}) > 1 and all(re.search(r"\d", s["version"]) for s in good) else ""
        print("  read in the tests: " + (f"{good[0]['version']}{first}; then " if first else "") * bool(good) + ("; ".join(dict.fromkeys(s["version"] for s in good[1 if first else 0:])) or "no sample is kept, so no version is claimed") + (f". Needs {good[0]['needs']}" if good and good[0].get("needs") else ""))
        for s in r["samples"]:
            if not s["read"]:
                print(f"  not read by {s['by']}: {s['version']}" + (f" ({', '.join(who.get('shared/' + s['by'] + '.py', [])[:6])}, ...)" if want else ""))
    for b in bad:
        print(b)
    if not want:
        print("kit-formats files FORMAT gives every command. A command is listed for what it does itself and for each module of Kit's it loads.")
    return 0
