"""
JKJ AI Trader
Intraday Option Momentum Adapter V5

Purpose:
Strictly validate and prepare option OHLCV history and
underlying Close history for the existing Momentum Engine.

Policy:
- Reject the entire history if any observation is invalid.
- Never silently drop or repair market-data rows.
- Preserve the existing Momentum Engine scoring logic.

This module does NOT:
- place orders
- connect to Zerodha
- modify the Momentum Engine
- make BUY/SELL decisions
"""

import numpy as np
import pandas as pd


def _invalid(reason):
    """Return a consistent invalid-data result."""
    return {
        "Status": "INVALID",
        "Reasons": [reason]
    }


def _contains_unsupported_numeric_types(series):
    """Reject Boolean and complex values in market-data columns."""
    return series.map(
        lambda value: isinstance(
            value,
            (bool, np.bool_, complex, np.complexfloating)
        )
    ).any()


def prepare_option_momentum_data(option_history):
    """
    Validate and prepare option OHLCV history.

    Required columns:
        Open, High, Low, Close, Volume

    Strict validation:
        - DataFrame input
        - All required columns present exactly once
        - At least 20 bars
        - Numeric and finite values
        - Positive OHLC prices
        - Non-negative volume
        - Internally consistent OHLC candles

    No invalid rows are dropped or repaired.
    """

    if option_history is None:
        return _invalid("Option history is required.")

    if not isinstance(option_history, pd.DataFrame):
        return _invalid(
            "Option history must be a pandas DataFrame."
        )

    required_columns = [
        "Open",
        "High",
        "Low",
        "Close",
        "Volume"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in option_history.columns
    ]

    if missing_columns:
        return _invalid(
            f"Missing required columns: {missing_columns}"
        )

    duplicated_required_columns = [
        column
        for column in required_columns
        if list(option_history.columns).count(column) > 1
    ]

    if duplicated_required_columns:
        return _invalid(
            "Duplicate required columns found: "
            f"{duplicated_required_columns}"
        )

    if len(option_history) < 20:
        return _invalid(
            "At least 20 option history bars are required."
        )

    momentum_data = option_history[
        required_columns
    ].copy()

    # Convert each required column to numeric.
    for column in required_columns:

        if _contains_unsupported_numeric_types(
            momentum_data[column]
        ):
            return _invalid(
                f"Column {column} contains Boolean or complex values."
            )

        try:
            momentum_data[column] = pd.to_numeric(
                momentum_data[column],
                errors="coerce"
            )
        except (TypeError, ValueError):
            return _invalid(
                f"Column {column} could not be converted to numeric."
            )

    # Reject null or non-numeric values.
    if momentum_data[required_columns].isnull().any().any():
        return _invalid(
            "Option history contains null or invalid numeric values."
        )

    # Reject NaN and positive/negative infinity.
    try:
        numeric_values = momentum_data[
            required_columns
        ].to_numpy(dtype="float64")

        if not np.isfinite(numeric_values).all():
            return _invalid(
                "Option history contains non-finite values."
            )

    except (TypeError, ValueError, OverflowError):
        return _invalid(
            "Option history contains values that cannot be "
            "validated as finite numbers."
        )

    # All OHLC prices must be strictly positive.
    for column in ["Open", "High", "Low", "Close"]:
        if (momentum_data[column] <= 0).any():
            return _invalid(
                f"{column} prices must be greater than zero."
            )

    # Zero volume is permitted; negative volume is not.
    if (momentum_data["Volume"] < 0).any():
        return _invalid(
            "Volume cannot be negative."
        )

    # Validate every candle without modifying its values.
    invalid_high = (
        (momentum_data["High"] < momentum_data["Open"])
        | (momentum_data["High"] < momentum_data["Close"])
        | (momentum_data["High"] < momentum_data["Low"])
    )

    if invalid_high.any():
        return _invalid(
            "Invalid OHLC candle: High must be greater than "
            "or equal to Open, Close and Low."
        )

    invalid_low = (
        (momentum_data["Low"] > momentum_data["Open"])
        | (momentum_data["Low"] > momentum_data["Close"])
        | (momentum_data["Low"] > momentum_data["High"])
    )

    if invalid_low.any():
        return _invalid(
            "Invalid OHLC candle: Low must be less than "
            "or equal to Open, Close and High."
        )

    momentum_data = momentum_data.reset_index(
        drop=True
    )

    return {
        "Status": "READY",
        "Data Status": "VALID",
        "Bars": len(momentum_data),
        "Columns": required_columns,
        "Momentum Data": momentum_data,
        "Reasons": [
            "Option history passed strict OHLCV validation "
            "and is prepared for the existing "
            "Intraday Momentum Engine."
        ]
    }


def prepare_underlying_momentum_data(
    underlying_history
):
    """
    Validate and prepare underlying index Close history.

    Required column:
        Close

    Minimum:
        6 bars, matching the existing Momentum Engine's
        underlying-change calculation.

    No invalid rows are dropped or repaired.
    """

    if underlying_history is None:
        return _invalid(
            "Underlying history is required."
        )

    if not isinstance(underlying_history, pd.DataFrame):
        return _invalid(
            "Underlying history must be a pandas DataFrame."
        )

    if "Close" not in underlying_history.columns:
        return _invalid(
            "Missing required underlying column: Close."
        )

    if list(underlying_history.columns).count("Close") > 1:
        return _invalid(
            "Duplicate underlying Close columns found."
        )

    if len(underlying_history) < 6:
        return _invalid(
            "At least 6 underlying history bars are required."
        )

    momentum_data = underlying_history[
        ["Close"]
    ].copy()

    if _contains_unsupported_numeric_types(
        momentum_data["Close"]
    ):
        return _invalid(
            "Underlying Close contains Boolean or complex values."
        )

    try:
        momentum_data["Close"] = pd.to_numeric(
            momentum_data["Close"],
            errors="coerce"
        )
    except (TypeError, ValueError):
        return _invalid(
            "Underlying Close could not be converted to numeric."
        )

    if momentum_data["Close"].isnull().any():
        return _invalid(
            "Underlying history contains null or invalid "
            "Close values."
        )

    try:
        close_values = momentum_data[
            ["Close"]
        ].to_numpy(dtype="float64")

        if not np.isfinite(close_values).all():
            return _invalid(
                "Underlying history contains non-finite Close values."
            )

    except (TypeError, ValueError, OverflowError):
        return _invalid(
            "Underlying Close contains values that cannot be "
            "validated as finite numbers."
        )

    if (momentum_data["Close"] <= 0).any():
        return _invalid(
            "Underlying Close prices must be greater than zero."
        )

    momentum_data = momentum_data.reset_index(
        drop=True
    )

    return {
        "Status": "READY",
        "Data Status": "VALID",
        "Bars": len(momentum_data),
        "Columns": ["Close"],
        "Momentum Data": momentum_data,
        "Reasons": [
            "Underlying Close history passed strict validation."
        ]
    }
