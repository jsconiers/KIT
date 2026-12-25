"""kit_dayparts: small ways to see a day and an inbox (1.9.3).

  tools_of(line), project_of(line)   what a to-do says it needs ("[needs printer]"), and the project it's for ("[Atlas]")
  cmd_projects(ml, argv)             kit-meetload projects: a day that touches three projects at most, and what that puts off
  cmd_read(tri, argv)                kit-triage read: what's only to be read, in minutes, apart from what's to be done
"""
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import pathlib

import kit_daily as kd
import kit_desk as desk

NEEDS = re.compile(r"(?i)\[needs?:?\s+([^\]]{2,80})\]")
TAG = re.compile(r"\[([A-Za-z][\w .&/-]{1,40})\](?!\()")
NOT_PROJECT = re.compile(r"(?i)^(?:work|x|unbroken.*|needs?\b.*|personal|firm|waiting.*|blocked|draft|kit|p[0-4]|high|low|medium|urgent)$")
READING = "inbox-reading.json"
WORDS = 220            # read in a minute


def names(text):
    return [" ".join(x.lower().split()) for x in re.split(r"\s*(?:,|;|&|\band\b)\s*", re.sub(r"(?i)^\s*(?:the|a|an)\s+", "", text or "")) if x.strip()]


def same_tool(a, b):
    """Whether two names are one tool: "laptop" and "work laptop", "pens" and "pen", never "pen" and "pencil" (1.9.4)."""
    x, y = ({re.sub(r"(?<=[a-z]{3})s$", "", w) for w in re.findall(r"[a-z0-9]+", t.lower())} for t in (a, b))
    return bool(x and y) and (x <= y or y <= x)


def tools_of(line):
    """What a to-do says it needs: ["printer", "laptop"] from "[needs the printer, laptop]"."""
    return [n for m in NEEDS.finditer(line) for n in names(m.group(1))]


def project_of(line):
    """The project a to-do is for: the first tag that isn't one of Kit's own ("[Atlas]"), or ""."""
    return next((" ".join(t.split()) for t in TAG.findall(line) if not NOT_PROJECT.match(t.strip())), "")


def cmd_projects(ml, argv):
    when, as_json = desk.opt(argv, "--date"), desk.flag(argv, "--json")
    most = desk.number(argv.pop(0), "how many projects", 1, 12, True) if argv else 3
    desk.done(argv, "kit-meetload projects [3] [--date DAY] [--json]")
    day = desk.day_of(when) if when else kd.today()
    lines = kd.queue_lines()
    name = kd.owner_section(lines)
    raw = [ln for ln in (kd.section(lines, name) if name else []) if ln.startswith("- [ ]")]
    due = {t["n"]: t for t in ml.due_todos(day)}
    if not due and as_json:
        print(json.dumps({"day": day.isoformat(), "projects": [], "over_for_firm": 0, "todos": [], "put_off": [], "why": "nothing of yours is due"}, indent=1))
        return 0
    if not due:
        print(f"Nothing of yours is due by {kd.fmt(day)}.")
        return 0
    by = {}
    for n, t in due.items():
        by.setdefault(project_of(raw[n - 1]).lower(), []).append(dict(t, project=project_of(raw[n - 1])))
    loose, named = by.pop("", []), by
    firm = [k for k, ts in named.items() if any(t["firm"] for t in ts)]
    rank = sorted(named, key=lambda k: (k not in firm, min(t["due"] for t in named[k]), -len(named[k]), k))
    keep = rank[:max(most, len(firm))]                         # what's promised stays, even past the number asked for
    off = [t for k in rank if k not in keep for t in named[k]]
    today_ = [t for k in keep for t in named[k]] + loose
    mins = lambda ts: sum(t["minutes"] for t in ts)  # noqa: E731
    if as_json:
        print(json.dumps({"day": day.isoformat(), "projects": [named[k][0]["project"] for k in keep], "over_for_firm": max(0, len(firm) - most), "todos": [t["n"] for t in today_],
                          "put_off": [{"n": t["n"], "project": t["project"], "minutes": t["minutes"], "late": t["due"] < day} for t in off]}, indent=1))
        return 0
    print(f"{kd.fmt(day)} with {desk.plural(len(keep), 'project')} (of {len(named)}):")
    if len(firm) > most:
        print(f"  {len(firm)} have something firm, so all of those stay.")
    for k in keep:
        print(f"  {named[k][0]['project']}, {ml.hm(mins(named[k]))}: " + "; ".join(f"{t['n']}. {kd.clip(TAG.sub('', t['title']).strip(), 60)}" + (" (firm)" if t["firm"] else "") for t in named[k]))
    if loose:
        print(f"  For no project, {ml.hm(mins(loose))}: " + "; ".join(f"{t['n']}. {kd.clip(t['title'], 60)}" for t in loose))
    if off:
        late = sum(t["due"] < day for t in off)
        print(f"What it costs: {desk.plural(len(off), 'to-do')} put off, {ml.hm(mins(off))}" + (f", {late} of them late already" if late else "") + ":")
        for t in off:
            print(f"  {t['n']}. {kd.clip(TAG.sub('', t['title']).strip(), 60)} ({t['project']}, due {kd.fmt(t['due'])})")
        print("Nothing is moved until you say: `todo due N DATE` moves one.")
    else:
        print("Nothing has to be put off." + ("" if named else " No to-do names its project: add it as a tag, like [Atlas]."))
    return 0


def minutes_to_read(m):
    """(minutes, whether that's from the text): a listing has no text to count."""
    n = len(re.findall(r"\w+", m.get("body") or ""))
    return (max(1, round(n / WORDS)), True) if n else (2, False)


