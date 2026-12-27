#!/usr/bin/env python3
"""Kit 1.9.9, the architect's desk: what needs what from the diagrams and the CMDB too, an outage rehearsed on paper, your own
questions for the disagreement check, a consent agenda by section, how close a rehearsal was, what the board asks most, the sections
that keep coming back, and a runbook step with no owner. Throwaway Kits and libraries; every name is made up.

Run: python3 tests/test_arch_199.py
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import BIN, REPO, SHARED, check, done, new_kit, put, run, tmp  # noqa: E402,F401
import kit_boardasks  # noqa: E402
import kit_dependsmore as more  # noqa: E402
import kit_disagree  # noqa: E402
import kit_partsign  # noqa: E402

DRAW = '''<mxfile><diagram name="Overview"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>
<mxCell id="a" value="Reports portal" vertex="1" parent="1"/><mxCell id="b" value="Billing service" vertex="1" parent="1"/><mxCell id="c" value="Orders API" vertex="1" parent="1"/>
<mxCell id="d" value="Database" vertex="1" parent="1"/><mxCell id="f" value="Market feed" vertex="1" parent="1"/><mxCell id="g" value="Pricing engine" vertex="1" parent="1"/>
<mxCell id="e1" edge="1" source="a" target="b" value="REST 443" parent="1"/><mxCell id="e2" edge="1" source="b" target="c" value="calls" parent="1"/>
<mxCell id="e3" edge="1" source="c" target="d" value="JDBC" parent="1"/><mxCell id="e4" edge="1" source="f" target="g" value="publishes prices" parent="1"/>
<mxCell id="e5" edge="1" source="g" target="c" style="endArrow=none;" value="" parent="1"/><mxCell id="e6" edge="1" source="a" value="dangling" parent="1"/>
</root></mxGraphModel></diagram></mxfile>'''

# ---------- 19: what needs what, from the diagrams and the CMDB too ----------
print("what needs what, without being handed a runbook")
home, kit, lib = new_kit(library=True)
put(lib / "artifacts/payments/diagrams/overview.drawio", DRAW)
put(lib / "artifacts/payments/diagrams/.hidden.drawio", "not a diagram")
put(lib / "artifacts/payments/plan.md", "# Plan\n\n- 09-Dec-2026: Reports portal go-live rehearsal\n- 10-Dec-2026: Pricing engine tuning\n- 11-Dec-2026: Ledger close\n")
cal = put(kit / "cal.json", [{"title": "Reports portal demo", "start": "2026-12-08T10:00:00", "end": "2026-12-08T11:00:00"}])
rc, out, err = run(home, "kit-recovery", "outage", "Orders API", "--from", "2026-12-07", "--json", str(cal))
check(rc == 0 and "Known to need it: Billing service; Reports portal (through Billing service)" in out and "08-Dec-2026 10:00  Reports portal demo (Reports portal needs Billing service, which needs Orders API)" in out
      and "09-Dec-2026  payments: 09-Dec-2026: Reports portal go-live rehearsal" in out, "the arrows of a project's diagram say what needs the service, through what, with nothing handed over", out + err)
check("What needs what came from: 3 of the 6 arrows in 1 diagram (left out: 1 with no arrowhead, 1 at a box with no name of its own, 1 not attached at both ends)." in out
      and "An arrow from A to B is read as A needing B, unless its label says data is sent along it." in out, "and it says where that came from, with each kind of arrow it left out and why", out)
rc, out, err = run(home, "kit-recovery", "outage", "Market feed", "--from", "2026-12-07", "--json", str(cal))
check(rc == 0 and "Known to need it: Pricing engine" in out and "Pricing engine tuning (Pricing engine needs Market feed)" in out, "an arrow whose label says data is sent along it is read the other way: the receiver needs the sender", out + err)
rc, out, err = run(home, "kit-recovery", "outage", "Pricing engine", "--from", "2026-12-07", "--json", str(cal))
check(rc == 0 and "Nothing is known to need it beyond its own name" in out and "Market feed" not in out.split("What needs what")[0], "and the sender doesn't need the receiver", out + err)
rc, out, err = run(home, "kit-recovery", "outage", "Orders API", "--from", "2026-12-07", "--json", str(cal), "--no-diagrams")
check(rc == 0 and "Nothing is known to need it beyond its own name" in out and "What needs what came from" not in out and "Reports portal demo" not in out, "--no-diagrams leaves them out, and the answer is 1.9.8's", out + err)
links = put(lib / "exports/links.csv", "Parent,Type,Child\nOrders API,Depends on::Used by,Orders DB\nOrders database,Runs on::Runs,db-cluster-7\nPayroll,Sends data to::Receives data from,Ledger\nX,Owned by::Owns,Y\n")
put(kit / ".install/shared/morning/config", f'CMDB_LINKS="{links}"\n')
rc, out, err = run(home, "kit-recovery", "outage", "db-cluster-7", "--from", "2026-12-07", "--json", str(cal))
check(rc == 0 and "Orders DB" in out and "Orders API (through Orders DB)" in out and "Billing service (through Orders API)" in out and "Reports portal (through Billing service)" in out and "Reports portal demo" in out
      and "3 of the CMDB's 4 links in links.csv (1 of a kind Kit doesn't read: Owned by)" in out,
      "the CMDB's own links join the diagram's arrows: a cluster under a database under an API under a portal, and a kind of link it doesn't read is counted and named", out + err)
rc, out, err = run(home, "kit-recovery", "outage", "Payroll", "--from", "2026-12-07", "--json", str(cal))
check(rc == 0 and "Known to need it: Ledger" in out and "Ledger close (Ledger needs Payroll)" in out, "a link that says data is sent is read as the receiver needing the sender", out + err)
put(lib / "cmdb/snapshots/2026-12-01.csv", "Name,Class,Depends on,Used by\nReports portal,Application,\"Billing service; SSO\",\nSSO,Service,,\"Billing service, Orders API\"\n")
rc, out, err = run(home, "kit-recovery", "outage", "SSO", "--from", "2026-12-07", "--json", str(cal), "--as-json")
doc = json.loads(out) if rc == 0 else {}
check(sorted(doc.get("needs_it", {})) == ["Billing service", "Orders API", "Reports portal"] and [c["took"] for c in doc["sources"]["cmdb"]] == [3, 4] and doc["sources"]["diagrams"]["took"] == 3,
      "the newest snapshot kit-cmdb keeps is read for its link columns (Depends on, Used by), and --as-json says how many links each place gave", out[:500] + err)
rc, out, err = run(home, "kit-recovery", "outage", "SSO", "--from", "2026-12-07", "--json", str(cal), "--no-cmdb", "--no-diagrams")
check(rc == 0 and "Nothing is known to need it beyond its own name" in out, "--no-cmdb leaves the CMDB out", out + err)
rc, out, err = run(home, "kit-recovery", "outage", "SSO", "--links", str(lib / "artifacts/payments/plan.md"), "--json", str(cal))
rc2, out2, err2 = run(home, "kit-recovery", "outage", "SSO", "--links", str(lib / "nope.csv"), "--json", str(cal))
check(rc != 0 and "has no links Kit can read" in err and rc2 != 0 and "can't read the CMDB's links" in err2, "a links file that isn't one, or isn't there, is said in a sentence", err + err2)
g, w, n = more.diagram_graph([lib / "artifacts/payments/diagrams/overview.drawio", lib / "artifacts/payments/plan.md"])
check(g == {"reports portal": {"billing service"}, "billing service": {"orders api"}, "pricing engine": {"market feed"}} and w["orders api"] == "Orders API" and n["unread"] == ["plan.md"] and n["read"] == 1,
      "diagram_graph: who needs whom, each name as the drawing has it, and a file that isn't a diagram counted as unread", (g, n))
check(more.diagram_files(lib) == [lib / "artifacts/payments/diagrams/overview.drawio"] and more.key("Orders DB") == "orders database" and more.key("db-cluster-7") == "db-cluster-7"
      and more.generic("database") and more.generic("users") and not more.generic("orders database"), "only drawings in a project's diagrams/ folder are read, a hidden file isn't, and a box named only for its kind isn't a system")

# ---------- 26: a runbook step with no owner ----------
print("a runbook step with no owner")
runbook = put(lib / "artifacts/orders/Orders API runbook.md", """# Orders API recovery

