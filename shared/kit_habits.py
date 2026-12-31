"""kit_habits: a correction you keep making, and a rule you say once, offered as a preference (1.10), for kit-edits saw, offers, keep, no, and
rule. Nothing is kept until you've seen it whole and said yes.

  seen(ke, desk, draft, yours, piece)   the small changes from a draft to your version of it, by kit-edits' own comparing: words swapped, a
                              short phrase cut or added, the greeting, the sign-off. Never a whole document, and never a change with a
                              person's name or a number in it
  offers(d)                   [{"id", "desk", "text", "n", "example"}]: a change seen in three different pieces for one desk (LEAST), that you
                              haven't kept or turned down
  reach(kit, rule)            ([(desk, the words that point to it)], [every desk]): the pages of Kit's handbook the rule's words belong to
  page(rule, why, desks, example)    the preference as it would be kept: the rule, then Why, then How to apply, as KIT.md asks
  near(kit, rule)             what's kept already that says something like it
  keep(kit, page, lesson)     the page in preferences/ (or lessons/), and its line in that folder's INDEX.md, which every session loads

Said once, kept once: one page that names its desks, not a copy in each. The yes has to carry the mark the page was shown with, so what's
kept is what was seen. What was seen is in .install/state/drafts/, out of Kit's history and readable only by you, for EDITS_KEEP_DAYS.
Kit sees only the pairs it's shown: it can't watch you edit a file. Standard library only.
"""
import datetime as dt
import hashlib
import json
import pathlib
import re

import kit_closed
import kit_daily as kd
import kit_desk as desk
import kit_discreet
import kit_ledger
import kit_save
import kit_watched

LEAST = 3
LONGEST = 12                                             # words in a change worth keeping; a longer one is a rewrite, not a habit
LEDGER = ".install/state/drafts/corrections.json"
SAID = {"swap": lambda a, b: f'Write "{b}", not "{a}"', "cut": lambda a, b: f'Leave out "{a}"', "add": lambda a, b: f'Include "{b}"',
        "greeting": lambda a, b: f'Open with "{b}", not "{a}"' if b != "(none)" else f'Leave out the greeting "{a}"',
        "signoff": lambda a, b: f'Sign off with "{b}", not "{a}"' if b != "(none)" else f'Leave out the sign-off "{a}"'}
COMMON = set("""always never please every any all when write use say keep make want need don dont not should must only more less kit draft drafts
word words them they than then there these those what which with without into about after before because instead each one two""".split())


def flat(s):
    return " ".join(str(s or "").split())


def desks(kit):
    """The desks a rule can be for: a page each in Kit's handbook, and mail."""
    d = pathlib.Path(kit) / "desks"
    return sorted({p.stem for p in d.glob("*.md")} | {"mail"}) if d.is_dir() else ["mail"]


def _desk(kit, name):
    n = flat(name).lower()
    if n not in desks(kit):
        raise desk.Fail(f"no desk {name!r}: {', '.join(desks(kit))}")
    return n


def _private(text):
    """Why TEXT can't be kept at all, or ""."""
    try:
        desk.no_secret(text)
    except desk.Fail as e:
        return str(e)
    got = kit_discreet.kinds(text, "teaching")
    if "number" in got or re.search(r"\d{5,}", text):
        return "that has a long number in it, and a preference is read in every folder"
    if "where" in got or kd.EMAIL.search(text):
        return "that has an address in it, and a preference is read in every folder"
    return ""


def _read(path, kit):
    """A document's text; one in a closed folder isn't opened."""
    import kit_doctext
    p = pathlib.Path(path).expanduser()
    try:
        kit_closed.check(p, "text", kit)
    except kit_closed.Closed as e:
        raise desk.Fail(f"Kit's {e.folder}/ folder is closed, so its documents aren't compared. Say the change itself: --was \"WORDS\" --now \"WORDS\" --in \"THE PIECE\"")
    try:
        return "\n\n".join(b.text for b in kit_doctext.blocks(p)) if p.suffix.lower() in (".docx", ".pdf", ".pptx") else p.read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        raise desk.Fail(f"can't read {p.name}: {getattr(e, 'strerror', None) or e}")


