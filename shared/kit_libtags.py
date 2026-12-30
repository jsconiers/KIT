"""kit_libtags: kit-library's commands for collections and tags: collections, add, remove, about, tag, untag, rule, rules, unrule, exclude, include,
define, tags (1.9.13; moved out of kit-library, word for word). They change library/collections.json and the catalog, never a document.
"""
import json
import os
import re

import kit_libbase as base
import kit_libcatalog as catalog
import kit_libconf as conf
from kit_args import flag


def maybe_retag(cfg):
    if base.DB.exists():
        db = catalog.connect()
        n = catalog.retag(db, cfg)
        db.commit()
        db.close()
        return n
    return 0


def cmd_collections(argv):
    as_json = flag(argv, "--json")
    cfg = conf.load_config()
    counts = {}
    if base.DB.exists():
        db = catalog.connect()
        counts = dict(db.execute("SELECT collection, COUNT(*) FROM docs GROUP BY collection").fetchall())
        db.close()
    if as_json:
        print(json.dumps([dict(c, documents=counts.get(c["name"], 0)) for c in cfg["collections"]], indent=2))
        return 0
    if not cfg["collections"]:
        print("No collections yet. Add one: kit-library add sermons ~/Documents/Sermons --tag sermon")
    for c in cfg["collections"]:
        print(f"{c['name']}: {c.get('label')} ({counts.get(c['name'], 0):,} documents)")
        if c.get("about"):
            print(f"  About: {c['about']}")
        for f in c["folders"]:
            print(f"  Folder: {base.tilde(base.expand(f))}")
        extras = (["scripture passages indexed"] if c.get("scripture") else []) + (["pictures"] if c.get("images") else [])
        if c.get("tags") or extras:
            print(f"  Tags: {', '.join(c.get('tags', [])) or 'none'}" + (f" · {', '.join(extras)}" if extras else ""))
        for n, r in enumerate(c.get("rules", []), 1):
            print(f"  Rule {n}: {r['match']!r} -> {', '.join(r['tags'])}")
        if c.get("exclude"):
            print(f"  Left out: {', '.join(repr(x) for x in c['exclude'])}")
    return 0


def cmd_add(argv):
    label, about, tags = base.opt(argv, "--label"), base.opt(argv, "--about"), base.opt(argv, "--tag")
    scripture, images = flag(argv, "--scripture"), flag(argv, "--images")
    if len(argv) != 2:
        raise base.Fail('kit-library add NAME FOLDER [--label "Sermons"] [--about "..."] [--tag sermon]')
    name, folder = base.slug(argv[0]), base.expand(argv[1])
    if not name:
        raise base.Fail("NAME needs letters or digits")
    try:
        if not folder.is_dir():
            raise base.Fail(f"no such folder: {argv[1]}")
    except PermissionError:
        pass                                     # macOS privacy: index will go through KitLibrary.app
    cfg = conf.load_config()
    store_as = base.tilde(folder.resolve())
    c = next((x for x in cfg["collections"] if x["name"] == name), None)
    if c is None:
        c = {"name": name, "label": label or argv[0].replace("-", " ").title(), "about": about or "",
             "folders": [], "tags": [], "rules": [], "exclude": []}
        cfg["collections"].append(c)
        what = "Added collection"
    else:
        what = "Updated collection"
        if label:
            c["label"] = label
        if about:
            c["about"] = about
    if store_as not in c["folders"]:
        c["folders"].append(store_as)
    for t in (tags or "").split(","):
        if base.slug(t) and base.slug(t) not in c["tags"]:
            c["tags"].append(base.slug(t))
    if scripture:
        c["scripture"] = True
    if images:
        c["images"] = True
    conf.save_config(cfg)
    print(f"{what} {name} ({c['label']}): {', '.join(c['folders'])}. Run kit-library index {name} to catalog it.")
    return 0


def cmd_remove(argv):
    if not argv:
        raise base.Fail("kit-library remove NAME [FOLDER]")
    cfg = conf.load_config()
    c = conf.collection(cfg, argv[0])
    if len(argv) > 1:
        target = str(base.expand(argv[1]).resolve())
        before = len(c["folders"])
        c["folders"] = [f for f in c["folders"] if str(base.expand(f).resolve()) != target]
        if len(c["folders"]) == before:
            raise base.Fail(f"{argv[1]} isn't one of {c['name']}'s folders")
        what = f"Removed {base.tilde(target)} from {c['name']}"
    else:
        cfg["collections"].remove(c)
        what = f"Removed collection {c['name']}"
    conf.save_config(cfg)
    if base.DB.exists():
        db = catalog.connect()
        stale = [i for i, p in db.execute("SELECT id, path FROM docs WHERE collection=?", (c["name"],))
                 if conf.owner(cfg, p)[0] is None or (len(argv) == 1)]
        catalog.forget(db, stale)
        db.commit()
        db.close()
    print(f"{what}; the files themselves are untouched.")
    return 0


def cmd_about(argv):
    if len(argv) < 2:
        raise base.Fail('kit-library about NAME "what it holds"')
    cfg = conf.load_config()
    c = conf.collection(cfg, argv[0])
    c["about"] = " ".join(argv[1:])
    conf.save_config(cfg)
    print(f"{c['name']}: {c['about']}")
    return 0


