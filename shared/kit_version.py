"""kit_version: Kit's version stamp, install history, and release notes after an update.

The package carries its version in VERSION at the repo root (semver). Each install records it in
~/Claude/Agents/kit/.install/VERSION.json with the package's git commit, the date, what was
installed before, and a short history. When the version or commit changes, the installer writes
briefs/kit-release-notes.md for the next morning brief to summarize once. Once a morning brief with its
"What changed in Kit" section has gone, notes_shown() keeps them as kit-release-notes-DATE.md and marks the file
shown (1.8.41: the run's model did this before, and an unattended run may not copy files in briefs/, so the same
notes came back every morning).
"""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import kit_save

HISTORY_KEEP = 200                 # 20 was two weeks of releases, and a morning older than that lost its version (1.10.1)


def package_version(repo):
    p = Path(repo) / "VERSION"
    try:
        v = p.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"
    return v or "unknown"


def git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


COMMIT_RX = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def release_marker(repo):
    """The note kit-update leaves in a release it keeps (.install/releases/<version>-<commit>/), or {}."""
    try:
        m = json.loads((Path(repo) / ".kit-release.json").read_text(encoding="utf-8"))
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def package_commit(repo):
    """The package's git commit. For a package that isn't a git clone (a release zip), the commit
    kit-update read from the zip's comment: passed in KIT_PACKAGE_COMMIT, or in the note it keeps with
    the release; else "unknown"."""
    if not (Path(repo) / ".git").exists():
        for given in (os.environ.get("KIT_PACKAGE_COMMIT", ""), release_marker(repo).get("commit") or ""):
            given = given.strip().lower()
            if COMMIT_RX.fullmatch(given):
                return given
        return "unknown"
    return git(repo, "rev-parse", "HEAD") or "unknown"


def load(install_dir):
    p = Path(install_dir) / "VERSION.json"
    try:
        v = json.loads(p.read_text(encoding="utf-8-sig"))
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def inventory(install_dir):
    """Agent and command names in an install (or package) tree, for the before/after diff."""
    base = Path(install_dir)
    agents = sorted(p.stem for p in (base / "kit/agents").glob("*.md")) if (base / "kit/agents").is_dir() else []
    tools = sorted(p.name for p in (base / "shared/bin").iterdir()
                   if p.is_file() and not p.name.startswith((".", "_"))) if (base / "shared/bin").is_dir() else []
    return {"agents": agents, "commands": tools}


def _entry(v):
    """An install's version, commit, and date for previous and history, with where it came from when
    kit-update recorded that (a zip)."""
    out = {k: v.get(k) for k in ("version", "commit", "installed")}
    if v.get("source"):
        out["source"] = v["source"]
    return out


def record(repo, install_dir, now=None):
    """Write VERSION.json. Returns (previous, current); previous is {} on a first install."""
    install_dir = Path(install_dir)
    prev, old = load(install_dir), install_dir / "VERSION.json"
    if not prev and old.exists() and old.stat().st_size:          # damaged: kept beside the new one, which starts its history again (1.10.1)
        aside = install_dir / f"VERSION.json.damaged-{(now or datetime.datetime.now()):%Y%m%d-%H%M%S}"
        os.replace(str(old), str(aside))
        print(f"kit-version: the record of installed versions couldn't be read, so its history starts again; the old one is kept as {aside.name}", file=sys.stderr)
    now = now or datetime.datetime.now()
    version, commit = package_version(repo), package_commit(repo)
    marker = release_marker(repo) if not (Path(repo) / ".git").exists() else {}
    carried = (commit == "unknown" and prev.get("version") == version and not marker
               and not os.environ.get("KIT_PACKAGE_COMMIT"))
    if carried:
        commit = prev.get("commit") or "unknown"   # a rerun from the installed copy, which isn't a repo
    cur = {
        "version": version,
        "commit": commit,
        "installed": now.strftime("%Y-%m-%d %H:%M"),
        "previous": _entry(prev) if prev else None,
    }
    if marker:                                     # a release kit-update kept from a zip
        cur["source"] = {"type": "zip", "file": marker.get("file"), "sha256": marker.get("sha256"),
                         "commit": marker.get("commit"), "release": str(repo)}
    elif carried and prev.get("source"):
        cur["source"] = prev["source"]             # a rerun from the installed copy of a zip install
    history = list(prev.get("history", []))
    if prev:
        history.append(_entry(prev))
    cur["history"] = history[-HISTORY_KEEP:]
    install_dir.mkdir(parents=True, exist_ok=True)
    kit_save.text(install_dir / "VERSION.json", json.dumps(cur, indent=2) + "\n")
    return prev, cur


def changed(prev, cur):
    if not prev:
        return False
    return prev.get("version") != cur.get("version") or prev.get("commit") != cur.get("commit")


