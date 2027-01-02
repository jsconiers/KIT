"""kit_inscribe: short messages to write by hand in a book (1.8.47), for kit-author sign. Nothing here is signed or
sent, and no model is called: it's a bank of lines, and the rules for choosing among them.

  WHO                         who the book is for: {key: (what it's called, the words that also mean it)}
  choices(who, length, title, name, about="", verse=None, mine=(), used=(), n=4)
                              [{"id", "text"}]: up to N messages that fit, the author's own first, then the ones not
                              used yet, then (when every one has been used) the ones used longest ago
  spelled(name)               the name a letter at a time, to check with the person
  cards(title, mine, verses)  one page for a phone or a printer, with the name typed in on the page; it needs no
                              connection

Lengths: a line; two or three sentences; or half a page. {title} is the book, and {name} the person.
"""
import hashlib
import html
import json

WHO = {
    "reader": ("a reader", "reader new stranger customer"),
    "buyer": ("someone who bought it from you directly", "buyer purchaser customer order mail"),
    "colleague": ("a colleague", "colleague coworker peer manager team work"),
    "friend": ("a friend", "friend neighbor"),
    "family": ("family", "family son daughter mother father sister brother cousin wife husband aunt uncle"),
    "gift": ("someone it's a gift for", "gift present"),
    "birthday": ("a birthday", "birthday"),
    "church": ("a member of a congregation", "church member congregation elder"),
    "minister": ("a fellow minister or teacher", "minister pastor chaplain preacher teacher"),
    "early": ("an early reader or reviewer", "early reviewer advance beta endorser"),
    "young": ("a young reader or a graduate", "young student graduate teen child"),
    "hard": ("someone in a hard season", "hard grief grieving sick loss encouragement"),
    "host": ("a host, a library, or a bookstore", "host library bookstore store club"),
}
LENGTHS = ("line", "short", "half")

