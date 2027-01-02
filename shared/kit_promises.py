"""kit_promises: answers that disagree, answers worth keeping, and a target role against your record (1.9.2).

  facts(text, base)              {"dates", "money", "counts", "says"}: what an answer commits to, to set two side by side
  differ(a, b)                   ["14-Jan-2027 against 21-Jan-2027", ...]
  cmd_promises(argv)             kit-cooloff promises: two outgoing drafts that promise the same thing differently
  cmd_keep / cmd_kept / cmd_match(argv)   kit-answers keep, kept, match: questions you keep getting, with an answer you've reviewed
  cmd_goal(argv)                 kit-wins goal: what a target role asks for, matched to what you've done
Words only: no model call, nothing sent.
"""
import datetime as dt
import pathlib
import re

import kit_commitments as kc
import kit_daily as kd
import kit_day
import kit_desk as desk

MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE = re.compile(rf"(?i)\b(?:\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}[- ]{MONTH}(?:[- ,]+\d{{4}})?|{MONTH}\.? \d{{1,2}}(?:st|nd|rd|th)?(?:,? \d{{4}})?|\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?)\b")
DAYWORD = re.compile(r"(?i)\b(?:by |on |this |next )?(today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|end of (?:the )?(?:week|month|quarter|year))\b")
MONEY = re.compile(r"(?i)\$\s?(\d[\d,]*(?:\.\d+)?)\s*(k|m|thousand|million)?\b")
COUNT = re.compile(r"(?i)\b(\d{1,6}|two|three|four|five|six|seven|eight|nine|ten|twelve)\s+([a-z]{3,}s)\b")
NUM = dict(two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, twelve=12)
STOP = set("the a an and or but of to in on at for with from by as is was were be been are it its this that these those you your we our us i my me will would can could "
           "should have has had do does did not no if then than when while who what which there here all any so just also get got let send give make need please thanks "
           "know sure back over into out up about once after before week month day today tomorrow".split())


def words(text):
    return {re.sub(r"(?:ing|ed|es|s)$", "", w) if len(w) > 5 else w for w in re.findall(r"[a-z][a-z0-9'-]{2,}", (text or "").lower()) if w not in STOP}


def date_of(text, base):
    s = re.sub(r"(?i)(\d)(?:st|nd|rd|th)\b", r"\1", text.strip().rstrip(".,"))
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", s)
    tries = []
    if m:
        y = int(m.group(3)) if m.group(3) else None
        tries = [((y + 2000 if y < 100 else y) if y else None, int(m.group(1)), int(m.group(2)))]
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        tries = [tuple(int(x) for x in s.split("-"))]
    else:
        d, mo, y = re.search(r"\b\d{1,2}\b", s), re.search(rf"(?i){MONTH}", s), re.search(r"\b\d{4}\b", s)
        if d and mo:
            tries = [(int(y.group(0)) if y else None, "jan feb mar apr may jun jul aug sep oct nov dec".split().index(mo.group(0)[:3].lower()) + 1, int(d.group(0)))]
    for y, mo, d in tries:
        for yy in ([y] if y else [base.year, base.year + 1]):
            try:
                got = dt.date(yy, mo, d)
            except ValueError:
                continue
            if y or got >= base - dt.timedelta(days=60):
                return got
    return None


