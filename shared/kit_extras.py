"""kit_extras: the skills, plugins, and hooks Claude Code loads on this computer (1.9.0), for kit-toolwatch to watch the way it
watches connector tools. A skill is instructions a session follows, and a hook is a command every session runs, so a new
one is worth a look before an unattended run meets it.

  listing(kit, home)   {"@skills": [...], "@hooks": [...]}, each thing {"name", "description", "digest", "class"}

A skill's digest covers every file in its folder, so a changed script counts as a change. Kit's own skills are left out: they
come with Kit's releases. A plugin's skills are named PLUGIN:SKILL, as Claude Code names them, and only plugins that are turned
on count. A hook is named for its event and its command's program; the command itself is never kept, only its digest, since it
can hold a path or a key. Nothing is run. Standard library only.
"""
import hashlib
import json
import os
import pathlib
import re

SKILLS, HOOKS = "@skills", "@hooks"
LABELS = {SKILLS: "Skills", HOOKS: "Hooks"}
SKIP = {".git", "node_modules", "__pycache__", ".in_use"}


def _json(p):
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def folder_digest(folder):
    h = hashlib.sha256()
    for base, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for f in sorted(files):
            if f == ".DS_Store":
                continue
            p = pathlib.Path(base) / f
            h.update(p.relative_to(folder).as_posix().encode() + b"\0")
            try:
                with open(p, "rb") as fh:                     # all of it, in pieces: past 20 MB only a file's size was looked at (1.10.2)
                    for piece in iter(lambda: fh.read(1 << 20), b""):
                        h.update(piece)
            except OSError:
                h.update(b"?")
    return h.hexdigest()[:16]


def _skills_in(root, prefix=""):
    out = {}
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return out
    for d in entries:
        if (d / "SKILL.md").is_file():
            out[prefix + d.name] = d
    return out


def _is_kits(d, name, kit):
    """One of Kit's own skills: a link into Kit's folder, or a copy that's the same as Kit's."""
    try:
        real = d.resolve()
        if kit.resolve() in real.parents:
            return True
    except OSError:
        return False
    return any(o.is_dir() and folder_digest(o) == folder_digest(d)
               for o in (kit / "skills" / name, kit / ".install/kit/skills" / name))


def settings_files(kit, home):
    return [home / ".claude/settings.json", home / ".claude/settings.local.json",
            kit / ".claude/settings.json", kit / ".claude/settings.local.json"]


def plugins(kit, home):
    """{plugin's short name: its folder} for the plugins that are turned on."""
    on = {}
    for f in settings_files(kit, home):
        got = _json(f).get("enabledPlugins")
        if isinstance(got, dict):
            on.update(got)
    out = {}
    for full, installs in (_json(home / ".claude/plugins/installed_plugins.json").get("plugins") or {}).items():
        if not on.get(full):
            continue
        for i in installs if isinstance(installs, list) else [installs]:
            p = pathlib.Path(str((i or {}).get("installPath", ""))) if isinstance(i, dict) else None
            if p and p.is_dir():
                out[full.split("@")[0]] = p
    return out


def _hooks(where, hooks):
    for event, groups in (hooks.items() if isinstance(hooks, dict) else []):
        for g in groups if isinstance(groups, list) else []:
            for h in (g.get("hooks") if isinstance(g, dict) else None) or []:
                if not isinstance(h, dict):
                    continue
                cmd = str(h.get("command") or h.get("url") or h.get("prompt") or "")
                m = re.search(r"([A-Za-z0-9_.-]+)[\"']?(?:\s|$)", cmd.split("/")[-1].split("\\")[-1])
                words = [w.strip("\"'") for w in cmd.split()]
                scripts = [w for w in words if re.search(r"\.(py|sh|js|ts|mjs|cjs|zsh|ps1|rb|cmd)$", w)]
                name = pathlib.PurePosixPath((scripts or [m.group(1) if m else "command"])[0].replace("\\", "/")).name
                dig = hashlib.sha256(json.dumps([event, g.get("matcher"), h], sort_keys=True, default=str).encode())
                for w in scripts:            # the script it runs counts too
                    p = pathlib.Path(os.path.expanduser(os.path.expandvars(w.replace("${CLAUDE_PLUGIN_ROOT}", str(where[1] or "")))))
                    try:
                        dig.update(p.read_bytes())
                    except OSError:
                        pass
                yield f"{where[0]}{event}:{name}", dig.hexdigest()[:16]


def listing(kit, home=None):
    kit, home = pathlib.Path(kit), pathlib.Path(home or pathlib.Path.home())
    found = {**_skills_in(home / ".claude/skills"), **_skills_in(kit / ".claude/skills")}
    skills = [{"name": n, "digest": folder_digest(d), "class": "skill"} for n, d in sorted(found.items())
              if not _is_kits(d, n, kit)]
    hooks = {}

    def add(where, spec):
        for name, dig in _hooks(where, spec):
            k, i = name, 2
            while k in hooks and hooks[k] != dig:
                k, i = f"{name}#{i}", i + 1
            hooks[k] = dig
    for f in settings_files(kit, home):
        add(("", None), _json(f).get("hooks"))
    for plug, root in sorted(plugins(kit, home).items()):
        skills += [{"name": n, "digest": folder_digest(d), "class": "skill"}
                   for n, d in sorted(_skills_in(root / "skills", plug + ":").items())]
        have = {x["name"] for x in skills}
        for p in sorted((root / "commands").glob("*.md")):          # a plugin's commands are called as skills too
            if f"{plug}:{p.stem}" not in have:
                try:
                    dig = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
                except OSError:                                     # a link to nothing, or one that can't be opened: listed as that (1.10)
                    dig = "unreadable"
                skills.append({"name": f"{plug}:{p.stem}", "class": "skill", "digest": dig})
        add((plug + ":", root), _json(root / "hooks/hooks.json").get("hooks"))
    return {SKILLS: skills, HOOKS: [{"name": n, "digest": d, "class": "hook"} for n, d in sorted(hooks.items())]}
