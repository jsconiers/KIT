#!/usr/bin/env python3
"""Kit 1.10.1 on books and agreements: a pickup sheet for the narrator, a book at every store, a new agreement beside the earlier ones, what the
launch plan moved, readers' questions against the next outline, a sample that needs no permission, index terms worth their place, a glossary
before translation, and a spoiler check. Made-up records in throwaway Kits.

Run: python3 tests/test_1101_teach.py
"""
import json
import pathlib
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from small197 import check, done, new_kit, put, run, tmp  # noqa: E402

TODAY = "2026-12-01"
home, kit = new_kit()


def go(tool, *a, today=TODAY):
    r = run(home, tool, *[str(x) for x in a], today=today)
    check("Traceback" not in r[2], f"{tool} {' '.join(str(x) for x in a)[:120]}: no traceback", r[2])
    return r


def refused(tool, *a):
    rc, out, err = go(tool, *a)
    return rc == 1 and not out.strip() and err.startswith(tool + ":")


def word(path, paras, notes=()):
    """A small Word file: (style, [(text, italic)]) paragraphs, with a footnote pointed to by ("note", id)."""
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = ""
    for style, runs in paras:
        body += "<w:p>" + (f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else "")
        for t, it in runs:
            body += f'<w:r><w:footnoteReference w:id="{it}"/></w:r>' if t == "note" else f"<w:r>{'<w:rPr><w:i/></w:rPr>' if it else ''}<w:t xml:space=\"preserve\">{t}</w:t></w:r>"
        body += "</w:p>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")
        z.writestr("word/styles.xml", f'<w:styles {w}>' + "".join(f'<w:style w:styleId="Heading{n}"><w:name w:val="heading {n}"/></w:style>' for n in (1, 2)) + "</w:styles>")
        z.writestr("word/footnotes.xml", f"<w:footnotes {w}>" + "".join(f'<w:footnote w:id="{i}"><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:footnote>' for i, t in notes) + "</w:footnotes>")
    return path


go("kit-author", "book", "add", "Harbor Light", "--launch", "2026-09-15", "--formats", "ebook,paperback")
go("kit-author", "book", "add", "Tides")

# ---------------------------------------------------------------- the chapter reading
print("a manuscript by chapter")
import kit_chapters as kc  # noqa: E402
md = put(tmp / "levels.md", "# My Book\n\n## Chapter 1\n\n## The harbor\n\nOne *mooring line* here.[^1]\n\n### Ropes\n\nTwo.\n\n## Epilogue\n\nThree.\n\n[^1]: A note on rope.\n")
got = kc.read(md)
check([(p.chapter, p.n, p.section, p.kind) for p in got] == [("Chapter 1: The harbor", 1, "", "para"), ("Chapter 1: The harbor", 1, "", "note"), ("Chapter 1: The harbor", 2, "Ropes", "para"), ("Epilogue", 1, "", "para")],
      "the book's title isn't a chapter, a smaller heading is a section, and a note goes with its chapter", got)
check(got[0].text == "One mooring line here." and got[0].marked == ["mooring line"], "italics are kept apart from the words", got[0])
doc = word(tmp / "levels.docx", [("Heading1", [("The harbor", 0)]), ("", [("One ", 0), ("teshuvah", 1), (" here.", 0), ("note", 2)]), ("Heading2", [("Ropes", 0)]), ("", [("Two.", 0)]), ("Heading1", [("The sea", 0)]), ("", [("Three.", 0)])], [(2, "A note on turning.")])
got = kc.read(doc)
check([(p.chapter, p.section, p.kind) for p in got] == [("The harbor", "", "para"), ("The harbor", "", "note"), ("The harbor", "Ropes", "para"), ("The sea", "", "para")] and got[0].marked == ["teshuvah"] and got[1].text == "A note on turning.",
      "Word: its headings, its italics, and its footnotes", got)
check(kc.toc(kc.read(put(tmp / "plain.txt", "Chapter One\n\nA.\n\nChapter one of his life was over.\n\nChapter Two\n\nB.\n"))) == ["Chapter One", "Chapter Two"], "a sentence that starts with the word isn't a heading")
rx = kc.pattern("harbor pilot")
check(rx.search("The harbor-pilots' boat") and not rx.search("harbor piloting") and kc.pattern("city").search("two cities") and not kc.pattern("art").search("a part"), "whole words, and their plurals")

