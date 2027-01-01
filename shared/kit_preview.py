"""kit_preview: a change to a prompt or a scheduling rule, side by side with what you have now, before it's yours (1.9.0).

  prompt      the day's inputs, copied to a throwaway folder, go through the prompt as it is and as it would be; the model can read
              the copies and nothing else, and writes nothing. diff() says which sections and lines came, went, or changed
  week        a setting tried for some days: each morning the desks that read it run twice in a copy of Kit's records, as you
              have it and as it would be, and both answers are kept. Nothing you see, get by text, or have saved changes

  inputs(kit, *prompts)            the files a prompt names, and the pieces of the brief Kit wrote for it
  mirror(kit, to, changes, skipped)   Kit's records without its confidential folders, for the desks to run in, with CHANGES in the config;
                                   SKIPPED is given each file left out for its size, and why
  readers(key, shared)             the brief's desks that read a setting
  diff(old, new)                   {"only_now", "only_new", "sections", "words"}

Standard library only.
"""
import datetime as dt
import difflib
import html
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import kit_audience
import kit_producers
import kit_save

SHARED = pathlib.Path(__file__).resolve().parent
CONFIG = ".install/shared/morning/config"
NAMED = re.compile(r"(?<![\w/~.-])((?:briefs|memory|letters|times|lessons|preferences|audit|author|content|meetings)/[\w./-]+\w|"
                   r"(?:QUEUE|STATUS|KIT)\.md|[a-z]+\.json)")
CLOSED = tuple(d for d in kit_audience.PROTECTED_FOLDERS if d != "memory/personal")
MAX_FILE, MAX_ALL = 2_000_000, 200_000_000
ASK = """

This is a practice run on copies of today's files, which are in {kit}. Change nothing: write no files, run nothing, and call no
connector, even where the steps above say to. Where a step needs one of those, use what the files already hold and go on. Print
the brief itself, whole, as your answer and nothing else."""


def _mb(n):
    return f"{n / 1_000_000:,.0f} MB"


def left_out(skipped):
    """A line for the files a copy went without, or ""."""
    if not skipped:
        return ""
    return (f"{len(skipped)} file{'s' if len(skipped) != 1 else ''} left out of the copies for size: " + ", ".join(f"{f} ({why})" for f, why in skipped[:3]) + (f", and {len(skipped) - 3} more" if len(skipped) > 3 else ""))


def inputs(kit, *prompts, skipped=None):
    kit = pathlib.Path(kit)
    found = {"KIT.md", "QUEUE.md", "STATUS.md"}
    for t in prompts:
        found |= {m.group(1) for m in NAMED.finditer(t)}
    b = kit / "briefs"
    if b.is_dir():
        found |= {f"briefs/{p.name}" for p in b.glob("*.txt")}
    out = []
    for rel in sorted(found):
        p = kit / rel
        if p.is_file() and not p.is_symlink() and not any(rel == d or rel.startswith(d + "/") for d in kit_audience.closed_to(CLOSED, kit) if d != ".install"):
            if p.stat().st_size <= MAX_FILE:
                out.append(rel)
            elif skipped is not None:
                skipped.append((rel, f"{_mb(p.stat().st_size)}, and {_mb(MAX_FILE)} is the most for one"))
    return out


def ready(prompt, kit, copy, owner):
    """The prompt as the runner would give it, pointed at the copy."""
    text = prompt.replace("{{OWNER}}", owner or "the owner")
    for form in ("~/Claude/Agents/kit", "$HOME/Claude/Agents/kit", str(kit)):
        text = text.replace(form, str(copy))
    return text + ASK.format(kit=copy)


def tokens(*texts):
    return sum(len(t) for t in texts) // 4


