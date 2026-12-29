"""kit_revisions: a diagram through its revisions (1.9.12), for `kit-diagram-diff revisions`. Reads the drawings and changes nothing.

  cmd_revisions(argv)     each revision against the one before it, in the order named
  read(path)              a drawing's pages: [{"page", "boxes": {id: {...}}, "arrows": [...], "unnamed", "lines"}]
  compare(old, new)       two pages: boxes added, removed, moved, or to ask about; arrows added, removed, turned round, moved, relabeled

A box is the same box when its name is the same (its id decides between two with one name); a drawing program may give an old id to a new
box, so the id alone never does. Where only the id or the place is the same and the name isn't, that's a question: Kit doesn't say a box
was renamed. Its arrows are compared as if it were the same box, and the question says so.

A box has moved when it sits elsewhere and the rest didn't go with it: a whole drawing shifted by one amount isn't a move, a box that went
along with the box it's inside isn't one, and neither is one stretched from one side. A drawing isn't said to be shifted when any box
stayed where it was. Positions are compared to within 2 pixels. Standard library and Kit's own parts only.
"""
import json
import math
import pathlib
import re
import xml.etree.ElementTree as ET
import zipfile

import kit_daily as kd
import kit_desk as desk
from kit_diagram import VNS, clean, drawio_pages, parse_style, vsdx_page_root, vsdx_pages

USAGE = "kit-diagram-diff revisions DIAGRAM DIAGRAM [DIAGRAM ...] [--json]"
NEAR = 2.0                                                # pixels
INCH = 96.0
# A line of the title block isn't a box: "Version: 0.2", "v0.2", "Rev 3", "Date: 01-Dec-2026".
TITLE_LINE = re.compile(r"(?i)^(?:(?:version|ver\.?|rev\.?|revision|date|author|owner|drawn by|classification|status|page|title|document)\s*:"
                        r"|(?:version|ver\.?|rev\.?|revision)\s*v?\d[\d.]*$|v\d+(?:\.\d+)*$)")


def norm(s):
    return " ".join(re.findall(r"\w+", (s or "").lower()))


def _box(label, at, parent):
    """AT: (left, top, right, bottom) on the page, in pixels, or None."""
    parts = [clean(p) for p in re.split(r"<br\s*/?>|</div>|</p>|\n", label or "", flags=re.I)]
    parts = [p for p in parts if p]
    name = parts[0] if parts else ""
    return {"name": "" if TITLE_LINE.match(name) else name, "line": bool(TITLE_LINE.match(name)), "more": " ".join(parts[1:]), "at": at, "parent": parent}


def _arrow(aid, a, b, label, end, start):
    """An arrow as it points, whichever end it was drawn from. WAY: 1 from A to B, 2 both ways, 0 no arrowhead."""
    if start and not end:
        a, b = b, a
    return {"id": aid, "from": a, "to": b, "label": label, "way": 2 if start and end else 1 if start or end else 0}


def _page(name, boxes, arrows):
    return {"page": name, "boxes": boxes, "arrows": arrows, "unnamed": sum(1 for b in boxes.values() if not b["name"] and not b["line"]), "lines": sum(1 for b in boxes.values() if b["line"])}


