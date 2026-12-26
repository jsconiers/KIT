#!/usr/bin/env python3
"""Kit 1.9.7's small additions for architecture and project work: each a subcommand of a command that was already there.
Made-up documents in throwaway Kits and libraries.

Run: python3 tests/test_small_ideas_197_arch.py
"""
import json

from small197 import check, done, ev, new_kit, put, run

# ---- what the old one did quietly (o17)
home, kit, lib = new_kit(library=True)
old = put(kit / "old.md", "# Ledger system\n\n## Operations\n\nA nightly job reconciles ledger balances with the bank file.\n\nThe system exports a weekly arrears report to the housing team.\n\n"
                          "An overnight batch archives closed cases older than seven years.\n\nUsers log in with a badge.\n")
new = put(kit / "reqs.md", "# Requirements\n\n- REQ-1 The service shall produce the weekly arrears report for the housing team.\n- REQ-2 Users sign in with single sign-on.\n")
rc, out, err = run(home, "kit-holes", "quiet", old, new)
check(rc == 1 and "never mention (2 of 3)" in out and 'a scheduled job: "A nightly job reconciles ledger balances with the bank file."' in out and "archives closed cases" in out,
      "the jobs and housekeeping the old system does that no requirement mentions", out + err)
check("weekly arrears report" not in out.split("found in")[0] and "Users log in" not in out and "3 jobs, feeds, reports and chores found in old.md; 1 is covered by reqs.md" in out,
      "one the requirements cover isn't listed, nor a line that isn't a job, a feed or a report", out)
rc, out, err = run(home, "kit-holes", "quiet", old, old)
check(rc == 0 and "never mention" not in out, "a document set beside itself has nothing quiet", out + err)

# ---- before they ask twice (o18)
run(home, "kit-answers", "keep", "How do I request a firewall change?", "--answer", "Raise a standard change with the network team's form.", "--source", "the network runbook", "--topic", "network")
run(home, "kit-answers", "keep", "Where is the design template?", "--answer", "In the library under templates.", "--source", "the library", "--topic", "documents")
for _ in range(3):
    run(home, "kit-answers", "match", "how do I ask for a firewall change")
rc, out, err = run(home, "kit-answers", "faq")
check(rc == 0 and "**How do I request a firewall change?**" in out and "asked 3 times" in out and "design template" not in out and "## Network" in out, "the questions answered three times, as one page", out + err)
rc, out, err = run(home, "kit-answers", "faq", "--write")
check(rc == 0 and "Drafted: " in out and "faq-2026-12-01.md (1 question)" in out and (kit / "briefs/drafts/faq-2026-12-01.md").exists(), "--write drafts it; nothing is sent", out + err)
rc, out, err = run(home, "kit-answers", "faq", "--min", "9")
check(rc == 0 and "No kept answer has been asked for 9 times yet" in out, "none asked that often yet is said", out + err)

# ---- decision or suggestion? (o52)
mins = put(kit / "minutes.md", "# Sync, 30-Nov-2026\n\n## Discussion\n\nThe team agreed to move the cutover to January.\n\nSam walked through the options.\n\n"
                               "## Decisions\n\n- Use the managed database for phase one.\n- We should probably keep the old reports for now.\n\n## Actions\n\n- Lee to send the plan.\n")
rc, out, err = run(home, "kit-decisions", "unclear", mins)
check(rc == 1 and 'Decision or suggestion? "We should probably keep the old reports for now."' in out and 'says "should probably"' in out, "a hedged line under Decisions", out + err)
check('"The team agreed to move the cutover to January."' in out and "it isn't under Decisions" in out and "managed database" not in out and "Lee to send" not in out and "2 lines for the chair" in out,
      "a line that says agreed outside Decisions; a plain decision and an action are left alone", out)

# ---- a test label on a production drawing (o55)
def drawio(path, labels, page):
    cells = "".join(f'<mxCell id="b{i}" value="{label}" style="rounded=1;" vertex="1" parent="1"><mxGeometry x="0" y="0" width="80" height="40" as="geometry"/></mxCell>' for i, label in enumerate(labels, 1))
    return put(path, f'<mxfile><diagram name="{page}"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>{cells}</root></mxGraphModel></diagram></mxfile>')


