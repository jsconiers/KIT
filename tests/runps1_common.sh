# What the three tests of run.ps1 share (test_runps1.sh, test_runps1_brief.sh, test_runps1_replay.sh; one file until 1.10.1): a
# throwaway Kit, a fake claude, and a local stand-in for the address every run tries first. Sourced, with HERE set.
if ! command -v pwsh >/dev/null 2>&1 || ! command -v python >/dev/null 2>&1; then
  echo "run.ps1 tests: skipped (needs pwsh and a 'python' command)"; exit 0
fi
S="$(mktemp -d)"; HOLDER=""; SRV=""; trap 'kill $HOLDER $SRV 2>/dev/null; [ -n "$HOLDER$SRV" ] && wait $HOLDER $SRV 2>/dev/null; rm -rf "$S"' EXIT
pass=0; fail=0
ok()  { pass=$((pass+1)); echo "ok   $1"; }
bad() { fail=$((fail+1)); echo "FAIL $1"; }
KIT="$S/home/Claude/Agents/kit"
M="$KIT/.install/shared/morning"
mkdir -p "$M" "$KIT/.install/shared/bin" "$KIT/.install/logs" "$KIT/briefs" "$S/bin"
cp "$HERE/shared/morning/prompt.md" "$HERE/shared/morning/prompt-worklist.md" "$HERE/shared/morning/prompt-weekly.md" "$M/"
cp "$HERE/shared/bin/kit-cost" "$KIT/.install/shared/bin/"
cp "$HERE"/shared/kit_{save,door,logs,day,mdtable,closed,runconfig,args,read,costs}.py "$HERE/shared/kit_permissions.py" "$KIT/.install/shared/"
[ -n "${OWN_RULES:-}" ] || cp "$HERE/shared/kit_runner.py" "$KIT/.install/shared/"      # OWN_RULES=1 runs all of this by the runner's own rules (1.10)
LOG="$KIT/.install/logs/$(date +%Y-%m-%d).log"
LEDGER="$KIT/.install/logs/cost.jsonl"
# A local stand-in for the API, so the connection check before each run never reaches the internet: every
# run probes it (ANTHROPIC_BASE_URL), with no proxy, unless a test sets its own address or proxy.
cat > "$S/srv.py" <<'PY'
import http.server, socketserver, sys
log = open(sys.argv[2], "a")
class H(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        log.write(self.path + "\n"); log.flush()
        self.send_response(204); self.end_headers()
    def log_message(self, *a): pass
class S(http.server.HTTPServer):
    def server_bind(self):   # no DNS lookup of the address (socket.getfqdn): seconds on some Macs
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[0], self.server_address[1]
s = S(("127.0.0.1", 0), H)
open(sys.argv[1], "w").write(str(s.server_port))
s.serve_forever()
PY
python3 "$S/srv.py" "$S/port" "$S/hits" & SRV=$!
for _ in $(seq 30); do [ -s "$S/port" ] && break; sleep 0.5; done
PORT=$(cat "$S/port" 2>/dev/null)
# Without the stand-in every run would wait out its connection check (CONNECTION_WAIT), so stop here.
[ -n "$PORT" ] || { echo "FAIL the local stand-in server didn't start"; echo "run.ps1 tests: 0 passed, 1 failed"; exit 1; }
export ANTHROPIC_BASE_URL="http://127.0.0.1:$PORT"
unset HTTPS_PROXY https_proxy HTTP_PROXY http_proxy NO_PROXY no_proxy
run() { USERPROFILE="$S/home" KIT_DIR="$KIT" PATH="$S/bin:$PATH" pwsh -NoProfile -File "$HERE/platform/windows/morning/run.ps1" "$1" >/dev/null 2>&1; }
fresh() { rm -f "$KIT/.install/logs/"*.done "$LOG" "$S/claude-args.txt" "$KIT/briefs/"*-text*.txt; }

# Fake claude: records its arguments, sleeps FAKE_SLEEP, writes the short texts, prints JSON.
cat > "$S/bin/claude" <<EOF
#!/bin/bash
printf "%s\\n" "\$@" > "$S/claude-args.txt"
cat >> "$S/claude-args.txt"       # the prompt, which comes on stdin (1.9.13)
[ -n "\${FAKE_EXEC:-}" ] && sh -c "\$FAKE_EXEC"
sleep \${FAKE_SLEEP:-0} || exit 1   # a killed run stops here, as a real claude process would
[ -n "\${FAKE_FAIL:-}" ] && exit 3
if [ -n "\${FAKE_FLAKY:-}" ]; then
  n=\$(cat "$S/flaky-count" 2>/dev/null || echo 0); n=\$((n+1)); echo \$n > "$S/flaky-count"
  if [ "\$n" -le "\$FAKE_FLAKY" ]; then echo "\${FAKE_ERRMSG:-API Error: 529 Overloaded}" >&2; exit 1; fi
fi
if [ -z "\${FAKE_TEXT_EARLY:-}" ]; then   # FAKE_TEXT_EARLY: the text was written early (by FAKE_EXEC), not here
  echo "Kit test" > "$KIT/briefs/latest-text.txt"
  echo "Kit test" > "$KIT/briefs/worklist-text.txt"
fi
echo "a warning on stderr" >&2
echo '{"type":"result","result":"done","total_cost_usd":0.02,"usage":{},"modelUsage":{"claude-sonnet-5-5":{"costUSD":0.02,"inputTokens":5,"outputTokens":3}}}'
EOF
chmod +x "$S/bin/claude"

# The lists a run was given, from the fake claude's arguments.
ARGS="$S/claude-args.txt"
own()  { awk '$0=="--allowedTools"{on=1;next} /^--/{on=0} on' "$ARGS"; }
deny() { awk '$0=="--disallowedTools"{on=1;next} /^--/{on=0} on' "$ARGS"; }
B="$KIT/.install/shared/bin"
