"""
JKJ AI Trader
V21.2.22-B.2 → V21.2.15 Momentum Adapter

Purpose:
    Convert validated B.2 detailed observation histories into the
    V21.2.15 UNIFIED_OBSERVATION_COMPLETE input contract.

Safety:
    - Does not capture market data.
    - Does not call a broker or market-data API.
    - Does not create observations.
    - Does not rank or qualify candidates.
    - Does not make BUY/SELL decisions.
    - Does not place orders or paper trade.
    - Rejects the complete handoff if any selected candidate is invalid.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any, Dict

from modules.jkj_multi_index_config import (
    expected_exchange,
    is_supported_underlying,
)


LIVE_ORDER = False
PAPER_TRADE = False

REQUIRED_OBSERVATIONS = 4

FULL_IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


def _rejected(reason: str, **extra: Any) -> Dict[str, Any]:
    result = {
        "Status": "REJECTED",
        "Reason": reason,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }
    result.update(extra)
    return result


def _valid_number(value: Any, *, positive: bool = False) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    if not math.isfinite(float(value)):
        return False

    if positive and float(value) <= 0:
        return False

    return True


def _parse_timestamp(value: Any):
    if not isinstance(value, str) or not value.strip():
        return None

    try:
        parsed = datetime.fromisoformat(
            value.strip().replace("Z", "+00:00")
        )
    except (TypeError, ValueError):
        return None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None

    return parsed


def _candidate_symbols(records: Any, field_name: str):
    if not isinstance(records, list):
        return None, f"{field_name} must be a list."

    symbols = []

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            return None, (
                f"{field_name} entry {index + 1} must be a dictionary."
            )

        symbol = record.get("Trading Symbol")

        if not isinstance(symbol, str) or not symbol.strip():
            return None, (
                f"{field_name} entry {index + 1} has no valid Trading Symbol."
            )

        symbols.append(symbol)

    if len(symbols) != len(set(symbols)):
        return None, f"{field_name} contains duplicate Trading Symbols."

    return set(symbols), None


def _normalise_contract_identity(record: Any):
    """Validate and normalize the complete seven-field NIFTY contract identity."""
    if not isinstance(record, dict):
        return None, "Contract identity record must be a dictionary."

    for field in ("Trading Symbol", "Underlying", "Exchange"):
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            return None, f"Missing or invalid identity field: {field}."

    token = record.get("Instrument Token")
    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None, "Instrument Token must be a positive integer."

    raw_expiry = record.get("Expiry")
    if isinstance(raw_expiry, datetime):
        expiry = raw_expiry.date().isoformat()
    elif isinstance(raw_expiry, date):
        expiry = raw_expiry.isoformat()
    elif isinstance(raw_expiry, str):
        expiry_text = raw_expiry.strip()
        try:
            parsed_expiry = date.fromisoformat(expiry_text)
        except ValueError:
            return None, "Expiry must be a valid YYYY-MM-DD date."
        if parsed_expiry.isoformat() != expiry_text:
            return None, "Expiry must use YYYY-MM-DD format."
        expiry = parsed_expiry.isoformat()
    else:
        return None, "Expiry is missing or invalid."

    strike = record.get("Strike")
    if not _valid_number(strike, positive=True):
        return None, "Strike must be a positive finite number."

    option_type = record.get("Option Type")
    if not isinstance(option_type, str):
        return None, "Option Type must be CE or PE."
    option_type = option_type.strip().upper()
    if option_type not in {"CE", "PE"}:
        return None, "Option Type must be CE or PE."

    return (
        record["Trading Symbol"].strip(),
        record["Underlying"].strip().upper(),
        record["Exchange"].strip().upper(),
        token,
        expiry,
        float(strike),
        option_type,
    ), None


def _validate_history(symbol: str, history: Any):
    if not isinstance(history, list):
        return None, f"{symbol}: observation history must be a list."

    if len(history) != REQUIRED_OBSERVATIONS:
        return None, (
            f"{symbol}: exactly {REQUIRED_OBSERVATIONS} observations "
            "are required."
        )

    copied_history = []
    expected_identity = None
    expected_full_identity = None
    previous_timestamp = None

    for index, source_record in enumerate(history):
        observation_number = index + 1

        if not isinstance(source_record, dict):
            return None, (
                f"{symbol}: observation {observation_number} "
                "must be a dictionary."
            )

        if source_record.get("Status") != "RECORDED":
            return None, (
                f"{symbol}: observation {observation_number} "
                "does not have RECORDED status."
            )

        full_identity, identity_error = _normalise_contract_identity(
            source_record
        )
        if identity_error:
            return None, (
                f"{symbol}: observation {observation_number} "
                f"has invalid contract identity: {identity_error}"
            )

        if full_identity[0] != symbol:
            return None, (
                f"{symbol}: observation {observation_number} "
                "Trading Symbol does not match its history key."
            )

        if not is_supported_underlying(full_identity[1]):
            return None, (
                f"{symbol}: observation {observation_number} "
                "Underlying is not an approved JKJ index."
            )

        expected_exchange_name = expected_exchange(full_identity[1])
        if full_identity[2] != expected_exchange_name:
            return None, (
                f"{symbol}: observation {observation_number} "
                f"Exchange must be {expected_exchange_name} for "
                f"{full_identity[1]}."
            )

        identity = (
            full_identity[0],
            full_identity[1],
            full_identity[4],
            full_identity[5],
            full_identity[6],
        )

        if expected_full_identity is None:
            expected_full_identity = full_identity
            expected_identity = identity
        elif full_identity != expected_full_identity:
            return None, (
                f"{symbol}: observation {observation_number} "
                "has an identity inconsistent with its history."
            )

        price = source_record.get("Current Price")
        if not _valid_number(price, positive=True):
            return None, (
                f"{symbol}: observation {observation_number} "
                "has an invalid Current Price."
            )

        spot_price = source_record.get("Underlying Spot Price")
        if not _valid_number(spot_price, positive=True):
            return None, (
                f"{symbol}: observation {observation_number} "
                "has an invalid Underlying Spot Price."
            )

        volume = source_record.get("Volume")
        if not _valid_number(volume) or volume < 0:
            return None, (
                f"{symbol}: observation {observation_number} "
                "has an invalid Volume."
            )

        open_interest = source_record.get("Open Interest")
        if not _valid_number(open_interest) or open_interest < 0:
            return None, (
                f"{symbol}: observation {observation_number} "
                "has invalid Open Interest."
            )

        timestamp = _parse_timestamp(
            source_record.get("Timestamp")
        )
        if timestamp is None:
            return None, (
                f"{symbol}: observation {observation_number} "
                "has an invalid or timezone-naive Timestamp."
            )

        if (
            previous_timestamp is not None
            and timestamp <= previous_timestamp
        ):
            return None, (
                f"{symbol}: observation timestamps are not "
                "strictly increasing."
            )

        previous_timestamp = timestamp

        copied_record = dict(source_record)
        copied_record["Last Price"] = float(price)

        # V21.2.15 reuses the legacy V12.4 movement analyzer,
        # which expects the underlying spot under the historical
        # field name "NIFTY Spot Price".  Preserve the real
        # underlying spot value from B.2 without changing the
        # canonical B.2 field "Underlying Spot Price".
        copied_record["NIFTY Spot Price"] = float(spot_price)

        copied_history.append(copied_record)

    return {
        # Keep the five-field key expected by the existing V12.6 bridge.
        "Identity": expected_identity,
        # Retain the complete seven-field identity for integrity checks.
        "Full Identity": expected_full_identity,
        "History": copied_history,
        "Latest Observation": copied_history[-1],
        "Latest Timestamp": previous_timestamp,
    }, None


def build_unified_observation_from_detailed_evidence(
    detailed_evidence: Dict[str, Any],
    selection_result: Dict[str, Any],
    selected_qualification: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Convert B.2 histories to the V21.2.15 momentum input contract.

    The complete handoff is rejected if any selected candidate,
    history, identity, price, token, timestamp or safety check fails.
    """

    if not isinstance(detailed_evidence, dict):
        return _rejected("B.2 detailed evidence must be a dictionary.")

    if detailed_evidence.get("Status") != (
        "DETAILED_EVIDENCE_COMPLETE"
    ):
        return _rejected(
            "B.2 status must be DETAILED_EVIDENCE_COMPLETE."
        )

    if detailed_evidence.get("Live Order") is not False:
        return _rejected("B.2 Live Order flag must be False.")

    if detailed_evidence.get("Paper Trade") is not False:
        return _rejected("B.2 Paper Trade flag must be False.")

    for field in ("Rejected Observations", "Rejected Candidates"):
        value = detailed_evidence.get(field)
        if not isinstance(value, list):
            return _rejected(f"B.2 {field} must be a list.")
        if value:
            return _rejected(
                f"B.2 contains rejected entries in {field}.",
                **{field: value},
            )

    if not isinstance(selection_result, dict):
        return _rejected("B.1 selection result must be a dictionary.")

    if selection_result.get("Status") != (
        "CANDIDATE_SELECTION_COMPLETE"
    ):
        return _rejected(
            "B.1 selection status must be CANDIDATE_SELECTION_COMPLETE."
        )

    if selection_result.get("Live Order") is not False:
        return _rejected("B.1 Live Order flag must be False.")

    if selection_result.get("Paper Trade") is not False:
        return _rejected("B.1 Paper Trade flag must be False.")

    if selection_result.get("Selection Applied") is not True:
        return _rejected("B.1 Selection Applied flag must be True.")

    selected_records = selection_result.get("Selected Candidates")
    selected_symbols, error = _candidate_symbols(
        selected_records,
        "B.1 Selected Candidates",
    )
    if error:
        return _rejected(error)

    if not selected_symbols:
        return _rejected("B.1 selected candidate list is empty.")

    if not isinstance(selected_qualification, dict):
        return _rejected(
            "Selected qualification result must be a dictionary."
        )

    if selected_qualification.get("Status") != (
        "CANDIDATE_QUALIFICATION_COMPLETE"
    ):
        return _rejected(
            "Selected qualification status is invalid."
        )

    if selected_qualification.get("Live Order") is not False:
        return _rejected(
            "Selected qualification Live Order flag must be False."
        )

    if selected_qualification.get("Paper Trade") is not False:
        return _rejected(
            "Selected qualification Paper Trade flag must be False."
        )

    rejected_count = selected_qualification.get(
        "Rejected Selected Candidate Count"
    )
    accepted_count = selected_qualification.get(
        "Accepted Selected Candidate Count"
    )

    if (
        isinstance(rejected_count, bool)
        or not isinstance(rejected_count, int)
        or rejected_count < 0
    ):
        return _rejected(
            "Rejected Selected Candidate Count must be a non-negative integer."
        )

    if rejected_count != 0:
        return _rejected(
            "Selected qualification reports rejected selections."
        )

    if (
        isinstance(accepted_count, bool)
        or not isinstance(accepted_count, int)
        or accepted_count < 0
    ):
        return _rejected(
            "Accepted Selected Candidate Count must be a non-negative integer."
        )

    qualified_records = selected_qualification.get(
        "Qualified Candidates"
    )
    qualified_symbols, error = _candidate_symbols(
        qualified_records,
        "Selected Qualified Candidates",
    )
    if error:
        return _rejected(error)

    if not qualified_symbols:
        return _rejected("Selected qualified candidate list is empty.")

    if selected_symbols != qualified_symbols:
        return _rejected(
            "B.1 selected symbols do not exactly match "
            "selected qualification symbols.",
            **{
                "Selected Symbols": sorted(selected_symbols),
                "Qualified Symbols": sorted(qualified_symbols),
            },
        )

    if accepted_count != len(qualified_symbols):
        return _rejected(
            "Selected qualification accepted count does not match "
            "its qualified candidate list."
        )

    selected_records_by_symbol = {
        record["Trading Symbol"]: record for record in selected_records
    }
    qualified_records_by_symbol = {
        record["Trading Symbol"]: record for record in qualified_records
    }

    observations = detailed_evidence.get("Observations")
    if not isinstance(observations, dict):
        return _rejected("B.2 Observations must be a dictionary.")

    observation_symbols = set(observations)
    if observation_symbols != selected_symbols:
        return _rejected(
            "B.2 history symbols do not exactly match selected symbols.",
            **{
                "Selected Symbols": sorted(selected_symbols),
                "Observation Symbols": sorted(
                    str(symbol) for symbol in observation_symbols
                ),
            },
        )

    candidate_count = detailed_evidence.get("Candidate Count")
    if (
        isinstance(candidate_count, bool)
        or not isinstance(candidate_count, int)
        or candidate_count != len(selected_symbols)
    ):
        return _rejected(
            "B.2 Candidate Count must match the selected candidate count."
        )

    declared_count = detailed_evidence.get("Observation Count")
    if (
        isinstance(declared_count, bool)
        or not isinstance(declared_count, int)
        or declared_count != REQUIRED_OBSERVATIONS
    ):
        return _rejected(
            f"B.2 Observation Count must be exactly "
            f"{REQUIRED_OBSERVATIONS}."
        )

    observations_by_contract = {}
    latest_observations = {}
    latest_timestamps = []

    for symbol in sorted(selected_symbols):
        validated, error = _validate_history(
            symbol,
            observations[symbol],
        )
        if error:
            return _rejected(error)

        identity = validated["Identity"]
        full_identity = validated["Full Identity"]

        for source_name, source_record in (
            ("B.1 selected candidate", selected_records_by_symbol[symbol]),
            ("V21.2.20 qualified candidate", qualified_records_by_symbol[symbol]),
        ):
            source_identity, identity_error = _normalise_contract_identity(
                source_record
            )
            if identity_error:
                return _rejected(
                    f"{symbol}: {source_name} identity is invalid: "
                    f"{identity_error}"
                )
            if source_identity != full_identity:
                return _rejected(
                    f"{symbol}: {source_name} identity does not match "
                    "the B.2 recorded contract identity."
                )

        if identity in observations_by_contract:
            return _rejected(
                "Duplicate contract identity detected.",
                Trading_Symbol=symbol,
            )

        observations_by_contract[identity] = validated["History"]
        latest_observations[identity] = (
            validated["Latest Observation"]
        )
        latest_timestamps.append(validated["Latest Timestamp"])

    if len(observations_by_contract) != len(selected_symbols):
        return _rejected(
            "Converted contract count does not match selected symbols."
        )

    return {
        "Status": "UNIFIED_OBSERVATION_COMPLETE",
        "Observation Count": REQUIRED_OBSERVATIONS,
        "Movement Intervals": REQUIRED_OBSERVATIONS - 1,
        "Interval Seconds": None,
        "Contract Count": len(observations_by_contract),
        "Observation Cycles": [],
        "Observations By Contract": observations_by_contract,
        "Latest Observations": latest_observations,
        "Session Timestamp": max(latest_timestamps).isoformat(
            timespec="seconds"
        ),
        "Qualified Candidate Count": len(qualified_symbols),
        "Rejected Candidate Count": 0,
        "Rejected Candidates": [],
        "Source": (
            "V21.2.22-B.2 Detailed Evidence "
            "+ V21.2.22-B.1 Selected Qualification"
        ),
        "New Market Observations": False,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }
