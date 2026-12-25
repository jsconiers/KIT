#!/usr/bin/env python3
"""The small additions of 1.9.3: reading apart from doing, a day of three projects, what a gap needs, owners that changed, what an estimate
rests on, arrows to explain, a standard's first use, a glossary for one draft, print signatures, complimentary copies, returns, opened
packages, lock waits, and what a command costs to keep."""
import json, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from review_cases import ROOT, Kit, case, run_all


def library(k, **docs):
    lib = k.home / "lib"
    (lib / "artifacts/Atlas").mkdir(parents=True, exist_ok=True)
    (lib / "operations").mkdir(exist_ok=True)
    k.put("memory/context/library.md", f"**Library root:** `{lib}`\n")
    for name, text in docs.items():
        (lib / "artifacts/Atlas" / (name.replace("_", "-") + ".md")).write_text(text, encoding="utf-8")
    return lib


@case("I05", "A gap offers only what the tools at hand can do")
def _():
    k = Kit()
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n- [ ] **Print the forms** (10 min) [needs the printer]\n- [ ] **Call the shop** (10 min)\n")
    a = k.run("kit-meetload", "gap", "--minutes", "30", "--with", "laptop")
    b = k.run("kit-meetload", "gap", "--minutes", "30", "--with", "laptop, printer")
    c = k.run("kit-meetload", "gap", "--minutes", "30")
    j = json.loads(k.run("kit-meetload", "gap", "--minutes", "30", "--with", "none", "--as-json")[1])
    return "Print" not in a[1] and "Call" in a[1] and "need the printer" in a[1] and "Print" in b[1] and "needs the printer" in c[1] and j["without"] == ["printer"], (a, b, c, j)


@case("I06", "A day of so many projects says what it puts off, and keeps what's firm")
def _():
    k = Kit()
    row = lambda t, tag, more="", due="21-Dec-2026": f"- [ ] **{t}** [{tag}] (30 min){more}: due {due}\n"
    k.put("QUEUE.md", "# Queue\n\n## Pat\n\n" + row("One", "Atlas") + row("Two", "Birch") + row("Three", "Cedar", due="18-Dec-2026") + row("Four", "Delta", " (firm)") + "- [ ] **Five** (10 min): due 21-Dec-2026\n")
    a = k.run("kit-meetload", "projects", "2")
    j = json.loads(k.run("kit-meetload", "projects", "2", "--json")[1])
    b = k.run("kit-meetload", "projects", "9")
    return (j["projects"] == ["Delta", "Cedar"] and [t["n"] for t in j["put_off"]] == [1, 2] and 5 in j["todos"] and "2 to-dos put off" in a[1] and "1h" in a[1].replace(" ", "")
            and "Nothing has to be put off" in b[1]), (a, j, b)


MAIL = "From: News Desk <news@example.com>\nTo: Pat <pat@example.com>\nDate: Mon 21-Dec-2026 08:00\nSubject: FYI: the December notes\n" + "-" * 40 + "\n{0}\n"


@case("I10", "Reading is counted in minutes, and one that wants something moves to the list")
def _():
    k = Kit()
    f = k.put("mail.txt", MAIL.format("word " * 900))
    a = k.run("kit-triage", "read", f)
    again = k.run("kit-triage", "read", f)
    b = k.run("kit-triage", "read", "act", "1", "Answer the survey")
    c = k.run("kit-triage", "read")
    return "about 4 minutes" in a[1] and "1 message," in again[1] and "Answer the survey" in k.kit.joinpath("QUEUE.md").read_text() and "Nothing waiting" in c[1], (a, again, b, c)


@case("I10B", "A commitment the list doesn't take leaves the message to read")
def _():
    k = Kit()
    f = k.put("mail.txt", MAIL.format("word " * 300))
    k.run("kit-triage", "read", f)
    (k.kit / "QUEUE.md").unlink()
    b = k.run("kit-triage", "read", "act", "1", "Answer it")
    return b[0] == 1 and "1 message" in k.run("kit-triage", "read")[1], b


