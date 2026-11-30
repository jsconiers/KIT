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
    shutil.copy(HERE / "platform/mac/morning/run.sh", kit / ".install/platform/mac/morning/run.sh")
    (sh / "morning/config").write_text('OUTLOOK_CHECK="off"\nCONNECTION_CHECK="off"\nRUN_ALERTS="off"\n'
                                       'RETRY_ON="off"\nCALENDAR_CACHE="off"\n')
    (kit / "QUEUE.md").write_text("# Queue\n\n## Owner\n\n## Kit\n\n## Waiting on others\n\n## Done\n")
    delivered = tmp / "delivered.txt"
    calls = tmp / "claude-calls.txt"
    (sh / "deliver.py").write_text(
        "import sys,pathlib\nargs=sys.argv[1:]\nt=pathlib.Path(args[args.index('--text')+1]).read_text()\n"
        f"open({str(delivered)!r},'a').write(t.strip()+'\\n')\n")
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
  echo "Kit test" > "{kit}/briefs/weekly-text.txt"
  echo "# Brief" > "{kit}/briefs/{today}.md"
  [ -n "${{FAKE_SKIP:-}}" ] && printf 'skipped\\t%s\\tresearcher timed out\\nok\\tnot a status\\n' "$FAKE_SKIP" > "{kit}/briefs/steps-{today}-${{FAKE_MODE:-morning}}.txt"
fi
echo '{{"type":"result","result":"done","total_cost_usd":0.01,"usage":{{}}}}'
""")
    claude.chmod(0o755)
    base = dict(os.environ, HOME=str(home), KIT_DIR=str(kit), PATH=f"{home / '.local/bin'}:{os.environ['PATH']}")
    for k in ("FAKE_FAIL", "FAKE_CONN_FAIL", "FAKE_SKIP", "FAKE_STILL", "FAKE_MODE", "KIT_REPLAY_ADDENDUM"):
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

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


def ks_latest(path):
    out = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        out[r["step"]] = r
    return out


if __name__ == "__main__":
    sys.exit(main())
