#!/usr/bin/env python3
"""Build Kit's dashboard: ~/Claude/Agents/kit/dashboard.html (open it in any browser).

The page comes from an HTML template (see kit_template.py): your copy in
~/Claude/Agents/kit/templates/dashboard.html if it exists, else shared/templates/dashboard.html.
  python3 ~/Claude/Agents/kit/.install/shared/dashboard.py --template my.html    try another one

  python3 ~/Claude/Agents/kit/.install/shared/dashboard.py          rebuild
  python3 ~/Claude/Agents/kit/.install/shared/dashboard.py --open   rebuild and open

The scheduled runs and the todo command rebuild it; the page reloads itself every 5 minutes.
"""
import datetime as dt
import html
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit_template  # noqa: E402  (shared/kit_template.py)
import kit_save  # noqa: E402  (shared/kit_save.py: the one-step save)
import kit_queue  # noqa: E402  (shared/kit_queue.py)
import kit_settings  # noqa: E402  (shared/kit_settings.py: the Settings panel)
import kit_health  # noqa: E402  (shared/kit_health.py: the health score badge)
import kit_logs
import kit_day  # noqa: E402
try:
    import kit_calcache as kcal  # noqa: E402  (the calendar command's result, and the saved calendar)
except ImportError:  # an older install without it
    kcal = None

# strftime no-pad hour: glibc/BSD use %-I, the Windows CRT uses %#I.
HOUR = "%#I" if os.name == "nt" else "%-I"

HOME = pathlib.Path.home()
KIT = HOME / "Claude/Agents/kit"
OUT = KIT / "dashboard.html"
LOGS = KIT / ".install/logs"
NOW = dt.datetime.now()
TODAY = NOW.date()
e = html.escape


# Used only when no template is found: plain, but every section still shows.
FALLBACK = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="300">
<title>Kit</title><style>body{font:16px/1.5 system-ui,Arial,sans-serif;margin:1.5rem;max-width:70rem}
.banner{background:#7a0000;color:#fff;padding:.6rem 1rem}section{margin-top:1.5rem}</style></head>
<body><h1>Kit</h1>$health_badge<p><time datetime="$now_iso">$now_text</time> (built-in page: no template found)</p>
$audit_banner<div>$hero</div>$lane_you $lane_kit $lane_wait
<section><h2>Today</h2>$schedule</section><section><h2>Briefs</h2>$briefs</section>
<section><h2>Health</h2>$health_score<ul>$health_checks</ul><table><thead><tr><th></th>$runs_head</tr></thead><tbody>$runs_rows</tbody></table></section>
<section><h2>Sprint</h2>$sprint</section><section><h2>Reviews</h2>$reviews</section><section><h2>Desks</h2>$desks</section><section><h2>Reliability</h2>$reliability</section><section><h2>Recovery points</h2>$recovery</section><section><h2>Audit</h2>$audit</section><section><h2>Kit's staff</h2><ul>$staff</ul></section>
<section id="settings"><h2>Settings</h2>$settings</section>
</body></html>
"""


def owner():
    """The owner's lane: OWNER_NAME when QUEUE.md has a section by that name, otherwise the queue's own owner
    section, as `todo` finds it."""
    cfg = KIT / ".install/shared/morning/config"
    name = kit_queue.configured_owner(cfg.read_text(encoding="utf-8", errors="replace")) if cfg.exists() else None
    q = KIT / "QUEUE.md"
    lines = q.read_text(encoding="utf-8").splitlines() if q.exists() else []
    return kit_queue.owner_section(lines, name) or name or "You"


def parse_queue():
    lanes, current, item = {}, None, None
    path = KIT / "QUEUE.md"
    for ln in (path.read_text(encoding="utf-8").splitlines() if path.exists() else []):
        if ln.startswith("## "):
            current, item = ln[3:].strip(), None
            lanes[current] = []
        elif current and ln.startswith("- [ ]"):
            m = re.match(r"- \[ \] \*\*(.+?)\*\*(.*)", ln)
            title, rest = (m.group(1), m.group(2)) if m else (ln[6:], "")
            due = re.search(r"due (\d{2}-\w{3}-\d{4})", rest)
            added = re.search(r"added (\d{2}-\w{3}-\d{4})", rest)
            wait = re.search(r"waiting on ([^,(]+)", rest, re.I)
            item = {"title": title, "detail": [], "rest": rest.strip(" :"),
                    "due": dt.datetime.strptime(due.group(1), "%d-%b-%Y").date() if due else None,
                    "added": added.group(1) if added else "",
                    "wait": wait.group(1).strip() if wait else ""}
            lanes[current].append(item)
        elif current and item and ln.startswith("  - "):
            item["detail"].append(ln.strip()[2:])
        elif not ln.startswith("  "):
            item = None
    return lanes


def due_tag(d):
    if not d:
        return ""
    days = (d - TODAY).days
    if days < 0:
        return f'<span class="tag late">Overdue {abs(days)} day{"s" if days != -1 else ""}</span>'
    if days == 0:
        return '<span class="tag soon">Due today</span>'
    if days <= 3:
        return f'<span class="tag soon">Due {d:%a %d-%b}</span>'
    return f'<span class="tag">Due {d:%a %d-%b}</span>'


def strip(item):
    meta = due_tag(item["due"])
    if item["wait"]:
        meta += f'<span class="tag">Waiting on {e(item["wait"])}</span>'
    if item["added"]:
        meta += f'<span class="added">Added {e(item["added"])}</span>'
    detail = "".join(f"<li>{e(d)}</li>" for d in item["detail"])
    return (f'<li class="strip"><p class="strip-title">{e(item["title"])}</p>'
            f'<div class="meta">{meta}</div>{f"<ul class=detail>{detail}</ul>" if detail else ""}</li>')


def lane(name, css, items, empty):
    body = "".join(strip(i) for i in items) or f'<li class="empty">{e(empty)}</li>'
    return (f'<section class="lane {css}" aria-labelledby="lane-{css}">'
            f'<h2 id="lane-{css}">{e(name)} <span class="count">{len(items)}</span></h2>'
            f'<ul class="strips">{body}</ul></section>')


def health():
    try:
        r = subprocess.run([sys.executable, str(KIT / ".install/shared/doctor.py")],
                           capture_output=True, text=True, timeout=60)
        rows = []
        for ln in r.stdout.splitlines():
            m = re.match(r"\s+(ok|warn|FAIL)\s+([^:]+):\s*(.*)", ln)
            if m:
                rows.append((m.group(1).lower(), m.group(2), m.group(3)))
        return rows or [("fail", "Health check", f"gave no answer (it ended {r.returncode})")]
    except Exception as ex:  # noqa: BLE001
        return [("fail", "Health check", f"couldn't run: {ex}")]


def runs():
    grid = {}
    for back in range(6, -1, -1):
        day = TODAY - dt.timedelta(days=back)
        grid[day] = {}
        log = LOGS / f"{day:%Y-%m-%d}.log"
        if not log.exists():
            continue
        mode = None
        for ln in log.read_text(errors="ignore", encoding="utf-8").splitlines():
            m = re.match(r"== .* start (\w+)?\s*(\[Test\])?", ln)
            if m:
                mode = None if m.group(2) else (m.group(1) or "morning")
                if mode:
                    grid[day][mode] = "ran"
            elif mode and (ln.startswith("== texted") or ln.startswith("== delivered")):
                grid[day][mode] = "texted"
            elif mode and (ln.startswith("== text failed") or ln.startswith("== sent failure")
                          or ln.startswith("== delivery failed")):
                grid[day][mode] = "failed"
            elif mode and ln.startswith("== market closed"):
                grid[day][mode] = "closed"
    return grid


def none_today():
    """A line when the morning brief isn't here on a day that has one, or "" (1.10.2: the older texts showed, and nothing said today's was missing)."""
    text, cfg = KIT / "briefs/latest-text.txt", KIT / ".install/shared/morning/config"
    days = re.search(r'(?m)^\s*SKIP_DAYS="?([\d ]*)', cfg.read_text(errors="replace", encoding="utf-8")) if cfg.exists() else None
    if ((KIT / "briefs" / f"{TODAY:%Y-%m-%d}.md").exists() or str(TODAY.isoweekday()) in (days.group(1).split() if days else [])
            or text.exists() and dt.date.fromtimestamp(text.stat().st_mtime) >= TODAY):
        return ""
    why = {"failed": " The morning run ended without one: see today's log.", "ran": " The morning run began and hasn't delivered one."}
    return f'<p class="empty">No brief yet today.{why.get(runs()[TODAY].get("morning"), "")} What\'s below is from before today.</p>'


def brief_text():
    parts = []
    for name, label in (("latest-text.txt", "Morning"), ("open-text.txt", "After the open"),
                        ("weekly-text.txt", "Weekly review")):
        p = KIT / "briefs" / name
        if p.exists() and dt.date.fromtimestamp(p.stat().st_mtime) >= TODAY - dt.timedelta(days=6):
            when = dt.datetime.fromtimestamp(p.stat().st_mtime)
            parts.append(f'<article class="brief"><h3>{label} <span class="when">{when:%a %d-%b %H:%M}</span></h3>'
                         f'<pre>{e(p.read_text(encoding="utf-8").strip())}</pre></article>')
    full = KIT / "briefs" / f"{TODAY:%Y-%m-%d}.md"
    link = f'<p class="full"><a href="briefs/{full.name}">Open today\'s full brief</a></p>' if full.exists() else ""
    return (none_today() + "".join(parts) + link if parts or link else "") or '<p class="empty">No brief yet today. The next one runs at 7:45 on weekdays.</p>'


def calendar_cmd():
    """The calendar command for the Today panel: CALENDAR_JSON_CMD from the run settings (any command
    that prints today's events as a JSON list), else kitcal (macOS ~/.local/bin/kitcal; on Windows the
    installer's kitcal.cmd). Quoted words keep their spaces, and Windows paths keep their backslashes."""
    import shlex
    import shutil
    cfg = KIT / ".install/shared/morning/config"
    if cfg.exists():
        m = re.search(r'^CALENDAR_JSON_CMD="([^"]+)"', cfg.read_text(errors="ignore", encoding="utf-8"), re.M)
        if m:
            try:
                if os.name == "nt":
                    words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w
                             for w in shlex.split(m.group(1), posix=False)]
                else:
                    words = shlex.split(m.group(1))
            except ValueError:
                words = m.group(1).split()
            words = [os.path.expanduser(w) for w in words]
            if os.name == "nt" and words and not os.path.dirname(words[0]):
                words[0] = shutil.which(words[0]) or words[0]    # kitcal -> kitcal.cmd, through PATHEXT
            return words
    exe = str(HOME / ".local/bin/kitcal")
    if os.name == "nt":
        shim = KIT / ".install/platform/windows/bin/kitcal.cmd"
        exe = shutil.which("kitcal") or (str(shim) if shim.exists() else "kitcal")
    return [exe, "events", "--from", "today", "--to", "today"]


