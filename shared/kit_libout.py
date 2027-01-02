"""kit_libout: finished work on its way out: the outbox, the output folder (Kit Output), the phone mirror, and copies made to be texted (1.9.13; moved
out of kit-library). A delivery waits whole in .install/library/outbox, a folder with its files and a manifest, until it has arrived; a file already in
the output folder is never written over unless the delivery says --replace.
"""
import datetime as dt
import filecmp
import functools
import json
import os
import pathlib
import re
import shutil
import sqlite3
import sys
import time
import uuid

import kit_day
import kit_libbase as base
import kit_libcatalog as catalog
import kit_libconf as conf
import kit_libword as word
import kit_lock
import kit_logs
import kit_save
from kit_args import flag
from kit_libtext import NeedsApp

DELIVERED = base.STATE / "delivered.log"
NO_MIRROR = conf.NO_MIRROR
SEND = base.OUTBOX.parent / "send"                 # copies made for "kit send" (cleared after a day)
MAX_SEND = 30 * 1024 * 1024
MAKING = "making-lock"                        # in a delivery's own folder: locked while its files are still being put there
RECORD = ".arrived.json"                       # in a delivery's own folder: which of its files are in their place


def mirror_refusal(cfg):
    """Why the phone mirror (output.mirror) may not be used at all, or None: the organization's sharing
    policy (memory/context/sharing-policy.json, read the way kit-team and kit doctor read it) blocks it."""
    root = mirror_root(cfg)
    if not root:
        return None
    try:
        import kit_transport as kt
    except ImportError:
        if (base.KIT / "memory/context/sharing-policy.json").exists():
            return "the sharing policy can't be checked (kit_transport.py is missing), so nothing is mirrored"
        return None
    target = type("Mirror", (), {"kind": "folder", "layout": "shared", "root": str(root)})()
    why = kt.root_verdict(target, kt.load_policy(base.KIT))
    return f"the phone mirror isn't allowed: {why}" if why else None


SAFE_PART = re.compile(r"^(?!\.{1,2}$)[^/\\:\x00]{1,200}$")


def check_part(p):
    if not SAFE_PART.match(p or ""):
        raise base.Fail(f"not a usable file or folder name: {p!r}")
    return p


def kind_folder(cfg, kind):
    kinds = cfg["output"]["kinds"]
    if kind in kinds:
        return kinds[kind]
    for k, v in kinds.items():
        if v.lower() == (kind or "").lower():
            return v
    raise base.Fail(f"no output kind {kind!r}; the kinds are: {', '.join(kinds)}")


def free_name(path):
    if not path.exists():
        return path
    stem, ext = path.stem, path.suffix
    n = 2
    while True:
        p = path.with_name(f"{stem} ({n}){ext}")
        if not p.exists():
            return p
        n += 1


