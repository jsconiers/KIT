"""outlook_script: the AppleScript classic Outlook is asked with, and the asking (out of kitmail_outlook.py in 1.9.8).

Every value that goes into a script is quoted as an AppleScript string by q(); nothing is run from it. There is no script that
sends: a draft opens for you to review. osascript() runs one with a time limit, through Kit's one caller (1.9.9); KITMAIL_OSASCRIPT
names another program (tests)."""
import os

from outlook_base import Fail, TIMEOUT


# ---------------------------------------------------------------- AppleScript
def q(s):
    """An AppleScript string literal: backslashes and quotes escaped, line breaks kept as return characters."""
    s = str(s).replace("\\", "\\\\").replace('"', '\\"')
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    return '"' + '" & return & "'.join(s.split("\n")) + '"'


HELPERS = '''
on pad(n)
  set n to n as integer
  if n < 10 then return "0" & (n as text)
  return n as text
end pad
on stamp(d)
  try
    return ((year of d) as text) & "-" & my pad((month of d) as integer) & "-" & my pad(day of d) & " " & my pad(hours of d) & ":" & my pad(minutes of d)
  on error
    return ""
  end try
end stamp
on clean(t)
  try
    set t to t as text
  on error
    return ""
  end try
  set AppleScript's text item delimiters to {character id 28, character id 29, character id 30, character id 31}
  set parts to text items of t
  set AppleScript's text item delimiters to " "
  set t to parts as text
  set AppleScript's text item delimiters to ""
  return t
end clean
on acctOf(x)
  tell application id "com.microsoft.Outlook"
    try
      set a to account of x
      set nm to ""
      set em to ""
      try
        set nm to name of a
      end try
      try
        set em to email address of a
      end try
      return my clean(nm) & character id 29 & my clean(em)
    end try
  end tell
  return ""
end acctOf
on whoOf(r)
  tell application id "com.microsoft.Outlook"
    try
      set ea to r
      try
        set ea to email address of r
      end try
      set nm to ""
      set ad to ""
      try
        set nm to name of ea
      end try
      try
        set ad to address of ea
      end try
      if nm is missing value then set nm to ""
      if ad is missing value then set ad to ""
      if nm is "" then return my clean(ad)
      if ad is "" then return my clean(nm)
      return my clean(nm) & " <" & my clean(ad) & ">"
    on error
      return ""
    end try
  end tell
end whoOf
on listOf(xs)
  set out to {}
  repeat with r in xs
    set end of out to my whoOf(r)
  end repeat
  set AppleScript's text item delimiters to ", "
  set t to out as text
  set AppleScript's text item delimiters to ""
  return t
end listOf
on failedRow(nm, acctText, whyText)
  return "#failed" & character id 31 & my clean(nm) & character id 31 & acctText & character id 31 & my clean(whyText) & character id 30
end failedRow
on foldersOf(acct, which)
  set out to {}
  tell application id "com.microsoft.Outlook"
    if which is "inbox" or which is "all" then
      try
        set end of out to inbox of acct
      on error whyText number errNum
        if errNum is not -1728 then error whyText number errNum
      end try
    end if
    if which is "sent" or which is "all" then
      try
        set end of out to sent items of acct
      on error whyText number errNum
        if errNum is not -1728 then error whyText number errNum
      end try
    end if
  end tell
  return out
end foldersOf
on allAccounts()
  tell application id "com.microsoft.Outlook"
    set accts to {}
    try
      set accts to accts & (every exchange account)
    on error whyText number errNum
      if errNum is -1712 then error whyText number errNum
    end try
    try
      set accts to accts & (every imap account)
    on error whyText number errNum
      if errNum is -1712 then error whyText number errNum
    end try
    try
      set accts to accts & (every pop account)
    on error whyText number errNum
      if errNum is -1712 then error whyText number errNum
    end try
    return accts
  end tell
end allAccounts
'''


