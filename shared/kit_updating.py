"""kit_updating: one update of Kit's files from its start until it's been checked (1.10), for `kit-update --files`. kit_targeted copies files
and puts them back; this says in what order, what has been done so far, and what to do about one that stopped.

  install(kit, home, repo, rows, windows)   copies, records, checks and finishes: {"done", "prev", "cur", "notes", "made", "other", "failed"}
                                 files      every file written, each one's old copy kept first (kit_targeted.apply)
                                 record     the version record, and how it ended up
                                 check      each file read again, and each program of Kit's that changed still a program
                                 finish     the release notes, links for new commands, and the wait for its first run
                               It raises kt.Stop with everything back as it was when a step can't be done. A note (kit_halfway) stands from
                               before the first file until after the last step, so one nothing could catch, a power cut, is found later
  back(kit, name, undoing)     the files, the records' shapes, the links and the version as they were before that update: an exit code. What
                               waited on the version it takes off goes too: its first run, and its release notes in the next brief
  state(kit)                   {"step", "name", "said"}: "" when nothing is unfinished; "files", "recorded" or "back" for one that was
                               cut off, with what's true of it and both ways on. It changes nothing

An update that was cut off is never finished from where it stopped: `kit-update --files --apply` puts back what it wrote and starts it
again, so its copies are of the whole update and going back later goes all the way. It's settled once its first morning or weekly run has
been looked at (kit_firstrun). Standard library only, plus git.
"""
import json
import os
import pathlib

import kit_firstrun
import kit_targeted as kt

RECORD = ".install/VERSION.json"
NOTES = "briefs/kit-release-notes.md"
UNDOING = "KIT_UPDATE_UNDOING"                  # set by the runner's own going back, which keeps the wait until it has said how it ended


def _version(raw):
    try:
        return str(json.loads((raw or b"").decode("utf-8-sig")).get("version") or "")
    except (AttributeError, ValueError):
        return ""


def _programs(rows):
    return [r["to"] for r in rows if r["what"] in ("copy", "merge") and r["kind"] == "package"]


def _wrong(rows, before):
    """What's wrong with the files just written, in words, or ""."""
    off = [pathlib.Path(r["to"]).name for r in rows if r["what"] in ("copy", "merge", "remove") and r["kind"] != "record"
           and kt.sha(kt.read(r["to"])) != (None if r["what"] == "remove" else kt.sha(r["new"]))]
    if off:
        return f"{', '.join(off[:5])} didn't read back as {'they were' if len(off) != 1 else 'it was'} written"
    bad = [n for n in kit_firstrun.unreadable(_programs(rows)) if n not in before]
    if bad:
        merged = [pathlib.Path(r["to"]).name for r in rows if r["what"] == "merge" and pathlib.Path(r["to"]).name in bad]
        return f"{', '.join(bad[:5])} can't be read as {'programs' if len(bad) != 1 else 'a program'}" + (
            f" with your changes worked in ({', '.join(merged[:5])}): take your changes out of it first" if merged else "")
    return ""


def install(kit, home, repo, rows, windows=False):
    import kit_version
    kit = pathlib.Path(kit)
    inst, record = kit / ".install", kit / RECORD
    had, unread = kit_version.inventory(inst), set(kit_firstrun.unreadable(_programs(rows)))
    rows = rows + [{"path": "", "to": str(record), "kind": "record", "had": kt.sha(kt.read(record)), "new": kt.read(record), "exec": False, "what": "copy", "why": ""}]
    done = kt.apply(rows, kit, hold=True)
    out = {"done": done["done"] - 1, "failed": []}
    try:
        out["prev"], out["cur"] = kit_version.record(repo, inst)
        kt.settle(kit, done["backup"], record)
        wrong = _wrong(rows, unread)
        if wrong:
            raise ValueError(wrong)
        out["notes"] = kit_version.write_release_notes(kit, repo, out["prev"], out["cur"], had, kit_version.inventory(inst))
        new = [n for n in kit_version.inventory(inst)["commands"] if n not in had["commands"]]
        out["made"], out["other"] = kt.links(kit, home, new, done["backup"], out["failed"]) if not windows else ([], [])
        kit_firstrun.note(kit, out["cur"]["version"], out["prev"].get("version"), done["backup"])      # its first morning or weekly run is looked at
        kt.unmark(kit)                          # 1.9.10 (W23): the note that an update is under way stays until all of it is done
    except (OSError, ValueError, KeyboardInterrupt) as e:
        why = "it was stopped" if isinstance(e, KeyboardInterrupt) else str(e) if type(e) is ValueError else f"{type(e).__name__}: {e}"
        _name, left = kt.put_back(kit, done["backup"], noted=True)
        _forget(kit, done["backup"], out.get("cur", {}).get("version") or "")
        kt.unmark(kit)
        raise kt.Stop(f"the files were in, but the update couldn't be finished ({why}), so everything is back as it was"
                      + (f", except for what was changed since: {', '.join(left)}" if left else "")) from None
    kt.prune(kit, but=done["backup"])
    return out


