#!/usr/bin/env python3
"""kit-publish accepts only the two classifications the record schema knows (1.8.6).

Before 1.8.6 any label that didn't start with "conf" (condifential, restricted, secret, highly
confidential, private) was shared as internal. Now: a record whose own classification tag isn't
internal or confidential (any case) isn't published and an earlier copy of it is withdrawn; an unknown
Classification in sharing.md stops the run before anything is written. Also covers the SQL path with a
fake transport (no database). Throwaway folders only. Run: python3 tests/test_publish_labels.py"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import types as pytypes

# Before kit-publish or kit_transport is imported: kit_transport fixes its default Kit folder (and so the organization
# profile the transports check) at import, and it must be a throwaway one, never the live Kit's sharing-policy.json.
os.environ["KIT_DIR"] = tempfile.mkdtemp(prefix="kit-publish-labels-kit-")

REPO = pathlib.Path(__file__).resolve().parent.parent
PUBLISH = REPO / "shared/bin/kit-publish"
FIXTURE = REPO / "tests/fixtures/publish-kit"
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1; print(f"ok   {name}")
    else:
        FAIL += 1; print(f"FAIL {name}" + (f": {detail}" if detail else ""))


def load_publish():
    loader = importlib.machinery.SourceFileLoader("kit_publish_under_test", str(PUBLISH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def new_kit(tmp, name, classification="internal", lesson_tag=None, policy=True):
    """A copy of the publish fixture; lesson_tag sets the shared lesson's own classification line."""
    kit = tmp / name
    shutil.copytree(FIXTURE, kit)
    s = kit / "memory/context/sharing.md"
    s.write_text(s.read_text().replace("- **Classification:** internal.", f"- **Classification:** {classification}"))
    if lesson_tag is not None:
        les = kit / "lessons/check-dates-first.md"
        les.write_text(les.read_text().replace("share: team\n", f"share: team\nclassification: {lesson_tag}\n", 1))
    if policy:   # let confidential records reach the outbox so the label itself can be checked
        (kit / "memory/context/sharing-policy.json").write_text(json.dumps({"outbox_counts_as_leaving": False}))
    return kit


