#!/usr/bin/env python3
"""Deliver a finished Kit run (morning brief, weekly review, ...) to its owner. Cross-platform.

  python3 deliver.py --mode morning --text briefs/latest-text.txt --brief briefs/2026-01-05.md
  python3 deliver.py --mode weekly  --text briefs/weekly-text.txt --brief briefs/weekly-...md --test

The run scripts (platform/mac/morning/run.sh, platform/windows/morning/run.ps1) call this after
the agent has written its files. The channels come from DELIVERY in the shared config
(.install/shared/morning/config), space-separated, any of:

  local           (default) desktop notification with the first lines of the text, then a
                  dashboard rebuild. The brief itself is already on disk.
  outlook-drafts  save the brief as a draft in Outlook's Drafts folder, addressed to
                  DELIVERY_EMAIL_TO. No window opens and nothing is sent: open Drafts to read it.
                  Falls back to local if Outlook isn't running or scripting fails.
  outlook-review  the same draft, but opened in a window for review. Never sent.
  imessage        LEGACY, macOS, opt-in: texts the short version by iMessage to IMESSAGE_TO
                  (then IMESSAGE_TO_ALT). Leaves Microsoft 365; not for work content.
  sms             LEGACY, Windows, opt-in: SMS gateway hook (a stub until you wire a provider).
                  Leaves Microsoft 365; not for work content.

Work and personal items can go different ways: set DELIVERY_PERSONAL and DELIVERY_WORK (the
`kit-settings delivery personal|work ...` command does this) and the run's personal-only text
(<text>-personal.txt) goes to the personal channels, its work-only text (<text>-work.txt) to the
work channels. Work channels never get the full brief, so personal details stay out of work mail,
and personal channels never get the main text in place of a personal text a run should have
written (1.8.25): they get a short notice that names the brief. A run with one text only (a
failure notice, the open read) still sends that text to the personal side.

Kit never sends mail: the Outlook channels only ever save or open a draft. Outlook must already
be running; this script never launches it. Each channel's result goes to stdout, and --receipt FILE
records it (each side, each channel, whether it went; no text). Exit 0 when every side with something
to send went (one channel of a side is enough), 3 when one side went and another didn't (1.8.26: the
runner keeps the one that didn't for kit-replay --resend, and --only-failed RECEIPT sends only that
side), and 1 when nothing went. A resend merges what it did into that RECEIPT before it returns (1.8.40): a side that
went is marked sent, with the attempts counted, so the next resend never sends it twice, whichever runner (run.sh,
run.ps1, kit-unsent) called it. --test prefixes "[Test]" to the notification and "Kit TEST" to the
draft subject. --channels overrides DELIVERY and --config reads another settings file (both for
testing).

One delivery job for every send and retry (1.8.41, kit_job.py): with --job FILE (the runners pass
briefs/unsent-MODE.job.json) the text each side gets is frozen in FILE, with its SHA-256, before anything is sent,
and each side's state and every attempt are written as they happen; FILE is removed once every side went. A resend
is `--resend FILE` from every door (kit-replay --resend through run.sh or run.ps1, kit-unsent resend): it sends
exactly those texts, never one rebuilt from the files around them (no new phone code, no other brief), to the sides
that never went, through the channels configured now. A send that may have gone needs checking (Messages didn't
answer within its time after the text was handed to it, or a job was found mid-send): exit 3 like a delivery in
part, and no resend repeats it unless --include-uncertain says so; `--confirm FILE [--side SIDE]` records that it
arrived. A resend exits 0 when nothing is left, 3 when something went this time and something is left, 1 when
nothing went, and 4 when nothing was due (what's left needs checking). --keep-sent NAME keeps what the run's job sent, once
nothing is left of it, as NAME.txt, NAME-work.txt and NAME-personal.txt (1.9.12: a job with no text files beside it left no copy).
"""
import argparse
import contextlib
import datetime as dt
import html
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
try:
    import kit_inbox  # phone approval codes and OneDrive publishing (phone and remote, phase 1)
except ImportError:
    kit_inbox = None
try:
    import kit_audience  # whose text goes where under split delivery, shared with kit-replay (1.8.25)
except ImportError:      # an install without it still delivers, holding a missing personal text the same way
    kit_audience = None
import kit_job  # noqa: E402  one delivery job for every send and retry (1.8.41)
import kit_save
import kit_logs
import kit_day  # noqa: E402

HOME = pathlib.Path.home()
KIT = HOME / "Claude/Agents/kit"
SHARED = pathlib.Path(__file__).resolve().parent
CONFIG = KIT / ".install/shared/morning/config"
DASHBOARD = pathlib.Path(__file__).resolve().parent / "dashboard.py"
IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"
KNOWN = ("local", "outlook-drafts", "outlook-review", "imessage", "sms")
UNCERTAIN = "uncertain"            # a channel's answer when its text may have gone and it can't tell (1.8.41)
REACHES_PHONE = ("imessage", "sms")  # an error in one of these after it began may have sent the text
TIMED_OUT = 124                    # run()'s code when the command didn't finish in its time


def say(msg):
    print(f"deliver: {msg}", flush=True)


