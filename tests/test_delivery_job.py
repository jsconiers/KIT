#!/usr/bin/env python3
"""One delivery job for every send and retry (1.8.41): deliver.py freezes each side's text in the run's job
(briefs/unsent-MODE.job.json) before anything is sent, and every door that resends it (kit-unsent resend, run.sh's
and run.ps1's resend, deliver.py --resend itself) sends exactly those texts, only to the sides that never went. A send
that may have gone needs checking: no resend repeats it unless it's included, and kit-unsent confirm records that it
arrived. The same failures are fed through each door, and the jobs, the texts sent, and the attempts must match.

The channels are stand-ins (a copy of deliver.py with them put in its place) that do what a plan file says, in order,
and log each send; nothing is sent anywhere. python3 tests/test_delivery_job.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-job-"))
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, str(detail)[:3000])


STUB = '''import hashlib, json, os


def _sha(t):
    return hashlib.sha256((t or "").encode("utf-8")).hexdigest()


def install(channels):
    def make(name):
        def ch(ctx):
            side = ctx.get("side") or "all"
            key = side + "/" + name
            plan_path = os.environ["STUB_PLAN"]
            plan = json.load(open(plan_path))
            seq = plan.get(key) or []
            res = seq.pop(0) if seq else "sent"
            plan[key] = seq
            json.dump(plan, open(plan_path, "w"))
            with open(os.environ["STUB_LOG"], "a") as f:
                f.write(json.dumps({"side": side, "channel": name, "sha": _sha(ctx["text"]),
                                    "brief": _sha(ctx.get("brief")) if ctx.get("brief") else "", "result": res}) + "\\n")
            if res == "raise":
                raise RuntimeError("the stand-in channel broke")
            return "uncertain" if res == "uncertain" else res == "sent"
        return ch
    for n in ("local", "imessage", "outlook-drafts", "outlook-review", "sms"):
        channels[n] = make(n)
'''


def make_kit(name):
    """A fake Kit: HOME/Claude/Agents/kit with Kit's shared folder, deliver.py's channels replaced by stand-ins."""
    home = TMP / name
    kit = home / "Claude/Agents/kit"
    sh = kit / ".install/shared"
    shutil.copytree(REPO / "shared", sh, ignore=shutil.ignore_patterns("__pycache__", "ppmx", "*.pyc"))
    src = (sh / "deliver.py").read_text(encoding="utf-8")
    marker = 'if __name__ == "__main__":'
    assert src.count(marker) == 1
    (sh / "deliver.py").write_text(src.replace(marker, "import deliver_stub  # noqa: E402\n"
                                               "deliver_stub.install(CHANNELS)\n\n\n" + marker), encoding="utf-8")
    (sh / "deliver_stub.py").write_text(STUB, encoding="utf-8")
    (sh / "morning").mkdir(exist_ok=True)
    (sh / "morning/config").write_text('DELIVERY_PERSONAL="imessage"\nDELIVERY_WORK="sms"\nPHONE_APPROVALS="off"\n'
                                       'OUTLOOK_CHECK="off"\nDELIVERY="sms"\n', encoding="utf-8")
    for d in ("briefs", ".install/logs"):
        (kit / d).mkdir(parents=True, exist_ok=True)
    return home, kit


WHOLE = "Kit · Mon 21-Dec\nWORKMARK the review; PERSONALMARK call home\nFull brief: briefs/2026-12-21.md"
PERSONAL = "Kit · Mon 21-Dec\nPERSONALMARK call home"
WORK = "Kit · Mon 21-Dec\nWORKMARK the review"


def env_for(home, plan, log):
    e = dict(os.environ, HOME=str(home), USERPROFILE=str(home), KIT_DIR=str(home / "Claude/Agents/kit"),
             STUB_PLAN=str(plan), STUB_LOG=str(log), PYTHONDONTWRITEBYTECODE="1", KIT_LEDGER_WAIT="5")
    for k in ("KIT_REPLAY_RESEND", "KIT_REPLAY_UNCERTAIN", "KIT_REPLAY_RUN", "KIT_REPLAY_DATE"):
        e.pop(k, None)
    return e


def first_delivery(home, kit, mode, plan_steps):
    """What a run's delivery does: the texts in briefs/, deliver.py with --receipt and --job, and the kept copies
    the runner makes when something didn't go."""
    b = kit / "briefs"
    text = b / f"{mode}-text.txt"
    text.write_text(WHOLE, encoding="utf-8")
    (b / f"{mode}-text-personal.txt").write_text(PERSONAL, encoding="utf-8")
    (b / f"{mode}-text-work.txt").write_text(WORK, encoding="utf-8")
    plan, log = TMP / f"{home.name}-plan.json", TMP / f"{home.name}-log.jsonl"
    plan.write_text(json.dumps(plan_steps), encoding="utf-8")
    log.write_text("", encoding="utf-8")
    job = b / f"unsent-{mode}.job.json"
    r = subprocess.run([sys.executable, str(kit / ".install/shared/deliver.py"), "--mode", mode, "--text", str(text),
                        "--receipt", str(kit / f".install/logs/delivery-{mode}.json"), "--job", str(job)],
                       capture_output=True, text=True, env=env_for(home, plan, log), cwd=str(kit), timeout=120)
    for side in ("", "-work", "-personal"):     # keep_unsent: the runner's copies of the text and its versions
        shutil.copy2(b / f"{mode}-text{side}.txt", b / f"unsent-{mode}{side}.txt")
    return r, plan, log


