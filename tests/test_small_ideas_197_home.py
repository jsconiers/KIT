#!/usr/bin/env python3
"""Kit 1.9.7's small additions for the house, errands, meals, and the home lab: each a subcommand of a command that was already
there. Made-up rooms, people, and machines in throwaway Kits.

Run: python3 tests/test_small_ideas_197_home.py
"""
import os

from small197 import check, done, new_kit, put, run

home, kit = new_kit()
H = "kit-household"
page = lambda name: (kit / "household" / name).read_text() if (kit / "household" / name).exists() else ""  # noqa: E731

# ---- ready for the repair visit (o30)
run(home, H, "shutoff", "water", "behind the panel in the hall closet", "--how", "a quarter turn clockwise")
rc, out, err = run(home, H, "repair", "Leak under the kitchen sink", "--on", "2026-12-04", "--time", "8-12", "--who", "the plumber", "--where", "kitchen, under the sink",
                   "--clear", "the cabinet under the sink; the counter by it", "--tell", "It drips only when the dishwasher drains")
check(rc == 0 and "Leak under the kitchen sink: Fri 04-Dec-2026 8-12, the plumber, kitchen, under the sink" in out and "Clear the cabinet under the sink by the evening of Thu 03-Dec-2026" in out
      and "Clear the counter by it by the evening" in out and "The water shuts off behind the panel in the hall closet (a quarter turn clockwise)" in out,
      "what to clear and by when, and the shutoff that goes with the job", out + err)
rc, out, err = run(home, H, "repair", "1", "--print")
p = page("repair-1.html")
check(rc == 0 and "It drips only when the dishwasher drains" in p and "behind the panel in the hall closet" in p and "For the visit on 04-Dec-2026" in p, "a short page for the visitor", out + err + p[:300])
check(run(home, H, "repair", "Alarm panel", "--on", "2026-12-05", "--tell", "the code is 4821")[0] == 1, "a code in the note for the visitor is refused")
run(home, H, "repair", "done", "1")
check("No repair visit coming" in run(home, H, "repair")[1], "a visit that's done comes off the list")

# ---- which paint was it? (o108)
run(home, H, "finish", "Hall", "walls", "Swiss Coffee, flat", "--on", "2021-03")
rc, out, err = run(home, H, "finish", "Hall", "walls", "Alabaster, eggshell", "--code", "SW 7008", "--on", "2024-05", "--from", "the paint store on Main")
check(rc == 0 and "2. Hall, walls: Alabaster, eggshell (SW 7008), 2024-05. Before that: Swiss Coffee, flat." in out, "the color in a room, and what it replaced", out + err)
run(home, H, "finish", "Kitchen", "faucet", "single handle, brushed nickel")
rc, out, err = run(home, H, "finishes", "hall")
check(rc == 0 and "Hall\n  2. walls: Alabaster, eggshell (SW 7008), 2024-05, from the paint store on Main\n  1. walls: Swiss Coffee, flat, 2021-03  (until 2024-05)" in out and "Kitchen" not in out,
      "a room's finishes, the one that's there now first", out + err)

# ---- a furnished room, handed over (o110)
run(home, H, "room", "Garage apartment", "--to", "Lee", "--from", "2026-12-01", "--until", "2027-05-31")
run(home, H, "room", "Garage apartment", "has", "Sofa", "--shape", "a scratch on the left arm")
rc, out, err = run(home, H, "room", "Garage apartment", "has", "Floor lamp")
check(rc == 0 and "Garage apartment, with Lee, from 01-Dec-2026 until 31-May-2027:" in out and "1. Sofa: a scratch on the left arm" in out and "2. Floor lamp: ITS SHAPE AT THE START ISN'T NOTED" in out
      and "2 things; 1 with no shape noted" in out, "what's in the room and its shape at the start", out + err)
run(home, H, "room", "Garage apartment", "back", "1", "same")
rc, out, err = run(home, H, "room", "Garage apartment", "back", "2", "the shade is torn")
check(rc == 1 and "-> back: same" in out and "-> back: the shade is torn" in out and "0 still to look at, 1 came back changed" in out, "the list for giving it back, and what changed", out + err)
run(home, H, "room", "Garage apartment", "--print")
check("Its shape at the start" in page("room-garage-apartment.html") and "Signed at the start" in page("room-garage-apartment.html"), "a page both of you can sign")

