"""kit_vendor_claims: what vendors claimed, and whether it held (out of kit-vendors in 1.9.8): each claim with its kind, its date to check, a test that would settle it, and what came of it."""
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import kit_compliance as kc
from kit_vendor_base import PROG, clip, die, fmt, iso_fmt, parse, root, scrub, today, words


# ------------------------------------------------------------------ the claims log (1.8.33)
CLAIM_KINDS = ("date", "feature", "price", "sla", "other")
CLAIM_STATES = ("open", "kept", "slipped", "broken", "withdrawn")
PROMISE = re.compile(r"(?i)\b(?:will|we'll|they'll|commit(?:ted|s)? to|promis\w*|guarantee\w*|by (?:end of |the end "
                     r"of )?(?:q[1-4]|january|february|march|april|may|june|july|august|september|october|november|"
                     r"december|year[- ]end|\d)|general availability|\bga\b|on (?:the|their) roadmap|roadmap|"
                     r"release\w*|ship\w*|deliver\w*|discount|price|pricing|per seat|uptime|sla)\b")


QUARTER = re.compile(r"(?i)\bq([1-4])\s*(?:fy)?\s*'?(\d{2,4})\b")


def claims_path():
    return root() / "claims.json"


def claims_load():
    path = claims_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        data = {}
    except ValueError as e:
        die(f"can't read {path}: {e}")
    data.setdefault("claims", [])
    data.setdefault("renewals", {})
    return data


def claims_save(data):
    kc.write(claims_path(), json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def claim_kind(text):
    t = text.lower()
    if re.search(r"[$€£]\s?\d|\bprice|\bpricing|discount|per seat|licen[cs]e fee|\bcost\b", t):
        return "price"
    if re.search(r"\d+(?:\.\d+)?\s?%|uptime|availability|response time|\bsla\b|rto|rpo", t):
        return "sla"
    if QUARTER.search(text) or parse(text) or re.search(r"\bby (?:end of |the end of )?(?:january|february|march|"
                                                         r"april|may|june|july|august|september|october|november|"
                                                         r"december|year[- ]end)", t) or re.search(r"\bga\b|release", t):
        return "date"
    return "feature"


def claim_due(text, said=None):
    """The day TEXT promises, or None. A month with no year is the next one after SAID, the day it was promised (today without one)."""
    said = said or today()
    d = parse(text)
    if d:
        return d
    m = QUARTER.search(text or "")
    if m:
        year = int(m.group(2)) + (2000 if len(m.group(2)) == 2 else 0)
        month = int(m.group(1)) * 3
        return dt.date(year, month, 31 if month in (3, 12) else 30)
    m = re.search(r"(?i)\bby (?:end of |the end of )?(january|february|march|april|may|june|july|august|september|"
                  r"october|november|december)\b(?:\s+(\d{4}))?", text or "")
    if m:
        months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                  "november", "december"]
        mon = months.index(m.group(1).lower()) + 1
        year = int(m.group(2)) if m.group(2) else said.year + (mon < said.month)
        nxt = dt.date(year + (mon == 12), mon % 12 + 1, 1)
        return nxt - dt.timedelta(days=1)
    if re.search(r"(?i)year[- ]end|end of (?:the )?year", text or ""):
        return dt.date(said.year, 12, 31)
    return None


def claim_of(data, cid):
    cid = (cid or "").strip().upper()
    if re.fullmatch(r"\d+", cid):
        cid = f"VC-{int(cid):04d}"
    for c in data["claims"]:
        if c["id"] == cid:
            return c
    die(f"no claim {cid} (kit-vendors claims list)")


JUDGES = {"sla": "the service owner", "feature": "the business owner who'll use it", "date": "the evaluation lead",
          "price": "procurement", "other": "the evaluation lead"}