# ---------------------------------------------------------------- 103: a pickup sheet for the narrator
print("a pickup sheet for the narrator")
ONE = "The pilot came down to the water before anyone else was awake."
TWO = "He waited there for the light, as his father had done every morning."
THREE = "Nobody spoke of the boat that had gone out and not come back."
FOUR = "The bell rang twice, and the whole town turned over in its sleep."
rc, out, err = go("kit-author", "narration", "Harbor Light", "pickups")
check(rc == 0 and "no take noted yet" in out, "no take yet", (rc, out, err))
was = put(tmp / "read.md", f"# Chapter 1\n\n{ONE}\n\n{TWO}\n\n{THREE}\n\n# Chapter 2\n\n{FOUR}\n\nShe had kept the lamp lit for three winters now.\n")
rc, out, err = go("kit-author", "narration", "Harbor Light", "take", "--file", was, "--on", "2026-11-02")
check(rc == 0 and "recorded Mon 02-Nov-2026" in out and "Chapter 1; Chapter 2" in out, "a take is kept", (rc, out, err))
rc, out, err = go("kit-author", "narration", "Harbor Light", "pickups", "--file", was)
check(rc == 0 and "nothing to read again" in out, "nothing changed", (rc, out, err))
now = put(tmp / "now.md", f"# Chapter 1\n\n{ONE}\n\nHe waited there for the light, as his mother had done every morning.\n\n{FOUR}\n\n# Chapter 2\n\nShe had kept the lamp lit, for three winters now!\n\n# Chapter 3\n\nAll of it is new.\n")
rc, out, err = go("kit-author", "narration", "Harbor Light", "pickups", "--file", now, "--lead", "5", "--write")
check(rc == 1 and "1 paragraph to read again" in out and "READ: He waited there for the light, as his mother" in out and 'lead in: "... before anyone else was awake."' in out, "the changed paragraph, and the words before it", (rc, out, err))
check("moved: it was read already, in Chapter 2" in out and "READ: The bell" not in out, "a paragraph that only moved isn't read again", out)
check("1 paragraph changed only in punctuation" in out and "READ: She had" not in out, "a comma can't be heard, and is counted", out)
check("Cut from the audio, paragraph 3 as read" in out and out.count("Cut from") == 1 and "No take noted for: Chapter 3" in out and "Saved:" in out, "what comes out, and what was never recorded", out)
go("kit-author", "narration", "Harbor Light", "take", "--file", now, "--chapter", "1", "--on", "2026-11-20")
rc, out, err = go("kit-author", "narration", "Harbor Light", "pickups", "--file", now)
check("READ:" not in out and "Chapter 1 (" not in out, "once it's read again, the newer take counts", (rc, out, err))
check(refused("kit-author", "narration", "Harbor Light", "take", "--file", now, "--on", "2026-12-25"), "a day that hasn't come")

# ---------------------------------------------------------------- 105: every place the book is sold
print("every place the book is sold")
rc, out, err = go("kit-author", "listing", "Harbor Light", "stores")
check(rc == 0 and "no store written down yet" in out, "none yet", (rc, out, err))
blurb = put(tmp / "blurb.txt", "A pilot waits for a boat that never came home. His sister knows why. Nobody in the town will say it.")
go("kit-author", "listing", "Harbor Light", "--description", blurb)
go("kit-author", "listing", "Harbor Light", "store", "Amazon", "--price", "ebook 4.99 USD; paperback 14.99 USD", "--description", blurb, "--categories", "Books > Fiction > Sea Stories")
rc, out, err = go("kit-author", "listing", "Harbor Light", "store", "Kobo", "--price", "ebook 4.99 USD", "--on", "2026-09-01",
                  "--description", put(tmp / "short.txt", "A pilot waits for a boat that never came home. His sister knows why."), "--categories", "Nautical")
