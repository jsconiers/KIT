#!/usr/bin/env python3
"""monitor_waiting.py: items waiting too long, an alert kind for run_alerts.py (kind "waiting").

  python3 monitor_waiting.py [--kit DIR]

Reads QUEUE.md with kit_queue.py's parser. Two kinds of item are watched:
  other     every open item in "Waiting on others";
  decision  the owner's own items that are decisions: titles starting with Approve or Decide, or lines
            containing "decide by".
An item's date is the latest of its "added", "updated", and "since DD-Mmm-YYYY" dates. It alerts when
that's more than WAITING_MAX_DAYS old (default 7). For a waiting-on-others item, run_alerts.py writes a
short, polite follow-up draft to briefs/followups/<slug>.md naming the request and any ticket numbers
exactly as the queue does (never sent, and no names beyond the queue line's own words); for a decision,
the brief line says how many days it has waited and points at the draft or file the item names. No queue
item (these already are queue items). An alert clears when the item is checked off or its line gets a
newer date; its follow-up draft is then removed, unless it was edited.

The nudge ladder (WAITING_LADDER, default "14,28,42"): a waiting-on-others item climbs a step at each count of
days. Step 1 is a firmer follow-up to the same party; step 2 adds "CC: your manager" (by role only: Kit never
fills in a name); step 3 is an escalation draft (with a ticket number, a request to escalate that ticket; without
one, a note to your manager). Each draft says what the next step is and when it falls due. When an item climbs,
run_alerts.py replaces the draft, unless it was edited: then the edited draft stays and the new step's draft goes
beside it as <slug>-step<N>.md. Decisions aren't laddered. An invalid ladder falls back to the default, with a
warning on standard error. Drafts only: Kit never sends any of them.
"""
import argparse
import datetime as dt
import hashlib
import os
import pathlib
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.dirname(HERE)
DATE = r"\d{2}-[A-Z][a-z]{2}-\d{4}"
NOT_OWNER = {"Kit", "Waiting on others", "Sprint", "Someday", "Done"}
TICKET = re.compile(r"\b(?:[A-Z]{2,8}\d{4,}|[A-Z]{2,8}-\d{2,})\b")


LADDER_DEFAULT = (14, 28, 42)
STEP_LABELS = {0: "follow-up", 1: "firmer follow-up", 2: "follow-up, CC your manager", 3: "escalation"}


def ladder(cfg=None):
    """The three step days from WAITING_LADDER, or the default (with a warning) when it isn't valid."""
    raw = (cfg.get("WAITING_LADDER", "") if cfg else "").strip()
    if not raw:
        return list(LADDER_DEFAULT)
    parts = [p for p in re.split(r"[,\s]+", raw) if p]
    ok = len(parts) == 3 and all(re.fullmatch(r"\d{1,3}", p) for p in parts)
    steps = [int(p) for p in parts] if ok else []
    ok = ok and all(1 <= x <= 365 for x in steps) and steps[0] < steps[1] < steps[2]
    if not ok:
        sys.stderr.write(f"monitor_waiting: WAITING_LADDER={raw!r} isn't three increasing day counts (like 14,28,42); "
                         f"using {','.join(map(str, LADDER_DEFAULT))}\n")
        return list(LADDER_DEFAULT)
    return steps


def step_for(days, steps):
    """0 (the plain follow-up) until the first step's day count, then 1, 2, or 3."""
    return sum(1 for d in steps if days >= d)


def step_text(step, steps, since):
    """"step 2 of 3: follow-up, CC your manager, due now; step 3 (escalation) on DD-Mmm-YYYY" for the brief line."""
    if step < 3:
        when = (since + dt.timedelta(days=steps[step])).strftime("%d-%b-%Y")
        nxt = f"; step {step + 1} ({STEP_LABELS[step + 1]}) on {when}"
    else:
        nxt = "; last step"
    if step == 0:
        return "next: " + nxt[2:]
    return f"step {step} of 3: {STEP_LABELS[step]}, due now" + nxt


