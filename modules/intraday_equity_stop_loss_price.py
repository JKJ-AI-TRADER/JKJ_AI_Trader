"""
JKJ AI Trader
Intraday Equity Stop-Loss Price V1

Purpose:
Establish an evidence-based stop-loss price for a long
equity intraday position from recent OHLC structure.

Method:
- Use the most recent configurable intraday bars.
- Identify confirmed local swing lows.
- Select the most recent valid swing low below entry.
- Apply a configurable buffer below that structural low.
- Reject the setup when a valid structural stop cannot be established.

This module does NOT:
- calculate position size
- calculate targets
- make entry decisions
- place orders
- open paper trades

Wisdom Before Wealth.
"""

import math


DEFAULT_LOOKBACK_BARS = 20
DEFAULT_SWING_LEFT_BARS = 2
DEFAULT_SWING_RIGHT_BARS = 2
DEFAULT_BUFFER_PERCENTAGE = 0.10


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def evaluate_equity_stop_loss_price(
    price_history,
    entry_price,
    lookback_bars=DEFAULT_LOOKBACK_BARS,
    swing_left_bars=DEFAULT_SWING_LEFT_BARS,
    swing_right_bars=DEFAULT_SWING_RIGHT_BARS,
    buffer_percentage=DEFAULT_BUFFER_PERCENTAGE,
):
    """
    Establish a structural stop-loss price for a long equity
    intraday position.

    price_history must contain a Low column and should contain
    validated OHLCV intraday data.

    The selected structural low must be below entry price.
    """

    if price_history is None:
        return {
            "Status": "REJECTED",
            "Reason": "Price History is required.",
        }

    required_columns = {"Low"}

    if not required_columns.issubset(price_history.columns):
        return {
            "Status": "REJECTED",
            "Reason": "Price History must contain a Low column.",
        }

    if not _is_finite_number(entry_price) or entry_price <= 0:
        return {
            "Status": "REJECTED",
            "Reason": "Entry Price must be a finite number greater than zero.",
        }

    integer_parameters = {
        "Lookback Bars": lookback_bars,
        "Swing Left Bars": swing_left_bars,
        "Swing Right Bars": swing_right_bars,
    }

    for field, value in integer_parameters.items():
        if isinstance(value, bool) or not isinstance(value, int):
            return {
                "Status": "REJECTED",
                "Reason": f"{field} must be an integer.",
            }

        if value <= 0:
            return {
                "Status": "REJECTED",
                "Reason": f"{field} must be greater than zero.",
            }

    if (
        not _is_finite_number(buffer_percentage)
        or buffer_percentage < 0
    ):
        return {
            "Status": "REJECTED",
            "Reason": "Buffer Percentage must be a finite non-negative number.",
        }

    history = price_history.tail(lookback_bars).copy()

    minimum_required_bars = (
        swing_left_bars + swing_right_bars + 1
    )

    if len(history) < minimum_required_bars:
        return {
            "Status": "INSUFFICIENT_PRICE_HISTORY",
            "Reason": (
                f"At least {minimum_required_bars} bars are required "
                "to identify a confirmed swing low."
            ),
            "Bars Available": len(history),
        }

    history = history.dropna(subset=["Low"])

    if len(history) < minimum_required_bars:
        return {
            "Status": "INSUFFICIENT_VALID_PRICE_HISTORY",
            "Reason": (
                "Insufficient valid Low prices remain after removing "
                "missing observations."
            ),
            "Bars Available": len(history),
        }

    low_values = history["Low"].tolist()

    swing_lows = []

    start_index = swing_left_bars
    end_index = len(low_values) - swing_right_bars

    for index in range(start_index, end_index):
        current_low = low_values[index]

        left_values = low_values[
            index - swing_left_bars:index
        ]

        right_values = low_values[
            index + 1:index + 1 + swing_right_bars
        ]

        if (
            current_low < min(left_values)
            and current_low <= min(right_values)
        ):
            swing_lows.append(current_low)

    valid_swing_lows = [
        low
        for low in swing_lows
        if _is_finite_number(low)
        and low > 0
        and low < entry_price
    ]

    if not valid_swing_lows:
        return {
            "Status": "STOP_NOT_ESTABLISHED",
            "Reason": (
                "No confirmed structural low below the entry price "
                "was identified."
            ),
            "Entry Price": entry_price,
            "Lookback Bars": lookback_bars,
            "Swing Lows Found": len(swing_lows),
        }

    structural_low = valid_swing_lows[-1]

    buffer_multiplier = 1 + (buffer_percentage / 100.0)

    stop_price = structural_low / buffer_multiplier

    stop_distance = entry_price - stop_price

    if stop_price <= 0:
        return {
            "Status": "STOP_REJECTED",
            "Reason": "Calculated stop price must be greater than zero.",
        }

    if stop_price >= entry_price:
        return {
            "Status": "STOP_REJECTED",
            "Reason": "Calculated stop price must be below entry price.",
        }

    if stop_distance <= 0:
        return {
            "Status": "STOP_REJECTED",
            "Reason": "Stop distance must be greater than zero.",
        }

    return {
        "Status": "STOP_VALIDATED",
        "Entry Price": float(entry_price),
        "Structural Low": float(structural_low),
        "Buffer Percentage": float(buffer_percentage),
        "Stop Price": round(float(stop_price), 2),
        "Stop Distance": float(stop_distance),
        "Lookback Bars": lookback_bars,
        "Swing Left Bars": swing_left_bars,
        "Swing Right Bars": swing_right_bars,
        "Swing Lows Found": len(swing_lows),
    }