d1 = drawio(kit / "orders.drawio", ["Orders API (PROD)", "Orders DB - UAT", "Shared DNS (test)", "Web tier"], "Production overview")
rc, out, err = run(home, "kit-diaglint", "env", d1)
check(rc == 1 and '"Orders DB - UAT" [b2] says test on a production drawing' in out and '"Shared DNS (test)" [b3] says test' in out and "Orders API" not in out and "4 boxes read; 2 to settle" in out,
      "a test label on a production drawing", out + err)
run(home, "kit-diaglint", "env", "clear", "Shared DNS")
rc, out, err = run(home, "kit-diaglint", "env", d1)
check(rc == 1 and "Shared DNS" not in out and "1 to settle" in out and "1 shared service cleared and passed over" in out, "a shared service you've cleared is passed over", out + err)
d2 = drawio(kit / "flow.drawio", ["Queue", "Worker", "Store"], "Page-1")
rc, out, err = run(home, "kit-diaglint", "env", d2)
check(rc == 1 and "neither the drawing nor a single box says which environment this is" in out, "a drawing that names no environment at all", out + err)
rc, out, err = run(home, "kit-diaglint", "env", d2, "--is", "production")
check(rc == 0 and "0 to settle" in out, "told which it is, a drawing with no other label passes", out + err)

# ---- two options, one supplier (o57)
paper = put(kit / "options.md", "# Hosting options\n\n## Option A: managed database\n\nRuns on Azure SQL with Entra ID for sign-in.\n\n## Option B: build our own\n\nSQL Server on our own hosts, "
                                "patched by the platform team.\n\n## Option C: another cloud\n\nAurora on AWS.\n\n## Recommendation\n\nOption A.\n")
rc, out, err = run(home, "kit-vendors", "rests", paper)
check(rc == 1 and "2 options rest on Microsoft" in out and "Option A: managed database (azure, entra)" in out and "1 supplier sits under more than one" in out and "Option B: build our own (sql server)" in out, "two options that rest on one supplier", out + err)
check("Named under one only: Amazon." in out and "3 options read" in out, "a supplier under one option only is named apart", out)
rc, out, err = run(home, "kit-vendors", "rests", paper, "--suppliers", "Acme Hosting: our own hosts; Globex: nothing-here")
check(rc == 1 and "Acme Hosting" in out, "your own suppliers count too", out + err)
check(run(home, "kit-vendors", "rests", mins)[0] == 1 and "couldn't find two options" in run(home, "kit-vendors", "rests", mins)[2], "a paper with no options says so")

# ---- say it to the CFO (o58)
design = put(kit / "atlas-gds.md", "# Atlas design\n\n## 1 Summary\n\nAtlas replaces the ledger system with a managed service. It serves 400 staff across three sites.\n\n## 2 Cost\n\n"
                                   "The build costs $1.2M over two years, against $350k a year to keep the old system.\n\nLicence fees fall by a third.\n\n## 3 Recovery\n\n"
                                   "The RTO is 4 hours and the Recovery Point Objective (RPO) is 15 minutes.\n\n## 4 Decision\n\nWe request approval of $1.2M and an RTO of 4 hours.\n\n"
                                   "We chose the managed database because the team is small.\n\nThe service will be hosted on the primary site with a warm standby.\n")
rc, out, err = run(home, "kit-onepager", "cfo", design)
lines = out.splitlines()
check(rc == 1 and lines[0] == "# atlas-gds, money first" and lines.index("## The money") < lines.index("## What it is") < lines.index("## What you're asked to decide"), "the money first, then what it is, then what's asked", out + err)
check("The build costs $1.2M over two years" in out.split("## What it is")[0] and "Atlas replaces the ledger system" in out and "We request approval of $1.2M" in out, "the design's own sentences, in a CFO's order", out)
check("- RTO: used 1 time above and never spelled out in the document" in out and "- RPO" not in out, "a short form never spelled out still needs a sentence; one that is doesn't", out)
rc, out, err = run(home, "kit-onepager", "cfo", design, "--write")
check("Drafted: " in out and "cfo-atlas-gds.md" in out and (kit / "briefs/drafts/cfo-atlas-gds.md").exists(), "--write drafts it", out + err)

