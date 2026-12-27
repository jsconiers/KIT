"""kit_vendor_base: what every part of kit-vendors stands on (1.9.8): where evaluations live, reading and saving one, dates, and the small helpers. kit-vendors and its parts take these from here."""
import datetime as dt
import json
import re
import sys

import kit_compliance as kc
from kit_vendor_scoring import SECTIONS


try:   # the credential patterns Kit's records use, minus the loose ones ("password: 12 characters" is an answer)
    import kit_records
    STRONG = [(re.compile(p), w) for p, w in kit_records.SECRET_PATTERNS
              if w not in ("credential assignment", "account or card number", "Social Security number")]
except ImportError:  # pragma: no cover
    STRONG = []


PROG = "kit-vendors"
NAME = {k: n for k, n, _, _ in SECTIONS}
PREFIX = {k: p for k, _, p, _ in SECTIONS}


# The default question set: (section, must-have, text). The functional section is yours to write.
QUESTIONS = [
    ("security", True, "Describe how customer data is encrypted at rest and in transit, including key management "
                       "and who holds the keys."),
    ("security", True, "Describe how users sign in: single sign-on (SAML or OpenID Connect), multi-factor "
                       "authentication, and how access is removed when someone leaves."),
    ("security", True, "Which independent assurance reports do you hold (for example SOC 2 Type II or ISO 27001)? "
                       "Give the scope, the auditor, and the date of the latest report."),
    ("security", False, "How do you find and fix vulnerabilities in the product and its dependencies? State your "
                        "patch times by severity."),
    ("security", False, "Describe how you detect and respond to security incidents, and how quickly you tell "
                        "customers about an incident that affects their data."),
    ("security", False, "Where is customer data stored and processed (countries and providers), and which "
                        "subprocessors can reach it?"),
    ("security", False, "How is your staff's access to customer data and production systems controlled, logged, "
                        "and reviewed?"),
    ("security", False, "Can we send audit logs of user and administrator activity to our own security "
                        "monitoring? Describe the format and how often."),
    ("resilience", True, "What recovery time (RTO) and recovery point (RPO) do you commit to, and when and how were "
                         "they last tested?"),
    ("resilience", False, "What availability does the service level agreement commit to, how is it measured, and "
                          "what credits apply when you miss it?"),
    ("resilience", False, "Describe the architecture's redundancy: regions, availability zones, and any single "
                          "point of failure."),
    ("resilience", False, "How are backups taken, protected, and restored, and how often do you test a restore?"),
    ("resilience", False, "Give your availability for the last 12 months and your three largest incidents, with "
                          "their causes."),
    ("resilience", False, "How do you handle capacity and peak load? Describe any limits per customer."),
    ("integration", False, "Describe the APIs (REST, events, files): standards, authentication, rate limits, and "
                           "versioning."),
    ("integration", False, "How do you tell customers about breaking changes, and how long is a deprecated API "
                           "supported?"),
    ("integration", False, "Which identity, monitoring, and ticketing products do you integrate with out of the box?"),
    ("integration", False, "Can the service connect privately to our network (private link, VPN, an on-premises "
                           "agent)? Describe the options."),
    ("integration", False, "Describe the data model, and how we can load and extract data in bulk."),
    ("exit", True, "How do we export all of our data at the end of the contract? Name the formats, how long it "
                   "takes, and any cost."),
    ("exit", True, "How and when is our data deleted after we leave, and what confirmation do you give?"),
    ("exit", False, "What help do you give during a move to another provider, and on what terms?"),
    ("exit", False, "Which parts of the product have no standard equivalent, and how would we replace them?"),
    ("commercial", False, "Describe the pricing model and what drives cost (users, volume, environments), with a "
                          "three-year estimate for our scope."),
    ("commercial", False, "What price increases are allowed at renewal, and how are they capped?"),
    ("commercial", False, "Which support tiers do you offer, with response times by severity and hours of cover?"),
    ("commercial", False, "What are the contract term, the termination rights, and the notice periods?"),
    ("commercial", False, "Give two references from customers of a similar size and industry."),
]


SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,59}$")
QID = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,9}-?\d{1,4}$")
CLOSE = 5.0          # points: a closer margin than this is a close call
REMOVED = "[removed: looked like a credential]"
WORK = "[work]"


def die(msg):
    sys.exit(f"{PROG}: {msg}")


def today():
    return kc.today()


def fmt(d):
    return kc.fmt(d)


def iso_fmt(s):
    d = parse(s)
    return fmt(d) if d else ""


def parse(s):
    if isinstance(s, dt.date):
        return s
    return kc.parse_date(s) if s else None


def clip(s, n):
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def words(s):
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def scrub(text):
    """The text with anything that looks like a credential removed, and how many were."""
    n = 0
    for rx, _ in STRONG:
        text, k = rx.subn(REMOVED, text)
        n += k
    return text, n


# ------------------------------------------------------------------ where evaluations live
def root():
    path = kc.setup_path(None, "Vendor evaluations", "vendor-evaluations", setup="decisions.md")
    if not path:
        die("no place for evaluations: set the library root in memory/context/library.md, or a full path for "
            "\"Vendor evaluations\" in memory/context/decisions.md")
    return path


def folder(slug):
    if not SLUG.match(slug or ""):
        die(f"{slug!r} isn't a slug: lowercase letters, digits, and hyphens, 2 to 60 characters")
    return root() / slug


def load(slug):
    path = folder(slug) / "eval.json"
    if not path.exists():
        die(f"no evaluation {slug!r} in {root()} (kit-vendors list shows them)")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        die(f"can't read {path}: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        die(f"{path} isn't an evaluation file")
    for k in ("vendors", "answers", "scores"):
        data.setdefault(k, [] if k == "vendors" else {})
    data.setdefault("weights", {k: w for k, _, _, w in SECTIONS})
    return data


def save(data):
    kc.write(folder(data["slug"]) / "eval.json", json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def vendor_of(data, name):
    n = (name or "").strip().lower()
    for v in data["vendors"]:
        if v["name"].lower() == n:
            return v
    names = ", ".join(v["name"] for v in data["vendors"]) or "none yet"
    die(f"no vendor {name!r} in {data['slug']} (vendors: {names})")


def norm_qid(q):
    m = re.match(r"^\s*([A-Za-z]+)\s*-?\s*0*(\d+)\s*$", q or "")
    return f"{m.group(1).upper()}-{int(m.group(2))}" if m else (q or "").strip().upper()


def question_of(data, qid):
    want = norm_qid(qid)
    for q in data["questions"]:
        if norm_qid(q["id"]) == want:
            return q
    die(f"no question {qid} in {data['slug']} (kit-vendors questions {data['slug']} lists them)")


def section_key(text):
    t = (text or "").strip().lower()
    for k, n, p, _ in SECTIONS:
        if t in (k, n.lower(), p.lower()) or (len(t) >= 3 and k.startswith(t)):
            return k
    die(f"no section {text!r}: use " + ", ".join(k for k, _, _, _ in SECTIONS))


def next_qid(data, section):
    prefix = PREFIX[section]
    top = 0
    for q in data["questions"]:
        m = re.match(re.escape(prefix) + r"-(\d+)$", q["id"])
        if m:
            top = max(top, int(m.group(1)))
    return f"{prefix}-{top + 1:02d}"


def refuse_credentials(text, what):
    hits = kc.cred_hits(text)
    if hits:
        die(f"refused: the {what} has text that looks like a credential ({', '.join(hits)})")
