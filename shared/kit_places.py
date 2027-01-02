"""kit_places: every address on the internet that Kit's own code may reach is on one list, and a new one asks you (1.9.7).

  ok(url, kit=None)            why this address may be reached ("Kit's own list: ...", "your own network", "your setting in models.json",
                               "you allowed it 01-Dec-2026: ..."), or "" when nothing says it may
  check(url, what="")          the same before a request goes; NotListed (a PermissionError) with the line that would allow it
  rows(kit=None)               the whole list, for kit-privacy places
  cmd(argv)                    kit-privacy places [allow HOST --why "WHY" | remove HOST | check URL]

What's on the list without asking: the few public services Kit's code names (BUILT_IN, each with what it's for); any address on your
own computer or your own network (localhost, 10.x, 172.16-31.x, 192.168.x, .local, a name with no dot), since that isn't the internet;
and every address written in Kit's own settings (its config, models.json, kit-run.json, the other .json files in Kit's folder and in
.install), since you named those yourself. Anything else stops, says which address, and gives the line that allows it; that line is
yours to run. A link check reads the links of a document you hand it, so those go by the document, not by this list.
KIT_PLACES=off turns the stop off for one run. What you allow is in .install/state/places.json. Standard library only.
"""
import ipaddress
import json
import os
import pathlib
import re
import urllib.parse
import kit_day
import kit_read

BUILT_IN = (("api.anthropic.com", "Claude, when a model is set to use the API"), ("api.openai.com", "a second opinion, when you've set one up"),
            ("rdap.org", "when a domain you track runs out (kit-expiry)"), ("api.osv.dev", "known security problems in the packages Kit uses (kit-upgrades)"),
            ("api.github.com", "the newest release of a lab driver (kit-homelab)"), ("github.com", "Kit's own updates"))
URL = re.compile(r"https?://[^\s\"'<>)\]}]+")
STATE = ".install/state/places.json"


class NotListed(PermissionError):
    pass


def _kit(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))


def host_of(url):
    u = str(url or "").strip()
    h = urllib.parse.urlsplit(u if "//" in u else "//" + u).hostname or ""
    return h.lower().rstrip(".")


def own_network(host):
    if host in ("localhost", "") or host.endswith((".local", ".lan", ".home.arpa", ".localhost", ".internal")) or "." not in host and ":" not in host:
        return bool(host)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def declared(kit=None):
    """{host: the file that names it} from Kit's own settings."""
    k, out = _kit(kit), {}
    files = [k / ".install/shared/morning/config"] + sorted(k.glob("*.json")) + sorted((k / ".install").glob("*.json"))
    for f in files:
        try:
            if not f.is_file() or f.stat().st_size > 2_000_000:
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for u in URL.findall(text):
            h = host_of(u)
            if h:
                out.setdefault(h, f.name)
    return out


def allowed(kit=None):
    d = kit_read.data(_kit(kit) / STATE, {}, what="so an address you allowed asks again", kit=_kit(kit))
    return [r for r in d.get("rows") or [] if isinstance(r, dict) and r.get("host")]


def ok(url, kit=None):
    h = host_of(url)
    if not h:
        return ""
    for name, why in BUILT_IN:
        if h == name:
            return f"Kit's own list: {why}"
    if own_network(h):
        return "your own computer or network"
    for r in allowed(kit):
        if h == r["host"]:                                   # that address and no other (1.9.13): its subdomains were let through unsaid
            return f"you allowed it {r.get('on', '')}: {r.get('why', '')}".rstrip(": ")
    where = declared(kit).get(h)
    return f"your setting in {where}" if where else ""


def check(url, what="", kit=None):
    if os.environ.get("KIT_PLACES", "").lower() == "off" or ok(url, kit):
        return
    h = host_of(url)
    raise NotListed(f"{h or url} isn't on the list of places Kit may reach" + (f" ({what})" if what else "")
                    + f". If it should be: kit-privacy places allow {h} --why \"WHAT IT'S FOR\"")


def rows(kit=None):
    out = [{"host": h, "how": "Kit's own list", "why": why} for h, why in BUILT_IN]
    out.append({"host": "your own computer and network", "how": "always", "why": "localhost, 10.x, 172.16-31.x, 192.168.x, .local, a name with no dot: not the internet"})
    out += [{"host": h, "how": "your settings", "why": f"named in {f}"} for h, f in sorted(declared(kit).items()) if not own_network(h) and h not in dict(BUILT_IN)]
    out += [{"host": r["host"], "how": "you allowed it", "why": r.get("why", ""), "on": r.get("on", "")} for r in allowed(kit)]
    out.append({"host": "the links in a document you hand to a link check", "how": "by the document", "why": "kit-links reads what the document links to, and nothing else"})
    return out


def cmd(argv):
    import kit_desk as desk
    path = _kit() / STATE
    usage = 'kit-privacy places [allow HOST --why "WHAT IT\'S FOR" | remove HOST | check URL] [--json]'
    sub = argv.pop(0) if argv[:1] and argv[0] in ("allow", "remove", "check") else "list"
    if sub == "list":
        as_json = desk.flag(argv, "--json")
        desk.done(argv, usage)
        if as_json:
            print(json.dumps(rows(), indent=1))
            return 0
        for r in rows():
            print(f"{r['host']}: {r['how']}" + (f" {r['on']}" if r.get("on") else "") + (f" ({r['why']})" if r.get("why") else ""))
        print("Anything else stops and asks: kit-privacy places allow HOST --why \"WHAT IT'S FOR\"")
        return 0
    if sub == "check":
        if len(argv) != 1:
            raise desk.Fail(usage)
        why = ok(argv[0])
        print(f"{host_of(argv[0])}: " + (f"may be reached ({why})" if why else "not on the list; a request to it stops"))
        return 0 if why else 1
    why = desk.opt(argv, "--why")
    if len(argv) != 1 or not host_of(argv[0]) or sub == "allow" and not (why or "").strip():
        raise desk.Fail(usage)
    h = host_of(argv[0])
    d = desk.load(path, "kit-privacy", {"rows": []}, True)
    if sub == "remove" and not any(r.get("host") == h for r in d["rows"]):      # a mistyped one was called removed (1.10.2)
        import difflib
        near = difflib.get_close_matches(h, [str(r.get("host")) for r in d["rows"]], 1, .7)
        raise desk.Fail(f"{h} isn't on your list, so nothing was changed" + (f". Did you mean {near[0]}?" if near else f"; it's still reachable ({ok(h)})" if ok(h) else ""))
    d["rows"] = [r for r in d["rows"] if r.get("host") != h]
    if sub == "allow":
        if own_network(h):
            print(f"{h} is on your own network, which Kit may always reach: nothing to allow.")
            return 0
        d["rows"].append({"host": h, "why": " ".join(why.split())[:160], "on": kit_day.today().strftime("%d-%b-%Y")})
    desk.save(path, d, "kit-privacy")
    print(f"{h}: " + ("Kit may reach it now, for: " + d["rows"][-1]["why"] if sub == "allow" else "off your list" + (f"; it's still reachable ({ok(h)})" if ok(h) else "")))
    return 0
