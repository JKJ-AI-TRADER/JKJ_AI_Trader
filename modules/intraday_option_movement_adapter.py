"""
JKJ AI Trader
Generic Multi-Index Option Movement Adapter — V2

Wisdom Before Wealth.

Purpose:
Compare two observations of the SAME option contract across:

- NIFTY
- BANKNIFTY
- SENSEX

This module preserves the semantics of the existing V12.4/V12.5
movement pipeline while exposing generic underlying terminology.

It does NOT:
- make BUY decisions
- make SELL/EXIT decisions
- calculate opportunity scores
- place orders
- mutate paper trades
- persist journals
"""

from typing import Any, Dict


SUPPORTED_UNDERLYINGS = {
    "NIFTY",
    "BANKNIFTY",
    "SENSEX",
}

VALID_OPTION_TYPES = {
    "CE",
    "PE",
}


def _rejected(reason: str) -> Dict[str, Any]:
    return {
        "Status": "REJECTED",
        "Reason": reason,
    }


def _numeric(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _direction(change: float) -> str:
    if change > 0:
        return "UP"
    if change < 0:
        return "DOWN"
    return "FLAT"


def _change_behavior(change: float) -> str:
    if change > 0:
        return "INCREASING"
    if change < 0:
        return "DECREASING"
    return "UNCHANGED"


def _relationship(
    option_direction: str,
    underlying_direction: str,
) -> str:
    """
    Preserve the exact V12.5 relationship semantics,
    generalized from NIFTY to the current underlying.
    """

    valid = {"UP", "DOWN", "FLAT"}

    if option_direction not in valid:
        return "INVALID"

    if underlying_direction not in valid:
        return "INVALID"

    if (
        option_direction == "FLAT"
        and underlying_direction == "FLAT"
    ):
        return "BOTH_FLAT"

    if option_direction == underlying_direction:
        return "MOVING_TOGETHER"

    if (
        option_direction in {"UP", "DOWN"}
        and underlying_direction in {"UP", "DOWN"}
    ):
        return "DIVERGING"

    if (
        option_direction in {"UP", "DOWN"}
        and underlying_direction == "FLAT"
    ):
        return "OPTION_MOVING_UNDERLYING_FLAT"

    if (
        option_direction == "FLAT"
        and underlying_direction in {"UP", "DOWN"}
    ):
        return "OPTION_FLAT_UNDERLYING_MOVING"

    return "INVALID"


def analyze_option_movement(
    previous_observation: Dict[str, Any],
    current_observation: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Compare two RECORDED observations of the same option contract.

    The calculation mirrors the legacy movement analyzer:

    Option:
        current - previous

    Underlying:
        current - previous

    Volume:
        current - previous

    Open Interest:
        current - previous
    """

    if not isinstance(previous_observation, dict):
        return _rejected(
            "Previous observation must be a dictionary."
        )

    if not isinstance(current_observation, dict):
        return _rejected(
            "Current observation must be a dictionary."
        )

    if previous_observation.get("Status") != "RECORDED":
        return _rejected(
            "Previous observation must have Status RECORDED."
        )

    if current_observation.get("Status") != "RECORDED":
        return _rejected(
            "Current observation must have Status RECORDED."
        )

    contract_fields = [
        "Trading Symbol",
        "Underlying",
        "Expiry",
        "Strike",
        "Option Type",
    ]

    for field in contract_fields:
        if (
            previous_observation.get(field)
            != current_observation.get(field)
        ):
            return _rejected(
                f"Observations belong to different contracts: {field}."
            )

    underlying = str(
        current_observation.get("Underlying", "")
    ).strip().upper()

    if underlying not in SUPPORTED_UNDERLYINGS:
        return _rejected(
            f"Unsupported Underlying: {underlying or '<missing>'}."
        )

    option_type = str(
        current_observation.get("Option Type", "")
    ).strip().upper()

    if option_type not in VALID_OPTION_TYPES:
        return _rejected(
            "Option Type must be CE or PE."
        )

    required_fields = [
        "Current Price",
        "Underlying Spot Price",
        "Volume",
        "Open Interest",
        "Timestamp",
    ]

    for field in required_fields:
        if (
            field not in previous_observation
            or field not in current_observation
        ):
            return _rejected(
                f"Missing required field: {field}."
            )

    previous_price = previous_observation["Current Price"]
    current_price = current_observation["Current Price"]

    previous_spot = previous_observation[
        "Underlying Spot Price"
    ]
    current_spot = current_observation[
        "Underlying Spot Price"
    ]

    previous_volume = previous_observation["Volume"]
    current_volume = current_observation["Volume"]

    previous_oi = previous_observation["Open Interest"]
    current_oi = current_observation["Open Interest"]

    numeric_values = [
        previous_price,
        current_price,
        previous_spot,
        current_spot,
        previous_volume,
        current_volume,
        previous_oi,
        current_oi,
    ]

    if not all(_numeric(value) for value in numeric_values):
        return _rejected(
            "Movement fields must be numeric."
        )

    if previous_price <= 0 or previous_spot <= 0:
        return _rejected(
            "Previous option price and underlying spot "
            "must be greater than zero."
        )

    if current_price <= 0 or current_spot <= 0:
        return _rejected(
            "Current option price and underlying spot "
            "must be greater than zero."
        )

    if previous_volume < 0 or current_volume < 0:
        return _rejected(
            "Volume cannot be negative."
        )

    if previous_oi < 0 or current_oi < 0:
        return _rejected(
            "Open interest cannot be negative."
        )

    option_price_change = (
        current_price - previous_price
    )

    option_price_change_pct = (
        option_price_change / previous_price
    ) * 100

    underlying_spot_change = (
        current_spot - previous_spot
    )

    underlying_spot_change_pct = (
        underlying_spot_change / previous_spot
    ) * 100

    volume_change = (
        current_volume - previous_volume
    )

    open_interest_change = (
        current_oi - previous_oi
    )

    option_direction = _direction(
        option_price_change
    )

    underlying_direction = _direction(
        underlying_spot_change
    )

    movement_relationship = _relationship(
        option_direction,
        underlying_direction,
    )

    volume_behaviour = _change_behavior(
        volume_change
    )

    open_interest_behaviour = _change_behavior(
        open_interest_change
    )

    return {
        "Status": "ANALYZED",

        "Trading Symbol": current_observation[
            "Trading Symbol"
        ],
        "Underlying": underlying,
        "Expiry": current_observation["Expiry"],
        "Strike": current_observation["Strike"],
        "Option Type": option_type,

        "Previous Timestamp": previous_observation[
            "Timestamp"
        ],
        "Current Timestamp": current_observation[
            "Timestamp"
        ],

        "Previous Option Price": previous_price,
        "Current Option Price": current_price,
        "Option Price Change": option_price_change,
        "Option Price Change %": option_price_change_pct,
        "Option Direction": option_direction,

        "Previous Underlying Spot": previous_spot,
        "Current Underlying Spot": current_spot,
        "Underlying Spot Change": underlying_spot_change,
        "Underlying Spot Change %": (
            underlying_spot_change_pct
        ),
        "Underlying Direction": underlying_direction,

        "Movement Relationship": movement_relationship,

        "Previous Volume": previous_volume,
        "Current Volume": current_volume,
        "Volume Change": volume_change,
        "Volume Behaviour": volume_behaviour,

        "Previous Open Interest": previous_oi,
        "Current Open Interest": current_oi,
        "Open Interest Change": open_interest_change,
        "Open Interest Behaviour": (
            open_interest_behaviour
        ),
    }