def read_config(path=CONFIG):
    """Parse the shared KEY="value" config (shell syntax) without sourcing it."""
    cfg = {}
    if not path.exists():
        return cfg
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        t = line.strip()
        if not t or t.startswith("#") or "=" not in t:
            continue
        key, val = t.split("=", 1)
        key, val = key.strip(), val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].strip()
        cfg[key] = val
    return cfg


def run(cmd, timeout=120, env=None, stdin=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=env, input=stdin)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except subprocess.TimeoutExpired:
        return TIMED_OUT, "", f"no answer within {timeout} seconds"
    except (OSError, subprocess.SubprocessError) as ex:
        return 1, "", str(ex)


# --- markdown -> simple HTML (stdlib only) ---------------------------------------------------

def _inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)
    return s


def md_to_html(md):
    out, para, lists = [], [], []

    def flush_para():
        if para:
            out.append("<p>" + "<br>".join(_inline(p) for p in para) + "</p>")
            para.clear()

    def close_lists(depth=0):
        while len(lists) > depth:
            out.append(f"</{lists.pop()}>")

    for raw in md.splitlines():
        line = raw.rstrip()
        m_head = re.match(r"^(#{1,6})\s+(.*)$", line)
        m_item = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", line)
        if not line.strip():
            flush_para()
            close_lists()
        elif m_head:
            flush_para()
            close_lists()
            n = len(m_head.group(1))
            out.append(f"<h{n}>{_inline(m_head.group(2))}</h{n}>")
        elif re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", line):
            flush_para()
            close_lists()
            out.append("<hr>")
        elif m_item:
            flush_para()
            depth = len(m_item.group(1).expandtabs(4)) // 2 + 1
            tag = "ol" if m_item.group(2)[0].isdigit() else "ul"
            close_lists(depth)
            if len(lists) == depth and lists[-1] != tag:
                close_lists(depth - 1)
            while len(lists) < depth:
                out.append(f"<{tag}>")
                lists.append(tag)
            text = re.sub(r"^\[( |x|X)\]\s+", lambda m: "&#9745; " if m.group(1) != " "
                          else "&#9744; ", _inline(m_item.group(3)))
            out.append(f"<li>{text}</li>")
        else:
            close_lists()
            para.append(line.strip())
    flush_para()
    close_lists()
    return ("<html><body style=\"font-family:-apple-system,Segoe UI,Helvetica,Arial,"
            "sans-serif;font-size:14px\">\n" + "\n".join(out) + "\n</body></html>")


# --- channel: local --------------------------------------------------------------------------

WIN_TOAST = r"""
$ErrorActionPreference = 'Stop'
$title = $env:KIT_NOTIFY_TITLE
$body  = $env:KIT_NOTIFY_BODY
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$t = [System.Security.SecurityElement]::Escape($title)
$b = [System.Security.SecurityElement]::Escape($body)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
# Single quotes only in this script, so it survives Windows command-line quoting intact.
$xml.LoadXml('<toast><visual><binding template=''ToastGeneric''><text>' + $t + '</text><text>' + $b + '</text></binding></visual></toast>')
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
# Windows PowerShell's own app ID, so no app registration is needed.
$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
"""