def job_view(kit, mode):
    """The job as a door leaves it, without the times: each side's state and attempts, and every attempt."""
    p = kit / "briefs" / f"unsent-{mode}.job.json"
    if not p.exists():
        return None
    j = json.loads(p.read_text(encoding="utf-8"))
    return {"sides": {s: (v["state"], v["attempts"], v.get("sha256", "")) for s, v in j["sides"].items()},
            "attempts": [(a["side"], a["channel"], a["result"], a["by"]) for a in j["attempts"]]}


def sends(log):
    lines = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    log.write_text("", encoding="utf-8")
    return [(x["side"], x["channel"], x["sha"], x["result"]) for x in lines]


# The failures, the same for every door: the first delivery's text to the phone may have gone (Messages didn't
# answer), the work side's didn't go; then the work side fails once more, then goes; then nothing is due (what's
# left needs checking); then, included, the personal side goes.
FIRST = {"personal/imessage": ["uncertain"], "work/sms": ["failed"]}
STEPS = [({"work/sms": ["failed"]}, False), ({"work/sms": ["sent"]}, False), ({}, False),
         ({"personal/imessage": ["sent"]}, True)]


def door_direct(home, kit, mode, plan, log, include):
    args = [sys.executable, str(kit / ".install/shared/deliver.py"), "--mode", mode, "--resend",
            str(kit / "briefs" / f"unsent-{mode}.job.json")] + (["--include-uncertain"] if include else [])
    return subprocess.run(args, capture_output=True, text=True, env=env_for(home, plan, log), cwd=str(kit),
                          timeout=120)


def door_unsent(home, kit, mode, plan, log, include):
    args = [sys.executable, str(kit / ".install/shared/bin/kit-unsent"), "resend", mode, "--yes"] + \
        (["--include-uncertain"] if include else [])
    return subprocess.run(args, capture_output=True, text=True, env=env_for(home, plan, log), cwd=str(kit),
                          timeout=120)


def door_runsh(home, kit, mode, plan, log, include):
    e = env_for(home, plan, log)
    e.update(KIT_REPLAY_RESEND="1", KIT_REPLAY_RUN=mode, KIT_REPLAY_DATE=__import__("datetime").date.today()
             .isoformat(), KIT_REPLAY_UNCERTAIN="1" if include else "")
    return subprocess.run(["zsh", str(REPO / "platform/mac/morning/run.sh"), "replay"], capture_output=True,
                          text=True, env=e, cwd=str(kit), timeout=300)


def door_runps1(home, kit, mode, plan, log, include):
    e = env_for(home, plan, log)
    e.update(KIT_REPLAY_RESEND="1", KIT_REPLAY_RUN=mode, KIT_REPLAY_DATE=__import__("datetime").date.today()
             .isoformat(), KIT_REPLAY_UNCERTAIN="1" if include else "")
    return subprocess.run(["pwsh", "-NoProfile", "-File", str(REPO / "platform/windows/morning/run.ps1"), "replay"],
                          capture_output=True, text=True, env=e, cwd=str(kit), timeout=300)


def walk(name, door, mode):
    """The first delivery, then each resend through DOOR: [(rc or None, sends, job)] per step."""
    home, kit = make_kit(name)
    r, plan, log = first_delivery(home, kit, mode, FIRST)
    trail = [(r.returncode, sends(log), job_view(kit, mode), r.stdout + r.stderr)]
    for steps, include in STEPS:
        plan.write_text(json.dumps(steps), encoding="utf-8")
        r = door(home, kit, mode, plan, log, include)
        trail.append((r.returncode, sends(log), job_view(kit, mode), r.stdout + r.stderr))
    return home, kit, trail


