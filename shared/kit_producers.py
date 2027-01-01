"""kit_producers: everything that can put a section in the brief, in one table (1.8.49): Kit's own parts, in the order they
run, and your own hooks. kit-settings desks and the settings page's Desks panel read it, and so does the preview of a change.

  PRODUCERS               [P(...)] Kit's own, each with
      name      its file, briefs/extra-NAME.txt          about     what it is, in a few words
      run       the command, as a list                   modes     the runs it's in: morning, weekly
      switch    (KEY, what it is when unset) of the setting that turns it on or off, or None (it speaks only when it
                has something to say)                     needs     a file in Kit's folder it waits for, or ""
      when      "", "first-week" (days 1 to 7), or "KEY:default" (a weekday number, Monday 1)
      timeout   seconds, or (KEY, default)
      keep      True when its section stays even if the command says it found something (exit 1)
      steady    True when its answer goes by the date and the files it reads, never by the time of day (1.9.8): kit-briefprep
                keeps such an answer for the day while nothing it read has changed (kit_reuse). A test holds every steady
                command to it: none may ask the time
  due(p, mode, day, value, kit)   whether it's its turn in this run
  command(p, mode, test, value)   the command with what this run adds to it
  is_on(p, value)         whether it's on, VALUE(key, default) giving a setting
  hooks(kit)              [{"name", "on", "audience"}] your own, from .install/brief.d
  table(kit, value)       [{"name", "about", "command", "on", "why", "switch", "audience", "yours", "lines", "said", "used"}]: a desk
                          to a row, with counts and dates only, never what's inside

Standard library only.
"""
import datetime as dt
import os
import pathlib
import re

import kit_audience as ka

BOTH, AM, WEEK = ("morning", "weekly"), ("morning",), ("weekly",)


class P:
    def __init__(self, name, about, run, modes=BOTH, switch=None, needs="", when="", timeout=60, keep=False, steady=False):
        self.name, self.about, self.run, self.modes = name, about, run, modes
        self.switch, self.needs, self.when, self.timeout, self.keep, self.steady = switch, needs, when, timeout, keep, steady


