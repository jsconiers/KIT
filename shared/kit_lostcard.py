"""kit_lostcard: "If this Mac is lost", one printed card for kit-backup card (1.9.1): where the backups are, the steps to a
working Kit on another computer, and what to sign in to again, by name. Never a password, a key, or an account number."""
import json
import pathlib
import re

import kit_daily as kd
import kit_desk as desk


def signins(kit):
    """What you'd sign in to again: the connections Kit knows by name, never what's in them."""
    out = ["Your password manager, first: the rest come from it", "Apple ID or Microsoft account, for this computer's own backup and to erase the lost one",
           "Claude (claude.ai), then `claude setup-token` for Kit's scheduled runs", "GitHub, if Kit's updates or your private copy come from there"]
    seen = set()
    for f in (pathlib.Path.home() / ".claude.json", kit / ".mcp.json"):
        try:
            servers = json.loads(f.read_text(encoding="utf-8-sig")).get("mcpServers") or {}
        except (OSError, ValueError, AttributeError):
            continue
        for name in servers if isinstance(servers, dict) else []:
            if re.fullmatch(r"[\w .-]{2,40}", str(name)):
                seen.add(str(name))
    if seen:
        out.append("The connections Kit uses: " + ", ".join(sorted(seen, key=str.lower)))
    return out


def cmd_card(bk, argv):
    phrase, call = desk.opt(argv, "--passphrase-kept", ""), desk.opt(argv, "--call", "")
    show = desk.flag(argv, "--show")
    desk.done(argv, 'kit-backup card [--passphrase-kept "WHERE"] [--call "WHO"]')
    desk.no_secret(phrase)
    kit, found = desk.kit(), bk.archives()
    raw = bk.setting("BACKUP_OFFSITE_DIR", "")
    off = bk.offsite_label(pathlib.Path(raw).expanduser()) if raw else ""
    try:
        st = json.loads(bk.OFFSITE_STATUS.read_text(encoding="utf-8-sig"))
        when = str(st.get("at") or st.get("when") or st.get("date") or "")[:10]
    except (OSError, ValueError, AttributeError):
        when = ""
    newest = found[0] if found else None
    enc = bool(newest and re.search(r"\.(?:enc|age|gpg)$|encrypt", newest.name))
    warn = []
    where = f"<p><strong>Off this computer:</strong> {desk.esc(off)}, in the folder {desk.esc(pathlib.Path(raw).name)}" + (
        f" (last copied {desk.esc(when)})" if when else "") + ".</p>" if off else ""
    if not off:
        warn.append("There's no copy of the backups off this computer, so this card couldn't bring Kit back: set BACKUP_OFFSITE_DIR, then kit-backup offsite")
        where = "<p><strong>There was no copy off this computer when this was printed.</strong> Look for a Time Machine disk or a cloud backup of the whole computer.</p>"
    if newest:
        where += f"<p>The newest when this was printed: {desk.esc(newest.name)}. Use the latest one there.</p>"
    if enc or bk.setting("BACKUP_ENCRYPT", "").lower() in ("on", "yes", "true", "1"):
        where += f"<p><strong>The backups are encrypted.</strong> The passphrase is {('kept here: ' + desk.esc(phrase)) if phrase else 'in ______________________ (write where it is kept, never the passphrase itself)'}.</p>"
        if not phrase:
            warn.append('Write on the card where the passphrase is kept, or give it: --passphrase-kept "the safe". It must be somewhere other than this computer')
    steps = ["Mark the lost computer as lost, or erase it, from another device (Find My for a Mac; account.microsoft.com for Windows).",
             "From another device, change the passwords for your mail and your password manager, and sign the lost computer out of Claude and GitHub.",
             "On the new computer, install Claude Code and Python 3, then sign in to Claude.",
             "Get Kit's installer: the newest KIT zip from its releases page, or from the backup folder. Unzip it and run the installer in platform/mac or platform/windows.",
             "Bring your own files back: kit-backup restore ARCHIVE --to a new folder. Look it over, then copy it into Kit's folder.",
             "Check it: kit doctor, then kit-selftest. Sign in to each thing below as Kit asks for it.",
             "Run kit-backup, so the new computer has a backup of its own."]
    body = (f'<p class="small">Printed {kd.fmt(kd.today())}. Keep it away from the computer: with your papers, or with someone you trust.</p>'
            f"<h2>Where the backups are</h2>{where}<h2>What to do, in order</h2><ol>" + "".join(f"<li>{desk.esc(s)}</li>" for s in steps) + "</ol>"
            "<h2>What to sign in to again</h2><ul>" + "".join(f"<li>{desk.esc(s)}</li>" for s in signins(kit)) + "</ul>"
            + (f"<h2>Who can help</h2><p>{desk.esc(call)}</p>" if call else "") + "<p>There are no passwords on this card, on purpose.</p>")
    f = desk.write_private(kit / "briefs" / "if-this-computer-is-lost.html", desk.page("If this computer is lost", body))
    print(f"Saved {f.relative_to(kit)}: print it, and keep it somewhere other than with the computer.")
    if show:
        print(re.sub(r"\n{3,}", "\n\n", re.sub(r"<[^>]+>", "", re.sub(r"</(?:p|li|h2)>", "\n", body))).replace("&#x27;", "'"))
    for w in warn:
        print(f"- {w}.")
    return 0
