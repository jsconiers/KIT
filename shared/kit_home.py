"""kit_home: Kit's home page (1.9.0): one private page with today, the decisions waiting, every desk, Kit's health, and a command
palette, so most of what you'd type has its details filled in already.

  build(kit, shared)   the page's HTML, from files Kit already keeps: no model, no connector, no network, and nothing run
  palette(...)         [{"label", "command", "changes", "group"}]: what's waiting, what's due, your pins, what you use most
  pins(kit)            your own, from .install/palette.json

A page in a browser can't run a command, so each entry copies itself, ready to paste in a terminal or say to Kit. The ones that
only read come first and look different from the ones that change something. The page is written to briefs/home.html, readable only
by you; it's never published, texted, or mailed, and it asks the network for nothing. Standard library only.
"""
import datetime as dt
import fnmatch
import html
import importlib.machinery
import importlib.util
import json
import pathlib
import re

import kit_calcache
import kit_commands
import kit_health
import kit_producers
import kit_queue
import kit_logs

e = html.escape
SEARCHES = [("Search my documents for", 'kit-library search "{}"', False), ("Why did Kit do this:", 'kit-why "{}"', False),
            ("Find a setting for", 'kit-settings find "{}"', False), ("Add a to-do:", 'todo "{}"', True)]


def _module(shared, name):
    loader = importlib.machinery.SourceFileLoader("home_" + name.replace("-", "_"), str(pathlib.Path(shared) / "bin" / name))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def changes(entries, command):
    """Whether a command line changes something: yes unless the registry says that form of it only reads."""
    words = command.split()
    entry = entries.get(words[0]) if words else None
    if not entry:
        return True
    sub, made = " ".join(words[1:]), entry.get("changes")
    if isinstance(made, dict) and len(words) > 1 and words[1] in made:
        return True
    rules = kit_commands.session(entry)

    def hit(pats):
        return any(p == sub or p and fnmatch.fnmatchcase(sub, p) for p in pats or [])
    return hit(rules.get("ask")) or not hit(rules.get("allow"))


def pins(kit):
    try:
        got = json.loads((pathlib.Path(kit) / ".install/palette.json").read_text(encoding="utf-8-sig"))["pins"]
        return [p for p in got if isinstance(p, dict) and str(p.get("command", "")).strip()]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _quote(s):
    return '"' + re.sub(r'(["\\$`])', r"\\\1", " ".join(str(s).split())) + '"'


def todos(kit, today):
    """(overdue, due today, the next seven days), yours alone: [(n, title, due)]."""
    path = pathlib.Path(kit) / "QUEUE.md"
    try:
        lines = kit_queue.load(path)
    except OSError:
        return [], [], []
    cfg = pathlib.Path(kit) / ".install/shared/morning/config"
    try:
        owner = kit_queue.configured_owner(cfg.read_text(encoding="utf-8", errors="replace"))
    except OSError:                                       # no settings file, or one that can't be opened: the page is still made (1.10)
        owner = None
    name = kit_queue.owner_section(lines, owner)
    late, now, soon = [], [], []
    for it in kit_queue.open_items(lines):
        if it["section"] != name or it["sub"]:
            continue
        m = re.search(r"\bdue (" + kit_queue.DATE + ")", it["rest"])
        due = kit_queue.parse_date(m.group(1)) if m else None
        if not due:
            continue
        row = (it["n"], it["title"], due)
        if due < today:
            late.append(row)
        elif due == today:
            now.append(row)
        elif due <= today + dt.timedelta(days=7):
            soon.append(row)
    return sorted(late, key=lambda r: r[2]), now, sorted(soon, key=lambda r: r[2])


def day(kit, today):
    evs, label, kind = kit_calcache.lookup(pathlib.Path(kit), today)
    rows = []
    for ev in evs or []:
        if ev.get("all_day"):
            when = "All day"
        else:
            m = re.search(r"T(\d\d):(\d\d)", str(ev.get("start", "")))
            when = f"{int(m.group(1)) % 12 or 12}:{m.group(2)}{'am' if int(m.group(1)) < 12 else 'pm'}" if m else ""
        rows.append((when, str(ev.get("title") or ev.get("subject") or "")))
    return rows, (label if kind else "No calendar has been saved yet.")


