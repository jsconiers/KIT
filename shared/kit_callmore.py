"""kit_callmore: meetings that run out of time, and calls that break in (1.10.0).

  kit-meetprep office add WHO "TOPIC" [--minutes 10] [--private] | office [--for 60] | office --sheet | office done N...
                             office hours: who wants what, like topics together, private ones apart. --sheet is the one to share, and a
                             private topic is only its minutes there
  kit-meetprep third [--project P] [--meetings 3]
                             a topic on three meetings' minutes with no decision, and what each meeting said was missing
  kit-touch rang [FILE | --in FOLDER]
                             where you were when the phone rang: the document, its section, and what came next
  kit-touch cut NAME --agenda FILE --at N [--open "QUESTION"] | resume NAME [--done]
                             a call that was cut off: the last point reached and the next open question, and where the next one starts
  kit-touch say NAME ["SPELLING" | --clear]
                             how a name sounds, as the person gave it to you. Kit never works one out

Kept: threads/office.json, and with your people in touch.json, "cut" and "sounds". Nothing is sent. Standard library only.
"""
import datetime as dt
import pathlib
import re
import unicodedata

import kit_agenda
import kit_daily as kd
import kit_desk as desk
import kit_weekread as wr

PROG = "kit-meetprep"


# ------------------------------------------------------------------ office hours (52)
def together(rows):
    """ROWS in groups: one is with the others when it's about what the group's first is."""
    out = []
    for r in rows:
        g = next((g for g in out if wr.alike(g[0]["what"], r["what"])), None)
        (g.append(r) if g else out.append([r]))
    return out


def cmd_office(argv):
    path = desk.kit() / "threads" / "office.json"
    blank = {"topics": []}
    usage = 'kit-meetprep office add WHO "TOPIC" [--minutes 10] [--private] | office [--for 60] [--sheet] | office done N...'
    if argv[:1] == ["add"]:
        given = desk.opt(argv, "--minutes")
        minutes, private = desk.number(given or "10", "--minutes", 1, 240, True), desk.flag(argv, "--private")
        if len(argv) != 3 or not argv[1].strip() or not argv[2].strip():
            raise desk.Fail(usage)
        desk.no_secret(*argv[1:])
        d = desk.load(path, PROG, blank, True)
        r = {"id": desk.new_id(d, "topics"), "who": " ".join(argv[1].split())[:80], "what": " ".join(argv[2].split())[:200], "minutes": minutes, "said": bool(given), "private": private, "on": kd.today().isoformat()}
        d["topics"].append(r)
        desk.save(path, d, PROG)
        like = [x for x in d["topics"] if x is not r and not x["private"] and not private and wr.alike(x["what"], r["what"])]
        print(f"{r['id']}. {r['who']}: {r['what']} ({minutes}m{', private' if private else ''})." + (f" Like {like[0]['who']}'s: {like[0]['what']}." if like else ""))
        return 0
    if argv[:1] == ["done"]:
        d = desk.load(path, PROG, blank, True)
        if len(argv) < 2:
            raise desk.Fail(usage)
        rows = [desk.find(d["topics"], n, "topic", "what") for n in argv[1:]]
        d["topics"] = [r for r in d["topics"] if r not in rows]
        desk.save(path, d, PROG)
        print("Taken off: " + "; ".join(f"{r['who']}, {r['what']}" for r in rows))
        return 0
    room, sheet = desk.opt(argv, "--for"), desk.flag(argv, "--sheet")
    room = desk.number(room, "--for", 5, 600, True) if room else 0
    desk.done(argv, usage)
    rows = desk.load(path, PROG, blank)["topics"]
    if not rows:
        print("Nothing is waiting for office hours.")
        return 0
    open_, private, at = [r for r in rows if not r["private"]], [r for r in rows if r["private"]], 0
    print(f"Office hours: {desk.plural(len(rows), 'topic')}, {wr.hm(sum(r['minutes'] for r in rows))}.")
    for g in sorted(together(open_), key=lambda g: -len(g)):
        if len(g) > 1:
            print(f"Together, {wr.hm(sum(r['minutes'] for r in g))} ({', '.join(dict.fromkeys(r['who'] for r in g))}):")
        for r in g:
            print(f"{'  ' if len(g) > 1 else ''}- " + ("" if sheet else f"{r['id']}. ") + f"{r['who']}: {r['what']} ({r['minutes']}m{'' if r['said'] or sheet else ', a guess'})")
    if private:
        print("On their own, with nobody else there:")
        for r in private:
            print(f"- private ({r['minutes']}m)" if sheet else f"- {r['id']}. {r['who']}: {r['what']} ({r['minutes']}m)")
    if room:
        for g in together(open_) + [[r] for r in private]:
            at += sum(r["minutes"] for r in g)
        print(f"It fits in {wr.hm(room)}." if at <= room else f"That's {wr.hm(at - room)} more than {wr.hm(room)}.")
    if not sheet:
        print("Private ones are named here only. To share it: kit-meetprep office --sheet")
    return 0


