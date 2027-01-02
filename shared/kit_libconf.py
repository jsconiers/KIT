"""kit_libconf: the library's settings, library/collections.json, and what they say of a file: its collection, its tags, whether it's left out, whether
it's work, and whether a texted question may see it (1.9.13; moved out of kit-library, word for word). Nothing here opens the catalog.
"""
import fnmatch
import functools
import json
import os
import pathlib
import unicodedata

import kit_closed
import kit_libbase as base

NO_MIRROR = base.STATE / "no-mirror.txt"          # delivered files that came from work material

DEFAULT_KINDS = {"letters": "Letters", "preaching": "Sermon Prep", "content": "Content", "receipts": "Receipts",
                 "reports": "Reports", "research": "Research", "other": "Other"}
DEFAULT_CONFIG = {"version": 1,
                  "output": {"folder": "~/Documents/Kit Output", "kinds": DEFAULT_KINDS, "mirror": ""},
                  "ocr": {"pdf": True, "max_pages": 60},
                  "skip": ["~$*", ".~lock*", "*.tmp", "Thumbs.db", "desktop.ini", "*.lnk"],
                  "collections": [], "tags": {}}


def load_config():
    if not base.CONFIG.exists():
        return json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        cfg = json.loads(base.CONFIG.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise base.Fail(f"{base.tilde(base.CONFIG)} isn't valid JSON ({e}); fix it or restore it from git")
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, json.loads(json.dumps(v)))
    cfg["output"].setdefault("folder", DEFAULT_CONFIG["output"]["folder"])
    kinds = cfg["output"].setdefault("kinds", {})
    for k, v in DEFAULT_KINDS.items():          # a kind added in a later version shows up on its own
        kinds.setdefault(k, v)
    for c in cfg["collections"]:
        c.setdefault("label", c["name"].replace("-", " ").title())
        c.setdefault("folders", [])
        c.setdefault("tags", [])
        c.setdefault("rules", [])
        c.setdefault("exclude", [])
    return cfg


def save_config(cfg):
    base.LIBRARY.mkdir(parents=True, exist_ok=True)
    cfg.pop("_pairs", None)
    tmp = base.CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(base.CONFIG)


def collection(cfg, name):
    for c in cfg["collections"]:
        if c["name"] == name or c.get("label", "").lower() == name.lower():
            return c
    raise base.Fail(f"no collection named {name!r} (kit-library collections lists them)")


def folder_pairs(cfg):
    """(folder path, collection), most specific folder first (worked out once per run)."""
    if "_pairs" not in cfg:
        pairs = [(base.expand(f).resolve(), c) for c in cfg["collections"] for f in c["folders"]]
        cfg["_pairs"] = sorted(pairs, key=lambda p: len(str(p[0])), reverse=True)
    return cfg["_pairs"]


def owner(cfg, path):
    """The collection a file belongs to (the most specific folder holding it), and its path inside."""
    for folder, c in folder_pairs(cfg):
        try:
            rel = pathlib.Path(path).relative_to(folder)
        except ValueError:
            continue
        return c, folder, str(rel)
    return None, None, None


def tags_for(cfg, path):
    """A file's tags: every collection holding it (nested ones too) and every rule that matches."""
    tags = set()
    for folder, c in folder_pairs(cfg):
        try:
            rel = str(pathlib.Path(path).relative_to(folder))
        except ValueError:
            continue
        tags.update(c.get("tags", []))
        for rule in c.get("rules", []):
            if base.matches(rule.get("match", ""), rel):
                tags.update(rule.get("tags", []))
    return sorted(base.slug(t) for t in tags if base.slug(t))


def excluded(cfg, coll, rel):
    name = os.path.basename(rel)
    if any(fnmatch.fnmatch(name.lower(), p.lower()) for p in cfg.get("skip", [])):
        return True
    return any(base.matches(p, rel) for p in coll.get("exclude", []))


def output_root(cfg):
    return base.expand(cfg["output"]["folder"])


def _under(path, root):
    try:
        pathlib.Path(path).resolve().relative_to(pathlib.Path(root).resolve())
        return True
    except (ValueError, OSError):
        return False