def seen(ke, draft, yours):
    """([(kind, was, now)], how many were left out: a name, a number, or too long)."""
    c = ke.compare(draft, yours)
    rows = [("swap", a, b) for a, b in c["swaps"] if a and b and a != b] + [("cut", ke.norm(x), "") for x in c["removed"]] + [("add", "", ke.norm(x)) for x in c["added"]]
    rows += [(k, *c[k]) for k in ("greeting", "signoff") if c[k]]
    names = {w for n in kit_discreet.last_names(draft + "\n" + yours) for w in ke.norm(n).split()}
    keep = [r for r in dict.fromkeys(rows) if 0 < len(f"{r[1]} {r[2]}".split()) <= LONGEST * 2 and max(len(r[1].split()), len(r[2].split())) <= LONGEST
            and not names & set(ke.norm(f"{r[1]} {r[2]}").split()) and not _private(f"{r[1]} {r[2]}")]
    return keep, len(set(rows)) - len(keep)


def _key(r):
    return hashlib.sha256("|".join([r["desk"], r["kind"], r["was"].casefold(), r["now"].casefold()]).encode()).hexdigest()[:5]


def offers(d):
    by = {}
    for r in d["rows"]:
        by.setdefault(_key(r), []).append(r)
    out = []
    for k, rs in by.items():
        n = len({r["piece"] for r in rs})
        if n >= LEAST and k not in d["settled"]:
            last = max(rs, key=lambda r: r["on"])
            out.append({"id": k, "desk": last["desk"], "text": SAID[last["kind"]](last["was"], last["now"]), "n": n,
                        "example": f"on {kd.fmt(dt.date.fromisoformat(last['on']))} " + (f'"{last["was"]}" became "{last["now"]}"' if last["was"] and last["now"] else
                                                                                          f'"{last["was"]}" was taken out' if last["was"] else f'"{last["now"]}" was put in')})
    return sorted(out, key=lambda x: (x["desk"], -x["n"], x["text"]))


def _stem(w):
    return re.sub(r"(?:ing|ies|es|s|ed)$", "", w) if len(w) > 4 else w


def _words(text):
    return {_stem(w) for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in COMMON and w not in kd.STOP}