PRODUCERS = [
    P("first", "What you left yourself to start with", ["kit-wrap", "first", "--brief"], AM, needs=".install/state/first-ten.json"),
    P("mcp-watch", "Connectors whose sign-in lapsed", ["kit-mcp-watch", "brief"], switch=("MCP_WATCH", "on")),
    P("docsite", "Your how-to site, when its build finds something", ["kit-docsite", "build", "--brief"], AM, ("DOCSITE_REFRESH", "off"), timeout=300, keep=True),
    P("upkeep", "Home upkeep that's due", ["kit-upkeep", "due", "--brief"], AM, ("UPKEEP", "off"), keep=True, steady=True),
    P("ppmx-pulse", "What changed in PPM Express", ["kit-ppmx", "pulse", "--brief", "--save"], AM, ("PPMX_PULSE", "off"), when="PPMX_PULSE_DAY:1",
      timeout=("PPMX_PULSE_TIMEOUT", 300)),
    P("arch-digest", "The monthly architecture digest", ["kit-digest", "--write", "--month", "last", "--brief"], WEEK, ("ARCH_DIGEST", "off"),
      when="first-week", timeout=("ARCH_DIGEST_TIMEOUT", 300)),
    P("techdebt", "Technical debt past its date", ["kit-techdebt", "brief", "weekly"], WEEK, ("TECH_DEBT_BRIEF", "on"), timeout=120),
    P("templates", "Drafts on an old template", ["kit-templatecheck", "scan", "--brief"], WEEK, ("TEMPLATE_CHECK_BRIEF", "on"),
      timeout=("TEMPLATE_CHECK_TIMEOUT", 300), steady=True),
    P("feedback", "The team feedback log", ["kit-feedback", "brief", "{mode}"], needs="feedback/people.json"),
    P("author", "The author's desk", ["kit-author", "brief", "{mode}"], needs="author/books.json"),
    P("timeoff", "Leave and travel coming", ["kit-timeoff", "auto", "--write", "--brief"], AM, ("TIMEOFF_AUTO", "on"), timeout=180),
    P("review-readiness", "Reviews whose document isn't ready", ["kit-meetprep", "--reviews", "--brief"], AM, ("REVIEW_READINESS_BRIEF", "on"), timeout=240),
    P("quorum", "Decision meetings missing a role", ["kit-meetprep", "--quorum", "--brief", "--days", "7"], AM, needs="memory/context/quorum.md", timeout=120),
    P("errands", "Errands needed soon", ["kit-errands", "brief"], AM, needs="errands.json"),
    P("lent", "Things to give back, and yours that are late", ["kit-lent", "brief"], AM, needs="lent.json"),
    P("purchases", "A big purchase whose wait is over", ["kit-cooloff", "buys", "brief"], AM, needs="purchases.json"),
    P("threads", "Requests whose answers conflict", ["kit-threads", "brief"], AM, needs="threads/threads.json"),
    P("later", "Threads you put off that are back", ["kit-triage", "later", "brief"], AM, needs="threads/later.json"),
    P("promises", "Outgoing drafts that promise different things", ["kit-cooloff", "promises", "--brief"], AM, needs="briefs/drafts"),
    P("stand-ins", "Meetings handed to someone who hasn't said yes", ["kit-timeoff", "handed", "--brief"], AM, needs="stand-ins.json"),
    P("said-dates", "Outgoing drafts whose weekday and date disagree", ["kit-cooloff", "dates", "--brief"], AM, needs="briefs/drafts"),
    P("kept-answers", "Kept answers due a look", ["kit-answers", "kept", "--brief"], WEEK, needs="answers.json", steady=True),
    P("assumptions", "Planning assumptions whose evidence is running out", ["kit-revisit", "assumptions", "--brief"], WEEK, steady=True),
    P("retirements", "Services due to be turned off", ["kit-lifecycle", "retire", "--brief"], WEEK, steady=True),
    P("sweep", "Desk records past their keep period", ["kit-retention", "sweep", "--brief"], WEEK, ("DESK_SWEEP_BRIEF", "on"), when="first-week"),
    P("decisions-work", "Work decisions due a look back", ["kit-decision-journal", "due", "--brief", "work"], WEEK, ("DECISION_JOURNAL_BRIEF", "on"),
      "decision-journal/journal.md"),
    P("decisions-personal", "Personal decisions due a look back", ["kit-decision-journal", "due", "--brief", "personal"], WEEK,
      ("DECISION_JOURNAL_BRIEF", "on"), "decision-journal/journal.md"),
    P("reference-facts", "Reference facts expiring", ["kit-facts", "library", "due", "--brief"], WEEK, ("FACTS_LIBRARY_BRIEF", "on")),
    P("loose-ends", "Things you said you'd do", ["kit-commitments", "sweep", "--days", "7", "--write", "--brief"], WEEK, ("LOOSE_ENDS_WEEKLY", "on"), timeout=120),
    P("whatsnew", "What Kit can do now", ["kit-whatsnew", "--month", "last", "--write", "--brief"], WEEK, ("WHATSNEW_MONTHLY", "on"), when="first-week"),
    P("replies-owed", "Replies you owe", ["kit-heatmap", "--write", "--brief"], WEEK, ("REPLIES_OWED_WEEKLY", "on"), timeout=120),
    P("meeting-closure", "Meeting actions, done or open", ["kit-closure", "list", "--write", "--brief"], WEEK, ("MEETING_CLOSURE_WEEKLY", "on"),
      ".install/actions/log.jsonl", timeout=180),
    P("dependency-radar", "Designs on a platform that's ending", ["kit-depradar", "--write", "--brief"], WEEK, ("DEPENDENCY_RADAR_BRIEF", "on"), timeout=300),
    P("peer-lessons", "Lessons other Kits share", ["kit-peer-lessons", "brief"], WEEK, ("PEER_LESSONS_BRIEF", "on"), ".install/cache/team.db"),
    P("health-trend", "Kit's health over the month", ["doctor.py", "--trend", "--brief"], WEEK, ("HEALTH_TREND_WEEKLY", "on")),
    P("toolwatch", "New tools held for your yes", ["kit-toolwatch", "brief", "{mode}"], switch=("TOOLWATCH_SCAN", "weekly")),
    # kit-briefprep's
    P("changes", "What changed since the last brief", ["kit-changes", "check", "--write"], AM, ("CHANGES", "on")),
    P("tuning", "Brief tuning to consider", ["kit-tuning", "brief"], AM),
    P("queue-auto", "To-dos dropped or proposed to drop", ["kit-queue", "auto", "--brief"], AM, ("QUEUE_AUTO", "on")),
    P("upgrades", "A new macOS, Python, or Claude Code, and whether Kit still works on it", ["kit-upgrades", "brief"], switch=("UPGRADE_CHECK", "on"), timeout=260),
    P("outbox", "Finished documents that never reached the library's folder", ["kit-library", "outbox", "--brief"], needs=".install/library/outbox"),
    P("logs", "A log growing fast, or one error over and over", ["kit-logs", "brief"], WEEK, ("LOG_BRIEF", "on")),
    P("packages", "Known security problems in the packages Kit uses", ["kit-upgrades", "packages", "--online", "--brief"], WEEK, ("PACKAGE_CHECK", "on")),
    P("selftest", "Last night's self-test", ["kit-selftest", "brief"], AM, ("SELFTEST", "on")),
    P("cooloff", "Drafts ready to reread", ["kit-cooloff", "brief"], AM, ("COOLOFF", "on")),
    P("travel", "Appointments too far apart", ["kit-meetload", "travel", "brief"], AM, needs="memory/context/places.md", timeout=120),
    P("dayfit", "When today's list doesn't fit", ["kit-meetload", "fit", "brief"], AM, timeout=120),
    P("back", "Back from leave", ["kit-timeoff", "back", "--brief", "--write"], AM, ("TIMEOFF_BACK", "on"), timeout=240),
    P("imposter", "Mail pretending to be you", ["kit-imposter", "brief"], AM, ("IMPOSTER_WATCH", "on"), timeout=300),
    P("memos", "Voice memos waiting for your yes", ["kit-memo", "brief"], AM, timeout=900),
    P("trials", "A settings trial that's over", ["kit-preview", "brief"], AM, needs=".install/state/trials.json", timeout=600),
    P("power", "Jobs waiting for the charger", ["kit-power", "brief"], switch=("POWER_SAVER", "on")),
    P("storage", "Disk space running short", ["kit-storage", "brief"], timeout=120),
    P("unsent", "Texts that didn't go", ["kit-unsent", "brief"]),
    P("approvals", "Decisions waiting for your yes", ["kit-approvals", "brief"]),
    P("handoffs-work", "Work you've handed off", ["kit-handoffs", "brief", "{mode}", "--work"]),
    P("handoffs-church", "Church work you've handed off", ["kit-handoffs", "brief", "{mode}", "--church"]),
    P("handoffs-personal", "Personal things you've handed off", ["kit-handoffs", "brief", "{mode}", "--personal"]),
    P("text-audit", "The sent-text audit", ["kit-textaudit", "brief"], WEEK),
    P("principles", "Principles waived most", ["kit-principles", "brief"], WEEK, steady=True),
    P("revisit", "Decisions to revisit", ["kit-revisit", "brief"], WEEK, steady=True),
    P("homelab", "The home lab", ["kit-homelab", "brief", "weekly"], WEEK),
    P("timemap", "Last week's hours by project", ["kit-meetload", "timemap", "brief", "--auto"], WEEK, ("TIMEMAP_BRIEF", "off"), timeout=300),
    P("archradar", "The architecture radar", ["kit-archradar", "--brief"], WEEK, ("ARCH_RADAR", "on"), timeout=300),
    P("wsjf", "Demands by cost of delay", ["kit-wsjf", "brief"], WEEK, ("WSJF_BRIEF", "on"), steady=True),
    P("vendor-claims", "Vendors' claims to raise", ["kit-vendors", "claims", "brief"], WEEK),
    P("vendor-exits", "Exit plans to review", ["kit-vendors", "exits", "brief"], WEEK),
    P("cmdb", "Documents' counts that drifted", ["kit-cmdb", "brief"], WEEK, timeout=600, steady=True),
    P("lane", "Last month's model lane", ["kit-lane", "brief"], WEEK, ("LANE_BRIEF", "on")),
    P("sync-doctor", "To-do sync failures", ["kit-sync-doctor", "brief"], WEEK),
    P("gone-page", "The page for the day this computer is gone, twice a year", ["kit-backup", "gone", "--brief"], WEEK, when="first-week"),   # 1.10
    P("rehearsal", "The restore rehearsal", ["kit-backup", "rehearse", "--brief"], WEEK, timeout=120),
    P("hook-times", "Slow brief hooks", ["kit-hooks", "brief"], WEEK),
    P("canaries", "Planted orders that got past Kit's label", ["kit-selftest", "canaries", "--brief"], WEEK, ("CANARIES", "on"), timeout=180),
    P("privacy", "Places Kit keeps things that need a look", ["kit-privacy", "brief"], WEEK, ("PRIVACY_BRIEF", "on"), steady=True),
    P("retire", "Commands and hooks nobody uses", ["kit-commands", "retire", "--brief"], WEEK, ("RETIRE_BRIEF", "on"), when="first-week", timeout=120),
    P("model-changes", "A model Kit uses that got a new version", ["kit-evals", "changed", "brief"], WEEK, ("MODEL_CHANGE_BRIEF", "on")),
    P("fitness", "Fitness functions due", ["kit-fitness", "brief"], WEEK, steady=True),
]
BY_NAME = {p.name: p for p in PRODUCERS}
# The ones the runner starts right after your hooks (kit-briefprep sections; run.sh and run.ps1 each had their own copy of
# these until 1.9.0). The rest are kit-briefprep before's.
FIRST = [p.name for p in PRODUCERS[:next(i for i, p in enumerate(PRODUCERS) if p.name == "changes")]]
OFF = ("off", "no", "0", "false", "never")


