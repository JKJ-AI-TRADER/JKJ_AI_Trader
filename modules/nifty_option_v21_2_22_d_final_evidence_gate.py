"""
JKJ AI Trader
V21.2.22-D — Final Evidence Gate

Purpose:
    Final observational gate after V21.2.22-C reconciliation.

Safety:
    - No live orders
    - No paper trades
    - No BUY/SELL decisions
    - No position sizing
    - No stop/target calculation

A candidate passes only when current detailed evidence agrees
with the developing lifecycle and V12.6 momentum evidence.
"""

import math
from datetime import date, datetime
from typing import Any, Dict

from modules.nifty_option_capital_policy import DEFAULT_CAPITAL_ALLOCATION

from modules.jkj_multi_index_config import (
    expected_exchange,
    is_supported_underlying,
)


LIVE_ORDER = False
PAPER_TRADE = False
MIN_OBSERVATIONS = 4

ACCEPTED_LIFECYCLE_STATES = {
    "PERSISTING",
    "STRENGTHENING",
}

ACCEPTED_QUALIFICATIONS = {
    "DEVELOPING_CANDIDATE",
    "STRONG_DEVELOPING_CANDIDATE",
}

ACCEPTED_CONFIRMATIONS = {
    "CONFIRMED",
    "PARTIALLY_CONFIRMED",
}

IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _normalise_contract_identity(candidate):
    """Validate and normalize the complete seven-field contract identity."""
    if not isinstance(candidate, dict):
        return None

    for field in ("Trading Symbol", "Underlying", "Exchange"):
        value = candidate.get(field)
        if not isinstance(value, str) or not value.strip():
            return None

    token = candidate.get("Instrument Token")
    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None

    raw_expiry = candidate.get("Expiry")
    if isinstance(raw_expiry, datetime):
        expiry = raw_expiry.date().isoformat()
    elif isinstance(raw_expiry, date):
        expiry = raw_expiry.isoformat()
    elif isinstance(raw_expiry, str):
        expiry_text = raw_expiry.strip()
        try:
            parsed_expiry = date.fromisoformat(expiry_text)
        except ValueError:
            return None
        if parsed_expiry.isoformat() != expiry_text:
            return None
        expiry = parsed_expiry.isoformat()
    else:
        return None

    strike = _number(candidate.get("Strike"))
    if strike is None or strike <= 0:
        return None

    option_type = candidate.get("Option Type")
    if not isinstance(option_type, str):
        return None
    option_type = option_type.strip().upper()
    if option_type not in {"CE", "PE"}:
        return None

    return (
        candidate["Trading Symbol"].strip(),
        candidate["Underlying"].strip().upper(),
        candidate["Exchange"].strip().upper(),
        token,
        expiry,
        strike,
        option_type,
    )


def _valid_observation_count(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value >= MIN_OBSERVATIONS
    )


def _rejected_candidate(candidate=None, reason="Invalid candidate record."):
    symbol = candidate.get("Trading Symbol") if isinstance(candidate, dict) else None
    identity_fields = {
        field: candidate.get(field)
        for field in IDENTITY_FIELDS
    } if isinstance(candidate, dict) else {}

    return {
        **identity_fields,
        "Trading Symbol": symbol,
        "Status": "FINAL_EVIDENCE_REJECTED",
        "Lifecycle": candidate.get("Lifecycle State") if isinstance(candidate, dict) else None,
        "Qualification": candidate.get("Qualification") if isinstance(candidate, dict) else None,
        "V12.6 Persistence": candidate.get("V12.6 Persistence") if isinstance(candidate, dict) else None,
        "V12.6 Direction": candidate.get("V12.6 Direction") if isinstance(candidate, dict) else None,
        "V12.6 Confirmation": candidate.get("V12.6 Confirmation") if isinstance(candidate, dict) else None,
        "Overall Movement %": None,
        "Latest Movement %": None,
        "Evidence Checks": {},
        "Failed Checks": ["Valid Candidate Record"],
        "Reason": reason,
        "Live Order": False,
        "Paper Trade": False,
    }