def waiting(shared):
    try:
        ap = _module(shared, "kit-approvals")
        return [(title, items) for title, items in ap.collect() if items]
    except Exception:  # noqa: BLE001 - a desk that can't be read never stops the page
        kit_logs.note()
        return []


def palette(kit, entries, groups, late, now, used):
    out = []

    def add(label, command, group, change=None):
        out.append({"label": label, "command": command, "group": group,
                    "changes": changes(entries, command) if change is None else change})
    for p in pins(kit):
        add(str(p.get("label") or p["command"]), str(p["command"]).strip(), "Pinned", None)
    for n, title, _due in (late + now)[:8]:
        add(f"Done: {title}", f"todo done {n}", "To-dos", True)
    for _title, items in groups:
        for what, how in items[:4]:
            m = re.match(r"((?:kit-|todo)[^(]*?)\s*(?:\(or .*\))?$", how)
            if m:
                add(what, m.group(1).strip(), "Decisions")                       # kit-toolwatch held only reads (1.10.2)
    for label, command in (("Everything waiting for my yes", "kit-approvals"), ("My to-dos", "todo"),
                           ("Does today fit?", "kit-meetload fit"), ("What a free half hour is good for", "kit-meetload gap"),
                           ("Undo what Kit last changed", "kit-undo last"),
                           ("Where Kit keeps things", "kit-privacy"), ("What Kit can do", "kit-commands list"),
                           ("Settings", "kit-settings ui")):
        if command.split()[0] in entries:
            add(label, command, "Often used", False)
    have = {c["command"].split()[0] for c in out}
    for name in used:
        if name in entries and name not in have and len([c for c in out if c["group"] == "You use most"]) < 8:
            add(re.split(r"[.:;(]", str(entries[name].get("help", "")))[0][:80] or name, name, "You use most")
    return out