# -- the first delivery: frozen before anything goes ---------------------------------------------------------------
home, kit, trail = walk("direct", door_direct, "eod")
rc, sent, job, out = trail[0]
import hashlib  # noqa: E402
SHA = {t: hashlib.sha256(t.encode("utf-8")).hexdigest() for t in (PERSONAL, WORK)}
ok(rc == 3 and job is not None, "a text that may have gone and one that didn't: exit 3 (the run is done), the job kept",
   out)
ok(job["sides"]["personal"] == ("uncertain", 1, SHA[PERSONAL]) and job["sides"]["work"] == ("failed", 1, SHA[WORK]),
   "the job: each side's frozen text (its SHA-256) and state: needs checking, and never started", job)
ok(sent == [("personal", "imessage", SHA[PERSONAL], "uncertain"), ("work", "sms", SHA[WORK], "failed")],
   "each side got its own text", sent)
receipt = json.loads((kit / ".install/logs/delivery-eod.json").read_text(encoding="utf-8"))
ok("MARK" not in json.dumps(receipt) and {s: v["state"] for s, v in receipt["sides"].items()} == {
    "personal": "sent", "work": "sent"} and receipt.get("retried"), "the receipt says what the resends sent, and in the logs has no text", receipt)
phome, pkit = make_kit("perm")
first_delivery(phome, pkit, "eod", FIRST)
ok(oct((pkit / "briefs/unsent-eod.job.json").stat().st_mode & 0o777) == "0o600" or os.name == "nt",
   "the job is owner-only")

# -- the resends through deliver.py itself -----------------------------------------------------------------------
rcs = [t[0] for t in trail]
ok(rcs == [3, 1, 3, 4, 0], "exits: in part, nothing went, went in part, nothing due, all done", rcs)
ok(trail[1][1] == [("work", "sms", SHA[WORK], "failed")] and trail[2][1] == [("work", "sms", SHA[WORK], "sent")],
   "the resends send the work side's frozen text, never the side that needs checking", trail[1][1] + trail[2][1])
ok(trail[3][1] == [] and "needs checking" in trail[3][3] and "kit-unsent confirm eod" in trail[3][3],
   "with only what needs checking left, nothing is sent, and it says how to settle it", trail[3][3])
ok(trail[4][1] == [("personal", "imessage", SHA[PERSONAL], "sent")] and trail[4][2] is None,
   "--include-uncertain sends it; with nothing left the job is gone", trail[4])
ok([a for a in trail[3][2]["attempts"]] == [("personal", "imessage", "uncertain", "run"), ("work", "sms", "failed", "run"),
                                            ("work", "sms", "failed", "resend"), ("work", "sms", "sent", "resend")],
   "every attempt is kept: when, which side, which channel, what happened, and who tried", trail[3][2])

# -- the same through every door ------------------------------------------------------------------------------------
reference = [(t[0], t[1], t[2]) for t in trail]
_, ukit, utrail = walk("unsent", door_unsent, "eod")
ok([(t[0], t[1], t[2]) for t in utrail] == reference, "kit-unsent resend: the same job, texts, and attempts",
   [(t[0], t[1], t[2], t[3][-300:]) for t in utrail])
ok(not any((ukit / "briefs").glob("unsent-eod*")), "and once nothing is left, kit-unsent clears the kept text",
   sorted(p.name for p in (ukit / "briefs").glob("unsent-eod*")))
_, dkit, dtrail = walk("weekly-direct", door_direct, "weekly")
wref = [(t[1], t[2]) for t in dtrail]
if shutil.which("zsh"):
    _, rkit, rtrail = walk("runsh", door_runsh, "weekly")
    ok([(t[1], t[2]) for t in rtrail] == wref, "run.sh's resend (kit-replay --resend): the same",
       [(t[1], t[2], t[3][-300:]) for t in rtrail])
    log = (rkit / ".install/logs").glob("*.log")
    text = "".join(p.read_text(errors="replace") for p in log)
    ok(text.count("== resent in part") == 1 and "== nothing resent: needs checking" in text and "== resent\n" in text
       and any((rkit / "briefs").glob("resent-weekly-*.txt")) and not (rkit / "briefs/unsent-weekly.txt").exists(),
       "and it records each resend: in part, needs checking, then resent", text[-1500:])
else:
    print("skip run.sh's resend: no zsh here")
