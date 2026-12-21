#!/usr/bin/env python3
"""kit-textback's test mode changes nothing (1.8.40, the 1.8.39 review's N08): `kit-textback test "Kit more"` shows the
page of held alerts it would send and leaves them held, and `test "Kit skip upkeep"` (or less, or more SECTION)
records no tuning vote. Every file in a throwaway Kit is compared before and after each preview; the logs aside.

  python3 tests/test_textback_dry.py
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-textback"
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))


def state(kit):
    out = {}
    for p in sorted(kit.rglob("*")):
        rel = p.relative_to(kit).as_posix()
        if p.is_file() and not rel.startswith(".install/logs/") and "__pycache__" not in rel:
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def main():
    if os.name == "nt":
        print("skip: kit-textback is macOS only")
        return 0
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-textback-dry-"))
    try:
        kit = tmp / "kit"
        (kit / ".install/state").mkdir(parents=True)
        (kit / ".install/shared/morning").mkdir(parents=True)
        (kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\nTEXTBACK="on"\n')
        held = kit / ".install/state/restday-held.jsonl"
        held.write_text("".join(json.dumps({"held": "2026-12-19T09:00:00", "until": "2026-12-19T18:00:00",
                                            "kind": "rest day", "source": "test", "text": f"Alert {i}: sample"}) + "\n"
                                for i in (1, 2)))
        env = dict(os.environ, KIT_DIR=str(kit), HOME=str(tmp / "home"))
        for k in ("RESTDAY", "QUIET_HOURS", "REST_DAY"):
            env.pop(k, None)
        before = state(kit)
        outs = {}
        for words in ("Kit more", "Kit skip upkeep", "Kit less trading", "Kit more calendar"):
            r = subprocess.run([sys.executable, str(TOOL), "test", words], capture_output=True, text=True, env=env,
                               timeout=120)
            outs[words] = (r.returncode, r.stdout + r.stderr)
            after = state(kit)
            changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
            check(f"test “{words}” changes no file in Kit", not changed, f"{changed} {outs[words]}")
        code, out = outs["Kit more"]
        check("test “Kit more” shows the page it would send and says nothing was cleared",
              code == 0 and "Alert 1" in out and "nothing cleared" in out, out[:400])
        check("test “Kit skip upkeep” says the vote isn't recorded", "nothing recorded" in outs["Kit skip upkeep"][1],
              outs["Kit skip upkeep"][1][:300])
        check("the held alerts are still there", held.read_text().count("Alert") == 2)
        check("no tuning tally was started", not (kit / ".install/state/brief-tuning.jsonl").exists())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\ntext-back test mode tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
