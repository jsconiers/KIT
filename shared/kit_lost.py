"""kit_lost: what a conversion throws away (1.9.13), for `kit-interface lost`.

  mapping(path)              [{"from": [...], "to": [...], "rule", "steps", "unread", "sensitive"}] from a CSV of fields, or a table in a Word
                             or Markdown document with a column for the input field and one for the output field
  samples(path)              ([(its number in the file, {field: [values]})], [(number, why it isn't a record)]) from a CSV or a JSON list; a list inside a
                             record is one field with several values
  apart(rows, recs)          the same two, with input fields whose names differ only by punctuation or capitals kept apart (1.10)
  convert(rows, record)      {input field: (what comes back from the output, or None, why not)}

The mapping is run on each sample record, and the record rebuilt from what came out. Steps it can run: a length ("first 20
characters", "varchar(20)"), upper and lower case, a date without its time, rounding, the last few characters, a list of codes
("M = 1, F = 2"), a fixed value, the first of a list, and several fields joined with a separator the mapping gives. A rule in other
words is named and not guessed at, and a record that turns on one isn't called safe. Values are compared as text: where the samples hold one both as a
number and as text, or both blank and null, that's said, and those records aren't called safe either (1.10). A value is shown only for a field that isn't
sensitive: marked so in the mapping, named with --sensitive, or called something like a password or a card number. Read only.
"""
import csv
import io
import json
import pathlib
import re

import kit_archdocs as ad
import kit_daily as kd
import kit_desk as desk
import kit_doctext as doc

FROM = re.compile(r"(?i)^(?:source|input|from|old|legacy|sender|current)\b(?!.*\b(?:type|length|size|format|system|notes?|description)\b)")
TO = re.compile(r"(?i)^(?:target|output|to|new|destination|receiver|maps? to|mapped to)\b(?!.*\b(?:type|length|size|format|system|notes?|description)\b)")
RULE = re.compile(r"(?i)\b(?:rule|transform\w*|conversion|logic|how)\b")
SIZE = re.compile(r"(?i)^(?:(?:target|output|to|new|destination|max(?:imum)?) )?(?:type|length|size|format|max(?:imum)?(?: length)?)$")
MARK = re.compile(r"(?i)\b(?:sensitiv\w*|class(?:ification)?|pii|privacy|confidential\w*)\b")
YES = re.compile(r"(?i)^(?:y|yes|true|x|1|pii|pci|phi|sensitive|confidential|restricted|secret|personal(?: data)?|private)\b")
NAMED = re.compile(r"(?i)pass(?:word|code|phrase|port)|secret|token|\bpin\b|ssn|social.?sec|tax.?id|\bcard|cvv|account.?n|iban|routing|birth|\bdob\b|licen[cs]e.?n|diagnos|salary|e-?mail|phone|address")
NOWHERE = re.compile(r"(?i)^(?:-+|–|—|n/?a|none|null|nothing|dropped?|not (?:mapped|used|carried|needed|migrated)|unmapped|ignored?|removed?|discard(?:ed)?)?$")
SEPS = {"space": " ", "comma": ",", "pipe": "|", "bar": "|", "semicolon": ";", "hyphen": "-", "dash": "-", "slash": "/", "tab": "\t", "underscore": "_", "colon": ":"}
QUOTED = re.compile(r"[\"“']([^\"”']*)[\"”']")
N = r"(\d+|" + "|".join(k for k in doc.NUMWORDS if " " not in k) + r")"
DATE_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4})[T ]\d{1,2}:\d{2}.*$")


class Exact(str):
    """A field's name that stands for itself only, since another field's differs from it by no more than punctuation or capitals."""


class Typed(str):
    """A sample's value as text, with what it was in the file."""
    kind = "text"


def typed(v, kind):
    v = Typed(v)
    v.kind = kind
    return v


def key(s):
    if isinstance(s, Exact):
        return "=" + s
    return re.sub(r"\[\d*\]", "[]", re.sub(r"[^\w.\[\]]|_", "", s.lower())) or s.strip()