def script_accounts():
    return HELPERS + '''
-- kitmail: accounts
set out to ""
tell application id "com.microsoft.Outlook"
  with timeout of 60 seconds
    repeat with a in my allAccounts()
      set nm to ""
      set em to ""
      try
        set nm to name of a
      end try
      try
        set em to email address of a
      end try
      set out to out & my clean(nm) & character id 31 & my clean(em) & character id 30
    end repeat
  end timeout
end tell
return out
'''


# Outlook's own filter goes through the whole folder: four to ten seconds on an inbox of 14,000, whatever it finds. Outlook lists a
# folder newest first, so the newest dates are read in blocks until a whole block is older than the cutoff (1.10.1). Whenever that
# can't be relied on (a date out of order or missing, mail that came or went meanwhile, any error) it answers missing value, and
# the filter is asked as before. Only for a few days' listing: over a month it's no quicker.
QUICK_HOURS = 72
NEWEST = '''
on newest(f, cutoff)
  set blockSize to 50
  tell application id "com.microsoft.Outlook"
    try
      set total to count of messages of f
      set found to {}
      set prev to missing value
      set i to 1
      repeat while i is less than or equal to total
        set j to i + blockSize - 1
        if j > total then set j to total
        set ts to time received of messages i thru j of f
        if (count of ts) is not (j - i + 1) then return missing value
        set inWindow to 0
        repeat with k from 1 to count of ts
          set t to item k of ts
          if class of t is not date then return missing value
          if prev is not missing value then
            if t > prev then return missing value
          end if
          set prev to t
          if t > cutoff then set inWindow to k
        end repeat
        if inWindow is 0 then exit repeat
        set ms to messages i thru (i + inWindow - 1) of f
        if (count of ms) is not inWindow then return missing value
        repeat with k from 1 to inWindow
          set end of found to item k of ms
        end repeat
        set i to j + 1
        if blockSize < 200 then set blockSize to blockSize * 2
      end repeat
      if (count of messages of f) is not total then return missing value
      return found
    end try
  end tell
  return missing value
end newest
'''


def script_list(folder, hours=None, unread=False, limit=50, words=None, timefield="time received"):
    """Messages in each account's inbox, sent items, or both (FOLDER: inbox, sent, all) since HOURS ago. Each record:
    id, account (name and address), from, to, subject, time, read, flag. A folder Outlook couldn't list is a "#failed" record
    (its account, and why), never an empty folder (1.10.2)."""
    cond = f"{timefield} > cutoff" if hours else ""
    words = [words] if isinstance(words, str) else list(words or [])      # several: any of them, in one question (1.10.1)
    word = " or ".join(f"subject contains {q(w)}" for w in words)
    word = f"({word})" if len(words) > 1 else word
    where = " and ".join(x for x in (cond, word) if x)
    fetch = f"(messages of f whose {where})" if where else "(messages of f)"
    quick = bool(hours and hours <= QUICK_HOURS and not words and timefield == "time received")
    return HELPERS + (NEWEST if quick else "") + f'''
-- kitmail: list {folder}
set cutoff to (current date) - ({int(hours or 0)} * hours)
set out to ""
tell application id "com.microsoft.Outlook"
  with timeout of 120 seconds
    repeat with a in my allAccounts()
      set acctText to ""
      try
        set acctText to (my clean(name of a)) & character id 29
        set acctText to acctText & my clean(email address of a)
      end try
      set theFolders to {{}}
      try
        set theFolders to my foldersOf(a, "{folder}")
      on error whyText
        set out to out & my failedRow("", acctText, whyText)
      end try
      repeat with f in theFolders
        set n to 0
        set ms to {"my newest(f, cutoff)" if quick else "missing value"}
        if ms is missing value then
          set ms to {{}}
          try
            set ms to {fetch}
          on error whyText
            set out to out & my failedRow("", acctText, whyText)
          end try
        end if
        repeat with m in ms
          if n >= {int(limit) * 2} then exit repeat
          set isRead to true
          try
            set isRead to is read of m
          end try
          if not ({str(bool(unread)).lower()} and isRead) then
            set fl to ""
            try
              set fl to (todo flag of m) as text
            end try
            set out to out & (id of m as text) & character id 31 & my acctOf(m) & character id 31 & my whoOf(sender of m) & character id 31 & my listOf(to recipients of m) & character id 31 & my clean(subject of m) & character id 31 & my stamp({timefield} of m) & character id 31 & (isRead as text) & character id 31 & fl & character id 30
            set n to n + 1
          end if
        end repeat
      end repeat
    end repeat
  end timeout
end tell
return out
'''