# ---- a practice round for a new architect (o59)
rc, out, err = run(home, "kit-rehearse", "practice", design)
check(rc == 0 and "[Decision 1: what would you decide here, and why?]" in out and "[Decision 2:" in out and "We chose the managed database" not in out and "2 decisions taken out" in out,
      "the design with its decisions taken out", out + err)
check("The build costs $1.2M over two years" in out, "the rest of the design is all there", out)
mine = put(kit / "mine.txt", "1: a managed database, for the small team\n")
rc, out, err = run(home, "kit-rehearse", "practice", design, "--mine", mine)
check(rc == 0 and "Yours:        a managed database, for the small team" in out and "The design's: We chose the managed database because the team is small." in out and "(nothing written)" in out
      and "2 decisions; you wrote 1" in out, "yours beside the design's afterward", out + err)
rc, out, err = run(home, "kit-rehearse", "practice", design, "--write")
check((kit / "briefs/drafts/practice-atlas-gds.md").exists() and "We chose" in (kit / "briefs/drafts/practice-atlas-gds-key.md").read_text(), "--write saves the round and its key apart", out + err)
check(run(home, "kit-rehearse", "practice", mins)[0] == 1, "a paper that states no decision has nothing to take out")

# ---- the number everything rests on (n11)
proj = lib / "artifacts/atlas"
put(proj / "facts.md", "# Fact sheet: atlas\n\n| Key | Value | Unit | Aliases | Source | Agreed | By (role) | Superseded |\n|---|---|---|---|---|---|---|---|\n"
                       "| staff | 400 | users | users; headcount | HR export | 01-Mar-2026 | HR lead | |\n| sites | 3 | | | | | | |\n| peak orders | 900 | | | Ops report | 20-Nov-2026 | Ops lead | |\n")
put(proj / "drafts/atlas-gds-v1.md", "# Atlas GDS\n\n## 2 Sizing\n\nWith 400 staff the web tier is sized for 400 users, which gives a total of 8 cores.\n\n## 3 Cost\n\nLicences for 400 staff cost $90k per year.\n\n"
                                     "## 4 Sites\n\nThe service runs at 3 sites.\n")
put(proj / "drafts/atlas-ia-v1.md", "# Atlas IA\n\n## 1 Scope\n\nAll 400 staff are in scope.\n")
rc, out, err = run(home, "kit-facts", "rests", "atlas")
body = out.splitlines()
check(rc == 1 and body[1].startswith("  staff = 400 users: used in 3 sections of 2 drafts, 2 of them a sum or a cost"), "the figure the most rests on comes first, with where it's used", out + err)
check("from HR export, by HR lead, agreed 01-Mar-2026. CHECK: last checked 275 days ago" in out and "sites = 3" in out and "CHECK: no source, nobody named for it, never dated" in out,
      "who gave each and when it was last checked; an old or unsourced one is marked", out)
check("peak orders" not in out and "2 drafts read" in out, "a figure no draft names isn't one anything rests on", out)

# ---- the first hour of an outage (n14)
gds = put(kit / "orders-gds.md", "# Orders\n\n## 5 Failure modes\n\nIf the database fails over, users see a read-only page for up to five minutes.\n\n## 6 Operations\n\n"
                                 "The on-call engineer is paged; escalation is to the service owner, Jo Bloggs (jo@example.com).\n")
rc, out, err = run(home, "kit-recovery", "card", gds)
check(rc == 1 and "- If the database fails over, users see a read-only page for up to five minutes. (5 Failure modes, paragraph 1)" in out, "what users would see, in the design's own words", out + err)
check("## What to look at first\n\n- ______________________________ (NOT IN THE DESIGN: fill this in before go-live)" in out, "a gap is left blank and marked", out)
check("escalation is to the service owner" in out and "jo@example.com" not in out and "[address]" in out or "[left out]" in out, "whom to call by role, with an address left out", out)
rc, out, err = run(home, "kit-recovery", "card", gds, "--write")
check("Gaps: what to look at first." in out and (kit / "briefs/drafts/outage-card-orders-gds.md").exists(), "--write drafts the card and names the gaps", out + err)