def publish(part, dest, replace=False):
    """PART becomes DEST in one step, and never over a file that's there unless REPLACE: False when the name is taken."""
    if replace:
        if dest.exists():
            shutil.copymode(dest, part)
        os.replace(part, dest)
        return True
    try:
        if os.name == "nt":
            os.rename(part, dest)                             # Windows refuses a name that's taken
            return True
        try:
            os.link(part, dest)
        except FileExistsError:
            return False
        except OSError:                                       # a disk without links (a share, a memory card): the name is taken first, then filled
            os.close(os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            try:
                os.replace(part, dest)
            except BaseException:
                if part.exists():                             # it wasn't filled, so the name is given back (1.10)
                    dest.unlink()
                raise
            return True
    except FileExistsError:
        return False
    part.unlink()
    return True


def same(dest, src):
    """Whether DEST holds what SRC does, byte for byte."""
    return dest.is_file() and filecmp.cmp(str(dest), str(src), shallow=False)


def place(job, n, e, m, dest_dir, record, keep):
    """One file of a delivery into the output folder, whole or not at all (1.9.13). What's about to happen is kept in the delivery's own folder first
    (RECORD, KEEP), so a stop between any two steps is taken up where it was, and the file arrives once. A file counts as arrived only when what's
    there is what was sent (1.10): an older file of that name was taken for it. Returns where it is."""
    src, had = job / check_part(e["file"]), record.get(str(n))
    part = dest_dir / f".{job.name}-{n}.part"                 # hidden, so neither the catalog nor the phone copy sees it
    if had and "log_at" in had:                               # it arrived, and what became of it since is yours
        return pathlib.Path(had["dest"])
    if not src.is_file():
        raise base.Fail(f"Kit's copy of it ({src.name}) is gone from the outbox")
    if had:
        dest = pathlib.Path(had["dest"])
        old = dest.with_name(part.name)                       # in the folder it was meant for then, which may not be the one set now
        there = same(dest, src) or (dest.exists() and old.exists() and os.path.samefile(old, dest))
        if not there and not m.get("replace") and dest.is_file() and not dest.stat().st_size:
            dest.unlink()                                     # the name was taken and never filled: a disk without links (publish)
        if old.exists() and (there or old != part):
            old.unlink()
        if there:
            return dest
    copied = False
    while True:
        dest = dest_dir / check_part(e["as"])
        if dest.exists() and not m.get("replace"):
            dest = free_name(dest)
        if m.get("no_mirror"):          # recorded before the copy, so no mirror run can race it
            base.STATE.mkdir(parents=True, exist_ok=True)
            with open(NO_MIRROR, "a", encoding="utf-8") as f:
                f.write(f"{dest.resolve()}\n")
        record[str(n)] = {"dest": str(dest)}
        keep()                                                # before the working copy too, so one left in a folder can be found again (1.10)
        if not copied:
            shutil.copyfile(src, part)
            if not same(part, src):
                raise base.Fail(f"the copy in {base.tilde(dest_dir)} isn't what was sent")
            copied = True
        if publish(part, dest, m.get("replace")):
            return dest


def told(kind, dest, had, keep):
    """The delivery's line in delivered.log, as it happens, and once: where the log ended is kept first."""
    line = f"\t{kind}\t{dest}"
    if "log_at" in had:
        if DELIVERED.exists() and any(ln.endswith(line) for ln in DELIVERED.read_bytes()[had["log_at"]:].decode("utf-8", "replace").splitlines()):
            return
    else:
        had["log_at"] = DELIVERED.stat().st_size if DELIVERED.exists() else 0
        keep()
    with open(DELIVERED, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M}{line}\n")


def flush(cfg, done=None, failed=None):
    """Move every waiting delivery from the outbox into the output folder; catalog what arrived. DONE, a list, is added to as each delivery
    arrives, so a later one's trouble doesn't hide it. FAILED gets (what, why) for each that didn't, but for one macOS refused (NeedsApp) (1.10)."""
    done, failed = [] if done is None else done, [] if failed is None else failed
    root = conf.output_root(cfg)
    try:
        root.mkdir(parents=True, exist_ok=True)
        os.listdir(root)
    except PermissionError:
        raise NeedsApp(str(root))
    if not base.OUTBOX.exists() or not any(p.is_dir() for p in base.OUTBOX.iterdir()):
        return done
    try:
        with kit_lock.held(base.STATE / "flush.lock", what="the library's deliveries"):       # two at once would each deliver it
            _flush(cfg, root, done, failed)
    except kit_lock.Busy as e:
        raise base.Fail(str(e))
    return done


def not_sent(job, m, arrived, e):
    """(what, why) for a delivery that failed: the files that haven't arrived, by the names they'd have had, or the delivery's when its list can't say."""
    try:
        what = ", ".join(str(f["as"]) for f in m["files"][arrived:])
    except (KeyError, TypeError):
        what = ""
    if isinstance(e, OSError) and e.strerror:
        why = e.strerror + (f": {base.tilde(e.filename)}" if e.filename else "")
    else:
        why = str(e) if isinstance(e, base.Fail) else f"its list, {job.name}/manifest.json, can't be read"
    return what or job.name, why


def _flush(cfg, root, done, failed):
    refused = trouble = None
    for job in sorted(p for p in base.OUTBOX.iterdir() if p.is_dir()):
        mf = job / "manifest.json"
        if not mf.exists():
            if time.time() - job.stat().st_mtime > 3600 and not kit_lock.busy(job / MAKING):       # one still being written has it locked (1.10.2)
                shutil.rmtree(job, ignore_errors=True)       # a delivery that never finished writing, or one that arrived and wasn't cleared
            continue
        arrived, m = [], None
        try:
            m = json.loads(mf.read_text(encoding="utf-8-sig"))
            parts = [check_part(p) for p in m["dir"].split("/") if p]
            dest_dir = root.joinpath(*parts)
            dest_dir.resolve().relative_to(root.resolve())       # before a folder is made, not only after (1.10)
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_dir.resolve().relative_to(root.resolve())
            at = job / RECORD
            record = json.loads(at.read_text(encoding="utf-8")) if at.exists() else {}
            keep = functools.partial(lambda at, record: kit_save.text(at, json.dumps(record)), at, record)
            for n, e in enumerate(m["files"]):
                dest = place(job, n, e, m, dest_dir, record, keep)
                told(m.get("kind", "other"), dest, record[str(n)], keep)
                arrived.append(dest)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, base.Fail) as e:
            base.log(f"flush: {job.name} failed: {e}")
            if isinstance(e, PermissionError):
                refused = NeedsApp(str(root))                # the ones after it still go
            else:
                failed.append(not_sent(job, m, len(arrived), e))
            continue
        try:
            db = catalog.connect()
            catalog.index_paths(db, cfg, [str(p) for p in arrived])
            db.commit()
            db.close()
        except sqlite3.Error as e:                           # it has arrived all the same: the next index catalogs it
            base.log(f"flush: {job.name} arrived, but wasn't cataloged: {e}")
            trouble = e
        done += arrived
        mf.unlink()                                          # first: what's left of the folder is then no delivery
        shutil.rmtree(job, ignore_errors=True)
    if refused or trouble:
        raise refused or trouble


