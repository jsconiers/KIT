"""kit_drafts: write a draft Kit makes without ever writing over one you changed (1.8.44; kit-questions' own rule since
1.8.27, now shared with kit-meetload's travel notes). Standard library only."""
import json
import os
import sys

import kit_save


def save(kit, dest, text):
    """Write a draft Kit made, keeping a digest of what it wrote (.install/state/drafts-written.json). A draft the
    owner has changed since (or one Kit has no digest of) is left as it is: the new one goes beside it as DRAFT-2.md,
    -3, ... (1.8.27). Returns the path written."""
    import hashlib
    store = kit / ".install" / "state" / "drafts-written.json"
    try:
        seen = json.loads(store.read_text(encoding="utf-8"))
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}

    def ours(p):
        try:
            return seen.get(p.name) == hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            return False
    path, n = dest, 1
    while path.exists() and not ours(path):
        n += 1
        path = dest.with_name(f"{dest.stem}-{n}{dest.suffix}")
    kit_save.text(path, text)
    seen["by:" + path.name] = os.path.basename(sys.argv[0] or "")        # which command made it: a closed desk's draft stays out of kit-library everywhere (1.10)
    seen[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    store.parent.mkdir(parents=True, exist_ok=True)
    kit_save.text(store, json.dumps(seen, indent=1, sort_keys=True) + "\n")
    return path
