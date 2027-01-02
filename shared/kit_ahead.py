"""kit_ahead: the calendar and the inbox list, read by the runner before the model starts (1.9.8).

Until now the model itself ran the calendar command and listed the inbox while it wrote the brief, one question and one wait at a
time, and a source that was slow that morning held the whole brief up. Now Kit asks both at once, each with a limit, while the
brief's own sections are being written, and leaves the answers where the model reads them. The night job (02:30) asks once too, so a
morning when one doesn't answer still has last night's copy, and says so.

  read(kit, night=False, limit=None)   ask the calendar (today and tomorrow, and today's open time) and the inbox (the last 24 hours),
                                       both at once, each through kit_call with LIMIT seconds (AHEAD_SECONDS, 40; 120 at night).
                                       Returns [{"part", "status", "at", "took", "count", "said"}]. In the morning it writes
                                       briefs/ahead/calendar.txt and mail.txt; a part that didn't answer gets last night's copy when
                                       there is one from today, its first line saying when it was read and that it may be out of
                                       date; with no copy the file is taken away and the model asks for itself, as before
  parts(kit)                           what's there now: [{"part", "at", "took", "status", "from", "count", "changed"}]
  lines(kit)                           the same in words, for `kit-briefprep reads`
  wanted(kit, part)                    whether Kit may ask for PART: your own notes (memory/context/calendar.md, meetings.md) name
                                       the command it would use (`kitcal events`, `kitmail inbox`), and the tool is installed

Only the commands your notes already tell the model to run are run: kitcal and kitmail leave out the calendars and accounts their own
settings exclude. The answers hold what the brief would have asked for anyway (titles and times; senders and subjects). The morning's
are in briefs/ahead/, beside the brief's other pieces, and are replaced every run; the night's are in .install/cache/ahead/, readable
only by you. Neither is sent anywhere or kept in git. BRIEF_AHEAD="off" leaves the reading to the model. Standard library only.
"""
import datetime as dt
import json
import pathlib
import re
import threading

import kit_call
import kit_save
from kit_apps import calendar_command, mail_command
from kit_day import today

PARTS = ("calendar", "mail")
# A day of mail, whole. The mail command lists the newest 50 unless it's told otherwise, and until 1.10.1 it wasn't: on a day of 158
# messages the brief had 50 and nobody was told, so the model listed the inbox again itself.
MOST = 400
NAMED = {"calendar": r"\bkitcal\s+events\b", "mail": r"\bkitmail\s+inbox\b"}
NOTES = ("memory/context/calendar.md", "memory/context/meetings.md")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _day(d):
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"


def folder(kit):
    return pathlib.Path(kit) / "briefs" / "ahead"


def night_folder(kit):
    return pathlib.Path(kit) / ".install" / "cache" / "ahead"


def setting(kit, key, default=""):
    import kit_runconfig
    return kit_runconfig.at(pathlib.Path(kit) / ".install/shared/morning/config", key, default).strip()


def is_on(kit):
    return setting(kit, "BRIEF_AHEAD", "on").lower() not in ("off", "no", "0", "false")


def wanted(kit, part):
    """"" when Kit may ask for PART, else why not."""
    tool = (calendar_command if part == "calendar" else mail_command)(kit)
    if not tool:
        return ("kitcal" if part == "calendar" else "kitmail") + " isn't installed here"
    for rel in NOTES:
        try:
            if re.search(NAMED[part], (pathlib.Path(kit) / rel).read_text(encoding="utf-8")):
                return ""
        except OSError:
            continue
    return "your notes (memory/context/calendar.md, meetings.md) don't name " + ("`kitcal events`" if part == "calendar" else "`kitmail inbox`") + " as the command for it"


def _ask(kit, part, limit):
    """(the answer as a list, extra text or "", seconds). kit_call.Failed with one plain reason when it can't be had."""
    day = today()
    if part == "calendar":
        cmd = calendar_command(kit)
        r = kit_call.ran(cmd + ["events", "--from", day.isoformat(), "--to", (day + dt.timedelta(days=1)).isoformat()], limit, "the calendar")
        got = _list(r, "the calendar")
        free = ""
        try:                                              # today's open time, when the tool has it; never what stops the read
            f = kit_call.ran(cmd + ["free", "--date", day.isoformat()], max(5, min(20, limit)), "the calendar's open time")
            free = f.out.strip() if f.code == 0 else ""
        except kit_call.Failed:
            pass
        return got, free, r.took
    r = kit_call.ran(mail_command(kit) + ["inbox", "--hours", "24", "--limit", str(MOST)], limit, "the mail")
    return _list(r, "the mail"), "", r.took


