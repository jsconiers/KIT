"""kit_sectioncost: about what each part of the brief costs in model use (1.9.3), for kit-cost sections.

  keep(kit, mode, brief, day)   one line of logs/section-cost.jsonl once a brief is written: for each section, the words the model was
                                handed for it (briefs/extra-*.txt) and the words the brief gave it. Counts and titles, never what
                                they say. Titles stay in Kit's own logs folder
  table(kit, runs, month)       [{"section", "usd", "share", "days", "words", "file"}] for RUNS, the ledger's lines, the costliest first,
                                with the part no section accounts for last ("reading and thinking for the whole brief")

A run's cost is one number, so this divides it: what the model wrote is about a fifth to a half of a run's cost, and that part goes to
the sections by the words each got; the part for what it read goes by the words each was handed; and the rest is the whole
brief's. An estimate, good for comparing sections with each other, not for a bill. Standard library only.
"""
import json
import os
import pathlib
import re

import kit_save
import kit_day

LOG = ".install/logs/section-cost.jsonl"
HEAD = re.compile(r"^#{2,3}\s+(.+?)\s*#*$")


def words(s):
    return len(re.findall(r"\w[\w'.,/-]*", s))


def key(title):
    t = re.sub(r"[*_`]|\s*\((?:personal|work|\d+)\)|\s*\[work\]", "", title, flags=re.I)
    return " ".join(re.split(r"\s*[:\u2013\u2014]\s|,\s", t)[0].split())[:60]


def parts(text):
    out, now = {}, ""
    for ln in text.splitlines():
        m = HEAD.match(ln)
        if m:
            now = key(m.group(1))
        elif now:
            out[now] = out.get(now, 0) + words(ln)
    return {k: v for k, v in out.items() if v}


def keep(kit, mode, brief, day):
    kit, given = pathlib.Path(kit), {}
    for f in sorted((kit / "briefs").glob("extra-*.txt")):
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        got = parts(t)
        # One with no heading goes by its file's name: its first line may be what it says, and that's never kept (1.9.4).
        title = next(iter(got), f"({f.stem[6:]})")
        if words(t):
            given[title] = {"file": f.stem[6:], "words": words(t)}
    run = os.environ.get("KIT_RUN_ID", "")
    row = {"date": day, "mode": mode, "run": run, "wrote": parts(pathlib.Path(brief).read_text(encoding="utf-8", errors="replace")), "given": given}
    p = kit / LOG
    old = p.read_text(encoding="utf-8", errors="replace").splitlines()[-800:] if p.is_file() else []
    old = [ln for ln in old if not (f'"date": "{day}"' in ln and f'"mode": "{mode}"' in ln and f'"run": "{run}"' in ln)]
    kit_save.text(p, "\n".join(old + [json.dumps(row, ensure_ascii=False)]) + "\n", 0o600)


def rows(kit):
    out = {}
    try:
        lines = (pathlib.Path(kit) / LOG).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for ln in lines:
        try:                                              # one damaged line costs that line (1.10), not every day after it
            r = json.loads(ln)
            out.setdefault((r["date"], r["mode"]), []).append(r)
        except (ValueError, KeyError, TypeError):
            continue
    return out


def row_of(kept, run, day, mode):
    """The sections of this very run: by its own name, or the day's only one of its kind. None when it could be more than one (1.9.4)."""
    rows_ = kept.get((day, mode), [])
    mine = [r for r in rows_ if r.get("run") and r["run"] == run.get("run_id")]
    return mine[0] if mine else rows_[0] if len(rows_) == 1 and not (run.get("run_id") and rows_[0].get("run")) else None


def split(run):
    """(the share for writing, the share for reading) of a run's cost, from its tokens; a writing token costs five times a reading one,
    a saved one written 1.25, and a saved one read 0.1."""
    n = {k: 0.0 for k in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")}
    for m in (run.get("models") or {}).values() if isinstance(run.get("models"), dict) else [run]:
        for k in n:
            n[k] += float((m or {}).get(k) or 0) if isinstance(m, dict) else 0
    out = 5 * n["output_tokens"]
    read = n["input_tokens"] + 1.25 * n["cache_write_tokens"] + .1 * n["cache_read_tokens"]
    whole = out + read
    fresh = n["input_tokens"] + n["cache_write_tokens"]
    return (out / whole, read / whole, fresh) if whole else (.35, .65, 0.0)


def table(kit, runs, briefs=True):
    kept, by, whole, used, days = rows(kit), {}, 0.0, 0, set()
    for run in runs:
        mode, day, cost = run.get("mode"), str(run.get("date", ""))[:10], float(run.get("cost_usd") or 0)
        if mode not in ("morning", "weekly") or not cost:
            continue
        r = row_of(kept, run, day, mode)
        if r is None and briefs and not kept.get((day, mode)):                          # from before 1.9.3: what the brief says is still there
            p = pathlib.Path(kit) / "briefs" / (f"{day}.md" if mode == "morning" else f"weekly-{day}.md")
            if p.is_file():
                r = {"wrote": parts(p.read_text(encoding="utf-8", errors="replace")), "given": {}}
        if not r:
            continue
        used += 1
        days.add(day)
        w, rd, fresh = split(run)
        total = sum(r["wrote"].values()) or 1
        left = cost
        final = min(1.0, total * 1.4 * 5 / max(1.0, 5 * sum_out(run)))      # the brief is only part of what the model wrote
        given = sum(g.get("words", 0) for g in r["given"].values()) * 1.4
        pool = max(fresh, given)                              # one allowance for all of them: together they never come to more than there was
        for s in set(r["wrote"]) | set(r["given"]):
            share = cost * w * final * r["wrote"].get(s, 0) / total
            g = r["given"].get(s, {}).get("words", 0) * 1.4
            share += cost * rd * g / pool if fresh else 0
            x = by.setdefault(s, {"section": s, "usd": 0.0, "days": set(), "words": 0, "file": ""})
            x["usd"] += share
            x["days"].add(day)
            x["words"] += r["wrote"].get(s, 0)
            x["file"] = r["given"].get(s, {}).get("file", "") or x["file"]
            left -= share
        whole += max(0.0, left)
    everything = whole + sum(x["usd"] for x in by.values())
    out = [dict(x, days=len(x["days"]), share=x["usd"] / everything if everything else 0) for x in by.values()]
    out.sort(key=lambda x: -x["usd"])
    return out, {"usd": everything, "whole": whole, "runs": used, "days": len(days)}


def sum_out(run):
    ms = run.get("models")
    if isinstance(ms, dict) and ms:
        return sum(float((m or {}).get("output_tokens") or 0) for m in ms.values() if isinstance(m, dict))
    return float(run.get("output_tokens") or 0)


def month(day=None):
    return (day or kit_day.today()).isoformat()[:7]
