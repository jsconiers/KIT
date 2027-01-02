"""kit_measures: a report in the units of its time (kit-glossary measure; 1.10.2): each measure's definition and the day it changed, kept in
PROJECT/measures.md, and a document's comparisons across a change marked. Nothing is converted: how an old figure would read under the new
definition isn't something the definitions say.

  kit-glossary measure show PROJECT
  kit-glossary measure add PROJECT "AVAILABILITY" "MINUTES UP OVER MINUTES IN THE MONTH" [--since DATE] [--unit "%"] [--also "uptime"] [--source WHERE]
        a definition, from the day it began. The first one kept may have no day; each later one needs it
  kit-glossary measure drop PROJECT "AVAILABILITY" [--since DATE]
  kit-glossary measure check PROJECT DOC [DOC ...]
        where a sentence, or a table's row or column, sets two times of one measure side by side that were measured differently, with
        both definitions and a note to put beside them. Exit 1 when there are some

  read(project)                 [{"measure", "definition", "unit", "since" (a day, or None), "also": [...], "source"}]
  periods(text)                 [(as written, first day, last day)]: a day, a month, a quarter, or a year
  under(defs, first, last)      the definitions in force at any time in those days; None among them when nothing says what was
Standard library only.
"""
import calendar
import datetime as dt
import re

import kit_daily as kd
import kit_day
import kit_desk as desk
import kit_doctext as dtx
import kit_mdtable
import kit_save

SHEET = "measures.md"
HEAD = ("Measure", "Definition", "Unit", "Since", "Also written", "Source")
MON = {m[:3]: i for i, m in enumerate(kit_day.MONTHS, 1)}
_M = r"(?P<{0}>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
WHEN = re.compile(r"(?i)(?<![\w$£€.,/-])(?:(?P<iso>\d{4}-\d{2}-\d{2})|(?P<d>\d{1,2})[- ]" + _M.format("dm") + r"[- ,]+(?P<dy>(?:19|20)\d\d)|" + _M.format("em") + r" (?P<e>\d{1,2}),? (?P<ey>(?:19|20)\d\d)"
                  r"|q(?P<q>[1-4])[ -](?P<qy>(?:19|20)\d\d)|(?P<ry>(?:19|20)\d\d)[ -]?q(?P<r>[1-4])|" + _M.format("m") + r"[ -](?P<my>(?:19|20)\d\d)|(?P<ny>(?:19|20)\d\d)-(?P<n>0[1-9]|1[0-2])"
                  r"|(?P<fy>fy ?(?:(?:19|20)\d\d|\d\d))|(?P<y>(?:19|20)\d\d))(?![\w%]|[.,]\d|-\d)")
SIDE = re.compile(r"(?i)\b(?:up|down|rose|risen|fell|fallen|grew|improv\w+|declin\w+|worse\w*|better|higher|lower|increas\w+|decreas\w+|drop\w*|compared|versus|vs|than|last year|year over year|year on year|trend\w*)\b")
USAGE = ('kit-glossary measure show PROJECT | measure add PROJECT "NAME" "DEFINITION" [--since DATE] [--unit U] [--also "A; B"] [--source S] | measure drop PROJECT "NAME" [--since DATE] '
         "| measure check PROJECT DOC [DOC ...]")


def _span(y, m, months=1):
    last = m + months - 1
    return dt.date(y, m, 1), dt.date(y, last, calendar.monthrange(y, last)[1])


