#!/usr/bin/env python3
"""Tests for 1.8.33's second-opinion changes, against a fake model server: OpenAI's Responses API (instructions,
input, reasoning effort, the output limit, the answer's text and usage, an answer cut off at the limit), reasoning
effort over chat completions (max_completion_tokens), a billing refusal raised at once without retries and a busy
server retried, the fallback to a manual profile (the ChatGPT app) on a billing refusal, the cut-off marked in the
note and said by the command, and `offer` (the question with the profile's label, or why not: the setting off, a
confidential folder, a refused class).

  python3 tests/test_second_opinion_astra.py
"""
import atexit
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
TOOL = SHARED / "bin/kit-second-opinion"
sys.path.insert(0, str(SHARED))
import kit_providers  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1200])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-so-astra-"))
atexit.register(shutil.rmtree, TMP, True)
HOME = TMP / "home"
KIT = HOME / "Claude/Agents/kit"
for d in (KIT / "memory/context", KIT / ".install/shared/morning", KIT / ".install/logs", KIT / "care"):
    d.mkdir(parents=True, exist_ok=True)
CONFIG = KIT / ".install/shared/morning/config"
FAKE_TOKEN = "-".join(["so", "astra", "test", "token", "91c2"])  # made up, built at run time
ANSWER = ("| Rank | Location | Finding | Suggested fix |\n|---|---|---|---|\n"
          "| must fix | Opening | The ask comes too late. | Put it in the first paragraph. |\n"
          "| nit | Close | Two sign-offs. | Keep one. |\n")


def response(text, status="completed", reason=None):
    r = {"id": "resp_1", "object": "response", "model": "gpt-6.3-astra", "status": status,
         "output": [{"type": "reasoning", "summary": []},
                    {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]}],
         "usage": {"input_tokens": 900, "output_tokens": 700, "output_tokens_details": {"reasoning_tokens": 500}}}
    if reason:
        r["incomplete_details"] = {"reason": reason}
    return r


QUOTA = {"_status": 429, "_body": {"error": {"message": "You exceeded your current quota, please check your plan and "
                                             "billing details.", "type": "insufficient_quota",
                                             "code": "insufficient_quota"}}}
