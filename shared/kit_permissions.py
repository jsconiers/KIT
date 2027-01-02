"""kit_permissions: what Kit's unattended runs may do, and what they never may. One list for both runners (run.sh and
run.ps1), for the small jobs kit_claude starts, for the chat jobs kit-chat starts (closed runs with their own list:
chat_lists, below), and for kit-permissions, which explains it.

Why a deny list. A run nobody watches can't answer a question, so it uses only what an allow rule covers. But the
run's own list (--allowedTools) adds to the owner's rules in ~/.claude/settings.json; it doesn't replace them, and
those rules were written for sessions the owner watches (Kit's installer allows edits to memory/, QUEUE.md, and
STATUS.md, so Kit can keep its notes as it works). A deny rule from any source beats an allow rule from any other,
so every unattended run gets a deny list that takes back what its job doesn't need:

  never      Kit's instructions and memory, which later sessions read as guidance (KIT.md, memory/, lessons/,
             preferences/, agents/, skills/, templates/, models.json, models/), its code and history (.install/,
             .git/), the saved signature (letters/signature/), and what runs code later: Claude Code's settings
             and MCP configuration (~/.claude/, ~/.claude.json, Claude Desktop's folder), the commands on the PATH
             (~/.local/bin/), and the job schedules (~/Library/LaunchAgents/). No run can be given these: a run
             that reads mail, the web, or a document must never be able to write what later runs take as
             instructions.
  protected  everything else in Kit's folder (the queue, STATUS.md, letters/, the owner's records and lists)
             except briefs/ and journal/, where every run writes; the paths and rules in UNATTENDED_PROTECT; and
             Kit's commands that change its records or settings, in the spelling the owner's allow rules use
             (RECORD_COMMANDS). A run keeps one of these when its own list declares a rule that overlaps it: the
             morning brief declares STATUS.md, which it refreshes; no run declares QUEUE.md, because the runs
             propose queue changes in what they write and Kit makes them in a session with the owner.
  blocked    BLOCK_TOOLS from the config, always.
  held       the connector tools the new-tool alarm holds (kit-toolwatch: a tool a server didn't offer before that
             writes, sends, trades, or can't be told apart), always, until the owner approves each in a session. The
             list is .install/state/toolwatch.json's "held"; only names of the form mcp__SERVER__TOOL count. When
             that record is there but can't be read, the list comes from the copy of it kit-toolwatch keeps
             (toolwatch-held.json); when that can't be read either, the run doesn't start (1.8.25).

Edit rules cover every tool that edits a file, and Bash's file commands and redirections as well; they don't cover a
program that opens files itself, which is why Kit's own commands are listed too. Reading is never limited here.

  python3 kit_permissions.py runner --mode MODE [--platform mac|windows] [--allow-tools S] [--mode-tools S]
                                    [--block-tools S] [--protect S] [--extra RULE]... [--home DIR] [--kit DIR]
                                    [--out FILE]
      What a scheduled run passes to claude: "allow<TAB>rule" lines (the run's own list, each ~/ Bash rule with its
      full-path twin) and then "deny<TAB>rule" lines, on standard output or, with --out, in FILE (UTF-8). The
      runner passes the config values it read (S: rules separated by semicolons, BLOCK_TOOLS by spaces), and
      --extra the rules a run adds when one of its options is on (the demand refresh, the ticket watcher, the
      regulatory watch). --home and --kit name the home and Kit folders (run.ps1 passes its own). Warnings go to
      standard error.

Standard library only. kit-permissions explain JOB shows the result for one job, next to the owner's own rules.
"""
import json
import os
import pathlib
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # run by its path, isolated too
import kit_logs  # noqa: E402
import kit_closed  # noqa: E402

HOME = pathlib.Path.home()
KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR") or str(HOME / "Claude" / "Agents" / "kit")))
CONFIG_REL = ".install/shared/morning/config"

# Paths ending in / are folders. Kit-relative unless they start with ~/.
NEVER_IN_KIT = ["KIT.md", "desks/", "memory/", "lessons/", "preferences/", "agents/", "skills/", "templates/", "models.json",
                "models/", ".install/", ".git/", "letters/signature/"]
NEVER_OUTSIDE = ["~/.claude/", "~/.claude.json", "~/.local/bin/", "~/Library/LaunchAgents/",
                 "~/Library/Application Support/Claude/", "~/AppData/Roaming/Claude/"]