# ------------------------------------------------------------------ the same topic, a third time (53)
PLACE = re.compile(r"(?i)^(?:\d+[.)]?\s*)?(?:agenda|topics?|discussion|discussed|items?|notes|open (?:questions|items|topics)|deferred|carried)\b")
LACKS = re.compile(r"(?i)\b(?:waiting (?:on|for)|need(?:s|ed)?\b|missing|lack(?:s|ed|ing)?\b|no (?:numbers?|figures?|quote|budget|owner|data|answer|estimate|sponsor)|not (?:yet )?(?:ready|available|known|agreed|here)|until|depends on|pending|without|"
                   r"to be confirmed|unclear|didn't have|don't have|hasn't|haven't|absent|deferred|postponed|tabled|carried over|ran out of time)\b")
HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
ITEM = re.compile(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s*)?(.+?)\s*$")


def topics(text):
    """[(topic, [the lines said under it])] of one meeting's minutes: the items and the headings under its agenda, topics, or discussion."""
    out, level, cur = [], 0, None
    for ln in text.splitlines():
        h = HEAD.match(ln)
        if h:
            n = len(h.group(1))
            if PLACE.match(h.group(2)):
                level, cur = n, None
            elif level and n > level:
                cur = (h.group(2), [])
                out.append(cur)
            else:
                level, cur = 0, None
            continue
        m = ITEM.match(ln) if level else None
        if m and (cur is None or cur[1] is not None and cur[2:] == ("item",)):
            what = re.sub(r"[*_`]+", "", m.group(1))
            name = re.split(r":\s|\s[\u2013\u2014-]\s|\.\s", what)[0]
            cur = (kit_agenda.TIME.sub("", kit_agenda.MUST.sub("", name)).strip(" .,()"), [what], "item")
            out.append(cur)
        elif cur and ln.strip():
            cur[1].append(re.sub(r"^\s*[-*+]\s+|[*_`]+", "", ln).strip())
    return [(c[0], c[1]) for c in out if len(wr.about(c[0])) and len(c[0]) > 3]


def third(meetings, least=3):
    """[(topic, [(day, what it said was missing, or "")])] for MEETINGS [(day, text)]: on LEAST or more with no decision since the first of them."""
    from kit_archsys import tool
    decisions = tool("kit-decisions").decisions_in
    groups = []
    for day, text in sorted(meetings, key=lambda m: m[0]):
        made = [x["text"] for x in decisions(text) if not re.search(r"(?i)\b(?:no decision|not (?:yet )?decided|deferred|postponed|tabled|carried over|to be decided)\b", x["text"])]
        for what, said in topics(text):
            missing = next((s for x in said for s in re.split(r"(?<=[.!?;])\s+", x) if LACKS.search(s)), "")
            g = next((g for g in groups if wr.alike(g["what"], what)), None)
            if g is None:
                g = {"what": what, "at": []}
                groups.append(g)
            if g["at"] and g["at"][-1][0] == day:
                g["at"][-1] = (day, g["at"][-1][1] or missing)
            else:
                g["at"].append((day, missing))
        for g in groups:                                          # a decision ends the count, one made with no agenda item too
            if any(wr.alike(g["what"], x) for x in made):
                g["at"] = []
    return sorted(((g["what"], g["at"]) for g in groups if len(g["at"]) >= least), key=lambda x: (-len(x[1]), x[0]))


def cmd_third(argv):
    project, least = desk.opt(argv, "--project"), desk.number(desk.opt(argv, "--meetings", "3"), "--meetings", 2, 20, True)
    desk.done(argv, "kit-meetprep third [--project P] [--meetings 3]")
    root = kd.library_root()
    arts = root / "artifacts" if root else None
    if not arts or not arts.is_dir():
        raise desk.Fail("there's no library with minutes in it (memory/context/library.md names its folder)")
    if project and not (arts / project).is_dir():
        raise desk.Fail(f"no project folder called {project} in the library")
    from kit_archsys import tool
    dated, found, read = tool("kit-decisions").minutes_date, 0, 0
    for proj in [arts / project] if project else sorted(p for p in arts.iterdir() if p.is_dir()):
        rows = []
        for f in sorted((proj / "meetings").glob("*.md")):
            text = kd.read(f)
            day = dated(f, text)
            if day and f.name not in ("LOG.md", "INDEX.md"):
                rows.append((day, text))
        read += len(rows)
        for what, at in third(rows, least):
            found += 1
            print(f"{proj.name}: {what}, on {len(at)} meetings with no decision.")
            for day, missing in at:
                print(f"  {kd.fmt(day)}: " + (f"missing: {kd.clip(missing, 160)}" if missing else "the minutes don't say what was missing"))
    if not found:
        print(f"No topic was on {least} meetings with no decision, in {desk.plural(read, 'set')} of minutes.")
        return 0
    print("Matched by the topic's words, and a decision counts only under the minutes' Decisions heading.")
    return 0


