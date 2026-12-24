"""kit_inboxzero: working the inbox down, and bringing a deferred thread back when something happens (1.9.2; kit-triage zero, later).

  cmd_zero(triage, argv)    the messages in the order that empties it fastest, a sitting at a time, and what's left since last time
  cmd_later(argv)           put a thread off until a named person replies, a file arrives, or a day comes; and retire it when it's settled
Kit never moves, answers, or deletes mail. It keeps subjects and senders, never a message.
"""
import datetime as dt
import pathlib
import re
import sys

import kit_daily as kd
import kit_desk as desk

PROG = "kit-triage"
LATER = "threads/later.json"
STATE = ".install/state/inbox-zero.json"
FILES = re.compile(r"(?i)\b(?:attached|attachment|enclosed|see the file|\.(?:pdf|docx?|xlsx?|pptx?|zip|png|jpe?g)\b)")


def _read(name):
    if name == "-":
        return sys.stdin.read()
    p = pathlib.Path(name).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {name}")
    return p.read_text(encoding="utf-8", errors="replace")


def _key(m):
    return f"{kd.norm_subject(m['subject']).lower()}|{m['sender'].lower()}"


def state_of(x, msgs, today):
    """Why X comes back now, or "" to keep waiting. A reply counts only when it's after the day it was put off."""
    if x.get("back"):
        return x["back"]
    if x["day"] and x["day"] <= today.isoformat():
        return f"its day came ({kd.fmt(dt.date.fromisoformat(x['day']))})"
    for m in msgs:
        if kd.norm_subject(m["subject"]).lower() != x["key"] or m.get("when") and m["when"].isoformat() <= x["on"]:
            continue
        if x["who"] and x["who"].lower() in m["sender"].lower():
            return f"{m['sender']} replied"
        if x["file"] and FILES.search((m.get("body") or "") + " " + m["subject"]):
            return f"a file came from {m['sender']}"
    return ""


def cmd_later(argv):
    path = desk.kit() / LATER
    if argv[:1] == ["done"]:
        d = desk.load(path, PROG, {"rows": []}, True)
        x = desk.find([r for r in d["rows"] if not r["done"]], " ".join(argv[1:]), "thread", "subject")
        x["done"] = kd.today().isoformat()
        desk.save(path, d, PROG)
        print(f"Settled: {x['subject']}")
        return 0
    if argv[:1] == ["brief"]:
        d = desk.load(path, PROG, {"rows": []})
        due = [x for x in d["rows"] if not x["done"] and state_of(x, [], kd.today())]
        if due:
            print("Threads that are back\n" + "\n".join(f"- {kd.clip(x['subject'], 70)}: {state_of(x, [], kd.today())}" for x in due[:8]))
        return 0
    if argv[:1] == ["check"]:
        if len(argv) != 2:
            raise desk.Fail(f"{PROG} later check FILE|- (kitmail inbox or read output)")
        d, msgs = desk.load(path, PROG, {"rows": []}, True), kd.parse_mail(_read(argv[1]))
        n = 0
        for x in d["rows"]:
            why = "" if x["done"] else state_of(x, msgs, kd.today())
            if why:
                x["back"], n = why, n + 1
                print(f"{x['id']}. {x['subject']}: {why}")
        desk.save(path, d, PROG)
        print(f"{desk.plural(n, 'thread')} back; when one is settled: {PROG} later done N" if n else "Nothing has come back yet.")
        return 0
    who, fil, day = desk.opt(argv, "--until-reply"), desk.flag(argv, "--until-file"), desk.opt(argv, "--until")
    subj = " ".join(argv).strip()
    if not subj:
        rows = [r for r in desk.load(path, PROG, {"rows": []})["rows"] if not r["done"]]
        for x in rows:
            what = [f"{x['who']} replies"] * bool(x["who"]) + ["a file arrives"] * x["file"] + ([f"{kd.fmt(dt.date.fromisoformat(x['day']))}"] if x["day"] else [])
            print(f"{x['id']}. {x['subject']}: " + (f"BACK, {x['back']}" if x.get("back") else "until " + " or ".join(what)))
        if not rows:
            print(f'Nothing put off: {PROG} later "SUBJECT" --until-reply NAME | --until-file | --until DAY')
        return 0
    if not (who or fil or day):
        raise desk.Fail("until what? --until-reply NAME, --until-file, or --until DAY (more than one: whichever is first)")
    d = desk.load(path, PROG, {"rows": []}, True)
    when = desk.day_of(day) if day else None
    if when and when < kd.today():
        raise desk.Fail("that day has passed")
    key = kd.norm_subject(subj).lower()
    d["rows"] = [r for r in d["rows"] if r["done"] or r["key"] != key]
    d["rows"].append({"id": max([r["id"] for r in d["rows"]] or [0]) + 1, "subject": subj[:150], "key": key, "who": (who or "")[:60], "file": fil, "day": when.isoformat() if when else "",
                      "on": kd.now().isoformat(timespec="minutes"), "back": "", "done": ""})
    d["rows"] = d["rows"][-400:]
    desk.save(path, d, PROG)
    print(f"Put off: {subj}. It comes back when " + " or ".join([f"{who} replies"] * bool(who) + ["a file arrives"] * fil + ([f"{kd.fmt(when)} comes"] if when else [])) + ".")
    return 0


