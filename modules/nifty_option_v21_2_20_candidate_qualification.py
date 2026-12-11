"""
JKJ AI TRADER
V21.2.20 - Candidate Qualification Bridge

Purpose:
    Translate V21.2.19 candidate lifecycle states into
    qualification states for the next JKJ analytical layer.

Safety:
    - Qualification only
    - NO live orders
    - NO paper trades
    - NO BUY decisions
    - NO SELL decisions
    - NO position sizing
    - NO stop/target calculation

Input:
    V21.2.19 Candidate Lifecycle

Output:
    Candidate qualification records suitable for the
    V21.2.16 Decision + Entry Qualification layer.

This module does NOT modify or replace the V21.2.19
observation or lifecycle logic.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any, Dict


LIVE_ORDER = False
PAPER_TRADE = False


# ---------------------------------------------------------
# Lifecycle → Qualification mapping
# ---------------------------------------------------------

LIFECYCLE_QUALIFICATION = {
    "NEW": (
        "INSUFFICIENT_OBSERVATION",
        "Insufficient observations for candidate qualification.",
    ),

    "WATCHING": (
        "WATCH_ONLY",
        "Movement is being observed but is not yet persistent.",
    ),

    "PERSISTING": (
        "DEVELOPING_CANDIDATE",
        "Positive movement is persisting with positive momentum evidence.",
    ),

    "STRENGTHENING": (
        "STRONG_DEVELOPING_CANDIDATE",
        "Movement is strengthening with positive momentum evidence.",
    ),

    "MOMENTUM_SHIFT_UP": (
        "WATCH_ONLY",
        "Movement is shifting upward but persistence is not yet confirmed.",
    ),

    "PEAK": (
        "CAUTION_PEAK",
        "Candidate is near a possible movement peak.",
    ),

    "RETREAT": (
        "CAUTION_RETREAT",
        "Candidate is giving back movement after a peak.",
    ),

    "WEAKENING": (
        "NOT_QUALIFIED",
        "Movement and momentum evidence are weakening.",
    ),

    "MOMENTUM_SHIFT_DOWN": (
        "NOT_QUALIFIED",
        "Positive movement is shifting toward negative momentum.",
    ),

    "DROPPED": (
        "NOT_QUALIFIED",
        "Candidate has dropped from the active lifecycle.",
    ),

    "IDENTITY_CONFLICT": (
        "NOT_QUALIFIED",
        "Candidate is quarantined due to conflicting contract identity.",
    ),
}


def _safe_float(value: Any) -> float | None:
    """Convert only finite, non-boolean numeric values."""

    if value is None or isinstance(value, bool):
        return None

    try:
        numeric_value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    return numeric_value if math.isfinite(numeric_value) else None


IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


def _identity_validation_reason(
    lifecycle_record: Dict[str, Any],
) -> str | None:
    """Require complete, valid broker contract identity."""

    for field in (
        "Trading Symbol",
        "Underlying",
        "Exchange",
    ):
        value = lifecycle_record.get(field)
        if not isinstance(value, str) or not value.strip():
            return f"Missing or invalid contract identity: {field}."

    token = lifecycle_record.get("Instrument Token")
    if (
        isinstance(token, bool)
        or not isinstance(token, int)
        or token <= 0
    ):
        return "Instrument Token must be a positive integer."

    expiry = lifecycle_record.get("Expiry")
    if not (
        isinstance(expiry, date)
        or (isinstance(expiry, str) and expiry.strip())
    ):
        return "Missing or invalid contract identity: Expiry."

    strike = lifecycle_record.get("Strike")
    if isinstance(strike, bool):
        return "Strike must be a positive finite number."

    try:
        strike_value = float(strike)
    except (TypeError, ValueError, OverflowError):
        return "Strike must be a positive finite number."

    if not math.isfinite(strike_value) or strike_value <= 0:
        return "Strike must be a positive finite number."

    option_type = lifecycle_record.get("Option Type")
    if option_type not in {"CE", "PE"}:
        return "Option Type must be CE or PE."

    return None


def qualify_candidate(
    lifecycle_record: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Qualify one V21.2.19 lifecycle record.

    This function does not make a BUY/SELL decision.
    """

    if not isinstance(lifecycle_record, dict):
        return {
            "Status": "INVALID_INPUT",
            "Qualification": "NOT_QUALIFIED",
            "Reason": "Lifecycle record is not a dictionary.",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    symbol = lifecycle_record.get("Trading Symbol")
    state = lifecycle_record.get("State", "NEW")

    latest = lifecycle_record.get("Latest", {})
    if not isinstance(latest, dict):
        latest = {}

    qualification, reason = LIFECYCLE_QUALIFICATION.get(
        state,
        (
            "NOT_QUALIFIED",
            f"Unknown lifecycle state: {state}.",
        ),
    )

    identity_error = _identity_validation_reason(
        lifecycle_record
    )

    if identity_error is not None:
        qualification = "NOT_QUALIFIED"
        reason = identity_error

    # Evidence gate for developing candidates.
    # PERSISTING/STRENGTHENING must have positive latest
    # movement, velocity, and acceleration evidence.
    if identity_error is None and state in {
        "PERSISTING",
        "STRENGTHENING",
    }:
        recent_movement = _safe_float(
            latest.get("Recent Movement %")
        )
        velocity = _safe_float(
            latest.get("Latest Velocity %/sec")
        )
        acceleration = _safe_float(
            latest.get("Latest Acceleration %/sec2")
        )
        session_movement = _safe_float(
            latest.get("Movement Since 9:15 %")
        )

        if not (
            recent_movement is not None
            and recent_movement > 0
            and velocity is not None
            and velocity > 0
            and acceleration is not None
            and acceleration > 0
        ):
            qualification = "NOT_QUALIFIED"
            reason = (
                "Developing lifecycle state lacks positive "
                "movement, velocity, and acceleration evidence."
            )

    return {
        "Status": "CANDIDATE_QUALIFIED",
        "Trading Symbol": symbol,
        "Underlying": lifecycle_record.get("Underlying"),
        "Exchange": lifecycle_record.get("Exchange"),
        "Instrument Token": lifecycle_record.get("Instrument Token"),
        "Expiry": lifecycle_record.get("Expiry"),
        "Strike": lifecycle_record.get("Strike"),
        "Option Type": lifecycle_record.get("Option Type"),
        "Lifecycle State": state,
        "Qualification": qualification,
        "Reason": reason,

        # Evidence from V21.2.19
        "Recent Movement %": _safe_float(
            latest.get("Recent Movement %")
        ),
        "Movement Since 9:15 %": _safe_float(
            latest.get("Movement Since 9:15 %")
        ),
        "Latest Velocity %/sec": _safe_float(
            latest.get("Latest Velocity %/sec")
        ),
        "Latest Acceleration %/sec2": _safe_float(
            latest.get("Latest Acceleration %/sec2")
        ),
        "Movement State": latest.get(
            "Movement State"
        ),
        "Latest Price": _safe_float(
            latest.get("Latest Price")
        ),
        "Observation Count": latest.get(
            "Observation Count"
        ),

        # V21.2 Movement Quality evidence
        # This is diagnostic/selection evidence only.
        # It does not override lifecycle qualification.
        "Movement Quality": latest.get(
            "Movement Quality"
        ),
        "Movement Quality Status": latest.get(
            "Movement Quality Status"
        ),
        "Movement Quality Developing Move": latest.get(
            "Movement Quality Developing Move"
        ),
        "Movement Quality Potential Reversal": latest.get(
            "Movement Quality Potential Reversal"
        ),
        "Movement Quality Latest Change %": _safe_float(
            latest.get("Movement Quality Latest Change %")
        ),
        "Movement Quality Previous Change %": _safe_float(
            latest.get("Movement Quality Previous Change %")
        ),
        "Movement Quality Pullback Ratio": _safe_float(
            latest.get("Movement Quality Pullback Ratio")
        ),

        # Lifecycle evidence
        "Peak Movement %": _safe_float(
            lifecycle_record.get("Peak Movement %")
        ),
        "Giveback From Peak %": _safe_float(
            lifecycle_record.get("Giveback From Peak %")
        ),
        "Current Recovery %": _safe_float(
            lifecycle_record.get("Current Recovery %")
        ),
        "Maximum Recovery %": _safe_float(
            lifecycle_record.get("Maximum Recovery %")
        ),

        # Safety boundary
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def qualify_candidates(
    lifecycle_store: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Qualify all contracts contained in a V21.2.19
    Candidate Lifecycle store.

    No ranking is performed.
    No trading decision is performed.
    """

    if not isinstance(lifecycle_store, dict):
        return {
            "Status": "INVALID_INPUT",
            "Candidates": {},
            "Qualified Candidates": [],
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    candidates: Dict[str, Dict[str, Any]] = {}

    for symbol, lifecycle_record in lifecycle_store.items():

        if not isinstance(lifecycle_record, dict):
            continue

        result = qualify_candidate(
            lifecycle_record
        )

        candidates[symbol] = result

    developing = [
        result
        for result in candidates.values()
        if result.get("Qualification") in {
            "DEVELOPING_CANDIDATE",
            "STRONG_DEVELOPING_CANDIDATE",
        }
    ]

    return {
        "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
        "Candidates": candidates,
        "Qualified Candidates": developing,
        "Qualified Candidate Count": len(developing),
        "Observed Candidate Count": len(candidates),
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def print_qualification_summary(
    result: Dict[str, Any],
) -> None:
    """Print a human-readable qualification summary."""

    print()
    print("=" * 70)
    print("V21.2.20 CANDIDATE QUALIFICATION")
    print("=" * 70)

    if not isinstance(result, dict):
        print("Invalid qualification result.")
        return

    print(
        f"Observed Candidates: "
        f"{result.get('Observed Candidate Count', 0)}"
    )

    print(
        f"Qualified Candidates: "
        f"{result.get('Qualified Candidate Count', 0)}"
    )

    candidates = result.get(
        "Candidates",
        {},
    )

    for symbol, item in candidates.items():

        print()
        print(f"Trading Symbol: {symbol}")
        print(
            f"Lifecycle State: "
            f"{item.get('Lifecycle State')}"
        )
        print(
            f"Qualification: "
            f"{item.get('Qualification')}"
        )
        print(
            f"Recent Movement: "
            f"{item.get('Recent Movement %')}"
        )
        print(
            f"Movement Since 9:15: "
            f"{item.get('Movement Since 9:15 %')}"
        )
        print(
            f"Velocity: "
            f"{item.get('Latest Velocity %/sec')}"
        )
        print(
            f"Acceleration: "
            f"{item.get('Latest Acceleration %/sec2')}"
        )
        print(
            f"Movement State: "
            f"{item.get('Movement State')}"
        )
        print(
            f"Peak Movement: "
            f"{item.get('Peak Movement %')}"
        )
        print(
            f"Giveback From Peak: "
            f"{item.get('Giveback From Peak %')}"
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
        "V21.2.20 Candidate Qualification"
    )
    print(
        "Qualification bridge only."
    )
    print(
        "No live orders."
    )
    print(
        "No paper trades."
    )
