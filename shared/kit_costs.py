"""kit_costs: what Kit's scheduled runs have cost, the budget, and whether a run may go ahead (1.9.7). Moved out of kit-cost, which
six other commands load or run to ask one of these questions: the command still reads its options and prints, and this is the part
another program can call without running it.

  entries(kit=None)             every line of the cost ledger (.install/logs/cost.jsonl) that has a date
  status(month=None, kit=None)  spend, runs, the projection for the month, the budget and how much is used, the level ("ok", "warn",
                                "stop"), the API limit if you've set one, and the month's records
  allowed(mode, st=None, kit=None)   (may this kind of run go ahead, the level): at "stop" only the essential kinds do
                                (COST_ESSENTIAL_MODES); with no budget set, every run does
  limit_status(kit=None), limit_brief(ls)   Claude's own usage limit (kit_limits) beside the spend: what's recorded, and a line for
                                the brief when there's something to say
  by_model(records), model_spend(record), month_of(record), cost(record), num(x), models_from(result), primary_model(models), money(x)

KIT_COST_TODAY (YYYY-MM-DD) is today, for tests. Settings are read by Kit's one reader (kit_runconfig). Standard library only.
"""
import calendar
import datetime as dt
import json
import os
import pathlib
import re
import sys

LEDGER = ".install/logs/cost.jsonl"
CONFIG = ".install/shared/morning/config"


def _kit(kit=None):
    return pathlib.Path(kit or os.path.expanduser(os.environ.get("KIT_DIR") or "~/Claude/Agents/kit"))


def setting(key, default, kit=None):
    import kit_runconfig                      # Kit's one reader of its settings
    return kit_runconfig.at(_kit(kit) / CONFIG, key, default)


def number(key, default, kit=None):
    raw = setting(key, "", kit)
    try:
        return float(re.sub(r"(?i)[$,%\s]|usd", "", str(raw))) if raw != "" else default
    except ValueError:                            # a budget that can't be read was no budget at all, with nothing said (1.10)
        print(f"kit-cost: {key} is set to {str(raw)[:40]!r}, which isn't a number, so it's passed over", file=sys.stderr)
        return default


def today():
    """Today's date; KIT_COST_TODAY (YYYY-MM-DD) overrides it for tests."""
    fake = os.environ.get("KIT_COST_TODAY")
    return dt.date.fromisoformat(fake) if fake else dt.date.today()


