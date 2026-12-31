"""kit_sameperson: the same specialist, twice (1.10), for `kit-teammap weeks`. Work content. Read only.

  kit-teammap weeks [--from DAY] [--weeks 26] [--role "ROLE"] [--json]
        the weeks when two or more projects have dated work for one role, from the dated lines of their documents, beside how many
        people on the team map hold it. Exit 1 when a week asks more projects of a role than it has people, or nobody knows how many.

  asked(docs, first, last)   {role key: {"role", "weeks": {monday: {project: [(where, text)]}}}}
  holders(kit)               {role key: how many people the skills matrix gives it}: counted, never named

A line says that a role is needed in that week, not for how many hours, so two projects in one week is a question and not yet a clash.
"""
import datetime as dt
import json
import pathlib

import kit_archdocs as ad
import kit_daily as kd
import kit_dependsmore as more
import kit_desk as desk
import kit_disagree as kg
import kit_owed

WEEK = dt.timedelta(days=7)


def monday(d):
    return d - dt.timedelta(days=d.weekday())


def asked(docs, first, last):
    import kit_archsys
    tl, out = kit_archsys.tool("kit-timeline"), {}
    for pr, f, blocks in docs:
        base = kit_owed.written_on(blocks)
        for w, s in kg.units(blocks):
            roles = more.roles_in(s)
            if not roles or kit_owed.AWAY.search(s):
                continue
            a, b = kit_owed._span_of(tl, s, base)
            if not b:
                continue
            a = a or b                                    # one day, or "by" one: the week it falls in
            wk = max(monday(a), first)
            while wk <= min(b, last):
                for raw, k in roles:
                    row = out.setdefault(k, {"role": raw, "weeks": {}})
                    row["weeks"].setdefault(wk, {}).setdefault(pr, []).append((f"{ad.rel(f)}, {w}", s))
                wk += WEEK
    return out


def holders(kit=None):
    try:
        people = json.loads((pathlib.Path(kit or desk.kit()) / "feedback" / "skills.json").read_text(encoding="utf-8")).get("people") or []
    except (OSError, ValueError, AttributeError):
        return {}
    out = {}
    for p in people if isinstance(people, list) else []:
        role = str(p.get("role") or "").strip() if isinstance(p, dict) else ""
        if role:
            out[more.role_key(role)] = out.get(more.role_key(role), 0) + 1
    return out


def cmd_weeks(argv):
    import kit_undo
    kit_undo.none("it only reads")
    argv = list(argv)
    as_json, frm, only = desk.flag(argv, "--json"), desk.opt(argv, "--from"), desk.opt(argv, "--role")
    n = desk.number(desk.opt(argv, "--weeks", "26"), "--weeks", 1, 104, True)
    desk.done(argv, 'kit-teammap weeks [--from DAY] [--weeks 26] [--role "ROLE"] [--json]')
    first = monday(desk.day_of(frm) if frm else kd.today())
    last = first + WEEK * n - dt.timedelta(days=1)
    docs = list(ad.each(quiet=as_json))
    got, have, rows = asked(docs, first, last), holders(), []
    for k, r in got.items():
        if only and not more.holds(more.role_key(only), {k: k}):
            continue
        people = sum(c for h, c in have.items() if more.holds(k, {h: h})) or None
        weeks = {wk: prs for wk, prs in sorted(r["weeks"].items()) if len(prs) > 1}
        if weeks and not (people and all(len(p) <= people for p in weeks.values())):
            rows.append({"role": r["role"], "people": people, "weeks": weeks})
    rows.sort(key=lambda r: (min(r["weeks"]), r["role"]))
    if as_json:
        print(json.dumps({"from": first.isoformat(), "weeks": n, "documents": len(docs), "roles": [{"role": r["role"], "people": r["people"], "weeks": [{"monday": wk.isoformat(), "projects": {p: [{"where": w, "text": s} for w, s in xs] for p, xs in prs.items()}} for wk, prs in r["weeks"].items()]} for r in rows]}, indent=1, ensure_ascii=False))
        return 1 if rows else 0
    print(f"{kd.fmt(first)} to {kd.fmt(last)}, {desk.plural(len(docs), 'document')} read.")
    if not rows:
        print("No week has more projects asking for one role than there are people in it, by the dated lines of their documents.")
    for r in rows:
        print(f"{r['role']}: " + (f"{desk.plural(r['people'], 'person', 'people')} on the team map" if r["people"] else "how many hold it isn't on the team map (kit-teammap skills has \"WHO\" \"SKILL\" --role ROLE)"))
        shown = {}
        for wk, prs in list(r["weeks"].items())[:10]:
            print(f"  week of {kd.fmt(wk)}: {', '.join(sorted(prs))}")
            for p, xs in sorted(prs.items()):
                for w, s in xs[:2]:
                    if (p, s) not in shown:
                        shown[(p, s)] = 1
                        print(f"    {w}: \"{kd.clip(s, 130)}\"")
        if len(r["weeks"]) > 10:
            print(f"  and {len(r['weeks']) - 10} more weeks (--json has them all)")
    print("A line says the role is needed that week, not for how many hours, and work with no date or no role written beside it isn't here.")
    return 1 if rows else 0