def cmd_read(tri, argv):
    path, prog = desk.kit() / READING, "kit-triage read"
    if argv[:1] in (["done"], ["act"]):
        what = argv.pop(0)
        nums = [argv.pop(0)] if what == "act" and argv else argv
        d = desk.load(path, prog, {"rows": []}, True)
        rows = [desk.find([r for r in d["rows"] if r["state"] == "to read"], n, "message to read", "subject") for n in nums]
        if not rows:
            raise desk.Fail(f'{prog} done N... | act N "WHAT YOU\'LL DO" [--due DATE]')
        if what == "act":
            due = desk.opt(argv, "--due")
            if not argv:
                raise desk.Fail(f'what will you do about it? {prog} act {rows[0]["id"]} "WHAT YOU\'LL DO" [--due DATE]')
            when = [desk.day_of(due).strftime("%d-%b-%Y")] if due else []
            title = " ".join(argv)
            begun = rows[0].get("todo") == title                 # one that stopped after your list took it, and before this did (1.9.4)
            if not begun:
                rows[0]["todo"] = title
                desk.save(path, d, prog)
            on_list = begun and any(ln.startswith("- [ ]") and f"**{title.lower()}**" in ln.lower() for ln in kd.queue_lines())
            r = None if on_list else subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve().parent / "bin" / "todo"), " ".join(argv), *when], capture_output=True, text=True, encoding="utf-8")
            if r and r.returncode:
                rows[0].pop("todo", None)
                desk.save(path, d, prog)
                raise desk.Fail(f"your list didn't take it, so it's still to read: {(r.stderr or r.stdout).strip()[:200]}")
            print(r.stdout.strip() if r else f"It was on your list already: {title}")
        for x in rows:
            x.update(state="to do" if what == "act" else "read", done=kd.today().isoformat())
        desk.save(path, d, prog)
        print(f"{desk.plural(sum(r['state'] == 'to read' for r in d['rows']), 'message')} left to read.")
        return 0
    sit = desk.opt(argv, "--minutes")
    sit = desk.number(sit, "--minutes", 1, 240, True) if sit else 0
    src = argv.pop(0) if argv else ""
    desk.done(argv, f"{prog} [FILE|-] [--minutes 15] | done N... | act N \"WHAT YOU'LL DO\" [--due DATE]")
    d = desk.load(path, prog, {"rows": []}, bool(src))
    if src:
        import kit_inboxzero as z
        msgs = kd.parse_mail(z._read(src))
        if not msgs:
            raise desk.Fail("no messages found (expected `kitmail inbox` lines or `kitmail read` output)")
        me = kd.owner().lower() if kd.owner() != "Owner" else ""
        pri, dele = tri.setup_names("Priority senders"), tri.setup_names("Delegated topics")
        for m in msgs:
            old_key = z._key(m) + (f"|{m['when']:%Y-%m-%d}" if m.get("when") else "")  # next week's, under the same subject, is another one
            timed = m.get("when") and (m["when"].hour or m["when"].minute)
            key = old_key + (f"T{m['when']:%H:%M}" if timed else "")                   # and so is this afternoon's (1.9.4)
            body = hashlib.sha256(" ".join((m.get("body") or "").split()).encode()).hexdigest()[:16] if (m.get("body") or "").strip() else ""
            if tri.classify(m, me, pri, dele)[0] != "read-later":
                continue
            n, counted = minutes_to_read(m)
            was = next((r for r in d["rows"] if r["key"] == key and not (body and r.get("body") and r["body"] != body)), None)
            if was is None and key != old_key and not any(r["key"].startswith(old_key + "T") for r in d["rows"]):
                was = next((r for r in d["rows"] if r["key"] == old_key and "body" not in r and (not counted or not r["counted"] or r["minutes"] == n)), None)
                if was:                                  # kept by a Kit that didn't write down the time
                    was["key"] = key
            if was:
                if counted and not was["counted"]:
                    was.update(minutes=n, counted=True)
                if body:
                    was["body"] = body
                continue
            d["rows"].append({"id": desk.new_id(d), "key": key, "subject": (m["subject"] or "(no subject)")[:150], "from": m["sender"][:80],
                              "minutes": n, "counted": counted, "body": body, "state": "to read", "on": kd.today().isoformat()})
        old = (kd.today() - dt.timedelta(days=90)).isoformat()
        d["rows"] = [r for r in d["rows"] if r["state"] == "to read" or r.get("done", "") > old]
        desk.save(path, d, prog)
    rows = [r for r in d["rows"] if r["state"] == "to read"]
    if not rows:
        print("Nothing waiting to be read.")
        return 0
    total, left = sum(r["minutes"] for r in rows), sit
    print(f"To read, nothing to do about it: {desk.plural(len(rows), 'message')}, about {desk.plural(total, 'minute')}" + ("" if all(r["counted"] for r in rows) else " (2 each where only the subject is known)") + ".")
    if sit:
        print(f"In {sit} minutes:")
    shown = 0
    for r in rows:
        if sit and r["minutes"] > left:
            continue
        left -= r["minutes"]
        shown += 1
        print(f"  {r['id']}. {r['minutes']} min  {kd.clip(r['from'], 28)}: {kd.clip(r['subject'], 70)}")
    if sit and shown < len(rows):
        print(f"  {len(rows) - shown} for another sitting.")
    print(f'If one turns out to want something: {prog} act N "WHAT YOU\'LL DO"')
    return 0
