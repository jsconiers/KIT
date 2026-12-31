#!/usr/bin/env python3
"""Tests for kit-docsite, the personal how-to site: init from the template (and refusing a folder that has a site or
isn't empty), new (a page from the template, the nav line, no overwrite, no section outside docs/), build with a fake
build tool (Kit's docs copied with their links rewritten, a missing one left out, the glossary copied and personal
notes never read, the template's offline shim and no web fonts), outside-fetch detection and DOCSITE_ALLOW_HOSTS, check
(front matter, stale pages, raw HTML outside code, secret-shaped strings), --brief silent when all's well, a missing
build tool (nothing installed, the pinned hint, exit 1), status --json, and the morning-run hooks on both platforms.
Synthetic folders; nothing installed.

  python3 tests/test_docsite.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
TOOL = REPO / "shared/bin/kit-docsite"
P = F = 0


def ok(cond, name, detail=""):
    global P, F
    if cond:
        P += 1
        print("ok  ", name)
    else:
        F += 1
        print("FAIL", name, str(detail)[:1500])


TMP = pathlib.Path(tempfile.mkdtemp(prefix="kit-docsite-"))
KIT = TMP / "kit"
SRC = TMP / "kitsrc"
VENV = TMP / "venv"
SITE = TMP / "site-folder"
(KIT / "memory/personal").mkdir(parents=True)
(KIT / ".install/shared/morning").mkdir(parents=True)
(KIT / "memory/glossary.md").write_text(
    "# Glossary\n\n- **IA**: impact assessment\n\n## Personal\n\n- **CHURCHX**: a personal term\n\n### Church\n\n"
    "- **SUBX**: under the personal section\n\n## Work\n\n- **GDS**: design specification\n"
    "- **TAGX**: a tagged line [personal]\n\n```\n# not a heading\n```\n\n## Money matters\n\n- **MONEYX**: x\n")
(KIT / "memory/personal/glossary.md").write_text("# Personal\n\n- **PRIVATE-TERM**: never copy\n")
(KIT / ".install/shared/morning/config").write_text('OWNER_NAME="Alex"\n')
(SRC / "docs").mkdir(parents=True)
(SRC / "README.md").write_text("# Kit\n\nSee [install](INSTALL.md), [install top](INSTALL.md#top), [design](DESIGN.md) and "
                               "[overview](docs/OVERVIEW.md). Not [this](https://example.com/INSTALL.md).\n")
(SRC / "INSTALL.md").write_text("# Install\n\nBack to [readme](README.md).\n")
(SRC / "docs/OVERVIEW.md").write_text("# Overview\n\nUp: [design](../DESIGN.md).\n")
# DESIGN.md deliberately missing.

# Pages and a stylesheet that load from outside in the ways an HTML-tag scan alone would miss (FAKE_CSS).
LOADS = TMP / "loads"
(LOADS / "assets").mkdir(parents=True)
(LOADS / "assets/x.css").write_text('@import url("https://fonts.googleapis.com/css2?family=Roboto");'
                                    "body{background:url(https://cdn.example.net/bg.png)}"
                                    ".i{background:url(data:image/png;base64,AAA)}")
(LOADS / "y.html").write_text('<link rel="shortcut icon" href="https://ico.example.net/fav.ico">'
                              '<img srcset="https://img.example.net/a.png 1x, https://img.example.net/b.png 2x">'
                              "<div style=\"background:url('https://bg.example.net/x.png')\">x</div>"
                              '<style>@import "https://css.example.net/y.css";</style>'
                              '<a href="https://example.com/">a link</a>')

# A fake zensical: writes site/index.html from docs (plus a page that loads from outside when asked).
(VENV / "bin").mkdir(parents=True)
FAKE = VENV / "bin/zensical"
FAKE.write_text(f"""#!{sys.executable}
import os, pathlib, sys
if "--version" in sys.argv:
    print("0.1.6"); sys.exit(0)
if os.environ.get("FAKE_FAIL"):
    print("boom", file=sys.stderr); sys.exit(3)
import shutil
shutil.rmtree("site", ignore_errors=True)
site = pathlib.Path("site"); site.mkdir()
(site / "index.html").write_text('<html><head><script src="assets/javascripts/bundle.js"></script>'
    '<link rel="stylesheet" href="assets/main.css"></head><body><a href="https://example.com/">link only</a></body></html>')
if os.environ.get("FAKE_CSS"):
    shutil.copytree(os.environ["FAKE_CSS"], "site", dirs_exist_ok=True)
