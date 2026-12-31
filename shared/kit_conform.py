"""kit_conform: a design (GDS) checked against the reference architecture it should follow (kit-refarch conform,
1.8.15). Standard library only; read-only.

  check(gds_path, ref_path) -> dict    targets, requirements, components, the deviations, and the kit-exceptions
                                       entries proposed for them
  render(result)            -> str

What's compared:
  targets       the numbers a reference sets and a design states: availability (%), RTO and RPO (time), the TLS
                version, AES key length, and retention. A design's value is the same, stricter, weaker, or not stated
  requirements  the reference's normative sentences (must, shall, required, mandatory, only, never), each looked for
                in the design by its key terms: met, partly met (some terms missing), or not found, with the closest
                sentence in the design cited
  components    the reference's components (its component table, else the products it names more than once): the
                ones the design never mentions, and the products the design uses that the reference doesn't name
A deviation is a weaker or unstated target, a requirement not met (or only partly), or a component not used. For each
one a candidate entry for the exception register is proposed (a kit-exceptions add command); nothing is added.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit_arch as ka  # noqa: E402
import kit_doctext as dtx  # noqa: E402

NORMATIVE = re.compile(r"\b(must|shall|required|requires|mandatory|is to be|are to be|needs? to|only|never|"
                       r"at least|no more than|or less|or better)\b", re.I)
UNIT_MIN = {"second": 1 / 60, "sec": 1 / 60, "minute": 1, "min": 1, "hour": 60, "hr": 60, "h": 60, "day": 1440,
            "week": 10080, "month": 43200, "year": 525600}
GENERIC = {"aws", "azure", "gcp", "the", "this", "gds", "ia", "kit", "api", "apis", "sla", "slo", "rto", "rpo", "tls",
           "mfa", "sso", "aes", "dr", "ha", "pii", "pci", "sox", "nist", "iso"}
MODAL = {"must", "shall", "should", "required", "requires", "require", "mandatory", "only", "never", "every", "each",
         "least", "less", "better", "exceed", "exceeds", "always", "allowed", "have", "has", "will", "would", "being",
         "ensure", "ensures", "where", "which", "after", "before"}


def dq(s):
    """A shell argument in double quotes (the reasons carry apostrophes; single-quoting them reads badly)."""
    return '"' + re.sub(r'(["\\$`])', r"\\\1", s) + '"'


def _minutes(n, unit):
    u = unit.lower().rstrip("s")
    u = {"mins": "min", "hrs": "hr"}.get(u, u)
    for k, v in UNIT_MIN.items():
        if u == k or u.startswith(k):
            return float(n) * v
    return None


def _fmt_minutes(m):
    if m is None:
        return "?"
    if m >= 1440 and m % 1440 == 0:
        return f"{int(m // 1440)} day{'s' if m != 1440 else ''}"
    if m >= 60 and m % 60 == 0:
        return f"{int(m // 60)} hour{'s' if m != 60 else ''}"
    return f"{m:g} minute{'s' if m != 1 else ''}"


METRICS = [
    # name, regex (value group(s)), how to read it, which way is stricter
    ("availability", re.compile(r"(?:availability|uptime|available)[^.%\d]{0,40}?(\d{2}(?:\.\d+)?)\s*%|"
                                r"(\d{2}(?:\.\d+)?)\s*%\s*(?:availability|uptime|available)", re.I), "pct", "higher"),
    ("RTO", re.compile(r"\b(?:RTO|recovery time(?: objective)?)\b[^.\d]{0,40}?(\d+(?:\.\d+)?)\s*"
                       r"(seconds?|secs?|minutes?|mins?|hours?|hrs?|h\b|days?)", re.I), "time", "lower"),
    ("RPO", re.compile(r"\b(?:RPO|recovery point(?: objective)?)\b[^.\d]{0,40}?(\d+(?:\.\d+)?)\s*"
                       r"(seconds?|secs?|minutes?|mins?|hours?|hrs?|h\b|days?)", re.I), "time", "lower"),
    ("TLS version", re.compile(r"\bTLS\s*v?(1\.[0-3])", re.I), "num", "higher"),
    ("AES key length", re.compile(r"\bAES[- ]?(128|192|256)\b", re.I), "num", "higher"),
    ("retention", re.compile(r"(?:retain(?:ed)?|retention|kept|keep)[^.\d]{0,40}?(\d+)\s*(days?|weeks?|months?|"
                             r"years?)", re.I), "time", "differs"),
]


def read_text(path):
    blocks = dtx.blocks(path)
    title = next((b.text for b in blocks if b.kind == "heading" and b.level == 0), "")
    return blocks, title


def sentences(blocks):
    out = []
    for b in blocks:
        if b.kind == "heading":
            continue
        parts = [b.text] if b.kind == "row" else (dtx.sentences(b.text) or [b.text])
        for s in parts:
            s = " ".join(s.replace("|", " ").split())
            if len(s) >= 12 or b.kind == "row" and len(s) >= 5:      # a table row is as short as "RTO | 8 hours", and it's where the target is (1.9.8)
                out.append((s, b.section or "the start"))
    return out


def metric_values(sents):
    """{metric: [(value, shown, section)]}. A value the sentence rejects ("rather than an RPO of 1 hour") or gives as how it was
    ("the RTO was 4 hours in the first draft") isn't one the document commits to (1.9.8; kit_disagree's rule)."""
    import kit_disagree
    out = {}
    for name, rx, kind, _ in METRICS:
        for s, sec in sents:
            for m in rx.finditer(s):
                g = [x for x in m.groups() if x]
                if not g or not kit_disagree.asserted(s, m.start()) or kit_disagree.PAST.search(m.group(0)):
                    continue
                if kind == "time":
                    v = _minutes(g[0], g[1] if len(g) > 1 else "minute")
                    shown = f"{g[0]} {g[1]}" if len(g) > 1 else g[0]
                else:
                    v, shown = float(g[0]), (f"{g[0]}%" if kind == "pct" else g[0])
                if v is not None:
                    out.setdefault(name, []).append((v, shown, sec))
    return out


def compare_targets(ref_vals, gds_vals):
    rows = []
    for name, _rx, kind, way in METRICS:
        if name not in ref_vals:
            continue
        rv = ref_vals[name]
        ref = min(rv) if way == "lower" else max(rv) if way == "higher" else rv[0]
        gv = gds_vals.get(name, [])
        if not gv:
            rows.append({"metric": name, "reference": ref[1], "reference_where": ref[2], "gds": None, "where": None,
                         "status": "not stated"})
            continue
        # the design's weakest; or, where any other figure counts as different, one that is (1.10: the first was taken)
        g = max(gv) if way == "lower" else min(gv) if way == "higher" else next((x for x in gv if abs(x[0] - ref[0]) >= 1e-9), gv[0])
        if abs(g[0] - ref[0]) < 1e-9:
            status = "same"
        elif way == "differs":
            status = "different"
        elif (g[0] < ref[0]) == (way == "lower"):
            status = "stricter"
        else:
            status = "weaker"
        rows.append({"metric": name, "reference": ref[1], "reference_where": ref[2], "gds": g[1], "where": g[2],
                     "status": status})
    return rows


def requirement_terms(sentence):
    t = ka.key_terms(sentence)
    tech = [w for w in t["technologies"] if w not in GENERIC][:5]
    nfr = [w for ws in t["nfr"].values() for w in ws][:4]
    words = [w for w in t["words"] if w not in tech and w not in GENERIC and w not in MODAL and len(w) > 3][:6]
    return tech, nfr, words


def check_requirements(ref_sents, gds_sents):
    gds_text = " " + " ".join(s for s, _ in gds_sents).lower() + " "
    gds_tokens = set(ka.tokens(gds_text))
    out = []
    seen = set()
    for s, sec in ref_sents:
        if not NORMATIVE.search(s) or any(rx.search(s) for _n, rx, _k, _w in METRICS):
            continue                    # targets are compared on their own
        k = re.sub(r"\W+", " ", s.lower()).strip()
        if k in seen:
            continue
        seen.add(k)
        tech, nfr, words = requirement_terms(s)
        terms = tech + nfr + words
        if not terms:
            continue

        def present(w):
            forms = {w, w + "s", w + "es"} | ({w[:-1]} if w.endswith("s") and len(w) > 4 else set()) | \
                    ({w[:-2]} if w.endswith("es") and len(w) > 5 else set())
            return any(f in gds_tokens or f" {f} " in gds_text for f in forms) or (len(w) > 6 and w[:-2] in gds_text)
        have = [w for w in terms if present(w)]
        missing = [w for w in terms if not present(w)]
        tech_ok = all(present(w) for w in tech + nfr)
        share = len(have) / len(terms)
        status = "met" if tech_ok and share >= 0.6 else ("partly" if have and (share >= 0.35 or any(
            present(w) for w in tech)) else "not found")
        best, score = None, 0
        for gs, gsec in gds_sents:
            low = gs.lower()
            sc = sum(1 for w in terms if w in low)
            if sc > score:
                best, score = (gs, gsec), sc
        out.append({"text": s, "where": sec, "status": status, "missing": missing,
                    "evidence": {"text": best[0], "section": best[1]} if best and score else None})
    return out


def components(ref_blocks, ref_sents, gds_sents):
    comps = []
    rows = [b for b in ref_blocks if b.kind == "row" and b.cells]
    header_idx = None
    for i, b in enumerate(rows):
        head = [c.lower() for c in b.cells]
        col = next((j for j, c in enumerate(head) if re.search(r"\b(component|service|technology|product|tool|"
                                                                r"building block)s?\b", c)), None)
        if col is not None:
            header_idx = (i, col)
            continue
        if header_idx is not None and b.section == rows[header_idx[0]].section and col is None:
            j = header_idx[1]
            if j < len(b.cells) and b.cells[j].strip():
                comps.append(b.cells[j].strip())
    if not comps:
        counts = {}
        for s, _ in ref_sents:
            for w in ka.key_terms(s)["technologies"]:
                if w not in GENERIC:
                    counts[w] = counts.get(w, 0) + 1
        comps = [w for w, n in sorted(counts.items(), key=lambda kv: -kv[1]) if n >= 2][:15]
    gds_text = " " + " ".join(s for s, _ in gds_sents).lower() + " "
    missing, used = [], []
    for c in dict.fromkeys(comps):
        words = [w for w in re.findall(r"[a-z0-9]+", c.lower()) if w not in GENERIC and len(w) > 2]
        found = c.lower() in gds_text or (words and all(re.search(r"\b" + re.escape(w), gds_text) for w in words))
        (used if found else missing).append(c)
    ref_text = " ".join(s for s, _ in ref_sents).lower() + " " + " ".join(comps).lower()
    counts = {}
    for s, _ in gds_sents:
        for w in ka.key_terms(s)["technologies"]:
            if w not in GENERIC and len(w) > 2 and not re.fullmatch(r"[\d.]+|v?\d+(\.\d+)*", w):
                counts[w] = counts.get(w, 0) + 1
    added = [w for w, n in sorted(counts.items(), key=lambda kv: -kv[1]) if n >= 2 and w not in ref_text][:10]
    raw = " ".join(s for s, _ in gds_sents)

    def as_written(w):
        m = re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", raw, re.I)
        return m.group(0) if m else w
    return {"used": used, "missing": missing, "added": [as_written(w) for w in added]}


def system_name(gds_path, title):
    name = title or re.sub(r"[\s_-]*\bv\d+(\.\d+)*\b.*$", "", pathlib.Path(gds_path).stem, flags=re.I)
    return re.sub(r"\s*\b(GDS|design spec(ification)?|general design specification)\b\s*$", "", name, flags=re.I) or name


def check(gds_path, ref_path, ref_label=None, picked_by="--refarch"):
    gb, gtitle = read_text(gds_path)
    rb, rtitle = read_text(ref_path)
    gs, rs = sentences(gb), sentences(rb)
    targets = compare_targets(metric_values(rs), metric_values(gs))
    reqs = check_requirements(rs, gs)
    comps = components(rb, rs, gs)
    label = ref_label or rtitle or pathlib.Path(ref_path).stem
    system = system_name(gds_path, gtitle)
    devs = []
    for t in targets:
        if t["status"] == "weaker":
            devs.append({"kind": "target", "text": f"{t['metric']}: {t['gds']} in the design; the reference sets "
                                                   f"{t['reference']}"})
        elif t["status"] == "not stated":
            devs.append({"kind": "target", "text": f"{t['metric']}: not stated in the design (the reference sets "
                                                   f"{t['reference']})"})
        elif t["status"] == "different":
            devs.append({"kind": "target", "text": f"{t['metric']}: {t['gds']} in the design, {t['reference']} in "
                                                   f"the reference"})
    for r in reqs:
        if r["status"] != "met":
            short = r["text"] if len(r["text"]) <= 160 else r["text"][:157] + "..."
            devs.append({"kind": "requirement", "text": f"{'not met' if r['status'] == 'not found' else 'partly met'}"
                                                        f": '{short}'"})
    for c in comps["missing"]:
        devs.append({"kind": "component", "text": f"the component {c} from the reference is not in the design"})
    policy = f"Reference architecture: {label}"
    exceptions = [" ".join(["kit-exceptions", "add", "--policy", dq(policy), "--system", dq(system),
                            "--reason", dq(d["text"][:240])]) for d in devs]
    return {"gds": str(gds_path), "refarch": str(ref_path), "refarch_label": label, "picked_by": picked_by,
            "system": system, "targets": targets, "requirements": reqs, "components": comps, "deviations": devs,
            "exceptions": exceptions,
            "counts": {"met": sum(1 for r in reqs if r["status"] == "met"),
                       "partly": sum(1 for r in reqs if r["status"] == "partly"),
                       "not_found": sum(1 for r in reqs if r["status"] == "not found"),
                       "deviations": len(devs)}}


def render(res, show_all=False):
    gname = pathlib.Path(res["gds"]).name
    c = res["counts"]
    out = [f"Conformance: {gname} against \"{res['refarch_label']}\" ({pathlib.Path(res['refarch']).name}), "
           f"picked by {res['picked_by']}",
           (f"{c['deviations']} deviation{'s' if c['deviations'] != 1 else ''}" if c["deviations"] else
            "No deviations found") + f"; {c['met']} requirement{'s' if c['met'] != 1 else ''} met, {c['partly']} "
           f"partly, {c['not_found']} not found.", ""]
    if res["targets"]:
        out.append("Targets")
        for t in res["targets"]:
            if t["status"] == "not stated":
                out.append(f"  - {t['metric']}: NOT STATED in the design; the reference: {t['reference']} "
                           f"({t['reference_where']})")
            else:
                mark = {"weaker": "WEAKER", "stricter": "stricter", "same": "same", "different": "DIFFERENT"}[t["status"]]
                out.append(f"  - {t['metric']}: {t['gds']} in the design ({t['where']}); the reference: "
                           f"{t['reference']}. {mark}")
        out.append("")
    if res["requirements"]:
        out.append("Requirements")
        order = {"not found": 0, "partly": 1, "met": 2}
        shown = 0
        for r in sorted(res["requirements"], key=lambda r: order[r["status"]]):
            if r["status"] == "met" and not show_all:
                continue
            tag = {"not found": "NOT MET", "partly": "partly ", "met": "met    "}[r["status"]]
            line = f"  - {tag} \"{r['text']}\" ({r['where']})"
            if r["missing"] and r["status"] != "met":
                line += f". Not in the design: {', '.join(r['missing'][:6])}"
            out.append(line)
            if r["evidence"] and r["status"] != "met":
                ev = r["evidence"]["text"]
                out.append(f"      closest in the design: \"{ev[:180]}{'...' if len(ev) > 180 else ''}\" "
                           f"({r['evidence']['section']})")
            shown += 1
        if c["met"] and not show_all:
            out.append(f"  - and {c['met']} met (--all lists them)")
        out.append("")
    comp = res["components"]
    if comp["missing"] or comp["added"] or comp["used"]:
        out.append("Components")
        if comp["used"]:
            out.append("  - in both: " + ", ".join(comp["used"][:15]))
        if comp["missing"]:
            out.append("  - in the reference, not in the design: " + ", ".join(comp["missing"]))
        if comp["added"]:
            out.append("  - in the design, not named by the reference: " + ", ".join(comp["added"]))
        out.append("")
    if res["exceptions"]:
        out.append("Proposed exception register entries (candidates; nothing is added; run the ones you agree with):")
        out += [f"  {x}" for x in res["exceptions"]]
        out.append("")
    out.append("Checked by key terms, numbers, and names, not by reading for meaning: confirm each deviation in the "
               "documents before it goes on the register.")
    return "\n".join(out) + "\n"