def _list(r, what):
    if r.code != 0:
        raise kit_call.Failed(f"{what} couldn't be read: {' '.join((r.err or r.out).split())[-160:] or f'it ended with status {r.code} and said nothing'}")
    try:
        got = json.loads(r.out) if r.out.strip() else None
    except ValueError:
        got = None
    if not isinstance(got, list):
        raise kit_call.Failed(f"{what} gave an answer that isn't a list" if r.out.strip() else f"{what} answered with nothing")
    return [x for x in got if isinstance(x, dict)]


def _same(e):
    """What makes two readings of one event or message the same one: its own id when it has one, else when, what and who."""
    if e.get("id") not in (None, ""):
        return ("id", str(e["id"]), str(e.get("start") or e.get("date") or ""), str(e.get("end") or ""), str(e.get("title") or e.get("subject") or ""))
    return ("is", str(e.get("start") or e.get("date") or ""), str(e.get("end") or ""), str(e.get("title") or e.get("subject") or ""), str(e.get("from") or e.get("calendar") or ""))


def changed(before, now):
    """In words, how NOW differs from BEFORE (two readings of the same list), or "" when it doesn't."""
    a, b = {_same(e) for e in before}, {_same(e) for e in now}
    new, gone = len(b - a), len(a - b)
    said = [f"{new} new or changed" if new else "", f"{gone} gone or changed" if gone else ""]
    return ", ".join(x for x in said if x)


