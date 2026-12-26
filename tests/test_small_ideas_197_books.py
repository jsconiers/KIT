#!/usr/bin/env python3
"""Kit 1.9.7's small additions for books, reading, and the money desks that are public: each a subcommand of a command that was
already there. Made-up manuscripts and records in throwaway Kits.

Run: python3 tests/test_small_ideas_197_books.py
"""
import os
import sys

import small197
from small197 import check, done, new_kit, put, run

home, kit = new_kit()
run(home, "kit-author", "book", "add", "The Open Door")
rc, out, err = run(home, "kit-author", "books")
if "The Open Door" not in out:                       # the desk's own way of starting a book, whichever it is
    put(kit / "author/books.json", {"books": [{"title": "The Open Door", "status": "editing"}]})

# ---- does the sample stand alone? (o24)
sample = put(kit / "sample.md", "# Chapter 2\n\nAs we saw in the last chapter, the door was shut. See chapter 7 for the well.\n\nAs figure 3 shows, the house is small.[^4]\n\nFigure 1: the door, which is here.\n\nFigure 1 is the door.\n\nThe room was small.\n\n[^1]: A note that is here.\n")
rc, out, err = run(home, "kit-author", "sample", sample)
check(rc == 1 and "points to chapter 7, which isn't in the sample" in out and "points to figure 3, which isn't in the sample" in out and "has note 4, whose text isn't in the sample" in out
      and "leans on a part of the book the reader of a sample won't have" in out and "The room was small" not in out, "chapter links, figures, and notes that point outside the sample", out + err)
alone = put(kit / "alone.md", "# Chapter 2\n\nThe room was small. In chapter 2 the door opens.\n")
check(run(home, "kit-author", "sample", alone)[0] == 0, "one that points only inside itself stands alone")

# ---- which edition has the correction (o25)
run(home, "kit-author", "corrections", "The Open Door", "add", "'recieve' should be 'receive'", "--at", "ch. 3, p. 41", "--fixed-in", "ebook 2")
rc, out, err = run(home, "kit-author", "corrections", "The Open Door", "add", "The well is in Sychar, not Shechem", "--at", "ch. 5")
check(rc == 1 and "1. ch. 3, p. 41: 'recieve' should be 'receive'\n     corrected in: ebook 2" in out and "corrected in: NO EDITION YET" in out, "each correction, and the editions that carry it", out + err)
run(home, "kit-author", "corrections", "The Open Door", "fixed", "2", "ebook 2; paperback 2")
rc, out, err = run(home, "kit-author", "corrections", "The Open Door", "slip", "--for", "paperback 2")
check(rc == 0 and "# Errata: The Open Door (paperback 2)" in out and "'recieve' should be 'receive'" in out and "Sychar" not in out, "an errata slip for an edition lists only what it lacks", out + err)

# ---- copies in three places (o84)
run(home, "kit-author", "copies", "The Open Door", "ordered", "50", "--cost", "200")
run(home, "kit-author", "copies", "The Open Door", "sold", "10", "--for", "150")
run(home, "kit-author", "places", "The Open Door", "home", "25")
run(home, "kit-author", "places", "The Open Door", "consignment", "Corner Books", "10")
rc, out, err = run(home, "kit-author", "places", "The Open Door", "event", "Camp meeting table", "3")
check(rc == 1 and "consignment: 10 (Corner Books 10" in out and "38 counted in the three places; your copies ledger says 40 left. THEY DON'T AGREE: 2 unaccounted for." in out, "a count across home, consignment, and events that has to agree", out + err)
rc, out, err = run(home, "kit-author", "places", "The Open Door", "home", "27")
check(rc == 0 and "They agree." in out, "and when it does, it says so", out + err)

# ---- the front matter, edition by edition (o86)
rc, out, err = run(home, "kit-author", "front", "The Open Door", "--edition", "paperback 2", "--title-page", "The Open Door, Second Edition, 2026", "--spine", "THE OPEN DOOR",
                   "--edition-line", "2nd edition 2027", "--catalog", "The Opened Door, 2026")
