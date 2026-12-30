#!/usr/bin/env python3
"""kit-textback keeps a reply that didn't send and sends it at a later poll, without running its command again,
and counts only delivered replies toward TEXTBACK_MAX_PER_HOUR (shared/bin/kit-textback).

The Messages reader, the command handler, and the sender are replaced in the process, so nothing reaches
Messages: a failed send, then a working one; failed sends that don't use up the hour's allowance; a reply kept
past its time is dropped; a late reply says which text it answers; nothing is resent while Kit is paused.
Throwaway Kit folder only.
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))


def main():
    if os.name == "nt":
        print("skip: kit-textback is macOS only")
        return 0
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-textback-resend-"))
    kit = tmp / "kit"
    (kit / ".install/platform/mac/textback/KitMessages.app").mkdir(parents=True)
    os.environ["KIT_DIR"] = str(kit)
    loader = importlib.machinery.SourceFileLoader("kit_textback_resend", str(REPO / "shared/bin/kit-textback"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    tb = importlib.util.module_from_spec(spec)
    loader.exec_module(tb)

    inbox, handled, works, sent = [], [], {"now": False}, []
    rowid = {"n": 100}

    def fetch(since, chats, wait):
        msgs, inbox[:] = list(inbox), []
        return rowid["n"], msgs, None

    def handle(text, ctx):
        handled.append(text)
        return f"Answer to {text}"

    def send(text, cfg, dry=False):
        if not works["now"]:
            return None
        msg = text if text.startswith(tb.base.PREFIX) else tb.base.PREFIX + text
        sent.append(msg)
        return msg

    def text_in(body, age=0):
        rowid["n"] += 1
        inbox.append({"rowid": rowid["n"], "date": time.time() - age, "text": body, "service": "iMessage"})

    tb.fetch, tb.handle, tb.textout.send = fetch, handle, send
    tb.chat_ids = lambda cfg: ["me"]
    cfg = {"TEXTBACK": "on", "IMESSAGE_TO": "me@example.com", "TEXTBACK_MAX_PER_HOUR": "2"}
    ctx = tb.context(cfg)
    st = {"last_rowid": 100, "since_time": 0}

    # ---- a failed send, then a working one
    text_in("Kit today")
    tb.check(st, cfg, ctx, wait=0)
    check("the command runs once", handled == ["Kit today"], handled)
    check("a reply that didn't send is kept, finished", len(st.get("unsent", [])) == 1
          and st["unsent"][0]["reply"] == "Answer to Kit today", st.get("unsent"))
    check("a failed send isn't counted toward the hour's limit", not st.get("answered"), st.get("answered"))
    on_disk = json.loads(tb.base.STATE.read_text())
    check("the kept reply is saved at once (a run that stops still has it)", len(on_disk.get("unsent", [])) == 1)
    check("and the state file is owner-only", (tb.base.STATE.stat().st_mode & 0o777) == 0o600,
          oct(tb.base.STATE.stat().st_mode & 0o777))
    works["now"] = True
    tb.check(st, cfg, ctx, wait=0)
    check("too soon to try again: not sent yet", not sent and len(st["unsent"]) == 1, sent)
    st["unsent"][0]["last"] -= tb.textout.RESEND_EVERY + 1
    tb.check(st, cfg, ctx, wait=0)
    check("the next poll sends it", sent == [tb.base.PREFIX + "Answer to Kit today"], sent)
    check("without running the command again", handled == ["Kit today"], handled)
    check("it's no longer waiting, and now it counts", not st["unsent"] and len(st.get("answered", [])) == 1,
          (st.get("unsent"), st.get("answered")))
    check("the log says it was resent", "resent after 2 tries" in tb.base.LOG.read_text())
    check("status shows the last answer as sent", st["last_answer"]["sent"] is True)

    # ---- failed sends don't use up the hour
    st = {"last_rowid": rowid["n"], "since_time": 0}
    works["now"] = False
    text_in("Kit one")
    text_in("Kit two")
    tb.check(st, cfg, ctx, wait=0)
    works["now"] = True
    text_in("Kit three")
    for u in st["unsent"]:
        u["last"] = time.time()          # not due yet, so the new text is answered first
    tb.check(st, cfg, ctx, wait=0)
    check("two failed replies don't stop a third text being answered (limit 2)",
          handled[-1] == "Kit three" and sent[-1].endswith("Answer to Kit three"), (handled, sent))
    for u in st["unsent"]:
        u["last"] -= tb.textout.RESEND_EVERY + 1
    tb.check(st, cfg, ctx, wait=0)
    check("the hour's limit still holds for what's delivered", len(st["answered"]) == 2 and len(st["unsent"]) == 1,
          (st.get("answered"), st.get("unsent")))

    # ---- a kept reply that's too old is dropped; a late one says which text it answers; paused
    st = {"last_rowid": rowid["n"], "since_time": 0, "unsent": [
        {"reply": "Old answer", "text": "Kit old", "asked": time.time() - tb.textout.RESEND_FOR - 60,
         "first": time.time() - tb.textout.RESEND_FOR - 60, "last": 0, "tries": 5},
        {"reply": "Late answer", "text": "Kit late", "asked": time.time() - 1800, "first": time.time() - 1700,
         "last": 0, "tries": 1}]}
    tb.base.PAUSED.parent.mkdir(parents=True, exist_ok=True)
    tb.base.PAUSED.write_text("paused\n")
    before = len(sent)
    tb.check(st, cfg, ctx, wait=0)
    check("paused: nothing is resent", len(sent) == before and any(u["text"] == "Kit late" for u in st["unsent"]),
          sent[before:])
    check("a reply kept past its time is dropped", not any(u["text"] == "Kit old" for u in st["unsent"])
          and "gave up resending" in tb.base.LOG.read_text())
    tb.base.PAUSED.unlink()
    tb.check(st, cfg, ctx, wait=0)
    check("a late reply says which text it answers", sent and sent[-1].startswith(tb.base.PREFIX + "(Your text from ")
          and sent[-1].endswith("Late answer"), sent[-1:])

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\ntextback resend tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