def apart(rows, recs):
    alike = {}
    for rec in recs:
        for k in rec:
            alike.setdefault(key(k), set()).add(k)
    alike = {k: v for k, v in alike.items() if len(v) > 1}
    if not alike:
        return rows, recs

    def one(s):
        if key(s) not in alike:
            return s
        if s not in alike[key(s)]:
            raise desk.Fail(f"{s!r} in the mapping could be any of these input fields: {', '.join(sorted(alike[key(s)]))}. Write it in the mapping as the samples do")
        return Exact(s)
    return [dict(r, **{"from": [one(s) for s in r["from"]]}) for r in rows], [{one(k): v for k, v in rec.items()} for rec in recs]


def _n(s):
    return int(s) if s.isdigit() else doc.NUMWORDS[s.lower()]


# each step: the words that ask for it, and (what kind, its number)
STEPS = (
    (r"(?:copy|copied|direct(?:ly)?|as[- ]is|1[:-]1|one[- ]to[- ]one|move|moved|same|rename[d]?|unchanged|no change|straight copy|text|string|(?:n?var)?char2?|date-?time|timestamp)", lambda m: ("same", 0)),
    (r"(?:trim(?:med)?|strip(?:ped)?)(?: (?:the )?(?:(?:leading|trailing|extra)(?: and (?:leading|trailing))? )?(?:white ?)?spaces?)?", lambda m: ("trim", 0)),
    (r"(?:(?:truncated?|cut|shorten(?:ed)?|limit(?:ed)?)(?: (?:to|at))?(?: the)?(?: first)?|(?:the )?first|max(?:imum)?(?: length)?(?: of)?|left)\s*\(?" + N + r"\)?(?: ?(?:characters?|chars?|letters?|digits?))?", lambda m: ("first", _n(m.group(1)))),
    (r"(?:n?var)?(?:char|string|text)2?\s*\(\s*(\d+)\s*\)|" + r"(\d+)(?: ?(?:characters?|chars?))?(?: max(?:imum)?)?", lambda m: ("first", int(next(g for g in m.groups() if g)))),
    (r"(?:mask(?:ed)?(?:,? (?:except|but|all but))?(?: the)? ?|(?:the |only the |keep the )?)last " + N + r"(?: ?(?:characters?|chars?|digits?))?(?: only)?", lambda m: ("last", _n(m.group(1)))),
    (r"(?:to )?(?:upper|lower)[- ]?case[d]?|(?:upper|lower)", lambda m: ("case", int("low" in m.group(0).lower()))),
    (r"(?:the )?date(?: only)?(?:,? (?:no|without(?: the)?) time)?|(?:drop|remove|without|strip)(?: the)? time", lambda m: ("date", 0)),
    (r"(?:round(?:ed)? )?(?:to )?(?:(?:a )?whole numbers?|integers?|int|bigint|smallint)", lambda m: ("round", 0)),
    (r"round(?:ed)?(?: to)? " + N + r"(?: (?:decimals?|(?:decimal )?places?))?", lambda m: ("round", _n(m.group(1)))),
    (r"(?:decimal|numeric|number)\s*\(\s*\d+\s*,\s*(\d+)\s*\)", lambda m: ("round", int(m.group(1)))),
    (r"(?:constant|fixed|always|default(?:ed)?(?: to)?|hard-?coded)\b.*", lambda m: ("fixed", 0)),
    (r"(?:the )?first (?:one|item|value|entry|element)(?: only)?", lambda m: ("one", 0)),
    (r"(?:hash(?:ed)?|sha-?\d+|tokeni[sz]ed?|masked?|redact(?:ed)?)", lambda m: ("gone", 0)),
    (r"(?:(?:join|joined|concat(?:enated?)?|concatenate|combined?|merged?)\b.*|separated by .*|with an? (?:" + "|".join(SEPS) + r")(?: between(?: them)?)?)", lambda m: ("join", 0)),
)
STEPS = tuple((re.compile(rx, re.I), fn) for rx, fn in STEPS)
PAIR = re.compile(r"^\s*[\"'“]?([^=→>\"'”]+?)[\"'”]?\s*(?:=|->|=>|→)\s*[\"'“]?([^=→>\"'”]+?)[\"'”]?\s*$")


