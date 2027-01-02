"""kit_onelog: one log (1.10), for `kit-logs one`: what ran, what it touched, what it sent or asked, and what failed, in one list and one form.

Every part of Kit goes on writing its own record; this only reads them, and puts what they say side by side.

  rows(kit, first, last)    ([{"at", "kind", "who", "what", "failed", "where"}], [what couldn't be read, in words]), the earliest first:
                              ran       a scheduled run's tries (the day's log), and each model run's cost (the cost ledger)
                              touched   what a command changed (the copies kit-undo keeps)
                              sent      a text to your phone, a document that went to another model, a job on another model
                              asked     what an outside system was asked (the connector guard's audit log, and PPM Express's own)
                              error     an error a command went on from
                            WHERE is the record itself, from Kit's folder, so what isn't said here can be looked up there
  place(rel)                a changed file, by the folder it's in: never the file's own name when it's in a folder, since that can be a person's

A text's words, a record's, a request's, a document's name, and an error's message are never in it: only the kind, how many, and where. It
doesn't open them to say so, except that a text and its time are on one line of one file, so that line is read and the words dropped.
Standard library only; read only.
"""
import datetime as dt
import json
import os
import pathlib
import re

import kit_attempts
import kit_closed
import kit_costs
import kit_privacy

KINDS = ("ran", "touched", "sent", "asked", "error")
PLAIN = re.compile(r"[\w@.:/ -]{1,60}")
LOGS = ".install/logs"
SAID = {"reply": "a reply to a text of yours", "held": "texts held for the rest day", "other": "a text one of Kit's commands sent", "": "a text"}


def _word(x, other="something"):
    """X when it's a plain name one of Kit's programs wrote (a command, a tool, a model), else OTHER: a record can be edited, or damaged."""
    x = str(x or "").strip()
    return x if PLAIN.fullmatch(x) else other