def _night(kit, part):
    """Last night's copy of PART when it's from today: {"at", "rows", "free"}, else None."""
    try:
        got = json.loads((night_folder(kit) / f"{part}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(got, dict) or got.get("day") != today().isoformat() or not isinstance(got.get("rows"), list):
        return None
    try:
        dt.datetime.fromisoformat(got.get("at"))             # one whose time doesn't read is no copy (1.10.2)
    except (TypeError, ValueError):
        return None
    return got


HEAD = {"calendar": "Calendar for today and tomorrow", "mail": "Inbox for the last 24 hours"}
USE = {"calendar": "Use this for the Calendar section instead of running the calendar command.",
       "mail": "Use this for the Mail section instead of listing the inbox; open a message with the mail command only when its subject isn't enough to judge."}
LATE = {"calendar": "say in the Calendar section that it's as of {at}",
        "mail": "say in the Mail section that it's as of {at} and that mail since then isn't in it"}


def _lines(rows):
    """The messages, one to a line (1.10.1): the same facts as the JSON in about half the words, so a whole day costs what 50 did."""
    one = lambda v: " ".join(str(v or "").split()).replace(" | ", " / ")                      # noqa: E731
    out = ["Received | From | Subject | Account | Marks | Id (and its app), for the mail command"]
    for r in rows:
        marks = ", ".join(w for w, on in (("unread", r.get("read") is False), ("flagged", r.get("flagged"))) if on)
        out.append(" | ".join([one(r.get("received")), one(r.get("from")), one(r.get("subject")) or "(no subject)", one(r.get("account")), marks or "-",
                               one(r.get("id")) + (f" ({one(r['app'])})" if r.get("app") else "")]))
    return out


def _page(part, rows, free, at, stale=""):
    """The words the model reads. The first line says what it is, when it was read, and whether to trust it."""
    when = f"{at[11:16]} on {_day(dt.date.fromisoformat(at[:10]))}"
    first = f"{HEAD[part]}, read at {when} by Kit" + (" overnight" if stale else " before this run") + f": {len(rows)} " \
        + ("event" if part == "calendar" else "message") + ("" if len(rows) == 1 else "s") + ". "
    first += (f"It didn't answer this morning ({stale}), so this may be out of date: " + LATE[part].format(at=at[11:16]) + ". " if stale else "") + USE[part]
    if part == "mail" and len(rows) >= MOST:
        first += f" Only the newest {MOST} are here: say so in the Mail section."
    out = [first, ""] + (_lines(rows) if part == "mail" and rows else [json.dumps(rows, indent=1, ensure_ascii=False)])
    if free:
        out += ["", "Open time today, from the calendar:", free]
    return "\n".join(out) + "\n"


def read(kit, night=False, limit=None):
    kit = pathlib.Path(kit)
    if limit is None:
        raw = setting(kit, "AHEAD_SECONDS", "")
        limit = int(raw) if raw.isdigit() and 5 <= int(raw) <= 600 else (120 if night else 40)
    out, lock = {}, threading.Lock()

    def one(part):
        why = wanted(kit, part)
        row = {"part": part, "status": "not asked", "at": "", "took": 0.0, "count": 0, "said": why, "from": "", "changed": ""}
        if not why:
            try:
                rows, free, took = _ask(kit, part, limit)
                row.update(status="read", at=dt.datetime.now().isoformat(timespec="seconds"), took=round(took, 2), count=len(rows), said="", rows=rows, free=free)
            except kit_call.Failed as e:
                row.update(status="failed", said=str(e))
            except Exception as e:                        # noqa: BLE001 - reading ahead is a help; it never stops the run
                row.update(status="failed", said=f"{type(e).__name__}: {e}"[:160])
        with lock:
            out[part] = row

    threads = [threading.Thread(target=one, args=(p,), daemon=True) for p in PARTS]
    for t in threads:
        t.start()
    for t in threads:
        t.join(limit + 60)
    rows = [out.get(p) or {"part": p, "status": "failed", "at": "", "took": 0.0, "count": 0, "said": "it didn't finish", "from": "", "changed": ""} for p in PARTS]
    for row in rows:
        (_keep_night if night else _keep_morning)(kit, row)
    if not night:
        _record(kit, rows)
    return [{k: v for k, v in r.items() if k not in ("rows", "free")} for r in rows]


def _keep_night(kit, row):
    p = night_folder(kit) / f"{row['part']}.json"
    try:
        if row["status"] == "read":
            p.parent.mkdir(parents=True, exist_ok=True)
            ignore = pathlib.Path(kit) / ".install" / "cache" / ".gitignore"      # a cache, kept out of the folder's history from the start (1.9.10)
            if not ignore.exists():
                kit_save.text(ignore, "*\n", 0o600)
            kit_save.text(p, json.dumps({"day": today().isoformat(), "at": row["at"], "rows": row["rows"], "free": row.get("free", "")}, ensure_ascii=False) + "\n", 0o600)
            row["from"] = "night"
        elif row["status"] == "failed" and p.exists():
            p.unlink()                                    # a night that failed leaves no copy to mistake for tonight's
    except OSError as e:
        row.update(status="failed", said=f"its copy couldn't be kept ({e.strerror or type(e).__name__})")


def _keep_morning(kit, row):
    part, page = row["part"], folder(kit) / f"{row['part']}.txt"
    night = _night(kit, part)
    try:
        if row["status"] == "read":
            row["from"] = "morning"
            if night:
                row["changed"] = changed(night["rows"], row["rows"]) or "the same as"
                row["changed"] += f" last night's copy ({night['at'][11:16]})" if row["changed"] == "the same as" else f" since last night's copy ({night['at'][11:16]})"
            page.parent.mkdir(parents=True, exist_ok=True)
            kit_save.text(page, _page(part, row["rows"], row.get("free", ""), row["at"]))
        elif row["status"] == "failed" and night:
            page.parent.mkdir(parents=True, exist_ok=True)
            kit_save.text(page, _page(part, night["rows"], night.get("free", ""), night["at"], stale=row["said"]))
            row.update(status="kept", at=night["at"], count=len(night["rows"]), **{"from": "night"})
        elif page.exists():
            page.unlink()                                 # nothing to give: the model asks for itself, as before
    except OSError as e:
        row.update(status="failed", said=f"its page couldn't be written ({e.strerror or type(e).__name__})")


def _record(kit, rows):
    try:
        folder(kit).mkdir(parents=True, exist_ok=True)
        kit_save.text(folder(kit) / "read.json", json.dumps({"day": today().isoformat(), "parts": {r["part"]: {k: v for k, v in r.items() if k not in ("rows", "free", "part")} for r in rows}},
                                                           ensure_ascii=False, indent=1) + "\n")
    except OSError:
        pass


def clear(kit):
    """Take the morning's pages away (a run that isn't reading ahead must not leave yesterday's for the model to find)."""
    for name in ("calendar.txt", "mail.txt", "read.json"):
        try:
            (folder(kit) / name).unlink()
        except OSError:
            pass


def parts(kit):
    try:
        got = json.loads((folder(kit) / "read.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(got, dict) or not isinstance(got.get("parts"), dict):
        return []
    return [dict(v, part=k, day=got.get("day", "")) for k, v in got["parts"].items() if isinstance(v, dict)]


def said(row):
    """One part in words."""
    name = "The calendar" if row["part"] == "calendar" else "The inbox"
    n = f"{row['count']} " + ("event" if row["part"] == "calendar" else "message") + ("" if row["count"] == 1 else "s")
    if row["status"] == "read":
        return f"{name}: read at {row['at'][11:19]} in {row['took']:g} s, {n}" + (f"; {row['changed']}" if row.get("changed") else "") + "."
    if row["status"] == "kept":
        return f"{name}: it didn't answer this run ({row['said']}), so last night's copy from {row['at'][11:16]} is used ({n}), and the brief says so."
    if row["status"] == "failed":
        return f"{name}: not read ({row['said']}); the model asks for it itself."
    return f"{name}: Kit doesn't ask for it: {row['said']}; the model asks for it itself."


def lines(kit):
    rows = parts(kit)
    if not rows:
        return ["Nothing was read ahead for the last brief" + ("." if is_on(kit) else ": BRIEF_AHEAD is off, so the model asks the calendar and the inbox itself.")]
    day = rows[0].get("day", "")
    return [f"Read ahead for the brief of {_day(dt.date.fromisoformat(day)) if day else 'an unknown day'}:"] + ["  " + said(r) for r in rows]