def slug(text, n=60):
    s = re.sub(r"[`*_]", "", text).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s[:n].rstrip("-") or "item")


def pdate(s):
    try:
        return dt.datetime.strptime(s, "%d-%b-%Y").date()
    except (TypeError, ValueError):
        return None


def item_date(it, line):
    dates = [d for d in (it.get("added"), it.get("updated")) if d]
    dates += [d for d in (pdate(m) for m in re.findall(r"since (" + DATE + ")", line)) if d]
    return max(dates) if dates else None


def is_decision(title, line):
    return bool(re.match(r"(?:Approve|Decide)\b", title.strip())) or "decide by" in line.lower()


def who_text(rest):
    """What the queue line says after the title, without its trailing (added ...) note or [tags]."""
    rest = re.sub(r"\([^()]*\b(?:added|updated) " + DATE + r"[^()]*\)", "", rest)
    rest = re.sub(r"\[[a-z]+\]", "", rest)
    rest = re.sub(r"\bsince " + DATE, "", rest)
    rest = rest.strip().lstrip(":").strip().rstrip(",;").strip()
    return " ".join(rest.split())


def file_named(line):
    for m in re.findall(r"`([^`]+)`", line):
        if "/" in m or re.search(r"\.[A-Za-z0-9]{2,5}$", m):
            return m
    return None


def items(kit, cfg=None):
    import kit_queue as kq  # noqa: E402
    q = pathlib.Path(kit) / "QUEUE.md"
    if not q.exists():
        return []
    lines = kq.load(q)
    owner = (cfg.get("OWNER_NAME", "") if cfg else "").strip()
    heads = kq.heads(lines)
    owner_sections = [owner] if owner in heads else [h for h in heads if h not in NOT_OWNER]
    out = []
    for it in kq.open_items(lines):
        if it["parent"] is not None:
            continue
        line = lines[it["line"]]
        detail = lines[it["line"] + 1:it["end"]]
        if it["section"] == "Waiting on others":
            kind = "other"
        elif it["section"] in owner_sections and is_decision(it["title"], line):
            kind = "decision"
        else:
            continue
        tickets = []
        for t in TICKET.findall(" ".join([line] + detail)):
            if t not in tickets:
                tickets.append(t)
        out.append({"type": kind, "title": it["title"], "rest": it["rest"], "line": line,
                    "date": item_date(it, line), "tickets": tickets, "file": file_named(line)})
    return out


