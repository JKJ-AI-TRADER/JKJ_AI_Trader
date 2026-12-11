"""
JKJ AI TRADER
V21.2.22-C - Evidence Reconciliation Layer

Purpose:
    Reconcile V21.2.20 candidate qualification,
    B.2 detailed market evidence, and V12.6
    classical momentum results.

Safety:
    - Reconciliation only
    - NO live orders
    - NO paper trades
    - NO BUY decisions
    - NO SELL decisions
    - NO position sizing
    - NO stop/target calculation

This module does NOT modify:
    - V21.2.19 lifecycle logic
    - V21.2.20 qualification logic
    - V12.6 momentum logic
"""

from __future__ import annotations

from datetime import date, datetime
import math
from typing import Any, Dict, List

from modules.jkj_multi_index_config import (
    expected_exchange,
    is_supported_underlying,
)


LIVE_ORDER = False
PAPER_TRADE = False

MIN_OBSERVATIONS = 4

DEVELOPING_QUALIFICATIONS = {
    "DEVELOPING_CANDIDATE",
    "STRONG_DEVELOPING_CANDIDATE",
}

POSITIVE_LIFECYCLE_STATES = {
    "PERSISTING",
    "STRENGTHENING",
}

CAUTION_LIFECYCLE_STATES = {
    "WATCHING",
    "MOMENTUM_SHIFT_UP",
    "PEAK",
    "RETREAT",
    "WEAKENING",
    "MOMENTUM_SHIFT_DOWN",
    "NEW",
    "DROPPED",
}



def _safe_float(value: Any) -> float | None:
    """Convert only finite, non-Boolean numeric evidence."""

    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    return number if math.isfinite(number) else None


def _normalise_contract_identity(record: Any):
    """Validate and normalize all seven contract identity fields."""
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
    strike_value = _safe_float(strike)
    if strike_value is None or strike_value <= 0:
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
        strike_value,
        option_type,
    ), None


def _get_observation_list(
    detailed_evidence: Dict[str, Any],
    symbol: str,
) -> List[Dict[str, Any]]:
    """Return a history only when its container and records are valid."""

    if not isinstance(detailed_evidence, dict):
        return []

    observations = detailed_evidence.get("Observations")
    if not isinstance(observations, dict):
        return []

    history = observations.get(symbol)
    if not isinstance(history, list):
        return []

    if any(not isinstance(item, dict) for item in history):
        return []

    return history