RUN_WRITABLE = ["briefs", "journal"]
# Protected even before they exist, so that a run can't start one either.
PROTECTED_IN_KIT = ["QUEUE.md", "STATUS.md", "dates.json", "expiry.json", "touch.json", "errands.json", "times.json",
                    "lent.json", "meals.json", "purchases.json", "meeting-worth.json", "oncall.json", "household/",
                    "quarter/", "career/", "threads/", "papers/", "answers.json", "answers-asked.json",
                    "letters/", "feedback/",
                    "author/", "library/", "audit/", "outbox/"]
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
# Kit's commands that change its records or settings. The owner's allow rules name them this way (Kit's installer
# allows "kit-dates *", "kit-feedback *", and the like, for sessions), and no unattended run uses them by that name.
# Each is denied as "Bash(<command> *)", which also matches the command with nothing after it.
# >>> kit-commands: written by kit-commands sync from shared/commands.json; edit the registry, not these lines
RECORD_COMMANDS = [
    ("todo", "the queue"), ("kit-queue", "the queue"),
    ("kit-triage read", "what's waiting to be read, and with act, your to-dos"),
    ("kit-triage zero", "the inbox count (.install/state)"), ("kit-triage later", "the threads you've put off"),
    ("kit-awaiting choices", "the choices you've asked people to make, and their replies"),
    ("kit-threads", "the list of linked requests"), ("kit-handoffs", "your handoffs and their check-in drafts"),
    ("kit-commitments mark", "your verdicts on proposed commitments"),
    ("kit-commitments due", "the day a proposed commitment is owed"),
    ("kit-actions approve", "the queue, from meeting actions"), ("kit-actions drop", "the meeting action proposals"),
    ("kit-closure close", "QUEUE.md, from meeting actions"), ("kit-wins reuse", "the reuse log (memory/reuse.json)"),
    ("kit-wins goal", "your target roles (career/)"), ("kit-feedback", "the private team feedback log"),
    ("kit-decision-journal", "the private decision journal"), ("kit-edits", "your mail style (memory/mail-style.md)"),
    ("kit-cooloff release", "your mail app (it opens a held draft)"), ("kit-cooloff drop", "the cool-off queue"),
    ("kit-cooloff buy", "the list of purchases waiting"),
    ("kit-tradeinsights tag", "the setup ledger (journal/setups.json)"),
    ("kit-tradeinsights conditions", "the setup ledger (journal/setups.json)"),
    ("kit-tradeinsights satout", "your reviews (journal/reviews.json)"),
    ("kit-tradeinsights exits", "your reviews (journal/reviews.json)"),
    ("kit-tradeinsights opens", "when each trade opened, kept beside the journals (journal/opens.json)"),
    ("kit-tradeinsights steps", "the orders that didn't fill, kept beside the journals (journal/orders.json)"),
    ("kit-author", "the author's records"), ("kit-dates", "the important dates list"),
    ("kit-touch", "the keep-in-touch list"),
    ("kit-memo yes", "your to-do list, call sheet, and notes, from voice memos"),
    ("kit-memo no", "which memo proposals were set aside"), ("kit-errands", "the errand list"),
    ("kit-offline", "the day folders in offline/"), ("kit-quarter", "the quarter's goals and hours"),
    ("kit-lent", "the list of things lent and borrowed"), ("kit-meals", "the meal plan"),
    ("kit-household", "the household's records"), ("kit-library deliver", "the library's output folder"),
    ("kit-library index", "the library's catalog"), ("kit-library flush", "the library's catalog"),
    ("kit-library everywhere", "nothing, but it reads across every open desk, so only a session of yours may (1.10)"),
    ("kit-letter", "letters and the saved signature"), ("kit-settings", "Kit's settings"),
    ("kit-config", "Kit's settings"), ("kit-answers apply", "the question trackers"),
    ("kit-answers keep", "the answers you've kept"), ("kit-answers kept", "the answers you've kept"),
    ("kit-answers match", "how often each is asked"), ("kit-bundle", "shared documents"),
    ("kit-fitness add", "the register (fitness/register.json)"), ("kit-fitness measure", "the register"),
    ("kit-fitness set", "the register"), ("kit-fitness retire", "the register"),
    ("kit-fitness restore", "the register"), ("kit-inplace", "shared documents"),
    ("kit-derive build", "the copies' files"), ("kit-derive push", "shared documents"),
    ("kit-comments", "a new copy of a document (never the original), and the project's comment list"),
    ("kit-glossary", "the project's glossary and measures, and a new copy of a document (never the original)"),
    ("kit-upkeep", "the home upkeep list"), ("kit-facts mine", "Kit's notes about you"),
    ("kit-selfeval", "review drafts from Kit's notes"), ("kit-360", "review drafts from the feedback log"),
    ("kit-patterns", "the library's pattern cards"),
    ("kit-principles tag", "the principles ledger in the decisions folder"),
    ("kit-revisit add", "the revisit ledger in the decisions folder"), ("kit-revisit drop", "the revisit ledger"),
    ("kit-revisit seen", "the revisit ledger"), ("kit-revisit measure", "the revisit ledger"),
    ("kit-revisit ack", "the revisit ledger"), ("kit-revisit dissent", "the revisit ledger"),
    ("kit-revisit assumptions", "the assumption register"), ("kit-revisit wait", "the revisit ledger"),
    ("kit-cmdb cite", "the project's cited CMDB counts"), ("kit-cmdb uncite", "the project's cited CMDB counts"),
    ("kit-cmdb snapshot", "the library's CMDB snapshots"), ("kit-cmdb domains", "the domain register"),
    ("kit-wsjf waiting", "the list of decisions waiting"), ("kit-oncall", "the list of services and their support"),
    ("kit-golive", "the go-live lists, runbooks, clocks, and windows"),
    ("kit-incidents", "the incidents and their lessons"), ("kit-interface", "the list of an interface's consumers"),
    ("kit-lifecycle standards", "the standards kept"), ("kit-lifecycle retire", "the retirement list"),
    ("kit-lifecycle overlap", "the retirement list"), ("kit-roadmap estimates", "the estimates kept"),
    ("kit-techdebt interest", "the debt's running costs"), ("kit-project pack", "a zip in the library's archive"),
    ("kit-teammap duties", "the duty list"), ("kit-teammap skills", "the skills matrix (feedback/)"),
    ("kit-peer-lessons accept", "your lessons"), ("kit-peer-lessons decline", "your decisions on peer lessons"),
    ("kit-models", "Kit's model choices"), ("kit-homelab add", "the lab list"), ("kit-homelab set", "the lab list"),
    ("kit-homelab remove", "the lab list"), ("kit-homelab models", "the lab list"),
    ("kit-homelab serve", "the lab list"), ("kit-homelab unserve", "the lab list"),
    ("kit-homelab check", "the lab list's last check"), ("kit-homelab drivers", "the newest known drivers"),
    ("kit-homelab kit-model", "models.json (a provider's address)"), ("kit-homelab speed", "the lab list"),
    ("kit-homelab night", "the night's queue; with run, what its jobs make (the library's catalog, transcripts in homelab/night/)"),
    ("kit-lane run", "a model call outside Claude (your own hardware or your organization's gateway)"),
    ("kit-lane transcribe", "a model call outside Claude (your own hardware or your organization's gateway)"),
    ("kit-lane jobs", "with move or back, which model a job runs on (.install/state/lane-jobs.json)"),
    ("kit-chat", "Kit's spend (a paid run of one of its agents)"),
    ("kit-reportcard mark", "your verdicts on agents' drafts"), ("kit-pause", "Kit's schedule"),
    ("kit-permissions prune", "Claude Code's allow rules"), ("kit-permissions reading", "Claude Code's allow rules"),
    ("kit-selftest run", "the self-test results"), ("kit-restday release", "texts held for the end of the rest day"),
    ("kit-unsent resend", "a text to you"), ("kit-unsent confirm", "the record of a kept text's delivery"),
    ("kit-power resume", "the jobs that waited for power"), ("kit-storage leftovers", "half-made files, on your yes"),
    ("kit-sandbox new", "a sandbox folder beside Kit's"), ("kit-sandbox remove", "the sandbox folder"),
    ("kit-sync-doctor scrub", "the sync's logs (sync.log, sync.err), with the copies before kept"),
    ("kit-sync-doctor loops", "which items the to-do sync leaves alone"),
    ("kit-hooks isolate", "which hooks run on their own (.install/state/hooks.json)"),
    ("kit-hooks restore", "the same"),
    ("kit-hooks run", "the brief's hook sections, the hooks' run log and last good results"),
    ("kit-logs trim", "compresses a log past the limit and starts it again"),
    ("kit-upgrades check", "when it last looked (.install/state)"),
    ("kit-upgrades python", "which Python the scheduled runs use"),
    ("kit-quietday check", "Kit's briefs (quiet-day.json and .txt) and its own state, with --write"),
    ("kit-changes check", "the brief's changes block and its candidate state, with --write"),
    ("kit-changes promote", "the state the next brief's changes are measured from"),
    ("kit-sections append", "a brief's \"Not in this brief\" block"),
    ("kit-sections keep", "the sections the next brief compares with"),
    ("kit-tuning yes", "the brief's standing instructions (briefs/brief-tuning.txt)"),
    ("kit-tuning drop", "the brief's standing instructions (briefs/brief-tuning.txt)"),
    ("kit-tuning record", "the brief tuning tally"), ("kit-retention sweep", "finished records in Kit's desks"),
    ("kit-replay", "the day's brief, the run's step record, and a failed delivery (it reruns the run's steps or resends)"),
    ("kit-undo forget", "the copies kept for undoing"), ("kit-home pin", "your pinned actions"),
    ("kit-home unpin", "your pinned actions"), ("kit-preview week", "which settings are on trial"),
    ("kit-preview version", "which version is on trial"), ("kit-preview stop", "which settings are on trial"),
    ("kit-privacy declare", "who a folder is for"), ("kit-expiry", "the renewals list"),
    ("kit-toolwatch scan", "the tool watch's record and the tools it holds"),
    ("kit-toolwatch approve", "the tools the tool watch holds"),
    ("kit-toolwatch hold", "the tools the tool watch holds"),
    ("kit-formats up", "with --yes, the records whose shape is old"),
    ("kit-formats down", "with --yes, the records a newer step changed"),
    ("kit-commands retire", "a name on your PATH, and the list of names switched off"),
    ("kit-commands desk", "a new desk's files"),
    ("kit-commands reviews", "your counts of what each code review got right"),
    ("kit-commands handbook", "KIT.md and its desks' pages"),
    ("kit-briefprep", "the brief's extra sections, Kit's brief state, and (with QUEUE_AUTO on) settled queue items")
]
# <<< kit-commands
TIERS = {"never": "never, in any unattended run", "protected": "protected unless the run declares it",
         "blocked": "BLOCK_TOOLS", "held": "held by the new-tool alarm until you approve them (kit-toolwatch)"}