# ---------------------------------------------------------------- the three kinds of file kit-diagtext reads
def _num(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 0.0
    return n if math.isfinite(n) else 0.0


def read_drawio(path):
    out = []
    for pname, model in drawio_pages(path):
        cells, kept = {}, []
        if model is not None:
            wrapped = {}
            for tag in ("object", "UserObject"):
                for o in model.iter(tag):
                    c = o.find("mxCell")
                    if c is not None:
                        wrapped[id(c)] = (o.get("id"), o.get("label"))
            for c in model.iter("mxCell"):
                cid, label = wrapped.get(id(c), (c.get("id"), c.get("value")))
                cells[cid] = c
                kept.append((cid, label, c))
        lines = {cid for cid, _l, c in kept if c.get("edge") == "1"}

        def corner(cid, seen=()):
            """A cell's top left on the page: a child's own place is told from its parent's corner."""
            c = cells.get(cid)
            g = c.find("mxGeometry") if c is not None and c.get("vertex") == "1" else None
            if g is None or cid in seen:
                return 0.0, 0.0
            px, py = corner(c.get("parent"), seen + (cid,))
            return px + _num(g.get("x")), py + _num(g.get("y"))

        boxes, arrows, riding = {}, [], {}
        for cid, label, c in kept:
            if c.get("vertex") != "1":
                continue
            if c.get("parent") in lines:                  # words sitting on an arrow are its label
                riding.setdefault(c.get("parent"), []).append(clean(label))
                continue
            g, at = c.find("mxGeometry"), None
            if g is not None and (g.get("width") is not None or g.get("x") is not None):
                x, y = corner(cid)
                at = (x, y, x + _num(g.get("width")), y + _num(g.get("height")))
            boxes[cid] = _box(label, at, c.get("parent"))
        for cid, label, c in kept:
            if c.get("edge") == "1":
                st = parse_style(c.get("style"))
                arrows.append(_arrow(cid, c.get("source"), c.get("target"), " ".join(x for x in [clean(label)] + riding.get(cid, []) if x),
                                     st.get("endArrow", "classic") != "none", st.get("startArrow", "none") != "none"))
        out.append(_page(pname, boxes, arrows))
    return out


def read_vsdx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        for pname, member, _sheet in vsdx_pages(z):
            root, boxes, ends, line = vsdx_page_root(z, member), {}, {}, {}
            for c in root.iter(VNS + "Connect"):
                ends.setdefault(c.get("FromSheet"), {})[c.get("FromCell")] = c.get("ToSheet")

            def walk(top, parent, ox, oy):
                """Visio measures in inches from the bottom left, a shape inside a group from the group's corner."""
                for s in top.findall(VNS + "Shape"):
                    sid, cell = s.get("ID"), {c.get("N"): c.get("V") for c in s.findall(VNS + "Cell")}
                    t = s.find(VNS + "Text")
                    text = "\n".join(x.strip() for x in t.itertext() if x.strip()) if t is not None else ""
                    if sid in ends or "BeginX" in cell:
                        begin, end = _num(cell.get("BeginArrow")) > 0, _num(cell.get("EndArrow")) > 0
                        line[sid] = (clean(text), end or not begin, begin)      # heads set by a style aren't on the shape: then it's read from begin to end
                        continue
                    at, left, low = None, ox, oy
                    if "PinX" in cell and "PinY" in cell:
                        w, h = _num(cell.get("Width")), _num(cell.get("Height"))
                        left = ox + _num(cell["PinX"]) - (_num(cell["LocPinX"]) if "LocPinX" in cell else w / 2)
                        low = oy + _num(cell["PinY"]) - (_num(cell["LocPinY"]) if "LocPinY" in cell else h / 2)
                        at = (left * INCH, -(low + h) * INCH, (left + w) * INCH, -low * INCH)
                    boxes[sid] = _box(text, at, parent)
                    inner = s.find(VNS + "Shapes")
                    if inner is not None:
                        walk(inner, sid, left, low)

            top = root.find(VNS + "Shapes")
            if top is not None:
                walk(top, None, 0.0, 0.0)
            arrows = [_arrow(sid, ends.get(sid, {}).get("BeginX"), ends.get(sid, {}).get("EndX"), lab, end, start) for sid, (lab, end, start) in line.items()]
            out.append(_page(pname, boxes, arrows))
    return out


def read_spec(path):
    d = json.loads(pathlib.Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(d, dict) or not isinstance(d.get("nodes"), list):
        raise ValueError("no list of nodes in it")
    boxes = {}
    for n in d["nodes"]:
        at = None
        if n.get("x") is not None and n.get("y") is not None:
            x, y = _num(n["x"]) * INCH, _num(n["y"]) * INCH
            at = (x, y, x + _num(n.get("w")) * INCH, y + _num(n.get("h")) * INCH)
        boxes[str(n.get("id"))] = _box((n.get("label") or "") + ("\n" + n["sublabel"] if n.get("sublabel") else ""), at, str(n["parent"]) if n.get("parent") else None)
    arrows = []
    for e in d.get("edges") or []:
        way = e.get("arrow", "end")
        arrows.append(_arrow("", str(e.get("from")), str(e.get("to")), clean(e.get("label")), way in ("end", "both"), way in ("start", "both")))
    return [_page("spec", boxes, arrows)]


def read(path):
    p = pathlib.Path(path).expanduser()
    if not p.is_file():
        raise desk.Fail(f"no file {path}")
    kind = p.suffix.lower()
    try:
        return read_vsdx(p) if kind == ".vsdx" else read_spec(p) if kind == ".json" else read_drawio(p)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError, zipfile.BadZipFile) as e:
        raise desk.Fail(f"can't read {p.name} as a diagram ({str(e)[:120]}). Kit reads draw.io (.drawio, .xml), Visio (.vsdx), and a diagram's -spec.json")


# ---------------------------------------------------------------- which box is which
def _far(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1]) if a and b else math.inf


