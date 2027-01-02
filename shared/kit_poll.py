"""kit_poll: a poll's last votes (1.10.2): what each choice has, and the fewest replies still to come that could change the winner.

  kit-meetload poll FILE|- [--invited 12 | --invited "Ana; Ben; Cy"]
        FILE is the poll's export or a table pasted in: a name on each row and a choice over each column, one choice beside each name, or each
        choice with its count

  read(rows)              {"options": [...], "people": [(name, {option: "yes", "maybe", "no", "blank" or "unclear"})], "counts": {option: n} or
                          None, "x": whether an x was read as a yes, "no": whether the file writes its noes}. desk.Fail when it isn't a poll
  standing(poll)          {option: (yes, maybe)}
  needed(votes)           [(option, replies to tie the lead, replies to pass it)] for each choice behind, the closest first

A reply counts for a choice only when it says yes to it. "If need be" is shown beside the count and never in it. Who hasn't answered is said
by name only when the file (or --invited) names them. Nothing is kept or sent. Standard library only.
"""
import re

import kit_desk as desk
import kit_rowsin

YES = {"yes", "y", "ok", "okay", "x", "1", "true", "available", "works", "can", "in", "\u2713", "\u2714", "\u2705", "\u2611"}
MAYBE = {"(ok)", "(yes)", "(y)", "(x)", "if need be", "ifneedbe", "if needed", "maybe", "tentative", "?", "~", "possibly"}
NO = {"no", "n", "0", "false", "unavailable", "can't", "cannot", "-", "\u2013", "\u2014", "\u2717", "\u2718", "\u274c", "\u2610"}
WAITING = {"no reply", "no response", "no answer", "not answered", "not responded", "pending", "awaiting", "awaiting reply", "waiting", "hasn't answered"}
SUMS = re.compile(r"(?i)^(?:count|total|totals|votes|sum|yes(?: votes)?|available|tally|result|results)\b:?")
WHO = re.compile(r"(?i)^(?:name|names|who|person|people|participant|participants|voter|respondent|attendee|invitee)s?\b")
PICK = re.compile(r"(?i)^(?:choice|choices|vote|votes|pick|picks|answer|answers|option|options|selected|selection|time|times|reply)\b")
MANY = re.compile(r"(?i)^(?:count|counts|votes|yes|total|replies|number)\b")


def _mark(cell):
    c = " ".join(cell.lower().replace("\ufe0f", "").split()).rstrip("!.")
    return "blank" if not c else "waiting" if c in WAITING else "yes" if c in YES else "maybe" if c in MAYBE else "no" if c in NO else "unclear"


def _heads(rows, at, width):
    """The names over the columns: the rows above the first answers, put together (a month over its days, over their times)."""
    first = at
    while first > 0 and sum(1 for c in rows[first - 1][1:] if c) >= (2 if width > 2 else 1):
        first -= 1
    parts = [[] for _ in range(width)]
    for n in range(first, at):
        last = ""
        for i in range(1, width):
            c = rows[n][i] if i < len(rows[n]) else ""
            last = c or (last if n < at - 1 else "")
            if last:
                parts[i].append(last)
    return first, [" ".join(p) for p in parts]


