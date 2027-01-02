"""kit_supporthours: support hours you're owed (1.10.2): the hours a contract includes beside the supplier's own dated service reports.

  kit-vendors support --contract FILE --from DAY [--to DAY] --reports FILE|FOLDER...
  kit-vendors support --hours 40 --per month|quarter|half|year|term --from DAY [--to DAY] --reports FILE|FOLDER...
        each period from the contract's start: the hours included, the hours the reports add up to, and what's left. --to is the
        contract's last day (--per term needs it)

  owed(text)               [(hours, per, sentence)] for each place a contract gives support hours for a period
  report(path)             {"name", "day", "hours", "number", "why"}: WHY says what it lacks, and a report with a WHY isn't counted
  periods(first, last, per, until)     [(from, to)] up to UNTIL

Nothing is guessed: a contract that gives two figures, or none, is quoted and --hours asked for; a report with no one clear date, or no one clear
total, is named and left out. Nothing is kept or sent. Standard library only.
"""
import calendar
import datetime as dt
import pathlib
import re

import kit_daily as kd
import kit_desk as desk
import kit_doctext
import kit_rowsin

WORDS = {"ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty-five": 25, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "eighty": 80, "one hundred": 100, "a hundred": 100, "five": 5, "six": 6, "eight": 8}
PER = {"month": "month", "monthly": "month", "quarter": "quarter", "quarterly": "quarter", "half": "half", "six months": "half", "year": "year", "yearly": "year", "annual": "year", "annually": "year", "annum": "year", "term": "term"}
LONG = {"month": 1, "quarter": 3, "half": 6, "year": 12}
NUM = r"(?P<n>\d[\d,]*(?:\.\d+)?|" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")(?:\s*\(\s*(?:(?P<fig>\d[\d,]*(?:\.\d+)?)|[a-z -]{3,24})\s*\))?"
EVERY = r"(?P<per>six months|month|quarter|year|annum|term)\b"
GIVES = (re.compile(rf"(?i)(?<![\w.,$-]){NUM}[\s-]+(?:\w+[\s-]+){{0,3}}?hours?\b(?P<mid>[^.;]{{0,60}}?)\b(?:per|each|every|an?|in any|during (?:the|each)|over the|for the)\s+(?:calendar |contract |full |initial )?{EVERY}"),
         re.compile(rf"(?i)\b(?P<per>monthly|quarterly|yearly|annual(?:ly)?)\b(?P<mid>[^.;]{{0,60}}?)(?<![\w.,$-]){NUM}[\s-]+(?:\w+[\s-]+){{0,2}}?hours?\b"),
         re.compile(rf"(?i)(?<![\w.,$-]){NUM}[\s-]+(?:\w+[\s-]+){{0,2}}?hours?\b(?P<mid>[^.;]{{0,40}}?)\b(?P<per>monthly|quarterly|yearly|annually)\b"))
NOT_OWED = re.compile(r"(?i)\b(?:respon(?:se|d|ds|ding)|within|notice|uptime|downtime|availab|business hours|resol(?:ve|ution)|restor|outage|maintenance window|additional|excess|(?:per|an?|each|every) day|day|beyond|exceed|over and above)\w*")
CARRY = re.compile(r"(?i)\b(?:roll(?:s|ed)? ?over|rollover|carr(?:y|ied|ies) (?:over|forward)|unused|expire|forfeit)\w*")
DATED = re.compile(r"(?i)\b(?:service|visit|work(?: performed)?|performed|call|support|on-?site|job)\s*(?:date|on|day)?\b|^\s*date\b")
OTHER_DAY = re.compile(r"(?i)\b(?:invoice|printed|print|issued|report(?:ed)? date|due|next|contract|created|signed|expires?|since|valid|follow-?up|scheduled|requested|received)\b")
TOTAL = re.compile(r"(?i)\btotal\b[^\d\n]{0,30}|\bhours?\s*(?:used|worked|spent|billed|on[- ]site|charged)\b[^\d\n]{0,12}|\b(?:time|labou?r)\s*(?:spent|on[- ]site)\b[^\d\n]{0,12}")
HOURS = re.compile(r"(?i)(?<![\w.:$/-])(\d{1,3}(?:\.\d+)?)\s*(?:h|hrs?|hours?)\b(?:\s*(?:and\s*)?(\d{1,2})\s*(?:m|mins?|minutes?)\b)?|(?<![\w.:$/-])(\d{1,3})\s*(?:mins?|minutes)\b")
LABELED = re.compile(r"(?i)\b(?:total\s*)?(?:hours?|hrs)\b\s*(?:used|worked|spent|billed|on[- ]site|charged|total)?\s*[:|=]\s*(\d{1,3}(?:\.\d+)?)(?![\d:/])")
REPORT_NO = re.compile(r"(?i)\b(?:service\s*)?(?:report|ticket|case|work order|job|visit|call)\s*(?:no\.?|number|#|id)\s*[:#|]?\s*([A-Z]{0,6}-?\d[\w-]*)")
KINDS = kit_rowsin.KINDS
MOST = 300