# ---- when can we use the room? (o113)
rc, out, err = run(home, H, "ready", "Hall", "--done", "14:30", "--on", "2026-12-03", "--step", "dry 4h", "--step", "second coat 2h", "--step", "air 24h", "--step", "clean 1h30m")
check(rc == 0 and "Hall: the work stops Thu 03-Dec-2026 14:30." in out and "  dry: Thu 03-Dec-2026 14:30 to Thu 03-Dec-2026 18:30" in out and "  air: Thu 03-Dec-2026 20:30 to Fri 04-Dec-2026 20:30" in out
      and "You can use it from Fri 04-Dec-2026 22:00: that's the middle of the night" in out, "each step counted in, from the times you give", out + err)
check(run(home, H, "ready", "Hall", "--done", "14:30", "--step", "dry a while")[0] == 1, "a step with no length is refused")

# ---- before a storm (n52)
run(home, H, "own", "Patio chairs", "--room", "Patio", "--value", "200")
run(home, H, "own", "Rechargeable lantern", "--room", "Garage")
run(home, H, "storm", "add", "fill", "the car's tank")
rc, out, err = run(home, H, "storm", "add", "check", "Mrs. Lee next door")
lines = out.splitlines()
check(rc == 0 and lines[0].strip() == "1. Charge Rechargeable lantern (from what you own)" and "Fill the car's tank  [1]" in lines[1] and "Bring in Patio chairs (from what you own)" in lines[2]
      and "Photograph the 2 things in your inventory with no photo" in lines[3] and "Check on Mrs. Lee next door" in lines[4] and "If it comes to it, the water shuts off behind the panel" in out,
      "a list for this house, in order, from what you own and what you add", out + err)
run(home, H, "storm", "--print")
check("Before a storm" in page("storm.html") and "Bring in" in page("storm.html"), "and a page to print before the power goes")

# ---- what the last owner knew (n53)
rc, out, err = run(home, H, "seller")
check(rc == 1 and "1. Where does the water shut off, and does the valve turn?" in out and "14 questions, 14 still to ask." in out, "the questions to ask before closing", out + err)
rc, out, err = run(home, H, "seller", "answer", "2", "At the meter on the left side of the house", "--shutoff", "gas")
check(rc == 0 and "Written to the gas shutoff too" in out and "Gas: At the meter on the left side of the house (never checked)" in run(home, H, "shutoffs")[1], "an answer goes straight to the house pages", out + err)
run(home, H, "seller", "ask", "Which key opens the shed?")
rc, out, err = run(home, H, "seller")
check("15. Which key opens the shed?" in out and "15 questions, 14 still to ask." in out, "a question of your own joins the list", out + err)

# ---- one drawer of manuals (n54)
run(home, H, "own", "Refrigerator", "--room", "Kitchen", "--maker", "Coldline", "--value", "1400")
man = put(kit / "in/manual.pdf", "%PDF-1.4 a manual")
rc, out, err = run(home, H, "manual", "Refrigerator", "--file", man, "--warranty-until", "2027-01-15", "--warranty", "5 years on the compressor")
check(rc == 0 and "Refrigerator (Kitchen), Coldline: manual kept; warranty to 15-Jan-2027 (45 days left): 5 years on the compressor; NO SERIAL NUMBER: a warranty claim asks for it" in out,
      "the manual and the warranty beside what you own, and a missing serial number flagged", out + err)
rc, out, err = run(home, H, "manuals")
check(rc == 1 and "Patio chairs (Patio): manual NOT KEPT" in out and "3 things: 2 with no manual kept, 1 with a maker or a warranty and no serial number." in out, "the whole drawer at a glance", out + err)
run(home, H, "own", "Refrigerator", "--room", "Kitchen", "--serial", "CL-99-ABC")
check(run(home, H, "manuals")[0] == 0, "with the serial number written down, nothing is flagged")

# ---- leaving the house for a week (n55)
run(home, H, "leaving", "add", "out", "Stop the mail", "--before", "3d", "--me")
run(home, H, "leaving", "add", "out", "Take out the trash", "--before", "3h")
run(home, H, "leaving", "add", "out", "Set the thermostat", "--before", "1h")
run(home, H, "leaving", "add", "back", "Turn the water heater back up", "--after", "1h")
rc, out, err = run(home, H, "leaving", "--flight", "2026-12-20 07:15", "--back", "2026-12-27 18:40")
lines = [x.strip() for x in out.splitlines()]
check(rc == 1 and lines[0] == "Thu 17-Dec-2026 07:15  Stop the mail  (only you)" and lines[1] == "Sun 20-Dec-2026 04:15  Take out the trash" and lines[2] == "Sun 20-Dec-2026 05:15  Leave for the airport"
      and "Sun 27-Dec-2026 19:40  Turn the water heater back up" in out and 'TOO LATE AS WRITTEN: "Set the thermostat" falls after you\'ve left for the airport.' in out and "1 only you can do" in out,
      "the order of things on the way out and back, timed from the flight", out + err)
