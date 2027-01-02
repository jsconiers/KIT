"""Run TradingAgents for Kit: one ticker and date, Claude models, a markdown report, a notification.

Called by kit-research inside TradingAgents' own environment (uv run). Research only.
"""
import os
import pathlib
import subprocess
import sys
import time

ticker, day, out = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
TA = pathlib.Path.home() / "Claude/Agents/TradingAgents"
DEEP, QUICK = "claude-opus-5-5", "claude-sonnet-5-5"

# Load the API key from TradingAgents' .env without printing it.
env_file = TA / ".env"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
os.environ["TRADINGAGENTS_LLM_PROVIDER"] = "anthropic"
os.environ["TRADINGAGENTS_DEEP_THINK_LLM"] = DEEP
os.environ["TRADINGAGENTS_QUICK_THINK_LLM"] = QUICK

# Kit's own parts are in shared/, one folder up. Last on the path, so nothing of TradingAgents' is found there instead of its own. Until
# 1.10.2 kit_logs was asked for before this, and every run stopped here.
sys.path.append(str(pathlib.Path(__file__).resolve().parent.parent))
import kit_logs  # noqa: E402


def notify(message):
    """A notification on this Mac. The words go in as an argument, so a backslash or a quote in them is only text (1.10.2)."""
    try:
        subprocess.run([os.environ.get("KIT_RESEARCH_OSASCRIPT") or "/usr/bin/osascript", "-e", "on run argv", "-e",
                        'display notification (item 1 of argv) with title "Kit research"', "-e", "end run", message], timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"No notification: {type(e).__name__}", file=sys.stderr)


try:
    from tradingagents.default_config import DEFAULT_CONFIG  # noqa: E402
    from tradingagents.graph.trading_graph import TradingAgentsGraph  # noqa: E402
except Exception as e:  # noqa: BLE001 - a run that can't begin says so, as one that fails later does
    notify(f"{ticker} research couldn't start: {str(e)[:80]}")
    raise


def section(title, body):
    text = str(body or "").strip()
    return f"## {title}\n\n{text or '_Nothing returned._'}\n\n"


config = DEFAULT_CONFIG.copy()
config.update({"llm_provider": "anthropic", "deep_think_llm": DEEP, "quick_think_llm": QUICK,
               "backend_url": None})
started = time.monotonic()
try:
    state, decision = TradingAgentsGraph(debug=False, config=config).propagate(ticker, day)
except Exception as e:  # noqa: BLE001
    notify(f"{ticker} research failed: {str(e)[:80]}")
    raise

minutes = int((time.monotonic() - started) // 60)
debate = state.get("investment_debate_state") or {}
risk = state.get("risk_debate_state") or {}
# The report is built from news, filings, and market data on the web: outside text, so its first line marks it
# untrusted for any agent that reads it later (kit_untrusted.header).
try:
    import kit_untrusted
    mark = kit_untrusted.header(f"TradingAgents research on {ticker}: news, filings, and market data", "research")
except Exception:  # noqa: BLE001
    kit_logs.note()
    mark = f'<!-- kit:untrusted kind="research" source="TradingAgents research on {ticker}" -->'
# in place: the report for one ticker and day, in the file kit-research named; asking again makes it again
out.write_text(
    mark + "\n"
    f"# {ticker}: TradingAgents research for {day}\n\n"
    f"Research only, not an order. Opus 5.5 for deep thinking, Sonnet 5.5 for quick; "
    f"the run took {minutes} minutes.\n\n"
    f"**Final call:** {str(decision).strip()}\n\n"
    + section("Final trade decision", state.get("final_trade_decision"))
    + section("Trader's plan", state.get("trader_investment_plan"))
    + section("Research manager: bull vs. bear", debate.get("judge_decision"))
    + section("Risk team", risk.get("judge_decision"))
    + section("Market and technicals", state.get("market_report"))
    + section("Fundamentals", state.get("fundamentals_report"))
    + section("News", state.get("news_report"))
    + section("Sentiment", state.get("sentiment_report")), encoding="utf-8")
notify(f"{ticker} research done: {str(decision).strip()[:40]}")
print(f"Report: {out}")