LINE = {
    "reader": ["May {title} find you at the right time.", "Thank you for giving {title} a place on your shelf.",
               "I wrote this hoping someone like you would open it.", "Here's to the pages that stay with you.",
               "Glad our paths crossed over a book.", "Read slowly. The best parts are quiet."],
    "buyer": ["Thank you for sending for this one yourself.", "This copy came straight from my desk to you.",
              "Your support means more than you know.", "Packed with thanks, from my hands to yours.",
              "Thank you for buying this one from me."],
    "colleague": ["With respect for the work we do together.", "Thank you for making the work better.",
                  "From one side of my life to someone I know from the other.", "It's a privilege to work beside you.",
                  "Now you know what I do after hours."],
    "friend": ["You've heard about this book long enough. Here it is.", "For a friend who kept asking how it was going.",
               "Friends like you are why books get finished.", "Thank you for being in the story behind the story.",
               "With love, and thanks for the long talks."],
    "family": ["You were in this long before the first page.", "Everything good in here started at home.",
               "With love, always.", "Thank you for giving me the time to write it.", "This one belongs to you, too."],
    "gift": ["Someone who cares about you wanted you to have this.", "A gift chosen with you in mind.",
             "May this be as good a gift as the friendship behind it.", "Given with love, and signed with thanks.",
             "Somebody thinks a lot of you. I can see why."],
    "birthday": ["Happy birthday. May this year be a good chapter.", "A new year, and a new book to open it with.",
                 "Happy birthday, and many good pages ahead.", "Here's to the story you're still writing.",
                 "May your year read even better than this."],
    "church": ["Thank you for your prayers and your faithfulness.", "Grateful to walk this road with you.",
               "May these pages strengthen what you already know.", "With thanks to God for you.",
               "Your faithfulness preaches."],
    "minister": ["Thank you for the word you carry.", "From one laborer to another.", "Keep feeding the flock. We need you.",
                 "May this refresh the one who refreshes others.", "With respect for your calling."],
    "early": ["You read it before it was ready, and made it better.", "Your notes are in these pages.",
              "Thank you for reading the rough version kindly.", "This book is stronger because of you.",
              "First through the door, and I'm grateful."],
    "young": ["Keep reading. Keep asking. Keep going.", "Your story is just getting started.",
              "I can't wait to read what you write.", "Dream big, and do the next small thing.",
              "Be brave. The good chapters are ahead."],
    "hard": ["May you find a little rest in these pages.", "You're not walking through this alone.",
             "Holding you in my thoughts and prayers.", "Take it one page at a time.", "For the days when a little light helps."],
    "host": ["Thank you for making room for stories.", "Thank you for the welcome, and for the work you do.",
             "Places like yours keep books alive.", "With thanks for opening your doors.",
             "Grateful to be on your shelves."],
}
SHORT = {
    "reader": ["Thank you for picking up {title}. I hope you find something here you were looking for, and one thing you weren't.",
               "I wrote {title} one page at a time, and wondered who would read it. I'm glad it's you.",
               "Thank you for reading. If a page stays with you, pass it on to someone who needs it.",
               "I hope {title} keeps you good company. Thank you for giving it your time."],
    "buyer": ["Thank you for ordering {title} from me directly. I packed this one myself, and I hope it's worth the wait.",
              "It means a great deal that you sought this book out. I hope {title} rewards you for it.",
              "Thank you for your order and your kindness. When you've finished, I'd love to know which part stayed with you."],
    "colleague": ["Thank you for the way you work and the way you treat people. I'm glad to share this other part of my life with you.",
                  "You've seen me in a lot of meetings. Here's what I was thinking about on the way home.",
                  "It's a gift to work with people I respect. I hope you enjoy {title}."],
    "friend": ["You believed in this book when it was only an idea. Thank you for every time you asked about it.",
               "Good friends tell you to keep going, and good friends tell you the truth. Thank you for both.",
               "I'm grateful for you. I hope you hear my voice in {title}, and forgive me where you do."],
    "family": ["You gave up some of our time together so I could write this. I haven't forgotten, and I'm grateful.",
               "So much of what I know about love and patience I learned from you. Look for yourself in here.",
               "Before anyone else read a word of this, you were cheering. Thank you. I love you."],
    "gift": ["This book was chosen for you by someone who knows what you'd enjoy. I hope they were right about {title}.",
             "A gift like this says somebody was thinking of you. I'm honored to be part of it.",
             "May {title} bring you as much joy as the person who gave it hoped it would."],
    "birthday": ["Happy birthday! I hope this year brings you good health, good company, and time to read.",
                 "Another year of your story, and I'm glad to add a small page to it. Happy birthday.",
                 "Happy birthday. May the year ahead surprise you with grace, and may {title} be a good start to it."],
    "church": ["Thank you for your prayers, your service, and your steady faith. You encourage me more than you know.",
               "It's a blessing to worship and work beside you. I pray {title} strengthens you as you've strengthened others.",
               "God has used people like you to teach me much of what's in this book. Thank you."],
    "minister": ["Thank you for giving yourself to the work of ministry. I pray these pages put a little back into you.",
                 "You know the weight and the joy of this calling. I hope {title} gives you something for the road.",
                 "Iron sharpens iron. Thank you for the example you set, and for reading mine."],
    "early": ["You read {title} when it still had its work boots on. Your honesty made it a better book.",
              "Thank you for your time, your eye, and your encouragement. I've tried to earn all three.",
              "Every writer needs a reader who tells the truth with kindness. Thank you for being mine."],
    "young": ["I hope you never stop reading, and never stop asking good questions. The world needs what you're going to bring.",
              "You have more in you than you know yet. Read widely, work hard, and be kind.",
              "Someday I hope to stand in your line and have you sign a book for me."],
    "hard": ["I don't have words big enough for what you're carrying. I hope these pages keep you company while you carry it.",
             "Be gentle with yourself. Read a little, rest a little, and let people love you.",
             "I'm praying for strength for today and a little light for tomorrow."],
    "host": ["Thank you for the welcome and the care you put into this. Readers find books because of people like you.",
             "It was a joy to be with you. Thank you for making a place where stories and people can meet."],
}
MIDDLE = [
    "Books take a long time to write and only a moment to hand to someone, and this is the moment I look forward to.",
    "When I was writing, I tried to picture one person reading, not a crowd. Today that person is you.",
    "I hope you'll write in the margins, argue with me a little, and turn down the corners of the pages you want to find again.",
    "If something in {title} makes you think of a person who needs it, that may be the best use this copy could have.",
]
CLOSE = ["With gratitude,", "Grace and peace,", "With thanks and every good wish,", "Gratefully,"]
VERSES = [   # King James Version
    ("Numbers 6:24", "The LORD bless thee, and keep thee"),
    ("Philippians 1:3", "I thank my God upon every remembrance of you"),
    ("Proverbs 3:6", "In all thy ways acknowledge him, and he shall direct thy paths"),
    ("Isaiah 40:31", "They that wait upon the LORD shall renew their strength"),
    ("Joshua 1:9", "Be strong and of a good courage"),
    ("Psalm 119:105", "Thy word is a lamp unto my feet, and a light unto my path"),
    ("Philippians 4:13", "I can do all things through Christ which strengtheneth me"),
]


