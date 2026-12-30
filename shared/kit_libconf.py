"""kit_libconf: the library's settings, library/collections.json, and what they say of a file: its collection, its tags, whether it's left out, whether
it's work, and whether a texted question may see it (1.9.13; moved out of kit-library, word for word). Nothing here opens the catalog.
"""
import fnmatch
import functools
import json
import os
import pathlib

import kit_closed
import kit_libbase as base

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


def output_kind(cfg, path):
    """The output kind (letters, reports, ...) a file in Kit Output sits under, or None."""
    root = output_root(cfg)
    if not _under(path, root):
        return None
    first = pathlib.Path(path).resolve().relative_to(root.resolve()).parts[:1]
    for k, v in cfg["output"]["kinds"].items():
        if first and first[0].lower() == str(v).lower():
            return k
    return None


def work_reason(cfg, path, coll_name=None, tags=()):
    """Why a document (or a file in Kit Output) is work or confidential, or None."""
    names = {coll_name} if coll_name else set()
    names |= {c["name"] for folder, c in folder_pairs(cfg) if _under(path, folder)}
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
    kind = output_kind(cfg, path)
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


def text_closed_reason(cfg, path, coll_name=None, tags=()):
    """Why a document is closed to texted questions (text-safe mode), or None."""
    why = work_reason(cfg, path, coll_name, tags)
    if why:
        return why
    folder = kit_closed.folder_of(path, "text", base.KIT)             # links followed, and capitals don't open a door (1.9.7)
    if folder:
        return f"Kit's {folder}/ folder is closed to texts"
    if output_kind(cfg, path) in base.TEXT_CLOSED_KINDS:
        return f"{output_kind(cfg, path)} are closed to texts"
    return None