STYLE = """
:root{--paper:#f3f5f2;--ink:#1b2621;--soft:#58675f;--line:#cdd6d0;--card:#fbfcfa;--read:#1d6b52;--change:#a4431f;--mark:#e2ebe4}
@media(prefers-color-scheme:dark){:root{--paper:#141a17;--ink:#e6ece8;--soft:#9aaba2;--line:#2f3a34;--card:#1b2320;--read:#7fd0b0;--change:#f0a27e;--mark:#26332d}}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 ui-sans-serif,system-ui,"Segoe UI",sans-serif}
main{max-width:76rem;margin:0 auto;padding:1.5rem 1rem 4rem}h1{font:600 2rem/1.15 ui-serif,Georgia,serif;margin:0}
h2{font:600 1.15rem/1.3 ui-serif,Georgia,serif;margin:0 0 .6rem}.meta,.none{color:var(--soft);font-size:.9rem;margin:.2rem 0 0}
.find{margin:1.4rem 0 .4rem;position:relative}.find input{width:100%;font:inherit;font-size:1.1rem;padding:.8rem 1rem;color:var(--ink);background:var(--card);border:1px solid var(--soft);border-radius:8px}
input:focus-visible,button:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid var(--read);outline-offset:2px}
#pal{list-style:none;margin:.7rem 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(21rem,100%),1fr));gap:.4rem}
#pal button{width:100%;min-height:44px;text-align:left;font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--read);border-radius:6px;padding:.45rem .7rem;cursor:pointer}
#pal button:hover{background:var(--mark)}#pal .c button{border-left-color:var(--change)}#pal b{display:block;font-weight:550;overflow-wrap:anywhere}
#pal code{font-size:.82rem;color:var(--soft);overflow-wrap:anywhere}#pal .c i{color:var(--change)}#pal i{font-style:normal;font-size:.78rem;color:var(--read);float:right;margin-left:.5rem}
.cols{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.35fr);gap:2rem 2.5rem;margin-top:2.2rem}@media(max-width:52rem){.cols{grid-template-columns:minmax(0,1fr)}}
section{margin-bottom:1.8rem}ul.p{list-style:none;margin:0;padding:0}ul.p li{padding:.35rem 0;border-top:1px solid var(--line);overflow-wrap:anywhere}ul.p time{display:inline-block;min-width:4.6rem;color:var(--soft);font-variant-numeric:tabular-nums}
p+ul.p{margin-top:.6rem}.late time{color:var(--change)}h3{font-size:.95rem;margin:.9rem 0 .2rem}table{width:100%;border-collapse:collapse;font-size:.92rem}td,th{text-align:left;padding:.3rem .5rem .3rem 0;border-top:1px solid var(--line);vertical-align:top}
.wrap{overflow-x:auto}a{color:var(--read)}.score{font:600 2.4rem/1 ui-serif,Georgia,serif;margin:0}.bad{color:var(--change)}#said{position:fixed;left:50%;bottom:1.2rem;transform:translateX(-50%);background:var(--ink);color:var(--paper);padding:.55rem 1rem;border-radius:6px;max-width:92vw;overflow-wrap:anywhere}#said:empty{display:none}
"""
SCRIPT = """
const P=JSON.parse(document.getElementById('d').textContent),q=document.getElementById('q'),u=document.getElementById('pal'),s=document.getElementById('said');let t;
function item(x){const l=document.createElement('li');if(x.changes)l.className='c';const b=document.createElement('button');b.type='button';
const i=document.createElement('i');i.textContent=x.changes?'changes something':'only reads';const n=document.createElement('b');n.textContent=x.label;const c=document.createElement('code');c.textContent=x.command;
b.append(i,n,c);b.onclick=()=>copy(x.command);l.append(b);return l}
function copy(c){const done=ok=>{s.textContent=ok?'Copied: '+c:'Copy this: '+c;clearTimeout(t);t=setTimeout(()=>s.textContent='',5000)};
const old=()=>{const a=document.createElement('textarea');a.value=c;document.body.append(a);a.select();let ok=false;try{ok=document.execCommand('copy')}catch(e){}a.remove();done(ok)};
if(navigator.clipboard&&window.isSecureContext)navigator.clipboard.writeText(c).then(()=>done(true),old);else old()}
function quote(v){return v.replace(/(["\\\\$`])/g,'\\\\$1')}
function show(){const v=q.value.trim(),w=v.toLowerCase().split(/\\s+/).filter(Boolean);let r=P.actions.filter(x=>w.every(k=>(x.label+' '+x.command+' '+x.group).toLowerCase().includes(k)));
if(!v)r=r.slice(0,12);else{r=r.slice(0,12).concat(P.searches.map(x=>({label:x[0]+' '+v,command:x[1].replace('{}',()=>quote(v)),changes:x[2],group:''})))}
u.replaceChildren(...r.map(item))}
q.addEventListener('input',show);q.addEventListener('keydown',e=>{if(e.key==='Enter'){const b=u.querySelector('button');if(b)b.click()}if(e.key==='Escape'){q.value='';show()}});
document.addEventListener('keydown',e=>{if(e.key==='/'&&document.activeElement!==q){e.preventDefault();q.focus()}});show();
"""


def _list(rows, none, cls=""):
    if not rows:
        return f'<p class="none">{e(none)}</p>'
    return f'<ul class="p {cls}">' + "".join(f"<li>{'<time>' + e(a) + '</time> ' if a else ''}{e(b)}</li>" for a, b in rows) + "</ul>"


