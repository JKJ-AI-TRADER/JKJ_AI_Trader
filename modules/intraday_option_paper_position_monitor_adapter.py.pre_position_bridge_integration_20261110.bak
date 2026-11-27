"""
JKJ AI Trader
Real-Market Paper-Position Monitor Adapter

Purpose:
    Monitor one existing OPEN paper position using its persisted journal
    identity and a fresh exact-contract Zerodha quote.

Safety:
    - No live orders.
    - No new paper entries.
    - Does not select candidates.
    - Does not alter the paper journal directly.
    - Exit mutation is delegated to process_paper_exit().
    - Fails closed on missing/invalid market data or contract identity.

Pipeline:
    OPEN journal trade
        -> exact exchange instrument
        -> exact Zerodha quote
        -> quote adapter
        -> real-market observer
        -> V10 position monitor
        -> existing process_paper_exit()
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from modules.intraday_option_real_market_observer import (
    observe_option_market,
)
from modules.intraday_option_paper_position_monitor import (
    monitor_option_paper_position,
)
from modules.intraday_paper_trading import process_paper_exit
from modules.intraday_zerodha_option_adapter import (
    adapt_zerodha_option_quote,
)

IST = ZoneInfo("Asia/Kolkata")

LIVE_ORDER = False
PAPER_TRADE = False

DEFAULT_MAX_QUOTE_AGE_SECONDS = 30
DEFAULT_MAX_HOLDING_MINUTES = 60


def _finite_positive(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None

    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(result) or result <= 0:
        return None

    return result


def _positive_integer(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None

    return value if value > 0 else None


def _parse_entry_time(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(
                value.strip().replace("Z", "+00:00")
            )
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return parsed.replace(tzinfo=IST)

    return parsed.astimezone(IST)


def _holding_minutes(
    entry_time: Any,
    current_time: datetime,
) -> Optional[int]:
    parsed = _parse_entry_time(entry_time)
    if parsed is None:
        return None

    current = current_time
    if current.tzinfo is None or current.utcoffset() is None:
        current = current.replace(tzinfo=IST)
    else:
        current = current.astimezone(IST)

    elapsed = (current - parsed).total_seconds()

    if elapsed < 0:
        return None

    return int(elapsed // 60)


def _trade_identity(trade: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    symbol = trade.get("Symbol")
    token = _positive_integer(trade.get("Instrument Token"))
    underlying = trade.get("Underlying")
    expiry = trade.get("Expiry")
    strike = _finite_positive(trade.get("Strike"))
    option_type = trade.get("Option Type")

    if not isinstance(symbol, str) or not symbol.strip():
        return None

    if token is None:
        return None

    if not isinstance(underlying, str):
        return None

    underlying = underlying.strip().upper()

    if underlying not in {"NIFTY", "BANKNIFTY", "SENSEX"}:
        return None

    if not expiry:
        return None

    if strike is None:
        return None

    if option_type not in {"CE", "PE"}:
        return None

    return {
        "Trading Symbol": symbol,
        "Instrument Token": token,
        "Underlying": underlying,
        "Expiry": expiry,
        "Strike": strike,
        "Option Type": option_type,
    }


def _find_exact_instrument(
    kite,
    identity: Dict[str, Any],
) -> Dict[str, Any]:
    exchange = {
        "NIFTY": "NFO",
        "BANKNIFTY": "NFO",
        "SENSEX": "BFO",
    }.get(identity["Underlying"])

    if exchange is None:
        raise ValueError(
            f"Unsupported underlying: {identity['Underlying']}."
        )

    instruments = kite.instruments(exchange)

    if not isinstance(instruments, list):
        raise ValueError(
            f"{exchange} instruments response must be a list."
        )

    matches = []

    for instrument in instruments:
        if not isinstance(instrument, dict):
            continue

        if instrument.get("tradingsymbol") != identity["Trading Symbol"]:
            continue

        if instrument.get("instrument_token") != identity["Instrument Token"]:
            continue

        if instrument.get("name") != identity["Underlying"]:
            continue

        if instrument.get("expiry") != identity["Expiry"]:
            continue

        try:
            strike = float(instrument.get("strike"))
        except (TypeError, ValueError, OverflowError):
            continue

        if not math.isfinite(strike):
            continue

        if strike != identity["Strike"]:
            continue

        if instrument.get("instrument_type") != identity["Option Type"]:
            continue

        matches.append(instrument)

    if len(matches) != 1:
        raise ValueError(
            f"Exact {exchange} contract identity validation failed; "
            f"matches={len(matches)}."
        )

    instrument = matches[0]

    lot_size = _positive_integer(instrument.get("lot_size"))
    if lot_size is None:
        raise ValueError(
            f"Validated {exchange} instrument has invalid lot size."
        )

    return instrument


def _validate_contract_identity(
    identity: Dict[str, Any],
    instrument: Dict[str, Any],
) -> None:
    if instrument.get("tradingsymbol") != identity["Trading Symbol"]:
        raise ValueError("Trading Symbol mismatch.")

    if instrument.get("instrument_token") != identity["Instrument Token"]:
        raise ValueError("Instrument Token mismatch.")

    if instrument.get("name") != identity["Underlying"]:
        raise ValueError("Underlying mismatch.")

    if instrument.get("expiry") != identity["Expiry"]:
        raise ValueError("Expiry mismatch.")

    try:
        strike = float(instrument.get("strike"))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Instrument strike is invalid.")

    if strike != identity["Strike"]:
        raise ValueError("Strike mismatch.")

    if instrument.get("instrument_type") != identity["Option Type"]:
        raise ValueError("Option Type mismatch.")


def _validate_observed_quote(
    observed: Dict[str, Any],
    identity: Dict[str, Any],
    instrument: Dict[str, Any],
    max_age_seconds: int,
) -> Dict[str, Any]:
    if not isinstance(observed, dict):
        return {
            "Status": "MONITOR_BLOCKED_INVALID_OBSERVATION",
            "Reason": "Observer result was not a dictionary.",
        }

    if observed.get("Status") != "READY":
        return {
            "Status": "MONITOR_BLOCKED_MARKET_DATA",
            "Reason": "Real-market observer did not return READY.",
            "Observer Result": observed,
        }

    if observed.get("Data Status") != "VALID":
        return {
            "Status": "MONITOR_BLOCKED_MARKET_DATA",
            "Reason": "Real-market observer did not return VALID data.",
            "Observer Result": observed,
        }

    if observed.get("Trading Symbol") != identity["Trading Symbol"]:
        return {
            "Status": "MONITOR_BLOCKED_IDENTITY_MISMATCH",
            "Reason": "Observed Trading Symbol does not match persisted trade.",
        }

    if observed.get("Instrument Token") != identity["Instrument Token"]:
        return {
            "Status": "MONITOR_BLOCKED_IDENTITY_MISMATCH",
            "Reason": "Observed Instrument Token does not match persisted trade.",
        }

    current_price = _finite_positive(observed.get("Current Price"))
    if current_price is None:
        return {
            "Status": "MONITOR_BLOCKED_PRICE_INVALID",
            "Reason": "Observed current price is invalid.",
        }

    last_trade_time = observed.get("Last Trade Time")
    if not last_trade_time:
        return {
            "Status": "MONITOR_BLOCKED_TIMESTAMP_MISSING",
            "Reason": "Observed Last Trade Time is missing.",
        }

    # observe_option_market already applies its own freshness rule.
    # This explicit age check is intentionally conservative and prevents
    # a future change to the observer from silently weakening this boundary.
    try:
        if isinstance(last_trade_time, str):
            trade_time = datetime.fromisoformat(
                last_trade_time.replace("Z", "+00:00")
            )
        elif isinstance(last_trade_time, datetime):
            trade_time = last_trade_time
        else:
            raise ValueError("Unsupported Last Trade Time type.")

        if trade_time.tzinfo is None or trade_time.utcoffset() is None:
            trade_time = trade_time.replace(tzinfo=IST)
        else:
            trade_time = trade_time.astimezone(IST)

        now = datetime.now(IST)
        age = (now - trade_time).total_seconds()

        if age < -5:
            return {
                "Status": "MONITOR_BLOCKED_FUTURE_TIMESTAMP",
                "Reason": "Last Trade Time is too far in the future.",
            }

        if age > max_age_seconds:
            return {
                "Status": "MONITOR_BLOCKED_STALE_QUOTE",
                "Reason": "Exact-contract quote is older than the monitor limit.",
                "Quote Age Seconds": age,
            }
    except (TypeError, ValueError, OverflowError):
        return {
            "Status": "MONITOR_BLOCKED_TIMESTAMP_INVALID",
            "Reason": "Observed Last Trade Time is invalid.",
        }

    return {
        "Status": "MONITOR_QUOTE_VALIDATED",
        "Current Price": current_price,
        "Trading Symbol": identity["Trading Symbol"],
        "Instrument Token": identity["Instrument Token"],
        "Underlying": instrument.get("name"),
        "Expiry": instrument.get("expiry"),
        "Strike": instrument.get("strike"),
        "Option Type": instrument.get("instrument_type"),
    }


def monitor_existing_paper_position(
    kite,
    paper_trade: Dict[str, Any],
    current_time: Optional[datetime] = None,
    max_quote_age_seconds: int = DEFAULT_MAX_QUOTE_AGE_SECONDS,
    max_holding_minutes: int = DEFAULT_MAX_HOLDING_MINUTES,
    momentum_status: Optional[str] = None,
    volume_status: Optional[str] = None,
    underlying_status: Optional[str] = None,
    structure_status: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Monitor one recovered OPEN paper position.

    Decision-context statuses must be supplied explicitly. The adapter
    never invents them. Missing context therefore blocks V10 evaluation
    and any exit mutation.
    """

    if LIVE_ORDER is not False or PAPER_TRADE is not False:
        return {
            "Status": "MONITOR_BLOCKED_SAFETY_FLAGS",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if not isinstance(paper_trade, dict):
        return {
            "Status": "MONITOR_BLOCKED_INVALID_TRADE",
            "Reason": "Paper trade must be a dictionary.",
            "Live Order": False,
            "Paper Trade": False,
        }

    if paper_trade.get("Status") != "OPEN":
        return {
            "Status": "MONITOR_BLOCKED_TRADE_NOT_OPEN",
            "Reason": "Only OPEN paper positions may be monitored.",
            "Live Order": False,
            "Paper Trade": False,
        }

    identity = _trade_identity(paper_trade)
    if identity is None:
        return {
            "Status": "MONITOR_BLOCKED_TRADE_IDENTITY_INVALID",
            "Reason": "Persisted paper-trade identity is incomplete or invalid.",
            "Live Order": False,
            "Paper Trade": False,
        }

    required_context = {
        "Momentum Status": momentum_status,
        "Volume Status": volume_status,
        "Underlying Status": underlying_status,
        "Structure Status": structure_status,
    }

    if any(
        not isinstance(value, str) or not value.strip()
        for value in required_context.values()
    ):
        return {
            "Status": "MONITOR_BLOCKED_DECISION_CONTEXT_UNAVAILABLE",
            "Reason": (
                "Current momentum/volume/underlying/structure context "
                "was not supplied; V10 evaluation and exit mutation blocked."
            ),
            "Required Context": required_context,
            "Live Order": False,
            "Paper Trade": False,
        }

    if current_time is None:
        current_time = datetime.now(IST)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        current_time = current_time.replace(tzinfo=IST)
    else:
        current_time = current_time.astimezone(IST)

    holding_minutes = _holding_minutes(
        paper_trade.get("Entry Time"),
        current_time,
    )

    if holding_minutes is None:
        return {
            "Status": "MONITOR_BLOCKED_ENTRY_TIME_INVALID",
            "Reason": "Persisted Entry Time could not be safely evaluated.",
            "Live Order": False,
            "Paper Trade": False,
        }

    try:
        instrument = _find_exact_instrument(kite, identity)
        _validate_contract_identity(identity, instrument)

        exchange = {
            "NIFTY": "NFO",
            "BANKNIFTY": "NFO",
            "SENSEX": "BFO",
        }.get(identity["Underlying"])

        if exchange is None:
            return {
                "Status": "MONITOR_BLOCKED_TRADE_IDENTITY_INVALID",
                "Reason": (
                    f"Unsupported underlying: "
                    f"{identity['Underlying']}."
                ),
                "Live Order": False,
                "Paper Trade": False,
            }

        quote_response = kite.quote(
            [f"{exchange}:{identity['Trading Symbol']}"]
        )

        normalized = adapt_zerodha_option_quote(
            quote_response=quote_response,
            trading_symbol=identity["Trading Symbol"],
            instrument_token=identity["Instrument Token"],
            underlying=identity["Underlying"],
        )

        if normalized.get("Status") in {"INVALID", "INCOMPLETE"}:
            return {
                "Status": "MONITOR_BLOCKED_QUOTE_ADAPTER",
                "Reason": "Exact-contract quote could not be normalized.",
                "Adapter Result": normalized,
                "Live Order": False,
                "Paper Trade": False,
            }

        observed = observe_option_market(normalized)

        quote_validation = _validate_observed_quote(
            observed=observed,
            identity=identity,
            instrument=instrument,
            max_age_seconds=max_quote_age_seconds,
        )

        if quote_validation.get("Status") != "MONITOR_QUOTE_VALIDATED":
            return {
                "Status": quote_validation["Status"],
                "Reason": quote_validation.get("Reason"),
                "Quote Validation": quote_validation,
                "Live Order": False,
                "Paper Trade": False,
            }

        current_price = quote_validation["Current Price"]

        monitor_result = monitor_option_paper_position(
            trade=paper_trade,
            current_price=current_price,
            momentum_status=momentum_status,
            volume_status=volume_status,
            underlying_status=underlying_status,
            structure_status=structure_status,
            holding_minutes=holding_minutes,
            max_holding_minutes=max_holding_minutes,
        )

        if not isinstance(monitor_result, dict):
            return {
                "Status": "MONITOR_BLOCKED_V10_RESULT_INVALID",
                "Reason": "V10 returned a non-dictionary result.",
                "Live Order": False,
                "Paper Trade": False,
            }

        decision = monitor_result.get("Decision")

        if decision not in {"HOLD", "PARTIAL EXIT", "EXIT"}:
            return {
                "Status": "MONITOR_BLOCKED_V10_DECISION_INVALID",
                "Reason": "V10 returned an unsupported decision.",
                "V10 Result": monitor_result,
                "Live Order": False,
                "Paper Trade": False,
            }

        exit_result = process_paper_exit(
            trade=paper_trade,
            current_price=current_price,
            exit_signal=decision,
            momentum_status=momentum_status,
            volume_status=volume_status,
            underlying_status=underlying_status,
            structure_status=structure_status,
            timestamp=current_time.isoformat(),
        )

        if not isinstance(exit_result, dict):
            return {
                "Status": "MONITOR_BLOCKED_EXIT_RESULT_INVALID",
                "Reason": "Paper-exit processor returned a non-dictionary result.",
                "V10 Result": monitor_result,
                "Live Order": False,
                "Paper Trade": False,
            }

        if exit_result.get("Status") == "ERROR":
            return {
                "Status": "MONITOR_EXIT_PROCESSING_FAILED",
                "Reason": exit_result.get("Reason"),
                "V10 Result": monitor_result,
                "Exit Result": exit_result,
                "Live Order": False,
                "Paper Trade": False,
            }

        return {
            "Status": "PAPER_POSITION_MONITORED",
            "Market Source": "ZERODHA REAL MARKET",
            "Market Data Status": "VALID",
            "Trading Symbol": identity["Trading Symbol"],
            "Instrument Token": identity["Instrument Token"],
            "Current Price": current_price,
            "Holding Minutes": holding_minutes,
            "Decision": decision,
            "V10 Result": monitor_result,
            "Exit Result": exit_result,
            "Live Order": False,
            "Existing Paper Position": True,
        }

    except Exception as exc:
        return {
            "Status": "MONITOR_BLOCKED_EXCEPTION",
            "Reason": type(exc).__name__,
            "Error": str(exc),
            "Live Order": False,
            "Paper Trade": False,
        }
