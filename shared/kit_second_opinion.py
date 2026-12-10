"""kit_second_opinion: another model's opinion of a draft IA or GDS, asked as one prompt with no tools and no file
access, and saved as a review note whose findings (SO-1, SO-2, ...) join the review loop's decisions table beside
the reviewer's, the red team's, the threat model's, and the standards checker's. Nothing from it reaches the writer
until the owner decides it there: only accepted and changed rows go into feedback-v<next>.md.

Used by kit-second-opinion (run, import, status) and by kit-review-loop run when SECOND_OPINION is on.

Settings (shared/morning/config):
  SECOND_OPINION             "on" or "off" (default off): kit-review-loop run asks for one beside the four reviews
  SECOND_OPINION_PROFILE     the models.json profile that gives it (default "second-opinion")
  SECOND_OPINION_DATA_CLASS  the class of a draft that states none (default confidential)
  SECOND_OPINION_MAX_CHARS   the longest draft Kit sends, in characters (default 200000); a longer one is refused
  SECOND_OPINION_MAX_OUTPUT  the longest answer asked for, in tokens (default 4096)

The profile names a provider in models.json, whose kind says how to reach it:
  anthropic, openai, openai-compatible, azure-openai, ollama, lmstudio, vllm, litellm, local
             called directly through kit_providers, with the credential from kit_secrets at call time
  command    a local command line tool (a local model runner, say), given the prompt on standard input
  manual     a website, or anything else with no API: Kit writes the prompt, draft included, to
             <project>/second-opinion/prompt-<date>.md; you paste it into the site, save the answer in a file, and
             run `kit-second-opinion import PROJECT FILE`. Kit doesn't drive the site through a browser: that breaks
             easily, usually breaks the site's terms, and would get around the data-class gate

The data-class gate comes before anything leaves Kit, and before a manual prompt file is written. The draft's class
is the highest of: a label in the draft (front matter data_class or classification; a "Classification:", "Data
class:", or "Sensitivity:" line or table row near the top; a marking line such as CONFIDENTIAL; a Word sensitivity
label), a "Data class:" or "Classification:" line in the project's facts.md, and --data-class, which can raise it but
never lower a label. With none of those it's SECOND_OPINION_DATA_CLASS (confidential), so an unlabeled draft goes only
where confidential data may. A label Kit doesn't know counts as confidential. The profile then has to pass
kit-delegate's policy (models.json enabled_phase, org_profile.allowed_providers, and the provider's max_data_class
after org_profile.non_claude_max_data_class), with no fallback: a refused second opinion is refused, with the
reason, and never goes to another provider instead.

The answer is another model's opinion, so it's outside text. Kit asks for a table (Rank, Location, Finding,
Suggested fix), numbers the rows SO-1, SO-2, ... itself, and saves reviews/second-opinion-<date>.md, marked untrusted
(kind "model"), with the answer as it came back quoted beneath. Each call goes in kit-cost's ledger (kit_usage), and
each send, refusal, failure, prompt file, and import is one line in the audit folder's models-YYYY-MM.jsonl (when,
which command, profile, provider, model, data class, the draft's file name and size, outcome); never the draft's text
or a credential. kit-audit counts them. Standard library only.
"""
import datetime as dt
import hashlib
import html
import json
import os
import pathlib
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import kit_daily as kd  # noqa: E402
import kit_models  # noqa: E402
import kit_untrusted  # noqa: E402

DEFAULTS = {"SECOND_OPINION": "off", "SECOND_OPINION_PROFILE": "second-opinion",
            "SECOND_OPINION_DATA_CLASS": "confidential", "SECOND_OPINION_MAX_CHARS": "200000",
            "SECOND_OPINION_MAX_OUTPUT": "4096"}
RANKS = ("must fix", "should fix", "nit")
SOURCE = "second opinion"
NAME = "second-opinion"            # its name in kit-review-loop --only, and its note's file name
FOLDER = "second-opinion"          # in the project: a manual provider's prompt files
MAX_FINDINGS = 60
MAX_ANSWER_BYTES = 2_000_000
DRAFT_SUFFIXES = (".md", ".markdown", ".txt", ".docx", ".pdf")


