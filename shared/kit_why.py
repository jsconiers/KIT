"""kit_why: where a line in a brief came from (1.9.0): the section it's in, what produced that section, the record it came from,
how that step of the run went, and the setting that turns it on or off. It reads what the runs already keep; no model is asked.

  lines(md)               [(line number, section, text)] of a brief
  find(rows, asked)       the rows that best match ASKED (a few words, or a line number)
  why(kit, day, run, row) {"section", "line", "producer", "command", "how", "source": [...], "step", "switch", "reads", "say"}

"how" is "word for word" (the line is in what the producer wrote), "reworded" (the model put the producer's line in its own words),
"the model" (nothing Kit wrote before the model run has it: it read the source itself), or "no trace". Standard library only.
"""
import datetime as dt
import json
import pathlib
import re

import kit_audience as ka
import kit_producers as kp
import kit_steps

# The sections the model writes from Kit's own files rather than from a producer's: the files, and the step that made them
BUILT = [(r"to-?dos?|your list|priorit|work list|today'?s? list", ["QUEUE.md"], ""), (r"meeting actions?", ["briefs/pending-actions.md", ".install/actions"], ""),
         (r"commitment", ["briefs/pending-commitments.md"], ""), (r"dates?|birthday|occasion", ["briefs/dates.txt", "dates.json"], "dates"),
         (r"renew|expir", ["briefs/renewals.txt", "expiry.json"], "renewals"), (r"alert|budget|cost", ["briefs/alerts.txt"], "alerts"),
         (r"connector", ["briefs/connectors.txt"], "connectors"), (r"calendar|meetings?|schedule", ["briefs/calendar-cache.txt"], "outlook"),
         (r"health", ["briefs/health.txt"], "health"), (r"wait", ["QUEUE.md", "briefs/awaiting.md"], ""), (r"what changed in kit", ["briefs/kit-release-notes.md"], "")]
STOP = set("the and for with from that this your you are has have was were will its not but all any one two new due today tomorrow".split())


def words(s):
    return {w for w in re.findall(r"[a-z0-9][a-z0-9'-]{2,}", (s or "").lower()) if w not in STOP}


def plain(s):
    return " ".join(re.sub(r"[*_`#>\[\]()]|^\s*(?:[-*]|\d+[.)])\s+", " ", s or "").lower().split())


def lines(md):
    out, sec = [], ""
    for i, ln in enumerate(md.splitlines(), 1):
        h = ka.HEADING.match(ln)
        if h:
            sec = h.group(2)
        elif ln.strip():
            out.append((i, sec, ln.strip()))
    return out


def find(rows, asked, limit=5):
    asked = str(asked).strip()
    if asked.isdigit():
        return [r for r in rows if r[0] == int(asked)]
    p = plain(asked)
    hit = [r for r in rows if p and p in plain(r[2])]
    if hit:
        return hit[:limit]
    w = words(asked)
    scored = sorted(((len(w & words(r[2])) / max(1, len(w)), r) for r in rows), key=lambda x: (-x[0], x[1][0]))
    return [r for s, r in scored if s >= 0.5 and s == scored[0][0]][:limit]


def _read(p):
    try:
        return pathlib.Path(p).read_text(encoding="utf-8", errors="replace")
    except (OSError, IsADirectoryError):
        return ""


def match(line, text):
    """(how, the line it's most like) of LINE in a producer's TEXT."""
    p, w, best = plain(line), words(line), (0, "")
    for ln in text.splitlines():
        if not ln.strip():
            continue
        q = plain(ln)
        if q and (p == q or len(q) > 12 and (p in q or q in p)):
            return "word for word", ln.strip()
        lw = words(ln)
        s = len(w & lw) / max(1, min(len(w), len(lw)))
        if len(w & lw) >= 2 and s > best[0]:
            best = (s, ln.strip())
    return ("reworded", best[1]) if best[0] >= 0.45 else ("", "")


def producers_of(kit, day, run):
    """{norm title: (producer's name, its text, title)} of the extra sections, from the run's own record or from briefs/."""
    out, briefs = {}, pathlib.Path(kit) / "briefs"
    for f in sorted(briefs.glob("extra-*.txt")):
        if dt.date.fromtimestamp(f.stat().st_mtime) != day:
            continue                                    # another run's
        text = _read(f)
        first = next((x for x in text.splitlines() if x.strip()), "")
        title = re.sub(r"^#+\s*", "", first).strip()
        out[ka.norm(title)] = (f.stem[len("extra-"):], text, title)
    return out


