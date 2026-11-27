"""Shared seven-field option contract identity validation."""

from datetime import date, datetime
import math


IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


def _expiry_text(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip()
    return ""


def normalise_contract_key(record):
    """Normalise the existing five-field observation dictionary key."""
    if not isinstance(record, dict):
        return None, "Contract identity must be a dictionary."

    symbol = record.get("Trading Symbol")
    underlying = record.get("Underlying")
    expiry = _expiry_text(record.get("Expiry"))
    strike = record.get("Strike")
    option_type = record.get("Option Type")

    if not isinstance(symbol, str) or not symbol.strip():
        return None, "Trading Symbol is missing or invalid."

    if not isinstance(underlying, str) or not underlying.strip():
        return None, "Underlying is missing or invalid."

    if not expiry:
        return None, "Expiry is missing or invalid."

    if isinstance(strike, bool) or not isinstance(strike, (int, float)):
        return None, "Strike must be a positive finite number."

    try:
        strike = float(strike)
    except (TypeError, ValueError, OverflowError):
        return None, "Strike must be a positive finite number."

    if not math.isfinite(strike) or strike <= 0:
        return None, "Strike must be a positive finite number."

    if not isinstance(option_type, str):
        return None, "Option Type must be CE or PE."

    option_type = option_type.strip().upper()
    if option_type not in {"CE", "PE"}:
        return None, "Option Type must be CE or PE."

    return (
        symbol.strip(),
        underlying.strip().upper(),
        expiry,
        strike,
        option_type,
    ), None


def normalise_contract_identity(record):
    """Validate and normalise all seven contract identity fields."""
    key, error = normalise_contract_key(record)
    if error:
        return None, error

    exchange = record.get("Exchange")
    if not isinstance(exchange, str) or not exchange.strip():
        return None, "Exchange is missing or invalid."

    token = record.get("Instrument Token")
    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None, "Instrument Token must be a positive integer."

    return (
        key[0],
        key[1],
        exchange.strip().upper(),
        token,
        key[2],
        key[3],
        key[4],
    ), None


def validate_observation_history(expected_record, observations):
    """
    Verify every observation against the expected contract and
    verify that all seven fields remain unchanged throughout history.

    Returns: (normalised_seven_field_identity, error)
    """
    expected_key, error = normalise_contract_key(expected_record)
    if error:
        return None, f"Decision contract identity invalid: {error}"

    if not isinstance(observations, list) or not observations:
        return None, "Contract observation history is empty or invalid."

    first_identity = None

    for index, observation in enumerate(observations):
        identity, error = normalise_contract_identity(observation)

        if error:
            return None, f"Observation {index + 1}: {error}"

        observation_key = (
            identity[0],
            identity[1],
            identity[4],
            identity[5],
            identity[6],
        )

        if observation_key != expected_key:
            return None, (
                f"Observation {index + 1} does not match the "
                "decision contract's five-field identity."
            )

        if first_identity is None:
            first_identity = identity
        elif identity != first_identity:
            return None, (
                f"Observation {index + 1} has a conflicting "
                "seven-field contract identity."
            )

    return first_identity, None
