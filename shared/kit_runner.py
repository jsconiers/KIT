"""kit_runner: what a scheduled run decides, decided once for the Mac's runner (run.sh) and Windows's (run.ps1) (1.10).

Each runner had these rules written out in its own language, and they had drifted apart. The runners keep what belongs to the computer:
starting programs, the run lock, the time limits, and sending. They ask here for the rest, one decision at a time:

  settings   the switches and numbers a run goes by, each one usable: a number that isn't one is the usual one, and that's said
  start      whether this run begins at all: paused, switched off, asked for wrongly, a skip day, done already, too early or too late
  budget     what the budget check's answer means for this run: go on, be skipped, or write the brief with no model
  retry      whether a model run that failed is tried once more, and why
  first      the runner's own steps before the model, in order (1.10.1)
  lock       one look at the run locks, held under the runner's guard (1.10.1): take one and by what name, wait and for which run, or nothing to do;
             and the locks of runs that ended, which the runner clears
  send       what goes out at a run's end (1.10.1): its text, nothing (a closed market), or a notice that it didn't finish, and the words
  sent       what the sender's answer means (1.10.1): whether the day is done, and whether the text is kept to be sent again
  clock      the computer's two clocks, and how long it slept since they were last read. The runner tells no time asleep without it

  python3 kit_runner.py settings --file CONFIG --mode MODE [--platform windows]
  python3 kit_runner.py start --kit KIT --file CONFIG --mode MODE --now 2026-12-29T07:45:00 [--platform windows]
  python3 kit_runner.py budget --kit KIT --file CONFIG --mode MODE --for MODE --line LINE --code N [--resend]
  python3 kit_runner.py retry --file CONFIG --code N [--timed-out] [--text] [--limited] FILE...
  python3 kit_runner.py clock [--since "A B"]
  python3 kit_runner.py first --file CONFIG --mode MODE [--platform windows]
  python3 kit_runner.py lock --kit KIT --file CONFIG --mode MODE --now NOW --limit SECONDS --pid PID [--test]
  python3 kit_runner.py send --mode MODE --code N --limit SECONDS --key SETTING --log "WHERE THE LOG IS" [--timed-out] TEXTFILE
  python3 kit_runner.py sent --mode MODE --code N [--platform windows]

The answer is lines of KEY, a tab, and a value, between "kit-runner 1 DECISION" and "end N", N being how many lines there are. A runner
takes nothing from an answer that isn't whole, that it doesn't know, or that doesn't come in 20 seconds: it says so in the day's log,
decides that and everything after it by its own rules, which are 1.9.13's, and doesn't ask again in that run. So a change here goes in
those rules too; tests/test_1110_runner.py and test_1101_runner.py run both and say where they differ.

It only reads. Standard library only.
"""
import datetime as dt
import os
import pathlib
import re
import sys
import time

import kit_runconfig

# A number: what's usual, and the least it can be. One below the least is the least when that's 0 (a wait of less than nothing is none)
# and the usual one otherwise. A day is the most.
NUMBERS = {"RUN_TIMEOUT": (1200, 1), "RUN_TIMEOUT_WEEKLY": (3000, 1), "RUN_TIMEOUT_WORKLIST": (900, 1), "RUN_TIMEOUT_EOD": (300, 1), "RUN_LOCK_WAIT": (1800, 0),
           "RUN_LOCK_STALE": (10800, 1), "RETRY_DELAY": (120, 0), "CONNECTION_WAIT": (300, 0), "CONNECTOR_CHECK_TIMEOUT": (120, 1), "CONNECTOR_FAIL_STREAK": (2, 1),
           "RUN_ALERTS_TIMEOUT": (60, 1), "CALENDAR_CACHE_TIMEOUT": (90, 1), "HOOK_TIMEOUT": (60, 1), "BRIEF_PREP_LIMIT": (220, 30)}