@case("I13", "A service that changed hands, and the runbook that still names who had it")
def _():
    k = Kit()
    library(k, runbook="# Runbook\n\nFor Orders, escalate to Team Red.\n\nBilling is owned by Team Blue.\n")
    old, new = k.put("a.csv", "Service,Owner\nOrders,Team Red\nBilling,Team Blue\nGone,X\n"), k.put("b.csv", "Owner,Service\nTeam Green,Orders\nteam  blue,Billing\nY,New\n")
    a, b = k.run("kit-cmdb", "owners", old, new), k.run("kit-cmdb", "owners", old, old)
    return a[0] == 1 and "Orders: Team Red to Team Green" in a[1] and "still says Team Red" in a[1] and "Billing:" not in a[1] and b[0] == 0, (a, b)


@case("I14", "Which estimates have nothing finished behind them")
def _():
    k = Kit()
    library(k)
    add = lambda p, scope, eff: k.run("kit-roadmap", "estimates", "add", p, "--scope", scope, "--effort", eff)
    add("Atlas", "move the orders database to the new storage", "40d")
    add("Birch", "move the billing database to the new storage", "20d")
    add("Cedar", "a badge reader for every lobby", "10d")
    f = k.run("kit-roadmap", "finished", "Atlas", "60d")
    a = k.run("kit-roadmap", "basis")
    first = a[1].split("\n")[0]
    return "+50%" in f[1] and first.startswith("Cedar") and "A GUESS" in first and "Atlas took 60d" in a[1] and "Atlas:" not in a[1] and a[0] == 1, (f, a)


@case("I15", "Arrows with no purpose, no direction, or no interface")
def _():
    k = Kit()
    cell = lambda i, more, inner='<mxGeometry x="0" y="0" width="90" height="40" as="geometry"/>': f'<mxCell id="{i}" parent="1" {more}>{inner}</mxCell>'
    edge = lambda i, label, style="": cell(i, f'edge="1" source="a" target="b" value="{label}" style="{style}"', '<mxGeometry relative="1" as="geometry"/>')
    f = k.put("d.drawio", '<mxfile><diagram name="P"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>' + cell("a", 'vertex="1" value="Web"') + cell("b", 'vertex="1" value="Orders"')
              + edge("e1", "Places orders over HTTPS") + edge("e2", "") + edge("e3", "TCP 443") + edge("e4", "Sends receipts", "endArrow=none;") + "</root></mxGraphModel></diagram></mxfile>")
    r = k.run("kit-diaglint", "arrows", f)
    return r[0] == 1 and "4 arrows; 3 to explain" in r[1] and "no label at all" in r[1] and "no purpose" in r[1] and "no direction" in r[1] and "Web [a] to Orders [b]" in r[1], r


@case("I17", "An approved standard nobody has used in two cycles")
def _():
    k = Kit()
    library(k)
    for n, on in (("Queue naming", "2025-06-01"), ("Log format", "2025-06-01"), ("Tag names", "2026-12-01")):
        k.run("kit-lifecycle", "standards", "moved", n, "2", "--on", on)
    u = k.run("kit-lifecycle", "used", "Log format", "--project", "Atlas", "--owner", "Platform lead")
    a = k.run("kit-lifecycle", "unused")
    return "first use" in u[1] and a[0] == 1 and "Queue naming 2" in a[1] and a[1].count("NO USE RECORDED") == 1 and "first used by Atlas" in a[1] and "no use recorded yet" in a[1], (u, a)


@case("I19", "One page with only the terms a draft uses")
def _():
    k = Kit()
    lib = library(k, glossary="| Term | Meaning | Also written | Avoid | Source |\n|---|---|---|---|---|\n| Failover | Moving to the spare copy | | | |\n| Canary | A small first release | | | |\n")
    f = lib / "artifacts/Atlas/brief.md"
    f.write_text("# Brief\n\nThe Recovery Time Objective (RTO) sets the failover plan. The XQZ team agrees. The API is unchanged.\n", encoding="utf-8")
    r = k.run("kit-glossary", "page", f, "--write")
    page = f.with_name("brief-glossary.html")
    return r[0] == 1 and "Failover: Moving" in r[1] and "RTO: Recovery Time Objective" in r[1] and "Canary" not in r[1] and "NO MEANING YET: XQZ" in r[1] and page.is_file() and "XQZ" not in page.read_text(), r


@case("I21", "Blank pages and left-hand chapter openings at each trim")
def _():
    k = Kit()
    r = k.run("kit-author", "signatures", "--pages", "243", "--try", "6x9,5x8", "--chapters", "1,15,33")
    e = k.run("kit-author", "signatures", "--pages", "243", "--chapters", "500")
    small = re.search(r"5 x 8: about (\d+) pages, (\d+) printed, (\d+) blank", r[1])
    return "6 x 9: 243 pages, 256 printed, 13 blank" in r[1] and small and int(small[1]) > 243 and int(small[2]) % 16 == 0 and int(small[2]) - int(small[1]) == int(small[3]) and e[0] == 1, (r, e)


