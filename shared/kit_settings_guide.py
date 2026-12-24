"""kit_settings_guide: what helps you find your way around the settings page (1.8.47), for kit_settings_page and
`kit-settings find`. It reads; the only file it writes is the page's own undo list and theme (STATE).

  topics(group, keys)     a group's run settings split into the sections you'd look for
  words(s)                the everyday words a setting answers to, beside its own name, label, and help
  search(items, query)    the settings a plain sentence is about ("fewer texts at night"), best first
  related(key, keys)      the settings that go with one
  places(items)           who sees what: each place Kit's output goes, whether it's on, and what it gets
  models(kit)             the model each agent and each scheduled run uses, and why
  permissions(home)       how many of Claude Code's rules allow, ask, and deny, and the rules (read only, always)
  remember(kit, ...), last_change(kit), undo(kit)
                          the last saves from the page, and putting the newest one back: only while each file is still
                          exactly as that save left it
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re

STATE = ".install/state/settings-page.json"
KEEP = 10

# (title, what it's about, the keys): a key goes to the first line that matches.
TOPICS = {
    "delivery": [
        ("You, and where things go", "Your name, and the channel each side uses.", r"^(OWNER_NAME|DELIVERY|IMESSAGE)"),
        ("Texting Kit from your phone", "Questions, changes, and approvals by text.", r"^(TEXTBACK|PHONE_)"),
        ("The brief, read aloud", "An audio file for the drive.", r"^AUDIO_"),
    ],
    "briefs": [
        ("Quiet hours and the rest day", "When Kit's texts and runs wait.", r"^(QUIET_HOURS|REST_DAY|WEEKLY_AFTER_REST)"),
        ("Which days, and when a run is missed", "The days with a brief, and how late one may catch up.",
         r"^(SKIP_DAYS|RUN_WINDOW_|DEGRADED_MODE|LOCAL_FALLBACK)"),
        ("What's in the morning brief", "Sections to turn on or off.",
         r"^(CHANGES|QUIET_DAY|UPKEEP|LIFE_DASHBOARD|TIMEOFF|REVIEW_READINESS|CHURCH_|PRAYER_|TUNING_|RECOGNIZE_AFTER|LANE_BRIEF|"
         r"WSJF_BRIEF|QUEUE_AUTO|PEER_LESSONS|RECEIPTS|SHORTCUT)"),
        ("What's in the weekly review", "Sections to turn on or off.",
         r"(_WEEKLY|^LOOSE_ENDS|^WHATSNEW|^HEATMAP|^TECH_DEBT|^TEMPLATE_CHECK|^DECISION_JOURNAL|^FACTS_|^DEPENDENCY|^RECOGNIZE_EVERY|"
         r"^MONTH_|^ARCH_|^FITNESS|^STATUS_PAGE)"),
        ("The end of the day", "The wrap, and what's in it.", r"^(EOD|WRAP_)"),
        ("Your time", "Focus time, drives, a day that fits, and the time map.", r"^(FOCUS_|MEETLOAD|TRAVEL|DAYFIT|TIMEMAP)"),
        ("Demands, tickets, and PPM Express", "The work systems the brief looks at.", r"^(DEMAND_|TICKET_|PPMX_|REG_WATCH)"),
        ("Calendar, mail, and slow parts", "Saved copies, files to read, and how long Kit waits.", r"."),
    ],
    "connectors": [
        ("Mail apps", "Which mail app Kit reads and drafts in.", r"^KITMAIL"),
        ("Outlook", "What Kit does when Outlook is slow or stuck.", r"^OUTLOOK"),
        ("Checks before a run", "Your network and connectors, looked at first.", r"^(CONNECT|PREFLIGHT|MONITOR_GUARD|GUARD_|MCP_WATCH)"),
        ("New tools, and what connectors say", "The new-tool alarm, and labels on outside text.", r"^(TOOLWATCH|UNTRUSTED)"),
        ("PPM Express and tickets", "Addresses and names; never a token.", r"."),
    ],
    "budget": [
        ("Spending", "Your monthly budget and the warnings before it.", r"^(COST|USAGE)"),
        ("Time limits", "How long each run may take.", r"TIMEOUT|^RUN_LOCK"),
        ("Trying again, and alerts", "When a run fails.", r"."),
    ],
    "documents": [
        ("Second opinion", "Another model's view of a draft.", r"^SECOND_"),
        ("Your books", "Names, readers, and endorsements.", r"^(AUTHOR|READER_|BLURB)"),
        ("Before mail goes out", "Heated replies and thread checks.", r"^(COOLOFF|THREADCHECK)"),
        ("The library and reviews", "Indexes, drift, and readiness.", r"^(LIBRARY|MONITOR_|READINESS|ARCH_|READTIME)"),
        ("Your how-to site", "Where it is and when it's rebuilt.", r"^DOCSITE"),
        ("CMDB and the team map", "Exports, drift, and load.", r"."),
    ],
    "privacy": [
        ("What leaves this computer", "Pages in OneDrive and other machines Kit may ask.", r"^(ONEDRIVE|PUBLISH|LOCAL_FALLBACK|HOMELAB)"),
        ("Backups", "Where they go, how many, and the checks.", r"^(BACKUP|SNAPSHOT)"),
        ("Copies Kit keeps, and its checks", "Drafts, texts, and words to watch for.", r"."),
    ],
    "advanced": [
        ("What unattended runs may use", "Tools allowed or blocked.", r"^(ALLOW|BLOCK|UNATTENDED)"),
        ("Releases and other Kits", "Signing, claims, and this Kit's ID.", r"^(RELEASE|KIT_ID)"),
        ("Everything else", "Including keys with no description here.", r"."),
    ],
}

# Everyday words, and the settings they mean.
EVERYDAY = [
    ("text texts message messages phone sms imessage", r"^(DELIVERY|IMESSAGE|TEXTBACK|PHONE_|QUIET_HOURS|REST_DAY_HOLD|RUN_ALERTS$)"),
    ("night evening sleep late quiet disturb silence fewer less bother stop", r"^(QUIET_|REST_DAY_HOLD|TEXTBACK_MAX|QUIET_DAY)"),
    ("sabbath rest day off weekend saturday sunday", r"^(REST_DAY|SKIP_DAYS|WEEKLY_AFTER|WRAP_WORKDAYS)"),
    ("money spend spending cost price cheap expensive budget dollars limit", r"^(COST|USAGE)"),
    ("model claude opus sonnet haiku chatgpt gpt smarter", r"(_MODEL$|^SECOND_|^LOCAL_FALLBACK|^LANE_|PROFILE)"),
    ("privacy private share sharing leave leaves see sees publish cloud", r"^(ONEDRIVE|PUBLISH|SECOND_OPINION|LANE_|LOCAL_FALLBACK|DELIVERY|WORK_TERMS)"),
    ("backup backups copy copies lost recover restore safe", r"^(BACKUP|SNAPSHOT|EDITS_KEEP|KITMAIL_RECORD)"),
    ("drive driving travel car commute between", r"^(TRAVEL|FOCUS_)"),
    ("focus concentrate busy meetings meeting interrupt", r"^(FOCUS|MEETLOAD|DAYFIT|TIMEMAP)"),
    ("slow stuck hang hangs timeout wait waiting long", r"(TIMEOUT|^HOOK_|^OUTLOOK|^RETRY|^RUN_LOCK|_WAIT)"),
    ("shorter short longer trim section sections hide show remove brief briefs", r"(_BRIEF$|_WEEKLY$|^CHANGES$|^QUIET_DAY|^UPKEEP$|^TUNING|^AUDIO_BRIEF_DETAIL)"),
    ("angry heated upset mad reply replies regret", r"^(COOLOFF|THREADCHECK)"),
    ("listen audio voice read aloud speak", r"^AUDIO"),
    ("error errors fail failed failing broken alert alerts", r"^(RUN_ALERTS|RUN_FAIL|RETRY|RELIABILITY|CONNECTOR_FAIL)"),
    ("mail email outlook inbox", r"^(KITMAIL|OUTLOOK|MAIL_|DELIVERY_EMAIL)"),
    ("todo todos task tasks reminders list", r"^(TODOS|REMINDERS|QUEUE|WAITING|SYNC)"),
    ("safe safety allow permission tool tools block", r"^(ALLOW|BLOCK|UNATTENDED|TOOLWATCH|MONITOR_GUARD)"),
    ("book books author reader readers", r"^(AUTHOR|READER|BLURB)"),
    ("church prayer", r"^(CHURCH|PRAYER|REST_DAY$)"),
    ("name called", r"^(OWNER_NAME|AUTHOR_NAME|CHAT_NAMES)$"),
]
STOP = set("""a an and are at be by can do does for from get give go how i in into is it kit kit's let make me my not of on or
out set settings should so that the their them then there these this to turn up want what when where which who will with you your
change changes don't dont no send sending""".split())