def _forget(kit, name, version, undoing=False):
    """What waits on a version that has just been taken off."""
    if not undoing:
        kit_firstrun.forget(kit, name)
    p = pathlib.Path(kit) / NOTES
    try:
        head = p.read_text(encoding="utf-8")[:400]
        if version and head.startswith("# What changed in Kit") and f" to {version} (" in head:      # the next brief would announce it
            p.unlink()
    except OSError:
        pass


def back(kit, name=None, undoing=None):
    import kit_formats
    kit, undoing = pathlib.Path(kit), bool(os.environ.get(UNDOING)) if undoing is None else undoing
    try:                                    # the update asked for, whole, before a record is touched (1.9.3)
        root, kept, _todo, _left = kt.look_back(kit, name or None)
        n = kit_formats.before(kit, kt.version_in(kit, root, kept))
    except (kt.Stop, kit_formats.Fail) as e:
        print(f"kit-update: {e}. Nothing was put back.")
        return 1
    off = _version(kt.read(kit / RECORD))
    try:                                    # then the records, by the Kit that knows how
        for s, _way, files, gone in kit_formats.move(kit, n, True):
            print(f"Records: step {s.number} undone ({s.about}, {len(files)} files)" + (f"; couldn't be carried back: {', '.join(gone)}" if gone else ""))
    except (OSError, ValueError, kit_formats.Fail) as e:
        print(f"kit-update: the records' shapes: {e}. No file was put back.")
        return 1
    try:
        name, left = kt.put_back(kit, root.name)
    except (kt.Stop, OSError) as e:
        print(f"kit-update: {e}")
        try:
            kit_formats.move(kit, None, True)
        except (OSError, ValueError, kit_formats.Fail) as e2:
            print(f"kit-update: and the records are still in the older shape ({e2}): kit-formats up --yes")
        return 1
    if str(kit / RECORD) not in left:
        _forget(kit, name, off, undoing)
    kt.unmark(kit)                          # an update that was cut off is whole again, the old way round
    if left:                                # 1.9.10 (X10): not "back as they were" when a file you changed since was kept
        print(f"kit-update: {name} was put back except for {len(left)} file{'s' if len(left) != 1 else ''} changed since it, which {'were' if len(left) != 1 else 'was'} kept as "
              f"{'they are' if len(left) != 1 else 'it is'}: {', '.join(left)}. Kit may be two versions side by side; look at {'each' if len(left) != 1 else 'it'} before relying on it.")
        return 4
    print(f"kit-update: {name}'s files are back as they were.")
    print("The version record went back with them.")
    return 0


def state(kit):
    kit = pathlib.Path(kit)
    got, none = kt.cut_off(kit), {"step": "", "name": "", "said": ""}
    if not got:
        name = kt.back_cut_off(kit)
        return {"step": "back", "name": name, "said": "Putting an update's files back was stopped part-way, so some are the older version's and some the newer's. "
                f"To finish putting them back: kit-update --files-back {name}"} if name else none
    name, new, old = got
    if new is None:
        return {"step": "files", "name": "", "said": f"An update was stopped while its files were being written, and its own list ({name}) can't be read. Run the update again: "
                "kit-update --files --apply"}
    if not new:
        return {"step": "files", "name": name, "said": "An update was stopped as it began writing its files; none of them is in place, and Kit is whole. Run it again when you're "
                "ready: kit-update --files --apply"}
    ways = f" To finish it: kit-update --files --apply. To put the files back instead: kit-update --files-back {name}"
    try:
        root, record, _todo, _left = kt.look_back(kit, name)
        copy = next((root / e["copy"] for e in record["files"] if pathlib.Path(e["to"]) == kit / RECORD and e["copy"]), None)
    except kt.Stop:
        copy = None
    if copy and kt.read(copy) != kt.read(kit / RECORD):
        return {"step": "recorded", "name": name, "said": f"An update was stopped after Kit {_version(kt.read(kit / RECORD))} was recorded and before it was finished: every file is the new "
                "version's, and its checks, the links for new commands, or the wait for its first run may be missing." + ways}
    if not old or old == 1 and copy:          # the one still old is the version record itself
        return {"step": "files", "name": name, "said": "An update was stopped after its files were written and before it was recorded: every file is the new version's, and Kit's record "
                "still names the old one." + ways}
    return {"step": "files", "name": name, "said": f"An update was stopped while its files were being written: {new} {'is' if new == 1 else 'are'} the new version's and {old} "
            f"{'is' if old == 1 else 'are'} still the old one's, so Kit is two versions side by side. To put {'it' if new == 1 else 'them'} back: kit-update --files-back {name}. "
            "To finish it instead: kit-update --files --apply"}