def acceptance_test(c, judge=None, days=30):
    """A claim as a proposed acceptance test: {demonstration, pass, evidence, judge, contract}."""
    text, kind = c["claim"], c.get("kind") or claim_kind(c["claim"])
    pct = re.findall(r"\d+(?:\.\d+)?\s?%", text)
    span = re.findall(r"(?i)\b(\d+(?:\.\d+)?)\s*(ms|milliseconds?|seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)\b",
                      text)
    money = re.findall(r"[$€£]\s?\d[\d,]*(?:\.\d+)?(?:\s*(?:per|/|a|an)\s+[a-z]+)?", text, re.I)
    due = parse(c.get("due") or "")
    if kind == "sla":
        figure = pct[0] if pct else (" ".join(span[0]) if span else "")
        demo = (f"we measure it ourselves for {days} days, in a trial or a pilot, on our own monitoring (not the "
                "vendor's status page or report)")
        if pct:
            ok = f"the measured figure is at least {figure} over the {days} days"
        elif span:
            ok = f"the measured figure is no worse than {figure} at the 95th percentile over the {days} days"
        else:
            ok = ("not measurable yet: ask the vendor for the figure they'll be held to (a percentage or a time), "
                  "then draft this again")
        evidence = [f"our monitoring export for all {days} days", "the vendor's incident and maintenance list for the "
                    "same days", "the contract's SLA wording beside the measured figure"]
    elif kind == "feature":
        demo = ("a scripted demonstration in a test tenant, on our own data, driven by our people (the vendor watches, "
                "and doesn't touch the keyboard)")
        ok = ("every step of the script completes in the product as sold: no workaround, custom build, or "
              "professional-services work")
        evidence = ["the script with each step's result", "a recording of the session", "the version or build shown"]
    elif kind == "date":
        when = fmt(due) if due else "the promised date"
        demo = f"the release generally available by {when}, and working in our tenant"
        ok = f"generally available (not beta or preview) on or before {when}, and the scripted check passes in our tenant"
        evidence = ["the release notes, with their date", "the version running in our tenant, with a screenshot",
                    "the scripted check's result"]
    elif kind == "price":
        demo = "the price in a written quote for our volume, term, and the options we'd buy"
        ok = (f"the quoted price is no more than {money[0].strip()}" if money else
              "the quoted price is no more than the one claimed") + ", on the same terms (term, volume, what's included)"
        evidence = ["the written quote or order form", "the terms it depends on: the term, the volume, the uplift at "
                    "renewal"]
    else:
        demo = "the claim shown on our terms: on our data, or in writing"
        ok = "what was claimed, shown with a figure or a yes or no anyone on the team could check the same way"
        evidence = ["the demonstration's record, or the vendor's written statement"]
    return {"demonstration": demo, "pass": ok, "evidence": evidence, "judge": judge or JUDGES.get(kind, JUDGES["other"]),
            "contract": c.get("contract") or "", "drafted": today().isoformat()}


def calendar_meetings(days, cal_file=None):
    """[(date, title)] from the calendar for the next DAYS days: a JSON file (--calendar), else kitcal, read only. A
    calendar that's there and can't be read is said (1.10.2): a claim to raise at a meeting was left out as if there were none."""
    raw, evs = None, []
    if cal_file:
        raw = kc_read(cal_file)
    else:
        tool = shutil.which("kitcal") or os.path.expanduser("~/.local/bin/kitcal")
        if os.path.exists(tool):
            t0 = today()
            try:
                r = subprocess.run([tool, "events", "--from", t0.isoformat(), "--to",
                                    (t0 + dt.timedelta(days=days)).isoformat()], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=120)
                raw = r.stdout if r.returncode == 0 else ""
            except (OSError, subprocess.SubprocessError):
                raw = ""
    try:
        evs = json.loads(raw) if raw is not None else []
    except ValueError:
        evs = None
    if not isinstance(evs, list):
        print(f"{PROG}: {cal_file or 'the calendar'} can't be read, so meetings with a vendor weren't looked at", file=sys.stderr)
        evs = []
    out = []
    for e in [e for e in evs if isinstance(e, dict)]:
        d = parse(str(e.get("start") or "")[:10])
        if d and today() <= d <= today() + dt.timedelta(days=days):
            out.append((d, str(e.get("title") or e.get("subject") or "")))
    return out


def kc_read(path):
    try:
        return pathlib.Path(os.path.expanduser(path)).read_text(encoding="utf-8-sig")
    except OSError:
        return ""


