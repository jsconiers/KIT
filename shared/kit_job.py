#!/usr/bin/env python3
"""kit_job: one delivery job for every send and retry (1.8.41).

deliver.py writes a run's job before it sends anything (briefs/unsent-MODE.job.json): the text each side gets,
frozen, with its SHA-256; each side's state; and every attempt (when, which side, which channel, what happened, and
whether a run, a resend, or you did it). A resend, from any of its doors (kit-replay --resend through run.sh or
run.ps1, kit-unsent resend), runs the same deliver.py --resend on that job: it sends exactly the texts the run
wrote, never one rebuilt from the files around them, and only to the sides that never went. A send that may have gone
(Messages didn't answer before the time ran out after the text was handed to it, or a delivery stopped part way)
needs checking: no resend repeats it unless you include it (--include-uncertain), and `kit-unsent confirm MODE`
records that it arrived. Once nothing is left, deliver.py removes the job.

A side's state: pending (not started), sending (started: a job found like this stopped part way, so it may have
gone), sent, failed (didn't go: the channel said so before anything left), uncertain (may have gone), nothing
(nothing to send), confirmed (you saw it arrive), and "sent before" (an older receipt's word for sent). kit-unsent,
kit-replay, and the brief say them as confirmed, never started, and needs checking.

The job holds the texts, so it lives in briefs/ beside the texts it keeps (owner-only, 0600), never in the logs.
Standard library only.
"""
import datetime as dt
import hashlib
import json
import pathlib
import uuid

import kit_save
import kit_day

FORMAT = 2
DONE = ("sent", "sent before", "nothing", "confirmed")
NEVER_WENT = ("pending", "failed")       # safe to send: a resend sends these
MAY_HAVE_GONE = ("uncertain", "sending")  # needs checking: sent again only when included
WORDS = {"sent": "confirmed", "sent before": "confirmed", "confirmed": "confirmed (you saw it arrive)",
         "pending": "never started", "failed": "never started", "uncertain": "needs checking",
         "sending": "needs checking", "nothing": "nothing to send"}


def sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def stamp():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def path_for(kit, mode):
    return pathlib.Path(kit) / "briefs" / f"unsent-{mode}.job.json"


def new(mode, test=False, split=False, shown=""):
    """A job for one delivery of MODE; SHOWN is the date as the run's texts and subjects give it."""
    return {"job": FORMAT, "id": uuid.uuid4().hex[:16], "mode": mode, "made": stamp(), "date": kit_day.today().isoformat(), "shown": shown,
            "test": bool(test), "split": bool(split), "sides": {}, "attempts": []}


def add_side(job, side, text=None, brief="", state="pending"):
    """A side and the text it gets, frozen; BRIEF is the full brief an Outlook draft carries (one side only)."""
    s = {"state": state, "attempts": 0}
    if text is not None:
        s["text"], s["sha256"] = text, sha(text)
        if brief:
            s["brief"], s["brief_sha256"] = brief, sha(brief)
    job["sides"][side] = s
    return s


def intact(side):
    """Whether a side's kept text (and brief) is still the one written when the job was made."""
    return ("text" in side and sha(side.get("text")) == side.get("sha256")
            and (not side.get("brief") or sha(side["brief"]) == side.get("brief_sha256")))


def attempt(job, side, channel, result, by):
    job["attempts"].append({"at": stamp(), "side": side, "channel": channel, "result": result, "by": by})


class Unreadable(Exception):
    """There's a file where a job goes, and what it says can't be read now: it may hold a message that never went."""


def load(path, strict=False):
    """The job at PATH, or None when there's none (or it isn't one). STRICT: one that's there and can't be read raises Unreadable."""
    try:
        job = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        if strict:
            raise Unreadable(f"{pathlib.Path(path).name}: {type(e).__name__}") from None
        return None
    if not isinstance(job, dict) or job.get("job") != FORMAT or not isinstance(job.get("sides"), dict):
        return None
    job.setdefault("attempts", [])
    return job


def save(path, job):
    """Written whole or not at all, owner-only."""
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    kit_save.as_json(p, job, 0o600, ensure_ascii=False)


ASIDE_DAYS = 7


