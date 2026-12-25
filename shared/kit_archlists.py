"""kit_archlists: small lists an architect keeps (1.9.3). Work content: records stay in the library's operations/ folder, never in
Kit's. Read-only on every document, diagram, and inventory.

  cmd_owners(argv)     kit-cmdb owners OLD NEW: services that changed hands, and the documents that still name who had them
  cmd_basis(argv)      kit-roadmap basis: what each estimate rests on: work like it that's finished, or a guess
  cmd_finished(argv)   kit-roadmap finished PROJECT 52d: what one took, for the next estimate like it
  cmd_arrows(argv)     kit-diaglint arrows DIAGRAM...: arrows with no purpose, no direction, or no interface named
  cmd_used(argv)       kit-lifecycle used|unused: an approved standard's first real use, and the ones nobody has used
  cmd_page(argv)       kit-glossary page DRAFT: one page with only the terms that draft uses
"""
import collections
import csv
import datetime as dt
import hashlib
import io
import pathlib
import re

import kit_archdocs as ad
import kit_archsys as sysd
import kit_daily as kd
import kit_desk as desk
import kit_promises as kp

SERVICE = {"name": ("service", "servicename", "application", "applicationname", "system", "name", "ciname"),
           "owner": ("owner", "ownername", "serviceowner", "businessowner", "supportgroup", "team", "ownedby"),
           "id": ("id", "ciid", "serviceid", "sysid", "number")}
CONTACT = re.compile(r"(?i)\b(?:contact|escalat\w*|on[- ]call|page|call|owner|owned|responsible|support(?:ed)?|approver|runbook|raci)\b")


