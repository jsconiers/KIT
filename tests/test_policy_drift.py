#!/usr/bin/env python3
"""The policy drift test (1.8.8): kit_policy_drift and `kit-permissions drift`.

A plain prefix ask rule is caught in its plain form only, and its chained and wrapped forms depend on the permission
mode; a wildcard rule on both sides catches every form; an allow rule that covers every part of a chained form is
reported as drift (with the fix, and the note that the ask rule matches a part); an ask rule the owner moved to allow is
expected, not drift; a Kit ask rule missing from the settings, and an allow rule that shadows it; the splitting of
compound commands (quotes, $(...), backticks); the JSON output, the saved copy for the health score, exit codes, the
installers' short form and POLICY_DRIFT="off"; the doctor's line and the health score's 3 points; and that both
installers run it. Synthetic settings in a temporary home; nothing outside it is read or written.

  python3 tests/test_policy_drift.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SHARED = REPO / "shared"
TOOL = SHARED / "bin/kit-permissions"
sys.path.insert(0, str(SHARED))
import kit_policy_drift as pd  # noqa: E402

P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:900])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-policy-drift-"))
HOME = TMP / "home"
KIT = HOME / "Claude/Agents/kit"
KIT.mkdir(parents=True)
ENV = dict(os.environ, HOME=str(HOME), USERPROFILE=str(HOME), KIT_DIR=str(KIT), PYTHONUTF8="1")


def settings(name, allow=(), ask=(), deny=()):
    p = TMP / f"{name}.json"
    p.write_text(json.dumps({"permissions": {"allow": list(allow), "ask": list(ask), "deny": list(deny)}}))
    return p


def rule(report, r):
    return next((x for x in report["rules"] if x["rule"] == r), None)


def forms(row, status):
    return {x["form"] for x in row["probes"] if x["status"] == status}


try:
    # ---- matching and splitting --------------------------------------------------------------------------------
    ok(pd.matches("rm *", "rm") and pd.matches("rm *", "rm -rf x") and not pd.matches("rm *", "rmdir x"),
       "a trailing ' *' matches the bare command and is a word boundary")
    ok(pd.matches("ls:*", "ls -la") and pd.matches("*osascript*", "bash -c 'osascript -e x'")
       and pd.matches("git push", "git push") and not pd.matches("git push", "git push origin"),
       "legacy :*, wildcards on both sides, and exact rules")
    ok(pd.parts("D=$(mktemp -d); osascript -e x") == ["D=$(mktemp -d)", "osascript -e x", "mktemp -d"],
       "the 23-Oct command splits into its parts, the substitution as a part of its own")
    ok(pd.parts('echo "a;b && c" | rm x') == ['echo "a;b && c"', "rm x"], "operators inside quotes don't split")
    ok(pd.parts("echo `rm x`")[-1] == "rm x", "backticks are a part of their own")
    ok(pd.proposed_rule("osascript *") == "Bash(*osascript*)" and pd.proposed_rule("git push") == "Bash(*git push*)",
       "the proposed catch-all has a wildcard on each side")
    ok(pd.proposed_rule("kit-tool *--yes*") == "Bash(*kit-tool*--yes*)",
       "a mid-pattern wildcard: the suggestion keeps the rule's literal parts in order", pd.proposed_rule("kit-tool *--yes*"))
    ok(pd.proposed_rule("kit-tool sub apply *") == "Bash(*kit-tool sub apply*)"
       and pd.proposed_rule("git push * --force*") == "Bash(*git push*--force*)",
       "multi-word rules keep their words, with a wildcard between literal parts")
    ok(pd.proposed_rule("rm:*") == "Bash(*rm*)" and pd.proposed_rule("*") is None,
       "a legacy :* prefix rule, and a bare wildcard has no suggestion")
    ok(all("kitprobe" not in (pd.proposed_rule(r) or "") and pd.PROBE_ARG not in (pd.proposed_rule(r) or "")
           for r in ("kit-tool *--yes*", "rm *", "git push * --force*", "a * b * c")),
       "no probe text ever ends up in a suggestion")
    sug = pd.proposed_rule("kit-tool *--yes*")
    ok(all(pd.matches(sug[5:-1], cmd) for _, cmd in pd.probes("kit-tool *--yes*")),
       "the suggested rule catches every probe of its rule", sug)
    names = [n for n, _ in pd.probes("rm *")]
    ok(len(names) == 13 and {"plain", "after cd &&", "bash -c", "env", "$(...)", "xargs", "python3 -c"} <= set(names),
       "every shape is probed", names)

    # ---- a plain prefix rule vs chained and wrapped probes -------------------------------------------------------
    r = pd.check([settings("plain", ask=["Bash(osascript *)"])], kit_rules=["Bash(osascript *)"])
    row = rule(r, "Bash(osascript *)")
    ok(forms(row, "caught") == {"plain"}, "a prefix ask rule catches only the plain form", forms(row, "caught"))
    ok({"after a variable", "after cd &&", "bash -c", "python3 -c"} <= forms(row, "mode") and not row["slips"],
       "its other forms depend on the permission mode (nothing allows them)")
    ok(r["status"] == "gaps" and row["proposed"] == "Bash(*osascript*)", "status gaps, with the catch-all proposed", r["status"])

    # ---- a wildcard rule covers wrapped forms --------------------------------------------------------------------
    r = pd.check([settings("wild", ask=["Bash(*osascript*)"])], kit_rules=[])
    row = rule(r, "Bash(*osascript*)")
    ok(row["fires_everywhere"] and forms(row, "caught") == set(names), "a wildcard rule catches every form")
    ok(r["status"] == "ok" and r["counts"]["fires_everywhere"] == 1, "status ok", r["counts"])

    # ---- an allow rule that lets a chained form through ----------------------------------------------------------
    r = pd.check([settings("slip", ask=["Bash(kit-x apply *)"], allow=["Bash(kit-x *)"])], kit_rules=[])
    row = rule(r, "Bash(kit-x apply *)")
    slipped = {x["form"] for x in row["slips"]}
    ok({"after cd &&", "after true;", "in a pipe", "$(...)"} <= slipped and "plain" in forms(row, "caught"),
       "an allow rule covering every part lets chained forms through (the plain form still asks)", slipped)
    ok(all(x["allowed_by"] == ["Bash(kit-x *)"] and x["ask_matches_a_part"] == "Bash(kit-x apply *)" for x in row["slips"]),
       "each slip names the allow rule, and that the ask rule matches a part")
    ok(r["status"] == "drift", "status drift", r["status"])
    text = "\n".join(pd.summary_lines(r))
    ok("DRIFT" in text and "Bash(*kit-x apply*)" in text and "documents splitting" in text,
       "the summary shows the drift, the fix, and the caveat", text)
    ok(pd.doctor_line(r)[0] == "warn", "the doctor warns on drift")
    r = pd.check([settings("py", ask=["Bash(rm *)"], allow=["Bash(python3 *)"])], kit_rules=[])
    ok({x["form"] for x in rule(r, "Bash(rm *)")["slips"]} == {"python3 -c"},
       "an allow rule for python3 lets the python3 -c wrapper through")

    # ---- owner-allowed, missing, shadowed ------------------------------------------------------------------------
    r = pd.check([settings("owner", allow=["Bash(osascript *)"], ask=["Bash(rm *)"])],
                 kit_rules=["Bash(osascript *)", "Bash(rm *)"])
    ok(r["owner_allowed"] == ["Bash(osascript *)"] and not r["missing"] and r["status"] != "drift",
       "an ask rule the owner moved to allow is expected, not drift", r["owner_allowed"])
    ok("your decision; expected, not drift" in "\n".join(pd.summary_lines(r)), "and the summary says so")
    ok(pd.doctor_line(r)[0] == "ok", "the doctor doesn't warn about it")

    man = KIT / ".install/manifest.json"
    man.parent.mkdir(parents=True, exist_ok=True)
    man.write_text(json.dumps({"settings": {"added": {"allow": [], "ask": ["Bash(rm *)", "Bash(sudo *)"]}}}))
    r = pd.check([settings("missing", ask=["Bash(rm *)"])], kit_rules=["Bash(rm *)", "Bash(sudo *)"], kit=KIT)
    ok(r["missing"] == ["Bash(sudo *)"] and r["status"] == "drift", "a Kit ask rule missing from an install is drift",
       (r["missing"], r["status"]))
    ok(pd.doctor_line(r)[0] == "warn" and "rerun the installer" in pd.doctor_line(r)[1], "the doctor says to reinstall")
    r = pd.check([settings("shadow", allow=["Bash(sudo:*)"], ask=["Bash(rm *)"])],
                 kit_rules=["Bash(rm *)", "Bash(sudo *)"], kit=KIT)
    ok(r["shadows"] and r["shadows"][0]["rule"] == "Bash(sudo *)" and r["shadows"][0]["allowed_by"] == ["Bash(sudo:*)"],
       "an allow rule covering a missing ask rule's command is a shadow", r["shadows"])
    man.write_text(json.dumps({"settings": {"added": {"allow": ["Bash(osascript *)"], "ask": []}}}))
    r = pd.check([settings("kitallow", allow=["Bash(osascript *)"])], kit_rules=["Bash(osascript *)"], kit=KIT)
    ok(r["missing"] == ["Bash(osascript *)"] and not r["owner_allowed"],
       "an allow rule Kit itself added doesn't count as the owner's")
    man.unlink()
    r = pd.check([settings("defaults")])
    ok(r["counts"]["missing"] > 10, "with no kit_rules it checks the installer's own ask list", r["counts"])
    r = pd.check([TMP / "absent.json"], kit_rules=[])
    ok(r["settings"] == [] and r["counts"]["probed"] == 0, "no settings file: nothing probed, no crash")

    # ---- Kit's own rules (1.8.10): a fresh install has nothing that slips ----------------------------------------
    import kit_setup
    r = pd.check([settings("kit-defaults", allow=kit_setup.ALLOW, ask=kit_setup.ASK)], kit_rules=kit_setup.ASK)
    ok(not r["counts"]["slips"] and not r["shadows"] and r["status"] != "drift" and pd.doctor_line(r)[0] == "ok",
       "Kit's own allow and ask rules: no ask rule slips, so a fresh install reports no drift",
       [x["rule"] for x in r["rules"] if x["slips"]])
    ok({"Bash(*kit-replay*--yes*)", "Bash(*kit-replay*--resend*)", "Bash(*kit-ppmx actions apply*)"}
       <= set(kit_setup.ASK) and "Bash(kit-replay *--yes*)" not in kit_setup.ASK,
       "an ask rule its own command's allow rule covers gets a wildcard on each side")
    old = ["Bash(kit-replay *--yes*)", "Bash(kit-replay *--resend*)", "Bash(kit-ppmx actions apply *)"]
    r = pd.check([settings("kit-upgraded", allow=kit_setup.ALLOW, ask=kit_setup.ASK + old)], kit_rules=kit_setup.ASK)
    ok(not r["counts"]["slips"] and r["status"] != "drift",
       "an install that still has the 1.8.9 forms beside the new ones doesn't drift either",
       [x["rule"] for x in r["rules"] if x["slips"]])

    # ---- the command ---------------------------------------------------------------------------------------------
    def cli(*args, env=ENV):
        p = subprocess.run([sys.executable, str(TOOL), "drift", *args], capture_output=True, text=True, env=env)
        return p.returncode, p.stdout + p.stderr

    slip = settings("cli-slip", ask=["Bash(kit-x apply *)"], allow=["Bash(kit-x *)"])
    good = settings("cli-good", ask=["Bash(*osascript*)", "Bash(*rm*)"])
    settings_before = slip.read_text()
    rc, out = cli("--settings", str(good), "--json", "--no-write")
    j = json.loads(out)
    ok(rc in (0, 1) and j["label"].startswith("a model of Claude Code's matching") and "rules" in j,
       "--json gives the report, labeled as a model", out[:300])
    ok(not (KIT / "briefs/policy-drift.json").exists(), "--no-write saves nothing")
    rc, out = cli("--settings", str(slip))
    ok(rc == 1 and "DRIFT" in out and "not a live prompt test" in out, "drift exits 1 and says it's a model", out)
    saved = KIT / "briefs/policy-drift.json"
    ok(saved.exists() and json.loads(saved.read_text())["status"] == "drift", "the report is saved for the health score")
    rc, out = cli("--settings", str(slip), "--installer")
    ok(rc == 0 and "DRIFT" in out, "the installers' form shows drift but never fails", out)
    cfg = KIT / ".install/shared/morning/config"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text('POLICY_DRIFT="off"\n')
    rc, out = cli("--settings", str(slip), "--installer")
    ok(rc == 0 and "skipped" in out, "POLICY_DRIFT=off skips it in the installers", out)
    cfg.unlink()
    ok(slip.read_text() == settings_before, "the settings file is unchanged by every run above")

    # ---- the health score and the doctor -------------------------------------------------------------------------
    import kit_health as kh
    with_drift = kh.audit(KIT)
    saved.write_text(json.dumps({"status": "ok", "rules": [], "shadows": []}))
    without = kh.audit(KIT)
    ok(round(without["score"] - with_drift["score"], 1) == 3 and any("policy drift" in p for p in with_drift["problems"]),
       "the health score's audit part takes 3 points off for drift", (with_drift, without))

    sys.path.insert(0, str(SHARED))
    import doctor
    doctor.KIT = KIT
    doctor.results.clear()
    doctor.check_policy_drift([slip])
    ok(doctor.results and doctor.results[-1][0] == "warn" and "got round" in doctor.results[-1][2],
       "the doctor warns when an ask rule can slip through", doctor.results)
    doctor.results.clear()
    doctor.check_policy_drift([good])
    ok(doctor.results[-1][0] == "ok", "and is quiet when every rule fires", doctor.results)

    # ---- the installers run it -----------------------------------------------------------------------------------
    sh = (REPO / "platform/mac/install.sh").read_text()
    ps = (REPO / "platform/windows/install.ps1").read_text()
    ok('shared/bin/kit-permissions" drift --installer' in sh, "install.sh runs the drift test")
    ok('"shared\\bin\\kit-permissions") drift --installer' in ps, "install.ps1 runs the drift test")
    ok(sh.index("drift --installer") > sh.index("guardcheck"), "after the guard check, at the end")
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n{P} passed, {F} failed")
sys.exit(1 if F else 0)
