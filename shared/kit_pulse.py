"""kit_pulse: your numbers, as counts only, from what Kit's tools last wrote.

Used by the dashboard's Desks panel, kit-peers (you beside your peers), and kit-publish's pulse record (shared only
when "pulse" is in Publish in sharing.md). Every value is a whole number; no names, titles, subjects, or projects
ever leave this module, so a pulse can be shared with the team without saying who or what.

  compute(kit, live=True) -> {"as_of", "counts": {name: int}, "sources": {source: date or ""}}

The sources, each optional (a missing one leaves its counts out rather than zero):
  heatmap     briefs/heatmap-latest.json (kit-heatmap --write)          replies_owed, replies_owed_oldest_days,
                                                                         people_owed
  closure     briefs/closure-latest.json (kit-closure --write)          actions_open, actions_likely_done,
                                                                         actions_overdue
  radar       <radar folder>/lifecycle/dependency-radar.json            platforms_at_risk, documents_at_risk
              (kit-depradar --write)
  timeline    briefs/timeline-latest.json (kit-timeline --write)        timeline_fails, timeline_risks
  lessons     the team cache and your decisions (kit-peer-lessons)      peer_lessons_waiting
  questions   kit-questions register --json (with live=True)            questions_open, questions_oldest_days
  reviews     kit-review-loop status --json (with live=True)            reviews_ready, reviews_not_ready
"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import kit_logs

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

NAMES = ("replies_owed", "replies_owed_oldest_days", "people_owed", "actions_open", "actions_likely_done",
         "actions_overdue", "platforms_at_risk", "documents_at_risk", "timeline_fails", "timeline_risks",
         "peer_lessons_waiting", "questions_open", "questions_oldest_days", "reviews_ready", "reviews_not_ready")
LABELS = {"replies_owed": "Replies you owe", "replies_owed_oldest_days": "Oldest reply owed (days)",
          "people_owed": "People waiting on a reply", "actions_open": "Meeting actions still open",
          "actions_likely_done": "Meeting actions likely done, to tick", "actions_overdue": "Meeting actions overdue",
          "platforms_at_risk": "Flagged platforms your documents depend on",
          "documents_at_risk": "IAs and GDSs on a flagged platform", "timeline_fails": "Timeline FAILs",
          "timeline_risks": "Timeline RISKs", "peer_lessons_waiting": "Peer lessons waiting",
          "questions_open": "Open questions", "questions_oldest_days": "Oldest open question (days)",
          "reviews_ready": "Designs ready for review", "reviews_not_ready": "Designs not ready yet"}


def today():
    return dt.date.fromisoformat(os.environ["KIT_TODAY"]) if os.environ.get("KIT_TODAY") else dt.date.today()


def _json(path):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _int(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def _tool(kit, name):
    for p in (kit / ".install/shared/bin" / name, HERE / "bin" / name):
        if p.exists():
            return p
    return None


def _run_json(kit, name, *args):
    tool = _tool(kit, name)
    if not tool:
        return None
    try:
        r = subprocess.run([sys.executable, str(tool), *args], capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, KIT_DIR=str(kit)))
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def details(kit):
    """The latest files the desks wrote, as they are (for the dashboard's Desks panel; not shared)."""
    kit = pathlib.Path(kit)
    out = {"heatmap": _json(kit / "briefs/heatmap-latest.json"),
           "closure": _json(kit / "briefs/closure-latest.json"),
           "timeline": _json(kit / "briefs/timeline-latest.json"),
           "degraded": _json(kit / "briefs/degraded-latest.json"), "radar": None, "lessons": None}
    try:
        import kit_radar as kr
        root = kr.library_root()
        if root:
            out["radar"] = _json(kr.radar_dir(root) / "lifecycle/dependency-radar.json")
    except Exception:  # noqa: BLE001 - the radar is optional
        kit_logs.note()
        pass
    try:
        import kit_transport as kt
        import kit_teamviews as tv
        db = kit / ".install/cache/team.db"
        if db.exists():
            cache = kt.Cache(str(db))
            try:
                recs = cache.records(type="lesson")
            finally:
                cache.close()
            me = kt.sharing_settings(kit).get("kit_id") or ""
            states = tv.lesson_states(kit, recs, me)
            out["lessons"] = {"waiting": sum(1 for v in states.values() if v in ("waiting", "changed")),
                              "accepted": sum(1 for v in states.values() if v == "accepted"),
                              "declined": sum(1 for v in states.values() if v == "declined")}
    except Exception:  # noqa: BLE001 - no team cache is fine
        kit_logs.note()
        pass
    return out


def compute(kit, live=True):
    kit = pathlib.Path(kit)
    d = details(kit)
    counts, sources = {}, {}
    h = d["heatmap"]
    if isinstance(h, dict):
        counts.update(replies_owed=_int(h.get("owed")), replies_owed_oldest_days=_int(h.get("oldest")),
                      people_owed=_int(h.get("people")))
        sources["heatmap"] = str(h.get("as_of") or "")
    c = d["closure"]
    if isinstance(c, dict):
        cc = c.get("counts") or {}
        counts.update(actions_open=_int(cc.get("still open")) + _int(cc.get("maybe done")),
                      actions_likely_done=_int(cc.get("likely done")), actions_overdue=_int(c.get("overdue")))
        sources["closure"] = str(c.get("as_of") or "")
    r = d["radar"]
    if isinstance(r, dict):
        counts.update(platforms_at_risk=sum(1 for p in r.get("platforms") or [] if p.get("documents")),
                      documents_at_risk=_int(r.get("documents_at_risk")))
        sources["radar"] = str(r.get("generated") or "")
    t = d["timeline"]
    if isinstance(t, dict) and isinstance(t.get("checks"), dict):
        counts.update(timeline_fails=sum(_int(x.get("fail")) for x in t["checks"].values()),
                      timeline_risks=sum(_int(x.get("risk")) for x in t["checks"].values()))
        sources["timeline"] = str(t.get("as_of") or "")
    if isinstance(d["lessons"], dict):
        counts["peer_lessons_waiting"] = _int(d["lessons"]["waiting"])
        sources["lessons"] = today().isoformat()
    if live:
        q = _run_json(kit, "kit-questions", "register", "--json")
        if isinstance(q, dict) and isinstance(q.get("open"), list):
            waited = [_int(x.get("waited")) for x in q["open"] if x.get("waited") is not None]
            counts.update(questions_open=len(q["open"]), questions_oldest_days=max(waited, default=0))
            sources["questions"] = today().isoformat()
        rv = _run_json(kit, "kit-review-loop", "status", "--json")
        if isinstance(rv, list):
            ready = sum(1 for x in rv if (x.get("score") or {}).get("verdict") == "ready")
            counts.update(reviews_ready=ready, reviews_not_ready=len(rv) - ready)
            sources["reviews"] = today().isoformat()
    return {"as_of": today().isoformat(), "counts": {k: counts[k] for k in NAMES if k in counts}, "sources": sources}