def _when(x):
    """A record's time as this computer's own, or None."""
    try:
        t = dt.datetime.fromtimestamp(x) if isinstance(x, (int, float)) else dt.datetime.fromisoformat(re.sub(r"Z$", "+00:00", str(x)))
        return t.astimezone().replace(tzinfo=None) if t.tzinfo else t
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def _n(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def place(rel):
    if rel.startswith("~"):
        return "Claude Code's settings"
    parts = str(rel).split("/")
    if len(parts) == 1:
        return rel if rel in kit_privacy.FILES else "a file at the top of Kit's folder"
    if parts[0] == ".install":
        return "Kit's own records and settings"
    known = parts[0] in kit_privacy.FOLDERS or any(f.split("/")[0] == parts[0] for f in kit_closed.FOLDERS)
    return parts[0] + "/" if known else "a folder of your own"


class _Read:
    def __init__(self, kit, first, last):
        self.kit, self.first, self.last, self.out, self.bad = pathlib.Path(kit), first, last, [], []

    def add(self, at, kind, who, what, where, failed=False):
        if at and self.first <= at.date() <= self.last:
            self.out.append({"at": at, "kind": kind, "who": who, "what": what, "failed": bool(failed), "where": where})

    def at(self, path):
        try:
            return pathlib.Path(path).relative_to(self.kit).as_posix()
        except ValueError:
            return pathlib.Path(path).name

    def lines(self, path):
        """The records in a file of one to a line. One that can't be read, or a line that isn't one, is said and never passed over."""
        try:
            text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return []
        except OSError as e:
            self.bad.append(f"{self.at(path)} can't be read ({e.strerror or type(e).__name__})")
            return []
        out, n = [], 0
        for ln in text.splitlines():
            if not ln.strip():
                continue
            try:
                r = json.loads(ln)
            except ValueError:
                r = None
            if isinstance(r, dict):
                out.append(r)
            else:
                n += 1
        if n:
            self.bad.append(f"{_n(n, 'line')} of {self.at(path)} can't be read")
        return out

    def days(self):
        d = self.first
        while d <= self.last:
            yield d
            d += dt.timedelta(days=1)

    def months(self):
        return sorted({f"{d:%Y-%m}" for d in self.days()})

    def runs(self):
        for day in self.days():
            where = f"{LOGS}/{day}.log"
            log = kit_attempts.lines(self.kit, day)
            ends = {i: (w, m.group(1), int(m.group(2))) for i, (w, t) in enumerate(log) if w for m in [re.match(rf"end ({kit_attempts.MODE}) rc=(-?\d+)", t)] if m}
            modes = sorted({m.group(1) for w, t in log if w for m in [re.match(rf"start ({kit_attempts.MODE})", t)] if m})
            for mode in modes:
                for a in kit_attempts.attempts(self.kit, day, mode):
                    ends.pop(a["at"][2], None)
                    how = {"ok": "done", "failed": f"FAILED (exit {a['rc']})", "timeout": "FAILED: it ran out of time",
                           "unfinished": "has no end in the log: it was stopped, or is going still"}[a["outcome"]]
                    took = f" in {_n(max(1, round(kit_attempts.apart(a['start'], a['end']) / 60)), 'minute')}" if a["end"] else ""
                    self.add(a["start"], "ran", f"the {mode} run", ("a test, " if a["test"] else "") + how + took, where, a["outcome"] in ("failed", "timeout"))
                    for when, step, status, _detail in a["steps"]:
                        if status in ("failed", "timeout"):
                            self.add(when, "ran", f"the {mode} run", f"its step {_word(step)} {'FAILED' if status == 'failed' else 'FAILED: it ran out of time'}",
                                     f"{LOGS}/steps/{day}-{mode}.jsonl", True)
            for w, mode, rc in ends.values():                # its start was torn out of the log: it had no row at all (1.10.2)
                self.add(w, "ran", f"the {mode} run", ("done" if not rc else f"FAILED (exit {rc})") + "; the log doesn't have its start", where, rc != 0)
        for r in self.lines(self.kit / kit_costs.LEDGER):
            bad = r.get("is_error") is True or r.get("rc") not in (0, None, "0")
            self.add(_when(r.get("date")), "ran", _word(r.get("mode"), "a run"), f"a model run on {_word(r.get('model'), 'a model it does not name')}, "
                     + (f"about ${kit_costs.cost(r):,.2f}" if r.get("cost_usd") is not None else "its cost not recorded") + (", and it FAILED" if bad else ""), kit_costs.LEDGER, bad)

    def changes(self):
        import kit_undo
        for e in kit_undo.entries(str(self.kit)):
            by = {}
            for f in e["files"]:
                by[place(f["path"])] = by.get(place(f["path"]), 0) + 1
            what = ", ".join(p if n == 1 and not p.endswith("/") else f"{_n(n, 'file')} in {p}" for p, n in sorted(by.items()))
            who = _word(str(e["what"]).split(" ")[0], "a command")           # its name alone: the word after it can be one you typed
            self.add(_when(e["at"]), "touched", who, "changed " + (what or "a file") + (", in a scheduled run" if e["scheduled"] else ""), f".install/undo/{e['id']}")

    def texts(self):
        import kit_texts
        path = self.kit / ".install/textback/sent-texts.jsonl"
        for p in [path] + kit_texts._waiting(path):
            for r in self.lines(p):
                source = str(r.get("source") or "")
                what = SAID.get(source) or (f"the {source} run's text" if re.fullmatch(r"[a-z][a-z@-]{1,30}", source) else "a text")
                self.add(_when(r.get("t")), "sent", "Kit", what + " (its words are not shown here)", self.at(p))

    def audit(self):
        """The folders the audit logs are in: the guard's own setting, the library's, and Kit's."""
        import kit_daily
        out = [self.kit / "audit"]
        p = self.kit / "memory/context/connector-guard.json"
        try:
            told = json.loads(p.read_text(encoding="utf-8-sig")).get("audit_dir")
            out += [pathlib.Path(os.path.expanduser(str(told)))] if told else []
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError):
            self.bad.append(f"{self.at(p)} can't be read, so an audit log it names may be missing here")
        lib = kit_daily.library_root()
        out += [lib / "audit"] if lib else []
        seen = {}
        for d in out:
            seen.setdefault(os.path.realpath(d), d)
        return list(seen.values())

    def outside(self):
        for folder in self.audit():
            for month in self.months():
                p, groups = folder / f"connectors-{month}.jsonl", {}
                for r in self.lines(p):
                    at, m = _when(r.get("time")), re.match(r"mcp__(.+?)__", str(r.get("tool") or ""))
                    how = "refused by the guard" if r.get("event") == "pre" and r.get("decision") == "deny" else "failed" if r.get("event") == "post" and r.get("is_error") else \
                        "asked" if r.get("event") == "pre" else ""
                    if at and how and self.first <= at.date() <= self.last:
                        g = groups.setdefault((at.date(), at.hour, _word(r.get("agent"), "an agent"), _word(m.group(1) if m else "", "a connector"), how), [at, 0])
                        g[1] += 1
                for (_d, _h, agent, server, how), (at, n) in groups.items():
                    self.add(at, "asked", agent, f"{server}, {_n(n, 'request')}" + ("" if how == "asked" else f" {how.upper() if how == 'failed' else how}"), self.at(p), how != "asked")
                p = folder / f"ppmx-{month}.jsonl"
                for r in self.lines(p):
                    if r.get("tool"):
                        bad = str(r.get("outcome") or "ok").lower() not in ("ok", "allowed", "success")
                        self.add(_when(r.get("ts")), "asked", "PPM Express", f"{_word(r['tool'])}, {'a change' if r.get('write') else 'reading only'}"
                                 + (f": NOT done ({_word(r.get('outcome'), 'see the log')})" if bad else ""), self.at(p), bad)
                p = folder / f"models-{month}.jsonl"
                for r in self.lines(p):
                    how, act = _word(r.get("outcome"), "how it went isn't recorded"), {"send": "a document to", "prompt-file": "a prompt saved for you to paste into", "import": "an answer you brought back from"}
                    self.add(_when(r.get("ts")), "sent", "a second opinion", f"{act.get(r.get('action'), 'something to')} {_word(r.get('model') or r.get('profile'), 'a model')}: "
                             + ("done" if how == "ok" else how if how == "cut off" else f"NOT done ({how})"), self.at(p), how not in ("ok", "cut off"))
        for month in self.months():
            p = self.kit / LOGS / f"lane-{month}.jsonl"
            for r in self.lines(p):
                bad = r.get("outcome") != "ok"
                self.add(_when(r.get("ts") or r.get("at") or r.get("when")), "sent", "kit-lane", f"a {_word(r.get('job'), 'small')} job to {_word(r.get('model') or r.get('profile'), 'a model')}"
                         + (": FAILED" if bad else ""), self.at(p), bad)

    def errors(self):
        by, where = {}, f"{LOGS}/quiet.jsonl"
        for r in self.lines(self.kit / where):
            at = _when(r.get("at"))
            if at and self.first <= at.date() <= self.last:
                g = by.setdefault((at.date(), _word(r.get("by"), "a command"), _word(re.sub(r"\s*\(.*", "", str(r.get("where") or "")), "its code"), _word(r.get("kind"), "error")), [at, 0])
                g[1] += 1
        for (_d, who, code, kind), (at, n) in by.items():
            self.add(at, "error", who, f"went on from {kind} at {code}" + (f", {_n(n, 'time')} that day" if n > 1 else ""), where, True)