def reader(kit, over=None):
    """VALUE(key, default) for a Kit's config, with OVER's values on top."""
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    conf, over = kit_runconfig.values(kit), over or {}

    def value(key, default=""):
        if key in over:
            return over[key] or default
        return conf.get(key, "") or default
    return value


def is_on(p, value):
    return p.switch is None or value(*p.switch).strip().lower() not in OFF


def due(p, mode, day, value, kit):
    if mode not in p.modes or not is_on(p, value):
        return False
    if p.when == "first-week":
        every = p.name == "arch-digest" and value("ARCH_DIGEST_WHEN", "first-week") == "every-run"
        if day.day > 7 and not every:
            return False
    elif p.when:
        key, _, default = p.when.partition(":")
        if str(day.isoweekday()) != value(key, default):
            return False
    if p.name == "author":
        return any((pathlib.Path(kit) / f).exists() for f in ("author/books.json", "author/royalties/ledger.json"))
    if p.name == "meeting-closure":
        f = pathlib.Path(kit) / p.needs
        return f.is_file() and f.stat().st_size > 0
    return not p.needs or (pathlib.Path(kit) / p.needs).exists()


def command(p, mode, test, value):
    run = [a.replace("{mode}", mode) for a in p.run]
    if p.name == "upkeep" and not test:
        run.append("--todos")
    if p.name == "review-readiness":
        run += ["--days", value("REVIEW_READINESS_DAYS", "14")]
    if p.name in ("replies-owed", "meeting-closure"):
        got = {k: os.path.expanduser(value(k)) for k in ("MAIL_INBOX_FILE", "MAIL_SENT_FILE") if value(k)}
        if p.name == "meeting-closure" or len(got) == 2:
            for k, flag in (("MAIL_SENT_FILE", "--sent"), ("MAIL_INBOX_FILE", "--inbox")):
                if k in got:
                    run += [flag, got[k]]
    return run


