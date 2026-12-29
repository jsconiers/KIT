#!/usr/bin/env python3
"""Sync Kit's to-do list (QUEUE.md) with Outlook Tasks or Apple Reminders on macOS.

  python3 ~/Claude/Agents/kit/.install/shared/reminders_sync.py

REMINDERS_BACKEND in .install/shared/morning/config picks the device:
  outlook  (default) classic Outlook for Mac tasks, via platform/mac/reminders/
           outlook_tasks_backend.py. Stays inside Microsoft 365 and reaches your phone through
           Microsoft To Do. Outlook must be running; the sync never launches it.
  apple    Apple Reminders (the JXA below). Syncs through iCloud, so keep work items out of it.
Windows has its own entry point, platform/windows/reminders/reminders_sync_win.py (Outlook only);
both call the same sync in shared/kit_sync_core.py.

Work and personal to-dos can live in different apps: TODOS_PERSONAL and TODOS_WORK (set with
`kit-settings todos personal|work ...`) override REMINDERS_BACKEND for each side. Work to-dos are
the ones tagged [work] after the title (`todo work ...` adds one). When the two sides use
different apps, each app gets its own "Kit Inbox" and "Kit: <your name>" lists; what you add to the
work app's inbox comes in tagged [work].

- "Kit Inbox": anything you add there becomes one of your to-dos at the next sync. Start it with
  "Kit:" to give it to Kit instead (it's also listed in briefs/requests.md), "ask:" for a question
  for Kit (requests only, not a to-do), or "approve <code> ..." to approve a work list or queue
  hygiene verdicts with the day's code (see shared/kit_inbox.py; low-tier actions only).
- "Kit: <your name>": your open to-dos, with alerts at 9:00 on their due dates. Check one off on
  your phone or in Outlook and it's checked off in QUEUE.md.
A launchd job runs this every 15 minutes. The first run asks for Automation permission.

SYNC_TIMEOUT (seconds, default 120) is how long the sync waits for Reminders or Outlook to answer. A wait that runs
out is logged as the app and the step that didn't answer ("Reminders didn't answer within 120 seconds (mirroring 42
to-dos to Kit: Sam)"), never the to-dos' titles (1.8.41: the whole mirrored list went into the log with the command).
`kit-sync-doctor` groups the failures by cause and proposes the fix.
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import subprocess
import sys

HOME = pathlib.Path.home()
KIT = HOME / "Claude/Agents/kit"
LOG = KIT / ".install/logs/sync.log"
CONFIG = KIT / ".install/shared/morning/config"
MAC_REMINDERS = pathlib.Path(__file__).resolve().parent.parent / "platform/mac/reminders"
INBOX = "Kit Inbox"

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kit_sync_core as core  # noqa: E402  the sync itself, shared with Windows
from kit_sync_core import WORK_TAG, is_work, kit_inbox  # noqa: E402,F401  (kept for callers)



class _Todo:
    """The to-do command, loaded when it's first used: a program that loads this file for one of its functions doesn't need the
    command there, and used to stop on a Kit that isn't installed yet (1.9.7)."""

    def __getattr__(self, name):
        mod = core.load_todo(KIT)
        globals()["todo"] = mod
        return getattr(mod, name)


todo = _Todo()

JS_COMMON = r"""
function ensure(app, name) {
  var l = app.lists.byName(name);
  try { l.name(); return l; } catch (e) {}
  app.lists.push(app.List({name: name}));
  return app.lists.byName(name);
}
function ymd(d) {
  function p(n) { return (n < 10 ? "0" : "") + n; }
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate());
}
"""

JS_INBOX = JS_COMMON + r"""
function run(argv) {
  var app = Application("Reminders");
  var list = ensure(app, argv[0]);
  var out = [];
  list.reminders.whose({completed: false})().forEach(function (r) {
    var d = r.dueDate();
    out.push({id: r.id(), name: r.name(), due: d ? ymd(d) : null});
  });
  return JSON.stringify(out);
}
"""

# Marks inbox items done once Kit has filed them (argv: list name, JSON list of IDs); returns the IDs it marked.
JS_COMPLETE = JS_COMMON + r"""
function run(argv) {
  var app = Application("Reminders");
  var list = ensure(app, argv[0]);
  var want = {};
  JSON.parse(argv[1]).forEach(function (i) { want[i] = true; });
  var done = [];
  list.reminders.whose({completed: false})().forEach(function (r) {
    var i = r.id();
    if (want[i]) { r.completed = true; done.push(i); }
  });
  return JSON.stringify(done);
}
"""

JS_MIRROR = JS_COMMON + r"""
function run(argv) {
  var want = JSON.parse(argv[0]);
  var app = Application("Reminders");
  var list = ensure(app, argv[1]);
  var done = [], ticked = {}, have = {};
  list.reminders().forEach(function (r) {
    var n = r.name();
    if (r.completed()) { done.push({id: r.id(), name: n}); ticked[n] = true; } else { have[n] = r; }
  });
  var keep = {};
  want.forEach(function (w) {
    keep[w.title] = true;
    var due = w.due ? new Date(w.due + "T09:00:00") : null;
    var r = have[w.title];
    if (r) {
      var cur = r.dueDate();
      if (due && (!cur || cur.getTime() !== due.getTime())) { r.dueDate = due; }
    } else if (!ticked[w.title]) {
      var props = {name: w.title};
      if (due) { props.dueDate = due; }
      list.reminders.push(app.Reminder(props));
    }
  });
  Object.keys(have).forEach(function (n) { if (!keep[n]) { app.delete(have[n]); } });
  return JSON.stringify(done);
}
"""

