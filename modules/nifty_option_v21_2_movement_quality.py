"""
JKJ AI Trader
V21.2 Movement Quality

Purpose:
    Evaluate the quality and shape of an already-observed option
    price movement sequence.

This layer does NOT:
    - make BUY/SELL decisions
    - place orders
    - modify V12.4 movement analysis
    - modify V12.5 direction classification
    - modify V12.6 persistence/confirmation
    - override D or D.1 evidence gates

The purpose is to preserve information about a developing move,
including small pullbacks that should not be confused with a
material reversal.
"""

from __future__ import annotations

from typing import Any, Dict, List


# A latest counter-move is considered a minor pullback when its
# magnitude is no more than this fraction of the immediately
# preceding move in the opposite direction.
DEFAULT_MINOR_PULLBACK_RATIO = 0.25

# Very small absolute changes can be treated as noise for the
# movement-quality layer only. This does NOT alter V12.5 direction.
DEFAULT_MIN_PRICE_CHANGE_PCT = 0.0


VALID_STATUSES = {
    "PERSISTENT_UP",
    "PERSISTENT_DOWN",
    "DEVELOPING_UP",
    "DEVELOPING_DOWN",
    "PULLBACK_AFTER_UP",
    "PULLBACK_AFTER_DOWN",
    "REVERSING",
    "FLAT",
    "INSUFFICIENT_DATA",
}


def _numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _price_change_pct(previous: Dict[str, Any],
                      current: Dict[str, Any]) -> float:
    previous_price = float(previous["Current Price"])
    current_price = float(current["Current Price"])

    if previous_price <= 0:
        raise ValueError("Previous option price must be greater than zero.")

    return ((current_price - previous_price) / previous_price) * 100.0


def _direction(change_pct: float) -> str:
    if change_pct > DEFAULT_MIN_PRICE_CHANGE_PCT:
        return "UP"
    if change_pct < -DEFAULT_MIN_PRICE_CHANGE_PCT:
        return "DOWN"
    return "FLAT"