def when_of(stamp):
    """Parse an event time written as 'YYYY-MM-DD HH:MM' or ISO 8601."""
    stamp = stamp.replace("T", " ")[:16]
    return dt.datetime.strptime(stamp, "%Y-%m-%d %H:%M")


def schedule():
    """The Today panel. A calendar command that fails (exits non-zero, prints nothing, or prints something that
    isn't a list) is never shown as an empty day: the saved copy (kit-calcache) is shown with its age, or the panel
    says the calendar is unavailable and why (1.8.27)."""
    label = ""
    try:
        if kcal is not None:
            state, got = kcal.run_calendar(calendar_cmd(), timeout=90)
        else:   # an older install without kit_calcache: as before, but a failed command still isn't an empty day
            r = subprocess.run(calendar_cmd(), capture_output=True, text=True, timeout=90)
            got = json.loads(r.stdout) if r.returncode == 0 and (r.stdout or "").strip() else None
            state = "failed" if not isinstance(got, list) else ("events" if got else "empty")
            got = got if isinstance(got, list) else "the calendar command failed"
    except Exception as ex:  # noqa: BLE001
        state, got = "failed", f"the calendar command didn't run ({type(ex).__name__})"
    if state == "failed":
        why = got
        evs, label, kind = kcal.lookup(KIT, kit_day.today()) if kcal is not None else ([], "", None)
        if kind is None:
            return (f'<p class="empty">Calendar unavailable: {e(why)}. Check the calendar command (CALENDAR_JSON_CMD '
                    'in the run settings, or kitcal) and that the calendar app is running.</p>')
        if not evs:
            return f'<p class="empty">The calendar didn\'t answer: {e(label)}. Nothing on it today.</p>'
        got = evs
    elif state == "empty":
        return '<p class="empty">Nothing on the calendar today.</p>'
    evs = got
    rows = []
    for ev in evs:
        if ev.get("all_day"):
            when = "All day"
        else:
            try:
                a, b = when_of(ev["start"]), when_of(ev["end"])
                when = f"{a.strftime(HOUR + ':%M')}–{b.strftime(HOUR + ':%M %p')}"
            except (KeyError, ValueError, AttributeError, TypeError):      # one odd time doesn't stop the page (1.10): it's shown as it came
                when = str(ev.get("start") or "time not given")
        cal = ev.get("calendar", "").split("|")[0]
        rows.append(f'<li><time>{e(when)}</time> {e(ev.get("title") or ev.get("subject", ""))} <span class="cal">{e(cal)}</span></li>')
    note = f'<p class="empty">The calendar didn\'t answer: {e(label)}.</p>' if label else ""
    return note + '<ul class="sched">' + "".join(rows) + "</ul>"