def evaluate_final_evidence(candidate: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate one reconciled candidate. This is an evidence gate only."""

    if not isinstance(candidate, dict):
        return _rejected_candidate(reason="Candidate record must be a dictionary.")

    symbol = candidate.get("Trading Symbol")
    identity = _normalise_contract_identity(candidate)
    identity_valid = (
        identity is not None
        and identity[0] == symbol
        and is_supported_underlying(identity[1])
        and identity[2] == expected_exchange(identity[1])
    )
    lifecycle = candidate.get("Lifecycle State")
    qualification = candidate.get("Qualification")

    persistence = candidate.get("V12.6 Persistence")
    direction = candidate.get("V12.6 Direction")
    confirmation = candidate.get("V12.6 Confirmation")

    overall_movement = _number(candidate.get("Overall Movement %"))
    latest_movement = _number(candidate.get("Latest Movement %"))

    checks = {
        "Valid Trading Symbol": isinstance(symbol, str) and bool(symbol.strip()),
        "Complete Contract Identity": identity_valid,
        "C Candidate Processing Status": candidate.get("Status") == "EVIDENCE_RECONCILIATION_COMPLETE",
        "C Reconciliation Classification": candidate.get("Reconciliation") == "PERSISTENCE_SUPPORTED",
        "Minimum Observation Count": _valid_observation_count(candidate.get("Observation Count")),
        "Candidate Live Order Disabled": candidate.get("Live Order") is False,
        "Candidate Paper Trade Disabled": candidate.get("Paper Trade") is False,
        "Lifecycle": lifecycle in ACCEPTED_LIFECYCLE_STATES,
        "Qualification": qualification in ACCEPTED_QUALIFICATIONS,
        "Positive Overall Movement": (
            overall_movement is not None and overall_movement > 0
        ),
        "Positive Latest Movement": (
            latest_movement is not None and latest_movement > 0
        ),
        "V12.6 Direction UP": direction == "UP",
        "V12.6 Persistence": persistence == "PERSISTENT",
        "V12.6 Confirmation": confirmation in ACCEPTED_CONFIRMATIONS,
    }

    failed_checks = [
        name for name, passed in checks.items()
        if not passed
    ]

    if not failed_checks:
        status = "FINAL_EVIDENCE_ACCEPTED"
        reason = (
            "Current lifecycle, detailed price movement, "
            "and V12.6 momentum evidence are aligned."
        )
    else:
        status = "FINAL_EVIDENCE_REJECTED"
        reason = "One or more required evidence conditions failed."

    verified_identity = (
        dict(zip(IDENTITY_FIELDS, identity))
        if identity is not None
        else {field: candidate.get(field) for field in IDENTITY_FIELDS}
    )

    return {
        **verified_identity,
        "Trading Symbol": symbol,
        "Status": status,
        "Lifecycle": lifecycle,
        "Qualification": qualification,
        "V12.6 Persistence": persistence,
        "V12.6 Direction": direction,
        "V12.6 Confirmation": confirmation,
        "Overall Movement %": overall_movement,
        "Latest Movement %": latest_movement,
        "Observation Count": candidate.get("Observation Count"),
        "Evidence Checks": checks,
        "Failed Checks": failed_checks,
        "Reason": reason,
        "Live Order": False,
        "Paper Trade": False,
    }


def _gate_rejected(reason):
    return {
        "Status": "FINAL_EVIDENCE_GATE_REJECTED",
        "Reason": reason,
        "Candidate Count": 0,
        "Accepted Candidate Count": 0,
        "Rejected Candidate Count": 0,
        "Accepted Candidates": [],
        "Rejected Candidates": [],
        "Live Order": False,
        "Paper Trade": False,
    }



def _evaluate_market_quality(candidate, quality_record):
    """Validate matching V21.2.26 quality and whole-lot affordability."""

    if not isinstance(quality_record, dict):
        return False, ["Market Quality Record Missing"]

    candidate_identity = _normalise_contract_identity(candidate)
    quality_identity = _normalise_contract_identity(quality_record)

    checks = {
        "Market Quality Identity Match": (
            candidate_identity is not None
            and quality_identity == candidate_identity
        ),
        "Market Quality Status": quality_record.get("Market Quality")
        in {"PRACTICALLY_SUPPORTED", "VOLUME_SUPPORTED"},
        "Capital Feasible": quality_record.get("Capital Feasible") is True,
    }

    price = _number(quality_record.get("Current Price"))
    volume = _number(quality_record.get("Volume"))
    open_interest = _number(quality_record.get("Open Interest"))
    lot_size = quality_record.get("Lot Size")
    lot_cost = _number(quality_record.get("Lot Cost"))
    allocation = _number(quality_record.get("Capital Allocation"))

    valid_lot_size = (
        isinstance(lot_size, int)
        and not isinstance(lot_size, bool)
        and lot_size > 0
    )

    checks["Positive Finite Price"] = price is not None and price > 0
    checks["Positive Volume"] = volume is not None and volume > 0
    checks["Valid Open Interest"] = (
        open_interest is not None and open_interest >= 0
    )
    checks["Positive Integer Lot Size"] = valid_lot_size
    checks["Valid Lot Cost"] = (
        lot_cost is not None
        and price is not None
        and valid_lot_size
        and math.isclose(
            lot_cost,
            price * lot_size,
            rel_tol=1e-9,
            abs_tol=0.01,
        )
    )
    checks["Capital Allocation Limit"] = (
        allocation is not None
        and allocation > 0
        and allocation <= DEFAULT_CAPITAL_ALLOCATION
    )
    checks["Whole Lot Affordable"] = (
        lot_cost is not None
        and allocation is not None
        and lot_cost <= allocation
        and lot_cost <= DEFAULT_CAPITAL_ALLOCATION
    )

    failed = [name for name, passed in checks.items() if not passed]
    return not failed, failed


def evaluate_final_evidence_gate(
    reconciliation_result: Dict[str, Any],
    market_quality_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Evaluate reconciled candidates with mandatory V21.2.26 quality."""

    if not isinstance(reconciliation_result, dict):
        return _gate_rejected("Reconciliation result must be a dictionary.")

    if reconciliation_result.get("Status") != "EVIDENCE_RECONCILIATION_COMPLETE":
        return _gate_rejected("Invalid reconciliation result status.")

    if (
        reconciliation_result.get("Live Order") is not False
        or reconciliation_result.get("Paper Trade") is not False
    ):
        return _gate_rejected("Upstream safety flags are not explicitly disabled.")

    if not isinstance(market_quality_result, dict):
        return _gate_rejected("Market-quality result is required.")

    if market_quality_result.get("Status") != "B2_MARKET_QUALITY_COMPLETE":
        return _gate_rejected("Market-quality evaluation is not complete.")

    if (
        market_quality_result.get("Live Order") is not False
        or market_quality_result.get("Paper Trade") is not False
    ):
        return _gate_rejected("Market-quality safety flags are not explicitly disabled.")

    candidates = reconciliation_result.get("Candidates")
    if not isinstance(candidates, list) or not candidates:
        return _gate_rejected("Candidates must be a non-empty list.")

    declared_count = reconciliation_result.get("Candidate Count")
    if (
        not isinstance(declared_count, int)
        or isinstance(declared_count, bool)
        or declared_count != len(candidates)
    ):
        return _gate_rejected("Candidate Count does not match the candidate list.")

    quality_records = market_quality_result.get("Candidates")
    quality_count = market_quality_result.get("Candidate Count")

    if not isinstance(quality_records, list):
        return _gate_rejected("Market-quality Candidates must be a list.")

    if (
        not isinstance(quality_count, int)
        or isinstance(quality_count, bool)
        or quality_count != len(quality_records)
    ):
        return _gate_rejected("Market-quality Candidate Count mismatch.")

    if any(not isinstance(candidate, dict) for candidate in candidates):
        return _gate_rejected("A candidate record is malformed.")

    if any(not isinstance(record, dict) for record in quality_records):
        return _gate_rejected("A market-quality record is malformed.")

    symbols = [candidate.get("Trading Symbol") for candidate in candidates]
    if any(not isinstance(symbol, str) or not symbol.strip() for symbol in symbols):
        return _gate_rejected("A candidate has an invalid Trading Symbol.")

    if len(symbols) != len(set(symbols)):
        return _gate_rejected("Duplicate candidate symbols were supplied.")

    quality_by_symbol = {}
    for record in quality_records:
        symbol = record.get("Trading Symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            return _gate_rejected("A market-quality record has an invalid Trading Symbol.")
        if symbol in quality_by_symbol:
            return _gate_rejected("Duplicate market-quality symbols were supplied.")
        quality_by_symbol[symbol] = record

    if set(quality_by_symbol) != set(symbols):
        return _gate_rejected(
            "Market-quality symbols do not exactly match reconciled candidates."
        )

    accepted = []
    rejected = []

    for candidate in candidates:
        result = evaluate_final_evidence(candidate)

        quality_record = quality_by_symbol.get(candidate.get("Trading Symbol"))
        quality_passed, quality_failed = _evaluate_market_quality(
            candidate,
            quality_record,
        )

        result["Market Quality"] = (
            quality_record.get("Market Quality")
            if isinstance(quality_record, dict)
            else None
        )
        result["Market Quality Checks"] = (
            quality_failed if quality_failed else ["ALL_PASSED"]
        )

        if not quality_passed:
            result["Failed Checks"] = (
                result.get("Failed Checks", []) + quality_failed
            )
            result["Status"] = "FINAL_EVIDENCE_REJECTED"
            result["Reason"] = (
                "Market-quality or whole-lot affordability validation failed."
            )

        if result["Status"] == "FINAL_EVIDENCE_ACCEPTED":
            accepted.append(result)
        else:
            rejected.append(result)

    return {
        "Status": "FINAL_EVIDENCE_GATE_COMPLETE",
        "Candidate Count": len(candidates),
        "Accepted Candidate Count": len(accepted),
        "Rejected Candidate Count": len(rejected),
        "Accepted Candidates": accepted,
        "Rejected Candidates": rejected,
        "Live Order": False,
        "Paper Trade": False,
    }


if __name__ == "__main__":
    print("V21.2.22-D Final Evidence Gate")
    print("Observation/evidence gate only")
    print("Live Order: False")
    print("Paper Trade: False")
