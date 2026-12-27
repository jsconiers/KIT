#!/usr/bin/env python3
"""Tests the 1.8.23 dashboards: the pulse (shared/kit_pulse.py) and its shared record (kit-publish), kit-peers (you
beside your peers), the work dashboard's Desks panel, and the personal-life page (kit-life).
  python3 tests/test_desks.py"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp())
KIT = TMP / "Claude/Agents/kit"
LIB = TMP / "library"
os.environ.update(KIT_DIR=str(KIT), HOME=str(TMP), KIT_TODAY="2026-12-11", PYTHONDONTWRITEBYTECODE="1")
sys.path.insert(0, str(REPO / "shared"))
import kit_pulse  # noqa: E402
import kit_records as kr  # noqa: E402
import kit_transport as kt  # noqa: E402

P = F = 0


def ok(c, n, detail=""):
    global P, F
    if c:
        P += 1
        print("ok  ", n)
    else:
        F += 1
        print("FAIL", n, detail)


def run(tool, *args, env=None):
    return subprocess.run([sys.executable, str(tool), *map(str, args)], capture_output=True, text=True, timeout=300,
                          env=dict(os.environ, **(env or {})))


B = KIT / "briefs"
for d in (B, KIT / "memory/context", KIT / ".install/shared/morning", LIB / "radar/lifecycle"):
    d.mkdir(parents=True, exist_ok=True)
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Owner"\n')
(KIT / "memory/context/library.md").write_text(f"- **Library root:** `{LIB}`.\n")
(B / "heatmap-latest.json").write_text(json.dumps({"as_of": "2026-12-11", "owed": 7, "people": 4, "oldest": 12, "hot": 1,
                                                    "rows": [{"who": "Dana Reyes", "kind": "mail", "owed": 3, "oldest": 12,
                                                              "heat": "hot"}]}))
(B / "closure-latest.json").write_text(json.dumps({"as_of": "2026-12-11", "overdue": 1,
                                                    "counts": {"likely done": 2, "maybe done": 1, "still open": 3},
                                                    "rows": [{"id": "A4", "title": "Send the DR runbook",
                                                              "status": "likely done", "days": 9}]}))
(B / "timeline-latest.json").write_text(json.dumps({"as_of": "2026-12-11", "checks": {
    "orders/orders-GDS-v2.docx": {"date": "2026-12-11", "fail": 2, "risk": 3, "note": 1},
    "billing/billing-IA.md": {"date": "2026-12-01", "fail": 0, "risk": 1, "note": 0}}}))
(B / "degraded-latest.json").write_text(json.dumps({"date": "2026-12-11", "reason": "the usage limit was reached",
                                                     "local": {"used": True, "model": "qwen-local", "profile": "local"}}))
(LIB / "radar/lifecycle/dependency-radar.json").write_text(json.dumps({
    "generated": "2026-12-11", "documents_at_risk": 3,
    "platforms": [{"product": "Postgres", "version": "12", "flag": "past", "documents": [{"file": "a"}, {"file": "b"}]},
                  {"product": "Java", "version": "8", "flag": "urgent", "documents": [{"file": "c"}]},
                  {"product": "Kafka", "version": "3.6", "flag": "warning", "documents": []}]}))

# ---- the pulse
p = kit_pulse.compute(KIT, live=False)
c = p["counts"]
ok(c == {"replies_owed": 7, "replies_owed_oldest_days": 12, "people_owed": 4, "actions_open": 4,
         "actions_likely_done": 2, "actions_overdue": 1, "platforms_at_risk": 2, "documents_at_risk": 3,
         "timeline_fails": 2, "timeline_risks": 4}, "the pulse's counts from the desks' files", c)
ok("Dana" not in json.dumps(p) and "runbook" not in json.dumps(p) and "Postgres" not in json.dumps(p),
   "the pulse holds no names, titles, or products")

# ---- the shared folder: two peers' pulses (one stale) and a lesson
SHARED = TMP / "shared"
SCHEMAS = kr.load_schemas()


def rec(kit, typ, local, body, role="solutions architect"):
    stamp = kr.now_iso()
    return {"schema": typ, "schema_version": kr.current_version(SCHEMAS, typ), "id": f"{kit}:{typ}:{local}", "kit_id": kit,
            "owner_role": role, "project": "general", "created": stamp, "updated": stamp, "classification": "internal",
            "source": "kit:briefs/pulse", "body": body}


for r in (rec("kit-alpha", "pulse", "kit", {"as_of": "2026-12-10", "counts": {"replies_owed": 3, "actions_open": 2,
                                                                                "reviews_ready": 1}}),
          rec("kit-bravo", "pulse", "kit", {"as_of": "2026-12-09", "counts": {"replies_owed": 9, "actions_open": 6}},
              role="enterprise architect"),
          rec("kit-stale", "pulse", "kit", {"as_of": "2026-10-01", "counts": {"replies_owed": 50}}),
          rec("kit-alpha", "lesson", "dates", {"title": "Check dates", "rule": "Check the date.", "why": "x",
                                               "how_to_apply": "y"})):
    ok(not kr.validate(r, SCHEMAS), f"a {r['schema']} record validates", kr.validate(r, SCHEMAS))
    t = kt.FolderTransport(SHARED, r["kit_id"], "shared")
    t.publish(r)
    t.finish()
bad = rec("kit-alpha", "pulse", "kit", {"as_of": "2026-12-10", "counts": {"replies_owed": 3}, "who": "Dana"})
ok(kr.validate(bad, SCHEMAS), "a pulse can't carry anything but counts")
bad = rec("kit-alpha", "pulse", "kit", {"as_of": "2026-12-10", "counts": {"replies_owed": "three"}})
ok(kr.validate(bad, SCHEMAS), "a pulse's counts are whole numbers")
SH = dict(KIT_SHARED_ROOT=str(SHARED), KIT_TRANSPORT="folder")
(KIT / "memory/context/sharing.md").write_text("- **Kit id:** kit-mine. Id.\n- **Owner role:** solutions architect. Role.\n"
                                               "- **Publish:** pulse. Types.\n")
r = run(REPO / "shared/bin/kit-team", "sync", env=SH)
ok(r.returncode == 0 and (KIT / ".install/cache/team.db").exists(), "kit-team sync fills the cache", r.stderr)
p = kit_pulse.compute(KIT, live=False)
ok(p["counts"].get("peer_lessons_waiting") == 1, "peer lessons waiting join the pulse", p["counts"])

# ---- kit-publish's pulse record
out = TMP / "outbox"
r = run(REPO / "shared/bin/kit-publish", "--kit-dir", KIT, "--outbox", out, "--types", "pulse")
files = list(out.rglob("*.json"))
pulse = [json.loads(f.read_text()) for f in files if "/pulse/" in f.as_posix()]
ok(r.returncode == 0 and len(pulse) == 1, "kit-publish writes one pulse record", r.stdout + r.stderr)
if pulse:
    ok(not kr.validate(pulse[0], SCHEMAS) and pulse[0]["body"]["counts"]["replies_owed"] == 7,
       "it validates and carries the counts", pulse[0])
    ok(set(pulse[0]["body"]) == {"as_of", "counts"}, "nothing but the date and the counts")

# ---- kit-peers
r = run(REPO / "shared/bin/kit-peers", "--json", env=SH)
res = json.loads(r.stdout or "{}")
rows = {x["measure"]: x for x in res.get("rows", [])}
ok(r.returncode == 0 and rows["replies_owed"]["you"] == 7 and rows["replies_owed"]["median"] == 6,
   "you beside the median of your peers (the stale one left out)", rows.get("replies_owed"))
ok(rows["replies_owed"]["lean"] == "worse than the median" and rows["actions_open"]["median"] == 4,
   "lower is better for what you owe")
ok(rows["reviews_ready"]["you"] == 0 and rows["reviews_ready"]["median"] == 1,
   "a live measure (no review notes yet: 0) beside a peer's", rows.get("reviews_ready"))
ok([x["kit_id"] for x in res["peers"]] == ["kit-alpha", "kit-bravo", "kit-stale"]
   and res["peers"][2]["stale"], "each peer, the stale one marked")
r = run(REPO / "shared/bin/kit-peers", "--write", env=SH)
page = (KIT / "peers.html").read_text() if (KIT / "peers.html").exists() else ""
ok(r.returncode == 0 and "kit-bravo" in page and "enterprise architect" in page and "Replies you owe" in page,
   "peers.html", r.stdout + r.stderr)
ok("Dana" not in page and "runbook" not in page, "the peers page carries counts only")
if os.name != "nt":
    ok(oct((KIT / "peers.html").stat().st_mode & 0o777) == "0o600", "peers.html is owner-only")
r = run(REPO / "shared/bin/kit-peers")
ok("Replies you owe" in r.stdout and "kit-stale (stale)" in r.stdout, "the text table", r.stdout)

# ---- the work dashboard's Desks panel
r = run(REPO / "shared/dashboard.py")
html = (KIT / "dashboard.html").read_text() if (KIT / "dashboard.html").exists() else ""
ok(r.returncode == 0 and 'id="desks"' in html, "the dashboard has a Desks panel", r.stderr[-600:])
for words, name in ((["Replies you owe", "7 to 4", "Dana Reyes: 3 owed"], "replies owed"),
                    (["Meeting actions", "A4 Send the DR runbook: likely done"], "meeting actions"),
                    (["Dependency radar", "2 platform(s), 3 document(s)", "Postgres 12 (past): 2 document(s)"], "radar"),
                    (["Timeline checks", "orders/orders-GDS-v2.docx: FAIL 2, RISK 3"], "timeline"),
                    (["Peer lessons", "1 waiting"], "peer lessons"),
                    (["Brief without a model", "summary by your local model (qwen-local)"], "the local model")):
    ok(all(w in html for w in words), f"Desks: {name}", [w for w in words if w not in html])
tpl = KIT / "templates/dashboard.html"
tpl.parent.mkdir(parents=True, exist_ok=True)
own = (REPO / "shared/templates/dashboard.html").read_text()
own = "\n".join(ln for ln in own.splitlines() if 'id="desks"' not in ln).replace(" $$desks", "")
tpl.write_text(own)
r = run(REPO / "shared/dashboard.py")
html = (KIT / "dashboard.html").read_text()
ok(r.returncode == 0 and 'id="desks"' in html and "Replies you owe" in html,
   "an owner's template from before 1.8.23 gets the Desks panel anyway", r.stderr[-400:])
tpl.unlink()

# ---- the Recovery points panel (1.8.31): made, checked, and off this computer
import datetime as _dt  # noqa: E402
logs = KIT / ".install/logs"
logs.mkdir(parents=True, exist_ok=True)
r = run(REPO / "shared/dashboard.py")
html = (KIT / "dashboard.html").read_text()
ok('id="recovery"' in html and "none noted yet" in html and "no copies set up" in html,
   "Recovery points: nothing noted yet, and no copies off the computer, both marked", html[-300:])
_now = _dt.datetime.now().replace(microsecond=0)   # real clock: a backup's age is counted from the clock's own hour, whatever day the pages are told
made = _now - _dt.timedelta(hours=3)
name = f"kit-backup-{made:%Y%m%d-%H%M%S}.tar.gz.enc"
(logs / "backup-status.json").write_text(json.dumps({"newest": name, "made": made.isoformat(),
                                                    "checked": (made + _dt.timedelta(minutes=2)).isoformat(),
                                                    "ok": True, "problems": 0}))
older = f"kit-backup-{made - _dt.timedelta(days=1):%Y%m%d-%H%M%S}.tar.gz.enc"
(logs / "backup-offsite.json").write_text(json.dumps({
    "last_ok": (_now - _dt.timedelta(hours=1)).isoformat(), "newest": older, "newest_made": "",
    "newest_arrived": (_now - _dt.timedelta(days=1)).isoformat(), "label": "iCloud Drive", "copies": 3,
    "verified": "2026-12-10"}))
r = run(REPO / "shared/dashboard.py")
html = (KIT / "dashboard.html").read_text()
import html as _html  # noqa: E402
seg = _html.unescape(html.split('id="recovery"')[1].split("</section>")[0]) if 'id="recovery"' in html else ""
ok("Backup made" in seg and f"{made:%a %d-%b %H:%M}" in seg and name in seg, "the newest backup and when it was made",
   seg)
ok("Checked" in seg and "the history restores" in seg, "when it was checked, and that it checked out", seg)
ok("Restore rehearsed" in seg and "not yet" in seg.split("Restore rehearsed")[1][:200],
   "no restore rehearsal yet (1.8.42)", seg)
st = json.loads((logs / "backup-status.json").read_text())
st["rehearsal"] = {"at": (_now - _dt.timedelta(days=2)).isoformat(), "archive": name, "ok": True, "files": 1234,
                   "ledgers": 17}
(logs / "backup-status.json").write_text(json.dumps(st))
r = run(REPO / "shared/dashboard.py")
seg = _html.unescape((KIT / "dashboard.html").read_text().split('id="recovery"')[1].split("</section>")[0])
ok("Restore rehearsed" in seg and "came back cleanly in a throwaway folder: 1,234 files, 17 ledgers" in seg,
   "a restore rehearsal that passed (1.8.42)", seg)
st["rehearsal"] = {"at": (_now - _dt.timedelta(days=1)).isoformat(), "archive": name, "ok": False,
                   "problems": ["2 ledgers came back unreadable"]}
(logs / "backup-status.json").write_text(json.dumps(st))
r = run(REPO / "shared/dashboard.py")
seg = _html.unescape((KIT / "dashboard.html").read_text().split('id="recovery"')[1].split("</section>")[0])
ok("it FAILED" in seg and "2 ledgers came back unreadable" in seg and 'tag late' in seg.split("Restore rehearsed")[1],
   "and one that failed, marked (1.8.42)", seg)
ok("Reached iCloud Drive" in seg and "the newest backup isn't there yet" in seg and 'tag late' in seg.split(
   "Reached iCloud Drive")[1] and "last checked against its original on 2026-12-10" in seg,
   "when the newest copy reached iCloud, marked when the newest backup isn't there yet", seg)
(logs / "backup-offsite.json").write_text(json.dumps({
    "last_ok": (_now - _dt.timedelta(days=1)).isoformat(), "newest": name, "newest_made": "",
    "newest_arrived": (_now - _dt.timedelta(days=1)).isoformat(), "label": "OneDrive", "copies": 3,
    "failed_at": (_now - _dt.timedelta(hours=1)).isoformat(), "last_error": "can't reach the folder"}))
r = run(REPO / "shared/dashboard.py")
seg = _html.unescape((KIT / "dashboard.html").read_text().split('id="recovery"')[1].split("</section>")[0])
ok("the last try failed" in seg and "can't reach the folder" in seg and 'tag late' in seg.split("Reached OneDrive")[1],
   "a failed off-computer copy after the last good one is shown, and marked (1.8.32)", seg)
own = (REPO / "shared/templates/dashboard.html").read_text()
own = "\n".join(ln for ln in own.splitlines() if 'id="recovery"' not in ln).replace(" $$recovery", "")
tpl.write_text(own)
r = run(REPO / "shared/dashboard.py")
html = (KIT / "dashboard.html").read_text()
ok(r.returncode == 0 and 'id="recovery"' in html and "Reached OneDrive" in html,
   "an owner's template from before 1.8.31 gets the Recovery points panel anyway", r.stderr[-400:])
tpl.unlink()

# ---- the personal-life page
(KIT / "QUEUE.md").write_text("# Queue\n\n## Owner\n\n"
                              "- [ ] **Renew the passport**: due 01-Dec-2026 (added 01-Nov-2026)\n"
                              "- [ ] **Call Mom** : due 11-Dec-2026 (added 01-Dec-2026)\n"
                              "- [ ] **Book the dentist**: due 20-Dec-2026 (added 01-Dec-2026)\n"
                              "- [ ] **Fix the gate**\n"
                              "- [ ] **WORKITEM deck** [work]: due 11-Dec-2026\n\n## Waiting on others\n\n")
hooks = KIT / ".install/life.d"
hooks.mkdir(parents=True)
(hooks / "10-garden.py").write_text("import json\nprint(json.dumps({'title': 'Garden club', 'lines': "
                                    "['12-Dec: seed swap', '[work] SECRETWORK line'], 'note': 'kit-garden'}))\n")
(hooks / "20-broken.py").write_text("import sys\nsys.exit(3)\n")
(hooks / "notes.md").write_text("not a hook\n")
r = run(REPO / "shared/bin/kit-life")
life = (KIT / "life.html").read_text() if (KIT / "life.html").exists() else ""
ok(r.returncode == 0 and "Overdue: Renew the passport (due 01-Dec-2026)" in life and "Today: Call Mom" in life
   and "20-Dec-2026: Book the dentist" in life and "1 more with no date or later" in life,
   "life.html: personal to-dos, by when", r.stdout + r.stderr + life[:300])
ok("WORKITEM" not in life and "SECRETWORK" not in life, "no [work] line reaches the page")
ok("Garden club" in life and "12-Dec: seed swap" in life, "a desk's own hook panel")
ok("the hook 20-broken.py failed (exit 3)" in life, "a failing hook is named")
if os.name != "nt":
    ok(oct((KIT / "life.html").stat().st_mode & 0o777) == "0o600", "life.html is owner-only")
r = run(REPO / "shared/bin/kit-life", "--print")
ok("To-dos" in r.stdout and "Garden club" in r.stdout and "WORKITEM" not in r.stdout, "--print", r.stdout)
shutil.rmtree(TMP)
print(f"\ndesks and dashboards tests: {P} passed, {F} failed")
sys.exit(1 if F else 0)