GROUPS = (("ignore", "Clear out (nobody's waiting on these)", .1), ("read-later", "File, or read in one sitting", .3), ("delegate", "Hand off, one line each", 2),
          ("reply", "Short answers", 3), ("decide", "Decisions", 8))


def cmd_zero(tri, argv):
    sit, src = desk.number(desk.opt(argv, "--minutes", "25"), "--minutes", 5, 240, True), argv.pop(0) if argv else ""
    desk.done(argv, f"{PROG} zero FILE|- [--minutes 25]")
    if not src:
        raise desk.Fail(f"{PROG} zero FILE|- (kitmail inbox or read output) [--minutes 25]")
    msgs = kd.parse_mail(_read(src))
    if not msgs:
        raise desk.Fail("no messages found (expected `kitmail inbox` lines or `kitmail read` output)")
    import kit_ledger
    later = [x for x in desk.load(desk.kit() / LATER, PROG, {"rows": []})["rows"] if not x["done"]]
    me = kd.owner().lower() if kd.owner() != "Owner" else ""
    field = kd.setting(kd.read(tri.SETUP), "My name or address")
    if field and not field.lower().startswith(("not set", "optional")):
        me = field.split(".")[0].strip().lower()
    pri, dele, by, off, back = tri.setup_names("Priority senders"), tri.setup_names("Delegated topics"), {}, [], []
    threads = {}
    for m in msgs:                                         # a thread once, at its newest
        k = kd.norm_subject(m["subject"]).lower() or _key(m)
        if k not in threads or (m.get("when") or dt.datetime.min) > (threads[k].get("when") or dt.datetime.min):
            threads[k] = m
    for k, m in threads.items():
        x = next((x for x in later if x["key"] == k), None)
        if x:
            why = state_of(x, msgs, kd.today())
            (back if why else off).append((m, why))
            if not why:
                continue
        a, why = tri.classify(m, me, pri, dele)
        by.setdefault(a, []).append((m, why))
    left, sitting, over = sit, [], {}
    for kind, title, cost in GROUPS:
        for m, why in sorted(by.get(kind, []), key=lambda x: x[0].get("when") or dt.datetime.min):
            if left >= cost:
                sitting.append((title, m, why))
                left -= cost
            else:
                over[title] = over.get(title, 0) + 1
    print(f"{len(msgs)} messages, {len(threads)} threads" + (f", {len(off)} put off and waiting" if off else "") + f". One sitting of {sit} minutes clears {len(sitting)}:")
    for m, why in back:
        print(f"  Back: {kd.clip(m['subject'], 60)} ({why})")
    title = None
    for t, m, why in sitting:
        if t != title:
            title = t
            print(f"\n{t}")
        print(f"  {m['n']}. {kd.clip(m['sender'], 28)}: {kd.clip(m['subject'] or '(no subject)', 70)}" + (f" ({why})" if t in ("Decisions", "Short answers") else ""))
    if over:
        print("\nNext sitting: " + "; ".join(f"{n} in {t.split(' (')[0].lower()}" for t, n in over.items()))
    p = desk.kit() / STATE
    was = kit_ledger.load(p, {}, desk=PROG)
    now = sorted(threads)
    if was.get("threads"):
        gone, new = len(set(was["threads"]) - set(now)), len(set(now) - set(was["threads"]))
        print(f"\nSince {kd.fmt(dt.date.fromisoformat(was['on']))}: {gone} cleared, {new} new, {len(now)} left (from {len(was['threads'])}).")
    import hashlib
    kit_ledger.save(p, {"on": kd.today().isoformat(), "threads": now if len(now) < 3000 else [hashlib.sha1(k.encode()).hexdigest()[:12] for k in now]}, desk=PROG)
    print(f'Kit moves and answers nothing. To put one off: {PROG} later "SUBJECT" --until-reply NAME | --until-file | --until DAY')
    return 0
