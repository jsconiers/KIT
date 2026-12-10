#!/usr/bin/env python3
"""Tests for the second opinion on the settings page (kit-settings ui's Second opinion panel) and for documents outside
the review loop (kit-second-opinion check and set): the panel shows on or off, the profile, what the gate lets it
take, and the organization's guardrails read-only; the toggle and the profile go through the page's own settings
edits; the profile's own provider is previewed, then written to models.json with a backup and a snapshot, and a key
pasted where a name belongs, a field the page doesn't set, or a profile others depend on is refused; enabled_phase
and org_profile never change. check sends a letter with the letter prompt and saves the note beside it, refuses Kit's
confidential folders, and round-trips a manual profile's prompt and answer. Synthetic folders; a fake model server.

  python3 tests/test_second_opinion_ui.py
"""
import atexit
import http.client
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-second-opinion-ui-"))
HOME = TMP / "home"
KIT = HOME / "Claude/Agents/kit"
os.environ.update(HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(KIT), PYTHONDONTWRITEBYTECODE="1",
                  KIT_TODAY="2026-12-10", KIT_PROVIDER_RETRIES="0")
for k in [k for k in os.environ if k.startswith("SECOND_OPINION")]:
    os.environ.pop(k)
sys.dont_write_bytecode = True
for d in (KIT / "memory/context", KIT / ".install/shared/morning", KIT / ".install/logs", KIT / "agents", KIT / "briefs",
          KIT / "letters/2026-12-board", KIT / "care", HOME / "Documents"):
    d.mkdir(parents=True, exist_ok=True)
CONFIG = KIT / ".install/shared/morning/config"
CONFIG.write_text('OWNER_NAME="Alex"\nSECOND_OPINION="off"\nSECOND_OPINION_PROFILE="second-opinion"\n', encoding="utf-8")
SECRET = "ui-test-credential-91c2"

ANSWER = ("| Rank | Location | Finding | Suggested fix |\n|---|---|---|---|\n"
          "| should fix | Opening | The ask comes in the last paragraph. | Put it first. |\n\n## Verdict\n\nClear.\n")
SCRIPT = TMP / "script.json"
SCRIPT.write_text(json.dumps({"openai": [{"choices": [{"message": {"content": ANSWER}, "finish_reason": "stop"}],
                                          "usage": {"prompt_tokens": 50, "completion_tokens": 20}}]}))
