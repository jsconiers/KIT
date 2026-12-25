#!/usr/bin/env python3
"""The phone inbox is filed before it's marked done on the device (shared/kit_sync_core.py, and the Apple
Reminders, Outlook for Mac, and Outlook for Windows backends).

A two-item intake is stopped after each step: after the first item is filed, after both are filed but before
they're marked done on the device, and after a failed mark-done. Each time nothing is lost and nothing is filed
twice. Also: an item with no section to go to stays on the device and is named; an unreadable seen-ID file is
left alone and the sync goes on; an older backend with no complete() syncs as before; and each real backend
reads without completing. Everything runs in a throwaway Kit.
"""
import datetime as dt
import importlib.util
import json
import os
import pathlib
import shutil
import sys
import tempfile

import kitbase

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
SHARED = REPO / "shared"
PASS = FAIL = 0


def ok(cond, name, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {detail}" if detail else ""))


QUEUE0 = ("# Queue\n\n## Alex\n\n- [ ] **Existing item** (added 01-Oct-2026)\n\n"
          "## Kit\n\n- [ ] **Kit thing** (added 01-Oct-2026)\n\n## Waiting on others\n\n## Done\n")


class Stop(Exception):
    pass


class Crash(BaseException):
    """The process dying part way (nothing in the sync catches it)."""


class Device:
    """A to-do app: inbox items with IDs that stay open until complete() marks them done."""

    def __init__(self, names, fail_complete=False):
        self.items = [{"id": f"x-dev://{n}", "name": name, "due": None, "done": False}
                      for n, name in enumerate(names, 1)]
        self.fail_complete = fail_complete
        self.completed_calls = []

    def pull_open(self, list_name):
        return [{"id": i["id"], "name": i["name"], "due": i["due"]} for i in self.items if not i["done"]]

    def complete(self, list_name, ids):
        self.completed_calls.append(list(ids))
        if self.fail_complete:
            raise RuntimeError("the app went away")
        for i in self.items:
            if i["id"] in ids:
                i["done"] = True
        return list(ids)

    def mirror(self, want, list_name):
        return []

    def open_names(self):
        return [i["name"] for i in self.items if not i["done"]]


class OldDevice:
    """A backend from before complete(): pull_open removes what it hands back."""

    def __init__(self, names):
        self.inbox = [{"name": n, "due": None} for n in names]

    def pull_open(self, list_name):
        out, self.inbox = self.inbox, []
        return out

    def mirror(self, want, list_name):
        return []


def load(name, path):
    from importlib.machinery import SourceFileLoader
    loader = SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    home = tmp / "home"
    kit = home / "Claude/Agents/kit"
    (kit / "briefs").mkdir(parents=True)
    (kit / ".install/shared/bin").mkdir(parents=True)
    shutil.copy(SHARED / "bin/todo", kit / ".install/shared/bin/todo")
    shutil.copy(SHARED / "kit_queue.py", kit / ".install/shared/kit_queue.py")
    kitbase.base(kit / ".install/shared")
    (kit / ".install/shared/morning").mkdir(parents=True)
    (kit / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
    os.environ["KIT_DIR"] = str(kit)
    os.environ["HOME"] = str(home)
    sys.path.insert(0, str(SHARED))
    import kit_inbox as ki
    import kit_sync_core as core
    todo = core.load_todo(kit)
    queue = kit / "QUEUE.md"
    seen_file = kit / ".install/state/inbox-seen.json"
    requests = kit / "briefs/requests.md"

    def reset():
        queue.write_text(QUEUE0)
        seen_file.unlink(missing_ok=True)
        requests.unlink(missing_ok=True)

    def sync(dev):
        return core.reconcile(todo, dev, "Alex", "Kit Inbox", "Kit: Alex", None, inbox=ki)

    real_save = todo.save

    def stop_after(n):
        calls = {"n": 0}

        def save(lines):
            if calls["n"] >= n:
                raise Stop("stopped")
            calls["n"] += 1
            real_save(lines)
        return save

    # ---- 1. Stopped after the first item is filed
    reset()
    dev = Device(["Pick up the badge", "kit: draft the agenda"])
    todo.save = stop_after(1)
    try:
        sync(dev)
        ok(False, "the stop happened")
    except Stop:
        pass
    todo.save = real_save
    q = queue.read_text()
    ok(q.count("**Pick up the badge**") == 1 and "draft the agenda" not in q,
       "stopped after one: the first item is filed, the second isn't")
    ok(dev.open_names() == ["Pick up the badge", "kit: draft the agenda"],
       "stopped after one: neither item is marked done on the device yet", str(dev.open_names()))
    ok(not dev.completed_calls, "stopped after one: complete() wasn't reached")
    seen = json.loads(seen_file.read_text())["items"] if seen_file.exists() else {}
    ok(len(seen) == 1 and any(k.endswith("|x-dev://1") for k in seen), "stopped after one: the first ID is noted",
       str(seen))
    changed = sync(dev)
    q = queue.read_text()
    ok(q.count("**Pick up the badge**") == 1, "rerun: the first item isn't filed twice", q)
    ok("seen again" not in q, "rerun: and isn't marked seen again")
    ok(q.split("## Kit", 1)[1].count("**draft the agenda**") == 1, "rerun: the second item is filed for Kit")
    ok(requests.exists() and requests.read_text().count("draft the agenda") == 1,
       "rerun: its request is recorded once")
    ok(dev.open_names() == [], "rerun: both are marked done on the device", str(dev.open_names()))
    ok(changed == ["added for Kit: draft the agenda"], "rerun: only the new item is reported", str(changed))

    # ---- 2. Stopped after both are filed, before the device is told
    reset()
    dev = Device(["Pick up the badge", "Call the vendor"], fail_complete=True)
    try:
        sync(dev)
        ok(False, "a failed mark-done is reported")
    except RuntimeError as ex:
        ok("couldn't mark them done" in str(ex) and "tries again" in str(ex), "a failed mark-done is reported", str(ex))
    q = queue.read_text()
    ok(q.count("**Pick up the badge**") == 1 and q.count("**Call the vendor**") == 1,
       "failed mark-done: both items are filed")
    ok(dev.open_names() == ["Pick up the badge", "Call the vendor"], "failed mark-done: both stay open on the device")
    dev.fail_complete = False
    changed = sync(dev)
    q = queue.read_text()
    ok(q.count("**Pick up the badge**") == 1 and q.count("**Call the vendor**") == 1 and "seen again" not in q,
       "rerun: nothing filed twice")
    ok(dev.open_names() == [] and dev.completed_calls[-1] == ["x-dev://1", "x-dev://2"],
       "rerun: both are marked done on the device", str(dev.completed_calls))
    ok(changed == [], "rerun: nothing new to report", str(changed))

    # ---- 3. Stopped between filing and the device: a crash, not an error
    reset()
    dev = Device(["Pick up the badge"])
    real_complete = dev.complete

    def crash(list_name, ids):
        raise Crash("power cut")
    dev.complete = crash
    try:
        sync(dev)
    except Crash:
        pass
    dev.complete = real_complete
    sync(dev)
    ok(queue.read_text().count("**Pick up the badge**") == 1 and dev.open_names() == [],
       "a crash before the device is told: filed once, then marked done")

    # ---- 4. No section to file it in: it stays on the device and is named
    queue.write_text("# Queue\n\n## Alex\n\n## Done\n")
    seen_file.unlink(missing_ok=True)
    requests.unlink(missing_ok=True)
    dev = Device(["kit: tidy the register", "Water the plants"])
    changed = sync(dev)
    ok(dev.open_names() == ["kit: tidy the register"], "no Kit section: that item stays in the inbox",
       str(dev.open_names()))
    ok(any("not filed" in c and "## Kit" in c and "tidy the register" in c for c in changed),
       "no Kit section: the sync names it", str(changed))
    ok(not requests.exists(), "no Kit section: no request is recorded for an item that wasn't filed")
    ok("**Water the plants**" in queue.read_text(), "no Kit section: the other item is filed")

    # ---- 5. An unreadable seen-ID file is left alone, and the sync goes on
    reset()
    seen_file.parent.mkdir(parents=True, exist_ok=True)
    seen_file.write_text("{not json")
    dev = Device(["Pick up the badge"])
    changed = sync(dev)
    ok(any("inbox-seen.json can't be read" in c for c in changed), "unreadable seen file: the sync says so",
       str(changed))
    ok(seen_file.read_text() == "{not json", "unreadable seen file: left as it is for doctor")
    ok(queue.read_text().count("**Pick up the badge**") == 1 and dev.open_names() == [],
       "unreadable seen file: the item is still filed and marked done")
    problems = kit / ".install/logs/ledger-problems.json"
    ok(problems.exists() and "inbox-seen.json" in problems.read_text(), "unreadable seen file: noted for doctor")

    # ---- 6. Old IDs are forgotten once they're gone from the device
    reset()
    seen_file.parent.mkdir(parents=True, exist_ok=True)
    prefix = "Device|all|Kit Inbox"
    old = (dt.date.today() - dt.timedelta(days=core.SEEN_DAYS + 5)).isoformat()
    seen_file.write_text(json.dumps({"items": {f"{prefix}|x-dev://9": old, f"{prefix}|x-dev://1": old,
                                               "Other|all|Kit Inbox|x-dev://7": old}}))
    dev = Device(["Pick up the badge"])        # x-dev://1 is still on the device (open)
    sync(dev)
    items = json.loads(seen_file.read_text())["items"] if seen_file.exists() else {}
    ok(f"{prefix}|x-dev://9" not in items, "an old ID no longer on the device is forgotten")
    ok(f"{prefix}|x-dev://1" in items, "an ID still on the device is kept")
    ok("Other|all|Kit Inbox|x-dev://7" in items, "another backend's IDs are left alone")
    ok("**Pick up the badge**" not in queue.read_text(), "an item whose ID was already filed isn't filed again")

    # ---- 7. A backend with no complete() syncs as before
    reset()
    dev = OldDevice(["Pick up the badge", "kit: draft the agenda"])
    sync(dev)
    q = queue.read_text()
    ok("**Pick up the badge**" in q and "**draft the agenda**" in q and not seen_file.exists(),
       "an older backend: items filed as before, no seen file")

    # ---- 8. The real backends read without completing
    import reminders_sync as rs
    ok("r.completed = true" not in rs.JS_INBOX and "id: r.id()" in rs.JS_INBOX,
       "Apple Reminders: the inbox read takes IDs and completes nothing")
    ok("r.completed = true" in rs.JS_COMPLETE and hasattr(rs.AppleRemindersBackend, "complete"),
       "Apple Reminders: complete() marks only the IDs it's given")
    calls = []
    mac = load("outlook_tasks_backend_mac", REPO / "platform/mac/reminders/outlook_tasks_backend.py")

    def fake_osa(script, *args):
        calls.append((script, args))
        if script is mac.AS_LIST:
            return (f"11{mac.US}Pick up the badge{mac.US}0{mac.US}2026-12-20{mac.RS}"
                    f"12{mac.US}Done already{mac.US}1{mac.US}{mac.RS}")
        return "ok"
    mac._osa = fake_osa
    b = mac.OutlookTasksMacBackend()
    got = b.pull_open("Kit Inbox")
    ok(got == [{"id": 11, "name": "Pick up the badge", "due": "2026-12-20"}],
       "Outlook for Mac: pull_open returns the open task with its ID", str(got))
    ok(all(c[0] is mac.AS_LIST for c in calls), "Outlook for Mac: pull_open changes nothing")
    calls.clear()
    b.complete("Kit Inbox", [11])
    ok([(c[1][1], c[1][2]) for c in calls if c[0] is mac.AS_UPDATE] == [(11, "complete")],
       "Outlook for Mac: complete() marks that task complete", str(calls))
    win_src = (REPO / "platform/windows/reminders/outlook_tasks_backend.py").read_text()
    pull = win_src.split("def pull_open", 1)[1].split("def complete", 1)[0]
    ok("item.Complete = True" not in pull and '"id": item.EntryID' in pull,
       "Outlook for Windows: pull_open takes EntryIDs and completes nothing")

    # ---- 9. 1.8.40 (N05): a prayer line carries the phone item's own ID, the same each time it's filed, so the
    # prayer desk files it once; and a second sync while one is filing leaves the inbox to that one.
    reset()
    prayer = kit / ".install/inbox/prayer.jsonl"
    prayer.unlink(missing_ok=True)
    dev = Device(["pray: Ann Example (VOH): her surgery Tuesday"])
    sync(dev)
    first = [json.loads(x) for x in prayer.read_text().splitlines()]
    seen_file.unlink()
    dev.items[0]["done"] = False                     # the sync stopped before the phone heard it was filed
    sync(dev)
    both = [json.loads(x) for x in prayer.read_text().splitlines()]
    ok(len(both) == 2 and both[0]["id"] == both[1]["id"] and both[0]["id"].startswith("p-")
       and "x-dev" not in both[0]["id"], "a prayer line filed twice carries the same ID (from the phone's item)",
       str([b.get("id") for b in both]))
    ki.keep_prayer("Bo Example: a job", kit=kit)
    ok(json.loads(prayer.read_text().splitlines()[-1])["id"] != first[0]["id"],
       "a line with no phone item gets its own ID")
    import subprocess
    import time
    reset()
    holder = subprocess.Popen([sys.executable, "-c", (
        "import sys, time, pathlib; sys.path.insert(0, sys.argv[1]); import kit_ledger as kl; "
        "kl.load(pathlib.Path(sys.argv[2]), {}, desk='phone sync', for_update=True); "
        "pathlib.Path(sys.argv[3]).write_text('held'); time.sleep(3)"),
        str(SHARED), str(seen_file), str(tmp / "held")], env=dict(os.environ))
    for _ in range(200):
        if (tmp / "held").exists():
            break
        time.sleep(0.02)
    reset_q = queue.read_text()
    os.environ["KIT_LEDGER_WAIT"] = "0.5"
    dev = Device(["Pick up the badge"])
    changed = sync(dev)
    os.environ.pop("KIT_LEDGER_WAIT")
    holder.wait(timeout=30)
    ok(any("another sync is filing the inbox" in c for c in changed) and dev.open_names() == ["Pick up the badge"]
       and queue.read_text() == reset_q, "a second sync while one is filing files nothing and leaves the item open",
       str(changed))
    changed = sync(dev)
    ok(dev.open_names() == [] and queue.read_text().count("**Pick up the badge**") == 1,
       "and once the first is done, the next sync files it once", f"{dev.open_names()} {changed}")

    shutil.rmtree(tmp)
    # 1.8.40 (N10): a prayer request waiting for its desk never goes into Kit's own history.
    import subprocess
    if shutil.which("git"):
        subprocess.run(["git", "init", "-q", str(kit)], check=True)
        ki.keep_prayer("Jane Q. Example, VOH: pray for her surgery", kit=kit)
        subprocess.run(["git", "-C", str(kit), "add", "-A"], check=True)
        listed = subprocess.run(["git", "-C", str(kit), "ls-files"], capture_output=True, text=True).stdout
        ok("inbox/prayer.jsonl" not in listed and (kit / ".install/inbox/prayer.jsonl").is_file()
           and (kit / ".install/inbox/.gitignore").is_file() and "Jane" not in listed,
           "a prayer request waiting in the inbox stays out of a Git snapshot of the Kit folder", listed[-400:])
    else:
        print("skip  git isn't here: the history check")
    print(f"\ninbox intake tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