def _figure(m):
    word = m.group("fig") or m.group("n")
    return float(WORDS[word.lower()]) if word.lower() in WORDS else float(word.replace(",", ""))


def _sentences(text):
    return [" ".join(s.split()) for ln in text.split("\n\n") for s in re.split(r"(?<=[.;])\s+(?=[A-Z(\d])|\n(?=\s*(?:\d+[.)]|[-*\u2022]))", ln) if s.strip()]


def owed(text):
    out = []
    for s in _sentences(text):
        for rx in GIVES:
            got = [m for m in rx.finditer(s) if not NOT_OWED.search(s[max(0, m.start() - 40):m.end() + 9])]
            if got:
                out += [(_figure(m), PER[m.group("per").lower()], s) for m in got]
                break
    return out


def _text(p):
    if p.suffix.lower() in (".docx", ".pdf", ".md", ".txt"):
        try:
            return "\n\n".join(" | ".join(b.cells) if b.cells else b.text for b in kit_doctext.blocks(p))
        except (OSError, ValueError, RuntimeError) as e:
            raise desk.Fail(f"can't read {p.name}: {getattr(e, 'why', '') or str(e)[:120]}") from None
    return "\n\n".join(" | ".join(r) for r in kit_rowsin.rows(p))


def _hours(text):
    """(hours or None, why): a stated total first; else the one figure of hours; two different ones aren't added up."""
    def each(s):                                    # by where its number stands, so "Total hours: 12.5 hours" is one
        got = {m.start(1): float(m.group(1)) for m in LABELED.finditer(s)}
        got.update({m.start(): float(m.group(1)) + float(m.group(2) or 0) / 60 if m.group(1) else float(m.group(3)) / 60 for m in HOURS.finditer(s)})
        return [got[k] for k in sorted(got)]
    whole = []
    for ln in text.splitlines():
        m = TOTAL.search(ln)
        if m and not re.search(r"(?i)remaining|left|balance|included|allowance|to date", ln):
            got = each(ln[m.start():]) or [float(x) for x in re.findall(r"(?<![\w.$/-])(\d{1,3}(?:\.\d+)?)(?![\w./-])", ln[m.end():])[:1] if re.search(r"(?i)hour|hrs", m.group(0))]
            whole += got[:1]
    found = whole or [h for ln in text.splitlines() if not re.search(r"(?i)remaining|left\b|balance|included|allowance|contract|respon|within|to date", ln) for h in each(ln)]
    found = list(dict.fromkeys(round(h, 2) for h in found))
    if len(found) == 1:
        return found[0], ""
    return None, "it gives no hours" if not found else "it gives " + " and ".join(f"{h:g}" for h in found[:4]) + " hours, and no one total"


