from typing import List


VALID_DIRECTIONS = {"UP", "DOWN", "FLAT"}


def classify_developing_momentum(
    directions: List[str],
    net_change_pct: float,
) -> str:
    """
    Read-only classification of directional development.

    This module does NOT authorize entries, paper trades, or live orders.
    """

    if not directions:
        return "NO_DATA"

    if any(direction not in VALID_DIRECTIONS for direction in directions):
        return "INVALID_SEQUENCE"

    if all(direction == "UP" for direction in directions):
        return "CONFIRMED_UP"

    if all(direction == "DOWN" for direction in directions):
        return "DECLINING"

    # Any FLAT interval makes the sequence non-directional/unstable.
    # Do not treat it as a clean reversal pattern.
    if "FLAT" in directions:
        return "UNSTABLE"

    latest = directions[-1]

    if latest == "DOWN":
        if "UP" in directions:
            return "FAILED_REVERSAL"
        return "DECLINING"

    # Count consecutive UP intervals at the end.
    latest_up_count = 0
    for value in reversed(directions):
        if value == "UP":
            latest_up_count += 1
        else:
            break

    if latest == "UP":
        if latest_up_count >= 2:
            first_up_index = len(directions) - latest_up_count
            before_up = directions[:first_up_index]

            # Clean reversal:
            # entire preceding sequence was DOWN, followed by >=2 UP.
            if before_up and all(value == "DOWN" for value in before_up):
                if net_change_pct > 0:
                    return "DEVELOPING_REVERSAL_UP"

            # Recovery after a previously established UP regime
            # followed by a DOWN interruption is not a clean reversal.
            if "DOWN" in before_up:
                return "UNSTABLE"

        if "DOWN" in directions:
            return "UNSTABLE"

    if latest == "FLAT":
        return "UNSTABLE"

    return "MIXED"