# ------------------------------------------------------------------ where you were when the phone rang (54)
KINDS = (".docx", ".md", ".txt")


def _newest(folder):
    top = pathlib.Path(folder).expanduser()
    if not top.is_dir():
        raise desk.Fail(f"no folder {folder}")
    found = [p for p in top.rglob("*") if p.suffix.lower() in KINDS and p.is_file() and not p.name.startswith(("~$", "."))]
    if not found:
        raise desk.Fail(f"no Word or text document in {folder}")
    return max(found, key=lambda p: p.stat().st_mtime)


def place_in(path):
    """(section, the paragraph you were in, what comes next, how it's known): Word keeps the last place typed in; in a text file only a
    paragraph that breaks off shows it, and with none, or more than one, HOW is ""."""
    import kit_doctext as kt
    if path.suffix.lower() == ".docx":
        import zipfile
        try:
            z = zipfile.ZipFile(path)
            styles, body = kt._styles(z), kt._part(z, "word/document.xml").find(kt.W + "body")
        except (OSError, KeyError, zipfile.BadZipFile, kt.ET.ParseError):
            raise desk.Fail(f"{path.name} can't be read as a Word document (is it still being saved?)")
        sec, here, nxt, hit = "", "", "", False
        for p in body.iter(kt.W + "p") if body is not None else []:
            text = kt._ptext(p)
            if hit and text:
                nxt = text
                break
            if not hit and text and kt._heading_level(kt._pstyle(p, styles), text) is not None:
                sec = text
            if any(b.get(kt.W + "name") == "_GoBack" for b in p.iter(kt.W + "bookmarkStart")):
                hit, here = True, text
        return (sec, here, nxt, "the last place typed in, as Word saved it") if hit else ("", "", "", "")
    rows = kt.blocks(path)
    broken = [i for i, b in enumerate(rows) if b.kind == "para" and len(b.text.split()) > 2 and not re.search(r"[.!?:;)\]\"'\u201d\u2019|*_`>]\s*$", b.text) and not re.match(r"\s*(?:[-*+]|\d+[.)])\s", b.text)]
    if len(broken) != 1:
        return "", "", "", ""
    i = broken[0]
    return rows[i].section, rows[i].text, rows[i + 1].text if i + 1 < len(rows) else "", "a guess: the one paragraph that breaks off"


def cmd_rang(argv):
    import kit_undo
    kit_undo.none("it only reads")
    folder = desk.opt(argv, "--in")
    if len(argv) + bool(folder) != 1 or argv and argv[0].startswith("--"):
        raise desk.Fail("kit-touch rang FILE | rang --in FOLDER (the newest document in it)")
    path = _newest(folder) if folder else pathlib.Path(argv[0]).expanduser()
    if not path.is_file() or path.suffix.lower() not in KINDS:
        raise desk.Fail(f"{path.name}: a Word document or a text file ({', '.join(KINDS)}) that's there")
    sec, here, nxt, how = place_in(path)
    saved = dt.datetime.fromtimestamp(path.stat().st_mtime)
    if not how:
        print(f"{path.name}, saved {saved:%H:%M} on {kd.fmt(saved.date())}. It doesn't show where in it you were.")
        return 0
    print(f"You were in {path.name}, " + (f"\"{kd.clip(sec, 80)}\"" if sec else "before its first heading") + (f", at \"...{here[-70:].lstrip()}\"" if here else ", on an empty line")
          + ("; next came " + f"\"{kd.clip(nxt, 80)}\"." if nxt else "; that was the end of it."))
    print(f"({how[0].upper() + how[1:]}, {saved:%H:%M} on {kd.fmt(saved.date())}. Words typed since aren't in it.)")
    return 0