def script_read(mid):
    return HELPERS + f'''
-- kitmail: read
tell application id "com.microsoft.Outlook"
  with timeout of 60 seconds
    set m to message id {int(mid)}
    set body to ""
    try
      set body to plain text content of m
    end try
    set t to ""
    try
      set t to time received of m
    on error
      try
        set t to time sent of m
      end try
    end try
    return (id of m as text) & character id 31 & my acctOf(m) & character id 31 & my whoOf(sender of m) & character id 31 & my listOf(to recipients of m) & character id 31 & my listOf(cc recipients of m) & character id 31 & my clean(subject of m) & character id 31 & my stamp(t) & character id 31 & body
  end timeout
end tell
'''


EVRECORD = r"""
on isExcluded(cn, ac, exList)
  if (count of exList) is 0 then return false
  set AppleScript's text item delimiters to character id 29
  set parts to text items of ac
  set AppleScript's text item delimiters to ""
  set nm to ""
  set em to ""
  try
    set nm to item 1 of parts
  end try
  try
    set em to item 2 of parts
  end try
  if cn is "" and nm is "" and em is "" then return true
  if exList contains cn then return true
  if nm is not "" and exList contains nm then return true
  if em is not "" and exList contains em then return true
  return false
end isExcluded
on evRecord(e, src, cn, ac)
  tell application id "com.microsoft.Outlook"
    if cn is "" and ac is "" then
      try
        set c to calendar of e
        set cn to my clean(name of c)
        set ac to my acctOf(c)
      end try
    end if
    set allDay to false
    try
      set allDay to all day flag of e
    end try
    set rec to false
    try
      set rec to is recurring of e
    end try
    set occ to false
    try
      set occ to is occurrence of e
    end try
    set loc to ""
    try
      set loc to my clean(location of e)
    end try
    set org to ""
    try
      set org to my clean(organizer of e)
    end try
    set people to 0
    try
      set people to (count of attendees of e)
    end try
    set fb to ""
    try
      set fb to (free busy status of e) as text
    end try
    set eid to ""
    try
      set eid to (id of e) as text
    end try
    set ic to ""
    try
      set ic to my clean(icalendar data of e)
    end try
    set rtext to ""
    set tzn to ""
    if rec and ic does not contain "RRULE" then
      try
        set r to recurrence of e
        try
          set rtext to (r as number) as text
        on error msg
          set rtext to msg
        end try
        set rtext to my clean(rtext)
      end try
      try
        set tzn to my clean(name of (timezone of e))
      end try
    end if
    set atts to ""
    if ic is "" and people > 0 then
      try
        set k to 0
        repeat with att in (attendees of e)
          set k to k + 1
          if k > 100 then exit repeat
          set addr to ""
          set nm to ""
          set sv to ""
          try
            set addr to address of (email address of att)
          end try
          try
            set nm to name of (email address of att)
          end try
          try
            set sv to (status of att) as text
          end try
          set atts to atts & my clean(addr) & character id 28 & my clean(nm) & character id 28 & my clean(sv) & character id 29
        end repeat
      end try
    end if
    set subj to ""
    try
      set subj to my clean(subject of e)
    end try
    return subj & character id 31 & my stamp(start time of e) & character id 31 & my stamp(end time of e) & character id 31 & (allDay as text) & character id 31 & loc & character id 31 & org & character id 31 & (people as text) & character id 31 & fb & character id 31 & (rec as text) & character id 31 & cn & character id 31 & ac & character id 31 & eid & character id 31 & (occ as text) & character id 31 & src & character id 31 & ic & character id 31 & rtext & character id 31 & atts & character id 31 & tzn & character id 30
  end tell
end evRecord
"""