def mirror_root(cfg):
    m = (cfg["output"].get("mirror") or "").strip()
    return base.expand(m) if m else None


def mirror_files(cfg, files=None):
    """Copy Kit Output (or just `files` in it) to the phone mirror (output.mirror, a folder in iCloud
    Drive): new and changed files only. Nothing is ever deleted on either side. Returns how many copied."""
    dest_root = mirror_root(cfg)
    if not dest_root:
        return 0
    root = conf.output_root(cfg)
    if files is None:
        try:
            os.listdir(root)
        except FileNotFoundError:
            return 0
        except PermissionError:
            raise NeedsApp(str(root))
        files = []
        for dp, dns, fns in os.walk(root, onerror=lambda e: print(f"kit-library: not copied to the phone folder, since it can't be read: {base.tilde(e.filename)}", file=sys.stderr)):
            dns[:] = [d for d in dns if not d.startswith(".")]
            files += [pathlib.Path(dp) / f for f in fns if not f.startswith(".")]
    why = mirror_refusal(cfg)
    if why:
        base.log(f"mirror: refused; {why}")
        return 0
    copied, places = 0, conf.Places(cfg)
    for src in files:
        src = pathlib.Path(src)
        try:
            rel = src.resolve().relative_to(root.resolve())
            st = src.stat()
        except (ValueError, FileNotFoundError):
            continue
        except PermissionError:
            raise NeedsApp(str(root))
        if conf.work_reason(cfg, src, places=places):
            continue                      # work and confidential material stays off the phone
        dest = dest_root / rel
        try:
            if dest.exists():
                ds = dest.stat()
                if ds.st_size == st.st_size and (abs(ds.st_mtime - st.st_mtime) <= 1 or same(dest, src)):
                    continue                  # an older one put back is a change too, when its words differ (1.10.2)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            copied += 1
        except PermissionError:
            raise NeedsApp(str(dest_root))
    if copied:
        base.log(f"mirror: {copied} file(s) to {base.tilde(dest_root)}")
    return copied


def phone_name(path):
    """Where a mirrored file shows up on the phone, in words."""
    p = base.tilde(path)
    marker = "~/Library/Mobile Documents/com~apple~CloudDocs/"
    return "iCloud Drive > " + p[len(marker):].replace("/", " > ") if p.startswith(marker) else p


def cmd_mirror(argv):
    quiet = flag(argv, "--quiet")
    cfg = conf.load_config()
    if not mirror_root(cfg):
        print("No phone mirror set (output.mirror in library/collections.json).")
        return 0
    why = mirror_refusal(cfg)
    if why:
        raise base.Fail(f"nothing copied: {why}")
    try:
        n = mirror_files(cfg)
    except NeedsApp:
        return catalog.run_in_app(["mirror"] + (["--quiet"] if quiet else []))
    if n or not quiet:
        print(f"Copied {n} file(s) to {phone_name(mirror_root(cfg))}.")
    return 0


