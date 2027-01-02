"""kit_restday: a weekly rest day kept from sunset to sunset, so Kit's weekly review waits for it to end and Kit's
non-urgent texts are held until it does (1.8.18).

Settings, in Kit's config (shared/morning/config):
  REST_DAY            the day, by name (saturday, sunday, friday, ...); empty, the default, means none
  REST_DAY_BOUNDS     sunset (the default: from sunset the evening before to sunset on the day) or midnight
  REST_DAY_LAT, REST_DAY_LON
                      where sunset is worked out, in decimal degrees (north and east positive: 33.75, -84.39);
                      needed for sunset bounds
  REST_DAY_MARGIN     minutes after sunset before the day counts as over (default 10)
  REST_DAY_HOLD_TEXTS on (the default): Kit's own texts wait until the day ends and go as one text then
  WEEKLY_AFTER_REST   on (the default): a weekly review that starts during the day waits for it to end
  QUIET_HOURS         your quiet hours, every day (1.8.23): "22:00-07:00", "10pm-7am", or empty (the default, none).
                      Kit's non-urgent texts that would go out inside them wait and go as one text after they end,
                      like the rest day's; urgent ones (kit-text --urgent) and replies to your texts never wait
  QUIET_HOURS_WAIT    minutes (default 90): when the brief's text comes this close to the end of quiet hours, it
                      waits for the end and goes then, instead of waiting for the next run

Sunset is NOAA's general solar position method (refraction included, 90.833 degrees from the zenith), good to a
minute or two away from the poles; no network. Times are the computer's own local time.
"""
import collections
import contextlib
import datetime as dt
import json
import math
import os
import pathlib
import re
import sys
import kit_day
import kit_ledger
import kit_save

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
CONFIG = KIT / ".install/shared/morning/config"
HELD = KIT / ".install/state/restday-held.jsonl"
RELEASED = KIT / ".install/logs/restday-released.jsonl"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def read_config(path=None):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return dict(kit_runconfig.read(pathlib.Path(path) if path else CONFIG))


def setting(cfg, key, default=""):
    v = os.environ.get(key)
    if v is None:
        v = (cfg or {}).get(key, "")
    return (v or default).strip()


def now():
    return kit_day.now().astimezone()         # a made-up minute is this computer's local time, like the real one


def midnight(d):
    """The start of day D in this computer's local time, with that day's own offset (summer time or not)."""
    return dt.datetime.combine(d, dt.time(0)).astimezone()


def sunset_utc(day, lat, lon):
    """Sunset on DAY (a date) at LAT, LON, as an aware UTC datetime; None where the sun doesn't set or rise."""
    n = day.timetuple().tm_yday
    leap = day.year % 4 == 0 and (day.year % 100 != 0 or day.year % 400 == 0)
    g = 2 * math.pi / (366 if leap else 365) * (n - 1)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                       - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    phi = math.radians(lat)
    x = math.cos(math.radians(90.833)) / (math.cos(phi) * math.cos(decl)) - math.tan(phi) * math.tan(decl)
    if not -1 <= x <= 1:
        return None
    ha = math.degrees(math.acos(x))
    minutes = 720 - 4 * (lon - ha) - eqtime
    return dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc) + dt.timedelta(minutes=minutes)


def sunset_local(day, lat, lon):
    t = sunset_utc(day, lat, lon)
    return t.astimezone() if t else None