TOOLWATCH_REL = ".install/state/toolwatch.json"
TOOLWATCH_HELD_REL = ".install/state/toolwatch-held.json"   # kit-toolwatch's copy of the held list alone (1.8.25)
HELD_RULE = re.compile(r"^(mcp__[A-Za-z0-9_-]+__[A-Za-z0-9_-]+|Skill\([A-Za-z0-9_.:@-]+\))$")   # a tool, or a skill (1.9.0)
CONFIG_LINE = re.compile(r'^\s*([A-Z_][A-Z0-9_]*)=(.*?)\s*$')
GLOB = re.compile(r"[*?\[]")


# ---- rules and paths ---------------------------------------------------------------------------------------------
def _drive_posix(s):
    """C:/x -> /c/x (how Claude Code writes a Windows path when it matches rules)."""
    return "/" + s[0].lower() + s[2:] if re.match(r"^[A-Za-z]:/", s) else s


def rule_path(p):
    """A permission-rule path for P: ~/... under the home folder, else //absolute (POSIX form on Windows)."""
    p = pathlib.Path(os.path.expanduser(str(p)))
    try:
        rel = p.relative_to(HOME).as_posix()
        return "~" if rel == "." else "~/" + rel
    except ValueError:
        return "/" + _drive_posix(p.as_posix())


def edit_rule(path, is_dir):
    return f"Edit({path}/**)" if is_dir else f"Edit({path})"


def split_rule(rule):
    """("Edit", "~/x/**") for "Edit(~/x/**)"; ("Agent", None) for a bare tool name."""
    rule = rule.strip()
    m = re.match(r"^([A-Za-z_*][\w*-]*)\((.*)\)$", rule, re.S)
    return (m.group(1), m.group(2)) if m else (rule, None)


# Claude Code checks every file write against Edit rules, so a job that names Write or NotebookEdit means Edit.
EDIT_ALIASES = {"Write": "Edit", "MultiEdit": "Edit", "NotebookEdit": "Edit"}


def _tool(rule):
    t, s = split_rule(rule)
    return EDIT_ALIASES.get(t, t), s


