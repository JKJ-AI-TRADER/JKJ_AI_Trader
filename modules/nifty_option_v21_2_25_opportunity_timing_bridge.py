"""
JKJ AI TRADER
V21.2.25 - Opportunity Timing Bridge

Purpose:
    Determine whether a progressively observed candidate is still timely
    enough to enter the existing V21.2.16 decision pipeline.

This is a TIMING / ROUTING layer.

It does NOT:
    - make a BUY/SELL decision
    - calculate position size
    - calculate stop loss
    - calculate targets
    - create paper trades
    - place live orders
    - bypass V21.2.16
    - bypass V21.2.17
    - bypass D.1

Timing states:
    EARLY
    DEVELOPING
    ACTIONABLE
    TOO_LATE
    INVALID

Safety:
    LIVE_ORDER = False
    PAPER_TRADE = False
"""

from __future__ import annotations

from typing import Any, Dict


LIVE_ORDER = False
PAPER_TRADE = False


TIMING_STATES = {
    "EARLY",
    "DEVELOPING",
    "ACTIONABLE",
    "TOO_LATE",
    "INVALID",
}


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _latest(lifecycle_record: Dict[str, Any]) -> Dict[str, Any]:
    latest = lifecycle_record.get("Latest", {})
    return latest if isinstance(latest, dict) else {}


def _has_valid_identity(record: Dict[str, Any]) -> bool:
    required = (
        "Trading Symbol",
        "Underlying",
        "Exchange",
        "Instrument Token",
        "Expiry",
        "Strike",
        "Option Type",
    )

    for field in required:
        value = record.get(field)
        if value is None:
            return False

        if isinstance(value, str) and not value.strip():
            return False

    return True


def _is_positive_trajectory(
    movement: float | None,
    velocity: float | None,
    acceleration: float | None,
) -> bool:
    return (
        movement is not None
        and movement > 0
        and velocity is not None
        and velocity > 0
        and acceleration is not None
        and acceleration > 0
    )


