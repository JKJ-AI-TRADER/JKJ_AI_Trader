"""
JKJ AI Trader
Intraday Option Position Context Evaluator

Purpose:
Build explicit monitoring context for an EXISTING open paper position.

This module:
- reuses existing V12.5 movement classifiers
- provides Momentum, Volume, Underlying and Structure context
- records explicit evidence and reasons
- fails closed when evidence is insufficient

This module does NOT:
- make HOLD / PARTIAL EXIT / EXIT decisions
- mutate paper-trade state
- persist journal records
- place orders
- create new paper trades
- calculate opportunity scores
"""

from typing import Any, Dict

from modules.intraday_option_movement_adapter import (
    _direction,
    _relationship,
    _change_behavior,
)


VALID_OPTION_TYPES = {"CE", "PE"}


def _rejected(reason: str) -> Dict[str, Any]:
    return {
        "Status": "REJECTED",
        "Momentum Status": "INSUFFICIENT_EVIDENCE",
        "Volume Status": "INSUFFICIENT_EVIDENCE",
        "Underlying Status": "INSUFFICIENT_EVIDENCE",
        "Structure Status": "INSUFFICIENT_EVIDENCE",
        "Evidence": [],
        "Reasons": [reason],
    }


def _normalise_option_type(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip().upper()


def _evaluate_underlying(
    option_type: str,
    option_direction: str,
    underlying_direction: str,
) -> Dict[str, Any]:
    """
    Evaluate whether current underlying direction supports the option move.

    CE:
        underlying UP + option UP   -> SUPPORTIVE
        underlying DOWN + option UP -> UNSUPPORTIVE

    PE:
        underlying DOWN + option UP -> SUPPORTIVE
        underlying UP + option UP   -> UNSUPPORTIVE
    """

    if option_type not in VALID_OPTION_TYPES:
        return {
            "Status": "INSUFFICIENT_EVIDENCE",
            "Reason": "Option Type is missing or invalid.",
        }

    if option_direction == "FLAT" or underlying_direction == "FLAT":
        return {
            "Status": "INCONCLUSIVE",
            "Reason": (
                "Option or underlying direction is FLAT; "
                "underlying support cannot be confirmed."
            ),
        }

    if option_direction != "UP":
        return {
            "Status": "INCONCLUSIVE",
            "Reason": (
                "Current option direction is not UP; "
                "supportive underlying confirmation is not established."
            ),
        }

    if option_type == "CE":
        if underlying_direction == "UP":
            return {
                "Status": "SUPPORTIVE",
                "Reason": "CE rising while the underlying is rising.",
            }

        if underlying_direction == "DOWN":
            return {
                "Status": "UNSUPPORTIVE",
                "Reason": "CE rising while the underlying is falling.",
            }

    if option_type == "PE":
        if underlying_direction == "DOWN":
            return {
                "Status": "SUPPORTIVE",
                "Reason": "PE rising while the underlying is falling.",
            }

        if underlying_direction == "UP":
            return {
                "Status": "UNSUPPORTIVE",
                "Reason": "PE rising while the underlying is rising.",
            }

    return {
        "Status": "INCONCLUSIVE",
        "Reason": "Underlying direction does not establish support.",
    }


def _evaluate_momentum(
    option_type: str,
    option_direction: str,
    volume_behaviour: str,
    relationship: str,
) -> Dict[str, Any]:
    """
    Monitoring-context classification only.

    This does not produce an entry or exit decision.
    """

    if option_direction == "INVALID" or relationship == "INVALID":
        return {
            "Status": "INSUFFICIENT_EVIDENCE",
            "Reason": "Invalid movement direction or relationship.",
        }

    if option_direction == "UP":
        supportive_relationship = (
            (
                option_type == "CE"
                and relationship in {
                    "MOVING_TOGETHER",
                    "OPTION_MOVING_UNDERLYING_FLAT",
                }
            )
            or (
                option_type == "PE"
                and relationship in {
                    "DIVERGING",
                    "OPTION_MOVING_UNDERLYING_FLAT",
                }
            )
        )

        if volume_behaviour == "INCREASING":
            if supportive_relationship:
                return {
                    "Status": "STRONG",
                    "Reason": (
                        f"{option_type} price is rising with increasing volume "
                        "and a directionally supportive option/underlying relationship."
                    ),
                }

            return {
                "Status": "DECOUPLED",
                "Reason": (
                    f"{option_type} price is rising with increasing volume, "
                    "but the option/underlying relationship is not directionally supportive."
                ),
            }

        if volume_behaviour in {"UNCHANGED", "DECREASING"}:
            return {
                "Status": "WEAKENING",
                "Reason": (
                    "Option price is rising but volume is not increasing."
                ),
            }

    if option_direction == "DOWN":
        return {
            "Status": "WEAKENING",
            "Reason": "Option price is falling.",
        }

    if option_direction == "FLAT":
        return {
            "Status": "NEUTRAL",
            "Reason": "Option price movement is flat.",
        }

    return {
        "Status": "INSUFFICIENT_EVIDENCE",
        "Reason": "Momentum evidence is insufficient.",
    }


def _volume_status(volume_behaviour: str) -> str:
    if volume_behaviour == "INCREASING":
        return "SUPPORTIVE"

    if volume_behaviour == "DECREASING":
        return "WEAKENING"

    if volume_behaviour == "UNCHANGED":
        return "INCONCLUSIVE"

    return "INSUFFICIENT_EVIDENCE"


def evaluate_position_context(
    analyzed_movement: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Evaluate monitoring context from one ANALYZED movement record.

    Expected input:
        output of intraday_option_movement_adapter.analyze_option_movement(...)
    """

    if not isinstance(analyzed_movement, dict):
        return _rejected("Analyzed movement must be a dictionary.")

    if analyzed_movement.get("Status") != "ANALYZED":
        return _rejected("Movement must have Status ANALYZED.")

    required_fields = [
        "Trading Symbol",
        "Underlying",
        "Expiry",
        "Strike",
        "Option Type",
        "Option Price Change",
        "Underlying Spot Change",
        "Volume Change",
        "Open Interest Change",
    ]

    for field in required_fields:
        if field not in analyzed_movement:
            return _rejected(f"Missing required field: {field}.")

    option_type = _normalise_option_type(
        analyzed_movement["Option Type"]
    )

    if option_type not in VALID_OPTION_TYPES:
        return _rejected("Option Type must be CE or PE.")

    # Movement Adapter V2 has already completed the movement
    # interpretation. Position context must consume that result
    # directly rather than re-running legacy NIFTY classifiers.

    option_direction = analyzed_movement.get(
        "Option Direction"
    )
    underlying_direction = analyzed_movement.get(
        "Underlying Direction"
    )
    relationship = analyzed_movement.get(
        "Movement Relationship"
    )
    volume_behaviour = analyzed_movement.get(
        "Volume Behaviour"
    )
    oi_behaviour = analyzed_movement.get(
        "Open Interest Behaviour"
    )

    required_analysis_fields = [
        "Option Direction",
        "Underlying Direction",
        "Movement Relationship",
        "Volume Behaviour",
        "Open Interest Behaviour",
    ]

    for field in required_analysis_fields:
        if field not in analyzed_movement:
            return _rejected(
                f"Missing analyzed movement field: {field}."
            )

    if option_direction not in {"UP", "DOWN", "FLAT"}:
        return _rejected(
            "Option Direction is invalid."
        )

    if underlying_direction not in {"UP", "DOWN", "FLAT"}:
        return _rejected(
            "Underlying Direction is invalid."
        )

    if relationship not in {
        "MOVING_TOGETHER",
        "DIVERGING",
        "OPTION_MOVING_UNDERLYING_FLAT",
        "OPTION_FLAT_UNDERLYING_MOVING",
        "BOTH_FLAT",
    }:
        return _rejected(
            "Movement Relationship is invalid."
        )

    if volume_behaviour not in {
        "INCREASING",
        "DECREASING",
        "UNCHANGED",
    }:
        return _rejected(
            "Volume Behaviour is invalid."
        )

    if oi_behaviour not in {
        "INCREASING",
        "DECREASING",
        "UNCHANGED",
    }:
        return _rejected(
            "Open Interest Behaviour is invalid."
        )

    underlying_result = _evaluate_underlying(
        option_type=option_type,
        option_direction=option_direction,
        underlying_direction=underlying_direction,
    )

    momentum_result = _evaluate_momentum(
        option_type=option_type,
        option_direction=option_direction,
        volume_behaviour=volume_behaviour,
        relationship=relationship,
    )

    structure_status = "INSUFFICIENT_EVIDENCE"
    structure_reason = (
        "Multi-point OHLC structure history is not available "
        "in this position-monitoring input."
    )

    evidence = [
        f"Option Direction={option_direction}",
        f"Underlying Direction={underlying_direction}",
        f"Movement Relationship={relationship}",
        f"Volume Behaviour={volume_behaviour}",
        f"Open Interest Behaviour={oi_behaviour}",
    ]

    reasons = [
        momentum_result["Reason"],
        underlying_result["Reason"],
        structure_reason,
    ]

    return {
        "Status": "CONTEXT_EVALUATED",
        "Trading Symbol": analyzed_movement.get(
            "Trading Symbol"
        ),
        "Underlying": analyzed_movement.get(
            "Underlying"
        ),
        "Expiry": analyzed_movement.get(
            "Expiry"
        ),
        "Strike": analyzed_movement.get(
            "Strike"
        ),
        "Option Type": option_type,
        "Option Direction": option_direction,
        "Underlying Direction": underlying_direction,
        "Movement Relationship": relationship,
        "Volume Behaviour": volume_behaviour,
        "Open Interest Behaviour": oi_behaviour,
        "Momentum Status": momentum_result["Status"],
        "Volume Status": _volume_status(
            volume_behaviour
        ),
        "Underlying Status": underlying_result["Status"],
        "Structure Status": structure_status,
        "Evidence": evidence,
        "Reasons": reasons,
        "Decision": None,
        "Journal Mutation": False,
        "Live Order": False,
        "Paper Trade": False,
    }