check(rc == 1 and "the catalog doesn't carry the title as the book has it" in out and "the year differs" in out and "edition line says 2027" in out, "the title page, spine, edition line, and catalog sheet checked against each other", out + err)

# ---- what printing wasted (o87)
run(home, "kit-author", "waste", "The Open Door", "proof", "2", "--cost", "31.50", "--why", "the margins were wrong twice")
rc, out, err = run(home, "kit-author", "waste", "The Open Door", "reorder", "1", "--cost", "80", "--why", "the event order went in late")
check(rc == 0 and "extra proofs: $31.50 (2)" in out and "rush reorders: $80.00 (1)" in out and "the event order went in late" in out and "What printing wasted in 2026: $111.50." in out, "what printing wasted, by kind, with what caused it", out + err)

# ---- "the third row" (o88)
ms = put(kit / "ms.md", "# Chapter 1\n\nAs the third row shows, sales fell. The fifth row is the best year. Column 2 holds the totals.\n\n| Year | Sold |\n|---|---|\n| 2023 | 10 |\n| 2024 | 30 |\n| 2025 | 20 |\n")
rc, out, err = run(home, "kit-author", "rows", ms)
check(rc == 1 and '"The fifth row", and the nearest table has 3 rows now' in out and "third row\"" not in out.split("3 mentions")[0] and "3 mentions of a row or a column by its place; 1 that the table no longer has." in out,
      "a row named by its place that the table no longer has", out + err)

# ---- chapter openings, side by side (o89)
book = put(kit / "book.md", "# Chapter 1\n\nThe rain fell all night on the tin roof. Nobody slept.\n\n# Chapter 2\n\nThe rain had stopped by morning. Mara went out.\n\n# Chapter 3\n\n\"You came back,\" she said. He nodded.\n")
rc, out, err = run(home, "kit-author", "openings", book)
check(rc == 1 and "Chapter 1: The rain fell all night on the tin roof." in out and 'REPEATED: 2 chapters open with "the rain"; 2 open with the weather or the light' in out and out.count("REPEATED") == 2,
      "each chapter's first sentence, with the openings that repeat", out + err)

# ---- what readers mention (o92)
reviews = put(kit / "reviews.txt", "I loved the well scene, the well scene is beautiful.\n\nA moving book. I wish the ending had more of Mara. The ending felt rushed.\n\nLoved the well. But the ending was too short.\n")
rc, out, err = run(home, "kit-author", "mentions", "The Open Door", reviews)
check(rc == 0 and "3 reviews read" in out and "What's praised: " in out and "well (" in out.split("What's missed")[0] and "ending (" in out.split("What's missed")[1] and "no reviewer is named" in out,
      "what the reviews praise and what they miss", out + err)

# ---- one chapter, six posts (o93)
ch = put(kit / "ch.md", "# Chapter 4\n\nGrace is not a wage; it is a gift given before you asked. A door opened once stays open in the memory. What would you do if the door were open today? "
                        "We wait because we think we must earn the welcome, which means we stand outside a house already ours. Who told you that you had to knock twice? Mercy keeps no ledger of your late arrivals. "
                        "Hope is the habit of walking toward the light you cannot yet see. Faith walks through.\n\n# Chapter 5\n\nSomething else entirely.\n")
rc, out, err = run(home, "kit-author", "posts", ch, "--chapter", "4", "--write")
text = (kit / "briefs/drafts/posts-ch-ch-4.md").read_text() if (kit / "briefs/drafts/posts-ch-ch-4.md").exists() else ""
check(rc == 0 and "(6 posts)" in out and text.count("## ") == 6 and "A question" in text and "A short teaching" in text and "Something else entirely" not in text and "Kit posts nothing" in text,
      "six posts in the chapter's own words, drafted and not posted", out + err + text[:300])

