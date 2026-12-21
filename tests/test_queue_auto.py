#!/usr/bin/env python3
"""Tests for settled queue items and kit-queue auto (1.8.32): an open item already recovered (the connector check's
note) or shipped (a note, or for Kit's own items a later release's changelog) is listed as settled with drop
proposed; the brief's saved run remembers the day; auto drops it only after QUEUE_AUTO_DAYS with no answer, and
never an item touched since, one with open sub-items, one kept, or while a phone answer waits; it backs up and
logs. A throwaway Kit folder.

  python3 tests/test_queue_auto.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
KQ = [sys.executable, str(REPO / "shared/bin/kit-queue")]
TODAY = dt.date.today()
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


def d(days_ago):
    return (TODAY - dt.timedelta(days=days_ago)).strftime("%d-%b-%Y")


def iso(days_ago):
    return (TODAY - dt.timedelta(days=days_ago)).isoformat()


FIXTURE = f"""# Queue

## Sprint

No sprint running. Start one with `todo sprint start <name> <start> <end>`.

## Owner

- [ ] **[work] Fix connector tickets, failing since {d(9)} (kit-connect test)** (added {d(9)}, updated {d(5)})
  - Last reason: sign-in failed
  Recovered {d(5)}: the connector check passed again; check this off when you're satisfied.
- [ ] **Renew the certificate** (added {d(2)})
- [ ] **Send the release notes**: shipped 1.8.30 (added {d(8)}, updated {d(6)})
  - [ ] Post them to the team page
- [ ] **Not done yet**: not shipped 1.8.31 (added {d(8)})
- [ ] **Write notes for the released 2.0 deck** (added {d(8)})

## Kit

- [ ] **Delegation tracker for handoffs** (added {d(12)}, updated {d(12)})
- [ ] **Recovery points on the dashboard panel** (added {d(1)})
- [ ] **Weekly digest of reading time** (added {d(12)})

## Waiting on others

## Someday

## Done
"""

CHANGELOG = f"""# Changelog

## [1.8.31] - {iso(10)}

### Added
- Delegation tracker (`kit-handoffs`): what you've handed to whom and by when, work, church, and personal kept
  apart.