def who_is(word):
    """The kind of person WORD means, or None."""
    w = (word or "").strip().lower()
    if w in WHO:
        return w
    return next((k for k, (_t, also) in WHO.items() if w and w in also.split()), None)


def key_of(text):
    return hashlib.sha256(" ".join(text.lower().split()).encode("utf-8")).hexdigest()[:10]


def _once(texts):
    """TEXTS with no line twice, the first kept: one of the author's own may be in the bank too (1.10.2)."""
    out = {}
    for t in texts:
        out.setdefault(key_of(t), t)
    return list(out.values())


def _bank(who, length):
    if length == "line":
        return LINE[who]
    if length == "short":
        return SHORT[who]
    return [f"{s}\n\n{MIDDLE[(i + len(who)) % len(MIDDLE)]}" for i, s in enumerate(SHORT[who])]


def dress(text, title, name, about="", verse=None, length="short"):
    """A bank line as it would be written: the name first, what's personal next, then the message and the verse."""
    body = text.replace("{title}", title)
    if about.strip():
        a = about.strip()
        a = a[0].upper() + a[1:]
        body = (a if a.rstrip("\"'\u201d\u2019)").endswith((".", "!", "?")) else a + ".") + " " + body      # its stop may be inside a quotation (1.10.2)
    out = f"{name},\n{body}" if name else body
    if verse:
        ref, words = verse
        out += f"\n{words}. ({ref})" if words and length != "line" else f"\n{ref}"
    return out + ("\n\n" + CLOSE[len(text) % len(CLOSE)] if length == "half" else "")


def choices(who, length, title, name, about="", verse=None, mine=(), used=(), n=4):
    """MINE: [{"who", "length", "text"}], the author's own. USED: keys, the latest first."""
    if who not in WHO or length not in LENGTHS:
        raise ValueError("who, or how long?")
    own = [m["text"] for m in mine if m.get("who") in (who, "", None) and m.get("length", length) == length]
    pool = _once(own + _bank(who, length))
    if about:                          # what's personal reads best without a second opening about the book
        pool = [t for t in pool if not t.startswith("Thank you for ordering")] or pool
    order = {k: i for i, k in enumerate(used)}
    fresh = [t for t in pool if key_of(t) not in order]
    old = sorted((t for t in pool if key_of(t) in order), key=lambda t: -order[key_of(t)])
    return [{"id": key_of(t), "own": t in own, "text": dress(t, title, name, about, verse, length)} for t in (fresh + old)[:n]]


def spelled(name):
    return "   ".join("-".join(w.upper()) for w in name.split())


