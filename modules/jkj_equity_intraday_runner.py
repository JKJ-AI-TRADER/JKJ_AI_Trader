"""
JKJ AI Equity Intraday Runner
Version: V1

Purpose:
    Orchestrate ranked equity candidates through fresh intraday analysis
    and the existing equity entry bridge.

This module does NOT:
    - place live orders
    - connect directly to Zerodha
    - duplicate the stock scanner
    - duplicate momentum, risk, cost, or entry-gate logic
    - alter paper-trade lifecycle logic

Flow:

    Stock Scanner candidates
            |
            v
    Fresh intraday history
            |
            v
    Intraday Indicators
            |
            v
    Intraday Momentum
            |
            v
    Intraday Market / Setup
            |
            v
    Equity Stop Loss
            |
            v
    Equity Targets (Target 2 / 2R)
            |
            v
    Existing Equity Entry Bridge
            |
            v
    PAPER TRADE only if Entry Allowed
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _is_valid_candidate(candidate: Any) -> bool:
    """Return True only for a usable scanner candidate dictionary."""
    if not isinstance(candidate, dict):
        return False

    symbol = candidate.get("Symbol")
    final_action = candidate.get("Final Action")

    return (
        isinstance(symbol, str)
        and bool(symbol.strip())
        and isinstance(final_action, str)
        and bool(final_action.strip())
    )


def _candidate_is_intraday_eligible(candidate: Dict[str, Any]) -> bool:
    """
    Apply the scanner-level eligibility boundary.

    BUY NOW and WATCH FOR BUY are allowed into intraday qualification.
    Daily scanner classification is NOT itself permission to trade.
    """
    return candidate.get("Final Action") in {
        "BUY NOW",
        "WATCH FOR BUY",
    }


def _normalise_symbol(symbol: str) -> str:
    """Normalise scanner symbols for the existing intraday data provider."""
    return symbol.strip().upper().replace(".NS", "")


def _fetch_equity_quote_evidence(symbol: str) -> Dict[str, Any]:
    """
    Acquire and normalize one fresh read-only Zerodha NSE equity quote.

    This is the runner's broker-data boundary. It does not place orders
    or make trading decisions.
    """
    from modules.intraday_zerodha_session_manager import get_kite_session
    from modules.intraday_zerodha_equity_quote_adapter import (
        adapt_zerodha_equity_quote,
    )

    normalized_symbol = _normalise_symbol(symbol)
    session_result = get_kite_session()

    if not isinstance(session_result, dict):
        return {
            "Status": "QUOTE_ACQUISITION_FAILED",
            "Trading Symbol": normalized_symbol,
            "Reason": "Zerodha session result was not a dictionary.",
        }

    if session_result.get("Status") not in {
        "SESSION_REUSED",
        "AUTHENTICATED_AND_SAVED",
    }:
        return {
            "Status": "QUOTE_ACQUISITION_FAILED",
            "Trading Symbol": normalized_symbol,
            "Reason": session_result.get(
                "Reason",
                "Zerodha session is not ready.",
            ),
        }

    kite = session_result.get("Kite")

    if kite is None:
        return {
            "Status": "QUOTE_ACQUISITION_FAILED",
            "Trading Symbol": normalized_symbol,
            "Reason": "Authenticated Zerodha Kite object is unavailable.",
        }

    quote_key = f"NSE:{normalized_symbol}"

    try:
        quote_response = kite.quote([quote_key])
    except Exception as exc:
        return {
            "Status": "QUOTE_ACQUISITION_FAILED",
            "Trading Symbol": normalized_symbol,
            "Reason": f"{type(exc).__name__}: {exc}",
        }

    return adapt_zerodha_equity_quote(
        quote_response,
        normalized_symbol,
    )


def qualify_equity_candidate(
    candidate: Dict[str, Any],
    history: Any,
    *,
    underlying_history: Any = None,
    quote_evidence: Any = None,
    peak_price: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Qualify one scanner candidate using the existing intraday engines.

    This function is intentionally analysis-only. Paper-trade handoff
    remains a separate explicit step.
    """
    from modules.intraday_indicator_engine import analyse_intraday_indicators
    from modules.intraday_momentum_engine import analyse_intraday_momentum
    from modules.intraday_market_engine import analyse_intraday_market
    from modules.intraday_setup_engine import analyse_intraday_setup
    from modules.intraday_equity_stop_loss_price import (
        evaluate_equity_stop_loss_price,
    )
    from modules.intraday_equity_targets import evaluate_equity_targets

    symbol = _normalise_symbol(candidate["Symbol"])

    indicator_result = analyse_intraday_indicators(history)

    if indicator_result.get("Status") != "OK":
        return {
            "Status": "REJECTED",
            "Symbol": symbol,
            "Stage": "INTRADAY_INDICATORS",
            "Reason": indicator_result.get("Reason", "Intraday indicators not ready"),
            "Candidate": candidate,
            "Indicator Result": indicator_result,
        }

    spread_percentage = None
    if isinstance(quote_evidence, dict):
        spread_percentage = quote_evidence.get("Spread Percentage")

    momentum_result = analyse_intraday_momentum(
        history,
        underlying_history=underlying_history,
        spread_percentage=spread_percentage,
    )

    if not momentum_result.get("Trade Candidate", False):
        return {
            "Status": "REJECTED",
            "Symbol": symbol,
            "Stage": "INTRADAY_MOMENTUM",
            "Reason": "Momentum did not qualify as a trade candidate",
            "Candidate": candidate,
            "Indicator Result": indicator_result,
            "Momentum Result": momentum_result,
        }

    current_price = indicator_result.get("Current Price")
    ma20 = indicator_result.get("MA20")
    ma50 = indicator_result.get("MA50")
    rsi = indicator_result.get("RSI")

    market_result = analyse_intraday_market(
        {
            "Current Price": current_price,
            "MA20": ma20,
            "MA50": ma50,
            "RSI": rsi,
        }
    )

    if not market_result.get("Trading Allowed", False):
        return {
            "Status": "REJECTED",
            "Symbol": symbol,
            "Stage": "INTRADAY_MARKET",
            "Reason": "Intraday market conditions do not permit trading",
            "Candidate": candidate,
            "Indicator Result": indicator_result,
            "Momentum Result": momentum_result,
            "Market Result": market_result,
        }

    setup_result = analyse_intraday_setup(
        {
            "Current Price": current_price,
            "MA20": ma20,
            "RSI": rsi,
            "Volume Trend": indicator_result.get("Volume Trend"),
            "Short-Term Trend": indicator_result.get("Short-Term Trend"),
        }
    )

    if setup_result.get("Setup Status") not in {
        "STRONG SETUP",
        "POSSIBLE SETUP",
    }:
        return {
            "Status": "REJECTED",
            "Symbol": symbol,
            "Stage": "INTRADAY_SETUP",
            "Reason": "Intraday setup did not qualify",
            "Candidate": candidate,
            "Indicator Result": indicator_result,
            "Momentum Result": momentum_result,
            "Market Result": market_result,
            "Setup Result": setup_result,
        }

    stop_result = evaluate_equity_stop_loss_price(
        history,
        entry_price=current_price,
    )

    if stop_result.get("Status") != "STOP_VALIDATED":
        return {
            "Status": "REJECTED",
            "Symbol": symbol,
            "Stage": "EQUITY_STOP",
            "Reason": stop_result.get("Reason", "Stop loss could not be established"),
            "Candidate": candidate,
            "Indicator Result": indicator_result,
            "Momentum Result": momentum_result,
            "Market Result": market_result,
            "Setup Result": setup_result,
            "Stop Result": stop_result,
        }

    target_result = evaluate_equity_targets(
        entry_price=current_price,
        stop_loss_price=stop_result["Stop Price"],
    )

    if target_result.get("Status") != "TARGETS_VALIDATED":
        return {
            "Status": "REJECTED",
            "Symbol": symbol,
            "Stage": "EQUITY_TARGETS",
            "Reason": target_result.get("Reason", "Targets could not be established"),
            "Candidate": candidate,
            "Indicator Result": indicator_result,
            "Momentum Result": momentum_result,
            "Market Result": market_result,
            "Setup Result": setup_result,
            "Stop Result": stop_result,
            "Target Result": target_result,
        }

    target_price = target_result["Target 2 (2R)"]

    return {
        "Status": "QUALIFIED_FOR_ENTRY_BRIDGE",
        "Symbol": symbol,
        "Entry Price": current_price,
        "Stop Loss": stop_result["Stop Price"],
        "Target Price": target_price,
        "Quantity": None,
        "Peak Price": peak_price,
        "Candidate": candidate,
        "Indicator Result": indicator_result,
        "Momentum Result": momentum_result,
        "Market Result": market_result,
        "Setup Result": setup_result,
        "Stop Result": stop_result,
        "Target Result": target_result,
    }


