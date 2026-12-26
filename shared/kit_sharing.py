#!/usr/bin/env python3
"""kit_sharing: what every way of sharing Kit's records stands on (1.9.7): the organization's sharing policy, and the few things a
transport needs whatever it writes to. Moved out of kit_transport: the SQL transport had to load the folder transport to ask
whether a record may leave, and the folder transport loads the SQL one to offer it, so each imported the other. Both now import
this, and neither the other.

  TransportError, KIT, KIT_ID, canonical(rec), sha256(data), local_id(rec)
  load_policy(kit=None)            memory/context/sharing-policy.json over the defaults. A file that can't be read refuses everything
  root_verdict(transport, policy)  whether the policy allows this transport and shared root at all: None, or why not
  policy_check(rec, transport, policy)   the verdict on one record leaving: None to allow, or why not
  describe_policy(policy)          one line for kit-team status and the health check

kit_transport keeps every one of these names. Standard library only.
"""
import hashlib
import json
import os
import pathlib
import re

KIT = pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit")))
KIT_ID = re.compile(r"[a-z0-9][a-z0-9-]{2,39}")


class TransportError(Exception):
    pass


def canonical(rec):
    """The exact text kit-publish has always written for a record."""
    return json.dumps(rec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def local_id(rec):
    parts = str(rec.get("id", "")).split(":", 2)
    return parts[2] if len(parts) == 3 else ""


# ---------- the organization profile (sharing policy) ----------

LEVELS = {"public": 0, "internal": 1, "confidential": 2}
POLICY_FILE = "memory/context/sharing-policy.json"
DEFAULT_POLICY = {
    "allowed_transports": ["folder"],   # transports records may leave by
    "allowed_roots": [],                # shared roots must start with one of these (empty: any)
    "blocked_root_patterns": [],        # a shared root containing one of these is refused
    "max_classification": {"folder": "internal"},
    "allow_confidential": False,        # confidential records never leave unless this is true
    "outbox_counts_as_leaving": True,   # the outbox is copied to the team by hand, so it's checked too
}


def load_policy(kit=None):
    """The organization profile from memory/context/sharing-policy.json, merged over the defaults.
    A missing file means the defaults (confidential never leaves; internal may). A file that can't be
    read refuses everything, so a broken policy never opens the door."""
    kit = pathlib.Path(kit) if kit else KIT
    pol = dict(DEFAULT_POLICY)
    path = kit / POLICY_FILE
    if not path.exists():
        pol["_source"] = "defaults (no sharing-policy.json)"
        return pol
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as ex:
        return {"_broken": f"{path} can't be read ({ex}); nothing is shared until it's fixed",
                "_source": str(path)}
    pol.update({k: v for k, v in data.items() if not k.startswith("_")})
    pol["_source"] = str(path)
    return pol


def _norm(path):
    return os.path.normcase(str(pathlib.Path(os.path.expanduser(str(path))).resolve()))


def root_verdict(transport, policy=None):
    """Whether the organization profile allows this transport and shared root at all: None or a
    reason. Only the shared layout is a place records leave by."""
    pol = policy or load_policy()
    if pol.get("_broken"):
        return pol["_broken"]
    kind = getattr(transport, "kind", "folder")
    if kind not in [t.lower() for t in pol.get("allowed_transports") or []]:
        return f"transport {kind!r} isn't in allowed_transports ({pol['_source']})"
    if getattr(transport, "layout", "shared") != "shared" or kind != "folder":
        return None
    root = _norm(transport.root)
    for pat in pol.get("blocked_root_patterns") or []:
        if str(pat).lower() in str(transport.root).lower() or str(pat).lower() in root.lower():
            return f"shared root {transport.root} matches blocked pattern {pat!r} ({pol['_source']})"
    allowed = pol.get("allowed_roots") or []
    if allowed and not any(root == _norm(a) or root.startswith(_norm(a).rstrip(os.sep) + os.sep)
                           for a in allowed):
        return (f"shared root {transport.root} isn't under an allowed root "
                f"({', '.join(map(str, allowed))}; {pol['_source']})")
    return None


def policy_check(rec, transport, policy=None):
    """The organization profile's verdict on rec leaving through transport: None to allow, or a
    reason to refuse. Checks the transport and shared root, then the record's classification against
    the transport's ceiling; confidential records never leave unless allow_confidential is true."""
    pol = policy or load_policy()
    if pol.get("_broken"):
        return pol["_broken"]
    if getattr(transport, "layout", "shared") == "outbox" and not pol.get("outbox_counts_as_leaving", True):
        return None
    why = root_verdict(transport, pol)
    if why:
        return why
    cls = str(rec.get("classification") or "internal").lower()
    if cls not in LEVELS:
        return f"unknown classification {cls!r}"
    if cls == "confidential" and not pol.get("allow_confidential"):
        return "confidential records never leave this Kit (allow_confidential is false)"
    kind = getattr(transport, "kind", "folder")
    ceiling = str((pol.get("max_classification") or {}).get(kind, "internal")).lower()
    if LEVELS.get(cls, 9) > LEVELS.get(ceiling, 1):
        return f"classification {cls} is above this transport's limit ({ceiling})"
    return None


def describe_policy(policy=None):
    """One line for kit-team status and the health check."""
    pol = policy or load_policy()
    if pol.get("_broken"):
        return "BROKEN: " + pol["_broken"]
    bits = [f"transports {', '.join(pol.get('allowed_transports') or ['none'])}",
            f"up to {(pol.get('max_classification') or {}).get('folder', 'internal')}",
            "confidential allowed" if pol.get("allow_confidential") else "confidential never leaves"]
    if pol.get("allowed_roots"):
        bits.append(f"{len(pol['allowed_roots'])} allowed root(s)")
    if pol.get("blocked_root_patterns"):
        bits.append("blocked: " + ", ".join(map(str, pol["blocked_root_patterns"])))
    return "; ".join(bits) + f" ({pol['_source']})"