def evaluate_movement_quality(
    observations: List[Dict[str, Any]],
    minor_pullback_ratio: float = DEFAULT_MINOR_PULLBACK_RATIO,
) -> Dict[str, Any]:
    """
    Evaluate the shape of an option price movement sequence.

    Requires at least 3 observations, producing at least 2 intervals.

    The raw V12.5 direction remains untouched. This function adds
    magnitude-aware interpretation for V21.2 observation/qualification.
    """

    if not isinstance(observations, list):
        return {
            "Status": "REJECTED",
            "Reason": "Observations must be a list.",
        }

    if len(observations) < 3:
        return {
            "Status": "INSUFFICIENT_DATA",
            "Reason": "At least 3 observations are required.",
            "Observation Count": len(observations),
        }

    if not _numeric(minor_pullback_ratio) or minor_pullback_ratio < 0:
        return {
            "Status": "REJECTED",
            "Reason": "Minor pullback ratio must be a non-negative number.",
        }

    interval_changes = []
    directions = []

    for index in range(1, len(observations)):
        previous = observations[index - 1]
        current = observations[index]

        if not isinstance(previous, dict) or not isinstance(current, dict):
            return {
                "Status": "REJECTED",
                "Reason": "Every observation must be a dictionary.",
            }

        for field in ("Trading Symbol", "Current Price"):
            if field not in previous or field not in current:
                return {
                    "Status": "REJECTED",
                    "Reason": f"Missing required field: {field}.",
                }

        if previous.get("Trading Symbol") != current.get("Trading Symbol"):
            return {
                "Status": "REJECTED",
                "Reason": "Observations belong to different contracts.",
            }

        if not _numeric(previous.get("Current Price")):
            return {
                "Status": "REJECTED",
                "Reason": "Previous Current Price must be numeric.",
            }

        if not _numeric(current.get("Current Price")):
            return {
                "Status": "REJECTED",
                "Reason": "Current Current Price must be numeric.",
            }

        if float(previous["Current Price"]) <= 0 or float(current["Current Price"]) <= 0:
            return {
                "Status": "REJECTED",
                "Reason": "Option prices must be greater than zero.",
            }

        change_pct = _price_change_pct(previous, current)
        direction = _direction(change_pct)

        interval_changes.append(change_pct)
        directions.append(direction)

    positive_moves = [value for value in interval_changes if value > 0]
    negative_moves = [value for value in interval_changes if value < 0]

    total_change_pct = _price_change_pct(observations[0], observations[-1])

    latest_change = interval_changes[-1]
    latest_direction = directions[-1]

    previous_change = interval_changes[-2]
    previous_direction = directions[-2]

    classification = "FLAT"
    reason = "No directional movement detected."

    if all(direction == "UP" for direction in directions):
        classification = "PERSISTENT_UP"
        reason = "All observed option-price intervals moved upward."

    elif all(direction == "DOWN" for direction in directions):
        classification = "PERSISTENT_DOWN"
        reason = "All observed option-price intervals moved downward."

    elif (
        previous_direction == "UP"
        and latest_direction == "DOWN"
        and previous_change > 0
    ):
        pullback_ratio = abs(latest_change) / previous_change

        if pullback_ratio <= minor_pullback_ratio:
            classification = "PULLBACK_AFTER_UP"
            reason = (
                "Latest decline is a minor pullback relative to "
                "the immediately preceding upward move."
            )
        else:
            classification = "REVERSING"
            reason = (
                "Latest decline is material relative to "
                "the immediately preceding upward move."
            )

    elif (
        previous_direction == "DOWN"
        and latest_direction == "UP"
        and previous_change < 0
    ):
        pullback_ratio = abs(latest_change) / abs(previous_change)

        if pullback_ratio <= minor_pullback_ratio:
            classification = "PULLBACK_AFTER_DOWN"
            reason = (
                "Latest rise is a minor counter-move relative to "
                "the immediately preceding downward move."
            )
        else:
            classification = "REVERSING"
            reason = (
                "Latest rise is material relative to "
                "the immediately preceding downward move."
            )

    elif (
        len(directions) >= 2
        and directions[-2] == "UP"
        and directions[-1] == "FLAT"
    ):
        classification = "DEVELOPING_UP"
        reason = "Upward movement has paused without a directional reversal."

    elif (
        len(directions) >= 2
        and directions[-2] == "DOWN"
        and directions[-1] == "FLAT"
    ):
        classification = "DEVELOPING_DOWN"
        reason = "Downward movement has paused without a directional reversal."

    elif directions.count("UP") > directions.count("DOWN"):
        classification = "DEVELOPING_UP"
        reason = "Upward intervals dominate the observed sequence."

    elif directions.count("DOWN") > directions.count("UP"):
        classification = "DEVELOPING_DOWN"
        reason = "Downward intervals dominate the observed sequence."

    return {
        "Status": classification,
        "Reason": reason,
        "Trading Symbol": observations[-1].get("Trading Symbol"),
        "Underlying": observations[-1].get("Underlying"),
        "Observation Count": len(observations),
        "Movement Intervals": len(interval_changes),
        "Direction Sequence": directions,
        "Interval Change %": interval_changes,
        "Total Change %": total_change_pct,
        "Latest Change %": latest_change,
        "Previous Change %": previous_change,
        "Positive Interval Count": len(positive_moves),
        "Negative Interval Count": len(negative_moves),
        "Minor Pullback Ratio Threshold": minor_pullback_ratio,
        "Latest Pullback Ratio": (
            abs(latest_change) / abs(previous_change)
            if previous_change != 0
            else None
        ),
        "Developing Move": classification in {
            "DEVELOPING_UP",
            "DEVELOPING_DOWN",
            "PULLBACK_AFTER_UP",
            "PULLBACK_AFTER_DOWN",
        },
        "Persistent Move": classification in {
            "PERSISTENT_UP",
            "PERSISTENT_DOWN",
        },
        "Potential Reversal": classification == "REVERSING",
        "V12.6 Confirmation Override": False,
    }
