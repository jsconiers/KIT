"""kit_lookahead: what a change to Kit's settings would do, before it's saved (1.8.49), for `kit-settings look` and the settings
page's Review step. Nothing is saved, sent, or run for real.

  places(kit, changes)    ({(channel, item)}, [flags], [problems]) from `kit-audience preview` of the last morning brief, with the
                          changed settings standing in (kit-sandbox try asks the same on invented records)
  look(kit, changes)      {"places": [{"place", "now", "then", "more": [...], "less": [...]}], "sections": [...], "times": [...],
                          "flags": [...], "notes": [...]}: what each place would get of the last brief, the brief's sections the
                          change turns on or off, and the times of day it moves

CHANGES is {SETTING: value}, run settings only. Standard library only.
"""
import os
import pathlib
import re
import subprocess
import sys

SHARED = pathlib.Path(__file__).resolve().parent
WHERE = {"imessage": "Your phone (iMessage)", "sms": "Your phone (text)", "onedrive": "OneDrive, for the phone", "outlook-drafts": "An Outlook draft",
         "outlook-review": "An Outlook draft, opened", "teams": "Teams", "email": "Email", "local": "This computer", "handouts": "Church handouts"}
SHOWN = 12


def channels(value):
    return [c for c in re.split(r"[,\s]+", (value or "local").strip()) if c] or ["local"]


def read_preview(text):
    got, flags, chans, section, in_flags = set(), [], [], "", False
    for ln in text.splitlines():
        m = re.match(r"^## (.*)$", ln)
        if m:
            head = m.group(1)
            in_flags = head == "Flagged"
            v = re.search(r"\((?:DELIVERY(?:_PERSONAL|_WORK)?): ([^)]*)\)", head)
            chans = channels(v.group(1)) if v else (["onedrive"] if head.startswith("OneDrive") else
                                                   ["handouts"] if head.startswith("Church handouts") else [])
            section = ""
            continue
        if in_flags:
            if ln.startswith("- "):
                flags.append(ln[2:].strip())
            continue
        if not chans or not ln.strip() or ln.strip() == "(nothing)" or ln.lstrip().startswith("_"):
            continue
        sm = re.match(r"^- \*\*(.+?)\*\*", ln)
        if sm:
            section = sm.group(1)
            continue
        item = re.sub(r"\s+_.*$", "", ln.strip()[2:] if ln.strip().startswith("- ") else ln.strip()).strip()
        if ln.startswith("  - ") and section:
            item = section + ": " + re.sub(r"^[-*]\s+", "", item)      # without the brief's own bullet
        for c in chans:
            got.add((c, item))
    return got, flags


def places(kit, changes, env=None):
    e = dict(env or os.environ, KIT_DIR=str(kit), PYTHONIOENCODING="utf-8", **{k: v for k, v in changes.items()})
    try:
        r = subprocess.run([sys.executable, str(SHARED / "bin/kit-audience"), "preview", "--run", "morning"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=e, timeout=120)
    except (OSError, subprocess.SubprocessError) as x:
        return set(), [], [f"the brief couldn't be previewed ({type(x).__name__})"]
    got, flags = read_preview(r.stdout)
    return got, flags, [] if r.returncode in (0, 1) and r.stdout else ["the brief couldn't be previewed"]


def look(kit, changes):
    import kit_producers as kp
    kit = pathlib.Path(kit)
    changes = {k: str(v) for k, v in changes.items()}
    before, after = kp.reader(kit), kp.reader(kit, changes)
    out = {"places": [], "sections": [], "times": [], "flags": [], "notes": []}
    have = sorted(p.name for p in (kit / "briefs").glob("2*.md") if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", p.name))
    sharing = [k for k in changes if k.startswith(("DELIVERY", "PUBLISH", "ONEDRIVE", "SPLIT"))]
    if sharing and have:
        day = {"KIT_TODAY": have[-1][:-3]}              # the last brief there is, today's or not
        a, fa, pa = places(kit, day)
        b, fb, pb = places(kit, dict(day, **changes))
        out["notes"] += sorted(set(pa + pb))
        for c in sorted({c for c, _i in a | b}):
            more, less = sorted(i for x, i in b - a if x == c), sorted(i for x, i in a - b if x == c)
            out["places"].append({"place": WHERE.get(c, c), "now": sum(x == c for x, _i in a), "then": sum(x == c for x, _i in b),
                                  "more": more[:SHOWN], "less": less[:SHOWN], "more_n": len(more), "less_n": len(less)})
        out["flags"] = [f for f in fb if f not in fa]
        out["notes"].append(f"The places are worked out on the last brief, {have[-1][:-3]}.")
    elif sharing:
        out["notes"].append("There's no brief yet to show it on.")
    for p in kp.PRODUCERS:
        if not p.switch or p.switch[0] not in changes:
            continue
        was, now = kp.is_on(p, before), kp.is_on(p, after)
        if was != now:
            n, when = kp._said(kit, p.name)
            runs = " and ".join({"morning": "the morning brief", "weekly": "the weekly review"}[m] for m in p.modes)
            out["sections"].append({"section": p.about, "on": now, "runs": runs, "last": when[:10], "lines": n})
    for k, v in changes.items():
        if re.search(r"HOURS|_AT$|_TIME$|BEDTIME|QUIET", k) and re.search(r"\d{1,2}:\d{2}", before(k) + v):
            out["times"].append({"setting": k, "now": before(k) or "not set", "then": v or "not set"})
    if not (out["places"] or out["sections"] or out["times"] or out["flags"]):
        out["notes"].append("These settings don't change who gets what, which sections the brief has, or a time of day. Their help says what they do.")
    return out


def text(got):
    lines = []
    for p in got["places"]:
        if not p["more_n"] and not p["less_n"]:
            lines.append(f"{p['place']}: the same {p['now']} item{'s' if p['now'] != 1 else ''}.")
            continue
        lines.append(f"{p['place']}: {p['now']} item{'s' if p['now'] != 1 else ''} now, {p['then']} with the change.")
        lines += [f"  + {x[:140]}" for x in p["more"]] + ([f"  + and {p['more_n'] - len(p['more'])} more"] if p["more_n"] > len(p["more"]) else [])
        lines += [f"  - {x[:140]}" for x in p["less"]] + ([f"  - and {p['less_n'] - len(p['less'])} more"] if p["less_n"] > len(p["less"]) else [])
    for s in got["sections"]:
        lines.append(f"{s['section']}: {'added to' if s['on'] else 'gone from'} {s['runs']}"
                     + (f" (it last had {s['lines']} line{'s' if s['lines'] != 1 else ''}, {s['last']})" if s["last"] and not s["on"] else "") + ".")
    lines += [f"{t['setting']}: {t['now']}, then {t['then']}." for t in got["times"]]
    return lines + [f"Look at this: {f}" for f in got["flags"]] + got["notes"]
