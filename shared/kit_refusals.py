"""kit_refusals: the kinds of no a command gives, each with a code that stays and one short way out (1.10).

A command still says no in its own words, and they aren't changed. This knows the kind by the words, so one kind has one code and one
way out whichever command, page or text it came from. On a screen of your own, the code comes under the message; anywhere else (a
session, a run, a program reading the answer) nothing is added, unless KIT_CODES=on, and `kit-logs refusal "THE WORDS"` says it.

  KINDS                [(code, what it is, how its words are known, the way out)], the first that fits first. A code is never given to
                       another kind: one that goes leaves its number unused
  kind_of(words)       the row for a message, or None: a command's own answer to its own question ("the end is before the start") has no
                       kind, and says what to do itself
  find(code)           the row for a code (K03, k3)
  watch(prog)          called as a command starts, when its errors go to a screen (kit_opts.ready)

What it can't tell: a message whose words are its own, which is most of them. Standard library only.
"""
import atexit
import re
import sys

KINDS = [
    ("K01", "a record Kit can't read, left as it is",
     r"Nothing was changed\. (?:Fix the file|.*put back)|left as it is; kit doctor|(?:isn't|not) valid JSON|holds .+ where .+ belongs",
     "never delete or empty the file; fix it, or put back the copy from the save before (kit-undo, or NAME.prev), then run this again"),
    ("K02", "another Kit command has the record", r"in use by another Kit|has been in use by .+ for [\d.]+ seconds",
     "run it again in a minute; kit-tasks says what's running"),
    ("K03", "another Kit command changed the record first", r"was changed by another Kit command",
     "nothing was saved over it: run it again, and it starts from the record as it is now"),
    ("K04", "Kit is read-only here", r"Kit is read-only here|This is only a try \(kit-try\)",
     "run it in a session or a terminal of your own, without KIT_READ_ONLY"),
    ("K05", "Kit is paused", r"\bKit is paused\b", "kit-pause resume starts it again"),
    ("K06", "the month's budget is used up", r"budget is used up", "kit-cost shows what was spent; the budget is yours to raise in kit-settings"),
    ("K07", "a scheduled run may not do this", r"a scheduled run (?:doesn't|can't|may not)", "ask for it in a session"),
    ("K08", "it needs your yes", r"no one (?:is |was )?at the keyboard|needs you at the keyboard|\badd --(?:yes|write)\b|needs the owner's yes",
     "look at what it would do, then run it with --yes, or from a terminal where it can ask"),
    ("K09", "it looks like something Kit doesn't keep", r"Kit doesn't keep (?:those|codes|it)|looks like (?:it holds |it has )?a (?:code|password|credential|card|secret)",
     "leave the number or password out, and say who has it or where it is"),
    ("K10", "a closed folder", r"this folder is closed|is in a closed folder|nobody has said what .+ may read", "kit-privacy readers says who may read it, and why"),
    ("K11", "a program this computer doesn't have", r"isn't installed|not installed here|this computer doesn't have it|there's no such program", "DEPENDENCIES.md (with Kit on GitHub) says what needs it, and what works without"),
    ("K12", "a sign-in or a credential", r"needs a credential|no Keychain entry|no Windows Credential Manager entry|Keychain entry .+ is empty|not signed in|sign-in (?:has )?(?:lapsed|expired)",
     "store it or sign in again, then run this again; kit-expiry tokens lists what's stored, by name only"),
    ("K13", "another program or site didn't answer", r"didn't answer\b|answered with nothing|gave an answer (?:that can't be read|of the wrong kind)|couldn't be asked",
     "try again in a few minutes; kit-logs errors says how often it's happened"),
    ("K14", "an option it doesn't have", r"no option --|unrecognized arguments", "the command with --help lists its options"),
    ("K15", "an option with no value", r"--?[a-z][\w-]* needs a value|expected (?:one|at least one|\d+) argument", "give the value right after the option"),
    ("K16", "words it can't use", r"^no (?:sub)?command\b|not sure what .+ is \(|^unknown(?: command)?:|invalid choice|arguments are required", "the command with --help shows every form"),
    ("K17", "a date it can't read", r"not a date|isn't a day on the calendar|isn't a date|use YYYY-MM-DD|a month is YYYY-MM|--month is like", "write it 2026-12-30, or a month as 2026-12"),
    ("K18", "a number it can't use", r"is a (?:whole )?number(?:,| from| or|$)|not an amount|isn't a number|takes a number|is an amount, like", "write it in figures, within the range it names"),
    ("K19", "more than one fits", r"fits more than one|more than one .+ (?:matches|fits)|fit more than one", "give more of the name, or the number its list prints"),
    ("K20", "a file that isn't there or can't be read", r"no such (?:file|folder)|^no file \S|can't (?:read|use|open) \S|couldn't read \S|can't be read|isn't a (?:file|text file|Word document)", "check the path, and that the file opens on this computer"),
    ("K21", "something is there already", r"is already there|already exists|is already on (?:the|your) ", "nothing was replaced: name another, or use the form it names to change the one that's there"),
    ("K22", "nothing by that name", r"^no [\w' ]+ ['\"\d]|^no \w+ [A-Z]?\d+\b|^nothing (?!was ).+ (?:like|fits|named|is number) ", "the command's own list shows the names and numbers it has"),
]


def kind_of(words):
    said = str(words or "").strip()
    said = re.sub(r"^(?:kit[\w-]*|todo|trail-guard)(?:\.py)?: (?:error: |refused: )?", "", said, flags=re.M)
    return next((row for row in KINDS if re.search(row[2], said, re.M)), None)


def find(code):
    m = re.fullmatch(r"[Kk]?0*(\d{1,3})", str(code or "").strip())
    return next((row for row in KINDS if m and int(row[0][1:]) == int(m.group(1))), None)


def said(row):
    return f"({row[0]}, {row[1]}. The way out: {row[3]}.)"


def watch(prog):
    """On a screen of your own, the code under what a command said went wrong. The message itself is printed first, as it always was."""
    try:
        write, heard = sys.stderr.write, []

        def note(text):
            heard.append(str(text))
            del heard[:-40]
            return write(text)
        sys.stderr.write = note
    except (AttributeError, ValueError):
        return

    def leave():
        lines = [ln for ln in "".join(heard).splitlines() if ln.startswith(prog + ": ")]
        row = kind_of(lines[-1]) if lines else None
        if row:
            print(said(row), file=sys.stderr)
    atexit.register(leave)