if shutil.which("pwsh") and shutil.which("python"):
    _, wkit, wtrail = walk("runps1", door_runps1, "weekly")
    ok([(t[1], t[2]) for t in wtrail] == wref, "run.ps1's resend: the same",
       [(t[1], t[2], t[3][-300:]) for t in wtrail])
else:
    print("skip run.ps1's resend: no pwsh or python command here")

# -- kit-replay shows how each side stands -------------------------------------------------------------------------
home, kit = make_kit("replay")
r, plan, log = first_delivery(home, kit, "weekly", FIRST)
subprocess.run([sys.executable, "-c", "import sys, kit_steps; kit_steps.add(sys.argv[1], sys.argv[2], 'weekly', "
                "'delivery', 'failed', 'kept in briefs/unsent-weekly.txt')", str(kit),
                __import__("datetime").date.today().isoformat()], cwd=str(kit / ".install/shared"),
               env=env_for(home, plan, log), check=True)
r = subprocess.run([sys.executable, str(kit / ".install/shared/bin/kit-replay"), "--run", "weekly"],
                   capture_output=True, text=True, env=env_for(home, plan, log), cwd=str(kit))
ok("personal: needs checking (1 attempt); work: never started (1 attempt)" in r.stdout
   and "--include-uncertain only if it didn't arrive" in r.stdout, "kit-replay shows each side: never started, needs "
   "checking", r.stdout + r.stderr)

# -- confirm: it arrived -------------------------------------------------------------------------------------------
home, kit = make_kit("confirm")
r, plan, log = first_delivery(home, kit, "eod", {"personal/imessage": ["uncertain"], "work/sms": ["sent"]})
sends(log)
e = env_for(home, plan, log)
listing = subprocess.run([sys.executable, str(kit / ".install/shared/bin/kit-unsent")], capture_output=True, text=True,
                         env=e, cwd=str(kit)).stdout
ok("personal: needs checking" in listing and "work: confirmed" in listing and "kit-unsent confirm eod" in listing,
   "kit-unsent shows how each side stands: needs checking, confirmed", listing)
r = subprocess.run([sys.executable, str(kit / ".install/shared/bin/kit-unsent"), "resend", "eod", "--yes"],
                   capture_output=True, text=True, env=e, cwd=str(kit))
ok(r.returncode == 4 and sends(log) == [] and "Nothing sent" in r.stdout, "a resend leaves it alone", r.stdout + r.stderr)
r = subprocess.run([sys.executable, str(kit / ".install/shared/bin/kit-unsent"), "confirm", "eod"], capture_output=True,
                   text=True, env=e, cwd=str(kit))
ok(r.returncode == 0 and not any((kit / "briefs").glob("unsent-eod*")) and sends(log) == [],
   "kit-unsent confirm: recorded as arrived, nothing sent, the kept text cleared", r.stdout + r.stderr)

# -- frozen: an edit to the kept files changes nothing, and a changed job isn't sent ---------------------------------
home, kit = make_kit("frozen")
r, plan, log = first_delivery(home, kit, "eod", {"personal/imessage": ["failed"], "work/sms": ["sent"]})
sends(log)
(kit / "briefs/unsent-eod-personal.txt").write_text("EDITED after the run", encoding="utf-8")
(kit / "briefs/unsent-eod.txt").write_text("EDITED after the run", encoding="utf-8")
r = door_direct(home, kit, "eod", plan, log, False)
ok(r.returncode == 0 and sends(log) == [("personal", "imessage", SHA[PERSONAL], "sent")],
   "the resend sends the text the run wrote, not the files beside it", r.stdout)
r, plan, log = first_delivery(home, kit, "eod", {"personal/imessage": ["failed"], "work/sms": ["sent"]})
sends(log)
jp = kit / "briefs/unsent-eod.job.json"
j = json.loads(jp.read_text(encoding="utf-8"))
j["sides"]["personal"]["text"] = "TAMPERED"
jp.write_text(json.dumps(j), encoding="utf-8")
r = door_direct(home, kit, "eod", plan, log, False)
ok(r.returncode == 1 and sends(log) == [] and "SHA-256 differs" in r.stdout, "a kept text that changed isn't sent",
   r.stdout)

# -- a delivery that stopped part way: found "sending", it needs checking --------------------------------------------
j = json.loads(jp.read_text(encoding="utf-8"))
j["sides"]["personal"].update(text=PERSONAL, sha256=SHA[PERSONAL], state="sending")
jp.write_text(json.dumps(j), encoding="utf-8")
r = door_direct(home, kit, "eod", plan, log, False)
ok(r.returncode == 4 and sends(log) == [], "a side found mid-send may have gone: not sent again", r.stdout)