def read(rows):
    long = [len(r) for r in rows if isinstance(r, kit_rowsin.Spaced) and len(r) > 1]
    if len(set(long)) > 1:
        raise desk.Fail("that table's columns are lined up with spaces and some of its boxes are empty, so which choice a yes is under can't be told. Save it as .csv, or paste it from the spreadsheet itself")
    wide = [list(r) for r in rows]
    at = next((i for r in wide[:6] for i, c in enumerate(r) if i and WHO.match(c) and re.match(r"(?i)$|time ?stamp|date|submitted|#|no\.?$|id$", r[0])), None)
    if at is not None:                                           # a form's export: when it came stands before who it's from
        wide = [[r[at] if at < len(r) else ""] + r[:at] + r[at + 1:] for r in wide]
    used = {c.strip().lower() for r in wide for c in r[1:]}
    crossed = "x" in used and bool(used & (YES - {"x", "1", "in", "can"}))       # an x beside ticks or ok's may be a no: nobody is counted by it
    for i, r in enumerate(wide):                                 # one choice beside each name, or each choice with its count
        if len([c for c in r if c]) >= 2:
            who, pick = next((n for n, c in enumerate(r) if WHO.match(c)), None), next((n for n, c in enumerate(r) if PICK.match(c)), None)
            body = wide[i + 1:]
            if who is not None and pick is not None and who != pick and len([c for c in r if c and not re.match(r"(?i)when|date|email|comment|note|time ?stamp", c)]) == 2 and body \
                    and not all(_mark(x[pick] if pick < len(x) else "") != "unclear" for x in body):
                return _listed(body, who, pick)
            if len(r) == 2 and MANY.match(r[1]) and not WHO.match(r[0]) and body and all(len(x) == 2 and kit_rowsin.number(x[1]) is not None for x in body):
                counts = {x[0]: int(kit_rowsin.number(x[1])) for x in body if not SUMS.match(x[0])}
                if len(counts) > 1:
                    return {"options": list(counts), "people": [], "counts": counts, "x": False, "no": False}
            break
    width = max((len(r) for r in wide), default=0)
    at = next((i for i, r in enumerate(wide) if i and r[0] and not SUMS.match(r[0]) and len(r) > 1 and any(_mark(c) not in ("unclear", "blank") for c in r[1:])
               and sum(_mark(c) == "unclear" for c in r[1:]) * 2 <= len(r) - 1), None)
    if at is None:                                               # nobody has answered yet
        at = next((i + 1 for i, r in enumerate(wide[:-1]) if WHO.match(r[0]) and sum(1 for c in r[1:] if c) > 1 and not any(c for x in wide[i + 1:] for c in x[1:])), None)
    if at is None or width < 2:
        raise desk.Fail("that doesn't read as a poll: it wants a name on each row and a choice over each column (yes, ok, x, no, or blank under it), one choice beside each name, or each choice with its count")
    top = at
    while top > 1 and wide[top - 1][0] and not any(wide[top - 1][1:]):       # somebody above the first answer who left every box empty
        top -= 1
    if top < at and not any(wide[top - 1][1:]):
        top = at
    first, heads = _heads(wide, top, width)
    own = {i for i in range(1, width) if any(i < len(r) and r[i] for r in wide[first:])}      # not a last column that only its day's name runs on into
    cols = [i for i in range(1, width) if heads[i] and i in own and not re.match(r"(?i)^(?:e-?mail|comments?|notes?|date|time ?stamp|submitted)\b", heads[i])]
    if len(cols) < 2:
        raise desk.Fail("that poll names fewer than two choices over its columns, so there's no winner to change")
    if len({heads[i] for i in cols}) < len(cols):
        raise desk.Fail("two of that poll's columns have the same name, so a vote can't be told from the other's: give each its own day and time")
    people, x = [], False
    for r in wide[top:]:
        if not r[0] or SUMS.match(r[0]):
            continue
        cells = {heads[i]: r[i] if i < len(r) else "" for i in cols}
        got = {h: "unclear" if crossed and c.strip().lower() == "x" else _mark(c) for h, c in cells.items()}
        x = x or not crossed and any(c.strip().lower() == "x" for c in cells.values())
        if "waiting" in got.values():
            got = {h: "blank" for h in got} if set(got.values()) <= {"waiting", "blank"} else {h: "blank" if m == "waiting" else m for h, m in got.items()}
        people.append((r[0], got))
    return {"options": [heads[i] for i in cols], "people": people, "counts": None, "x": x, "no": any("no" in g.values() for _n, g in people)}


def _listed(body, who, pick):
    options, people = {}, []
    for r in body:
        name, said = (r[i] if i < len(r) else "" for i in (who, pick))
        if not name or SUMS.match(name):
            continue
        picked = [] if _mark(said) in ("blank", "waiting") else [x.strip() for x in said.split(";") if x.strip()]
        for x in picked:
            options.setdefault(x.lower(), x)
        people.append((name, {x.lower() for x in picked}))
    if len(options) < 2:
        raise desk.Fail("everyone on that list picked the same one thing, or nobody has picked yet, so there's no second choice to weigh")
    return {"options": list(options.values()), "people": [(n, {o: "yes" if k in got else "no" if got else "blank" for k, o in options.items()}) for n, got in people],
            "counts": None, "x": False, "no": False, "only": True}


def standing(poll):
    if poll["counts"] is not None:
        return {o: (n, 0) for o, n in poll["counts"].items()}
    return {o: (sum(g[o] == "yes" for _n, g in poll["people"]), sum(g[o] == "maybe" for _n, g in poll["people"])) for o in poll["options"]}


def needed(votes):
    top = max(votes.values())
    return sorted(((o, top - n, top - n + 1) for o, n in votes.items() if n < top), key=lambda x: x[1])


def _same(a, b):
    a, b = (" ".join(re.sub(r"[^\w' ]", " ", x.lower()).split()) for x in (a, b))
    return a == b


def _invited(text, people):
    """(how many were asked, the names that haven't answered, notes) from --invited."""
    names = [p[0] for p in people]
    if re.fullmatch(r"\d{1,4}", text.strip()):
        return int(text), [], []
    asked = list(dict.fromkeys(" ".join(x.split()) for x in re.split(r"[;\n]", text) if x.strip()))
    if len(asked) < 2 and "," in text:
        raise desk.Fail('--invited is how many were asked, or their names with semicolons between them: "Ana; Ben; Cy"')
    left, notes = [], []
    for a in asked:
        if any(_same(a, n) for n in names):
            continue
        close = [n for n in names if set(a.lower().split()) & set(n.lower().split())]
        if close:
            notes.append(f"{a} was asked and isn't on the poll by that name; {' and '.join(close)} {'is' if len(close) == 1 else 'are'}. Counted as still to answer")
        left.append(a)
    extra = [n for n in names if not any(_same(a, n) for a in asked)]
    if extra:
        notes.append("On the poll and not on your list: " + "; ".join(extra))
    return len(asked), left, notes