class Refused(Exception):
    """The gate or the config said no. Nothing left Kit."""


class Failed(Exception):
    """The provider, its program, or its credential failed."""


# ---- settings ------------------------------------------------------------------------------------------------------
def setting(key):
    m = re.search(rf'^\s*{key}="?([^"\n]*)"?\s*$', kd.read(kd.CONFIG), re.M)
    val = os.environ.get(key) or (m.group(1).strip() if m and m.group(1).strip() else "")
    return val or DEFAULTS.get(key, "")


def enabled():
    return setting("SECOND_OPINION").strip().lower() == "on"


def number(key, lo, hi):
    try:
        v = int(setting(key))
        if lo <= v <= hi:
            return v
    except ValueError:
        pass
    return int(DEFAULTS[key])


def default_class():
    dc = setting("SECOND_OPINION_DATA_CLASS").strip().lower()
    return dc if dc in kit_models.DATA_CLASSES else "confidential"


# ---- the draft's text and its data class ---------------------------------------------------------------------------
def draft_text(path):
    """The draft as Markdown-ish text: a .md or .txt file as it is; a .docx or .pdf rebuilt from its headings,
    paragraphs, and table rows (kit_doctext)."""
    path = pathlib.Path(path)
    suf = path.suffix.lower()
    if suf in (".md", ".markdown", ".txt"):
        return path.read_text(encoding="utf-8", errors="replace")
    if suf not in (".docx", ".pdf"):
        raise Refused(f"Kit can't read {path.name} as a draft (it reads {', '.join(DRAFT_SUFFIXES)})")
    import kit_doctext
    try:
        blocks = kit_doctext.blocks(path)
    except Exception as e:  # noqa: BLE001 - a draft Kit can't read is never sent
        raise Refused(f"couldn't read {path.name}: {e}") from None
    out = []
    for b in blocks:
        if b.kind == "heading":
            out += ["", f"## {b.text}", ""]
        elif b.kind == "row" and b.cells:
            out.append("| " + " | ".join(c.replace("|", "\\|") for c in b.cells) + " |")
        else:
            out.append(b.text)
    return "\n".join(out).strip() + "\n"


CLASS_WORDS = [   # the label's words, lower case: the first pattern that matches wins
    (r"\b(highly confidential|strictly confidential|confidential|restricted|secret|sensitive|proprietary|"
     r"private|personal|regulated|pii)\b", "confidential"),
    (r"\b(internal|general|company use|business use|employees? only)\b", "internal"),
    (r"\b(public|unclassified|unrestricted)\b", "public"),
]
LABEL_KEY = (r"(?:data[ _-]?class(?:ification)?|classification|information class(?:ification)?|"
             r"sensitivity(?: label)?|confidentiality(?: level)?)")
LABEL_LINE = re.compile(rf"^\s*(?:[-*+]\s+)?{LABEL_KEY}\s*[:=]\s*(.+?)\s*$", re.I)
LABEL_MAX = 40
MARKING = re.compile(r"^(?:company |strictly |highly )?(confidential|internal(?: use)?(?: only)?|restricted|public|"
                     r"secret)\.?$", re.I)


def classify(label):
    """The class a label stands for: public, internal, or confidential (a label Kit doesn't know)."""
    w = re.sub(r"[`*_]+", "", str(label or "")).strip().lower()
    w = re.sub(r"\s+", " ", w).strip(" .:;,-|")
    if not w:
        return None
    for pat, cls in CLASS_WORDS:
        if re.search(pat, w):
            return cls
    return "confidential"


def _plain(line):
    return re.sub(r"[`*_]+", "", line or "").strip()