def topics(group, keys):
    """[(title, help, [keys])] in the page's order, the empty ones left out; one unnamed topic for a small group."""
    if group not in TOPICS or len(keys) < 9:
        return [("", "", list(keys))] if keys else []
    left, out = list(keys), []
    for title, about, rx in TOPICS[group]:
        mine = [k for k in left if re.search(rx, k)]
        left = [k for k in left if k not in mine]
        if mine:
            out.append((title, about, mine))
    if left:
        out.append(("More", "", left))
    return out


def stem(w):
    w = w.lower().strip("'")
    for end in ("ings", "ing", "ies", "es", "s", "ed"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            return w[:-len(end)] + ("y" if end == "ies" else "")
    return w[:-1] if w.endswith("e") and len(w) > 4 else w


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9_']+", text.lower()) if w]


def words(s):
    return " ".join(w for w, rx in EVERYDAY if s["kind"] == "config" and re.search(rx, s["name"]))


def score(s, asked):
    """How much of what was asked this setting answers: its name and label count more than its help."""
    name = {stem(w) for w in tokens(s["label"] + " " + s["name"].replace("_", " "))}
    every = {stem(w) for w in tokens(words(s))}
    about = {stem(w) for w in tokens(s["help"] + " " + s["section"] + " " + s["source"].rsplit("/", 1)[-1])}
    return sum(3 if w in name else 2 if w in every else 1 if w in about else 0 for w in asked), \
        sum(1 for w in asked if w in name | every | about)


def search(items, query, limit=12):
    asked = list(dict.fromkeys(stem(w) for w in tokens(query) if w not in STOP))
    if not asked:
        return []
    got = [(score(s, asked), i, s) for i, s in enumerate(items)]
    best = max((hit for (_p, hit), _i, _s in got), default=0)
    if not best:
        return []
    return [s for (p, hit), i, s in sorted((g for g in got if g[0][1] == best), key=lambda g: (-g[0][0], g[1]))][:limit]


def related(key, keys, text=""):
    """Up to four settings that go with KEY: the ones its help names, then the ones that share its first words."""
    named = [k for k in re.findall(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)*\b", text) if k in keys and k != key]
    parts = key.split("_")
    named += [k for k in keys if k.startswith(key + "_")]
    for n in range(len(parts) - 1, 0, -1):
        stem_ = "_".join(parts[:n])
        if len(stem_) < 4:
            break
        named += [k for k in keys if k != key and (k == stem_ or k.startswith(stem_ + "_"))]
        if len(named) >= 4:
            break
    return list(dict.fromkeys(named))[:4]


# ---------------------------------------------------------------- who sees what
def _v(items, name):
    s = next((s for s in items if s["kind"] == "config" and s["name"] == name), None)
    return (s["raw"] or s.get("default") or "") if s else ""


def places(items):
    """[(place, on, what it gets, [the settings that decide it])]"""
    v = lambda k: _v(items, k)  # noqa: E731
    everyday, pers, work = v("DELIVERY"), v("DELIVERY_PERSONAL"), v("DELIVERY_WORK")
    name = {"imessage": "a text", "local": "this computer", "outlook-drafts": "an Outlook draft", "outlook-review":
            "an Outlook draft, open", "sms": "a text (Windows)"}
    say = lambda x: ", ".join(name.get(c, c) for c in x.split()) or "nowhere yet"  # noqa: E731
    on = lambda k: v(k) == "on"  # noqa: E731
    return [
        ("Your personal side", bool(pers or everyday), f"Your brief and texts, by {say(pers or everyday)}. Work items stay out of it "
         "when the two sides are apart.", ["DELIVERY_PERSONAL", "DELIVERY"]),
        ("Your work side", bool(work or everyday), f"Work items only, by {say(work or everyday)}. Personal items are never named.",
         ["DELIVERY_WORK", "DELIVERY"]),
        ("Questions by text", on("TEXTBACK"), "Answers go only to you. Care notes, letters, feedback, and Kit's own files are never "
         "read for one.", ["TEXTBACK", "TEXTBACK_ASK"]),
        ("The OneDrive pages", bool(v("ONEDRIVE_PUBLISH_DIR")), "The work brief as a page" + (", and the personal one too."
         if on("PUBLISH_PERSONAL") else "; the personal one stays here."), ["ONEDRIVE_PUBLISH_DIR", "PUBLISH_PERSONAL"]),
        ("Another model, for a second opinion", v("SECOND_OPINION") not in ("", "off"), "A draft you name, never Kit's private folders.",
         ["SECOND_OPINION", "SECOND_OPINION_PROFILE", "SECOND_OPINION_DATA_CLASS"]),
        ("A model on another machine of yours", v("LOCAL_FALLBACK") not in ("", "off"), "The brief's own files, when Claude can't be "
         "reached.", ["LOCAL_FALLBACK", "LOCAL_FALLBACK_WORK", "LOCAL_FALLBACK_ANY_HOST"]),
        ("The audio brief", on("AUDIO_BRIEF"), "Your personal text read aloud" + (", with your to-dos named."
         if v("AUDIO_BRIEF_DETAIL") == "named" else "; to-dos are counted, not named."), ["AUDIO_BRIEF", "AUDIO_BRIEF_DETAIL"]),
        ("A copy of the backup elsewhere", v("BACKUP_OFFSITE") == "on" or bool(v("BACKUP_OFFSITE_DIR")), "The encrypted archive only.",
         ["BACKUP_OFFSITE", "BACKUP_OFFSITE_DIR", "BACKUP_ENCRYPT"]),
    ]


def models(kit):
    """([(kind, name, model, profile, where that comes from)], "" or what's wrong)."""
    import kit_models as km
    try:
        cfg = km.load(kit)
        folder = pathlib.Path(kit) / ".install/kit/agents"
        folder = folder if folder.is_dir() else pathlib.Path(__file__).resolve().parent.parent / "kit/agents"
        names = sorted(p.stem for p in folder.glob("*.md")) if folder.is_dir() else []
        rows = [("run", m, km.resolve_run(cfg, m)) for m in km.RUN_MODES] + [("agent", n, km.resolve_agent(cfg, n)) for n in names]
    except Exception as ex:  # noqa: BLE001 - a models.json that can't be read is said on the page, not a page that won't open
        return [], f"{type(ex).__name__}: {str(ex)[:200]}"
    return [(k, n, r["model"], r["profile"] or "", r["source"]) for k, n, r in rows], ""


def whats_new(kit, items, versions=2):
    """[(version, date, [(what's new, [setting names in it])])] for the newest releases that brought or changed a setting
    (1.8.48), from the changelog Kit was installed with: the ones worth a look here, beside the setting."""
    try:
        text = (pathlib.Path(kit) / ".install/CHANGELOG.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    known, out = {s["name"] for s in items if s["kind"] == "config"}, []
    for part in re.split(r"(?m)^## ", text)[1:]:
        m = re.match(r"\[(\d+\.\d+\.\d+)\]\s*-\s*(\S+)", part)
        if not m:
            continue
        got = []
        for sec in re.split(r"(?m)^### ", part)[1:]:
            if not re.match(r"(Added|Changed)\b", sec):
                continue
            for b in re.findall(r"(?ms)^- (.*?)(?=^- |^#|\Z)", sec):
                b = " ".join(b.split())
                keys = list(dict.fromkeys(k for k in re.findall(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b|\b[A-Z]{3,}\b", b) if k in known))
                if keys:
                    got.append((re.sub(r"`([^`]*)`", r"\1", b), keys))
        if got:
            out.append((m.group(1), m.group(2), got))
        if len(out) >= versions:
            break
    return out


def permissions(home=None):
    """({"allow": [...], "ask": [...], "deny": [...]}, "" or why they can't be read) from Claude Code's settings."""
    p = pathlib.Path(home or pathlib.Path.home()) / ".claude/settings.json"
    try:
        got = json.loads(p.read_text(encoding="utf-8-sig")).get("permissions") or {}
        return {k: [str(x) for x in got.get(k) or []] for k in ("allow", "ask", "deny")}, ""
    except FileNotFoundError:
        return {"allow": [], "ask": [], "deny": []}, "Claude Code has no settings file here"
    except (OSError, ValueError, AttributeError) as ex:
        return {"allow": [], "ask": [], "deny": []}, f"Claude Code's settings can't be read ({type(ex).__name__})"


# ---------------------------------------------------------------- the page's own file: the theme, and the last saves
def state(kit):
    try:
        d = json.loads((pathlib.Path(kit) / STATE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(kit, d):
    p = pathlib.Path(kit) / STATE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(str(tmp), str(p))


def set_theme(kit, theme):
    if theme not in ("", "light", "dark"):
        raise ValueError("the theme is light, dark, or empty (as the computer is)")
    _save(kit, dict(state(kit), theme=theme))


def _sha(path):
    try:
        return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def remember(kit, done):
    """Keep a save so it can be undone. DONE: [(label, source, backup path)] in the order they were written; a file
    written more than once goes back to its first copy. The settings' values aren't kept here, only their names."""
    files = {}
    for _label, source, bak in done:
        files.setdefault(source, {"backup": str(bak)})
    for source, f in files.items():
        f["after"] = _sha(pathlib.Path(kit) / source)
    d = state(kit)
    d["saves"] = ([{"at": dt.datetime.now().isoformat(timespec="seconds"), "labels": [x[0] for x in done], "files": files}]
                  + list(d.get("saves") or []))[:KEEP]
    _save(kit, d)


def last_change(kit):
    """The newest save, with "why" when it can't be put back; None when there's none."""
    saves = state(kit).get("saves") or []
    if not saves:
        return None
    s = dict(saves[0], why="")
    for source, f in s["files"].items():
        if _sha(pathlib.Path(kit) / source) != f["after"]:
            s["why"] = f"{source} has changed since"
        elif not pathlib.Path(f["backup"]).is_file():
            s["why"] = "its copy of the old file is gone"
    return s


def undo(kit):
    """Put the newest save back. Returns the files written; raises ValueError with why not."""
    s = last_change(kit)
    if not s:
        raise ValueError("there's no save from this page to undo")
    if s["why"]:
        raise ValueError(f"it can't be undone here: {s['why']}. Snapshots can still put the settings back")
    out = []
    for source, f in s["files"].items():
        path = pathlib.Path(kit) / source
        mode = path.stat().st_mode & 0o777
        tmp = path.with_name(path.name + f".{os.getpid()}.kit-settings.tmp")
        tmp.write_bytes(pathlib.Path(f["backup"]).read_bytes())
        if os.name != "nt":
            os.chmod(tmp, mode)
        os.replace(str(tmp), str(path))
        out.append(source)
    d = state(kit)
    d["saves"] = (d.get("saves") or [])[1:]
    _save(kit, d)
    return out, s["labels"]