# ------------------------------------------------------------------ a handoff for an interrupted call (64)
def cmd_cut(argv, load, save):
    usage = 'kit-touch cut NAME --agenda FILE --at N [--open "QUESTION"]'
    f, at, ask = desk.opt(argv, "--agenda"), desk.opt(argv, "--at"), desk.opt(argv, "--open", "")
    name = " ".join(" ".join(argv).split())[:80]
    if not name or name.startswith("--") or not f or not at:
        raise desk.Fail(usage)
    try:
        title, items = kit_agenda.read(pathlib.Path(f).expanduser().read_text(encoding="utf-8-sig"))
    except OSError as e:
        raise desk.Fail(f"can't read {f}: {e.strerror}")
    except ValueError as e:
        raise desk.Fail(str(e))
    n = desk.number(at, "--at (the number of the last point you reached)", 0, len(items), True)
    desk.no_secret(ask)
    d = load()
    rows = d.setdefault("cut", [])
    rows[:] = [r for r in rows if _sound(r["name"]) != _sound(name)]
    rows.append({"name": name, "title": title[:120], "items": [{"what": x["what"][:200], "minutes": x["minutes"]} for x in items], "at": n, "open": ask.strip()[:300], "on": kd.now().isoformat(timespec="minutes")})
    save(d)
    print("Kept. " + "\n".join(resume_lines(rows[-1])))
    print(f"When you're back on: kit-touch resume {name}")
    return 0


def resume_lines(r):
    items, n = r["items"], r["at"]
    out = [f"{r['name']}" + (f", {r['title']}" if r["title"] else "") + ": " + (f"you'd reached {n} of {len(items)}, {items[n - 1]['what']}." if n else "you hadn't reached the first point.")]
    if r["open"]:
        out.append(f"Start with: {r['open']}")
    left = items[n:]
    if left:
        out.append(("Then: " if r["open"] else "Start with: ") + "; ".join(x["what"] for x in left) + f" ({wr.hm(sum(x['minutes'] for x in left))} as planned).")
    elif not r["open"]:
        out.append("Nothing on the agenda was left.")
    return out


def cmd_resume(argv, load, save):
    done = desk.flag(argv, "--done")
    name = " ".join(argv)
    d = load()
    rows = d.get("cut", [])
    if not name:
        print("\n".join(f"  {r['name']}, {kd.fmt(dt.datetime.fromisoformat(r['on']).date())}" for r in rows) or "No call was cut off.")
        return 0
    r = next((r for r in rows if _sound(r["name"]) == _sound(name)), None)
    if not r:
        fit = [r for r in rows if _sound(r["name"]).split()[:1] == [_sound(name)]]
        if len({_sound(r["name"]) for r in fit}) > 1:             # two Anns: the older one's was finished (1.10.2)
            raise desk.Fail(f"{name} could be {' or '.join(dict.fromkeys(r['name'] for r in fit))}: say which. Nothing was changed")
        r = fit[0] if fit else None
    if not r:
        raise desk.Fail(f"no call with {name} was cut off (kit-touch resume lists them)")
    if done:
        rows.remove(r)
        save(d)
        print(f"Finished: {r['name']}.")
        return 0
    on = dt.datetime.fromisoformat(r["on"])
    print(f"Cut off {kd.fmt(on.date())} at {on:%H:%M}.")
    print("\n".join(resume_lines(r) + said(d, r["name"])))
    print(f"When it's finished: kit-touch resume {r['name']} --done")
    return 0


# ------------------------------------------------------------------ a pronunciation notebook (65)
def _sound(name):
    """A name as the notebook files it, in any script: kit-touch's own way of comparing drops every letter that isn't a to z."""
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", name).casefold()))


def said(d, *names):
    """[a line] for each of NAMES whose sound the person gave you. A first name alone finds nobody: two people can share one."""
    got = d.get("sounds", {})
    return [f"Say {got[_sound(n)]['name']}: {got[_sound(n)]['said']}" for n in names if _sound(n) in got]


def cmd_say(argv, load, save):
    clear = desk.flag(argv, "--clear")
    d = load()
    got = d.get("sounds", {})
    if not argv:
        print("\n".join(f"  {x['name']}: {x['said']} (given {kd.fmt(dt.date.fromisoformat(x['on']))})" for _k, x in sorted(got.items())) or "No spellings yet. When someone tells you how to say their name: kit-touch say NAME \"SPELLING\"")
        return 0
    if not _sound(argv[0]) or len(argv) > 2 or argv[0].startswith("--") or clear and len(argv) != 1:
        raise desk.Fail('kit-touch say "NAME" ["SPELLING" | --clear] (the name in quotes)')
    name = " ".join(argv[0].split())[:80]
    if len(argv) == 2:
        spelling = " ".join(argv[1].split())[:120]
        if not spelling:
            raise desk.Fail("the spelling is empty")
        d.setdefault("sounds", {})[_sound(name)] = {"name": name, "said": spelling, "on": kd.today().isoformat()}
        save(d)
        print(f"Kept: {name}, {spelling}.")
        return 0
    if _sound(name) not in got:
        print(f"{name} hasn't given you one, and Kit doesn't guess. Ask them.")
        return 0
    if clear:
        del d["sounds"][_sound(name)]
        save(d)
        print(f"Taken out: {name}.")
        return 0
    print(said(d, name)[0] + f" (given {kd.fmt(dt.date.fromisoformat(got[_sound(name)]['on']))})")
    return 0