- Recovery points on the dashboard: when the newest backup was made.
- Reading time (`kit-readtime`): grade level by section.
"""

S = pathlib.Path(tempfile.mkdtemp(prefix="kit-queue-auto-"))
KIT = S / "kit"
(KIT / "briefs").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / ".install/shared/morning/config").write_text('QUEUE_AUTO_DAYS="3"\n')
(KIT / ".install/CHANGELOG.md").write_text(CHANGELOG)
Q = KIT / "QUEUE.md"
Q.write_text(FIXTURE)
AUTO = KIT / ".install/cache/queue-auto.json"


def run(*args):
    env = dict(os.environ, KIT_DIR=str(KIT))
    for k in ("QUEUE_AUTO", "QUEUE_AUTO_DAYS"):
        env.pop(k, None)
    return subprocess.run(KQ + list(args), capture_output=True, text=True, env=env, timeout=120)


r = run("hygiene", "--json")
h = json.loads(r.stdout)
sett = {e["item"]["title"]: e for e in h["entries"] if e["kind"] == "settled"}
fix = "[work] Fix connector tickets, failing since " + d(9) + " (kit-connect test)"
ok(fix in sett and sett[fix]["how"] == "recovered" and sett[fix]["evidence"] == f"recovered {d(5)}"
   and sett[fix]["proposed"] == "drop", "the connector check's Recovered note makes an item settled", sett)
ok("Delegation tracker for handoffs" in sett and "1.8.31 release" in sett["Delegation tracker for handoffs"]["evidence"],
   "a Kit item matching a later release's changelog lead is settled", sett)
ok("Recovery points on the dashboard panel" not in sett,
   "a Kit item added after the release isn't matched to it", sett.keys())
ok("Weekly digest of reading time" not in sett, "a loose match to a changelog entry isn't enough", sett.keys())
ok("Send the release notes" not in sett, "an item with an open sub-item is never settled", sett.keys())
ok("Not done yet" not in sett and "Write notes for the released 2.0 deck" not in sett,
   "'not shipped' and a word in the title don't count", sett.keys())
ok(not any(e["kind"] == "stale" and e["item"]["title"] in sett for e in h["entries"]),
   "a settled item isn't listed twice as stale")
state = json.loads(AUTO.read_text())
ok(len(state.get("staged", {})) == 2 and not state["proposed"],
   "a saved run stages them: no count starts until the brief goes out (1.8.40)", state)
ok("nothing proposed" in run("auto").stdout, "a run that never delivered (canceled) starts no count", state)
run("promote")
state = json.loads(AUTO.read_text())
ok(len(state["proposed"]) == 2 and all(v["first"] == TODAY.isoformat() for v in state["proposed"].values())
   and not state.get("staged"), "once the brief went (promote), each counts from today", state)
ok(sett[fix]["auto"] is True and sett[fix]["auto_from"] == (TODAY + dt.timedelta(days=3)).isoformat(),
   "each settled entry says auto drops it, and from which day", sett[fix])
saved = json.loads((KIT / "briefs/hygiene.json").read_text())
ok(any(e.get("auto_from") for e in saved["entries"] if e["kind"] == "settled"), "the saved list says so too")
(KIT / ".install/shared/morning/config").write_text('QUEUE_AUTO="off"\nQUEUE_AUTO_DAYS="3"\n')
off = json.loads(run("hygiene", "--json", "--no-save").stdout)
ok(all(e["auto"] is False and "auto_from" not in e for e in off["entries"] if e["kind"] == "settled")
   and "QUEUE_AUTO is off" in run("hygiene").stdout, "with QUEUE_AUTO off, they're proposals only", off)
(KIT / ".install/shared/morning/config").write_text('QUEUE_AUTO_DAYS="3"\n')
r2 = run("hygiene")
ok("Already shipped or recovered" in r2.stdout and "recovered " + d(5) in r2.stdout, "the plain report lists them", r2.stdout)

r = run("auto")
ok(r.returncode == 0 and "nothing due (2 waiting for 3 days" in r.stdout, "nothing is dropped on the first day", r.stdout)

# Three days later (the proposals are backdated): both go, with a backup, a log line, and a Done note.
for v in state["proposed"].values():
    v["first"] = iso(3)
AUTO.write_text(json.dumps(state))
before = Q.read_text()
r = run("auto", "--dry-run")
ok(Q.read_text() == before and "Fix connector tickets" in r.stdout, "--dry-run changes nothing", r.stdout)
(KIT / "briefs/phone-approvals.md").write_text(f"# Approvals from your phone\n\n- [ ] {d(0)} 07:10 accepted (queue hygiene): approve H1 keep\n")
r = run("auto", "--brief")
ok(Q.read_text() == before and "waiting for a session" in r.stdout, "a phone answer waiting stops it", r.stdout)
(KIT / "briefs/phone-approvals.md").write_text(f"# Approvals from your phone\n\n- [x] {d(0)} 07:10 accepted (queue hygiene): approve H1 keep\n")
r = run("auto", "--brief")
text = Q.read_text()
done = text.split("## Done", 1)[1]
ok(r.stdout.startswith("Queue: dropped by itself") and fix in r.stdout and "Delegation tracker" in r.stdout,
   "the brief section lists what went, [work] tag kept", r.stdout)
ok("Fix connector tickets" not in text.split("## Done")[0] and f"dropped automatically {d(0)} (recovered {d(5)})" in done,
   "the item moved to Done with why", done)
backs = list((KIT / ".install/backups").glob("QUEUE-*-auto.md"))
ok(len(backs) == 1 and backs[0].read_text() == before, "QUEUE.md was backed up first", backs)
log = [json.loads(x) for x in (KIT / ".install/logs/queue-auto.jsonl").read_text().splitlines()]
ok(len(log) == 2 and log[0]["proposed"] == iso(3) and log[0]["backup"], "each drop is logged", log)
ok(json.loads(AUTO.read_text())["proposed"] == {}, "dropped items are forgotten", AUTO.read_text())

# Touched since the proposal: an answer. Kept: not proposed again.
Q.write_text(FIXTURE.replace(f"(added {d(12)}, updated {d(12)})", f"(added {d(12)}, updated {d(1)})"))
AUTO.unlink()
(KIT / "briefs/phone-approvals.md").unlink()
run("hygiene", "--json")
run("promote")
state = json.loads(AUTO.read_text())
for v in state["proposed"].values():
    v["first"] = iso(4)
AUTO.write_text(json.dumps(state))
r = run("auto")
text = Q.read_text().split("## Done")[0]
ok("Delegation tracker for handoffs" in text and "Fix connector tickets" not in text,
   "an item touched after the proposal isn't dropped", r.stdout)
h = json.loads(run("hygiene", "--json").stdout)
hid = next(e["id"] for e in h["entries"] if e["kind"] == "settled")
r = run("apply", f"{hid} keep")
h = json.loads(run("hygiene", "--json").stdout)
ok(r.returncode == 0 and not any(e["kind"] == "settled" for e in h["entries"]), "a kept settled item isn't proposed again",
   (r.stdout, h["entries"]))
(KIT / ".install/shared/morning/config").write_text('QUEUE_AUTO="off"\n')
r = run("auto")
ok("auto is off" in r.stdout, "QUEUE_AUTO=off turns it off", r.stdout)

# 1.8.40 (N04): of two items with one title, the settled one goes and the open one stays; two alike, neither goes.
(KIT / ".install/shared/morning/config").write_text('QUEUE_AUTO_DAYS="3"\n')
TWO = f"""# Queue