class Settings:
    def __init__(self, cfg=None):
        cfg = read_config() if cfg is None else cfg
        self.day = setting(cfg, "REST_DAY").lower()
        self.bounds = setting(cfg, "REST_DAY_BOUNDS", "sunset").lower()
        self.lat = self.lon = None
        try:
            self.lat = float(setting(cfg, "REST_DAY_LAT"))
            self.lon = float(setting(cfg, "REST_DAY_LON"))
        except ValueError:
            pass
        try:
            self.margin = max(0, min(int(setting(cfg, "REST_DAY_MARGIN", "10")), 120))
        except ValueError:
            self.margin = 10
        self.hold_texts = setting(cfg, "REST_DAY_HOLD_TEXTS", "on").lower() != "off"
        self.weekly_wait = setting(cfg, "WEEKLY_AFTER_REST", "on").lower() != "off"
        self.quiet, self.quiet_problem = parse_quiet(setting(cfg, "QUIET_HOURS"))
        try:
            self.quiet_wait = max(0, min(int(setting(cfg, "QUIET_HOURS_WAIT", "90")), 600))
        except ValueError:
            self.quiet_wait = 90

    def quiet_window(self, at=None):
        """(start, end) when AT (default now) is inside quiet hours, else None. Aware datetimes."""
        if not self.quiet:
            return None
        at = (at or now()).astimezone()
        (sh, sm), (eh, em) = self.quiet
        day = at.date()
        for d in (day - dt.timedelta(days=1), day):
            start = dt.datetime.combine(d, dt.time(sh, sm)).astimezone()
            end_day = d + dt.timedelta(days=1) if (eh, em) <= (sh, sm) else d
            end = dt.datetime.combine(end_day, dt.time(eh, em)).astimezone()
            if start <= at < end:
                return start, end
        return None

    def hold_window(self, at=None):
        """(start, end, kind) when Kit's non-urgent texts wait now: the rest day's (REST_DAY_HOLD_TEXTS) or quiet
        hours'; None otherwise. When both hold, the later end."""
        at = at or now()
        found = []
        w = self.current(at) if self.hold_texts else None
        if w:
            found.append((w[0], w[1], "rest day"))
        q = self.quiet_window(at)
        if q:
            found.append((q[0], q[1], "quiet hours"))
        return max(found, key=lambda x: x[1]) if found else None

    def problem(self):
        """Why the rest day can't be worked out, or None (also None when there's no rest day)."""
        if not self.day:
            return None
        if self.day not in DAYS:
            return f"REST_DAY {self.day!r} isn't a day's name (saturday, sunday, ...)"
        if self.bounds not in ("sunset", "midnight"):
            return f"REST_DAY_BOUNDS {self.bounds!r} is sunset or midnight"
        if self.bounds == "sunset":
            if self.lat is None or self.lon is None:
                return "sunset bounds need REST_DAY_LAT and REST_DAY_LON (decimal degrees)"
            if not (-66 < self.lat < 66 and -180 <= self.lon <= 180):
                return "REST_DAY_LAT is between -66 and 66 (beyond that the sun may not set), REST_DAY_LON -180 to 180"
        return None

    def window(self, around):
        """(start, end) of the rest day nearest AROUND: the one in progress, else the next one. Aware datetimes."""
        if not self.day or self.problem():
            return None
        want = DAYS.index(self.day)
        local = around.astimezone()
        for back in range(-1, 8):
            d = local.date() - dt.timedelta(days=back)
            if d.weekday() != want:
                continue
            if self.bounds == "midnight":
                start, end = midnight(d), midnight(d + dt.timedelta(days=1))
            else:
                start = sunset_local(d - dt.timedelta(days=1), self.lat, self.lon)
                end = sunset_local(d, self.lat, self.lon)
                end = end + dt.timedelta(minutes=self.margin)
            if local < end:
                if back == -1 and local < start:
                    continue
                return start, end
        # the next one after this week's has ended
        for ahead in range(1, 8):
            d = local.date() + dt.timedelta(days=ahead)
            if d.weekday() == want:
                if self.bounds == "midnight":
                    return midnight(d), midnight(d + dt.timedelta(days=1))
                return (sunset_local(d - dt.timedelta(days=1), self.lat, self.lon),
                        sunset_local(d, self.lat, self.lon) + dt.timedelta(minutes=self.margin))
        return None

    def current(self, at=None):
        """(start, end) when AT (default now) is inside the rest day, else None."""
        at = at or now()
        w = self.window(at)
        if w and w[0] <= at < w[1]:
            return w
        return None


def parse_quiet(value):
    """((start hour, minute), (end hour, minute)) from "22:00-07:00" or "10pm-7am", and a problem or None."""
    v = (value or "").strip().lower()
    if not v or v in ("off", "none"):
        return None, None
    parts = re.split(r"\s*(?:-|–|to)\s*", v)
    if len(parts) != 2:
        return None, f"QUIET_HOURS {value!r} isn't a range like 22:00-07:00"
    out = []
    for p in parts:
        m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", p.replace(".", ""))
        if not m:
            return None, f"QUIET_HOURS {value!r}: {p!r} isn't a time"
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if m.group(3):
            if not 1 <= h <= 12:
                return None, f"QUIET_HOURS {value!r}: {p!r} isn't a time"
            h = h % 12 + (12 if m.group(3) == "pm" else 0)
        if h > 23 or mi > 59:
            return None, f"QUIET_HOURS {value!r}: {p!r} isn't a time"
        out.append((h, mi))
    if out[0] == out[1]:
        return None, f"QUIET_HOURS {value!r} starts and ends at the same time"
    return (out[0], out[1]), None