MOST = {"BRIEF_PREP_LIMIT": 7200}
DAY = 86400
# A switch: how it is when nothing's set. One that's usually on is off only when it says off, and the other way about, as both runners had it.
SWITCHES = {"EOD": "on", "RUN_TOGETHER": "on", "RETRY_ON": "on", "CONNECTION_CHECK": "on", "DEGRADED_MODE": "on", "USAGE_LIMIT_GUARD": "on", "RUN_ALERTS": "on",
            "OUTLOOK_CHECK": "on", "CALENDAR_CACHE": "on", "CONNECTOR_CHECK": "on", "RUN_AWAKE": "on", "EOD_MODEL": "off", "QUIET_DAY": "off", "AUDIO_BRIEF": "off",
            "DEMAND_REFRESH": "off", "TICKET_WATCH": "off", "REG_WATCH": "off"}


class Conf:
    """The config file as this computer's runner reads it: on a Mac the file first and then the environment, on Windows the file alone."""

    def __init__(self, file, platform="mac"):
        self.file, self.mac = kit_runconfig.read(file), platform != "windows"

    def of(self, key):
        v = self.file[key] if key in self.file else os.environ.get(key, "") if self.mac else ""
        return v.strip()

    def shells(self, key):
        """Whether only a shell can say what it comes to (RUN_TIMEOUT=$((20*60))): the Mac's runner has the answer already."""
        return self.mac and key in self.file and bool(re.search(r"[$`]", self.file[key]))

    def switch(self, key):
        usual, v = SWITCHES[key], self.of(key).lower()
        return v if v in ("on", "off") else usual

    def number(self, key, mode=""):
        """(the number, what's wrong with the one that's set or "")."""
        usual, least = NUMBERS[key]
        usual = 900 if key == "BRIEF_PREP_LIMIT" and mode == "weekly" else usual
        v = self.of(key)
        if not v:
            return usual, ""
        if re.fullmatch(r"[+-]?[0-9]{1,9}", v):
            n = int(v)
            if least == 0 and n < 0:
                return 0, ""
            if least <= n <= MOST.get(key, DAY):
                return n, ""
        return usual, f"{key} is set to {v[:40]!r}, which isn't a number of {'times' if key == 'CONNECTOR_FAIL_STREAK' else 'seconds'} it can use, so it's {usual}"


def settings(conf, mode):
    out, notes = [], []
    for key in NUMBERS:
        if not conf.shells(key):
            n, wrong = conf.number(key, mode)
            out.append((key, n))
            notes += [wrong] if wrong else []
    for key, usual in SWITCHES.items():
        if not conf.shells(key):
            out.append((key, conf.switch(key)))
            if conf.of(key) and conf.of(key).lower() not in ("on", "off"):
                notes.append(f"{key} is set to {conf.of(key)[:40]!r}, which is neither on nor off, so it's {usual}")
    return out + [("note", x) for x in notes]


def start(kit, conf, mode, now, platform="mac"):
    """[("do", "run" | "skip" | "refuse"), ("test", "yes" | "no"), ("say", why, for the log)]. In the order the Mac's runner asks: the pause
    comes before everything, a replay asks for none of the once-a-day rules, and a test run for none but the journal's."""
    kit = pathlib.Path(kit)
    logs, day = kit / ".install/logs", now.date().isoformat()

    def answer(do, say="", test="no"):
        return [("do", do), ("test", test), ("say", say)]
    if (kit / ".install/PAUSED").exists():
        try:
            why = (kit / ".install/PAUSED").read_text(encoding="utf-8-sig", errors="replace").split("\n")[0].strip()
        except OSError:
            why = ""
        return answer("skip", f"{mode} run skipped: Kit is paused ({why}); kit-pause resume to restart")
    if mode == "eod" and conf.switch("EOD") == "off":
        return answer("skip", "eod: nothing to do: EOD is off")
    if mode == "replay":
        if os.environ.get("KIT_REPLAY_RUN") not in ("morning", "weekly") or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", os.environ.get("KIT_REPLAY_DATE") or ""):
            return answer("refuse", "replay run refused: KIT_REPLAY_RUN and KIT_REPLAY_DATE must be set (kit-replay sets them)")
        return answer("run")
    if mode == "journal" and now.hour < 16:
        return answer("skip", "journal run skipped: before the close")
    if (kit / f".install/platform/{platform}/morning/test-run").is_file():
        return answer("run", test="yes")
    if mode != "weekly" and str(now.isoweekday()) in conf.of("SKIP_DAYS").split():
        return answer("skip", f"{mode}: nothing to do: SKIP_DAYS has today ({now.isoweekday()})")
    if (logs / (f"{day}.done" if mode == "morning" else f"{day}.{mode}.done")).exists():
        return answer("skip", f"{mode}: nothing to do: today's is done")
    if mode == "open" and now.hour >= 12:
        return answer("skip", "open run skipped: too late in the day")
    return answer("run")