rc, out, err = run(home, H, "leaving")
check(rc == 0 and "On the way out:\n  1. Stop the mail: 3d before you fly (only you)" in out and "On the way back:" in out, "and the steps by themselves, before there's a flight", out + err)

# ---- whose turn is it? (n57)
run(home, H, "turn", "Take out the trash", "--between", "Sam, Lee")
rc, out, err = run(home, H, "turn", "did", "trash", "Sam", "--on", "2026-11-28")
check(rc == 0 and "Take out the trash: Sam did it last (28-Nov-2026), so it's Lee's turn" in out and "no tally, and no score" in out, "who did it last, and so whose turn it is", out + err)
run(home, H, "turn", "did", "trash", "Lee")
rc, out, err = run(home, H, "turns")
check("Lee did it last (01-Dec-2026), so it's Sam's turn" in out and "28-Nov" not in (kit / "household/house.json").read_text(), "only the last time is kept", out + err)
check(run(home, H, "turn", "did", "trash", "Pat")[0] == 1, "someone who doesn't share the job can't be marked")

# ---- where the photo came from (o111)
scan = put(kit / "in/scan.jpg", "not really a picture")
rc, out, err = run(home, H, "album", "add", scan, "--album", "Grandma's green album", "--page", "12", "--caption", "Easter 1961, on the porch", "--face", "left: May or Fay", "--face", "right: Grandpa Joe")
check(rc == 0 and "1. Grandma's green album, page 12: \"Easter 1961, on the porch\"" in out and "left: May or Fay (NOT SETTLED); right: Grandpa Joe" in out and "the scan: files/album-" in out,
      "a scan with its album, page, and caption, and two names for one face", out + err)
check("1 scan kept, 1 face with two names until someone settles it." in run(home, H, "album", "unsettled")[1], "the faces nobody has settled")
rc, out, err = run(home, H, "album", "who", "1", "left", "Fay", "--says", "Aunt Ruth")
check(rc == 0 and "left: Fay (settled by Aunt Ruth)" in out and "0 faces with two names" in run(home, H, "album")[1], "settled, with who settled it", out + err)

check(os.name == "nt" or oct((kit / "household/house.json").stat().st_mode & 0o777) == "0o600", "the house's record is yours alone")
rc, out, err = run(home, H)
check(rc == 0 and "Sitter sheet:" in out and "Inventory: 3 things" in out, "the house's own summary still reads", out + err)

# ================================================================== lending, errands, dinner, and trip papers
home, kit = new_kit()

# ---- returns by where they go (o106)
run(home, "kit-lent", "returns", "add", "Headphones", "--to", "the store", "--by", "2026-12-10")
run(home, "kit-lent", "returns", "add", "Boots", "--to", "the shoe shop", "--by", "2026-12-05")
run(home, "kit-lent", "returns", "add", "Cable", "--to", "the store", "--by", "2026-12-20")
run(home, "kit-lent", "returns", "carrier", "Headphones", "Brown Van", "--label", "print", "--drop", "the counter on Main")
rc, out, err = run(home, "kit-lent", "returns", "carrier", "Boots", "Brown Van", "--label", "code", "--drop", "the counter on Main")
check(rc == 0 and "2. Boots: by Brown Van, a code to show at the counter, at the counter on Main" in out, "a return's carrier, its label, and where it's dropped", out + err)
rc, out, err = run(home, "kit-lent", "returns", "by")
check(rc == 0 and out.startswith("Brown Van, the counter on Main:\n  2. Boots, to the shoe shop, by 05-Dec-2026 (4 days left): a code to show at the counter; not packed yet\n  1. Headphones, to the store, by 10-Dec-2026 (9 days left): A LABEL TO PRINT")
      and "No carrier noted (kit-lent returns carrier ID CARRIER):\n  3. Cable" in out and "3 returns in 1 stop; 1 label to print before you go." in out, "returns grouped by carrier, the soonest first, with the label to print", out + err)
