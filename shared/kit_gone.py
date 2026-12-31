"""kit_gone: "If this computer were gone" (1.10), for `kit-backup gone`: a dated page to print twice a year, with what's backed up where, when
each copy was last checked, where each password is kept, and the first hour on a new computer.

  places(bk)       [{"what", "where", "newest", "checked", "tried"}] for Kit's records, their copy off this computer, your documents, Kit
                   Output, and the whole computer. What Kit has no note of is "not known", never a guess and never a yes
  kept(kit, phrase)     [(what, where it's kept)]: the names of Keychain entries and settings, never what's in them
  due(kit)         the day the next page is due, or None when none was made: DAYS after the last

kit-backup card (kit_lostcard) is the short card for the day itself; this is the page that says whether that day would go well. A name that
looks like a password or a key isn't printed, and the page says so. Kit can't tell a passphrase from a place, so --passphrase-kept takes
the place on your word. Standard library only; it starts only macOS's own tmutil, to ask Time Machine for its newest backup.
"""
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

import kit_daily as kd
import kit_desk as desk
import kit_lostcard

DAYS = 182
STATE = ".install/state/gone-page.json"
UNKNOWN = "not known"


def _note(path):
    """(a status record, "" or why it can't be used)."""
    try:
        d = json.loads(pathlib.Path(path).read_text(encoding="utf-8-sig"))
        return (d, "") if isinstance(d, dict) else ({}, "its record can't be read")
    except FileNotFoundError:
        return {}, "no record of one"
    except (OSError, ValueError):
        return {}, "its record can't be read"


def _day(x):
    try:
        return dt.date.fromisoformat(str(x or "")[:10])
    except ValueError:
        return None


def _when(x, why=""):
    d = _day(x)
    if not d:
        return UNKNOWN + (f" ({why})" if why else "")
    n = (kd.today() - d).days
    return kd.fmt(d) + (", today" if n == 0 else f", {desk.plural(n, 'day')} before this page" if n > 0 else ", which is after today by this computer's clock")


def looks_secret(x):
    import kit_records
    x = str(x or "")
    return bool(desk.CODEWORDS.search(x) or kit_records.secret_hits(x) or re.search(r"\d{6,}", re.sub(r"[\s-]", "", x))
                or any(re.search(r"\d", w) and re.search(r"[A-Za-z]", w) for w in re.findall(r"[A-Za-z0-9+/_=]{16,}", x)))


def _safe(x):
    return str(x) if x and not looks_secret(x) else "a name that looks like a password or a key, so it isn't printed"


def _tilde(p):
    s, h = str(p), str(pathlib.Path.home())
    return "~" + s[len(h):].replace("\\", "/") if s.startswith(h) else s


def _machine():
    """The day of Time Machine's newest backup, or None: this isn't a Mac, there isn't one, or macOS won't say."""
    if sys.platform != "darwin":
        return None
    try:
        r = subprocess.run(["tmutil", "latestbackup"], capture_output=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"(\d{4}-\d\d-\d\d)-\d{6}", r.stdout) if r.returncode == 0 else None
    return _day(m.group(1)) if m else None


def _library(kit):
    """[(label, folder)] the library catalogs, and the folder Kit Output is copied to."""
    try:
        cfg = json.loads((kit / "library/collections.json").read_text(encoding="utf-8-sig"))
        rows = [(str(c.get("label") or c["name"]), f) for c in cfg.get("collections", []) if str(c.get("classification") or "").lower() != "confidential" for f in c.get("folders", [])]
        return rows, str((cfg.get("output") or {}).get("mirror") or ""), ""
    except FileNotFoundError:
        return [], "", ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [], "", "library/collections.json can't be read, so your document folders aren't listed"