def budget(kit, conf, mode, ess, line, code, resend=False):
    """[("level", "ok" | "warn" | "stop"), ("pct", "97%" or ""), ("known", whether kit-cost answered), ("do", "run" | "skip"), ("say", for the log),
    ("why", for the run's record), ("degrade", why the brief is written with no model, or "")]. ESS is the run it counts as: a replay counts as
    the one it replays."""
    words = line.split()
    known = bool(words) and words[0] in ("ok", "warn", "stop")
    level = words[0] if known else "ok"
    pct = words[1].rstrip(";")[:12] if known and len(words) > 1 else ""
    most, do, say, why, degrade = conf.of("COST_STOP_PCT") or "95", "run", "", "", ""
    if level == "stop" and not resend and ess.lower() not in (conf.of("COST_ESSENTIAL_MODES") or "morning").lower().split():
        do, say, why = "skip", f"{mode} run skipped: {pct} of the monthly budget used (stop at {most}%)", f"{pct} of the monthly budget used"
    elif level == "stop" and ess == "morning" and conf.switch("DEGRADED_MODE") == "on" and (pathlib.Path(kit) / ".install/shared/bin/kit-degraded").is_file():
        degrade = f"{pct} of this month's budget is used (stop at {most}%)"
    return [("level", level), ("pct", pct), ("known", "yes" if known else "no"), ("do", do), ("say", say), ("why", why), ("degrade", degrade)]


NEVER = re.compile(r"permission|not allowed|denied|refus|policy", re.I)
# Most specific first, so the log names the actual cause.
PASSING = [re.compile(p, re.I | re.M) for p in (
    r"overload(ed)?", r"rate.?limit(ed)?", r"too many requests", r"(?<![0-9])(429|500|502|503|504|529)(?![0-9])", r"service unavailable", r"temporarily unavailable",
    r"ECONNRESET|ECONNREFUSED|ETIMEDOUT|ENOTFOUND", r"network (error|is unreachable)", r"connection (reset|refused|error)", r"api error")]


def retry(conf, code, timed_out, text, limited, said):
    """[("do", "retry" | "no"), ("why", the words that say it will pass)]. Once, after a failure that wrote nothing and looks passing: never
    after the time limit, a usage limit (it doesn't lift in two minutes), or a refusal, and never when the run itself ended well."""
    if code != 0 and not (timed_out or text or limited) and conf.switch("RETRY_ON") == "on" and not NEVER.search(said):
        for p in PASSING:
            m = p.search(said)
            if m:
                return [("do", "retry"), ("why", m.group(0).strip())]
    return [("do", "no"), ("why", "")]


FIRST = ("outlook", "calendar", "health", "audit", "connectors", "alerts", "dates", "renewals", "missing", "hooks", "sections")