## Before you start

The network and DNS are already up.

## Database team

1. Restore the Orders database from last night's backup.
2. Promote the standby replica.

## Steps

3. The on-call DBA checks the Orders database against the ledger.
4. Start the Orders API and point it at the Orders database.
5. Tell the service desk that the Orders API is back.
6. Check the dashboards.
""")
rc, out, err = run(home, "kit-recovery", "order", str(runbook), "--owners")
check(rc == 1 and "Steps that name no role (2 of 6): nobody is told it's theirs." in out and '  Step 4: "Start the Orders API and point it at the Orders database."' in out and '  Step 6: "Check the dashboards."' in out
      and "Step 1" not in out.split("Steps that name no role")[1], "steps that name no role are listed, and a step under a heading that names one has that role", out + err)
check("The team map names no roles yet" in out and "Database team, on-call DBA, service desk" in out, "with no roles on the team map it says so, and names the roles the runbook does", out)
rc0, out0, err0 = run(home, "kit-recovery", "order", str(runbook))
check(rc0 == 0 and "no role" not in out0 and "It starts at step 1, and every step has what it needs by the time it runs." in out0, "without --owners the answer is 1.9.8's, and a runbook that starts is still exit 0", out0 + err0)
run(home, "kit-teammap", "duties", "set", "Orders API", "Restore the database", "--owner", "Database team", "--backup", "Platform on-call")
run(home, "kit-teammap", "skills", "has", "Sam Example", "Postgres", "--level", "3", "--role", "Service Desk analyst")
rc, out, err = run(home, "kit-recovery", "order", str(runbook), "--owners")
check(rc == 1 and "Roles it names that nobody on the team map holds (1):" in out and "  on-call DBA: step 3" in out and "service desk:" not in out and "Database team:" not in out and "Sam" not in out,
      "a role nobody on the team map holds is named with its steps; duties' owners and the roles in the skills note both count, and no name leaves that note", out + err)
rc, out, err = run(home, "kit-recovery", "order", str(runbook), "--owners", "--json")
doc = json.loads(out) if out.strip().startswith("{") else {}
check(rc == 1 and [x["step"] for x in doc.get("owners", {}).get("none", [])] == [4, 6] and [x["role"] for x in doc["owners"]["unheld"]] == ["on-call DBA"] and doc["owners"]["held"] == 3 and "under" not in doc["steps"][0],
      "--json carries the same", out[:400] + err)
check(more.roles_in("Ask the on-call DBA to restore it, then tell the Network team and the service desk manager.") == [("on-call DBA", "on-call dba"), ("Network team", "network team"), ("service desk manager", "service desk manager")]
      and more.roles_in("Notify support and the owner.") == [] and more.roles_in("The database administrators restore it.") == [("database administrators", "dba")],
      "roles_in: a role is its word with the words that say which one, a bare 'the owner' names nobody, and a database administrator is the DBA")
check(more.holds("network team", {"network": "Network"}) == "Network" and more.holds("dba", {"dba": "DBA"}) == "DBA" and more.holds("on-call dba", {"platform on-call": "Platform on-call"}) == ""
      and more.holds("service desk", {"service desk analyst": "Service Desk analyst"}) == "Service Desk analyst", "a role is held when the team map has the same words, or all of one's words are in the other")

# ---------- 20: an outage, rehearsed on paper ----------
print("an outage, rehearsed on paper")
design = put(lib / "artifacts/orders/drafts/Orders API GDS v0.3.md", """# Orders API