def periods(text):
    """A fiscal year has no days here: when it starts is the organization's own, so it comes back with None for both."""
    out = []
    for m in WHEN.finditer(text or ""):
        g = m.groupdict()
        try:
            if g["iso"]:
                a = b = dt.date.fromisoformat(g["iso"])
            elif g["d"]:
                a = b = dt.date(int(g["dy"]), MON[g["dm"].lower()], int(g["d"]))
            elif g["e"]:
                a = b = dt.date(int(g["ey"]), MON[g["em"].lower()], int(g["e"]))
            elif g["q"] or g["r"]:
                a, b = _span(int(g["qy"] or g["ry"]), 3 * int(g["q"] or g["r"]) - 2, 3)
            elif g["m"] or g["n"]:
                a, b = _span(int(g["my"] or g["ny"]), MON[g["m"].lower()] if g["m"] else int(g["n"]))
            elif g["fy"]:
                a = b = None
            else:
                a, b = _span(int(g["y"]), 1, 12)
        except ValueError:
            continue
        out.append((m.group(0), a, b))
    return out


def read(project):
    p = project / SHEET
    if not p.is_file():
        return []
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise desk.Fail(f"{p} can't be read ({type(e).__name__}); it's left as it is")
    got = [r for r in kit_mdtable.rows(text) if "measure" in r and "definition" in r]
    if not got and "|" in text:
        raise desk.Fail(f"{p} has no table with a Measure and a Definition column Kit can read; it's left as it is")
    out = []
    for r in got:
        since = r.get("since", "").strip()
        day = kit_day.whole(since) if since else None
        if since and not day or not r["measure"].strip() or not r["definition"].strip():
            raise desk.Fail(f"{p}: the row for {r['measure'] or '(no name)'} " + (f"has {since!r} for its day, which isn't one with a year" if since and not day else "lacks a name or a definition") + "; the file is left as it is")
        out.append({"measure": r["measure"].strip("* "), "definition": r["definition"], "unit": r.get("unit", ""), "since": day, "also": [x.strip() for x in re.split(r"[;,]", r.get("also written", "")) if x.strip()], "source": r.get("source", "")})
    return out


def _write(project, rows):
    p = project / SHEET
    rows = sorted(rows, key=lambda r: (r["measure"].lower(), r["since"] or dt.date.min))
    table = [kit_mdtable.row(HEAD), "|" + "---|" * len(HEAD)] + [kit_mdtable.row([r["measure"], r["definition"], r["unit"], kd.fmt(r["since"]) if r["since"] else "", "; ".join(r["also"]), r["source"]]) for r in rows]
    old = p.read_text(encoding="utf-8").splitlines() if p.is_file() else []
    at = [i for i, ln in enumerate(old) if ln.strip().startswith("|")]
    if at:                                                # what you wrote above and below the table stays
        end = at[0]
        while end < len(old) and old[end].strip().startswith("|"):
            end += 1
        if at[-1] >= end:
            raise desk.Fail(f"{p} has more than one table, so Kit won't rewrite it: change the row there by hand")
        new = old[:at[0]] + table + old[end:]
    else:
        new = (old + [""] if old else [f"# Measures: {project.name}", "", "How each measure is defined, and the day each definition began, kept by kit-glossary measure.", ""]) + table
    kit_save.text(p, "\n".join(new) + "\n")


def _mine(rows, name):
    k = " ".join(name.lower().split())
    return sorted((r for r in rows if r["measure"].lower() == k), key=lambda r: r["since"] or dt.date.min)


def under(defs, first, last):
    """DEFS in the order they began."""
    out = []
    for i, r in enumerate(defs):
        a, b = r["since"] or dt.date.min, (defs[i + 1]["since"] - dt.timedelta(days=1)) if i + 1 < len(defs) else dt.date.max
        if a <= last and b >= first:
            out.append(r)
    if defs and defs[0]["since"] and first < defs[0]["since"]:
        out.insert(0, None)
    return out


def _named(defs, text):
    words = {defs[0]["measure"]} | {x for r in defs for x in r["also"]}
    return any(re.search(r"(?<!\w)" + r"[\s-]+".join(re.escape(w) for w in re.split(r"[\s-]+", n)) + r"(?!\w)", text, re.I) for n in words if n)


def _def(r):
    return "no definition is kept that far back" if r is None else f"\"{kd.clip(r['definition'], 160)}\"" + (f" ({r['unit']})" if r["unit"] else "")


