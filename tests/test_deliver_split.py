#!/usr/bin/env python3
"""deliver.py with work and personal items going different ways (1.8.25): the personal channels never get the
run's whole text in place of a personal text it should have written. A missing personal text, an empty one, and an
explicit nothing (NO TEXT); a run with one text only (a failure notice), which still goes as it is; and kit-replay's
resend check, which reads a run's personal text the same way. Channels are stubs that record what they'd send.

Run: python3 tests/test_deliver_split.py
"""
import os
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SHARED = HERE.parent / "shared"
sys.path.insert(0, str(SHARED))
fails = []


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        fails.append(what)


tmp = pathlib.Path(tempfile.mkdtemp())
os.environ["HOME"] = str(tmp)
briefs = tmp / "briefs"
briefs.mkdir()
cfg = tmp / "config"
cfg.write_text('DELIVERY_PERSONAL="stub"\nDELIVERY_WORK="stub"\nPHONE_APPROVALS="off"\n')
import deliver  # noqa: E402

sent = []


def stub(ctx):
    sent.append((ctx.get("side"), ctx["text"]))
    return True


deliver.CHANNELS["stub"] = stub
WHOLE = "Kit · Mon 14-Dec\nTo-dos: WORKMARK review the ADR; PERSONALMARK call the roofer\nFull brief: briefs/2026-12-14.md"


def deliver_run(name="latest-text.txt", personal=None, work="Kit · Mon 14-Dec\nWORKMARK review the ADR\nFull brief"):
    for f in briefs.glob("*"):
        f.unlink()
    text = briefs / name
    text.write_text(WHOLE)
    stem = text.with_suffix("")
    if work is not None:
        pathlib.Path(f"{stem}-work.txt").write_text(work)
    if personal is not None:
        pathlib.Path(f"{stem}-personal.txt").write_text(personal)
    sent.clear()
    rc = deliver.main(["--mode", "morning", "--text", str(text), "--brief", str(briefs / "2026-12-14.md"),
                       "--config", str(cfg)])
    return rc, dict(sent)


rc, got = deliver_run(personal=None)
check("WORKMARK" not in got.get("personal", "") and "PERSONALMARK" not in got.get("personal", ""),
      "no personal text: the whole text never goes to the personal channel", got.get("personal", ""))
check("personal text wasn't written" in got.get("personal", "") and "briefs/2026-12-14.md" in got.get("personal", ""),
      "it gets a short notice naming the brief instead", got.get("personal", ""))
check(got.get("work", "").startswith("Kit · Mon 14-Dec\nWORKMARK"), "the work side gets its own text")
rc, got = deliver_run(personal="   \n")
check("WORKMARK" not in got.get("personal", "") and "wasn't written" in got.get("personal", ""),
      "an empty personal text: the same notice, not the whole text")
rc, got = deliver_run(personal="NO TEXT")
check("personal" not in got and "work" in got, "NO TEXT for the personal side: nothing goes there")
rc, got = deliver_run(personal="Kit · Mon 14-Dec\nPERSONALMARK call the roofer\nFull brief")
check(got.get("personal", "").startswith("Kit · Mon 14-Dec\nPERSONALMARK"), "a personal text goes as written")
rc, got = deliver_run(name="eod-text.txt", personal=None, work=None)
check("WORKMARK" not in got.get("personal", "") and "wasn't written" in got.get("personal", ""),
      "a run whose prompt writes both (the end of day) gets the notice even with no work text either")
rc, got = deliver_run(name="failure-morning.txt", personal=None, work=None)
check(got.get("personal") == WHOLE and "work" not in got,
      "a text with no versions at all (a failure notice) still goes to the personal side as it is")

# 1.8.40 (F02): a resend from the kept copy (briefs/unsent-eod.txt, its versions gone) still never sends the whole text
# to the personal side; and a personal Outlook draft carries the personal text, not the whole brief.
rc, got = deliver_run(name="unsent-eod.txt", personal=None, work=None)
check("WORKMARK" not in got.get("personal", "") and "wasn't written" in got.get("personal", ""),
      "a resend of an end-of-day text from its kept copy gets the notice, not the whole text")