def sections(md):
    out, name = {}, "(top)"
    for ln in md.splitlines():
        m = kit_audience.HEADING.match(ln)
        if m:
            name = m.group(2)
            out.setdefault(name, [])
        elif ln.strip():
            out.setdefault(name, []).append(re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", ln).strip())
    return out


def diff(old, new):
    a, b = sections(old), sections(new)
    rows = []
    for name in list(a) + [n for n in b if n not in a]:
        x, y = a.get(name, []), b.get(name, [])
        gone, came = [], []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
            if op != "equal":
                gone += x[i1:i2]
                came += y[j1:j2]
        rows.append({"section": name, "in": "both" if name in a and name in b else "now" if name in a else "new",
                     "gone": gone, "came": came})
    return {"sections": rows, "words": [len(old.split()), len(new.split())],
            "only_now": [n for n in a if n not in b], "only_new": [n for n in b if n not in a]}


def summary(d):
    out = [f"{d['words'][0]} words now, {d['words'][1]} with the change."]
    if d["only_now"]:
        out.append("Sections that would go: " + ", ".join(d["only_now"]))
    if d["only_new"]:
        out.append("Sections that would come: " + ", ".join(d["only_new"]))
    moved = [f"{r['section']} (-{len(r['gone'])} +{len(r['came'])})" for r in d["sections"] if r["in"] == "both" and (r["gone"] or r["came"])]
    if moved:
        out.append("Sections with other lines: " + ", ".join(moved))
    if len(out) == 1 and not any(r["gone"] or r["came"] for r in d["sections"]):
        out.append("The two are the same, line for line.")
    return out


def page(title, note, pairs):
    """Two columns, now and with the change, a row to a section; a line only one side has is marked."""
    e = html.escape

    def cell(lines, marked, sign):
        return "<ul>" + "".join(f"<li><mark><b>{sign}</b> {e(x)}</mark></li>" if x in marked else f"<li>{e(x)}</li>" for x in lines) + "</ul>" \
            if lines else '<p class="none">Nothing.</p>'
    body = ""
    for head, old, new in pairs:
        a, b, d = sections(old), sections(new), diff(old, new)
        body += f"<h2>{e(head)}</h2><p>{' '.join(e(x) for x in summary(d))}</p><table><tr><th>Now</th><th>With the change</th></tr>"
        for r in d["sections"]:
            n = r["section"]
            body += (f'<tr><td><h3>{e(n)}</h3>{cell(a.get(n), r["gone"], "−")}</td><td><h3>{e(n)}</h3>'
                     f'{cell(b.get(n), r["came"], "+")}</td></tr>')
        body += "</table>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>{e(title)}</title><style>
:root{{color-scheme:light dark;--mark:#fde8c8;--line:#bbb}}@media(prefers-color-scheme:dark){{:root{{--mark:#5a3f14;--line:#555}}}}
body{{font:16px/1.5 system-ui,sans-serif;max-width:80rem;margin:1.5rem auto;padding:0 1rem}}table{{width:100%;border-collapse:collapse;table-layout:fixed}}
td,th{{vertical-align:top;text-align:left;border-top:1px solid var(--line);padding:.5rem 1rem .5rem 0;overflow-wrap:anywhere}}h3{{font-size:1rem;margin:0 0 .3rem}}ul{{margin:0;padding-left:1.1rem}}mark{{background:var(--mark);color:inherit}}.none{{opacity:.7;margin:0}}
</style></head><body><h1>{e(title)}</h1><p>{e(note)}</p>{body}</body></html>
"""


# ---- a week with a scheduling rule ------------------------------------------------------------------------------------
def set_config(text, changes):
    for k, v in changes.items():
        line = f'{k}="{v}"'
        text, n = re.subn(rf"(?m)^\s*{re.escape(k)}=.*$", lambda _m: line, text)
        if not n:
            text = text.rstrip("\n") + "\n" + line + "\n"
    return text


def mirror(kit, to, changes=None, skipped=None):
    skipped = [] if skipped is None else skipped
    kit, to = pathlib.Path(kit), pathlib.Path(to)
    size, shut = 0, kit_audience.closed_to(CLOSED, kit)
    for base, dirs, files in os.walk(kit):
        rel = pathlib.Path(base).relative_to(kit)
        r = rel.as_posix()
        dirs[:] = [d for d in dirs if d not in (".git", "library", "node_modules", "__pycache__") and not (r == "." and d == ".install")
                   and not any((rel / d).as_posix() == c for c in shut)]
        for f in files:
            p = pathlib.Path(base) / f
            if p.is_symlink() or f == ".DS_Store":
                continue
            try:
                n = p.stat().st_size
                if n > MAX_FILE or size + n > MAX_ALL:    # 1.10: only what's copied counts toward the whole
                    skipped.append(((rel / f).as_posix(), f"{_mb(n)}, and {_mb(MAX_FILE)} is the most for one" if n > MAX_FILE else f"the copy already holds {_mb(size)}"))
                    continue
                (to / rel).mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, to / rel / f)
                size += n
            except FileNotFoundError:
                continue                                  # another command took it away meanwhile
    for sub in ("cache", "state", "actions"):
        if (kit / ".install" / sub).is_dir():
            shutil.copytree(kit / ".install" / sub, to / ".install" / sub, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("*.db", "*.lock", "trials"))
    cfg = to / CONFIG
    cfg.parent.mkdir(parents=True, exist_ok=True)
    text = (kit / CONFIG).read_text(encoding="utf-8") if (kit / CONFIG).exists() else ""
    kit_save.text(cfg, set_config(text, changes or {}))
    return to


def readers(key, shared=None):
    import kit_needs
    out = []
    with kit_needs.still():
        for p in kit_producers.PRODUCERS:
            if not p.run[0].startswith("kit-") or p.name in ("trials", "canaries", "retire"):
                continue
            got = kit_needs.needs(p.run[0], pathlib.Path(shared or SHARED))
            if got and key in got["settings"]:
                out.append(p.name)
    return out


STOPPED = re.compile(r"\(it (?:stopped: exit -?\d+|didn't run: \w+)\)")


def both_stopped(a, b):
    """Whether two answers are only that the desk failed, both times: nothing was compared (1.10)."""
    return bool(STOPPED.fullmatch(a or "") and STOPPED.fullmatch(b or ""))


def ask_desks(names, box, mode="morning", shared=None):
    """{desk: what it says} in a mirror, for the desks named."""
    value, out = kit_producers.reader(box), {}
    env = {k: v for k, v in os.environ.items() if k not in ("KIT_HOME",)}
    env.update(KIT_DIR=str(box), PYTHONIOENCODING="utf-8", UNDO="off", KIT_PREVIEW="1")
    for n in names:
        p = kit_producers.BY_NAME[n]
        if not kit_producers.is_on(p, value):
            out[n] = ""
            continue
        run = [a for a in kit_producers.command(p, mode if mode in p.modes else p.modes[0], True, value) if a not in ("--save", "--todos")]
        try:
            r = subprocess.run([sys.executable, str(pathlib.Path(shared or SHARED) / "bin" / run[0]), *run[1:]], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=kit_producers.seconds(p, value), env=env, cwd=str(box))
            out[n] = r.stdout.strip().replace(str(box), "~/Claude/Agents/kit") if r.returncode == 0 or p.keep and r.stdout.strip() else f"(it stopped: exit {r.returncode})"
        except (OSError, subprocess.SubprocessError) as e:
            out[n] = f"(it didn't run: {type(e).__name__})"
    return out


def days_left(trial, today):
    return (dt.date.fromisoformat(trial["until"]) - today).days


def load_days(folder):
    out = []
    for p in sorted(pathlib.Path(folder).glob("20*.json")) if pathlib.Path(folder).is_dir() else []:
        try:
            out.append((p.stem, json.loads(p.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    return out
