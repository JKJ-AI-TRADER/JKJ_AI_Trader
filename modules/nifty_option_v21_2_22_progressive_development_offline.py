"""
JKJ AI Trader
V21.2.22 — Progressive Development Evidence (Offline)

Purpose:
    Detect progressive upward price development that may include
    a temporary pullback/recovery, without changing V12.6.

Safety:
    Offline only.
    No Zerodha connection.
    No live orders.
    No paper trades.
    No BUY/SELL decisions.
    No position sizing.
    No stop/target calculation.
"""

import math
from typing import Any, Dict, List

MIN_OBSERVATIONS = 4
MIN_OVERALL_MOVEMENT_PCT = 0.50


def _number(value):
    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    return number if math.isfinite(number) else None


def _validate_observations(observations):
    if not isinstance(observations, list):
        return False, "Observations must be a list."

    if len(observations) < MIN_OBSERVATIONS:
        return False, (
            f"At least {MIN_OBSERVATIONS} observations are required."
        )

    prices = []

    for observation in observations:
        if not isinstance(observation, dict):
            return False, "Observation must be a dictionary."

        price = _number(observation.get("Latest Price"))

        if price is None or price <= 0:
            return False, "Latest Price must be positive and numeric."

        prices.append(price)

    return True, prices


def evaluate_progressive_development(
    observations: List[Dict[str, Any]],
) -> Dict[str, Any]:

    valid, payload = _validate_observations(observations)

    if not valid:
        return {
            "Status": "REJECTED",
            "Classification": "INSUFFICIENT_EVIDENCE",
            "Reason": payload,
        }

    prices = payload

    initial_price = prices[0]
    latest_price = prices[-1]

    overall_movement_pct = (
        (latest_price - initial_price)
        / initial_price
        * 100
    )

    latest_movement_pct = (
        (latest_price - prices[-2])
        / prices[-2]
        * 100
    )

    positive_intervals = 0
    negative_intervals = 0

    for previous, current in zip(prices, prices[1:]):
        if current > previous:
            positive_intervals += 1
        elif current < previous:
            negative_intervals += 1

    # A recovery does not need to return directly from the absolute
    # session low. What matters is that a pullback occurred and the
    # subsequent upward leg overcame the pullback area.
    peak_before_pullback = max(prices[:-2])
    pullback_low = min(prices[:-2])

    pullback_detected = any(
        prices[i] < prices[i - 1]
        for i in range(1, len(prices) - 1)
    )

    recovery_detected = (
        pullback_detected
        and latest_price > prices[-2]
        and latest_price > pullback_low
        and latest_price > initial_price
    )

    recovery_strength_pct = (
        ((latest_price - pullback_low) / pullback_low * 100)
        if pullback_low > 0
        else 0.0
    )

    has_overall_progression = latest_price > initial_price
    has_recent_upward_move = latest_movement_pct > 0

    if (
        has_overall_progression
        and overall_movement_pct >= MIN_OVERALL_MOVEMENT_PCT
        and has_recent_upward_move
        and positive_intervals >= 2
    ):
        if negative_intervals == 0:
            classification = "PROGRESSIVE_UPWARD"
            reason = (
                "Price increased across all observed intervals "
                "with positive overall and latest movement."
            )

        elif recovery_detected:
            classification = "PROGRESSIVE_RECOVERY"
            reason = (
                "A pullback was followed by renewed upward movement "
                "that recovered above the pullback area and initial price."
            )

        else:
            classification = "NOT_PROGRESSIVE"
            reason = (
                "Overall movement is positive, but the observed "
                "sequence does not show sufficient progressive recovery."
            )

    else:
        classification = "NOT_PROGRESSIVE"
        reason = (
            "Insufficient evidence of progressive upward development."
        )

    detected = classification in {
        "PROGRESSIVE_UPWARD",
        "PROGRESSIVE_RECOVERY",
    }

    return {
        "Status": (
            "PROGRESSIVE_DEVELOPMENT_DETECTED"
            if detected
            else "PROGRESSIVE_DEVELOPMENT_NOT_DETECTED"
        ),
        "Classification": classification,
        "Reason": reason,
        "Observation Count": len(prices),
        "Initial Price": initial_price,
        "Latest Price": latest_price,
        "Overall Movement %": overall_movement_pct,
        "Latest Movement %": latest_movement_pct,
        "Positive Intervals": positive_intervals,
        "Negative Intervals": negative_intervals,
        "Pullback Detected": pullback_detected,
        "Recovery Detected": recovery_detected,
        "Recovery Strength %": recovery_strength_pct,
        "Safety": {
            "Live Order": False,
            "Paper Trade": False,
        },
    }


if __name__ == "__main__":
    examples = {
        "CLEAN_UPWARD": [100.0, 104.0, 108.0, 112.0],
        "PULLBACK_RECOVERY": [100.0, 96.0, 98.0, 105.0],
        "SUSTAINED_DECLINE": [100.0, 98.0, 96.0, 94.0],
    }

    for name, prices in examples.items():
        observations = [
            {"Latest Price": price}
            for price in prices
        ]

        result = evaluate_progressive_development(observations)

        print()
        print(f"=== {name} ===")
        print("Status:", result["Status"])
        print("Classification:", result["Classification"])
        print("Reason:", result["Reason"])
        print("Overall Movement %:", result["Overall Movement %"])
        print("Latest Movement %:", result["Latest Movement %"])
        print("Positive Intervals:", result["Positive Intervals"])
        print("Negative Intervals:", result["Negative Intervals"])
        print("Latest Recovery:", result["Latest Recovery"])
        print("Live Order:", result["Safety"]["Live Order"])
        print("Paper Trade:", result["Safety"]["Paper Trade"])