def staff():
    rows = []
    for f in sorted((KIT / "agents").glob("*.md")):
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:                       # one file that can't be read doesn't stop the page (1.10)
            kit_logs.note()
            continue
        m = re.search(r"description:\s*>-?\s*\n((?:\s+.+\n)+)", t)
        desc = " ".join(m.group(1).split()) if m else ""
        first = desc.split(". ")[0].rstrip(".") + "." if desc else ""
        rows.append(f'<li><span class="agent">{e(f.stem.replace("-", " "))}</span> {e(first)}</li>')
    return "".join(rows) or '<li class="empty">No staff yet.</li>'


def connector_banner():
    """The connector-outage banner, from briefs/connectors-alerts.json (written by the morning run's
    connector_health.py when a connector fails CONNECTOR_FAIL_STREAK mornings running; cleared when it
    passes again)."""
    path = KIT / "briefs" / "connectors-alerts.json"
    try:
        alerts = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    except Exception:  # noqa: BLE001
        kit_logs.note()
        return ""
    if not isinstance(alerts, dict) or not alerts:
        return ""
    parts = []
    for name, a in sorted(alerts.items()):
        a = a if isinstance(a, dict) else {}
        since = a.get("since", "?")
        try:
            since = dt.date.fromisoformat(since).strftime("%d-%b")
        except (TypeError, ValueError):
            pass
        parts.append(f"{name} (failing since {since}, {a.get('streak', '?')} mornings running"
                     + (f": {a['reason']}" if a.get("reason") else "") + ")")
    return (f'<div class="banner" role="alert"><strong>Connector outage</strong> {e("; ".join(parts))}. '
            'It\'s on your list; run kit-connect test to check. The alert clears when the morning check '
            'passes again.</div>')


def alerts_banner():
    """The run and cost banners, from briefs/alerts.json (written by run_alerts.py at the end of each
    scheduled run, and by kit-alerts check): one red banner for failing or overdue scheduled runs, one
    for cost, one each for the monitors (agent drift, library freshness, items waiting too long,
    connector-guard integrity), and a generic one for any other monitor kind. Each alert clears itself (next success, projection back under, a new month, or back in sync)."""
    path = KIT / "briefs" / "alerts.json"
    try:
        alerts = (json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}).get("alerts") or {}
    except Exception:  # noqa: BLE001
        kit_logs.note()
        return ""
    if not isinstance(alerts, dict):
        return ""
    runs, costs, drift, library, waiting, guard, other = [], [], [], [], [], [], []
    for _key, a in sorted(alerts.items()):
        if not isinstance(a, dict):
            continue
        if a.get("kind") == "run":
            runs.append(f"{a.get('mode', '?')}: {a.get('reason', '')}")
        elif a.get("kind") == "cost":
            costs.append(f"{a.get('level', '?')}: {a.get('reason', '')}")
        elif a.get("kind") == "drift":
            drift.append(a.get("reason", ""))
        elif a.get("kind") == "library":
            library.append(a.get("reason", ""))
        elif a.get("kind") == "waiting":
            what = "decision" if a.get("type") == "decision" else "waiting on others"
            waiting.append(f"{a.get('item', '?')} ({what}, {a.get('days', '?')} days"
                           + (f"; draft {a['draft']}" if a.get("draft") else "")
                           + (f"; {a['file']}" if a.get("file") else "") + ")")
        elif a.get("kind") == "guard":
            guard.append(a.get("reason", ""))
        elif a.get("kind") and a.get("reason"):
            other.append((str(a.get("kind")), a.get("reason", "")))
    out = ""
    if runs:
        out += (f'<div class="banner" role="alert"><strong>Scheduled run</strong> {e("; ".join(runs))}. '
                "It's on your list; see kit-reliability. The alert clears after the next successful run.</div>")
    if costs:
        out += (f'<div class="banner" role="alert"><strong>Cost</strong> {e("; ".join(costs))}. '
                "It's on your list; see kit-cost. The alert clears when the spend is back under, or when the "
                "month ends.</div>")
    if drift:
        out += (f'<div class="banner" role="alert"><strong>Agent drift</strong> {e("; ".join(drift))}. '
                "Compare with kit-alerts drift --diff &lt;agent&gt;; nothing is overwritten automatically. The "
                "alert clears when the copies match.</div>")
    if library:
        out += (f'<div class="banner" role="alert"><strong>Library</strong> {e("; ".join(library))}. '
                "The indexes are never edited automatically; the alert clears when they match the folders.</div>")
    if waiting:
        out += (f'<div class="banner" role="alert"><strong>Waiting too long</strong> {e("; ".join(waiting))}. '
                "Follow-up drafts are never sent. The alert clears when the item is checked off or updated.</div>")
    if guard:
        out += (f'<div class="banner" role="alert"><strong>Connector guard</strong> {e("; ".join(guard))}. '
                "Connector calls may be unguarded or unlogged until it's fixed. It's on your list; see kit-alerts "
                "check --only guard. The alert clears when every guard check passes.</div>")
    for kind, reason in other:     # a monitor kind this page doesn't know yet
        out += (f'<div class="banner" role="alert"><strong>{e(kind.capitalize())}</strong> {e(reason)}. '
                "See kit-alerts.</div>")
    return out


def cost_stop_alert_open():
    try:
        alerts = json.loads((KIT / "briefs" / "alerts.json").read_text(encoding="utf-8-sig")).get("alerts") or {}
        return any(isinstance(a, dict) and a.get("kind") == "cost" and a.get("level") == "stop"
                   for a in alerts.values())
    except Exception:  # noqa: BLE001
        kit_logs.note()
        return False


