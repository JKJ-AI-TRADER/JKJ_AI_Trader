"""
JKJ AI Trader
V21.2.20 → V21.2.16 Observation Adapter

Purpose:
    Convert the existing V21.2.19 persistent observation store,
    restricted to V21.2.20 qualified candidates, into the
    V21.2.15-compatible UNIFIED_OBSERVATION_COMPLETE structure.

Important:
    - Does NOT capture market data.
    - Does NOT create observations.
    - Does NOT rank candidates.
    - Does NOT place orders.
    - Does NOT paper trade.
    - Preserves the original observation history.

Architecture:

    V21.2.19 Observation Store
              +
    V21.2.20 Qualified Candidates
              ↓
       This Adapter
              ↓
    UNIFIED_OBSERVATION_COMPLETE
              ↓
         V21.2.16
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict


LIVE_ORDER = False
PAPER_TRADE = False


IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


def _normalise_contract_identity(record):
    """Validate and normalise a complete broker contract identity."""

    if not isinstance(record, dict):
        return None, "Contract identity record must be a dictionary."

    for field in ("Trading Symbol", "Underlying", "Exchange"):
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            return None, f"Missing or invalid identity field: {field}."

    token = record.get("Instrument Token")
    if (
        isinstance(token, bool)
        or not isinstance(token, int)
        or token <= 0
    ):
        return None, "Instrument Token must be a positive integer."

    expiry_value = record.get("Expiry")
    if isinstance(expiry_value, str):
        expiry = expiry_value.strip()
    elif hasattr(expiry_value, "isoformat"):
        expiry = expiry_value.isoformat()
    else:
        expiry = ""

    if not expiry:
        return None, "Missing or invalid identity field: Expiry."

    strike = record.get("Strike")
    if isinstance(strike, bool) or not isinstance(strike, (int, float)):
        return None, "Strike must be a positive finite number."

    strike_value = float(strike)
    if not math.isfinite(strike_value) or strike_value <= 0:
        return None, "Strike must be a positive finite number."

    option_type = record.get("Option Type")
    if option_type not in {"CE", "PE"}:
        return None, "Option Type must be CE or PE."

    return (
        record["Trading Symbol"].strip(),
        record["Underlying"].strip(),
        record["Exchange"].strip(),
        token,
        expiry,
        strike_value,
        option_type,
    ), None


def _identity_from_observations(observations):
    """Build the complete identity from actual observation data."""

    if not isinstance(observations, list) or not observations:
        return None

    identity, error = _normalise_contract_identity(observations[0])
    return identity


def _history_identity_error(observations, expected_identity):
    """Reject missing or inconsistent identity in any observation."""

    for index, observation in enumerate(observations):
        actual_identity, error = _normalise_contract_identity(
            observation
        )

        if error is not None:
            return f"Observation {index + 1}: {error}"

        if actual_identity != expected_identity:
            return (
                f"Observation {index + 1} has a contract identity "
                "inconsistent with the first observation."
            )

    return None


def _legacy_contract_key(identity):
    """
    Preserve the existing five-element downstream key structure.
    Exchange and token are still validated, but do not alter the
    V21.2.15/V21.2.16 key interface.
    """
    return (
        identity[0],
        identity[1],
        identity[4],
        identity[5],
        identity[6],
    )


def build_unified_observation_from_qualified_candidates(
    observation_store: Dict[str, list],
    qualification_result: Dict[str, Any],
):
    """
    Build a V21.2.15-compatible unified observation result.

    Only V21.2.20 qualified candidates are included.

    The original observation dictionaries are preserved.
    """

    if not isinstance(observation_store, dict):
        return {
            "Status": "REJECTED",
            "Reason": "Observation Store must be a dictionary.",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if not isinstance(qualification_result, dict):
        return {
            "Status": "REJECTED",
            "Reason": "Qualification result must be a dictionary.",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if qualification_result.get("Status") != (
        "CANDIDATE_QUALIFICATION_COMPLETE"
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Qualification result must be "
                "CANDIDATE_QUALIFICATION_COMPLETE."
            ),
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    qualified_candidates = qualification_result.get(
        "Qualified Candidates"
    )

    if not isinstance(qualified_candidates, list):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Qualified Candidates must be a list."
            ),
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    observations_by_contract = {}
    latest_observations = {}

    rejected_candidates = []

    for candidate in qualified_candidates:

        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if not symbol:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": "Qualified candidate has no Trading Symbol.",
            })
            continue

        observations = observation_store.get(symbol)

        if not isinstance(observations, list) or not observations:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": (
                    "No observation history found in "
                    "V21.2.19 Observation Store."
                ),
            })
            continue

        identity = _identity_from_observations(
            observations
        )

        if identity is None:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": (
                    "Unable to construct V21.2.15 "
                    "contract identity from observations."
                ),
            })
            continue

        history_error = _history_identity_error(
            observations,
            identity,
        )
        if history_error is not None:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": history_error,
            })
            continue

        candidate_identity, candidate_error = (
            _normalise_contract_identity(candidate)
        )

        if candidate_error is not None:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": (
                    "Qualified candidate identity is invalid: "
                    + candidate_error
                ),
            })
            continue

        if candidate_identity != identity:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": (
                    "Qualified candidate contract identity does not "
                    "match its V21.2.19 observation history."
                ),
            })
            continue

        contract_key = _legacy_contract_key(identity)

        if contract_key in observations_by_contract:
            duplicate_rejection = {
                "Trading Symbol": symbol,
                "Reason": (
                    "Duplicate contract identity detected; "
                    "the complete adapter result was rejected."
                ),
            }
            rejected_candidates.append(duplicate_rejection)

            return {
                "Status": "REJECTED",
                "Reason": (
                    "Duplicate contract identity detected. "
                    "The complete adapter result cannot be trusted."
                ),
                "Qualified Candidate Count": len(
                    qualified_candidates
                ),
                "Rejected Candidate Count": len(
                    rejected_candidates
                ),
                "Rejected Candidates": rejected_candidates,
                "Live Order": LIVE_ORDER,
                "Paper Trade": PAPER_TRADE,
            }

        observations_by_contract[contract_key] = list(
            observations
        )

        latest_observations[contract_key] = observations[-1]

    if not observations_by_contract:
        return {
            "Status": "REJECTED",
            "Reason": (
                "No qualified candidates contained "
                "usable observation history."
            ),
            "Qualified Candidate Count": len(
                qualified_candidates
            ),
            "Rejected Candidate Count": len(
                rejected_candidates
            ),
            "Rejected Candidates": rejected_candidates,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    observation_counts = {
        len(history)
        for history in observations_by_contract.values()
    }

    if len(observation_counts) != 1:
        return {
            "Status": "REJECTED",
            "Reason": (
                "Qualified candidates do not have "
                "a consistent observation count."
            ),
            "Observation Counts": sorted(
                observation_counts
            ),
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    observation_count = next(
        iter(observation_counts)
    )

    if observation_count < 4:
        return {
            "Status": "REJECTED",
            "Reason": (
                "At least 4 observations are required "
                "for V21.2.16/V12.6 processing."
            ),
            "Observation Count": observation_count,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    return {
        "Status": "UNIFIED_OBSERVATION_COMPLETE",

        "Observation Count": observation_count,
        "Movement Intervals": observation_count - 1,

        "Interval Seconds": None,

        "Contract Count": len(
            observations_by_contract
        ),

        "Observation Cycles": [],

        "Observations By Contract": (
            observations_by_contract
        ),

        "Latest Observations": (
            latest_observations
        ),

        "Session Timestamp": (
            datetime.now().astimezone().isoformat(
                timespec="seconds"
            )
        ),

        "Qualified Candidate Count": len(
            qualified_candidates
        ),

        "Rejected Candidate Count": len(
            rejected_candidates
        ),

        "Rejected Candidates": rejected_candidates,

        "Source": (
            "V21.2.19 Persistent Observation Store "
            "+ V21.2.20 Candidate Qualification"
        ),

        "New Market Observations": False,

        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }
