"""kit_privacy: the privacy map (1.9.0): one page of every place Kit keeps private records, and where each may go.

  FOLDERS          the desks Kit knows, with who each is for and what's in it. Your own go in .install/privacy.json:
                   {"folders": {"NAME": {"audience": "personal", "what": "..."}}}
  places(kit)      a row for each folder and record file in Kit's folder, and for each place Kit keeps copies
  problems(rows)   what doesn't add up: a folder nobody has declared, a private one other people on this computer can read,
                   one in Kit's git history that shouldn't be, and one the lists of closed folders disagree about
  page(rows)       the map as Markdown

Nothing here is a second list of rules: who a folder is closed to comes from the code that closes it (kit_permissions for
unattended runs and chats, kit-textback for texts, kit-library for text-safe searches, kit_audience for other models), and
history, backup, and retention from git, kit-backup's settings, and retention.json. Only names, counts, and dates are read,
never what's in a file. Standard library only.
"""
import ast
import json
import os
import pathlib
import stat
import subprocess
import time

import kit_audience
import kit_closed
import kit_permissions

# Who a folder is for: work, mixed (both), personal, church, care, private (yours alone), or kit (Kit's own upkeep).
FOLDERS = {
    "agents": ("kit", "the agents' instructions"), "archradar": ("work", "the architecture radar"),
    "airegister": ("work", "the register of AI uses"), "arb": ("work", "review board papers"),
    "audit": ("kit", "the record of what Kit did"), "author": ("personal", "books, readers, royalties, and proofs"),
    "briefs": ("mixed", "the briefs, and the pieces each was made from"),
    "claims": ("work", "vendors' claims and what became of them"), "cmdb": ("work", "exports of the configuration database"),
    "controls": ("work", "the control map"), "coverage": ("mixed", "who covers what while you're away"),
    "decision-journal": ("private", "decisions and how they turned out"), "decisions": ("work", "architecture decisions"),
    "delegate": ("mixed", "work handed to someone else"), "diagrams": ("work", "diagrams"),
    "exits": ("work", "exit plans for vendors"), "feedback": ("private", "notes for feedback to people"),
    "fitness": ("work", "the fitness functions"), "handoffs": ("mixed", "handoffs and their check-ins"),
    "homelab": ("personal", "the machines at home"), "household": ("private", "the house: sitter notes, shutoffs, and what you own"),
    "offline": ("private", "day folders to carry with no connection"),
    "quarter": ("private", "the quarter's goals and hours"), "papers": ("private", "papers that came in, named and filed"), "career": ("private", "target roles and what shows them"),
    "threads": ("private", "requests in several threads, and threads put off"), "inbox": ("mixed", "files dropped in for Kit"),
    "journal": ("private", "the journal"), "lessons": ("kit", "what Kit has learned to do differently"),
    "letters": ("private", "letters, and the signature"), "library": ("mixed", "documents filed for search"),
    "meetings": ("mixed", "notes and minutes"), "memory": ("mixed", "what Kit remembers"),
    "memos": ("private", "voice memos turned into to-dos"), "models": ("kit", "which model does what"),
    "outbox": ("mixed", "drafts waiting for you to send"), "preferences": ("kit", "how you like things done"),
    "desks": ("kit", "the pages of Kit's instructions for one kind of work"),
    "principles": ("work", "the principles exceptions are measured against"),
    "receipts": ("private", "receipts"), "research": ("mixed", "research, with its sources"),
    "risks": ("work", "the risk register"), "sandbox": ("kit", "practice copies"), "skills": ("kit", "Kit's skills"),
    "templates": ("mixed", "documents to start from"), "times": ("mixed", "time records"),
    "timemap": ("work", "where the hours go"), "trading": ("personal", "trading records"),
    "waves": ("work", "waves of work and their order"),
}
FILES = {
    "QUEUE.md": ("mixed", "the to-do list"), "STATUS.md": ("mixed", "what's under way"), "KIT.md": ("kit", "Kit's instructions"),
    "dates.json": ("personal", "birthdays and other dates"), "expiry.json": ("mixed", "what runs out, and when"),
    "touch.json": ("personal", "people to keep in touch with"), "errands.json": ("personal", "errands"),
    "lent.json": ("personal", "things lent and borrowed"), "meals.json": ("personal", "the week's meals"),
    "purchases.json": ("personal", "purchases to think over"), "meeting-worth.json": ("work", "which meetings earn their time"),
    "oncall.json": ("work", "services and who covers them"),
    "answers.json": ("work", "answers you've kept"), "answers-asked.json": ("work", "questions with no kept answer"),
    "times.json": ("mixed", "how long things take"), "models.json": ("kit", "which model does what"),
}
PRIVATE = ("private", "care", "church", "personal")
COPIES = (   # (where, what, what clears it)
    (".install/undo", "what Kit's commands changed, for kit-undo", "UNDO_DAYS"),
    (".install/backups", "Kit's own files before an update", None),
    (".install/logs", "what ran and how it went; no record's contents", None),
    (".install/cache", "calendars and other answers kept for speed", None),
    (".install/textback", "texts to Kit and its replies", None),
    (".install/library", "the search index of the library", None),
    (".install/letters-inbox", "letters waiting to be read", None),
    (".install/tmp", "files on their way somewhere", None),
)
OPEN_TO_ALL = stat.S_IRGRP | stat.S_IROTH