def _abs(spec):
    """Where a path pattern starts, as a POSIX absolute path: the part before any wildcard. ~/ is the home folder,
    // the filesystem root; a relative pattern is under Kit's folder (where a run starts)."""
    s = spec.replace("\\", "/")
    home = _drive_posix(HOME.as_posix())
    if s == "~" or s.startswith("~/"):
        base = home + s[1:]
    elif s.startswith("//"):
        base = s[1:]
    elif re.match(r"^[A-Za-z]:/", s):
        base = _drive_posix(s)
    elif s.startswith("/"):
        base = s                   # a settings-relative /path: near enough for telling whether two rules meet
    else:
        base = _drive_posix(KIT.as_posix()) + "/" + (s[2:] if s.startswith("./") else s)
    parts = []
    for seg in base.split("/"):
        if GLOB.search(seg):
            break
        parts.append(seg)
    return "/".join(parts).rstrip("/") or "/"


def _inside(a, b):
    """A is B, or inside it."""
    return a == b or b == "/" or a.startswith(b.rstrip("/") + "/")


def _command(spec):
    """(literal prefix, open-ended) for a Bash rule's pattern: "kit-x *" and "kit-x:*" are ("kit-x", True)."""
    s = spec.strip()
    for tail in (":*", " *"):
        if s.endswith(tail):
            return s[:-len(tail)].rstrip(), True
    if "*" in s:
        return s.split("*", 1)[0].rstrip(), True
    return s, False


def _word_prefix(text, prefix):
    return prefix == "" or text == prefix or text.startswith(prefix + " ")


def _mcp(name):
    """(server, tool or None) for an MCP tool name or server rule."""
    n = name[5:]
    if n.endswith("__*"):
        return n[:-3], None
    if "__" in n:
        s, t = n.split("__", 1)
        return s, (None if t == "*" else t)
    return n, None


def overlaps(a, b):
    """True when one call could match both rules (as far as their literal parts tell)."""
    ta, sa = _tool(a)
    tb, sb = _tool(b)
    if ta == "*" or tb == "*":
        return True
    if ta.startswith("mcp__") and tb.startswith("mcp__"):
        (va, xa), (vb, xb) = _mcp(ta), _mcp(tb)
        if "*" in va or "*" in vb:
            return True
        return va == vb and (xa is None or xb is None or xa == xb)
    if ta != tb:
        return False
    if sa is None or sb is None:
        return True                     # a bare tool name covers every call of that tool
    if ta in ("Edit", "Read"):
        pa, pb = _abs(sa), _abs(sb)
        return _inside(pa, pb) or _inside(pb, pa)
    if ta == "Bash":
        (ca, oa), (cb, ob) = _command(sa), _command(sb)
        if oa and ob:
            return _word_prefix(ca, cb) or _word_prefix(cb, ca)
        if oa:
            return _word_prefix(cb, ca)
        if ob:
            return _word_prefix(ca, cb)
        return ca == cb
    return sa == sb


def covers(a, b):
    """True when rule A matches every call rule B matches (as far as their literal parts tell)."""
    ta, sa = _tool(a)
    tb, sb = _tool(b)
    if ta == "*":
        return True
    if ta.startswith("mcp__") and tb.startswith("mcp__"):
        (va, xa), (vb, xb) = _mcp(ta), _mcp(tb)
        return va == vb and (xa is None or xa == xb)
    if ta != tb:
        return False
    if sa is None:
        return True
    if sb is None:
        return False
    if ta in ("Edit", "Read"):
        return _inside(_abs(sb), _abs(sa)) and (bool(GLOB.search(sa)) or _abs(sa) == _abs(sb))
    if ta == "Bash":
        (ca, oa), (cb, ob) = _command(sa), _command(sb)
        return _word_prefix(cb, ca) if oa else (not ob and ca == cb)
    return sa == sb


def split_list(text, sep=";"):
    """Rules from a config value: semicolon-separated (sep=None: whitespace-separated), without duplicates."""
    out = []
    for r in ((text or "").split(sep) if sep else (text or "").split()):
        r = r.strip()
        if r and r not in out:
            out.append(r)
    return out


# ---- the config ----------------------------------------------------------------------------------------------------
def read_config(kit=None):
    """KEY -> value from the run config, by Kit's one reader, as both runners read it (no shell expansion)."""
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return dict(kit_runconfig.read((kit or KIT) / CONFIG_REL))


def mode_tools_key(mode):
    return "ALLOW_TOOLS_WEEKLY" if mode == "weekly" else "ALLOW_TOOLS_" + mode.upper().replace("-", "_")


# ---- a run's own list ----------------------------------------------------------------------------------------------
def base_rules(mode, platform="mac"):
    """[(rule, why)]: what every scheduled run gets from its runner, plus STATUS.md for the morning brief."""
    k = rule_path(KIT)
    rules = [("Bash(date:*)", "the runner: the date"),
             (f"Edit({k}/briefs/**)", "the runner: every run writes its brief and texts here"),
             (f"Edit({k}/journal/**)", "the runner: the trade journal")]
    if platform == "windows":
        fwd = KIT.as_posix()
        qt = f"{fwd}/.install/shared/bin/kit-queue"
        rules += [(f"Bash(python {qt} hygiene:*)", "the runner: the queue hygiene report (it only reads the queue)"),
                  (f"Bash(py -3 {qt} hygiene:*)", "the runner: the queue hygiene report (it only reads the queue)"),
                  ("PowerShell(Get-Date:*)", "the runner: the date"),
                  # As run.ps1 spelled them before 1.8.4; kept so nothing that worked stops working.
                  (f"Edit({fwd}/briefs/**)", "the runner: briefs/, as earlier versions spelled it"),
                  (f"Edit({fwd}/journal/**)", "the runner: journal/, as earlier versions spelled it")]
    else:
        rules += [(f"Bash(python3 {k}/.install/shared/bin/kit-queue hygiene:*)",
                   "the runner: the queue hygiene report (it only reads the queue)")]
    if mode == "morning":
        rules.append((f"Edit({k}/STATUS.md)", "the runner: the morning brief refreshes STATUS.md"))
    return rules