def reach(kit, rule):
    d, pages = pathlib.Path(kit) / "desks", {}
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        pages[p.stem] = _words(p.stem + " " + kd.read(p))
    pages.setdefault("mail", _words("mail email message messages reply replies thread greeting recipient"))
    want, out = _words(rule), []
    for name, have in pages.items():
        told = sorted(w for w in want & have if sum(w in h for h in pages.values()) <= max(1, len(pages) // 3))
        if told:
            out.append((name, told))
    return out, sorted(pages)


def near(kit, rule):
    want, out = _words(rule), []
    for f in sorted(list((kit / "preferences").glob("*.md")) + list((kit / "lessons").glob("*.md")) + [kit / "memory/mail-style.md"]):
        if f.name == "INDEX.md" or not f.is_file():
            continue
        for ln in kd.read(f).splitlines():
            have = _words(ln)
            if have and want and not ln.startswith("**") and len(want & have) >= max(2, (len(want) + 1) // 2) or flat(ln).lower().strip("- .") == flat(rule).lower().strip("- ."):
                out.append((f.relative_to(kit).as_posix(), flat(ln.strip("#- "))[:160]))
                break
    return out


def page(rule, why, at, every, example):
    rule = flat(rule).rstrip(".") + "."
    title = " ".join(rule.rstrip(".").split()[:9])
    where = "At every desk." if every else f"At {'this desk' if len(at) == 1 else 'these desks'}: {', '.join(at)}."
    said = flat(why).rstrip(".") + "." if why else f"{kd.owner()} asked for it on {kd.fmt(kd.today())}. No reason was given."
    return f"# {title}\n\n{rule}\n\n**Why:** {said}\n\n**How to apply:** {where}" + (f" For example, {flat(example).rstrip('.')}." if example else "") + "\n"


def _place(kit, text, lesson):
    """(the file it would be, whether that very page is there already)."""
    folder = kit / ("lessons" if lesson else "preferences")
    slug, n = kd.slug(text.split("\n", 1)[0][2:], 50), 1
    while True:
        p = folder / f"{slug}{'' if n == 1 else f'-{n}'}.md"
        if not p.exists():
            return p, False
        if kd.read(p) == text:
            return p, True
        n += 1


def _mark(place, text):
    return hashlib.sha256(f"{place}\n{text}".encode()).hexdigest()[:6]


def keep(kit, text, lesson):
    p, there = _place(kit, text, lesson)
    index = p.parent / "INDEX.md"
    try:
        lines = index.read_text(encoding="utf-8")
    except FileNotFoundError:
        lines = f"# {'Lessons' if lesson else 'Preferences'}\n"
    except (OSError, UnicodeDecodeError):
        raise desk.Fail(f"{index.relative_to(kit)} can't be read, so nothing was kept")
    if not there:
        kd.write(p, text)
    if f"@{p.name}" not in [ln.strip() for ln in lines.splitlines()]:
        kit_save.text(index, lines + ("" if lines.endswith("\n") else "\n") + ("" if re.search(r"^@.*\n?\Z", lines, re.M) else "\n") + f"@{p.name}\n")
    return p


def _attended(what):
    who = kit_watched.nobody()
    if who:
        raise desk.Fail(f"this is {who}, and {what} only with you there to say yes. Nothing was changed")


def _show_or_keep(kit, text, lesson, yes, again, notes=()):
    """Shown first; kept when YES is the mark it was shown with. True when it was kept."""
    p, there = _place(kit, text, lesson)
    if there and f"@{p.name}" in kd.read(p.parent / "INDEX.md"):
        print(f"That's kept already, in {p.relative_to(kit)}.")
        return True
    mark = _mark(p.relative_to(kit).as_posix(), text)
    if yes is not None and yes == mark:
        p = keep(kit, text, lesson)
        print(f"Kept in {p.relative_to(kit)}, and every session from the next one reads it. `kit-undo last` takes it back.")
        return True
    if yes is not None:
        print("That mark isn't this page's: it changed since it was shown, or it was never shown. Here it is now.\n")
    print(f"It would be kept as {p.relative_to(kit)}:\n\n" + "\n".join("  " + ln for ln in text.splitlines()) + "\n")
    for n in notes:
        print(f"- {n}")
    print(f"Nothing is kept yet. If that's right: {again} --yes {mark}")
    return False


def _names(text):
    got = kit_discreet.last_names(text)
    return [f"It may name someone ({', '.join(got[:3])}). A preference is read in every folder, work ones too: leave a private person's name out"] if got else []


# ---- the commands --------------------------------------------------------------------------------------------------
def cmd_saw(ke, argv):
    use = 'kit-edits saw DESK --draft FILE --yours FILE | saw DESK --was "WORDS" --now "WORDS" --in "THE PIECE"'
    draft, yours, was, now, piece = (desk.opt(argv, x) for x in ("--draft", "--yours", "--was", "--now", "--in"))
    kit = desk.kit()
    _attended("a correction is noted")
    if len(argv) != 1 or bool(draft and yours) == bool(piece and (was or now)):
        raise desk.Fail(use)
    name, out = _desk(kit, argv[0]), 0
    if draft:
        a, b = _read(draft, kit), _read(yours, kit)
        rows, out = seen(ke, a, b)
        mark = a
    else:
        was, now = flat(was), flat(now)
        if was == now or max(len(was.split()), len(now.split())) > LONGEST:
            raise desk.Fail(f"give the few words that changed ({LONGEST} at most), and what they became")
        why = _private(f"{was} {now}") or (_names(f"{was}. {now}") or [""])[0]
        if why:
            raise desk.Fail(why)
        rows, mark = [("swap" if was and now else "cut" if was else "add", was, now)], flat(piece).lower()
    if not rows:
        print("No small change to note between the two" + (f" ({desk.plural(out, 'change')} left out: a name, a number, or too long)" if out else "") + ".")
        return 0
    ke.kept_folder()
    first = (kd.today() - dt.timedelta(days=ke.keep_days())).isoformat()
    with kit_ledger.edit(kit / LEDGER, {"rows": [], "settled": {}}, desk="kit-edits") as d:
        tag = hashlib.sha256(f"{name}|{mark}".encode()).hexdigest()[:12]
        d["rows"] = [r for r in d["rows"] if r["on"] >= first and not (draft and r["piece"] == tag)]       # the same draft compared again: what it shows now
        for k, a, b in rows:
            row = {"desk": name, "piece": tag, "on": kd.today().isoformat(), "kind": k, "was": a, "now": b}
            if not any(_key(r) == _key(row) and r["piece"] == tag for r in d["rows"]):
                d["rows"].append(row)
        got = [o for o in offers(d) if o["desk"] == name]
    print(f"Noted for {name}: {desk.plural(len(rows), 'change')}" + (f"; {out} left out (a name, a number, or too long)" if out else "") + ".")
    return _tell(got)


def _tell(got):
    for o in got:
        print(f"{o['id']}  You've made this change in {o['n']} different pieces for {o['desk']}: {o['text']} (for example, {o['example']}).\n"
              f"     Remember it? `kit-edits keep {o['id']}` shows what would be kept; `kit-edits no {o['id']}` and it isn't offered again.")
    return 0


def _ledger(kit):
    d = kit_ledger.load(kit / LEDGER, {"rows": [], "settled": {}}, desk="kit-edits")
    return d


def cmd_offers(ke, argv):
    desk.done(argv, "kit-edits offers")
    kit = desk.kit()
    d = _ledger(kit)
    got = offers(d)
    if not got:
        print(f"Nothing to offer: no change has come up in {LEAST} different pieces for one desk" + (f" ({desk.plural(len(d['rows']), 'change')} noted so far)." if d["rows"] else ", and none has been noted yet."))
    return _tell(got)


def _offer(kit, name):
    got = [o for o in offers(_ledger(kit)) if o["id"] == name.lower()]
    if not got:
        raise desk.Fail(f"no offer {name!r} (kit-edits offers)")
    return got[0]


def cmd_keep(ke, argv):
    yes, why, kit = desk.opt(argv, "--yes"), desk.opt(argv, "--why"), desk.kit()
    if len(argv) != 1:
        raise desk.Fail('kit-edits keep ID [--why "WHY"] [--yes MARK]')
    _attended("a preference is kept")
    o = _offer(kit, argv[0])
    if why and _private(why):
        raise desk.Fail(_private(why))
    text = page(o["text"], why or f"{kd.owner()} made the same change in {o['n']} different pieces", [o["desk"]], False, o["example"])
    again = f"kit-edits keep {o['id']}" + (f" --why {json.dumps(flat(why), ensure_ascii=False)}" if why else "")
    notes = [f"Kept already, and close to it: {f}: {ln}" for f, ln in near(kit, o["text"])] + _names(text)
    if _show_or_keep(kit, text, False, yes, again, notes):
        with kit_ledger.edit(kit / LEDGER, {"rows": [], "settled": {}}, desk="kit-edits") as d:
            d["settled"][o["id"]] = "kept"
    return 0


def cmd_no(ke, argv):
    if len(argv) != 1:
        raise desk.Fail("kit-edits no ID")
    _attended("an offer is turned down")
    kit = desk.kit()
    o = _offer(kit, argv[0])
    with kit_ledger.edit(kit / LEDGER, {"rows": [], "settled": {}}, desk="kit-edits") as d:
        d["settled"][o["id"]] = "no"
    print(f"Not kept, and not offered again: {o['text']} ({o['desk']}).")
    return 0


def cmd_rule(ke, argv):
    yes, why, only, example = (desk.opt(argv, x) for x in ("--yes", "--why", "--desks", "--example"))
    lesson, kit = desk.flag(argv, "--lesson"), desk.kit()
    rule = flat(" ".join(argv))
    if len(rule.split()) < 2:
        raise desk.Fail('kit-edits rule "THE RULE" [--why "WHY"] [--desks a,b | all] [--example "ONE"] [--lesson] [--yes MARK]')
    _attended("a rule is kept")
    bad = _private(" ".join([rule, why or "", example or ""]))
    if bad:
        raise desk.Fail(bad)
    found, every = reach(kit, rule)
    if only and only.lower() != "all":
        at, how = sorted({_desk(kit, x) for x in only.split(",") if x.strip()}), "the desks you named"
        whole = False
    else:
        whole = bool(only) or not found
        at = every if whole else [n for n, _w in found]
        how = "every desk, as you said" if only else "every desk: nothing in it points to one in particular" if whole else "the desks its words belong to: " + "; ".join(f"{n} ({', '.join(w[:4])})" for n, w in found)
    text = page(rule, why, at, whole, example)
    q = lambda s: json.dumps(flat(s), ensure_ascii=False)  # noqa: E731
    again = f"kit-edits rule {q(rule)}" + (f" --why {q(why)}" if why else "") + f" --desks {'all' if whole else ','.join(at)}" + (f" --example {q(example)}" if example else "") + (" --lesson" if lesson else "")
    notes = [f"It would reach {how}. --desks changes that ({', '.join(every)}, or all)"] + [f"Kept already, and close to it: {f}: {ln}" for f, ln in near(kit, rule)] \
        + ([] if why else ["No reason was given: --why adds one"]) + _names(" ".join([rule, why or "", example or ""]))
    _show_or_keep(kit, text, lesson, yes, again, notes)
    return 0


COMMANDS = {"saw": cmd_saw, "offers": cmd_offers, "keep": cmd_keep, "no": cmd_no, "rule": cmd_rule}


def main(ke, argv):
    return desk.call("kit-edits", lambda a: COMMANDS[argv[0]](ke, a), argv[1:])