for mode in ("morning", "weekly", "worklist"):
    rc, got = deliver_run(name=f"unsent-{mode}.txt", personal=None, work=None)
    check("WORKMARK" not in got.get("personal", ""), f"and the same for a kept {mode} text")
drafts = []
real_outlook = deliver.CHANNELS.get("outlook-drafts")
deliver.CHANNELS["outlook-drafts"] = lambda ctx: drafts.append((ctx.get("side"), ctx["brief"], ctx["text"])) or True
(briefs / "2026-12-14.md").parent.mkdir(exist_ok=True)
cfg2 = tmp / "config-outlook"
cfg2.write_text('DELIVERY_PERSONAL="outlook-drafts"\nDELIVERY_WORK="stub"\nPHONE_APPROVALS="off"\n')
for f in briefs.glob("*"):
    f.unlink()
(briefs / "latest-text.txt").write_text(WHOLE)
(briefs / "latest-text-personal.txt").write_text("Kit · Mon 14-Dec\nPERSONALMARK call the roofer")
(briefs / "latest-text-work.txt").write_text("Kit · Mon 14-Dec\nWORKMARK review the ADR")
(briefs / "2026-12-14.md").write_text("# Brief\n\n## Work\n- WORKMARK review the ADR [work]\n\n## Home\n- PERSONALMARK\n")
deliver.main(["--mode", "morning", "--text", str(briefs / "latest-text.txt"), "--brief", str(briefs / "2026-12-14.md"),
              "--config", str(cfg2)])
check(drafts and drafts[0][0] == "personal" and drafts[0][1] == "" and "WORKMARK" not in drafts[0][2]
      and "PERSONALMARK" in drafts[0][2], "a personal Outlook draft gets the personal text, never the whole brief",
      drafts)
if real_outlook:
    deliver.CHANNELS["outlook-drafts"] = real_outlook

# One side goes and the other doesn't (1.8.26): exit 3, a receipt per side and channel, and a resend of that side only.
def badstub(ctx):
    sent.append((ctx.get("side"), "FAILED:" + ctx["text"]))
    return False


deliver.CHANNELS["badstub"] = badstub
import json  # noqa: E402
cfg2 = tmp / "config2"
cfg2.write_text('DELIVERY_PERSONAL="badstub"\nDELIVERY_WORK="stub"\nPHONE_APPROVALS="off"\n')
receipt = tmp / "receipt.json"


def deliver_part(conf, *extra):
    sent.clear()
    return deliver.main(["--mode", "morning", "--text", str(briefs / "latest-text.txt"), "--config", str(conf),
                         "--receipt", str(receipt), *extra])


deliver_run(personal="Kit · Mon 14-Dec\nPERSONALMARK call the roofer\nFull brief")
rc = deliver_part(cfg2)
r = json.loads(receipt.read_text()) if receipt.exists() else {}
check(rc == 3, "work goes, personal fails: exit 3 (in part), not 0", rc)
check(r.get("sides", {}).get("work", {}).get("state") == "sent"
      and r.get("sides", {}).get("personal", {}).get("state") == "failed"
      and r["sides"]["personal"]["channels"] == {"badstub": False} and r["sides"]["work"]["channels"] == {"stub": True},
      "the receipt has each side and each channel", r)
check("WORKMARK" not in receipt.read_text() and "PERSONALMARK" not in receipt.read_text(), "the receipt holds no text")
rc = deliver_part(cfg, "--only-failed", str(receipt))
got = dict(sent)
check(rc == 0 and "work" not in got and got.get("personal", "").startswith("Kit · Mon 14-Dec\nPERSONALMARK"),
      "a resend with the receipt sends only the personal side", (rc, got))