# ---- requirements nobody tested (n15)
put(proj / "drafts/atlas-ia-v2.md", "# Atlas IA\n\n## 3 Requirements\n\n- REQ-1 The service signs users in with single sign-on.\n- REQ-2 The service keeps an audit trail.\n- REQ-3 The service exports a monthly report.\n")
put(proj / "drafts/atlas-gds-v2.md", "# Atlas GDS\n\n| Version | Date | Change |\n|---|---|---|\n| 2 | 20-Nov-2026 | Sign-in redesigned |\n\n## 2 Sign-in\n\nREQ-1 is met by the identity service.\n\n"
                                     "## 3 Audit\n\nREQ-2 is met by the audit log.\n\n## 4 Reports\n\nREQ-3 is met by the report job.\n")
put(proj / "atlas-test-plan-v1.md", "# Test plan\n\n| Test | Requirement | Result |\n|---|---|---|\n| TC-1 | REQ-1 | Passed 10-Nov-2026 |\n| TC-2 | REQ-2 | Passed 25-Nov-2026 |\n| TC-3 | REQ-3 | not run |\n")
rc, out, err = run(home, "kit-trace", "atlas", "--untested")
check(rc == 1 and "REQ-1: last result 10-Nov-2026, before the design changed (20-Nov-2026)" in out and "REQ-3: no result recorded for TC-3" in out and "REQ-2:" not in out,
      "a result older than the design's last change, and one never recorded; a fresh pass is fine", out + err)
check("3 of 3 requirements have a test case; 2 of those have no result that stands" in out and "the latest date in its version history" in out, "and it says what it went by", out)
rc, out, err = run(home, "kit-trace", "atlas", "--untested", "--json")
check(rc == 1 and [r["id"] for r in json.loads(out)["untested"]] == ["REQ-1", "REQ-3"], "as JSON", out + err)

# ---- the exception that became normal (n16)
head = "| ID | Policy and section | System or design | Reason | Compensating controls | Owner (role) | Approver (role) | Granted | Expiry | Review frequency | Last reviewed | Status | Ticket | Evidence |\n" + "|---|" * 1 + "---|" * 13 + "\n"
row = lambda i, pol, sysname, why, status="granted", ev_="": f"| EXC-{i:04d} | {pol} | {sysname} | {why} | none | DBA lead | CISO | 01-Jan-2026 | 01-Jan-2027 | annual | 01-Jun-2026 | {status} | | {ev_} |\n"  # noqa: E731
put(lib / "compliance/exception-register.md", "# Exception register\n\n" + head
    + row(1, "Security policy v3, section 4.2", "Ledger", "Vendor appliance cannot use TLS 1.3", ev_="renewed 2024; renewed 2025")
    + row(2, "Security policy v3, section 6.1", "Orders", "Legacy batch host has no agent for central logging")
    + row(3, "Security policy v3, section 6.1", "Billing", "No central logging agent exists for the legacy batch host")
    + row(4, "Security policy v3, section 6.1", "Claims", "The legacy batch host cannot run the central logging agent")
    + row(5, "Security policy v3, section 9", "Portal", "Pen test moved by a month"))
rc, out, err = run(home, "kit-exceptions", "normal")
check(rc == 1 and "Ledger has had its exception to Security policy v3, section 4.2 renewed 2 times (EXC-0001)" in out, "an exception renewed more than once, as a question for the standard", out + err)
check("3 designs have needed the same exception to Security policy v3, section 6.1, for one reason" in out and "EXC-0002, EXC-0003, EXC-0004" in out and "EXC-0005" not in out and "2 questions for the owner of the standard" in out,
      "one reason granted to three designs; a one-off isn't a pattern", out)

# ---- a design in ten years (n17)
put(lib / "radar/inventory.csv", "Product,Version,System,Owner,Environment\nPostgres,16.2,db-02,Database engineering,prod\nRed Hat Linux,9.2,app-01,Platform team,prod\nKafka,3.6.1,events-01,,prod\n")
put(lib / "radar/eol.json", [{"product": "Postgres", "cycle": "16", "eol": "2028-11-09", "source": "https://example.org/pg", "checked": "2026-10-01"},
                             {"product": "Red Hat Linux", "cycle": "9", "eol": "2032-05-31", "source": "https://example.org/r", "checked": "2026-10-01"},
                             {"product": "Kafka", "cycle": "3.6", "eol": "2041-01-01", "source": "https://example.org/k", "checked": "2026-10-01"}])