class Places:
    """Where files really are, for a search's worth of them (1.10.1): each folder's links are followed once, not again for every file in it, and
    so are the collections' folders and the output folder's. Asked file by file, a texted search took half a minute in a library of 50,000."""

    def __init__(self, cfg):
        self.folders = {}
        self.pairs = [(pathlib.Path(folder).resolve(), c) for folder, c in folder_pairs(cfg)]
        self.output = output_root(cfg).resolve()
        self.closed = self.held = None

    def real(self, path):
        folder, name = os.path.split(path)
        if os.name == "nt" or not os.path.isabs(path) or name in ("", ".", ".."):
            return str(pathlib.Path(path).resolve())
        if folder not in self.folders:
            self.folders[folder] = os.path.realpath(folder)
        at = os.path.join(self.folders[folder], name)
        return os.path.realpath(at) if os.path.islink(at) else at

    def closed_folder(self, path):
        """The folder closed to texts it's in, by name, or "": links followed, and capitals don't open a door (1.9.7)."""
        self.closed = self.closed or kit_closed.finder("text", base.KIT)
        at = os.path.expanduser(path)
        return self.closed(os.path.realpath(at) if os.name == "nt" else self.real(at))


def _plain(path):
    return unicodedata.normalize("NFC", path).casefold()     # one file however its name is spelled


def no_mirror_paths():
    """The delivered files that came from work material, by where they are. A list that can't be read stops what asks: it isn't an empty one (1.10.2)."""
    try:
        return {_plain(ln.strip()) for ln in NO_MIRROR.read_text(encoding="utf-8").splitlines() if ln.strip()}
    except FileNotFoundError:
        return set()
    except (OSError, ValueError) as e:
        raise base.Fail(f"{base.tilde(NO_MIRROR)}, the list of documents kept off the phone, can't be read ({type(e).__name__}), so nothing goes")


def _within(at, root):
    """The parts of AT below ROOT (none when it's ROOT itself), or None when it isn't in it. Both are real paths."""
    if os.name != "nt" and not at.startswith(str(root)):
        return None                                         # the quick no: most files aren't in most folders
    try:
        return pathlib.PurePath(at).relative_to(root).parts
    except ValueError:
        return None


def output_kind(cfg, path, places=None):
    """The output kind (letters, reports, ...) a file in Kit Output sits under, or None."""
    places = places or Places(cfg)
    first = _within(places.real(path), places.output)
    for k, v in cfg["output"]["kinds"].items():
        if first and first[0].lower() == str(v).lower():
            return k
    return None


def work_reason(cfg, path, coll_name=None, tags=(), places=None):
    """Why a document (or a file in Kit Output) is work or confidential, or None."""
    places = places or Places(cfg)
    at = places.real(path)
    if places.held is None:
        places.held = no_mirror_paths()
    if _plain(at) in places.held:                           # the phone copy alone asked this: a fetch sent it, and a texted show read it (1.10.2)
        return "it was made from work material"
    names = {coll_name} if coll_name else set()
    names |= {c["name"] for folder, c in places.pairs if _within(at, folder) is not None}
    for c in cfg["collections"]:
        if c["name"] not in names:
            continue
        cls = str(c.get("classification") or "").lower()
        if cls in base.WORK_CLASSES:
            return f"the {c.get('label', c['name'])} collection is marked {cls}"
        hit = base.WORK_CLASSES & {base.slug(t) for t in c.get("tags", [])}
        if hit:
            return f"the {c.get('label', c['name'])} collection is tagged {sorted(hit)[0]}"
    hit = base.WORK_CLASSES & {base.slug(t) for t in (tags.split() if isinstance(tags, str) else tags)}
    if hit:
        return f"it's tagged {sorted(hit)[0]}"
    kind = output_kind(cfg, path, places)
    cls = str((cfg["output"].get("classification") or {}).get(kind or "", "")).lower()
    if cls in base.WORK_CLASSES:
        return f"the {kind} output kind is marked {cls}"
    return None


def text_closed():
    """TEXT_CLOSED, and the folders you've declared private or care (kit-privacy declare; 1.9.1)."""
    return kit_closed.closed_for("text", base.KIT)


def hold_for_texts():
    """Answering a texted question (text-safe mode): from here on, any file opened under a folder closed to texts is refused where it's
    opened, whichever line asks (1.9.7; kit_closed.hold). The catalog and this command's own files are in .install, which it may read."""
    if "text" not in kit_closed.held():
        kit_closed.hold("text", base.KIT)


text_closed = functools.lru_cache(maxsize=None)(text_closed)     # read once a run


def text_closed_reason(cfg, path, coll_name=None, tags=(), places=None):
    """Why a document is closed to texted questions (text-safe mode), or None. Asked of a long list, hand it one Places for all of them."""
    places = places or Places(cfg)
    why = work_reason(cfg, path, coll_name, tags, places)
    if why:
        return why
    folder = places.closed_folder(path)
    if folder:
        return f"Kit's {folder}/ folder is closed to texts"
    kind = output_kind(cfg, path, places)
    return f"{kind} are closed to texts" if kind in base.TEXT_CLOSED_KINDS else None