def draft_text(it, today, step=0, steps=LADDER_DEFAULT):
    title = re.sub(r"[`*]", "", it["title"]).strip()
    who = who_text(it["rest"])
    refs = ", ".join(it["tickets"])
    since_d = it["date"]
    since = since_d.strftime("%d-%b-%Y")
    ref = f" (reference {refs})" if refs else ""
    if step < 3:
        when = (since_d + dt.timedelta(days=steps[step])).strftime("%d-%b-%Y")
        nxt = (f"Next step: step {step + 1} of 3 ({STEP_LABELS[step + 1]}), due {when} if this is still open. "
               "Kit drafts it then.")
    else:
        nxt = ("This is the last step. If it is still open after this, decide whether to keep waiting, find "
               "another route, or drop the item.")
    if step == 0:
        head = f"# Follow-up draft: {title}\n\n"
    else:
        kind = "Escalation" if step == 3 else "Follow-up"
        head = f"# {kind} draft, step {step} of 3 ({STEP_LABELS[step]}): {title}\n\n"
    parts = [head, "Draft only: Kit never sends this. Edit it, and send it yourself if a nudge is due.\n\n"]
    if step < 3:
        if who:
            parts.append(f"To: {who}\n")
        if step == 2:
            parts.append("CC: your manager (add their address yourself; Kit doesn't fill in a name)\n")
        subj = {0: "Following up", 1: "Second follow-up", 2: "Follow-up, copying my manager"}[step]
        parts.append(f"Subject: {subj}: {title}{ref}\n\nHello,\n\n")
        if step == 0:
            parts.append(f"I'm following up on {title}{ref}, open since {since}. Could you let me know where it "
                         "stands, and whether you need anything more from me to move it forward?\n\n")
        elif step == 1:
            parts.append(f"I'm following up again on {title}{ref}, open since {since}. It is now holding up my work. "
                         "Could you give me a status and the date you expect it to be done by? If someone else should "
                         "handle it, please tell me who.\n\n")
        else:
            parts.append(f"{title}{ref} has been open since {since}, and I haven't been able to get it moving. I'm "
                         "copying my manager so we can agree how to get it resolved. Could you reply with the "
                         "status, what is blocking it, and an expected date?\n\n")
        parts.append("Thank you.\n\n")
    elif it["tickets"]:
        t = ", ".join(it["tickets"])
        parts.append("To: the service desk, or the ticket's assignment group\n"
                     + (f"CC: {who}\n" if who else "")
                     + f"Subject: Escalation request: {t}\n\nHello,\n\n"
                     f"Please escalate {t} ({title}). It has been open since {since}, and follow-ups at "
                     f"{steps[0]} and {steps[1]} days haven't moved it. Please assign it to someone who can act on "
                     "it, and tell me the expected resolution date. If a new ticket is needed instead, please tell "
                     "me which queue to raise it in.\n\nThank you.\n\n")
    else:
        parts.append("To: your manager\n"
                     + (f"CC: {who}\n" if who else "")
                     + f"Subject: Escalation: {title}\n\nHello,\n\n"
                     f"{title} has been waiting since {since}. I've followed up at {steps[0]} and {steps[1]} days "
                     "without a resolution. Could you help me get it moving, or advise who I should raise it with "
                     "(a new ticket, or another team)?\n\nThank you.\n\n")
    parts.append("---\n"
                 f"{nxt}\n"
                 f"From the queue line: {re.sub(r'[*]', '', it['line'][6:]).strip()}\n"
                 f"Drafted {today.strftime('%d-%b-%Y')} by Kit (kit-alerts waiting). Removed when the item is checked "
                 "off or updated, unless you've edited it.\n")
    return "".join(parts)


def problems(kit, cfg=None, now=None, deadline=None):
    now = now or dt.datetime.now()
    max_days = cfg.number("WAITING_MAX_DAYS", 7) if cfg else 7
    steps = ladder(cfg)
    out, found = {}, items(kit, cfg)
    slugs = [slug(it["title"]) for it in found]
    for it in found:
        if not it["date"]:
            continue
        days = (now.date() - it["date"]).days
        if days <= max_days:
            continue
        name = slug(it["title"])
        if slugs.count(name) > 1:            # two long titles that start alike each get an alert and a draft (1.10.2)
            name += "-" + hashlib.sha256(it["title"].encode("utf-8")).hexdigest()[:6]
        key = f"waiting:{name}"
        title = re.sub(r"[`*]", "", it["title"]).strip()
        p = {"type": it["type"], "item": title, "days": days, "date": it["date"].isoformat(),
             "reason": f"{title}: waiting {days} days (since {it['date'].strftime('%d-%b-%Y')})"}
        if it["type"] == "other":
            step = step_for(days, steps)
            p["step"] = step
            p["step_text"] = step_text(step, steps, it["date"])
            p["draft"] = f"briefs/followups/{name}.md"
            p["draft_alt"] = f"briefs/followups/{name}-step{step}.md"
            p["draft_text"] = draft_text(it, now.date(), step, steps)
        else:
            p["file"] = it["file"]
        out[key] = p
    return out


def main(argv):
    ap = argparse.ArgumentParser(prog="monitor_waiting.py")
    ap.add_argument("--kit", default=os.environ.get("KIT_DIR", os.path.expanduser("~/Claude/Agents/kit")))
    a = ap.parse_args(argv)
    if SHARED not in sys.path:
        sys.path.insert(0, SHARED)
    for key, p in sorted(problems(a.kit).items()):
        print(f"{key}: {p['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