def _pairs(old, new):
    """{new id: old id} for the boxes that are surely the same: by name, the id deciding between two with one name, then the nearest."""
    pair = {k: k for k, b in new.items() if k in old and norm(b["name"]) == norm(old[k]["name"]) and b["line"] == old[k]["line"]}
    was, now = {}, {}
    for side, boxes, used in ((was, old, set(pair.values())), (now, new, set(pair))):
        for k, b in boxes.items():
            if k not in used and b["name"]:
                side.setdefault(norm(b["name"]), []).append(k)
    for name, ks in now.items():
        for _far_off, _i, _j, k, o in sorted((_far(new[k]["at"], old[o]["at"]), i, j, k, o) for i, k in enumerate(ks) for j, o in enumerate(was.get(name, []))):
            if k not in pair and o not in pair.values():
                pair[k] = o
    return pair


def _shift(gone):
    """How far the whole drawing went, from how far each box did: (0, 0) when any box stayed, or when no one distance is most of theirs."""
    if not gone or any(_far(d, (0, 0)) <= NEAR for d in gone):
        return 0.0, 0.0
    best = max(gone, key=lambda d: sum(_far(d, x) <= NEAR for x in gone))
    same = [x for x in gone if _far(best, x) <= NEAR]
    return (sum(x[0] for x in same) / len(same), sum(x[1] for x in same) / len(same)) if len(same) * 2 > len(gone) else (0.0, 0.0)


def _went(a, b, off=(0.0, 0.0)):
    """How far a box's middle went, apart from OFF, or None when an edge or its middle stayed: stretched, not moved."""
    corners = [(b[i] - a[i] - off[0], b[j] - a[j] - off[1]) for i, j in ((0, 1), (2, 3))]
    mid = ((corners[0][0] + corners[1][0]) / 2, (corners[0][1] + corners[1][1]) / 2)
    return None if any(_far(d, (0, 0)) <= NEAR for d in corners + [mid]) else mid


def _inside(boxes, k):
    """The nearest box with a name that box K is inside."""
    seen, k = set(), boxes[k]["parent"]
    while k in boxes and k not in seen:
        if boxes[k]["name"]:
            return k
        seen.add(k)
        k = boxes[k]["parent"]
    return None


def _toward(d):
    words = [w for w, on in (("left", d[0] < -NEAR), ("right", d[0] > NEAR), ("up", d[1] < -NEAR), ("down", d[1] > NEAR)) if on]
    return " and ".join(words)


# ---------------------------------------------------------------- two pages
def compare(old, new):
    ob, nb = old["boxes"], new["boxes"]
    pair = _pairs(ob, nb)
    named = {k: o for k, o in pair.items() if nb[k]["name"] and nb[k]["at"] and ob[o]["at"]}
    off = _shift([(nb[k]["at"][0] - ob[o]["at"][0], nb[k]["at"][1] - ob[o]["at"][1]) for k, o in named.items()])
    left = [o for o in ob if ob[o]["name"] and o not in pair.values()]
    ask, loose = [], [k for k in nb if nb[k]["name"] and k not in pair]

    def stands(k, o):
        a, b = ob[o]["at"], nb[k]["at"]
        return a and b and all(_far((b[i] - off[0], b[i + 1] - off[1]), a[i:i + 2]) <= NEAR for i in (0, 2))

    for why, same in (("the drawing's own id for it is the same", lambda k, o: k == o), ("it sits in the same place, the same size", stands)):
        for k in loose:
            o = next((x for x in left if k not in pair and same(k, x)), None)
            if o is not None:
                pair[k] = o
                left.remove(o)
                ask.append({"was": ob[o]["name"], "now": nb[k]["name"], "why": why})
    back = {o: k for k, o in pair.items()}
    moved = []
    for k, o in named.items():
        go, home, now = _went(ob[o]["at"], nb[k]["at"], off), _inside(ob, o), _inside(nb, k)
        if pair.get(now) != home:
            moved.append({"name": nb[k]["name"], "to": _toward(go) if go else "", "from_box": ob[home]["name"] if home else "", "to_box": nb[now]["name"] if now else ""})
        elif go and (home is None or not (ob[home]["at"] and nb[now]["at"]) or _went(ob[o]["at"], nb[k]["at"], (nb[now]["at"][0] - ob[home]["at"][0], nb[now]["at"][1] - ob[home]["at"][1]))):
            moved.append({"name": nb[k]["name"], "to": _toward(go), "from_box": "", "to_box": ""})
    out = {"added": [nb[k]["name"] for k in nb if nb[k]["name"] and k not in pair], "removed": [ob[o]["name"] for o in left], "moved": moved, "ask": ask,
           "reworded": [{"name": nb[k]["name"], "was": ob[o]["more"], "now": nb[k]["more"]} for k, o in pair.items() if nb[k]["name"] and norm(nb[k]["name"]) == norm(ob[o]["name"]) and nb[k]["more"] != ob[o]["more"]],
           "shifted": _toward(off), "no_places": sum(1 for k, o in pair.items() if nb[k]["name"] and k not in named and norm(nb[k]["name"]) == norm(ob[o]["name"]))}
    out.update(_arrows(old, new, pair, back))
    return out