def first(conf, mode, platform="mac"):
    """[("steps", words)]: what the runner does itself before the model, in order. The morning brief and the weekly review have such steps, and no
    other run does. Outlook comes first, since the calendar's copy depends on what it says; there's no such check on Windows."""
    off = set() if mode in ("morning", "weekly") else set(FIRST)
    off |= {"missing"} if mode == "morning" else {"connectors"}
    off |= {step for step, key in (("outlook", "OUTLOOK_CHECK"), ("calendar", "CALENDAR_CACHE"), ("connectors", "CONNECTOR_CHECK")) if conf.switch(key) == "off"}
    off |= {"outlook"} if platform == "windows" else set()
    return [("steps", " ".join(s for s in FIRST if s not in off))]


def lock(kit, conf, mode, now, most, pid, test=False):
    """[("do", "take" | "wait" | "nothing"), ("lock", the folder's name to take, or the one in the way), ("holder", the run that has it), ("shares", what this
    run writes), ("clear", the locks of runs that ended), ("say", why there's nothing to do)]. What a run ended by, and who shares what, is kit_runs'."""
    import kit_runs
    logs, clear, going = pathlib.Path(kit) / ".install/logs", [], []
    for r in kit_runs._locks(kit):
        (clear if kit_runs.state(r, most)[0] == "ended" else going).append(r)
    mine = kit_runs.shares(kit, mode) if conf.switch("RUN_TOGETHER") == "on" else {"all"}

    def answer(do, name, holder="", say=""):
        return [("do", do), ("lock", name), ("holder", holder), ("shares", " ".join(sorted(mine))), ("clear", " ".join(x.folder.name for x in clear)), ("say", say)]
    for r in going:
        if r.mode == mode or "all" in mine | r.shares or mine & r.shares:
            return answer("wait", r.folder.name, r.mode)
    name = ".run.lock" if all(r.folder.name != ".run.lock" for r in going) else f".run.lock.{mode}"
    if mode != "replay":
        try:
            other = int((logs / f".sending-{mode}").read_text(encoding="utf-8-sig").strip())
        except (OSError, ValueError):
            other = 0
        if other > 1 and other != pid and kit_runs.alive(other):
            return answer("nothing", name, mode, f"another {mode} run is waiting for quiet hours to end to send its text; nothing to do")
        day = now.date().isoformat()
        if not test and (logs / (f"{day}.done" if mode == "morning" else f"{day}.{mode}.done")).exists():
            return answer("nothing", name, mode, f"another {mode} run finished while this one waited for the lock; nothing to do")
    return answer("take", name)


def send(mode, code, timed_out, most, key, log, text):
    """[("do", "text" | "none" | "notice"), ("say", for the log), ("step" and "detail", for the run's record, when nothing of the run's own goes), ("done",
    "yes" | "no"), ("notice", its words)]. A text that was written goes, even from a run stopped at its limit: the file is written in one step."""
    said = text.strip()
    if said in ("MARKET CLOSED", "NO TEXT"):
        return [("do", "none"), ("say", f"{said}: no delivery"), ("step", "none"), ("detail", said), ("done", "yes"), ("notice", "")]
    if said:
        return [("do", "text"), ("say", ""), ("step", ""), ("detail", ""), ("done", "no"), ("notice", "")]
    why = (f"hit its {most // 60}-minute limit and stopped before writing anything. Raise {key} in the config if it keeps happening." if timed_out else
           f"didn't finish (rc={code}).")
    return [("do", "notice"), ("say", "sent failure notice"), ("step", "none"), ("detail", "no text, so a failure notice went instead"), ("done", "no"),
            ("notice", f"Kit's {mode} run {why} Log: {log}")]


def sent(mode, code, platform="mac"):
    """[("done", "yes" | "no"), ("keep", "yes" | "no"), ("say", for the log), ("step", ...), ("detail", ...)] for what deliver.py answered. 3: a side went and
    another didn't, or may have gone. Then the day is done all the same, since running again would send what went twice."""
    where = f"briefs/unsent-{mode}.txt".replace("/", chr(92) if platform == "windows" else "/")
    if code == 0:
        return [("done", "yes"), ("keep", "no"), ("say", "delivered"), ("step", "delivered"), ("detail", "")]
    if code == 3:
        return [("done", "yes"), ("keep", "yes"), ("say", "delivered in part, or a side needs checking; what didn't go is kept for kit-replay --resend"), ("step", "failed"),
                ("detail", f"delivered in part; the side that didn't go is kept in {where}")]
    return [("done", "no"), ("keep", "yes"), ("say", "delivery failed"), ("step", "failed"), ("detail", f"kept in {where}")]