plat = put(kit / "platform-gds.md", "# Platform\n\n## 2 Life\n\nThe service has an expected life of 8 years.\n\n## 5 Hosts\n\nHosts run RHEL 9 and the data sits in Postgres 16. Events flow through Kafka 3.6.\n")
rc, out, err = run(home, "kit-depradar", "--decade", plat)
check(rc == 1 and "an expected life of 8 years (its own words), to 2034" in out and "  2028\n    Postgres 16: support ends 09-Nov-2028; Database engineering would have to replace it (5 Hosts)" in out, "the parts that need replacing in its life, by year, with who", out + err)
check("  2032\n    Red Hat Linux 9: support ends 31-May-2032; Platform team" in out and "2 parts of this design will need replacing before 2034; 1 outlast it" in out and "Kafka" not in out.split("2 parts")[0], "one that outlasts the design isn't listed", out)
rc, out, err = run(home, "kit-depradar", "--decade", plat, "--years", "3", "--json")
check(rc == 1 and [r["what"] for r in json.loads(out)["replace"]] == ["Postgres 16"], "--years overrides the design's own words; as JSON", out + err)

# ---- does anyone use this report? and retiring one (o56, o49)
run(home, "kit-lifecycle", "reports", "add", "Weekly capacity report", "--every", "weekly", "--since", "2026-03-01", "--readers", "Ops lead; Finance partner")
run(home, "kit-lifecycle", "reports", "add", "Monthly risk summary", "--every", "monthly", "--since", "2026-02-01", "--readers", "CISO")
run(home, "kit-lifecycle", "reports", "used", "Monthly risk", "Two servers were patched early", "--on", "2026-11-10")
rc, out, err = run(home, "kit-lifecycle", "reports")
check(rc == 1 and "Weekly capacity report (weekly, since 01-Mar-2026): nothing done because of it is on record. NOTHING TO SHOW in its 9 months: does anyone use it?" in out, "a long-running report with nothing to show", out + err)
check("Monthly risk summary (monthly, since 01-Feb-2026): last led to something 10-Nov-2026: Two servers were patched early" in out and out.count("NOTHING TO SHOW") == 1, "and what was done because of the other", out)
rc, out, err = run(home, "kit-lifecycle", "reports", "retire", "Weekly capacity", "--with", "the capacity dashboard")
check(rc == 0 and "It waits for 2 readers: Ops lead, Finance partner" in out, "retiring a shared report waits for everyone who reads it", out + err)
run(home, "kit-lifecycle", "reports", "heard", "Weekly capacity", "Ops lead", "ok")
rc, out, err = run(home, "kit-lifecycle", "reports", "heard", "Weekly capacity", "Finance partner", "the cost column, which the dashboard lacks")
check(rc == 0 and "Finance partner still needs: the cost column, which the dashboard lacks. Still waiting on Finance partner." in out, "what a reader still needs is kept", out + err)
rc, out, err = run(home, "kit-lifecycle", "reports", "off", "Weekly capacity")
check(rc == 1 and "can't go yet: waiting on Finance partner (needs: the cost column, which the dashboard lacks); it has never been matched against the capacity dashboard" in err, "it can't go until everyone has answered and the two have matched", out + err)
run(home, "kit-lifecycle", "reports", "heard", "Weekly capacity", "Finance partner", "ok")
run(home, "kit-lifecycle", "reports", "matched", "Weekly capacity", "--on", "2026-11-28")
rc, out, err = run(home, "kit-lifecycle", "reports", "off", "Weekly capacity")
check(rc == 0 and "retired. Every reader answered, and it last matched the capacity dashboard on 28-Nov-2026" in out and "Weekly capacity" not in run(home, "kit-lifecycle", "reports")[1], "then it goes, and says when the two last matched", out + err)