def _look(defs, whens):
    """What differs, or "", for the times WHENS of one measure set side by side."""
    known, seen = [], set()
    for w, a, b in whens:
        if a and (a, b) not in seen:
            seen.add((a, b))
            known.append((w, under(defs, a, b)))
    if len(known) < 2 or len({id(r) for _w, rs in known for r in rs}) < 2:
        return ""
    groups = []                                           # the times that share their definitions, said once
    for w, rs in known:
        hit = next((g for g in groups if [id(r) for r in g[1]] == [id(r) for r in rs]), None)
        hit[0].append(w) if hit else groups.append(([w], rs))
    return "; ".join(f"{', '.join(ws)}: " + (_def(rs[0]) if len(rs) == 1 else "the definition changed during it, from " + " to ".join(_def(r) for r in rs)) for ws, rs in groups)


def check(measures, blocks):
    """[(measure, where, what)] and [(measure, where)] of comparisons that name no second time."""
    found, vague, head = [], [], []
    for b in blocks:
        if b.kind == "row":
            if dtx.first_row(b):
                head = b.cells
                top = {i: periods(c) for i, c in enumerate(head)}
                cols = {name: [] for name in measures}
                for name, defs in measures.items():
                    cols[name] = [i for i, c in enumerate(head) if i and _named(defs, c)]
                down = {name: [] for name in measures}
                start = b
                continue
            for name, defs in measures.items():
                if b.cells and _named(defs, b.cells[0]):
                    what = _look(defs, [w for i, c in enumerate(b.cells) if i and c.strip() for w in (top.get(i, []) if head else [])])
                    if what:
                        found.append((name, b.where, what))
                if head and cols.get(name) and b.cells and any(i < len(b.cells) and b.cells[i].strip() for i in cols[name]):
                    down[name] += periods(b.cells[0])
                    what = _look(defs, down[name])
                    found[:] = [f for f in found if f[1] != f"{start.where}, down the column" or f[0] != name]
                    if what:
                        found.append((name, f"{start.where}, down the column", what))
            continue
        head = []
        if b.kind == "heading":
            continue
        for s in dtx.sentences(b.text):
            for name, defs in measures.items():
                if not _named(defs, s):
                    continue
                whens = periods(s)
                what = _look(defs, whens)
                if what:
                    found.append((name, b.where, what))
                elif len(defs) > 1 and (len(whens) < 2 and SIDE.search(s) or any(a is None for _w, a, _b in whens) and len({w for w, _a, _b in whens}) > 1):
                    vague.append((name, b.where))
    return found, vague