## Availability

Users see errors on the order page when the Orders API is down. The platform on-call engineer is paged from the health checks dashboard.
""")
put(lib / "artifacts/orders/plan.md", "- 09-Dec-2026: Orders API cutover rehearsal with the Billing service\n")
rc, out, err = run(home, "kit-recovery", "tabletop", "Orders API", "--from", "2026-12-07", "--json", str(cal))
check(rc == 1 and out.startswith("# Tabletop: Orders API away, 07-Dec-2026 to 13-Dec-2026\n") and "## 1. What counted on it" in out and "## 2. Does the runbook start anywhere, and who does each step?" in out
      and "## 3. The first hour" in out and "## Questions for the table" in out, "one packet, three parts and the questions", out[:600] + err)
check("From Orders API runbook.md (found by its name):" in out and "From Orders API GDS v0.3.md (found by its name):" in out and "    Orders API runbook.md: 6 steps" in out and "### What users would see" in out
      and "- Users see errors on the order page when the Orders API is down." in out and "Known to need it: Billing service" in out, "the runbook and the design named for the service are found in the library, and each part is that command's own answer", out)
qs = out.split("## Questions for the table")[1]
check("Reports portal demo on 08-Dec-2026 counted on it: who tells its owner, and what happens to it?" in qs and "Nobody is named for step 4" in qs and "to the on-call DBA, a role nobody on the team map holds: who is that today?" in qs
      and qs.strip().splitlines()[0].startswith("1. "), "each gap becomes a numbered question: the demo that week, the step nobody is named for, the role nobody holds", qs)
check("Sam" not in out and "@" not in out and "Roles only: no name, address or number is in this packet." in out, "roles only")
rc, out, err = run(home, "kit-recovery", "tabletop", "Orders API", "--from", "2026-12-07", "--json", str(cal), "--write")
draft = kit / "briefs/drafts/tabletop-orders-api.md"
check(rc == 1 and out.replace("\\", "/").startswith("Drafted: briefs/drafts/tabletop-orders-api.md.") and "question" in out and draft.is_file() and "## Questions for the table" in draft.read_text(encoding="utf-8"), "--write drafts it in briefs/drafts/, and nothing else", out + err)
rc, out, err = run(home, "kit-recovery", "tabletop", "Ledger", "--from", "2026-12-07", "--json", str(cal))
check(rc == 1 and "No runbook was read: none in the library is named for it. `--runbook FILE` names one." in out and "No design was read: none in the library is named for it." in out
      and "There is no runbook for Ledger that Kit could find: is there one, and where?" in out and "Known to need it" not in out.split("## 2.")[0].replace("Nothing is known to need it", ""),
      "a service with no runbook and no design still gets its packet, and the two gaps are its first questions", out + err)
rc, out, err = run(home, "kit-recovery", "tabletop", "Ledger", "--from", "2026-12-07", "--json", str(cal), "--runbook", str(runbook), "--design", str(design))
check(rc == 1 and "From Orders API runbook.md:" in out and "(found by its name)" not in out, "--runbook and --design name them yourself", out[:900] + err)
rc, out, err = run(home, "kit-recovery", "tabletop")
check(rc != 0 and 'kit-recovery tabletop "SERVICE"' in err, "with no service it says how to ask", out + err)

# ---------- 21: your own questions for the disagreement check ----------
print("your own questions for the disagreement check")
home, kit, lib = new_kit(library=True)
A = put(lib / "artifacts/payments/drafts/Payments IA v0.2.md", """# Payments IA