def home_twin(rule, platform="mac"):
    """A ~/ Bash rule doesn't match a command spelled with the full home path, so each gets a twin."""
    if not rule.startswith("Bash(") or "~/" not in rule:
        return None
    return rule.replace("~/", str(HOME).replace("\\", "/").rstrip("/") + "/")


def declared(mode, platform="mac", allow_tools="", mode_tools="", extras=()):
    """[(rule, source)]: a run's own list, in the order the runner passes it, without duplicates."""
    out, seen = [], set()

    def add(rule, src):
        if rule and rule not in seen:
            seen.add(rule)
            out.append((rule, src))
    for r, why in base_rules(mode, platform):
        add(r, why)
    for r in split_list(allow_tools):
        add(r, "ALLOW_TOOLS")
    for r in split_list(mode_tools):
        add(r, mode_tools_key(mode))
    for r in extras:
        add((r or "").strip(), "an option that's on for this run")
    for r, _src in list(out):
        add(home_twin(r, platform), "the full-path twin of " + r)
    return out


# ---- the deny list -------------------------------------------------------------------------------------------------
def _is_dir(p, written):
    if p.is_dir():
        return True
    if p.exists():
        return False
    return written.endswith("/") or (p.suffix == "" and not p.name.startswith(".")) or p.name in (".install", ".git")


class HoldsUnreadable(Exception):
    """kit-toolwatch's record is there but can't be read, and neither can its copy of the held list (1.8.25)."""