def process_equity_candidates(
    candidates: List[Dict[str, Any]],
    history_by_symbol: Dict[str, Any],
    *,
    underlying_history: Any = None,
    quote_evidence_by_symbol: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Process ranked scanner candidates through intraday qualification.

    Candidate failures are isolated; one failed candidate does not stop
    evaluation of the remaining candidates.

    This version performs qualification only. Explicit quantity selection
    and paper-trade handoff are intentionally kept separate.
    """
    if not isinstance(candidates, list):
        return {
            "Status": "INVALID_INPUT",
            "Reason": "Candidates must be a list",
            "Qualified Candidates": [],
            "Rejected Candidates": [],
        }

    if not isinstance(history_by_symbol, dict):
        return {
            "Status": "INVALID_INPUT",
            "Reason": "history_by_symbol must be a dictionary",
            "Qualified Candidates": [],
            "Rejected Candidates": [],
        }

    if quote_evidence_by_symbol is None:
        quote_evidence_by_symbol = {}

    if not isinstance(quote_evidence_by_symbol, dict):
        return {
            "Status": "INVALID_INPUT",
            "Reason": "quote_evidence_by_symbol must be a dictionary",
            "Qualified Candidates": [],
            "Rejected Candidates": [],
        }

    qualified: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    for candidate in candidates:
        if not _is_valid_candidate(candidate):
            rejected.append({
                "Status": "REJECTED",
                "Stage": "CANDIDATE_VALIDATION",
                "Reason": "Invalid scanner candidate",
                "Candidate": candidate,
            })
            continue

        if not _candidate_is_intraday_eligible(candidate):
            rejected.append({
                "Status": "REJECTED",
                "Symbol": _normalise_symbol(candidate["Symbol"]),
                "Stage": "SCANNER_ELIGIBILITY",
                "Reason": "Scanner final action is not intraday eligible",
                "Candidate": candidate,
            })
            continue

        symbol = _normalise_symbol(candidate["Symbol"])
        history = history_by_symbol.get(symbol)

        if history is None:
            rejected.append({
                "Status": "REJECTED",
                "Symbol": symbol,
                "Stage": "INTRADAY_DATA",
                "Reason": "Fresh intraday history not supplied",
                "Candidate": candidate,
            })
            continue

        quote_evidence = quote_evidence_by_symbol.get(symbol)

        if quote_evidence is None:
            quote_evidence = _fetch_equity_quote_evidence(symbol)

        if not isinstance(quote_evidence, dict):
            rejected.append({
                "Status": "REJECTED",
                "Symbol": symbol,
                "Stage": "ZERODHA_QUOTE",
                "Reason": "Equity quote evidence was not a dictionary",
                "Candidate": candidate,
                "Quote Evidence": quote_evidence,
            })
            continue

        if quote_evidence.get("Status") != "QUOTE_READY":
            rejected.append({
                "Status": "REJECTED",
                "Symbol": symbol,
                "Stage": "ZERODHA_QUOTE",
                "Reason": quote_evidence.get(
                    "Reason",
                    "Fresh Zerodha equity quote was not ready",
                ),
                "Candidate": candidate,
                "Quote Evidence": quote_evidence,
            })
            continue

        try:
            result = qualify_equity_candidate(
                candidate,
                history,
                underlying_history=underlying_history,
                quote_evidence=quote_evidence,
            )
        except Exception as exc:
            rejected.append({
                "Status": "REJECTED",
                "Symbol": symbol,
                "Stage": "CANDIDATE_EXCEPTION",
                "Reason": f"{type(exc).__name__}: {exc}",
                "Candidate": candidate,
            })
            continue

        if result.get("Status") == "QUALIFIED_FOR_ENTRY_BRIDGE":
            qualified.append(result)
        else:
            rejected.append(result)

    status = "READY" if qualified else "NO_QUALIFIED_CANDIDATES"

    return {
        "Status": status,
        "Qualified Candidates": qualified,
        "Rejected Candidates": rejected,
        "Candidates Evaluated": len(candidates),
        "Qualified Count": len(qualified),
        "Rejected Count": len(rejected),
    }