def set_aside(path):
    """A new run is about to keep its job at PATH: an unfinished one there moves to unsent-MODE@WHEN (.job.json), texts,
    states, and attempts whole, so kit-unsent still lists it and it can be resent or confirmed (1.8.44, R05: the new
    run wrote over it, or removed it when it had nothing to send). One set aside over a week ago is dropped: the week
    runs from the day it was set aside, kept in the job ("aside"; 1.8.47, it went by the file's date, which is older). One that can't be
    read stays until you take it away (1.9.13)."""
    p = pathlib.Path(path)
    head = p.name[:-len(".job.json")]
    for old in p.parent.glob(f"{head}@*.job.json"):
        try:
            was = load(old, strict=True)
            if was is None:
                if dt.datetime.now().timestamp() - old.stat().st_mtime > ASIDE_DAYS * 86400:
                    old.unlink()
            elif not was.get("aside"):               # set aside by an older Kit, which didn't say when: from now
                save(old, dict(was, aside=dt.datetime.now().isoformat(timespec="seconds")))
            elif dt.datetime.now() - dt.datetime.fromisoformat(was["aside"]) > dt.timedelta(days=ASIDE_DAYS):
                old.unlink()
        except Unreadable:                       # it may be the only copy of a message: kept, and kit-unsent lists it (1.9.13; it went after a week)
            continue
        except (OSError, TypeError, ValueError):
            pass
    try:
        job, unread = load(p, strict=True), False
    except Unreadable:                       # moved as it is, which takes no reading: it may be the only copy of a message (1.9.3)
        job, unread = {}, True
    if not unread and (job is None or not left(job)):
        return None
    try:
        made = dt.datetime.fromisoformat(job["made"]).strftime("%Y-%m-%d-%H%M%S")
    except (KeyError, TypeError, ValueError):
        made = dt.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dest = p.with_name(f"{head}@{made}.job.json")
    n = 1
    while dest.exists():
        n += 1
        dest = p.with_name(f"{head}@{made}-{n}.job.json")
    # Marked where it is, then moved in one step (1.9.3): a copy made first and the first one taken away after left two jobs for one
    # message when it stopped in between.
    if unread:
        p.replace(dest)
        return dest
    save(p, dict(job, aside=dt.datetime.now().isoformat(timespec="seconds")))
    p.replace(dest)
    return dest


def key_of(path):
    """What kit-unsent calls the job at PATH: MODE, or MODE@WHEN for one a later run set aside."""
    name = pathlib.Path(path).name
    return name[len("unsent-"):-len(".job.json")] if name.startswith("unsent-") and name.endswith(".job.json") else ""


def remove(path):
    try:
        pathlib.Path(path).unlink()
    except OSError:
        pass


def due(job, include_uncertain=False):
    """The sides a resend sends: the ones that never went, and the ones that need checking only when included."""
    want = NEVER_WENT + (MAY_HAVE_GONE if include_uncertain else ())
    return [s for s, v in job["sides"].items() if v.get("state") in want]


def left(job):
    """The sides not done: never went, or need checking."""
    return [s for s, v in job["sides"].items() if v.get("state") not in DONE]


def needs_checking(job):
    return [s for s, v in job["sides"].items() if v.get("state") in MAY_HAVE_GONE]


def word(state):
    return WORDS.get(state, state)


def last_try(job, side):
    """The time of SIDE's last attempt, as HH:MM, or ""."""
    for a in reversed(job.get("attempts") or []):
        if a.get("side") == side:
            try:
                return dt.datetime.fromisoformat(a["at"]).strftime("%H:%M")
            except (KeyError, ValueError, TypeError):
                return ""
    return ""


def summary(job):
    """'personal: needs checking; work: never started': each side that's left, or "" when nothing is."""
    bits = []
    for s in left(job):
        name = "the text" if s == "all" else s
        bits.append(f"{name}: {word(job['sides'][s].get('state'))}")
    return "; ".join(bits)


def describe(job):
    """Each side, how it stands, and its attempts, for kit-unsent and kit-replay: [(side, word, attempts)]."""
    return [(s, word(v.get("state")), int(v.get("attempts") or 0)) for s, v in job["sides"].items()]