# ---- where the comments pile up (n34)
for reader, at, said in (("Ann", "chapter 3, the well", "I got lost here"), ("Lee", "Chapter 3, the well", "who is speaking?"), ("Joy", "chapter 1", "lovely"), ("Kim", "chapter 3, the well", "too long")):
    run(home, "kit-author", "concerns", "The Open Door", "add", said, "--reader", reader, "--at", at)
rc, out, err = run(home, "kit-author", "concerns", "The Open Door", "rank")
check(rc == 0 and out.splitlines()[0].strip() == "3  chapter 3, the well (3 readers)" and "Start with chapter 3, the well: it drew the most." in out, "the passages by how many notes each drew, the hardest first", out + err)
check("Ann" in run(home, "kit-author", "concerns", "The Open Door")[1], "the desk's own list of comments still reads")

# ---- leaning on one source (n36)
paper = put(kit / "paper.md", "# Strategy\n\nFirms compete on position (Porter, 1985). Barney (1991) answers that resources matter more.\n\nThe five forces shape profit (Porter, 1985, p. 4).\n\n"
                              "Porter (1985) calls this the value chain.\n\nRivalry is the fifth force (Porter, 1985; Porter, 2008).\n\nOthers disagree [3], [4-5].\n\n# References\n\nPorter, M. (1985). Competitive Advantage.\n")
rc, out, err = run(home, "kit-author", "leans", paper)
check(rc == 1 and "  4  Porter 1985  (44%)" in out and "LEANS: 56% of the 9 citations are Porter's (over 40%)." in out and "3 paragraphs in a row rest on Porter alone: Strategy, paragraph 2 to Strategy, paragraph 4." in out
      and "[4]" in out and "[5]" in out and "9 citations of 6 works by 5 authors or numbers" in out, "how often a draft cites each work, and the stretch that rests on one author", out + err)
spread_ = put(kit / "spread.md", "# One\n\nAs Smith (2020) says, and Jones (2021) too.\n\nIn 2020 the firm grew (see Lee, 2019).\n")
rc, out, err = run(home, "kit-author", "leans", spread_)
check(rc == 0 and "no stretch rests on one alone" in out and "In 2020" not in out, "a draft that spreads its sources passes, and a year in a sentence isn't a citation", out + err)

# ---- your real reading pace (o26)
rc, out, err = run(home, "kit-readtime", "pace")
check(rc == 0 and "No reading timed yet" in out, "no pace until a reading has been timed", out + err)
run(home, "kit-readtime", "pace", "add", "case", "4200", "30", "--what", "the airline case")
run(home, "kit-readtime", "pace", "add", "case", "3000", "30")
rc, out, err = run(home, "kit-readtime", "pace", "add", "Case", "6000", "30")
check(rc == 0 and "Kept: case, 6,000 words in 30 minutes: 200 words a minute." in out and "case: usually 140 words a minute (100 to 200), from 3 timed readings" in out and "the airline case" in out,
      "a few timed readings by kind give a usual pace and its range", out + err)
pile = put(kit / "pile.md", "# Reading\n\n" + ("word " * 2800).strip() + "\n")
rc, out, err = run(home, "kit-readtime", "pace", "load", pile, "--kind", "case", "--a-day", "10")
check(rc == 0 and "pile.md: 2,801 words: 14m to 28m, usually 20m" in out and "14m at your quickest, 20m usually, 28m at your slowest" in out and "At 10 minutes a day: 3 days usually, 3 if it goes slowly" in out,
      "next week's pile at your own pace, with the range kept in view", out + err)
rc, out, err = run(home, "kit-readtime", "pace", "load", pile, "--kind", "textbook")
check(rc == 1 and "no textbook reading has been timed; you have: case" in err, "a kind you haven't timed is said, not guessed", out + err)
check(os.name == "nt" or oct((kit / "reading/pace.json").stat().st_mode & 0o777) == "0o600", "the record is yours alone")
rc, out, err = run(home, "kit-readtime", str(pile))
check("words" in out and rc in (0, 1), "kit-readtime still reads a document as before", out + err)

# ================================================================== trading reviews (public)
home, kit = new_kit()


