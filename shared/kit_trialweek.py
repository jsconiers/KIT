"""kit_trialweek: another version of Kit beside this one for a week, for `kit-preview version` (1.9.13).

Each morning, after the real brief is out, both versions are asked for the brief's sections from the same records: each in a throwaway
copy of them (kit_preview.mirror: Kit's confidential folders aren't in it), with its own code, one after the other. The records are copied
once and every run gets its own copy of that (1.10), so one that changes meanwhile isn't a difference. Both are asked again so the two answers are a fair pair: the brief you got had been written some minutes before, by a model.

  check(folder)              why FOLDER can't be tried, or "": it isn't a Kit release, or its sections can't be asked one by one
  hold(folder, to)           its code, copied into TO: the only place this keeps it. Nothing is installed
  ask(kit, shared, seconds, ...)     {"said": {section: words}, "stopped": {section: "exit 1"}, "about": {section: what it is}, "not": {section: why}} from the
                             version whose shared folder is SHARED
  day(kit, trial, seconds)   today's comparison, as it's kept: {"differ": {section: [now, new]}, "same": [...], "not": {section: why}, "about", "took",
                             "left_out"}. On a Monday the weekly review's sections are "NAME (weekly)", beside the morning's own
  days(folder), tally(days)  what's been kept, and how often each section differed

What holds it: both sides run as kit-try's commands do (kit_try.ready): they write in the throwaway folder and nowhere else, reach no
network, start nothing but Kit's own Python, and so send nothing, deliver nothing, and ask no model. A side that runs out of time is
stopped, and what it hadn't said is left out of the comparison. What it can't show: a section from a confidential folder, one that
needs the network or your mail or calendar, your own brief hooks, and what a model would have made of it all.

Run as a program (by ask) it's the part that asks one version's sections. Standard library only; nothing of Kit's is loaded before SHARED is.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time

BRIEF = "(the brief with no model)"
SELF = ("trials",)                                        # this very thing
SKIP = {".git", "tests", "node_modules", "__pycache__", "docs", "logs"}


def version_of(folder):
    try:
        v = (pathlib.Path(folder) / "VERSION").read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeDecodeError):
        return ""
    return v if re.fullmatch(r"[\w.+-]{1,40}", v) else ""


def check(folder):
    folder = pathlib.Path(folder)
    if not folder.is_dir():
        return f"there's no folder {folder}"
    if not version_of(folder):
        return f"{folder} isn't a Kit release: it has no VERSION that reads"
    for f in ("shared/bin", "shared/kit_producers.py", "shared/kit_runconfig.py"):
        if not (folder / f).exists():
            return f"Kit {version_of(folder)} can't be asked for its sections one by one (no {f}), so there'd be nothing to compare"
    return ""


def hold(folder, to):
    """The code a trial needs (shared/, VERSION and the small tables beside them), copied: a clone can move on, and a zip can go."""
    import shutil
    folder, to = pathlib.Path(folder), pathlib.Path(to)
    to.mkdir(parents=True, mode=0o700)
    (to / ".gitignore").write_text("*\n", encoding="utf-8")      # in place: a new folder of this trial's own
    for e in sorted(folder.iterdir()):
        if e.is_symlink() or e.name in SKIP or e.name.startswith("."):
            continue
        if e.name == "shared" and e.is_dir():
            shutil.copytree(e, to / e.name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "config", "models.env", "node_modules", ".git"), symlinks=True)
        elif e.is_file() and e.stat().st_size < 1_000_000 and (e.name == "VERSION" or e.suffix == ".json" and e.name not in ("privacy.json", "manifest.json", "VERSION.json")):
            shutil.copy2(e, to / e.name)


def ask(kit, install, seconds, mode, day):
    import shutil
    import tempfile

    import kit_preview as kp
    import kit_try
    install = pathlib.Path(install)
    kit_try.sweep()                                       # a copy left by a run that was stopped
    root = pathlib.Path(os.path.realpath(tempfile.mkdtemp(prefix=f"{kit_try.PRE}{os.getpid()}-")))
    p = None
    try:
        os.chmod(root, 0o700)
        box = kp.mirror(kit, root / "kit")
        shutil.copytree(install / "shared", box / ".install/shared", dirs_exist_ok=True, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "config", "node_modules"))
        for f in install.glob("*.json"):
            if f.name not in ("privacy.json", "manifest.json"):
                shutil.copy2(f, box / ".install" / f.name)
        for f in ("VERSION",):
            if (install / f).is_file():
                shutil.copy2(install / f, box / ".install" / f)
        env = kit_try.ready(root, box)
        env.update(KIT_PREVIEW="1", KIT_MODEL_OFF="1", KIT_TODAY=day)
        out = root / "said.json"
        # this file, from the copy of the code, so that it's one of the held Kit's own programs
        shutil.copy2(__file__, box / ".install/kit_trialweek_ask.py")
        p = subprocess.Popen([sys.executable, str(box / ".install/kit_trialweek_ask.py"), str(box), mode, day, str(seconds), str(out)], env=env, cwd=str(box),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            err = p.communicate(timeout=seconds + 5)[1]
        except subprocess.TimeoutExpired:
            p.kill()
            err = p.communicate()[1]
        try:
            got = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            last = (err or b"").decode("utf-8", "replace").strip().splitlines()[-1:]
            return {"said": {}, "stopped": {}, "about": {}, "not": {"(all of it)": "it couldn't be asked" + (f": {last[0][:160]}" if last else "")}}
        for k, v in got["said"].items():
            got["said"][k] = v.replace(str(box), "~/Claude/Agents/kit").replace(str(root), "(the copy)")
        return got
    finally:
        if p is not None and p.poll() is None:
            p.kill()
            p.wait()
        kit_try._away(root)


def day(kit, install, trial, code, seconds, today):
    """Today's two answers, compared. INSTALL is what's installed, CODE the held version's."""
    import tempfile

    import kit_preview as kp
    import kit_try
    out = {"differ": {}, "same": [], "not": {}, "about": {}, "took": [0, 0], "left_out": ""}
    modes = ("morning", "weekly") if today.isoweekday() == 1 else ("morning",)
    names, big, lost = ("what's installed", f"Kit {trial['version']}"), [], {}
    root = pathlib.Path(os.path.realpath(tempfile.mkdtemp(prefix=f"{kit_try.PRE}{os.getpid()}-")))
    try:
        os.chmod(root, 0o700)
        still = kp.mirror(kit, root / "kit", skipped=big)
        out["left_out"] = kp.left_out(big)
        for m in modes:
            sides = []
            for i, at in enumerate((install, code)):
                began = time.monotonic()
                sides.append(ask(still, at, max(10, seconds // 2 // len(modes)), m, today.isoformat()))
                out["took"][i] = round(out["took"][i] + time.monotonic() - began, 1)
            gone = next((i for i, s in enumerate(sides) if "(all of it)" in s["not"]), None)
            if gone is None:
                _set(out, *sides, " (weekly)" if m == "weekly" else "")
            else:                                         # one side said nothing at all: that's no difference between two briefs
                lost[m] = names[gone] + ": " + sides[gone]["not"]["(all of it)"]
    finally:
        kit_try._away(root)
    if len(lost) == len(modes):
        out["not"] = {"(all of it)": lost[modes[0]]}
    for m, why in lost.items() if len(lost) < len(modes) else ():
        out["not"][f"(the {m} part)"] = why
        out["about"][f"(the {m} part)"] = "Every section of the weekly review" if m == "weekly" else "Every section of the morning brief"
    return out


def _set(out, now, new, mark):
    """One run's two answers, set side by side in OUT. A section that failed says nothing to compare: failed on both sides, it's no match (1.10)."""
    about = {**new["about"], **now["about"]}
    for n in sorted(about):
        key = n + mark
        out["about"][key] = about[n] + (", in the weekly review" if mark else "")
        ends = [s.get("stopped", {}).get(n) for s in (now, new)]
        why = now["not"].get(n) or new["not"].get(n) or (f"it stopped on both sides ({' and '.join(dict.fromkeys(ends))})" if all(ends) else "")
        if why:
            out["not"][key] = why
            continue
        a, b = (f"(it stopped: {end})" if end else s["said"].get(n, "") for end, s in zip(ends, (now, new)))
        if a == b:
            out["same"].append(key)
        else:
            out["differ"][key] = [a, b]


def days(folder):
    out = []
    for p in sorted(pathlib.Path(folder).glob("20*.json")) if pathlib.Path(folder).is_dir() else []:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d["differ"], dict) and isinstance(d["same"], list) and isinstance(d["not"], dict):
                out.append((p.stem, d))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def tally(got):
    """({section: on how many days it differed}, {section: on how many it couldn't be compared}, {section: what it is})"""
    differ, no, about = {}, {}, {}
    for _d, x in got:
        about.update(x.get("about") or {})
        for n in x["differ"]:
            differ[n] = differ.get(n, 0) + 1
        for n in x["not"]:
            no[n] = no.get(n, 0) + 1
    return differ, no, about


# ---- the held part: one version's sections, from inside a copy ---------------------------------------------------------
def _sections(box, mode, day, seconds, to):
    import datetime as dt
    end = time.monotonic() + seconds - 3
    shared = pathlib.Path(box) / ".install" / "shared"
    sys.path.insert(0, str(shared))
    import kit_producers as kp                            # that version's own list, and its own way of asking
    value, today = kp.reader(pathlib.Path(box)), dt.date.fromisoformat(day)
    out = {"said": {}, "stopped": {}, "about": {}, "not": {}}
    todo = [(BRIEF, "The brief as Kit writes it with no model", ["kit-degraded", "--reason", "a trial", "--print", "--no-calendar", "--no-local"], 120, False)] if mode == "morning" else []
    for p in kp.PRODUCERS:
        if p.name in SELF or not kp.due(p, mode, today, value, pathlib.Path(box)):
            continue
        run = [a for a in kp.command(p, mode, True, value) if a not in ("--save", "--todos")]
        todo.append((p.name, p.about, run, kp.seconds(p, value), p.keep))

    def keep():
        tmp = to + ".part"
        with open(tmp, "w", encoding="utf-8") as f:       # in place: in the throwaway folder
            json.dump(out, f)
        os.replace(tmp, to)
    for name, about, _run, _s, _k in todo:
        out["about"][name], out["not"][name] = about, "there was no time left for it"
    keep()
    for name, _about, run, most, stays in todo:
        left = end - time.monotonic()
        if left <= 1:
            break
        tool = shared / "bin" / run[0] if (shared / "bin" / run[0]).is_file() else shared / run[0]
        try:
            r = subprocess.run([sys.executable, str(tool), *run[1:]], capture_output=True, encoding="utf-8", errors="replace", timeout=min(most, left), cwd=box, stdin=subprocess.DEVNULL)
            if r.returncode == 0 or stays and r.stdout.strip():
                out["said"][name] = r.stdout.strip()
            else:
                out["stopped"][name] = f"exit {r.returncode}"
            del out["not"][name]
        except subprocess.TimeoutExpired:
            out["not"][name] = "it took too long"
        except (OSError, subprocess.SubprocessError) as e:
            out["not"][name] = f"it didn't run ({type(e).__name__})"
        keep()


if __name__ == "__main__":
    _sections(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5])