def holding(cfg=None, at=None):
    """True when Kit's non-urgent texts should wait: inside the rest day (REST_DAY_HOLD_TEXTS on) or quiet hours."""
    return bool(Settings(cfg).hold_window(at))


def brief_decision(cfg=None, at=None):
    """For the brief's text: ("send", None), ("hold", end), or ("wait", seconds) when quiet hours end within
    QUIET_HOURS_WAIT minutes (and the rest day isn't holding it)."""
    s = Settings(cfg)
    at = at or now()
    w = s.hold_window(at)
    if not w:
        return "send", None
    if w[2] == "quiet hours" and (w[1] - at).total_seconds() <= s.quiet_wait * 60:
        return "wait", max(0.0, (w[1] - at).total_seconds())
    return "hold", w[1]


@contextlib.contextmanager
def _one_at_a_time():
    """A text being held and the held ones being cleared take turns (1.9.13). Ten seconds at most: a text is never lost for want of a turn."""
    with contextlib.ExitStack() as turn:
        with contextlib.suppress(kit_ledger.LedgerBusy):
            turn.enter_context(kit_ledger.locked(HELD, kit=KIT, desk="kit-restday", wait=10))
        yield


def hold(text, source="", cfg=None, at=None):
    """Keep TEXT for the end of the rest day or of quiet hours. True when held, False when neither is holding texts
    (send it now)."""
    s = Settings(cfg)
    w = s.hold_window(at)
    if not w:
        return False
    HELD.parent.mkdir(parents=True, exist_ok=True)
    with _one_at_a_time():
        new = not HELD.exists()
        with open(HELD, "a", encoding="utf-8") as f:
            f.write(json.dumps({"held": (at or now()).isoformat(timespec="seconds"), "until": w[1].isoformat(
                timespec="seconds"), "kind": w[2], "source": source, "text": text}) + "\n")
        if new and os.name != "nt":
            os.chmod(HELD, 0o600)
    return True


ASIDE = HELD.with_name(HELD.name + ".unreadable")      # lines of it that don't read, kept as they were (1.10.2)


def _lines():
    """([the held texts], [the lines that aren't one, as bytes]). OSError when the file is there and can't be opened."""
    out, bad = [], []
    try:
        raw = HELD.read_bytes()
    except FileNotFoundError:
        return out, bad
    for line in raw.split(b"\n"):
        try:
            rec = json.loads(line.decode("utf-8")) if line.strip() else None
        except ValueError:
            rec = False
        if isinstance(rec, dict) and rec.get("text"):
            out.append(rec)
        elif rec is not None or line.strip():
            bad.append(line)
    return out, bad


def _say(why):
    import kit_read
    print(f"kit-restday: {why}", file=sys.stderr)
    with contextlib.suppress(Exception):                 # kit doctor's list; a reader that may write nothing still says it
        kit_read.note_path(ASIDE if ASIDE.exists() else HELD, why, "kit-restday", KIT)


def held():
    """The texts held. What can't be read is said, never passed over, and set_aside() keeps it."""
    try:
        out, bad = _lines()
    except OSError as e:
        _say(f"the texts held for you can't be read ({e.strerror or type(e).__name__}), so none goes until they can: {HELD}")
        return []
    if bad:
        _say(f"{len(bad)} of the texts held for you can't be read: the file is damaged there. What's left of them is kept beside it: {HELD}")
    return out


def set_aside():
    """Move the lines that don't read to a file of their own, before the held texts are written again or sent. How many."""
    with _one_at_a_time():
        try:
            out, bad = _lines()
        except OSError:
            return 0
        if bad:
            was = ASIDE.read_bytes() if ASIDE.exists() else b""
            kit_save.data(ASIDE, was + b"\n".join(bad) + b"\n", 0o600)
            kit_save.text(HELD, "".join(json.dumps(r) + "\n" for r in out), 0o600)
            _say(f"{len(bad)} of the texts held for you couldn't be read, so {'it was' if len(bad) == 1 else 'they were'} never sent. What's left is in {ASIDE}")
    return len(bad)


def _label(recs):
    kinds = {r.get("kind") or "rest day" for r in recs}
    return ("Held during the rest day" if kinds == {"rest day"} else
            "Held during quiet hours" if kinds == {"quiet hours"} else "Held for you")