def _held_list(path):
    """The held list in one tool-watch record; None when the file isn't there; a string saying why it can't be read."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as e:
        return f"can't be read ({e.strerror or type(e).__name__})"
    try:
        d = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "isn't valid JSON"
    if not isinstance(d, dict):
        return "isn't a tool-watch record"
    if "held" not in d:          # every save writes it (1.8.40: a record without one read as nothing held)
        return "has no held list"
    held = d["held"]
    if not isinstance(held, list):
        return "has a held list that isn't a list"
    return [r for r in held if isinstance(r, str) and HELD_RULE.match(r)]


def held_tools(kit=None):
    """The connector tools kit-toolwatch holds: [mcp__SERVER__TOOL], from its record (nothing when there's none).

    A record that's there but can't be read no longer counts as none (1.8.25): the list comes from the copy of the
    held list kit-toolwatch writes at each save (toolwatch-held.json), and doctor.py names the problem. When that
    copy is missing or can't be read too, HoldsUnreadable: the run doesn't start, since it never runs without its
    holds. (The record's copy before, toolwatch.json.prev, can be a save behind, so it isn't used for holds.)"""
    kit = pathlib.Path(kit or KIT)
    path = kit / TOOLWATCH_REL
    got = _held_list(path)
    if isinstance(got, list):
        return got
    copy = _held_list(kit / TOOLWATCH_HELD_REL)
    if got is None:   # no record yet (or taken away): nothing held, unless the copy of the holds says otherwise
        if isinstance(copy, str):                     # the copy is there and says nothing that can be read (1.10.2)
            raise HoldsUnreadable(f"{TOOLWATCH_REL} isn't there, and its copy of the held list {copy}; put back the record, or its .prev copy, "
                                  "and run kit-toolwatch scan")
        return copy or []
    try:   # for doctor.py's health lines (never the file's contents)
        import kit_ledger
        kit_ledger.note(path, got, "kit-toolwatch", kit=kit)
    except Exception:  # noqa: BLE001  (the note is a convenience; the holds below are what matter)
        kit_logs.note()
        pass
    if isinstance(copy, list):
        print(f"kit_permissions: {TOOLWATCH_REL} {got}; holding what its copy of the held list holds "
              f"({TOOLWATCH_HELD_REL}) until it's fixed", file=sys.stderr)
        return copy
    raise HoldsUnreadable(f"{TOOLWATCH_REL} {got}, and its copy of the held list " +
                          ("isn't there" if copy is None else copy) + "; fix the record, or put back its .prev copy "
                          "and run kit-toolwatch scan")


def protections(kit=None, protect="", block_tools=""):
    """[(rule, tier, why)] before a run's own list is taken into account."""
    kit = pathlib.Path(kit or KIT)
    out, seen = [], set()

    def add(rule, tier, why):
        if rule not in seen:
            seen.add(rule)
            out.append((rule, tier, why))
    for rel in NEVER_IN_KIT:
        p = kit / rel.rstrip("/")
        add(edit_rule(rule_path(p), _is_dir(p, rel)), "never", "Kit's instructions, memory, code, or signature")
    for raw in NEVER_OUTSIDE:
        p = pathlib.Path(os.path.expanduser(raw.rstrip("/")))
        add(edit_rule(raw.rstrip("/"), _is_dir(p, raw)), "never",
            "settings, commands, or schedules that run something later")
    never_top = {r.rstrip("/") for r in NEVER_IN_KIT if "/" not in r.rstrip("/")}
    names = {}
    try:
        for e in kit.iterdir():
            names[e.name] = (e, e.name)
    except OSError:
        pass
    for rel in PROTECTED_IN_KIT:
        names.setdefault(rel.rstrip("/"), (kit / rel.rstrip("/"), rel))
    for name in sorted(names, key=str.lower):
        if name in SKIP_NAMES or name in RUN_WRITABLE or name in never_top or any(ord(c) < 32 for c in name):
            continue                 # (a name with a line break in it can't be written as a rule; nothing makes one)
        p, written = names[name]
        add(edit_rule(rule_path(p), _is_dir(p, written)), "protected", "the owner's records in Kit's folder")
    for item in split_list(protect):
        if "(" in item:
            add(item, "protected", "UNATTENDED_PROTECT in the config")
            continue
        raw = item.replace("\\", "/")
        if raw.startswith("~") or raw.startswith("/") or re.match(r"^[A-Za-z]:/", raw):
            p = pathlib.Path(os.path.expanduser(raw.rstrip("/")))
        else:
            p = kit / raw.rstrip("/")
        add(edit_rule(rule_path(p), _is_dir(p, raw)), "protected", "UNATTENDED_PROTECT in the config")
    for cmd, what in RECORD_COMMANDS:
        add(f"Bash({cmd} *)", "protected", f"a Kit command that changes {what}")
    for r in split_list(block_tools, sep=None):
        add(r, "blocked", "BLOCK_TOOLS in the config")
    for r in held_tools(kit):
        add(r, "held", "a new connector tool or skill, held until you approve it (kit-toolwatch approve)")
    return out


def decide(allowed, kit=None, protect="", block_tools=""):
    """(deny rules, report) for a run whose own list is ALLOWED.

    The report has one entry per protection: rule, tier, why, status ("denied", or "kept by the run" for a protected
    rule the run's own list overlaps), and declared_by (those rules of its own). A never rule stays denied even when
    the run declares it ("overridden": its declaration doesn't count)."""
    allowed = [a for a in allowed if a]
    deny, report = [], []
    for rule, tier, why in protections(kit, protect, block_tools):
        hits = [a for a in allowed if overlaps(a, rule)]
        entry = {"rule": rule, "tier": tier, "why": why, "declared_by": hits, "status": "denied"}
        if tier == "protected" and hits:
            entry["status"] = "kept by the run"
        else:
            if hits and tier == "never":
                entry["overridden"] = True
            deny.append(rule)
        report.append(entry)
    return deny, report


def overridden(report):
    return [e for e in report if e.get("overridden")]


def unattended_deny(allowed, deny=(), kit=None, cfg=None):
    """The rules kit_claude adds to a small job's deny list. A job that already denies every edit (a bare "Edit"
    rule) or every command (a bare "Bash") needs no Edit or Bash rule from here."""
    cfg = read_config(kit) if cfg is None else cfg
    rules, _ = decide(list(allowed), kit, cfg.get("UNATTENDED_PROTECT", ""), cfg.get("BLOCK_TOOLS", ""))
    have = set(deny)
    return [r for r in rules if r not in have and split_rule(r)[0] not in have]


# ---- a chat job (kit-chat, 1.8.37) -----------------------------------------------------------------------------------
# One of Kit's agents doing some work for a chat in the Claude app that's linked to this computer. The chat runs in the
# cloud and can't start Kit's agents; through the Claude desktop app it can run kit-chat, which does the work here.
# Nobody can answer a question during it, so it's an unattended run, and a closed one, like a texted question: Claude
# Code runs it with --setting-sources project,local, so the owner's settings in ~/.claude/ (allow rules, hooks, agents)
# don't load, and no connectors do. Only its own list applies: reading Kit's folder, and the rules in ALLOW_TOOLS_CHAT,
# which the owner approves once. Its deny list is every unattended run's (decide(), above), plus every command, edit,
# web tool, skill, and agent its own list doesn't name, the folders closed to it, the usual credential stores, and any
# allow rule from the settings it still loads (managed settings, the Kit folder's own .claude/) that its list doesn't
# name. ALLOW_TOOLS doesn't apply: that's for the scheduled runs.
CHAT = "chat"
CHAT_KEY = "ALLOW_TOOLS_CHAT"
CHAT_BASE_DENY = ["Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Task", "Agent", "Skill"]
# Closed to a chat job for the reason they're closed to texted questions (kit-textback's TEXT_CLOSED): its answer
# leaves this computer, for the chat's transcript. ALLOW_TOOLS_CHAT opens one only by naming its Read rule exactly.
CHAT_CLOSED = kit_closed.FOLDERS
CHAT_SECRETS = ["Read(~/.ssh/**)", "Read(~/.aws/**)", "Read(~/.azure/**)", "Read(~/.gnupg/**)", "Read(~/.kube/**)",
                "Read(~/.docker/**)", "Read(~/.config/**)", "Read(~/.netrc)", "Read(~/.claude/**)",
                "Read(~/.claude.json)", "Read(~/Library/Keychains/**)", "Read(~/AppData/Roaming/Microsoft/**)"]
# Programs ALLOW_TOOLS_CHAT can't name, by what makes each one too much: a rule for one would read around the closed
# folders, run anything, or reach past this computer. Name Kit's own commands instead.
CHAT_REFUSED_COMMANDS = {
    "runs other commands": {
        "sh", "bash", "zsh", "fish", "dash", "ksh", "csh", "tcsh", "pwsh", "powershell", "cmd", "python", "python3",
        "py", "node", "deno", "bun", "perl", "ruby", "php", "lua", "osascript", "env", "xargs", "eval", "exec",
        "command", "nohup", "time", "timeout", "sudo", "su", "doas", "claude", "make", "npx", "uvx", "pipx"},
    "reads or changes any file": {
        "cat", "head", "tail", "less", "more", "bat", "nl", "strings", "od", "xxd", "hexdump", "grep", "egrep",
        "fgrep", "rg", "ag", "ack", "find", "fd", "locate", "mdfind", "mdls", "ls", "tree", "stat", "file", "sed",
        "awk", "gawk", "cut", "sort", "uniq", "tr", "diff", "cmp", "cp", "mv", "rm", "rmdir", "mkdir", "touch", "ln",
        "chmod", "chown", "tee", "dd", "tar", "zip", "unzip", "ditto", "sqlite3", "pbcopy", "pbpaste",
        "screencapture"},
    "reaches the network or opens other apps": {
        "rsync", "scp", "ssh", "sftp", "ftp", "curl", "wget", "nc", "open", "xdg-open", "start", "git", "gh"},
    "reads or changes the system's settings or secrets": {
        "security", "defaults", "launchctl", "crontab", "plutil", "shortcuts"},
}
CHAT_WHOLE_TOOLS = {"Bash", "Edit", "Write", "MultiEdit", "NotebookEdit", "Read", "Glob", "Grep"}
CHAT_PATH_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "Read", "Glob", "Grep"}