# -- one delivery of a job at a time: a resend waits for the one going, then says so ---------------------------------
sys.path.insert(0, str(kit / ".install/shared"))
import kit_ledger  # noqa: E402
j = json.loads(jp.read_text(encoding="utf-8"))
j["sides"]["personal"]["state"] = "failed"
jp.write_text(json.dumps(j), encoding="utf-8")
with kit_ledger.locked(jp, kit=kit, desk="delivery", wait=5):
    r = subprocess.run([sys.executable, str(kit / ".install/shared/deliver.py"), "--mode", "eod", "--resend", str(jp)],
                       capture_output=True, text=True, env=dict(env_for(home, plan, log), KIT_LEDGER_WAIT="1"),
                       cwd=str(kit), timeout=120)
ok(r.returncode == 2 and "another delivery of unsent-eod.job.json is going" in r.stdout and sends(log) == [],
   "a resend while another delivery of the job is going sends nothing", r.stdout + r.stderr)

# -- a channel that broke after it began: needs checking, not resent ---------------------------------------------------
home, kit = make_kit("broke")
r, plan, log = first_delivery(home, kit, "eod", {"personal/imessage": ["raise"], "work/sms": ["sent"]})
ok(r.returncode == 3 and job_view(kit, "eod")["sides"]["personal"][0] == "uncertain",
   "an error in a channel that reaches the phone: needs checking", r.stdout)

# -- one side, the whole text and the brief an Outlook draft carries: frozen together ------------------------------
home, kit = make_kit("whole")
(kit / ".install/shared/morning/config").write_text('DELIVERY="sms"\nPHONE_APPROVALS="off"\n', encoding="utf-8")
b = kit / "briefs"
(b / "2026-12-21.md").write_text("# The brief\n\nBRIEFMARK\n", encoding="utf-8")
(b / "worklist-text.txt").write_text("Kit worklist\nITEMMARK", encoding="utf-8")
plan, log = TMP / "whole-plan.json", TMP / "whole-log.jsonl"
plan.write_text(json.dumps({"all/sms": ["failed"]}), encoding="utf-8")
log.write_text("", encoding="utf-8")
r = subprocess.run([sys.executable, str(kit / ".install/shared/deliver.py"), "--mode", "worklist", "--text",
                    str(b / "worklist-text.txt"), "--brief", str(b / "2026-12-21.md"), "--job",
                    str(b / "unsent-worklist.job.json")], capture_output=True, text=True,
                   env=env_for(home, plan, log), cwd=str(kit))
j = json.loads((b / "unsent-worklist.job.json").read_text(encoding="utf-8"))
ok(j["sides"]["all"]["text"] == "Kit worklist\nITEMMARK" and "BRIEFMARK" in j["sides"]["all"]["brief"],
   "one side: the text and the brief are frozen together", j["sides"]["all"])
(b / "2026-12-21.md").write_text("# The brief\n\nCHANGED\n", encoding="utf-8")
sends(log)
r = door_direct(home, kit, "worklist", plan, log, False)
lines = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
ok(r.returncode == 0 and lines and lines[0]["side"] == "all"
   and lines[0]["brief"] == hashlib.sha256(j["sides"]["all"]["brief"].encode("utf-8")).hexdigest(),
   "the resend goes with the frozen brief, not the file as it is now", r.stdout + str(lines))

# -- 1.8.44 (R05): a later run of the same kind keeps an earlier one's unfinished delivery, even with nothing to send --
home, kit = make_kit("later")
b = kit / "briefs"
r, plan, log = first_delivery(home, kit, "eod", {"personal/imessage": ["uncertain"], "work/sms": ["failed"]})
env = env_for(home, plan, log)
old = json.loads((b / "unsent-eod.job.json").read_text(encoding="utf-8"))
quiet = b / "quiet.txt"
quiet.write_text("NO TEXT", encoding="utf-8")


def deliver_quiet():
    return subprocess.run([sys.executable, str(kit / ".install/shared/deliver.py"), "--mode", "eod", "--text", str(quiet),
                           "--job", str(b / "unsent-eod.job.json")], capture_output=True, text=True, env=env,
                          cwd=str(kit), timeout=120)