check("Headphones" in run(home, "kit-lent", "returns")[1], "the returns list itself still reads")

# ---- lending with terms (o107)
run(home, "kit-lent", "out", "the drill", "--to", "Sam Reyes", "--back", "2026-12-15")
rc, out, err = run(home, "kit-lent", "terms", "1", "--with", "the case; two batteries; the charger", "--shape", "like new, one scuff on the handle")
check(rc == 0 and "1. the drill: went with the case, two batteries, the charger; shape: like new, one scuff on the handle" in out, "what went with a loan, and its shape", out + err)
rc, out, err = run(home, "kit-lent", "back", "1")
check(rc == 0 and "Look at it again: it went with the case, two batteries, the charger; its shape was: like new, one scuff on the handle. Then: kit-lent terms 1 back same" in out, "when it's back, it's looked at again", out + err)
rc, out, err = run(home, "kit-lent", "terms")
check(rc == 1 and "NOT LOOKED AT YET" in out and "1 loan with terms; 1 back and not looked at." in out, "a loan that's back and not yet looked at is said", out + err)
rc, out, err = run(home, "kit-lent", "terms", "1", "back", "one battery is missing")
check(rc == 1 and "back: one battery is missing" in out, "and what's different is kept", out + err)
run(home, "kit-lent", "out", "a book", "--to", "Lee")
check("Look at it again" not in run(home, "kit-lent", "back", "2")[1], "a loan with no terms comes back as before")

# ---- around a delivery (o105)
run(home, "kit-errands", "place", "add", "Post office", "--hours", "Mon-Fri 9:00-17:00")
run(home, "kit-errands", "place", "add", "Bank", "--hours", "Mon-Fri 12:30-15:00")
run(home, "kit-errands", "place", "add", "Hardware", "--hours", "Mon-Sat 8:00-19:00")
run(home, "kit-errands", "place", "add", "Clinic", "--hours", "Mon-Fri 13:00-17:30")
run(home, "kit-errands", "add", "Mail the package", "--at", "Post office")
run(home, "kit-errands", "add", "Deposit the check", "--at", "Bank", "--by", "2026-12-02")
run(home, "kit-errands", "add", "Pick up the hinges", "--at", "Hardware")
run(home, "kit-errands", "add", "Drop off the form", "--at", "Clinic")
rc, out, err = run(home, "kit-errands", "around", "--window", "12:00-16:00", "--date", "2026-12-02", KIT_NOW="2026-12-01T07:00:00")
check(rc == 1 and "A delivery between 12:00 and 16:00, Wed 02-Dec-2026. Someone has to be home until it comes." in out
      and "Either way, before the window opens (08:00 to 12:00):" in out and "Mail the package (Post office)" in out.split("If it comes late")[0] and "Pick up the hinges (Hardware)" in out.split("If it comes late")[0]
      and "If it comes late, after 16:00:" in out and "Drop off the form (Clinic)" in out.split("If it comes late")[1].split("If it has come")[0]
      and "NEEDED THAT DAY AND NOT SURE: E2 Deposit the check (Bank) fits only if the delivery has come by 14:00." in out,
      "the errands that fit before the window and after it, and the one that's needed that day and isn't sure", out + err)
rc, out, err = run(home, "kit-errands", "around", "--window", "12:00-16:00", "--date", "2026-12-02", "--came", "16:00", KIT_NOW="2026-12-01T07:00:00")
check(rc == 1 and "Fits neither way that day: E2 Deposit the check (Bank) NEEDED BY THEN" in out, "and the one that can't be done that day at all", out + err)
rc, out, err = run(home, "kit-errands", "around", "--window", "12:00-16:00", "--date", "2026-12-02", "--came", "12:30", KIT_NOW="2026-12-01T07:00:00")
check("If it has come by 12:30, from then:" in out and "Deposit the check (Bank)" in out.split("If it has come by 12:30")[1] and "can only be done if it comes early" in out, "and what opens up if it comes early", out + err)
check(run(home, "kit-errands", "around", "--window", "noon")[0] == 1 and "Errands, Wed 02-Dec-2026" in run(home, "kit-errands", "plan", "--date", "2026-12-02", KIT_NOW="2026-12-01T07:00:00")[1],
      "a window that isn't one is refused; the plan still runs")

