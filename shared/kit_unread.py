"""kit_unread: the parts of the brief you show no sign of using (1.9.5), for kit-sections unread.

  signs(kit, days)      {section: the last day of a sign}: you ran its command in a session or a terminal, changed what its desk keeps, asked
                        kit-why about it, or answered "more" for it
  quiet(kit, days)      [{"name", "about", "said", "how"}]: sections that spoke at least four times in DAYS and had no sign at all

Kit can't see you read. A section you read every day and never act on looks the same as one you skip, so this only ever asks. A
run's own use of a command doesn't count. Standard library only.
"""
import datetime as dt
import json
import os
import pathlib
import re
import kit_day

LEAST = 4


def spoke(kit, days, today):
    """{section: the days it had something to say}, from the runs' own notes of each hook and section."""
    first, out = (today - dt.timedelta(days=days)).isoformat(), {}
    for f, key in (("hooks.jsonl", "hook"), ("sections.jsonl", "section")):
        try:
            lines = (pathlib.Path(kit) / ".install/logs" / f).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for ln in lines:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("status") == "ok" and str(r.get("at", ""))[:10] >= first and r.get(key):
                out.setdefault(str(r[key]), set()).add(str(r["at"])[:10])
    return out


def signs(kit, days, today, rows, home=None):
    import kit_cmdusage as cu
    import kit_tuning
    since, out = today - dt.timedelta(days=days), {}
    claude = pathlib.Path(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude"))) / "projects"
    lines = cu.from_history(cu.histories(home), since, today) + yours(claude, since, today)
    ran, asked = {}, []
    for day, line in lines:
        for n in cu.names_in(line):
            ran[n] = max(ran.get(n, ""), day.isoformat())
        if "kit-why" in line:
            asked.append((day.isoformat(), line.lower()))
    named, since_log = why_log(kit, since)
    more = {}
    for r in kit_tuning.load_tally():
        if r["verb"] == "more":
            day = dt.date.fromtimestamp(r.get("t", 0))
            if day >= since:
                more[r["section"].lower()] = day.isoformat()
    about = {r["name"]: set(re.findall(r"[a-z]{4,}", (r.get("about") or "").lower())) for r in rows}
    near = {t: max((len(w & set(re.findall(r"[a-z]{4,}", t))) for w in about.values()), default=0) for t in more}      # the closest fit (1.10.2): one shared word was a sign for every section with it
    for r in rows:
        name, last = r["name"], []
        cmd = r.get("command") or ""
        if ran.get(cmd):
            last.append((ran[cmd], f"you ran {cmd}"))
        if r.get("used") and r["used"] >= since.isoformat():
            last.append((r["used"], "its desk changed"))
        # A question counts for the section kit-why named in its answer (1.9.7). Before it kept that, the section's name was looked for in
        # the question, anywhere, so "three updates" was a sign for a section called dates: now a whole word, and only for days with no answer on record.
        own = re.sub(r"^\d+-", "", name)
        last += [(d, "you asked where a line came from") for d in named.get(name, ())]
        last += [(d, "you asked where a line came from") for d, ln in asked if (not since_log or d < since_log) and re.search(rf"(?<![a-z0-9]){re.escape(own)}(?![a-z0-9])", ln)]
        last += [(d, "you asked for more of it") for t, d in more.items() if near[t] and len(about[name] & set(re.findall(r"[a-z]{4,}", t))) == near[t]]
        if last:
            out[name] = max(last)
    return out


WHY_LOG = ".install/logs/why-asked.jsonl"


def why_log(kit, since):
    """({section: [days kit-why named it in an answer]}, the first day on record or "")."""
    out, first = {}, ""
    try:
        lines = (pathlib.Path(kit) / WHY_LOG).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out, first
    for ln in lines:
        try:
            r = json.loads(ln)
            day, name = str(r["on"])[:10], str(r["section"])
        except (ValueError, KeyError, TypeError):
            continue
        first = min(first, day) if first else day
        if name and day >= since.isoformat():
            out.setdefault(name, []).append(day)
    return out, first


def asked_why(kit, section, today=None):
    """kit-why's note of the section it named: the day and the section's own name, never the line or the words asked about."""
    p = pathlib.Path(kit) / WHY_LOG
    try:
        if section and p.parent.is_dir():
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps({"on": (today or kit_day.today()).isoformat(), "section": str(section)}) + "\n")
            if os.name != "nt":
                os.chmod(p, 0o600)
    except OSError:
        pass


def yours(claude, since, until):
    """The commands of your own sessions; a scheduled run's (claude -p) are left out."""
    import kit_cmdusage as cu
    out = []
    for f in sorted(pathlib.Path(claude).glob("*/*.jsonl")):
        out += _one(cu, f, since, until)
    return out


def _one(cu, f, since, until):
    out = []
    try:
        if dt.date.fromtimestamp(f.stat().st_mtime) < since:
            return out
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"Bash"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(obj, dict) or str(obj.get("entrypoint") or "").startswith("sdk"):
                    continue
                day = cu._when(obj.get("timestamp"))
                if day and since <= day <= until:
                    out += [(day, c) for c in cu._bash_commands(obj)]
    except OSError:
        pass
    return out


def quiet(kit, days=30, today=None, home=None):
    import kit_producers
    today = today or kit_day.today()
    rows = kit_producers.table(kit)
    said = spoke(kit, days, today)
    live = [r for r in rows if r["on"] and len(said.get(r["name"], ())) >= LEAST]
    seen = signs(kit, days, today, live, home)
    out = []
    for r in live:
        if r["name"] in seen:
            continue
        how = f"{r['switch']}=\"off\", on the settings page (kit-settings ui)" if r["switch"] else f"kit-tuning record skip \"{r['about']}\""
        out.append({"name": r["name"], "about": r["about"], "said": len(said[r["name"]]), "how": how})
    return sorted(out, key=lambda r: -r["said"]), len(live)


def cmd(argv):
    """kit-sections unread [--days 30]"""
    import kit_daily as kd
    import kit_desk as desk
    days = desk.number(desk.opt(argv, "--days", "30"), "--days", 14, 365, True)
    desk.done(argv, "kit-sections unread [--days 30]")
    rows, live = quiet(desk.kit(), days, kd.today())
    if not live:
        print(f"No section has spoken {LEAST} times in the last {days} days, so there's nothing to weigh yet.")
        return 0
    if not rows:
        print(f"All {live} sections that spoke in the last {days} days show some sign of use.")
        return 0
    print(f"No sign you used these in {days} days ({len(rows)} of {live} that spoke). If you do read one, leave it as it is:")
    for r in rows:
        print(f"  {r['about']}: had something to say on {desk.plural(r['said'], 'day')}. To rest it: {r['how']}")
    print("A sign is running its command, a change on its desk, asking where a line came from, or asking for more. Nothing was changed.")
    return 0