SCRIPT = TMP / "script.json"
SCRIPT.write_text(json.dumps({"responses": [response(ANSWER)], "openai": [{"choices": [{"message": {
    "role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 5,
                                                                                 "completion_tokens": 2}}]}))
PORTFILE, LOG = TMP / "port", TMP / "server.jsonl"
server = subprocess.Popen([sys.executable, str(REPO / "tests/fake_llm_server.py"), str(SCRIPT), str(PORTFILE),
                           str(LOG)], env=dict(os.environ, FAKE_EXPECT_CREDENTIAL=FAKE_TOKEN),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: server.terminate())       # whichever server is the last one (1.9.9): it's started again for each script, and the last outlived every run of the test
for _ in range(100):
    if PORTFILE.exists() and PORTFILE.read_text().strip():
        break
    time.sleep(0.05)
PORT = int(PORTFILE.read_text())
BASE = f"http://127.0.0.1:{PORT}/v1"


def script(**lists):
    SCRIPT.write_text(json.dumps(lists))
    # the server reads its script once; restart it for a new one
    global server
    server.terminate()
    server.wait()
    PORTFILE.unlink()
    LOG.write_text("")
    server = subprocess.Popen([sys.executable, str(REPO / "tests/fake_llm_server.py"), str(SCRIPT), str(PORTFILE),
                               str(LOG)], env=dict(os.environ, FAKE_EXPECT_CREDENTIAL=FAKE_TOKEN),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if PORTFILE.exists() and PORTFILE.read_text().strip():
            break
        time.sleep(0.05)
    return int(PORTFILE.read_text())


def logged():
    return [json.loads(x) for x in LOG.read_text().splitlines() if x.strip()]


class Cred:
    def reveal(self):
        return FAKE_TOKEN


# ---- the clients -------------------------------------------------------------------------------------------------
os.environ["KIT_PROVIDER_BACKOFF"] = "0.01"
c = kit_providers.client_for({"kind": "openai", "api": "responses", "base_url": BASE}, Cred(),
                             {"reasoning_effort": "medium"})
ok(isinstance(c, kit_providers.OpenAIResponsesClient), "api responses: the Responses API client", type(c))
LOG.write_text("")
res = c.complete("gpt-6.3-astra", "You review letters.", [{"role": "user", "content": "Here is the letter."}],
                 max_output=16000)
req = logged()[-1]
ok(req["path"].endswith("/v1/responses") and req["body"]["model"] == "gpt-6.3-astra"
   and req["body"]["reasoning"] == {"effort": "medium"} and req["body"]["max_output_tokens"] == 16000
   and req["body"]["instructions"] == "You review letters." and req["body"]["input"][0]["content"] == "Here is the letter."
   and req["auth"] == {"authorization": True}, "the request: model, instructions, input, effort, the limit, the key",
   req)
ok(res.text == ANSWER and res.stop == "end" and res.usage["input_tokens"] == 900
   and res.usage["reasoning_tokens"] == 500, "the answer's text and usage", (res.text[:80], res.usage))

c2 = kit_providers.client_for({"kind": "openai-compatible", "base_url": BASE}, Cred(), {"reasoning_effort": "high"})
LOG.write_text("")
c2.complete("gpt-6-astra", "s", [{"role": "user", "content": "u"}], max_output=8000)
body = logged()[-1]["body"]
ok(body.get("reasoning_effort") == "high" and body.get("max_completion_tokens") == 8000 and "max_tokens" not in body,
   "reasoning effort over chat completions: max_completion_tokens", body)

PORT = script(responses=[QUOTA])
BASE = f"http://127.0.0.1:{PORT}/v1"
c = kit_providers.client_for({"kind": "openai", "api": "responses", "base_url": BASE}, Cred(), {})
try:
    c.complete("gpt-6.3-astra", "s", [{"role": "user", "content": "u"}])
    ok(False, "a billing refusal raises BillingError")
except kit_providers.BillingError as e:
    ok("429" in str(e) and len(logged()) == 1, "a billing refusal raises BillingError at once, no retries",
       (str(e), len(logged())))
PORT = script(responses=[{"_status": 429}, response("fine")])
BASE = f"http://127.0.0.1:{PORT}/v1"
c = kit_providers.client_for({"kind": "openai", "api": "responses", "base_url": BASE}, Cred(), {})
res = c.complete("gpt-6.3-astra", "s", [{"role": "user", "content": "u"}])
ok(res.text == "fine" and len(logged()) == 2, "a busy server (429, no billing words) is retried", len(logged()))
PORT = script(responses=[response("half an answ", "incomplete", "max_output_tokens")])
BASE = f"http://127.0.0.1:{PORT}/v1"
c = kit_providers.client_for({"kind": "openai", "api": "responses", "base_url": BASE}, Cred(), {})
res = c.complete("gpt-6.3-astra", "s", [{"role": "user", "content": "u"}])
ok(res.stop == "max_tokens", "an answer that hit the limit says so", res.stop)

# ---- the second opinion ------------------------------------------------------------------------------------------
DOC = TMP / "letters" / "board-letter.md"
DOC.parent.mkdir()
DOC.write_text("# A letter to the board\n\nDear friends,\n\nThank you for your faithful service this year.\n")
MODELS = {"default_profile": "deep", "enabled_phase": 2,
          "org_profile": {"non_claude_max_data_class": "confidential"},
          "providers": {"anthropic": {"kind": "anthropic", "phase": 1, "max_data_class": "confidential"},
                        "openai": {"kind": "openai", "api": "responses", "phase": 2, "base_url": BASE,
                                   "keychain_entry": "UNUSED", "credential_env": "SO_ASTRA_KEY",
                                   "max_data_class": "confidential"},
                        "chatgpt-site": {"kind": "manual", "phase": 2, "url": "https://chatgpt.com",
                                         "max_data_class": "confidential"}},
          "profiles": {"deep": {"provider": "anthropic", "model": "opus"},
                       "chatgpt": {"provider": "openai", "model": "gpt-6.3-astra", "reasoning_effort": "medium",
                                   "label": "ChatGPT (GPT-6.3 Astra, medium)", "billing_fallback": "chatgpt-app"},
                       "chatgpt-app": {"provider": "chatgpt-site", "model": "GPT-6.3 Astra",
                                       "how": "choose GPT-6.3 Astra and Thinking: medium"}}}
(KIT / "models.json").write_text(json.dumps(MODELS))
CONFIG.write_text('OWNER_NAME="Alex"\nSECOND_OPINION="off"\nSECOND_OPINION_PROFILE="chatgpt"\n'
                  'SECOND_OPINION_ASK="on"\n')
ENV = dict(os.environ, HOME=str(HOME), KIT_DIR=str(KIT), SO_ASTRA_KEY=FAKE_TOKEN, KIT_PROVIDER_BACKOFF="0.01",
           KIT_TODAY="2026-12-17")
for k in ("SECOND_OPINION", "SECOND_OPINION_ASK", "SECOND_OPINION_PROFILE", "SECOND_OPINION_MAX_OUTPUT"):
    ENV.pop(k, None)


def so(*args, **env):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True,
                       env=dict(ENV, **env), timeout=120)
    return r.returncode, r.stdout + r.stderr


def models_with(port):
    m = json.loads((KIT / "models.json").read_text())
    m["providers"]["openai"]["base_url"] = f"http://127.0.0.1:{port}/v1"
    (KIT / "models.json").write_text(json.dumps(m))


code, out = so("offer", DOC)
ok(code == 0 and out.startswith("Do you want a second opinion of board-letter.md from ChatGPT (GPT-6.3 Astra, medium)?")
   and "confidential data" in out and "--yes" in out, "offer: the question, with the profile's label", out)
code, out = so("offer", DOC, SECOND_OPINION_ASK="off")
ok(code == 1 and "SECOND_OPINION_ASK is off" in out, "offer: nothing to ask when the setting is off", out)
CARE = KIT / "care/visit-notes.md"
CARE.write_text("A visit.\n")
code, out = so("offer", CARE)
ok(code == 1 and "confidential folders" in out, "offer: never for Kit's confidential folders (care notes)", out)
m = json.loads((KIT / "models.json").read_text())
m["org_profile"]["non_claude_max_data_class"] = "internal"
(KIT / "models.json").write_text(json.dumps(m))
code, out = so("offer", DOC)
ok(code == 1 and "confidential" in out, "offer: not when the gate would refuse the document", out)
m["org_profile"]["non_claude_max_data_class"] = "confidential"
(KIT / "models.json").write_text(json.dumps(m))

PORT = script(responses=[response(ANSWER)])
models_with(PORT)
code, out = so("check", DOC, "--kind", "letter", "--yes")
req = logged()[-1] if logged() else {}
note = TMP / "letters" / "board-letter.second-opinion-2026-12-17.md"
ok(code == 0 and note.exists() and "2 findings" in out and req.get("body", {}).get("reasoning") == {"effort": "medium"}
   and req["body"].get("max_output_tokens") == 16000, "a yes: the letter goes to Astra at medium, with the new limit",
   (out, req.get("body", {}).get("reasoning")))

PORT = script(responses=[response(ANSWER[:120], "incomplete", "max_output_tokens")])
models_with(PORT)
note.unlink()
code, out = so("check", DOC, "--kind", "letter", "--yes")
text = note.read_text() if note.exists() else ""
ok(code == 0 and "cut off at the output limit" in out and "**Cut off:**" in text,
   "an answer cut off at the limit is marked in the note and said by the command", (out, text[:400]))

PORT = script(responses=[QUOTA])
models_with(PORT)
code, out = so("check", DOC, "--kind", "letter", "--yes")
prompts = sorted((TMP / "letters").glob("board-letter.second-opinion-prompt-*.md"))
audit = "".join(p.read_text() for p in (KIT / "audit").glob("models-*.jsonl")) if (KIT / "audit").exists() else ""
ok(code == 0 and "refused for billing" in out and "choose GPT-6.3 Astra and Thinking: medium" in out and prompts
   and "chatgpt.com" in out, "a billing refusal falls back to the ChatGPT app: the prompt to paste, and what to pick",
   out)
ok(len(logged()) == 1, "the billing refusal wasn't retried", len(logged()))
ok('"billing"' in audit or "billing" in audit, "the audit has the billing refusal", audit[-400:])

m["profiles"]["chatgpt"].pop("billing_fallback")
(KIT / "models.json").write_text(json.dumps(m))
PORT = script(responses=[QUOTA])
models_with(PORT)
code, out = so("check", DOC, "--kind", "letter", "--yes")
ok(code == 3 and "refused for billing" in out, "with no fallback, a billing refusal is a failure that says why", out)

# ---- 1.8.40: a refusal or an empty answer isn't a review; the IA gets the confidential-folder check -------------
REFUSAL = {"id": "resp_9", "object": "response", "model": "gpt-6.3-astra", "status": "completed",
           "output": [{"type": "message", "role": "assistant",
                       "content": [{"type": "refusal", "refusal": "I can't help with that request."}]}],
           "usage": {"input_tokens": 900, "output_tokens": 12}}
for label, resp, words, outcome in (("a refusal", REFUSAL, "declined to review it", '"refused"'),
                                    ("an empty answer", response(""), "sent back no review", '"empty"')):
    PORT = script(responses=[resp])
    models_with(PORT)
    if note.exists():
        note.unlink()
    code, out = so("check", DOC, "--kind", "letter", "--yes")
    audit = "".join(p.read_text() for p in (KIT / "audit").glob("models-*.jsonl"))
    ok(code == 3 and words in out and not note.exists() and outcome in audit.splitlines()[-1],
       f"{label} isn't saved as a review with no findings: the command fails and the audit says {outcome}",
       (code, out, audit.splitlines()[-1][:300]))
PORT = script(responses=[response("I found nothing to change: the letter is ready to send.")])
models_with(PORT)
code, out = so("check", DOC, "--kind", "letter", "--yes")
ok(code == 0 and note.exists() and "0 findings" in out, "a review that says it found nothing is still saved", out)
c = kit_providers.client_for({"kind": "openai-compatible", "base_url": BASE}, Cred(), {})
PORT = script(openai=[{"choices": [{"message": {"role": "assistant", "content": None, "refusal": "No."},
                                    "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 1}}])
c = kit_providers.client_for({"kind": "openai-compatible", "base_url": f"http://127.0.0.1:{PORT}/v1"}, Cred(), {})
res = c.complete("m", "s", [{"role": "user", "content": "u"}])
ok(res.stop == "refusal" and res.refusal == "No." and res.text == "", "chat completions: a refusal is a refusal",
   (res.stop, res.refusal))
import kit_second_opinion  # noqa: E402
for label, draft, ia in (("as the IA", DOC, CARE), ("as the draft", CARE, DOC)):
    try:
        kit_second_opinion.prepare(None, draft, ia=ia, kit=KIT, kind="letter")
        ok(False, f"a care note {label} is refused before anything is read", "no refusal")
    except kit_second_opinion.Refused as e:
        ok("care/" in str(e) and (label == "as the draft" or "given as the IA" in str(e)),
           f"a care note {label} is refused before anything is read (1.8.40)", str(e))

print(f"\nsecond opinion (Astra) tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
