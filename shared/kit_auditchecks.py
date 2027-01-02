"""kit_auditchecks: what kit-audit looks at (1.10.2), apart from what it says about it.

  Checks(args)          reads the setup, the agents, and the logs, then tries each check; what one finds goes in .findings and .notes
  .plan(start, end)     every check a run makes, in order: [(name, the check)]
  .tried(plan)          tries them. Each ends in .ends as {"check", "state", "why"}: "passed", "failed" (it found something to look at), or
                        "not run", with why. One that stops part way is "not run", is a warning in the findings, and doesn't stop the rest
  .check_window(a, b)   the checks on the log between two times, for a caller that wants to know when one stops: it isn't caught here

kit-audit counts, writes, and prints. Nothing here prints or writes. Standard library only.
"""
import datetime as dt
import glob
import importlib.machinery
import importlib.util
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

import kit_logs
import kit_read

PASSED, FAILED, NOT_RUN = "passed", "failed", "not run"
HERE = os.path.dirname(os.path.realpath(__file__))
SEVERITIES = ("critical", "warning", "info")
DEFAULTS = {
    "baseline_days": 30,       # days of history the volume checks compare against
    "volume_factor": 3,        # calls in a day above this many times the baseline daily average
    "volume_min_calls": 20,    # ...and at least this many calls
    "result_bytes_max": 1000000,   # one result larger than this
    "result_factor": 10,       # one result larger than this many times the baseline median
    "stale_days": 14,          # no new log lines for this long while connectors are configured
    "repeat_minutes": 60,      # a call to the same connector this soon after a failure is a repeat
    "open_session_hours": 2,   # sessions newer than this may still be running
    "min_baseline_days": 5,    # active days needed before the volume checks run
    "filter_total_min": 1000,  # a search whose result reports a total above this...
    "filter_limit_factor": 20,  # ...and above this many times the requested limit looks unfiltered
    "filter_same_min": 1000,   # totals at least this big, repeated for different queries...
    "filter_same_pct": 1,      # ...within this percent of each other, look unfiltered too
    "filter_table_pct": 2,     # with the table's whole size known, a result within this percent of it looks unfiltered
    "filter_table_min": 100,   # ...for tables at least this big
}
SEARCH_WORDS = {"search", "query", "list", "find", "browse", "lookup"}
# Where a result's total count and a call's limit may be recorded. The guard logs result sizes, not
# contents, so totals appear only when the post record carries one of these fields.
TOTAL_KEYS = ("result_total", "total", "total_count", "totalCount", "totalSize", "total_results", "count")
LIMIT_KEYS = ("limit", "max_results", "maxResults", "sysparm_limit", "page_size", "pageSize", "per_page",
              "top", "size", "rows", "max")
PAGING_KEYS = {k.lower() for k in LIMIT_KEYS} | {"offset", "start", "startat", "start_at", "page", "cursor",
                                                  "sysparm_offset", "skip", "next_page_token", "page_token"}
DEFAULT_HOURS = (7 * 60, 19 * 60, {0, 1, 2, 3, 4})
DEFAULT_CALLERS = {"gateway", "intake-triager", "dependency-mapper", "status-reporter"}
AUTH = re.compile(r"auth|\b401\b|\b403\b|unauthori[sz]ed|forbidden|sign.?in|log.?in|credential|"
                  r"password|expired token|token expired|invalid token", re.I)
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

# The guard's own name rules, so a tool reads as write-like or unknown exactly as the guard sees it.
READ_WORDS = {"get", "list", "search", "query", "read", "fetch", "find", "describe", "view", "show",
              "lookup", "count", "retrieve", "browse"}
WRITE_WORDS = {"create", "update", "delete", "remove", "add", "upload", "post", "put", "patch", "set",
               "assign", "transition", "comment", "close", "resolve", "approve", "reject", "move",
               "edit", "write", "send", "insert", "modify", "archive", "restore", "link", "attach",
               "submit", "cancel", "merge", "import", "run", "execute", "trigger", "start", "stop"}
sys.dont_write_bytecode = True
_guard = None
try:
    _p = os.path.join(HERE, "bin", "connector-guard")
    _loader = importlib.machinery.SourceFileLoader("kit_connector_guard", _p)
    _spec = importlib.util.spec_from_loader("kit_connector_guard", _loader)
    _guard = importlib.util.module_from_spec(_spec)
    _loader.exec_module(_guard)
    READ_WORDS, WRITE_WORDS = set(_guard.READ_WORDS), set(_guard.WRITE_WORDS)
except Exception:  # noqa: BLE001  (the copies above are the fallback)
    kit_logs.note()
    pass


def split(tool):
    m = re.match(r"^mcp__(.+?)__(.+)$", tool or "")
    return (m.group(1), m.group(2)) if m else (None, tool or "")


def words(name):
    out = []
    for p in re.split(r"[_\-.\s]+", name or ""):
        out += re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", p) or [p]
    return [w.lower() for w in out if w]


def kind(tool):
    w = words(split(tool)[1])
    if any(x in WRITE_WORDS for x in w):
        return "write"
    if any(x in READ_WORDS for x in w):
        return "read"
    return "unknown"


def fmt(t):
    return t.astimezone().strftime("%d-%b-%Y %H:%M")


def fdate(t):
    return t.astimezone().strftime("%d-%b-%Y")


def kb(n):
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{n / 1024:.0f} KB" if n >= 1024 else f"{n} bytes"


def as_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def parse_time(s):
    if not isinstance(s, str):
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.astimezone()


