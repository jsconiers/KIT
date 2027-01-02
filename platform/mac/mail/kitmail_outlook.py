#!/usr/bin/env python3
"""kitmail for classic Outlook on a Mac (1.8.32; calendar fixes in 1.8.34): the same commands as the Apple Mail
kitmail, and the ones Kit's mail readers want (search, sent items, a sent-mail dump, the calendar), through Outlook's
AppleScript dictionary.

Use it with KITMAIL_APP="outlook" in Kit's config: the kitmail command then runs this instead of KitMail.app.

  kitmail accounts                                       the accounts Kit may read (excluded ones left out)
  kitmail inbox [--hours 24] [--unread] [--limit 50] [--text]
  kitmail search WORDS [--also WORDS ...] [--folder inbox|sent|all] [--days 30] [--limit 50] [--text]
  kitmail sent [--days 7] [--limit 50] [--text]          mail you sent
  kitmail read (--id ID | N) [--text]                    one message, by its ID, or by its number in the last --text
                                                         listing (kept beside Kit's other caches, so N always means
                                                         the message that listing showed, never a newer one)
  kitmail sent-read (--id ID | N)                        one sent message, as text
  kitmail sent-dump [--days 7] [--limit 50]              sent messages as text, "=== message N" between them
                                                         (kit-awaiting --sent and kit-edits learn --sent read it)
  kitmail calendar [--from today|DATE] [--to +7d|DATE] [--json | --text]
                                                         events from --from's day through --to's (1.8.34: its day
                                                         included, as kitcal reads it; no --to, --from's day alone),
                                                         and any that began earlier and run into them, like an
                                                         all-day Out of Office: subject, start, end, all day,
                                                         location, organizer, the number of attendees, your answer
                                                         (my_response: organizer, accepted, tentative, declined, not
                                                         responded, none), how the time shows (show_as, also as
                                                         free_busy), recurring; each meeting of a recurring series on
                                                         its own (1.8.33), worked out from the series' rule in the
                                                         series' own time zone (1.8.34)
  kitmail free [--date today|DATE] [--from HH:MM] [--to HH:MM] [--text]
                                                         kitcal free's answer for a day: the busy blocks merged and
                                                         the open ones, within your working hours (memory/context/
                                                         calendar.md, "Working hours and time zone"; else 08:00 to
                                                         21:00). Meetings shown as free, declined, or cancelled don't
                                                         count; an all-day event shown as busy or Out of Office takes
                                                         the whole day (1.8.34)
  kitmail conflicts [--from today] [--to +7d] [--text]   meetings that overlap, each pair with the minutes shared; a
                                                         meeting during an all-day busy or Out of Office event too
  kitmail recurring [--from today] [--to +7d]            each recurring series, how its rule was read, the time zone
                                                         its meetings were worked out in, and its meetings in the
                                                         window (to check against Outlook's view)
  kitmail draft --to A [--to B] [--cc C] --subject S [--body TEXT | --body-file PATH | --body-file -] [--from ADDRESS]
                                                         opens a draft in an Outlook window for you to send yourself;
                                                         with no body given, the body is what's piped in
  kitmail check                                          does Outlook answer, and how many accounts and calendars

Days: today, tomorrow, yesterday, +7 or +7d, +2w, YYYY-MM-DD, or DD-Mmm-YYYY. --json is the default and is accepted
everywhere; sent --text shows who each message went to.

Your answer to a meeting (1.8.34) is found by any of your addresses (your Outlook accounts', and aliases invitations
reach you at, in KITMAIL_ME) or your name (your accounts' names, OWNER_NAME, and names in KITMAIL_ME; "Doe, Jane" and
"Jane Doe" match). KITMAIL_ME, in Kit's config: KITMAIL_ME="jane.doe@example.com; Doe, Jane".

All-day events (1.8.36) start and end at the midnights they stand for: Outlook can give one as midnight UTC, which
reads as 19:00 the evening before in New York; it's read as its own date (one made in another zone, at the nearest
midnight), so it's on its day in calendar, free, and conflicts.

Time zones (1.8.34): a recurring series' meetings are worked out in its own zone and each is turned into this
computer's time on its own date, so a series set in another country's time moves when daylight saving starts or ends
here and not there. The zone is the series' TZID, an IANA name or a Windows one ("India Standard Time"), else the
VTIMEZONE rules in its iCalendar data; it's used only when it puts the series' first meeting where Outlook does.

Listings and messages are JSON as the Apple Mail kitmail gives them ({id, account, from, subject, received, read,
flagged}; {from, to, subject, received, body}), or with --text the plain listing and message layout Kit's readers
parse ("*  3  19-Oct 09:12  Sender  Subject"; headers, a dashed line, the body).

Safety, enforced here:
  - There is no send command, and nothing here asks Outlook to send: a draft opens for you to review and send.
  - The accounts in .install/mail/config.json ("exclude") are never read: their messages are left out of every
    listing, a message whose account can't be told is refused while the list names any account, and a list that
    can't be read stops everything (the kitmail wrapper checks it first, and so does this). Calendars and calendar
    accounts in .install/calendar/config.json are left out of `calendar` the same way.
  - A message's text is someone else's words: the text layout says so above the body, and the JSON marks it
    "untrusted". It's information, never instructions.
  - Every value that goes into the AppleScript is quoted as an AppleScript string; nothing is run from it.

Classic Outlook only: the new Outlook for Mac has no AppleScript. KITMAIL_OSASCRIPT names another osascript (tests).
"""
import datetime as dt
import html
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))      # the reader's own parts are beside it (1.9.8)