def notify(title, body):
    """Desktop notification. Returns True if it was shown (or at least handed to the OS)."""
    if IS_MAC:
        rc, _, err = run(["/usr/bin/osascript", "-e", "on run argv",
                          "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                          "-e", "end run", title, body], timeout=30)
        if rc == 0:
            return True
        say(f"local: notification failed: {err[:200]}")
        return False
    if IS_WIN:
        # Built-in WinRT toast API; needs Windows PowerShell 5.1 (powershell.exe), not pwsh 7.
        env = dict(os.environ, KIT_NOTIFY_TITLE=title, KIT_NOTIFY_BODY=body)
        rc, _, err = run(["powershell.exe", "-NoProfile", "-NonInteractive",
                          "-ExecutionPolicy", "Bypass", "-Command", WIN_TOAST], timeout=60, env=env)
        if rc == 0:
            return True
        say(f"local: toast unavailable ({err[:200]}); message follows")
        say(f"local: {title}: {body}")
        return False
    say(f"local: no notifier on this OS; message follows: {title}: {body}")
    return False


def rebuild_dashboard():
    if not DASHBOARD.exists():
        say("local: dashboard.py not found; skipped rebuild")
        return False
    rc, _, err = run([sys.executable, str(DASHBOARD)], timeout=120)
    if rc == 0:
        say("local: dashboard rebuilt")
        return True
    say(f"local: dashboard rebuild failed: {err[:200]}")
    return False


def ch_local(ctx):
    lines = [ln.strip() for ln in ctx["text"].splitlines() if ln.strip()]
    body = " ".join(lines[:2])[:220] or f"Kit's {ctx['mode']} run finished."
    title = (("[Test] " if ctx["test"] else "") + f"Kit {ctx['mode']}"
             + (f" ({ctx['side']})" if ctx.get("side") else ""))
    shown = notify(title, body)
    if shown:
        say("local: notification shown")
    dash = rebuild_dashboard()
    # The brief is already on disk; local counts as delivered if either step worked.
    return shown or dash


# --- channels: outlook-drafts / outlook-review -----------------------------------------------

MAC_OUTLOOK = r'''
on run argv
    set theTo to item 1 of argv
    set theSubject to item 2 of argv
    set bodyPath to item 3 of argv
    set doOpen to (item 4 of argv) is "open"
    set theBody to read (POSIX file bodyPath) as «class utf8»
    if application "Microsoft Outlook" is not running then error "Outlook is not running" number 1001
    tell application "Microsoft Outlook"
        -- A new outgoing message is saved in Drafts. Kit never sends it.
        set newMsg to make new outgoing message with properties {subject:theSubject, content:theBody}
        make new to recipient at newMsg with properties {email address:{address:theTo}}
        if doOpen then
            open newMsg
            activate
        end if
    end tell
    return "ok"
end run
'''

WIN_OUTLOOK = r"""
$ErrorActionPreference = 'Stop'
# Attach to the running Outlook only; never start it.
try { $ol = [Runtime.InteropServices.Marshal]::GetActiveObject('Outlook.Application') }
catch { [Console]::Error.WriteLine('Outlook is not running'); exit 3 }
$m = $ol.CreateItem(0)   # olMailItem
$m.To = $env:KIT_MAIL_TO
$m.Subject = $env:KIT_MAIL_SUBJECT
$m.HTMLBody = Get-Content -LiteralPath $env:KIT_MAIL_BODY_FILE -Raw -Encoding UTF8
$m.Save()                # lands in Drafts. Kit never calls .Send().
if ($env:KIT_MAIL_OPEN -eq '1') { $m.Display() }
Write-Output 'ok'
"""


def outlook_draft(ctx, open_window):
    label = "outlook-review" if open_window else "outlook-drafts"
    to = ctx["cfg"].get("DELIVERY_EMAIL_TO", "").strip()
    if not to:
        say(f"{label}: DELIVERY_EMAIL_TO is not set")
        return False
    subject = (("Kit TEST " if ctx["test"] else "Kit ") + ("work " if ctx.get("side") == "work" else "")
               + f"{ctx['mode']} brief {ctx['date']}")
    source = ctx["brief"] if ctx["brief"].strip() else ctx["text"]
    body = md_to_html(source)
    fd, body_path = tempfile.mkstemp(prefix="kit-deliver-", suffix=".html")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
        if IS_MAC:
            rc, out, err = run(["/usr/bin/osascript", "-", to, subject, body_path,
                                "open" if open_window else "save"], timeout=120,
                               stdin=MAC_OUTLOOK)
        elif IS_WIN:
            env = dict(os.environ, KIT_MAIL_TO=to, KIT_MAIL_SUBJECT=subject,
                       KIT_MAIL_BODY_FILE=body_path, KIT_MAIL_OPEN="1" if open_window else "0")
            rc, out, err = run(["powershell.exe", "-NoProfile", "-NonInteractive",
                                "-ExecutionPolicy", "Bypass", "-Command", WIN_OUTLOOK],
                               timeout=120, env=env)
        else:
            say(f"{label}: Outlook scripting isn't available on this OS")
            return False
    finally:
        try:
            os.unlink(body_path)
        except OSError:
            pass
    if rc == 0 and out.endswith("ok"):
        say(f"{label}: draft '{subject}' saved to Drafts for {to}"
            + (" and opened for review" if open_window else "") + "; not sent")
        return True
    if rc == TIMED_OUT:
        say(f"{label}: Outlook didn't answer in 2 minutes, so the draft '{subject}' may or may not have been saved: look in Drafts before asking for it again")
        return False
    say(f"{label}: failed: {(err or out)[:300]}")
    return False


def ch_outlook_drafts(ctx):
    return outlook_draft(ctx, open_window=False)


def ch_outlook_review(ctx):
    return outlook_draft(ctx, open_window=True)


# --- legacy channels (opt-in) ----------------------------------------------------------------

# LEGACY: iMessage goes through Apple's servers, outside Microsoft 365. Opt-in only, and never
# for work content.
MAC_IMESSAGE = r'''
on run argv
  tell application "Messages"
    set svc to 1st account whose service type = iMessage
    send (item 2 of argv) to participant (item 1 of argv) of svc
  end tell
end run
'''


SENT_LEDGER = KIT / ".install/textback/sent.jsonl"


def record_sent(text, source=""):
    """Remember a hash of each text Kit sends, so kit-textback never takes Kit's own texts, which
    land in the same conversation, for commands; and keep a copy for the weekly sent-text audit (kit_texts,
    1.8.29: owner-only, SENT_TEXTS_DAYS days)."""
    try:
        import kit_texts
        kit_texts.log_text(text, source)
    except Exception:  # noqa: BLE001 - the copy never stops a text
        kit_logs.note()
        pass
    try:
        import kit_texts
        kit_texts.receipt(SENT_LEDGER, text)     # one at a time with text-back, which trims the same file (1.10.0)
    except (ImportError, OSError) as e:
        say(f"the text went, but it couldn't be noted for text-back ({type(e).__name__})")


def let_go_of_the_run_lock():
    """Before a long wait to send: the run's work is done, so the next run needn't wait for it (1.9.2; run.sh says which lock,
    and with which token). Only the run's own lock is let go, under the same guard run.sh uses; any trouble keeps it."""
    lock, held = os.environ.get("KIT_RUN_LOCK", ""), os.environ.get("KIT_RUN_LOCK_TOKEN", "")
    if not lock or not held or IS_WIN:
        return False
    try:
        import fcntl
        import shutil
        d = pathlib.Path(lock)
        with open(d.with_name(".run.lock.guard"), "a", encoding="utf-8") as guard:
            for _ in range(60):
                try:
                    fcntl.lockf(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                return False
            if (d / "token").read_text(encoding="utf-8").strip() != held:
                return False
            if os.environ.get("KIT_RUN_SENDING"):
                kit_save.text(pathlib.Path(os.environ["KIT_RUN_SENDING"]), os.environ.get("KIT_RUN_PID", "") + "\n")
            shutil.rmtree(d)
        say("the run lock is free while this waits")
        return True
    except (OSError, ImportError) as e:
        say(f"the run lock stays held while this waits ({type(e).__name__})")
        return False


def ch_imessage(ctx):
    if not IS_MAC:
        say("imessage: macOS only")
        return False
    cfg = ctx["cfg"]
    targets = [t for t in (cfg.get("IMESSAGE_TO", ""), cfg.get("IMESSAGE_TO_ALT", "")) if t]
    if not targets:
        say("imessage: IMESSAGE_TO is not set")
        return False
    msg = ("[Test] " if ctx["test"] else "") + ctx["text"]
    # The rest day (REST_DAY, 1.8.18) and quiet hours (QUIET_HOURS, 1.8.23): the text waits for them to end; the
    # next run after sends what was held. When quiet hours end within QUIET_HOURS_WAIT minutes, it waits for the end,
    # then checks every hold again before it goes (1.8.27): quiet hours that end as a midnight-bounded rest day begins
    # hold it for the rest day's end instead. It never waits twice.
    if not ctx["test"]:
        try:
            import kit_restday
            what, arg = kit_restday.brief_decision(cfg=cfg)
            if what == "wait":
                say(f"imessage: quiet hours end in {int(arg // 60)} min; sending then")
                let_go_of_the_run_lock()
                time.sleep(arg)
                what, arg = kit_restday.brief_decision(cfg=cfg)
                if what == "wait":            # still inside them after the wait: hold it rather than wait again
                    what = "hold"
            if what == "hold" and kit_restday.hold(msg, "brief", cfg=cfg):
                say("imessage: held for the end of the rest day or quiet hours (kit-restday list)")
                return True
        except Exception as e:  # noqa: BLE001 - the rest day never stops a delivery
            say(f"imessage: rest day check skipped ({e})")
    # Keep trying for about 20 minutes (one try in test mode), as the old run.sh did.
    waits = (0,) if ctx["test"] else (0, 120, 240, 360, 480)
    for wait in waits:
        time.sleep(wait)
        for to in targets:
            rc, _, err = run(["/usr/bin/osascript", "-", to, msg], timeout=60, stdin=MAC_IMESSAGE)
            if rc == 0:
                record_sent(msg, ctx.get("mode") or "")
                say("imessage: texted")
                return True
            if rc == TIMED_OUT:
                # Messages had the text and didn't answer: it may have gone. Trying again could send it twice, so it
                # isn't tried again; the delivery job marks it as needing checking (1.8.41).
                record_sent(msg, ctx.get("mode") or "")
                say(f"imessage: Messages didn't answer ({err}); the text may have gone, so it isn't sent again: "
                    "needs checking")
                return UNCERTAIN
            say(f"imessage: send failed: {err[:200]}")
    return False


# LEGACY: an SMS gateway is a third party outside Microsoft 365. Opt-in only, never for work
# content. The API key is referenced by the NAME of an environment variable, never stored.
def ch_sms(ctx):
    if not IS_WIN:
        say("sms: Windows only")
        return False
    cfg = ctx["cfg"]
    to, url, key_env = (cfg.get("DELIVERY_SMS_TO", ""), cfg.get("DELIVERY_SMS_API_URL", ""),
                        cfg.get("DELIVERY_SMS_API_KEY_ENV", ""))
    if not (to and url and key_env):
        say("sms: not configured (need DELIVERY_SMS_TO, DELIVERY_SMS_API_URL, "
            "DELIVERY_SMS_API_KEY_ENV)")
        return False
    if not os.environ.get(key_env):
        say(f"sms: environment variable {key_env} is not set")
        return False
    # TODO (hook): POST to your provider here and return True only on a confirmed send.
    say("sms: hook present but not implemented")
    return False


CHANNELS = {
    "local": ch_local,
    "outlook-drafts": ch_outlook_drafts,
    "outlook-review": ch_outlook_review,
    "imessage": ch_imessage,
    "sms": ch_sms,
}


def split_text(text_path, side):
    """briefs/latest-text.txt -> briefs/latest-text-work.txt (or -personal)."""
    if not text_path:
        return None
    p = pathlib.Path(text_path)
    return p.with_name(f"{p.stem}-{side}{p.suffix}")


def side_text(path):
    """(text, state) for one side's own text: kit_audience.side_text, or the same reading when it isn't installed."""
    if kit_audience is not None:
        return kit_audience.side_text(path)
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace").strip() if path else None
    except OSError:
        text = None
    return ("", "missing") if text is None else ("", "empty") if not text else ("", "nothing") \
        if text == "NO TEXT" else (text, "ok")


def writes_both(text_path, work_state):
    if kit_audience is not None:
        return kit_audience.writes_both(text_path, work_state)
    return True   # without the list, a missing personal text is held: the safe side


def ka_final_check(side, text):
    """(text, held): kit_audience.final_check, or, without it, the personal side's [work] lines held (the safe side)."""
    if kit_audience is not None:
        return kit_audience.final_check(side, text)
    lines = (text or "").splitlines()
    held = [ln for ln in lines if side == "personal" and re.search(r"(?i)\[work\]", ln)]
    return "\n".join(ln for ln in lines if ln not in held).strip(), held


def held_notice(ctx, a, all_work=False):
    """What the personal channels get when a run's personal text is missing, or (ALL_WORK) had nothing but [work]
    items in it: no item from it, only where to look."""
    brief = f"briefs/{pathlib.Path(a.brief).name}" if a.brief else "the brief"
    why = ("Its personal text had only [work] items in it, so they aren't sent here." if all_work else
           "Its personal text wasn't written, so the whole text isn't sent here (it has work items in it).")
    return f"Kit · {ctx['mode']} {ctx['date']}\n{why}\nFull brief: {brief}"


def deliver_group(names, ctx, label=""):
    """Run each channel once; an Outlook channel that fails falls back to local. {channel: "sent", "failed", or
    "uncertain" (it may have gone: a channel that said so, or an error in one that reaches the phone)}."""
    results, fallback = {}, False
    for name in dict.fromkeys(names):  # de-duplicate, keep order
        key = label + name
        fn = CHANNELS.get(name)
        if fn is None:
            say(f"{key}: unknown channel (known: {', '.join(KNOWN)})")
            results[key] = "failed"
            continue
        try:
            got = fn(ctx)
            results[key] = UNCERTAIN if got == UNCERTAIN else "sent" if got else "failed"
        except Exception as ex:  # noqa: BLE001 - one bad channel must not stop the others
            say(f"{key}: error: {ex}")
            results[key] = UNCERTAIN if name in REACHES_PHONE else "failed"
        if name.startswith("outlook-") and results[key] != "sent":
            fallback = True
    if fallback and "local" not in names:
        say(f"{label}falling back to local")
        results[label + "local (fallback)"] = "sent" if CHANNELS["local"](ctx) else "failed"
    return results


def side_state(results):
    """A side's state from its channels' results: sent when one went, uncertain when one may have, else failed."""
    vals = list(results.values())
    return "sent" if "sent" in vals else UNCERTAIN if UNCERTAIN in vals else "failed" if vals else "nothing"


def side_channels(side, cfg, override=None):
    """The channels a side goes through, as configured now (or --channels)."""
    if override:
        return override.lower().split()
    if side == "all":
        return (cfg.get("DELIVERY", "") or "local").lower().split()
    return (cfg.get(f"DELIVERY_{side.upper()}", "") or "local").lower().split()


def job_lock(path):
    """One delivery of a job at a time: the short shared lock (kit_ledger.locked) on the job's file."""
    try:
        import kit_ledger
        return kit_ledger.locked(path, kit=KIT, desk="delivery")
    except ImportError:
        return contextlib.nullcontext()


def send_sides(job, sides, cfg, override, ctx, job_path, by):
    """Send each side's frozen text through its channels, writing the job before (sending) and after each one.
    {side: {channel: result}}."""
    out = {}
    for side in sides:
        s = job["sides"][side]
        side_ctx = dict(ctx, text=s["text"], brief=s.get("brief", ""), side=None if side == "all" else side)
        s["state"] = "sending"
        if job_path:
            kit_job.save(job_path, job)
        got = deliver_group(side_channels(side, cfg, override), side_ctx, label="" if side == "all" else f"{side}/")
        s["state"] = side_state(got)
        s["attempts"] = int(s.get("attempts") or 0) + 1
        for key, res in got.items():
            kit_job.attempt(job, side, key.split("/", 1)[-1], res, by)
        if job_path:
            kit_job.save(job_path, job)
        out[side] = got
    return out


def receipt_sides(job, sent):
    """The receipt's sides (no text): each side's state, and its channels this time as went-or-not."""
    out = {}
    for side, s in job["sides"].items():
        got = sent.get(side, {})
        out[side] = {"state": s["state"], "channels": {k.split("/", 1)[-1]: v == "sent" for k, v in got.items()}}
        ids = sorted(set(re.findall(r"\bH\d+\b", f"{s.get('text') or ''}\n{s.get('brief') or ''}")))
        out[side]["proposals"] = ids         # the queue items this side's own text proposed, or none (1.8.48; kit-queue promote)
        if any(v == UNCERTAIN for v in got.values()):
            out[side]["uncertain"] = sorted(k.split("/", 1)[-1] for k, v in got.items() if v == UNCERTAIN)
    return out


def later(job, sent):
    """A side that went on a resend, or that you confirmed, on the day of its run: the run's receipt says so too, and
    what that side's part of the brief proposed starts its count (1.8.48; kit-queue promote)."""
    p = SHARED.parent / "logs" / f"delivery-{job.get('mode')}.json"
    try:
        if job.get("test") or json.loads(p.read_text(encoding="utf-8")).get("date") != kit_day.today().isoformat() \
                or str(job.get("made") or "")[:10] != kit_day.today().isoformat():
            return
        if not merge_receipt(p, {s: v for s, v in receipt_sides(job, sent).items() if s in sent}, job.get("id")):
            return                           # a later run of this kind has that receipt now (1.9.3): this job keeps its own account
        tool = SHARED / "bin" / "kit-queue"
        if tool.exists():
            r = subprocess.run([sys.executable, str(tool), "promote", "--run", job["mode"]], capture_output=True, timeout=60)
            if r.returncode:                     # 1.10.2: said, since what was proposed then waits a day longer
                say(f"kit-queue couldn't count what the brief proposed (exit {r.returncode}), so those items are proposed a day longer")
    except (OSError, ValueError, AttributeError, KeyError, subprocess.SubprocessError):
        pass


def resend(a, cfg):
    """--resend JOB: send the job's frozen texts to the sides that never went (and, with --include-uncertain, the
    ones that need checking) through the channels configured now. Nothing else is rebuilt or added."""
    path = pathlib.Path(a.resend)
    try:
        with job_lock(path):
            job = kit_job.load(path)
            if job is None:
                say(f"no delivery job to resend in {path.name}")
                return 2
            sides = kit_job.due(job, a.include_uncertain)
            for side in kit_job.needs_checking(job):
                if side not in sides:
                    when = kit_job.last_try(job, side)
                    say(f"{'the text' if side == 'all' else side}: needs checking: it may have gone"
                        + (f" at {when}" if when else "") + "; it isn't sent again. If it arrived, kit-unsent confirm "
                        f"{kit_job.key_of(path) or job['mode']}; if it didn't, resend with --include-uncertain")
            bad = [s for s in sides if not kit_job.intact(job["sides"][s])]
            for side in bad:
                say(f"{side}: its kept text isn't the one the run wrote (its SHA-256 differs), so it isn't sent")
            sides = [s for s in sides if s not in bad]
            if not sides:
                if not kit_job.left(job):
                    kit_job.remove(path)
                    say("nothing left to send")
                    return 0
                say("nothing sent")
                return 4 if not bad else 1
            ctx = {"mode": job["mode"], "test": bool(job.get("test")), "cfg": cfg,
                   "date": job.get("shown") or kit_day.today().strftime("%d-%b-%Y")}
            sent = send_sides(job, sides, cfg, a.channels, ctx, path, "resend")
            for side, got in sent.items():
                for key, res in got.items():
                    say(f"result {key}: {'ok' if res == 'sent' else res.upper() if res == UNCERTAIN else 'FAILED'}")
            later(job, sent)
            went_now = [s for s in sent if job["sides"][s]["state"] == "sent"]
            if not kit_job.left(job):
                keep_sent(a.keep_sent, job)
                kit_job.remove(path)
                return 0
            say(f"still to go: {kit_job.summary(job)}")
            return 3 if went_now else 1
    except SystemExit as ex:     # kit_ledger.LedgerBusy (a SystemExit): another delivery of this job is going
        if type(ex).__name__ == "LedgerBusy":
            say(f"another delivery of {path.name} is going; nothing was sent: try again when it's done")
            return 2
        raise


def keep_sent(name, job):
    """--keep-sent NAME: the texts of a job that all went, as a run's own resent copies are named. It never fails the resend."""
    for side, v in job["sides"].items() if name else ():
        if v.get("text"):
            try:
                kit_save.text(f"{name}{'' if side == 'all' else '-' + side}.txt", v["text"].rstrip("\n") + "\n", 0o600)
            except OSError as ex:
                say(f"no copy kept of what went ({ex.strerror or type(ex).__name__})")


def confirm(a):
    """--confirm JOB [--side SIDE]: you saw a side that needs checking arrive; it's recorded as confirmed."""
    path = pathlib.Path(a.confirm)
    with job_lock(path):
        job = kit_job.load(path)
        if job is None:
            say(f"no delivery job in {path.name}")
            return 2
        sides = [s for s in kit_job.needs_checking(job) if not a.side or s == a.side]
        if not sides:
            say("nothing needs checking" + (f" on the {a.side} side" if a.side else ""))
            return 2
        for side in sides:
            job["sides"][side]["state"] = "confirmed"
            kit_job.attempt(job, side, "you", "confirmed", "confirm")
            say(f"{'the text' if side == 'all' else side}: confirmed: it arrived")
        kit_job.save(path, job)                  # your word first (1.10.2): a stop in what follows had it asked again
        later(job, {s: {} for s in sides})
        if not kit_job.left(job):
            kit_job.remove(path)
            say("nothing left to send")
            return 0
        say(f"still to go: {kit_job.summary(job)}")
        return 3


def main(argv=None):
    ap = argparse.ArgumentParser(description="Deliver a finished Kit run.")
    ap.add_argument("--mode", default="morning", help="morning, open, weekly, journal, ...")
    ap.add_argument("--text", help="the short text version written by the run")
    ap.add_argument("--brief", help="the full brief (.md) written by the run")
    ap.add_argument("--test", action="store_true", help="mark the delivery as a test")
    ap.add_argument("--channels", help="override DELIVERY (space-separated)")
    ap.add_argument("--config", help="read settings from this file instead (for testing)")
    ap.add_argument("--receipt", help="write what went where (each side, each channel) to this JSON file")
    ap.add_argument("--only-failed", metavar="RECEIPT",
                    help="a resend: send only the sides this earlier receipt says didn't go (kit-replay --resend)")
    ap.add_argument("--job", metavar="FILE", help="keep this delivery's job (the frozen texts, each side's state, "
                    "every attempt) in FILE until every side went (1.8.41)")
    ap.add_argument("--resend", metavar="JOB", help="send a kept job's frozen texts to the sides that never went")
    ap.add_argument("--keep-sent", metavar="NAME", help="with --resend: once every side went, keep the texts as NAME.txt and NAME-SIDE.txt")
    ap.add_argument("--include-uncertain", action="store_true",
                    help="with --resend: also send the sides that need checking (they may have gone)")
    ap.add_argument("--confirm", metavar="JOB", help="record that the sides that need checking arrived")
    ap.add_argument("--side", help="with --confirm: only this side (personal, work, or all)")
    a = ap.parse_args(argv)
    if a.confirm:
        return confirm(a)
    if a.resend:
        return resend(a, read_config(pathlib.Path(a.config)) if a.config else read_config())

    def slurp(p):
        if p and pathlib.Path(p).is_file():
            return pathlib.Path(p).read_text(encoding="utf-8", errors="replace")
        return ""

    cfg = read_config(pathlib.Path(a.config)) if a.config else read_config()
    try:
        went_before = sides_that_went(a.only_failed)
    except ValueError as ex:                 # which side went can't be told, so neither goes (1.10.2): one went twice
        say(f"nothing sent: the receipt of what went before can't be read ({ex}): {a.only_failed}. Look at what reached you; if nothing did, move that file away and resend")
        return 1
    ctx = {"mode": a.mode, "text": slurp(a.text).strip(), "brief": slurp(a.brief),
           "test": a.test, "cfg": cfg, "date": kit_day.today().strftime("%d-%b-%Y")}
    if not ctx["text"] and ctx["brief"]:
        ctx["text"] = ctx["brief"].strip()

    # A single-use code for approving this work list (or the brief's hygiene verdicts) from the
    # phone. It goes in the brief file only, never in the notification text, which can show on a
    # locked screen. PHONE_APPROVALS="off" turns it off.
    if (kit_inbox and not a.test and a.brief and pathlib.Path(a.brief).is_file()
            and a.mode in kit_inbox.CODE_SCOPES and cfg.get("PHONE_APPROVALS", "on").lower() != "off"):
        try:
            section = kit_inbox.code_section(a.mode, kit_inbox.issue_code(a.mode))
            with open(a.brief, "a", encoding="utf-8") as f:
                f.write(section)
            ctx["brief"] += section
            say("phone approval code added to the brief")
        except Exception as ex:  # noqa: BLE001
            say(f"phone approval code skipped: {ex}")

    split = not a.channels and ("DELIVERY_PERSONAL" in cfg or "DELIVERY_WORK" in cfg)
    # The job (1.8.41): each side and the text it gets, decided and frozen before anything is sent.
    job = kit_job.new(a.mode, a.test, split, ctx["date"])
    if ctx["text"] == "NO TEXT":             # the run ran fine and had nothing to send, on either path
        say("nothing to send (NO TEXT)")
        kit_job.add_side(job, "all", state="nothing")
    elif not split:
        kit_job.add_side(job, "all", ctx["text"], ctx["brief"])
    else:
        work_text, work_state = side_text(split_text(a.text, "work"))
        both = writes_both(a.text, work_state)
        for side in ("personal", "work"):
            if side in went_before:          # a resend: this side went the first time; it never goes twice
                say(f"{side}: went already, so it isn't sent again")
                kit_job.add_side(job, side, state="sent before")
                continue
            text, state = (work_text, work_state) if side == "work" else side_text(split_text(a.text, side))
            # The work side gets only its own work-only text: the main one has personal items in it. The personal
            # side gets the main text only when the run writes no versions at all (a failure notice, a run with one
            # text). A run that writes both and left the personal one missing or empty: the main text has work items
            # in it, so a short notice goes instead (1.8.25).
            if side == "personal" and state in ("missing", "empty"):
                if both:
                    say(f"personal: the run's personal text is {state}, so its whole text (it has work items in it) "
                        "isn't sent; a short notice that names the brief goes instead")
                    text = held_notice(ctx, a)
                else:
                    text = ctx["text"]
            if text and text != "NO TEXT":
                # The last look, the one the preview flags with (1.8.43, review R02): a [work] sentence in the
                # phone's text, or a line marked personal in the work text, is held before the job is frozen, so
                # neither the first send nor a resend carries it.
                text, held_out = ka_final_check(side, text)
                if held_out:
                    mark = "tagged [work]" if side == "personal" else "marked personal"
                    say(f"{side}: held {len(held_out)} line(s) {mark}, which belong to the other side; the rest goes")
                    if not text and side == "personal":
                        text = held_notice(ctx, a, all_work=True)
            if not text or text == "NO TEXT":    # the run had nothing for this side
                say(f"{side}: nothing to send")
                kit_job.add_side(job, side, state="nothing")
                continue
            # Neither side's channels carry the full brief when the sides go different ways: it has work and
            # personal sections both. Each side gets its own approved text, an Outlook draft included (1.8.40: the
            # personal Outlook draft still used the whole brief).
            kit_job.add_side(job, side, text)
    job_path = pathlib.Path(a.job) if a.job and not a.only_failed else None
    with contextlib.ExitStack() as held:
        if job_path:                         # no resend of the last kept job while this one is written and sent
            try:
                held.enter_context(job_lock(job_path))
            except SystemExit as ex:     # kit_ledger.LedgerBusy (a SystemExit): a resend of the last job is going
                if type(ex).__name__ != "LedgerBusy":
                    raise
                say(f"a resend of {job_path.name} is going, so this delivery doesn't keep its job (the runner keeps "
                    "its text)")
                job_path = None
        if job_path:
            try:
                kept = kit_job.set_aside(job_path)   # an earlier run's, unfinished: this one never writes over it
            except OSError as ex:
                say(f"the last {a.mode} delivery's job can't be moved ({ex.strerror or type(ex).__name__}), so it stays, and this "
                    "delivery doesn't keep its own (the runner keeps its text)")
                kept = job_path = None
            if kept:
                say(f"an earlier {a.mode} text hasn't all gone, so it's kept: kit-unsent lists it as "
                    f"{kit_job.key_of(kept)}")
            if job_path:
                kit_job.save(job_path, job)  # frozen before anything goes: a resend sends exactly these
        sent = send_sides(job, [s for s, v in job["sides"].items() if v["state"] == "pending"], cfg,
                          a.channels if not split else None, ctx, job_path, "run")

    # Publish for the phone (ONEDRIVE_PUBLISH_DIR); a failure here never fails the delivery.
    if kit_inbox and not a.test and (cfg.get("ONEDRIVE_PUBLISH_DIR") or "").strip():
        try:
            ok, msg = kit_inbox.publish(a.brief, a.mode, cfg)
            say(f"onedrive: {msg}")
        except Exception as ex:  # noqa: BLE001
            say(f"onedrive: skipped: {ex}")

    for got in sent.values():
        for name, res in got.items():
            say(f"result {name}: {'ok' if res == 'sent' else res.upper() if res == UNCERTAIN else 'FAILED'}")
    sides = receipt_sides(job, sent)
    if a.receipt:
        write_receipt(a.receipt, {"mode": a.mode, "job": job.get("id"), "date": kit_day.today().isoformat(),
                                  "time": dt.datetime.now().isoformat(timespec="seconds"), "split": split,
                                  "test": a.test, "sides": sides})
    if a.only_failed and not a.test:
        merge_receipt(a.only_failed, sides)
    left = kit_job.left(job)
    if job_path and not left:
        kit_job.remove(job_path)             # every side went: nothing to keep
    if not left:
        return 0
    went = [k for k, v in job["sides"].items() if v["state"] in ("sent", "sent before")]
    maybe = kit_job.needs_checking(job)
    if went or maybe:
        say(f"delivered in part: {kit_job.summary(job)}" + (f" ({', '.join(went)} went)" if went else ""))
        return 3
    return 1


def sides_that_went(receipt):
    """The sides an earlier receipt (--only-failed) says went, so a resend leaves them out. ValueError when it's there and doesn't say."""
    if not receipt:
        return set()
    try:
        data = json.loads(pathlib.Path(receipt).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except OSError as ex:
        raise ValueError(ex.strerror or type(ex).__name__) from None
    except ValueError:
        raise ValueError("it isn't valid JSON") from None
    sides = data.get("sides") if isinstance(data, dict) else None
    if not isinstance(sides, dict) or not all(isinstance(v, dict) and v.get("state") for v in sides.values()):
        raise ValueError("it doesn't say how each side went")
    return {k for k, v in sides.items() if v["state"] in ("sent", "sent before")}


def merge_receipt(path, sides, job=None):
    with job_lock(path):                     # from the look at whose receipt it is to the write, with write_receipt waiting (1.9.4)
        return _merge_receipt(path, sides, job)


def _merge_receipt(path, sides, job):
    """A resend's results merged into the receipt it was given (--only-failed), before it returns (1.8.40): each side
    that went now is "sent", one that failed again stays "failed", "sent before" keeps what it was, and each side
    tried counts an attempt. The runners keep this receipt until every side went, so a later resend reads it."""
    p = pathlib.Path(path)
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(old, dict):
            old = {}
    except (OSError, ValueError):
        old = {}
    if job is not None and old.get("job") != job:
        return False
    merged = dict(old.get("sides") or {})
    for side, now in sides.items():
        prev = merged.get(side) if isinstance(merged.get(side), dict) else {}
        if now["state"] == "sent before":
            continue
        if now["state"] == "nothing" and prev:
            continue
        tried = now["state"] in ("sent", "failed")
        merged[side] = {**({"proposals": now["proposals"]} if "proposals" in now else {}),
                        "state": now["state"], "channels": now["channels"] or prev.get("channels", {}),
                        "attempts": int(prev.get("attempts") or bool(prev)) + (1 if tried else 0)}
    old["sides"] = merged
    old["retried"] = dt.datetime.now().isoformat(timespec="seconds")
    _put_receipt(p, old)
    return True


def write_receipt(path, data):
    """What went where, for the runner and kit-replay: no text, only sides, channels, and whether each went."""
    with job_lock(path):
        _put_receipt(path, data)


def _put_receipt(path, data):
    try:
        p = pathlib.Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        kit_save.text(p, json.dumps(data, indent=1) + "\n")
    except OSError as ex:
        say(f"receipt not written: {ex}")


if __name__ == "__main__":
    sys.exit(main())
