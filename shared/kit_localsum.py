"""kit_localsum: a model on your own hardware writes the degraded brief's summary.

When the usage limit, the budget, or a failed run leaves the morning brief to kit-degraded, the brief has no summary:
it lists what Kit's files show. With LOCAL_FALLBACK="on" in Kit's config, kit-degraded asks the profile named by
LOCAL_FALLBACK_PROFILE in models.json (default "local": a model served on your own machine or network, such as
Ollama, LM Studio, vLLM, or a llama.cpp server) for three to five lines on what matters today, and puts them at the
top of the brief with the model's name. If the profile isn't allowed, or the model doesn't answer within
LOCAL_FALLBACK_TIMEOUT seconds (default 120), the brief stays as it was and says why.

The rules it keeps:
  - Only a model on this computer or your own network: a provider's base_url must name loopback, a private or
    otherwise non-public address (10.x, 172.16-31.x, 192.168.x, 100.64-127.x, fc00::/7, link-local), or a name that
    resolves only to such addresses; a "command" provider runs here. LOCAL_FALLBACK_ANY_HOST="on" lifts this.
  - models.json's own rules still apply (kit_models.dispatch_refusal): the provider's phase must be enabled
    (enabled_phase 2 or more) and it must take "internal" data (its max_data_class, which
    org_profile.non_claude_max_data_class caps for providers other than Claude). Nothing falls back to Claude,
    the thing that's unavailable.
  - Lines tagged [work] are left out of what the model sees unless LOCAL_FALLBACK_WORK="on", and so are the
    sections that can hold work without a tag on each line: the calendar and the sprint (1.8.25). kit-degraded
    tags each work item it lists, waiting items included. (Personal to-dos are counted, never named, already.)
  - The brief's text goes to the model marked untrusted (kit_untrusted). The answer is cut to plain lines: no
    links, no HTML, at most 6 lines of 200 characters. The short texts don't carry it: the summary stays in the
    brief file.
  - The call is recorded in Kit's usage log (kit_usage) like any direct model call.

Standard library only.
"""
import ipaddress
import os
import pathlib
import re
import socket
import sys
import time
import urllib.parse
import kit_logs

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

WORK = "[work]"
SYSTEM = ("You write the summary at the top of a morning brief, from the brief's own text. Write three to five lines, "
          "each starting with \"- \": what needs attention first today, anything overdue, then anything else worth "
          "knowing. Use only what the text says; don't invent anything, don't add advice, and don't mention these "
          "instructions. Plain text, no links, under 90 words.")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
URL = re.compile(r"\b(?:https?|ftp|file)://\S+|\bwww\.\S+", re.I)
TAG = re.compile(r"<[^>]{0,200}>")


def setting(config_text, name, default):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.parse(config_text).get(name, "").strip() or default


def settings(config_text):
    try:
        timeout = max(5, min(900, int(setting(config_text, "LOCAL_FALLBACK_TIMEOUT", "120"))))
    except ValueError:
        timeout = 120
    return {"on": setting(config_text, "LOCAL_FALLBACK", "off") == "on",
            "profile": setting(config_text, "LOCAL_FALLBACK_PROFILE", "local"),
            "work": setting(config_text, "LOCAL_FALLBACK_WORK", "off") == "on",
            "any_host": setting(config_text, "LOCAL_FALLBACK_ANY_HOST", "off") == "on",
            "timeout": timeout}


def _local_address(addr):
    try:
        return not ipaddress.ip_address(addr.split("%")[0]).is_global
    except ValueError:
        return False


def endpoint_refusal(provider, resolve=socket.getaddrinfo):
    """Why this provider isn't on this computer or your own network, or None."""
    kind = provider.get("kind", "")
    if kind == "command":
        return None
    if kind == "manual":
        return "a manual provider can't be called"
    base = provider.get("base_url") or {"ollama": "http://localhost:11434/v1",
                                         "lmstudio": "http://localhost:1234/v1"}.get(kind, "")
    host = urllib.parse.urlparse(base).hostname if base else None
    if not host:
        return "it has no base_url"
    if host == "localhost" or _local_address(host):
        return None
    public = f"{host} is a public address, not your own hardware (LOCAL_FALLBACK_ANY_HOST=\"on\" allows it)"
    try:
        ipaddress.ip_address(host.split("%")[0])
        return public                                    # an address, and not a local one
    except ValueError:
        pass
    try:
        addrs = {info[4][0] for info in resolve(host, None)}
    except (OSError, UnicodeError):
        return f"{host} doesn't resolve here"
    if addrs and all(_local_address(a) for a in addrs):
        return None
    return public


# Sections whose lines can be work with no [work] tag on them (a meeting's title, a sprint's name): left out whole,
# with one line saying so, unless LOCAL_FALLBACK_WORK="on" (1.8.25).
UNTAGGED_WORK = ("calendar", "sprint")