def as_list(names):
    """An AppleScript list of strings."""
    return "{" + ", ".join(q(n) for n in names) + "}"


def script_calendar(day_from, day_to, ex=()):
    """The calendar from DAY_FROM up to DAY_TO (days from today; DAY_TO's own day not included): "#mine" and your
    addresses, and "#names" and your accounts' names, first; then each event that overlaps the window (an all-day
    Out of Office that began the day before counts), in full; then, for each recurring series that started before the
    window, "#series", its id, its start and end, and how it recurs (its iCalendar data, else Outlook's recurrence
    record and the series' time zone), so only the series with a meeting in the window are read in full
    (script_series). Calendars on the exclusion list are never read. (Variable names stay clear of AppleScript's own
    words: "st" is an ordinal suffix to it, as in 1st, and stopped 1.8.33's calendar from compiling.) A calendar Outlook
    couldn't read is a "#failed" record (its name, its account, and why), never an empty one (1.10.2)."""
    return HELPERS + EVRECORD + f"""
-- kitmail: calendar
set d0 to current date
set time of d0 to 0
set a to d0 + ({int(day_from)} * days)
set b to d0 + ({int(day_to)} * days)
set exList to {as_list(ex)}
set mine to {{}}
set myNames to {{}}
set out to ""
tell application id "com.microsoft.Outlook"
  with timeout of 170 seconds
    repeat with acc in my allAccounts()
      try
        set end of mine to (email address of acc) as text
      end try
      try
        set fullName to full name of acc
        if fullName is not missing value then set end of myNames to my clean(fullName)
      end try
    end repeat
    set AppleScript's text item delimiters to character id 31
    set out to "#mine" & character id 31 & (mine as text) & character id 30 & "#names" & character id 31 & (myNames as text) & character id 30
    set AppleScript's text item delimiters to ""
    repeat with c in (every calendar)
      set cn to ""
      try
        set cn to my clean(name of c)
      end try
      set ac to my acctOf(c)
      if not my isExcluded(cn, ac, exList) then
        set evs to {{}}
        try
          set evs to (calendar events of c whose start time < b and end time > a)
        on error whyText
          set out to out & my failedRow(cn, ac, whyText)
        end try
        repeat with e in evs
          set out to out & my evRecord(e, "window", cn, ac)
        end repeat
        set ids to {{}}
        set got to false
        try
          set ids to id of (calendar events of c whose is recurring is true and start time < a)
          set got to true
        on error whyText
          set out to out & my failedRow(cn, ac, whyText)
        end try
        if got then
          set ics to {{}}
          try
            set ics to icalendar data of (calendar events of c whose is recurring is true and start time < a)
          end try
          repeat with i from 1 to count of ids
            set eid to item i of ids
            set ic to ""
            if (count of ics) is (count of ids) then
              try
                set ic to my clean(item i of ics)
              end try
            end if
            set e to calendar event id eid
            set sTime to ""
            set eTime to ""
            set allDayFlag to false
            try
              set sTime to my stamp(start time of e)
              set eTime to my stamp(end time of e)
              set allDayFlag to all day flag of e
            end try
            set rtext to ""
            set tzn to ""
            if ic does not contain "RRULE" then
              try
                set r to recurrence of e
                try
                  set rtext to (r as number) as text
                on error msg
                  set rtext to msg
                end try
                set rtext to my clean(rtext)
              end try
              try
                set tzn to my clean(name of (timezone of e))
              end try
            end if
            set out to out & "#series" & character id 31 & (eid as text) & character id 31 & sTime & character id 31 & eTime & character id 31 & (allDayFlag as text) & character id 31 & ic & character id 31 & rtext & character id 31 & tzn & character id 30
          end repeat
        end if
      end if
    end repeat
  end timeout
end tell
return out
"""


