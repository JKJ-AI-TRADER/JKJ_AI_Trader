"""
JKJ AI Trader
Multi-Index Movement Interpretation and Momentum Evidence

Independent generic extension of V12.5 and V12.6.
Supports NIFTY, BANKNIFTY, FINNIFTY and SENSEX.

No trading decisions, order placement or paper trading.
"""

import math

from modules.jkj_multi_index_config import (
    is_supported_underlying,
    expected_exchange,
)


IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)

VALID_DIRECTIONS = {"UP", "DOWN", "FLAT"}
VALID_VOLUME_BEHAVIOURS = {"INCREASING", "DECREASING", "UNCHANGED"}
VALID_RELATIONSHIPS = {
    "BOTH_FLAT",
    "MOVING_TOGETHER",
    "DIVERGING",
    "OPTION_MOVING_UNDERLYING_FLAT",
    "OPTION_FLAT_UNDERLYING_MOVING",
}


def _finite_number(value):
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def _identity_from(record):
    if not isinstance(record, dict):
        return None, "Record must be a dictionary."

    for field in IDENTITY_FIELDS:
        if field not in record or record[field] is None:
            return None, f"Missing identity field: {field}."

    underlying = record["Underlying"]
    if not isinstance(underlying, str):
        return None, "Underlying is invalid."

    underlying = underlying.strip().upper()
    if not is_supported_underlying(underlying):
        return None, "Underlying is unsupported."

    exchange = record["Exchange"]
    if not isinstance(exchange, str):
        return None, "Exchange is invalid."

    if exchange.strip().upper() != expected_exchange(underlying):
        return None, "Exchange does not match underlying."

    token = record["Instrument Token"]
    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None, "Instrument Token is invalid."

    if not isinstance(record["Trading Symbol"], str) or not record["Trading Symbol"].strip():
        return None, "Trading Symbol is invalid."

    if not isinstance(record["Expiry"], str) or not record["Expiry"].strip():
        return None, "Expiry is invalid."

    if not _finite_number(record["Strike"]) or record["Strike"] <= 0:
        return None, "Strike is invalid."

    option_type = record["Option Type"]
    if not isinstance(option_type, str):
        return None, "Option Type is invalid."

    option_type = option_type.strip().upper()
    if option_type not in ("CE", "PE"):
        return None, "Option Type is invalid."

    identity = dict(record)
    identity["Underlying"] = underlying
    identity["Exchange"] = exchange.strip().upper()
    identity["Option Type"] = option_type

    return identity, None


def _same_identity(records):
    identities = []

    for record in records:
        identity, error = _identity_from(record)
        if error:
            return False, error
        identities.append(identity)

    reference = identities[0]

    for identity in identities[1:]:
        for field in IDENTITY_FIELDS:
            if reference[field] != identity[field]:
                return False, f"Contract identity mismatch: {field}."

    return True, None


def classify_multi_index_direction(change):
    if not _finite_number(change):
        return "INVALID"
    if change > 0:
        return "UP"
    if change < 0:
        return "DOWN"
    return "FLAT"


def interpret_multi_index_movement_direction(analyzed_movement):
    if not isinstance(analyzed_movement, dict):
        return {"Status": "REJECTED", "Reason": "Movement must be a dictionary."}

    if analyzed_movement.get("Status") != "ANALYZED":
        return {"Status": "REJECTED", "Reason": "Movement must have Status ANALYZED."}

    identity, error = _identity_from(analyzed_movement)
    if error:
        return {"Status": "REJECTED", "Reason": error}

    option_change = analyzed_movement.get("Option Price Change")
    underlying_change = analyzed_movement.get("Underlying Spot Change")

    if not _finite_number(option_change):
        return {"Status": "REJECTED", "Reason": "Option Price Change must be finite and numeric."}

    if not _finite_number(underlying_change):
        return {"Status": "REJECTED", "Reason": "Underlying Spot Change must be finite and numeric."}

    return {
        "Status": "INTERPRETED",
        **{field: identity[field] for field in IDENTITY_FIELDS},
        "Option Price Change": option_change,
        "Option Direction": classify_multi_index_direction(option_change),
        "Underlying Spot Change": underlying_change,
        "Underlying Direction": classify_multi_index_direction(underlying_change),
    }


def classify_multi_index_movement_relationship(option_direction, underlying_direction):
    if option_direction not in VALID_DIRECTIONS:
        return "INVALID"
    if underlying_direction not in VALID_DIRECTIONS:
        return "INVALID"

    if option_direction == "FLAT" and underlying_direction == "FLAT":
        return "BOTH_FLAT"

    if option_direction == underlying_direction:
        return "MOVING_TOGETHER"

    if option_direction in {"UP", "DOWN"} and underlying_direction in {"UP", "DOWN"}:
        return "DIVERGING"

    if option_direction in {"UP", "DOWN"} and underlying_direction == "FLAT":
        return "OPTION_MOVING_UNDERLYING_FLAT"

    if option_direction == "FLAT" and underlying_direction in {"UP", "DOWN"}:
        return "OPTION_FLAT_UNDERLYING_MOVING"

    return "INVALID"


