#!/usr/bin/env python3
"""Tests for kit-homelab (1.8.31): machines added and changed, the folder owner-only and out of git, services checked
against fake OpenAI-compatible and Ollama servers on this computer (up with their models, down), a public address
refused, driver updates flagged against the newest known, Kit's local model address in models.json checked against
the lab and changed with --apply (backed up first), the weekly review's section, and the closed-to-texts lists.
Synthetic machines only; the servers are on 127.0.0.1.

  python3 tests/test_homelab.py
"""
import http.server
import json
import os
import pathlib
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-homelab"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


class Handler(http.server.BaseHTTPRequestHandler):
    routes = {}

    def do_GET(self):  # noqa: N802
        body = self.routes.get((self.server.server_port, self.path))
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def serve():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_port


vllm, vport = serve()
olla, oport = serve()
Handler.routes[(vport, "/v1/models")] = {"data": [{"id": "qwen3-235b"}, {"id": "llama3.1:8b"}]}
Handler.routes[(oport, "/api/tags")] = {"models": [{"name": "llama3.1:8b"}, {"name": "gemma3:27b"}]}
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    dead = s.getsockname()[1]

TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-homelab-"))
KIT = TMP / "kit"
(KIT / ".install/shared/morning").mkdir(parents=True)


def run(*a, today="2026-12-15", **env):
    e = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY=today, PYTHONDONTWRITEBYTECODE="1", **env)
    r = subprocess.run([sys.executable, str(TOOL), *map(str, a)], capture_output=True, text=True, env=e, timeout=120)
    return r.returncode, r.stdout + r.stderr


rc, out = run()
ok(rc == 0 and "No machines yet" in out, "nothing yet", out)
rc, out = run("brief", "weekly")
ok(rc == 0 and out == "", "no lab: no section", out)
rc, out = run("add", "R9700 box", "--host", "127.0.0.1", "--gpu", "3x Radeon AI PRO R9700", "--driver", "rocm=7.0.2",
              "--cpu", "Xeon", "--role", "inference")
ok(rc == 0 and "Added R9700 box at 127.0.0.1" in out, "add a machine", out)
rc, out = run("add", "Threadripper build", "--status", "planned", "--gpu", "none yet")
rc, out = run("add", "R9700 box")
ok(rc == 2 and "already on the list" in out, "a name is used once", out)
mode = stat.S_IMODE(os.stat(KIT / "homelab").st_mode)
ok((os.name == "nt" or (mode == 0o700 and stat.S_IMODE(os.stat(KIT / "homelab/lab.json").st_mode) == 0o600))
   and (KIT / "homelab/.gitignore").read_text().strip() == "*", "the folder is owner-only and out of git")
rc, out = run("serve", "R9700", "vllm", "--url", f"http://127.0.0.1:{vport}/v1")
rc, out = run("serve", "R9700", "ollama", "--url", f"http://127.0.0.1:{oport}", "--kind", "ollama")
rc, out = run("serve", "R9700", "old", "--url", f"http://127.0.0.1:{dead}/v1")
rc, out = run("models", "R9700", "--add", "qwen3-235b,llama3.1:8b,gemma3:27b")
ok("qwen3-235b, llama3.1:8b, gemma3:27b" in out, "the models installed", out)
rc, out = run("check", "--timeout", "3")
ok(rc == 1 and "R9700 box vllm" in out and "up, 2 model(s): llama3.1:8b, qwen3-235b" in out
   and "R9700 box ollama" in out and "up, 2 model(s): gemma3:27b, llama3.1:8b" in out
   and "R9700 box old" in out and "down:" in out, "check: OpenAI-compatible and Ollama up with their models, one down",
   out)
rc, out = run("list")
ok("R9700 box (127.0.0.1)" in out and "GPUs: 3x Radeon AI PRO R9700" in out and "Drivers: rocm 7.0.2" in out
   and "Serves vllm at" in out and "Threadripper build: planned" in out, "list", out)