## Operations

The patch window is Sundays 02:00 to 06:00. Passwords must be at least 14 characters. Data may live in the EU and the UK only.
The RTO is 4 hours. Sessions have an idle timeout of 15 minutes. MFA is required for administrators.

## Options considered

A patch window of Saturdays 22:00 to 23:00 was rejected. Passwords of 8 characters were considered.
""")
B = put(lib / "artifacts/payments/drafts/Payments GDS v0.1.md", """# Payments GDS

## Operations

Maintenance window: Saturday 22:00-23:30. The password policy is a minimum of 12 characters. Customer data is stored in Ireland (EU) and the United States.
The RTO is 4 hours. The idle timeout is 900 seconds. MFA is optional for administrators.
""")
rc, out, err = run(home, "kit-iadrift", "two", str(A), str(B))
check(rc == 0 and "1 thing both state, 0 stated differently" in out and "yours" not in out, "with none of your own, it reads what it always read", out + err)
put(kit / "memory/context/subjects.md", """# My own questions

- patch window: patch window, maintenance window: clock
- password length: password, passphrase: characters
- where data may live: data residency, data may live, data is stored in: place
- idle timeout: idle timeout, session timeout: minutes
- RTO: rto: hours
- a line with no unit
- too short: ab: number
""")
rc, out, err = run(home, "kit-iadrift", "two", str(A), str(B), "--subject", "MFA: MFA, multi-factor: required | optional | not used")
check(rc == 1 and "6 things both state, 4 stated differently." in out, "a line a question: four of yours in the file and one given on the spot are read beside the eleven", out + err)
check('patch window: THEY DISAGREE\n  Payments IA v0.2.md   02:00-06:00 Sun  Operations, paragraph 1: "The patch window is Sundays 02:00 to 06:00."\n  Payments GDS v0.1.md  22:00-23:30 Sat  ' in out
      and "22:00-23:00" not in out, "a clock question reads the window and its day, and not the one a section on options rejected", out)
check("password length: THEY DISAGREE" in out and "14 characters" in out and "12 characters" in out and "8 characters" not in out, "a unit of your own is read as a number of it, by the word that marks it, plural or not", out)
check("where data may live: PARTLY THE SAME (only the first: UK; only the second: Ireland, United States)" in out and "EU, UK" in out, "a place question takes every place the sentence names, and says which only one of them has", out)
check("MFA: THEY DISAGREE" in out and "  required  " in out and "  optional  " in out, "choices are read as the choice the sentence makes", out)
check("Not shown: the same in both: RTO, idle timeout" in out, "15 minutes and 900 seconds are one answer", out)
check("And yours: patch window, password length, where data may live, idle timeout, MFA." in out and "3 of your own questions in memory/context/subjects.md couldn't be read: `kit-precedent answers --subjects` says why each." in out,
      "it says which are yours, and that three lines couldn't be read", out)
rc, out, err = run(home, "kit-precedent", "answers", "--subjects")
check(rc == 1 and "And to 4 of yours (memory/context/subjects.md):" in out and "  password length: marked by password, passphrase; the answer is a number of characters" in out
      and "  patch window: marked by patch window, maintenance window; the answer is a time of day or a window" in out and "Couldn't be read: RTO: Kit already reads that" in out
      and "Couldn't be read: - a line with no unit: it needs three parts with a colon between them" in out and "Couldn't be read: too short: the words that mark it are each three letters or more" in out,
      "kit-precedent answers --subjects lists what it reads, yours with how each is marked, and each line it couldn't read with why", out + err)
rc, out, err = run(home, "kit-precedent", "answers")
check(rc == 0 and "3 questions answered differently, of 5 that any document answers." in out and "password length: 2 answers in 2 documents" in out and "One answer everywhere it's stated: RTO, idle timeout" in out,
      "the same answer to every team now covers your questions across the library", out + err)
rc, out, err = run(home, "kit-precedent", "answers", "password length")
check(rc == 0 and "  12 characters (1)" in out and "  14 characters (1)" in out and "patch window" not in out, "and one of yours can be asked for by its name", out + err)
rc, out, err = run(home, "kit-precedent", "answers", "colour")
check(rc != 0 and "and yours: patch window, password length, where data may live, idle timeout" in err and "memory/context/subjects.md" in err, "a subject nobody reads is refused, with yours in the list and where one is added", err)
rc, out, err = run(home, "kit-iadrift", "two", str(A), str(B), "--subject", "nope")
check(rc != 0 and "--subject nope: it needs three parts with a colon between them" in err, "a --subject that can't be read is refused there and then, since you just typed it", out + err)
mine, bad = kit_disagree.own("- retries: retries, retry: number\n- uptime: availability: %\n- copies: copies, replicas: copies\n- when: backup window: window\n- mode: mode: active | passive\n- x: abc: nothing at all\n- retries: again: number\n")
check([(m["name"], m["kind"], m["unit"]) for m in mine] == [("retries", "number", ""), ("uptime", "pct", ""), ("copies", "count", "copies"), ("when", "clock", ""), ("mode", "choice", ""), ("x", "count", "nothing at all")]
      and len(bad) == 1 and "it's there twice" in bad[0], "own(): what marks the answer decides its kind, and a name given twice is said", (mine, bad))
f = kit_disagree.own_facts("p1", "We keep 3 copies in two regions, with a backup window of 01:30-03:00 on Saturdays; retries were 5 and are now 3.", mine)
got = {x["subject"]: x["shown"] for x in f}
check(got.get("copies") == "3 copies" and got.get("when") == "01:30-03:00 Sat" and "uptime" not in got, "own_facts: the answer nearest the words that mark the question, in the same sentence", got)

# ---------- 22 and 25: sign-off by section, across the documents ----------
print("a consent agenda by section, and the sections that keep coming back")
home, kit, lib = new_kit(library=True)
DOC = "# Payments IA\n\n## 1. Purpose\n\nWhy we do this.\n\n## 2. Scope\n\nWhat is in.\n\n## 3. Recovery\n\nThe RTO is 4 hours.\n\n## 4. Risks\n\nSome risks.\n"
f1 = put(lib / "artifacts/payments/drafts/Payments IA v0.1.md", DOC)
run(home, "kit-signoff", "require", "payments", "ARB chair", "CISO delegate", "--write")
run(home, "kit-signoff", "part", "payments", f1.name, "--by", "ARB chair", "--approve", "Purpose", "--approve", "Scope", "--approve", "Risks", "--return", "Recovery", "--why", "state how the RTO is met", "--write")
rc, out, err = run(home, "kit-signoff", "consent", "--by-section")
check(rc == 0 and "0 sections to approve together, 4 to discuss, in 1 document." in out and "Roles: ARB chair, CISO delegate (the ledger's Required line)" in out and "- 1. Purpose: CISO delegate hasn't ruled on it" in out
      and "- 3. Recovery: ARB chair returned it for: state how the RTO is met; not a word has changed; CISO delegate hasn't ruled on it" in out,
      "a section one required role hasn't ruled on isn't on the consent list, and each says why", out + err)
run(home, "kit-signoff", "part", "payments", f1.name, "--by", "CISO delegate", "--approve", "Purpose", "--approve", "Scope", "--return-rest", "--why", "Name who fails over", "--write")
rc, out, err = run(home, "kit-signoff", "consent", "--by-section")
check(rc == 0 and "2 sections to approve together, 2 to discuss, in 1 document." in out and "To approve together (2 of 4): 1. Purpose; 2. Scope" in out and "To discuss (2):" in out
      and "- 4. Risks: CISO delegate returned it for: Name who fails over; not a word has changed" in out, "sections every required role approved as they are go on the consent list, and only the returned ones are for discussion", out + err)
f2 = put(lib / "artifacts/payments/drafts/Payments IA v0.2.md", DOC.replace("The RTO is 4 hours.", "The RTO is 4 hours, met by a warm standby the platform on-call fails over to.").replace("What is in.", "What is in, and what is out."))
rc, out, err = run(home, "kit-signoff", "consent", "--by-section", "--write")
saved = lib / "consent-agenda-sections-2026-12-01.md"
check(rc == 0 and "## payments: Payments IA v0.2 (Payments IA v0.2.md)" in out and "To approve together (1 of 4): 1. Purpose" in out
      and "- 2. Scope: ARB chair approved it as it was in v0.1, and its words have changed since; CISO delegate approved it as it was in v0.1, and its words have changed since" in out
      and "- 3. Recovery: ARB chair returned it for: state how the RTO is met; it has changed since, so look at it now; CISO delegate returned it for: Name who fails over; it has changed since, so look at it now" in out
      and saved.is_file() and "kit-signoff: saved" in out, "against the next version: an approved section that changed is back for discussion, a returned one that changed is to look at now, and --write saves the agenda", out + err)
rc, out, err = run(home, "kit-signoff", "consent", "--by-section", "--json")
doc = json.loads(out) if rc == 0 else {}
check(doc.get("consent") == 1 and doc.get("discuss") == 3 and doc["documents"][0]["consent"] == ["1. Purpose"] and [d["section"] for d in doc["documents"][0]["discuss"]] == ["2. Scope", "3. Recovery", "4. Risks"], "--json has the same", out[:400])
rc, out, err = run(home, "kit-signoff", "consent")
check(rc == 0 and out.startswith("# Consent agenda, 01-Dec-2026") and "by section" not in out, "without --by-section the agenda is the one by document, as before", out[:300] + err)
home2, kit2, lib2 = new_kit(library=True)
rc, out, err = run(home2, "kit-signoff", "consent", "--by-section")
check(rc != 0 and "no project has sign-offs by section yet" in err, "with nothing ruled on by section it says so", out + err)
f3 = put(lib / "artifacts/orders/drafts/Orders GDS v1.0.md", "# Orders\n\n## 1. Purpose\n\nx\n\n## 2. Recovery\n\ny\n\n## 3. Costs\n\nz\n")
run(home, "kit-signoff", "part", "orders", f3.name, "--by", "ARB chair", "--approve", "Purpose", "--return", "Recovery", "--why", "State how the RTO is met.", "--write")
run(home, "kit-signoff", "part", "orders", f3.name, "--by", "Finance partner", "--return", "Costs", "--why", "show the run cost by year", "--write")
rc, out, err = run(home, "kit-signoff", "part", "--returned")
check(rc == 0 and out.startswith("Sign-offs by section in 2 projects: 11 rulings, 5 of them a return.") and "  1. Recovery: returned 3 times in 2 documents (2 projects), of the 3 times it was ruled on" in out
      and "       State how the RTO is met (2 times)" in out and "       Name who fails over" in out,
      "across every project: the section returned most, in how many documents, of how many rulings, and the reasons given, the same reason counted once however it was typed", out + err)
check('A change to propose to the template: the "Recovery" section comes back more than any other (3 of the 3 times it was ruled on). Say in its guidance what reviewers have asked for: State how the RTO is met; Name who fails over.' in out
      and "Nothing was changed, and the template is yours to change." in out, "and it's put as a change to propose to the template", out)
rc, out, err = run(home, "kit-signoff", "part", "--returned", "orders", "--top", "1", "--json")
doc = json.loads(out) if rc == 0 else {}
check(doc.get("projects") == 1 and doc.get("returned") == 2 and len(doc["sections"]) == 1 and doc["sections"][0]["returned"] == 1, "a project can be named, --top limits the list, and --json gives the counts", out[:300] + err)
rc, out, err = run(home, "kit-signoff", "part", "--returned", "orders")
check(rc == 0 and "Nothing has come back twice yet: one return is a document's own gap, not the template's." in out and "A change to propose" not in out, "one return is nothing to change a template for, and it says so", out + err)
check(kit_partsign.returned([("p", [{"section": "2. Scope", "verdict": "carried", "why": "", "document": "D"}, {"section": "2. Scope", "verdict": "approved", "why": "", "document": "D"}])]) == [],
      "an approval carried forward isn't a new ruling, and a section never returned isn't listed")

# ---------- 23 and 24: how close the rehearsal was, and what the board asks most ----------
print("how close the rehearsal was, and what the board asks most")
home, kit, lib = new_kit(library=True)
design = put(lib / "artifacts/payments/drafts/Payments GDS v0.2.md", "# Payments in two regions\n\nThe ledger replicates to a second region. Failover is manual. The cost of the second region is in the budget.\n")
other = put(lib / "artifacts/orders/drafts/Orders GDS v1.0.md", "# Orders\n\nOrders are routed by region. Failover is automatic.\n")
run(home, "kit-boardasks", "add", "Who pays for the second region?", "How long does a manual failover take at night?", "What happens to in-flight payments during failover?", "Is the ledger's replication lag monitored?",
    "--board", "ARB", "--of", str(design), "--date", "2026-11-20")
run(home, "kit-boardasks", "add", "How long does failover take?", "Who owns the routing rules?", "--board", "ARB", "--of", str(other), "--date", "2026-11-27")
reh = put(kit / "briefs/rehearse/2026-11-18-payments-gds.md", """# Rehearsal: Payments GDS v0.2