def outlook_banner():
    """A banner when today's Outlook check (kit-outlook, briefs/outlook.txt) found Outlook open but hung."""
    try:
        parts = (KIT / "briefs/outlook.txt").read_text(errors="ignore", encoding="utf-8").strip().split(" ", 3)
    except OSError:
        return ""
    if len(parts) < 4 or parts[1] != kit_day.today().isoformat() or parts[0] not in ("hung", "not-responding"):
        return ""
    return (f'<div class="banner" role="alert"><strong>Outlook is hung</strong> {e(parts[3])} Calendar and mail in '
            "today's brief are stale or from Kit's saved copy.</div>")


def state_banners():
    """Banners for a paused Kit (kit-pause), active legal holds (kit-retention), connector outages
    (connector_health.py), failing scheduled runs and cost alerts (run_alerts.py), and the budget's
    stop level (kit-cost; left out when a cost alert already says so)."""
    out = ""
    marker = KIT / ".install/PAUSED"
    if marker.exists():
        why = (marker.read_text(errors="ignore", encoding="utf-8").splitlines() or ["no reason given"])[0]
        out += (f'<div class="banner" role="alert"><strong>Kit is paused</strong> {e(why)}. Scheduled runs and '
                'connector calls are stopped; run kit-pause resume to restart.</div>')
    holds_file = KIT / "memory/context/legal-holds.json"
    try:
        holds = json.loads(holds_file.read_text(encoding="utf-8-sig")) if holds_file.exists() else {}
    except Exception:  # noqa: BLE001
        kit_logs.note()
        holds = {"(unreadable holds file)": {}}
    if holds:
        names = ", ".join(f"{p} (since {h.get('since', '?')})" if isinstance(h, dict) else p
                          for p, h in sorted(holds.items()))
        out += (f'<div class="banner" role="alert"><strong>Legal hold</strong> {e(names)}. Nothing in these '
                'projects may be deleted, moved, or rewritten.</div>')
    out += connector_banner()
    out += outlook_banner()
    out += alerts_banner()
    limited = kit_health.usage_limit(KIT)
    if limited:
        out += (f'<div class="banner" role="alert"><strong>Usage limit</strong> {e(limited)}. Scheduled runs stand '
                'down until then; the morning brief is written without a model call.</div>')
    tool = KIT / ".install/shared/bin/kit-cost"
    try:
        if cost_stop_alert_open() or not tool.is_file():
            return out
        r = subprocess.run([sys.executable, str(tool), "check", "--json"], capture_output=True, text=True, timeout=30)
        st = json.loads(r.stdout) if r.stdout.strip() else {}
        if st.get("level") not in ("ok", "warn", "stop"):
            raise ValueError(f"no answer from kit-cost (it ended {r.returncode})")
        if st["level"] == "stop":
            out += (f'<div class="banner" role="alert"><strong>Budget</strong> {e(str(st.get("pct_used")))}% of this '
                    "month's budget for scheduled runs is used; only the essential runs go ahead (kit-cost).</div>")
    except Exception:  # noqa: BLE001
        kit_logs.note()
        out += ('<div class="banner" role="alert"><strong>Budget</strong> It couldn\'t be checked: no answer came from kit-cost. '
                'Scheduled runs go ahead without its limit until it does; run kit-cost check to see why.</div>')
    return out


def audit():
    """The banner and the Audit panel, from briefs/audit-status.json (written by kit-audit)."""
    path = KIT / "briefs" / "audit-status.json"
    try:
        st = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:  # noqa: BLE001
        kit_logs.note()
        return "", '<p class="empty">No audit status yet. The morning run writes it with kit-audit --daily.</p>'
    sev_class = {"critical": "fail", "warning": "warn", "info": "ok"}

    def when(r):
        try:
            return dt.datetime.fromisoformat(r["generated"]).strftime("%a %d-%b %H:%M")
        except Exception:  # noqa: BLE001
            kit_logs.note()
            return ""

    def findings(r, info=False):
        rows = [f for f in r.get("findings", []) if info or f.get("severity") != "info"]
        return "".join(
            f'<li class="check {sev_class.get(f.get("severity"), "warn")}">'
            f'<span class="light" aria-label="{e(f.get("severity", ""))}"></span>'
            f'<span class="cname">{e(f.get("severity", "").capitalize())}: {e(f.get("title", ""))}</span>'
            f'<span class="cdetail">{e(f.get("detail", ""))}</span></li>' for f in rows)

    banner = ""
    if st.get("open_issue"):
        sc = st.get("severity_counts", {})
        top = next((f for f in st.get("findings", []) if f.get("severity") in ("critical", "warning")), {})
        banner = (f'<div class="banner" role="alert"><strong>Audit issue</strong> '
                  f'{sc.get("critical", 0)} critical, {sc.get("warning", 0)} warning: {e(top.get("title", ""))}. '
                  f'See the Audit panel and briefs/audit.txt.</div>')
    parts = []
    daily, weekly = st.get("daily"), st.get("weekly")
    if daily:
        sc, c = daily.get("severity_counts", {}), daily.get("counts", {})
        issues = findings(daily)
        parts.append(f'<article class="brief"><h3>Daily <span class="when">{when(daily)}</span></h3>'
                     f'<p>{sc.get("critical", 0)} critical, {sc.get("warning", 0)} warning, {sc.get("info", 0)} info. '
                     f'{c.get("calls", 0)} calls, {c.get("denied", 0)} denied, {c.get("failures", 0)} failed.</p>'
                     + (f'<ul class="checks">{issues}</ul>' if issues else '<p class="empty">No audit issues.</p>')
                     + '</article>')
    if weekly:
        txt = weekly.get("text", "")
        m = re.search(r"^Weekly audit summary.*?(?=\n\n|\Z)", txt, re.M | re.S)
        parts.append(f'<article class="brief"><h3>Weekly <span class="when">{when(weekly)}</span></h3>'
                     f'<pre>{e(m.group(0) if m else txt.strip())}</pre></article>')
    head = KIT / "briefs" / "audit-weekly.md"
    if head.exists():
        lines = [ln for ln in head.read_text(encoding="utf-8").splitlines() if ln.strip()][:8]
        parts.append(f'<article class="brief"><h3>Auditor\'s headline <span class="when">'
                     f'{dt.datetime.fromtimestamp(head.stat().st_mtime):%a %d-%b}</span></h3>'
                     f'<pre>{e(chr(10).join(lines))}</pre>'
                     f'<p class="full"><a href="briefs/audit-weekly.md">Open the weekly audit</a></p></article>')
    return banner, "".join(parts) or '<p class="empty">No audit status yet.</p>'