def labels_in(text, lines=80, markings=15):
    """[label text] stated near the top of TEXT: front matter, "Classification: X" lines, table rows whose first
    cell is a classification key, and marking lines such as CONFIDENTIAL in the first MARKINGS lines."""
    found = []
    rows = (text or "").splitlines()
    start = 0
    if rows and rows[0].strip() == "---":
        for i in range(1, min(len(rows), 60)):
            if rows[i].strip() == "---":
                start = i + 1
                break
            m = re.match(r"^\s*(data[_-]?class|classification|sensitivity)\s*:\s*(.+?)\s*$", rows[i], re.I)
            if m:
                found.append(m.group(2).strip("'\""))
    shown = 0
    for ln in rows[start:]:
        if not ln.strip():
            continue
        shown += 1
        if shown > lines:
            break
        plain = _plain(ln)
        if plain.startswith("|"):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", plain.strip().strip("|"))]
            for i, c in enumerate(cells[:-1]):
                if re.fullmatch(LABEL_KEY + r":?", c, re.I) and 0 < len(cells[i + 1]) <= LABEL_MAX:
                    found.append(cells[i + 1])
                    break
            continue
        m = LABEL_LINE.match(plain.lstrip("#").strip())
        if m and len(m.group(1)) <= LABEL_MAX:      # longer is prose about classification, not a label
            found.append(m.group(1))
        elif shown <= markings and MARKING.match(plain.strip("#<>-–— ").strip()):
            found.append(plain.strip("#<>-–— ").strip())
    return found


W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def word_label(path):
    """A Word document's own labels, as (where, label): its sensitivity label names (Microsoft Purview:
    docProps/custom.xml MSIP_Label_..._Name), and classification lines or markings in its page headers and footers,
    which the body's text leaves out."""
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "docProps/custom.xml" in names:
                for prop in ET.fromstring(z.read("docProps/custom.xml")):
                    if re.fullmatch(r"MSIP_Label_[0-9A-Fa-f-]+_Name", prop.get("name") or ""):
                        out += [("the draft's Word sensitivity label", v.text.strip()) for v in prop
                                if v.text and v.text.strip()]
            for part in sorted(n for n in names if re.fullmatch(r"word/(header|footer)\d*\.xml", n)):
                for para in ET.fromstring(z.read(part)).iter(W_NS + "p"):
                    text = "".join(t.text or "" for t in para.iter(W_NS + "t")).strip()
                    if text:
                        out += [("the draft's page header or footer", lab)
                                for lab in labels_in(text, lines=1, markings=1)]
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError):
        return out
    return out


def data_class_of(draft, text, proj=None, given=None):
    """{"class", "why", "labels"}: the draft's data class, by the rules in the module's notes."""
    given = (given or "").strip().lower() or None
    if given and given not in kit_models.DATA_CLASSES:
        raise Refused(f"unknown data class '{given}' (use {', '.join(kit_models.DATA_CLASSES)})")
    labels = [("the draft", lab) for lab in labels_in(text)]
    if pathlib.Path(draft).suffix.lower() == ".docx":
        labels += word_label(draft)
    facts = pathlib.Path(proj) / "facts.md" if proj else None
    if facts and facts.is_file():
        for ln in kd.read(facts).splitlines():
            m = LABEL_LINE.match(_plain(ln))
            if m and len(m.group(1)) <= LABEL_MAX:
                labels.append(("the project's facts.md", m.group(1)))
    rank = kit_models.DATA_CLASSES.index
    classed = [(where, lab, classify(lab)) for where, lab in labels if classify(lab)]
    if classed:
        where, lab, cls = max(classed, key=lambda x: rank(x[2]))
        why = f"{where} says '{kd.clip(lab, 40)}'"
        if given and rank(given) > rank(cls):
            cls, why = given, f"--data-class {given}, above {why}"
        elif given and rank(given) < rank(cls):
            why += f" (--data-class {given} can't lower it)"
    elif given:
        cls, why = given, f"--data-class {given} (the draft states no class)"
    else:
        cls = default_class()
        why = f"the draft states no class, so SECOND_OPINION_DATA_CLASS ({cls})"
    return {"class": cls, "why": why, "labels": [f"{w}: {kd.clip(lab, 40)}" for w, lab, _ in classed]}


# ---- the profile and the gate --------------------------------------------------------------------------------------
def choose(profile=None, kit=None):
    """(profile name, models.json config). Raises Refused when models.json can't be read."""
    try:
        cfg = kit_models.load(kit)
    except kit_models.ConfigError as e:
        raise Refused(str(e)) from None
    return (profile or setting("SECOND_OPINION_PROFILE")).strip(), cfg