def build(kit, shared, today=None, used=(), registry=None):
    kit, shared, now_ = pathlib.Path(kit), pathlib.Path(shared), dt.datetime.now()
    today = today or now_.date()
    reg = registry or kit_commands.load(shared.parent)
    entries = {c["name"]: c for c in kit_commands.commands(reg) if c.get("name")}
    late, due, soon = todos(kit, today)
    events, note = day(kit, today)
    groups = waiting(shared)
    acts = palette(kit, entries, groups, late, due, used)
    n = sum(len(i) for _, i in groups)
    desks = kit_producers.table(kit, shared=shared, look=False)
    said = [d for d in desks if d["on"] and (d["lines"] or d.get("trouble"))]
    quiet = sum(1 for d in desks if d["on"]) - len(said)
    try:
        health = kit_health.score(kit, today)
    except Exception:  # noqa: BLE001
        kit_logs.note()
        health = None
    brief = kit / "briefs" / f"{today.isoformat()}.md"
    d = lambda x: f"{x.day}-{x:%b}"  # noqa: E731
    decisions = "".join(f"<h3>{e(t)}</h3>" + _list([("", w) for w, _ in items], "") for t, items in groups) or \
        '<p class="none">Nothing is waiting for your yes.</p>'
    rows = "".join(f"<tr><td>{e(x['about'])}</td><td>{x['lines']} line{'s' if x['lines'] != 1 else ''}"
                   + (f' <span class="bad">{e(x["trouble"])}</span>' if x.get("trouble") else "")
                   + f"</td><td>{e((x['said'] or '')[:10])}</td></tr>" for x in said)
    bad = [p for p in health["parts"] if p["score"] < p["max"] * 0.9] if health else []
    data = json.dumps({"actions": acts, "searches": SEARCHES}).replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    links = [("Today's brief", brief.name) if brief.exists() else None,
             ("The dashboard", "../dashboard.html") if (kit / "dashboard.html").exists() else None,
             ("Life", "../life.html") if (kit / "life.html").exists() else None,
             ("Where Kit keeps things", "privacy-map.md") if (kit / "briefs/privacy-map.md").exists() else None]
    more = " · ".join(f'<a href="{e(h)}">{e(t)}</a>' for t, h in filter(None, links))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"><title>Kit</title><style>{STYLE}</style></head>
<body><main><h1>{e(f"{today:%A}, {today.day} {today:%B}")}</h1>
<p class="meta">As of <time datetime="{now_.isoformat(timespec="minutes")}">{now_.hour % 12 or 12}:{now_:%M}{'am' if now_.hour < 12 else 'pm'}</time>, readable only by you. {more}</p>
<div class="find"><input id="q" type="search" autocomplete="off" aria-label="Find a command, or type anything to search or add it" placeholder="Find a command, or type anything to search for it (press /)"></div>
<p class="meta">Choosing one copies it, to paste in a terminal or give to Kit. Nothing runs from this page.</p>
<ul id="pal"></ul><noscript><p>The palette needs JavaScript; everything else on the page works without it.</p></noscript>
<div class="cols"><div>
<section><h2>Today</h2>{_list(events, "Nothing on the calendar." if events is not None and "No calendar" not in note else note)}{f'<p class="meta">{e(note)}</p>' if events and note else ''}</section>
<section><h2>Your to-dos</h2>{_list([(d(x), t) for _, t, x in late], "Nothing is late.", "late")}{_list([("Today", t) for _, t, _x in due], "") if due else ""}{_list([(d(x), t) for _, t, x in soon], "") if soon else ""}</section>
<section><h2>Health</h2>{f'<p class="score">{health["score"]}</p><p class="meta">out of 100, {e(health["band"])}</p>' + _list([("", f"{p['name']}: {p['detail']}") for p in bad], "Every part is in good shape.") if health else '<p class="none">No score yet.</p>'}</section>
</div><div>
<section><h2>{f"{n} decision{'s' if n != 1 else ''} waiting" if n else "Decisions"}</h2>{decisions}</section>
<section><h2>Desks</h2>{f'<div class="wrap"><table><tr><th>With something to say</th><th></th><th>Last</th></tr>{rows}</table></div>' if rows else ''}<p class="meta">{quiet} more {'have' if quiet != 1 else 'has'} nothing to say. Turn any on or off in the settings: <code>kit-settings ui</code></p></section>
</div></div></main><div id="said" role="status" aria-live="polite"></div>
<script type="application/json" id="d">{data}</script><script>{SCRIPT}</script></body></html>
"""
