#!/usr/bin/env python3
"""Tests the local model fallback (kit_localsum and kit-degraded's summary) against the fake model server.
  python3 tests/test_local_fallback.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "shared"))
import kit_localsum as kls  # noqa: E402

TOOL = REPO / "shared/bin/kit-degraded"
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "kit"
P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, detail)


# ---- the endpoint rule and the answer's clean-up, directly
def resolver(table):
    def r(host, port):
        if host not in table:
            raise OSError("no such host")
        return [(2, 1, 6, "", (a, 0)) for a in table[host]]
    return r


R = resolver({"r9700.lan": ["192.168.1.40"], "box.example.com": ["93.184.216.34"], "mixed.example": ["10.0.0.2", "8.8.8.8"],
              "tail.ts.net": ["100.101.102.103"]})
ok(kls.endpoint_refusal({"kind": "ollama"}, R) is None, "ollama with no base_url is this computer")
ok(kls.endpoint_refusal({"kind": "openai-compatible", "base_url": "http://127.0.0.1:8080/v1"}, R) is None, "loopback")
ok(kls.endpoint_refusal({"kind": "vllm", "base_url": "http://10.0.0.5:8000/v1"}, R) is None, "a private address")
ok(kls.endpoint_refusal({"kind": "vllm", "base_url": "http://[::1]:8000/v1"}, R) is None, "IPv6 loopback")
ok(kls.endpoint_refusal({"kind": "vllm", "base_url": "http://r9700.lan:8000/v1"}, R) is None, "a name on your network")
ok(kls.endpoint_refusal({"kind": "vllm", "base_url": "http://tail.ts.net:8000/v1"}, R) is None,
   "a tailnet address (100.64.0.0/10) isn't public")
ok("public address" in (kls.endpoint_refusal({"kind": "openai", "base_url": "https://box.example.com/v1"}, R) or ""),
   "a public host is refused")
ok("public address" in (kls.endpoint_refusal({"kind": "openai", "base_url": "http://8.8.8.8/v1"}, R) or ""),
   "a public IP is refused")
ok("public" in (kls.endpoint_refusal({"kind": "openai", "base_url": "http://mixed.example/v1"}, R) or ""),
   "a name that resolves to any public address is refused")
ok("doesn't resolve" in (kls.endpoint_refusal({"kind": "openai", "base_url": "http://nowhere.invalid/v1"}, R) or ""),
   "a name that doesn't resolve is refused")
ok(kls.endpoint_refusal({"kind": "command", "command": ["llama-cli"]}, R) is None, "a command provider runs here")
c = kls.clean("Summary:\n1. Two things are **due** today.\n- See [the list](https://x.example/a).\n<b>Health</b> fine\n"
              "visit http://evil.example/x now\n" + "\n".join(f"- line {i}" for i in range(10)))
ok(c[0] == "- Two things are due today." and c[1] == "- See the list." and c[2] == "- Health fine",
   "numbering, bold, links, and HTML come off", c)
ok(c[3] == "- visit (link left out) now" and len(c) == 6, "bare links are left out; six lines at most", c)
ok(kls.facts("# T\n\n> **Degraded brief: x**\n\n- a [work] item\n- personal: 2\n\ndone (degraded)") == "# T\n\n- personal: 2",
   "facts drop the banner, the closing line, and [work] lines")

# ---- kit-degraded with the fake model server
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / "briefs").mkdir()
QUEUE = ("# Queue\n\n## Owner\n\n- [ ] **Ship the WORKSECRET deck** [work]: due 11-Dec-2026 (added 01-Dec-2026)\n"
         "- [ ] **Call the dentist**: due 11-Dec-2026 (added 01-Dec-2026)\n\n## Waiting on others\n\n")
(KIT / "QUEUE.md").write_text(QUEUE)
script = {"openai": [{"choices": [{"message": {"role": "assistant", "content":
          "- One work item and one personal item are due today.\n- Nothing is waiting on others. "
          "See https://evil.example/x"}, "finish_reason": "stop"}],
          "usage": {"prompt_tokens": 50, "completion_tokens": 20}, "model": "test-model"}]}
(TMP / "script.json").write_text(json.dumps(script))
srv = subprocess.Popen([sys.executable, str(REPO / "tests/fake_llm_server.py"), str(TMP / "script.json"),
                        str(TMP / "port"), str(TMP / "log.jsonl")])
for _ in range(100):
    if (TMP / "port").exists() and (TMP / "port").read_text().strip():
        break
    time.sleep(0.05)
PORT = (TMP / "port").read_text().strip()


def models(phase=2, data_class="internal", base=f"http://127.0.0.1:{PORT}/v1"):
    (KIT / "models.json").write_text(json.dumps({
        "default_profile": "deep", "enabled_phase": phase, "org_profile": {"non_claude_max_data_class": data_class},
        "providers": {"anthropic": {"kind": "anthropic", "phase": 1, "max_data_class": "confidential"},
                      "home-gpu": {"kind": "openai-compatible", "phase": 2, "base_url": base,
                                   "credential_required": False, "max_data_class": "confidential"}},
        "profiles": {"deep": {"provider": "anthropic", "model": "opus"},
                     "local": {"provider": "home-gpu", "model": "test-model"}}}))


def config(**kw):
    base = {"OWNER_NAME": "Owner", "LOCAL_FALLBACK": "on"}
    base.update(kw)
    (KIT / ".install/shared/morning/config").write_text("".join(f'{k}="{v}"\n' for k, v in base.items()))


ENV = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-11", KIT_PROVIDER_BACKOFF="0", HOME=str(TMP))


def fresh():
    for f in (KIT / "briefs").glob("*"):
        f.unlink()
    if (TMP / "log.jsonl").exists():
        (TMP / "log.jsonl").unlink()


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), "--reason", "the usage limit was reached", "--no-calendar",
                           *args], capture_output=True, text=True, env=ENV)


def requests():
    p = TMP / "log.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


try:
    models()
    config()
    fresh()
    r = run()
    brief = (KIT / "briefs/2026-12-11.md").read_text()
    ok(r.returncode == 0 and "## Summary (local model: test-model)" in brief, "the local model writes the summary",
       r.stdout + r.stderr + brief[:400])
    ok("- One work item and one personal item are due today." in brief and "(link left out)" in brief
       and "evil.example" not in brief, "its lines, cleaned")
    ok(brief.index("## Summary") < brief.index("## Health"), "the summary comes first")
    reqs = requests()
    sent = json.dumps(reqs[0]["body"]) if reqs else ""
    ok(len(reqs) == 1 and "WORKSECRET" not in sent, "[work] lines never reach the model", sent[:300])
    ok("untrusted-text" in sent and "Personal: 1 overdue" not in sent and "1 due today" in sent,
       "the brief goes marked untrusted, personal to-dos counted only", sent[:600])
    texts = (KIT / "briefs/latest-text.txt").read_text()
    ok("Degraded brief (local model summary)" in texts and "One work item" not in texts,
       "the short text says so, without the model's words")
    latest = json.loads((KIT / "briefs/degraded-latest.json").read_text())
    ok(latest["local"]["used"] is True and latest["local"]["model"] == "test-model"
       and latest["reason"] == "the usage limit was reached", "degraded-latest.json records it", latest)

    config(LOCAL_FALLBACK_WORK="on")
    fresh()
    run()
    ok("WORKSECRET" in json.dumps(requests()[0]["body"]), "LOCAL_FALLBACK_WORK=on sends the [work] lines too")

    # 1.8.25: work in a waiting item, the calendar, and the sprint stays out too (the waiting item keeps its tag;
    # the calendar and the sprint can't be told apart line by line, so they're left out whole).
    (KIT / "QUEUE.md").write_text(
        QUEUE.replace("## Waiting on others\n\n",
                      "## Sprint\n\nSprint WORKSPRINT cut-over (07-Dec-2026 to 18-Dec-2026)\n- [ ] **WORKSPRINT step**\n\n"
                      "## Waiting on others\n\n- [ ] **WORKWAIT vendor quote** [work]: Pat Example, since 01-Dec-2026 "
                      "(added 01-Dec-2026)\n- [ ] **Roof estimate**: Lee Example, since 02-Dec-2026 (added 02-Dec-2026)\n"))
    (TMP / "cal.json").write_text(json.dumps([{"start": "2026-12-11T09:00", "title": "WORKMEET design review"},
                                              {"start": "2026-12-11T18:00", "title": "Choir practice"}]))

    def run_cal():
        return subprocess.run([sys.executable, str(TOOL), "--reason", "the usage limit was reached", "--calendar-json",
                               str(TMP / "cal.json")], capture_output=True, text=True, env=ENV)
    config()
    fresh()
    r = run_cal()
    sent = json.dumps(requests()[0]["body"]) if requests() else ""
    brief = (KIT / "briefs/2026-12-11.md").read_text()
    ok(sent and not any(w in sent for w in ("WORKSECRET", "WORKWAIT", "WORKSPRINT", "WORKMEET")),
       "work in to-dos, waiting items, the calendar, and the sprint never reaches the model", sent[:600])
    ok("Roof estimate" in sent and "LOCAL_FALLBACK_WORK is off" in sent,
       "personal waiting items still go, and the left-out sections say why", sent[:600])
    ok("WORKWAIT vendor quote: Pat Example, since 01-Dec-2026 [work]" in brief and "WORKMEET design review" in brief
       and "WORKSPRINT" in brief, "the brief itself still lists them, the waiting item tagged [work]", brief[:900])
    config(LOCAL_FALLBACK_WORK="on")
    fresh()
    run_cal()
    sent = json.dumps(requests()[0]["body"])
    ok(all(w in sent for w in ("WORKWAIT", "WORKSPRINT", "WORKMEET")), "LOCAL_FALLBACK_WORK=on sends them all")
    (KIT / "QUEUE.md").write_text(QUEUE)

    config()
    models(phase=1)
    fresh()
    run()
    brief = (KIT / "briefs/2026-12-11.md").read_text()
    ok("## Summary" not in brief and "Your local model wrote no summary: provider 'home-gpu' is phase 2" in brief
       and not requests(), "phase 2 not enabled: refused, and the brief says why", brief[:500])
    models(data_class="public")
    fresh()
    run()
    brief = (KIT / "briefs/2026-12-11.md").read_text()
    ok("takes data up to 'public'" in brief and not requests(), "the org profile's data class cap still applies")
    models(base="http://8.8.8.8:9/v1")
    fresh()
    run()
    brief = (KIT / "briefs/2026-12-11.md").read_text()
    ok("is a public address" in brief and not requests(), "a public host isn't called", brief[:500])
    models()
    script["openai"] = [{"_status": 500}]
    (TMP / "script.json").write_text(json.dumps(script))
    srv.terminate()
    srv.wait()
    (TMP / "port").unlink()
    srv = subprocess.Popen([sys.executable, str(REPO / "tests/fake_llm_server.py"), str(TMP / "script.json"),
                            str(TMP / "port"), str(TMP / "log.jsonl")])
    for _ in range(100):
        if (TMP / "port").exists() and (TMP / "port").read_text().strip():
            break
        time.sleep(0.05)
    models(base=f"http://127.0.0.1:{(TMP / 'port').read_text().strip()}/v1")
    fresh()
    r = run()
    brief = (KIT / "briefs/2026-12-11.md").read_text()
    ok(r.returncode == 0 and "the local model didn't answer: HTTP 500" in brief and "## To-dos" in brief,
       "a failing model: the no-model brief, with the reason", brief[:600])
    ok("Degraded brief (no model)" in (KIT / "briefs/latest-text.txt").read_text(), "and its text is unchanged")
    ok(len(requests()) == 2, "one retry only", len(requests()))
    config(LOCAL_FALLBACK="off")
    fresh()
    run()
    brief = (KIT / "briefs/2026-12-11.md").read_text()
    ok("local model" not in brief and not requests(), "LOCAL_FALLBACK off: nothing about it")
    config()
    fresh()
    run("--no-local")
    ok("local model" not in (KIT / "briefs/2026-12-11.md").read_text() and not requests(), "--no-local skips it")
finally:
    srv.terminate()
    srv.wait()
    shutil.rmtree(TMP)
print(f"\nlocal model fallback tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
