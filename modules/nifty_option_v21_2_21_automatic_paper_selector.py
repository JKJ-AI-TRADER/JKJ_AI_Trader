"""Rank-preserving, fail-closed selector for automatic paper-trade candidates.

This module does not fetch quotes, size positions, write journals, or execute trades.
Sizing must use a separately validated fresh quote and the exchange lot size.
"""

from copy import deepcopy
from datetime import date, datetime
import math
from typing import Any, Dict, List, Optional, Tuple

from modules.jkj_multi_index_config import (
    expected_exchange,
    is_supported_underlying,
)


def _positive_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value)) and float(value) > 0


def _identity(record: Dict[str, Any]) -> Optional[Tuple[str, str, str, float, str]]:
    """Build an exact option-contract identity; reject incomplete/invalid fields."""
    if not isinstance(record, dict):
        return None

    symbol = record.get("Trading Symbol")
    underlying = record.get("Underlying")
    expiry = record.get("Expiry")
    strike = record.get("Strike")
    option_type = record.get("Option Type")

    if not all(isinstance(value, str) and value.strip()
               for value in (symbol, underlying, option_type)):
        return None

    if isinstance(expiry, datetime):
        expiry_key = expiry.date().isoformat()
    elif isinstance(expiry, date):
        expiry_key = expiry.isoformat()
    elif isinstance(expiry, str) and expiry.strip():
        expiry_key = expiry.strip()
    else:
        return None

    if not _positive_finite_number(strike):
        return None

    option_type = option_type.strip().upper()
    if option_type not in ("CE", "PE"):
        return None

    return (
        symbol.strip(),
        underlying.strip().upper(),
        expiry_key,
        float(strike),
        option_type,
    )


def _valid_risk_contract(record: Dict[str, Any]) -> bool:
    if not isinstance(record, dict):
        return False
    if record.get("Status") != "RISK_STOP_TARGETS_COMPLETE":
        return False

    entry = record.get("Entry Price")
    stop = record.get("Stop Price")
    target_1 = record.get("Target 1")

    if not all(_positive_finite_number(value)
               for value in (entry, stop, target_1)):
        return False

    # Long option paper entries require the structural stop below entry
    # and the first target above entry.
    return float(stop) < float(entry) < float(target_1)


