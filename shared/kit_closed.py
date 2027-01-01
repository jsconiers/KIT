"""kit_closed: Kit's closed folders, in one list (1.9.3). Four files used to keep it each on their own, and a new private folder had
to be added to all four.

  FOLDERS     closed to texted questions, to a chat's answers, and to text-safe library searches: what's in them never leaves this
              computer that way
  TO_MODELS   closed to every other model too (a second opinion, a model lane): FOLDERS, less the ones in MODELS_MAY, whose
              documents you do send for a second opinion, and with the parts of those that stay closed (MODELS_NEVER)

A new private folder goes in FOLDERS, once. One of your own is declared with kit-privacy, not here.

Held shut where a file is opened (1.9.7). Each command used to ask "is this closed?" before it read, in its own lines, and a path that
got past those lines (a link into care/, a name in other capitals, a new command that forgot to ask) was opened like any other. The
question and the opening are now one step:

  closed_for(reader, kit=None)       the folders closed to "text" (a texted question), "chat" (a chat's job), or "model" (another
                                     model): Kit's own list for that reader, and the ones you've declared private or care
  why(path, reader, kit=None)        why PATH is closed to that reader, or "". Links are followed first, and capitals don't open a door
  folder_of(path, reader, kit=None)  the closed folder it's in, by name, or ""; inside(path, kit) is the path within Kit's folder
  finder(reader, kit=None)           folder_of for a long list: a function asked with each real path
  check(path, reader, kit=None)      the real path to open, or Closed (a PermissionError)
  read_text(path, reader, ...), read_bytes(path, reader, ...)
                                     check and read as one step, so what was checked is what's read
  hold(reader, kit=None, less=(".install",))
                                     for the rest of this program, every file opened and every folder listed under a folder closed to
                                     that reader is refused, whoever asks: Python tells this module before each one (an audit hook,
                                     which nothing can take off again). LESS: the closed folders this program's own working files are
                                     in (its index, its settings). kit-library does this when it answers a texted question
  held()                             the readers held in this program

Standard library only.
"""
import json
import os
import pathlib
import sys

FOLDERS = ("care", "letters", "feedback", ".install", "journal", "receipts", "church", "memory/personal", "decision-journal", "handoffs",
           "homelab", "money", "trading", "author/royalties", "author/readers", "author/blurbs", "author/signing", "author/sales",
           "author/proofs", "memos", "inbox/memos", "binder", "credit", "household", "offline", "quarter", "career", "threads", "papers")
MODELS_MAY = {
    "letters": "a letter is often worth a second reader", "church": "ministry documents get second opinions; prayer requests never do",
    "handoffs": "their documents are ordinary work", "homelab": "a machine's settings are asked about often",
    "money": "you ask by name, and account numbers are taken out first", "trading": "the plan and the journal get reviewed",
    "author/royalties": "asked about by name", "author/readers": "asked about by name", "author/blurbs": "a blurb is meant to be read",
    "author/signing": "asked about by name", "author/sales": "asked about by name", "author/proofs": "a proof is read by others anyway"}
MODELS_NEVER = ("church/prayer", "letters/signature")
TO_MODELS = tuple(f for f in FOLDERS if f not in MODELS_MAY) + MODELS_NEVER

READERS = {"text": FOLDERS, "chat": FOLDERS, "model": TO_MODELS}
AUDIENCES = ("work", "mixed", "personal", "church", "care", "kit", "private")     # who a folder you declare is for (kit-privacy)
WORDS = {"text": "texts", "chat": "a chat", "model": "other models"}
_DECLARED = {}                                # a declaration file -> (its stamp, the folders in it): read again only when it has changed (1.10.1)
_HELD = {}                                    # reader -> (the Kit folder, the folders left out)


class Closed(PermissionError):
    """A file or folder that reader may not have. .path, .folder (the closed folder it's in), .reader."""

    def __init__(self, path, folder, reader):
        PermissionError.__init__(self, f"Kit's {folder}/ folder is closed to {WORDS.get(reader, reader)}")
        self.path, self.folder, self.reader = str(path), folder, reader