def _arrows(old, new, pair, back):
    ob, nb = old["boxes"], new["boxes"]
    a = [dict(x) for x in old["arrows"] if x["from"] in ob or x["to"] in ob]
    b = [dict(x, **{"from": pair.get(x["from"], ("new", x["from"]) if x["from"] in nb else None), "to": pair.get(x["to"], ("new", x["to"]) if x["to"] in nb else None)}) for x in new["arrows"] if x["from"] in nb or x["to"] in nb]

    def name(end, side):
        if isinstance(end, tuple):
            box = nb[end[1]]
        elif end is None or end not in ob:
            return "(nothing)"
        else:
            box = nb[back[end]] if side == "new" and end in back else ob[end]
        return box["name"] or "(a box with no name)"

    def say(x, side):
        return {"from": name(x["from"], side), "to": name(x["to"], side), "label": x["label"], "way": x["way"]}

    def ends(x):
        return x["from"], x["to"]

    def round_(x):
        return x["to"], x["from"]

    def both(x):
        return frozenset(ends(x))

    def alone(x, y):
        return sum(both(z) == both(x) for z in a) == 1 == sum(both(z) == both(y) for z in b)

    def one_end(x, y):
        return (x["from"] == y["from"]) != (x["to"] == y["to"])

    out = {"arrows_" + k: [] for k in ("added", "removed", "turned", "heads", "relabeled", "moved")}
    rules = ((None, lambda x, y: x["way"] == y["way"] and x["label"] == y["label"] and (ends(x) == ends(y) or x["way"] != 1 and ends(x) == round_(y))),
             ("turned", lambda x, y: x["way"] == y["way"] == 1 and x["label"] == y["label"] and ends(x) == round_(y)),
             ("heads", lambda x, y: x["way"] != y["way"] and x["label"] == y["label"] and both(x) == both(y)),
             ("relabeled", lambda x, y: x["way"] == y["way"] and (ends(x) == ends(y) or x["way"] != 1 and ends(x) == round_(y)) and (x["id"] and x["id"] == y["id"] or alone(x, y))),
             ("turned", lambda x, y: x["way"] == y["way"] == 1 and ends(x) == round_(y) and alone(x, y)),
             ("heads", lambda x, y: x["way"] != y["way"] and both(x) == both(y) and alone(x, y)),
             ("moved", lambda x, y: x["id"] and x["id"] == y["id"] and x["way"] == y["way"] and x["label"] == y["label"] and one_end(x, y)))
    for what, same in rules:
        for x in list(a):
            y = next((z for z in b if same(x, z)), None)
            if y is None:
                continue
            a.remove(x)
            b.remove(y)
            if what:
                out["arrows_" + what].append({"was": say(x, "old"), "now": say(y, "new")})
    out["arrows_added"], out["arrows_removed"] = [say(x, "new") for x in b], [say(x, "old") for x in a]
    return out


def pages(old, new):
    """[(the page's name, the old page or None, the new one or None)]: by name, and one page against one whatever each is called."""
    if len(old) == len(new) == 1:
        return [(new[0]["page"], old[0], new[0])]
    was = {p["page"]: p for p in old}
    now = {p["page"]: p for p in new}
    return [(n, was.get(n), p) for n, p in now.items()] + [(n, p, None) for n, p in was.items() if n not in now]


# ---------------------------------------------------------------- in words
MARK = {0: "--", 1: "->", 2: "<->"}


def arrow(x):
    return f"{x['from']} {MARK[x['way']]} {x['to']}" + (f" ({kd.clip(x['label'], 60)})" if x["label"] else "")