# ---- dinner for who's coming (o112)
run(home, "kit-meals", "add", "Chili", "--needs", "2 cans black beans; 1 lb ground beef; 8 oz cheddar; 1 onion; salt", "--minutes", "50")
run(home, "kit-meals", "guests", "Chili", "--serves", "4", "--on", "2026-12-12")
run(home, "kit-meals", "guests", "yes", "Sam", "2")
run(home, "kit-meals", "guests", "yes", "Lee")
run(home, "kit-meals", "guests", "maybe", "Pat", "3")
run(home, "kit-meals", "guests", "no", "Kim")
rc, out, err = run(home, "kit-meals", "guests", "size", "cheddar", "16 oz")
check(rc == 0 and "Chili, 12-Dec-2026: coming: Lee, Sam (2); maybe: Pat (3); not coming: Kim." in out and "For 4 with you (up to 7 if the maybes come); the meal as written serves 4:" in out
      and "[ ] black beans: 2 cans; 4 if the maybes come" in out and "[ ] cheddar: 1 of the 16 oz size (8 oz needed)" in out and "[ ] ground beef: 1 lb; 1.75 if the maybes come" in out and "[ ] salt" in out,
      "the list scaled to who's coming, in the sizes the store sells", out + err)
run(home, "kit-meals", "guests", "yes", "Pat", "3")
rc, out, err = run(home, "kit-meals", "guests")
check("For 7 with you; the meal as written serves 4:" in out and "black beans: 4 cans" in out and "cheddar: 1 of the 16 oz size (14 oz needed)" in out, "and it moves as people answer", out + err)
check(run(home, "kit-meals", "known")[0] == 0 and run(home, "kit-meals", "guests", "Stew", "--serves", "4")[0] == 1, "a meal you don't make can't be the dinner; the meals still list")

# ---- papers for the trip (n58)
run(home, "kit-expiry", "add", "Passport", "--kind", "document", "--date", "2027-03-01", "--every", "10y")
run(home, "kit-expiry", "add", "Driver's license", "--kind", "license", "--date", "2026-12-20")
run(home, "kit-expiry", "add", "Travel card", "--kind", "card", "--date", "2029-01-31")
run(home, "kit-expiry", "add", "Claude token", "--kind", "token", "--date", "2026-12-15")
rc, out, err = run(home, "kit-expiry", "trip", "--leave", "2026-12-18", "--back", "2026-12-28")
check(rc == 1 and "Away 18-Dec-2026 to 28-Dec-2026:" in out and "Driver's license: RUNS OUT 20-Dec-2026, while you're away" in out and "Passport: good until 01-Mar-2027" in out and "Travel card: good until 31-Jan-2029" in out
      and "token" not in out and "3 papers checked; 1 to renew or look up before you go." in out, "what runs out before the day you're back", out + err)
rc, out, err = run(home, "kit-expiry", "trip", "--leave", "2026-12-18", "--back", "2026-12-28", "--margin", "6")
check(rc == 1 and "Passport: RUNS OUT 01-Mar-2027, inside the 6 months a border can ask for after 28-Dec-2026" in out, "and a passport inside the months a border asks for", out + err)
run(home, "kit-expiry", "renewed", "Driver's license", "--to", "2030-12-20")
check(run(home, "kit-expiry", "trip", "--leave", "2026-12-18", "--back", "2026-12-28")[0] == 0, "with everything good on the day you return, it passes")

# ================================================================== the home lab, and a form against last year's
home, kit = new_kit()

# ---- what will it draw? (o117)
run(home, "kit-homelab", "add", "tower", "--role", "inference", "--gpu", "a big card")
run(home, "kit-homelab", "add", "rack", "--role", "batch", "--status", "planned")
run(home, "kit-homelab", "add", "old-box", "--status", "retired")
run(home, "kit-homelab", "draw", "tower", "--watts", "850", "--idle", "120", "--db", "45")
rc, out, err = run(home, "kit-homelab", "draw", "rack", "--watts", "900", "--db", "48")
check(rc == 1 and "tower: 850 W at full load, 120 W idle, 45 dB" in out and "rack: 900 W at full load, 48 dB  (planned)" in out and "old-box" not in out
      and "Together at full load: 1,750 W, 14.6 A on a 15 A, 120 V circuit." in out and "the safe figure is 80% of the breaker: 1,440 W. OVER IT by 310 W" in out
      and "Heat: 5,971 BTU an hour at full load (409 idle), about 1.2 of a 1,500 W space heater" in out and "Noise: about 50 dB with 2 machines running" in out,
      "the machines' power, heat, and noise against the room's circuit", out + err)