def cmd(argv):
    argv = list(argv)
    sub, rest = (argv[0] if argv else ""), argv[1:]
    if sub not in ("show", "add", "drop", "check") or not rest:
        raise desk.Fail(USAGE)
    try:
        project = dtx.project_dir(rest[0])
    except dtx.Stop as e:
        raise desk.Fail(str(e))
    if sub == "add":
        since, unit, also, source = desk.opt(rest, "--since"), desk.opt(rest, "--unit", ""), desk.opt(rest, "--also", ""), desk.opt(rest, "--source", "")
        if len(rest) != 3 or not rest[1].strip() or not rest[2].strip():
            raise desk.Fail('kit-glossary measure add PROJECT "NAME" "DEFINITION" [--since DATE] [--unit U] [--also "A; B"] [--source S]')
        rows, day = read(project), kit_day.whole(since) if since else None
        if since and not day:
            raise desk.Fail(f"--since is a day with its year, like 2026-07-01, not {since!r}")
        mine = _mine(rows, rest[1])
        if not day and any(r["since"] for r in mine) or not day and mine:
            raise desk.Fail(f"{mine[0]['measure']} has a definition already: say the day this one began (--since), or drop the old one first. Nothing was changed")
        name = mine[0]["measure"] if mine else " ".join(rest[1].split())
        rows = [r for r in rows if not (r in mine and r["since"] == day)]
        rows.append({"measure": name, "definition": " ".join(rest[2].split()), "unit": unit.strip(), "since": day, "also": [x.strip() for x in re.split(r"[;,]", also) if x.strip()], "source": source.strip()})
        _write(project, rows)
    elif sub == "drop":
        since = desk.opt(rest, "--since")
        if len(rest) != 2:
            raise desk.Fail('kit-glossary measure drop PROJECT "NAME" [--since DATE | --since first]')
        rows = read(project)
        mine = _mine(rows, rest[1])
        gone = [r for r in mine if not since or r["since"] == (None if since == "first" else kit_day.whole(since) or 0)]
        if not gone or len(gone) > 1:
            raise desk.Fail(f"no definition of {rest[1]} is kept" + (f" from {since}" if since else "") if not gone else f"{rest[1]} has {len(mine)} definitions: say which, with --since DATE, or --since first for the one with no day")
        _write(project, [r for r in rows if r is not gone[0]])
        print(f"Taken out of {SHEET}: {gone[0]['measure']}, {_def(gone[0])}.")
        return 0
    rows = read(project)
    if sub != "check":
        if len(rest) != 1 and sub == "show":
            raise desk.Fail("kit-glossary measure show PROJECT")
        if not rows:
            print(f'No measures kept for {project.name}. kit-glossary measure add {project.name} "availability" "minutes up over minutes in the month" --since 2026-07-01')
        for name in sorted({r["measure"].lower() for r in rows}):
            mine = _mine(rows, name)
            print(mine[0]["measure"] + ":")
            for i, r in enumerate(mine):
                until = f" until {kd.fmt(mine[i + 1]['since'] - dt.timedelta(days=1))}" if i + 1 < len(mine) else ""
                print(f"  {'from ' + kd.fmt(r['since']) if r['since'] else 'at first'}{until}: {_def(r)}" + (f", {r['source']}" if r["source"] else ""))
        return 0
    if len(rest) < 2:
        raise desk.Fail("kit-glossary measure check PROJECT DOC [DOC ...]")
    if not rows:
        print(f"No measures are kept for {project.name}, so there's nothing to check against (kit-glossary measure add).")
        return 0
    measures = {m[0]["measure"]: m for m in (_mine(rows, n) for n in sorted({r["measure"].lower() for r in rows}))}
    bad = 0
    for text in rest[1:]:
        try:
            p = dtx.find_doc(project, text)
            blocks = dtx.blocks(p)
        except dtx.Stop as e:
            raise desk.Fail(str(e))
        except (OSError, RuntimeError, ValueError) as e:
            raise desk.Fail(f"{text} can't be read ({e})")
        found, vague = check(measures, blocks)
        bad += len(found)
        print(f"{p.name}: " + (f"{desk.plural(len(found), 'comparison')} across a change of definition." if found else "no comparison it can date crosses a change of definition."))
        for name, where, what in found:
            print(f"  {where}: {name} isn't measured the same way on both sides. {what}.")
        for name in dict.fromkeys(f[0] for f in found):
            defs = measures[name]
            print(f"  A note to put beside {name}: \"Measured as {_plain(defs[0])}" + "".join(f"; from {kd.fmt(r['since'])}, as {_plain(r)}" for r in defs[1:]) + ". Figures before and after a change aren't comparable.\"")
        if vague:
            print(f"  {desk.plural(len(vague), 'place')} {'compares' if len(vague) == 1 else 'compare'} without two times Kit can date (a fiscal year starts when yours does), so it can't tell: " + "; ".join(f"{w} ({n})" for n, w in vague[:6]) + ("; and more" if len(vague) > 6 else ""))
    print("It goes by the measure's name and the dates beside it, in sentences and tables; a chart isn't read. Kit converted nothing.")
    return 1 if bad else 0


def _plain(r):
    return r["definition"].rstrip(". ") + (f" ({r['unit']})" if r["unit"] else "")
