#!/usr/bin/env python3
"""A team sync with a peer Kit whose hash chain is empty (shared/kit_transport.py, Cache.sync and
chain_rewritten).

The cache stores each peer's chain length and head. A peer that had published nothing was stored with length 0,
and the next sync looked up hashes[-1]: an IndexError when the peer was still empty, and a false "history was
replaced" warning once it published its first record. Now a stored length of 0 is compared with the genesis head.
Covered: empty to empty, empty to a first record, beside a populated peer whose rewritten history is still caught.
Throwaway folders only.
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile

# Before kit_transport is imported: its default Kit folder (and so the organization profile publish checks) is fixed
# at import, and must be a throwaway one, never the live Kit's sharing-policy.json.
os.environ["KIT_DIR"] = tempfile.mkdtemp(prefix="kit-chain-empty-kit-")

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_records as kr  # noqa: E402
import kit_transport as kt  # noqa: E402

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))


def lesson(kit, local, title):
    stamp = kr.now_iso()
    return {"schema": "lesson", "schema_version": kr.current_version(kr.load_schemas(), "lesson", "1.0"),
            "id": f"{kit}:lesson:{local}", "kit_id": kit, "owner_role": "solutions architect", "project": "general",
            "created": stamp, "updated": stamp, "classification": "internal", "source": f"kit:lessons/{local}.md",
            "body": {"title": title, "rule": "Check the dates before the numbers.",
                     "why": "A wrong date makes every number after it wrong.",
                     "how_to_apply": "Read the date line first."}}


def main():
    base = pathlib.Path(tempfile.mkdtemp(prefix="kit-chain-empty-"))
    schemas = kr.load_schemas()
    try:
        shared = base / "shared"
        full = kt.FolderTransport(shared, "kit-alpha", "shared")
        rec = lesson("kit-alpha", "dates-first", "Dates first")
        check("the fixture record is valid", not kr.validate(rec, schemas), kr.validate(rec, schemas))
        full.publish(rec)
        full.finish()
        empty = kt.FolderTransport(shared, "kit-empty", "shared")
        empty.finish()
        man = json.loads((shared / "kits/kit-empty/manifest.json").read_text()) \
            if (shared / "kits/kit-empty/manifest.json").exists() else None
        check("the empty peer has a manifest with an empty chain", man is not None and man.get("chain") == []
              and man.get("head") == kt.GENESIS, man)

        cache = kt.Cache(base / "cache.db")
        reader = lambda: [kt.FolderTransport(shared, "kit-reader", "shared")]  # noqa: E731
        cache.sync(reader(), schemas)
        try:
            cache.sync(reader(), schemas)
            check("empty to empty: a second sync runs", True)
        except IndexError as ex:
            check("empty to empty: a second sync runs", False, f"IndexError: {ex}")
        warns = cache.warnings()
        check("empty to empty: no history warning", not [w for w in warns if w[0] == "history"], warns)

        first = lesson("kit-empty", "first", "First lesson")
        empty.publish(first)
        empty.finish()
        try:
            cache.sync(reader(), schemas)
            ran = True
        except IndexError as ex:
            ran = False
            check("empty to a first record: the sync runs", False, f"IndexError: {ex}")
        warns = cache.warnings()
        if ran:
            check("empty to a first record: the sync runs", True)
        check("empty to a first record: no false 'history was replaced'",
              not [w for w in warns if w[0] == "history" and w[1] == "kit-empty"], warns)
        got = [r["id"] for r in cache.records()]
        check("empty to a first record: its record is read", "kit-empty:lesson:first" in got, got)

        # the populated peer's rewritten history is still caught
        mpath = shared / "kits/kit-alpha/manifest.json"
        m = json.loads(mpath.read_text())
        second = lesson("kit-alpha", "second", "Second lesson")
        full.publish(second)
        full.finish()
        rec["body"]["rule"] = "Check the dates, then the numbers."
        full.publish(rec)                                   # a change: the chain is add, add, change
        full.finish()
        cache.sync(reader(), schemas)                       # the cache now knows a chain of 3
        m = json.loads(mpath.read_text())
        m["chain"] = kt.extend_chain([], {}, m["files"])    # history rewritten from nothing, in one step
        m["head"] = m["chain"][-1]["hash"]
        mpath.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
        cache.sync(reader(), schemas)
        warns = cache.warnings()
        check("beside them, a populated peer's rewritten history is still reported",
              any(w[0] == "history" and w[1] == "kit-alpha" for w in warns), warns)
        check("and the empty-then-first peer still isn't", not [w for w in warns if w[0] == "history"
                                                                 and w[1] == "kit-empty"], warns)

        # the rule itself
        check("chain_rewritten: nothing stored", not kt.chain_rewritten(None, 0, []))
        check("chain_rewritten: 0 stored, still 0", not kt.chain_rewritten((0, kt.GENESIS), 0, []))
        check("chain_rewritten: 0 stored, now 1", not kt.chain_rewritten((0, kt.GENESIS), 1, ["a" * 64]))
        check("chain_rewritten: 0 stored with a head that isn't genesis",
              kt.chain_rewritten((0, "b" * 64), 1, ["a" * 64]))
        check("chain_rewritten: shorter than stored", kt.chain_rewritten((2, "b" * 64), 1, ["a" * 64]))
        check("chain_rewritten: extends the stored head", not kt.chain_rewritten((1, "a" * 64), 2, ["a" * 64, "c" * 64]))
        check("chain_rewritten: a different entry at the stored length",
              kt.chain_rewritten((1, "b" * 64), 2, ["a" * 64, "c" * 64]))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(f"\nteam chain tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