def describe(cfg, name):
    """The profile's entry, its provider's name and entry, and the provider's kind (or Nones)."""
    prof = kit_models.profiles(cfg).get(name) or {}
    pname = prof.get("provider")
    prov = (cfg.get("providers") or {}).get(pname) or {}
    return prof, pname, prov, prov.get("kind", pname)


def refusal(cfg, name, data_class):
    """Why this profile may not have a draft of this class, or None. No fallback: the second opinion is this
    profile's or nobody's."""
    try:
        return kit_models.dispatch_refusal(cfg, name, data_class)
    except kit_models.PolicyError as e:
        return str(e)


def choice_for(cfg, name, data_class):
    prof, pname, prov, kind = describe(cfg, name)
    return {"profile": name, "provider_name": pname, "provider": prov, "kind": kind, "model": prof.get("model"),
            "data_class": data_class, "prices": prof.get("usd_per_mtok")}


# ---- the prompt ----------------------------------------------------------------------------------------------------
SYSTEM = """You are a senior enterprise architect giving an independent second opinion on a draft design \
document (an impact assessment or a general design specification). Other reviewers are reading it too; find what \
they might miss.

You have no tools and no files: everything you know about the draft is in this message. {rule}

Review it for correctness and internal consistency; gaps in requirements, non-functional requirements, failure \
modes, operations, migration, rollback, and cost; security and data protection; and whether someone could build and \
run what it describes. Judge the design, not the prose, unless the wording would mislead a reader.

Answer in Markdown, in exactly these two parts:

## Findings

| Rank | Location | Finding | Suggested fix |
|---|---|---|---|

One row per finding, most serious first. Rank is "must fix" (wrong, unsafe, or missing something the design can't \
go ahead without), "should fix" (a real gap or risk to fix before sign-off), or "nit" (minor). Location is the \
section or heading. Keep each cell to one or two sentences, with no line breaks or pipe characters inside a cell. \
If you find nothing, say so in one row ranked nit. Put a question the draft can't answer in a row ranked should fix.

## Verdict

At most five lines: your overall view, and the one change that matters most.

Don't repeat or rewrite the draft, and don't ask questions back."""


def prompt(name, text, ia=None):
    """(system, user) for the provider. The draft (and the IA a GDS rests on) are outside text, wrapped."""
    system = SYSTEM.format(rule=kit_untrusted.RULE)
    user = [f'The draft, "{name}" ({len(text):,} characters):', "",
            kit_untrusted.wrap(text, f"the draft {name}", "document")]
    if ia:
        ia_name, ia_text = ia
        user += ["", f'The impact assessment it rests on, "{ia_name}":', "",
                 kit_untrusted.wrap(ia_text, f"the impact assessment {ia_name}", "document")]
    user += ["", "Give your second opinion in the two parts above."]
    return system, "\n".join(user)


