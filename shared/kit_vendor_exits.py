"""kit_vendor_exits: the ways out of a contract (out of kit-vendors in 1.9.8): the notice date, what leaving would take, and the plans that are due a look."""
import datetime as dt
import json

import kit_compliance as kc
from kit_vendor_base import PROG, clip, die, fmt, iso_fmt, parse, root, scrub, today
from kit_vendor_claims import claims_load, claims_path


# ------------------------------------------------------------------ the exit-plan register (1.8.40)
def exits_path():
    return root() / "exits.json"


def exits_load():
    path = exits_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        data = {}
    except ValueError as e:
        die(f"can't read {path}: {e}")
    data.setdefault("exits", [])
    return data


def exit_of(data, vendor, need=True):
    key = (vendor or "").strip().lower()
    for e in data["exits"]:
        if e["vendor"].lower() == key:
            return e
    if need:
        die(f"no exit plan for {vendor} (kit-vendors exits add {json.dumps(vendor)} ...)")
    return None


def contract_end(e, renewals):
    d = parse(e.get("contract_end") or "")
    if d:
        return d, "contract end"
    d = parse(renewals.get(e["vendor"].lower(), ""))
    return (d, "renewal (claims log)") if d else (None, "")


def exit_flags(e, renewals, days):
    """[(urgent, why)]: urgent ones are the contract ending within DAYS (or past) without a review in that time."""
    on = today()
    out = []
    end, where = contract_end(e, renewals)
    rev = parse(e.get("reviewed") or "")
    if end and end < on:
        out.append((True, f"the {where} {fmt(end)} has passed: set the new one"))
    elif end and (end - on).days <= days:
        window = end - dt.timedelta(days=days)
        if not rev or rev < window:
            out.append((True, f"the {where} is {fmt(end)}, in {(end - on).days} days: review the exit plan before it"))
    elif not end:
        out.append((False, "no contract end (--contract-end, or a renewal in the claims log)"))
    if not rev:
        out.append((False, "the exit plan has never been reviewed"))
    elif (on - rev).days > 365:
        out.append((False, f"the exit plan was last reviewed {fmt(rev)}, over a year ago"))
    if not e.get("data_out"):
        out.append((False, "how the data gets out isn't written down (--data-out)"))
    if not e.get("switching_cost"):
        out.append((False, "the switching cost isn't written down (--switching-cost)"))
    return out


def cmd_exits(a):
    act = a.action
    if act == "brief":
        try:
            if not exits_path().exists():
                return 0
        except SystemExit:          # no library here (a personal computer): nothing to say
            return 0
    data = exits_load()
    renewals = claims_load()["renewals"] if claims_path().exists() else {}
    fields = {"platform": a.platform, "contract_end": a.contract_end, "data_out": a.data_out,
              "switching_cost": a.switching_cost, "reviewed": a.reviewed, "owner": a.owner}
    for k in ("contract_end", "reviewed"):
        if fields[k] and not parse(fields[k]):
            die(f"--{k.replace('_', '-')} must be DD-Mmm-YYYY or YYYY-MM-DD")
        if fields[k]:
            fields[k] = parse(fields[k]).isoformat()
    for k in ("platform", "data_out", "switching_cost", "owner"):
        if fields[k]:
            text, n = scrub(fields[k])
            if n:
                die(f"refused: --{k.replace('_', '-')} has text that looks like a credential")
            fields[k] = " ".join(text.split())
    if act in ("add", "set", "reviewed", "remove"):
        if not a.rest:
            die(f"exits {act} VENDOR")
        vendor = " ".join(a.rest)
        if act == "add":
            if exit_of(data, vendor, need=False):
                die(f"{vendor} already has an exit plan (kit-vendors exits set {json.dumps(vendor)} ...)")
            e = {"vendor": vendor, "platform": "", "contract_end": "", "data_out": "", "switching_cost": "",
                 "reviewed": "", "owner": "", "added": today().isoformat()}
            e.update({k: v for k, v in fields.items() if v})
            data["exits"].append(e)
        elif act == "remove":
            e = exit_of(data, vendor)
            data["exits"].remove(e)
        else:
            e = exit_of(data, vendor)
            if act == "reviewed":
                d = parse(a.date) if a.date else today()
                if not d:
                    die("--date must be DD-Mmm-YYYY or YYYY-MM-DD")
                e["reviewed"] = d.isoformat()
            else:
                if not any(fields.values()):
                    die("exits set VENDOR needs something to set (--contract-end, --data-out, --switching-cost, ...)")
                e.update({k: v for k, v in fields.items() if v})
        kc.write(exits_path(), json.dumps(data, indent=1, ensure_ascii=False) + "\n")
        if act == "remove":
            print(f"{PROG}: {vendor}'s exit plan removed from the register")
            return 0
        end, where = contract_end(e, renewals)
        print(f"{PROG}: {e['vendor']}" + (f" ({e['platform']})" if e.get("platform") else "") + ": "
              + (f"{where} {fmt(end)}" if end else "no contract end yet")
              + (f"; reviewed {iso_fmt(e['reviewed'])}" if e.get("reviewed") else "; never reviewed"))
        for urgent, why in exit_flags(e, renewals, a.days or 91):
            print(f"  {'!' if urgent else '-'} {why}")
        return 0
    days = a.days or 91
    rows = [(e, exit_flags(e, renewals, days)) for e in data["exits"]]
    if act in ("due", "brief"):
        rows = [(e, fl) for e, fl in rows if any(u for u, _ in fl)]
    if act == "brief":
        if rows:
            names = [e["vendor"] for e, _ in rows]
            print(f"Exit plans to review [work]: {len(rows)} ({', '.join(names[:5])}"
                  + (f" and {len(names) - 5} more" if len(names) > 5 else "")
                  + f"): a contract ends within {days} days; kit-vendors exits due.")
        return 0
    if a.json:
        print(json.dumps([dict(e, flags=[w for _, w in fl], urgent=any(u for u, _ in fl),
                               contract_end_used=(contract_end(e, renewals)[0] or "") and
                               contract_end(e, renewals)[0].isoformat()) for e, fl in rows], indent=1,
                         ensure_ascii=False))
        return 0
    if not rows:
        print(f"{PROG}: " + ("no exit plan needs a look in the next {days} days".format(days=days) if act == "due" else
                             "no exit plans yet (kit-vendors exits add VENDOR --contract-end DATE --data-out TEXT "
                             "--switching-cost TEXT)"))
        return 0
    print(f"{PROG}: {len(rows)} exit plan(s)" + (f" to look at in the next {days} days" if act == "due" else ""))
    for e, fl in sorted(rows, key=lambda r: (not any(u for u, _ in r[1]), r[0]["vendor"].lower())):
        end, where = contract_end(e, renewals)
        print(f"  {e['vendor']}" + (f" ({e['platform']})" if e.get("platform") else "")
              + (f": {where} {fmt(end)}" if end else "") + (f"; owner {e['owner']}" if e.get("owner") else ""))
        if e.get("data_out"):
            print(f"      data out: {clip(e['data_out'], 80)}")
        if e.get("switching_cost"):
            print(f"      switching cost: {clip(e['switching_cost'], 80)}")
        for urgent, why in fl:
            print(f"      {'!' if urgent else '-'} {why}")
    return 0