def publish(kit, outbox, *extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
    env["KIT_DIR"] = str(kit)
    env["PYTHONUTF8"] = "1"                # as the Windows shims run Kit's commands
    return subprocess.run([sys.executable, str(PUBLISH), "--kit-dir", str(kit), "--outbox", str(outbox), *extra],
                          capture_output=True, text=True, env=env, encoding="utf-8")


def lesson(outbox):
    f = outbox / "kit-fixture/lesson/check-dates-first.json"
    return json.loads(f.read_text()) if f.exists() else None


def files(root):
    return sorted(p for p in root.rglob("*") if p.is_file()) if root.exists() else []


class FakeSQL:
    """Just enough of kit_sql_transport.SQLTransport for publish_sql."""
    kind = "sql"

    def __init__(self, rows):
        self.rows, self.removed, self.published = dict(rows), [], []

    def scan(self, schemas, kit_id=None):
        return [(rec, {"ref": ref}) for ref, rec in self.rows.items()], []

    def own_refs(self):
        return set(self.rows)

    def publish(self, rec):
        self.published.append(rec)
        self.rows[rec["id"].replace(":", "/")] = rec

    def remove_ref(self, ref):
        self.removed.append(ref)
        self.rows.pop(ref, None)

    def finish(self):
        return False

    def close(self):
        pass

    def describe(self):
        return "fake SQL"


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-labels-test-"))
    try:
        kp = load_publish()

        # the label itself
        for raw, want in [("internal", "internal"), ("Internal", "internal"), ("CONFIDENTIAL", "confidential"),
                          ("confidential.", "confidential"), ("`internal`", "internal"), ('"confidential"', "confidential"),
                          (" confidential ", "confidential")]:
            check(f"class_of accepts {raw!r}", kp.class_of(raw) == want, kp.class_of(raw))
        for raw in ["condifential", "confidental", "restricted", "secret", "highly confidential", "private",
                    "public", "conf", "confidential-ish", "internal only", "", None, "top secret"]:
            check(f"class_of refuses {raw!r}", kp.class_of(raw) is None, kp.class_of(raw))
        cfg = {"classification": "internal", "confidential": ["vault"]}
        check("classify: no tag, internal Kit -> internal", kp.classify(cfg, "general", {}) == "internal")
        check("classify: Confidential tag -> confidential",
              kp.classify(cfg, "general", {"classification": "Confidential"}) == "confidential")
        check("classify: Confidential projects still wins", kp.classify(cfg, "vault", {}) == "confidential")
        check("classify: an unknown tag -> None (not internal)",
              kp.classify(cfg, "general", {"classification": "restricted"}) is None)
        check("classify: an unknown tag in a confidential project -> None",
              kp.classify(cfg, "vault", {"classification": "secret"}) is None)
        check("classify: a confidential Kit makes everything confidential",
              kp.classify({"classification": "confidential", "confidential": []}, "general",
                          {"classification": "internal"}) == "confidential")
        check("classify: an unreadable Kit default never lowers a record",
              kp.classify({"classification": "restricted", "confidential": []}, "general", {}) == "confidential")

        # a record's own tag, end to end
        kit = new_kit(tmp, "plain")
        out = tmp / "out-plain"
        r = publish(kit, out)
        rec = lesson(out)
        check("baseline: the shared lesson is published as internal", r.returncode == 0 and rec
              and rec["classification"] == "internal", (r.stdout + r.stderr)[-600:])
        for tag, want in [("Confidential", "confidential"), ("internal", "internal"), ("INTERNAL.", "internal")]:
            kit = new_kit(tmp, f"ok-{want}-{len(tag)}", lesson_tag=tag)
            out = tmp / f"out-ok-{want}-{len(tag)}"
            r = publish(kit, out)
            rec = lesson(out)
            check(f"tag {tag!r} publishes as {want}", r.returncode == 0 and rec and rec["classification"] == want,
                  (r.stdout + r.stderr)[-600:])
        for i, tag in enumerate(["condifential", "restricted", "secret", "highly confidential", "private", "public"]):
            kit = new_kit(tmp, f"bad-{i}", lesson_tag=tag)
            out = tmp / f"out-bad-{i}"
            r = publish(kit, out)
            check(f"tag {tag!r}: not published", lesson(out) is None, (r.stdout + r.stderr)[-600:])
            check(f"tag {tag!r}: reported as blocked, naming the label and the file",
                  f"its classification {tag!r} isn't internal or confidential" in r.stdout
                  and "kit:lessons/check-dates-first.md" in r.stdout, r.stdout[-600:])
            check(f"tag {tag!r}: exits 1", r.returncode == 1, r.returncode)
            check(f"tag {tag!r}: the other records still publish",
                  (out / "kit-fixture/status-snapshot").is_dir() or (out / "kit-fixture/decision").is_dir(),
                  [str(p.relative_to(out)) for p in files(out)])

        # a blank label in frontmatter
        kit = new_kit(tmp, "blank")
        les = kit / "lessons/check-dates-first.md"
        les.write_text("---\nshare: team\nclassification:\n---\n" + les.read_text().split("\n", 1)[1])
        out = tmp / "out-blank"
        r = publish(kit, out)
        check("a blank classification tag isn't published", lesson(out) is None and r.returncode == 1
              and "classification tag is blank" in r.stdout, r.stdout[-600:])

        # an earlier copy is withdrawn when the owner changes the label to one Kit doesn't know
        kit = new_kit(tmp, "withdraw")
        out = tmp / "out-withdraw"
        publish(kit, out)
        check("withdraw: the earlier copy exists first", lesson(out) is not None)
        les = kit / "lessons/check-dates-first.md"
        les.write_text(les.read_text().replace("share: team\n", "share: team\nclassification: restricted\n", 1))
        r = publish(kit, out, "--dry-run")
        check("withdraw: --dry-run says it would withdraw and keeps the file",
              "would withdraw" in r.stdout and lesson(out) is not None, r.stdout[-600:])
        r = publish(kit, out)
        check("withdraw: without --prune the earlier copy is removed", lesson(out) is None and
              "withdrawn" in r.stdout and r.returncode == 1, (r.stdout + r.stderr)[-600:])
        check("withdraw: it isn't also listed as stale", " stale " not in r.stdout.replace("0 stale", ""),
              r.stdout[-600:])
        les.write_text(les.read_text().replace("classification: restricted\n", "classification: internal\n"))
        r = publish(kit, out)
        check("withdraw: fixing the label publishes it again", lesson(out) is not None and r.returncode == 0,
              (r.stdout + r.stderr)[-600:])

        # sharing.md's Classification
        for i, value in enumerate(["restricted.", "Confidentail.", "secret.", "highly confidential.",
                                   "confidential (all of it).", "none."]):
            kit = new_kit(tmp, f"kitbad-{i}", classification=value)
            out = tmp / f"out-kitbad-{i}"
            r = publish(kit, out)
            check(f"sharing.md Classification {value!r}: stops before writing anything",
                  r.returncode != 0 and files(out) == [] and "must be internal or confidential" in r.stderr
                  and "nothing was written" in r.stderr, (r.stdout + r.stderr)[-600:])
            r = publish(kit, out, "--dry-run")
            check(f"sharing.md Classification {value!r}: --dry-run stops too",
                  r.returncode != 0 and "must be internal or confidential" in r.stderr, r.stderr[-300:])
        kit = new_kit(tmp, "kitconf", classification="Confidential.")
        out = tmp / "out-kitconf"
        r = publish(kit, out)
        rec = lesson(out)
        check("sharing.md Classification Confidential: every record is confidential",
              r.returncode == 0 and rec and rec["classification"] == "confidential", (r.stdout + r.stderr)[-600:])
        kit = new_kit(tmp, "nosetting")
        s = kit / "memory/context/sharing.md"
        s.write_text("\n".join(ln for ln in s.read_text().splitlines() if "Classification" not in ln) + "\n")
        out = tmp / "out-nosetting"
        r = publish(kit, out)
        check("no Classification line: internal, as before", r.returncode == 0 and lesson(out)
              and lesson(out)["classification"] == "internal", (r.stdout + r.stderr)[-600:])

        # the SQL path, with a fake transport
        kit = new_kit(tmp, "sql", lesson_tag="restricted")
        cfg = kp.settings(kit)
        earlier = {"kit-fixture/lesson/check-dates-first": {"id": "kit-fixture:lesson:check-dates-first",
                                                            "classification": "internal"}}
        fake = FakeSQL(earlier)
        args = pytypes.SimpleNamespace(dry_run=False, prune=False)
        os.environ["KIT_DIR"] = str(kit)
        rc = kp.publish_sql(args, kit, cfg, ["lesson"], "kit-fixture", "solutions architect", fake)
        check("sql: the unknown label isn't published",
              not any(p["id"].endswith(":check-dates-first") for p in fake.published), fake.published)
        check("sql: the earlier copy is withdrawn without --prune",
              fake.removed == ["kit-fixture/lesson/check-dates-first"], fake.removed)
        check("sql: exits 1", rc == 1, rc)
        fake = FakeSQL(earlier)
        kp.publish_sql(pytypes.SimpleNamespace(dry_run=True, prune=False), kit, cfg, ["lesson"], "kit-fixture",
                       "solutions architect", fake)
        check("sql: --dry-run removes nothing", fake.removed == [], fake.removed)

        # --prune leaves the team messages this Kit sent (1.8.26): publishing never made them, and they keep
        # their own retention. Both transports.
        sys.path.insert(0, str(REPO / "shared"))
        import kit_records as kr
        import kit_transport as kt
        kit = new_kit(tmp, "msgs")
        shared = tmp / "shared-msgs"
        stamp = kr.now_iso()
        msg = {"schema": "message", "schema_version": "1.0", "id": "kit-fixture:message:review-moved",
               "kit_id": "kit-fixture", "owner_role": "solutions architect", "project": "general",
               "created": stamp, "updated": stamp, "classification": "internal", "source": "kit:messages/review-moved",
               "body": {"from_kit": "kit-fixture", "to": ["kit-bravo"], "subject": "Review moved",
                        "text": "The review moved to Thursday.", "kind": "info", "expires": "2099-01-01T00:00:00Z"}}
        kt.FolderTransport(shared, "kit-fixture", "shared").send_message(msg, kr.load_schemas())
        sent = shared / "kits/kit-fixture/records/message/review-moved.json"
        env = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
        env.update(KIT_DIR=str(kit), PYTHONUTF8="1")
        run = [sys.executable, str(PUBLISH), "--kit-dir", str(kit), "--shared-root", str(shared)]
        r = subprocess.run(run, capture_output=True, text=True, env=env, encoding="utf-8")
        published = shared / "kits/kit-fixture/records/lesson/check-dates-first.json"
        check("messages: the sent message and the published lesson are both there", sent.exists()
              and published.exists(), (r.stdout + r.stderr)[-600:])
        check("messages: a run without --prune doesn't call the message stale", "message" not in r.stdout,
              r.stdout[-600:])
        (kit / "lessons/check-dates-first.md").unlink()
        r = subprocess.run(run + ["--prune"], capture_output=True, text=True, env=env, encoding="utf-8")
        check("messages: --prune removes the lesson that's no longer published",
              not published.exists() and "pruned" in r.stdout, (r.stdout + r.stderr)[-600:])
        check("messages: --prune keeps the sent message", sent.exists() and "message" not in r.stdout,
              (r.stdout + r.stderr)[-600:])
        check("messages: the recipient's copy still matches the sender's manifest",
              (shared / "kits/kit-bravo/inbox/kit-fixture--message--review-moved.json").exists()
              and kt.FolderTransport(shared, "kit-bravo", "shared").read_path(sent) is not None)
        fake = FakeSQL({"kit-fixture/message/review-moved": msg})
        kp.publish_sql(pytypes.SimpleNamespace(dry_run=False, prune=True), kit, cfg, ["lesson"], "kit-fixture",
                       "solutions architect", fake)
        check("messages: sql --prune keeps the sent message too", fake.removed == [], fake.removed)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"publish label tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