def _kit(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit")).expanduser()


def declared(kit=None):
    """The folders you've declared private or care in .install/privacy.json (kit-privacy declare), which Kit closes along with its own
    lists (1.9.1). A declaration file that can't be read could have named any folder, so until it's fixed every folder counts."""
    kit = _kit(kit)
    p = kit / ".install" / "privacy.json"
    try:
        st = p.stat()
    except FileNotFoundError:
        return ()
    except OSError:
        st = None                                 # it may be there: read on, and count every folder if it can't be
    stamp = st and (st.st_mtime_ns, st.st_size, st.st_ino)
    if stamp and _DECLARED.get(str(p), ("",))[0] == stamp:
        return _DECLARED[str(p)][1]
    try:
        got = json.loads(p.read_text(encoding="utf-8-sig"))["folders"]
        if not all(d["audience"] in AUDIENCES for d in got.values()):
            raise ValueError("an audience Kit doesn't know")
        names = [n.strip("/") for n, d in got.items() if d["audience"] in ("private", "care")]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        try:
            names = [d.name for d in kit.iterdir() if d.is_dir()]
        except OSError:
            names = []
        return tuple(sorted(n for n in names if n))      # never kept: the next one to ask looks again
    names = tuple(sorted(n for n in names if n))
    if stamp:
        _DECLARED[str(p)] = (stamp, names)
    return names


def closed_to(listed, kit=None):
    """One of Kit's lists of closed folders, with your own declared ones added where it doesn't already cover them."""
    return tuple(listed) + tuple(n for n in declared(kit) if not any(n == d or n.startswith(d + "/") for d in listed))


def closed_for(reader, kit=None):
    if reader not in READERS:
        raise ValueError(f"nobody has said what {reader!r} may read")
    return closed_to(READERS[reader], kit)


def _real(path):
    return os.path.realpath(os.path.expanduser(os.fsdecode(path)))


def _fold(path):
    return path.replace("\\", "/").rstrip("/").casefold()


def _doors(reader, kit, less=()):
    """[(the folder as it's named, where it really is, folded)] for a reader: a closed folder that is itself a link is closed where it leads."""
    kit = _kit(kit)
    return [(f, _fold(_real(kit / f))) for f in closed_for(reader, kit) if f not in less and not any(f.startswith(x + "/") for x in less)]


def _behind(real, doors):
    at = _fold(real)
    for name, door in doors:
        if at == door or at.startswith(door + "/"):
            return name
    return ""


def folder_of(path, reader, kit=None):
    """The closed folder PATH is in for that reader, by its name on Kit's list, or ""."""
    return _behind(_real(path), _doors(reader, kit))


def finder(reader, kit=None):
    """folder_of for many files in one go (1.10.1): the closed folders are found once, and what it gives is asked with a real path, its
    links already followed."""
    doors = _doors(reader, kit)
    return lambda real: _behind(real, doors)


def inside(path, kit=None):
    """PATH as it lies within Kit's folder (care/notes.md), in small letters, or None when it's outside: links followed, and Kit's own
    folder found whatever capitals it was typed in."""
    at, top = _fold(_real(path)), _fold(_real(_kit(kit)))
    return "" if at == top else at[len(top) + 1:] if at.startswith(top + "/") else None


def why(path, reader, kit=None):
    try:
        folder = folder_of(path, reader, kit)
    except (OSError, ValueError):
        return f"{path} can't be followed to where it really is, so it stays closed"
    return f"Kit's {folder}/ folder is closed to {WORDS.get(reader, reader)}" if folder else ""


def check(path, reader, kit=None):
    real = _real(path)
    folder = _behind(real, _doors(reader, kit))
    if folder:
        raise Closed(path, folder, reader)
    return real


def read_text(path, reader, kit=None, encoding="utf-8", errors=None):
    with open(check(path, reader, kit), encoding=encoding, errors=errors) as f:
        return f.read()


def read_bytes(path, reader, kit=None):
    with open(check(path, reader, kit), "rb") as f:
        return f.read()


def _watch(event, args):
    if not _HELD or event not in ("open", "os.listdir", "os.scandir") or not args:
        return
    path = args[0]
    if path is None or isinstance(path, int):                # the folder it's in, or a file already open
        return
    try:
        real = _real(path)
    except (OSError, ValueError, TypeError):
        return
    for reader, doors in _HELD.items():
        folder = _behind(real, doors)
        if folder:
            raise Closed(path, folder, reader)


def hold(reader, kit=None, less=(".install",)):
    doors = _doors(reader, kit, tuple(less))                 # worked out before the hold starts: it reads the declarations in .install
    first = not _HELD
    _HELD[reader] = doors
    if first:
        sys.addaudithook(_watch)


def held():
    return sorted(_HELD)