r2 = json.loads(receipt.read_text())
check(r2["sides"]["work"]["state"] == "sent before" and r2["sides"]["personal"]["state"] == "sent",
      "and its own receipt says the work side went before", r2)
cfg3 = tmp / "config3"
cfg3.write_text('DELIVERY_PERSONAL="badstub"\nDELIVERY_WORK="badstub"\nPHONE_APPROVALS="off"\n')
check(deliver_part(cfg3) == 1, "nothing goes: exit 1")
check(deliver.main(["--mode", "morning", "--text", str(briefs / "latest-text.txt"), "--channels", "badstub stub",
                    "--config", str(cfg)]) == 0, "one audience, one of two channels works: exit 0, as before")

# kit-replay reads a run's kept personal text the same way.
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
loader = importlib.machinery.SourceFileLoader("kit_replay", str(SHARED / "bin" / "kit-replay"))
spec = importlib.util.spec_from_loader("kit_replay", loader)
kr = importlib.util.module_from_spec(spec)
loader.exec_module(kr)
kit = tmp / "kit"
(kit / "briefs").mkdir(parents=True)
split_cfg = {"DELIVERY_PERSONAL": "imessage", "DELIVERY_WORK": "local"}
check(kr.resend_refusal(kit, split_cfg, "morning") is not None, "replay: no kept personal text, no resend")
(kit / "briefs/unsent-morning-personal.txt").write_text("")
check(kr.resend_refusal(kit, split_cfg, "morning") is not None, "replay: an empty one, no resend")
(kit / "briefs/unsent-morning-personal.txt").write_text("NO TEXT")
check(kr.resend_refusal(kit, split_cfg, "morning") is None, "replay: NO TEXT is a text (nothing goes, as at first)")
(kit / "briefs/unsent-morning-personal.txt").write_text("Kit · personal")
check(kr.resend_refusal(kit, split_cfg, "morning") is None, "replay: a kept personal text can be resent")
(kit / "briefs/unsent-morning-personal.txt").unlink()
(kit / "briefs/unsent-morning.receipt.json").write_text(json.dumps(
    {"sides": {"personal": {"state": "sent"}, "work": {"state": "failed"}}}))
check(kr.failed_sides(kit, "morning") == {"work"} and kr.resend_refusal(kit, split_cfg, "morning") is None,
      "replay: when the personal side went, only the work side is resent, with no personal version needed")
(kit / "briefs/unsent-morning.receipt.json").write_text(json.dumps(
    {"sides": {"personal": {"state": "failed"}, "work": {"state": "sent"}}}))
check(kr.resend_refusal(kit, split_cfg, "morning") is not None,
      "replay: when the personal side is the one to resend, its version is still required")

# 1.8.40 (F21): a resend merges what it did into the receipt it was given, so a later resend never sends a side twice.
import json as _json  # noqa: E402
failing = set()


def flaky(ctx):
    if ctx.get("side") in failing:
        return False
    sent.append((ctx.get("side"), ctx["text"]))
    return True


deliver.CHANNELS["stub"] = flaky
for f in briefs.glob("*"):
    f.unlink()
txt = briefs / "latest-text.txt"
txt.write_text(WHOLE)
(briefs / "latest-text-work.txt").write_text("Kit · Mon 14-Dec\nWORKMARK review the ADR\nFull brief")
(briefs / "latest-text-personal.txt").write_text("Kit · Mon 14-Dec\nPERSONALMARK call the roofer\nFull brief")
first = tmp / "delivery-morning.json"
kept = briefs / "unsent-morning.receipt.json"
failing.update({"personal", "work"})
sent.clear()
rc = deliver.main(["--mode", "morning", "--text", str(txt), "--config", str(cfg), "--receipt", str(first)])
check(rc == 1 and not sent and {k: v["state"] for k, v in _json.loads(first.read_text())["sides"].items()}
      == {"personal": "failed", "work": "failed"}, "both sides fail: the receipt says so", rc)
