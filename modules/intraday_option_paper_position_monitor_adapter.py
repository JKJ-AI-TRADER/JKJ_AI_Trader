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
from modules.intraday_option_position_observation_bridge import (
    PositionObservationHistory,
    evaluate_position_observation,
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

_DEFAULT_POSITION_OBSERVATION_HISTORY = PositionObservationHistory()

_UNDERLYING_SPOT_SYMBOLS = {
    "NIFTY": "NSE:NIFTY 50",
    "BANKNIFTY": "NSE:NIFTY BANK",
    "SENSEX": "BSE:SENSEX",
}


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


INSTRUMENT_CACHE_TTL_SECONDS = 15 * 60


def _find_exact_instrument(
    kite,
    identity: Dict[str, Any],
    current_time: datetime,
    instrument_cache: Optional[Dict[str, Any]] = None,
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

    instruments = None

    if instrument_cache is not None:
        cached = instrument_cache.get(exchange)
        if isinstance(cached, dict):
            fetched_at = cached.get("Fetched At")
            cached_instruments = cached.get("Instruments")
            if (
                isinstance(fetched_at, datetime)
                and fetched_at.tzinfo is not None
                and isinstance(cached_instruments, list)
            ):
                age_seconds = (current_time - fetched_at).total_seconds()
                if 0 <= age_seconds <= INSTRUMENT_CACHE_TTL_SECONDS:
                    instruments = cached_instruments

    if instruments is None:
        instruments = kite.instruments(exchange)
        if not isinstance(instruments, list):
            raise ValueError(
                f"{exchange} instruments response must be a list."
            )
        if instrument_cache is not None:
            instrument_cache[exchange] = {
                "Fetched At": current_time,
                "Instruments": instruments,
            }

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
    current_time: datetime,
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

        now = current_time
        if now.tzinfo is None or now.utcoffset() is None:
            now = now.replace(tzinfo=IST)
        else:
            now = now.astimezone(IST)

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
        "Lot Size": instrument.get("lot_size"),
        "Volume": observed.get("Volume"),
        "Open Interest": observed.get("Open Interest"),
        "Last Trade Time": observed.get("Last Trade Time"),
        "Observation Timestamp": observed.get("Observation Timestamp"),
    }


def _get_underlying_spot(kite, underlying: str) -> Optional[float]:
    symbol = _UNDERLYING_SPOT_SYMBOLS.get(underlying)
    if symbol is None:
        return None

    response = kite.ltp([symbol])

    if not isinstance(response, dict):
        return None

    payload = response.get(symbol)
    if not isinstance(payload, dict):
        return None

    return _finite_positive(payload.get("last_price"))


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
    observation_history: Optional[PositionObservationHistory] = None,
    instrument_cache: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Monitor one recovered OPEN paper position.

    Decision context is derived from the position observation bridge.
    The adapter does not invent or override that context. V10 evaluation
    and any exit mutation are blocked until the bridge reports a complete
    POSITION_CONTEXT_READY result.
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
        instrument = _find_exact_instrument(
            kite,
            identity,
            current_time,
            instrument_cache=instrument_cache,
        )
        _validate_contract_identity(identity, instrument)

        # -----------------------------------------
        # VERIFIED LOT-SIZE AND QUANTITY BOUNDARY
        # -----------------------------------------
        stored_lot_size = paper_trade.get("Lot Size")
        instrument_lot_size = instrument.get("lot_size")

        if (
            isinstance(stored_lot_size, bool)
            or not isinstance(stored_lot_size, int)
            or stored_lot_size <= 0
            or isinstance(instrument_lot_size, bool)
            or not isinstance(instrument_lot_size, int)
            or instrument_lot_size <= 0
        ):
            return {
                "Status": "MONITOR_BLOCKED_LOT_SIZE",
                "Reason": "Stored or current Zerodha lot size is invalid.",
                "Live Order": False,
                "Paper Trade": False,
            }

        if stored_lot_size != instrument_lot_size:
            return {
                "Status": "MONITOR_BLOCKED_LOT_SIZE_MISMATCH",
                "Reason": "Stored lot size differs from current Zerodha instrument mapping.",
                "Stored Lot Size": stored_lot_size,
                "Zerodha Lot Size": instrument_lot_size,
                "Live Order": False,
                "Paper Trade": False,
            }

        for quantity_field in ("Original Quantity", "Current Quantity"):
            quantity_value = paper_trade.get(quantity_field)
            if (
                isinstance(quantity_value, bool)
                or not isinstance(quantity_value, int)
                or quantity_value <= 0
                or quantity_value % stored_lot_size != 0
            ):
                return {
                    "Status": "MONITOR_BLOCKED_LOT_QUANTITY",
                    "Reason": (
                        f"{quantity_field} must be a positive whole multiple "
                        f"of lot size {stored_lot_size}."
                    ),
                    "Invalid Field": quantity_field,
                    "Lot Size": stored_lot_size,
                    "Live Order": False,
                    "Paper Trade": False,
                }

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
            current_time=current_time,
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

        underlying_spot = _get_underlying_spot(
            kite=kite,
            underlying=identity["Underlying"],
        )

        if underlying_spot is None:
            return {
                "Status": "MONITOR_BLOCKED_UNDERLYING_SPOT",
                "Reason": (
                    "Fresh underlying spot could not be safely obtained."
                ),
                "Live Order": False,
                "Paper Trade": False,
            }

        history = (
            observation_history
            if observation_history is not None
            else _DEFAULT_POSITION_OBSERVATION_HISTORY
        )

        observation_payload = dict(quote_validation)
        observation_payload["Status"] = "READY"

        observation_context = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=observation_payload,
            underlying_spot=underlying_spot,
            current_time=current_time,
        )

        if not isinstance(observation_context, dict):
            return {
                "Status": "MONITOR_BLOCKED_POSITION_OBSERVATION",
                "Reason": "Position observation bridge returned an invalid result.",
                "Live Order": False,
                "Paper Trade": False,
            }

        observation_status = observation_context.get("Status")

        if observation_status == "INSUFFICIENT_HISTORY":
            return {
                "Status": "INSUFFICIENT_HISTORY",
                "Reason": observation_context.get("Reason"),
                "Observation Context": observation_context,
                "Underlying Spot Price": underlying_spot,
                "Trading Symbol": identity["Trading Symbol"],
                "Instrument Token": identity["Instrument Token"],
                "Live Order": False,
                "Paper Trade": False,
            }

        if observation_status != "POSITION_CONTEXT_READY":
            return {
                "Status": "MONITOR_BLOCKED_POSITION_OBSERVATION",
                "Reason": observation_context.get("Reason"),
                "Observation Context": observation_context,
                "Underlying Spot Price": underlying_spot,
                "Live Order": False,
                "Paper Trade": False,
            }

        derived_context = {
            "Momentum Status": observation_context.get("Momentum Status"),
            "Volume Status": observation_context.get("Volume Status"),
            "Underlying Status": observation_context.get("Underlying Status"),
            "Structure Status": observation_context.get("Structure Status"),
        }

        if any(
            not isinstance(value, str) or not value.strip()
            for value in derived_context.values()
        ):
            return {
                "Status": "MONITOR_BLOCKED_POSITION_CONTEXT_INVALID",
                "Reason": "Position observation bridge did not provide complete V10 context.",
                "Observation Context": observation_context,
                "Live Order": False,
                "Paper Trade": False,
            }

        momentum_status = derived_context["Momentum Status"]
        volume_status = derived_context["Volume Status"]
        underlying_status = derived_context["Underlying Status"]
        structure_status = derived_context["Structure Status"]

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

        if exit_result.get("Status") not in {"HOLD", "RECORDED"}:
            return {
                "Status": "MONITOR_EXIT_PROCESSING_FAILED",
                "Reason": (
                    "Paper-exit processor returned an unsupported "
                    "or unsuccessful status."
                ),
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
            "Underlying Spot Price": underlying_spot,
            "Holding Minutes": holding_minutes,
            "Observation Context": observation_context,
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