def why(kit, day, run, row):
    kit = pathlib.Path(kit)
    n, section, line = row
    made = producers_of(kit, day, run)
    out = {"line": n, "section": section, "text": line, "producer": "", "command": "", "how": "", "source": [], "step": None, "switch": "", "reads": [], "say": []}
    value = kp.reader(kit)
    key = ka.norm(section)
    hit = made.get(key)
    if hit:
        how, src = match(line, hit[1])
        out.update(producer=hit[0], how=how or "no trace")
        if src:
            out["source"].append({"file": f"briefs/extra-{hit[0]}.txt", "line": src})
    else:                                               # maybe the model moved a producer's line under another heading
        best = [(how, src, name) for name, text, _t in made.values() for how, src in [match(line, text)] if how]
        best.sort(key=lambda x: x[0] != "word for word")
        if best and (best[0][0] == "word for word"):
            out.update(producer=best[0][2], how=best[0][0], source=[{"file": f"briefs/extra-{best[0][2]}.txt", "line": best[0][1]}])
    if out["producer"]:
        p = kp.BY_NAME.get(out["producer"])
        hook = kit / ".install/brief.d" / out["producer"]
        if p:
            out["command"], out["switch"] = " ".join(p.run).replace("{mode}", run), p.switch[0] if p.switch else ""
        elif hook.is_file():
            row_ = next((r for r in kp.table(kit, value) if r["name"] == out["producer"]), {})
            out["command"] = row_.get("command", "")
        tool = out["command"].split(" ")[0]
        import kit_needs
        for folder in (pathlib.Path(__file__).resolve().parent, kit / ".install"):
            got = kit_needs.needs(tool, folder) if tool and (folder / "bin" / tool).is_file() else None
            if got:
                out["reads"] = [r for r in got["reads"] + got["writes"] if "..." not in r and not r.startswith((".install", "briefs")) and (kit / r).exists()][:6]
                break
    else:
        for rx, files, step in BUILT:
            if not re.search(rx, section, re.I):
                continue
            for rel in files:
                how, src = match(line, _read(kit / rel))
                if how:
                    out["source"].append({"file": rel, "line": src})
                    out["how"] = "word for word" if how == "word for word" else out["how"] or "reworded"
            if step:
                out["step"] = {"name": step}
            if out["source"]:
                break
        if not out["how"]:
            out["how"] = "the model"
    steps = kit_steps.latest(kit_steps.load(kit, day.isoformat(), run) or [])
    want = (out["step"] or {}).get("name") or ("model" if out["how"] in ("the model", "reworded") else "")
    if want and want in steps:
        out["step"] = {"name": want, "status": steps[want]["status"], "at": steps[want]["ts"], "detail": steps[want].get("detail", "")}
    elif out["step"] and "status" not in out["step"]:
        out["step"] = None
    out["say"] = say(out, run, day)
    return out


def say(o, run, day):
    review = "weekly review" if run == "weekly" else "morning brief"
    s = [f"Line {o['line']} of the {review} for {day:%a %d-%b}, under \u201c{o['section'] or 'the top'}\u201d."]
    if o["producer"]:
        p = kp.BY_NAME.get(o["producer"])
        s.append(f"It's from {'your own desk, ' + o['producer'] if not p else 'Kit: ' + p.about.lower()}"
                 + (f" (`{o['command']}`)" if o["command"] else "") + ".")
    if o["how"] == "word for word":
        s.append(f"That wrote it word for word ({o['source'][0]['file']})." if o["source"] else "")
    elif o["how"] == "reworded":
        s.append("The model put it in its own words. It had: \u201c" + o["source"][0]["line"][:220] + f"\u201d ({o['source'][0]['file']}).")
    elif o["how"] == "the model":
        s.append("The model run wrote it from what it read itself (mail, the calendar, or a file it opened); Kit's own files for that section don't have it.")
    else:
        s.append("The section is that desk's, but this line isn't in what it wrote: the model added it. Check it before you act on it.")
    if o["step"] and o["step"].get("status"):
        st = o["step"]
        s.append(f"That step {'went fine' if st['status'] in ('ok', 'delivered') else 'was ' + st['status']} at {st['at'][11:16]}" + (f": {st['detail']}" if st["detail"] else "") + ".")
    if o["reads"]:
        s.append("Its records: " + ", ".join(o["reads"]) + ".")
    if o["switch"]:
        s.append(f"{o['switch']} turns the section on or off (`kit-settings look {o['switch']}=off` shows what that does).")
    return [x for x in s if x]


def dump(o):
    return json.dumps(o, indent=1)