def _services(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    rows = list(csv.reader(io.StringIO(p.read_text(encoding="utf-8-sig", errors="replace"))))
    if not rows:
        raise desk.Fail(f"{p.name} is empty")
    heads = {}
    for i, h in enumerate(rows[0]):
        k = re.sub(r"[^a-z0-9]+", "", h.lower())
        if k and k in heads:
            raise desk.Fail(f"{p.name} has two columns called {h.strip()}: take one out, or give it another name")
        heads[k] = i
    at = sysd.columns(heads, SERVICE)
    if "name" not in at or "owner" not in at:
        raise desk.Fail(f"{p.name} needs a column for the service and one for its owner; it has {', '.join(h for h in rows[0] if h) or 'none'}")
    out = {}
    for r in rows[1:]:
        v = {k: (r[heads[c]].strip() if heads[c] < len(r) else "") for k, c in at.items()}
        if v["name"]:
            out.setdefault((v.get("id") or v["name"]).lower(), []).append(v)      # a name can be on two rows, and both count (1.9.4)
    return out


def word(text, name):
    return re.search(r"(?i)(?<![\w-])" + r"[\s_-]+".join(re.escape(w) for w in re.split(r"[\s_-]+", name.strip()) if w) + r"(?![\w-])", text) if name.strip() else None


def cmd_owners(argv):
    if len(argv) != 2:
        raise desk.Fail("kit-cmdb owners OLD.csv NEW.csv (two exports of the inventory, the earlier one first)")
    old, new = _services(argv[0]), _services(argv[1])
    flat = lambda a: " ".join(a.lower().split())  # noqa: E731
    moved, twice = [], {}
    for k in [k for k in new if k in old]:
        was, now = (collections.Counter(flat(r["owner"]) for r in rs) for rs in (old[k], new[k]))
        gone, came = was - now, now - was
        if gone or came:
            say = lambda c, rs: "; ".join(dict.fromkeys(r["owner"] for r in rs if flat(r["owner"]) in c))  # noqa: E731
            moved.append((new[k][0]["name"], say(gone, old[k]), say(came, new[k])))
            if len(old[k]) > 1 or len(new[k]) > 1:
                twice[new[k][0]["name"]] = (len(old[k]), len(new[k]))
    if not moved:
        print(f"No service in both changed owner ({len(set(old) & set(new))} compared).")
        return 0
    hits, read_ = {m[0]: [] for m in moved}, 0
    for pr, f, blocks in ad.each():
        read_ += 1
        whole = " ".join(b.text for b in blocks)
        for name, was, _now in moved:
            if not word(whole, name):
                continue
            for b in blocks:                                     # the line that sends someone to the old owner
                if any(word(b.text, w) for w in was.split("; ") if w) and (word(b.text, name) or CONTACT.search(b.text)):
                    hits[name].append((ad.rel(f), b.where, f"still says {was}"))
                    break
            else:
                if re.search(r"(?i)runbook|escalat|on[- ]?call|raci|contact", f.name) or any(word(b.text, name) and CONTACT.search(b.text) for b in blocks):
                    hits[name].append((ad.rel(f), "", "names it, and who to reach"))
    for name, was, now in moved:
        print(f"{name}: {was or '(nobody)'} to {now or '(NOBODY)'}")
        if name in twice:
            print(f"  it's on {twice[name][0]} rows in the first file and {twice[name][1]} in the second, with no ID to tell them apart: look at each")
        for f, w, why in hits[name][:12]:
            print(f"  look at {f}" + (f", {w}" if w else "") + f": {why}")
        if not hits[name]:
            print("  no document names it with someone to reach")
    print(f"{desk.plural(len(moved), 'service')} changed hands; {desk.plural(read_, 'document')} read. Nothing in them was changed.")
    return 1


# --------------------------------------------------------------------------------- what an estimate rests on
def days_of(text):
    got = ad.days_in(text)
    if got is None:
        raise desk.Fail("how long: like 40d, 8w, or 3m (days, weeks, or months)")
    return got


def cmd_finished(argv):
    on, scope = desk.opt(argv, "--on"), desk.opt(argv, "--scope")
    if len(argv) != 2:
        raise desk.Fail('kit-roadmap finished PROJECT 52d [--scope "WHAT IT COVERED"] [--on DATE]')
    took = days_of(argv[1])
    path, prog = ad.store("estimates"), "kit-roadmap"
    d = desk.load(path, prog, {"projects": {}, "finished": {}}, True)
    last = (d["projects"].get(argv[0]) or [None])[-1]
    if not last and not scope:
        raise desk.Fail(f'no estimate kept of {argv[0]}: say what it covered with --scope "..."')
    d["finished"][argv[0]] = {"on": (desk.day_of(on, past=True) if on else kd.today()).isoformat(), "days": took, "took": argv[1], "scope": (scope or last["scope"])[:300],
                              "guess": last["days"] if last else None}
    desk.save(path, d, prog)
    print(f"{argv[0]} took {argv[1]}" + (f", against an estimate of {last['said']} ({(took - last['days']) / last['days'] * 100:+.0f}%)" if last and last["days"] else "") + ".")
    return 0


def like(scope, finished, but):
    """[(how many words they share, name, row)]: finished work whose scope has at least two words, and a third of the shorter one's, in common."""
    a, out = set(kp.words(scope)), []
    for n, r in finished.items():
        b = set(kp.words(r["scope"]))
        both = len(a & b)
        if n != but and both >= 2 and both * 3 >= min(len(a), len(b)):
            out.append((both, n, r))
    return sorted(out, key=lambda x: (-x[0], x[1]))


def cmd_basis(argv):
    least = desk.opt(argv, "--under")
    least = desk.number(least, "--under", 1, 20, True) if least else 0
    desk.done(argv, "kit-roadmap basis [--under 2]")
    d = desk.load(ad.store("estimates"), "kit-roadmap", {"projects": {}, "finished": {}})
    rows = [(like(rs[-1]["scope"], d["finished"], n), n, rs[-1]) for n, rs in d["projects"].items() if rs and n not in d["finished"]]
    if not rows:
        print('No open estimates: kit-roadmap estimates add PROJECT --scope "..." --effort 40d')
        return 0
    shown = sorted((x for x in rows if not least or len(x[0]) < least), key=lambda x: (len(x[0]), -x[2]["days"]))
    for got, n, r in shown:
        print(f"{n}: {r['said']}, {r['sure']} confidence; " + (f"{desk.plural(len(got), 'finished piece')} of work like it" if got else "A GUESS: nothing finished is like it"))
        for _k, m, f in got[:4]:
            off = f" ({(f['days'] - f['guess']) / f['guess'] * 100:+.0f}% on its estimate)" if f.get("guess") else ""
            print(f"  {m} took {f['took']}{off}: {kd.clip(f['scope'], 90)}")
        if len(got) > 1:
            lo, hi = min(x[2]["days"] for x in got), max(x[2]["days"] for x in got)
            if not lo <= r["days"] <= hi:
                print(f"  It's outside what those took: {lo:g} to {hi:g} days.")
    n = sum(not x[0] for x in rows)
    print(f"{desk.plural(len(rows), 'open estimate')}; {n} with nothing behind {'it' if n == 1 else 'them'}." + ("" if d["finished"] else " kit-roadmap finished PROJECT 52d keeps what one took, once it's done."))
    return 1 if n else 0


# --------------------------------------------------------------------------------- arrows
INTERFACE = re.compile(r"(?i)\b(?:api|rest|soap|grpc|graphql|https?|sftp|ftps?|ssh|smtps?|ldaps?|kerberos|saml|oidc|oauth2?|jdbc|odbc|sql(?:\s?net)?|tns|tls|mtls|mq|amqp|jms|kafka|topic|queue|"
                       r"webhook|event|file|share|nfs|smb|cifs|iscsi|fc|fix|itch|multicast|udp|tcp|syslog|snmp|rdp|winrm|rpc|port|dns|ntp|\d{2,5}(?:/(?:tcp|udp))?)\b")


def cmd_arrows(argv):
    if not argv:
        raise desk.Fail("kit-diaglint arrows DIAGRAM...")
    n, bad = 0, 0
    for d in argv:
        for pg in sysd.pages(d):
            for e in pg["edges"]:
                n += 1
                a, b = pg["comps"].get(e["from"]), pg["comps"].get(e["to"])
                say = (e["label"] or "").strip()
                rest = INTERFACE.sub(" ", say)
                miss = [] if a and b else ["not attached at both ends"]
                miss += ["no label at all"] if not say else (["no purpose (it names only the interface)"] if not re.search(r"[A-Za-z]{3,}", rest) else []) + (
                    ["no interface named"] if not INTERFACE.search(say) else [])
                miss += ["no direction (no arrowhead)"] if e.get("heads") == 0 else []
                if miss:
                    bad += 1
                    one = lambda c: f"{c['name']} [{c['id']}]" if c else "(nothing)"  # noqa: E731
                    print(f"  {pg['file']}, {pg['page']}: {one(a)} to {one(b)}" + (f' "{kd.clip(say, 40)}"' if say else "") + ": " + "; ".join(miss))
    if not n:
        raise desk.Fail("no arrows found")
    print(f"{desk.plural(n, 'arrow')}; {bad} to explain. The number in brackets is the box's id in the diagram.")
    return 1 if bad else 0


# --------------------------------------------------------------------------------- standards in use
def version_on(x, day):
    """The version of a standard that was in force on a day, or "" before its first (1.9.4). An older Kit kept no dates for the
    earlier ones: then it's the one before this."""
    if day >= x["on"]:
        return x["now"]
    dated = sorted(((on, v) for v, on in x.get("dates", {}).items() if v != x["now"]), reverse=True)
    known = next((v for on, v in dated if on <= day), None)
    return known or (x["was"][-1] if x.get("was") and x["was"][-1] not in x.get("dates", {}) else "")


def cmd_used(argv):
    path, prog = ad.store("standards"), "kit-lifecycle"
    who, by, on = desk.opt(argv, "--project"), desk.opt(argv, "--owner"), desk.opt(argv, "--on")
    if len(argv) != 1 or not who or not by:
        raise desk.Fail(f'{prog} used "STANDARD" --project PROJECT --owner ROLE [--on DATE]')
    d = desk.load(path, prog, {"rows": []}, True)
    x = desk.find(d["rows"], argv[0], "standard")
    day = (desk.day_of(on, past=True) if on else kd.today()).isoformat()
    row = {"project": who[:80], "owner": by[:80], "on": day, "version": version_on(x, day)}
    if not row["version"]:
        raise desk.Fail(f"{x['name']} wasn't adopted until {kd.fmt(dt.date.fromisoformat(x['on']))}, so nothing used it on {kd.fmt(dt.date.fromisoformat(day))}")
    first = not x.get("used")
    x.setdefault("used", []).append(row)
    x["used"].sort(key=lambda r: r["on"])
    desk.save(path, d, prog)
    print(f"{x['name']} {row['version']}: " + ("its first use, " if first else f"use {len(x['used'])}, ") + f"{who}, {by}, {kd.fmt(dt.date.fromisoformat(row['on']))}.")
    return 0


def cmd_unused(argv):
    path, prog = ad.store("standards"), "kit-lifecycle"
    months = desk.number(desk.opt(argv, "--cycle", "6"), "--cycle", 1, 36, True)
    desk.done(argv, f"{prog} unused [--cycle 6]")
    rows = desk.load(path, prog, {"rows": []})["rows"]
    if not rows:
        print(f'No standards kept yet: {prog} standards moved "NAME" 1')
        return 0
    old, n = (kd.today() - dt.timedelta(days=int(months * 2 * 30.44))).isoformat(), 0
    for x in sorted(rows, key=lambda x: x["on"]):
        since = kd.fmt(dt.date.fromisoformat(x["on"]))
        now = [u for u in x.get("used", []) if u["version"] == x["now"]]
        if now:
            print(f"{x['name']} {x['now']}, since {since}: first used by {now[0]['project']} ({now[0]['owner']}), {kd.fmt(dt.date.fromisoformat(now[0]['on']))}; {desk.plural(len(now), 'use')}")
            continue
        late = x["on"] <= old
        n += late
        was = " (an older version was)" if x.get("used") else ""
        print(f"{x['name']} {x['now']}, since {since}: " + (f"NO USE RECORDED in two cycles of {months} months{was}" if late else f"no use recorded yet{was}"))
    print(f"{desk.plural(len(rows), 'standard')}; {n} approved for two cycles with no use." + (" Ask whether each is still wanted, or who has used it." if n else ""))
    return 1 if n else 0


# --------------------------------------------------------------------------------- a glossary for one draft
PLAIN = {"API", "PDF", "URL", "USA", "IT", "ID", "OK", "CEO", "CFO", "CIO", "CTO", "HR", "FAQ", "TV", "US", "UK", "EU"}


MARK = "<!-- made by kit-glossary page {} -->\n"


def ours(p):
    """Whether a glossary page is as Kit wrote it (1.9.4)."""
    try:
        page, _m, tail = p.read_bytes().decode("utf-8").rpartition("<!-- made by kit-glossary page ")
        return tail.split(" ")[0] == hashlib.sha256(page.encode()).hexdigest()
    except (OSError, UnicodeDecodeError):
        return False


def cmd_page(argv):
    import kit_doctext as doc
    write, plain = desk.flag(argv, "--write"), desk.opt(argv, "--known", "")
    if not 1 <= len(argv) <= 2:
        raise desk.Fail('kit-glossary page DRAFT | PROJECT DRAFT [--known "API; SLA"] [--write]')
    acr, glo = sysd.tool("kit-acronyms"), sysd.tool("kit-glossary")
    try:
        project, f = acr.resolve(argv[0], argv[1] if len(argv) > 1 else None)
        found = acr.check(f, project, acr.ignore_list(project) if project else ())
        text = " ".join(b.text for b in doc.blocks(f))
        rows = glo.used_by(glo.read_sheet(project), text) if project else []
    except (doc.Stop, glo.Stop) as e:
        raise desk.Fail(str(e))
    known = PLAIN | {w.strip().upper() for w in re.split(r"[;,]", plain) if w.strip()}
    got = {r["term"].lower(): (r["term"], r["meaning"]) for r in rows if r["term"].upper() not in known}
    for r in found:
        if r["acronym"].upper() not in known and not got.get(r["acronym"].lower(), ("", ""))[1]:
            got[r["acronym"].lower()] = (r["acronym"], r["meaning"] or "")
    out = f.with_name(f"{f.stem}-glossary.html")
    if not got:
        print(f"{f.name} uses no term that needs explaining.")
        if write and out.exists():
            if ours(out):
                out.unlink()
                print(f"{out.name} was from an earlier draft, so it's been taken away.")
            else:
                print(f"{out.name} is still there. It isn't Kit's as it stands, so it's left alone; look whether it's out of date.")
        return 0
    have, lack = sorted((v for v in got.values() if v[1]), key=lambda v: v[0].lower()), sorted(v[0] for v in got.values() if not v[1])
    for t, m in have:
        print(f"  {t}: {m}")
    if lack:
        print("NO MEANING YET: " + ", ".join(lack) + (f' (kit-glossary add {project.name} TERM "MEANING" --write)' if project else ""))
    print(f"{desk.plural(len(got), 'term')} in {f.name} that a reader outside the team may not know." + (" Too many for one page: say more of it plainly." if len(got) > 25 else ""))
    if write and have:
        body = "<table><tr><th>Term</th><th>In plain words</th></tr>" + "".join(f"<tr><td>{desk.esc(t)}</td><td>{desk.esc(m)}</td></tr>" for t, m in have) + "</table>"
        if out.exists() and not ours(out):
            raise desk.Fail(f"{out.name} isn't Kit's, or it's been changed since Kit wrote it, so it's left alone. Move it, and run this again")
        page = desk.page(f"Terms used in {f.stem}", body)
        desk.write_private(out, page + MARK.format(hashlib.sha256(page.encode()).hexdigest()))
        print(f"Written: {out}")
    return 1 if lack else 0