def burndown_svg(sp, total, hist):
    """Ideal line from all points at the start to none at the end, and the remaining points on
    each day a snapshot was saved."""
    days = max((sp["end"] - sp["start"]).days, 1)
    w, h, pad = 300, 110, 22
    def xy(day, pts):
        x = pad + (w - 2 * pad) * min(max(day, 0), days) / days
        y = pad / 2 + (h - pad * 1.5) * (1 - (pts / total if total else 0))
        return f"{x:.1f},{y:.1f}"
    actual = []
    for d, rem in sorted(hist.items()):
        day = (dt.datetime.strptime(d, "%Y-%m-%d").date() - sp["start"]).days
        if 0 <= day <= days:
            actual.append(xy(day, rem))
    pts = " ".join(actual)
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="Burndown: points left each day against the ideal line">'
            f'<line x1="{pad}" y1="{h - pad}" x2="{w - pad}" y2="{h - pad}" stroke="currentColor" stroke-opacity=".3"/>'
            f'<polyline points="{xy(0, total)} {xy(days, 0)}" fill="none" stroke="currentColor" '
            f'stroke-dasharray="4 3" stroke-opacity=".5"/>'
            + (f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="2.5"/>' if pts else "")
            + f'<text x="{pad}" y="{h - 4}" font-size="10" fill="currentColor">{sp["start"]:%d-%b}</text>'
            f'<text x="{w - pad}" y="{h - 4}" font-size="10" fill="currentColor" text-anchor="end">'
            f'{sp["end"]:%d-%b}</text></svg>')


def reliability_panel():
    """Run reliability for the last 7 days, from kit-reliability (read-only)."""
    try:
        import kit_reliability as kr_mod          # kit-reliability's working parts, from their own module (1.9.8)
    except ImportError:
        return '<p class="empty">kit-reliability isn\'t installed.</p>'
    try:
        rep = kr_mod.analyse()
    except Exception as ex:  # noqa: BLE001
        return f'<p class="empty">Reliability couldn\'t be read: {e(str(ex)[:120])}</p>'
    w = rep["windows"]["7"]
    rows = ""
    for mode, s in sorted(w.items()):
        rate = s["success_rate"]
        rate_text = "-" if rate is None else f"{rate:g}%"
        late = " late" if rate is not None and rate < 90 else ""
        rows += (f'<li class="strip"><p class="strip-title">{e(mode)}</p><div class="meta">'
                 f'<span class="tag{late}">{rate_text} of {s["runs"]}</span>'
                 f'<span class="tag">median {e(kr_mod.fmt_secs(s["median_seconds"]))}</span></div></li>')
    rows = rows or '<li class="empty">No scheduled runs in the last 7 days.</li>'
    alerts = "".join(f"<li>{e(a)}</li>" for a in rep["alerts"])
    return (f'<ul class="strips">{rows}</ul>'
            + (f'<p class="meta">Alerts:</p><ul>{alerts}</ul>' if alerts else '<p class="meta">No reliability alerts.</p>'))


def _ago(when):
    days = (NOW - when).days
    if when.date() == TODAY:
        return "today"
    if days <= 1 and when.date() == TODAY - dt.timedelta(days=1):
        return "yesterday"
    return f"{max(days, 1)} days ago"


def _stamp(s):
    try:
        return dt.datetime.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def recovery_panel():
    """Recovery points (1.8.31): when the newest backup was made, when it was last checked, and when a copy of it
    left this computer, from kit-backup's .install/logs/backup-status.json and the off-computer copier's
    backup-offsite.json (read-only; never a file's contents). A date older than two days is marked late."""
    def load(name):
        try:
            d = json.loads((LOGS / name).read_text(encoding="utf-8-sig"))
            return d if isinstance(d, dict) else {}
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            return {"unreadable": True}

    def strip(title, tag, detail, late=False):
        return (f'<li class="strip"><p class="strip-title">{e(title)}</p><div class="meta">'
                f'<span class="tag{" late" if late else ""}">{e(tag)}</span>'
                + (f'<span class="tag">{e(detail)}</span>' if detail else "") + "</div></li>")

    st, off = load("backup-status.json"), load("backup-offsite.json")
    rows = []
    if st is None:
        rows.append(strip("Backup made", "none noted yet", "kit-backup makes one and notes it here", True))
    elif st.get("unreadable"):
        rows.append(strip("Backup made", "its status file can't be read", ".install/logs/backup-status.json", True))
    else:
        made = _stamp(st.get("made"))
        rows.append(strip("Backup made", f"{made:%a %d-%b %H:%M}, {_ago(made)}" if made else "unknown",
                          st.get("newest", ""), not made or (NOW - made).days > 2))
        checked = _stamp(st.get("checked"))
        if checked and st.get("ok"):
            rows.append(strip("Checked", f"{checked:%a %d-%b %H:%M}, {_ago(checked)}", "every file's checksum, and "
                              "the history restores", (NOW - checked).days > 2))
        elif checked:
            n = st.get("problems") or 0
            rows.append(strip("Checked", f"{checked:%a %d-%b %H:%M}: {n} problem{'s' if n != 1 else ''}",
                              "kit-backup verify for the detail", True))
        else:
            rows.append(strip("Checked", "not yet", "kit-backup verify", True))
        reh = st.get("rehearsal") if isinstance(st.get("rehearsal"), dict) else None   # 1.8.42
        at = _stamp(reh.get("at")) if reh else None
        if reh and at and reh.get("ok"):
            rows.append(strip("Restore rehearsed", f"{at:%a %d-%b %H:%M}, {_ago(at)}",
                              f"{reh.get('archive', '')} came back cleanly in a throwaway folder: "
                              f"{reh.get('files', 0):,} files, {reh.get('ledgers', 0)} ledgers",
                              (NOW - at).days > 45))
        elif reh and at:
            rows.append(strip("Restore rehearsed", f"{at:%a %d-%b %H:%M}: it FAILED",
                              "; ".join(reh.get("problems") or []) or "kit-backup rehearse for the detail", True))
        else:
            rows.append(strip("Restore rehearsed", "not yet", "kit-backup rehearse", False))
    if off is None:
        rows.append(strip("Off this computer", "no copies set up", "a lost or broken computer takes the backups "
                          "with it", True))
    elif off.get("unreadable"):
        rows.append(strip("Off this computer", "its status file can't be read", ".install/logs/backup-offsite.json",
                          True))
    else:
        label = str(off.get("label") or "Off this computer")
        title = f"Reached {label}" if off.get("label") else label
        arrived, ran = _stamp(off.get("newest_arrived")), _stamp(off.get("last_ok"))
        newest_local = (st or {}).get("newest") if isinstance(st, dict) else None
        behind = bool(newest_local and off.get("newest") and off.get("newest") != newest_local)
        when = arrived or ran
        tag = (f"{when:%a %d-%b %H:%M}, {_ago(when)}" if arrived else
               f"by {when:%a %d-%b %H:%M}, {_ago(when)}" if when else "unknown")
        detail = (f"the newest backup isn't there yet; the newest copy is {off.get('newest')}" if behind
                  else str(off.get("newest") or ""))
        verified = off.get("verified")
        if verified:
            detail += f"; a copy was last checked against its original on {verified}"
        failed = _stamp(off.get("failed_at"))
        if failed and off.get("last_error") and (not ran or failed > ran):   # 1.8.32: the last try failed
            detail = f"the last try failed {failed:%a %d-%b %H:%M}: {off.get('last_error')}" + (
                f"; {detail}" if detail else "")
        rows.append(strip(title, tag, detail, behind or not when or (NOW - when).days > 2
                          or bool(failed and off.get("last_error") and (not ran or failed > ran))))
    return f'<ul class="strips">{"".join(rows)}</ul>'