class SettingsUnreadable(ValueError):
    """A settings file a chat job loads can't be read, so its allow rules can't be taken back: the job doesn't run."""


def chat_command_word(spec):
    """The program a Bash rule's pattern runs: its first word, without a folder ("" when the pattern opens with a
    wildcard or names nothing)."""
    prefix, _open = _command(spec)
    words = prefix.split()
    return re.split(r"[\\/]", words[0])[-1] if words else ""


def chat_refusal(rule):
    """Why ALLOW_TOOLS_CHAT can't give RULE to a chat job, or None when it can."""
    tool, spec = split_rule(rule)
    if tool in ("Agent", "Task"):
        return "a chat job is one agent's work; it starts no other agents"
    if tool.startswith("mcp__"):
        return "a chat job loads no connectors"
    if "*" in tool:
        return "it names every tool"
    if tool in CHAT_WHOLE_TOOLS and (spec is None or spec.strip() in ("", "*", "**")):
        return f"a bare {tool} rule gives the whole tool: every command, or any file on the disk"
    if tool == "Bash":
        word = chat_command_word(spec)
        if not word or "=" in word or "*" in word:
            return "it doesn't start with a command's name, so it would match whatever runs"
        if word == "kit-chat":
            return "a chat job doesn't start another one"
        for what, words in CHAT_REFUSED_COMMANDS.items():
            if word in words:
                return f"{word} {what}, so it would get around the job's limits; name Kit's own commands instead"
        return None
    if tool in CHAT_PATH_TOOLS and _inside(_drive_posix(HOME.as_posix()), _abs(spec)):
        return "it covers the whole home folder, or more"
    return None


def chat_own(cfg=None, kit=None, platform=None):
    """([(rule, source)], [(rule, why)]): a chat job's own list in the order kit-chat passes it (reading Kit's folder,
    then ALLOW_TOOLS_CHAT, each ~/ Bash rule with its full-path twin), and the ALLOW_TOOLS_CHAT rules it can't give."""
    kit = pathlib.Path(kit or KIT)
    cfg = read_config(kit) if cfg is None else cfg
    platform = platform or ("windows" if os.name == "nt" else "mac")
    out, refused, seen = [], [], set()

    def add(rule, src):
        if rule and rule not in seen:
            seen.add(rule)
            out.append((rule, src))
    add(f"Read({rule_path(kit)}/**)", "kit-chat: Kit's folder, where the job starts")
    for r in split_list(cfg.get(CHAT_KEY, "")):
        if "\n" in r or "\r" in r:
            refused.append((r.replace("\n", " ").replace("\r", " "), "a rule can't have a line break in it"))
            continue
        why = chat_refusal(r)
        if why:
            refused.append((r, why))
        else:
            add(r, CHAT_KEY)
    for r, _src in list(out):
        add(home_twin(r, platform), "the full-path twin of " + r)
    return out, refused


class WrongShape(ValueError):
    """A settings file that's valid JSON and isn't one of Claude Code's."""


def _rules(path):
    """{"allow": [...], "ask": [...], "deny": [...]} from a settings file. Raises OSError or ValueError when it can't be read, or
    isn't the shape of one (1.9.12, No. 16: valid JSON of another shape stopped kit-permissions explain)."""
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    perms = (data.get("permissions") or {}) if isinstance(data, dict) else None
    out = {key: perms.get(key) or [] for key in ("allow", "ask", "deny")} if isinstance(perms, dict) else None
    if out is None or any(not isinstance(v, list) for v in out.values()):
        raise WrongShape("not the shape of a settings file")
    return out


def chat_inherited(kit=None):
    """[(rule, source)]: the allow rules a chat job still picks up: managed settings', and those in the Kit folder's
    own .claude/settings.json and settings.local.json (--setting-sources project,local). Raises SettingsUnreadable
    when one of those files is there but can't be read."""
    user = HOME / ".claude" / "settings.json"
    out = []
    for label, path in settings_files(kit):
        if path == user or not path.exists():
            continue
        try:
            perms = _rules(path)
        except (OSError, ValueError) as e:
            raise SettingsUnreadable(f"{path}: {e if isinstance(e, WrongShape) else type(e).__name__}")
        for r in perms["allow"]:
            if isinstance(r, str) and r.strip():
                out.append((r.strip(), label))
    return out


def chat_closed(kit=None):
    """CHAT_CLOSED, and the folders you've declared private or care (kit-privacy declare; 1.9.1)."""
    return kit_closed.closed_for("chat", kit or KIT)       # the one list of who may read what (1.9.7)


