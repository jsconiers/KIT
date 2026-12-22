#!/usr/bin/env python3
"""kit-sandbox dryrun, the dry-run side-effect detector (1.8.40): every preview and test mode runs against a throwaway
Kit of its own, and any file it created, changed, or removed there is named. Kit's own previews change nothing; a
preview that writes a status file in check mode (the 1.8.39 review's N28) or clears a held queue in test mode (N08)
is caught, path by path; your own desks' previews come from .install/dryrun.d; nothing is written into Kit's folder;
and the throwaway Kits are gone afterwards unless kept. Made-up data only.

Run: python3 tests/test_dryrun.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
TOOL = HERE.parent / "shared" / "bin" / "kit-sandbox"
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-dryrun-test-"))
scratch_tmp = tmp / "temp"
scratch_tmp.mkdir()
live = tmp / "live-kit"                      # stands in for Kit's own folder: only .install/dryrun.d and bin are read
(live / ".install/dryrun.d").mkdir(parents=True)
(live / ".install/bin").mkdir(parents=True)


def run(*args, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
    e.update(KIT_DIR=str(live), TMPDIR=str(scratch_tmp), TEMP=str(scratch_tmp), TMP=str(scratch_tmp))
    e.update(env)
    r = subprocess.run([sys.executable, str(TOOL), "dryrun", *args], capture_output=True, text=True, env=e,
                       timeout=900)
    return r.returncode, r.stdout, r.stderr


def tree(p):
    return sorted(x.relative_to(p).as_posix() for x in p.rglob("*"))


# 1. Kit's own previews change nothing.
live_before = tree(live)
rc, out, err = run("--json")
got = json.loads(out) if out.strip().startswith("[") else []
names = [x["name"] for x in got]
check(rc == 0 and len(got) >= 10 and all(x["result"] in ("ok", "skipped") for x in got),
      "every preview Kit has changes nothing in its throwaway Kit",
      [(x["name"], x["result"], x.get("created"), x.get("changed"), x.get("removed"), x.get("why")) for x in got
       if x["result"] not in ("ok", "skipped")] or err[-300:])
check(any("text-back test" in n for n in names) and any("offsite backup check" in n for n in names)
      and any("resend without --yes" in n for n in names), "the text-back test, offsite check, and resend previews are "
      "among them", names)
check(not os.listdir(scratch_tmp), "the throwaway Kits are gone afterwards", os.listdir(scratch_tmp))
check(tree(live) == live_before, "nothing is written into Kit's own folder")

# 2. A preview that changes something is caught, with the paths it touched (never their contents).
fake = live / ".install/bin/kit-fakecheck"
fake.write_text("""#!/usr/bin/env python3
import os, pathlib, sys
kit = pathlib.Path(os.environ["KIT_DIR"])
if sys.argv[1:2] == ["check"]:        # like N28: a check-only run that writes a status file on its error path
    (kit / ".install/logs").mkdir(parents=True, exist_ok=True)
    (kit / ".install/logs/fake-status.json").write_text('{"state": "SECRET-ish failed"}')
    sys.exit(1)
if sys.argv[1:2] == ["test"]:         # like N08: a test mode that clears the held queue it only meant to show
    (kit / ".install/state/restday-held.jsonl").unlink()
    print("would send the held alerts")
if sys.argv[1:2] == ["show"]:         # a well-behaved preview
    print("this is what would happen")
if sys.argv[1:2] == ["home"]:         # a preview that writes to the home folder instead
    (pathlib.Path.home() / ".fake-cache").write_text("x")