def interpret_multi_index_movement_relationship(direction_result):
    if not isinstance(direction_result, dict):
        return {"Status": "REJECTED", "Reason": "Direction result must be a dictionary."}

    if direction_result.get("Status") != "INTERPRETED":
        return {"Status": "REJECTED", "Reason": "Direction result must have Status INTERPRETED."}

    identity, error = _identity_from(direction_result)
    if error:
        return {"Status": "REJECTED", "Reason": error}

    option_direction = direction_result.get("Option Direction")
    underlying_direction = direction_result.get("Underlying Direction")

    relationship = classify_multi_index_movement_relationship(
        option_direction,
        underlying_direction,
    )

    if relationship == "INVALID":
        return {"Status": "REJECTED", "Reason": "Option or underlying direction is invalid."}

    return {
        "Status": "INTERPRETED",
        **{field: identity[field] for field in IDENTITY_FIELDS},
        "Option Direction": option_direction,
        "Underlying Direction": underlying_direction,
        "Movement Relationship": relationship,
    }


def classify_multi_index_volume_oi_change(change):
    if not _finite_number(change):
        return "INVALID"
    if change > 0:
        return "INCREASING"
    if change < 0:
        return "DECREASING"
    return "UNCHANGED"


def interpret_multi_index_volume_oi_behavior(analyzed_movement):
    if not isinstance(analyzed_movement, dict):
        return {"Status": "REJECTED", "Reason": "Movement must be a dictionary."}

    if analyzed_movement.get("Status") != "ANALYZED":
        return {"Status": "REJECTED", "Reason": "Movement must have Status ANALYZED."}

    identity, error = _identity_from(analyzed_movement)
    if error:
        return {"Status": "REJECTED", "Reason": error}

    volume_change = analyzed_movement.get("Volume Change")
    oi_change = analyzed_movement.get("Open Interest Change")

    if not _finite_number(volume_change):
        return {"Status": "REJECTED", "Reason": "Volume Change must be finite and numeric."}

    if not _finite_number(oi_change):
        return {"Status": "REJECTED", "Reason": "Open Interest Change must be finite and numeric."}

    return {
        "Status": "INTERPRETED",
        **{field: identity[field] for field in IDENTITY_FIELDS},
        "Volume Change": volume_change,
        "Volume Behaviour": classify_multi_index_volume_oi_change(volume_change),
        "Open Interest Change": oi_change,
        "Open Interest Behaviour": classify_multi_index_volume_oi_change(oi_change),
    }


def combine_multi_index_movement_interpretation(
    direction_result,
    volume_oi_result,
    relationship_result,
):
    components = (direction_result, volume_oi_result, relationship_result)

    for component in components:
        if not isinstance(component, dict):
            return {"Status": "REJECTED", "Reason": "All interpretation components must be dictionaries."}
        if component.get("Status") != "INTERPRETED":
            return {"Status": "REJECTED", "Reason": "All components must have Status INTERPRETED."}

    same, error = _same_identity(components)
    if not same:
        return {"Status": "REJECTED", "Reason": error}

    required = (
        (direction_result, ("Option Direction", "Underlying Direction")),
        (volume_oi_result, ("Volume Behaviour", "Open Interest Behaviour")),
        (relationship_result, ("Movement Relationship",)),
    )

    for component, fields in required:
        for field in fields:
            if field not in component:
                return {"Status": "REJECTED", "Reason": f"Missing required field: {field}."}

    option_direction = direction_result["Option Direction"]
    underlying_direction = direction_result["Underlying Direction"]
    volume_behaviour = volume_oi_result["Volume Behaviour"]
    oi_behaviour = volume_oi_result["Open Interest Behaviour"]
    relationship = relationship_result["Movement Relationship"]

    if option_direction not in VALID_DIRECTIONS or underlying_direction not in VALID_DIRECTIONS:
        return {"Status": "REJECTED", "Reason": "Invalid direction classification."}

    if volume_behaviour not in VALID_VOLUME_BEHAVIOURS or oi_behaviour not in VALID_VOLUME_BEHAVIOURS:
        return {"Status": "REJECTED", "Reason": "Invalid volume or open-interest classification."}

    if relationship not in VALID_RELATIONSHIPS:
        return {"Status": "REJECTED", "Reason": "Invalid movement relationship."}

    identity = direction_result

    return {
        "Status": "INTERPRETED",
        **{field: identity[field] for field in IDENTITY_FIELDS},
        "Option Direction": option_direction,
        "Underlying Direction": underlying_direction,
        "Movement Relationship": relationship,
        "Volume Behaviour": volume_behaviour,
        "Open Interest Behaviour": oi_behaviour,
    }