def journal(day, rows, head="| Open | Close | Contract | Qty | P&L | Setup |"):
    put(kit / f"journal/{day}.md", f"# Journal\n\n## Trades\n{head}\n|" + "---|" * head.count("|", 1) + "\n" + "\n".join(rows) + "\n")


journal("2026-11-23", ["| 09:35 | 09:50 | SPXW 6000C | 2 | +$120.00 | breakout |", "| 10:05 | 10:20 | SPXW 6000P | 2 | -$90.00 | fade |", "| 10:30 | 10:45 | SPXW 6005C | 4 | -$200.00 | breakout |",
                       "| 12:40 | 12:52 | SPXW 6010C | 4 | -$60.00 | fade |"])
journal("2026-11-24", ["| 09:40 | 09:55 | SPXW 6000C | 2 | -$50.00 | breakout |", "| 10:10 | 10:25 | SPXW 6000C | 3 | -$40.00 | breakout |", "| 10:40 | 10:55 | SPXW 6000C | 4 | -$70.00 | fade |",
                       "| 11:10 | 11:25 | SPXW 6000C | 2 | +$80.00 | breakout |", "| 11:40 | 11:55 | SPXW 6000C | 2 | +$30.00 | fade |", "| 12:05 | 12:15 | SPXW 6000C | 3 | -$20.00 | fade |",
                       "| 12:20 | 12:30 | SPXW 6000C | 2 | +$10.00 | fade |", "| 12:35 | 12:48 | SPXW 6000C | 4 | -$110.00 | breakout |"])
journal("2026-11-25", ["| 09:35 | 09:45 | SPXW 6000C | 2 | +$60.00 | breakout |", "| 10:00 | 10:10 | SPXW 6000P | 2 | -$30.00 | fade |", "| 10:20 | 10:35 | SPXW 6000P | 4 | -$90.00 | fade |"])
journal("2026-11-27", ["| 09:35 | 09:45 | SPXW 6000C | +$25.00 | breakout |"], head="| Open | Close | Contract | P&L | Setup |")

# ---- does your size follow your rules? (n41)
rc, out, err = run(home, "kit-tradeinsights", "size")
check(rc == 1 and "what size did you set?" in err, "the size review asks for the size you set, once", out + err)
rc, out, err = run(home, "kit-tradeinsights", "size", "--set", "2")
check(rc == 1 and "The size you set: 2. The last 90 days: 15 trades with a size in the journal (1 without)." in out and "the first trade of the day: 3 trades, 2.0 on average, 0 above your size  (too few to go by)" in out
      and "after a loss: 7 trades, 3.3 on average, 5 above your size  LARGER THAN YOU SET" in out and "after a win: 5 trades, 2.6 on average, 2 above your size  LARGER THAN YOU SET" in out
      and "after 12:00: 4 trades, 3.2 on average, 3 above your size  (too few to go by)" in out
      and "Above your size 7 times in all; those trades made -$590 together." in out and "it never suggests a trade" in out,
      "each trade's size after a win, after a loss, and late, against the size you set", out + err)
check(run(home, "kit-tradeinsights", "size")[1].startswith("The size you set: 2."), "the size you set is kept")

# ---- the rule you almost broke (n42)
rc, out, err = run(home, "kit-tradeinsights", "near", "--trips", "9", "--max-size", "4")
check(rc == 1 and "Count (at most 9 round trips): 1 day with 8 or 9: Tue 24-Nov-2026 (8)" in out and "Time (the 13:00 stop): 2 trades closed in the last 15 minutes before it, -$170 together: Mon 23-Nov-2026 12:52, Tue 24-Nov-2026 12:48" in out
      and "Size (at most 4): 5 trades at 4, -$530 together" in out and "Close on two or more the same day: Mon 23-Nov-2026 (size, time); Tue 24-Nov-2026 (count, size, time)" in out
      and "3 days of 4 came within a step of a limit." in out and "never advice" in out, "the days and trades within a step of your limits, by count, time, and size", out + err)
