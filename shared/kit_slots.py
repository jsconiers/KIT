"""kit_slots: fitting things into time (1.8.47), one set of rules for errands, a day's to-dos, and working back from a
deadline. Everything is a plain list of (start, end) datetimes; nothing here reads a calendar or a file.

  merged(spans)                 the spans in order, those that touch or overlap joined
  without(free, busy)           what's left of FREE once every span in BUSY is taken out
  within(free, spans)           the parts of FREE that are inside one of SPANS
  minutes(spans)                how long they are together
  take(free, need, inside=None) ((start, end), what's left) for the first stretch of NEED minutes in a row, inside one
                                of INSIDE's spans when given, or (None, FREE) when there's none
  take_pieces(free, need, least=15)
                                ([pieces], what's left) for NEED minutes in pieces of LEAST or more, earliest first, but
                                for the last one, which is what remains and can be shorter, or (None, FREE) when they
                                don't add up
  take_back(free, need, least=15)
                                the same from the latest time backward

What's returned as left never has the time that was taken, so nothing is given out twice.
"""
import datetime as dt


def merged(spans):
    out = []
    for s, e in sorted(x for x in spans if x[0] < x[1]):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def without(free, busy):
    left = merged(free)
    for bs, be in merged(busy):
        left = [x for s, e in left for x in ((s, min(e, bs)), (max(s, be), e)) if x[0] < x[1]]
    return left


def within(free, spans):
    return [(max(a, s), min(b, e)) for a, b in merged(free) for s, e in merged(spans) if max(a, s) < min(b, e)]


def minutes(spans):
    return int(sum((e - s).total_seconds() for s, e in merged(spans)) // 60)


def take(free, need, inside=None):
    want = dt.timedelta(minutes=need)
    for s, e in within(free, inside) if inside is not None else merged(free):
        if e - s >= want:
            got = (s, s + want)
            return got, without(free, [got])
    return None, merged(free)


def _pieces(spans, need, least, back):
    got, want = [], dt.timedelta(minutes=need)
    least = min(dt.timedelta(minutes=least), want)
    for s, e in reversed(spans) if back else spans:
        if want <= dt.timedelta(0):
            break
        size = min(e - s, want)
        if e - s < least and size < want:
            continue
        got.append((e - size, e) if back else (s, s + size))
        want -= size
    return (sorted(got) if want <= dt.timedelta(0) else None)


def take_pieces(free, need, least=15):
    got = _pieces(merged(free), need, least, False)
    return (got, without(free, got)) if got is not None else (None, merged(free))


def take_back(free, need, least=15):
    got = _pieces(merged(free), need, least, True)
    return (got, without(free, got)) if got is not None else (None, merged(free))