# ---- what the handoff missed (o50)
run(home, "kit-handoffs", "add", "Renew the storage contract", "--to", "the procurement lead", "--by", "2026-12-20", "--work", today="2026-11-20")
run(home, "kit-handoffs", "add", "Rotate the service passwords", "--to", "the platform team", "--by", "2026-12-20", "--work", today="2026-11-20")
run(home, "kit-handoffs", "W1", "done", today="2026-11-25")
run(home, "kit-handoffs", "W2", "done", today="2026-11-26")
rc, out, err = run(home, "kit-handoffs", "W1", "reopened", "--missing", "nobody had access to the vendor portal", today="2026-11-28")
check(rc == 0 and "W1: open again, 3 days after it was done. Missing: nobody had access to the vendor portal" in out, "a handoff that came back, with what was missing", out + err)
run(home, "kit-handoffs", "W2", "reopened", "--missing", "no login for the password vault", today="2026-11-30")
rc, out, err = run(home, "kit-handoffs", "missed")
check(rc == 1 and "W1 Renew the storage contract: back after 3 days; missing: nobody had access to the vendor portal" in out and "2 handoffs came back within a week. The most common gap: access (2 of 2)" in out
      and "A change to the page: add a line for access to the note" in out, "what the handoffs missed, and a change to the page", out + err)
check(run(home, "kit-handoffs", "W1", "reopened", "--missing", "x")[0] != 0, "one that's open can't come back again")
check("W1" in run(home, "kit-handoffs", "list", "--work")[1], "the handoff is open on the list again")

# ---- one project, many names (o51)
put(lib / "artifacts/billing/drafts/billing-ia-v1.md", "# Billing IA\n\nBilling depends on Project Phoenix for its sign-in.\n")
rc, out, err = run(home, "kit-project", "alias", "atlas", "Phoenix")
check(rc == 1 and "Phoenix: another name for atlas." in out and "A search for it would also join 1 document from 1 other project: billing (billing-ia-v1.md)" in out, "another name for a project, and what a search would then join", out + err)
rc, out, err = run(home, "kit-project", "alias", "atlas", "Ledger replacement")
check(rc == 0 and "a search for it joins only this one" in out, "a name that's only its own", out + err)
check(run(home, "kit-project", "alias", "billing", "phoenix")[0] == 1 and "already a name for atlas" in run(home, "kit-project", "alias", "billing", "phoenix")[2], "one name, one project")
rc, out, err = run(home, "kit-project", "aliases")
check(rc == 0 and out.strip() == "atlas: Ledger replacement, Phoenix", "the names kept", out + err)
run(home, "kit-project", "alias", "atlas", "Phoenix", "--remove")
check("Phoenix" not in run(home, "kit-project", "aliases", "atlas")[1], "and one taken off")

# ---- what always slips to the next phase (o54)
for stone, what in (("Design complete", "The runbook wasn't written"), ("Design complete", "Pen test not booked"), ("Build complete", "Runbook and support guide still missing"), ("Go-live", "The operations manual is a draft")):
    rc, out, err = run(home, "kit-project", "slipped", "atlas", stone, what)
check(rc == 0 and "atlas, Go-live: crossed unfinished: The operations manual is a draft (documentation)." in out, "what crossed a milestone unfinished, and its kind", out + err)
rc, out, err = run(home, "kit-project", "slipped")
check(rc == 1 and "  Design complete: The runbook wasn't written (documentation); Pen test not booked (security)" in out and "  Every time: documentation crossed all 3 milestones unfinished." in out,
      "by milestone, and the kind that slips every time", out + err)
check("Across what's recorded: documentation at 3 of 3 milestones; security at 1 of 3 milestones" in out, "and across what's recorded", out)

# ---- one question for feedback (o53)
rc, out, err = run(home, "kit-quality", "ask", "gds")
check(rc == 0 and out.strip().endswith("?") and "woken up" in out, "one short question for a design", out + err)
check(run(home, "kit-quality", "ask", "deck")[1] != out and run(home, "kit-quality", "ask", "poem")[0] == 1, "a different one for each kind; a kind with none says so")
run(home, "kit-quality", "ask", "poem", "--set", "Which line would you cut?")
check(run(home, "kit-quality", "ask", "poem")[1].strip() == "Which line would you cut?", "your own question for a kind")
run(home, "kit-quality", "heard", "gds", "The failover section: nobody knows who runs the failover", "--about", "atlas-gds-v2.md")
run(home, "kit-quality", "heard", "gds", "Failover again, it is manual and untested")
rc, out, err = run(home, "kit-quality", "asks")
check(rc == 1 and "gds (2 answers)" in out and "Keeps coming up: failover (2)" in out and "(atlas-gds-v2.md)" in out, "what keeps coming up in the answers", out + err)
check(run(home, "kit-quality", "--json", "--no-write")[0] in (0, 1, 2), "the quality loop itself still runs")