@case("I23", "A second complimentary copy is stopped before it's packed")
def _():
    k = Kit()
    k.run("kit-author", "book", "add", "Sample Title")
    k.run("kit-author", "copies", "Sample Title", "ordered", "5", "--cost", "20")
    give = lambda *a: k.run("kit-author", "courtesy", "Sample Title", "--to", "Alex Green", "--for", "a review", *a)
    a, b, c = give(), give(), give("--again")
    return a[0] == 0 and "4 left" in a[1] and b[0] == 1 and "already" in b[2] and c[0] == 0 and "3 left" in c[1] and "2 complimentary copies, to 1" in k.run("kit-author", "courtesy")[1], (a, b, c)


@case("I38", "A return's receipt and refund are separate steps")
def _():
    k = Kit()
    run = lambda *a: k.run("kit-lent", "returns", *a)
    a = run("add", "Desk lamp", "--to", "Shop", "--by", "12/23", "--with", "bulb, box", "--refund", "40")
    b = k.run("kit-lent", "brief")
    s = run("sent", "1")
    r = run("refunded", "1", "--got", "30")
    return "to pack: Desk lamp, bulb, box, and the label" in a[1] and "Desk lamp goes back" in b[1] and "NO RECEIPT KEPT" in s[1] and "$40.00 to come" in s[1] and r[0] == 1 and "$10.00 less" in r[1], (a, b, s, r)


@case("I40", "What's opened is used first")
def _():
    k = Kit()
    k.run("kit-meals", "add", "Alphabet soup", "--needs", "1 can tomatoes")
    k.run("kit-meals", "add", "Zucchini bake", "--needs", "1 cup sour cream; zucchini")
    k.run("kit-meals", "opened", "Sour cream", "--keeps", "4")
    p = k.run("kit-meals", "plan", "--json", k.put("c.json", []), "--days", "2")
    o = k.run("kit-meals", "opened")
    f = k.run("kit-meals", "finished", "sour cream")
    return "Zucchini bake" in p[1].split("\n")[0] and "uses what's open" in p[1] and "In: Zucchini bake" in o[1] and f[0] == 0 and "Nothing opened" in k.run("kit-meals", "opened")[1], (p, o, f)


@case("I42", "A finding with no case is named")
def _():
    k = Kit()
    r = k.code(f"sys.path.insert(0, {str(ROOT / 'tests')!r})\nimport review_cases as r\nprint(r.missing())")
    return r[1].strip() == "[]", r


@case("I44", "How long commands wait for each other, and what they were doing")
def _():
    k = Kit()
    (k.kit / ".install/logs").mkdir()
    r = k.code("""import kit_ledger, subprocess, sys, time, os
p = kit_ledger.kit_dir() / 'x.json'
kit_ledger.hold(p, desk='kit-first')
q = subprocess.Popen([sys.executable, '-c', "import sys; sys.path.insert(0, sys.argv[1]); import kit_ledger as l; p = l.kit_dir() / 'x.json'; l.hold(p, desk='kit-first'); l.save(p, {'secret': 'QUAGGA'})", sys.path[0]])
time.sleep(2.2)
kit_ledger.release()
q.wait()""")
    w = k.run("kit-logs", "waits")
    log = k.kit / ".install/logs/lock-waits.jsonl"
    return "kit-first" in w[1] and "Holding others up" in w[1] and "QUAGGA" not in log.read_text() and "x.json" not in log.read_text(), (r, w)


@case("I49", "What keeping a command costs, side by side")
def _():
    k = Kit()
    r = k.run("kit-commands", "cost", "kit-lent", "kit-meals", "--json", "--root", ROOT)
    a, b = json.loads(r[1])
    n = k.run("kit-commands", "cost", "kit-lent", "--root", ROOT)
    return a["lines"] > 50 and b["lines"] > a["lines"] / 4 and "test_small_ideas_193.py" in a["tests"] and "Lines of its own" in n[1] and k.run("kit-commands", "cost", "kit-nothing")[0] == 1, (r, n)


if __name__ == "__main__":
    sys.exit(run_all())
