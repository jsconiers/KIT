"""kit_tradewritten: the rules you wrote beside the rules the journal keeps (1.9.9), and the day your own rules sit out. Personal.
It reviews and reminds; it never says what to trade, and Kit places no orders.

  kit-tradeinsights rule tracked [--days 60 | --month YYYY-MM | --from D --to D] [--json]
        rules written, rules kept: journal/rules.md beside what each day's journal says was kept or broken (the lines of its
        discipline section). The rules that are both, with how often each was kept; a rule you wrote that no journal tracks; and
        a rule the journal tracks every day that you never wrote down.
  kit-tradeinsights rule today [--conditions "trend, gap up"] [--on DAY] [--brief]
        a day your own rules skip: the written rules that turn on the weekday or on the day's conditions ("not on Fridays", "not
        on trend days", "only on range days"), and whether today is one they sit out. --brief is one line for the morning
        checklist, and nothing at all when no rule sits today out. Conditions come from --conditions, else from what
        `kit-tradeinsights conditions` noted for the day.

  tracked(ti, a, b)         {label key: {"label", "kept", "broken", "other", "days"}} from the journals' discipline sections
  same(words, rule, label)  whether a written rule and a tracked label are the same rule, and a note when their numbers differ
  beside(written, labels)   {"both": [...], "written_only": [...], "tracked_only": [...]}
  sits_out(rule, day, conditions)   (True, why) | (False, "") | (None, why it can't be told)
"""
import datetime as dt
import json
import re

import kit_traderule as tr

VERDICT = (("broken", r"\bbroken\b|\bbroke\b|\bviolat"), ("other", r"not applicable|doesn.t apply|does not apply|not tested|\bn/a\b|not assessed|too few"),
           ("kept", r"\bkept\b|\bnone\b|none detected|no flags|\bheld\b|\bhonou?red\b|\bfollowed\b"))
COMMON = set("the a an and or of to in on at by for with from as is are was were be been it its this that than then no not never only at most least after before each every any all day days "
             "trade trades trading rule rules et est edt".split())


