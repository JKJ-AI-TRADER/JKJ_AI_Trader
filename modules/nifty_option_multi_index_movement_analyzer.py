"""
JKJ AI Trader
Multi-Index Option Movement Analyzer

Independent extension of V12.4.
Supports NIFTY, BANKNIFTY, FINNIFTY and SENSEX.
No trading decisions or order placement.
"""

import math
from datetime import datetime, timezone

from modules.jkj_multi_index_config import (
    is_supported_underlying,
    expected_exchange,
)


MAX_QUOTE_AGE_SECONDS = 30

IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


def _finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def _parse_aware_timestamp(value):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(
                value.strip().replace("Z", "+00:00")
            )
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None

    return parsed.astimezone(timezone.utc)


def _validate_observation(observation, label):
    if not isinstance(observation, dict):
        return None, f"{label} observation must be a dictionary."

    if observation.get("Status") != "RECORDED":
        return None, f"{label} observation must have Status RECORDED."

    for field in IDENTITY_FIELDS:
        if field not in observation or observation[field] is None:
            return None, f"{label} observation missing identity field: {field}."

    underlying = observation["Underlying"]
    if not isinstance(underlying, str):
        return None, f"{label} underlying is invalid."

    underlying = underlying.strip().upper()
    if not is_supported_underlying(underlying):
        return None, f"{label} underlying is unsupported."

    if observation["Exchange"] != expected_exchange(underlying):
        return None, f"{label} exchange does not match underlying."

    token = observation["Instrument Token"]
    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None, f"{label} instrument token is invalid."

    if observation["Option Type"] not in ("CE", "PE"):
        return None, f"{label} option type is invalid."

    if not isinstance(observation["Trading Symbol"], str) or not observation["Trading Symbol"].strip():
        return None, f"{label} trading symbol is invalid."

    if not isinstance(observation["Expiry"], str) or not observation["Expiry"].strip():
        return None, f"{label} expiry is invalid."

    if not _finite_number(observation["Strike"]) or observation["Strike"] <= 0:
        return None, f"{label} strike is invalid."

    numeric_fields = (
        "Current Price",
        "Underlying Spot Price",
        "Volume",
        "Open Interest",
    )

    for field in numeric_fields:
        if field not in observation or not _finite_number(observation[field]):
            return None, f"{label} {field} must be finite and numeric."

    if observation["Current Price"] <= 0:
        return None, f"{label} option price must be positive."

    if observation["Underlying Spot Price"] <= 0:
        return None, f"{label} underlying spot must be positive."

    if observation["Volume"] < 0:
        return None, f"{label} volume cannot be negative."

    if observation["Open Interest"] < 0:
        return None, f"{label} open interest cannot be negative."

    capture_time = _parse_aware_timestamp(observation.get("Timestamp"))
    if capture_time is None:
        return None, f"{label} capture timestamp is missing or invalid."

    trade_time = _parse_aware_timestamp(observation.get("Last Trade Time"))
    if trade_time is None:
        return None, f"{label} broker Last Trade Time is missing or invalid."

    age_seconds = (capture_time - trade_time).total_seconds()

    if age_seconds < 0:
        return None, f"{label} broker trade timestamp is after capture time."

    if age_seconds > MAX_QUOTE_AGE_SECONDS:
        return None, (
            f"{label} broker quote is stale: {age_seconds:.3f} seconds; "
            f"maximum is {MAX_QUOTE_AGE_SECONDS} seconds."
        )

    return {
        "Underlying": underlying,
        "Capture Time": capture_time,
        "Trade Time": trade_time,
        "Quote Age Seconds": age_seconds,
    }, None


def analyze_multi_index_option_movement(
    previous_observation,
    current_observation,
):
    """Measure movement between two valid observations of one contract."""

    previous_meta, error = _validate_observation(
        previous_observation, "Previous"
    )
    if error:
        return {"Status": "REJECTED", "Reason": error}

    current_meta, error = _validate_observation(
        current_observation, "Current"
    )
    if error:
        return {"Status": "REJECTED", "Reason": error}

    for field in IDENTITY_FIELDS:
        previous_value = previous_observation[field]
        current_value = current_observation[field]

        if field == "Underlying":
            previous_value = str(previous_value).strip().upper()
            current_value = str(current_value).strip().upper()
        elif field == "Exchange":
            previous_value = str(previous_value).strip().upper()
            current_value = str(current_value).strip().upper()
        elif field == "Option Type":
            previous_value = str(previous_value).strip().upper()
            current_value = str(current_value).strip().upper()

        if previous_value != current_value:
            return {
                "Status": "REJECTED",
                "Reason": f"Observations belong to different contracts: {field}.",
            }

    if current_meta["Capture Time"] <= previous_meta["Capture Time"]:
        return {
            "Status": "REJECTED",
            "Reason": "Observation capture timestamps must be strictly chronological.",
        }

    previous_price = float(previous_observation["Current Price"])
    current_price = float(current_observation["Current Price"])
    previous_spot = float(previous_observation["Underlying Spot Price"])
    current_spot = float(current_observation["Underlying Spot Price"])
    previous_volume = float(previous_observation["Volume"])
    current_volume = float(current_observation["Volume"])
    previous_oi = float(previous_observation["Open Interest"])
    current_oi = float(current_observation["Open Interest"])

    option_change = current_price - previous_price
    spot_change = current_spot - previous_spot

    result = {
        "Status": "ANALYZED",
        "Trading Symbol": current_observation["Trading Symbol"],
        "Underlying": current_meta["Underlying"],
        "Exchange": current_observation["Exchange"],
        "Instrument Token": current_observation["Instrument Token"],
        "Expiry": current_observation["Expiry"],
        "Strike": current_observation["Strike"],
        "Option Type": current_observation["Option Type"],
        "Previous Timestamp": previous_observation["Timestamp"],
        "Current Timestamp": current_observation["Timestamp"],
        "Previous Last Trade Time": previous_observation["Last Trade Time"],
        "Current Last Trade Time": current_observation["Last Trade Time"],
        "Previous Quote Age Seconds": previous_meta["Quote Age Seconds"],
        "Current Quote Age Seconds": current_meta["Quote Age Seconds"],
        "Previous Option Price": previous_price,
        "Current Option Price": current_price,
        "Option Price Change": option_change,
        "Option Price Change %": (option_change / previous_price) * 100,
        "Previous Underlying Spot": previous_spot,
        "Current Underlying Spot": current_spot,
        "Underlying Spot Change": spot_change,
        "Underlying Spot Change %": (spot_change / previous_spot) * 100,
        "Previous Volume": previous_volume,
        "Current Volume": current_volume,
        "Volume Change": current_volume - previous_volume,
        "Previous Open Interest": previous_oi,
        "Current Open Interest": current_oi,
        "Open Interest Change": current_oi - previous_oi,
    }

    # Legacy aliases are emitted only for genuine NIFTY observations.
    if current_meta["Underlying"] == "NIFTY":
        result["Previous NIFTY Spot"] = previous_spot
        result["Current NIFTY Spot"] = current_spot
        result["NIFTY Spot Change"] = spot_change
        result["NIFTY Spot Change %"] = (
            (spot_change / previous_spot) * 100
        )

    return result
