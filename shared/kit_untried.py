"""kit_untried: what a set of test data leaves out (1.10.1), for kit-interface untried. The field list says what a field may hold; the sample
records say what was tried.

  untried(fields, recs)     ([{"field", "missing": [what no record has]}], [fields no record has at all], how many fields were looked at)

FIELDS is kit-interface's own reading of a CSV of fields, a schema, or an XML Schema; RECS are kit_lost.samples' records. For each field:
an allowed value never used, no blank where one is allowed, none at its longest or shortest, none at its lowest or highest. It can't tell
what the list doesn't say, and a record that should be refused isn't looked for. A sample's own value is never shown. Standard library only.
"""
import pathlib

import kit_desk as desk
import kit_lost


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def untried(fields, recs):
    have = {}
    for r in recs:
        for k, vs in r.items():
            have.setdefault(kit_lost.key(k), []).append([str(v) for v in vs])
    out, absent, n = [], [], 0
    for name, f in fields.items():
        if str(f["type"]).lower() in ("object", "array", "operation", "response"):
            continue
        n += 1
        got = have.get(kit_lost.key(name))
        if not got:
            absent.append(name)
            continue
        vals, miss = [v for vs in got for v in vs if v != ""], []
        # "may be blank" is when the list says so: not required, allowed to be null, or given a meaning when blank
        if (not f["required"] or f["nullable"] or f["blank"]) and len(got) == len(recs) and all(vs and all(vs) for vs in got):
            miss.append("no record leaves it blank" + (f" (blank means {f['blank']})" if f["blank"] else ""))
        gone = [x for x in f["enum"] if x and str(x).lower() not in {v.lower() for v in vals}]
        if gone:
            miss.append(f"never {', '.join(gone[:8])}" + (f", and {len(gone) - 8} more" if len(gone) > 8 else ""))
        if not f["enum"] and vals:
            size = [len(v) for v in vals]
            if f["maxlen"] and max(size) < f["maxlen"]:
                miss.append(f"none at its longest, {f['maxlen']:g} (the longest is {max(size)})")
            if f["minlen"] and min(size) > f["minlen"]:
                miss.append(f"none at its shortest, {f['minlen']:g} (the shortest is {min(size)})")
            nums = [x for x in map(_num, vals) if x is not None]
            for k, word, hit in (("min", "lowest", min), ("max", "highest", max)):
                lim = _num(f[k]) if f[k] is not None else None
                if lim is not None and nums and (hit(nums) > lim if k == "min" else hit(nums) < lim):
                    miss.append(f"none at its {word}, {lim:g}")
        if miss:
            out.append({"field": name, "missing": miss})
    return out, absent, n


def cmd(load, argv):
    import json

    import kit_undo
    kit_undo.none("it only reads")
    as_json = desk.flag(argv, "--json")
    if len(argv) != 2 or any(a.startswith("--") for a in argv):
        raise desk.Fail("kit-interface untried FIELDS SAMPLES [--json]")
    fields, (numbered, odd) = load(argv[0]), kit_lost.samples(argv[1])
    one, two = (pathlib.Path(a).name for a in argv)
    if any(f["type"] == "operation" for f in fields.values()):
        raise desk.Fail(f"{one} is a whole API: give the field list or the schema of the one message {two} holds")
    recs = [r for _i, r in numbered]
    if not recs:
        raise desk.Fail(f"no records in {two}")
    out, absent, n = untried(fields, recs)
    if as_json:
        print(json.dumps({"records": len(recs), "fields": n, "untried": out, "not_in_samples": absent, "not_records": len(odd)}, indent=1, ensure_ascii=False))
        return 1 if out or absent else 0
    print(f"{two}: {desk.plural(len(recs), 'record')}, against {desk.plural(n, 'field')} in {one}.")
    if n and len(absent) == n:
        print("None of the fields is in the records by that name, so either nothing was tried or the two name them differently.")
        return 1
    for r in out:
        print(f"  {r['field']}: {'; '.join(r['missing'])}")
    if absent:
        print(f"  In no record at all: {', '.join(absent[:20])}" + (f", and {len(absent) - 20} more" if len(absent) > 20 else ""))
    if not out and not absent:
        print("Every limit the field list gives is tried at least once.")
    if odd:
        print(f"{desk.plural(len(odd), 'entry', 'entries')} in {two} couldn't be read as a record.")
    print("It knows only the limits the field list states, and doesn't look for records that ought to be refused.")
    return 1 if out or absent else 0