rc, out, err = run(home, "kit-tradeinsights", "near", "--trips", "20", "--stop", "15:00", "--max-size", "9")
check(rc == 0 and "no day came within one of 20" in out and "0 days of 4 came within a step" in out, "limits nobody came near pass", out + err)

# ---- the trade you didn't take (o27)
run(home, "kit-tradeinsights", "passed", "add", "2026-11-24", "10:02", "breakout", "--why", "waiting for a better fill", "--then", "+140")
run(home, "kit-tradeinsights", "passed", "add", "2026-11-25", "11:15", "fade", "--why", "two losses already")
rc, out, err = run(home, "kit-tradeinsights", "passed", "then", "2", "-60")
check(rc == 0 and "2. fade: it went on to -$60" in out, "what a passed setup did next, noted when you look it up", out + err)
rc, out, err = run(home, "kit-tradeinsights", "passed")
check(rc == 0 and "1. 24-Nov-2026 10:02 breakout: waiting for a better fill; then +$140" in out and "breakout: 1 passed, 1 would have paid, +$140 together; the 8 you took made -$115, -$14 each  (too few to go by)" in out
      and "2 passed, 2 looked up: 1 would have paid, +$80 together. Passing cost you." in out and "A review, not advice." in out,
      "setups you passed on, what came of them, and the ones you took beside them", out + err)
rc, out, err = run(home, "kit-tradeinsights", "--from", "2026-11-23", "--to", "2026-11-27", "--json")
check(rc in (0, 1) and '"trades"' in out, "the insights report still reads those journals", out[:300] + err)

# ================================================================== money that comes and goes unevenly (public)
home, kit = new_kit()

# ---- a year of irregular money (o101)
run(home, "kit-expiry", "add", "Car insurance", "--date", "2027-01-15", "--every", "6m", "--cost", "900")
run(home, "kit-expiry", "add", "Property tax", "--date", "2027-02-10", "--every", "1y", "--cost", "2400")
run(home, "kit-expiry", "lumps", "add", "Royalty", "Mar", "1500")
run(home, "kit-expiry", "lumps", "add", "Speaking", "2027-06", "2500", "--likely")
rc, out, err = run(home, "kit-expiry", "lumps", "--from", "2027-01")
check(rc == 1 and "Jan 2027  in       $0  out     $900  running     -$900  THIN" in out and "Mar 2027  in   $1,500  out       $0  running   -$1,800  THIN" in out and "    2. Speaking, $2,500 (likely, not sure)" in out
      and "Jun 2027  in   $2,500  out       $0  running      $700" in out and "The year: $4,000 in lumps against $4,200 of dated bills. Thin months: Jan, Feb, Mar, Apr, May, Jul, Aug, Sep, Oct, Nov, Dec." in out
      and "The deepest is February, -$3,300: that much set aside by then carries the year." in out and "Without the lumps marked likely: Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Oct, Nov, Dec would be thin." in out,
      "income in lumps laid over the year's dated bills, with the running total and the thin months", out + err)
rc, out, err = run(home, "kit-expiry", "lumps", "--from", "2027-01", "--cushion", "-5000")
check(rc == 0 and "No thin month." in out, "with a cushion set aside, no month is thin", out + err)
rc, out, err = run(home, "kit-expiry", "lumps", "add", "Bonus", "Smarch", "100")
check(rc == 1 and "a month is like 2027-03 or Mar" in err, "a month that isn't one is refused", out + err)
check("Car insurance" in run(home, "kit-expiry", "year", "--from", "2027-01")[1], "the year of money dates still reads as before")

# ---- the benefit you haven't used (n47)
run(home, "kit-expiry", "benefits", "add", "Dental allowance", "--last", "2026-12-31", "--worth", "300", "--form", "the claim form on the benefits site")
run(home, "kit-expiry", "benefits", "add", "Card travel credit", "--kind", "credit", "--last", "2026-11-15", "--worth", "100")
rc, out, err = run(home, "kit-expiry", "benefits", "add", "Laptop warranty", "--kind", "warranty", "--last", "2027-08-01")
check(rc == 1 and "2. Card travel credit (credit): $100 left, RAN OUT 15-Nov-2026; no form noted: what does it take to use it?" in out
      and "1. Dental allowance (benefit): $300 left, last day 31-Dec-2026, 30 days; needs: the claim form on the benefits site" in out and "3. Laptop warranty (warranty): last day 01-Aug-2027, 243 days" in out
      and "2 things that run out this year, $300 still unused; 1 within 45 days; 1 already ran out." in out, "what runs out this year, the last day, and the form each needs", out + err)