rc, out, err = go("kit-author", "listing", "Harbor Light", "stores")
check(rc == 1 and "stops early" in out and "prices in USD" not in out and "ebook: 4.99 USD at Amazon, Kobo" in out, "the same price, and a description cut off", (rc, out, err))
check('"nautical" is at Kobo and not at Amazon' in out and out.index('"nautical"') > out.index("!") and "Kobo was looked at Tue 01-Sep-2026" in out, "another store's category is a question, and an old look is said", out)
page = put(tmp / "shop.html", '<script type="application/ld+json">' + json.dumps({"@type": "Book", "description": "A pilot waits for a boat that never came home. His sister knows why. Nobody in the town will say it.",
                                                                                "offers": {"@type": "Offer", "price": "5.99", "priceCurrency": "USD"}}) + "</script>")
rc, out, err = go("kit-author", "listing", "Harbor Light", "store", "Kobo", "--page", page)
check(rc == 0 and "say which format it is" in out, "a page's one price isn't given a format by guess", (rc, out, err))
go("kit-author", "listing", "Harbor Light", "store", "Kobo", "--page", page, "--format", "ebook")
go("kit-author", "listing", "Harbor Light", "store", "Waterside", "--price", "ebook 4.50 GBP")
rc, out, err = go("kit-author", "listing", "Harbor Light", "stores")
check(rc == 1 and "ebook has 2 prices in USD: 4.99 at Amazon, 5.99 at Kobo" in out and "priced in USD and GBP, which Kit doesn't turn" in out and "description against" not in out, "two prices differ, and two currencies aren't compared", (rc, out, err))
check(refused("kit-author", "listing", "Harbor Light", "store", "Kobo", "--price", "ebook 4.99"), "a price with no currency")

f = kit / "author/stores.json"
whole = f.read_text(encoding="utf-8")
f.write_text(whole[:-9], encoding="utf-8")
check(go("kit-author", "listing", "Harbor Light", "store", "Kobo", "--price", "ebook 1.99 USD")[0] != 0 and f.read_text(encoding="utf-8") == whole[:-9], "a damaged record stops it, and is kept as it is")
f.write_text(whole, encoding="utf-8")

# ---------------------------------------------------------------- 111: what the launch plan moved
print("what the launch plan moved")
rc, out, err = go("kit-author", "launch", "Harbor Light", "sales")
check(rc == 0 and "no launch task is marked done" in out, "nothing done yet", (rc, out, err))
go("kit-author", "launch", "Harbor Light", "done", "1", today="2026-08-05")
go("kit-author", "launch", "Harbor Light", "done", "2", "3", today="2026-10-03")
rc, out, err = go("kit-author", "launch", "Harbor Light", "sales")
check(rc == 0 and "no sales under that title" in out, "no report", (rc, out, err))
put(tmp / "kdp.csv", "Title,Royalty Date,Units Sold,Royalty,Currency,Marketplace,Format\nHarbor Light: A Novel,2026-07-31,3,6.00,USD,Amazon.com,ebook\nHarbor Light,2026-10-31,40,80.00,USD,Amazon.com,ebook\n"
    "Harbor Lights of Home,2026-10-31,500,900.00,USD,Amazon.com,ebook\nTides,2026-11-30,2,4.00,USD,Amazon.com,ebook\n")
rc, out, err = go("kit-author", "royalties", "import", tmp / "kdp.csv", "--platform", "kdp")
check(rc == 0, "the report is read", (rc, out, err))
rc, out, err = go("kit-author", "launch", "Harbor Light", "sales")
check(rc == 0 and "that month, Oct-2026:" in out and "40 sold, 80.00 USD" in out and "500" not in out, "each month's tasks beside its sales, and not another book's", (rc, out, err))
check("the month after, Nov-2026:" in out and "0 sold" in out.split("the month after, Nov-2026:")[1] and "that month, Aug-2026:" in out and "no report imported, so not known" in out.split("that month, Aug-2026:")[1].split("\n")[0],
      "a month the store reported with none is none; a month with no report isn't", out)
check("2 tasks share this month" in out and "aren't sales because of it" in out and "never in a text" in out, "it doesn't credit a task", out)

