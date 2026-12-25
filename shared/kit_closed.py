"""kit_closed: Kit's closed folders, in one list (1.9.3). Four files used to keep it each on their own, and a new private folder had
to be added to all four.

  FOLDERS     closed to texted questions, to a chat's answers, and to text-safe library searches: what's in them never leaves this
              computer that way
  TO_MODELS   closed to every other model too (a second opinion, a model lane): FOLDERS, less the ones in MODELS_MAY, whose
              documents you do send for a second opinion, and with the parts of those that stay closed (MODELS_NEVER)

A new private folder goes in FOLDERS, once. One of your own is declared with kit-privacy, not here.
"""
FOLDERS = ("care", "letters", "feedback", ".install", "journal", "receipts", "church", "memory/personal", "decision-journal", "handoffs",
           "homelab", "money", "trading", "author/royalties", "author/readers", "author/blurbs", "author/signing", "author/sales",
           "author/proofs", "memos", "inbox/memos", "binder", "credit", "household", "offline", "quarter", "career", "threads", "papers")
MODELS_MAY = {
    "letters": "a letter is often worth a second reader", "church": "ministry documents get second opinions; prayer requests never do",
    "handoffs": "their documents are ordinary work", "homelab": "a machine's settings are asked about often",
    "money": "you ask by name, and account numbers are taken out first", "trading": "the plan and the journal get reviewed",
    "author/royalties": "asked about by name", "author/readers": "asked about by name", "author/blurbs": "a blurb is meant to be read",
    "author/signing": "asked about by name", "author/sales": "asked about by name", "author/proofs": "a proof is read by others anyway"}
MODELS_NEVER = ("church/prayer", "letters/signature")
TO_MODELS = tuple(f for f in FOLDERS if f not in MODELS_MAY) + MODELS_NEVER