def tracked(ti, a, b):
    out = {}
    for p in sorted(ti.JOURNAL.glob("????-??-??.md")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if not a <= d <= b:
            continue
        section, seen = "", set()
        for ln in ti.kd.read(p).splitlines():
            if ln.startswith("#"):
                section = ln.lstrip("#").strip()
                continue
            s = ln.strip()
            if not s.startswith(("- ", "* ")) or not ti.RULE_SECTION.search(section) or ti.SKIP_SECTION.search(section):
                continue
            name = re.sub(r"\*\*|__|`", "", s[2:]).strip()
            label = re.split(r":(?!\d)", name, maxsplit=1)[0].strip()
            rest = name[len(label):].lower()
            how = next((k for k, rx in VERDICT if re.search(rx, rest)), None)
            key = " ".join(label.lower().split())
            if not how or not label or len(label) > 70 or key in seen:
                continue
            seen.add(key)
            e = out.setdefault(key, {"label": label, "kept": 0, "broken": 0, "other": 0, "days": 0})
            e[how] += 1
            e["days"] += 1
    return out


def _words(text):
    return {w for w in re.findall(r"[a-z0-9:+-]{2,}", str(text or "").lower()) if w not in COMMON}


def same(words, rule, label):
    """(whether they're one rule, "" or what differs between them)"""
    low = label.lower()
    nums = [int(x.replace(",", "")) for x in re.findall(r"(?<![\d:.])(\d[\d,]*)(?![\d:])", low)]
    note = ""
    if rule:
        k = rule["kind"]
        if k in ("flat", "after", "before"):
            t = tr._clock(rule["at"])
            other = re.search(r"\b(\d{1,2}):(\d{2})\b", low)
            hit = t in low or (k == "flat" and "hard stop" in low) or (k == "after" and re.search(r"no (?:new )?trades? after|cut-?off", low)) or (k == "before" and re.search(r"before|first \w+ minutes|the open", low))
            if hit and other and f"{int(other.group(1))}:{other.group(2)}" != t:
                note = f"the journal's time isn't yours ({other.group(0)}, and you wrote {t})"
            return bool(hit), note
        if k == "count":
            hit = bool(re.search(r"round[- ]?trips?|trades? (?:a|per) day|max(?:imum)? trades|number of trades", low))
            if hit and nums and rule["n"] not in nums:
                note = f"the journal's number isn't yours ({nums[0]}, and you wrote {rule['n']})"
            return hit, note
        if k == "size":
            hit = bool(re.search(r"\bsize\b|\bcontracts?\b|\blots?\b", low))
            if hit and nums and rule["n"] not in nums:
                note = f"the journal's number isn't yours ({nums[0]}, and you wrote {rule['n']})"
            return hit, note
        if k == "target":
            return "target" in low, ""
        if k == "loss":
            return bool(re.search(r"loss limit|max(?:imum)? loss|daily loss|day'?s loss|stop[- ]loss|down \$", low)), ""
        if k in ("losses", "cooloff"):
            hit = bool(re.search(r"tilt|revenge|after a loss|loss(?:es)? in a row|consecutive loss|cool", low))
            return hit, "the journal's line is its own check for trading on tilt, the nearest thing it tracks to your rule" if hit and re.search(r"tilt|revenge", low) and not re.search(r"loss|minutes", low) else ""
        if k == "wins":
            return bool(re.search(r"\bwins?\b|winners?", low)), ""
        if k == "side":
            return bool(re.search(r"\bcalls?\b|\bputs?\b", low)), ""
        if k == "weekday":
            return any(tr.WEEKDAYS[i] in low for i in rule["days"]), ""
        if k == "conditions":
            return any(w in low for w in rule["words"]), ""
        if k == "setup":
            return rule["name"] in low, ""
    return len(_words(words) & _words(label)) >= 2, ""


def beside(written, labels):
    """WRITTEN is kit_traderule.listed()'s rows, LABELS tracked()'s. A label is given to the first written rule that is it."""
    left = dict(labels)
    both, alone = [], []
    for n, (words, rule, _why) in enumerate(written, 1):
        hit = next(((k, same(words, rule, e["label"])) for k, e in left.items() if same(words, rule, e["label"])[0]), None)
        if hit:
            e = left.pop(hit[0])
            both.append({"n": n, "words": words, "says": rule["says"] if rule else "", "label": e["label"], "kept": e["kept"], "broken": e["broken"], "other": e["other"], "note": hit[1][1]})
        else:
            alone.append({"n": n, "words": words, "says": rule["says"] if rule else "", "runs": bool(rule)})
    return {"both": both, "written_only": alone, "tracked_only": sorted(left.values(), key=lambda e: (-e["days"], e["label"].lower()))}


def _count(e):
    return f"kept {e['kept']}, broken {e['broken']}" + (f", not judged {e['other']}" if e["other"] else "")


def cmd_tracked(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    import kit_tradereview as rev
    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    a, b = rev._span(argv, 60)
    days_opt = desk.opt(argv, "--days")
    if days_opt:
        a = b - dt.timedelta(days=int(desk.number(days_opt, "--days", 5, 730, True)))
    if argv:
        raise desk.Fail("kit-tradeinsights rule tracked [--days 60 | --month YYYY-MM | --from D --to D] [--json]")
    if not ti.JOURNAL.is_dir():
        raise desk.Fail(f"no journal folder at {ti.JOURNAL} (the trade journal run writes it)")
    written, labels = tr.listed(ti), tracked(ti, a, b)
    res = beside(written or [], labels)
    if as_json:
        print(json.dumps(dict(res, written=len(written or []), tracked=len(labels), rules_file=written is not None, **{"from": a.isoformat(), "to": b.isoformat()}), indent=1))
        return 0
    days = max((e["days"] for e in labels.values()), default=0)
    print(f"Rules written, rules kept: {len(written or [])} in journal/rules.md" + ("" if written is not None else " (there's no such file yet)")
          + f", {len(labels)} the journal tracks each day ({kd.fmt(a)} to {kd.fmt(b)}" + (f", {desk.plural(days, 'journal day')} with a line on them" if days else "") + ").")
    if not labels and not written:
        print('Neither yet. Rules go one to a line in journal/rules.md ("- no new trade after 12:30"); the journal tracks the ones in its discipline section.')
        return 0
    if res["both"]:
        print(f"Written and tracked ({len(res['both'])}):")
        for x in res["both"]:
            print(f"  {x['n']}. {x['words']}: tracked as \"{x['label']}\", {_count(x)}" + (f". Note: {x['note']}" if x["note"] else ""))
    if res["written_only"]:
        print(f"Written, and never tracked ({len(res['written_only'])}): no journal says whether you kept " + ("it" if len(res["written_only"]) == 1 else "them") + ".")
        for x in res["written_only"]:
            print(f"  {x['n']}. {x['words']}" + (f"   (`kit-tradeinsights rule {x['n']}` runs it over the trades you made)" if x["runs"] else "   (not a kind of rule Kit can run either)"))
    if res["tracked_only"]:
        print(f"Tracked, and never written ({len(res['tracked_only'])}): the journal judges each day by a rule that isn't in journal/rules.md.")
        for e in res["tracked_only"]:
            print(f"  \"{e['label']}\": {_count(e)}")
    if not res["written_only"] and not res["tracked_only"]:
        print("Every rule you wrote is one the journal tracks, and it tracks no other.")
    print("From the words of your rules and of the journal's lines; a rule worded very differently in the two may show as two. Nothing was changed.")
    return 0


def sits_out(rule, day, conditions):
    if rule["kind"] == "weekday":
        on = day.weekday() in rule["days"]
        if on != rule["only"]:
            return True, f"today is a {day:%A}"
        return False, ""
    if rule["kind"] == "conditions":
        cond = " ".join(str(conditions or "").lower().split())
        if not cond:
            return None, "today's conditions aren't noted"
        has = [bool(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", cond)) for w in rule["words"]]
        if (all(has) if rule["only"] else not any(has)):
            return False, ""
        return True, f"today's conditions are {cond}"
    return False, ""


def cmd_today(ti, argv):
    import kit_daily as kd
    import kit_desk as desk
    import kit_undo
    kit_undo.none("it only reads")
    brief, cond, on = desk.flag(argv, "--brief"), desk.opt(argv, "--conditions"), desk.opt(argv, "--on")
    if argv:
        raise desk.Fail('kit-tradeinsights rule today [--conditions "trend, gap up"] [--on DAY] [--brief]')
    day = desk.day_of(on) if on else kd.today()
    written = tr.listed(ti) if ti.JOURNAL.is_dir() else None
    turn = [(n, words, rule) for n, (words, rule, _why) in enumerate(written or [], 1) if rule and rule["kind"] in ("weekday", "conditions")]
    if cond is None:
        cond = (ti.load_ledger().get("days") or {}).get(day.isoformat(), "")
    else:
        cond = ", ".join(ti.like_words(cond)) or cond
    got = [(n, words, rule, *sits_out(rule, day, cond)) for n, words, rule in turn]
    out_today = [g for g in got if g[3] is True]
    unknown = [g for g in got if g[3] is None]
    if brief:
        if day.weekday() >= 5 or not out_today:
            return 0
        print("By your own written rules, today is one to sit out: " + "; ".join(f"\"{words}\" ({why})" for _n, words, _r, _hit, why in out_today) + ".")
        return 0
    if written is None:
        print('No journal/rules.md yet, so no rule of yours turns on the day. One to a line: "- not on Fridays", "- not on trend days".')
        return 0
    if not turn:
        print(f"None of the {desk.plural(len(written), 'rule')} in journal/rules.md turns on the weekday or on the day's conditions, so none sits a day out.")
        return 0
    print(f"{day:%A} {kd.fmt(day)}" + (f", conditions: {cond}" if cond else ", conditions not noted") + ". " + desk.plural(len(turn), "rule") + " of yours " + ("turns" if len(turn) == 1 else "turn") + " on the day:")
    if day.weekday() >= 5:
        print("  It's the weekend: there's no session to sit out.")
    for n, words, _rule, hit, why in got:
        print(f"  {n}. {words}: " + ("sits today out (" + why + ")" if hit else "can't be told: " + why + ' (--conditions "...")' if hit is None else "today isn't one it sits out"))
    if unknown and not cond:
        print('Today\'s conditions come from --conditions "WORDS", or `kit-tradeinsights conditions DAY "WORDS"`.')
    print("Your own rules, read against the day. It doesn't say what to trade, and Kit places no orders.")
    return 0