def clocks():
    """(seconds since the computer started, the same less the time it was asleep), or None where there's no telling."""
    try:
        if sys.platform == "darwin":
            return time.clock_gettime(time.CLOCK_MONOTONIC_RAW), time.clock_gettime(time.CLOCK_UPTIME_RAW)
        if hasattr(time, "CLOCK_BOOTTIME"):
            return time.clock_gettime(time.CLOCK_BOOTTIME), time.clock_gettime(time.CLOCK_MONOTONIC)
    except OSError:
        pass
    return None


def slept(then, now):
    """The whole seconds asleep between two readings of clocks(). A clock that's put forward or back changes neither, so it isn't counted."""
    return max(0, round((now[0] - then[0]) - (now[1] - then[1])))


def clock(since=""):
    now = clocks()
    if not now:
        return [("mark", ""), ("asleep", 0)]
    then = [float(x) for x in since.split()] if since else now
    return [("mark", f"{now[0]:.3f} {now[1]:.3f}"), ("asleep", slept(then, now) if len(then) == 2 else 0)]


def printed(decision, rows):
    lines = [f"{k}\t{re.sub(chr(92) + 's+', ' ', str(v)).strip()}" for k, v in rows]
    return "\n".join([f"kit-runner 1 {decision}"] + lines + [f"end {len(lines)}"]) + "\n"


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="kit_runner.py")
    ap.add_argument("decision", choices=("settings", "start", "budget", "retry", "clock", "first", "lock", "send", "sent"))
    for name in ("--kit", "--file", "--mode", "--now", "--for", "--line", "--since", "--key", "--log"):
        ap.add_argument(name, default="", dest=name[2:] if name != "--for" else "ess")
    ap.add_argument("--platform", default="mac", choices=("mac", "windows"))
    ap.add_argument("--code", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pid", type=int, default=0)
    for name in ("--resend", "--timed-out", "--text", "--limited", "--test"):
        ap.add_argument(name, action="store_true")
    ap.add_argument("files", nargs="*")
    a = ap.parse_intermixed_args(argv)             # the files come after the options, which plain parse_args refuses before Python 3.12
    if a.decision == "clock":
        rows = clock(a.since)
    elif a.decision == "sent":
        rows = sent(a.mode, a.code, a.platform)
    elif a.decision == "send":
        text = pathlib.Path(a.files[0]) if a.files else None
        rows = send(a.mode, a.code, a.timed_out, a.limit, a.key, a.log, text.read_text(encoding="utf-8-sig", errors="replace") if text and text.is_file() else "")
    else:
        conf = Conf(a.file, a.platform)
        if a.decision == "settings":
            rows = settings(conf, a.mode)
        elif a.decision == "start":
            rows = start(a.kit, conf, a.mode, dt.datetime.fromisoformat(a.now), a.platform)
        elif a.decision == "first":
            rows = first(conf, a.mode, a.platform)
        elif a.decision == "lock":
            rows = lock(a.kit, conf, a.mode, dt.datetime.fromisoformat(a.now), a.limit, a.pid, a.test)
        elif a.decision == "budget":
            rows = budget(a.kit, conf, a.mode, a.ess or a.mode, a.line, a.code, a.resend)
        else:
            said = "\n".join(pathlib.Path(f).read_text(encoding="utf-8", errors="replace") for f in a.files if os.path.isfile(f))
            rows = retry(conf, a.code, a.timed_out, a.text, a.limited, said)
    sys.stdout.buffer.write(printed(a.decision, rows).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
