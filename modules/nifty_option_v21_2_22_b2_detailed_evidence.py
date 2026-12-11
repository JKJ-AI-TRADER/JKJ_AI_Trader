"""
JKJ AI Trader
V21.2.22-B.2 — Detailed Candidate Evidence Collector

Purpose:
    Collect genuine detailed market evidence for the small number
    of candidates selected by V21.2.22-B.1.

Safety:
    - Observation only
    - No BUY/SELL decisions
    - No live orders
    - No paper trades
    - No position sizing

Candidate != Trade.
"""

from __future__ import annotations

import math
import time
from datetime import date, datetime, timezone
from typing import Any, Dict, List

from modules.intraday_zerodha_option_adapter import (
    adapt_zerodha_option_quote,
)
from modules.intraday_option_real_market_observer import (
    observe_option_market,
)
from modules.nifty_option_movement_direction import classify_direction

from modules.jkj_multi_index_config import (
    expected_exchange,
    is_supported_underlying,
    spot_key,
)


LIVE_ORDER = False
PAPER_TRADE = False

REQUIRED_OBSERVATIONS = 4
DEFAULT_INTERVAL_SECONDS = 15
MAX_QUOTE_RETRIES = 2
RETRY_INTERVAL_SECONDS = 1


def _is_finite_number(value) -> bool:
    """Accept finite numeric values but reject Booleans and non-numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def _timestamp() -> str:
    """Return an explicitly timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def _normalise_expiry(value):
    """Return a strict YYYY-MM-DD expiry, or None when invalid."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        text = value.strip()
        try:
            parsed = date.fromisoformat(text)
        except ValueError:
            return None
        return parsed.isoformat() if parsed.isoformat() == text else None
    return None


def _get_index_spot(kite, underlying):
    """
    Return the current spot price for an approved underlying.

    Fail closed for unsupported indexes or invalid broker responses.
    """
    if not is_supported_underlying(underlying):
        return None

    key = spot_key(underlying)
    if not isinstance(key, str) or not key.strip():
        return None

    try:
        data = kite.ltp(key)

        if not isinstance(data, dict):
            return None

        item = data.get(key)
        if not isinstance(item, dict):
            return None

        value = item.get("last_price")

        if not _is_finite_number(value) or value <= 0:
            return None

        return float(value)

    except Exception:
        return None


def _build_instrument_map(kite, underlying):
    """
    Build a validated broker instrument map for one approved index.

    Exchange is derived strictly from the central multi-index
    configuration. Unsupported indexes fail closed.
    """
    if not is_supported_underlying(underlying):
        raise ValueError(f"Unsupported underlying: {underlying}")

    normalized_underlying = underlying.strip().upper()
    exchange_name = expected_exchange(normalized_underlying)

    instruments = kite.instruments(exchange_name)

    if not isinstance(instruments, list):
        raise ValueError(
            f"{exchange_name} instruments response must be a list."
        )

    result = {}

    for instrument in instruments:
        if not isinstance(instrument, dict):
            raise ValueError(
                f"{exchange_name} instrument entry must be a dictionary."
            )

        instrument_underlying = instrument.get("name")

        if (
            not isinstance(instrument_underlying, str)
            or instrument_underlying.strip().upper()
            != normalized_underlying
        ):
            continue

        exchange = instrument.get("exchange")

        if (
            not isinstance(exchange, str)
            or exchange.strip().upper() != exchange_name
        ):
            raise ValueError(
                f"{normalized_underlying} option instrument must belong "
                f"to the {exchange_name} exchange."
            )

        if instrument.get("instrument_type") not in ("CE", "PE"):
            continue

        symbol = instrument.get("tradingsymbol")

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError(
                f"{normalized_underlying} option instrument has an "
                "invalid trading symbol."
            )

        token = instrument.get("instrument_token")

        if (
            isinstance(token, bool)
            or not isinstance(token, int)
            or token <= 0
        ):
            raise ValueError(
                f"{normalized_underlying} option instrument {symbol} "
                "has an invalid instrument token."
            )

        strike = instrument.get("strike")

        if not _is_finite_number(strike) or strike <= 0:
            raise ValueError(
                f"{normalized_underlying} option instrument {symbol} "
                "has an invalid strike."
            )

        expiry = instrument.get("expiry")

        if isinstance(expiry, datetime):
            expiry = expiry.date()

        if not isinstance(expiry, date):
            raise ValueError(
                f"{normalized_underlying} option instrument {symbol} "
                "has an invalid expiry."
            )

        if symbol in result:
            raise ValueError(
                f"Duplicate {normalized_underlying} option instrument "
                f"symbol: {symbol}"
            )

        result[symbol] = instrument

    return result


def _validate_selected_candidates(
    selection_result: Dict[str, Any],
):
    if not isinstance(selection_result, dict):
        return None, "Selection result must be a dictionary."

    if selection_result.get("Status") != (
        "CANDIDATE_SELECTION_COMPLETE"
    ):
        return (
            None,
            "Selection result must be "
            "CANDIDATE_SELECTION_COMPLETE.",
        )

    candidates = selection_result.get(
        "Selected Candidates",
        [],
    )

    if not isinstance(candidates, list):
        return None, "Selected Candidates must be a list."

    if len(candidates) > 3:
        return None, "B.2 accepts a maximum of three selected candidates."

    seen_symbols = set()

    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            return None, (
                f"Selected candidate at index {index} must be a dictionary."
            )

        symbol = candidate.get("Trading Symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            return None, (
                f"Selected candidate at index {index} has an invalid Trading Symbol."
            )

        if symbol in seen_symbols:
            return None, f"Duplicate selected candidate symbol: {symbol}"

        seen_symbols.add(symbol)

    return candidates, None


def _build_record(
    candidate: Dict[str, Any],
    instrument: Dict[str, Any],
    normalized_quote: Dict[str, Any],
    underlying_spot: float,
):
    if not isinstance(candidate, dict):
        return None, "Candidate must be a dictionary."

    if not isinstance(instrument, dict):
        return None, "Instrument must be a dictionary."

    if not isinstance(normalized_quote, dict):
        return None, "Normalized quote must be a dictionary."

    current_price = normalized_quote.get("Current Price")
    volume = normalized_quote.get("Volume")
    open_interest = normalized_quote.get("Open Interest")
    token = instrument.get("instrument_token")
    strike = instrument.get("strike")
    lot_size = instrument.get("lot_size")
    symbol = candidate.get("Trading Symbol")

    if not isinstance(symbol, str) or not symbol.strip():
        return None, "Trading Symbol is invalid."

    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None, "Instrument Token must be a positive integer."

    if not _is_finite_number(strike) or strike <= 0:
        return None, "Strike must be finite and greater than zero."

    if (
        isinstance(lot_size, bool)
        or not isinstance(lot_size, int)
        or lot_size <= 0
    ):
        return None, "Lot Size must be a positive integer."

    if not _is_finite_number(current_price) or current_price <= 0:
        return None, "Current Price must be finite and greater than zero."

    if (
        not _is_finite_number(underlying_spot)
        or underlying_spot <= 0
    ):
        return (
            None,
            "Underlying Spot Price must be finite and greater than zero.",
        )

    if not _is_finite_number(volume) or volume <= 0:
        return None, "Volume must be finite and greater than zero."

    if not _is_finite_number(open_interest) or open_interest < 0:
        return None, "Open Interest must be finite and non-negative."

    previous_close = normalized_quote.get("Previous Close")
    if previous_close is not None:
        if not _is_finite_number(previous_close) or previous_close <= 0:
            return None, "Previous Close must be finite and greater than zero."

    instrument_underlying = instrument.get("name")

    if (
        not isinstance(instrument_underlying, str)
        or not is_supported_underlying(instrument_underlying)
    ):
        return None, "Instrument underlying is unsupported."

    instrument_underlying = instrument_underlying.strip().upper()

    expected_instrument_exchange = expected_exchange(
        instrument_underlying
    )

    exchange = instrument.get("exchange")

    if (
        not isinstance(exchange, str)
        or exchange.strip().upper() != expected_instrument_exchange
    ):
        return (
            None,
            f"Instrument exchange must be "
            f"{expected_instrument_exchange} for "
            f"{instrument_underlying}.",
        )

    instrument_symbol = instrument.get("tradingsymbol")
    if instrument_symbol != symbol:
        return None, "Candidate Trading Symbol does not match broker instrument."

    option_type = instrument.get("instrument_type")
    if option_type not in ("CE", "PE"):
        return None, "Instrument type must be CE or PE."

    expiry = _normalise_expiry(instrument.get("expiry"))
    if expiry is None:
        return None, "Instrument expiry is missing or invalid."

    # Independently validate the selected B.1 identity against
    # the exact broker instrument before recording market evidence.
    candidate_underlying = candidate.get("Underlying")
    candidate_exchange = candidate.get("Exchange")
    candidate_token = candidate.get("Instrument Token")
    candidate_expiry = _normalise_expiry(candidate.get("Expiry"))
    candidate_strike = candidate.get("Strike")
    candidate_option_type = candidate.get("Option Type")

    if not isinstance(candidate_underlying, str) or not candidate_underlying.strip():
        return None, "Candidate Underlying is missing or invalid."

    if not isinstance(candidate_exchange, str) or not candidate_exchange.strip():
        return None, "Candidate Exchange is missing or invalid."

    if (
        isinstance(candidate_token, bool)
        or not isinstance(candidate_token, int)
        or candidate_token <= 0
    ):
        return None, "Candidate Instrument Token must be a positive integer."

    if candidate_expiry is None:
        return None, "Candidate Expiry is missing or invalid."

    if not _is_finite_number(candidate_strike) or candidate_strike <= 0:
        return None, "Candidate Strike must be finite and greater than zero."

    if not isinstance(candidate_option_type, str):
        return None, "Candidate Option Type must be CE or PE."

    candidate_identity = (
        symbol.strip(),
        candidate_underlying.strip().upper(),
        candidate_exchange.strip().upper(),
        candidate_token,
        candidate_expiry,
        float(candidate_strike),
        candidate_option_type.strip().upper(),
    )
    broker_identity = (
        instrument_symbol.strip(),
        instrument_underlying,
        exchange.strip().upper(),
        token,
        expiry,
        float(strike),
        option_type.strip().upper(),
    )

    if candidate_identity != broker_identity:
        return None, (
            "B.1 candidate contract identity does not match "
            "the Zerodha NFO instrument."
        )

    record = {
        "Status": "RECORDED",
        "Trading Symbol": symbol,
        "Instrument Token": token,
        "Underlying": instrument_underlying,
        "Exchange": exchange.strip().upper(),
        "Expiry": expiry,
        "Strike": float(strike),
        "Option Type": instrument.get("instrument_type"),
        "Lot Size": lot_size,
        "Current Price": float(current_price),
        "Underlying Spot Price": float(underlying_spot),
        "Spot Key": spot_key(instrument_underlying),
        # Preserve the legacy NIFTY field for existing NIFTY consumers.
        "NIFTY Spot Price": (
            float(underlying_spot)
            if instrument_underlying == "NIFTY"
            else None
        ),
        "Volume": float(volume),
        "Open Interest": float(open_interest),
        "Previous Close": (
            float(previous_close)
            if previous_close is not None
            else None
        ),
        "Timestamp": _timestamp(),
        "Last Trade Time": normalized_quote.get("Last Trade Time"),
        "Selection Rank": candidate.get("Selection Rank"),
        "Candidate Category": candidate.get("Category"),
        "Lifecycle State": candidate.get("Lifecycle State"),
        "Live Order": False,
        "Paper Trade": False,
    }

    return record, None


def collect_detailed_evidence(
    kite,
    selection_result: Dict[str, Any],
    observation_count: int = REQUIRED_OBSERVATIONS,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
):
    """
    Collect genuine detailed market observations for B.1 selections.

    Maximum intended candidate count is three.
    """

    candidates, error = _validate_selected_candidates(
        selection_result
    )

    if error:
        return {
            "Status": "REJECTED",
            "Reason": error,
            "Observations": {},
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if not candidates:
        return {
            "Status": "NO_SELECTED_CANDIDATES",
            "Observations": {},
            "Observation Count": 0,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if (
        isinstance(observation_count, bool)
        or not isinstance(observation_count, int)
        or observation_count < REQUIRED_OBSERVATIONS
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "observation_count must be an integer greater than "
                "or equal to REQUIRED_OBSERVATIONS."
            ),
            "Observation Count": observation_count,
            "Observations": {},
            "Rejected Candidates": [],
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if (
        isinstance(interval_seconds, bool)
        or not isinstance(interval_seconds, int)
        or interval_seconds < 1
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "interval_seconds must be a positive integer."
            ),
            "Observation Count": observation_count,
            "Observations": {},
            "Rejected Candidates": [],
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    required_count = observation_count
    interval = interval_seconds

    try:
        instrument_map = {}

        selected_underlyings = sorted(
            {
                candidate["Underlying"].strip().upper()
                for candidate in candidates
                if isinstance(candidate.get("Underlying"), str)
            }
        )

        for underlying in selected_underlyings:
            if not is_supported_underlying(underlying):
                raise ValueError(
                    f"Unsupported selected underlying: {underlying}"
                )

            resolved = _build_instrument_map(kite, underlying)

            for symbol, instrument in resolved.items():
                if symbol in instrument_map:
                    raise ValueError(
                        f"Duplicate option symbol across index maps: {symbol}"
                    )

                instrument_map[symbol] = instrument

    except Exception as exc:
        return {
            "Status": "REJECTED",
            "Reason": (
                "Multi-index instrument validation failed: "
                f"{type(exc).__name__}: {exc}"
            ),
            "Observations": {},
            "Rejected Candidates": [],
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    observations = {
        candidate["Trading Symbol"]: []
        for candidate in candidates
    }

    # Diagnostic only: tracks direction between consecutive valid quotes.
    direction_history = {
        candidate["Trading Symbol"]: []
        for candidate in candidates
    }

    rejected = []
    rejected_observations = []
    valid_candidates = []

    def reject_observation(number, timestamp, symbol, reason, attempt=1):
        rejected_observations.append({
            "Observation Number": number,
            "Attempt": attempt,
            "Timestamp": timestamp,
            "Trading Symbol": symbol,
            "Reason": str(reason),
        })

    for candidate in candidates:
        symbol = candidate["Trading Symbol"]
        instrument = instrument_map.get(symbol)

        if instrument is None:
            rejected.append({
                "Trading Symbol": symbol,
                "Reason": "Approved-index option instrument not found.",
            })
            continue

        valid_candidates.append(candidate)

    if rejected or len(valid_candidates) != len(candidates):
        return {
            "Status": "REJECTED",
            "Reason": (
                "One or more selected candidates could not be "
                "resolved to valid approved-index option instruments."
            ),
            "Observations": observations,
            "Rejected Candidates": rejected,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    for observation_number in range(1, required_count + 1):
        print()
        print("=" * 100)
        print(
            "V21.2.22-B.2 DETAILED EVIDENCE "
            f"{observation_number}/{required_count}"
        )
        observation_timestamp = _timestamp()
        print(f"Timestamp: {observation_timestamp}")
        print("=" * 100)

        spot_by_underlying = {}

        for candidate in valid_candidates:
            underlying = candidate["Underlying"].strip().upper()

            if underlying not in spot_by_underlying:
                spot_by_underlying[underlying] = _get_index_spot(
                    kite,
                    underlying,
                )

        symbols = []

        for candidate in valid_candidates:
            underlying = candidate["Underlying"].strip().upper()
            exchange = expected_exchange(underlying)

            if spot_by_underlying.get(underlying) is None:
                reject_observation(
                    observation_number,
                    observation_timestamp,
                    candidate["Trading Symbol"],
                    f"{underlying} spot invalid or unavailable.",
                )
                continue

            symbols.append(
                f"{exchange}:{candidate['Trading Symbol']}"
            )

        quote_error = None
        try:
            quote_response = kite.quote(symbols)
            if not isinstance(quote_response, dict):
                raise ValueError("Quote response must be a dictionary.")
        except Exception as exc:
            quote_error = (
                f"Quote request failed: {type(exc).__name__}: {exc}"
            )
            print("Quote error:", type(exc).__name__, str(exc))
            quote_response = {}

        def evaluate_candidate_quote(candidate, quote_response):
            """Validate one quote; only missing/INCOMPLETE data can retry."""
            symbol = candidate["Trading Symbol"]
            instrument = instrument_map[symbol]
            token = instrument["instrument_token"]
            underlying = candidate["Underlying"].strip().upper()
            exchange = expected_exchange(underlying)
            raw_key = f"{exchange}:{symbol}"
            raw_quote = quote_response.get(raw_key) if isinstance(quote_response, dict) else None

            if not isinstance(raw_quote, dict):
                return "RETRY", None, "Raw quote unavailable."

            raw_token = raw_quote.get("instrument_token")
            if (
                isinstance(raw_token, bool)
                or not isinstance(raw_token, int)
                or raw_token != token
            ):
                return "REJECT", None, "Raw instrument token mismatch."

            try:
                normalized = adapt_zerodha_option_quote(
                    quote_response, symbol, token, underlying=underlying
                )
            except Exception as exc:
                return "REJECT", None, f"Adapter error: {type(exc).__name__}: {exc}"

            if not isinstance(normalized, dict):
                return "REJECT", None, "Adapter returned invalid data."

            try:
                observed = observe_option_market(normalized)
            except Exception as exc:
                return "REJECT", None, f"V12.1 observer error: {type(exc).__name__}: {exc}"

            if not isinstance(observed, dict):
                return "REJECT", None, "Observer returned an invalid result."

            status = observed.get("Status")
            if status == "INCOMPLETE":
                return "RETRY", None, f"V12.1 observer marked quote INCOMPLETE: {observed.get('Reasons')}"
            if status != "READY":
                return "REJECT", None, f"V12.1 observer rejected quote: {observed.get('Reasons')}"

            record, reason = _build_record(
                candidate, instrument, observed, spot_by_underlying[underlying]
            )
            if record is None:
                return "REJECT", None, reason
            return "RECORDED", record, None

        round_recorded = set()
        pending_retries = []

        for candidate in valid_candidates:
            symbol = candidate["Trading Symbol"]
            underlying = candidate["Underlying"].strip().upper()

            if spot_by_underlying.get(underlying) is None:
                reason = f"{underlying} spot invalid or unavailable."
                reject_observation(observation_number, observation_timestamp, symbol, reason)
                continue

            outcome, record, reason = evaluate_candidate_quote(candidate, quote_response)
            if outcome == "RECORDED":
                observations[symbol].append(record)
                round_recorded.add(symbol)
            else:
                reject_observation(
                    observation_number, observation_timestamp, symbol, reason, attempt=1
                )
                if outcome == "RETRY":
                    pending_retries.append(candidate)
                else:
                    print(symbol, "quote rejected:", reason)

        # Up to two additional attempts; retries never create extra observations.
        for retry_number in range(1, MAX_QUOTE_RETRIES + 1):
            if not pending_retries:
                break

            time.sleep(RETRY_INTERVAL_SECONDS)
            next_pending = []

            for candidate in pending_retries:
                symbol = candidate["Trading Symbol"]
                underlying = candidate["Underlying"].strip().upper()
                raw_key = f"{expected_exchange(underlying)}:{symbol}"

                try:
                    retry_response = kite.quote([raw_key])
                    if not isinstance(retry_response, dict):
                        retry_response = {}
                    request_error = None
                except Exception as exc:
                    retry_response = {}
                    request_error = f"Retry quote request failed: {type(exc).__name__}: {exc}"

                outcome, record, reason = evaluate_candidate_quote(candidate, retry_response)
                if request_error and outcome == "RETRY":
                    reason = request_error

                attempt_number = retry_number + 1
                if outcome == "RECORDED":
                    observations[symbol].append(record)
                    round_recorded.add(symbol)
                else:
                    reject_observation(
                        observation_number, _timestamp(), symbol, reason,
                        attempt=attempt_number,
                    )
                    if outcome == "RETRY" and retry_number < MAX_QUOTE_RETRIES:
                        next_pending.append(candidate)
                    else:
                        print(symbol, "quote rejected after attempt", attempt_number, ":", reason)

            pending_retries = next_pending

        # Direction diagnostics apply once to the single record accepted this round.
        for candidate in valid_candidates:
            symbol = candidate["Trading Symbol"]
            if symbol not in round_recorded:
                continue

            record = observations[symbol][-1]
            history = observations[symbol]
            directions = direction_history[symbol]

            if len(history) >= 2:
                direction = classify_direction(
                    record["Current Price"] - history[-2]["Current Price"]
                )
                directions.append(direction)
                print(f"{symbol} Direction Sequence: {' -> '.join(directions)}")

                if len(directions) >= 2 and directions[-2:] == ["UP", "DOWN"]:
                    print(
                        f"EARLY REVERSAL WARNING: {symbol} changed from UP to DOWN. "
                        "Diagnostic only; collection continues."
                    )

            print(
                f"{symbol}: Price={record['Current Price']:.2f} | "
                f"{record['Underlying']}={record['Underlying Spot Price']:.2f} | "
                f"Volume={record['Volume']:.0f} | OI={record['Open Interest']:.0f}"
            )

        if observation_number < required_count:
            time.sleep(interval)

    incomplete = []

    for candidate in valid_candidates:

        symbol = candidate["Trading Symbol"]

        count = len(
            observations.get(symbol, [])
        )

        if count < required_count:
            incomplete.append({
                "Trading Symbol": symbol,
                "Observation Count": count,
                "Required": required_count,
                "Reason": (
                    "Insufficient complete detailed "
                    "observations."
                ),
            })

    if incomplete:
        return {
            "Status": "REJECTED",
            "Reason": (
                "One or more selected candidates "
                "did not produce the required "
                "complete detailed observation history."
            ),
            "Observation Count": required_count,
            "Observations": observations,
            "Rejected Observations": rejected_observations,
            "Incomplete Candidates": incomplete,
            "Rejected Candidates": rejected,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    return {
        "Status": "DETAILED_EVIDENCE_COMPLETE",
        "Observation Count": required_count,
        "Candidate Count": len(valid_candidates),
        "Observations": observations,
        "Rejected Observations": rejected_observations,
        "Rejected Candidates": rejected,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def print_detailed_evidence(
    result: Dict[str, Any],
) -> None:

    print()
    print("=" * 110)
    print("V21.2.22-B.2 DETAILED EVIDENCE RESULT")
    print("=" * 110)

    print(
        "Status:",
        result.get("Status"),
    )

    print(
        "Observation Count:",
        result.get("Observation Count", 0),
    )

    print(
        "Candidate Count:",
        result.get("Candidate Count", 0),
    )

    print(
        "Safety:",
        "LIVE_ORDER=False | PAPER_TRADE=False",
    )

    observations = result.get(
        "Observations",
        {},
    )

    for symbol, history in observations.items():

        print()
        print(
            f"{symbol}: "
            f"{len(history)} observations"
        )

        for item in history:

            print(
                f"  {item.get('Timestamp')} | "
                f"Price={item.get('Current Price')} | "
                f"NIFTY={item.get('NIFTY Spot Price')} | "
                f"Volume={item.get('Volume')} | "
                f"OI={item.get('Open Interest')}"
            )
