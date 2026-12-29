#!/usr/bin/env python3
"""Tests the step record (kit_steps.py, written by run.sh) and kit-replay: a date with no record is refused, the
preview changes nothing, a replay reruns only what failed (the runner's own steps, and the model's part as one
focused run that writes only an addendum), never delivers again, adds no queue items, is skipped while another run
holds the lock, keeps a section the model still couldn't do as skipped, and adds a Replayed section to the brief.
Everything runs in a throwaway home with a fake claude, a fake delivery, and a fake connector check.

  python3 tests/test_replay.py
"""
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import kitbase

HERE = pathlib.Path(__file__).resolve().parents[1]
REPLAY = HERE / "shared/bin/kit-replay"
passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok   {name}")
    else:
        failed += 1
        print(f"FAIL {name}" + (f"\n     {detail}" if detail else ""))


def main():
    if not shutil.which("zsh"):
        print("ok   skipped: no zsh here (run.sh needs it)")
        return 0
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:
        return run(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(tmp):
    home = tmp / "home"
    kit = home / "Claude/Agents/kit"
    sh = kit / ".install/shared"
    for d in (sh / "morning", sh / "bin", kit / ".install/logs", kit / "briefs", home / ".local/bin",
              kit / ".install/platform/mac/morning"):
        d.mkdir(parents=True, exist_ok=True)
    for f in ("prompt.md", "prompt-weekly.md", "prompt-replay.md"):
        shutil.copy(HERE / "shared/morning" / f, sh / "morning" / f)
    for f in ("kit_steps.py", "kit_permissions.py"):
        shutil.copy(HERE / "shared" / f, sh / f)
    kitbase.base(sh)
    shutil.copy(HERE / "platform/mac/morning/run.sh", kit / ".install/platform/mac/morning/run.sh")
    (sh / "morning/config").write_text('OUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\nRUN_ALERTS="off"\n'
                                       'RETRY_ON="off"\nCALENDAR_CACHE="off"\n')
    (kit / "QUEUE.md").write_text("# Queue\n\n## Owner\n\n## Kit\n\n## Waiting on others\n\n## Done\n")
    delivered = tmp / "delivered.txt"
    delivered_personal = tmp / "delivered-personal.txt"   # the personal version beside --text, as deliver.py reads it
    calls = tmp / "claude-calls.txt"
    (sh / "deliver.py").write_text(
        "import os,sys,pathlib\nif os.environ.get('FAKE_DELIVER_FAIL'): sys.exit(1)\n"
        "args=sys.argv[1:]\np=pathlib.Path(args[args.index('--text')+1])\nt=p.read_text()\n"
        f"open({str(delivered)!r},'a').write(t.strip()+'\\n')\n"
        "q=p.with_name(p.stem+'-personal'+p.suffix)\n"
        f"q.exists() and open({str(delivered_personal)!r},'a').write(q.read_text().strip()+'\\n')\n")
    (sh / "bin/kit-degraded").write_text(
        f"open({str(kit / 'briefs/latest-text.txt')!r},'w').write('degraded brief')\n"
        "import datetime\n"
        f"open({str(kit / 'briefs')!r}+'/'+datetime.date.today().isoformat()+'.md','w').write('# Brief (degraded)\\n')\n")
    # The connector check fails while FAKE_CONN_FAIL is set (writes nothing), and passes otherwise.
    (sh / "morning/connector_health.py").write_text(
        "import os,sys\nout=sys.argv[sys.argv.index('--out')+1]\n"
        "if os.environ.get('FAKE_CONN_FAIL'): sys.exit(1)\n"
        "open(out,'w').write('Connectors: jira PASS\\n')\n")
    today = dt.date.today().isoformat()
    claude = home / ".local/bin/claude"
    claude.write_text(f"""#!/bin/bash
printf '%s\\n' "$@" > "{tmp}/claude-args.txt"
echo call >> "{calls}"
[ -n "${{FAKE_FAIL:-}}" ] && exit 3
if [ -n "${{KIT_REPLAY_ADDENDUM:-}}" ]; then
  echo "# Replay of the run (kit-replay)" > "$KIT_REPLAY_ADDENDUM"
  [ -n "${{FAKE_STILL:-}}" ] && printf 'skipped\\t%s\\tstill down\\n' "$FAKE_STILL" > "{kit}/briefs/steps-$KIT_REPLAY_DATE-$KIT_REPLAY_RUN.txt"
  echo "Kit · should never be delivered" > "{kit}/briefs/replay-text.txt"
else
  echo "Kit test" > "{kit}/briefs/latest-text.txt"
  [ -n "${{FAKE_SPLIT:-}}" ] && echo "Kit test, work side" > "{kit}/briefs/latest-text-work.txt"
  [ -n "${{FAKE_SPLIT:-}}" ] && echo "Kit test, personal side" > "{kit}/briefs/latest-text-personal.txt"
  echo "Kit test" > "{kit}/briefs/weekly-text.txt"
  echo "# Brief" > "{kit}/briefs/{today}.md"
  [ -n "${{FAKE_SKIP:-}}" ] && printf 'skipped\\t%s\\tresearcher timed out\\nok\\tnot a status\\n' "$FAKE_SKIP" > "{kit}/briefs/steps-{today}-${{FAKE_MODE:-morning}}.txt"
fi
echo '{{"type":"result","result":"done","total_cost_usd":0.01,"usage":{{}}}}'
""")
    claude.chmod(0o755)
    base = dict(os.environ, HOME=str(home), KIT_DIR=str(kit), PATH=f"{home / '.local/bin'}:{os.environ['PATH']}")
    for k in ("FAKE_FAIL", "FAKE_CONN_FAIL", "FAKE_SKIP", "FAKE_STILL", "FAKE_MODE", "FAKE_SPLIT", "FAKE_DELIVER_FAIL",
              "KIT_REPLAY_ADDENDUM"):
        base.pop(k, None)
    rec = kit / f".install/logs/steps/{today}-morning.jsonl"

    def runner(mode="morning", **env):
        for f in kit.glob(".install/logs/*.done"):
            f.unlink()
        subprocess.run(["zsh", str(kit / ".install/platform/mac/morning/run.sh"), mode],
                       env=dict(base, **env), capture_output=True, timeout=120)

    def replay(*args, **env):
        return subprocess.run([sys.executable, str(REPLAY), *args], env=dict(base, **env), capture_output=True,
                              text=True, timeout=300)

    def ncalls():
        return len(calls.read_text().splitlines()) if calls.exists() else 0

    def ndeliv():
        return len(delivered.read_text().splitlines()) if delivered.exists() else 0

    # ---- no record
    r = replay()
    check("a date with no record is refused (exit 2)", r.returncode == 2 and "no record" in r.stderr, r.stderr)

    # ---- a morning run where the connector check and the model fail: degraded brief, delivered once
    runner(FAKE_FAIL="1", FAKE_CONN_FAIL="1")
    steps = {json.loads(l)["step"]: json.loads(l)["status"] for l in rec.read_text().splitlines()} if rec.exists() else {}
    check("run.sh records each step", steps.get("connectors") == "failed" and steps.get("model") == "degraded"
          and steps.get("delivery") == "delivered", steps)
    check("the degraded brief was delivered once", ndeliv() == 1, delivered.read_text() if delivered.exists() else "")

    # ---- preview changes nothing
    before_rec, before_calls = rec.read_text(), ncalls()
    r = replay()
    check("preview lists what it would rerun", r.returncode == 0 and "Would rerun: connectors, model" in r.stdout, r.stdout)
    check("preview says nothing is delivered again", "Nothing is delivered again." in r.stdout, r.stdout)
    check("preview changes nothing", rec.read_text() == before_rec and ncalls() == before_calls and ndeliv() == 1)
    r = replay("--json")
    check("--json gives the plan", r.returncode == 0 and json.loads(r.stdout)["rerun"] == ["connectors", "model"], r.stdout)
    r = replay("--steps", "delivery")
    check("--steps refuses a step that can't be rerun", r.returncode == 2, r.stdout + r.stderr)

    # ---- the lock: another run holds it, so the replay is skipped and reported
    lock = kit / ".install/logs/.run.lock"
    lock.mkdir()
    holder = subprocess.Popen(["sleep", "60"])
    try:
        (lock / "pid").write_text(str(holder.pid))
        (lock / "mode").write_text("weekly")
        (lock / "started").write_text(str(int(dt.datetime.now().timestamp())))
        r = replay("--yes")
        check("a replay is refused while a run holds the lock (exit 3)", r.returncode == 3 and "weekly" in r.stderr,
              r.stderr)
        check("... and runs nothing", ncalls() == before_calls and rec.read_text() == before_rec)
    finally:
        holder.kill()
        holder.wait()
        shutil.rmtree(lock, ignore_errors=True)

    # ---- --steps: only the connector check
    r = replay("--yes", "--steps", "connectors")
    check("--steps reruns only the steps named", r.returncode == 0 and ncalls() == before_calls, r.stdout + r.stderr)
    last = [json.loads(l) for l in rec.read_text().splitlines()][-1]
    check("the rerun step's result goes into the run's record, marked as a replay",
          last["step"] == "connectors" and last["status"] == "ok" and last.get("replay"), last)

    # ---- the model's part, with the model saying it still couldn't do one section
    queue_before = (kit / "QUEUE.md").read_text()
    r = replay("--yes")
    args = (tmp / "claude-args.txt").read_text() if (tmp / "claude-args.txt").exists() else ""
    check("the model's part reruns as one focused run", r.returncode == 0 and ncalls() == before_calls + 1,
          r.stdout + r.stderr)
    check("the focused run writes only an addendum", (kit / f"briefs/{today}-replay.md").exists()
          and "briefs/" + f"{today}-replay.md" in args)
    check("it gets the morning run's own lists, deny list included", "--disallowedTools" in args
          and "STATUS.md" in args.split("--disallowedTools")[0])
    check("nothing is delivered again", ndeliv() == 1, delivered.read_text())
    check("a text the replay wrote is removed, never delivered", not (kit / "briefs/replay-text.txt").exists())
    check("the queue is untouched", (kit / "QUEUE.md").read_text() == queue_before)
    brief = (kit / f"briefs/{today}.md").read_text()
    check("the brief gets a Replayed section pointing at the addendum",
          "## Replayed" in brief and f"{today}-replay.md" in brief and "- model: ok" in brief, brief)
    r = replay()
    check("after a good replay there's nothing left to rerun", "Nothing to rerun." in r.stdout, r.stdout)

    # ---- a weekly run where the model says it skipped a section; the replay can't do it either
    wrec = kit / f".install/logs/steps/{today}-weekly.jsonl"
    runner("weekly", FAKE_SKIP="Horizon scan", FAKE_MODE="weekly")
    w = {json.loads(l)["step"]: json.loads(l)["status"] for l in wrec.read_text().splitlines()} if wrec.exists() else {}
    check("a section the model couldn't finish is recorded (and only valid lines)",
          w.get("horizon scan") == "skipped" and w.get("model") == "ok" and "not a status" not in w, w)
    check("the model's step file is removed after it's read", not (kit / f"briefs/steps-{today}-weekly.txt").exists())
    r = replay("--run", "weekly")
    check("the weekly preview offers just that section", "Would rerun: horizon scan." in r.stdout, r.stdout)
    r = replay("--run", "weekly", "--yes", FAKE_STILL="horizon scan")
    w = ks_latest(wrec)
    check("a section the replay still couldn't do stays skipped (exit 1)",
          r.returncode == 1 and w["horizon scan"]["status"] == "skipped" and w["horizon scan"].get("replay"),
          r.stdout + r.stderr)
    check("the weekly replay's addendum has its own name", (kit / f"briefs/weekly-{today}-replay.md").exists())

    # ---- the runner refuses a replay that kit-replay didn't start
    subprocess.run(["zsh", str(kit / ".install/platform/mac/morning/run.sh"), "replay"], env=base,
                   capture_output=True, timeout=60)
    log = (kit / f".install/logs/{today}.log").read_text()
    check("run.sh replay without kit-replay's settings is refused", "replay run refused" in log)

    # ---- a failed delivery is shown, never repeated; an older date says it would use today's data
    y = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    sys.path.insert(0, str(HERE / "shared"))
    import kit_steps as ks
    ks.add(kit, y, "morning", "model", "ok")
    ks.add(kit, y, "morning", "health", "failed", "doctor.py --brief wrote nothing")
    ks.add(kit, y, "morning", "delivery", "failed", "kept in briefs/unsent-morning.txt")
    r = replay("yesterday")
    check("a failed delivery is shown and never rerun", "never delivers twice" in r.stdout
          and "Would rerun: health." in r.stdout, r.stdout)
    check("an older date says the rerun would use today's data", "today's data" in r.stdout, r.stdout)
    r = replay("2999-01-01")
    check("a future date is refused", r.returncode == 2, r.stderr)

    # ---- the date window: today and back to the second working day before it (1.8.9)
    r = replay("2026-11-25", "--today", "2026-11-30")
    check("a date more than two working days back is refused (exit 2)", r.returncode == 2
          and "too far back" in r.stderr and "26-Nov-2026" in r.stderr, r.stderr)
    check("... saying a replay can't recreate a past day's calendar or mail", "calendar or mail" in r.stderr, r.stderr)
    r = replay("2026-11-26", "--today", "2026-11-30")
    check("the second working day back is inside the window (Thursday, for a Monday)", r.returncode == 2
          and "no record" in r.stderr, r.stderr)
    r = replay("2026-11-29", "--today", "2026-11-30")
    check("a weekend day inside the window is allowed", "too far back" not in r.stderr, r.stderr)
    cfgf = sh / "morning/config"
    cfg_before = cfgf.read_text()
    cfgf.write_text(cfg_before + 'SKIP_DAYS="7"\n')
    r = replay("2026-11-26", "--today", "2026-11-30")
    check("SKIP_DAYS sets the working days (only Sunday skipped: back to Friday)", r.returncode == 2
          and "too far back" in r.stderr and "27-Nov-2026" in r.stderr, r.stderr)
    cfgf.write_text(cfg_before)
    r = replay("2026-11-25", "--today", "2026-11-30", "--resend")
    check("--resend keeps to the same window", r.returncode == 2 and "too far back" in r.stderr, r.stderr)

    # ---- the budget's stop level: a morning replay is essential, a weekly one isn't (1.8.9)
    cost = sh / "bin/kit-cost"
    cost.write_text("import sys\nif sys.argv[1:2] == ['check']: print('stop 97%;')\n")
    ks.add(kit, y, "morning", "connectors", "failed", "connector check wrote nothing")
    ks.add(kit, y, "morning", "horizon scan", "skipped", "researcher timed out")
    calls_before, deliv_before = ncalls(), ndeliv()
    r = replay("yesterday", "--yes", "--steps", "connectors,horizon scan")
    yl = ks_latest(kit / f".install/logs/steps/{y}-morning.jsonl")
    check("at the stop level a morning replay still runs its steps", yl["connectors"]["status"] == "ok"
          and yl["connectors"].get("replay"), (r.stdout + r.stderr, yl.get("connectors")))
    check("... with the model's part skipped (degraded), and no model call", yl["horizon scan"]["status"] == "skipped"
          and "budget" in yl["horizon scan"].get("detail", "") and ncalls() == calls_before, yl.get("horizon scan"))
    check("... and no budget notice is delivered", ndeliv() == deliv_before, delivered.read_text())
    ks.add(kit, y, "weekly", "connectors", "failed", "connector check wrote nothing")
    r = replay("yesterday", "--run", "weekly", "--yes")
    wl = ks_latest(kit / f".install/logs/steps/{y}-weekly.jsonl")
    check("at the stop level a weekly replay is skipped (exit 3)", r.returncode == 3 and wl["replay"]["status"] == "skipped"
          and wl["connectors"]["status"] == "failed", (r.stdout + r.stderr, wl))
    check("... and sends no notice either", ndeliv() == deliv_before, delivered.read_text())

    # ---- --resend: only the failed delivery, from the text the run kept, on its own yes (1.8.9)
    unsent = kit / "briefs/unsent-morning.txt"
    unsent.write_text("Kit · the text that didn't go\n")
    r = replay("yesterday", "--yes", "--resend")
    check("--resend doesn't combine with --yes (exit 2)", r.returncode == 2 and "on its own" in r.stderr, r.stderr)
    ks.add(kit, today, "morning", "delivery", "failed", "kept in briefs/unsent-morning.txt")   # a later run's text took its place
    r = replay("yesterday", "--resend")
    check("a saved text from another day is refused", r.returncode == 2 and "not " + dt.date.fromisoformat(y).strftime(
        "%d-%b-%Y") in r.stderr, r.stderr)
    ks.add(kit, today, "morning", "delivery", "delivered")
    ystamp = dt.datetime.combine(dt.date.fromisoformat(y), dt.time(8, 0)).timestamp()
    os.utime(unsent, (ystamp, ystamp))
    r = replay("yesterday")
    check("the preview offers --resend for a failed delivery", "--resend" in r.stdout, r.stdout)
    calls_before, deliv_before = ncalls(), ndeliv()
    r = replay("yesterday", "--resend")      # still at the stop level: a resend makes no model call
    yl = ks_latest(kit / f".install/logs/steps/{y}-morning.jsonl")
    check("--resend delivers the saved text once, even at the budget's stop level", r.returncode == 0
          and ndeliv() == deliv_before + 1 and "didn't go" in delivered.read_text().splitlines()[-1], r.stdout + r.stderr)
    check("... with no model call", ncalls() == calls_before)
    check("... records the delivery as resent, marked as a replay", yl["delivery"]["status"] == "delivered"
          and yl["delivery"].get("replay") and "resent" in yl["delivery"]["detail"], yl["delivery"])
    check("... and moves the text aside, so it can't go twice", not unsent.exists()
          and (kit / f"briefs/resent-morning-{y}.txt").exists())
    r = replay("yesterday", "--resend")
    check("a second --resend is refused (exit 2)", r.returncode == 2 and "nothing to resend" in r.stderr
          and ndeliv() == deliv_before + 1, r.stderr)
    r = replay("today", "--resend")
    check("--resend is refused when the delivery didn't fail", r.returncode == 2 and "didn't fail to deliver" in r.stderr,
          r.stderr)
    cost.unlink()

    # ---- 1.8.10: with work and personal delivery split, a failed delivery keeps the text's work and personal
    # versions beside it, a resend gives the personal side its own version, and without that version it's refused
    cfg = sh / "morning/config"
    cfg.write_text(cfg.read_text() + 'DELIVERY_PERSONAL="imessage"\nDELIVERY_WORK="outlook-drafts"\n')
    deliv_before = ndeliv()
    runner(FAKE_SPLIT="1", FAKE_DELIVER_FAIL="1")
    tl = ks_latest(rec)
    b = kit / "briefs"
    check("a failed delivery keeps the text with its work and personal versions beside it",
          tl.get("delivery", {}).get("status") == "failed" and text(b / "unsent-morning.txt") == "Kit test"
          and text(b / "unsent-morning-work.txt") == "Kit test, work side"
          and text(b / "unsent-morning-personal.txt") == "Kit test, personal side",
          (tl.get("delivery"), sorted(x.name for x in b.glob("unsent-*"))))
    r = replay("today")
    check("the preview offers --resend when the personal version is there", "--resend" in r.stdout
          and "refused" not in r.stdout, r.stdout)
    r = replay("today", "--resend")
    check("--resend gives the personal channels the personal version", r.returncode == 0 and ndeliv() == deliv_before + 1
          and (text(delivered_personal) or "").endswith("Kit test, personal side"),
          r.stdout + r.stderr)
    check("... and moves all three aside", not list(b.glob("unsent-morning*"))
          and (b / f"resent-morning-{today}-personal.txt").exists() and (b / f"resent-morning-{today}-work.txt").exists()
          and (b / f"resent-morning-{today}.txt").exists(), sorted(x.name for x in b.glob("*sent-morning*")))
    (b / "unsent-morning.txt").write_text("Kit test, kept before 1.8.10\n")   # no work or personal version beside it
    ks.add(kit, today, "morning", "delivery", "failed", "kept in briefs/unsent-morning.txt")
    deliv_before = ndeliv()
    r = replay("today")
    check("the preview says a resend would be refused without the personal version",
          "would be refused" in r.stdout and "kit-replay" in r.stdout, r.stdout)
    r = replay("today", "--resend")
    check("--resend is refused without the personal version, and sends nothing (exit 2)", r.returncode == 2
          and "personal channels" in r.stderr and ndeliv() == deliv_before and (b / "unsent-morning.txt").exists(),
          r.stderr)
    r = replay("today", "--json")
    j = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("... and the JSON preview says so", j.get("resend") is False and "personal" in j.get("resend_refused", ""), r.stdout)
    cfg.write_text(cfg.read_text().replace('DELIVERY_PERSONAL="imessage"\nDELIVERY_WORK="outlook-drafts"\n', ""))
    r = replay("today", "--resend")
    check("with one way for everything, the same text resends as before", r.returncode == 0
          and ndeliv() == deliv_before + 1, r.stdout + r.stderr)

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


def text(path):
    """A file's text, stripped, or None when it isn't there."""
    try:
        return path.read_text().strip()
    except OSError:
        return None


def ks_latest(path):
    out = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        out[r["step"]] = r
    return out


if __name__ == "__main__":
    sys.exit(main())