def _config(kit):
    out = {}
    try:
        for line in (kit / kit_permissions.CONFIG_REL).read_text(encoding="utf-8-sig").splitlines():
            m = kit_permissions.CONFIG_LINE.match(line)
            if m:
                out[m.group(1)] = m.group(2).split(" #")[0].strip().strip("\"'")
    except OSError:
        pass
    return out


def declared_list(path, name):
    """A list of names a command declares (TEXT_CLOSED = (...)), read from its code."""
    try:
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == name for t in node.targets):
                return tuple(ast.literal_eval(node.value))
    except (OSError, SyntaxError, ValueError):
        pass
    return None


def declarations(kit):
    out = {**FOLDERS, **FILES}
    p = kit / ".install/privacy.json"
    problem = None
    if p.exists():
        try:
            for name, d in json.loads(p.read_text(encoding="utf-8-sig"))["folders"].items():
                if d["audience"] not in kit_audience.AUDIENCES:
                    raise ValueError(f"{name}'s audience isn't one Kit knows")
                out[name.strip("/")] = (d["audience"], str(d.get("what", "")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            problem = f".install/privacy.json can't be used: {e or type(e).__name__}"
    return out, problem


def closed(name, folders):
    """'closed' (all of it), 'part' (something inside is), or 'open'."""
    if any(name == d or name.startswith(d + "/") for d in folders):
        return "closed"
    return "part closed" if any(d.startswith(name + "/") for d in folders) else "open"


def _ignored(kit, names):
    """{name: "in history" | "in older history" | "left out" | "unknown" | "no history"}: whether Kit's git history has it: now, or
    only in versions from before or on another branch (every one it can reach; 1.9.4). A git that didn't answer is "unknown", never "left out" (1.9.3)."""
    if not (kit / ".git").exists():
        return {n: "no history" for n in names}

    def files(*args):
        try:
            r = subprocess.run(["git", "-C", str(kit), *args], capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return {f for f in r.stdout.decode("utf-8", "replace").split("\0") if f} if r.returncode == 0 else None
    now = files("ls-files", "-z")
    if now is None:
        return {n: "unknown" for n in names}
    under = lambda n, fs: any(f == n or f.startswith(n + "/") for f in fs)  # noqa: E731
    older = files("log", "--all", "-m", "--diff-filter=AD", "--no-renames", "--format=", "--name-only", "-z")
    return {n: "in history" if under(n, now) else "left out" if older is not None and not under(n, older)
            else "unknown" if older is None else "in older history" for n in names}


def _rules(kit):
    try:
        got = json.loads((kit / "memory/context/retention.json").read_text(encoding="utf-8-sig")).get("rules", [])
        return [r for r in got if isinstance(r, dict) and r.get("root", "kit") == "kit" and r.get("action") == "dispose"]
    except (OSError, ValueError, AttributeError):
        return []


def _look(p):
    """(files, newest, how many of them anyone else on this computer could read)."""
    n, newest, open_ = 0, 0, 0
    if p.is_file():
        st = p.stat()
        return 1, st.st_mtime, int(bool(st.st_mode & OPEN_TO_ALL))
    for base, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__")]
        for f in files:
            try:
                st = os.lstat(os.path.join(base, f))
            except OSError:
                continue
            if f == ".DS_Store":
                continue
            n += 1
            newest = max(newest, st.st_mtime)
            open_ += bool(st.st_mode & OPEN_TO_ALL)
    return n, newest, open_


def _shut(p, kit):
    """Whether a folder above it (Kit's own, or this one) already keeps everyone else out."""
    for d in [p] + [x for x in p.parents if x == kit or kit in x.parents or x in kit.parents]:
        try:
            if d.is_dir() and not d.stat().st_mode & (stat.S_IXGRP | stat.S_IXOTH):
                return True
        except OSError:
            pass
    return False


def places(kit):
    kit = pathlib.Path(kit)
    decl, problem = declarations(kit)
    cfg = _config(kit)
    shared = pathlib.Path(__file__).resolve().parent
    texts = kit_closed.FOLDERS
    skip = declared_list(shared / "bin/kit-backup", "SKIP_DIRS") or (".install/logs", ".install/library")
    encrypted = cfg.get("BACKUP_ENCRYPT", "off").lower() in ("on", "yes", "true", "1")
    if not cfg.get("BACKUP_DIR") and pathlib.Path("~/Claude/Agents/kit-backups").expanduser().is_dir():
        cfg["BACKUP_DIR"] = "~/Claude/Agents/kit-backups"
    names = sorted((e.name for e in kit.iterdir() if (e.is_dir() and not e.name.startswith(".")) or e.name in FILES),
                   key=lambda n: (n in FILES, n.lower()))
    names += [n for n in sorted(decl) if "/" in n and (kit / n).exists()]
    hist, rules = _ignored(kit, names), _rules(kit)
    rows = []
    for n in names:
        p = kit / n
        files, newest, open_ = _look(p)
        who, what = decl.get(n, (None, ""))
        rule = [r for r in rules if any(str(g).split("/", 1)[0] == n.split("/", 1)[0] for g in r.get("paths", []))]
        rows.append({
            "name": n, "folder": p.is_dir(), "audience": who, "what": what, "files": files,
            "newest": time.strftime("%Y-%m-%d", time.localtime(newest)) if newest else None,
            "readable": bool(open_) and os.name != "nt" and not _shut(p, kit),
            "history": hist[n], "backup": "left out" if n in skip else "encrypted" if encrypted else "in it",
            "texts": closed(n, kit_audience.closed_to(texts, kit)), "chat": closed(n, kit_permissions.chat_closed(kit)),
            "models": closed(n, kit_audience.closed_to(kit_audience.PROTECTED_FOLDERS, kit)),
            "runs": "read only" if n not in kit_permissions.RUN_WRITABLE else "read and write",
            "kept": (f"{min(r['older_than_days'] for r in rule if isinstance(r.get('older_than_days'), int))} days"
                     if any(isinstance(r.get("older_than_days"), int) for r in rule) else "until you remove it"),
        })
    copies = []
    for rel, what, key in COPIES:
        p = kit / rel
        if p.exists():
            files, newest, open_ = _look(p)
            copies.append({"name": rel, "what": what, "files": files,
                           "newest": time.strftime("%Y-%m-%d", time.localtime(newest)) if newest else None,
                           "backup": "left out" if rel in skip else "encrypted" if encrypted else "in it",
                           "kept": f"{cfg.get(key) or '14'} days" if key else "until Kit replaces it"})
    outside = [{"name": label, "where": cfg[key], "what": what} for key, label, what in (
        ("ONEDRIVE_PUBLISH_DIR", "The published briefs", "work sections" + (
            " and personal ones" if cfg.get("PUBLISH_PERSONAL", "").lower() in ("on", "1", "yes", "true") else " only")),
        ("BACKUP_DIR", "The backups", "everything above that isn't left out" + (", encrypted" if encrypted else ", not encrypted")),
        ("BACKUP_OFFSITE_DIR", "The second copy of the backups", "the same archives")) if cfg.get(key)]
    return {"rows": rows, "copies": copies, "outside": outside, "encrypted": encrypted, "problem": problem}


def problems(m):
    out = [m["problem"]] if m["problem"] else []
    for r in m["rows"]:
        if r["audience"] is None and r["files"]:
            out.append(f"{r['name']}: nobody has said who this is for (add it to .install/privacy.json)")
        if r["audience"] not in PRIVATE:
            continue
        if r["readable"]:
            out.append(f"{r['name']}: other people who use this computer could open some of its files")
        if r["audience"] in ("private", "care") and r["history"] in ("in history", "in older history"):
            out.append(f"{r['name']}: {r['audience']}, but in Kit's git history")
        if r["audience"] in ("private", "care"):
            for where, say in (("texts", "texted questions"), ("chat", "chats"), ("models", "other models")):
                if r[where] == "open":
                    out.append(f"{r['name']}: {r['audience']}, but open to {say}")
    if not m["encrypted"] and any(o["name"] == "The backups" for o in m["outside"]):
        out.append("the backups aren't encrypted (BACKUP_ENCRYPT)")
    return out


def page(m, day):
    out = ["# Where Kit keeps things, and who can see them", "", f"As of {day}. Counts and rules only: nothing here is from a "
           "record itself.", ""]
    bad = problems(m)
    out += ["## To look at", ""] + ([f"- {b}" for b in bad] or ["Nothing: every folder is declared, and the lists agree."]) + [""]
    out += ["## Folders and lists", "",
            "| Place | For | What's there | Files | Last changed | Git history | Backup | Kept | Texts | Chats | Other models |",
            "|---|---|---|--:|---|---|---|---|---|---|---|"]
    for r in m["rows"]:
        out.append(f"| {r['name']} | {r['audience'] or 'not declared'} | {r['what']} | {r['files']} | {r['newest'] or ''} | "
                   f"{r['history']} | {r['backup']} | {r['kept']} | {r['texts']} | {r['chat']} | {r['models']} |")
    out += ["", "Unattended runs read these within their own allow lists and write only to briefs/ and journal/ unless a run "
            "declares more (kit-permissions show).", ""]
    if m["copies"]:
        out += ["## Copies Kit makes", "", "| Place | What's there | Files | Last changed | Backup | Kept |", "|---|---|--:|---|---|---|"]
        out += [f"| {c['name']} | {c['what']} | {c['files']} | {c['newest'] or ''} | {c['backup']} | {c['kept']} |" for c in m["copies"]]
        out.append("")
    if m["outside"]:
        out += ["## Outside Kit's folder", "", "| What | Where | What goes |", "|---|---|---|"]
        out += [f"| {o['name']} | {o['where']} | {o['what']} |" for o in m["outside"]]
        out.append("")
    return "\n".join(out)
