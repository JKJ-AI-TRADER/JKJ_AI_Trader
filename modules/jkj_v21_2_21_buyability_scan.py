"""
JKJ AI Trader — V21.2.21 Read-Only Buyability Scan

Evaluates every D.1-authorized, risk-qualified NIFTY option candidate
against the current Zerodha NFO instrument master and fresh quotes.

Safety:
    - No Trade ID registration
    - No paper-trade handoff
    - No live orders
    - No paper trades
"""

from typing import Any, Dict, List

from modules.jkj_multi_index_config import (
    expected_exchange,
    is_supported_underlying,
)
from modules.nifty_option_contract_identity import (
    normalise_contract_identity,
)
from modules.nifty_option_v21_2_21_automatic_paper_selector import (
    DEFAULT_CAPITAL_ALLOCATION,
    list_automatic_paper_candidates,
    validate_fresh_entry_quote,
)


LIVE_ORDER = False
PAPER_TRADE = False


def _master_identity(instrument: Dict[str, Any]):
    """Convert a Zerodha NFO instrument into the shared identity format."""
    record = {
        "Trading Symbol": instrument.get("tradingsymbol"),
        "Underlying": instrument.get("name"),
        "Exchange": instrument.get("exchange"),
        "Instrument Token": instrument.get("instrument_token"),
        "Expiry": instrument.get("expiry"),
        "Strike": instrument.get("strike"),
        "Option Type": instrument.get("instrument_type"),
    }
    return normalise_contract_identity(record)