def cmd_flush(argv):
    quiet = flag(argv, "--quiet")
    cfg = conf.load_config()
    done, failed, code, refused = [], [], 0, False

    def say_failed():
        for what, why in failed:
            print(f"kit-library: not delivered: {what} ({why}). It's still waiting: kit-library outbox", file=sys.stderr)
    try:
        flush(cfg, done, failed)
    except NeedsApp:
        refused = True
    finally:                                                  # these arrived, whatever came after them
        for p in done:
            print(f"Delivered: {base.tilde(p)}")
        if not refused:                                       # else KitLibrary.app tries them all again, and says
            say_failed()
    if refused:
        try:
            code = catalog.run_in_app(["flush"] + (["--quiet"] if quiet else []))
        except base.Fail:
            say_failed()
            raise
    elif failed:
        code = 1                                              # it said nothing was waiting, and ended as a success (1.10)
    elif not done and not quiet:
        print("Nothing waiting to deliver.")
    if done and mirror_root(cfg):
        try:
            mirror_files(cfg, done)
        except NeedsApp:
            if base.IN_APP:
                print("(Not copied to the phone folder: KitLibrary needs permission for iCloud Drive.)")
            else:
                catalog.run_in_app(["mirror", "--quiet"])
    return code


def cmd_fetch(argv):
    """kit-library fetch ID [--to-phone] [--json]: a copy of one cataloged file, for texting it."""
    as_json, phone = flag(argv, "--json"), flag(argv, "--to-phone")
    if not argv:
        raise base.Fail("kit-library fetch ID [--to-phone] [--json]")
    ident = argv[0]
    again = ["fetch", ident] + (["--to-phone"] if phone else []) + (["--json"] if as_json else [])
    cfg = conf.load_config()
    db = catalog.connect(create=False)
    d = catalog.doc_row(db, ident)
    db.close()
    src = pathlib.Path(d["path"])
    why = (conf.text_closed_reason if base.SAFE else conf.work_reason)(cfg, src, d["collection"], d["tags"] or "")
    if why and (phone or base.SAFE):
        raise base.Fail(f"{d['title']} can't go to the phone: {why}")
    if phone and mirror_refusal(cfg):
        raise base.Fail(f"{d['title']} can't go to the phone: {mirror_refusal(cfg)}")
    try:
        if src.is_dir():
            raise base.Fail(f"{d['title']} is a folder ({d['ext'].lstrip('.')}), so it can't be texted; open it on the Mac")
        size = src.stat().st_size
    except PermissionError:
        return catalog.run_in_app(again)
    except FileNotFoundError:
        raise base.Fail(f"{d['title']} isn't where the catalog says anymore (kit-library index refreshes it)")
    if size > MAX_SEND:
        raise base.Fail(f"{d['title']} is {base.human_size(size)}, too big to text (30 MB at most)")
    SEND.mkdir(parents=True, exist_ok=True)
    os.chmod(SEND, 0o700)
    for old in SEND.iterdir():
        try:
            if not old.is_dir() and time.time() - old.stat().st_mtime > 86400:
                old.unlink()
        except OSError:                       # one that can't go, or is a folder, doesn't stop the send (1.10)
            continue
    dest = SEND / f"{d['id']}-{src.name}"
    try:
        shutil.copyfile(src, dest)
    except PermissionError:
        return catalog.run_in_app(again)
    out = {"id": d["id"], "title": d["title"], "path": str(dest), "size": size}
    if phone and mirror_root(cfg):
        pdest = mirror_root(cfg) / "Sent to phone" / src.name
        try:
            pdest.parent.mkdir(parents=True, exist_ok=True)
            n, name = 1, pdest
            while pdest.exists() and not same(pdest, src):    # sent before, and unchanged: it's there. Another of its name keeps it (1.10.2)
                n += 1
                pdest = name.with_name(f"{name.stem} ({n}){name.suffix}")
            if not pdest.exists():
                shutil.copyfile(src, pdest)
            out["phone"] = phone_name(pdest)
        except PermissionError:
            if not base.IN_APP:
                return catalog.run_in_app(again)
            out["phone_error"] = "KitLibrary needs permission for iCloud Drive"
    if as_json:
        print(json.dumps(out))
    else:
        print(f"Copied #{d['id']} {d['title']} to {base.tilde(dest)}" + (f"; on the phone: {out['phone']}" if out.get("phone") else ""))
    return 0