def cards(title, mine=(), verses=()):
    """The page: pick who it's for and how long, type the name, and copy the message out by hand. Works offline."""
    e = html.escape
    bank = {w: {k: _once([m["text"] for m in mine if m.get("who") in (w, "", None) and m.get("length", k) == k] + _bank(w, k))
                for k in LENGTHS} for w in WHO}
    data = json.dumps({"title": title, "bank": bank, "verses": [f"{w}. ({r})" for r, w in (list(verses) + VERSES)]},
                      ensure_ascii=False).replace("<", "\\u003c")
    who = "".join(f'<option value="{k}">{e(t[0].upper() + t[1:])}</option>' for k, (t, _a) in WHO.items())
    printed = "".join(f"<h2>{e(WHO[w][0][0].upper() + WHO[w][0][1:])}</h2><ul>" + "".join(
        f"<li>{e(t.replace('{title}', title))}</li>" for t in bank[w]["line"] + bank[w]["short"]) + "</ul>" for w in WHO)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Messages for signing: {e(title)}</title><style>
:root{{color-scheme:light dark;--bg:#faf7f1;--fg:#221d16;--mut:#6a6155;--line:#ddd3c3;--card:#fff;--acc:#7a3b12}}
@media(prefers-color-scheme:dark){{:root{{--bg:#1a1714;--fg:#f3ece0;--mut:#b9ad9c;--line:#443c32;--card:#24201b;--acc:#f0b07f}}}}
body{{font:1.1rem/1.5 Georgia,"Times New Roman",serif;margin:0;background:var(--bg);color:var(--fg)}}
main{{max-width:36rem;margin:0 auto;padding:1rem}}h1{{font-size:1.3rem;margin:.2rem 0 1rem}}
label{{display:block;font:600 .95rem system-ui,sans-serif;margin:.7rem 0 .2rem}}
*{{box-sizing:border-box}}input,select,button{{font:1.05rem system-ui,sans-serif;width:100%;padding:.65rem;border:1px solid var(--line);border-radius:10px;
background:var(--card);color:var(--fg)}}button{{background:var(--acc);color:var(--bg);border:0;font-weight:600;margin-top:1rem}}
#say{{white-space:pre-line;font-size:1.45rem;line-height:1.5;background:var(--card);border:1px solid var(--line);border-radius:14px;
padding:1.2rem;margin:1.1rem 0;min-height:9rem}}#spell{{font:700 1.7rem/1.4 ui-monospace,Menlo,monospace;letter-spacing:.06em;overflow-wrap:anywhere}}
.mut{{color:var(--mut);font-size:.95rem}}#all{{display:none}}
:focus-visible{{outline:3px solid var(--acc);outline-offset:2px}}
@media print{{main>:not(h1):not(#all){{display:none}}#all{{display:block;font-size:11pt}}#all li{{margin:.25rem 0;break-inside:avoid}}}}
</style></head><body><main><h1>Messages for signing: {e(title)}</h1>
<label for="name">Their name</label><input id="name" autocomplete="off" autocapitalize="words">
<p id="spell" aria-live="polite"></p>
<label for="who">It's for</label><select id="who">{who}</select>
<label for="len">How long</label><select id="len"><option value="line">One line</option><option value="short" selected>Two or three sentences</option>
<option value="half">Half a page</option></select>
<label for="verse">A verse</label><select id="verse"><option value="">None</option></select>
<div id="say" aria-live="polite"></div><button type="button" id="next">Another one</button>
<p class="mut">No message comes up twice until every one has. This page keeps nothing and needs no connection. Print it for all of them.</p>
<div id="all">{printed}</div></main>
<script>
var D={data},at={{}},$=function(i){{return document.getElementById(i);}};
D.verses.forEach(function(v){{var o=document.createElement('option');o.textContent=v;o.value=v;$('verse').appendChild(o);}});
function show(step){{var k=$('who').value+'|'+$('len').value,b=D.bank[$('who').value][$('len').value],i=at[k]||0;
if(step)i=(i+1)%b.length;at[k]=i;var n=$('name').value.trim();
$('say').textContent=(n?n+',\\n':'')+b[i].split('{{title}}').join(D.title)+($('verse').value?'\\n'+$('verse').value:'');
$('spell').textContent=n?n.toUpperCase().split(' ').map(function(w){{return Array.from(w).join('-');}}).join('   '):'';}}
['name','who','len','verse'].forEach(function(i){{$(i).addEventListener('input',function(){{show(0);}});}});
$('next').addEventListener('click',function(){{show(1);}});show(0);
</script></body></html>
"""