def seconds(p, value):
    if isinstance(p.timeout, int):
        return p.timeout
    said = value(p.timeout[0], str(p.timeout[1]))
    return int(said) if said.isdigit() and int(said) else p.timeout[1]


def hooks(kit):
    d = pathlib.Path(kit) / ".install" / "brief.d"
    out = []
    for h in sorted(d.iterdir()) if d.is_dir() else []:
        if h.is_file() and not h.name.startswith("."):
            out.append({"name": h.name, "on": os.access(str(h), os.X_OK), "audience": ka.hook_audience(h) or "private",
                        "path": h})
    return out


def _said(kit, name):
    """(lines, when) of the section it last wrote: a count and a date, never the words."""
    p = pathlib.Path(kit) / "briefs" / f"extra-{name}.txt"
    try:
        n = sum(1 for x in p.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()) - 1
        return max(n, 0), dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="minutes")
    except OSError:
        return 0, ""


def _history(kit):
    """{section: the last day it was in a run}, from the runs' own notes (briefs/sections-*.tsv only names them)."""
    out = {}
    for f in (pathlib.Path(kit) / "briefs").glob("sections-*.tsv"):
        try:
            day = dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="minutes")
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                name, _, rest = line.partition("\t")
                if name:
                    out[name] = (rest.split("\t")[0], day)
        except OSError:
            continue
    return out