## The ten hardest questions

### Q1. Who pays for the second region?

- Where the document answers it: the budget section.

### Q2. How long does a failover take when it is done by hand at night?

- Where the document answers it: not answered.

### Q3. What is the RPO if replication lags?

- Where the document answers it: not answered.

### Q4. Who approves a failover?

- Where the document answers it: not answered.
""")
rc, out, err = run(home, "kit-boardasks", "close", str(reh))
check(rc == 0 and "the board asked 4 questions. The rehearsal had 2, nearly had 0, and missed 2." in out and "  had     Who pays for the second region?" in out
      and "Q2. How long does a failover take when it is done by hand at night? (the document didn't answer it)" in out and "  missed  What happens to in-flight payments during failover?" in out
      and "Rehearsed and not asked (2 of the 4): Q3, Q4." in out and "no model was asked" in out, "kit-boardasks close sets what the board asked of a design beside what its rehearsal wrote", out + err)
rc, out, err = run(home, "kit-boardasks", "close", str(design), "--json")
doc = json.loads(out) if out.strip().startswith("{") else {}
check([x["q"] for x in doc.get("had", [])] == ["Who pays for the second region?", "How long does a manual failover take at night?"] and doc["had"][0]["answered"] is True and doc["had"][1]["answered"] is False
      and [x["q"] for x in doc.get("missed", [])] == ["What happens to in-flight payments during failover?", "Is the ledger's replication lag monitored?"] and [x["n"] for x in doc.get("unasked", [])] == [3, 4],
      "named by the design, the newest rehearsal of it is read: the two it had (one the document answered, one it didn't), the two it missed (one shared word isn't the same question), and the rehearsed ones nobody asked", out[:900] + err)
check(kit_boardasks.how_close([{"q": "Is the replication lag monitored and alerted on?"}], [(1, "Is replication lag monitored?", False)])["had"] and kit_boardasks.how_close([{"q": "How is the replication lag between the two regions watched overnight?"}],
      [(1, "What is the replication lag between regions at peak?", False)])["nearly"], "how_close(): nearly is half the words with two shared, or three shared")
rc, out, err = run(home, "kit-boardasks", "close", str(other))
check(rc != 0 and "no rehearsal of" in err and "kit-rehearse FILE writes one" in err, "a design with no rehearsal says how one is made", out + err)
rc, out, err = run(home, "kit-boardasks", "most")
check(rc == 0 and out.startswith("What your board asks most, from 6 questions kept:") and "  failover: 3 questions, of 2 designs. Newest: How long does failover take?" in out and "\n  long:" not in out and "\n  take:" not in out
      and "Asked of more than one design:\n  2 times (Orders GDS, Payments GDS): How long does failover take?" in out,
      "kit-boardasks most: the words of substance its questions keep coming back to (not how a question is asked), and the question asked of more than one design", out + err)
check("By theme (by the words of each question; one question can be about more than one):\n  recovery: 4 of 6 (67%). Newest: How long does failover take?\n  running it: 2 of 6 (33%). Newest: Who owns the routing rules?\n"
      "  cost: 1 of 6 (17%). Newest: Who pays for the second region?\n" in out and "none of these" not in out and "A template that answered recovery and running it first would meet 5 of the 6.\n" in out
      and "The words they keep coming back to:\n  failover: 3 questions" in out, "and by theme: the share each takes, commonest first, and how many the first two would meet between them", out)
doc = json.loads(run(home, "kit-boardasks", "most", "--json")[1])
check([(t["theme"], t["questions"], t["share"]) for t in doc["themes"]] == [("recovery", 4, 67), ("running it", 2, 33), ("cost", 1, 17)] and doc["no_theme"] == 0 and doc["first_two_meet"] == 5 and doc["own_themes"] is False
      and doc["words"][0]["word"] == "failover", "--json carries the themes beside the words", doc.get("themes"))
put(kit / "memory/context/board-themes.md", "# Themes\n\n- money: pays, budget\n- **the night shift**: at night, on call\n- nothing here\n")
rc, out, err = run(home, "kit-boardasks", "most")
check(rc == 0 and "By theme (yours, from board-themes.md; one question can be about more than one):\n  money: 1 of 6 (17%). Newest: Who pays for the second region?\n  the night shift: 1 of 6 (17%). Newest: How long does a manual failover take at night?\n"
      "  none of these: 4 of 6 (67%)\n" in out and "A template that answered money and the night shift first would meet 2 of the 6." in out, "your own themes in board-themes.md replace Kit's: a word is a whole word, a phrase its words in a row", out + err)
(kit / "memory/context/board-themes.md").unlink()
T = kit_boardasks.themes
check(T([{"q": "What does it cost to run?"}, {"q": "Is access audited?"}, {"q": "Why this vendor?"}])[:2] == ([{"theme": "cost", "questions": 1, "share": 33, "newest": "What does it cost to run?"}, {"theme": "security", "questions": 1, "share": 33, "newest": "Is access audited?"},
                                                                                                        {"theme": "running it", "questions": 1, "share": 33, "newest": "What does it cost to run?"}], 1)
      and T([{"q": "Who runs the costume fitting?"}], [("cost", ["cost"])]) == ([], 1, 0) and kit_boardasks.own_themes("- a: x, y z\nplain\n- b:\n") == [("a", ["x", "y z"])],
      "themes(): a question about two things counts for both, one that fits none is counted so, and a word is never found inside another")
words, again = kit_boardasks.most([{"q": "How long is the outage?", "design": "A", "date": "2026-01-01"}, {"q": "How long does the outage last?", "design": "B", "date": "2026-02-01"}])
check([w[0] for w in words] == ["outage"] and words[0][1:3] == (2, 2), "most(): how a question is asked isn't what it's about", words)
check(kit_boardasks.how_close([{"q": "Who pays for the second region?"}], [(1, "Who will pay for the second region?", True), (2, "What is the RPO?", False)])["had"][0]["n"] == 1
      and [u["n"] for u in kit_boardasks.how_close([{"q": "Who pays for the second region?"}], [(1, "Who will pay for the second region?", True), (2, "What is the RPO?", False)])["unasked"]] == [2],
      "how_close(): the same question in other words is one the rehearsal had, and the rest of the ten are the ones nobody asked")

done("1.9.9 the architect's desk")