def split_tags(s):
    return [base.slug(t) for t in re.split(r"[,\s]+", s or "") if base.slug(t)]


def cmd_tag(argv, remove=False):
    if len(argv) < 2:
        raise base.Fail(f"kit-library {'untag' if remove else 'tag'} NAME TAG[,TAG]")
    cfg = conf.load_config()
    c = conf.collection(cfg, argv[0])
    for t in split_tags(" ".join(argv[1:])):
        if remove and t in c["tags"]:
            c["tags"].remove(t)
        elif not remove and t not in c["tags"]:
            c["tags"].append(t)
    conf.save_config(cfg)
    n = maybe_retag(cfg)
    print(f"{c['name']} tags: {', '.join(c['tags']) or 'none'} ({n} documents updated)")
    return 0


def cmd_rule(argv):
    if len(argv) < 3:
        raise base.Fail('kit-library rule NAME PATTERN TAG[,TAG]   (PATTERN like "*40 Day*" or words)')
    cfg = conf.load_config()
    c = conf.collection(cfg, argv[0])
    tags = split_tags(" ".join(argv[2:]))
    if not tags:
        raise base.Fail("which tag(s)?")
    c["rules"].append({"match": argv[1], "tags": tags})
    conf.save_config(cfg)
    n = maybe_retag(cfg)
    print(f"{c['name']} rule {len(c['rules'])}: {argv[1]!r} -> {', '.join(tags)} ({n} documents updated)")
    return 0


def cmd_rules(argv):
    if not argv:
        raise base.Fail("kit-library rules NAME")
    c = conf.collection(conf.load_config(), argv[0])
    if not c["rules"]:
        print(f"{c['name']} has no rules.")
    for n, r in enumerate(c["rules"], 1):
        print(f"{n}. {r['match']!r} -> {', '.join(r['tags'])}")
    return 0


def cmd_unrule(argv):
    if len(argv) != 2 or not argv[1].isdigit():
        raise base.Fail("kit-library unrule NAME N   (kit-library rules NAME shows the numbers)")
    cfg = conf.load_config()
    c = conf.collection(cfg, argv[0])
    i = int(argv[1]) - 1
    if not 0 <= i < len(c["rules"]):
        raise base.Fail(f"{c['name']} has no rule {argv[1]}")
    r = c["rules"].pop(i)
    conf.save_config(cfg)
    n = maybe_retag(cfg)
    print(f"Removed rule {r['match']!r} -> {', '.join(r['tags'])} ({n} documents updated)")
    return 0


def cmd_exclude(argv, include=False):
    if len(argv) < 2:
        raise base.Fail(f"kit-library {'include' if include else 'exclude'} NAME PATTERN")
    cfg = conf.load_config()
    c = conf.collection(cfg, argv[0])
    pattern = " ".join(argv[1:])
    if include:
        if pattern not in c["exclude"]:
            raise base.Fail(f"{pattern!r} isn't left out of {c['name']}")
        c["exclude"].remove(pattern)
        conf.save_config(cfg)
        print(f"{c['name']} includes {pattern!r} again; kit-library index {c['name']} catalogs it.")
        return 0
    c["exclude"].append(pattern)
    conf.save_config(cfg)
    dropped = 0
    if base.DB.exists():
        db = catalog.connect()
        stale = []
        for i, p in db.execute("SELECT id, path FROM docs WHERE collection=?", (c["name"],)).fetchall():
            _, folder, rel = conf.owner(cfg, p)
            if rel and any(base.matches(pattern, part) for part in [rel] + [os.path.join(*rel.split(os.sep)[:k])
                                                                       for k in range(1, rel.count(os.sep) + 1)]):
                stale.append(i)
        catalog.forget(db, stale)
        db.commit()
        db.close()
        dropped = len(stale)
    print(f"{c['name']} leaves out {pattern!r} ({dropped} documents dropped from the catalog).")
    return 0


def cmd_define(argv):
    if len(argv) < 2:
        raise base.Fail('kit-library define TAG "what it means"')
    cfg = conf.load_config()
    t = base.slug(argv[0])
    cfg["tags"][t] = " ".join(argv[1:])
    conf.save_config(cfg)
    print(f"{t}: {cfg['tags'][t]}")
    return 0


def cmd_tags(argv):
    as_json = flag(argv, "--json")
    cfg = conf.load_config()
    counts = {}
    if base.DB.exists():
        db = catalog.connect()
        for (tags,) in db.execute("SELECT tags FROM docs"):
            for t in tags.split():
                counts[t] = counts.get(t, 0) + 1
        db.close()
    used = set(cfg["tags"]) | set(counts)
    for c in cfg["collections"]:
        used |= set(c.get("tags", []))
        for r in c.get("rules", []):
            used |= set(r.get("tags", []))
    rows = sorted(used)
    if as_json:
        print(json.dumps([{"tag": t, "means": cfg["tags"].get(t, ""), "documents": counts.get(t, 0)} for t in rows],
                         indent=2))
        return 0
    if not rows:
        print("No tags yet.")
    for t in rows:
        print(f"{t} ({counts.get(t, 0):,})" + (f": {cfg['tags'][t]}" if cfg["tags"].get(t) else ""))
    return 0