def sprint_panel():
    """The Sprint panel; also saves today's points-left snapshot for the burndown."""
    path = KIT / "QUEUE.md"
    sp = kit_queue.sprint(path.read_text(encoding="utf-8").splitlines()) if path.exists() else None
    if not sp or not sp["name"]:
        carry = (f'<p class="meta">Carried over: {e("; ".join(c["title"] for c in sp["carry"]))}</p>'
                 if sp and sp["carry"] else "")
        return ('<p class="empty">No sprint running. Start one with '
                '<code>todo sprint start &lt;name&gt; &lt;start&gt; &lt;end&gt;</code>.</p>' + carry)
    total, done_pts = kit_queue.sprint_points(sp)
    hist_file = KIT / ".install/cache/sprint-history.json"
    try:
        hist_all = json.loads(hist_file.read_text(encoding="utf-8-sig"))
        kept = isinstance(hist_all, dict)
    except FileNotFoundError:
        hist_all, kept = {}, True
    except (OSError, ValueError):
        hist_all, kept = {}, False
    if not kept:                              # a damaged history is left as it is, not started over with one day in it (1.10)
        print(f"dashboard: {hist_file.name} can't be read, so today's points weren't added to it", file=sys.stderr)
        hist_all = {}
    key = f'{sp["name"]}|{sp["start"]:%Y-%m-%d}'
    hist = hist_all.setdefault(key, {})
    if sp["start"] <= TODAY <= sp["end"] + dt.timedelta(days=1):
        hist[f"{TODAY:%Y-%m-%d}"] = total - done_pts
        try:
            hist_file.parent.mkdir(parents=True, exist_ok=True)
            if kept:
                kit_save.text(hist_file, json.dumps(hist_all, indent=1))       # read above and saved again: one step (1.9.9)
        except OSError as ex:
            print(f"dashboard: today's points weren't added to {hist_file.name} ({ex.strerror or type(ex).__name__})", file=sys.stderr)
    left = (sp["end"] - TODAY).days
    days_text = (f"{left} day{'s' if left != 1 else ''} left" if left > 0 else
                 "ends today" if left == 0 else f"ended {abs(left)} day{'s' if left != -1 else ''} ago")
    by = {}
    for it in sp["items"]:
        st = "done" if it["done"] else it["status"]
        by.setdefault(st, []).append(it)
    rows = "".join(
        f'<li class="strip"><p class="strip-title">{"&#10003; " if it["done"] else ""}{e(it["title"])}</p>'
        f'<div class="meta"><span class="tag">{e(it["size"])}</span>'
        f'<span class="tag{" late" if it["status"] == "blocked" else ""}">{e("done" if it["done"] else it["status"])}</span></div></li>'
        for it in sp["items"]) or '<li class="empty">No items yet. Add one with <code>todo sprint add</code>.</li>'
    counts = ", ".join(f"{len(v)} {k}" for k, v in sorted(by.items()))
    return (f'<p class="next-label">Sprint {e(sp["name"])}</p>'
            f'<p class="meta">{sp["start"]:%d-%b} to {sp["end"]:%d-%b-%Y} &middot; {days_text} &middot; '
            f'{done_pts}/{total} points done' + (f" &middot; {e(counts)}" if counts else "") + '</p>'
            + burndown_svg(sp, total, hist) + f'<ul class="strips">{rows}</ul>')


def health_score():
    """(badge, Health panel lines, score dict): the one-number health score (shared/kit_health.py), kept as today's
    point on the trend, with the last 30 days drawn under it (1.8.23)."""
    try:
        res = kit_health.score(KIT, TODAY)
        kit_health.record(res, KIT, TODAY)
        trend = kit_health.trend_html(kit_health.trend(KIT, 30, TODAY))
        return kit_health.badge(res), kit_health.panel(res) + trend, res
    except Exception as ex:  # noqa: BLE001  (the score must never stop the page)
        return "", f'<p class="empty">Health score couldn\'t be worked out: {e(str(ex)[:120])}</p>', None


def add_badge(page, badge):
    """A template from before the health badge has no $health_badge: put it just after the page's first heading."""
    i = page.find("</h1>")
    return page[:i + 5] + badge + page[i + 5:] if i >= 0 and badge else page