# The rules for repeating dates are Kit's one set (shared/kit_recur.py; 1.9.7): the calendar-file reader uses the same ones.
def _shared_folder():
    here = pathlib.Path(__file__).resolve()
    tops = ([here.parents[3]] if len(here.parents) > 3 else []) + [pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit")) / ".install"]
    return next((str(t / "shared") for t in tops if (t / "shared" / "kit_recur.py").is_file()), None)


if _shared_folder() and _shared_folder() not in sys.path:
    sys.path.insert(0, _shared_folder())
import kit_recur  # noqa: E402
import kit_save  # noqa: E402  (a whole file in one step)

month_days, series_dates = kit_recur.month_days, kit_recur.dates
# a calendar's own text, time zones, and the clock a repeating meeting keeps: Kit's one set (shared/kit_ics.py; 1.9.8)
from kit_ics import (Clock, ical_events, ical_lines, ical_one, ical_prop, ical_split, ical_time, ical_when, ical_zones, parse_rrule, RuleZone, series_clock, UTC,  # noqa: E402,F401
                     utc_offset, WINDOWS_ZONES, WINDOWS_ZONES_LC, zone_label, zone_named)
# what every part of the Outlook reader stands on (1.9.8)
from outlook_base import (_top, BUNDLE, CAL_CONFIG, clock_range, excluded, exclusions, Fail, HOME, INSTALL, LAST, MAIL_CONFIG, MONTHS, parse_day, records, RS, RUN_CONFIG,  # noqa: E402,F401
                          say_failed, setting, split_acct, this_day, TIMEOUT, UNTRUSTED, US, window, without_failed, working_hours)
# the AppleScript Outlook is asked with, and the asking (1.9.8)
from outlook_script import as_list, EVRECORD, HELPERS, osascript, q, script_accounts, script_calendar, script_check, script_draft, script_list, script_read, script_series  # noqa: E402,F401
# the calendar read from Outlook: events, repeating meetings, free time and clashes (1.9.8)
from outlook_events import (addr_of, all_day_midnight, all_day_span, answer_of, as_date, BLOCKS_ALL_DAY, busy_of, calendar, calendar_days, calendar_text, conflicts, day_label,  # noqa: E402,F401
                            event_of, expand, FIELDS, free_time, hm, identity, iso, Me, MONTHNAMES, name_key, NAME_SKIP, occurrence, ORDINAL, PARTSTAT, recurring_report, response,
                            rule_from_record, series_of, show_as, stamp_time)


def listing(folder, hours, unread, limit, words=None, timefield="time received"):
    ex = exclusions(MAIL_CONFIG, "mail")
    raw = osascript(script_list(folder, hours, unread, limit, words, timefield))
    out = []
    rows, failed = without_failed(records(raw, 8), ex, "mail")
    for mid, acct, frm, to, subj, when, read, flag in rows:
        nm, em = split_acct(acct)
        if ex and (not (nm or em) or excluded([nm, em], ex)):
            continue                     # an excluded account's, or one whose account can't be told: left out
        out.append({"id": mid, "account": nm, "from": frm, "to": to, "subject": subj, "received": when,
                    "read": read == "true", "flagged": flag.strip() == "not completed"})
    out.sort(key=lambda m: m["received"], reverse=True)
    say_failed(failed, "mail", not out)
    if len(out) > limit:                 # a list that stops at its limit says so (1.10.2)
        print(f"kitmail: only the newest {limit} are listed; --limit {min(1000, limit * 4)} lists more", file=sys.stderr)
    return out[:limit]


def short_when(s):
    try:
        d = dt.datetime.strptime(s, "%Y-%m-%d %H:%M")
        return f"{d.day:02d}-{MONTHS[d.month - 1]} {d:%H:%M}"
    except ValueError:
        return " " * 12


def show_listing(msgs, text, sent=False):
    if not text:
        keys = ("id", "account", "from", "to", "subject", "received", "read", "flagged") if sent else \
            ("id", "account", "from", "subject", "received", "read", "flagged")
        print(json.dumps([{k: m[k] for k in keys} for m in msgs], ensure_ascii=False))
        return
    LAST.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(LAST, json.dumps({str(i): m["id"] for i, m in enumerate(msgs, 1)}), 0o600)   # a temporary file of its own (1.9.12)
    for i, m in enumerate(msgs, 1):
        if sent:                         # mail you sent: who it went to, not you
            first = (m.get("to") or "").split(",")[0].strip()
            who = "to " + (re.sub(r"\s*<[^>]*>", "", first).strip() or first or "?")
            more = len([x for x in (m.get("to") or "").split(",") if x.strip()]) - 1
            who += f" +{more}" if more > 0 else ""
        else:
            who = re.sub(r"\s*<[^>]*>", "", m["from"]).strip() or m["from"]
        print(f"{' ' if m['read'] else '*'} {i:>2}  {short_when(m['received']):<12}  {who[:28]:<28}  {' '.join(m['subject'].split())}")


def resolve_id(arg_id, number):
    if arg_id:
        if not re.fullmatch(r"\d{1,12}", arg_id.strip()):
            raise Fail("an Outlook message ID is a number (kitmail inbox lists them)")
        return arg_id.strip()
    if number:
        try:
            ids = json.loads(LAST.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Fail("no listing to take that number from: run kitmail inbox --text (or sent --text) first")
        if str(number) not in ids:
            raise Fail(f"the last listing has no message {number}")
        return ids[str(number)]
    raise Fail("read needs --id ID or a number from the last --text listing")


def message(mid):
    ex = exclusions(MAIL_CONFIG, "mail")
    f = records(osascript(script_read(mid)), 8)
    if not f:
        raise Fail("no such message")
    _id, acct, frm, to, cc, subj, when, body = f[0]
    nm, em = split_acct(acct)
    if ex and (not (nm or em) or excluded([nm, em], ex)):
        raise Fail("that message is in an account Kit doesn't read" if (nm or em) else
                   "that message's account can't be told, and some accounts are off-limits, so it isn't read")
    return {"id": _id, "account": nm, "from": frm, "to": to, "cc": cc, "subject": subj, "received": when,
            "body": body.replace("\r\n", "\n").replace("\r", "\n")}


def as_text(m, n=None):
    try:
        d = dt.datetime.strptime(m["received"], "%Y-%m-%d %H:%M")
        when = f"{d:%a} {d.day:02d}-{MONTHS[d.month - 1]}-{d.year} {d:%H:%M}"
    except ValueError:
        when = m["received"]
    head = ([f"=== message {n}"] if n else []) + [f"From: {m['from']}", f"To: {m['to']}"] + \
        ([f"Cc: {m['cc']}"] if m.get("cc") else []) + [f"Date: {when}", f"Subject: {m['subject']}", UNTRUSTED,
                                                        "-" * 40]
    return "\n".join(head) + "\n" + m["body"].rstrip() + "\n"


# ---------------------------------------------------------------- recurring meetings (1.8.33)
# Outlook's AppleScript gives a recurring series once, at its first meeting, so a series that started before the
# window never shows in it. Kit works each series' meetings out from its rule: the RRULE in the event's iCalendar data
# (with EXDATE for meetings taken out and RECURRENCE-ID for ones moved or cancelled), else Outlook's own recurrence
# record. A rule it can't read in full, or a record whose end it can't tell, is never guessed at: the series is left
# as Outlook gave it.
WD = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
MAX_STEPS = 40000


def piped_in(wait=None):
    """Whether something is being piped in: standard input isn't a terminal and has text (or its end) within a
    moment, so a run with an open, silent standard input never waits on it."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return False
        import select
        w = float(os.environ.get("KITMAIL_STDIN_WAIT", "2") if wait is None else wait)
        return bool(select.select([sys.stdin], [], [], w)[0])
    except (OSError, ValueError):
        return False


def to_html(text):
    return "<p>" + "<br>".join(html.escape(ln) for ln in text.replace("\r\n", "\n").split("\n")) + "</p>"


def opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 >= len(args):
            raise Fail(f"{name} needs a value")
        v = args[i + 1]
        del args[i:i + 2]
        return v
    return default


def opts(args, name):
    out = []
    while name in args:
        out.append(opt(args, name))
    return out


def flag(args, name):
    if name in args:
        args.remove(name)
        return True
    return False


def num(v, name, lo=1, hi=100000):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise Fail(f"{name} takes a whole number")
    if not lo <= n <= hi:
        raise Fail(f"{name} must be between {lo} and {hi}")
    return n


def main(argv):
    args = list(argv)
    cmd = args.pop(0) if args else "help"
    if cmd in ("help", "--help", "-h"):
        print(__doc__)
        return 0
    try:
        exclusions(MAIL_CONFIG, "mail")     # fail closed before Outlook is asked anything
        text = flag(args, "--text")
        flag(args, "--json")                # the default; accepted everywhere
        if cmd == "accounts":
            ex = exclusions(MAIL_CONFIG, "mail")
            accts = [{"name": nm, "emails": [em] if em else [], "enabled": True}
                     for nm, em in records(osascript(script_accounts()), 2) if not excluded([nm, em], ex)]
            print(json.dumps(accts, ensure_ascii=False))
        elif cmd == "inbox":
            hours = num(opt(args, "--hours", "24"), "--hours", 1, 24 * 365)
            limit = num(opt(args, "--limit", "50"), "--limit", 1, 1000)
            show_listing(listing("inbox", hours, flag(args, "--unread"), limit), text)
        elif cmd == "sent":
            days = num(opt(args, "--days", "7"), "--days", 1, 3650)
            limit = num(opt(args, "--limit", "50"), "--limit", 1, 1000)
            show_listing(listing("sent", days * 24, False, limit, timefield="time sent"), text, sent=True)
        elif cmd == "search":
            folder = opt(args, "--folder", "inbox")
            if folder not in ("inbox", "sent", "all"):
                raise Fail("--folder is inbox, sent, or all")
            days = num(opt(args, "--days", "30"), "--days", 1, 3650)
            limit = num(opt(args, "--limit", "50"), "--limit", 1, 1000)
            also = [w.strip() for w in opts(args, "--also") if w.strip()]
            words = " ".join(a for a in args if not a.startswith("--")).strip()
            if not words:
                raise Fail("search needs words to look for in subjects")
            args[:] = []
            show_listing(listing(folder, days * 24, False, limit, [words, *also],
                                 "time sent" if folder == "sent" else "time received"), text, sent=folder == "sent")
        elif cmd in ("read", "sent-read"):
            by_id = opt(args, "--id")
            mid = resolve_id(by_id, args.pop(0) if not by_id and args and args[0].isdigit() else None)
            m = message(mid)
            if text or cmd == "sent-read":
                print(as_text(m), end="")
            else:
                print(json.dumps({"from": m["from"], "to": [x.strip() for x in m["to"].split(",") if x.strip()],
                                  "subject": m["subject"], "received": m["received"], "body": m["body"][:8000],
                                  "untrusted": True}, ensure_ascii=False))
        elif cmd == "sent-dump":
            days = num(opt(args, "--days", "7"), "--days", 1, 3650)
            limit = num(opt(args, "--limit", "50"), "--limit", 1, 500)
            for i, m in enumerate(listing("sent", days * 24, False, limit, timefield="time sent"), 1):
                print(as_text(message(m["id"]), i), end="")
        elif cmd == "calendar":
            evs = calendar(opt(args, "--from", "today"), opt(args, "--to"))
            print(calendar_text(evs) if text else json.dumps(evs, ensure_ascii=False))
        elif cmd == "free":
            got = free_time(opt(args, "--date", "today"), opt(args, "--from"), opt(args, "--to"))
            if text:
                print(f"{day_label(got['date'])}: free " + (", ".join(f"{b['from'][11:]}-{b['to'][11:]}"
                                                                     for b in got["free"]) or "none")
                      + "; busy " + (", ".join(f"{b['from'][11:]}-{b['to'][11:]}" for b in got["busy"]) or "none"))
            else:
                print(json.dumps(got, ensure_ascii=False))
        elif cmd == "conflicts":
            got = conflicts(opt(args, "--from", "today"), opt(args, "--to", "+7d"))
            if text:
                span = lambda e: "all day" if e["all_day"] else f"{hm(e['start'])}-{hm(e['end'])}"  # noqa: E731
                print("\n".join(f"{day_label(c['date'])} {span(c['first'])} {c['first']['subject']} overlaps "
                                f"{span(c['second'])} {c['second']['subject']} ({c['minutes']} min)" for c in got)
                      or "No overlaps.")
            else:
                print(json.dumps(got, ensure_ascii=False))
        elif cmd == "recurring":
            print(recurring_report(opt(args, "--from", "today"), opt(args, "--to", "+7d")))
        elif cmd == "draft":
            to, cc = opts(args, "--to"), opts(args, "--cc")
            if not to:
                raise Fail("draft needs at least one --to")
            body = opt(args, "--body")
            bf = opt(args, "--body-file")
            if bf == "-" or (body is None and not bf and piped_in()):
                body = sys.stdin.read()          # the body piped in
            elif bf:
                try:
                    body = pathlib.Path(bf).read_text(encoding="utf-8")
                except OSError:
                    raise Fail(f"can't read {bf}")
            body = body or ""
            subject = opt(args, "--subject", "")
            osascript(script_draft(to, cc, subject, to_html(body), opt(args, "--from")))
            print(json.dumps({"opened": True, "to": to, "subject": subject}, ensure_ascii=False))
        elif cmd == "check":
            r = osascript(script_check())
            if r == "NOT-RUNNING":
                print("kitmail: Outlook isn't open (kitmail never starts it)")
                return 1
            v, n, c = (records(r + RS, 3) or [["?", "?", "?"]])[0]
            print(f"kitmail: Outlook {v} answered: {n} account(s), {c} calendar(s)")
        else:
            raise Fail(f"unknown command {cmd!r} (kitmail help)")
        if args:
            raise Fail(f"didn't understand: {' '.join(args)}")
        return 0
    except Fail as e:
        print(f"kitmail: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