def script_series(ids, ex=()):
    """The recurring series ID... in full (as script_calendar gives an event), for the ones with a meeting in the
    window; one on the exclusion list is left out here too."""
    return HELPERS + EVRECORD + f"""
-- kitmail: calendar series
set exList to {as_list(ex)}
set out to ""
tell application id "com.microsoft.Outlook"
  with timeout of 170 seconds
    repeat with eid in {{{", ".join(str(int(i)) for i in ids)}}}
      try
        set e to calendar event id eid
        set cn to ""
        set ac to ""
        try
          set c to calendar of e
          set cn to my clean(name of c)
          set ac to my acctOf(c)
        end try
        if not my isExcluded(cn, ac, exList) then
          set out to out & my evRecord(e, "series", cn, ac)
        end if
      on error whyText
        set out to out & my failedRow("a recurring series", "", whyText)
      end try
    end repeat
  end timeout
end tell
return out
"""


def script_draft(to, cc, subject, body_html, sender=None):
    lines = [HELPERS, "-- kitmail: draft", 'tell application id "com.microsoft.Outlook"',
             "  with timeout of 60 seconds",
             f"    set msg to make new outgoing message with properties {{subject:{q(subject)}, content:{q(body_html)}}}"]
    for a in to:
        lines.append(f"    make new to recipient at msg with properties {{email address:{{address:{q(a)}}}}}")
    for a in cc:
        lines.append(f"    make new cc recipient at msg with properties {{email address:{{address:{q(a)}}}}}")
    if sender:
        lines += ["    repeat with a in my allAccounts()", "      try",
                  f"        if (email address of a) is {q(sender)} then set account of msg to a", "      end try",
                  "    end repeat"]
    lines += ["    open msg", "    activate", "  end timeout", "end tell", 'return "opened"']
    return "\n".join(lines) + "\n"


def script_check():
    return HELPERS + '''
-- kitmail: check
if application id "com.microsoft.Outlook" is not running then return "NOT-RUNNING"
tell application id "com.microsoft.Outlook"
  with timeout of 30 seconds
    set v to version
    set n to count of my allAccounts()
    set c to 0
    try
      set c to count of calendars
    end try
  end timeout
end tell
return (v as text) & character id 31 & (n as text) & character id 31 & (c as text)
'''


def osascript(script):
    exe = os.environ.get("KITMAIL_OSASCRIPT") or "/usr/bin/osascript"
    cmd = exe.split() + ["-"]
    import kit_call                           # Kit's one way to call a program (1.9.7): shared/ is on the path once outlook_base is loaded
    try:
        r = kit_call.ran(cmd, TIMEOUT, "Outlook", given=script)
    except kit_call.Failed as e:
        if e.why == "slow":
            raise Fail(f"Outlook didn't answer in {TIMEOUT} seconds (kit-outlook check says whether it's hung)")
        raise Fail("osascript didn't run (" + (f"{cmd[0]} isn't there" if e.why == "missing" else str(e).split(": ", 1)[-1]) + ")")
    if r.code != 0:
        err = (r.err or "").strip()
        if "-1743" in err or "Not authorized" in err:
            raise Fail("macOS hasn't let Kit control Outlook (System Settings > Privacy & Security > Automation)")
        if "-1728" in err or "-1719" in err:
            raise Fail("Outlook couldn't find that (is this the classic Outlook? the new Outlook has no AppleScript)")
        raise Fail("Outlook: " + (err.splitlines()[-1] if err else f"osascript exit {r.code}"))
    out = r.out
    return out[:-1] if out.endswith("\n") else out