def evaluate_opportunity_timing(
    watch_record: Dict[str, Any],
    lifecycle_record: Dict[str, Any],
    reevaluation_result: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """
    Evaluate whether a progressive candidate is timely enough
    for existing decision evaluation.

    This function NEVER authorizes a trade.
    """

    if not isinstance(watch_record, dict):
        return {
            "Status": "INVALID",
            "Opportunity Timing": "INVALID",
            "Timing Reason": "Watch record is not a dictionary.",
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    if not isinstance(lifecycle_record, dict):
        return {
            "Status": "INVALID",
            "Opportunity Timing": "INVALID",
            "Timing Reason": "Lifecycle record is not a dictionary.",
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    symbol = (
        watch_record.get("Trading Symbol")
        or lifecycle_record.get("Trading Symbol")
    )

    if not symbol:
        return {
            "Status": "INVALID",
            "Opportunity Timing": "INVALID",
            "Timing Reason": "Missing Trading Symbol.",
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    if not _has_valid_identity(lifecycle_record):
        return {
            "Status": "INVALID",
            "Trading Symbol": symbol,
            "Opportunity Timing": "INVALID",
            "Timing Reason": "Incomplete contract identity.",
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    latest = _latest(lifecycle_record)

    state = lifecycle_record.get("State")

    movement = _safe_float(
        latest.get("Recent Movement %")
    )
    velocity = _safe_float(
        latest.get("Latest Velocity %/sec")
    )
    acceleration = _safe_float(
        latest.get("Latest Acceleration %/sec2")
    )
    latest_price = _safe_float(
        latest.get("Latest Price")
    )
    observation_count = _safe_int(
        latest.get("Observation Count")
    )

    peak_movement = _safe_float(
        lifecycle_record.get("Peak Movement %")
    )
    current_recovery = _safe_float(
        lifecycle_record.get("Current Recovery %")
    )

    reeval_status = None

    if isinstance(reevaluation_result, dict):
        reeval_status = reevaluation_result.get(
            "Re-Evaluation Status"
        )

    progressive_state = state in {
        "PERSISTING",
        "STRENGTHENING",
        "MOMENTUM_SHIFT_UP",
    }

    positive_trajectory = _is_positive_trajectory(
        movement,
        velocity,
        acceleration,
    )

    # ---------------------------------------------------------
    # TOO LATE / EXCESSIVE EXTENSION
    # ---------------------------------------------------------
    #
    # This is deliberately based on movement relative to the
    # candidate's own lifecycle peak rather than a fixed profit
    # target.
    #
    # A candidate can therefore become TOO_LATE because it has
    # already travelled substantially and is giving back momentum.
    #

    if (
        peak_movement is not None
        and peak_movement > 0
        and movement is not None
        and movement >= peak_movement * 0.90
        and state in {
            "PEAK",
            "RETREAT",
        }
    ):
        return {
            "Status": "TIMING_COMPLETE",
            "Trading Symbol": symbol,
            "Opportunity Timing": "TOO_LATE",
            "Timing Reason": (
                "Candidate is at or near its lifecycle peak/retreat "
                "zone and should not be treated as a fresh opportunity."
            ),
            "Lifecycle State": state,
            "Latest Price": latest_price,
            "Recent Movement %": movement,
            "Latest Velocity %/sec": velocity,
            "Latest Acceleration %/sec2": acceleration,
            "Observation Count": observation_count,
            "Peak Movement %": peak_movement,
            "Current Recovery %": current_recovery,
            "Re-Evaluation Status": reeval_status,
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }


    # ---------------------------------------------------------
    # INVALID / NO USABLE TRAJECTORY
    # ---------------------------------------------------------

    if not progressive_state:
        return {
            "Status": "TIMING_COMPLETE",
            "Trading Symbol": symbol,
            "Opportunity Timing": "INVALID",
            "Timing Reason": (
                f"Lifecycle state {state!r} is not a progressive "
                "timing state."
            ),
            "Lifecycle State": state,
            "Latest Price": latest_price,
            "Recent Movement %": movement,
            "Latest Velocity %/sec": velocity,
            "Latest Acceleration %/sec2": acceleration,
            "Observation Count": observation_count,
            "Peak Movement %": peak_movement,
            "Current Recovery %": current_recovery,
            "Re-Evaluation Status": reeval_status,
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    if not positive_trajectory:
        return {
            "Status": "TIMING_COMPLETE",
            "Trading Symbol": symbol,
            "Opportunity Timing": "DEVELOPING",
            "Timing Reason": (
                "Progressive lifecycle exists, but complete positive "
                "movement/velocity/acceleration confirmation is not "
                "currently available."
            ),
            "Lifecycle State": state,
            "Latest Price": latest_price,
            "Recent Movement %": movement,
            "Latest Velocity %/sec": velocity,
            "Latest Acceleration %/sec2": acceleration,
            "Observation Count": observation_count,
            "Peak Movement %": peak_movement,
            "Current Recovery %": current_recovery,
            "Re-Evaluation Status": reeval_status,
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    # ---------------------------------------------------------
    # ACTIONABLE
    # ---------------------------------------------------------
    #
    # ACTIONABLE means:
    #
    #   The candidate is still progressively developing,
    #   its trajectory is positive, and there is a fresh
    #   re-evaluation trigger.
    #
    # It does NOT authorize a trade.
    #

    if (
        state in {"PERSISTING", "STRENGTHENING"}
        and positive_trajectory
        and reeval_status == "RE_EVALUATION_REQUIRED"
    ):
        return {
            "Status": "TIMING_COMPLETE",
            "Trading Symbol": symbol,
            "Opportunity Timing": "ACTIONABLE",
            "Timing Reason": (
                "Progressive candidate has fresh observations and "
                "materially strengthened trajectory. Route now to "
                "the existing V21.2.16 decision pipeline."
            ),
            "Lifecycle State": state,
            "Latest Price": latest_price,
            "Recent Movement %": movement,
            "Latest Velocity %/sec": velocity,
            "Latest Acceleration %/sec2": acceleration,
            "Observation Count": observation_count,
            "Peak Movement %": peak_movement,
            "Current Recovery %": current_recovery,
            "Re-Evaluation Status": reeval_status,
            "Decision Permission": False,
            "Trade Authorization": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    # ---------------------------------------------------------
    # DEVELOPING
    # ---------------------------------------------------------

    if state == "STRENGTHENING":
        timing = "DEVELOPING"
        reason = (
            "Candidate is strengthening with positive trajectory "
            "but does not yet have a current re-evaluation trigger."
        )

    elif state == "PERSISTING":
        timing = "DEVELOPING"
        reason = (
            "Candidate has persistent positive movement and momentum "
            "evidence but is not yet at a fresh actionable timing event."
        )

    else:
        timing = "EARLY"
        reason = (
            "Candidate is showing an upward lifecycle transition, "
            "but persistence is not yet sufficiently established."
        )

    return {
        "Status": "TIMING_COMPLETE",
        "Trading Symbol": symbol,
        "Opportunity Timing": timing,
        "Timing Reason": reason,
        "Lifecycle State": state,
        "Latest Price": latest_price,
        "Recent Movement %": movement,
        "Latest Velocity %/sec": velocity,
        "Latest Acceleration %/sec2": acceleration,
        "Observation Count": observation_count,
        "Peak Movement %": peak_movement,
        "Current Recovery %": current_recovery,
        "Re-Evaluation Status": reeval_status,
        "Decision Permission": False,
        "Trade Authorization": False,
        "Paper Trade": False,
        "Live Order": False,
    }


def find_actionable_opportunities(
    timing_results,
) -> list[Dict[str, Any]]:
    """
    Return only ACTIONABLE timing results.

    This is a routing filter, NOT a trade authorization filter.
    """

    if not isinstance(timing_results, list):
        return []

    return [
        result
        for result in timing_results
        if (
            isinstance(result, dict)
            and result.get("Opportunity Timing")
            == "ACTIONABLE"
            and result.get("Decision Permission") is False
            and result.get("Trade Authorization") is False
            and result.get("Paper Trade") is False
            and result.get("Live Order") is False
        )
    ]