def evaluate_multi_index_momentum_evidence(combined_interpretation):
    if not isinstance(combined_interpretation, dict):
        return {"Status": "REJECTED", "Reason": "Combined interpretation must be a dictionary."}

    if combined_interpretation.get("Status") != "INTERPRETED":
        return {"Status": "REJECTED", "Reason": "Combined interpretation must have Status INTERPRETED."}

    identity, error = _identity_from(combined_interpretation)
    if error:
        return {"Status": "REJECTED", "Reason": error}

    required_fields = (
        "Option Direction",
        "Underlying Direction",
        "Movement Relationship",
        "Volume Behaviour",
        "Open Interest Behaviour",
    )

    for field in required_fields:
        if field not in combined_interpretation:
            return {"Status": "REJECTED", "Reason": f"Missing required field: {field}."}

    option_direction = combined_interpretation["Option Direction"]
    underlying_direction = combined_interpretation["Underlying Direction"]
    relationship = combined_interpretation["Movement Relationship"]
    volume_behaviour = combined_interpretation["Volume Behaviour"]
    oi_behaviour = combined_interpretation["Open Interest Behaviour"]

    if option_direction not in VALID_DIRECTIONS or underlying_direction not in VALID_DIRECTIONS:
        return {"Status": "REJECTED", "Reason": "Invalid direction classification."}

    if relationship not in VALID_RELATIONSHIPS:
        return {"Status": "REJECTED", "Reason": "Invalid movement relationship."}

    if volume_behaviour not in VALID_VOLUME_BEHAVIOURS or oi_behaviour not in VALID_VOLUME_BEHAVIOURS:
        return {"Status": "REJECTED", "Reason": "Invalid volume/OI behaviour."}

    return {
        "Status": "EVALUATED",
        **{field: identity[field] for field in IDENTITY_FIELDS},
        "Option Direction": option_direction,
        "Underlying Direction": underlying_direction,
        "Movement Relationship": relationship,
        "Volume Behaviour": volume_behaviour,
        "Open Interest Behaviour": oi_behaviour,
        "Price Movement Evidence": option_direction in {"UP", "DOWN"},
        "Underlying Movement Evidence": underlying_direction in {"UP", "DOWN"},
        "Volume Evidence": volume_behaviour == "INCREASING",
        "Open Interest Evidence": oi_behaviour != "UNCHANGED",
        "Minimum Observations For Persistence": 3,
        "Persistence Status": "NOT_YET_ESTABLISHED",
    }


def evaluate_multi_index_momentum_confirmation(momentum_evidence, momentum_sequence):
    if not isinstance(momentum_evidence, dict):
        return {"Status": "REJECTED", "Reason": "Momentum evidence must be a dictionary."}

    if not isinstance(momentum_sequence, dict):
        return {"Status": "REJECTED", "Reason": "Momentum sequence must be a dictionary."}

    if momentum_evidence.get("Status") != "EVALUATED":
        return {"Status": "REJECTED", "Reason": "Momentum evidence must have Status EVALUATED."}

    if momentum_sequence.get("Status") not in {"PERSISTENT", "NOT_PERSISTENT"}:
        return {"Status": "REJECTED", "Reason": "Momentum sequence status is invalid."}

    identity, error = _identity_from(momentum_evidence)
    if error:
        return {"Status": "REJECTED", "Reason": error}

    if momentum_sequence.get("Persistence Status") not in {"PERSISTENT", "NOT_PERSISTENT"}:
        return {"Status": "REJECTED", "Reason": "Persistence Status is missing or invalid."}

    if momentum_sequence["Status"] != momentum_sequence["Persistence Status"]:
        return {"Status": "REJECTED", "Reason": "Sequence Status and Persistence Status conflict."}

    required_fields = ("Option Direction", "Movement Relationship")
    for field in required_fields:
        if field not in momentum_evidence:
            return {"Status": "REJECTED", "Reason": f"Missing required field: {field}."}

    if momentum_evidence["Option Direction"] not in VALID_DIRECTIONS:
        return {"Status": "REJECTED", "Reason": "Option Direction is invalid."}

    if momentum_evidence["Movement Relationship"] not in VALID_RELATIONSHIPS:
        return {"Status": "REJECTED", "Reason": "Movement Relationship is invalid."}

    required_booleans = (
        "Price Movement Evidence",
        "Underlying Movement Evidence",
        "Volume Evidence",
        "Open Interest Evidence",
    )

    for field in required_booleans:
        if field not in momentum_evidence or type(momentum_evidence[field]) is not bool:
            return {"Status": "REJECTED", "Reason": f"{field} must be a boolean."}

    persistence = momentum_sequence["Persistence Status"]
    price_evidence = momentum_evidence["Price Movement Evidence"]
    volume_evidence = momentum_evidence["Volume Evidence"]

    if persistence == "PERSISTENT" and price_evidence:
        confirmation = "CONFIRMED" if volume_evidence else "PARTIALLY_CONFIRMED"
    else:
        confirmation = "NOT_CONFIRMED"

    return {
        "Status": "EVALUATED",
        **{field: identity[field] for field in IDENTITY_FIELDS},
        "Option Direction": momentum_evidence["Option Direction"],
        "Persistence Status": persistence,
        "Price Movement Evidence": price_evidence,
        "Underlying Movement Evidence": momentum_evidence["Underlying Movement Evidence"],
        "Volume Evidence": volume_evidence,
        "Open Interest Evidence": momentum_evidence["Open Interest Evidence"],
        "Movement Relationship": momentum_evidence["Movement Relationship"],
        "Momentum Confirmation": confirmation,
    }