def _used(kit, files):
    """The last day anything the command keeps for itself changed, or ""."""
    last = 0.0
    for rel in files:
        if "..." in rel or rel.split("/")[0] in ("briefs", "QUEUE.md", "memory", ".install"):
            continue
        p = pathlib.Path(kit) / rel
        try:
            last = max(last, p.stat().st_mtime)
        except OSError:
            continue
    return dt.datetime.fromtimestamp(last).date().isoformat() if last else ""


def table(kit, value=None, shared=None, look=True):
    import kit_needs
    with kit_needs.still():                  # every section's command in one go: a file many of them load is asked about once (1.10.1)
        return _table(kit, value, shared, look)


def _table(kit, value, shared, look):
    value = value or reader(kit)
    shared = pathlib.Path(shared or pathlib.Path(__file__).resolve().parent)
    import kit_needs
    seen, rows = {}, []

    def used(cmd, folder):
        if not look:                 # reading what every command keeps takes a few seconds; the home page skips it
            return ""
        if cmd not in seen:
            try:
                need = kit_needs.needs(cmd, folder)
            except (OSError, ValueError, RecursionError):
                need = None
            seen[cmd] = _used(kit, (need["reads"] + need["writes"]) if need else [])
        return seen[cmd]
    for p in PRODUCERS:
        n, when = _said(kit, p.name)
        on = is_on(p, value)
        why = "" if on else f"{p.switch[0]} is {value(*p.switch)}"
        if on and p.needs and not (pathlib.Path(kit) / p.needs).exists():
            why = "nothing to say until it has something in it"
        rows.append({"name": p.name, "about": p.about, "command": p.run[0], "on": on, "why": why, "switch": p.switch[0] if p.switch else "",
                     "audience": ka.BUILTIN_EXTRAS.get(p.name, "private"), "yours": False, "lines": n, "said": when,
                     "used": used(p.run[0], shared), "runs": list(p.modes)})
    past = _history(kit)
    for h in hooks(kit):
        n, when = _said(kit, h["name"])
        try:
            text = h["path"].read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        cmd = next(iter(re.findall(r"\bkit-[a-z0-9]+(?:-[a-z0-9]+)*\b", re.sub(r"(?m)^\s*#(?!!).*$", "", text))), "")
        state = past.get(h["name"], ("", ""))[0]
        about = re.sub(r"^\d+-", "", h["name"]).replace("-", " ").capitalize()
        rows.append({"name": h["name"], "about": about, "command": cmd, "on": h["on"],
                     "why": "" if h["on"] else "turned off", "switch": "", "audience": h["audience"], "yours": True, "lines": n, "said": when,
                     "used": used(cmd, pathlib.Path(kit) / ".install") if cmd else "", "runs": ["morning", "weekly"],
                     "trouble": state if state in ("failed", "timeout") else ""})
    return rows