# 1.9.11: ticked-off reminders go only once Kit has checked their to-dos off (argv: list name, JSON list of IDs). The mirror used to delete
# them first, so a sync that stopped part-way lost the tick and the to-do came back.
JS_CLEAR = JS_COMMON + r"""
function run(argv) {
  var app = Application("Reminders");
  var list = ensure(app, argv[0]);
  var want = {}, gone = [];
  JSON.parse(argv[1]).forEach(function (i) { want[i] = true; });
  list.reminders().forEach(function (r) {
    var i = r.id();
    if (want[i] && r.completed()) { gone.push(i); app.delete(r); }
  });
  return JSON.stringify(gone);
}
"""


def sync_timeout():
    """SYNC_TIMEOUT: how long to wait for the app, in seconds (30 to 1800; 120 when unset)."""
    try:
        return min(1800, max(30, int(setting("SYNC_TIMEOUT") or 120)))
    except ValueError:
        return 120


def jxa(script, *args, step="the sync"):
    """Run a JXA script in Reminders. A failure says which step and why, never the arguments (1.8.41: a timeout's
    message was the whole command, every mirrored to-do's title with it, and that went into sync.log)."""
    limit = sync_timeout()
    try:
        r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-", *args],
                           input=script, capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Reminders didn't answer within {limit} seconds ({step})") from None
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return json.loads(r.stdout.strip() or "[]")


def log(msg):
    core.log(LOG, msg)


class AppleRemindersBackend:
    """Apple Reminders through JXA: the same pull_open / complete / mirror operations as the Outlook
    backends (platform/mac/reminders, platform/windows/reminders)."""

    def pull_open(self, list_name):
        return jxa(JS_INBOX, list_name, step=f"reading {list_name}")

    def complete(self, list_name, ids):
        ids = list(ids)
        return jxa(JS_COMPLETE, list_name, json.dumps(ids), step=f"marking {len(ids)} item(s) done in {list_name}")

    def mirror(self, desired_items, list_name):
        ticked = jxa(JS_MIRROR, json.dumps(desired_items), list_name,
                     step=f"mirroring {len(desired_items)} to-do(s) to {list_name}")
        self.ticked = [t["id"] for t in ticked]
        return [t["name"] for t in ticked]

    def clear_done(self, list_name):
        """Delete the ticked-off reminders the last mirror() named, now that Kit has them."""
        ids, self.ticked = getattr(self, "ticked", []), []
        return jxa(JS_CLEAR, list_name, json.dumps(ids), step=f"clearing {len(ids)} ticked item(s) in {list_name}") if ids else []


def setting(key):
    import kit_runconfig                      # Kit's one reader of its settings (1.9.7)
    return kit_runconfig.at(CONFIG, key, "", env=False).lower() or None


def backend_name():
    return setting("REMINDERS_BACKEND") or "outlook"


def backend_names():
    """(personal, work) to-do apps."""
    base = backend_name()
    return setting("TODOS_PERSONAL") or base, setting("TODOS_WORK") or base


def make_backend(name):
    if name == "apple":
        return AppleRemindersBackend()
    if name != "outlook":
        raise RuntimeError(f"unknown REMINDERS_BACKEND {name!r} (use outlook or apple)")
    path = MAC_REMINDERS / "outlook_tasks_backend.py"
    loader = importlib.machinery.SourceFileLoader("outlook_tasks_backend", str(path))
    spec = importlib.util.spec_from_loader("outlook_tasks_backend", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    mod.TIMEOUT = sync_timeout()            # SYNC_TIMEOUT for Outlook too (1.8.41)
    return mod.OutlookTasksMacBackend()


def reconcile(backend, me, inbox_name, mirror_name, side=None):
    """The shared sync (shared/kit_sync_core.py) with this install's todo module and kit_inbox."""
    return core.reconcile(todo, backend, me, inbox_name, mirror_name, side, inbox=kit_inbox)


def bring_back():
    """A scheduled run that never began because the Mac was off (1.9.5; kit_missed). It never stops the sync."""
    if sys.platform != "darwin" and not os.environ.get("KIT_LAUNCH_DIR"):
        return
    try:
        import kit_missed
        said = kit_missed.come_back(kit_missed.pathlib.Path(os.path.expanduser(os.environ.get("KIT_DIR", "~/Claude/Agents/kit"))))
        if said:
            log(said)
    except Exception as ex:  # noqa: BLE001
        log(f"missed runs weren't looked at: {ex}")


def main():
    bring_back()
    me = todo.owner()
    personal, work = backend_names()
    if personal == work:
        plan = [(personal, None)]
    else:
        plan = [(personal, "personal"), (work, "work")]
    changed, failed = [], []
    for name, side in plan:
        try:   # one app being unavailable (Outlook closed, say) must not stop the other
            got = reconcile(make_backend(name), me, INBOX, f"Kit: {me}", side)
            changed += [f"{side}: {c}" if side else c for c in got]
        except Exception as ex:  # noqa: BLE001
            failed.append(f"{side or 'sync'} ({name}): {ex}")
    if changed:
        log("; ".join(changed))
    for f in failed:
        log(f"sync failed: {f}")
    print("\n".join(changed) or "in sync")
    if not failed:
        core.mark_ok(LOG)
    if failed:
        print("\n".join("sync failed: " + f for f in failed), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as ex:  # noqa: BLE001
        log(f"sync failed: {ex}")
        print(f"sync failed: {ex}", file=sys.stderr)
        sys.exit(1)
