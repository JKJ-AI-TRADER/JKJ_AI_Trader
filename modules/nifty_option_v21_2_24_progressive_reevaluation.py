"""
JKJ AI Trader V21.2.24
Progressive Candidate Re-evaluation

Observation/evidence layer only.

Purpose:
- Detect whether a previously preserved Progressive Watch candidate
  has acquired new evidence since its last evaluation.
- Identify candidates whose trajectory has materially strengthened.
- Do NOT authorize trades.
- Do NOT create paper trades.
- Do NOT create live orders.
- Do NOT bypass B.2/B.3/C/D.1.

Safety:
    LIVE_ORDER = False
    PAPER_TRADE = False
"""

from __future__ import annotations

from typing import Any, Dict, List


LIVE_ORDER = False
PAPER_TRADE = False


RE_EVALUATION_STATES = {
    "PERSISTING",
    "STRENGTHENING",
    "MOMENTUM_SHIFT_UP",
}


def create_progressive_reevaluation_store() -> Dict[str, Any]:
    return {}


def _safe_number(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _latest_observation_count(lifecycle_record: Dict[str, Any]) -> int:
    latest = lifecycle_record.get("Latest", {})
    if not isinstance(latest, dict):
        return 0

    try:
        return int(latest.get("Observation Count") or 0)
    except (TypeError, ValueError):
        return 0


def _latest_state(lifecycle_record: Dict[str, Any]) -> str | None:
    state = lifecycle_record.get("State")

    if isinstance(state, str):
        return state

    return None


def _latest_movement(lifecycle_record: Dict[str, Any]) -> float | None:
    latest = lifecycle_record.get("Latest", {})
    if not isinstance(latest, dict):
        return None

    return _safe_number(latest.get("Recent Movement %"))


def _latest_velocity(lifecycle_record: Dict[str, Any]) -> float | None:
    latest = lifecycle_record.get("Latest", {})
    if not isinstance(latest, dict):
        return None

    return _safe_number(latest.get("Latest Velocity %/sec"))


def _latest_acceleration(lifecycle_record: Dict[str, Any]) -> float | None:
    latest = lifecycle_record.get("Latest", {})
    if not isinstance(latest, dict):
        return None

    return _safe_number(latest.get("Latest Acceleration %/sec2"))


def _has_new_observations(
    watch_record: Dict[str, Any],
    lifecycle_record: Dict[str, Any],
) -> bool:
    previous_count = int(
        watch_record.get("Last Evaluated Observation Count") or 0
    )

    current_count = _latest_observation_count(lifecycle_record)

    return current_count > previous_count


def _trajectory_strengthened(
    watch_record: Dict[str, Any],
    lifecycle_record: Dict[str, Any],
) -> bool:
    movement = _latest_movement(lifecycle_record)
    velocity = _latest_velocity(lifecycle_record)
    acceleration = _latest_acceleration(lifecycle_record)

    previous_movement = _safe_number(
        watch_record.get("Last Evaluated Movement %")
    )
    previous_velocity = _safe_number(
        watch_record.get("Last Evaluated Velocity %/sec")
    )
    previous_acceleration = _safe_number(
        watch_record.get("Last Evaluated Acceleration %/sec2")
    )

    state = _latest_state(lifecycle_record)

    # State transition into a progressive lifecycle state is sufficient
    # supporting evidence when new observations are available.
    if state in RE_EVALUATION_STATES:
        if previous_movement is None and movement is not None:
            return True

        if (
            movement is not None
            and previous_movement is not None
            and movement > previous_movement
        ):
            return True

        if (
            velocity is not None
            and previous_velocity is not None
            and velocity > previous_velocity
        ):
            return True

        if (
            acceleration is not None
            and previous_acceleration is not None
            and acceleration > previous_acceleration
        ):
            return True

    return False


def evaluate_progressive_candidate(
    watch_record: Dict[str, Any],
    lifecycle_record: Dict[str, Any],
) -> Dict[str, Any]:
    symbol = (
        watch_record.get("Trading Symbol")
        or lifecycle_record.get("Trading Symbol")
        or lifecycle_record.get("Symbol")
    )

    state = _latest_state(lifecycle_record)
    current_count = _latest_observation_count(lifecycle_record)
    previous_count = int(
        watch_record.get("Last Evaluated Observation Count") or 0
    )

    new_observations = _has_new_observations(
        watch_record,
        lifecycle_record,
    )

    strengthened = _trajectory_strengthened(
        watch_record,
        lifecycle_record,
    )

    if new_observations and strengthened:
        status = "RE_EVALUATION_REQUIRED"
        reason = "NEW_AND_STRENGTHENED_EVIDENCE"

    elif new_observations:
        status = "NEW_EVIDENCE_AVAILABLE"
        reason = "NEW_OBSERVATIONS_REQUIRE_REVIEW"

    else:
        status = "NO_RE_EVALUATION"
        reason = "NO_NEW_OBSERVATION_EVIDENCE"

    return {
        "Trading Symbol": symbol,
        "Re-Evaluation Status": status,
        "Reason": reason,
        "Lifecycle State": state,
        "Previous Observation Count": previous_count,
        "Current Observation Count": current_count,
        "New Observations": new_observations,
        "Trajectory Strengthened": strengthened,
        "Latest Movement %": _latest_movement(lifecycle_record),
        "Latest Velocity %/sec": _latest_velocity(lifecycle_record),
        "Latest Acceleration %/sec2": _latest_acceleration(
            lifecycle_record
        ),
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }


def find_candidates_for_reevaluation(
    progressive_watch_store: Dict[str, Any],
    lifecycle_store: Dict[str, Any],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []

    if not isinstance(progressive_watch_store, dict):
        return results

    if not isinstance(lifecycle_store, dict):
        return results

    for symbol, watch_record in progressive_watch_store.items():
        if not isinstance(watch_record, dict):
            continue

        lifecycle_record = lifecycle_store.get(symbol)

        if not isinstance(lifecycle_record, dict):
            continue

        evaluation = evaluate_progressive_candidate(
            watch_record,
            lifecycle_record,
        )

        # Only materially strengthened candidates are eligible
        # for re-evaluation through the existing evidence path.
        #
        # NEW_EVIDENCE_AVAILABLE is intentionally NOT returned here.
        # A new observation alone must not repeatedly reopen a
        # Progressive Watch candidate.
        if evaluation["Re-Evaluation Status"] == (
            "RE_EVALUATION_REQUIRED"
        ):
            results.append(evaluation)

    return results


def mark_evaluated(
    progressive_watch_store: Dict[str, Any],
    lifecycle_store: Dict[str, Any],
    symbol: str,
) -> Dict[str, Any]:
    watch_record = progressive_watch_store.get(symbol)

    lifecycle_record = lifecycle_store.get(symbol)

    if not isinstance(watch_record, dict):
        raise KeyError(f"Progressive watch candidate not found: {symbol}")

    if not isinstance(lifecycle_record, dict):
        raise KeyError(f"Lifecycle candidate not found: {symbol}")

    latest = lifecycle_record.get("Latest", {})
    if not isinstance(latest, dict):
        latest = {}

    watch_record["Last Evaluated Observation Count"] = (
        latest.get("Observation Count")
    )
    watch_record["Last Evaluated Movement %"] = (
        latest.get("Recent Movement %")
    )
    watch_record["Last Evaluated Velocity %/sec"] = (
        latest.get("Latest Velocity %/sec")
    )
    watch_record["Last Evaluated Acceleration %/sec2"] = (
        latest.get("Latest Acceleration %/sec2")
    )

    return watch_record