def _day(text):
    service, plain = [], []
    for ln in text.splitlines():
        at = 0
        for m in kit_rowsin.DAY.finditer(ln):                  # each date by the words before it, back to the date before
            label, at = ln[at:m.start()], m.end()
            (service if DATED.search(label) and not OTHER_DAY.search(label) else plain if not OTHER_DAY.search(label) else []).extend(kit_rowsin.days(m.group(0)))
    for got in (service, plain):
        got = list(dict.fromkeys(got))
        if len(got) == 1:
            return got[0], ""
        if got:
            return None, "it gives " + " and ".join(kd.fmt(d) for d in got[:4]) + ", and nothing says which was the service"
    return None, "it has no service date Kit can read" + (" (only another kind of date)" if kit_rowsin.days(text) else "")


def report(path):
    p = pathlib.Path(path)
    out = {"name": p.name, "day": None, "hours": None, "number": "", "why": ""}
    try:
        text = _text(p)
    except desk.Fail as e:
        out["why"] = f"it couldn't be read ({str(e).partition(': ')[2] or e})"
        return out
    if not text.strip():
        out["why"] = "it couldn't be read: there's no text in it (a scan, perhaps)"
        return out
    (out["day"], a), (out["hours"], b) = _day(text), _hours(text)
    m = REPORT_NO.search(text)
    out["number"], out["why"] = m.group(1).upper() if m else "", "; ".join(x for x in (a, b) if x)
    return out


def _add(day, months):
    y, m = divmod(day.year * 12 + day.month - 1 + months, 12)
    return dt.date(y, m + 1, min(day.day, calendar.monthrange(y, m + 1)[1]))


def periods(first, last, per, until):
    if per == "term":
        return [(first, last)]
    out, n = [], 0
    while True:
        a, b = _add(first, n * LONG[per]), _add(first, (n + 1) * LONG[per]) - dt.timedelta(days=1)
        if a > until or last and a > last:
            return out
        out.append((a, min(b, last) if last else b))
        n += 1


def _list(given):
    files, other = [], []
    for g in given:
        p = pathlib.Path(g).expanduser()
        if p.is_dir():
            for x in sorted(p.iterdir()):
                if x.is_file() and not x.name.startswith("."):
                    (files if x.suffix.lower() in KINDS else other).append(x)
        elif p.is_file():
            (files if p.suffix.lower() in KINDS else other).append(p)
        else:
            raise desk.Fail(f"no file or folder {g}")
    if len(files) > MOST:
        raise desk.Fail(f"{len(files)} reports: Kit reads up to {MOST} at once")
    return files, other


def _say(h):
    return f"{round(h, 2):g}"