""")
fake.chmod(0o755)
(live / ".install/dryrun.d/mine.json").write_text(json.dumps([
    {"name": "fake check-only run", "run": ["kit-fakecheck", "check"]},
    {"name": "fake test mode", "run": ["kit-fakecheck", "test"]},
    {"name": "fake well-behaved preview", "run": ["kit-fakecheck", "show"]},
    {"name": "fake preview writing to home", "run": ["kit-fakecheck", "home"]},
    {"name": "fake preview, its log allowed", "run": ["kit-fakecheck", "check"], "allow": ["kit/.install/logs/*"],
     "exits": [1]},
    {"name": "stops early", "run": ["kit-fakecheck", "nothing"], "says": "this is what would happen"},
    {"name": "an option since taken out", "run": ["kit-lane", "--no-such-option"]},
    {"name": "a note is fine", "run": ["kit-fakecheck", "show"], "exits": [0, 1], "says": "this is what would happen"},
]))
(live / ".install/dryrun.d/broken.json").write_text("{not json")
rc, out, err = run("--only", "fake", "--json")
got = {x["name"]: x for x in json.loads(out)}
check(rc == 1, "exit 1 when a preview changed something", rc)
check(got["fake check-only run"]["result"] == "changed something"
      and got["fake check-only run"]["created"] == ["kit/.install/logs/fake-status.json"],
      "a check-only run that writes a status file is caught (N28's kind)", got["fake check-only run"])
check(got["fake test mode"]["removed"] == ["kit/.install/state/restday-held.jsonl"],
      "a test mode that clears a held queue is caught (N08's kind)", got["fake test mode"])
check(got["fake well-behaved preview"]["result"] == "ok", "a preview that only prints passes")
check(got["fake preview writing to home"]["created"] == ["home/.fake-cache"],
      "a write to the home folder is caught too (the throwaway Kit has its own)", got["fake preview writing to home"])
check(got["fake preview, its log allowed"]["result"] == "ok", "an entry's allow list covers what it may write")
check("SECRET" not in out, "the report names paths, never what's in them")
rc, out, err = run("--only", "fake")
check("CHANGED SOMETHING: fake check-only run" in out and "kit/.install/logs/fake-status.json (new)" in out
      and "kit/.install/state/restday-held.jsonl (gone)" in out and "- ok: fake well-behaved preview" in out,
      "the plain report says what changed, preview by preview", out[-900:])
# 1.8.46 (R20): a preview that never got there is no clean result
rc, out, err = run("--only", "option", "--json")
got = json.loads(out)
check(rc == 1 and got[0]["result"] == "couldn't run" and "exit 2" in got[0]["why"], "a wrong option: not run, not ok", got)
rc, out, err = run("--only", "early", "--json")
check(rc == 1 and json.loads(out)[0]["result"] == "couldn't run", "one that ends early, exit 0: not run", out)
rc, out, err = run("--only", "a note", "--json")
check(rc == 0 and json.loads(out)[0]["result"] == "ok", "one that says its piece: ok", out)
rc, out, err = run("--only", "broken")
check(rc == 1 and "couldn't run" in out and "broken.json" in out, "a dryrun.d file that can't be read is reported",
      out)
rc, out, err = run("--list")
check(rc == 0 and "fake check-only run: kit-fakecheck check  (mine.json)" in out and "kit-textback test" in out
      and not os.listdir(scratch_tmp), "--list names the previews and runs none", out[-600:])
rc, out, err = run("--only", "well-behaved", "--keep")
kept = [x for x in os.listdir(scratch_tmp) if x.startswith("kit-dryrun-")]
check(rc == 0 and len(kept) == 1 and "kept:" in out, "--keep leaves the throwaway Kit to look at", out)

# 3. In an installed Kit with your own desks' previews (.install/dryrun.d beside this folder), the nightly self-test
# runs them too: read from Kit's folder, run in throwaway Kits, never in Kit's own.
own = HERE.parent / "dryrun.d"
if own.is_dir():
    rc, out, err = run("--json", KIT_DIR=str(HERE.parent.parent))
    got = json.loads(out) if out.strip().startswith("[") else []
    bad = [(x["name"], x["result"], x.get("created"), x.get("changed"), x.get("removed"), x.get("why")) for x in got
           if x["result"] not in ("ok", "skipped")]
    check(rc == 0 and any(x["source"] != "kit-sandbox" for x in got) and not bad,
          "your own desks' previews change nothing either", bad or err[-300:])
else:
    print("skip  your own desks' previews: not an installed Kit with .install/dryrun.d")

shutil.rmtree(tmp, ignore_errors=True)
print()
print("dry-run detector tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