def _vkey(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def changelog_between(repo, old, new):
    """CHANGELOG.md sections for versions after `old` up to and including `new`."""
    p = Path(repo) / "CHANGELOG.md"
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        return []
    out, keep = [], False
    for line in text.splitlines():
        m = re.match(r"^## \[?([^\]\s]+)\]?", line)
        if m:
            ver = m.group(1)
            keep = ver.lower() != "unreleased" and _vkey(old) < _vkey(ver) <= _vkey(new)
        if keep:
            out.append(line)
    return out


def release_notes(repo, prev, cur, before, after):
    """Markdown release notes for an update from `prev` to `cur`."""
    short = lambda c: (c or "unknown")[:7]
    lines = ["# What changed in Kit",
             "",
             f"Updated {cur['installed']}: {prev.get('version')} ({short(prev.get('commit'))}) to "
             f"{cur['version']} ({short(cur['commit'])}).",
             ""]
    sections = changelog_between(repo, prev.get("version"), cur["version"]) \
        if prev.get("version") != cur["version"] else []
    if sections:
        lines += sections + [""]
    else:
        subjects = None
        if prev.get("commit") not in (None, "unknown") and cur["commit"] != "unknown":
            subjects = git(repo, "log", "--format=- %s", f"{prev['commit']}..{cur['commit']}")
        lines += ["## Changes", ""]
        lines += [subjects] if subjects else ["- No change list is available for this update."]
        lines.append("")
    for kind, label in (("agents", "agents"), ("commands", "commands")):
        added = sorted(set(after[kind]) - set(before[kind]))
        gone = sorted(set(before[kind]) - set(after[kind]))
        if added:
            lines.append(f"New {label}: " + ", ".join(f"`{a}`" for a in added))
        if gone:
            lines.append(f"Removed {label}: " + ", ".join(f"`{a}`" for a in gone))
    lines += permission_lines(cur)
    # 1.9.10: an install touches nothing in your settings, so what a release has for them is offered, here, where an update is read.
    lines += ["", "For your settings: `kit-permissions offer` shows the ask rules and reading forms this release has that yours don't, and adds only the ones you choose."]
    return "\n".join(lines).rstrip() + "\n"


def permission_lines(cur, kit_dir=None):
    """The install's own record of what it did to Claude Code's rules (1.8.29, .install/state/permission-changes.json),
    when it's this version's: the rules added, retired, and left out, and the tools the new-tool alarm still holds."""
    kit_dir = Path(kit_dir) if kit_dir else Path.home() / "Claude/Agents/kit"
    try:
        rec = json.loads((kit_dir / ".install/state/permission-changes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(rec, dict) or (rec.get("version") and rec.get("version") != cur.get("version")):
        return []
    out = ["", "## Claude Code's rules", ""]
    if rec.get("added"):
        out.append("Added: " + ", ".join(f"`{r}`" for r in rec["added"]))
    if rec.get("retired"):
        out.append("Retired: " + ", ".join(f"`{r}`" for r in rec["retired"]))
    if rec.get("left_out"):
        out.append("Left out (your allow list has them): " + ", ".join(f"`{r}`" for r in rec["left_out"]))
    out.append(f"Kept as they were: {rec.get('kept', 0)}")
    if rec.get("held"):
        out.append("Still held from unattended runs by the new-tool alarm: " + ", ".join(f"`{r}`" for r in rec["held"])
                   + " (kit-toolwatch approve SERVER TOOL --yes)")
    return out


SHOWN = "Shown in the brief for "
NOTES_SECTION = re.compile(r"(?im)^#{1,4}\s+What changed in Kit\b")


def notes_shown(kit_dir, brief, day):
    """After a morning brief went: when the release notes are waiting and the brief has its "What changed in Kit"
    section, keep them as briefs/kit-release-notes-DAY.md (beside the earlier ones) and leave one line in their place,
    "Shown in the brief for DAY.", so they appear once. Returns (what happened, the dated copy or None)."""
    briefs = Path(kit_dir) / "briefs"
    p = briefs / "kit-release-notes.md"
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        return "no release notes waiting", None
    if not text.strip() or text.startswith("Shown in the brief"):
        return "no release notes waiting", None
    try:
        shown_in = Path(brief).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return f"no brief at {brief}; the notes wait for the next one", None
    if not NOTES_SECTION.search(shown_in):
        return "the brief has no \"What changed in Kit\" section; the notes wait for the next one", None
    copy = briefs / f"kit-release-notes-{day}.md"
    n = 2
    while copy.exists():                      # a second update the same day keeps the first day's copy
        copy = briefs / f"kit-release-notes-{day}-{n}.md"
        n += 1
    kit_save.text(copy, text)
    kit_save.text(p, f"{SHOWN}{day}.\n")
    return "marked shown", copy


def write_release_notes(kit_dir, repo, prev, cur, before, after):
    """Write briefs/kit-release-notes.md when the version or commit changed. Returns the path or None."""
    if not changed(prev, cur):
        return None
    briefs = Path(kit_dir) / "briefs"
    briefs.mkdir(parents=True, exist_ok=True)
    p = briefs / "kit-release-notes.md"
    kit_save.text(p, release_notes(repo, prev, cur, before, after))
    return p
