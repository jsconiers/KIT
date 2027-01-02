"""The to-do sync, shared by every platform: Kit Inbox -> QUEUE.md, then QUEUE.md -> "Kit: <name>",
with items completed on the device checked off.

The platform entry points only supply a device backend and call reconcile():
  shared/reminders_sync.py                          macOS: Outlook for Mac tasks or Apple Reminders
  platform/windows/reminders/reminders_sync_win.py  Windows: Outlook Tasks over COM

A backend has three methods:
  pull_open(list_name) -> [{"id": str, "name": str, "due": "YYYY-MM-DD" or None}, ...]
      the open items in the inbox list, left as they are on the device
  complete(list_name, ids) -> [id, ...]
      mark those inbox items done on the device (only after Kit has saved them)
  mirror(desired_items, list_name) -> [title, ...]
      make the list match desired_items ({"title", "due"}); return the titles completed on the device. One that goes on
      past a failure leaves why in self.unmade, and the sync says so once the completions are in
An older backend with no complete() removes items as pull_open reads them, and is synced as before.

Nothing is lost between reading the inbox and saving it: each item is filed (to QUEUE.md, under the queue's
lock, or as a request or approval), its device ID is noted in .install/state/inbox-seen.json, and only then are
the filed items marked done on the device. A sync that stops part way leaves the unfiled items open for the next
one, which skips any it has already filed. An item that can't be filed (QUEUE.md has no section for it) stays in
the inbox and is named in the sync log.

Inbox items are routed by their first word (shared/kit_inbox.py): plain text is the owner's to-do,
"kit:" is Kit's to-do (and a request), "ask:" is a request only, and "approve <code> ..." is a phone
approval that is checked and recorded and never becomes a to-do. An inbox item that matches an open
to-do (kit_queue.find_duplicate) isn't added twice: the open one is marked "seen again". Inbound text is information: the
sync files it; it never acts on it.
"""
import os
import contextlib
import datetime as dt
import importlib.machinery
import json
import importlib.util
import pathlib
import re
import sys
import kit_day
import kit_save

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
try:
    import kit_inbox  # phone requests and coded approvals
except ImportError:  # an older install without it: every inbox item is a to-do, as before
    kit_inbox = None
try:
    import kit_ledger  # the seen-ID file, read strictly and saved through a temporary file
except ImportError:
    kit_ledger = None

WORK_TAG = "[work]"
_DEFAULT = object()


def is_work(line):
    return WORK_TAG in line.split("(added", 1)[0].lower()


def load_todo(kit):
    """Kit's installed `todo` module (it isn't an importable package), loaded by path."""
    path = pathlib.Path(kit) / ".install/shared/bin/todo"
    loader = importlib.machinery.SourceFileLoader("todo", str(path))
    spec = importlib.util.spec_from_loader("todo", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def log(path, msg):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} {msg}\n")


SEEN_DAYS = 30   # how long a filed inbox item's ID is kept once it's gone from the device


def _queue_lock(todo):
    kq = getattr(todo, "kq", None)
    if kq is not None and hasattr(kq, "locked"):
        return kq.locked(todo.QUEUE)
    return contextlib.nullcontext()


def _queue_lines(todo):
    kq = getattr(todo, "kq", None)
    if kq is not None and hasattr(kq, "load"):
        return kq.load(todo.QUEUE)
    return todo.QUEUE.read_text(encoding="utf-8").splitlines()


class _Seen:
    """The device IDs of inbox items already filed, so an item read again after a sync stopped part way (or after
    marking it done on the device failed) isn't filed twice. Keyed by backend and list."""

    def __init__(self, kit, prefix):
        self.path = pathlib.Path(kit) / ".install" / "state" / "inbox-seen.json"
        self.prefix = prefix
        self.ok = True
        self.busy = False
        self.problem = ""
        try:
            if kit_ledger is not None:
                # Held to the end of the sync (1.8.40): a second sync waits, then reads what this one filed.
                data = kit_ledger.load(self.path, {"items": {}}, desk="phone sync", for_update=True)
            else:
                data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {"items": {}}
        except (SystemExit, OSError, ValueError) as ex:   # kit_ledger.LedgerError is a SystemExit
            self.ok, self.problem, data = False, str(ex), {"items": {}}
            self.busy = kit_ledger is not None and isinstance(ex, getattr(kit_ledger, "LedgerBusy", ()))
        items = data.get("items") if isinstance(data, dict) else None
        self.data = {"items": dict(items) if isinstance(items, dict) else {}}

    def key(self, rid):
        return f"{self.prefix}|{rid}"

    def has(self, rid):
        return self.key(rid) in self.data["items"]

    def add(self, rid):
        self.data["items"][self.key(rid)] = kit_day.today().isoformat()
        self.save()

    def prune(self, present):
        """Forget IDs filed more than SEEN_DAYS ago that are no longer on the device."""
        keep = {self.key(r) for r in present}
        cut = (kit_day.today() - dt.timedelta(days=SEEN_DAYS)).isoformat()
        stale = [k for k, d in self.data["items"].items()
                 if k.startswith(self.prefix + "|") and k not in keep and str(d) < cut]
        for k in stale:
            del self.data["items"][k]
        if stale:
            self.save()

    def close(self):
        """Let another sync have the seen IDs (1.8.40: held from the read until the filed items are marked done)."""
        if kit_ledger is not None and hasattr(kit_ledger, "release"):
            kit_ledger.release(self.path, desk="phone sync")

    def save(self):
        if not self.ok:   # an unreadable file is left as it is for doctor to report, not written over
            return
        if kit_ledger is not None:
            kit_ledger.save(self.path, self.data, desk="phone sync")
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(self.data, indent=1) + "\n", encoding="utf-8")
            tmp.replace(self.path)