def places(bk):
    kit, out, warn = desk.kit(), [], []
    st, why = _note(bk.STATUS)
    found = bk.archives()
    here = bk.backup_dir()
    label = next((n for pat, n in bk.LABELS if pat in str(here)), "")
    newest = found[0].name if found else ""
    same = bool(newest) and st.get("newest") == newest
    if not found:
        warn.append("There's no backup of Kit in the backup folder: run kit-backup")
    checked = UNKNOWN + " (there's no backup)" if not found else _when(st.get("checked"), why) + ("" if st.get("ok") else ": it did NOT check out") if same \
        else UNKNOWN + (f" ({why})" if why else " (the last check on record was of another backup)")
    if same and not st.get("ok"):
        warn.append("The newest backup didn't check out: run kit-backup")
    reh = st.get("rehearsal") if isinstance(st.get("rehearsal"), dict) else {}
    tried = (_when(reh.get("at")) + ("" if reh.get("ok") else ": it did NOT come back whole")) if reh else UNKNOWN + ": no trial restore on record"
    made = bk.made_at(newest) if newest else None
    out.append({"what": "Kit: your records, notes, settings, and Kit's own history", "where": f"{_tilde(here)}, " + (label or "on this computer, so it would be gone too"),
                "newest": _when(made.date().isoformat() if made else ""), "checked": checked, "tried": tried})
    raw = bk.setting("BACKUP_OFFSITE_DIR", "")
    off, why = _note(bk.OFFSITE_STATUS)
    if raw or off:
        name = bk.offsite_label(pathlib.Path(raw).expanduser()) if raw else str(off.get("label") or "a folder its record doesn't name")
        made = off.get("newest_made") or (lambda m: m.date().isoformat() if m else "")(bk.made_at(str(off.get("newest") or "")))
        failed = _day(off.get("failed_at"))
        out.append({"what": "The copy of those backups off this computer", "where": _safe(name) + (f", in {_tilde(pathlib.Path(raw).expanduser())}" if raw else ""), "newest": _when(made, why),
                    "checked": _when(off.get("verified"), why or "no copy there has been checked against its original"), "tried": UNKNOWN + ": the trial restore uses the one on this computer"})
        if failed and failed >= (_day(off.get("last_ok")) or dt.date.min):
            warn.append(f"The last try at copying a backup off this computer failed on {kd.fmt(failed)}: kit-backup offsite")
        if not _day(made) or (kd.today() - _day(made)).days > 14:
            warn.append("The copy off this computer is more than two weeks old, or its date isn't known: kit-backup offsite")
    else:
        out.append({"what": "A copy of those backups off this computer", "where": "NONE that Kit knows of", "newest": UNKNOWN, "checked": UNKNOWN, "tried": UNKNOWN})
        warn.append("Nothing says Kit is backed up anywhere but this computer: set BACKUP_OFFSITE_DIR, then kit-backup offsite")
    folders, mirror, bad = _library(kit)
    if bad:
        warn.append(bad)
    if folders:
        out.append({"what": "Your documents: " + "; ".join(f"{_safe(n)} ({_tilde(pathlib.Path(f).expanduser())})" for n, f in folders),
                    "where": "Kit doesn't back these up. Where else they are: ____________", "newest": UNKNOWN, "checked": UNKNOWN, "tried": UNKNOWN})
    if mirror:
        out.append({"what": "Kit Output, the finished documents", "where": f"a copy in {_tilde(pathlib.Path(mirror).expanduser())} (work and confidential ones aren't copied)", "newest": UNKNOWN,
                    "checked": UNKNOWN + ": the copy isn't checked", "tried": UNKNOWN})
    tm = _machine()
    out.append({"what": "Everything else: mail, photos, other programs", "where": "Time Machine, on the disk it uses" if tm else "Kit doesn't know of a backup of the whole computer. If there is one, write where: ____________",
                "newest": _when(tm.isoformat() if tm else ""), "checked": UNKNOWN, "tried": UNKNOWN})
    return out, warn


def kept(bk, phrase=""):
    kit, out = desk.kit(), [("The password manager's own password", "______________________ (the place, never the password)")]
    entry, var = bk.setting("BACKUP_KEY_KEYCHAIN", ""), bk.setting("BACKUP_KEY_ENV", "")
    if entry or var or bk.setting("BACKUP_ENCRYPT", "").lower() in ("on", "yes", "true", "1"):
        on = f"the Keychain entry {_safe(entry)}" if entry else f"the variable {_safe(var)}" if var else "a place Kit has no note of"
        out.append(("The passphrase that opens Kit's backups", f"on this computer: {on}, which would be gone too. Away from it: " + (phrase or "______________________ (the place, never the passphrase)")))
    if sys.platform == "darwin":
        out.append(("Kit's sign-in to Claude", "the Keychain entry kit-claude-token. Make a new one: claude setup-token"))
    for key, name in re.findall(r'^\s*(?!BACKUP_KEY_)([A-Z][A-Z0-9_]*_KEYCHAIN)="?([^"\n#]+?)"?\s*(?:#.*)?$', kd.read(kd.CONFIG), re.M):
        out.append((key.lower().replace("_keychain", "").replace("_", " ").capitalize(), f"the Keychain entry {_safe(name.strip())}"))

    def entries(x):
        if isinstance(x, dict):
            return [str(v) for k, v in x.items() if k in ("keychain", "keychain_service") and isinstance(v, str)] + [e for v in x.values() for e in entries(v)]
        return [e for v in x for e in entries(v)] if isinstance(x, list) else []
    try:
        names = sorted(set(entries(json.loads((kit / "models.json").read_text(encoding="utf-8-sig")))))
    except (OSError, ValueError):
        names = []
    return out + [("A key for one of the models Kit asks", f"the Keychain entry {_safe(n)}. Its maker's website makes a new one") for n in names]