def _price_movement(
    observations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Validate and calculate movement from ordered detailed observations."""

    if not isinstance(observations, list):
        return {"Valid": False, "Reason": "Observation history is not a list."}

    if len(observations) < MIN_OBSERVATIONS:
        return {
            "Valid": False,
            "Reason": "Insufficient detailed observations.",
        }

    if any(not isinstance(item, dict) for item in observations):
        return {
            "Valid": False,
            "Reason": "Malformed detailed observation record.",
        }

    prices = []
    timestamps = []

    for item in observations:
        price = _safe_float(item.get("Current Price"))
        if price is None or price <= 0:
            return {
                "Valid": False,
                "Reason": "One or more observations have invalid option prices.",
            }

        raw_timestamp = item.get("Timestamp")
        if not isinstance(raw_timestamp, str) or not raw_timestamp.strip():
            return {
                "Valid": False,
                "Reason": "An observation timestamp is missing or invalid.",
            }

        try:
            timestamp = datetime.fromisoformat(
                raw_timestamp.strip().replace("Z", "+00:00")
            )
        except (TypeError, ValueError, OverflowError):
            return {
                "Valid": False,
                "Reason": "An observation timestamp is not valid ISO format.",
            }

        prices.append(price)
        timestamps.append(timestamp)

    awareness = [timestamp.tzinfo is not None for timestamp in timestamps]
    if any(value != awareness[0] for value in awareness):
        return {
            "Valid": False,
            "Reason": "Observation timestamps mix timezone-aware and naive values.",
        }

    if any(
        current <= previous
        for previous, current in zip(timestamps, timestamps[1:])
    ):
        return {
            "Valid": False,
            "Reason": "Observation timestamps are duplicate or out of order.",
        }

    first_price = prices[0]
    latest_price = prices[-1]
    previous_price = prices[-2]

    overall_change_pct = (
        (latest_price - first_price) / first_price
    ) * 100
    latest_change_pct = (
        (latest_price - previous_price) / previous_price
    ) * 100

    if not math.isfinite(overall_change_pct) or not math.isfinite(latest_change_pct):
        return {
            "Valid": False,
            "Reason": "Calculated price movement is not finite.",
        }

    return {
        "Valid": True,
        "First Price": first_price,
        "Latest Price": latest_price,
        "Overall Movement %": overall_change_pct,
        "Latest Movement %": latest_change_pct,
        "Prices": prices,
    }


def _extract_v12_6(
    momentum_result: Dict[str, Any],
    expected_identity: tuple,
) -> Dict[str, Any]:
    """Extract exactly one contract result from a completed V12.6 run."""

    symbol = expected_identity[0]

    if not isinstance(momentum_result, dict):
        return {"Valid": False, "Reason": "V12.6 result is not a dictionary."}

    if momentum_result.get("Status") != "UNIFIED_MOMENTUM_COMPLETE":
        return {
            "Valid": False,
            "Reason": "V12.6 momentum evaluation is not complete.",
        }

    results = momentum_result.get("Results")
    if not isinstance(results, list):
        return {"Valid": False, "Reason": "V12.6 Results is not a list."}

    matches = [
        result for result in results
        if isinstance(result, dict)
        and result.get("Trading Symbol") == symbol
    ]

    if len(matches) != 1:
        return {
            "Valid": False,
            "Reason": (
                f"Expected exactly one V12.6 result for {symbol}; "
                f"found {len(matches)}."
            ),
        }

    result = matches[0]

    actual_identity, identity_error = (
        _normalise_contract_identity(result)
    )

    if identity_error:
        return {
            "Valid": False,
            "Reason": (
                "V12.6 seven-field identity is invalid: "
                + identity_error
            ),
        }

    if actual_identity != expected_identity:
        return {
            "Valid": False,
            "Reason": (
                "V12.6 contract identity does not match "
                "the qualification identity."
            ),
        }

    momentum_sequence = result.get("Momentum Sequence")
    momentum_confirmation = result.get("Momentum Confirmation")

    if not isinstance(momentum_sequence, dict):
        return {
            "Valid": False,
            "Reason": "V12.6 momentum sequence is missing or malformed.",
        }

    if not isinstance(momentum_confirmation, dict):
        return {
            "Valid": False,
            "Reason": "V12.6 momentum confirmation is missing or malformed.",
        }

    return {
        "Valid": True,
        "Persistence": momentum_sequence.get("Persistence Status"),
        "Direction": momentum_sequence.get("Direction"),
        "Momentum Confirmation": momentum_confirmation.get(
            "Momentum Confirmation"
        ),
        "Status": result.get("Status"),
    }

def _reconcile(
    qualification: str,
    lifecycle_state: str,
    overall_movement_pct: float,
    latest_movement_pct: float,
    v12_persistence: Any,
    v12_confirmation: Any,
) -> tuple[str, str]:
    """
    Apply the V21.2.22-C reconciliation rules.

    This function produces an analytical classification only.
    """

    if qualification not in DEVELOPING_QUALIFICATIONS:
        return (
            "INSUFFICIENT_EVIDENCE",
            (
                "Candidate is not currently qualified as "
                "a developing candidate by V21.2.20."
            ),
        )

    if lifecycle_state not in POSITIVE_LIFECYCLE_STATES:
        return (
            "EVIDENCE_CONFLICT",
            (
                "Qualification indicates development, but "
                "the current lifecycle state is not "
                "PERSISTING or STRENGTHENING."
            ),
        )

    if overall_movement_pct <= 0:
        return (
            "EVIDENCE_CONFLICT",
            (
                "Detailed evidence does not show positive "
                "overall option-price development."
            ),
        )

    if latest_movement_pct < 0:
        return (
            "EVIDENCE_CONFLICT",
            (
                "Overall movement is positive, but the "
                "latest detailed observation is declining."
            ),
        )

    if (
        v12_persistence == "PERSISTENT"
        and v12_confirmation in {
            "CONFIRMED",
            "PARTIALLY_CONFIRMED",
        }
    ):
        return (
            "PERSISTENCE_SUPPORTED",
            (
                "Developing lifecycle evidence is supported "
                "by V12.6 classical persistence."
            ),
        )

    if v12_persistence == "NOT_PERSISTENT":
        return (
            "DEVELOPING_BUT_NOT_PERSISTENT",
            (
                "Detailed evidence and lifecycle indicate "
                "positive development, but V12.6 classical "
                "directional persistence is not established."
            ),
        )

    if v12_persistence is None:
        return (
            "INSUFFICIENT_EVIDENCE",
            (
                "V12.6 persistence result is unavailable."
            ),
        )

    return (
        "DEVELOPING_SUPPORTED",
        (
            "Lifecycle and detailed evidence support "
            "positive development."
        ),
    )



def reconcile_candidate(
    qualification_record: Dict[str, Any],
    detailed_evidence: Dict[str, Any],
    momentum_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Reconcile one candidate after validating all evidence boundaries."""

    def insufficient(reason, symbol=None, count=0):
        return {
            "Status": "INSUFFICIENT_EVIDENCE",
            "Trading Symbol": symbol,
            "Reconciliation": "INSUFFICIENT_EVIDENCE",
            "Reason": reason,
            "Observation Count": count,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if not isinstance(qualification_record, dict):
        return insufficient("Qualification record is not a dictionary.")

    symbol = qualification_record.get("Trading Symbol")
    if not isinstance(symbol, str) or not symbol.strip():
        return insufficient("Trading Symbol is missing or invalid.")

    if not isinstance(detailed_evidence, dict):
        return insufficient("B.2 detailed evidence is not a dictionary.", symbol)

    if detailed_evidence.get("Status") != "DETAILED_EVIDENCE_COMPLETE":
        return insufficient("B.2 detailed evidence is not complete.", symbol)

    observations = _get_observation_list(detailed_evidence, symbol)

    qualification_identity, identity_error = (
        _normalise_contract_identity(qualification_record)
    )
    if identity_error:
        return insufficient(
            "V21.2.20 contract identity is invalid: " + identity_error,
            symbol,
            len(observations),
        )

    if qualification_identity[0] != symbol:
        return insufficient(
            "V21.2.20 identity Trading Symbol does not match the candidate.",
            symbol,
            len(observations),
        )

    if not is_supported_underlying(qualification_identity[1]):
        return insufficient(
            "V21.2.20 contract identity Underlying is not an approved JKJ index.",
            symbol,
            len(observations),
        )

    expected_exchange_name = expected_exchange(qualification_identity[1])
    if qualification_identity[2] != expected_exchange_name:
        return insufficient(
            "V21.2.20 contract identity Exchange does not match the "
            "approved exchange for the underlying.",
            symbol,
            len(observations),
        )

    for observation_number, observation in enumerate(observations, start=1):
        if observation.get("Status") != "RECORDED":
            return insufficient(
                f"B.2 observation {observation_number} is not RECORDED.",
                symbol,
                len(observations),
            )

        observation_identity, observation_error = (
            _normalise_contract_identity(observation)
        )
        if observation_error:
            return insufficient(
                f"B.2 observation {observation_number} identity is invalid: "
                + observation_error,
                symbol,
                len(observations),
            )

        if observation_identity != qualification_identity:
            return insufficient(
                f"B.2 observation {observation_number} contract identity "
                "does not match V21.2.20 qualification.",
                symbol,
                len(observations),
            )

    movement = _price_movement(observations)

    if not movement.get("Valid"):
        return insufficient(
            movement.get("Reason", "Detailed observation evidence is invalid."),
            symbol,
            len(observations),
        )

    lifecycle_metrics = {
        "Recent Movement %": qualification_record.get("Recent Movement %"),
        "Latest Velocity %/sec": qualification_record.get(
            "Latest Velocity %/sec"
        ),
        "Latest Acceleration %/sec2": qualification_record.get(
            "Latest Acceleration %/sec2"
        ),
    }
    validated_metrics = {
        key: _safe_float(value)
        for key, value in lifecycle_metrics.items()
    }

    invalid_metrics = [
        key for key, value in validated_metrics.items()
        if value is None
    ]
    if invalid_metrics:
        return insufficient(
            "Invalid or missing lifecycle metrics: "
            + ", ".join(invalid_metrics),
            symbol,
            len(observations),
        )

    v12_6 = _extract_v12_6(
        momentum_result,
        qualification_identity,
    )
    if not v12_6.get("Valid"):
        return insufficient(
            v12_6.get("Reason", "V12.6 evidence is invalid."),
            symbol,
            len(observations),
        )

    qualification = qualification_record.get("Qualification")
    lifecycle_state = qualification_record.get("Lifecycle State")

    reconciliation, reason = _reconcile(
        qualification=qualification,
        lifecycle_state=lifecycle_state,
        overall_movement_pct=movement["Overall Movement %"],
        latest_movement_pct=movement["Latest Movement %"],
        v12_persistence=v12_6.get("Persistence"),
        v12_confirmation=v12_6.get("Momentum Confirmation"),
    )

    return {
        "Status": "EVIDENCE_RECONCILIATION_COMPLETE",
        "Trading Symbol": qualification_identity[0],
        "Underlying": qualification_identity[1],
        "Exchange": qualification_identity[2],
        "Instrument Token": qualification_identity[3],
        "Expiry": qualification_identity[4],
        "Strike": qualification_identity[5],
        "Option Type": qualification_identity[6],
        "Lifecycle State": lifecycle_state,
        "Qualification": qualification,
        "V12.6 Persistence": v12_6.get("Persistence"),
        "V12.6 Direction": v12_6.get("Direction"),
        "V12.6 Confirmation": v12_6.get("Momentum Confirmation"),
        "V12.6 Status": v12_6.get("Status"),
        "Observation Count": len(observations),
        "First Price": movement.get("First Price"),
        "Latest Price": movement.get("Latest Price"),
        "Overall Movement %": movement.get("Overall Movement %"),
        "Latest Movement %": movement.get("Latest Movement %"),
        "Recent Movement %": validated_metrics["Recent Movement %"],
        "Latest Velocity %/sec": validated_metrics["Latest Velocity %/sec"],
        "Latest Acceleration %/sec2": validated_metrics[
            "Latest Acceleration %/sec2"
        ],
        "Peak Movement %": qualification_record.get("Peak Movement %"),
        "Giveback From Peak %": qualification_record.get(
            "Giveback From Peak %"
        ),
        "Current Recovery %": qualification_record.get("Current Recovery %"),
        "Maximum Recovery %": qualification_record.get("Maximum Recovery %"),
        "Reconciliation": reconciliation,
        "Reason": reason,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def reconcile_candidates(
    qualification_result: Dict[str, Any],
    detailed_evidence: Dict[str, Any],
    momentum_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Reconcile qualified candidates after validating the input container."""

    invalid = {
        "Status": "INVALID_INPUT",
        "Candidates": [],
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }

    if not isinstance(qualification_result, dict):
        return {**invalid, "Reason": "Qualification result is not a dictionary."}

    if qualification_result.get("Status") != "CANDIDATE_QUALIFICATION_COMPLETE":
        return {**invalid, "Reason": "Invalid V21.2.20 qualification status."}

    qualified_candidates = qualification_result.get("Qualified Candidates")
    if not isinstance(qualified_candidates, list):
        return {**invalid, "Reason": "Qualified Candidates must be a list."}

    symbols = []
    for record in qualified_candidates:
        if not isinstance(record, dict):
            return {**invalid, "Reason": "A qualified candidate record is malformed."}
        symbol = record.get("Trading Symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            return {**invalid, "Reason": "A qualified candidate has an invalid symbol."}
        symbols.append(symbol)

    if len(symbols) != len(set(symbols)):
        return {**invalid, "Reason": "Duplicate qualified candidate symbols were supplied."}

    results = [
        reconcile_candidate(record, detailed_evidence, momentum_result)
        for record in qualified_candidates
    ]

    return {
        "Status": "EVIDENCE_RECONCILIATION_COMPLETE",
        "Candidates": results,
        "Candidate Count": len(results),
        "Reconciliation Counts": _count_reconciliations(results),
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }

def _count_reconciliations(
    results: List[Dict[str, Any]],
) -> Dict[str, int]:
    """Count reconciliation classifications."""

    counts: Dict[str, int] = {}

    for result in results:
        state = result.get(
            "Reconciliation",
            "UNKNOWN",
        )
        counts[state] = counts.get(
            state,
            0,
        ) + 1

    return counts


def print_reconciliation_summary(
    result: Dict[str, Any],
) -> None:
    """Print a human-readable reconciliation summary."""

    print()
    print("=" * 75)
    print("V21.2.22-C EVIDENCE RECONCILIATION")
    print("=" * 75)

    if not isinstance(result, dict):
        print("Invalid reconciliation result.")
        return

    print(
        f"Candidates: "
        f"{result.get('Candidate Count', 0)}"
    )

    counts = result.get(
        "Reconciliation Counts",
        {},
    )

    if isinstance(counts, dict):
        print(
            f"Reconciliation Counts: {counts}"
        )

    candidates = result.get(
        "Candidates",
        [],
    )

    for item in candidates:

        print()
        print(
            f"Trading Symbol: "
            f"{item.get('Trading Symbol')}"
        )
        print(
            f"Lifecycle State: "
            f"{item.get('Lifecycle State')}"
        )
        print(
            f"Qualification: "
            f"{item.get('Qualification')}"
        )
        print(
            f"V12.6 Persistence: "
            f"{item.get('V12.6 Persistence')}"
        )
        print(
            f"V12.6 Confirmation: "
            f"{item.get('V12.6 Confirmation')}"
        )
        print(
            f"First Price: "
            f"{item.get('First Price')}"
        )
        print(
            f"Latest Price: "
            f"{item.get('Latest Price')}"
        )
        print(
            f"Overall Movement: "
            f"{item.get('Overall Movement %')}"
        )
        print(
            f"Latest Movement: "
            f"{item.get('Latest Movement %')}"
        )
        print(
            f"Reconciliation: "
            f"{item.get('Reconciliation')}"
        )
        print(
            f"Reason: "
            f"{item.get('Reason')}"
        )

    print()
    print(
        f"Live Order: {result.get('Live Order')}"
    )
    print(
        f"Paper Trade: {result.get('Paper Trade')}"
    )


if __name__ == "__main__":

    print(
        "V21.2.22-C Evidence Reconciliation"
    )
    print(
        "Analytical reconciliation only."
    )
    print(
        "No live orders."
    )
    print(
        "No paper trades."
    )