rc, out = run("serve", "R9700", "cloud", "--url", "http://8.8.8.8/v1")
rc, out = run("check", "R9700", "--timeout", "2")
ok("isn't one of your own addresses" in out, "a public address is never asked", out)
rc, out = run("unserve", "R9700", "cloud")
rc, out = run("drivers")
ok(rc == 0 and "No newest versions recorded yet" in out, "no newest driver known yet", out)
rc, out = run("drivers", "latest", "rocm", "7.1.0", "--source", "https://example.org/rocm")
rc, out = run("drivers")
ok(rc == 1 and "Update: R9700 box runs rocm 7.0.2; 7.1.0 is out" in out, "a driver behind the newest is flagged", out)
(KIT / "models.json").write_text(json.dumps({
    "providers": {"anthropic": {"kind": "anthropic"},
                  "local-ollama": {"kind": "ollama", "phase": 2, "base_url": f"http://127.0.0.1:{dead}/v1"},
                  "elsewhere": {"kind": "openai-compatible", "base_url": "https://llm.example.internal/v1"}},
    "profiles": {"deep": {"provider": "anthropic", "model": "opus"},
                 "local": {"provider": "local-ollama", "model": "gemma3:27b", "fallback": "fast"},
                 "other": {"provider": "elsewhere", "model": "x"}}}, indent=2) + "\n")
rc, out = run("kit-model")
ok(rc == 1 and f"local-ollama (local): http://127.0.0.1:{dead}/v1, R9700 box old: down at the last check" in out
   and f"change: base_url http://127.0.0.1:{dead}/v1 -> http://127.0.0.1:{oport}/v1 (serves gemma3:27b)" in out
   and "elsewhere" not in out, "Kit's local model address: down, and the service that serves its model", out)
rc, out = run("brief", "weekly", "--no-check")
ok(out.startswith("Home lab (personal)\n") and "Down at the last check: old on R9700 box" in out
   and "Driver updates: R9700 box rocm 7.0.2 -> 7.1.0" in out
   and f"Kit's local model (local) points at http://127.0.0.1:{dead}/v1, down; http://127.0.0.1:{oport}/v1 serves it"
   in out and "[work]" not in out, "the weekly review's section", out)
before = (KIT / "models.json").read_text()
rc, out = run("kit-model", "--apply")
cfg = json.loads((KIT / "models.json").read_text())
backups = list((KIT / ".install/backups").glob("models.json.*"))
ok(rc == 0 and cfg["providers"]["local-ollama"]["base_url"] == f"http://127.0.0.1:{oport}/v1"
   and cfg["providers"]["elsewhere"]["base_url"] == "https://llm.example.internal/v1" and backups
   and backups[0].read_text() == before, "--apply changes only that address, after a backup", out)
rc, out = run("serve", "R9700", "ollama", "--url", f"http://127.0.0.1:{oport}/v1", "--kind", "ollama")
rc, out = run("check", "--timeout", "3")
rc, out = run("kit-model")
ok(f"local-ollama (local): http://127.0.0.1:{oport}/v1, R9700 box ollama: up and serves gemma3:27b" in out
   and "change:" not in out, "after the change: up and serving the model", out)
Handler.routes[(oport, "/api/tags")] = {"models": [{"name": "llama3.1:8b"}]}
rc, out = run("check", "--timeout", "3")
rc, out = run("kit-model")
ok("doesn't list gemma3:27b" in out and "no other lab service is up with gemma3:27b" in out,
   "a model no longer served, and nowhere else", out)
rc, out = run("set", "R9700", "--driver", "rocm=7.1.0")
rc, out = run("drivers")
ok(rc == 0 and "Every machine is on the newest known driver" in out, "set a driver", out)
rc, out = run("remove", "Threadripper")
ok(rc == 1 and "--yes" in out, "remove asks for --yes", out)
rc, out = run("remove", "Threadripper", "--yes")
ok(rc == 0 and "Removed Threadripper build" in out, "remove --yes", out)
rc, out = run("serve", "R9700", "x", "--url", "ftp://host")
ok(rc == 2 and "http(s)" in out, "a bad address is refused", out)
(KIT / "homelab/lab.json").write_text("{nope")
rc, out = run("list")
ok(rc != 0 and "lab.json" in out, "an unreadable lab file stops the command", out)
CLOSED = (REPO / "shared/kit_closed.py").read_text(encoding="utf-8").split("MODELS_MAY = ")[0]
for name in ("kit-textback", "kit-library"):
    src = (REPO / "shared/bin" / name).read_text(encoding="utf-8")
    ok('"homelab"' in CLOSED and "TEXT_CLOSED = kit_closed.FOLDERS" in src, f"{name} keeps the lab from texts")

vllm.shutdown()
olla.shutdown()
shutil.rmtree(TMP, ignore_errors=True)
print(f"\nkit-homelab tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