def steps(text):
    """([(kind, n)], the words it couldn't read)."""
    text = " ".join((text or "").strip(" `").split())
    if not text or NOWHERE.match(text):
        return [], ""
    pairs = [PAIR.match(x) for x in re.split(r"[;,]", text) if x.strip()]
    if pairs and all(pairs):
        return [("codes", {m.group(1).strip(): m.group(2).strip() for m in pairs})], ""
    out, unread = [], []
    for part in [text] if re.match(r"(?i)(?:join|concat|combine|merge|separated|decimal|numeric|number)", text) else re.split(r";|\.\s|,\s*(?:then\s+)?|\s+then\s+|\s+and\s+", text):
        part = part.strip(" .`")
        hit = next(((rx.fullmatch(part), fn) for rx, fn in STEPS if part and rx.fullmatch(part)), None)
        if hit:
            out.append(hit[1](hit[0]))
        elif part:
            unread.append(part)
    return [s for s in out if s[0] != "same"], "; ".join(unread)


def _tables(path):
    """Every table of a mapping file as rows of {column: cell}."""
    p = pathlib.Path(path).expanduser()
    if p.suffix.lower() in (".csv", ".tsv"):
        if not p.is_file():
            raise desk.Fail(f"no file {path}")
        rows = list(csv.reader(io.StringIO(p.read_text(encoding="utf-8-sig", errors="replace")), delimiter="\t" if p.suffix.lower() == ".tsv" else ","))
        return [rows] if rows else []
    out, last = [], None
    for b in ad.read(p):
        at = doc.table_row(b) if b.kind == "row" else None
        if at is None:
            last = None
            continue
        if last is None or at[0] != last:
            out.append([])
        last = at[0]
        out[-1].append(b.cells)
    return out


def mapping(path):
    out, seen = [], False
    for t in _tables(path):
        head = [" ".join(re.sub(r"[*_`]", " ", c).split()) for c in t[0]]
        a, b = (next((i for i, h in enumerate(head) if rx.search(h)), None) for rx in (FROM, TO))
        if a is None or b is None:
            continue
        seen = True
        how, mark = [i for i, h in enumerate(head) if i not in (a, b) and (RULE.search(h) or SIZE.search(h))], [i for i, h in enumerate(head) if MARK.search(h)]
        for cells in t[1:]:
            cells = [c.strip() for c in cells] + [""] * (len(head) - len(cells))
            if not cells[a] and not cells[b]:
                continue
            said, quoted = cells[a], QUOTED.findall(cells[a])
            src = [x.strip(" `*") for x in re.split(r"[,+&;\n]|\s+and\s+", QUOTED.sub("", said)) if re.search(r"\w", x)]
            dst = [] if NOWHERE.match(cells[b].strip(" `*")) else [x.strip(" `*") for x in re.split(r"[,+;\n]", cells[b]) if x.strip(" `*")]
            got, unread, sep = [], [], quoted[0] if quoted else None
            for i in how:
                s, u = steps(cells[i])
                got += s
                unread += [u] if u else []
                if any(k == "join" for k, _n in s) and sep is None:
                    q, w = QUOTED.search(cells[i]), re.search(r"(?i)\b(" + "|".join(SEPS) + r")s?\b", cells[i])
                    sep = q.group(1) if q else SEPS[w.group(1).lower()] if w else None
            out.append({"from": src, "to": dst, "steps": [s for s in got if s[0] != "join"], "unread": "; ".join(unread), "sep": sep, "sensitive": any(YES.match(cells[i]) for i in mark), "rule": "; ".join(cells[i] for i in how if cells[i])})
    if not seen:
        raise desk.Fail(f"{pathlib.Path(path).name} has no table with a column for the input field (source, input, from) and one for the output field (target, output, to)")
    return out