def select_automatic_paper_candidate(
    d1_authorized_b1_result: Dict[str, Any],
    risk_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Select the highest B.1-ranked candidate with one exact valid risk match.

    Invalid, incomplete, ambiguous, or duplicate contract evidence fails closed.
    The original inputs are not modified.
    """
    if not isinstance(d1_authorized_b1_result, dict):
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "D1 authorization result is not a dictionary",
            "Selected Candidate": None,
            "Selected Risk Contract": None,
            "Rejected Candidates": [],
        }

    if not isinstance(risk_result, dict):
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "Risk result is not a dictionary",
            "Selected Candidate": None,
            "Selected Risk Contract": None,
            "Rejected Candidates": [],
        }

    candidates = d1_authorized_b1_result.get("Qualified Candidates")
    risk_records = risk_result.get("Results")

    if not isinstance(candidates, list) or not candidates:
        return {
            "Status": "NO_QUALIFIED_CANDIDATE",
            "Reason": "No D1-authorized B1 candidates are available",
            "Selected Candidate": None,
            "Selected Risk Contract": None,
            "Rejected Candidates": [],
        }

    if risk_result.get("Status") != "RISK_STOP_TARGETS_COMPLETE":
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "Overall risk assessment is not complete",
            "Selected Candidate": None,
            "Selected Risk Contract": None,
            "Rejected Candidates": [],
        }

    if not isinstance(risk_records, list):
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "Risk Results is not a list",
            "Selected Candidate": None,
            "Selected Risk Contract": None,
            "Rejected Candidates": [],
        }

    ranked = []
    rejected = []
    seen_ranks = set()

    for candidate in candidates:
        if not isinstance(candidate, dict):
            rejected.append({"Reason": "Candidate record is not a dictionary"})
            continue

        rank = candidate.get("Selection Rank")
        if isinstance(rank, bool) or not isinstance(rank, int) or rank <= 0:
            rejected.append({
                "Trading Symbol": candidate.get("Trading Symbol"),
                "Reason": "Missing or invalid B1 Selection Rank",
            })
            continue

        if rank in seen_ranks:
            return {
                "Status": "AUTOMATIC_SELECTION_REJECTED",
                "Reason": "Duplicate B1 Selection Rank detected",
                "Selected Candidate": None,
                "Selected Risk Contract": None,
                "Rejected Candidates": rejected,
            }
        seen_ranks.add(rank)

        identity = _identity(candidate)
        if identity is None:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate.get("Trading Symbol"),
                "Reason": "Candidate contract identity is incomplete or invalid",
            })
            continue

        ranked.append((rank, identity, candidate))

    ranked.sort(key=lambda item: item[0])

    risk_by_identity: Dict[Tuple[str, str, str, float, str], List[Dict[str, Any]]] = {}
    for risk_record in risk_records:
        identity = _identity(risk_record)
        if identity is not None:
            risk_by_identity.setdefault(identity, []).append(risk_record)

    for rank, identity, candidate in ranked:
        matches = risk_by_identity.get(identity, [])

        if len(matches) == 0:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate["Trading Symbol"],
                "Reason": "No exact full-identity risk result",
            })
            continue

        if len(matches) != 1:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate["Trading Symbol"],
                "Reason": "Ambiguous duplicate risk results for contract",
            })
            continue

        risk_contract = matches[0]
        if not _valid_risk_contract(risk_contract):
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate["Trading Symbol"],
                "Reason": "Risk result incomplete or entry/stop/target relationship invalid",
            })
            continue

        return {
            "Status": "AUTOMATIC_SELECTION_COMPLETE",
            "Reason": "Selected highest-ranked candidate with one exact valid risk result",
            "Selected Candidate": deepcopy(candidate),
            "Selected Risk Contract": deepcopy(risk_contract),
            "Selected B1 Rank": rank,
            "Candidates Considered": len(candidates),
            "Rejected Candidates": rejected,
            "Trade Executed": False,
            "Paper Trade Created": False,
            "Live Order": False,
        }

    return {
        "Status": "NO_QUALIFIED_CANDIDATE",
        "Reason": "No ranked candidate passed exact identity and risk validation",
        "Selected Candidate": None,
        "Selected Risk Contract": None,
        "Candidates Considered": len(candidates),
        "Rejected Candidates": rejected,
        "Trade Executed": False,
        "Paper Trade Created": False,
        "Live Order": False,
    }


# Initial paper-trading allocation; callers may supply a different amount.
DEFAULT_CAPITAL_ALLOCATION = 25000.0


def calculate_whole_lot_quantity(
    fresh_entry_price: Any,
    lot_size: Any,
    capital_allocation: Any = DEFAULT_CAPITAL_ALLOCATION,
) -> Dict[str, Any]:
    """Calculate affordable whole lots from a validated fresh entry quote.

    This is a sizing calculation only. It does not fetch quotes or execute trades.
    Brokerage, taxes and slippage are not included in the notional calculation.
    """
    from decimal import Decimal, InvalidOperation, ROUND_FLOOR

    if not _positive_finite_number(fresh_entry_price):
        return {
            "Status": "SIZING_REJECTED",
            "Reason": "Fresh entry price must be finite and positive",
            "Quantity": 0,
        }

    if isinstance(lot_size, bool) or not isinstance(lot_size, int) or lot_size <= 0:
        return {
            "Status": "SIZING_REJECTED",
            "Reason": "Exchange lot size must be a positive integer",
            "Quantity": 0,
        }

    if not _positive_finite_number(capital_allocation):
        return {
            "Status": "SIZING_REJECTED",
            "Reason": "Capital allocation must be finite and positive",
            "Quantity": 0,
        }

    try:
        price = Decimal(str(fresh_entry_price))
        allocation = Decimal(str(capital_allocation))
        one_lot_cost = price * Decimal(lot_size)
        affordable_lots = (allocation / one_lot_cost).to_integral_value(
            rounding=ROUND_FLOOR
        )
    except (InvalidOperation, ValueError, OverflowError):
        return {
            "Status": "SIZING_REJECTED",
            "Reason": "Unable to calculate a valid whole-lot quantity",
            "Quantity": 0,
        }

    quantity = int(affordable_lots) * lot_size

    if quantity < lot_size:
        return {
            "Status": "ALLOCATION_INSUFFICIENT",
            "Reason": "One whole exchange lot exceeds the approved allocation",
            "Quantity": 0,
            "Lot Size": lot_size,
            "Fresh Entry Price": float(price),
            "One Lot Cost": float(one_lot_cost),
            "Capital Allocation": float(allocation),
        }

    notional = price * Decimal(quantity)
    return {
        "Status": "SIZING_COMPLETE",
        "Quantity": quantity,
        "Whole Lots": quantity // lot_size,
        "Lot Size": lot_size,
        "Fresh Entry Price": float(price),
        "Estimated Notional": float(notional),
        "Capital Allocation": float(allocation),
        "Unused Allocation": float(allocation - notional),
        "Brokerage Taxes And Slippage Included": False,
        "Trade Executed": False,
        "Live Order": False,
    }


# New paper-entry quotes use a stricter age limit than general observations.
DEFAULT_ENTRY_QUOTE_MAX_AGE_SECONDS = 30
ENTRY_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5


def validate_fresh_entry_quote(
    quote_response: Any,
    trading_symbol: str,
    instrument_token: int,
    risk_contract: Dict[str, Any],
    lot_size: int,
    capital_allocation: Any = DEFAULT_CAPITAL_ALLOCATION,
    max_age_seconds: int = DEFAULT_ENTRY_QUOTE_MAX_AGE_SECONDS,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Validate a fresh raw Kite quote and calculate affordable whole lots.

    The caller must supply the raw response from kite.quote() for the exact
    contract. No broker request or trade execution occurs in this function.
    Naive broker timestamps are interpreted as Asia/Kolkata exchange time.
    """
    from datetime import timezone
    from zoneinfo import ZoneInfo

    ist = ZoneInfo("Asia/Kolkata")

    def rejected(status: str, reason: str) -> Dict[str, Any]:
        return {
            "Status": status,
            "Reason": reason,
            "Quantity": 0,
            "Trade Executed": False,
            "Live Order": False,
        }

    if not isinstance(trading_symbol, str) or not trading_symbol.strip():
        return rejected("ENTRY_QUOTE_REJECTED", "Trading symbol is invalid")

    if (
        isinstance(instrument_token, bool)
        or not isinstance(instrument_token, int)
        or instrument_token <= 0
    ):
        return rejected("ENTRY_QUOTE_REJECTED", "Instrument token is invalid")

    if (
        isinstance(max_age_seconds, bool)
        or not isinstance(max_age_seconds, int)
        or max_age_seconds <= 0
    ):
        return rejected("ENTRY_QUOTE_REJECTED", "Maximum quote age is invalid")

    if not isinstance(risk_contract, dict):
        return rejected("ENTRY_QUOTE_REJECTED", "Risk contract is invalid")

    if risk_contract.get("Status") != "RISK_STOP_TARGETS_COMPLETE":
        return rejected("ENTRY_QUOTE_REJECTED", "Risk contract is not complete")

    if risk_contract.get("Trading Symbol") != trading_symbol:
        return rejected("ENTRY_QUOTE_REJECTED", "Risk symbol mismatch")

    underlying = risk_contract.get("Underlying")
    if (
        not is_supported_underlying(underlying)
        or risk_contract.get("Option Type") not in ("CE", "PE")
        or _identity(risk_contract) is None
    ):
        return rejected("ENTRY_QUOTE_REJECTED", "Risk contract identity is invalid")

    exchange = expected_exchange(underlying)
    quote_key = f"{exchange}:{trading_symbol}"
    if not isinstance(quote_response, dict):
        return rejected("ENTRY_QUOTE_REJECTED", "Raw Kite quote response is invalid")

    raw_quote = quote_response.get(quote_key)
    if not isinstance(raw_quote, dict):
        return rejected("ENTRY_QUOTE_REJECTED", "Exact contract quote is missing")

    raw_token = raw_quote.get("instrument_token")
    if (
        isinstance(raw_token, bool)
        or not isinstance(raw_token, int)
        or raw_token != instrument_token
    ):
        return rejected("ENTRY_QUOTE_REJECTED", "Quote instrument token mismatch")

    fresh_price = raw_quote.get("last_price")
    if not _positive_finite_number(fresh_price):
        return rejected("ENTRY_QUOTE_REJECTED", "Quote LTP is not finite and positive")

    volume = raw_quote.get("volume")
    if (
        isinstance(volume, bool)
        or not isinstance(volume, (int, float))
        or not math.isfinite(float(volume))
        or volume <= 0
    ):
        return rejected("ENTRY_QUOTE_REJECTED", "Quote volume is invalid or unavailable")

    trade_time = raw_quote.get("last_trade_time")
    try:
        if isinstance(trade_time, str):
            trade_time = datetime.fromisoformat(
                trade_time.strip().replace("Z", "+00:00")
            )
        if not isinstance(trade_time, datetime):
            raise ValueError("Broker last_trade_time is missing or invalid")

        if trade_time.tzinfo is None or trade_time.utcoffset() is None:
            trade_time = trade_time.replace(tzinfo=ist)
        else:
            trade_time = trade_time.astimezone(ist)

        if now is None:
            observed_now = datetime.now(ist)
        elif not isinstance(now, datetime):
            raise ValueError("Injected current time is invalid")
        elif now.tzinfo is None or now.utcoffset() is None:
            observed_now = now.replace(tzinfo=ist)
        else:
            observed_now = now.astimezone(ist)

        age_seconds = (observed_now - trade_time).total_seconds()
    except (TypeError, ValueError, OverflowError):
        return rejected("ENTRY_QUOTE_REJECTED", "Broker last-trade timestamp is invalid")

    if age_seconds < -ENTRY_QUOTE_MAX_FUTURE_SKEW_SECONDS:
        return rejected("ENTRY_QUOTE_REJECTED", "Broker timestamp is too far in the future")

    if age_seconds < 0:
        age_seconds = 0

    if age_seconds > max_age_seconds:
        return rejected("ENTRY_QUOTE_STALE", "Broker quote exceeds the entry freshness limit")

    stop = risk_contract.get("Stop Price")
    target_1 = risk_contract.get("Target 1")
    if not (
        _positive_finite_number(stop)
        and _positive_finite_number(target_1)
        and float(stop) < float(fresh_price) < float(target_1)
    ):
        return rejected(
            "ENTRY_QUOTE_RISK_LEVELS_INVALID",
            "Fresh quote is not strictly between the existing stop and Target 1",
        )

    sizing = calculate_whole_lot_quantity(
        fresh_entry_price=fresh_price,
        lot_size=lot_size,
        capital_allocation=capital_allocation,
    )
    if sizing.get("Status") != "SIZING_COMPLETE":
        return {
            **sizing,
            "Trade Executed": False,
            "Live Order": False,
        }

    fresh_risk_contract = deepcopy(risk_contract)
    fresh_risk_contract["Entry Price"] = float(fresh_price)
    fresh_risk_contract["Entry Quote Last Trade Time"] = trade_time.isoformat()
    fresh_risk_contract["Entry Quote Age Seconds"] = age_seconds
    fresh_risk_contract["Entry Quote Instrument Token"] = instrument_token

    return {
        "Status": "FRESH_ENTRY_QUOTE_VALIDATED",
        "Trading Symbol": trading_symbol,
        "Instrument Token": instrument_token,
        "Fresh Entry Price": float(fresh_price),
        "Last Trade Time": trade_time.isoformat(),
        "Quote Age Seconds": age_seconds,
        "Maximum Quote Age Seconds": max_age_seconds,
        "Risk Contract": fresh_risk_contract,
        "Sizing Result": sizing,
        "Quantity": sizing["Quantity"],
        "Whole Lots": sizing["Whole Lots"],
        "Capital Allocation": sizing["Capital Allocation"],
        "Estimated Notional": sizing["Estimated Notional"],
        "Trade Executed": False,
        "Paper Trade Created": False,
        "Live Order": False,
    }


def list_automatic_paper_candidates(
    d1_authorized_b1_result: Dict[str, Any],
    risk_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Return every valid risk-matched candidate in B.1 rank order.

    This supports fresh-quote and allocation fallback without changing the
    existing single-candidate selector. Inputs are never modified.
    """
    if not isinstance(d1_authorized_b1_result, dict):
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "D1 authorization result is not a dictionary",
            "Candidates": [],
            "Rejected Candidates": [],
        }

    if not isinstance(risk_result, dict):
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "Risk result is not a dictionary",
            "Candidates": [],
            "Rejected Candidates": [],
        }

    candidates = d1_authorized_b1_result.get("Qualified Candidates")
    risk_records = risk_result.get("Results")

    if not isinstance(candidates, list) or not candidates:
        return {
            "Status": "NO_QUALIFIED_CANDIDATE",
            "Reason": "No D1-authorized B1 candidates are available",
            "Candidates": [],
            "Rejected Candidates": [],
        }

    if risk_result.get("Status") != "RISK_STOP_TARGETS_COMPLETE":
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "Overall risk assessment is not complete",
            "Candidates": [],
            "Rejected Candidates": [],
        }

    if not isinstance(risk_records, list):
        return {
            "Status": "AUTOMATIC_SELECTION_REJECTED",
            "Reason": "Risk Results is not a list",
            "Candidates": [],
            "Rejected Candidates": [],
        }

    ranked = []
    rejected = []
    seen_ranks = set()

    for candidate in candidates:
        if not isinstance(candidate, dict):
            rejected.append({"Reason": "Candidate record is not a dictionary"})
            continue

        rank = candidate.get("Selection Rank")
        if isinstance(rank, bool) or not isinstance(rank, int) or rank <= 0:
            rejected.append({
                "Trading Symbol": candidate.get("Trading Symbol"),
                "Reason": "Missing or invalid B1 Selection Rank",
            })
            continue

        if rank in seen_ranks:
            return {
                "Status": "AUTOMATIC_SELECTION_REJECTED",
                "Reason": "Duplicate B1 Selection Rank detected",
                "Candidates": [],
                "Rejected Candidates": rejected,
            }
        seen_ranks.add(rank)

        identity = _identity(candidate)
        if identity is None:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate.get("Trading Symbol"),
                "Reason": "Candidate contract identity is incomplete or invalid",
            })
            continue

        ranked.append((rank, identity, candidate))

    risk_by_identity = {}
    for risk_record in risk_records:
        identity = _identity(risk_record)
        if identity is not None:
            risk_by_identity.setdefault(identity, []).append(risk_record)

    eligible = []
    for rank, identity, candidate in sorted(ranked, key=lambda item: item[0]):
        matches = risk_by_identity.get(identity, [])

        if len(matches) == 0:
            reason = "No exact full-identity risk result"
        elif len(matches) != 1:
            reason = "Ambiguous duplicate risk results for contract"
        elif not _valid_risk_contract(matches[0]):
            reason = "Risk result incomplete or entry/stop/target relationship invalid"
        else:
            eligible.append({
                "Selection Rank": rank,
                "Candidate": deepcopy(candidate),
                "Risk Contract": deepcopy(matches[0]),
            })
            continue

        rejected.append({
            "Selection Rank": rank,
            "Trading Symbol": candidate.get("Trading Symbol"),
            "Reason": reason,
        })

    return {
        "Status": "AUTOMATIC_CANDIDATE_LIST_COMPLETE" if eligible
                  else "NO_QUALIFIED_CANDIDATE",
        "Reason": "All valid risk-matched candidates returned in B1 rank order",
        "Candidates": eligible,
        "Candidates Considered": len(candidates),
        "Rejected Candidates": rejected,
        "Trade Executed": False,
        "Paper Trade Created": False,
        "Live Order": False,
    }