def rows(kit, first, last):
    r = _Read(kit, first, last)
    for part in (r.runs, r.changes, r.texts, r.outside, r.errors):
        part()
    return sorted(r.out, key=lambda x: x["at"]), sorted(set(r.bad))


def cmd(argv):
    """kit-logs one [--day DATE] [--days N] [--only ran|touched|sent|asked|error|failed] [--all] [--json]"""
    import kit_daily as kd
    import kit_desk as desk
    day, n, only = desk.opt(argv, "--day"), desk.opt(argv, "--days"), desk.opt(argv, "--only")
    every, as_json = desk.flag(argv, "--all"), desk.flag(argv, "--json")
    desk.done(argv, "kit-logs one [--day DATE] [--days N] [--only KIND] [--all] [--json]")
    if only and only not in KINDS + ("failed",):
        raise desk.Fail(f"--only takes one of {', '.join(KINDS)}, or failed")
    last = desk.day_of(day, past=True) if day else kd.today()
    first = last - dt.timedelta(days=desk.number(n or "1", "--days", 1, 90, True) - 1)
    got, bad = rows(desk.kit(), first, last)
    failed = sum(r["failed"] for r in got)
    counts = {k: sum(r["kind"] == k for r in got) for k in KINDS}
    show = [r for r in got if not only or (r["failed"] if only == "failed" else r["kind"] == only)]
    if as_json:
        print(json.dumps({"from": first.isoformat(), "to": last.isoformat(), "rows": [dict(r, at=r["at"].isoformat(timespec="seconds")) for r in show], "unread": bad}, indent=1))
        return 1 if bad else 0
    span = kd.fmt(last) if first == last else f"{kd.fmt(first)} to {kd.fmt(last)}"
    if not show:
        print(f"Nothing {'in' if not only else 'of that kind in'} Kit's records for {span}." + (f" There {'is 1 row' if len(got) == 1 else f'are {len(got)} rows'} of other kinds." if got else ""))
    else:
        print(f"Kit's one log, {span}: " + ", ".join(f"{v} {k}" for k, v in counts.items() if v) + (f"; {failed} failed or refused" if failed else "; nothing failed") + ".")
        cut, was = show if every else show[-80:], None
        if len(cut) < len(show):
            print(f"  ({len(show) - len(cut)} earlier; --all shows them)")
        for r in cut:
            if r["at"].date() != was:
                was = r["at"].date()
                print(f"{kd.fmt(was)}")
            print(f"  {r['at']:%H:%M}  {r['kind']:<7}  {'! ' if r['failed'] else '  '}{r['who']}: {r['what']}  [{r['where']}]")
    for b in bad:
        print(f"NOT READ: {b}.")
    print("Only what Kit wrote down: not a command that only read, a program that isn't Kit's, or mail you sent yourself. Changes are known for UNDO_DAYS and texts for "
          "SENT_TEXTS_DAYS. A run that never began is in `kit-tasks missed`.")
    return 1 if bad else 0