r = deliver_quiet()
aside = sorted(b.glob("unsent-eod@*.job.json"))
ok(r.returncode == 0 and len(aside) == 1 and {k: v for k, v in json.loads(aside[0].read_text(encoding="utf-8")).items() if k != "aside"} == old and
   not (b / "unsent-eod.job.json").exists(), "a run with nothing to send sets the unfinished one aside, whole",
   (r.stdout, aside))
deliver_quiet()
ok(len(list(b.glob("unsent-eod@*.job.json"))) == 1, "and the next one leaves it be")
os.utime(aside[0], (1, 1))
deliver_quiet()
ok(aside[0].exists(), "the week runs from the day it was set aside, not from the file's date (1.8.47)")
rec = json.loads(aside[0].read_text(encoding="utf-8"))
aside[0].write_text(json.dumps({k: v for k, v in rec.items() if k != "aside"}), encoding="utf-8")
os.utime(aside[0], (1, 1))
deliver_quiet()
ok(json.loads(aside[0].read_text(encoding="utf-8")).get("aside", "")[:4] >= "2026", "one an older Kit set aside gets its week from now")
gone = aside[0].with_name("unsent-eod" + "@2026-01-01-000000.job.json")
gone.write_text(json.dumps(dict(rec, aside="2026-01-01T00:00:00")), encoding="utf-8")
deliver_quiet()
ok(aside[0].exists() and not gone.exists(), "and one set aside over a week ago goes")
for f in b.glob("unsent-eod*.txt"):
    f.unlink()
key = aside[0].name[len("unsent-"):-len(".job.json")]
unsent = [sys.executable, str(kit / ".install/shared/bin/kit-unsent")]
r = subprocess.run(unsent, capture_output=True, text=True, env=env, cwd=str(kit))
ok("the eod run's text from" in r.stdout and f"kit-unsent resend {key} --yes" in r.stdout and
   "personal: needs checking" in r.stdout and "work: never started" in r.stdout, "kit-unsent lists it, with how", r.stdout)
sends(log)
log.write_text("", encoding="utf-8")
r = subprocess.run(unsent + ["resend", key, "--yes"], capture_output=True, text=True, env=env, cwd=str(kit))
lines = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
ok([x["side"] for x in lines] == ["work"] and lines[0]["sha"] == old["sides"]["work"]["sha256"] and
   f"kit-unsent confirm {key}" in r.stdout, "a resend sends only what never started, exactly as written", (r.stdout, lines))
r = subprocess.run(unsent + ["confirm", key], capture_output=True, text=True, env=env, cwd=str(kit))
ok(r.returncode == 0 and not list(b.glob("unsent-eod*")), "and confirming the other finishes it", r.stdout + r.stderr)

# -- 1.8.44 (R04): a delivery cut off before the runner recorded anything can still be resent ------------------------
home, kit = make_kit("cut")
b = kit / "briefs"
r, plan, log = first_delivery(home, kit, "morning", {"personal/imessage": ["failed"], "work/sms": ["failed"]})
for f in b.glob("unsent-morning*.txt"):
    f.unlink()
j = json.loads((b / "unsent-morning.job.json").read_text(encoding="utf-8"))
j["sides"]["personal"]["state"], j["sides"]["work"]["state"], j["attempts"] = "sending", "pending", []
(b / "unsent-morning.job.json").write_text(json.dumps(j), encoding="utf-8")
log.write_text("", encoding="utf-8")
r = subprocess.run([sys.executable, str(kit / ".install/shared/bin/kit-replay"), "today", "--resend"],
                   capture_output=True, text=True, env=env_for(home, plan, log), cwd=str(kit))
ok("nothing to resend" not in r.stderr, "kit-replay takes the job alone, with no failure recorded", r.stdout + r.stderr)
RUNSH = REPO / "platform/mac/morning/run.sh"
if shutil.which("zsh"):
    (kit / ".install/platform/mac/morning").mkdir(parents=True, exist_ok=True)
    shutil.copy2(RUNSH, kit / ".install/platform/mac/morning/run.sh")
    r = subprocess.run([sys.executable, str(kit / ".install/shared/bin/kit-replay"), "today", "--resend"],
                       capture_output=True, text=True, env=env_for(home, plan, log), cwd=str(kit), timeout=300)
    lines = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    left = json.loads((b / "unsent-morning.job.json").read_text(encoding="utf-8"))["sides"]
    ok([x["side"] for x in lines] == ["work"] and left["work"]["state"] == "sent" and left["personal"]["state"] == "sending",
       "the side that never started goes; the one cut off part way waits for you", (r.stdout, r.stderr, lines, left))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\ndelivery job tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