def batches(recs, limit=1500):
    """Everything held, packed whole and in order into texts of up to `limit` characters: [(text, records), ...].
    Each entry is numbered across the texts; a text that carries only some says which ("(1-9 of 30)"). Only an
    entry too long for a text by itself is cut (to fill its own text)."""
    if not recs:
        return []
    label, total = _label(recs), len(recs)
    room = limit - len(f"{label} ({total}-{total} of {total}): ")
    groups, cur, size = [], [], 0
    for i, r in enumerate(recs, 1):
        piece = f"({i}) " + " ".join(str(r["text"]).split())
        if len(piece) > room:
            piece = piece[:room - 3].rstrip() + "..."
        if cur and size + 1 + len(piece) > room:
            groups.append(cur)
            cur, size = [], 0
        size += len(piece) + (1 if cur else 0)
        cur.append((i, r, piece))
    groups.append(cur)
    out = []
    for g in groups:
        first, last = g[0][0], g[-1][0]
        head = (f"{label} ({total}):" if len(groups) == 1 else
                f"{label} ({first} of {total}):" if first == last else f"{label} ({first}-{last} of {total}):")
        out.append((head + " " + " ".join(piece for _, _, piece in g), [r for _, r, _ in g]))
    return out


PAGES = KIT / ".install/state/restday-pages.json"
PAGE_WAIT = 24 * 3600          # a page waiting for "more" longer than this goes with the next run anyway
MORE_ROOM = 40                 # room kept in each page for " (21 more: text Kit more)"


def pages_on(cfg=None):
    """HELD_PAGES (on by default, 1.8.29): held texts go out a page at a time, the rest on "more"."""
    if os.environ.get("HELD_PAGES"):
        return os.environ["HELD_PAGES"].strip().lower() not in ("off", "no", "0", "false")
    cfg = cfg if cfg is not None else read_config()
    return str(cfg.get("HELD_PAGES", "on")).strip().lower() not in ("off", "no", "0", "false")


def pages_state():
    try:
        return json.loads(PAGES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def set_pages_state(remaining):
    """After a page went: remember that the rest wait for "more" (or forget it when none remain)."""
    try:
        if remaining:
            PAGES.parent.mkdir(parents=True, exist_ok=True)
            kit_save.text(PAGES, json.dumps({"last_page": now().isoformat(timespec="seconds"), "remaining": remaining})
                             + "\n")
        else:
            PAGES.unlink()
    except OSError:
        pass


def waiting_for_more(recs):
    """Whether held texts are pages waiting for "more" (sent less than PAGE_WAIT ago), so a run sends nothing."""
    st = pages_state()
    if not st or not recs:
        return False
    try:
        last = dt.datetime.fromisoformat(st["last_page"])
    except (KeyError, TypeError, ValueError):
        return False
    return (now() - last).total_seconds() < PAGE_WAIT


def next_page(recs, limit=1500):
    """(text, records, remaining) for the next page of what's held: the first batch, with how many are left and how
    to get them. ("", [], 0) when nothing is held."""
    pages = batches(recs, limit - MORE_ROOM)
    if not pages:
        return "", [], 0
    text, batch = pages[0]
    remaining = len(recs) - len(batch)
    if remaining:
        text += f" ({remaining} more: text Kit more)"
    return text, batch, remaining


def combined(recs, limit=1500):
    """The first text of what's held (all of it, when it fits in one); batches() gives every text."""
    b = batches(recs, limit)
    return b[0][0] if b else ""


def maybe(recs):
    """Mark what may have gone (Messages never answered), so its next try says you may have it already (1.10.1)."""
    sent = collections.Counter(json.dumps(r, sort_keys=True) for r in recs)
    set_aside()
    with _one_at_a_time():
        _lines()                                     # one that can't be opened stops here, and isn't written over
        rows = held()
        for r in rows:
            k = json.dumps(r, sort_keys=True)
            if sent[k]:
                sent[k] -= 1
                r["maybe"] = True
        kit_save.text(HELD, "".join(json.dumps(r) + "\n" for r in rows))


def clear(recs):
    """Move what was sent to the released log, keeping anything held since."""
    RELEASED.parent.mkdir(parents=True, exist_ok=True)
    with open(RELEASED, "a", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps({"released": now().isoformat(timespec="seconds"), "held": r.get("held"),
                                "source": r.get("source")}) + "\n")
    sent = collections.Counter(json.dumps(r, sort_keys=True) for r in recs)
    set_aside()
    with _one_at_a_time():
        keep = []
        _lines()
        for r in held():
            k = json.dumps(r, sort_keys=True)
            if sent[k]:                      # one held line for each one sent (1.9.13): its twin on the next page still goes
                sent[k] -= 1
            else:
                keep.append(r)
        if keep:
            kit_save.text(HELD, "".join(json.dumps(r) + "\n" for r in keep))
        else:
            try:
                HELD.unlink()
            except OSError:
                pass