rc, out, err = run(home, "kit-expiry", "benefits", "used", "Dental", "--amount", "120")
check("Dental allowance (benefit): $180 left" in out, "part of it used leaves the rest on the list", out + err)
run(home, "kit-expiry", "benefits", "used", "Dental", "--amount", "180")
check("Dental" not in run(home, "kit-expiry", "benefits")[1], "all of it used takes it off")
check(run(home, "kit-expiry", "benefits", "add", "Portal", "--last", "2027-01-01", "--form", "pass" + "word: hunter2")[0] == 1, "a password in the form's note is refused")
# where the two are kept: in money/, the folder that's closed to texted questions and to a chat's answers
sys.path.insert(0, str(small197.SHARED))
import kit_closed  # noqa: E402
check((kit / "money/income-lumps.json").exists() and (kit / "money/benefits.json").exists() and not (kit / "income-lumps.json").exists() and not (kit / "benefits.json").exists(),
      "the lumps and the benefits are kept in money/", sorted(x.name for x in kit.iterdir()))
check(all(kit_closed.why(kit / "money" / n, r, kit=kit) for n in ("income-lumps.json", "benefits.json") for r in ("text", "chat")) and not kit_closed.why(kit / "expiry.json", "text", kit=kit),
      "and both are closed to a text and to a chat, as the rest of money/ is")
if os.name != "nt":
    check(oct((kit / "money").stat().st_mode & 0o777) == "0o700", "the folder is yours alone", oct((kit / "money").stat().st_mode & 0o777))

# ---- the refund that never came (n45)
run(home, "kit-lent", "owed", "add", "Gym membership", "--from", "the gym", "--promised", "2026-11-15", "--amount", "86", "--kind", "cancel", "--statement", "the card ending 4417, November")
rc, out, err = run(home, "kit-lent", "owed", "add", "Windshield claim", "--from", "the insurer", "--promised", "2026-12-20", "--kind", "claim")
check(rc == 1 and "1. Gym membership (canceled), from the gym, $86: NEVER CAME: promised 15-Nov-2026, 16 days ago; look in the card ending 4417, November, then ask the gym" in out
      and "2. Windshield claim (claim), from the insurer: promised by 20-Dec-2026; no statement noted: where would it show up?" in out and "2 amounts you're waiting on, $86 of it with a figure; 1 past the day promised." in out,
      "canceled services and claims with the date promised and the statement to look in", out + err)
rc, out, err = run(home, "kit-lent", "owed", "add", "Deposit", "--from", "the utility", "--promised", "2027-01-05", "--statement", "account 123456789")
check(rc == 1 and "looks like an account number" in err, "an account number is refused: the last four, or the month", out + err)
rc, out, err = run(home, "kit-lent", "owed", "came", "1", "--got", "80")
check(rc == 1 and "it came, $80: $6.00 less than they said" in out, "and when it comes short, that is said", out + err)
run(home, "kit-lent", "returns", "add", "Headphones", "--to", "the store", "--by", "2026-11-05", "--refund", "40", today="2026-11-01")
run(home, "kit-lent", "returns", "sent", "Headphones", today="2026-11-02")
check("From your returns: Headphones, sent back to the store 02-Nov-2026, $40.00 to come: no refund noted yet" in run(home, "kit-lent", "owed")[1], "a return sent three weeks ago with no refund shows here too")
check("Headphones" in run(home, "kit-lent", "returns")[1] and run(home, "kit-lent")[0] == 0, "kit-lent's own lists still read")

done("small ideas for books (1.9.7)")
