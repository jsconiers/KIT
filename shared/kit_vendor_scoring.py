"""kit_vendor_scoring: how a vendor evaluation is scored (out of kit-vendors in 1.9.7). The numbers only: no file is read or written here.

  SECTIONS                    the sections of an evaluation: key, name, ID prefix, default weight
  results(data)               per vendor: each section's score, the weighted total, whether it's partial, failed must-haves, the unscored
                              and unanswered questions, and the rank ("out" for one that fails a must-have)
  ranked(results)             the vendors still in, best first
  sensitivity(data)           how far a section's weight would have to move before the winner changes (NothingToWeigh when no vendor has a
                              passing total yet)
  answer_text, score_of, responded, unanswered, curve, total_at, crossings     the parts those are made of

Standard library only.
"""
import math
import re

SECTIONS = [  # key, name, ID prefix, default weight
    ("security", "Security", "SEC", 25),
    ("resilience", "Resilience", "RES", 20),
    ("integration", "Integration", "INT", 15),
    ("exit", "Exit", "EXIT", 10),
    ("commercial", "Commercial", "COM", 15),
    ("functional", "Functional", "FUN", 15),
]
UNANSWERED = re.compile(r"^[\s\-.?_/]*$")


class NothingToWeigh(Exception):
    pass


# ------------------------------------------------------------------ scoring
def answer_text(data, vendor, qid):
    a = data["answers"].get(vendor, {}).get(qid)
    return (a.get("text") or "") if isinstance(a, dict) else ""


def score_of(data, vendor, qid):
    s = data["scores"].get(vendor, {}).get(qid)
    return s.get("score") if isinstance(s, dict) else None


def responded(data, vendor):
    return bool(data["answers"].get(vendor))


def unanswered(text):
    return bool(UNANSWERED.match(text or ""))


def results(data):
    """Per vendor: section scores, the weighted total, partial or not, failed must-haves, unscored and
    unanswered questions, and the rank."""
    out = []
    weights = data.get("weights") or {}
    for v in data["vendors"]:
        name = v["name"]
        secs, unscored, fails, unans = {}, [], [], []
        for key, _, _, _ in SECTIONS:
            qs = [q for q in data["questions"] if q["section"] == key]
            got = [score_of(data, name, q["id"]) for q in qs]
            scored = [s for s in got if s is not None]
            secs[key] = round(sum(scored) / len(scored) * 20, 1) if scored else None
            unscored += [q["id"] for q, s in zip(qs, got) if s is None]
        for q in data["questions"]:
            text = answer_text(data, name, q["id"])
            if responded(data, name) and unanswered(text):
                unans.append(q["id"])
            if q.get("must"):
                s = score_of(data, name, q["id"])
                if s == 0:
                    fails.append((q["id"], "scored 0"))
                elif s is None and responded(data, name) and unanswered(text):
                    fails.append((q["id"], "left unanswered"))
        num = sum(float(weights.get(k, 0)) * s for k, s in secs.items() if s is not None)
        den = sum(float(weights.get(k, 0)) for k, s in secs.items() if s is not None)
        total = round(num / den, 1) if den > 0 else None
        partial = total is not None and any(
            q["id"] in unscored for q in data["questions"] if float(weights.get(q["section"], 0)) > 0)
        out.append({"name": name, "sections": secs, "total": total, "partial": partial, "fails": fails,
                    "unscored": unscored, "unanswered": unans, "responded": responded(data, name),
                    "answered": sum(1 for q in data["questions"] if not unanswered(answer_text(data, name, q["id"]))),
                    "rank": None})
    passing = sorted([r for r in out if r["total"] is not None and not r["fails"]],
                     key=lambda r: (-r["total"], r["name"].lower()))
    for i, r in enumerate(passing, 1):
        r["rank"] = i
    for r in out:
        if r["fails"]:
            r["rank"] = "out"
    return out


def ranked(res):
    return sorted([r for r in res if isinstance(r["rank"], int)], key=lambda r: r["rank"])


# ------------------------------------------------------------------ how much the weights decide it (1.8.40)
def curve(r, weights, key):
    """A vendor's total as the weight x of one section moves: (P + x q) / (R + x r)."""
    P = R = 0.0
    for k, s in r["sections"].items():
        if s is None or k == key:
            continue
        w = float(weights.get(k, 0))
        P += w * s
        R += w
    s = r["sections"].get(key)
    return (P, float(s), R, 1.0) if s is not None else (P, 0.0, R, 0.0)


def total_at(c, x):
    P, q, R, r = c
    den = R + x * r
    return (P + x * q) / den if den > 1e-12 else None


def crossings(cw, cc, hi):
    """The weights x in [0, hi] at which the two totals are equal."""
    Pw, qw, Rw, rw = cw
    Pc, qc, Rc, rc = cc
    a = qw * rc - qc * rw
    b = Pw * rc + qw * Rc - Pc * rw - qc * Rw
    c = Pw * Rc - Pc * Rw
    if abs(a) < 1e-12 and abs(b) < 1e-12:
        return []
    if abs(a) < 1e-12:
        roots = [-c / b]
    else:
        disc = b * b - 4 * a * c
        roots = [] if disc < 0 else [(-b - math.sqrt(disc)) / (2 * a), (-b + math.sqrt(disc)) / (2 * a)]
    return sorted({round(x, 6) for x in roots if -1e-9 <= x <= hi and total_at(cw, max(x, 0)) is not None
                   and total_at(cc, max(x, 0)) is not None})


def sensitivity(data):
    """(winner, [(section key, weight, challenger, tie weight or None, wins past it)], hi, notes)."""
    res = results(data)
    order = ranked(res)
    if not order:
        raise NothingToWeigh("nothing to weigh yet: no vendor has a scored total that passes every must-have")
    weights = data.get("weights") or {}
    win = order[0]
    rivals = order[1:]
    hi = max(100.0, 4 * sum(float(v) for v in weights.values()))
    rows = []
    for key, _name, _, _ in SECTIONS:
        if all(r["sections"].get(key) is None for r in order):
            continue
        w = float(weights.get(key, 0))
        cw = curve(win, weights, key)
        best = None
        for rv in rivals:
            cc = curve(rv, weights, key)
            for x in crossings(cw, cc, hi):
                x = max(x, 0.0)
                step = max(0.01, abs(x) * 0.001)
                past = x + step if x >= w else x - step
                tw, tc = total_at(cw, past) if past >= 0 else None, total_at(cc, past) if past >= 0 else None
                wins = tw is not None and tc is not None and tc > tw + 1e-9
                if best is None or abs(x - w) < abs(best[1] - w):
                    best = (rv["name"], x, wins)
        rows.append((key, w, best[0] if best else None, best[1] if best else None, best[2] if best else False))
    notes = []
    out = [r for r in res if r["rank"] == "out"]
    if out:
        notes.append(", ".join(r["name"] for r in out) + " fail" + ("s" if len(out) == 1 else "")
                     + " a must-have, so no weight brings " + ("it" if len(out) == 1 else "them") + " in.")
    part = [r["name"] for r in order if r["partial"]]
    if part:
        notes.append("Partial totals (questions still unscored): " + ", ".join(part)
                     + "; this can move as the scoring finishes.")
    return win, rows, hi, notes
