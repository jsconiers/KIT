"""kit_holds: is this under a legal hold? One answer for the files kit-retention moves and the records it takes out of a desk (1.9.3:
the second had a reader of its own, which knew only a hold on everything, and went on when the list couldn't be read).

  read(kit)                    {project: {...}}. No file is no holds; one that's there and can't be read raises Unreadable
  on_file(path, rel, holds)    the hold covering a file: its folder has the project's name, or its text the project's [tag]
  on_record(record, holds)     the hold covering a record in a desk: the project's name anywhere in it, as a tag, a field, or a word

A doubt counts as a hold: what's kept can go another day. Standard library only.
"""
import json
import pathlib
import re

FILES = ("legal-holds.json", "holds.json")
WHERE = "memory/context/legal-holds.json"                    # held (kit_ledger.hold) by whoever changes it, and while a sweep goes on
TEXT = (".md", ".txt", ".json", ".csv", ".html")


class Unreadable(Exception):
    pass


def read(kit, names=FILES):
    out = {}
    for name in names:
        p = pathlib.Path(kit) / "memory" / "context" / name
        try:
            raw = p.read_bytes()
        except FileNotFoundError:
            continue
        except OSError as e:
            raise Unreadable(f"{p.name} can't be read ({e.strerror or type(e).__name__})") from None
        try:
            got = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(got, dict):
                raise ValueError
        except ValueError:
            raise Unreadable(f"{p.name} is damaged: it isn't a list of holds any more") from None
        out.update(got)
    return out


def on_file(path, rel, holds):
    if not holds:
        return None
    if "all" in holds:
        return "all"
    parts = set(pathlib.PurePosixPath(rel).parts[:-1])
    for project in holds:
        if project in parts:
            return project
    if path.suffix.lower() in TEXT:
        try:
            if path.stat().st_size <= 2_000_000:
                text = path.read_text(encoding="utf-8", errors="ignore")
                for project in holds:
                    if f"[{project}]" in text:
                        return project
        except OSError:
            return next(iter(holds))   # can't read it: treat it as held
    return None


def on_record(record, holds):
    if "all" in holds:
        return "all"
    text = json.dumps(record, ensure_ascii=False)
    return next((p for p in holds if re.search(rf"(?<![\w-]){re.escape(p)}(?![\w-])", text, re.I)), None)