def last(kit):
    return _day(_note(kit / STATE)[0].get("made"))


def due(kit):
    d = last(kit)
    return d + dt.timedelta(days=DAYS) if d else None


def cmd(bk, argv):
    """kit-backup gone [--passphrase-kept "WHERE"] [--write] | gone --brief"""
    phrase, write, brief = desk.opt(argv, "--passphrase-kept", ""), desk.flag(argv, "--write"), desk.flag(argv, "--brief")
    desk.done(argv, 'kit-backup gone [--passphrase-kept "WHERE"] [--write]')
    kit = desk.kit()
    if brief:
        d = due(kit)
        if d is None or d <= kd.today():
            print("## If this computer were gone\n- " + (f"The page was last made on {kd.fmt(last(kit))}, and it's for twice a year" if d else "There's no dated page of what's backed up where")
                  + ". `kit-backup gone` shows it; with `--write`, print it and keep it away from the computer.")
        return 0
    desk.no_secret(phrase)
    if looks_secret(phrase):
        raise desk.Fail("that looks like a passphrase, a key, or a long number. Say the place it's kept, never what it is")
    rows, warn = places(bk)
    secrets = kept(bk, phrase)
    nxt = kd.today() + dt.timedelta(days=DAYS)
    e = desk.esc
    head = f"Made {kd.fmt(kd.today())}. Make it again by {kd.fmt(nxt)}, and throw this one away. Keep it away from the computer: with your papers, or with someone you trust."
    names = ("What", "Where", "Newest", "Last checked", "Last trial restore")
    body = (f'<p class="small">{e(head)}</p>' + ("<h2>Not right yet, on that day</h2><ul>" + "".join(f"<li>{e(w)}.</li>" for w in warn) + "</ul>" if warn else "")
            + "<h2>What's backed up, and where</h2><table><tr>" + "".join(f"<th>{n}</th>" for n in names) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{e(r[k])}</td>" for k in ("what", "where", "newest", "checked", "tried")) + "</tr>" for r in rows) + "</table>"
            + "<p>Not known means Kit has no note of it. It doesn't mean it's fine.</p><h2>The first hour on a new one</h2><ol>" + "".join(f"<li>{e(s)}</li>" for s in kit_lostcard.STEPS) + "</ol>"
            + "<h2>Where each password is kept</h2><ul>" + "".join(f"<li><strong>{e(a)}:</strong> {e(b)}</li>" for a, b in secrets) + "</ul><p>There's no password, key, or account number on this page, on purpose.</p>"
            + "<h2>What to sign in to again</h2><ul>" + "".join(f"<li>{e(s)}</li>" for s in kit_lostcard.signins(kit)) + "</ul>")
    print(f"If this computer were gone. {head}\n")
    for w in warn:
        print(f"! {w}.")
    print("What's backed up, and where:")
    for r in rows:
        print(f"  {r['what']}\n      where: {r['where']}\n      newest: {r['newest']}; last checked: {r['checked']}; last trial restore: {r['tried']}")
    print("The first hour on a new one:\n" + "\n".join(f"  {n}. {s}" for n, s in enumerate(kit_lostcard.STEPS, 1)))
    print("Where each password is kept:\n" + "\n".join(f"  {a}: {b}" for a, b in secrets))
    if not write:
        print("Nothing saved. --write saves the page to print, and notes the date so the next is asked for in six months.")
        return 0
    f = desk.write_private(kit / "briefs" / "if-this-computer-were-gone.html", desk.page("If this computer were gone", body))
    kd.write(kit / STATE, json.dumps({"made": kd.today().isoformat()}) + "\n")
    print(f"Saved {f.relative_to(kit).as_posix()}: print it, fill in the blanks by hand, and keep it somewhere other than with the computer.")
    return 0