def lines(c):
    out = [f"Added: {n}" for n in c["added"]] + [f"Removed: {n}" for n in c["removed"]]
    for m in c["moved"]:
        inside = (f"out of {m['from_box']}" if m["from_box"] else "") + (" and " if m["from_box"] and m["to_box"] else "") + (f"into {m['to_box']}" if m["to_box"] else "")
        out.append(f"Moved: {m['name']}, " + (inside or m["to"]))
    out += [f"Text under the name changed: {r['name']}: \"{kd.clip(r['was'] or '(none)', 60)}\" is now \"{kd.clip(r['now'] or '(none)', 60)}\"" for r in c["reworded"]]
    out += [f"Arrow added: {arrow(x)}" for x in c["arrows_added"]] + [f"Arrow removed: {arrow(x)}" for x in c["arrows_removed"]]
    for k, what in (("turned", "Arrow turned round"), ("heads", "Arrowheads changed"), ("relabeled", "Arrow relabeled"), ("moved", "Arrow moved to another box")):
        out += [f"{what}: {arrow(x['was'])} is now {arrow(x['now'])}" for x in c["arrows_" + k]]
    return out


def notes(c, old, new):
    out = [f"Question: is \"{q['now']}\" the box that was \"{q['was']}\"? {q['why'][:1].upper() + q['why'][1:]}. If it isn't, one was removed and the other added, each with its arrows." for q in c["ask"]]
    if c["shifted"]:
        out.append(f"The whole drawing sits further {c['shifted']}: that isn't counted as a move.")
    if c["no_places"]:
        out.append(f"{desk.plural(c['no_places'], 'box', 'boxes')} in both with no position in one of the files: a move there can't be seen.")
    n = max(old["unnamed"], new["unnamed"])
    if n:
        out.append(f"{desk.plural(n, 'shape')} with no name {'is' if n == 1 else 'are'}n't compared.")
    return out


def back_again(files, each):
    """The boxes that went and came back: {name: [the files it's in]}."""
    rows, shown = {}, {}
    for i, pgs in enumerate(each):
        for p in pgs:
            for b in p["boxes"].values():
                if b["name"]:
                    rows.setdefault(norm(b["name"]), set()).add(i)
                    shown.setdefault(norm(b["name"]), b["name"])
    out = []
    for k, on in rows.items():
        gone = [i for i in range(min(on), max(on)) if i not in on]
        if gone:
            out.append(f"{shown[k]}: not in {', '.join(files[i] for i in gone)}, and back in {files[min(i for i in on if i > gone[-1])]}.")
    return out


def cmd_revisions(argv):
    as_json = desk.flag(argv, "--json")
    bad = [a for a in argv if a.startswith("--")]
    if bad or len(argv) < 2:
        raise desk.Fail(USAGE + (f": no option {bad[0]}" if bad else ": two drawings or more, the oldest first"))
    each, files = [read(a) for a in argv], [pathlib.Path(a).name for a in argv]
    if len(set(files)) < len(files):
        files = [str(a) for a in argv]
    empty = {"page": "", "boxes": {}, "arrows": [], "unnamed": 0, "lines": 0}
    steps, changes, asks = [], 0, 0
    for i in range(1, len(each)):
        got = [(n, o, p, compare(o or empty, p or empty)) for n, o, p in pages(each[i - 1], each[i])]
        steps.append((files[i - 1], files[i], got))
    if as_json:
        print(json.dumps({"files": files, "steps": [{"old": a, "new": b, "pages": [dict(c, page=n, page_added=o is None, page_removed=p is None) for n, o, p, c in got]} for a, b, got in steps],
                          "back_again": back_again(files, each)}, indent=1, ensure_ascii=False))
        return 0
    out = [f"# A diagram through {len(files)} revisions", ""]
    for a, b, got in steps:
        out += [f"## {a} to {b}", ""]
        for n, o, p, c in got:
            said = lines(c)
            if len(got) > 1:
                out += [f"### {n}" + (" (a new page)" if o is None else " (the page is gone)" if p is None else ""), ""]
            out += ["- " + x for x in said] or ["No box or arrow changed."]
            more = notes(c, o or empty, p or empty)
            out += ["- " + x for x in more] + [""]
            changes, asks = changes + len(said), asks + len(c["ask"])
    came = back_again(files, each)
    if came:
        out += ["## Gone and back again", ""] + ["- " + x for x in came] + [""]
    print("\n".join(out) + f"\n{desk.plural(changes, 'change')} in all" + (f", and {desk.plural(asks, 'question')} for you" if asks else "") + ". Colors, shapes, and title block lines aren't compared.")
    return 0