# ---------------------------------------------------------------- 112: readers' questions, and the next book
print("readers' questions, and the next book")
book = put(tmp / "book.md", "# Chapter 1\n\nThe pilot's lantern was made of brass and burned whale oil through the winter storms.\n\nHis sister mended the nets and never spoke about the drowned captain.\n\n# Chapter 2\n\nThe harbor froze in January and the fishing boats sat idle for weeks.\n")
plan = put(tmp / "plan.md", "# The lighthouse keeper\n\n- Who buried the drowned captain, and where\n- Winter on the island\n")
asked = put(tmp / "asked.md", "1. What was the pilot's lantern made of?\n2. Who buried the drowned captain?\n3. Did the schoolteacher ever marry?\nLoved it!\n")
rc, out, err = go("kit-author", "questions", "Harbor Light", asked, "--next", plan, "--file", book)
check(rc == 1 and "3 questions: 1 answered, 1 planned, 1 missing" in out and out.index("schoolteacher") < out.index("buried"), "answered, planned, and missing", (rc, out, err))
check('the outline: "Who buried' in out and "brass" in out, "each with its passage or its line", out)
rc, out, err = go("kit-author", "questions", "Harbor Light", put(tmp / "one.md", "Did the captain love the schoolteacher?\n"), "--next", plan, "--file", book)
check(rc == 1 and "1 missing" in out, "one word in common isn't an answer", (rc, out, err))
rc, out, err = go("kit-author", "questions", "Harbor Light", put(tmp / "two.md", "Did the drowned captain poison the horse?\n"), "--next", plan, "--file", book)
check(rc == 1 and "1 missing" in out and "maybe not the same thing" in out, "nor are two, when what it asks about is nowhere", (rc, out, err))
rc, out, err = go("kit-author", "questions", "Harbor Light", put(tmp / "noq.md", "Loved it.\n"), "--next", plan, "--file", book)
check(rc == 0 and "No questions in" in out, "nothing asked", (rc, out, err))

# ---------------------------------------------------------------- 113: a sample packet that needs no permission
print("a sample packet that needs no permission")
LONG = "the sea keeps its own accounts and no man living has ever yet been shown the book in which they are written down in full by any hand"
OLDQ = "they that go down to the ships and do their business in great waters have seen more of wonder than all the scholars of the dry and dusty land"
ms = put(tmp / "ms.md", f"# Chapter 1\n\nThe pilot woke.\n\nHe thought of the line: \"{LONG}\" and slept.\n\nHis father used to say: \"{OLDQ}\" at supper.\n\nAs one writer has it, \"the tide is a patient and a careful thief\" (Marlowe, 2016).\n\n# Chapter 2\n\nMorning.\n")
rc, out, err = go("kit-author", "packet", "Harbor Light", ms, "--chapter", "1")
check(rc == 1 and "1 paragraph, 3 words" in out and "There's no rights log yet" in out and "1.4  Chapter 1, paragraph 4" in out and "a citation is on it" in out, "with no log every quotation is out, a short signed one too", (rc, out, err))
go("kit-author", "rights", "Harbor Light", "scan", ms, "--write")
go("kit-author", "rights", "Harbor Light", "set", "R2", "public-domain")
go("kit-author", "rights", "Harbor Light", "grant", "R1", "--from", "Example House", "--uses", "print,ebook")
rc, out, err = go("kit-author", "packet", "Harbor Light", ms, "--chapter", "1", "--write")
check(rc == 1 and "cleared for print,ebook, and a sample isn't named" in out and "1.3" not in out, "cleared for the book isn't cleared for a sample; public domain goes in", (rc, out, err))
saved = pathlib.Path(out.split("Saved: ")[1].strip())
text = saved.read_text(encoding="utf-8")
check("[Left out here: quotation]" in text and "great waters" in text and "own accounts" not in text and "patient" not in text and "Morning" not in text, "the draft has a mark where each was, and not its words", text)
rc, out, err = go("kit-author", "packet", "Harbor Light", ms, "--chapter", "1", "--with", "1.2")
check("in because you said so" in out and "1.2  Chapter 1, paragraph 2: quotation" in out, "his word puts one back, and it's still said", (rc, out, err))
check(refused("kit-author", "packet", "Harbor Light", ms, "--chapter", "1", "--with", "1.1"), "a mark nothing left out has")
rc, out, err = go("kit-author", "packet", "Harbor Light", ms, "--chapter", "2")
check(rc == 0 and "Left out" not in out, "nothing to leave out", (rc, out, err))
rc, out, err = go("kit-author", "packet", "Harbor Light", put(tmp / "verse.md", "# Chapter 1\n\nHe read it aloud: \"He maketh the storm a calm, so that the waves thereof are still\" (Psalm 107:29, NIV).\n\nShort.\n"), "--chapter", "1")
check(rc == 1 and "! Scripture, NIV" in out and "at or over" in out, "a verse within the book's limit can be too much of a short sample", (rc, out, err))