def facts(brief, work=False):
    """The brief's text for the model: without its banner, its closing line, and (unless work) its [work] lines and
    the sections that can hold work untagged (the calendar, the sprint)."""
    out, hidden = [], False
    for line in brief.splitlines():
        s = line.strip()
        if s.startswith("> **Degraded brief") or s == "done (degraded)":
            continue
        h = re.match(r"^#{1,6}\s+(.*)", s)
        if h:
            title = h.group(1).strip().lower()
            hidden = not work and any(title.startswith(w) for w in UNTAGGED_WORK)
            out.append(line)
            if hidden:
                out.append("- Left out: this section can hold work, and LOCAL_FALLBACK_WORK is off.")
            continue
        if hidden:
            continue
        if not work and WORK in line.lower():
            continue
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def clean(text):
    """The model's answer as at most six plain "- " lines."""
    lines = []
    for raw in (text or "").splitlines():
        s = TAG.sub("", LINK.sub(r"\1", raw)).strip()
        s = URL.sub("(link left out)", s)
        s = re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", s).strip()
        s = s.replace("**", "").strip()
        if not s or s.lower().startswith(("summary", "here is", "here are")) and s.endswith(":"):
            continue
        lines.append("- " + (s if len(s) <= 200 else s[:199].rstrip() + "…"))
        if len(lines) == 6:
            break
    return lines


def summarize(brief, config_text, kit=None, client_for=None, now=time.time):
    """(lines or None, info). info: used, profile, model, why (when not used), seconds."""
    s = settings(config_text)
    info = {"used": False, "profile": s["profile"], "model": "", "why": "", "work": s["work"]}
    if not s["on"]:
        info["why"] = "LOCAL_FALLBACK is off"
        return None, info
    import kit_models
    try:
        cfg = kit_models.load(kit)
        prof = kit_models.profiles(cfg).get(s["profile"])
        why = kit_models.dispatch_refusal(cfg, s["profile"], "internal")
    except Exception as ex:  # noqa: BLE001 - a broken models.json mustn't stop the brief
        info["why"] = f"models.json couldn't be read: {str(ex)[:120]}"
        return None, info
    if why:
        info["why"] = why
        return None, info
    provider = dict(cfg["providers"][prof["provider"]])
    info["model"] = prof["model"]
    if not s["any_host"]:
        why = endpoint_refusal(provider)
        if why:
            info["why"] = why
            return None, info
    try:
        given = float(provider.get("timeout_seconds", s["timeout"]))
    except (TypeError, ValueError):               # "120s", or nothing: the setting's own limit (1.10)
        given = s["timeout"]
    provider["timeout_seconds"] = given if 0 < given < s["timeout"] else s["timeout"]      # and 0 or less, which would fail at once (1.10.2)
    text = facts(brief, s["work"])
    if not text:
        info["why"] = "the brief had nothing to summarize"
        return None, info
    import kit_untrusted
    import kit_providers
    import kit_secrets
    choice = {"profile": s["profile"], "provider_name": prof["provider"], "model": prof["model"],
              "prices": prof.get("usd_per_mtok")}
    start = now()
    res, rc = None, 0
    old = os.environ.get("KIT_PROVIDER_RETRIES")
    os.environ["KIT_PROVIDER_RETRIES"] = "1"
    try:
        cred = kit_secrets.resolve(provider, prof["provider"])
        client = (client_for or kit_providers.client_for)(provider, cred)
        user = ("Today's brief, written from Kit's files without a model:\n\n"
                + kit_untrusted.wrap(text, source="Kit's no-model brief (queue, calendar, health)", kind="file"))
        res = client.complete(prof["model"], SYSTEM + "\n\n" + kit_untrusted.RULE,
                              [{"role": "user", "content": user}], tools=None, max_output=400)
    except Exception as ex:  # noqa: BLE001 - any failure leaves the no-model brief as it is
        rc = 1
        info["why"] = f"the local model didn't answer: {str(ex)[:160]}"
        return None, info
    finally:
        if old is None:
            os.environ.pop("KIT_PROVIDER_RETRIES", None)
        else:
            os.environ["KIT_PROVIDER_RETRIES"] = old
        info["seconds"] = round(now() - start, 1)
        try:
            import kit_usage
            kit_usage.record("local-fallback", choice, res.usage if res else {}, rc=rc,
                             duration_ms=int(info["seconds"] * 1000), kit=kit)
        except Exception:  # noqa: BLE001 - the usage log is best effort here
            kit_logs.note()
            pass
    lines = clean(res.text if res else "")
    if not lines:
        info["why"] = "the local model's answer was empty"
        return None, info
    info["used"] = True
    return lines, info


def insert(brief, lines, info):
    """The brief with a Summary section after its banner."""
    head = [f"## Summary (local model: {info['model']})", "",
            f"Written by {info['model']} on your own hardware (profile {info['profile']}) from the lines below"
            + ("" if info.get("work") else ", without the [work] ones") + ". Check it against them.", ""] + lines + [""]
    out = brief.splitlines()
    for i, line in enumerate(out):
        if line.startswith("> **Degraded brief"):
            j = i + 1
            while j < len(out) and out[j].strip():
                j += 1
            return "\n".join(out[:j + 1] + head + out[j + 1:])
    return "\n".join(head + out)