def cmd_poll(_ml, argv):
    usage = 'kit-meetload poll FILE|- [--invited 12 | --invited "Ana; Ben; Cy"]'
    invited = desk.opt(argv, "--invited")
    if len(argv) != 1:
        raise desk.Fail(usage)
    poll = read(kit_rowsin.rows(argv[0]))
    both = standing(poll)
    votes = {o: y for o, (y, _m) in both.items()}
    gave = [(n, g) for n, g in poll["people"] if set(g.values()) != {"blank"}]
    blank = [n for n, g in poll["people"] if set(g.values()) == {"blank"}]
    total, left, notes = _invited(invited, gave) if invited else (None, [], [])
    left += [n for n in blank if not any(_same(n, x) for x in left)]
    answered = len(gave) if poll["counts"] is None else None
    waiting = None
    if total is not None and answered is not None:
        if not re.fullmatch(r"\d{1,4}", invited.strip()):
            waiting = len(left)
        elif total < answered:
            raise desk.Fail(f"{answered} have answered, more than the {total} you say were asked")
        else:
            waiting = total - answered
    elif blank:
        waiting = len(blank)
    top = max(votes.values())
    lead = [o for o in poll["options"] if votes[o] == top]
    if not top:
        print("Nobody has said yes to anything yet, so there's no winner to change.")
    elif len(lead) > 1:
        print(f"Tied at {desk.plural(top, 'vote')}: " + "; ".join(lead) + ".")
    else:
        print(f"{lead[0]} leads with {desk.plural(top, 'vote')}" + (f", from {desk.plural(answered, 'reply', 'replies')}" if answered is not None else "") + ".")
    for o in sorted(poll["options"], key=lambda o: -votes[o]):
        print(f"  {votes[o]:>3}  {o}" + (f"  (and {both[o][1]} if need be)" if both[o][1] else ""))
    behind = needed(votes)
    word = "choosing it" if poll.get("only") else f"saying yes to it and not to {'the leader' if len(lead) == 1 else 'those'}"
    if top and len(lead) > 1:
        print("One more reply that says yes to only one of them settles it." if waiting is None or waiting else "Everyone has answered, so the tie stands: it's yours to settle.")
        least = 1
    elif top:
        g = behind[0][1]
        near = [o for o, n, _p in behind if n == g]
        least = g
        print(f"The fewest replies that could change that: {g} to tie and {g + 1} to win, each {word}, for {' or '.join(near)}.")
    if top and waiting is not None and (waiting or len(lead) == 1):
        if waiting < least:
            print(f"{'Nobody is' if not waiting else 'Only ' + str(waiting) + (' is' if waiting == 1 else ' are')} still to answer, so new replies can't change it.")
        elif len(lead) == 1 and waiting == least:
            print(f"{waiting} {'is' if waiting == 1 else 'are'} still to answer: enough to tie it, and not to pass it.")
        else:
            print(f"{waiting} {'is' if waiting == 1 else 'are'} still to answer, so it isn't settled.")
    if left:
        print("Still to answer" + (", by name" if waiting is None or len(left) == waiting else f" ({len(left)} by name)") + ": " + "; ".join(left) + ".")
        if blank and not poll.get("only"):
            print("A row with every box empty is taken as no answer; a poll that leaves its noes empty would show someone who can make none of them the same way.")
    elif top and poll["counts"] is not None and total:
        print("The file gives counts and no names, and one person may have picked several, so how many of them have answered can't be told.")
    elif top and waiting is None:
        print("The file doesn't say who else was asked, so whether that many are left can't be told. --invited gives the number, or the names.")
    elif waiting:
        print("The file doesn't name who they are.")
    could = {o: y + m for o, (y, m) in both.items()}
    if top and any(m for _y, m in both.values()) and [o for o in poll["options"] if could[o] == max(could.values())] != lead:
        print("With every \"if need be\" taken as a yes, it would be " + " and ".join(o for o in poll["options"] if could[o] == max(could.values())) + " instead.")
    odd = [f"{n}, {o}" for n, g in poll["people"] for o in poll["options"] if g[o] == "unclear"]
    if odd:
        print(f"Not counted, as Kit can't read {'it' if len(odd) == 1 else 'them'} as yes or no: " + "; ".join(odd[:6]) + (f"; and {len(odd) - 6} more" if len(odd) > 6 else "") + ".")
    seen = [n.lower() for n, _g in poll["people"]]
    twice = sorted({n for n, _g in poll["people"] if seen.count(n.lower()) > 1})
    if twice:
        print("On it more than once, and counted each time: " + "; ".join(twice) + ".")
    if poll["no"] and any("blank" in g.values() for _n, g in gave):
        print("This poll writes its noes, so a box left empty by someone who answered is neither: it isn't counted as a yes.")
    if poll["x"]:
        print("An x is read as a yes.")
    for n in notes:
        print(n + ".")
    if top:
        print("Anyone who has answered could still change their mind; that isn't counted.")
    return 0