# ---------------------------------------------------------------- 114: index entries worth their place
print("index entries worth their place")
ms = put(tmp / "index.md", "# Chapter 1\n\nA mooring is a fixed place to tie a boat. The mooring at Pell held.\n\nHe passed the chandlery on his way home that night.\n\n# Chapter 2\n\nNothing was at its mooring by then.\n\nCaptain Ann Marlowe spoke first.\n\nAnn Marlowe had the floor for an hour, and Marlowe used it.\n")
idx = put(tmp / "index.txt", "Index\nchandlery, 4\nforgiveness, 9, 12\nMarlowe, Ann, 7\nMarlowe, Peter, 7\nmooring, 1-3, 7\nropes. See mooring\n")
rc, out, err = go("kit-author", "index", "Harbor Light", "worth", "--index", idx, "--file", ms)
check(rc == 1 and "chandlery: Chapter 1 (par. 2)" in out.split("The book talks")[0] and "forgiveness" in out.split("Not in the book")[1], "a passing mention, and a word that isn't there", (rc, out, err))
check("mooring: Chapter 1 (par. 1); only in passing: Chapter 2 (par. 1)" in out and "5 terms" in out, "the real reference apart from the passing one, by chapter", out)
check("Marlowe, Ann: Chapter 2 (par. 2, 3)" in out and "Marlowe, Peter" in out.split("Not in the book")[1], "two people with one surname aren't mixed", out)
rc, out, err = go("kit-author", "index", "Harbor Light", "worth", "--index", put(tmp / "empty.txt", "Index\n"), "--file", ms)
check(rc == 0 and "No index terms" in out, "no terms", (rc, out, err))

# ---------------------------------------------------------------- 115: a glossary before translation
print("a glossary before translation")
ms = put(tmp / "gloss.md", "# Chapter 1\n\nThe turning they called *teshuvah* came slowly. Come home, said Micah to the boy.\n\nIn the fullness of the tide, Micah slept. He was *not* afraid.\n\n# Chapter 2\n\nAll things wait for the fullness of the tide. Then Micah rose at Pell.\n\n"
         "The fullness of the tide is no man's. The ark was old, and the Ark was holy, and they feared the Ark.\n\nHe lit the Lamp, and set the Lamp by a lamp, and that lamp by a lamp.\n")
rc, out, err = go("kit-author", "glossary", ms, "--write")
check(rc == 0 and "teshuvah (in italics)" in out and "Micah (3 times)" in out and "fullness of the tide (3 times)" in out and 'Chapter 1, paragraph 1: "The turning they called teshuvah came slowly.' in out, "words, names, and phrases, with their sentences", (rc, out, err))
check("\n  not (" not in out and "\n  Come" not in out and "\n  All" not in out and "\n  Pell" not in out, "stress isn't a term, and a word that starts a sentence isn't a name", out)
check("\n  The" not in out and "\n  In " not in out and "\n  Lamp" not in out, "nor is The or In, or a word with a stray capital", out)
check('Ark (2 times); also "ark", without the capital: one meaning or two?' in out, "one word with two lives is asked about", out)
check("| teshuvah | Special words |   |" in pathlib.Path(out.split("Saved: ")[1].strip()).read_text(encoding="utf-8"), "a table with room for the translation")
rc, out, err = go("kit-author", "glossary", put(tmp / "bare.md", "# One\n\nIt rained. We slept.\n"))
check(rc == 0 and "Nothing to settle first" in out, "nothing special", (rc, out, err))

