# Timeline check setup

What `kit-timeline` tests a document's dates and stated durations against. Keep it current. Dates are written
12-Jan-2027 or 2027-01-12. Each value runs to the first full stop; the sentence after it says what it's for.

- **Holiday calendars:** us-federal. Built-in calendars whose days don't count as working days: us-federal (the
  federal holidays, as observed), us-market (the US stock market's closures, Good Friday included), both, or none.
  `kit-timeline holidays 2027` lists them.
- **Other days off:** not set. Your organization's own days off, comma-separated (24-Dec-2026, 31-Dec-2026).
- **Review board:** not set. The architecture review board's dates, comma-separated, or its cadence: "every
  Thursday", "every other Thursday from 07-Jan-2027", "first Tuesday", "1st and 3rd Wednesday", "last Friday".
- **Change board:** not set. When the change board meets, the same way ("every Tuesday").
- **Change board lead time:** 5 working days. How long before a change the change board must have approved it.
- **Freezes:** not set. Change freezes, as ranges, semicolon-separated (15-Dec-2026 to 04-Jan-2027; 26-Mar-2027 to
  02-Apr-2027).
- **Leave:** not set. Your own leave, as ranges (semicolons), for when the calendar doesn't show it.
- **Sprint length:** 2 weeks. What "N sprints" means in a document.
