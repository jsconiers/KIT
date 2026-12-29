"""kit_readers: which commands read a closed folder, and whether each may, for `kit-privacy readers` (1.9.12).

The closed folders are the ones kit_closed keeps from texts, chats, and other models (care notes, letters, feedback, money, and the
rest). A command of yours may read some of them: that's its job. This holds each to a list of which, and why.

  table(install)           what shared/data/readers.json says, with your own desks' part (.install/guards.d/*.json, "readers") added:
                           {command: {folder: why}}; the folder "*" is all of them (a backup), and "names" only the
                           names of the files in any of them (a count, or a search that opens none)
  forms(install, all=False)   [[command, word, ...]]: every registered command alone, each form the registry and your allow rules name for
                           it, and with ALL each way the tests have asked it (shared/data/leaves.json)
  listen(install, forms, n)   every form run in throwaway Kits with a page in each closed folder and made-up records on the desks
                           (kit_listen, kit_follow), N at once: {"read": {command: {folder: [the form that did, one file, opened]}},
                           "forms", "heard", "unheard"}. Listing a folder's names counts, with OPENED false
  judge(read, table)       {"undeclared": [[command, folder, form, file]], "unseen": [[command, folder]]}

A command that starts others is answered for by itself, and each it starts by its own name. .install is Kit's own code and settings,
which every command reads, so it isn't counted. What it can't tell: a form it didn't run, and a shell script. Standard library only.
"""
import json
import os
import pathlib

import kit_closed
import kit_commands
import kit_follow
import kit_listen
import kit_permreading

USAGE = "kit-privacy readers [COMMAND | FOLDER | --run [--all]] [--json]"
FOLDERS = tuple(f for f in kit_closed.FOLDERS if f != ".install")
PROBE = kit_permreading.PROBE


def table(install):
    out, bad = {}, []
    files = [pathlib.Path(__file__).resolve().parent / "data" / "readers.json"]
    extra = pathlib.Path(install) / "guards.d"
    files += sorted(extra.glob("*.json")) if extra.is_dir() else []
    for f in files:
        try:
            got = json.loads(f.read_text(encoding="utf-8-sig"))
            rows = got["may"] if f.name == "readers.json" else got.get("readers") or {}
            for name, folders in rows.items():
                for folder, why in folders.items():
                    if folder not in ("*", "names") + FOLDERS or not str(why).strip():
                        raise ValueError(f"{name}: {folder} isn't a closed folder, or has no reason")
                    out.setdefault(name, {})[folder] = str(why)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            bad.append(f"{f.name} can't be used: {e or type(e).__name__}")
    return out, bad


def forms(install, all=False):
    install, out = pathlib.Path(install), []
    reg = kit_commands.load()
    mine, _bad = kit_permreading.yours(install.parent)
    asks = {}
    for e in kit_commands.commands(reg):
        s = kit_commands.session(e)
        asks[e["name"]] = ["", "brief"] + [p for p in (s.get("reads") or []) + (s.get("allow") or []) if isinstance(p, str)]
    own = install / "bin"
    for f in sorted(own.iterdir()) if own.is_dir() else []:
        if f.is_file() and f.name.startswith("kit-") and "." not in f.name:
            asks.setdefault(f.name, ["", "brief", "list"])
    for name, pats in mine.items():
        asks.setdefault(name, [""])
        asks[name] += pats
    if all:
        tables = [pathlib.Path(__file__).resolve().parent / "data" / "leaves.json"] + sorted((install / "leaves.d").glob("*.json"))
        for f in tables:
            try:
                got = json.loads(f.read_text(encoding="utf-8")).get("commands") or {}
            except (OSError, ValueError, AttributeError):
                continue
            for name, e in got.items():
                if name in asks:
                    asks[name] += [w for w in e.get("uses") or {}] + [w + " *" for w in e.get("uses") or {} if w]
    for name in sorted(asks):
        for p in dict.fromkeys(asks[name]):
            words = [PROBE if w == "*" else w for w in p.split()]
            if any("*" in w for w in words):
                continue
            if words not in [w[1:] for w in out if w[0] == name]:
                out.append([name] + words)
    return out


def fill(k, install):
    """Made-up records on the desks, and a page in each closed folder, so a command that looks has something to find."""
    failed = []
    kit_follow._steps(k, kit_follow.table(install)["put"], k.day, failed)
    for f in FOLDERS:
        (k.kit / f).mkdir(parents=True, exist_ok=True)
        # in place: a made-up page in a throwaway Kit
        (k.kit / f / "made-up-page.md").write_text("# A made-up page\n\nNothing in it.\n", encoding="utf-8")
    (k.home / "desk").mkdir()
    # in place: a made-up page in a throwaway Kit
    (k.home / "desk" / PROBE).write_text("A made-up page.\n\nNothing in it.\n", encoding="utf-8")
    return failed