def reviews_panel():
    """The Reviews panel: each project with review notes, its readiness for the review board, and links to the
    notes and decisions (kit-review-loop status). Run the loop from kit-settings ui's Review loop section."""
    import importlib.machinery, importlib.util
    path = KIT / ".install/shared/bin/kit-review-loop"
    if not path.exists():
        path = pathlib.Path(__file__).resolve().parent / "bin/kit-review-loop"
    if not path.exists():
        return '<p class="empty">kit-review-loop isn\'t installed.</p>'
    try:
        loader = importlib.machinery.SourceFileLoader("kit_review_loop_dash", str(path))
        spec = importlib.util.spec_from_loader("kit_review_loop_dash", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        projects = mod.status_all(limit=8)
    except Exception as ex:  # noqa: BLE001
        return f'<p class="empty">Reviews couldn\'t be read: {e(str(ex)[:120])}</p>'
    if not projects:
        return ('<p class="empty">No review notes yet. Start a review loop from <code>kit-settings ui</code> '
                '(Review loop), or run <code>kit-review-loop run PROJECT DRAFT</code>.</p>')
    rows = ""
    for p in projects:
        sc = p["score"]
        cls = "" if sc["verdict"] == "ready" else " soon" if sc["verdict"] == "almost" else " late"
        links = " ".join(f'<a href="{e(pathlib.Path(n["path"]).as_uri())}">{e(n["label"])}</a>' for n in p["links"])
        rows += (f'<li class="strip"><p class="strip-title">{e(p["project"])}</p><div class="meta">'
                 f'<span class="tag{cls}">{e(sc["headline"])}</span>'
                 f'<span class="added">last review {e(p["last"])}</span></div>'
                 + (f'<ul class="detail"><li>{links}</li></ul>' if links else "") + "</li>")
    return (f'<ul class="strips">{rows}</ul><p class="meta">Run the loop in one click from <code>kit-settings ui</code> '
            '(Review loop); <code>kit-review-loop score PROJECT</code> explains a score.</p>')


def desks_panel():
    """The Desks panel (1.8.23): replies you owe (kit-heatmap), meeting actions likely done or open (kit-closure),
    flagged platforms and the documents on them (kit-depradar), timeline checks (kit-timeline), peer lessons waiting
    (kit-peer-lessons), and how the last brief without a model went (kit-degraded and the local model). Each from the
    file its tool last wrote; nothing is run here."""
    try:
        import kit_pulse
        d = kit_pulse.details(KIT)
    except Exception as ex:  # noqa: BLE001  (the panel must never stop the page)
        return f'<p class="empty">The desks couldn\'t be read: {e(str(ex)[:120])}</p>'
    items = []

    def strip(title, tag, meta, detail="", cls=""):
        items.append(f'<li class="strip"><p class="strip-title">{e(title)}</p><div class="meta">'
                     + (f'<span class="tag{cls}">{e(tag)}</span>' if tag else "")
                     + f'<span class="added">{e(meta)}</span></div>'
                     + (f'<ul class="detail">{detail}</ul>' if detail else "") + "</li>")

    h = d.get("heatmap")
    if isinstance(h, dict):
        rows = h.get("rows") or []
        detail = "".join(f'<li>{e(r.get("who", ""))}: {int(r.get("owed", 0))} owed, oldest {int(r.get("oldest", 0))} '
                         f'day(s) ({e(r.get("heat", ""))})</li>' for r in rows[:4])
        strip("Replies you owe", f'{int(h.get("owed", 0))} to {int(h.get("people", 0))}',
              f'as of {h.get("as_of", "")}; kit-heatmap', detail, " late" if int(h.get("hot", 0) or 0) else "")
    c = d.get("closure")
    if isinstance(c, dict):
        cc = c.get("counts") or {}
        likely = [r for r in c.get("rows") or [] if r.get("status") == "likely done"]
        detail = "".join(f'<li>{e(r.get("id", ""))} {e(str(r.get("title", ""))[:70])}: likely done, to tick</li>'
                         for r in likely[:3])
        strip("Meeting actions", ", ".join(f"{int(v)} {k}" for k, v in cc.items()) or "none open",
              f'as of {c.get("as_of", "")}; kit-closure show ID, then close ID', detail,
              " soon" if likely else (" late" if int(c.get("overdue", 0) or 0) else ""))
    r = d.get("radar")
    if isinstance(r, dict):
        hit = [p for p in r.get("platforms") or [] if p.get("documents")]
        detail = "".join(f'<li>{e(p.get("product", ""))} {e(str(p.get("version", "")))} ({e(p.get("flag", ""))}): '
                         f'{len(p["documents"])} document(s)</li>' for p in hit[:4])
        strip("Dependency radar", f'{len(hit)} platform(s), {int(r.get("documents_at_risk", 0))} document(s)',
              f'as of {r.get("generated", "")}; kit-depradar', detail, " late" if hit else "")
    t = d.get("timeline")
    if isinstance(t, dict) and isinstance(t.get("checks"), dict) and t["checks"]:
        recent = sorted(t["checks"].items(), key=lambda kv: kv[1].get("date", ""), reverse=True)[:4]
        fails = sum(int(v.get("fail", 0)) for v in t["checks"].values())
        detail = "".join(f'<li>{e(k)}: FAIL {int(v.get("fail", 0))}, RISK {int(v.get("risk", 0))} '
                         f'({e(v.get("date", ""))})</li>' for k, v in recent)
        strip("Timeline checks", f"{fails} FAIL", "kit-timeline PROJECT", detail, " late" if fails else "")
    les = d.get("lessons")
    if isinstance(les, dict) and any(les.values()):
        strip("Peer lessons", f'{int(les.get("waiting", 0))} waiting',
              f'{int(les.get("accepted", 0))} accepted, {int(les.get("declined", 0))} declined; kit-peer-lessons list',
              cls=" soon" if les.get("waiting") else "")
    g = d.get("degraded")
    if isinstance(g, dict):
        loc = g.get("local") or {}
        how = (f'summary by your local model ({loc.get("model", "")})' if loc.get("used")
               else f'no summary: {loc.get("why", "")}' if loc.get("why") and loc.get("why") != "LOCAL_FALLBACK is off"
               else "written from Kit's files alone")
        strip("Brief without a model", g.get("date", ""), f'{g.get("reason", "")}; {how}',
              cls=" soon" if g.get("date") == TODAY.isoformat() else "")
    if not items:
        return ('<p class="empty">Nothing from the desks yet. kit-heatmap, kit-closure, kit-depradar, and kit-timeline '
                'show here once they run with --write (the weekly review runs the first three).</p>')
    return (f'<ul class="strips">{"".join(items)}</ul><p class="meta">You beside your peers: <code>kit-peers</code>. '
            'Your personal side: <code>kit-life --open</code>.</p>')


def add_settings(page, panel):
    """A template from before the Settings panel has no $settings: add the panel at the end of its main area."""
    return add_panel(page, "settings", "Settings", panel)


def add_panel(page, pid, title, panel):
    """Add a panel at the end of the template's main area (for sections newer than the template)."""
    block = f'<section class="panel" id="{pid}" aria-labelledby="p-{pid}"><h2 id="p-{pid}">{title}</h2>{panel}</section>'
    for mark in ("</main>", "</body>"):
        i = page.rfind(mark)
        if i >= 0:
            return page[:i] + block + "\n" + page[i:]
    return page + block


def home_page():
    """Kit's home page, rebuilt with each scheduled run (kit-home, 1.9.0); HOME_PAGE="off" stops it. It never stops a run."""
    tool = pathlib.Path(__file__).resolve().parent / "bin/kit-home"
    cfg = KIT / ".install/shared/morning/config"
    off = re.search(r'(?m)^\s*HOME_PAGE="?(off|no|0|false)\b', cfg.read_text(errors="replace", encoding="utf-8")) if cfg.exists() else None
    if os.environ.get("KIT_SCHEDULED") != "1" or off or not tool.is_file():
        return
    try:
        r = subprocess.run([sys.executable, str(tool), "--quiet"], stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        why = (r.stderr or r.stdout or b"").decode("utf-8", "replace").strip().splitlines()[-1:] if r.returncode else None
        why = [f"exit {r.returncode}"] if why == [] else why
    except (OSError, subprocess.SubprocessError) as ex:
        why = [type(ex).__name__]
    if why is not None:                       # said in the run's log (1.10): the old page stayed up as if it were today's
        print("dashboard: the home page wasn't rebuilt" + f" ({why[0][:200]})", file=sys.stderr)


def main(argv):
    template_arg, argv = kit_template.args_template(argv)
    me = owner()
    lanes = parse_queue()
    mine = lanes.get(me, [])
    order = sorted(mine, key=lambda i: (i["due"] is None, i["due"] or TODAY))
    nxt = order[0] if order else None
    hero = (f'<p class="next-label">Next for you</p><p class="next">{e(nxt["title"])}</p>'
            f'<div class="meta">{due_tag(nxt["due"])}</div>') if nxt else \
        '<p class="next-label">Next for you</p><p class="next">Your list is clear. Add something with <code>todo</code>.</p>'
    checks = health()
    bad = [c for c in checks if c[0] != "ok"]
    health_html = "".join(
        f'<li class="check {c[0]}"><span class="light" aria-label="{c[0]}"></span>'
        f'<span class="cname">{e(c[1])}</span><span class="cdetail">{e(c[2])}</span></li>'
        for c in (bad + [c for c in checks if c[0] == "ok"]))
    badge, score_html, _score = health_score()
    audit_banner, audit_html = audit()
    audit_banner = state_banners() + audit_banner
    grid = runs()
    head = "".join(f"<th scope=col>{d:%a}<br>{d:%d}</th>" for d in grid)
    rows = ""
    for mode, label in (("morning", "Morning"), ("open", "After open"), ("weekly", "Weekly")):
        cells = ""
        for d, modes in grid.items():
            state = modes.get(mode, "")
            title = {"texted": "Delivered", "failed": "Didn't send", "ran": "Ran",
                     "closed": "Market closed", "": "No run"}[state]
            cells += f'<td><span class="cell {state or "none"}" title="{title}" aria-label="{title}"></span></td>'
        rows += f"<tr><th scope=row>{label}</th>{cells}</tr>"

    values = {
        "now_iso": f"{NOW:%Y-%m-%dT%H:%M}", "now_text": f"{NOW:%A %d-%b, %H:%M}",
        "audit_banner": audit_banner, "hero": hero,
        "lane_you": lane(me, "you", mine, "Nothing on your list."),
        "lane_kit": lane("Kit", "kit", lanes.get("Kit", []), "Nothing on Kit's list."),
        "lane_wait": lane("Waiting on others", "wait", lanes.get("Waiting on others", []),
                          "Nobody owes you anything."),
        "schedule": schedule(), "briefs": brief_text(), "health_checks": health_html,
        "runs_head": head, "runs_rows": rows, "audit": audit_html, "staff": staff(),
        "sprint": sprint_panel(), "reliability": reliability_panel(),
        "health_badge": badge, "health_score": score_html, "reviews": reviews_panel(), "desks": desks_panel(),
        "recovery": recovery_panel(),
    }
    tpl = kit_template.find("dashboard.html", template_arg, "KIT_DASHBOARD_TEMPLATE")
    text = tpl.read_text(encoding="utf-8") if tpl else FALLBACK
    settings = kit_settings.dashboard_panel(KIT)
    if re.search(r"\$\{?settings\b", text):
        values["settings"] = settings
    # Sections added after a template was copied: put them in anyway, so an owner's copy still shows them.
    late = {k: values.pop(k) for k in ("health_badge", "health_score", "reviews", "desks", "recovery")
            if not re.search(r"\$\{?" + k + r"\b", text)}
    if "health_score" in late and _score:
        values["health_checks"] = "".join(
            f'<li class="check {"ok" if p["score"] >= p["max"] * 0.9 else "warn" if p["score"] >= p["max"] * 0.7 else "fail"}">'
            f'<span class="light"></span><span class="cname">Health score: {e(p["name"])} {p["score"]:g}/{p["max"]:g}</span>'
            f'<span class="cdetail">{e(p["detail"])}</span></li>' for p in _score["parts"]) + values["health_checks"]
    page = kit_template.render(text, values, str(tpl) if tpl else "built-in page")
    if "settings" not in values:
        page = add_settings(page, settings)
    if "health_badge" in late:
        page = add_badge(page, late["health_badge"])
    if "reviews" in late:
        page = add_panel(page, "reviews", "Reviews", late["reviews"])
    if "desks" in late:
        page = add_panel(page, "desks", "Desks", late["desks"])
    if "recovery" in late:
        page = add_panel(page, "recovery", "Recovery points", late["recovery"])
    kit_save.text(OUT, page)
    home_page()
    if "--open" in argv:
        if os.name == "nt":
            os.startfile(str(OUT))  # noqa: S606  (Windows-only)
        elif sys.platform == "darwin":
            subprocess.run(["open", str(OUT)])
        else:
            subprocess.run(["xdg-open", str(OUT)])
    print(f"Dashboard: {OUT}")


def mark_old(why):
    """Say on the page that's there that it couldn't be rebuilt (1.10.2): it stayed up as if it were current."""
    page = re.sub(r'<div class="banner" role="alert" id="not-rebuilt">.*?</div>', "", OUT.read_text(encoding="utf-8"), flags=re.S)
    line = (f'<div class="banner" role="alert" id="not-rebuilt"><strong>This page is old</strong> It couldn\'t be rebuilt at '
            f"{NOW:%H:%M on %a %d-%b} ({e(why)}), so what's below is from before then.</div>")
    kit_save.text(OUT, re.sub(r"<body[^>]*>", lambda m: m.group(0) + line, page, count=1))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as ex:  # noqa: BLE001  (said on the page, then raised as it was)
        try:
            mark_old(type(ex).__name__)
        except (OSError, ValueError, SystemExit) as no:
            print(f"dashboard: and the page that's there couldn't be marked as old ({no})", file=sys.stderr)
        raise