kept.write_text(first.read_text())                       # what the runner keeps for kit-replay --resend
failing.clear()
failing.add("personal")
sent.clear()
rc = deliver.main(["--mode", "morning", "--text", str(txt), "--config", str(cfg), "--only-failed", str(kept)])
r1 = _json.loads(kept.read_text())["sides"]
check(rc == 3 and [s for s, _ in sent] == ["work"] and r1["work"]["state"] == "sent" and r1["work"]["attempts"] == 2
      and r1["personal"]["state"] == "failed" and r1["personal"]["attempts"] == 2,
      "a resend where only work goes: merged into the kept receipt before it returns (work sent, two attempts)", r1)
failing.clear()
sent.clear()
rc = deliver.main(["--mode", "morning", "--text", str(txt), "--config", str(cfg), "--only-failed", str(kept)])
check(rc == 0 and [s for s, _ in sent] == ["personal"] and "WORKMARK" not in sent[0][1],
      "a second resend sends only the personal text: work never goes twice", sent)
r2 = _json.loads(kept.read_text())["sides"]
check(r2["personal"]["state"] == "sent" and r2["personal"]["attempts"] == 3 and r2["work"]["state"] == "sent",
      "and the receipt records it", r2)
sent.clear()
rc = deliver.main(["--mode", "morning", "--text", str(txt), "--config", str(cfg), "--only-failed", str(kept),
                   "--test"])
check(_json.loads(kept.read_text())["sides"] == r2, "a test send leaves the kept receipt as it was")

# 1.8.43 (review R02): delivery's last look, the one the preview flags with. A personal text that exists but has a
# [work] sentence in it goes without that sentence; one with nothing but [work] gets a notice; the work text never
# carries a line marked personal; and the frozen job (what a resend sends) holds the same texts.
cfg.write_text('DELIVERY_PERSONAL="stub"\nDELIVERY_WORK="stub"\nPHONE_APPROVALS="off"\n')
rc, got = deliver_run(personal="Kit · Mon 14-Dec\nPERSONALMARK call the roofer. [work] WORKLEAK the budget call moved.\n"
                               "Full brief")
check(rc == 0 and "WORKLEAK" not in got.get("personal", "") and "PERSONALMARK call the roofer." in got.get("personal", "")
      and "Full brief" in got.get("personal", ""), "a [work] sentence in the personal text is held, the rest goes",
      got.get("personal", ""))
rc, got = deliver_run(personal="[work] WORKLEAK the budget call moved.")
check("WORKLEAK" not in got.get("personal", "") and "only [work] items" in got.get("personal", ""),
      "a personal text with nothing but [work] in it: a notice, not the text", got.get("personal", ""))
rc, got = deliver_run(personal="Kit · Mon 14-Dec\nPERSONALMARK call the roofer",
                      work="Kit · Mon 14-Dec\nWORKMARK review the ADR\nPERSONALLEAK pick up the cake (personal)\nFull brief")
check("PERSONALLEAK" not in got.get("work", "") and "WORKMARK" in got.get("work", ""),
      "a line marked personal in the work text is held", got.get("work", ""))
jobf = tmp / "unsent-morning.job.json"
for f in briefs.glob("*"):
    f.unlink()
txt.write_text(WHOLE)
(briefs / "latest-text-work.txt").write_text("Kit · Mon 14-Dec\nWORKMARK review the ADR")
(briefs / "latest-text-personal.txt").write_text("PERSONALMARK call the roofer. [work] WORKLEAK the budget call moved.")
failing.add("personal")
sent.clear()
rc = deliver.main(["--mode", "morning", "--text", str(txt), "--config", str(cfg), "--job", str(jobf)])
job = _json.loads(jobf.read_text()) if jobf.exists() else {}
check(rc != 0 and "WORKLEAK" not in _json.dumps(job) and "PERSONALMARK" in _json.dumps(job),
      "the frozen job a resend sends from holds the same: the [work] sentence isn't in it", job)
failing.clear()

print()
print("split delivery tests: " + ("all passed" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