rc, out, err = run(home, "kit-homelab", "draw", "--circuit", "20", "--cooling", "5000")
check(rc == 1 and "1,920 W. 170 W to spare" in out and "The room's cooling to spare: 5,000 BTU an hour. SHORT by 971" in out, "a bigger circuit carries it, and the room's cooling is the next limit", out + err)
check(run(home, "kit-homelab", "draw", "--circuit", "20", "--cooling", "9000")[0] == 0, "with circuit and cooling to spare, it passes")

# ---- a model for the job (o118)
for model, mark, note in (("small-7b", "ok", ""), ("small-7b", "poor", "lost the thread after two pages"), ("small-7b", "ok", ""), ("big-70b", "good", ""), ("big-70b", "good", ""), ("big-70b", "ok", "slow but right")):
    run(home, "kit-homelab", "trial", model, "summarize", mark, *(["--note", note] if note else []))
run(home, "kit-homelab", "trial", "small-7b", "code", "good")
rc, out, err = run(home, "kit-homelab", "trials")
check(rc == 0 and "summarize: big-70b did best\n    big-70b: 3 trials (2 good, 1 ok), last 01-Dec-2026: slow but right\n    small-7b: 3 trials (2 ok, 1 poor)" in out
      and "code: small-7b did best so far (fewer than 3 trials each: too few to settle it)" in out and "kit-homelab best" in out, "which model did best at each kind of work, by your own trials", out + err)
check("code" not in run(home, "kit-homelab", "trials", "summarize")[1].split("By your own")[0], "one kind of work at a time")
check(run(home, "kit-homelab", "trial", "big-70b", "summarize", "great")[0] == 1 and run(home, "kit-homelab", "list")[0] == 0, "a mark that isn't one is refused; the lab's own list still reads")
rc, out, err = run(home, "kit-homelab", "trial", "big-70b", "code", "ok", "--note", "reached with the key " + "sk-" + "ant-" + "x" * 28)
check(rc == 1 and "looks like a key or a password" in err and (kit / "homelab/lab.json").exists() and ("sk-" + "ant-") not in (kit / "homelab/lab.json").read_text(encoding="utf-8"),
      "a note with a key in it is refused, and nothing of it is kept", out + err)
check(run(home, "kit-homelab", "trial", "big-70b", "code", "ok", "--note", "the pass" + "word is hunter2")[0] == 1, "and so is one with a password")

# ---- this form and last year's (o104)
last = put(kit / "forms/2025.md", "# Benefit renewal 2025\n\nMail this form by April 15, 2025. Sign in blue ink.\n\nName: ______\n\nFax number: ______\n\n1. Household size ______\n\n2. Monthly rent ______\n\n"
                                  "Attach a copy of your photo ID.\n")
this = put(kit / "forms/2026.md", "# Benefit renewal 2026\n\nMail or upload this form by April 30, 2026. Sign in blue ink.\n\nName: ______\n\nMobile phone: ______\n\n1. Household size ______\n\n2. Monthly rent ______\n\n"
                                  "3. Monthly utilities ______\n\nAttach a copy of your photo ID. Attach proof of residency for each adult. You must include your most recent lease.\n")
rc, out, err = run(home, "kit-pdfdiff", "form", last, this, "--have", "photo ID scan; lease 2026")
check(rc == 1 and "2026.md against 2025.md: 5 fields this year, 4 last year." in out and "Fields added (2): Mobile phone; Monthly utilities" in out and "Fields gone (1): Fax number" in out
      and "Instruction changed:\n    was: Mail this form by April 15, 2025.\n    now: Mail or upload this form by April 30, 2026." in out and "New instruction: Attach proof of residency for each adult." in out
      and "It asks you to attach (3): copy of your photo ID; proof of residency; most recent lease" in out and "Not among what you gave: proof of residency" in out
      and "Last year's answers don't carry over as they are: 2 added fields, 3 instructions changed or new. 1 field you answered last year isn't asked now." in out,
      "the fields added and gone, the instructions that changed, and what's asked for that you don't have", out + err)
rc, out, err = run(home, "kit-pdfdiff", "form", last, last)
check(rc == 0 and "read the same as last year" in out, "the same form twice has nothing to say", out + err)
rc, out, err = run(home, "kit-pdfdiff", last, this)
check(rc == 1 and "Mobile phone" in out, "kit-pdfdiff's own comparison still runs", out[:300] + err)

done("small ideas for the house and home (1.9.7)")
