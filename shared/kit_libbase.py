"""kit_libbase: where the library keeps its things, and the small helpers its parts share (1.9.13). Moved out of kit-library with the rest of its
parts: kit_libconf (collections.json, and what a file's place says about it), kit_libcatalog (the catalog, and reading the folders into it), kit_libtags
(the collection and tag commands), kit_libword (Markdown to Word), and kit_libout (deliveries and the phone mirror). Each imports only the ones before
it, and kit-library, which keeps search, show and index, imports them all. Standard library only.
"""
import datetime as dt
import fnmatch
import os
import pathlib
import re

import kit_args

HOME = pathlib.Path.home()
KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
LIBRARY = KIT / "library"
CONFIG = LIBRARY / "collections.json"
STATE = KIT / ".install" / "library"
DB = STATE / "index.db"
OUTBOX = STATE / "outbox"
LOCK = STATE / "index.lock"
LOG = KIT / ".install" / "logs" / "library.log"
MACLIB = pathlib.Path(__file__).resolve().parent.parent / "platform" / "mac" / "library"
APP = pathlib.Path(os.environ.get("KIT_LIBRARY_APP", MACLIB / "KitLibrary.app"))
IN_APP = os.environ.get("KIT_LIBRARY_IN_APP") == "1"
# Work and confidential material never goes to the phone mirror: a collection marked
# "classification": "work" (or "confidential"), or tagged work or confidential, and an output kind
# marked so in output.classification ({"reports": "work"}). Text-safe mode (KIT_LIBRARY_SAFE=1, which
# kit-textback sets, or --safe) also keeps these Kit folders and output kinds out of show and search;
# kit-textback closes the same folders to its file tools.
WORK_CLASSES = {"work", "confidential"}
TEXT_CLOSED_KINDS = ("letters", "receipts")
SAFE = os.environ.get("KIT_LIBRARY_SAFE") == "1"
TOOL_PATH = f"{HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


def log(msg):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except OSError:
        pass


class Fail(Exception):
    pass


opt = kit_args.taking(Fail)          # Kit's one opt, with this command's own kind of error (1.9.7)


def expand(p):
    return pathlib.Path(os.path.expanduser(str(p)))


def tilde(p):
    s = str(p)
    h = str(HOME)
    return "~" + s[len(h):] if s == h or s.startswith(h + "/") else s


def slug(s):
    return re.sub(r"[^a-z0-9:]+", "-", (s or "").lower()).strip("-")


def human_size(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} bytes"


def day(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%d-%b-%Y") if ts else "?"


def clean_title(stem):
    t = re.sub(r"[_]+", " ", stem)
    t = re.sub(r"\s+", " ", t).strip(" -")
    return t or stem


def matches(pattern, rel):
    """A rule or exclusion pattern against a path inside a collection: a glob, or plain words."""
    p, r = pattern.lower().strip(), rel.lower()
    if not p:
        return False
    if any(c in p for c in "*?["):
        return fnmatch.fnmatchcase(r, p) or fnmatch.fnmatchcase(os.path.basename(r), p)
    return p in r