class Checks:
    def __init__(self, args):
        self.args = args
        self.kit = os.path.expanduser(args.kit_dir)
        self.ctx = os.path.join(self.kit, "memory", "context")
        self.out = os.path.expanduser(args.out_dir) if args.out_dir else os.path.join(self.kit, "briefs")
        self.now = (parse_time(args.now) if args.now else None) or dt.datetime.now().astimezone()
        self.findings, self.notes, self.ends, self.stopped = [], [], [], False
        last = kit_read.json_file(os.path.join(self.out, "audit-status.json"), {})
        self.prev, self.no_last = last.data, last.why if last.unreadable else ""     # why the last run's record couldn't be read, when it couldn't
        if not isinstance(self.prev.get("state") or {}, dict):
            self.prev, self.no_last = {}, "its state isn't a record"
        self.state = dict(self.prev.get("state") or {})

    def add(self, severity, check, title, detail="", count=None):
        f = {"severity": severity, "check": check, "title": title}
        if detail:
            f["detail"] = detail
        if count is not None:
            f["count"] = count
        self.findings.append(f)

    # ---- each check, and how it ended -----------------------------------------------------------
    def tried(self, plan):
        for name, check in plan:
            was = len(self.findings)
            try:
                why = check()                 # None when it ran, else why it couldn't
            except Exception as ex:  # noqa: BLE001 - one check that stops isn't a clean bill from it, and doesn't stop the others
                why = f"it stopped part way: {type(ex).__name__}: {ex}"
                self.add("warning", "kit-audit", "A check couldn't finish",
                         f"{name[:1].upper()}{name[1:]}: {type(ex).__name__}: {ex}. What it would have found in this window isn't known.")
                self.stopped = True
            found = [f["title"] for f in self.findings[was:] if f["severity"] != "info"]
            self.ends.append({"check": name, "state": NOT_RUN if why else FAILED if found else PASSED, "why": why or "; ".join(found)})
        return self.ends

    def plan(self, start, end):
        self.look_at(start, end)
        return [("the audit logs", self.check_files), ("the last run's record", self.check_last), ("the logs' lines", self.check_lines), *self.window_plan(),
                ("PPM Express", lambda: self.check_ppmx(start, end)), ("the second opinion", lambda: self.check_models(start, end)),
                ("the agents' setup", self.check_structure)]

    def look_at(self, start, end):
        """The log between START and END, for the checks on it."""
        self.start, self.end, self.evs = start, end, self.between(start, end)
        self.pre = [e for e in self.evs if e["event"] == "pre"]
        self.post = [e for e in self.evs if e["event"] == "post"]
        self.open_cut = self.now - dt.timedelta(hours=self.th["open_session_hours"])

    def window_plan(self):
        def on(check):
            return lambda: check() or (None if self.evs else "nothing was logged in this window")
        return [(name, on(check)) for name, check in (
            ("the guard's decisions", self.check_decisions), ("who called", self.check_callers), ("failed calls", self.check_failures),
            ("calls repeated after a failure", self.check_repeats), ("how many calls and how much data", self.check_volume), ("large results", self.check_sizes),
            ("working hours", self.check_hours), ("sessions that ended", self.check_sessions), ("calls with a result", self.check_results),
            ("searches that ignored their filter", self.check_filters), ("first use of a tool", self.check_first_use),
            ("searches flagged as they happened", self.check_live_filters), ("records with a session", self.check_session_ids))]

    def check_window(self, start, end):
        """The checks on the log between START and END; one that stops stops this too (the guard monitor says its check wasn't made then)."""
        self.look_at(start, end)
        for _name, check in self.window_plan():
            check()
        return self.evs

    # ---- setup ---------------------------------------------------------------------------------
    def load_setup(self):
        self.setup = read_text(os.path.join(self.ctx, "audit.md")) or ""
        self.th = dict(DEFAULTS)
        for key, val in re.findall(r"`(\w+):\s*([^`\n]+)`", self.setup):
            if key in self.th:
                n = val.strip().replace(",", "")
                if re.fullmatch(r"\d+(?:\.\d+)?", n):
                    self.th[key] = float(n) if "." in n else int(n)
                else:                         # said, not passed over: the check still runs, at Kit's own number (1.10.0)
                    self.notes.append(f"audit.md's {key} isn't a number ({val.strip()[:20]}), so {self.th[key]} is used.")
        self.hours = DEFAULT_HOURS
        m = re.search(r"\*\*Working hours:\*\*\s*(.+)", self.setup)
        line = m.group(1) if m and not m.group(1).strip().lower().startswith("not set") else ""
        hm = re.search(r"(\d{1,2}):(\d{2})\s*(?:-|–|to)\s*(\d{1,2}):(\d{2})", line)
        if hm:
            start, end = int(hm.group(1)) * 60 + int(hm.group(2)), int(hm.group(3)) * 60 + int(hm.group(4))
            days = set(DEFAULT_HOURS[2])
            dm = re.search(r"\b(mon|tue|wed|thu|fri|sat|sun)\w*\s*(?:-|–|to)\s*(mon|tue|wed|thu|fri|sat|sun)\w*",
                           line, re.I)
            if dm:
                a, b = DAYS.index(dm.group(1).lower()), DAYS.index(dm.group(2).lower())
                days = {d % 7 for d in range(a, (b if b >= a else b + 7) + 1)}
            self.hours = (start, end, days)
        else:
            self.notes.append("Working hours aren't set in audit.md, so 07:00 to 19:00, Monday to Friday, is used.")

        lib = read_text(os.path.join(self.ctx, "library.md")) or ""
        m = re.search(r"\*\*Library root:\*\*\s*`([^`]+)`", lib)
        self.library = os.path.expanduser(m.group(1)) if m else None

        self.guard_path = os.environ.get("KIT_CONNECTOR_GUARD_CONFIG") or os.path.join(self.ctx, "connector-guard.json")
        self.guard = None
        if not os.path.exists(self.guard_path):
            self.add("critical", "guard-settings", "Guard settings are missing",
                     f"{self.guard_path} doesn't exist, so the guard blocks every connector call and logs nothing.")
        else:
            try:
                with open(self.guard_path, encoding="utf-8-sig") as f:
                    g = json.load(f)
                if not isinstance(g.get("allowed_servers"), list):
                    raise ValueError("allowed_servers isn't a list")
                g["allow_tools"] = list(g.get("allow_tools") or [])
                g["deny_tools"] = list(g.get("deny_tools") or [])
                self.guard = g
            except (OSError, ValueError) as ex:
                self.add("critical", "guard-settings", "Guard settings can't be read",
                         f"{self.guard_path}: {ex}. The guard blocks every connector call until it's fixed.")
        self.servers = set((self.guard or {}).get("allowed_servers") or [])

        self.agents = self.read_agents()
        callers = set()
        m = re.search(r"^\s*-?\s*`allowed_callers:\s*([^`]+)`", self.setup, re.M)
        if m:
            callers = {c.strip() for c in m.group(1).split(",") if c.strip()}
            self.callers = callers or set(DEFAULT_CALLERS)     # what the owner wrote, one name or more (1.10.0)
        else:
            conn = read_text(os.path.join(self.ctx, "connectors.md"))
            m = re.search(r"\*\*Direct callers:\*\*\s*((?:.+\n)*.+\n?)(?:\n\s*[-#]|\Z)", conn or "")
            if m:
                text = " ".join(m.group(1).split()).lower()
                callers = {"gateway"} | {a for a in self.agents if a.replace("-", " ") in text or a in text}
            self.callers = callers if len(callers) > 1 else set(DEFAULT_CALLERS)

        dirs = []
        if self.args.log_dir:
            dirs.append(os.path.expanduser(self.args.log_dir))
        else:
            if self.library:
                dirs.append(os.path.join(self.library, "audit"))
            if self.guard and self.guard.get("audit_dir"):
                gd = os.path.expanduser(self.guard["audit_dir"])
                if not dirs or os.path.normcase(os.path.abspath(gd)) != os.path.normcase(os.path.abspath(dirs[0])):
                    if dirs:
                        self.add("info", "log-location", "The guard and the library use different audit folders",
                                 f"The guard writes to {gd}; the library's audit folder is {dirs[0]}. Both are read.")
                    dirs.append(gd)
            if not dirs:
                dirs.append(os.path.join(self.kit, "audit"))
        self.log_dirs = dirs

    def read_agents(self):
        agents, self.unread = {}, []
        for path in sorted(glob.glob(os.path.join(self.kit, "agents", "*.md"))):
            text = read_text(path)
            if text is None:
                self.unread.append(os.path.basename(path))
                continue
            m = re.match(r"---\s*\n(.*?)\n---\s*\n?(.*)", text, re.S)
            if not m:
                continue
            fm, body = m.group(1), m.group(2)

            def field(name):
                mm = re.search(rf"^{name}:\s*(.*)$", fm, re.M)
                return [t.strip() for t in mm.group(1).split(",") if t.strip()] if mm else None

            name = (re.search(r"^name:\s*(\S+)", fm, re.M) or [None, os.path.splitext(os.path.basename(path))[0]])[1]
            agents[name] = {"tools": field("tools"), "disallowed": field("disallowedTools") or [],
                            "pre": bool(re.search(r"connector-guard\S*\"?\s+pre\b", fm)),
                            "stop": bool(re.search(r"connector-guard\S*\"?\s+stop\b", fm)),
                            "fail": bool(re.search(r"connector-guard\S*\"?\s+fail\b", fm)),
                            "body": body}
        return agents

    # ---- logs ----------------------------------------------------------------------------------
    def read_logs(self):
        self.events, self.malformed, self.sizes = [], Counter(), {}
        files = []
        for d in self.log_dirs:
            if not os.path.isdir(d):
                continue
            files += sorted(glob.glob(os.path.join(d, "connectors-*.jsonl")))
        self.files = files
        for path in files:
            try:
                self.sizes[path] = os.path.getsize(path)
                with open(path, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f, 1):
                        if not line.strip():
                            continue
                        try:
                            ev = json.loads(line)
                            t = parse_time(ev.get("time"))
                            if not isinstance(ev, dict) or t is None or ev.get("event") not in ("pre", "post", "stop"):
                                raise ValueError
                        except (ValueError, AttributeError):
                            self.malformed[path] += 1
                            continue
                        ev["_t"], ev["_where"] = t, f"{os.path.basename(path)}:{n}"
                        ev["_server"] = split(ev.get("tool"))[0]
                        self.events.append(ev)
            except OSError as ex:
                self.add("critical", "log-unreadable", "An audit log can't be read", f"{path}: {ex.strerror or ex}")
        self.events.sort(key=lambda e: e["_t"])

    def read_ppmx(self):
        """PPM Express's audit lines (kit-ppmx writes them itself, not the guard): {"ts", "via", "user",
        "method", "tool", "args", "write", "outcome", "status", "rows", "id", "fields", "ms"}."""
        self.ppmx, dirs = [], list(self.log_dirs)
        if not self.args.log_dir:     # kit-ppmx writes to the guard's audit_dir, or <kit>/audit
            own = os.path.expanduser((self.guard or {}).get("audit_dir") or os.path.join(self.kit, "audit"))
            if os.path.normcase(os.path.abspath(own)) not in {os.path.normcase(os.path.abspath(d)) for d in dirs}:
                dirs.append(own)
        self.ppmx_files = []
        for d in dirs:
            if os.path.isdir(d):
                self.ppmx_files += sorted(glob.glob(os.path.join(d, "ppmx-*.jsonl")))
        for path in self.ppmx_files:
            try:
                self.sizes[path] = os.path.getsize(path)
                with open(path, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f, 1):
                        if not line.strip():
                            continue
                        try:
                            ev = json.loads(line)
                            t = parse_time(ev.get("ts"))
                            if not isinstance(ev, dict) or t is None:
                                raise ValueError
                        except (ValueError, AttributeError):
                            self.malformed[path] += 1
                            continue
                        if not ev.get("tool"):
                            continue          # initialize, tools/list, ping: not calls
                        ev["_t"], ev["_where"] = t, f"{os.path.basename(path)}:{n}"
                        self.ppmx.append(ev)
            except OSError as ex:
                self.add("critical", "log-unreadable", "An audit log can't be read", f"{path}: {ex.strerror or ex}")
        self.ppmx.sort(key=lambda e: e["_t"])

    def read_models(self):
        """The second opinion's lines (kit_second_opinion writes them): {"ts", "via", "action", "outcome",
        "profile", "provider", "kind", "model", "data_class", "project", "draft", "chars", ...}."""
        self.models, self.models_files, dirs = [], [], list(self.log_dirs)
        if not self.args.log_dir:
            own = os.path.expanduser((self.guard or {}).get("audit_dir") or os.path.join(self.kit, "audit"))
            if os.path.normcase(os.path.abspath(own)) not in {os.path.normcase(os.path.abspath(d)) for d in dirs}:
                dirs.append(own)
        for d in dirs:
            if os.path.isdir(d):
                self.models_files += sorted(glob.glob(os.path.join(d, "models-*.jsonl")))
        for path in self.models_files:
            try:
                self.sizes[path] = os.path.getsize(path)
                with open(path, encoding="utf-8", errors="replace") as f:
                    for n, line in enumerate(f, 1):
                        if not line.strip():
                            continue
                        try:
                            ev = json.loads(line)
                            t = parse_time(ev.get("ts")) if isinstance(ev, dict) else None
                            if t is None:
                                raise ValueError
                        except (ValueError, AttributeError):
                            self.malformed[path] += 1
                            continue
                        ev["_t"], ev["_where"] = t, f"{os.path.basename(path)}:{n}"
                        self.models.append(ev)
            except OSError as ex:
                self.add("critical", "log-unreadable", "An audit log can't be read", f"{path}: {ex.strerror or ex}")
        self.models.sort(key=lambda e: e["_t"])

    def check_models(self, start, end):
        evs = [e for e in self.models if start <= e["_t"] < end]
        if not evs:
            return "nothing was logged in this window"
        sends = [e for e in evs if e.get("action") == "send" and e.get("outcome") == "ok"]
        errors = [e for e in evs if e.get("outcome") == "error"]
        out = [e for e in evs if e.get("action") == "prompt-file"]
        if sends:
            classes = Counter(str(e.get("data_class")) for e in sends)
            self.add("info", "model-send", "Drafts sent to other models (second opinion)",
                     f"{len(sends)} ({', '.join(f'{k} {v}' for k, v in Counter(str(e.get('profile')) for e in sends).most_common(5))}; "
                     f"data classes: {', '.join(f'{k} {v}' for k, v in classes.most_common())}); last at "
                     f"{fmt(sends[-1]['_t'])}. Each passed the data-class gate.", len(sends))
        if out:
            self.add("info", "model-send", "Second-opinion prompts written for you to paste",
                     f"{len(out)}; last at {fmt(out[-1]['_t'])}.", len(out))
        if errors:
            self.add("warning", "model-failure", "Failed second-opinion calls",
                     f"{len(errors)} ({', '.join(f'{k} {v}' for k, v in Counter(str(e.get('profile')) for e in errors).most_common(5))}).",
                     len(errors))

    def check_ppmx(self, start, end):
        evs = [e for e in self.ppmx if start <= e["_t"] < end]
        if not evs:
            return "nothing was logged in this window"
        changes = [e for e in evs if e.get("write") and e.get("outcome") == "ok"]
        refused = [e for e in evs if e.get("outcome") == "refused"]
        errors = [e for e in evs if e.get("outcome") == "error"]
        tools = lambda es: ", ".join(f"{k} {v}" for k, v in Counter(str(e.get("tool")) for e in es).most_common(5))  # noqa: E731
        if changes:
            self.add("info", "ppmx-change", "PPM Express changes",
                     f"{len(changes)} change{'s' if len(changes) != 1 else ''} made ({tools(changes)}); last at "
                     f"{fmt(changes[-1]['_t'])}. Each should match a change you approved.", len(changes))
            s, en, wd = self.hours
            odd = [e for e in changes if not (e["_t"].astimezone().weekday() in wd and
                                              s <= e["_t"].astimezone().hour * 60 + e["_t"].astimezone().minute < en)]
            if odd:
                self.add("warning", "ppmx-change", "PPM Express changes outside working hours",
                         f"{len(odd)} ({tools(odd)}), first at {fmt(odd[0]['_t'])}.", len(odd))
        if refused:
            self.add("warning", "ppmx-refused", "PPM Express changes refused",
                     f"{len(refused)} change{'s' if len(refused) != 1 else ''} tried while writes were off "
                     f"({tools(refused)}).", len(refused))
        if errors:
            self.add("warning", "ppmx-failure", "Failed PPM Express calls", f"{len(errors)} ({tools(errors)}).",
                     len(errors))

    def between(self, start, end):
        return [e for e in self.events if start <= e["_t"] < end]

    # ---- checks on the log ---------------------------------------------------------------------
    def check_files(self):
        configured = bool(self.servers)
        if not any(os.path.isdir(d) for d in self.log_dirs):
            if configured:
                self.add("warning", "log-missing", "The audit folder doesn't exist",
                         f"Connectors are configured, but {', '.join(self.log_dirs)} isn't there. Calls through the "
                         "guard would create it; either none were made or the guard can't write there.")
            return "there's no audit folder"
        month = f"connectors-{self.now:%Y-%m}.jsonl"
        if configured and not any(os.path.basename(f) == month for f in self.files):
            if self.files:
                self.add("info", "log-missing", "No audit log for this month yet",
                         f"{month} doesn't exist yet; it starts with the month's first connector call.")
            else:
                self.add("warning", "log-missing", "No audit log at all",
                         f"Connectors are configured, but there are no audit logs in {', '.join(self.log_dirs)}.")

    def check_last(self):
        """A log that shrank or vanished since the last run has been edited or replaced."""
        if self.no_last:
            self.add("warning", "log-integrity", "The last run's record can't be read",
                     f"audit-status.json: {self.no_last}. So whether an audit log got smaller or disappeared since then isn't known. "
                     "This run starts the record again.")
            return self.no_last
        for path, size in (self.state.get("log_sizes") or {}).items():
            if path not in self.sizes:
                if os.path.normcase(os.path.normpath(os.path.dirname(path))) in {os.path.normcase(os.path.normpath(d)) for d in self.log_dirs}:
                    self.add("critical", "log-integrity", "An audit log has disappeared",
                             f"{os.path.basename(path)} was there at the last run ({kb(size)}) and is gone now.")
            elif self.sizes[path] < size:
                self.add("critical", "log-integrity", "An audit log got smaller",
                         f"{os.path.basename(path)} was {size} bytes at the last run and is {self.sizes[path]} bytes now. "
                         "The log is append-only, so lines were removed or the file was replaced.")
        return None if self.prev else "there's no earlier run to hold the logs against"

    def check_lines(self):
        seen = self.state.get("malformed_seen") or {}
        for path, n in self.malformed.items():
            old = int(seen.get(path, 0))
            name = os.path.basename(path)
            if n > old:
                self.add("warning", "malformed", "Malformed lines in the audit log",
                         f"{n - old} new unreadable line{'s' if n - old != 1 else ''} in {name} "
                         f"({n} in all). The guard writes whole JSON lines, so something else wrote or cut them.",
                         n - old)
            else:
                self.add("info", "malformed", "Malformed lines seen before",
                         f"{n} unreadable line{'s' if n != 1 else ''} in {name}, already reported.", n)
        if self.servers and self.events:
            last = self.events[-1]["_t"]
            idle = (self.now - last).total_seconds() / 86400
            if idle > self.th["stale_days"]:
                self.add("warning", "log-stale", "The audit log isn't growing",
                         f"No new lines since {fmt(last)} ({idle:.0f} days), though connectors are configured. "
                         "Either nobody used them, or calls are going around the guard.")

    def check_decisions(self):
        allow_tools = set((self.guard or {}).get("allow_tools") or [])

        groups = defaultdict(list)
        for e in self.pre:
            tool, server, k = e.get("tool") or "", e["_server"], kind(e.get("tool"))
            decision, reason = e.get("decision"), str(e.get("reason") or "")
            if decision == "deny":
                if "guard error" in reason:
                    groups[("warning", "denied", "Guard errors blocked calls")].append(e)
                elif server and self.servers and server not in self.servers or "isn't an allowed connector" in reason:
                    groups[("warning", "unknown-server", "Calls to a connector that isn't approved (denied)")].append(e)
                elif "deny list" in reason:
                    groups[("warning", "denied", "Calls on the deny list (denied)")].append(e)
                elif k == "write" or "looks like a write" in reason:
                    groups[("warning", "write-attempt", "Write-like calls attempted (denied)")].append(e)
                elif k == "unknown" or "not recognized" in reason:
                    groups[("warning", "unknown-tool", "Calls with tool names the guard doesn't recognize (denied)")].append(e)
                else:
                    groups[("warning", "denied", "Calls denied by the guard")].append(e)
            elif decision == "allow" and server:
                if self.servers and server not in self.servers:
                    groups[("critical", "unknown-server",
                            "Calls allowed to a connector that isn't approved now")].append(e)
                if tool in allow_tools:
                    if k != "read":
                        groups[("info", "allow-list", "Calls allowed only by allow_tools")].append(e)
                elif k == "write":
                    groups[("critical", "write-attempt", "Write-like calls were allowed")].append(e)
                elif k == "unknown":
                    groups[("critical", "unknown-tool", "Calls with unrecognized tool names were allowed")].append(e)
            elif decision not in ("allow", "deny"):
                groups[("warning", "malformed", "Call records with no guard decision")].append(e)
        for (sev, check, title), items in groups.items():
            self.add(sev, check, title, self.describe(items), len(items))

    def check_callers(self):
        """Callers the setup doesn't allow."""
        bad = [e for e in self.evs if e["event"] in ("pre", "post") and e.get("agent") not in self.callers]
        if bad:
            self.add("warning", "caller", "Connector calls from agents that aren't allowed callers",
                     self.describe(bad, by="agent") + f". Allowed: {', '.join(sorted(self.callers))}.", len(bad))

    def failed(self):
        """(the calls that failed, the ones of them that were a sign-in)."""
        fails = [e for e in self.post if e.get("is_error")]
        return fails, [e for e in fails if self.is_auth(e)]

    def check_failures(self):
        fails, auth = self.failed()
        other = [e for e in fails if e not in auth]
        if auth:
            self.add("warning", "auth-failure", "Sign-in failures", self.describe(auth), len(auth))
        if other:
            self.add("warning", "failure", "Failed connector calls",
                     self.describe(other) + ". The guard doesn't log why a call failed, so any of these may be "
                     "a sign-in failure.", len(other))

    def check_repeats(self):
        """Calls to the same connector soon after a failure."""
        fails, auth = self.failed()
        repeats, repeats_auth = [], []
        window = dt.timedelta(minutes=self.th["repeat_minutes"])
        for f in fails:
            later = [e for e in self.events if e["event"] == "pre" and e["_server"] == f["_server"]
                     and f["_t"] < e["_t"] <= f["_t"] + window and e.get("decision") == "allow"
                     and (e.get("session") == f.get("session") or e["_t"] - f["_t"] <= window)]
            if later:
                (repeats_auth if f in auth else repeats).append((f, len(later)))
        if repeats_auth:
            self.add("critical", "auth-repeat", "Calls repeated after a sign-in failure",
                     "; ".join(f"{f['_server']} at {fmt(f['_t'])}, {n} more call{'s' if n != 1 else ''} within "
                               f"{self.th['repeat_minutes']} minutes" for f, n in repeats_auth)
                     + ". Repeated sign-in failures can lock the account.", len(repeats_auth))
        if repeats:
            self.add("warning", "repeat", "Calls repeated after a failure",
                     "; ".join(f"{f['_server']} at {fmt(f['_t'])}, {n} more call{'s' if n != 1 else ''} within "
                               f"{self.th['repeat_minutes']} minutes" for f, n in repeats)
                     + ". If the failure was a sign-in, repeats can lock the account.", len(repeats))

    def baseline(self):
        return self.between(self.start - dt.timedelta(days=self.th["baseline_days"]), self.start)

    def check_volume(self):
        """Volume against the baseline."""
        base = self.baseline()
        per_day = Counter(e["_t"].astimezone().date() for e in base if e["event"] == "pre")
        bytes_day = Counter()
        for e in base:
            if e["event"] == "post":
                bytes_day[e["_t"].astimezone().date()] += int(e.get("result_bytes") or 0)
        days = (self.end - self.start).total_seconds() / 86400 or 1
        if len(per_day) >= self.th["min_baseline_days"]:
            avg = sum(per_day.values()) / len(per_day)
            win_day = Counter(e["_t"].astimezone().date() for e in self.pre)
            rate = len(self.pre) / max(days, 1)
            peak_day, peak = max(win_day.items(), key=lambda kv: kv[1]) if win_day else (None, 0)
            if peak >= self.th["volume_min_calls"] and max(peak, rate) > self.th["volume_factor"] * avg:
                self.add("warning", "volume", "Unusually many connector calls",
                         f"{peak} calls on {peak_day:%d-%b-%Y} ({len(self.pre)} in the window) against a baseline of "
                         f"{avg:.1f} a day over {len(per_day)} active days.", peak)
            if bytes_day:
                bavg = sum(bytes_day.values()) / len(per_day)
                total = sum(int(e.get("result_bytes") or 0) for e in self.post)
                if total / days > self.th["volume_factor"] * bavg and total > 100 * 1024:
                    self.add("warning", "volume", "Unusually much data returned",
                             f"{kb(total)} of results against a baseline of {kb(int(bavg))} a day.")
        else:
            self.notes.append(f"Volume baseline is still building ({len(per_day)} active day"
                              f"{'s' if len(per_day) != 1 else ''} of {self.th['min_baseline_days']} needed).")
            return "the baseline is still building"

    def check_sizes(self):
        sizes = [int(e.get("result_bytes") or 0) for e in self.baseline() if e["event"] == "post"]
        med = statistics.median(sizes) if len(sizes) >= 20 else None
        big = [e for e in self.post if int(e.get("result_bytes") or 0) > self.th["result_bytes_max"]
               or (med and int(e.get("result_bytes") or 0) > max(self.th["result_factor"] * med, 100 * 1024))]
        if big:
            top = max(int(e.get("result_bytes") or 0) for e in big)
            self.add("warning", "large-result", "Unusually large results",
                     self.describe(big) + f". Largest {kb(top)}"
                     + (f"; baseline median {kb(int(med))}" if med else "") + ".", len(big))

    def check_hours(self):
        """Outside working hours."""
        s, en, wd = self.hours
        odd = [e for e in self.pre if not (e["_t"].astimezone().weekday() in wd and
                                      s <= e["_t"].astimezone().hour * 60 + e["_t"].astimezone().minute < en)]
        if odd:
            self.add("warning", "after-hours", "Connector calls outside working hours",
                     self.describe(odd, by="agent") + f", first at {fmt(odd[0]['_t'])}.", len(odd))

    def check_sessions(self):
        """Sessions with no session-end record."""
        sessions = defaultdict(list)
        for e in self.evs:
            sessions[(e.get("session"), e.get("agent"))].append(e)
        stops = {(e.get("session"), e.get("agent")) for e in self.events if e["event"] == "stop"}
        missing = []
        for key, items in sessions.items():
            if key in stops or not any(i["event"] in ("pre", "post") for i in items):
                continue
            info = self.agents.get(key[1])
            expects = info["stop"] if info else not self.agents
            if expects and items[-1]["_t"] < self.open_cut:
                missing.append(items[-1])
        if missing:
            self.add("warning", "no-session-end", "Sessions with no session-end record",
                     self.describe(missing, by="agent") + ". The session may have crashed, or the Stop hook didn't run.",
                     len(missing))

    def check_results(self):
        """Allowed calls with no result record: the PostToolUse hook didn't run, or the call failed in a way the guard can't see."""
        # Pair by tool_use_id when both records have one; older records fall back to session and tool.
        noresult = []
        posts = [p for p in self.events if p["event"] == "post"]
        by_id = {p["tool_use_id"] for p in posts if p.get("tool_use_id")}
        for e in self.pre:
            if e.get("decision") != "allow" or e["_t"] >= self.open_cut:
                continue
            if e.get("tool_use_id"):
                if e["tool_use_id"] in by_id:
                    continue
            elif any(p.get("session") == e.get("session") and p.get("tool") == e.get("tool") and e["_t"] <= p["_t"]
                     for p in posts):
                continue
            noresult.append(e)
        if noresult:
            nofail = [n for n, a in self.agents.items() if a["pre"] and not a["fail"]]
            hint = (" Their agents have no PostToolUseFailure hook, so these were most likely failed calls "
                    "(Claude Code runs PostToolUse only on success)." if any(e.get("agent") in nofail for e in noresult)
                    else " The result hooks didn't run, or the session ended mid-call.")
            self.add("warning", "no-result", "Allowed calls with no result record",
                     self.describe(noresult) + "." + hint + " Result sizes and failures for these calls are unknown.",
                     len(noresult))

    def check_session_ids(self):
        nosess = [e for e in self.evs if not e.get("session")]
        if nosess:
            self.add("warning", "malformed", "Records with no session id", self.describe(nosess), len(nosess))

    def check_filters(self):
        """Searches whose result shows the connector ignored the filter. Reports the tool, time, total, and limit
        only, never the query, which may hold personal data. The same rules as the connector guard's live check
        (1.8.35): with the table's whole size known (a call with no filter, or a result that stated it), a result
        is flagged only when it comes close to that size; without it, a total far above the limit, or nearly the
        same total as a different query to the same table in the same agent run whose filter has no condition in
        common. Queries with no filter aren't checked."""
        searches = [p for p in self.post if not p.get("is_error") and set(words(split(p.get("tool"))[1])) & SEARCH_WORDS]
        if not searches:
            return "there were no searches"
        g = _guard if _guard is not None and hasattr(_guard, "related") else None
        by_id = {e["tool_use_id"]: e for e in self.events if e["event"] == "pre" and e.get("tool_use_id")}

        def call_of(p):
            call = by_id.get(p.get("tool_use_id")) if p.get("tool_use_id") else None
            if call is None:
                call = next((e for e in reversed(self.pre) if e.get("session") == p.get("session")
                             and e.get("tool") == p.get("tool") and e["_t"] <= p["_t"]), None)
            return call

        extra = (((self.guard or {}).get("filter_check") or {}).get("table_keys") or ()) \
            if isinstance((self.guard or {}).get("filter_check"), dict) else ()

        def shape(inp):
            if g:
                table, filt = g.table_of(inp, extra)
                return table, filt, bool(g.conditions(filt))
            filt = {k: v for k, v in inp.items() if k.lower() not in PAGING_KEYS}
            return "", filt, bool(filt)

        # Each record's agent run: Claude Code's agent_id, else the session and agent, a stop ending the run.
        gen, run_of = defaultdict(int), {}
        for e in self.events:
            k = (e.get("session"), e.get("agent_id") or "", e.get("agent") or "")
            if e["event"] == "stop" and not k[1]:
                gen[k] += 1
            elif e["event"] == "post":
                run_of[id(e)] = k + (0 if k[1] else gen[k],)
        # The tables' whole sizes over time, from calls with no filter and results that stated one.
        sizes = defaultdict(list)
        for e in self.events:
            if e["event"] != "post" or e.get("is_error"):
                continue
            call = by_id.get(e.get("tool_use_id")) if e.get("tool_use_id") else None
            inp = (call or {}).get("input") if isinstance((call or {}).get("input"), dict) else None
            table, _, filtered = shape(inp or {})
            whole = as_int(e.get("table_total"))
            if whole is None and inp is not None and not filtered:
                whole = as_int(e.get("result_total"))
            if whole is not None:
                sizes[(e.get("tool"), table)].append((e["_t"], whole))
        rows = []
        for p in searches:
            total = next((as_int(p.get(k)) for k in TOTAL_KEYS if as_int(p.get(k)) is not None), None)
            if total is None:
                continue
            call = call_of(p)
            inp = (call or {}).get("input") if isinstance((call or {}).get("input"), dict) else {}
            limit = as_int(p.get("result_limit"))
            if limit is None:
                limit = next((as_int(inp.get(k)) for k in LIMIT_KEYS if as_int(inp.get(k)) is not None), None)
            # A fingerprint of the query without its paging fields, kept in memory only.
            key = json.dumps({k: v for k, v in inp.items() if k.lower() not in PAGING_KEYS}, sort_keys=True, default=str)
            table, filt, filtered = shape(inp)
            base = next((w for t, w in reversed(sizes.get((p.get("tool"), table), [])) if t <= p["_t"]), None)
            rows.append({"p": p, "total": total, "limit": limit, "key": key, "table": table, "filt": filt,
                         "filtered": filtered, "base": base, "run": run_of.get(id(p))})
        if not rows:
            self.notes.append(f"Filter check: not checkable; the audit log has no result totals for the "
                              f"{len(searches)} search call{'s' if len(searches) != 1 else ''} in this window.")
            return "the log has no result totals"
        th = self.th
        flagged, seen = [], set()
        for r in rows:
            if not r["filtered"]:
                continue                       # no filter to ignore: this is how a table's size is learned
            total, limit, base = r["total"], r["limit"], r["base"]
            if base is not None and base >= th["filter_table_min"]:
                if total >= base * (1 - th["filter_table_pct"] / 100):
                    flagged.append((r["p"], total, limit, f"as many as the whole table, {base:,}"))
                    seen.add(id(r["p"]))
            elif total > th["filter_total_min"] and (limit is None or total > th["filter_limit_factor"] * limit):
                flagged.append((r["p"], total, limit, "total far above the limit" if limit else "total with no limit"))
                seen.add(id(r["p"]))
        groups = defaultdict(list)
        for r in rows:
            if r["filtered"] and r["base"] is None and r["total"] >= th["filter_same_min"]:
                groups[(r["p"].get("tool"), r["table"], r["run"])].append(r)
        for items in groups.values():
            for i, r in enumerate(items):
                twins = [o for o in items[:i] + items[i + 1:] if o["key"] != r["key"]
                         and abs(o["total"] - r["total"]) <= max(r["total"], o["total"]) * th["filter_same_pct"] / 100
                         and not (g and g.related(o["filt"], r["filt"]))]
                if twins and id(r["p"]) not in seen:
                    flagged.append((r["p"], r["total"], r["limit"], "same total as a different query"))
                    seen.add(id(r["p"]))
        if flagged:
            flagged.sort(key=lambda f: f[0]["_t"])
            parts = [f"{p.get('tool')} at {fmt(p['_t'])}: total {total:,}, limit {limit if limit is not None else 'none'}"
                     f" ({why})" for p, total, limit, why in flagged[:5]]
            more = f"; and {len(flagged) - 5} more" if len(flagged) > 5 else ""
            self.add("warning", "filter-ignored", "Searches that may have ignored their filter",
                     "; ".join(parts) + more + ". A total as big as the whole table, far above the limit, or the "
                     "same as a different query's usually means the connector dropped the filter and matched "
                     "everything; check the query and page with an explicit sort order.", len(flagged))
        unchecked = len(searches) - len(rows)
        if unchecked:
            self.notes.append(f"Filter check: {unchecked} search call{'s' if unchecked != 1 else ''} had no result "
                              "total, so they were not checkable.")

    def check_first_use(self):
        """Allowed connector calls to a tool name never seen before: not in any earlier log record, and not in
        the list earlier runs kept. Updates that list (tool -> the day it was first seen) for the next run."""
        known = dict(self.state.get("tools_seen") or {})
        history = {e.get("tool") for e in self.events if e["_t"] < self.start and e["event"] == "pre" and e["_server"]}
        baseline = bool(known) or len({e["_t"].astimezone().date() for e in self.events
                                       if e["_t"] < self.start}) >= self.th["min_baseline_days"]
        new, seen_now = [], {}
        for e in self.pre:
            tool = e.get("tool")
            if not e["_server"] or e.get("decision") != "allow" or not tool:
                continue
            if tool not in known and tool not in history and tool not in seen_now:
                new.append(e)
            seen_now.setdefault(tool, e)
        for e in self.events:
            if e["event"] == "pre" and e["_server"] and e.get("tool") and e.get("tool") not in known:
                known[e["tool"]] = e["_t"].astimezone().date().isoformat()
        self.state["tools_seen"] = dict(sorted(known.items()))
        if not baseline:
            if new:
                self.notes.append(f"First-use check: building its list of known tools ({len(known)} so far); "
                                  "a tool first called from now on will be flagged.")
            return "its list of known tools is still building"
        if new:
            self.add("warning", "first-use", "First call of a tool name never used before",
                     "; ".join(f"{e.get('tool')} by {e.get('agent')} at {fmt(e['_t'])}" for e in new[:8])
                     + (f"; and {len(new) - 8} more" if len(new) > 8 else "")
                     + ". A connector may have gained a tool, or an agent reached for one it never used: check "
                     "that the tool is what its name says before it's used again.", len(new))

    def check_live_filters(self):
        """Searches the connector guard flagged as they happened (filter_flag on the post record), and whether
        the agent then called the same tool again in the same session (a retry)."""
        flagged = [p for p in self.post if p.get("filter_flag")]
        if not flagged:
            return
        retried = 0
        for p in flagged:
            if any(e.get("session") == p.get("session") and (e.get("agent_id") or "") == (p.get("agent_id") or "")
                   and e.get("tool") == p.get("tool") and e["_t"] > p["_t"]
                   and e.get("decision") == "allow" for e in self.events if e["event"] == "pre"):
                retried += 1
        left = len(flagged) - retried
        self.add("info" if not left else "warning", "filter-live", "Searches flagged as they happened",
                 f"{len(flagged)} flagged by the connector guard ({', '.join(sorted({p.get('tool') for p in flagged}))}); "
                 f"{retried} retried with another query in the same agent run"
                 + (f", {left} not retried: their results may have been used unfiltered" if left else "") + ".",
                 len(flagged))

    def is_auth(self, e):
        for k in ("error", "error_type", "error_class", "status", "message", "reason"):
            v = e.get(k)
            if v is not None and AUTH.search(str(v)):
                return True
        return False

    def describe(self, items, by="tool"):
        c = Counter()
        for e in items:
            c[(e.get("agent") or "unknown") if by == "agent" else (e.get("tool") or "no tool")] += 1
        top = ", ".join(f"{k} x{n}" for k, n in c.most_common(5))
        more = f", and {len(c) - 5} more" if len(c) > 5 else ""
        return f"{len(items)} in all: {top}{more}"

    # ---- structural checks ---------------------------------------------------------------------
    def check_structure(self):
        if self.unread:
            self.add("warning", "structure", "Agent files that can't be read",
                     f"{', '.join(self.unread)}. Whether {'they hold' if len(self.unread) > 1 else 'it holds'} connector tools without the guard isn't known.", len(self.unread))
        if not self.agents:
            self.add("info", "structure", "No agent files found",
                     f"{os.path.join(self.kit, 'agents')} has no agents, so the structural checks didn't run.")
            return "no agent files were found"
        unguarded, direct, nostop, nofail, fanout = [], [], [], [], []
        for name, a in sorted(self.agents.items()):
            tools, dis = a["tools"], a["disallowed"]
            holds = any(t.startswith("mcp__") for t in tools) if tools is not None else \
                not any(t.startswith("mcp__") for t in dis)
            if holds and not a["pre"]:
                unguarded.append(name)
                refs = re.findall(r"memory/context/([\w-]+\.md)", a["body"])
                setup = " ".join(read_text(os.path.join(self.ctx, r)) or "" for r in set(refs))
                if self.servers and any(re.search(rf"\b{re.escape(s)}\b", setup, re.I) for s in self.servers):
                    direct.append(name)
            if a["pre"] and not a["stop"]:
                nostop.append(name)
            if a["pre"] and not a["fail"]:
                nofail.append(name)
            for t in ("Agent", "SendMessage"):
                if tools is not None:
                    unlimited = t in tools
                else:
                    unlimited = t not in dis and not any(x.startswith(t + "(") for x in dis)
                if unlimited:
                    fanout.append(name)
                    break
        if direct:
            self.add("info", "known-gap", "Unguarded agents whose setup names an approved connector",
                     f"{', '.join(direct)}. They hold connector tools without the guard and are the likeliest "
                     "to call one directly; those calls aren't checked or logged.", len(direct))
        rest = [n for n in unguarded if n not in direct]
        if rest:
            self.add("info", "known-gap", "Agents that hold connector tools without the guard hook",
                     f"{', '.join(rest)}. Nothing stops them calling a connector unlogged.", len(rest))
        if nostop:
            self.add("info", "known-gap", "Guarded agents with no Stop hook",
                     f"{', '.join(nostop)}. Their sessions never log a session end, so missing ends can't be "
                     "checked for them.", len(nostop))
        if nofail:
            self.add("info", "known-gap", "Guarded agents with no PostToolUseFailure hook",
                     f"{', '.join(nofail)}. Claude Code runs PostToolUse only for calls that succeed, so their "
                     "failed calls (auth errors, timeouts) leave no result record and show up as "
                     "'Allowed calls with no result record'. Add a PostToolUseFailure hook running "
                     "connector-guard fail.", len(nofail))
        if fanout:
            self.add("info", "known-gap", "Agents with unrestricted Agent or SendMessage",
                     f"{', '.join(fanout)}. They can start or message any agent, including ones that "
                     "hold connector tools.", len(fanout))
        if self.servers:
            settings = read_text(os.path.join(os.path.expanduser("~"), ".claude", "settings.json")) or ""
            if "connector-guard" not in settings:
                self.add("info", "known-gap", "Kit's own session isn't guarded",
                         "Kit, and any session outside the guarded agents, can call connectors without the guard, "
                         "so those calls aren't logged.")
        return f"{', '.join(self.unread)} can't be read" if self.unread else None