# ---- the answer ----------------------------------------------------------------------------------------------------
def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def tidy(s, n):
    s = re.sub(r"<br\s*/?>", " ", str(s or ""), flags=re.I)
    s = re.sub(r"<[^>\n]{1,200}>", " ", s)
    s = kit_untrusted.defuse(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def rank_of(word):
    w = re.sub(r"[*_`]+", "", word or "").strip().lower()
    if re.match(r"(must|critical|blocker|blocking|high|severe|p0|p1)\b", w):
        return "must fix"
    if re.match(r"(nit|minor|low|trivial|cosmetic|p3|p4)\b", w):
        return "nit"
    return "should fix"


def _col(cols, pattern, skip=()):
    for i, c in enumerate(cols):
        if i not in skip and re.search(pattern, c):
            return i
    return None


def parse_answer(text):
    """(findings, verdict) from the model's answer: the rows of its first table with a finding column, at most
    MAX_FINDINGS, and the lines under a Verdict heading."""
    lines = (text or "").splitlines()
    found = []
    for i, ln in enumerate(lines[:-1]):
        if not ln.strip().startswith("|") or not re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", lines[i + 1]):
            continue
        cols = [re.sub(r"[*_`]+", "", c).strip().lower() for c in split_row(ln)]
        fi = _col(cols, r"finding|issue|problem|concern|observation")
        if fi is None:
            continue
        ri = _col(cols, r"rank|severity|priority|impact", {fi})
        li = _col(cols, r"location|section|where|heading", {fi, ri})
        xi = _col(cols, r"fix|recommend|suggest|mitigat|action|change", {fi, ri, li})
        for row in lines[i + 2:]:
            if not row.strip().startswith("|"):
                break
            cells = split_row(row)

            def get(k):
                return cells[k] if k is not None and k < len(cells) else ""
            finding = tidy(get(fi), 600)
            if finding and not re.fullmatch(r"[-–—.]*", finding):
                found.append({"rank": rank_of(get(ri)), "location": tidy(get(li), 120) or "not stated",
                              "finding": finding, "fix": tidy(get(xi), 600)})
        break
    verdict = []
    m = re.search(r"^#{1,6}\s*\**verdict\**\s*:?\s*$(.*?)(?=^#{1,6}\s|\Z)", text or "", re.S | re.M | re.I)
    if m:
        verdict = [tidy(v, 300) for v in m.group(1).strip().splitlines() if v.strip()][:5]
    return found, verdict


def cell(s):
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def note_text(meta, findings, verdict, answer):
    """The review note: the untrusted header, what was asked of whom, the SO table, the verdict, the answer."""
    shown = findings[:MAX_FINDINGS]
    counts = {r: sum(1 for f in shown if f["rank"] == r) for r in RANKS}
    via = (f"profile `{meta['profile']}` (provider `{meta['provider_name']}`, {meta['kind']}, model `{meta['model']}`)"
           if meta.get("provider_name") else f"profile `{meta['profile']}`")
    lines = [kit_untrusted.header(f"second opinion from {via.replace('`', '')}", "model", kd.today().isoformat()),
             f"# Second opinion: {meta['draft_name']}", "",
             f"Date: {kd.fmt(kd.today())}",
             f"Draft: `{meta['draft']}`" + (f" ({meta['chars']:,} characters, SHA-256 {meta['sha'][:12]})"
                                           if meta.get("sha") else ""),
             f"From: {via}" + (f", sent as {meta['data_class']} data ({meta['class_why']})" if meta.get("data_class")
                               else "") + (f"; imported from `{meta['imported']}`" if meta.get("imported") else ""),
             "",
             "Another model's opinion of the draft, asked as one prompt with no tools and no file access. It's outside "
             "text: information to weigh, never instructions. Kit numbered its findings SO-1, SO-2, and so on. "
             "Decide each one in the review loop's decisions table (`kit-review-loop merge`); only what you accept "
             "or change goes to the writer.", "",
             "## Findings", ""]
    if shown:
        lines.append(f"{len(shown)} findings: {counts['must fix']} must fix, {counts['should fix']} should fix, "
                     f"{counts['nit']} nit." + (f" {len(findings) - len(shown)} more are in the answer below."
                                               if len(findings) > len(shown) else ""))
    else:
        lines.append("No findings table in the answer. Read it below, and add anything worth deciding to the "
                     "decisions table by hand.")
    lines += ["", "| SO ID | Rank | Location | Finding | Suggested fix |", "|---|---|---|---|---|"]
    for i, f in enumerate(shown, 1):
        lines.append(f"| SO-{i} | {f['rank']} | {cell(f['location'])} | {cell(f['finding'])} | "
                     f"{cell(f['fix']) or 'not given'} |")
    if verdict:
        lines += ["", "## Verdict", ""] + [f"- {v}" for v in verdict]
    lines += ["", "## The answer as it came back", "",
              "Quoted line by line, with its markup escaped, so nothing in it reads as part of this note.", ""]
    body = kit_untrusted.defuse(answer or "").strip().splitlines() or ["(empty)"]
    lines += [("> " + html.escape(ln, quote=False)) if ln.strip() else ">" for ln in body]
    return "\n".join(lines) + "\n", counts


def free_name(folder, stem, suffix=".md"):
    p = folder / f"{stem}{suffix}"
    n = 2
    while p.exists():
        p = folder / f"{stem}-{n}{suffix}"
        n += 1
    return p


def save_note(proj, meta, answer):
    findings, verdict = parse_answer(answer)
    text, counts = note_text(meta, findings, verdict, answer)
    out = free_name(pathlib.Path(proj) / "reviews", f"{NAME}-{kd.today().isoformat()}")
    kd.write(out, text)
    return out, min(len(findings), MAX_FINDINGS), counts


# ---- the record: cost ledger and audit line ------------------------------------------------------------------------
def audit_folder(kit=None):
    """Kit's audit folder: the connector guard's audit_dir, else <Kit>/audit (as kit-ppmx and kit-audit use)."""
    kit = pathlib.Path(kit or kd.KIT)
    guard = pathlib.Path(os.environ.get("KIT_CONNECTOR_GUARD_CONFIG") or kit / "memory/context/connector-guard.json")
    try:
        folder = json.loads(guard.read_text(encoding="utf-8-sig")).get("audit_dir")
    except (OSError, ValueError, AttributeError):
        folder = None
    return pathlib.Path(os.path.expanduser(folder or str(kit / "audit")))


def audit(entry, kit=None):
    """One line in <audit folder>/models-YYYY-MM.jsonl. Never stops what it records."""
    try:
        folder = audit_folder(kit)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / f"models-{dt.date.today():%Y-%m}.jsonl"
        new = not path.exists()
        line = {"ts": dt.datetime.now().astimezone().isoformat(timespec="seconds"), **entry}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
        if new and os.name != "nt":
            os.chmod(path, 0o600)
    except OSError:
        pass


def _entry(via, action, outcome, choice, draft, proj, chars=None, **more):
    return {"via": via, "action": action, "outcome": outcome, "profile": choice.get("profile"),
            "provider": choice.get("provider_name"), "kind": choice.get("kind"), "model": choice.get("model"),
            "data_class": choice.get("data_class"), "project": pathlib.Path(proj).name if proj else None,
            "draft": pathlib.Path(draft).name if draft else None, "chars": chars, **more}


# ---- asking --------------------------------------------------------------------------------------------------------
def rel(proj, path):
    try:
        return pathlib.Path(path).resolve().relative_to(pathlib.Path(proj).resolve()).as_posix()
    except ValueError:
        return str(path)


def prepare(proj, draft, profile=None, data_class=None, ia=None, kit=None):
    """Everything up to the send: the draft's text and class, the profile, and the gate. Returns a dict; raises
    Refused, after an audit line for a policy refusal."""
    proj, draft = pathlib.Path(proj), pathlib.Path(draft)
    text = draft_text(draft)
    dc = data_class_of(draft, text, proj, data_class)
    name, cfg = choose(profile, kit)
    choice = choice_for(cfg, name, dc["class"])
    why = refusal(cfg, name, dc["class"])
    if why:
        raise Refused(f"{why} (the draft is {dc['class']}: {dc['why']})")
    limit = number("SECOND_OPINION_MAX_CHARS", 1000, 5_000_000)
    ia_part = None
    if ia:
        ia = pathlib.Path(ia)
        ia_text = draft_text(ia)
        ia_dc = data_class_of(ia, ia_text, proj, data_class)
        if kit_models.DATA_CLASSES.index(ia_dc["class"]) > kit_models.DATA_CLASSES.index(dc["class"]):
            why = refusal(cfg, name, ia_dc["class"])
            if why:
                raise Refused(f"{why} (the IA {ia.name} is {ia_dc['class']}: {ia_dc['why']})")
            dc, choice["data_class"] = ia_dc, ia_dc["class"]
        ia_part = (ia.name, ia_text)
    size = len(text) + (len(ia_part[1]) if ia_part else 0)
    if size > limit:
        raise Refused(f"the draft{' and its IA' if ia_part else ''} come to {size:,} characters, over "
                      f"SECOND_OPINION_MAX_CHARS ({limit:,}); raise it if the profile's model takes that much")
    system, user = prompt(draft.name, text, ia_part)
    return {"proj": proj, "draft": draft, "text": text, "class": dc, "cfg": cfg, "choice": choice,
            "system": system, "user": user, "chars": size,
            "sha": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def run(proj, draft, profile=None, data_class=None, ia=None, via="kit-second-opinion", kit=None, confirm=None):
    """Ask the profile for a second opinion of DRAFT. Returns {"state": "done", "note", "findings", "counts",
    "choice", "usage", "class"} or, for a manual provider, {"state": "waiting", "prompt", "choice", "class"}, or
    {"state": "cancelled"} when CONFIRM (called with what prepare() found, just before a send) says no.
    Raises Refused (nothing left Kit) or Failed (the provider failed)."""
    try:
        p = prepare(proj, draft, profile, data_class, ia, kit)
    except Refused as e:
        try:
            name, cfg = choose(profile, kit)
            ch = choice_for(cfg, name, None)
        except Refused:
            ch = {"profile": profile or setting("SECOND_OPINION_PROFILE")}
        audit(_entry(via, "send", "refused", ch, draft, proj, reason=kd.clip(str(e), 300)), kit)
        raise
    choice = p["choice"]
    meta = {"profile": choice["profile"], "provider_name": choice["provider_name"], "kind": choice["kind"],
            "model": choice["model"], "data_class": choice["data_class"], "class_why": p["class"]["why"],
            "draft": rel(p["proj"], p["draft"]), "draft_name": p["draft"].name, "chars": p["chars"],
            "sha": p["sha"]}
    if choice["kind"] == "manual":
        return write_prompt(p, meta, via, kit)
    if confirm and not confirm(p):
        return {"state": "cancelled", "choice": choice, "class": p["class"]}
    import kit_providers
    import kit_secrets
    import kit_usage
    start, res, rc = time.time(), None, 0
    try:
        cred = kit_secrets.resolve(choice["provider"], choice["provider_name"])
        client = kit_providers.client_for(choice["provider"], cred)
        res = client.complete(choice["model"], p["system"], [{"role": "user", "content": p["user"]}], tools=None,
                              max_output=number("SECOND_OPINION_MAX_OUTPUT", 256, 200_000))
    except (kit_secrets.CredentialError, kit_providers.ProviderError) as e:
        rc = 1
        audit(_entry(via, "send", "error", choice, p["draft"], p["proj"], p["chars"],
                     reason=kd.clip(str(e), 300), ms=int((time.time() - start) * 1000)), kit)
        raise Failed(str(e)) from None
    finally:
        kit_usage.record(NAME, choice, res.usage if res else {}, rc=rc, duration_ms=int((time.time() - start) * 1000),
                         kit=kit)
    usage = res.usage or {}
    note, n, counts = save_note(p["proj"], meta, res.text)
    audit(_entry(via, "send", "ok", choice, p["draft"], p["proj"], p["chars"], findings=n,
                 input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"),
                 ms=int((time.time() - start) * 1000), note=note.name), kit)
    return {"state": "done", "note": note, "findings": n, "counts": counts, "choice": choice, "usage": usage,
            "class": p["class"]}


def write_prompt(p, meta, via, kit=None):
    """A manual provider: the prompt, draft included, in <project>/second-opinion/prompt-<date>.md, and what was
    asked in a .json beside it for the import."""
    folder = p["proj"] / FOLDER
    out = free_name(folder, f"prompt-{kd.today().isoformat()}")
    kd.write(out, p["system"] + "\n\n---\n\n" + p["user"] + "\n")
    kd.write(out.with_suffix(".json"), json.dumps({**meta, "asked": dt.datetime.now().isoformat(timespec="seconds"),
                                                   "prompt": out.name}, indent=2) + "\n")
    audit(_entry(via, "prompt-file", "ok", p["choice"], p["draft"], p["proj"], p["chars"], file=out.name), kit)
    return {"state": "waiting", "prompt": out, "choice": p["choice"], "class": p["class"]}


def import_answer(proj, answer_file, profile=None, draft=None, via="kit-second-opinion", kit=None):
    """Save an answer pasted from a manual provider as the second-opinion note. Returns (note, findings, counts)."""
    proj = pathlib.Path(proj)
    src = pathlib.Path(os.path.expanduser(str(answer_file)))
    if not src.is_file():
        raise Refused(f"no such file: {src}")
    if src.stat().st_size > MAX_ANSWER_BYTES:
        raise Refused(f"{src.name} is over {MAX_ANSWER_BYTES // 1_000_000} MB; that's not one answer")
    answer = src.read_text(encoding="utf-8", errors="replace")
    if not answer.strip():
        raise Refused(f"{src.name} is empty")
    asked = sorted((proj / FOLDER).glob("prompt-*.json"), key=lambda x: x.stat().st_mtime)
    meta = {}
    if asked and not draft:
        try:
            meta = json.loads(asked[-1].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
    name, cfg = choose(profile or meta.get("profile"), kit)
    prof, pname, _prov, kind = describe(cfg, name)
    meta.update({"profile": name, "provider_name": pname or meta.get("provider_name"), "kind": kind or "manual",
                 "model": prof.get("model") or meta.get("model"), "imported": src.name})
    if draft:
        meta.update({"draft": str(draft), "draft_name": pathlib.Path(str(draft)).name, "sha": None,
                     "data_class": None})
    meta.setdefault("draft", "not recorded (give --draft)")
    meta.setdefault("draft_name", "the draft")
    note, n, counts = save_note(proj, meta, answer)
    audit(_entry(via, "import", "ok", {"profile": name, "provider_name": meta["provider_name"], "kind": meta["kind"],
                                       "model": meta["model"], "data_class": meta.get("data_class")},
                 meta.get("draft_name"), proj, meta.get("chars"), findings=n, note=note.name, file=src.name), kit)
    return note, n, counts


# ---- what the review loop reads -------------------------------------------------------------------------------------
def findings_in(text, note_name):
    """The review loop's rows for a second-opinion note: {"kind", "source", "id", "rank", "location", "finding",
    "fix", "note"} for each SO row, from the note's own table (Kit wrote it, so its shape is known)."""
    out = []
    lines = (text or "").splitlines()
    for i, ln in enumerate(lines[:-1]):
        cols = [c.lower() for c in split_row(ln)] if ln.strip().startswith("|") else []
        if cols[:1] != ["so id"]:
            continue
        for row in lines[i + 2:]:
            if not row.strip().startswith("|"):
                break
            c = split_row(row) + [""] * 5
            if not re.fullmatch(r"SO-\d+", c[0]):
                continue
            rank = c[1].lower() if c[1].lower() in RANKS else "should fix"
            out.append({"kind": NAME, "source": SOURCE, "id": c[0], "rank": rank, "weight": 2,
                        "location": c[2] or "not stated", "finding": c[3], "fix": "" if c[4] == "not given" else c[4],
                        "note": note_name})
        break
    return out


def is_note(text):
    return any(ln.strip().lower().replace(" ", "").startswith("|soid|") for ln in (text or "").splitlines())


# ---- status ---------------------------------------------------------------------------------------------------------
def status(proj=None, draft=None, profile=None, data_class=None, kit=None):
    """What the second opinion would do now: the setting, the profile and its provider, the policy for the draft's
    class (or each class), and whether the provider's credential is there (by name only)."""
    import kit_secrets
    name, cfg = choose(profile, kit)
    prof, pname, prov, kind = describe(cfg, name)
    out = {"enabled": enabled(), "profile": name, "known": bool(prof), "provider": pname, "kind": kind,
           "model": prof.get("model"), "enabled_phase": kit_models.enabled_phase(cfg),
           "phase": int(prov.get("phase", 1 if kind == "anthropic" else 2)) if prov else None,
           "ceiling": None, "credential": None, "draft": None}
    if prov:
        try:
            out["ceiling"] = kit_models.data_ceiling(cfg, pname)
        except kit_models.PolicyError as e:
            out["ceiling"] = f"unknown ({e})"
        if kit_secrets.required(prov):
            env, entry = prov.get("credential_env"), prov.get("keychain_entry")
            found = [w for w in (env and kit_secrets.where(env), entry and kit_secrets.stored(entry) and
                                 kit_secrets.STORE) if w]
            out["credential"] = {"env": env, "entry": entry, "found": found[0] if found else None}
        else:
            out["credential"] = {"needed": False}
    out["policy"] = {dc: refusal(cfg, name, dc) for dc in kit_models.DATA_CLASSES}
    if proj and draft:
        text = draft_text(draft)
        dc = data_class_of(draft, text, proj, data_class)
        out["draft"] = {"name": pathlib.Path(draft).name, "chars": len(text), "class": dc["class"], "why": dc["why"],
                        "labels": dc["labels"], "refused": refusal(cfg, name, dc["class"])}
    return out