# ---------------------------------------------------------------- 117: a spoiler check
print("a spoiler check")
ms = put(tmp / "plot.md", "# Chapter 1\n\nMicah and his brother Joel shared a boat.\n\n# Chapter 2\n\nThe boat was gone in the morning.\n\n# Chapter 3\n\nIt was Micah who had sold the boat to the stranger.\n")
guide = put(tmp / "guide.md", "# Chapter 1\n\nMicah and Joel share a boat.\n\n# Chapter 2\n\nWhy might Micah have sold the boat?\n\n# Chapter 3\n\nWhy did Micah sell it? Micah sold the boat for silver.\n")
ad = put(tmp / "ad.txt", "Two brothers. One boat. A morning that changed everything.\n")
rc, out, err = go("kit-author", "spoilers", ms, "--fact", "Micah sold the boat", "--against", guide, "--against", ad)
check(rc == 1 and "first told in Chapter 3, paragraph 1" in out and "GIVES IT AWAY: guide.md, for a reader who has finished Chapter 2" in out and out.count("GIVES IT AWAY") == 1, "the guide to chapter 2 says it; the guide to chapter 3 may", (rc, out, err))
check("ad.txt" not in out, "what only names the boat gives nothing away", out)
rc, out, err = go("kit-author", "spoilers", ms, "--fact", "Micah sold the boat", "--against", ad)
check(rc == 0 and "Nothing found that gives one away" in out and "isn't found" in out, "nothing given away", (rc, out, err))
rc, out, err = go("kit-author", "spoilers", ms, "--fact", "Joel drowned in winter")
check(rc == 1 and "no paragraph has all of these words" in out, "a fact it can't place isn't guessed", (rc, out, err))
rc, out, err = go("kit-author", "spoilers", ms, "--fact", "ch. 2: Micah sold the boat", "--against", guide)
check(rc == 0 and "told in Chapter 2, you said" in out, "where he says it's told, it's told", (rc, out, err))

# ---------------------------------------------------------------- 108: this contract and your last ones
print("this contract and your last ones")
OLD1 = "PUBLISHING AGREEMENT\n\nBetween the Author and Example House.\n\n1. Grant of Rights. The Author grants the Publisher the right to publish the Work in print in the United States.\n\n2. Royalties. The Publisher will pay the Author 10% of net receipts within 60 days.\n\n" \
       "3. Reversion. If the Work is out of print for six months, all rights return to the Author on request.\n\n4. Governing Law. This agreement is governed by the law of Georgia.\n"
OLD2 = "# Speaking agreement\n\n## Cancellation\n\nEither side may cancel with 30 days of notice in writing.\n\n## Recording\n\nThe host may record the talk for its own members.\n"
NEW = "1. Grant of Rights. The Author grants the Publisher the right to publish the Work in print in the United States.\n\n2. Royalties. The Publisher will pay the Author 8% of net receipts within 90 days.\n\n" \
      "3. Option. The Publisher may publish the Author's next two books on the same terms.\n\n4. Applicable Law. This agreement is governed by the law of Georgia.\n"
o1, o2, n1 = put(tmp / "first.txt", OLD1), put(tmp / "talk.md", OLD2), put(tmp / "new.txt", NEW)
rc, out, err = go("kit-pdfdiff", "clauses", n1, o1, o2, "--all")
check(rc == 1 and "Option:" in out.split("Missing here")[0] and "Reversion (first.txt)" in out.split("Missing here")[1], "what's new, and what's missing", (rc, out, err))
check("numbers: 10%, 60 days before; 8%, 90 days now" in out and "Grant of Rights: as in first.txt" in out, "what changed, its numbers first", out)
check("Applicable Law: as in first.txt, where it's \"Governing Law\"" in out and "legal advice" in out, "a clause renamed isn't new and missing", out)
buried = put(tmp / "buried.txt", NEW + "\n5. General. If the Work is out of print for six months, all rights return to the Author on request. Notices go by mail to both sides at the addresses above, and count from the day they arrive. Headings are for convenience. A copy signed by email counts as an original. Nobody may change these terms except in writing.\n")
rc, out, err = go("kit-pdfdiff", "clauses", buried, o1)
check("Reversion (first.txt): 1 of its 1 sentence is in this one, under General" in out and "Missing here" not in out, "a clause folded into another isn't called missing", (rc, out, err))
rc, out, err = go("kit-pdfdiff", "clauses", o1, o1)
check(rc == 0 and "0 new, 0 missing, 0 changed" in out, "nothing to show", (rc, out, err))
rc, out, err = go("kit-pdfdiff", "clauses", put(tmp / "flat.txt", "we agree to speak on the day and be paid.\n"), o1)
check(rc == 1 and "no clause titles" in out, "a letter with no clauses", (rc, out, err))

done("1.10.1 books and agreements")