## Owner

- [ ] **Publish deck** (added {d(10)})
  - client A: still drafting
- [ ] **Publish deck**: shipped {d(4)} (added {d(10)})
  - client B: sent

## Done
"""
Q.write_text(TWO)
AUTO.unlink(missing_ok=True)
h = json.loads(run("hygiene", "--json").stdout)
sett = [e for e in h["entries"] if e["kind"] == "settled"]
ok(len(sett) == 1 and sett[0]["item"]["occurrence"] == 2 and sett[0]["item"]["of"] == 2 and sett[0]["item"]["digest"],
   "the settled entry names its exact row: the second of two with that title", sett)
run("promote")
state = json.loads(AUTO.read_text())
for v in state["proposed"].values():
    v["first"] = iso(3)
AUTO.write_text(json.dumps(state))
r = run("auto", "--brief")
open_part, done_part = Q.read_text().split("## Done")
ok("client A: still drafting" in open_part and "client B" not in open_part and "Publish deck" in done_part,
   "auto drops the settled row (client B) and leaves the open one (client A)", (r.stdout, Q.read_text()))
SAME = f"""# Queue

## Owner

- [ ] **Publish deck**: shipped {d(4)} (added {d(10)})
- [ ] **Publish deck**: shipped {d(4)} (added {d(10)})

## Done
"""
Q.write_text(SAME)
AUTO.unlink(missing_ok=True)
run("hygiene", "--json")
run("promote")
state = json.loads(AUTO.read_text())
for v in state["proposed"].values():
    v["first"] = iso(3)
AUTO.write_text(json.dumps(state))
r = run("auto", "--brief")
ok(Q.read_text() == SAME and "neither was dropped" in r.stdout, "two rows alike: neither is dropped, and it says so",
   r.stdout)

shutil.rmtree(S, ignore_errors=True)
print(f"\nqueue auto tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