def cmd_deliver(argv):
    kind = base.opt(argv, "--kind", "other")
    sub, name = base.opt(argv, "--sub"), base.opt(argv, "--name")
    replace, no_date = flag(argv, "--replace"), flag(argv, "--no-date")
    as_md, keep_md = flag(argv, "--as-md"), flag(argv, "--keep-md")
    if not argv:
        raise base.Fail("kit-library deliver FILE... [--kind KIND] [--sub FOLDER] [--name NAME]")
    if name and len(argv) > 1:
        raise base.Fail("--name goes with one file")
    cfg = conf.load_config()
    parts = [check_part(kind_folder(cfg, kind))] + [check_part(p) for p in (sub or "").split("/") if p.strip()]
    # Work from a work or confidential collection, or a kind marked so, is delivered but never mirrored.
    no_mirror = any(conf.work_reason(cfg, base.expand(f).resolve(), tags=conf.tags_for(cfg, base.expand(f).resolve())) for f in argv) \
        or str((cfg["output"].get("classification") or {}).get(kind, "")).lower() in base.WORK_CLASSES
    job = base.OUTBOX / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    job.mkdir(parents=True)
    # Each file waits under a number of its own (1.10): under its own name, a second one of that name took the first one's place, and one named
    # manifest.json was taken for the delivery's list.
    entries, today = [], kit_day.today().isoformat()
    try:
        with kit_lock.held(job / MAKING, what="a delivery"):
            for f in argv:
                src = base.expand(f)
                if not src.is_file():
                    raise base.Fail(f"no such file: {f}")
                stem, ext = os.path.splitext(name or src.name)
                ext = ext if ext and len(ext) <= 6 else src.suffix
                if not no_date and not re.match(r"^\d{4}-\d{2}-\d{2}", stem):
                    stem = f"{today} {stem}"
                stem = check_part(re.sub(r"[/\\:]+", "-", stem).strip())
                if src.suffix.lower() in (".md", ".markdown") and not as_md:
                    own = f"{len(entries)}.docx"
                    made, why = word.md_to_docx(src.read_text(errors="replace", encoding="utf-8"), stem, job / own)
                    if made:
                        entries.append({"file": own, "as": f"{stem}.docx"})
                    else:
                        print(f"kit-library: no Word file for {src.name} ({why}); delivering the Markdown instead",
                              file=sys.stderr)
                        keep_md = True
                    if keep_md:
                        own = f"{len(entries)}.md"
                        shutil.copyfile(src, job / own)
                        entries.append({"file": own, "as": f"{stem}.md"})
                else:
                    own = f"{len(entries)}{ext}"
                    shutil.copyfile(src, job / own)
                    entries.append({"file": own, "as": f"{stem}{ext}"})
        twice = [n for i, n in enumerate(e["as"].lower() for e in entries) if n in [x["as"].lower() for x in entries[:i]]]
        if replace and twice:
            raise base.Fail(f"two of these would both be {twice[0]}, and --replace keeps one file of a name, so nothing was delivered. Send them one at a time, with --name")
        kit_save.text(job / "manifest.json", json.dumps({"kind": kind, "dir": "/".join(parts), "replace": replace,
                                                       "files": entries, "created": time.time(),
                                                       "no_mirror": no_mirror}, indent=2))
    except BaseException:
        shutil.rmtree(job, ignore_errors=True)
        raise
    code = cmd_flush([])
    return (code or 1) if (job / "manifest.json").exists() else 0      # by this delivery, not by an older one still waiting


def cmd_output(argv):
    as_json = flag(argv, "--json")
    cfg = conf.load_config()
    root = conf.output_root(cfg)
    if as_json:
        print(json.dumps({"folder": str(root), "kinds": {k: str(root / v) for k, v in cfg["output"]["kinds"].items()}},
                         indent=2))
        return 0
    path = root / kind_folder(cfg, argv[0]) if argv else root
    print(str(path))
    return 0


def cmd_outbox(argv):
    """What's waiting, how long, and why it may be; --brief is one line for the brief once something is a day old (1.9.3)."""
    brief = flag(argv, "--brief")
    if argv:
        raise base.Fail("kit-library outbox [--brief]")
    old = kit_logs.stuck(base.KIT, 1 if brief else 0)
    if brief and not old:
        return 0
    why = ""
    if base.LOG.is_file():
        last = [ln for ln in base.LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-200:] if "didn't answer" in ln]
        why = " KitLibrary.app didn't answer the last time, which usually means a macOS question about a folder is waiting on this Mac's screen." if last else ""
    if brief:
        print(f"## Documents that never arrived\n- {len(old)} finished document{'' if len(old) == 1 else 's'} waiting for the library's folder, the oldest {old[0][1]} "
              f"day{'' if old[0][1] == 1 else 's'} ({old[0][0]}).{why} `kit-library flush` sends {'it' if len(old) == 1 else 'them'} on.")
        return 0
    for name, days in old:
        print(f"  {name}: {'since today' if not days else str(days) + ' day' + ('' if days == 1 else 's')}")
    print(f"{len(old)} waiting.{why} `kit-library flush` sends them on." if old else "Nothing is waiting to be delivered.")
    return 0
