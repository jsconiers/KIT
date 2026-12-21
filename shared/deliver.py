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
"""
import argparse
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

HOME = pathlib.Path.home()
KIT = HOME / "Claude/Agents/kit"
CONFIG = KIT / ".install/shared/morning/config"
DASHBOARD = pathlib.Path(__file__).resolve().parent / "dashboard.py"
IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"
KNOWN = ("local", "outlook-drafts", "outlook-review", "imessage", "sms")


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
        pass
    try:
        import hashlib
        import json
        digest = hashlib.sha256(" ".join(text.split()).encode()).hexdigest()
        SENT_LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with open(SENT_LEDGER, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "h": digest}) + "\n")
    except OSError:
        pass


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


def held_notice(ctx, a):
    """What the personal channels get when a run's personal text is missing: no item from it, only where to look."""
    brief = f"briefs/{pathlib.Path(a.brief).name}" if a.brief else "the brief"
    return (f"Kit · {ctx['mode']} {ctx['date']}\nIts personal text wasn't written, so the whole text isn't sent here "
            f"(it has work items in it).\nFull brief: {brief}")


def deliver_group(names, ctx, label=""):
    """Run each channel once; an Outlook channel that fails falls back to local."""
    results, fallback = {}, False
    for name in dict.fromkeys(names):  # de-duplicate, keep order
        key = label + name
        fn = CHANNELS.get(name)
        if fn is None:
            say(f"{key}: unknown channel (known: {', '.join(KNOWN)})")
            results[key] = False
            continue
        try:
            results[key] = bool(fn(ctx))
        except Exception as ex:  # noqa: BLE001 - one bad channel must not stop the others
            say(f"{key}: error: {ex}")
            results[key] = False
        if name.startswith("outlook-") and not results[key]:
            fallback = True
    if fallback and "local" not in names:
        say(f"{label}falling back to local")
        results[label + "local (fallback)"] = bool(ch_local(ctx))
    return results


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
    a = ap.parse_args(argv)

    def slurp(p):
        if p and pathlib.Path(p).is_file():
            return pathlib.Path(p).read_text(encoding="utf-8", errors="replace")
        return ""

    cfg = read_config(pathlib.Path(a.config)) if a.config else read_config()
    ctx = {"mode": a.mode, "text": slurp(a.text).strip(), "brief": slurp(a.brief),
           "test": a.test, "cfg": cfg, "date": dt.date.today().strftime("%d-%b-%Y")}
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
    went_before = sides_that_went(a.only_failed)
    sides = {}                               # side -> {"state": sent|failed|nothing|sent before, "channels": {...}}
    if ctx["text"] == "NO TEXT":             # the run ran fine and had nothing to send, on either path
        say("nothing to send (NO TEXT)")
        results = {}
        sides["all"] = {"state": "nothing", "channels": {}}
    elif not split:
        wanted = (a.channels or cfg.get("DELIVERY", "") or "local").lower().split()
        results = deliver_group(wanted, ctx)
        sides["all"] = {"state": "sent" if any(results.values()) else "failed" if results else "nothing",
                        "channels": dict(results)}
    else:
        results = {}
        work_text, work_state = side_text(split_text(a.text, "work"))
        both = writes_both(a.text, work_state)
        for side in ("personal", "work"):
            if side in went_before:          # a resend: this side went the first time; it never goes twice
                say(f"{side}: went already, so it isn't sent again")
                sides[side] = {"state": "sent before", "channels": {}}
                continue
            names = (cfg.get(f"DELIVERY_{side.upper()}", "") or "local").lower().split()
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
            if not text or text == "NO TEXT":    # the run had nothing for this side
                say(f"{side}: nothing to send")
                sides[side] = {"state": "nothing", "channels": {}}
                continue
            # Neither side's channels carry the full brief when the sides go different ways: it has work and
            # personal sections both. Each side gets its own approved text, an Outlook draft included (1.8.40: the
            # personal Outlook draft still used the whole brief).
            side_ctx = dict(ctx, text=text, brief="", side=side)
            got = deliver_group(names, side_ctx, label=f"{side}/")
            results.update(got)
            sides[side] = {"state": "sent" if any(got.values()) else "failed",
                           "channels": {k.split("/", 1)[1]: v for k, v in got.items()}}

    # Publish for the phone (ONEDRIVE_PUBLISH_DIR); a failure here never fails the delivery.
    if kit_inbox and not a.test and (cfg.get("ONEDRIVE_PUBLISH_DIR") or "").strip():
        try:
            ok, msg = kit_inbox.publish(a.brief, a.mode, cfg)
            say(f"onedrive: {msg}")
        except Exception as ex:  # noqa: BLE001
            say(f"onedrive: skipped: {ex}")

    for name, ok in results.items():
        say(f"result {name}: {'ok' if ok else 'FAILED'}")
    failed = sorted(k for k, v in sides.items() if v["state"] == "failed")
    went = sorted(k for k, v in sides.items() if v["state"] in ("sent", "sent before"))
    if a.receipt:
        write_receipt(a.receipt, {"mode": a.mode, "date": dt.date.today().isoformat(),
                                  "time": dt.datetime.now().isoformat(timespec="seconds"), "split": split,
                                  "test": a.test, "sides": sides})
    if a.only_failed and not a.test:
        merge_receipt(a.only_failed, sides)
    if failed and went:
        say(f"delivered in part: {', '.join(failed)} didn't go ({', '.join(went)} did)")
        return 3
    return 1 if failed else 0


def sides_that_went(receipt):
    """The sides an earlier receipt (--only-failed) says went, so a resend leaves them out."""
    if not receipt:
        return set()
    try:
        data = json.loads(pathlib.Path(receipt).read_text(encoding="utf-8"))
        return {k for k, v in (data.get("sides") or {}).items()
                if isinstance(v, dict) and v.get("state") in ("sent", "sent before")}
    except (OSError, ValueError, AttributeError):
        return set()


def merge_receipt(path, sides):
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
    merged = dict(old.get("sides") or {})
    for side, now in sides.items():
        prev = merged.get(side) if isinstance(merged.get(side), dict) else {}
        if now["state"] == "sent before":
            continue
        if now["state"] == "nothing" and prev:
            continue
        tried = now["state"] in ("sent", "failed")
        merged[side] = {"state": now["state"], "channels": now["channels"] or prev.get("channels", {}),
                        "attempts": int(prev.get("attempts") or 1) + (1 if tried else 0)}
    old["sides"] = merged
    old["retried"] = dt.datetime.now().isoformat(timespec="seconds")
    write_receipt(p, old)


def write_receipt(path, data):
    """What went where, for the runner and kit-replay: no text, only sides, channels, and whether each went."""
    try:
        p = pathlib.Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except OSError as ex:
        say(f"receipt not written: {ex}")


if __name__ == "__main__":
    sys.exit(main())