def entries(kit=None):
    ledger = _kit(kit) / LEDGER
    if not ledger.exists():
        return []
    out = []
    for line in ledger.read_text(errors="ignore", encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
            if isinstance(rec, dict) and rec.get("date"):
                out.append(rec)
        except ValueError:
            continue
    return out


def month_of(rec):
    return str(rec.get("date", ""))[:7]


def cost(rec):
    try:
        return float(rec.get("cost_usd") or 0)
    except (TypeError, ValueError):
        return 0.0


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def models_from(data):
    """Per-model cost and tokens from Claude Code's JSON result (modelUsage, keyed by model id).
    Returns {} when the field is missing or not in the expected shape."""
    mu = data.get("modelUsage")
    if not isinstance(mu, dict):
        return {}
    out = {}
    for name, u in mu.items():
        if not isinstance(u, dict):
            continue
        out[str(name)] = {"cost_usd": num(u.get("costUSD")),
                          "input_tokens": u.get("inputTokens"), "output_tokens": u.get("outputTokens"),
                          "cache_read_tokens": u.get("cacheReadInputTokens"),
                          "cache_write_tokens": u.get("cacheCreationInputTokens")}
    return out


def primary_model(models):
    """The model that cost the most (or, when none is priced, wrote the most output)."""
    if not models:
        return "unknown"
    return max(models, key=lambda m: ((models[m].get("cost_usd") or 0), (models[m].get("output_tokens") or 0)))


def model_spend(rec):
    """[(model, cost or None)] for one ledger line. Old lines without models count as "unknown"."""
    ms = rec.get("models")
    if isinstance(ms, dict) and ms:
        return [(m, num(v.get("cost_usd")) if isinstance(v, dict) else None) for m, v in ms.items()]
    return [(rec.get("model") or "unknown", num(rec.get("cost_usd")))]


def by_model(recs):
    """{model: {"runs": n, "spend_usd": x, "unpriced": n}} across ledger lines."""
    out = {}
    for r in recs:
        for m, c in model_spend(r):
            row = out.setdefault(m, {"runs": 0, "spend_usd": 0.0, "unpriced": 0})
            row["runs"] += 1
            if c is None:
                row["unpriced"] += 1
            else:
                row["spend_usd"] += c
    return {m: {**v, "spend_usd": round(v["spend_usd"], 4)}
            for m, v in sorted(out.items(), key=lambda kv: -kv[1]["spend_usd"])}


def status(month=None, kit=None):
    """Spend, budget, and levels for a month (this month by default)."""
    day = today()
    month = month or day.strftime("%Y-%m")
    recs = [r for r in entries(kit) if month_of(r) == month]
    spend = sum(cost(r) for r in recs)
    year, mon = (int(x) for x in month.split("-"))
    days = calendar.monthrange(year, mon)[1]
    elapsed = day.day if month == day.strftime("%Y-%m") else days
    projection = spend / elapsed * days if elapsed else spend
    budget = number("COST_BUDGET_MONTHLY", 0.0, kit)
    warn, stop = number("COST_WARN_PCT", 80.0, kit), number("COST_STOP_PCT", 95.0, kit)
    pct = round(spend / budget * 100, 1) if budget > 0 else None
    level = "ok"
    if pct is not None:
        level = "stop" if pct >= stop else "warn" if pct >= warn else "ok"
    limit = number("USAGE_LIMIT_MONTHLY_USD", 0.0, kit)
    lim_pct = round(spend / limit * 100, 1) if limit > 0 else None
    lim_proj_pct = round(projection / limit * 100, 1) if limit > 0 else None
    return {"month": month, "runs": len(recs), "spend_usd": round(spend, 4),
            "usage_limit_usd": limit or None, "usage_limit_pct": lim_pct,
            "usage_limit_projected_pct": lim_proj_pct,
            "projection_usd": round(projection, 2), "budget_usd": budget or None,
            "pct_used": pct, "warn_pct": warn, "stop_pct": stop, "level": level,
            "essential": setting("COST_ESSENTIAL_MODES", "morning", kit).split(), "records": recs}


def allowed(mode, st=None, kit=None):
    """(whether a run of this kind may go ahead, the level). Only the stop level holds anything back, and never an essential kind."""
    st = st or status(kit=kit)
    return not (mode and st["level"] == "stop" and mode not in st["essential"]), st["level"]


def money(x):
    return f"${x:,.2f}"


def _limits():
    """kit_limits, which keeps what's known of a usage limit; None when it isn't beside this module."""
    try:
        import kit_limits
        return kit_limits
    except ImportError:
        return None


def limit_status(kit=None):
    st = status(kit=kit)
    lm = _limits()
    rec = lm.active(_kit(kit)) if lm else None
    out = {k: st[k] for k in ("month", "spend_usd", "projection_usd", "usage_limit_usd", "usage_limit_pct",
                              "usage_limit_projected_pct", "warn_pct")}
    out.update({"active": bool(rec), "recorded": rec, "returns": lm.when_text(rec) if (lm and rec) else None})
    return out


def limit_brief(ls):
    if ls["active"]:
        return (f"Claude usage limit reached; access returns {ls['returns']}. "
                "Scheduled runs stand down until then (kit-cost limit).")
    if not ls["usage_limit_usd"]:
        return ""
    warn = ls["warn_pct"]
    if ls["usage_limit_pct"] >= warn:
        return (f"Usage limit: {money(ls['spend_usd'])} of the {money(ls['usage_limit_usd'])} monthly API limit used "
                f"({ls['usage_limit_pct']:g}%); runs stop when it's reached.")
    if ls["usage_limit_projected_pct"] >= 100:
        return (f"Usage limit: projected {money(ls['projection_usd'])} this month against the "
                f"{money(ls['usage_limit_usd'])} API limit; at this pace runs stop before the month ends.")
    if ls["usage_limit_projected_pct"] >= warn:
        return (f"Usage limit: projected {money(ls['projection_usd'])} this month, "
                f"{ls['usage_limit_projected_pct']:g}% of the {money(ls['usage_limit_usd'])} API limit.")
    return ""
