#!/usr/bin/env python3
"""kit-schema: the configuration files' schemas and the health check's line for them (1.8.7).

Checks every schema in shared/schema/ (it parses, uses only keywords the validator implements, and the shipped
files pass it); that the run config schema covers every key config.example and INSTALL.md document; the validator
itself; then a throwaway Kit with mistakes in its run config, setup files, and JSON configs, each reported with its
file and line and never with a value; private keys in .install/schema.d/; the health check's line; and the
kit-schema command. Synthetic names only. Run: python3 tests/test_schema.py"""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
sys.path.insert(0, str(SHARED))
import kit_schema as ks  # noqa: E402
import kit_settings  # noqa: E402

TOOL = SHARED / "bin/kit-schema"
PASS = FAIL = 0
ENV = dict(os.environ, PYTHONUTF8="1")
SENTINEL = "zqx-sentinel"          # planted in values; must never appear in a finding


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}" + (f": {str(detail)[:700]}" if detail else ""))


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def run(*args, kit=None):
    cmd = [sys.executable, str(TOOL)] + (["--kit", str(kit)] if kit else []) + list(args)
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV,
                          timeout=120)


def shipped_kit(root):
    """A Kit folder holding exactly what Kit ships: config.example as the config, the setup templates, models.json."""
    write(root / ks.CONFIG_REL, (SHARED / "morning/config.example").read_text(encoding="utf-8"))
    ctx = root / "memory/context"
    ctx.mkdir(parents=True, exist_ok=True)
    for p in (REPO / "kit/memory/context").iterdir():
        shutil.copy(p, ctx / p.name)
    shutil.copy(REPO / "kit/models.json", root / "models.json")
    for kind in ("mail", "calendar"):
        write(root / f".install/{kind}/config.json",
              (SHARED / kind / "config.example.json").read_text(encoding="utf-8"))


def messages(found):
    return " | ".join(ks.describe(p) for p in found)