def facts(text, base=None):
    base, t = base or kd.today(), text or ""
    out = {"dates": [], "money": [], "counts": {}, "says": ""}
    for m in DATE.finditer(t):
        d = date_of(m.group(0), base)
        if d and d not in out["dates"]:
            out["dates"].append(d)
    for m in DAYWORD.finditer(DATE.sub(" ", t)):
        w = m.group(1).lower()
        if w.startswith("end of"):
            nxt = {"week": base + dt.timedelta(days=(4 - base.weekday()) % 7), "month": (base.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1),
                   "quarter": (base.replace(month=(base.month - 1) // 3 * 3 + 3, day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1),
                   "year": base.replace(month=12, day=31)}[w.split()[-1]]
        else:
            nxt = kit_day.read(w, base)                           # from the day it was said, whenever it's read (1.10)
        if nxt not in out["dates"]:
            out["dates"].append(nxt)
    for m in MONEY.finditer(t):
        n = float(m.group(1).replace(",", "")) * {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}.get((m.group(2) or "").lower(), 1)
        if n not in out["money"]:
            out["money"].append(n)
    for m in COUNT.finditer(t):
        noun = m.group(2).lower()
        if noun in ("days", "weeks", "months", "hours", "minutes", "years", "pages"):
            noun = "how long: " + noun
        out["counts"].setdefault(noun, set()).add(NUM.get(m.group(1).lower()) or int(m.group(1)))
    low = t.lower()
    no = re.search(r"\b(?:no|not|can't|cannot|won't|unable|declined?|denied|rejected?|isn't approved)\b", low)
    yes = re.search(r"\b(?:yes|approved?|agreed?|go ahead|confirmed|will do|sounds good)\b", low)
    out["says"] = "no" if no else "yes" if yes else ""
    return out


def usd(n):
    return f"${n:,.0f}" if n == int(n) else f"${n:,.2f}"


def differ(a, b):
    out = []
    if a["dates"] and b["dates"] and not set(a["dates"]) & set(b["dates"]):
        out.append(f"{kd.fmt(a['dates'][0])} against {kd.fmt(b['dates'][0])}")
    if a["money"] and b["money"] and not set(a["money"]) & set(b["money"]):
        out.append(f"{usd(a['money'][0])} against {usd(b['money'][0])}")
    for k in sorted(set(a["counts"]) & set(b["counts"])):
        if not a["counts"][k] & b["counts"][k]:
            noun = k.replace("how long: ", "")
            out.append(f"{min(a['counts'][k])} against {min(b['counts'][k])} {noun}")
    if a["says"] and b["says"] and a["says"] != b["says"]:
        out.append(f"a {a['says']} against a {b['says']}")
    return out


# ------------------------------------------------------------------ promises that disagree (11)
WE = re.compile(r"(?i)\b(?:I(?:'ll| will| can| am going to|'m going to| plan to| promise)|we(?:'ll| will| can| are going to|'re going to| plan to| expect to)|you(?:'ll| will) (?:have|get|receive)|"
                r"(?:it|they|this|that|the [a-z -]{3,40})(?:'ll| will) be (?:ready|done|finished|delivered|complete|sent|in place|available|with you))\b")


def outgoing():
    """[(what it is, where, text)]: the drafts in briefs/drafts, and those held to cool off."""
    import kit_cooloff
    out = []
    d = desk.kit() / "briefs" / "drafts"
    for p in sorted(d.glob("*.md")) + sorted(d.glob("*.txt")) if d.is_dir() else []:
        if p.stat().st_size < 200_000:
            out.append((p.name, p, p.read_text(encoding="utf-8", errors="replace")))
    for h in kit_cooloff.held():
        out.append((f"held draft {h.get('id', '')}: {kd.clip(str(h.get('subject') or ''), 50)}", None, str(h.get("body") or h.get("draft") or "")))
    return out


def promises(text):
    got = []
    body = re.sub(r"(?m)^(?:To|Cc|Bcc|Subject|From|Date):.*$", "", kc.own_text(text))
    for s in re.split(r"(?<=[.!?])\s+|\n+", body):
        s = " ".join(s.split()).strip("-* ")
        if WE.search(s) and not s.endswith("?"):
            f = facts(s)
            if f["dates"] or f["money"] or f["counts"]:
                got.append((s, f, words(DAYWORD.sub(" ", DATE.sub(" ", WE.sub(" ", s))))))
    return got


def cmd_promises(argv):
    files, brief = [a for a in argv if not a.startswith("--")], desk.flag(argv, "--brief")
    argv = [a for a in argv if a.startswith("--")]
    desk.done(argv, "kit-cooloff promises [FILE FILE ...]")
    if files:
        docs = []
        for f in files:
            p = pathlib.Path(f).expanduser()
            if not p.is_file():
                raise desk.Fail(f"no file {f}")
            docs.append((p.name, p, p.read_text(encoding="utf-8", errors="replace")))
    else:
        docs = outgoing()
    rows, hits = [(name, s, f, w) for name, _p, t in docs for s, f, w in promises(t)], []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            both = a[3] & b[3]
            if a[0] == b[0] or len(both) < 2 or len(both) / max(1, min(len(a[3]), len(b[3]))) < .5:
                continue
            d = differ(a[2], b[2])
            if d:
                hits.append((a, b, d))
    if brief:
        if hits:
            print(f"Promises that disagree\n- {desk.plural(len(hits), 'pair')} of outgoing drafts promise the same thing differently: kit-cooloff promises")
        return 0
    if not docs:
        print("No outgoing drafts to compare.")
        return 0
    for a, b, d in hits:
        print(f"They disagree: {'; '.join(d)}\n  {a[0]}: {kd.clip(a[1], 160)}\n  {b[0]}: {kd.clip(b[1], 160)}")
    print(f"{desk.plural(len(docs), 'draft')} read, {desk.plural(len(rows), 'promise')} with a date, an amount, or a count; " + (f"{desk.plural(len(hits), 'pair')} to settle before either goes." if hits else "none disagree."))
    return 1 if hits else 0


def cmd_dates(argv):
    """kit-cooloff dates [FILE ...] [--brief]: a weekday that doesn't fit its date, and a date that has passed, in the outgoing drafts (1.9.7)."""
    import kit_saiddates
    files, brief = [a for a in argv if not a.startswith("--")], desk.flag(argv, "--brief")
    desk.done([a for a in argv if a.startswith("--")], "kit-cooloff dates [FILE FILE ...] [--brief]")
    if files:
        docs = []
        for f in files:
            p = pathlib.Path(f).expanduser()
            if not p.is_file():
                raise desk.Fail(f"no file {f}")
            docs.append((p.name, p, p.read_text(encoding="utf-8", errors="replace")))
    else:
        docs = outgoing()
    hits = [(name, r) for name, _p, text in docs for r in kit_saiddates.found(text, kd.today())]
    if brief:
        if hits:
            n = len({name for name, _r in hits})
            print(f"Dates to check before a draft goes\n- {desk.plural(n, 'outgoing draft')} "
                  f"{'names' if n == 1 else 'name'} a weekday and a date that disagree, or a date that has passed: kit-cooloff dates")
        return 0
    if not docs:
        print("No outgoing drafts to read.")
        return 0
    for name, r in hits:
        print(f"{name}: {r['note']}")
    print(f"{desk.plural(len(docs), 'draft')} read; " + (f"{desk.plural(len(hits), 'date')} to check before it goes." if hits else "every weekday fits its date, and none has passed."))
    return 1 if hits else 0


# ------------------------------------------------------------------ answers worth keeping (10)
KEEP = "answers.json"


def _side(q):
    """Which of before or after, here or there, a question asks about: words() leaves them out, and they make two questions (1.10.2)."""
    return {"before", "after", "here", "there"} & set(re.findall(r"[a-z]+", q.lower()))


def _kept(write=False):
    return desk.kit() / KEEP, desk.load(desk.kit() / KEEP, "kit-answers", {"rows": []}, write)


def ahead(text, base):
    m = re.fullmatch(r"(\d{1,3})\s*(d|w|m|y)[a-z]*", (text or "").strip().lower())
    if not m:
        return desk.day_of(text)
    n = int(m.group(1)) * {"d": 1, "w": 7, "m": 30.44, "y": 365.25}[m.group(2)]
    return base + dt.timedelta(days=round(n))


def cmd_keep(argv):
    ans, file, topic, src, chk = (desk.opt(argv, "--answer"), desk.opt(argv, "--file"), desk.opt(argv, "--topic", "other"), desk.opt(argv, "--source"), desk.opt(argv, "--check", "6m"))
    q = " ".join(argv).strip()
    if file:
        p = pathlib.Path(file).expanduser()
        if not p.is_file():
            raise desk.Fail(f"no file {file}")
        ans = p.read_text(encoding="utf-8", errors="replace").strip()
    if not q or not ans or not src:
        raise desk.Fail('kit-answers keep "THE QUESTION" --answer TEXT|--file FILE --source "WHERE IT COMES FROM" [--topic T] [--check 6m]')
    desk.no_secret(q, ans)
    path, d = _kept(True)
    x = next((r for r in d["rows"] if words(r["q"]) and words(r["q"]) == words(q) and _side(r["q"]) == _side(q)), None)
    if x is None:
        x = {"id": desk.new_id(d), "asked": 0}
        d["rows"].append(x)
    x.update(q=q[:300], a=ans[:6000], topic=topic.strip().lower()[:40], source=src[:200], reviewed=kd.today().isoformat(), check=ahead(chk, kd.today()).isoformat())
    desk.save(path, d, "kit-answers")
    print(f"{x['id']}. Kept under {x['topic']}; check it again {kd.fmt(dt.date.fromisoformat(x['check']))}.")
    return 0


def cmd_kept(argv):
    brief, drop = desk.flag(argv, "--brief"), desk.opt(argv, "--drop")
    path, d = _kept(bool(drop))
    t = kd.today().isoformat()
    if drop:
        x = desk.find(d["rows"], drop, "answer", "q")
        d["rows"].remove(x)
        desk.save(path, d, "kit-answers")
        print(f"Dropped: {x['q']}")
        return 0
    old = [r for r in d["rows"] if r["check"] <= t]
    if brief:
        if old:
            print("Kept answers due a look [work]\n" + "\n".join(f"- [work] {kd.clip(r['q'], 80)} (reviewed {kd.fmt(dt.date.fromisoformat(r['reviewed']))})" for r in sorted(old, key=lambda r: -r["asked"])[:5]))
        return 0
    want = " ".join(argv).lower()
    if want.isdigit():
        r = desk.find(d["rows"], want, "answer", "q")
        print(f"{r['q']}\n\n{r['a']}\n\nFrom {r['source']}; reviewed {kd.fmt(dt.date.fromisoformat(r['reviewed']))}" + (", and due another look." if r in old else "."))
        return 0
    rows = [r for r in d["rows"] if not want or want in r["topic"] or want in r["q"].lower()]
    if not rows:
        print("Nothing kept" + (f" under {want}" if want else "") + ': kit-answers keep "QUESTION" --answer TEXT --source WHERE')
        return 0
    for topic in sorted({r["topic"] for r in rows}):
        print(topic.capitalize())
        for r in sorted((r for r in rows if r["topic"] == topic), key=lambda r: -r["asked"]):
            print(f"  {r['id']}. {r['q']}" + (f" (asked {r['asked']} times)" if r["asked"] > 1 else "") + ("; check it: reviewed " + kd.fmt(dt.date.fromisoformat(r["reviewed"])) if r in old else ""))
    return 0


def _alike(a, b):
    x, y = words(a), words(b)
    return len(x & y) / max(1, len(x | y))


def same_week(asked, q, who, today, days=7):
    """The other people who asked much the same as Q in the last DAYS days: [(who, day)], the latest of each."""
    since, out = (today - dt.timedelta(days=days)).isoformat(), {}
    for x in asked:
        name = str(x.get("who") or "").strip()
        if name and name.lower() != (who or "").lower() and str(x.get("on") or "") >= since and _alike(q, x.get("q") or "") >= .4:
            out[name] = max(out.get(name, ""), x["on"])
    return sorted(out.items(), key=lambda r: (r[1], r[0]))


def cmd_twice(argv):
    """kit-answers twice [--days 7]: what two or more people asked in one week (1.9.10): one answer for all of them, and an offer to keep it."""
    days = int(desk.number(desk.opt(argv, "--days", "7"), "--days", 1, 60, True))
    desk.done(argv, "kit-answers twice [--days 7]")
    near = desk.load(desk.kit() / "answers-asked.json", "kit-answers", {"asked": []})
    _path, d = _kept()
    since = (kd.today() - dt.timedelta(days=days)).isoformat()
    rows = [x for x in near["asked"] if x.get("who") and str(x.get("on") or "") >= since]
    groups = []
    for x in rows:
        g = next((g for g in groups if _alike(g[0]["q"], x["q"]) >= .4), None)
        groups.append([x]) if g is None else g.append(x)
    groups = [g for g in groups if len({x["who"].lower() for x in g}) > 1]
    if not groups:
        print(f"Nobody asked the same thing as somebody else in the last {desk.plural(days, 'day')}. (kit-answers match \"...\" --from NAME notes who asked.)")
        return 0
    for g in groups:
        who = list(dict.fromkeys(x["who"] for x in g))
        kept = next((r for r in d["rows"] if any(x.get("kept") == r["id"] for x in g)), None)
        print(f"{' and '.join(who)} asked much the same: {g[0]['q']}")
        if kept:
            print(f"  One answer for {'both' if len(who) == 2 else 'all of them'}: {kept['id']}. {kept['q']} (kit-answers match \"{g[0]['q'][:60]}\" --draft writes it once, for you to send to each)")
        else:
            print(f"  No answer is kept for it. Answer it once for {'both' if len(who) == 2 else 'all of them'}, then keep it for the next: kit-answers keep \"{g[0]['q'][:80]}\" --answer \"...\" --source \"WHERE IT COMES FROM\"")
    return 1


def cmd_match(argv):
    draft = desk.flag(argv, "--draft")
    who = " ".join((desk.opt(argv, "--from") or "").split())[:40]
    q = " ".join(argv).strip()
    if not q:
        raise desk.Fail('kit-answers match "WHAT THEY ASKED" [--from NAME] [--draft]')
    if who:
        desk.no_secret(who)
    path, d = _kept(True)
    w = words(q)
    got = sorted(((len(w & words(r["q"])) / max(1, len(w | words(r["q"]))), len(w & words(r["q"])), r) for r in d["rows"]), key=lambda x: (-x[0], _side(x[2]["q"]) != _side(q), x[2]["id"]))
    got = [r for s, n, r in got if s >= .3 or n >= 3][:3]
    if not got:
        near = desk.load(desk.kit() / "answers-asked.json", "kit-answers", {"asked": []}, True)
        n = 1 + sum(1 for x in near["asked"] if len(w & words(x["q"])) / max(1, len(w | words(x["q"]))) >= .4)
        others = same_week(near["asked"], q, who, kd.today()) if who else []
        near["asked"] = (near["asked"] + [dict({"q": q[:300], "on": kd.today().isoformat()}, **({"who": who} if who else {}))])[-500:]
        desk.save(desk.kit() / "answers-asked.json", near, "kit-answers")
        print("No kept answer fits." + (f" That's {n} times something like it has come up: worth keeping an answer." if n > 1 else ""))
        if others:                                            # 1.9.10: the same question from two people in a week
            print(f"{' and '.join(o for o, _d in others)} asked much the same this week ({', '.join(kd.fmt(dt.date.fromisoformat(day)) for _o, day in others)}): one answer would do for "
                  f"{'both' if len(others) == 1 else 'all of them'}. Once it's written, keep it for the next: kit-answers keep \"{q[:80]}\" --answer \"...\" --source \"WHERE IT COMES FROM\"")
        return 1
    r = got[0]
    r["asked"] += 1
    desk.save(path, d, "kit-answers")
    others = []
    if who:
        near = desk.load(desk.kit() / "answers-asked.json", "kit-answers", {"asked": []}, True)
        others = same_week(near["asked"], q, who, kd.today())
        near["asked"] = (near["asked"] + [{"q": q[:300], "on": kd.today().isoformat(), "who": who, "kept": r["id"]}])[-500:]
        desk.save(desk.kit() / "answers-asked.json", near, "kit-answers")
    stale = r["check"] <= kd.today().isoformat()
    print(f"{r['id']}. {r['q']}\n\n{r['a']}\n\nFrom {r['source']}; reviewed {kd.fmt(dt.date.fromisoformat(r['reviewed']))}." + (" It's past its check date: look at it before you use it." if stale else ""))
    for o in got[1:]:
        print(f"Also near: {o['id']}. {o['q']}")
    if others:
        print(f"{' and '.join(o for o, _d in others)} asked much the same this week: the one answer goes to {'both' if len(others) == 1 else 'all of them'}.")
    if draft and not stale:
        print(f"Drafted: {desk.draft(f'answer-{r_slug(q)}', r['a'] + chr(10))}")
    elif draft:
        print("Not drafted, because it's past its check date.")
    return 0


def r_slug(s):
    return kd.slug(s, 40)


# ------------------------------------------------------------------ a target role against your record (13)
def cmd_goal(argv):
    path, prog = desk.kit() / "career" / "goals.json", "kit-wins"
    sub = argv.pop(0) if argv[:1] and argv[0] in ("new", "need", "evidence", "met", "drop") else "show"
    if sub == "new":
        file = desk.opt(argv, "--needs")
        name = " ".join(argv).strip()
        if not name:
            raise desk.Fail('kit-wins goal new "TARGET ROLE" [--needs FILE, one requirement a line]')
        needs = []
        if file:
            p = pathlib.Path(file).expanduser()
            if not p.is_file():
                raise desk.Fail(f"no file {file}")
            needs = [re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", x).strip() for x in p.read_text(encoding="utf-8", errors="replace").splitlines()]
            needs = [x[:300] for x in needs if len(x.split()) > 1 and not x.startswith("#")]
        d = desk.load(path, prog, {"goals": []}, True)
        if any(g["name"].lower() == name.lower() for g in d["goals"]):
            raise desk.Fail(f"{name} is there already")
        d["goals"].append({"name": name[:120], "on": kd.today().isoformat(), "needs": [{"what": x, "evidence": [], "met": False} for x in needs]})
        desk.save(path, d, prog)
        _ignore(path.parent)
        print(f"{name}: {desk.plural(len(needs), 'requirement')}.")
        return 0
    if sub != "show":
        role = desk.opt(argv, "--role")
        d = desk.load(path, prog, {"goals": []}, True)
        if not d["goals"]:
            raise desk.Fail('no target role yet: kit-wins goal new "ROLE"')
        g = desk.find(d["goals"], role, "role") if role else d["goals"][-1]
        if sub == "drop":
            d["goals"].remove(desk.find(d["goals"], " ".join(argv) or role, "role"))
        elif sub == "need":
            if not argv:
                raise desk.Fail('kit-wins goal need "REQUIREMENT"')
            g["needs"].append({"what": " ".join(argv)[:300], "evidence": [], "met": False})
        else:
            if not argv or not argv[0].isdigit() or not 1 <= int(argv[0]) <= len(g["needs"]):
                raise desk.Fail(f"kit-wins goal {sub} N" + (' "WHAT SHOWS IT"' if sub == "evidence" else "") + f" (1 to {len(g['needs'])})")
            n = g["needs"][int(argv.pop(0)) - 1]
            if sub == "met":
                n["met"] = True
            elif not argv:
                raise desk.Fail('kit-wins goal evidence N "WHAT SHOWS IT"')
            else:
                n["evidence"].append({"what": " ".join(argv)[:300], "on": kd.today().isoformat()})
        desk.save(path, d, prog)
        print("Kept.")
        return 0
    name = " ".join(argv).strip()
    d = desk.load(path, prog, {"goals": []})
    if not d["goals"]:
        print('No target role yet: kit-wins goal new "ROLE" --needs FILE')
        return 0
    g = desk.find(d["goals"], name, "role") if name else d["goals"][-1]
    record = _record()
    print(f"{g['name']}: {desk.plural(len(g['needs']), 'requirement')} against {desk.plural(len(record), 'finished thing')} in your record")
    gaps = []
    for i, n in enumerate(g["needs"], 1):
        w = words(n["what"])
        near = sorted(((len(w & words(t)), t, src) for t, src in record), key=lambda x: -x[0])
        near = [x for x in near if x[0] >= 2][:2]
        state = "met" if n["met"] else "shown" if n["evidence"] else "maybe" if near else "nothing yet"
        print(f"  {i}. {n['what']}: {state}")
        for e in n["evidence"][:3]:
            print(f"       {e['what']}")
        if not n["evidence"] and not n["met"]:
            for _s, t, src in near:
                print(f"       could be: {kd.clip(t, 110)} ({src})")
            if not near:
                gaps.append((i, n["what"]))
    if gaps:
        print("A next assignment could fill: " + "; ".join(f"{i}. {kd.clip(w, 70)}" for i, w in gaps[:5]))
    print('"Could be" is Kit matching words: say so with kit-wins goal evidence N "WHAT SHOWS IT".')
    return 0


def _ignore(folder):
    f = folder / ".gitignore"
    if not f.exists():
        f.write_text("*\n", encoding="utf-8")


def _record():
    """[(what, where it's from)]: the wins log, and the learning list if there's one."""
    out = []
    for rel, src in (("memory/accomplishments.md", "finished work"), ("memory/learning.md", "learning"), ("memory/feedback-received.md", "feedback")):
        p = desk.kit() / rel
        if p.is_file():
            out += [(re.sub(r"^\s*[-*]\s*", "", x).strip(), src) for x in p.read_text(encoding="utf-8", errors="replace").splitlines() if re.match(r"\s*[-*]\s+\S", x)]
    return out