if os.environ.get("FAKE_OUTSIDE"):
    (site / "x.html").write_text('<script src="https://unpkg.com/thing"></script>'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css">'
        '<img src="https://intranet.example.org/logo.png">')
""")
FAKE.chmod(0o755)
EMPTY = TMP / "nobin"
EMPTY.mkdir()
BASE = dict(os.environ, KIT_DIR=str(KIT), KIT_TODAY="2026-12-10", PYTHONDONTWRITEBYTECODE="1", PATH=str(EMPTY),
            DOCSITE_VENV=str(VENV), DOCSITE_KIT_SRC=str(SRC), DOCSITE_DIR=str(SITE))


def run(*args, **env):
    e = dict(BASE, **env)
    r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, env=e, timeout=120)
    return r.returncode, r.stdout, r.stderr


# ---- init ---------------------------------------------------------------------------------------------------------
rc, out, err = run("init", str(SITE), "--title", "Alex's Notes")
ok(rc == 0 and (SITE / "mkdocs.yml").is_file(), "init makes a site", err)
yml = (SITE / "mkdocs.yml").read_text()
ok("site_name: Alex's Notes" in yml, "init sets the title")
ok("font: false" in yml and "iframe-worker-shim.js" in yml and "- offline" in yml, "template: no web fonts, vendored "
   "shim, offline search")
ok((SITE / "docs/assets/javascripts/iframe-worker-shim.js").is_file()
   and (SITE / "docs/assets/javascripts/iframe-worker-LICENSE.txt").is_file(), "shim and its license are copied")
idx = (SITE / "docs/index.md").read_text()
ok("owner: Alex" in idx and "reviewed: 10-Dec-2026" in idx and "OWNER" not in idx, "init fills owner and date")
rc, out, err = run("init", str(SITE))
ok(rc == 2 and "already has a site" in err, "init refuses a folder with a site", err)
busy = TMP / "busy"
busy.mkdir()
(busy / "x.txt").write_text("x")
rc, out, err = run("init", str(busy))
ok(rc == 2 and "isn't empty" in err, "init refuses a non-empty folder", err)

# ---- new ----------------------------------------------------------------------------------------------------------
rc, out, err = run("new", "How to Reset the VPN")
page = SITE / "docs/how-to/how-to-reset-the-vpn.md"
ok(rc == 0 and page.is_file(), "new makes a page", err)
pt = page.read_text()
ok("title: How to Reset the VPN" in pt and "reviewed: 10-Dec-2026" in pt and "owner: Alex" in pt
   and "# How to Reset the VPN" in pt, "new fills title, date, owner, heading")
ok("- How to Reset the VPN: how-to/how-to-reset-the-vpn.md" in out, "new prints the nav line", out)
rc, out, err = run("new", "How to Reset the VPN")
ok(rc == 2 and "already exists" in err, "new never overwrites", err)
rc, out, err = run("new", "Map \\\\files\\share")
pg = SITE / "docs/how-to/map-files-share.md"
ok(rc == 0 and pg.is_file() and 'title: "Map \\\\\\\\files\\\\share"' in pg.read_text()
   and "# Map \\\\files\\share" in pg.read_text(), "a backslash in a title is text (quoted in front matter)", err)
rc, out, err = run("new", "VPN: reset the client")
pg = SITE / "docs/how-to/vpn-reset-the-client.md"
ok(rc == 0 and 'title: "VPN: reset the client"' in pg.read_text(), "a title with a colon is quoted", pg.read_text())
ok('- "VPN: reset the client": how-to/vpn-reset-the-client.md' in out, "the nav line quotes it too", out)
for f in ("map-files-share", "vpn-reset-the-client"):
    (SITE / f"docs/how-to/{f}.md").unlink(missing_ok=True)
rc, out, err = run("init", str(TMP / "colon-site"), "--title", "Ops: notes")
ok(rc == 0 and 'site_name: "Ops: notes"' in (TMP / "colon-site/mkdocs.yml").read_text()
   and "# Ops: notes" in (TMP / "colon-site/docs/index.md").read_text(), "init quotes a title with a colon", err)
rc, out, err = run("new", "Escape", "--section", "../../etc")
ok(rc == 2 and "under docs/" in err, "new refuses a section outside docs/", err)

# ---- build --------------------------------------------------------------------------------------------------------
rc, out, err = run("build")
ok(rc == 0 and (SITE / "site/index.html").is_file(), "build runs the tool", err + out)
ok("(3 Kit docs copied)" in out, "build reports the Kit docs copied", out)
readme = (SITE / "docs/kit/kit-readme.md").read_text()
ok("](kit-install.md)" in readme and "](kit-overview.md)" in readme, "links between Kit docs are rewritten", readme)
ok("](kit-install.md#top)" in readme, "a link with an anchor is rewritten", readme)
ok("](DESIGN.md)" in readme, "a link to a missing doc is left alone", readme)
ok("https://example.com/INSTALL.md" in readme, "outside links are left alone", readme)
ok("](kit-readme.md)" in (SITE / "docs/kit/kit-install.md").read_text(), "the reverse link is rewritten")
ok(not (SITE / "docs/kit/kit-design.md").exists(), "a missing Kit doc is left out")
kidx = (SITE / "docs/kit/index.md").read_text()
ok("[Overview](kit-overview.md)" in kidx and "kit-design.md" not in kidx, "the Kit index lists only what's there")
ok("Generated" in readme and "Edit the source" in readme, "generated pages say so")
gl = (SITE / "docs/reference/glossary.md").read_text()
ok("impact assessment" in gl and "PRIVATE-TERM" not in gl, "glossary copied; personal notes never read")
ok("design specification" in gl and "## Work" in gl and "# not a heading" in gl, "the glossary's shared sections are kept",
   gl)
ok(not any(t in gl for t in ("CHURCHX", "SUBX", "TAGX", "MONEYX", "## Personal")),
   "the glossary's personal sections (and a subsection under one) and [personal] lines stay out", gl)
ok(not (TMP / "site-folder/docs/kit/kit-old.md").exists(), "build starts docs/kit clean")
(SITE / "docs/kit/kit-old.md").write_text('---\ntitle: Kit old\n---\n\n!!! note "Generated"\n    Copied from `OLD.md` by kit-docsite. Edit the source, not this page.\n')
run("build")
ok(not (SITE / "docs/kit/kit-old.md").exists(), "old generated pages are removed")

rc, out, err = run("build", "--brief")
ok(rc == 0 and out.strip() == "", "--brief is silent when all's well", out)

# ---- outside fetches ----------------------------------------------------------------------------------------------
rc, out, err = run("build", FAKE_OUTSIDE="1")
ok(rc == 1 and "unpkg.com/thing" in out and "fonts.googleapis.com" in out, "build reports outside fetches", out)
ok("example.com/\"" not in out and "link only" not in out, "plain links aren't fetches")
rc, out, err = run("check", "--json", FAKE_OUTSIDE="1", DOCSITE_ALLOW_HOSTS="example.org")
data = json.loads(out)
ok(not any("intranet.example.org" in u for u in data["outside_fetches"]), "DOCSITE_ALLOW_HOSTS covers subdomains")
ok(any("unpkg.com" in u for u in data["outside_fetches"]), "other hosts still reported")
rc, out, err = run("build", FAKE_CSS=str(LOADS))
data = json.loads(run("check", "--json")[1])
got = " ".join(data["outside_fetches"])
ok(all(h in got for h in ("fonts.googleapis.com", "cdn.example.net/bg.png", "ico.example.net", "img.example.net/a.png",
                          "img.example.net/b.png", "bg.example.net", "css.example.net")),
   "CSS @import and url(), a two-word rel, srcset, style attributes and <style> are loads", data["outside_fetches"])
ok("data:image" not in got and "example.com/" not in got, "data: URLs and plain links aren't outside fetches", got)
rc, out, err = run("build", "--brief", FAKE_OUTSIDE="1")
ok(rc == 0 and out.startswith("How-to site\n") and "outside fetch" in out, "--brief reports findings", out)
run("build")

# ---- check --------------------------------------------------------------------------------------------------------
rc, out, err = run("check")
ok(rc == 0 and "No findings" in out, "a fresh site has no findings", out)
(SITE / "docs/how-to/bad.md").write_text("# No front matter\n\n<div>raw</div>\n")
(SITE / "docs/how-to/old.md").write_text("---\ntitle: Old\ntags: [x]\nowner: A\nreviewed: 01-Jan-2026\n---\n"
                                         "```html\n<div>in code is fine</div>\n```\n")
(SITE / "docs/how-to/leak.md").write_text("---\ntitle: L\ntags: [x]\nowner: A\nreviewed: 10-Dec-2026\n---\n"
                                          "token ghp_" + "a" * 36 + "\n")
(SITE / "docs/how-to/half.md").write_text("---\ntitle: H\nreviewed: tomorrow\n---\nok\n")
rc, out, err = run("check")
ok(rc == 1, "check exits 1 on findings", out)
ok("how-to/bad.md: no front matter" in out and "how-to/bad.md: raw HTML" in out, "no front matter and raw HTML", out)
ok("how-to/old.md: not reviewed in 180 days" in out and "old.md: raw HTML" not in out, "stale page; HTML in code ok",
   out)
ok("how-to/leak.md: a secret-shaped string" in out and "ghp_" not in out, "secret-shaped string, not echoed", out)
ok("half.md: front matter lacks tags, owner" in out and "half.md: reviewed date not DD-Mmm-YYYY" in out,
   "missing keys and a bad date", out)
rc, out, err = run("check", DOCSITE_STALE_DAYS="400")
ok("old.md" not in out, "DOCSITE_STALE_DAYS moves the line", out)
ok(not any("_templates" in line for line in out.splitlines()), "the template isn't checked")
for f in ("bad", "old", "leak", "half"):
    (SITE / f"docs/how-to/{f}.md").unlink()

# ---- failures -----------------------------------------------------------------------------------------------------
rc, out, err = run("build", FAKE_FAIL="1")
ok(rc == 1 and "build failed" in err and "boom" in err, "a failed build says why", err)
rc, out, err = run("build", "--brief", FAKE_FAIL="1")
ok(rc == 1 and "build failed" in out, "--brief reports a failed build", out)
rc, out, err = run("build", DOCSITE_VENV=str(TMP / "none"))
ok(rc == 1 and "zensical==0.1.6" in err and "Nothing is installed" in err, "no tool: pinned hint, nothing installed",
   err)
ok(not (TMP / "none").exists(), "no environment is created")
rc, out, err = run("build", DOCSITE_DIR="")
ok(rc == 2 and "DOCSITE_DIR" in err, "no folder set: says how", err)
rc, out, err = run("build", "--dir", str(busy))
ok(rc == 2 and "no mkdocs.yml" in err, "a folder without a site: says how", err)

# ---- status -------------------------------------------------------------------------------------------------------
rc, out, err = run("status", "--json")
st = json.loads(out)
ok(rc == 0 and st["tool"] == "zensical" and st["tool_version"] == "0.1.6" and st["last_build"], "status --json", out)
ok(st["refresh_in_morning_run"] is False, "morning refresh off by default")
rc, out, err = run("status", DOCSITE_REFRESH="on")
ok("rebuilds it" in out and "zensical (0.1.6)" in out, "status text", out)

# ---- the morning runs and the registry ----------------------------------------------------------------------------
mac = (REPO / "platform/mac/morning/run.sh").read_text()
win = (REPO / "platform/windows/morning/run.ps1").read_text()
sys.path.insert(0, str(REPO / "shared"))
import kit_producers  # noqa: E402  (both runners start the brief's sections from this one table; 1.9.0)
p = kit_producers.BY_NAME["docsite"]
ok(p.run == ["kit-docsite", "build", "--brief"] and p.switch == ("DOCSITE_REFRESH", "off") and p.modes == ("morning",), "in the morning run, off by default")
ok(all("kit-briefprep" in t and '"sections"' in t or "kit-briefprep\" sections" in t for t in (mac, win)), "and both runners use the table")
reg = json.loads((REPO / "shared/commands.json").read_text())
ok(any(c.get("name") == "kit-docsite" for c in (reg.get("commands") or reg if isinstance(reg, list) else
                                                   reg.get("commands", []))), "kit-docsite is in the registry")
ent = next(c for c in reg["commands"] if c.get("name") == "kit-docsite")["session"]
ok("*" not in ent["allow"] and not any(p.startswith("build") for p in ent["allow"])
   and {"build", "build *"} <= set(ent["ask"]), "a session asks before build (it runs the site's tool)", ent)
ks = (REPO / "shared/kit_setup.py").read_text()
ok('"Bash(kit-docsite *)"' in ks.split("RETIRED_ALLOW =")[1] and '"Bash(kit-docsite build *)"' in ks,
   "the broad rule is retired; build is an ask rule")
cfg = (REPO / "shared/morning/config.example").read_text()
ok('DOCSITE_REFRESH="off"' in cfg and 'DOCSITE_DIR=""' in cfg, "config example has the keys")
schema = json.loads((REPO / "shared/schema/config.schema.json").read_text())
ok(all(k in schema["properties"] for k in ("DOCSITE_DIR", "DOCSITE_REFRESH", "DOCSITE_VENV", "DOCSITE_TOOL",
                                            "DOCSITE_KIT_SRC", "DOCSITE_ALLOW_HOSTS", "DOCSITE_STALE_DAYS")),
   "schema has the keys")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{P} passed, {F} failed")
sys.exit(1 if F else 0)