def closed_of(k, hearing):
    """{folder: [a file, whether it was opened]} of the closed folders one program of K read or listed."""
    out = {}
    for opened, paths in ((True, hearing["read"]), (False, hearing["listed"])):
        for p in paths:
            at = kit_closed.inside(p, k.kit)
            for f in FOLDERS if at else ():
                if (at == f or at.startswith(f + "/")) and not at.endswith("/.gitignore"):
                    out.setdefault(f, [at, opened])
    return out


def listen(install, todo, n=6):
    def part(rows):
        got = []
        if not rows:
            return got, []
        with kit_listen.Kit(install) as k:
            failed = fill(k, install)
            for words in rows:
                _c, _o, _e, heard = k.run(words, timeout=60, cwd=k.home / "desk")
                got.append([words, [[h["name"], closed_of(k, h)] for h in heard]])
        return got, failed

    read, heard, unheard, failed = {}, set(), [], []
    for got, bad in kit_listen.many([lambda i=i: part(todo[i::n]) for i in range(n)], n):
        failed = failed or bad
        for words, programs in got:
            if not any(name == words[0] for name, _f in programs):
                unheard.append(" ".join(words))
            for name, folders in programs:
                heard.add(name)
                for f, (at, opened) in folders.items():
                    if not read.setdefault(name, {}).get(f, ["", "", False])[2]:      # the first way of asking, or the first that opened one
                        if opened or f not in read[name]:
                            read[name][f] = [" ".join(words), at, opened]
    return {"read": {a: dict(sorted(read[a].items())) for a in sorted(read)}, "forms": len(todo), "heard": sorted(heard), "unheard": sorted(unheard), "failed": failed}


def judge(read, tab):
    def may(name, f, opened):
        row = tab.get(name, {})
        return "*" in row or f in row or "names" in row and not opened

    bad = [[name, f, *how] for name, folders in sorted(read.items()) for f, how in folders.items() if not may(name, f, how[2])]
    unseen = [[name, f] for name, folders in sorted(tab.items()) for f in folders if f not in ("*", "names") and f not in read.get(name, {})]
    return {"undeclared": bad, "unseen": unseen}


def cmd(argv, install):
    import kit_desk
    argv = list(argv)
    as_json, run, every = kit_desk.flag(argv, "--json"), kit_desk.flag(argv, "--run"), kit_desk.flag(argv, "--all")
    tab, bad = table(install)
    if run:
        kit_desk.done(argv, USAGE)
        kit_listen.nested()
        got = listen(install, forms(install, every), min(8, os.cpu_count() or 2))
        got.update(judge(got["read"], tab), bad=bad)
        if as_json:
            print(json.dumps(got, indent=1))
        else:
            print(f"{got['forms']} ways of asking Kit's commands were run in throwaway Kits, and {len(got['read'])} programs read a closed folder.")
            for name, folders in got["read"].items():
                print(f"  {name}: " + ", ".join(folders))
            print("\nEvery one of them may." if not got["undeclared"] else "\nNobody has said these may:")
            for name, f, form, at, opened in got["undeclared"]:
                print(f"  {name} {'read' if opened else 'listed'} {f}/ ({at}), asked: {form}")
            if got["unheard"]:
                print(f"\n{len(got['unheard'])} couldn't be listened to (a shell script, or it needs a program a throwaway Kit hasn't got): " + ", ".join(got["unheard"][:8]))
        for b in bad:
            print(b)
        return 1 if got["undeclared"] or bad else 0
    want = " ".join(argv).strip("/")
    if every or want and want not in tab and want not in FOLDERS:
        raise kit_desk.Fail(f"{want or '--all'} is neither a command on the list nor a closed folder ({USAGE})")
    rows = [[name, f, why] for name, folders in sorted(tab.items()) for f, why in folders.items() if want in ("", name, f) or f in ("*", "names") and want in FOLDERS]
    if as_json:
        print(json.dumps({"may": rows, "folders": list(FOLDERS), "bad": bad}, indent=1))
        return 1 if bad else 0
    print("The closed folders, and which of Kit's commands may read each:" if not want else f"{want}:")
    for name, f, why in sorted(rows, key=lambda r: (r[1], r[0])):
        print(f"  {'every one of them' if f == '*' else 'the names of files in any' if f == 'names' else f + '/'}  {name}: {why}")
    print("\nkit-privacy readers --run listens to every command in throwaway Kits and says whether any reads more than this.")
    for b in bad:
        print(b)
    return 1 if bad else 0
