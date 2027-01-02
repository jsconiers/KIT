#!/usr/bin/env python3
"""Build your personal-life dashboard: one private page, ~/Claude/Agents/kit/life.html, readable only by you.

  kit-life                 build the page
  kit-life --open          build it and open it
  kit-life --print         print the panels as text instead (writes nothing)

The work dashboard (dashboard.html) stays work; this page is the rest of your life. Its panels come from your
personal tools' own output, with every [work] line left out:

  To-dos          your open personal to-dos from QUEUE.md: overdue, due today, due in the next 14 days, and how many
                  more
  Coming up       important dates in the next 30 days (kit-dates)
  Keep in touch   who's due a call, a text, or a visit (kit-touch)
  Renewals        what's due to renew (kit-expiry brief)
  Home upkeep     what's due in the next 30 days (kit-upkeep due)
  Books           launches coming and last month's royalties (kit-author)
  Decisions       personal decisions due a look back (kit-decision-journal due --brief personal)
  your own desks  a panel for each hook in this Kit's .install/life.d/ folder: a .py file (run with Python) or another
                  executable, printing JSON {"title": "...", "lines": ["...", ...], "note": "..."} or plain lines (the
                  first is the title). For desks kept on this computer only. A hook gets 60 seconds.

A panel with nothing to show is left out, and the page says which. It's written only to Kit's own folder, readable
only by you; it's never texted, mailed, published, or shared. LIFE_DASHBOARD="on" in Kit's config has the morning
and weekly runs rebuild it (default off).
"""
import html
import json
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kit_daily as kd  # noqa: E402
import kit_queue as kq  # noqa: E402
import kit_save

WORK = "[work]"
OUT = kd.KIT / "life.html"
HOOKS = kd.KIT / ".install/life.d"
e = html.escape
TOOLS = [("Coming up", ["kit-dates", "--days", "30"]), ("Keep in touch", ["kit-touch"]),
         ("Renewals", ["kit-expiry", "brief"]), ("Home upkeep", ["kit-upkeep", "due", "--days", "30"]),
         ("Books", ["kit-author"]), ("Decisions", ["kit-decision-journal", "due", "--brief", "personal"])]
EMPTY = re.compile(r"^(nothing|no (dates|one|renewals|books|decisions|tasks|items)|none)\b|nothing (due|coming)", re.I)


def tool(name):
    for p in (kd.KIT / ".install/shared/bin" / name, HERE / "bin" / name):
        if p.exists():
            return p
    return None


def run(args, timeout=60):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
                           env=dict(os.environ, KIT_DIR=str(kd.KIT), KIT_UNTRUSTED_TAGS="off"))
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired) as ex:
        return 1, f"(couldn't run: {ex})"


def personal_lines(text):
    """The output's lines without [work] ones, blank lines, or "nothing" lines."""
    out = []
    for line in (text or "").splitlines():
        s = line.rstrip()
        if not s.strip() or WORK in s or EMPTY.search(s.strip()):
            continue
        out.append(re.sub(r"^\s*[-*•]\s+", "", s).strip())
    return out


def todos():
    lines = kd.queue_lines()
    owner = kq.owner_section(lines, kq.configured_owner(kd.read(kd.CONFIG)))
    if not owner:
        return None
    t = kd.today()
    groups = {"overdue": [], "today": [], "soon": [], "later": 0}
    for it in kd.items(lines, owner):
        if it["done"] or it["sub"] or WORK in it["line"]:
            continue
        due = kd.due_of(it["line"])
        title = it["title"].replace("**", "")
        if due and due < t:
            groups["overdue"].append((title, due))
        elif due == t:
            groups["today"].append((title, due))
        elif due and (due - t).days <= 14:
            groups["soon"].append((title, due))
        else:
            groups["later"] += 1
    out = [f"Overdue: {x} (due {kd.fmt(d)})" for x, d in sorted(groups["overdue"], key=lambda r: r[1])]
    out += [f"Today: {x}" for x, _ in groups["today"]]
    out += [f"{kd.fmt(d)}: {x}" for x, d in sorted(groups["soon"], key=lambda r: r[1])]
    if groups["later"]:
        out.append(f"{groups['later']} more with no date or later")
    return {"title": "To-dos", "lines": out, "note": "todo adds one; your work items stay on the work dashboard",
            "alert": bool(groups["overdue"])}