def main():
    # ---- the schemas themselves ---------------------------------------------------------------------------------
    names = ks.names()
    check("every schema parses", all(isinstance(ks.load(n), dict) for n in names), names)
    bad_kw = {n: ks.unsupported(ks.load(n)) for n in names if ks.unsupported(ks.load(n))}
    check("every schema uses only keywords the validator implements", not bad_kw, bad_kw)
    files = dict((n, rel) for n, rel in ks.json_files())
    check("every JSON schema names the file it checks", set(files) == set(names) - {"config", "setup"}, files)
    for n in names:
        s = ks.load(n)
        if s.get("$schema") != "https://json-schema.org/draft/2020-12/schema" or not s.get("title"):
            check(f"{n} says its dialect and has a title", False)
            break
    else:
        check("every schema says its dialect (2020-12) and has a title", True)
    tmpls = {"connector-guard": REPO / "kit/memory/context/connector-guard.json",
             "sharing-policy": REPO / "kit/memory/context/sharing-policy.json",
             "sharing-db": REPO / "kit/memory/context/sharing-db.json",
             "retention": REPO / "kit/memory/context/retention.json",
             "vsdx-finish": REPO / "kit/memory/context/vsdx-finish.json", "models": REPO / "kit/models.json",
             "mail-config": SHARED / "mail/config.example.json",
             "calendar-config": SHARED / "calendar/config.example.json"}
    for n, p in tmpls.items():
        found = ks.validate(json.loads(p.read_text(encoding="utf-8-sig")), ks.load(n))
        check(f"the shipped {p.name} passes {n}.schema.json", not found, found)

    # the run config schema against what the docs document, and the settings page's tables
    cat = kit_settings.config_catalog(pathlib.Path("/nonexistent-kit"))
    props = ks.load("config")["properties"]
    missing = sorted(k for k in cat if ks.key_spec(ks.load("config"), k) is None)
    check("the run config schema has every key config.example and INSTALL.md document", not missing, missing)
    undocumented = sorted(k for k in props if k not in cat and not k.startswith("RUN_WINDOW_")
                          and k not in kit_settings.META)
    check("every key in the schema is documented, or the settings page describes it", not undocumented, undocumented)
    groups = {ks.xkit(v).get("group") for v in props.values()} - {None}
    check("every group is one of the settings page's", groups <= set(kit_settings.GROUP_IDS), groups)
    check("every editable key has a value kind",
          all(ks.kind_tuple(ks.xkit(v).get("value")) for v in props.values() if ks.xkit(v).get("edit")))
    check("the settings page's editable keys come from the schema",
          set(kit_settings.EDITABLE_CONFIG) == {k for k, v in props.items() if ks.xkit(v).get("edit")})
    check("and its labels", kit_settings.META["TEXTBACK_MAX_PER_HOUR"][1] == "Texts answered per hour"
          and kit_settings.EDITABLE_CONFIG["TEXTBACK_MAX_PER_HOUR"] == ("int", 1, 600))
    check("the setup schema's path fields are the page's", kit_settings.PATH_FIELDS ==
          {(f, n) for f, d in ks.load("setup")["$defs"].items() for n, v in d["properties"].items()
           if (ks.xkit(v).get("value") or {}).get("kind") == "path"})
    check("sharing.md's choices are typed", kit_settings.FIELD_TYPES[("sharing.md", "Classification")] ==
          ("choice", ("internal", "confidential")))
    check("the page still refuses a bad value with the same words",
          _raises(lambda: kit_settings.validate({"editable": True, "kind": "config", "name": "X",
                                                  "type": ("int", 1, 600)}, "700"), "must be from 1 to 600"))
    check("and refuses an unclosed shell value",
          _raises(lambda: kit_settings.validate({"editable": True, "kind": "config", "name": "X", "type": ("text",)},
                                                 'a"b'), "quotes, $, backticks"))

    # ---- the validator ------------------------------------------------------------------------------------------
    sch = {"type": "object", "required": ["a"], "additionalProperties": False,
           "$defs": {"n": {"type": "integer", "minimum": 1, "maximum": 9}},
           "properties": {"a": {"$ref": "#/$defs/n"}, "b": {"enum": ["x", "y"]},
                          "c": {"type": "array", "items": {"type": "string", "pattern": "^z"}, "uniqueItems": True,
                                "minItems": 1},
                          "d": {"anyOf": [{"type": "null"}, {"type": "string", "format": "date"}]},
                          "e": {"type": "string", "format": "regex"}},
           "patternProperties": {"^_": {}}}
    v = lambda x: ks.validate(x, sch)  # noqa: E731
    check("a good value passes", v({"a": 3, "b": "x", "c": ["za"], "d": None, "_note": 1, "e": "^a+$"}) == [])
    check("required", any("needs \"a\"" in p for p in v({})))
    check("$ref and maximum", any("above 9" in p for p in v({"a": 12})))
    check("enum, without the value", any("must be one of" in p for p in v({"a": 1, "b": "q"})))
    check("pattern in items", any("c[0]" in p for p in v({"a": 1, "c": ["qq"]})))
    check("uniqueItems", any("repeats" in p for p in v({"a": 1, "c": ["za", "za"]})))
    check("anyOf with a date format", any("d:" in p for p in v({"a": 1, "d": "2026-13-40"})))
    check("a regex that doesn't compile", any("e:" in p for p in v({"a": 1, "e": "(["})))
    check("an unknown key, with the nearest", any("did you mean \"b\"" not in p and "isn't a key" in p for p in
                                                   v({"a": 1, "bb": 1})) and
          any("did you mean" in p for p in ks.validate({"allowed_servers": [], "alow_tools": []},
                                                     ks.load("connector-guard"))))
    check("a key starting with _ is a comment", v({"a": 1, "_about": "x"}) == [])
    check("type words people read", any("must be a whole number, not text" in p for p in v({"a": "3"})))

    # ---- a throwaway Kit ------------------------------------------------------------------------------------------
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kit-schema-test-"))
    try:
        kit = tmp / "kit"
        shipped_kit(kit)
        found = ks.check(kit, platform="darwin")
        check("a Kit made of the shipped files has no findings", not found, messages(found))
        r = run("check", kit=kit)
        check("kit-schema check says so, exit 0", r.returncode == 0 and "match their schemas" in r.stdout, r.stderr)

        cfg = kit / ks.CONFIG_REL
        base = cfg.read_text(encoding="utf-8")
        write(cfg, base + "\n".join([
            "", f'DELIVRY="{SENTINEL}"',                       # misspelled
            f'TEXTBACK_MAX_PER_HOUR="{SENTINEL}"',              # wrong kind
            'RUN_TIMEOUT="1200"', 'RUN_TIMEOUT="1300"',        # twice
            f"this line is {SENTINEL}",                         # not a setting
            f'delivery="{SENTINEL}"',                           # lower case
            f"SKIP_DAYS=6 {SENTINEL}",                          # spaces, no quotes
            f'COST_WARN_PCT="80" # {SENTINEL}',                 # a comment after the value
            f'OWNER_NAME="{SENTINEL}',                          # quote not closed
            'ALLOW_TOOLS_PREACHING="Read(~/notes/**);WebSearch"',   # a run of your own: fine
            'RUN_WINDOW_LETTERS="90"',                          # a catch-up window: fine
            'ALLOW_TOOLS_WEEKLY="Bash(kit-x *"',                # a rule that isn't closed
            'DELIVERY="imessage"',                              # macOS only
            'DELIVERY_WORK="imessage"',                         # outside Microsoft 365: the owner's call (--force)
            f'MY_TOOL_LIMIT="{SENTINEL}"',                      # a tool of the owner's own
        ]) + "\n")
        found = ks.check_config(kit, platform="win32")
        text = messages(found)
        n0 = len(base.splitlines())
        check("a misspelled key, with the nearest known one",
              f"config:{n0 + 2}: DELIVRY isn't a setting Kit knows (did you mean DELIVERY?)" in text, text)
        check("a value of the wrong kind", f"config:{n0 + 3}: TEXTBACK_MAX_PER_HOUR must be a whole number" in text)
        check("a key set twice, with its lines", "RUN_TIMEOUT is set 2 times" in text or "RUN_TIMEOUT is set 3 times"
              in text, text)
        check("a line that isn't a setting", f"config:{n0 + 6}: isn't a setting line Kit reads" in text)
        check("a lower-case key, with the fix", "(keys are upper case: DELIVERY)" in text)
        check("spaces with no quotes", f"config:{n0 + 8}: SKIP_DAYS has spaces but no quotes" in text)
        check("a comment after a value", f"config:{n0 + 9}: COST_WARN_PCT has a comment after the value" in text)
        check("a quote that isn't closed", f"config:{n0 + 10}: OWNER_NAME has a quote that isn't closed" in text)
        check("a run of your own's tools and a catch-up window pass",
              "ALLOW_TOOLS_PREACHING" not in text and "RUN_WINDOW_LETTERS" not in text, text)
        check("a rule that isn't closed", "ALLOW_TOOLS_WEEKLY" in text and "isn't a permission rule" in text)
        check("imessage on Windows", "DELIVERY imessage works on macOS only" in text, text)
        check("the owner's own key points at .install/schema.d", "MY_TOOL_LIMIT isn't a setting Kit knows; if a tool "
                                                                 "of your own reads it, add it to .install/schema.d/"
              in text)
        on_mac = messages(ks.check_config(kit, platform="darwin"))
        check("work items through imessage are the owner's call (--force), not a finding",
              "DELIVERY_WORK" not in on_mac and "DELIVERY imessage" not in on_mac, on_mac)
        check("no finding shows a value", SENTINEL not in text, text)

        # private keys in .install/schema.d
        write(kit / ".install/schema.d/mine.json", json.dumps({"config": {"properties": {
            "MY_TOOL_LIMIT": {"type": "string", "x-kit": {"value": {"kind": "int", "min": 1, "max": 9}}},
            "DELIVERY": {"type": "string"}}}}))
        text = messages(ks.check_config(kit, platform="darwin"))
        check("a private key declared in schema.d is known, and its kind checked",
              "MY_TOOL_LIMIT isn't a setting" not in text and "MY_TOOL_LIMIT must be a whole number" in text, text)
        check("schema.d can't redefine Kit's own keys", "DELIVERY is one of Kit's own settings" in text, text)
        write(kit / ".install/schema.d/broken.json", "{ nope")
        text = messages(ks.check_config(kit, platform="darwin"))
        check("a schema.d file that can't be read says so", "broken.json: can't be read" in text, text)
        (kit / ".install/schema.d/broken.json").unlink()
        write(cfg, base)

        # setup files
        sh = kit / "memory/context/sharing.md"
        s0 = sh.read_text(encoding="utf-8")
        write(sh, s0.replace("- **Classification:** internal.", f"- **Classification:** restricted. {SENTINEL}")
              .replace("- **Transport:** folder.", "- **Transport:** sql.")
              .replace("- **Kit id:** not set.", "- **Kit idd:** kit-7f3a.")
              .replace("- **Overload threshold:** 8.", f"- **Overload threshold:** lots {SENTINEL}.")
              .replace("- **Publish:** none.", "- **Publish:** lesson, gossip."))
        oo = kit / "memory/context/oneonone.md"
        write(oo, oo.read_text(encoding="utf-8").replace("- **Last 1:1:** not set", f"- **Last 1:1:** sometime {SENTINEL}"))
        text = messages(ks.check_setup(kit))
        check("a classification Kit doesn't know", "sharing.md" in text and "Classification must be one of: internal, "
                                                                           "confidential" in text, text)
        check("a known transport passes", "Transport" not in text)
        check("a misspelled field, with the one Kit reads", "\"Kit idd\" isn't a field Kit reads here (did you mean "
                                                            "\"Kit id\"?)" in text, text)
        check("a threshold with no number", "Overload threshold has no number" in text, text)
        check("a record type Kit doesn't know", "Publish has 1 that Kit doesn't know" in text, text)
        check("a date the tools can't read", "Last 1:1 has no date the tools can read" in text, text)
        check("the setup findings name the line", any(p["file"] == "memory/context/sharing.md" and p["line"]
                                                       for p in ks.check_setup(kit)))
        check("no setup finding shows a value", SENTINEL not in text, text)
        write(sh, s0)
        shutil.copy(REPO / "kit/memory/context/oneonone.md", oo)
        (kit / ".install/schema.d/mine.json").unlink()

        # JSON configs
        g = kit / "memory/context/connector-guard.json"
        write(g, json.dumps({"audit_dir": "~/x", "allowed_servers": "jira", "alow_tools": [],
                             "credential_env": {"jira": [SENTINEL + " x"]}}, indent=2))
        e = kit / "expiry.json"
        write(e, json.dumps({"warn_days": 30, "items": [{"name": "Passport", "expires": "12/05/2031", "every": "ten"}]},
                            indent=1))
        write(kit / "sharing.json", "not watched")       # no schema: never read
        write(kit / "memory/context/retention.json", '{"default": "keep", "rules": [}')
        text = messages(ks.check_json(kit))
        check("connector-guard.json: a list that's text, with its line",
              "connector-guard.json:3: allowed_servers: must be a list, not text" in text, text)
        check("an unknown key, with the nearest", "\"alow_tools\" isn't a key it takes (did you mean \"allow_tools\"?)"
              in text, text)
        check("a credential name that isn't one", "credential_env.jira[0]: doesn't have the form it needs" in text,
              text)
        check("expiry.json: a date and a period that don't read", "items[0].expires" in text and "items[0].every" in
              text, text)
        check("a file that isn't JSON, with its line", "retention.json:1: isn't valid JSON" in text, text)
        check("no JSON finding shows a value", SENTINEL not in text and "12/05/2031" not in text, text)

        # the health check's line
        spec = importlib.util.spec_from_file_location("doctor_t", SHARED / "doctor.py")
        doctor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(doctor)
        doctor.KIT = kit
        doctor.results.clear()
        doctor.check_config_files()
        lvl, name, detail = doctor.results[0]
        check("the health check warns, with the first findings and where to see them all",
              lvl == "warn" and name == "Configuration files" and "kit-schema check lists them" in detail and
              "connector-guard.json:3" in detail, doctor.results)
        check("and shows no value", SENTINEL not in detail)
        shutil.copy(REPO / "kit/memory/context/connector-guard.json", g)
        shutil.copy(REPO / "kit/memory/context/retention.json", kit / "memory/context/retention.json")
        e.unlink()
        doctor.results.clear()
        doctor.check_config_files()
        check("and says ok when every file matches", doctor.results[0][0] == "ok", doctor.results)

        # kit-schema
        write(g, '{"allowed_servers": 3}')
        r = run("check", kit=kit)
        check("kit-schema check exits 1 and lists the finding", r.returncode == 1 and "connector-guard.json:1:" in
              r.stdout, r.stdout + r.stderr)
        r = run("check", "--json", kit=kit)
        try:
            data = json.loads(r.stdout)
        except ValueError:
            data = {}
        check("--json gives the findings and the files", data.get("problems") and data.get("files"), r.stdout[:300])
        r = run("list", kit=kit)
        check("list names each file and its schema", "memory/context/connector-guard.json" in r.stdout and
              "shared/schema/connector-guard.schema.json" in r.stdout and "(not here)" in r.stdout, r.stdout)
        r = run("show", "config", "TEXTBACK_MAX_PER_HOUR")
        check("show config KEY says its kind and that the page may change it",
              "a whole number from 1 to 600" in r.stdout and "settings page may change it" in r.stdout, r.stdout)
        r = run("show", "config", "ALLOW_TOOLS_PREACHING")
        check("show finds a key by its pattern", r.returncode == 0 and "permission rules" in r.stdout, r.stdout)
        r = run("show", "connector-guard")
        check("show a JSON file's schema", "allowed_servers: a list of string (needed)" in r.stdout, r.stdout)
        r = run("show", "setup", "Classification")
        check("show setup FIELD", "sharing.md" in r.stdout and "one of: internal, confidential" in r.stdout, r.stdout)
        r = run("show", "nope")
        check("show an unknown schema: exit 2", r.returncode == 2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nkit-schema tests: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


def _raises(fn, words):
    try:
        fn()
    except ks.Invalid as e:
        return words in str(e)
    return False


if __name__ == "__main__":
    sys.exit(main())