def claims_due(data, days, cal_file=None):
    """[(claim, [why...])] for open claims to raise now: due or past due within DAYS, a meeting with the vendor on the
    calendar within DAYS, or the vendor's renewal within 90 days."""
    meetings = calendar_meetings(days, cal_file)
    out = []
    for c in data["claims"]:
        if c.get("status", "open") != "open":
            continue
        why = []
        due = parse(c.get("due") or "")
        if due and due <= today() + dt.timedelta(days=days):
            why.append(("past due " if due < today() else "due ") + fmt(due))
        vw = [w for w in words(c["vendor"]) if len(w) > 2]
        for d, title in meetings:
            tw = set(words(title))
            if vw and all(w in tw for w in vw):
                why.append(f"meeting {fmt(d)}: {clip(title, 50)}")
                break
        ren = parse(data["renewals"].get(c["vendor"].lower(), ""))
        if ren and today() <= ren <= today() + dt.timedelta(days=90):
            why.append(f"renewal {fmt(ren)}")
        if why:
            out.append((c, why))
    return out


def cmd_claims(a):
    act = a.action
    if act == "brief":
        try:
            if not claims_path().exists():
                return 0
        except SystemExit:          # no library here (a personal computer): nothing to say
            return 0
    for k in ("due", "promised"):             # before anything is written (1.10.2): a date that couldn't be read took the one on record away
        if act in ("add", "set") and getattr(a, k) and not parse(getattr(a, k)):
            die(f"--{k} must be DD-Mmm-YYYY or YYYY-MM-DD")
    data = claims_load()
    if act == "add":
        if len(a.rest) < 2:
            die('claims add VENDOR "WHAT THEY CLAIMED"')
        vendor, text = a.rest[0], " ".join(a.rest[1:])
        promised = parse(a.promised) or today()
        due = parse(a.due) if a.due else claim_due(text, promised)
        n = max([int(c["id"].split("-")[1]) for c in data["claims"]] + [0]) + 1
        c = {"id": f"VC-{n:04d}", "vendor": vendor, "claim": scrub(text)[0], "kind": a.kind or claim_kind(text),
             "promised": promised.isoformat(), "due": due.isoformat() if due else "",
             "source": a.source or "", "contract": a.contract or "", "roadmap": a.roadmap or "", "status": "open",
             "checks": []}
        data["claims"].append(c)
        claims_save(data)
        print(f"{PROG}: {c['id']} {vendor}: {clip(c['claim'], 70)} ({c['kind']}"
              + (f", due {fmt(due)}" if due else "") + ")"
              + ("" if c["contract"] else "; not in the contract yet (--contract to note what it says)"))
        return 0
    if act == "set":
        if not a.rest:
            die("claims set ID --status STATE [--note TEXT]")
        c = claim_of(data, a.rest[0])
        if a.status:
            c["status"] = a.status
            c["checks"].append({"date": today().isoformat(), "result": a.status, "note": a.note or ""})
        for k in ("contract", "roadmap", "source"):
            if getattr(a, k):
                c[k] = getattr(a, k)
        if a.due:
            c["due"] = parse(a.due).isoformat()
        claims_save(data)
        print(f"{PROG}: {c['id']} {c['vendor']}: {c['status']}" + (f" ({a.note})" if a.note else ""))
        return 0
    if act == "renewal":
        if len(a.rest) < 2 or not parse(a.rest[1]):
            die("claims renewal VENDOR DATE")
        data["renewals"][a.rest[0].lower()] = parse(a.rest[1]).isoformat()
        claims_save(data)
        print(f"{PROG}: {a.rest[0]}'s renewal noted: {fmt(parse(a.rest[1]))}")
        return 0
    if act == "test":
        if not a.rest:
            die("claims test ID [--judge ROLE] [--days N] [--write]")
        c = claim_of(data, a.rest[0])
        if a.judge and any(w in words(a.judge) for w in words(c["vendor"]) if len(w) > 2):
            die("the judge can't be the vendor: name a role on your side (--judge \"the service owner\")")
        t = acceptance_test(c, a.judge, a.days or 30)
        if a.write:
            c["test"] = t
            claims_save(data)
        if a.json:
            print(json.dumps(dict(t, id=c["id"], vendor=c["vendor"], claim=c["claim"], saved=bool(a.write)), indent=1,
                             ensure_ascii=False))
            return 0
        print(f"{c['id']} {c['vendor']}: \"{clip(c['claim'], 90)}\" ({c.get('kind', 'other')}"
              + (f", due {iso_fmt(c['due'])}" if c.get("due") else "") + ")")
        print("Proposed acceptance test:")
        print(f"  Demonstration: {t['demonstration']}.")
        print(f"  Pass condition: {t['pass']}.")
        print("  Evidence to collect: " + "; ".join(t["evidence"]) + ".")
        print(f"  Judged by: {t['judge']} (never the vendor).")
        print("  The contract: " + (f"{t['contract']}." if t["contract"] else
                                    "the claim isn't in it yet: put the pass condition in it."))
        print(f"{PROG}: " + (f"kept on {c['id']}." if a.write else f"read-only; --write keeps it on {c['id']}."))
        return 0
    if act == "extract":
        if not a.rest:
            die("claims extract FILE [--vendor V] [--write]")
        src = pathlib.Path(os.path.expanduser(a.rest[0]))
        text = kc_read(src)
        if not text and src.suffix.lower() in (".docx", ".pdf"):
            import kit_doctext
            text = "\n".join(b.text for b in kit_doctext.blocks(src))
        known = sorted({c["vendor"] for c in data["claims"]} | ({a.vendor} if a.vendor else set()), key=len,
                       reverse=True)
        found = []
        for sent in re.split(r"(?<=[.!?])\s+|\n+", text):
            sent = sent.strip(" -*\t")
            if len(sent) < 12 or not PROMISE.search(sent):
                continue
            vendor = a.vendor or next((v for v in known if v.lower() in sent.lower()), "")
            if not vendor:
                continue
            found.append((vendor, scrub(sent)[0]))
        if not found:
            print(f"{PROG}: no claims found in {src.name}" + ("" if a.vendor or known else
                                                             " (name the vendor with --vendor)"))
            return 0
        for vendor, sent in found:
            due = claim_due(sent)
            if a.write:
                n = max([int(c["id"].split("-")[1]) for c in data["claims"]] + [0]) + 1
                data["claims"].append({"id": f"VC-{n:04d}", "vendor": vendor, "claim": sent, "kind": claim_kind(sent),
                                       "promised": today().isoformat(), "due": due.isoformat() if due else "",
                                       "source": src.name, "contract": "", "roadmap": "", "status": "open",
                                       "checks": []})
            else:
                print(f"kit-vendors claims add {json.dumps(vendor)} {json.dumps(sent)} --source {json.dumps(src.name)}")
        if a.write:
            claims_save(data)
            print(f"{PROG}: {len(found)} claim(s) from {src.name} added; kit-vendors claims list")
        else:
            print(f"({len(found)} proposed; --write adds them all)")
        return 0
    if act == "due":
        a.days = a.days or 14
        items = claims_due(data, a.days, a.calendar)
        if a.json:
            print(json.dumps([{"id": c["id"], "vendor": c["vendor"], "claim": c["claim"], "why": why}
                              for c, why in items], indent=1))
            return 0
        if not items:
            print(f"{PROG}: no claims to raise in the next {a.days} days")
            return 0
        for c, why in items:
            print(f"{c['id']}  {c['vendor']}: {clip(c['claim'], 70)}  [{'; '.join(why)}]"
                  + ("" if c.get("contract") else "  (not in the contract)"))
        return 0
    if act == "brief":
        items = claims_due(data, 14, a.calendar)
        if items:
            vendors = sorted({c["vendor"] for c, _ in items})
            print(f"Vendor claims to raise [work]: {len(items)} ({', '.join(vendors[:5])}"
                  + (f" and {len(vendors) - 5} more" if len(vendors) > 5 else "") + "); kit-vendors claims due.")
        return 0
    # list
    rows = [c for c in data["claims"] if (a.all or c.get("status", "open") == "open")
            and (not a.rest or c["vendor"].lower() == a.rest[0].lower())]
    if a.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
        return 0
    if not rows:
        print(f"{PROG}: no {'' if a.all else 'open '}claims" + (f" from {a.rest[0]}" if a.rest else ""))
        return 0
    for c in rows:
        print(f"{c['id']}  {c['vendor']:<16} {c['kind']:<8} {('due ' + iso_fmt(c['due'])) if c.get('due') else '':<16} "
              f"{c.get('status', 'open'):<9} {clip(c['claim'], 60)}")
        if c.get("contract") or c.get("roadmap"):
            print(f"        contract: {clip(c.get('contract') or 'not noted', 50)}; roadmap: "
                  f"{clip(c.get('roadmap') or 'not noted', 40)}")
        if c.get("test"):
            print(f"        acceptance test: {clip(c['test']['pass'], 70)} (judged by {c['test']['judge']})")
    return 0