def hook_panels():
    out = []
    if not HOOKS.is_dir():
        return out
    for f in sorted(HOOKS.iterdir()):
        if not f.is_file() or f.name.startswith(".") or f.name.endswith(("~", ".md", ".json", ".txt")):
            continue
        if f.suffix == ".py":
            args = [sys.executable, str(f)]
        elif os.name == "nt" and f.suffix.lower() in (".cmd", ".bat"):
            args = [str(f)]
        elif os.name == "nt" and f.suffix.lower() == ".ps1":
            args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(f)]
        elif os.name != "nt" and os.access(f, os.X_OK):
            args = [str(f)]
        else:
            continue
        rc, text = run(args)
        panel = None
        try:
            data = json.loads(text)
            if isinstance(data, dict) and data.get("title"):
                panel = {"title": str(data["title"])[:80],
                         "lines": personal_lines("\n".join(str(x) for x in data.get("lines") or [])),
                         "note": str(data.get("note") or "")[:200], "alert": bool(data.get("alert"))}
        except ValueError:
            lines = [ln for ln in text.splitlines() if ln.strip()]
            if lines:
                panel = {"title": lines[0].strip()[:80], "lines": personal_lines("\n".join(lines[1:])), "note": ""}
        if rc != 0:                                      # said beside whatever it printed first (1.10.2), which used to read as all of it
            failed = f"the hook {f.name} failed (exit {rc})"
            panel = dict(panel, note="; ".join(x for x in (panel["note"], failed) if x)) if panel and panel["lines"] else {"title": f.stem, "lines": [], "note": failed}
        if panel:
            out.append(panel)
    return out


def panels():
    found, empty = [], []
    td = todos()
    if td and td["lines"]:
        found.append(td)
    elif td:
        empty.append("To-dos")
    for title, args in TOOLS:
        p = tool(args[0])
        if not p:
            continue
        rc, text = run([sys.executable, str(p), *args[1:]])
        lines = personal_lines(text) if rc == 0 else []
        if lines:
            found.append({"title": title, "lines": lines[:14], "note": " ".join(args) +
                          (f" ({len(lines) - 14} more)" if len(lines) > 14 else "")})
        elif rc != 0:                                    # as a hook's failure is (1.10): it read as nothing to show
            found.append({"title": title, "lines": [], "note": f"{args[0]} didn't work (exit {rc})"})
        else:
            empty.append(title)
    for p in hook_panels():
        (found if p["lines"] or p.get("note") else empty).append(p if p["lines"] or p.get("note") else p["title"])
    return found, empty


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="refresh" content="600"><title>Life</title>
<style>body{{font:16px/1.5 system-ui,Arial,sans-serif;margin:1.5rem auto;max-width:72rem;padding:0 1rem;color:#222}}
h1{{font-weight:600;margin-bottom:.2rem}}.meta{{color:#666;font-size:.9rem}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(20rem,1fr));gap:1rem;margin-top:1rem}}
section{{background:#f6f4ef;padding:.8rem 1rem 1rem;border-top:4px solid #8a7f68}}section.alert{{border-top-color:#a33}}
h2{{font-size:1.1rem;margin:0 0 .5rem}}ul{{margin:0;padding-left:1.1rem}}li{{margin:.15rem 0}}</style></head><body>
<h1>Life</h1><p class="meta"><time datetime="{iso}">{when}</time>. Your personal side, readable only by you;
work stays on the work dashboard. Rebuild: <code>kit-life</code>.</p>
<div class="grid">{panels}</div>{empty}</body></html>
"""


def page(found, empty):
    blocks = ""
    for p in found:
        items = "".join(f"<li>{e(x)}</li>" for x in p["lines"])
        blocks += (f'<section class="{"alert" if p.get("alert") else ""}"><h2>{e(p["title"])}</h2>'
                   + (f"<ul>{items}</ul>" if items else "")
                   + (f'<p class="meta">{e(p["note"])}</p>' if p.get("note") else "") + "</section>")
    if not found:
        blocks = '<p class="meta">Nothing to show yet.</p>'
    rest = f'<p class="meta">Nothing right now: {e(", ".join(empty))}.</p>' if empty else ""
    now = kd.now()
    return PAGE.format(iso=f"{now:%Y-%m-%dT%H:%M}", when=f"{now:%A %d-%b-%Y, %H:%M}", panels=blocks, empty=rest)


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    if any(a in ("-h", "--help") for a in argv):
        print(__doc__)
        return 0
    found, empty = panels()
    if "--print" in argv:
        for p in found:
            print(p["title"])
            print("\n".join(f"  - {x}" for x in p["lines"]) or "  (see the note)")
            if p.get("note"):
                print(f"  ({p['note']})")
        if empty:
            print(f"Nothing right now: {', '.join(empty)}")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(OUT, page(found, empty), 0o600)
    print(f"Life: {OUT} ({len(found)} panel(s))")
    if "--open" in argv:
        if os.name == "nt":
            os.startfile(str(OUT))  # noqa: S606  (Windows-only)
        else:
            subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(OUT)], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