# ---- what this decision closed off (n12)
run(home, "kit-decision-journal", "add", "Database for Atlas", "--chose", "the managed service", "--option", "run our own", "--option", "stay on the old one", "--work", "--write")
rc, out, err = run(home, "kit-decision-journal", "closed", "D-001", "run our own", "--back", "about three months and a rebuilt backup scheme", "--renews", "2027-02-01", today="2026-09-01")
check(rc == 0 and "D-001 Database for Atlas: going back to run our own would now cost: about three months and a rebuilt backup scheme Look again before 01-Feb-2027." in out, "what going back to the option you didn't choose would cost", out + err)
rc, out, err = run(home, "kit-decision-journal", "closed", "D-001", "run our own", "--back", "six months: the data model has moved on")
check(rc == 0 and "On 01-Sep-2026 you said it would cost: about three months and a rebuilt backup scheme" in out, "said again later, the earlier answer is shown beside it", out + err)
rc, out, err = run(home, "kit-decision-journal", "closed", "--due")
check(rc == 1 and "D-001 Database for Atlas: not chosen: run our own" in out and "renews 01-Feb-2027 - LOOK AGAIN" in out, "looked at again before the contract renews", out + err)
rc, out, err = run(home, "kit-decision-journal", "closed", "--brief")
check(rc == 0 and out.splitlines()[0] == "A decision to look at again before a contract renews" and "D-001: renews 01-Feb-2027" in out and "run our own" not in out, "the weekly review's line names the decision, not what it says", out + err)
check(run(home, "kit-decision-journal", "closed", "D-009", "x", "--back", "y")[0] != 0 and "D-001" in run(home, "kit-decision-journal", "list")[1], "a decision that isn't there; the journal itself still lists")

# ---- a milestone with no review booked (n13)
put(kit / "briefs/ppmx/pulse-2026-11-30.json", {"projects": {"p1": {"name": "Atlas ledger"}, "p2": {"name": "Billing refresh"}},
                                                 "key_dates": {"p1/k1": {"project": "p1", "name": "Go-live", "date": "2026-12-20"}, "p2/k2": {"project": "p2", "name": "Production cutover", "date": "2027-01-10"},
                                                               "p2/k3": {"project": "p2", "name": "Steering committee", "date": "2026-12-15"}, "p1/k4": {"project": "p1", "name": "Release 2", "date": "2026-12-05", "done": True}}})
cal = put(kit / "cal.json", [ev("Atlas design review", "2026-12-10", "10:00", "11:00"), ev("Billing sync", "2026-12-12", "10:00", "11:00"), ev("Billing design review", "2027-01-15", "10:00", "11:00")])
rc, out, err = run(home, "kit-meetprep", "unreviewed", "--json", cal)
check(rc == 1 and "10-Jan-2027 Billing refresh: Production cutover (in 40 days): no design review on the calendar before it" in out and "Atlas" not in out.split("pulse-")[0] and "Steering" not in out,
      "a go-live with no review before it; one with a review, a meeting that needs none, and a date that's done are left alone", out + err)
check("nothing was asked of PPM Express" in out and "1 key date in the next 60 days" in out, "and it says it only read what was saved", out)
rc, out, err = run(home, "kit-meetprep", "unreviewed", "--json", cal, "--brief")
check(rc == 0 and out.splitlines()[0] == "A milestone with no review booked [work]" and "- [work] 10-Jan-2027 Billing refresh: Production cutover" in out, "the brief's lines are tagged as work", out + err)
home2, kit2 = new_kit()
check(run(home2, "kit-meetprep", "unreviewed", "--brief")[1] == "" and run(home2, "kit-meetprep", "unreviewed")[0] == 1, "with no snapshot saved, the brief says nothing and the command says why")

done("small ideas for architecture (1.9.7)")