PORTFILE, SERVER_LOG = TMP / "port", TMP / "server.jsonl"
server = subprocess.Popen([sys.executable, str(REPO / "tests/fake_llm_server.py"), str(SCRIPT), str(PORTFILE),
                           str(SERVER_LOG)], env=dict(os.environ, FAKE_EXPECT_CREDENTIAL=SECRET),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(server.terminate)
for _ in range(100):
    if PORTFILE.exists() and PORTFILE.read_text().strip():
        break
    time.sleep(0.05)
LLM = int(PORTFILE.read_text())

MODELS = {"default_profile": "deep", "enabled_phase": 1, "org_profile": {"non_claude_max_data_class": "public"},
          "providers": {"anthropic": {"kind": "anthropic", "phase": 1, "max_data_class": "confidential"},
                        "shared-api": {"kind": "ollama", "phase": 2, "base_url": "http://localhost:11434/v1"}},
          "profiles": {"deep": {"provider": "anthropic", "model": "opus"},
                       "local": {"provider": "shared-api", "model": "llama3.1:8b", "fallback": "deep"}},
          "agents": {"curator": "local"}}
MODELS_FILE = KIT / "models.json"
MODELS_FILE.write_text(json.dumps(MODELS, indent=2), encoding="utf-8")
subprocess.run(["git", "init", "-q", str(KIT)], check=True)
subprocess.run(["git", "-C", str(KIT), "add", "-A"], check=True)
subprocess.run(["git", "-C", str(KIT), "config", "user.name", "t"], check=True)
subprocess.run(["git", "-C", str(KIT), "config", "user.email", "t@example.com"], check=True)
subprocess.run(["git", "-C", str(KIT), "commit", "-qm", "start"], check=True)

sys.path.insert(0, str(REPO / "shared"))
import kit_settings_ui as ui  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


srv, st = ui.make_server(KIT, idle=120)
srv.rebuild = False
threading.Thread(target=ui.serve, args=(srv, st), daemon=True).start()
PORT = st.port
ORIGIN = f"http://127.0.0.1:{PORT}"


def req(method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    h = {"Host": f"127.0.0.1:{PORT}"}
    h.update(headers or {})
    c.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
    r = c.getresponse()
    out = r.status, dict(r.getheaders()), r.read().decode("utf-8", "replace")
    c.close()
    return out


code, hdr, _ = req("GET", "/?token=" + st.token)
COOKIE = hdr.get("Set-Cookie", "").split(";")[0]
GOOD = {"Cookie": COOKIE, "Origin": ORIGIN, "X-CSRF-Token": st.csrf, "Content-Type": "application/json"}


def post(path, body, headers=GOOD):
    code, _, b = req("POST", path, body, headers)
    return code, json.loads(b)


def page():
    return req("GET", "/", headers={"Cookie": COOKIE})[2]


# ---- the panel -------------------------------------------------------------------------------------------------
html = page()
ok('data-panel="second"' in html and 'id="p-second"' in html and "Second opinion" in html,
   "the page has a Second opinion panel", html[-800:])
ok("second-opinion isn&#x27;t in models.json yet" in html or "second-opinion isn't in models.json yet" in html,
   "the panel says the profile needs a provider", html[html.find('id="kso"'):][:1500])
ok("enabled_phase</code> 1" in html and "This page doesn" in html, "the organization's guardrails show, read-only")
ok('data-act="so-toggle" data-value="on"' in html, "an off switch offers to turn it on")
ok("kit-second-opinion check FILE --kind letter" in html, "the panel says how to use it for letters and grants")

# ---- the toggle and the profile go through the page's own edits ------------------------------------------------
import re  # noqa: E402
exp = re.search(r'data-act="so-toggle" data-value="on" data-expect="([0-9a-f]+)"', html).group(1)
code, j = post("/api/apply", {"id": "config|SECOND_OPINION", "value": "on", "expect": exp})
ok(code == 200 and j.get("ok") and 'SECOND_OPINION="on"' in CONFIG.read_text(), "the switch turns it on", j)
html = page()
ok('data-value="off"' in html and '<span class="kscore ok">on</span>' in html, "the panel shows it on")

# ---- the provider: preview, then save ---------------------------------------------------------------------------
before = MODELS_FILE.read_text()
fields = {"kind": "openai-compatible", "model": "fake-1", "base_url": f"http://127.0.0.1:{LLM}/v1",
          "credential_env": "UI_TEST_KEY", "max_data_class": "internal"}
code, j = post("/api/so/preview", {"fields": fields})
ok(code == 200 and j["ok"] and any("providers.second-opinion.kind" in c for c in j["changes"])
   and any("profiles.second-opinion.model" in c for c in j["changes"]), "preview lists what would change", j)
ok(MODELS_FILE.read_text() == before, "preview writes nothing")
code, j = post("/api/so/apply", {"fields": fields, "expect": "0000000000000000"})
ok(code == 400 and "changed since" in j["error"] and MODELS_FILE.read_text() == before,
   "save refuses when models.json changed since the preview", j)
code, j = post("/api/so/preview", {"fields": fields})
code, j = post("/api/so/apply", {"fields": fields, "expect": j["expect"]})
cfg = json.loads(MODELS_FILE.read_text())
ok(code == 200 and j["ok"] and cfg["providers"]["second-opinion"]["kind"] == "openai-compatible"
   and cfg["profiles"]["second-opinion"] == {"provider": "second-opinion", "model": "fake-1"}, "save writes it", j)
ok(cfg["enabled_phase"] == 1 and cfg["org_profile"] == MODELS["org_profile"]
   and cfg["profiles"]["local"] == MODELS["profiles"]["local"], "nothing else changes: guardrails, other profiles")
baks = list((KIT / ".install/backups/settings").glob("*models.json"))
ok(baks and baks[0].read_text() == before, "a copy of the old models.json is kept", baks)
log = subprocess.run(["git", "-C", str(KIT), "log", "--oneline", "-1"], capture_output=True, text=True).stdout
ok("second opinion's provider" in log, "the change is committed to Kit's repo", log)
html = page()
ok("refused: provider &#x27;second-opinion&#x27; is phase 2" in html or "refused: provider 'second-opinion' is phase 2" in html,
   "the panel says why the gate still refuses (enabled_phase is the organization's)", html[html.find('id="kso"'):][:2000])
ok("UI_TEST_KEY" in html and "not found" in html and SECRET not in html, "the credential shows by name only")

# ---- refusals ------------------------------------------------------------------------------------------------
for bad, why in (({**fields, "credential_env": SECRET * 2}, "a key where a name belongs"),
                 ({**fields, "base_url": "https://llm.example.com/v1?api_key=abcdef"}, "a key in the address"),
                 ({**fields, "base_url": "http://llm.example.com/v1"}, "plain http to another computer"),
                 ({**fields, "kind": "nope"}, "an unknown kind"),
                 ({**fields, "enabled_phase": "2"}, "a guardrail")):
    code, j = post("/api/so/preview", {"fields": bad})
    ok(code == 400 and not j["ok"], f"refused: {why}", j)
code, j = post("/api/so/preview", {"fields": fields}, headers=dict(GOOD, **{"X-CSRF-Token": "nope"}))
ok(code == 403, "the provider form needs the page's CSRF token", j)
code, j = post("/api/apply", {"id": "config|SECOND_OPINION_PROFILE", "value": "local",
                              "expect": re.search(r'data-act="so-use" data-expect="([0-9a-f]+)"', page()).group(1)})
code, j = post("/api/so/preview", {"fields": fields})
ok(code == 400 and "also used as agent curator" in j["error"], "a profile an agent uses can't be repointed", j)
CONFIG.write_text(CONFIG.read_text().replace('SECOND_OPINION_PROFILE="local"', 'SECOND_OPINION_PROFILE="second-opinion"'))

# ---- a letter, outside the review loop -----------------------------------------------------------------------
cfg["enabled_phase"] = 2
cfg["org_profile"]["non_claude_max_data_class"] = "internal"
MODELS_FILE.write_text(json.dumps(cfg, indent=2))
letter = KIT / "letters/2026-12-board/Letter to the board.md"
letter.write_text("Classification: Internal\n\nDear board,\n\nThank you for your service this year. Please approve the "
                  "budget at the next meeting.\n", encoding="utf-8")
TOOL = REPO / "shared/bin/kit-second-opinion"
env = dict(os.environ, UI_TEST_KEY=SECRET)
r = subprocess.run([sys.executable, str(TOOL), "check", str(letter), "--kind", "letter", "--yes"], capture_output=True,
                   text=True, env=env, timeout=120)
notes = sorted(letter.parent.glob("Letter to the board.second-opinion-*.md"))
sent = [json.loads(x) for x in SERVER_LOG.read_text().splitlines()] if SERVER_LOG.exists() else []
ok(r.returncode == 0 and notes and "1 finding" in r.stdout, "check: a letter's second opinion, saved beside it",
   r.stdout + r.stderr)
system = sent[-1]["body"]["messages"][0]["content"] if sent else ""
ok("communications adviser" in system and "shouldn't go out without" in system and "design document" not in system,
   "check: the letter gets the letter prompt", system[:300])
ntext = notes[-1].read_text() if notes else ""
ok("Take what helps" in ntext and "decisions table" not in ntext.split("## Findings")[0],
   "check: the note isn't about the review loop", ntext[:900])
care = KIT / "care/visit-notes.md"
care.write_text("Visited M.\n", encoding="utf-8")
r = subprocess.run([sys.executable, str(TOOL), "check", str(care), "--yes"], capture_output=True, text=True, env=env,
                   timeout=60)
ok(r.returncode == 2 and "confidential folders" in r.stderr and len(SERVER_LOG.read_text().splitlines()) == len(sent),
   "check: Kit's confidential folders are never sent", r.stderr)
credit = KIT / "letters/2026-11-credit-dispute"
credit.mkdir()
(credit / "dispute.md").write_text("Classification: Public\n\nTo the bureau.\n")
r = subprocess.run([sys.executable, str(TOOL), "check", str(credit / "dispute.md"), "--yes"], capture_output=True,
                   text=True, env=env, timeout=60)
ok(r.returncode == 2 and "credit letters" in r.stderr, "check: credit letters are never sent", r.stderr)
r = subprocess.run([sys.executable, str(TOOL), "check", str(letter), "--kind", "poem", "--yes"], capture_output=True,
                   text=True, env=env, timeout=60)
ok(r.returncode == 2, "check: an unknown kind of work is refused", r.stderr)

# ---- a manual profile: the prompt beside the document, the answer back -----------------------------------------
r = subprocess.run([sys.executable, str(TOOL), "set", "--kind", "manual", "--model", "site model", "--site",
                    "https://chat.example.com", "--max-data-class", "internal", "--yes"], capture_output=True, text=True,
                   env=env, timeout=60)
ok(r.returncode == 0 and "providers.second-opinion.kind" in r.stdout, "set: the command line changes the provider too",
   r.stdout + r.stderr)
grant = HOME / "Documents/Food pantry grant.md"
grant.write_text("Data class: internal\n\n# Food pantry grant\n\nWe ask for $5,000 to feed 200 families.\n")
r = subprocess.run([sys.executable, str(TOOL), "check", str(grant), "--kind", "grant"], capture_output=True, text=True,
                   env=env, timeout=60)
prompts = sorted(grant.parent.glob("Food pantry grant.second-opinion-prompt-*.md"))
ok(r.returncode == 0 and prompts and "--answer FILE" in r.stdout and "grant reviewer" in prompts[0].read_text(),
   "check, manual: the grant prompt beside the document, and what to do next", r.stdout + r.stderr)
answer = TMP / "pasted.txt"
answer.write_text(ANSWER)
r = subprocess.run([sys.executable, str(TOOL), "check", str(grant), "--answer", str(answer)], capture_output=True,
                   text=True, env=env, timeout=60)
gnotes = sorted(grant.parent.glob("Food pantry grant.second-opinion-2*.md"))
ok(r.returncode == 0 and gnotes and "Food pantry grant.md" in gnotes[-1].read_text()
   and "imported from `pasted.txt`" in gnotes[-1].read_text(), "check --answer: the pasted answer becomes the note",
   r.stdout + r.stderr)

req("POST", "/api/stop", {}, GOOD)
server.terminate()
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nsecond opinion page tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