def _flat(x, path, out):
    if isinstance(x, dict):
        for k, v in x.items():
            _flat(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(x, list):
        for v in x:
            _flat(v, path + "[]", out)
        if not x:
            out.setdefault(path + "[]", [])
    else:
        out.setdefault(path, []).append(typed("", "null") if x is None else x if isinstance(x, str) else typed(json.dumps(x), "true or false" if isinstance(x, bool) else "a number"))
    return out


def samples(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    try:
        if p.suffix.lower() == ".json":
            number = lambda s: typed(s, "a number")  # noqa: E731
            d = json.loads(text, parse_float=number, parse_int=number)
            what = lambda x: "null" if x is None else "a list" if isinstance(x, list) else "true or false" if isinstance(x, bool) else "a number" if isinstance(x, (float, Typed)) else "text"  # noqa: E731
            both = list(enumerate(d if isinstance(d, list) else [d], 1))
            return [(i, _flat(r, "", {})) for i, r in both if isinstance(r, dict)], [(i, f"it's {what(r)}, not a record") for i, r in both if not isinstance(r, dict)]
        if p.suffix.lower() in (".csv", ".tsv"):
            table = csv.DictReader(io.StringIO(text), delimiter="\t" if p.suffix.lower() == ".tsv" else ",")
            twice = sorted({h for h in table.fieldnames or [] if h and table.fieldnames.count(h) > 1})
            if twice:
                raise desk.Fail(f"{p.name} has more than one column named {', '.join(twice)}, so which value is meant can't be told: give each its own name")
            good, bad = [], []
            for i, r in enumerate(table, 1):
                if any(v for k, v in r.items() if not k):  # past the last heading, or under a blank one
                    bad.append((i, "it has a value with no heading over it"))
                else:
                    good.append((i, {k: [v or ""] for k, v in r.items() if k}))
            return good, bad
    except ValueError as e:
        raise desk.Fail(f"can't read {p.name} ({type(e).__name__})")          # never the text of it: it's sample data
    raise desk.Fail(f"{p.name}: sample records are a .csv or a .json list")


# ------------------------------------------------------------------ one record through it
def _step(kind, n, v):
    """(what comes out, why it isn't what went in)."""
    if kind == "first":
        return v[:n], f"cut to {n} characters"
    if kind == "last":
        return v[-n:] if n else "", f"only the last {n} characters are kept"
    if kind == "case":
        return v.lower() if n else v.upper(), "its capitals are lost"
    if kind == "trim":
        return v.strip(), "the spaces around it are dropped"
    if kind == "date":
        m = DATE_TIME.match(v)
        return m.group(1) if m else v, "its time is dropped"
    if kind == "round":
        from decimal import Decimal, InvalidOperation
        try:
            d = Decimal(v)
            r = round(d, n) if n else Decimal(round(d))
            return (v if r == d else str(r)), "rounded to " + (f"{n} decimals" if n else "a whole number")
        except (InvalidOperation, ValueError, OverflowError):
            return v, ""
    return None, {"fixed": "replaced by a fixed value", "gone": "masked or hashed"}.get(kind, "")


def _back(row, v):
    """(the value rebuilt from what one field became, why it differs)."""
    if not v:
        return v, ""
    for kind, n in row["steps"]:
        if kind == "codes":
            out = n.get(v)
            if out is None:
                return None, "its code isn't in the mapping's list"
            if sum(1 for x in n.values() if x == out) > 1:
                return None, f"{sum(1 for x in n.values() if x == out)} of its codes become one"
            continue
        out, why = _step(kind, n, v)
        if out != v:
            return out, why
    return v, ""


def convert(rows, rec):
    """({input field's key: (how it fared: kept | lost | not judged, why, what came out)}, the output record)."""
    vals, fate, output = {key(k): v for k, v in rec.items()}, {}, {}
    into = {}
    for r in rows:
        for t in r["to"]:
            into.setdefault(key(t), []).append(r)
    for r in rows:
        srcs = [key(s) for s in r["from"]]
        whole = [vals.get(s, [""]) for s in srcs]
        for s, v in zip(srcs, whole):
            if not any(v):
                got = ("kept", "", "")
            elif not r["to"]:
                got = ("lost", "dropped", None)
            elif r["unread"]:
                got = ("not judged", f'the rule "{kd.clip(r["unread"], 60)}" isn\'t one Kit can run', None)
            else:
                backs = [_back(r, x) for x in v]
                if any(k == "one" for k, _n in r["steps"]):
                    backs = [(v[0], "")] + [(None, "only the first of the list is kept")] * (len(v) - 1)
                bad = next(((b, why) for (b, why), x in zip(backs, v) if b != x), None)
                got = ("lost", bad[1], bad[0]) if bad else ("kept", "", None)
                with_, others = [], [x for x in into[key(r["to"][0])] if x is not r]
                if len(srcs) > 1 or others:
                    with_ = srcs + [key(q) for x in others for q in x["from"]]
                if with_ and got[0] == "kept":
                    parts = [(vals.get(q) or [""])[0] for q in with_]
                    sep = r["sep"] if r["sep"] is not None else next((x["sep"] for x in others if x["sep"] is not None), None)
                    if sep is None:
                        got = ("lost", f"merged into {r['to'][0]} with nothing said to mark where it ends", None)
                    elif sep == "" or sep.join(parts).split(sep) != parts:
                        got = ("lost", f"merged into {r['to'][0]}, and " + ("no separator is put between them" if sep == "" else f"the separator {sep!r} is in the values too"), None)
            better = {"kept": 2, "not judged": 1, "lost": 0}
            if s not in fate or better[got[0]] > better[fate[s][0]]:
                fate[s] = got                               # copied to two places, one of them whole
        for t in r["to"]:
            out = []
            for v in whole:
                for x in v[:1] if any(k == "one" for k, _n in r["steps"]) else v:
                    for kind, n in r["steps"]:
                        x = n.get(x, f"?{x}") if kind == "codes" else (_step(kind, n, x)[0] or "")
                    out.append(x)
            output.setdefault(key(t), []).extend(out)
    for k in vals:
        if k not in fate:
            fate[k] = ("lost", "not in the mapping", None) if any(vals[k]) else ("kept", "", None)
    return fate, output


def _kinds(recs):
    """{field's key: {a value as text: the kinds it comes in as}}, only where there's more than one."""
    out = {}
    for rec in recs:
        for k, vs in rec.items():
            for v in vs:
                out.setdefault(key(k), {}).setdefault(str(v), set()).add(getattr(v, "kind", "blank" if not v else "text"))
    return {k: got for k, got in ((k, {v: s for v, s in x.items() if len(s) > 1}) for k, x in out.items()) if got}


def review(rows, recs, hidden=(), at=None):
    """AT is each record's number in its file, when some of the file's weren't records."""
    rows, recs = apart(rows, recs)
    at, two = at or list(range(1, len(recs) + 1)), _kinds(recs)
    names, fields = {}, {}
    for r in rows:
        for s in r["from"]:
            names.setdefault(key(s), s)
    for rec in recs:
        for k in rec:
            names.setdefault(key(k), k)
    hide = {key(h) for h in hidden}
    secret = {k for k, n in names.items() if key(str(n)) in hide} | {k for k, n in names.items() if NAMED.search(n)} | {key(s) for r in rows if r["sensitive"] for s in r["from"]}
    into = {}
    for r in rows:
        for t in r["to"]:
            into.setdefault(key(t), []).extend(key(s) for s in r["from"])
    for k, n in names.items():
        mine, what = [r for r in rows if k in [key(s) for s in r["from"]]], []
        if not mine:
            what = ["dropped: it isn't in the mapping"]
        elif not any(r["to"] for r in mine):
            what = ["dropped"]
        else:
            for r in mine:
                for kind, a in r["steps"]:
                    what.append({"first": f"shortened to {a} characters", "last": f"shortened to its last {a} characters", "case": "its capitals dropped", "trim": "the spaces around it dropped", "date": "shortened to the date", "round": "rounded" + (f" to {a} decimals" if a else " to a whole number"),
                                 "fixed": "replaced by a fixed value", "gone": "masked or hashed", "one": "only the first of the list kept", "codes": "turned into codes" + (", some of them the same" if kind == "codes" and len(set(a.values())) < len(a) else "")}[kind])
                for t in r["to"]:
                    also = [names[q] for q in into[key(t)] if q != k]
                    if also:
                        what.append(f"merged into {t} with {', '.join(also)}")
                if r["unread"]:
                    what.append(f'changed by a rule Kit can\'t run: "{kd.clip(r["unread"], 80)}"')
        fields[k] = {"field": n, "what": list(dict.fromkeys(what)), "sensitive": k in secret, "in_samples": any(k in {key(x) for x in rec} for rec in recs), "records": []}
    out, same = [], {}
    for i, rec in zip(at, recs):
        fate, output = convert(rows, rec)
        for k, vs in rec.items():
            kinds = next((two[key(k)][v] for v in vs if v in two.get(key(k), {})), None)
            if kinds and fate[key(k)][0] == "kept":
                fate[key(k)] = ("not judged", f"it comes in as {' and as '.join(sorted(kinds))} in these records, which read the same as text, and the mapping doesn't say which comes back", None)
        lost = {k: f for k, f in fate.items() if f[0] == "lost"}
        unsure = {k: f for k, f in fate.items() if f[0] == "not judged"}
        vals = {key(a): b for a, b in rec.items()}
        for k in lost:
            fields[k]["records"].append(i)
        why = [{"field": names[k], "why": f[1], "was": None if k in secret else vals[k][0] if vals.get(k) else "", "comes_back": None if k in secret else f[2]} for k, f in lost.items()]
        out.append({"record": i, "rebuilt": "no" if lost else "can't be told" if unsure else "yes", "why": why, "not_judged": [{"field": names[k], "why": f[1]} for k, f in unsure.items()]})
        same.setdefault(json.dumps(output, sort_keys=True), []).append((i, json.dumps(vals, sort_keys=True)))
    twins = [[i for i, _v in g] for g in same.values() if len({v for _i, v in g}) > 1]
    return list(fields.values()), out, twins


def _short(v):
    return repr(str(v) if len(v) <= 40 else kd.clip(v, 40))          # its own spaces shown, since they may be what's lost


def cmd_lost(argv):
    import kit_undo
    kit_undo.none("it only reads")
    as_json, hidden = desk.flag(argv, "--json"), [x.strip() for s in desk.many(argv, "--sensitive") for x in s.split(",") if x.strip()]
    if len(argv) != 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail('kit-interface lost MAPPING SAMPLES [--sensitive "FIELD, FIELD"] [--json]')
    rows, (numbered, odd) = mapping(argv[0]), samples(argv[1])
    recs = [r for _i, r in numbered]
    if not recs:
        raise desk.Fail(f"no records in {pathlib.Path(argv[1]).name}" + (f": {desk.plural(len(odd), 'entry', 'entries')} in it, and the first can't be used ({odd[0][1]})" if odd else ""))
    fields, out, twins = review(rows, recs, hidden, [i for i, _r in numbered])
    bad, unsure = [r for r in out if r["rebuilt"] == "no"], [r for r in out if r["rebuilt"] == "can't be told"]
    if as_json:
        print(json.dumps({"fields": fields, "records": out, "come_out_the_same": twins, "not_tried": [{"record": i, "why": why} for i, why in odd]}, indent=1, ensure_ascii=False))
        return 1 if bad or unsure or odd else 0
    gone = [f for f in fields if f["what"]]
    print(f"{pathlib.Path(argv[0]).name}: {desk.plural(len(fields), 'input field')}, {len(gone)} not carried whole" + (":" if gone else "."))
    for f in gone:
        n = len(f["records"])
        print(f"  {f['field']}: {'; '.join(f['what'])}" + (f" (lost in {n} of {len(recs)} records)" if n else " (nothing lost in these records)" if f["in_samples"] else " (not in the sample records)"))
    print(f"{desk.plural(len(recs), 'sample record')}: {len(recs) - len(bad) - len(unsure)} can be rebuilt from the output, {len(bad)} can't" + (f", {len(unsure)} can't be told" if unsure else "") + ".")
    for r in (bad + unsure)[:30]:
        said = []
        for w in r["why"]:
            back = "" if w["was"] is None or not w["comes_back"] else f" ({_short(w['was'])} comes back as {_short(w['comes_back'])})"
            said.append(f"{w['field']} {w['why']}" + (back if w["was"] is not None else " (sensitive, not shown)"))
        said += [f"{w['field']}: {w['why']}" for w in r["not_judged"]]
        print(f"  record {r['record']}: {'; '.join(said)}")
    if len(bad + unsure) > 30:
        print(f"  and {len(bad + unsure) - 30} more")
    for t in twins:
        print(f"  records {', '.join(map(str, t))} are different and come out the same")
    if odd:
        print(f"Not tried, {len(odd)} of the {len(odd) + len(recs)} in the file: " + "; ".join(f"record {i}: {why}" for i, why in odd[:10]) + (f"; and {len(odd) - 10} more" if len(odd) > 10 else ""))
    print("Only these records were tried: a longer value or another code may lose more. Records are numbered as they come in the file, and values are compared as text.")
    return 1 if bad or unsure or odd else 0