def scan_buyability(
    d1_authorized_b1_result: Dict[str, Any],
    risk_result: Dict[str, Any],
    kite,
    capital_allocation: float = DEFAULT_CAPITAL_ALLOCATION,
    max_age_seconds: int = 15,
) -> Dict[str, Any]:
    """Count currently buyable candidates without creating trades."""

    if kite is None:
        return {
            "Status": "BUYABILITY_SCAN_REJECTED",
            "Reason": "Kite session is required",
            "Live Order": False,
            "Paper Trade": False,
        }

    candidate_list = list_automatic_paper_candidates(
        d1_authorized_b1_result,
        risk_result,
    )

    if not isinstance(candidate_list, dict):
        return {
            "Status": "BUYABILITY_SCAN_REJECTED",
            "Reason": "Candidate-list result is invalid",
            "Live Order": False,
            "Paper Trade": False,
        }

    candidates = candidate_list.get("Candidates")

    if (
        candidate_list.get("Status") != "AUTOMATIC_CANDIDATE_LIST_COMPLETE"
        or not isinstance(candidates, list)
    ):
        return {
            "Status": "NO_BUYABLE_CANDIDATE",
            "Reason": candidate_list.get(
                "Reason",
                "No risk-qualified candidates available",
            ),
            "Candidates Considered": 0,
            "Buyable Candidate Count": 0,
            "Buyable Candidates": [],
            "Rejected Candidates": candidate_list.get(
                "Rejected Candidates", []
            ),
            "Trade Executed": False,
            "Paper Trade Created": False,
            "Live Order": False,
            "Paper Trade": False,
        }

    buyable: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    required_exchanges = set()

    for item in candidates:
        if not isinstance(item, dict):
            continue

        candidate = item.get("Candidate")
        risk_contract = item.get("Risk Contract")

        if not isinstance(candidate, dict) or not isinstance(
            risk_contract, dict
        ):
            continue

        candidate_identity, candidate_error = (
            normalise_contract_identity(candidate)
        )
        risk_identity, risk_error = (
            normalise_contract_identity(risk_contract)
        )

        if (
            candidate_error
            or risk_error
            or candidate_identity != risk_identity
        ):
            continue

        underlying = candidate_identity[1]
        exchange = expected_exchange(underlying)

        if not is_supported_underlying(underlying) or exchange is None:
            continue

        if candidate_identity[2] != exchange:
            continue

        required_exchanges.add(exchange)

    instruments_by_exchange = {}

    for exchange in sorted(required_exchanges):
        try:
            exchange_instruments = kite.instruments(exchange)
        except Exception as exc:
            return {
                "Status": "BUYABILITY_SCAN_INSTRUMENT_MASTER_FAILED",
                "Reason": (
                    f"{exchange} instrument master failed: "
                    f"{type(exc).__name__}: {exc}"
                ),
                "Live Order": False,
                "Paper Trade": False,
            }

        if not isinstance(exchange_instruments, list):
            return {
                "Status": "BUYABILITY_SCAN_INSTRUMENT_MASTER_INVALID",
                "Reason": (
                    f"{exchange} instrument master is not a list"
                ),
                "Live Order": False,
                "Paper Trade": False,
            }

        instruments_by_exchange[exchange] = exchange_instruments

    for item in candidates:
        if not isinstance(item, dict):
            rejected.append({"Reason": "Candidate wrapper is invalid"})
            continue

        rank = item.get("Selection Rank")
        candidate = item.get("Candidate")
        risk_contract = item.get("Risk Contract")

        if not isinstance(candidate, dict) or not isinstance(
            risk_contract, dict
        ):
            rejected.append({
                "Selection Rank": rank,
                "Reason": "Candidate or risk contract is invalid",
            })
            continue

        candidate_identity, candidate_error = (
            normalise_contract_identity(candidate)
        )
        risk_identity, risk_error = (
            normalise_contract_identity(risk_contract)
        )

        if candidate_error or risk_error:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate.get("Trading Symbol"),
                "Reason": (
                    candidate_error or risk_error
                    or "Invalid seven-field identity"
                ),
            })
            continue

        if candidate_identity != risk_identity:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate.get("Trading Symbol"),
                "Reason": "Candidate and risk seven-field identities differ",
            })
            continue

        underlying = candidate_identity[1]
        exchange = expected_exchange(underlying)

        if (
            not is_supported_underlying(underlying)
            or exchange is None
            or candidate_identity[2] != exchange
        ):
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": candidate.get("Trading Symbol"),
                "Reason": (
                    "Contract underlying or exchange is not an approved "
                    "JKJ multi-index identity"
                ),
            })
            continue

        trading_symbol = candidate.get("Trading Symbol")
        instrument_token = risk_contract.get("Instrument Token")
        instruments = instruments_by_exchange.get(exchange, [])

        matches = [
            instrument
            for instrument in instruments
            if (
                isinstance(instrument, dict)
                and instrument.get("tradingsymbol") == trading_symbol
            )
        ]

        if len(matches) != 1:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": trading_symbol,
                "Reason": (
                    "Current contract is missing or not unique in the "
                    "approved exchange instrument master"
                ),
            })
            continue

        current = matches[0]
        master_identity, master_error = _master_identity(current)

        if master_error or master_identity != candidate_identity:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": trading_symbol,
                "Reason": (
                    "Current NFO instrument does not match the "
                    "seven-field candidate identity"
                ),
                "Identity Error": master_error,
            })
            continue

        lot_size = current.get("lot_size")

        if (
            isinstance(lot_size, bool)
            or not isinstance(lot_size, int)
            or lot_size <= 0
        ):
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": trading_symbol,
                "Reason": "Current Zerodha lot size is invalid",
            })
            continue

        try:
            quote = kite.quote([f"{exchange}:{trading_symbol}"])
        except Exception as exc:
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": trading_symbol,
                "Reason": (
                    f"Fresh quote failed: {type(exc).__name__}: {exc}"
                ),
            })
            continue

        validated = validate_fresh_entry_quote(
            quote_response=quote,
            trading_symbol=trading_symbol,
            instrument_token=instrument_token,
            risk_contract=risk_contract,
            lot_size=lot_size,
            capital_allocation=capital_allocation,
            max_age_seconds=max_age_seconds,
        )

        if validated.get("Status") != "FRESH_ENTRY_QUOTE_VALIDATED":
            rejected.append({
                "Selection Rank": rank,
                "Trading Symbol": trading_symbol,
                "Reason": validated.get(
                    "Reason",
                    validated.get("Status", "Buyability validation failed"),
                ),
                "Validation Status": validated.get("Status"),
            })
            continue

        sizing = validated.get("Sizing Result")
        if not isinstance(sizing, dict):
            sizing = {}

        buyable.append({
            "Selection Rank": rank,
            "Trading Symbol": trading_symbol,
            "Option Type": risk_contract.get("Option Type"),
            "Instrument Token": instrument_token,
            "Fresh Entry Price": validated.get("Fresh Entry Price"),
            "Quote Age Seconds": validated.get("Quote Age Seconds"),
            "Lot Size": sizing.get("Lot Size", lot_size),
            "Whole Lots": validated.get("Whole Lots"),
            "Quantity": validated.get("Quantity"),
            "Estimated Notional": validated.get("Estimated Notional"),
            "Unused Allocation": sizing.get("Unused Allocation"),
            "Live Order": False,
            "Paper Trade Created": False,
        })

    return {
        "Status": (
            "BUYABLE_CANDIDATES_FOUND"
            if buyable
            else "NO_BUYABLE_CANDIDATE"
        ),
        "Capital Allocation": capital_allocation,
        "Quote Max Age Seconds": max_age_seconds,
        "Candidates Considered": len(candidates),
        "Buyable Candidate Count": len(buyable),
        "Buyable Candidates": buyable,
        "Rejected Candidate Count": len(rejected),
        "Rejected Candidates": rejected,
        "Trade Executed": False,
        "Paper Trade Created": False,
        "Live Order": False,
        "Paper Trade": False,
    }