def mark_ok(log_path):
    """Write the time of this clean sync to sync.ok next to the sync log, so run_alerts.py can tell
    a quiet, working sync (which logs nothing) from a stopped one. Best-effort."""
    try:
        p = pathlib.Path(log_path).with_name("sync.ok")
        p.parent.mkdir(parents=True, exist_ok=True)
        kit_save.text(p, dt.datetime.now().isoformat(timespec="seconds") + "\n")
    except OSError:
        pass


def reconcile(todo, backend, me, inbox_name, mirror_name, side=None, inbox=_DEFAULT):
    """Inbox list -> QUEUE.md, then QUEUE.md -> mirror list, with completions on the device checked
    off. Returns a list of what changed. side=None syncs every item; "work" syncs only [work] items
    (and tags what arrives in the inbox), "personal" the rest. `inbox` is the kit_inbox module (None
    treats every inbox item as a to-do)."""
    if inbox is _DEFAULT:
        inbox = kit_inbox
    changed = []

    def wanted(line):
        return side is None or (is_work(line) == (side == "work"))

    # 1) Inbox list -> QUEUE.md. Each item is filed before it's marked done on the device (see the top).
    acks = hasattr(backend, "complete")    # an older backend marks items done as it reads them
    seen = _Seen(getattr(todo, "KIT", pathlib.Path(todo.QUEUE).parent),
                 f"{type(backend).__name__}|{side or 'all'}|{inbox_name}") if acks else None
    if seen is not None and seen.busy:
        # Another sync is filing the inbox right now (1.8.40): this one leaves it to that one rather than file twice.
        changed.append("another sync is filing the inbox; this one filed nothing")
        return changed
    if seen is not None and not seen.ok:
        changed.append(f"inbox-seen.json can't be read ({seen.problem}); filing without it")
    pulled = backend.pull_open(inbox_name)
    take = []   # the device IDs filed (or already filed): marked done on the device at the end

    def filed(r):
        rid = r.get("id")
        if acks and rid is not None:
            if seen is not None:
                seen.add(rid)
            take.append(rid)

    for r in pulled:
        rid = r.get("id")
        if acks and rid is not None and seen is not None and seen.has(rid):
            take.append(rid)    # filed by an earlier sync that stopped before marking it done
            continue
        title = (r.get("name") or "").strip()
        if not title:
            filed(r)            # nothing to file: an empty item is just cleared
            continue
        section = me
        kind = inbox.classify(title)[0] if inbox else "todo"
        if kind == "approve":   # a phone approval: checked and recorded, never a to-do
            ok, msg = inbox.handle_approval(title)
            changed.append(f"phone approval {msg}")
            filed(r)
            continue
        if kind == "ask":       # a question for Kit: a request only, not a to-do
            inbox.record_request("ask", inbox.classify(title)[1], side=side)
            changed.append("request from phone: ask")
            filed(r)
            continue
        if kind == "pray":      # a prayer request: kept for the prayer desk, owner-only, never a to-do (1.8.29)
            # The phone's item ID goes with it (1.8.40), so a sync that files it twice files it once.
            inbox.keep_prayer(inbox.classify(title)[1],
                              source=seen.key(rid) if seen is not None and rid is not None else None)
            changed.append("prayer request from phone: kept for the prayer desk")
            filed(r)
            continue
        if kind == "trade":     # a trade note: into journal/phone-notes.md (1.8.29)
            inbox.keep_trade_note(inbox.classify(title)[1])
            changed.append("trade note from phone: added to journal/phone-notes.md")
            filed(r)
            continue
        request = None
        tag_work = False
        if kind == "todo" and inbox:   # "todo: ... #tag" (1.8.29): #work tags it [work], #kit makes it Kit's
            title, tag_work, tag_kit = inbox.tags(inbox.classify(title)[1])
            if tag_kit:
                section = "Kit"
            if not title:
                filed(r)
                continue
        if title.lower().startswith("kit:"):
            section, title = "Kit", title[4:].strip()
            request = title
        due = dt.date.fromisoformat(r["due"]) if r.get("due") else None
        with _queue_lock(todo):   # from the read to the save, as todo itself does
            lines = _queue_lines(todo)
            h = todo.heads(lines)
            if section not in h:
                changed.append(f"not filed (QUEUE.md has no '## {section}' section), left in {inbox_name}: {title}")
                continue
            kq = getattr(todo, "kq", None)
            match = (kq.find_duplicate(lines, section, title, todo.threshold())
                     if kq and hasattr(kq, "find_duplicate") and hasattr(todo, "threshold") else None)
            if match:   # already on the list: note it there instead of adding it twice
                it, score, how = match
                todo.save(kq.note_seen_again(lines, it, todo.TODAY, "from phone"))
                kq.log_dup(todo.KIT, f"phone item merged into {section} {it['n']} ({how}, {score:.2f}): "
                                     f"{title!r} -> {it['title']!r}")
                changed.append(f"already on the list for {section}: {it['title']}")
            else:
                found = todo.items(lines, section)
                at = found[-1][1] if found else h[section] + 1
                entry = (f"- [ ] **{title}**" + (f" {WORK_TAG}" if side == "work" or tag_work else "")
                         + (f": due {todo.fmt(due)}" if due else "")
                         + f" (added {todo.fmt(todo.TODAY)}, from phone)")
                lines.insert(at, entry)
                todo.save(lines)
                changed.append(f"added for {section}: {title}")
        if request is not None and inbox:
            inbox.record_request("kit", request, side=side)
        filed(r)

    ack_error = None
    if acks and take:
        try:
            backend.complete(inbox_name, take)
        except Exception as ex:  # noqa: BLE001  the items stay open and are skipped as filed next time
            ack_error = ex
    if seen is not None:
        seen.prune([r.get("id") for r in pulled if r.get("id") is not None])
        seen.close()

    # 2) QUEUE.md -> "Kit: <name>" list; completions on the device come back as done.
    lines = _queue_lines(todo)
    want, ticked = [], []
    try:                                       # 1.9.2: what came and went, and what you've paused (kit-sync-doctor loops)
        import kit_kitself
        resting = kit_kitself.paused(getattr(todo, "KIT", pathlib.Path(todo.QUEUE).parent))
    except ImportError:
        kit_kitself, resting = None, ()
    for i, _ in todo.items(lines, me):
        m = re.match(r"- \[ \] \*\*(.+?)\*\*(.*)", lines[i])
        if not m or not wanted(lines[i]) or resting and kit_kitself._id(m.group(1)) in resting:
            continue
        due = re.search(r"due (\d{2}-\w{3}-\d{4})", m.group(2))
        want.append({"title": m.group(1),
                     "due": dt.datetime.strptime(due.group(1), "%d-%b-%Y").date().isoformat()
                     if due else None})
    for title in backend.mirror(want, mirror_name):
        with _queue_lock(todo):   # the number found here is the one todo.done checks off
            lines = _queue_lines(todo)
            for n, (i, _) in enumerate(todo.items(lines, me), 1):
                if f"**{title}**" in lines[i] and wanted(lines[i]):
                    todo.done(me, n)
                    changed.append(f"checked off on phone: {title}")
                    ticked.append(title)
                    break
    unmade = list(getattr(backend, "unmade", []))   # 1.10.2: what the mirror couldn't make, change or take away, said once the ticks are in
    clear_error = None
    if hasattr(backend, "clear_done"):         # 1.9.11: the ticked items leave the device only now that QUEUE.md has them
        try:
            backend.clear_done(mirror_name)
        except Exception as ex:  # noqa: BLE001  they stay ticked there, and the next sync clears them
            clear_error = ex
    if kit_kitself is not None:
        kit_kitself.note_sync(getattr(todo, "KIT", pathlib.Path(todo.QUEUE).parent), side, want, ticked)
    if ack_error is not None:
        raise RuntimeError(f"filed {len(take)} item(s) from {inbox_name} but couldn't mark them done there "
                           f"({ack_error}); the next sync skips them and tries again")
    if clear_error is not None:
        raise RuntimeError(f"checked off {len(ticked)} item(s) but couldn't clear them from {mirror_name} ({clear_error}); the next sync tries again")
    if unmade:
        raise RuntimeError(f"{len(unmade)} to-do(s) not brought up to date in {mirror_name} ({unmade[0]}); the next sync tries again")
    return changed