def chat_lists(cfg=None, kit=None, platform=None):
    """(own [(rule, source)], refused [(rule, why)], deny [rules], report) for a chat job: what kit-chat passes as
    --allowedTools and --disallowedTools. The report is decide()'s, then an entry (tier "chat") for each rule this
    adds. Raises HoldsUnreadable or SettingsUnreadable when a list can't be built; the job doesn't run then."""
    kit = pathlib.Path(kit or KIT)
    cfg = read_config(kit) if cfg is None else cfg
    own, refused = chat_own(cfg, kit, platform)
    allowed = [r for r, _ in own]
    k = rule_path(kit)
    base = ([(r, "a tool the job's own list doesn't name") for r in CHAT_BASE_DENY]
            + [(f"Read({k}/{d}/**)", "a folder closed to a chat job, as to a texted question") for d in chat_closed(kit)]
            + [(r, "a credential store") for r in CHAT_SECRETS])
    deny, report, have = [], [], set()
    for rule, why in base:   # as kit_claude.ask_claude does: what the own list names comes off this part
        if rule in allowed or any(a.startswith(rule + "(") for a in allowed):
            continue
        deny.append(rule)
        have.add(rule)
        report.append({"rule": rule, "tier": "chat", "why": why, "declared_by": [], "status": "denied"})
    rules, decided = decide(allowed, kit, cfg.get("UNATTENDED_PROTECT", ""), cfg.get("BLOCK_TOOLS", ""))
    for e in decided:
        if e["status"] == "denied" and (e["rule"] in have or split_rule(e["rule"])[0] in have):
            e = dict(e, status="covered", why=e["why"] + " (a broader rule above covers it)")
        elif e["status"] == "denied":
            deny.append(e["rule"])
            have.add(e["rule"])
        report.append(e)
    for rule, src in chat_inherited(kit):
        if rule in have or any(covers(d, rule) for d in deny):
            continue
        hits = [a for a in allowed if overlaps(a, rule)]
        entry = {"rule": rule, "tier": "chat", "declared_by": hits,
                 "why": f"an allow rule in {src} that the job's own list doesn't name"}
        if hits:
            entry.update(status="kept by the run", why=f"an allow rule in {src}; it meets {', '.join(hits)}, so it "
                                                       "can't be taken back without taking that too")
        else:
            entry["status"] = "denied"
            deny.append(rule)
            have.add(rule)
        report.append(entry)
    return own, refused, deny, report


# ---- the owner's own rules, for kit-permissions ---------------------------------------------------------------------
def settings_files(kit=None):
    """[(label, path)] of the settings files whose rules an unattended run inherits, most important first. A run
    starts in Kit's folder, so a project .claude/ there would count too."""
    kit = pathlib.Path(kit or KIT)
    managed = {"darwin": "/Library/Application Support/ClaudeCode/managed-settings.json",
               "win32": r"C:\Program Files\ClaudeCode\managed-settings.json"}.get(sys.platform,
                                                                                  "/etc/claude-code/managed-settings.json")
    return [("managed settings", pathlib.Path(managed)),
            ("Kit folder's .claude/settings.local.json", kit / ".claude" / "settings.local.json"),
            ("Kit folder's .claude/settings.json", kit / ".claude" / "settings.json"),
            ("your Claude Code settings (~/.claude/settings.json)", HOME / ".claude" / "settings.json")]


def inherited(kit=None):
    """{"allow": [(rule, source)], "ask": [...], "deny": [...], "files": [(label, path, state)]}."""
    out = {"allow": [], "ask": [], "deny": [], "files": []}
    for label, path in settings_files(kit):
        if not path.exists():
            continue
        try:
            perms = _rules(path)
        except (OSError, ValueError) as e:
            out["files"].append((label, str(path), f"unreadable ({e if isinstance(e, WrongShape) else type(e).__name__})"))
            continue
        out["files"].append((label, str(path), "read"))
        for key in ("allow", "ask", "deny"):
            for r in perms[key]:
                if isinstance(r, str):
                    out[key].append((r, label))
    return out


def powershell_twins(rules):
    """The rules, with each Bash rule's PowerShell twin after it (1.9.13). Claude Code on Windows can run a command with its PowerShell
    tool, which no Bash rule covers: without a twin, a run was refused what it declares, and a denied command wasn't denied there."""
    out = []
    for r in rules:
        out.append(r)
        if r == "Bash" or r.startswith("Bash("):
            out.append("PowerShell" + r[len("Bash"):])
    return list(dict.fromkeys(out))


# ---- the runner's entry point --------------------------------------------------------------------------------------
def runner(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="kit_permissions.py runner")
    ap.add_argument("--mode", required=True)
    ap.add_argument("--platform", default="windows" if os.name == "nt" else "mac", choices=["mac", "windows"])
    ap.add_argument("--allow-tools", default="")
    ap.add_argument("--mode-tools", default="")
    ap.add_argument("--block-tools", default="")
    ap.add_argument("--protect", default="")
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--home", default="")
    ap.add_argument("--kit", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    if not re.match(r"^[a-z][a-z0-9-]*$", a.mode):
        print(f"kit_permissions: bad mode {a.mode!r}", file=sys.stderr)
        return 2
    global HOME, KIT
    if a.home:
        HOME = pathlib.Path(a.home)
        if not a.kit and not os.environ.get("KIT_DIR"):
            KIT = HOME / "Claude" / "Agents" / "kit"
    if a.kit:
        KIT = pathlib.Path(a.kit)
    allowed = [r for r, _ in declared(a.mode, a.platform, a.allow_tools, a.mode_tools, a.extra)]
    try:
        deny, report = decide(allowed, KIT, a.protect, a.block_tools)
    except HoldsUnreadable as e:   # no lists at all: the run doesn't start (1.8.25)
        print(f"kit_permissions: {a.mode}: the tool watch's holds can't be read: {e}. The run doesn't start "
              "without them.", file=sys.stderr)
        return 3
    for e in overridden(report):
        print(f"kit_permissions: {a.mode}: {', '.join(e['declared_by'])} can't be given to an unattended run "
              f"({e['why']}), so {e['rule']} stays denied", file=sys.stderr)
    if a.platform == "windows":
        allowed, deny = powershell_twins(allowed), powershell_twins(deny)
    lines = [f"allow\t{r}" for r in allowed] + [f"deny\t{r}" for r in deny]
    if any("\n" in ln or "\r" in ln for ln in lines):
        print("kit_permissions: a rule has a line break in it", file=sys.stderr)
        return 2
    text = "\n".join(lines) + "\n"
    if a.out:
        pathlib.Path(a.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


def main(argv):
    if argv[:1] == ["runner"]:
        return runner(argv[1:])
    print(__doc__.strip())
    return 0 if argv[:1] in ([], ["-h"], ["--help"]) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