def cmd_support(argv):
    usage = "kit-vendors support --contract FILE | --hours N --per month|quarter|half|year|term --from DAY [--to DAY] --reports FILE|FOLDER..."
    argv = list(argv)
    given = []
    if "--reports" in argv:
        i = argv.index("--reports")
        j = next((k for k in range(i + 1, len(argv)) if argv[k].startswith("--")), len(argv))
        given, argv = argv[i + 1:j], argv[:i] + argv[j:]
    contract, hours, per, frm, to = (desk.opt(argv, "--" + k) for k in ("contract", "hours", "per", "from", "to"))
    desk.done(argv, usage)
    if not given or not (contract or hours) or bool(hours) != bool(per):
        raise desk.Fail(usage)
    if per and per not in list(LONG) + ["term"]:
        raise desk.Fail("--per is month, quarter, half, year, or term")
    text = ""
    if contract:
        p = pathlib.Path(contract).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {contract}")
        text = _text(p)
    found = owed(text)
    if hours:
        n = desk.number(hours, "--hours", 0.25, 100000)
    else:
        kinds = list(dict.fromkeys((h, q) for h, q, _s in found))
        if len(kinds) != 1:
            for s in dict.fromkeys(s for _h, _q, s in found):
                print(f'The contract says: "{kd.clip(s, 240)}"')
            raise desk.Fail(("the contract gives more than one figure for hours" if kinds else "no sentence in the contract gives support hours for a month, a quarter, a year, or the term") + ": say which with --hours N --per PERIOD")
        n, per = kinds[0]
    if not frm:
        raise desk.Fail("--from is the day the hours start counting: the contract's start date, or its last renewal. Kit doesn't guess it")
    first, last, today = desk.day_of(frm), desk.day_of(to) if to else None, kd.today()
    if last and last < first:
        raise desk.Fail("--to is before --from")
    if per == "term" and not last:
        raise desk.Fail("hours for the whole term need its last day: --to DAY")
    files, other = _list(given)
    got = [report(p) for p in files]
    counted, out, seen, notes = [], [], {}, []
    for r in got:
        if r["why"]:
            out.append((r["name"], r["why"]))
        elif r["number"] and (r["number"], r["day"], r["hours"]) in seen:
            notes.append(f"{r['name']} is {seen[(r['number'], r['day'], r['hours'])]} again (number {r['number']}), so it's counted once")
        elif r["day"] < first or last and r["day"] > last:
            out.append((r["name"], f"its date, {kd.fmt(r['day'])}, is outside the contract's"))
        elif r["day"] > today:
            out.append((r["name"], f"its date, {kd.fmt(r['day'])}, hasn't come yet"))
        else:
            if r["number"]:
                twin = next((v for k, v in seen.items() if k[0] == r["number"]), None)
                seen[(r["number"], r["day"], r["hours"])] = r["name"]
                if twin:
                    notes.append(f"{r['name']} and {twin} have one number ({r['number']}) and say different things: both are counted, so look at them")
            same = next((x for x in counted if (x["day"], x["hours"]) == (r["day"], r["hours"]) and not (x["number"] and r["number"])), None)
            if same:
                notes.append(f"{r['name']} and {same['name']} have the same day and hours: both are counted, so check that they aren't one visit")
            counted.append(r)
    print(f"{_say(n)} hours " + ("for the whole term" if per == "term" else f"every {'six months' if per == 'half' else per}") + f", from {kd.fmt(first)}" + (f" to {kd.fmt(last)}" if last else "") + (", as you gave them." if hours else "."))
    for s in dict.fromkeys(s for _h, _q, s in found):
        print(f'The contract says: "{kd.clip(s, 240)}"')
    if hours and found and (n, per) not in {(h, q) for h, q, _s in found}:
        print("That isn't the figure you gave: it goes by yours.")
    spans = periods(first, last, per, today)
    if not spans:
        print("The contract hasn't started yet, so nothing is owed so far.")
    for a, b in spans:
        mine = [r for r in counted if a <= r["day"] <= b]
        used = sum(r["hours"] for r in mine)
        whole = per == "term" or b == _add(a, LONG[per]) - dt.timedelta(days=1)
        state = "over by " + _say(used - n) if round(used - n, 2) > 0 else ("none left" if round(n - used, 2) == 0 else f"{_say(n - used)} " + ("unused" if b < today else "left"))
        print(f"  {kd.fmt(a)} to {kd.fmt(b)}" + (", so far" if b >= today else "") + f": {_say(used)} of {_say(n)} used, {state}" + (f" ({'; '.join(kd.fmt(r['day']) + ' ' + _say(r['hours']) for r in sorted(mine, key=lambda r: r['day']))})" if mine else ", no report") + "."
              + ("" if whole else " The contract ends inside this period: whether it gives the full hours is for the contract to say."))
    if out or other:
        print("Not counted:")
        for name, why in out:
            print(f"  {name}: {why}.")
        for p in other:
            print(f"  {p.name}: it's a kind of file Kit can't read here.")
        print("  So the hours used may be more than that.")
    for x in notes:
        print(x + ".")
    if not files and not other:
        print("There are no reports there, so this says what's owed and nothing of what was used.")
    if len(spans) > 1 or spans and spans[0][1] < today:
        carry = [s for s in _sentences(text) if CARRY.search(s) and re.search(r"(?i)hour|support|balance", s)]
        print(f'On unused hours the contract says: "{kd.clip(carry[0], 240)}" No period above has any carried into it.' if carry else "Whether unused hours carry over isn't known" + (": no sentence in the contract says." if contract else ": give the contract with --contract.") + " No period above has any carried into it.")
    print("The hours are what the supplier's reports say. They don't tell work the contract covers from work billed apart, or a visit nobody reported.")
    return 0
