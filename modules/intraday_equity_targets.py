"""
JKJ AI Trader
Intraday Equity Target Prices V1

Purpose:
Calculate evidence-based intraday target prices for a long
equity position using the validated entry price and structural
stop-loss price.

Method:
- Calculate the initial risk distance (1R).
- Target 1 = Entry + 1R.
- Target 2 = Entry + 2R.
- Target 3 = Entry + 3R.

This module does NOT:
- calculate position size
- make entry decisions
- place orders
- open paper trades
- monitor positions

Wisdom Before Wealth.
"""

import math


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def evaluate_equity_targets(
    entry_price,
    stop_loss_price,
):
    """
    Calculate intraday equity targets using a 1R/2R/3R
    risk-reward framework.

    For a long position:
        risk_distance = entry_price - stop_loss_price
        target_1 = entry_price + risk_distance
        target_2 = entry_price + (2 * risk_distance)
        target_3 = entry_price + (3 * risk_distance)
    """

    if (
        not _is_finite_number(entry_price)
        or entry_price <= 0
    ):
        return {
            "Status": "REJECTED",
            "Reason": "Entry Price must be a finite number greater than zero.",
        }

    if (
        not _is_finite_number(stop_loss_price)
        or stop_loss_price <= 0
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Stop Loss Price must be a finite number greater than zero."
            ),
        }

    if stop_loss_price >= entry_price:
        return {
            "Status": "REJECTED",
            "Reason": (
                "Stop Loss Price must be below Entry Price "
                "for a long equity position."
            ),
        }

    risk_distance = entry_price - stop_loss_price

    if risk_distance <= 0:
        return {
            "Status": "REJECTED",
            "Reason": "Risk Distance must be greater than zero.",
        }

    target_1 = entry_price + risk_distance
    target_2 = entry_price + (2 * risk_distance)
    target_3 = entry_price + (3 * risk_distance)

    if (
        target_1 <= entry_price
        or target_2 <= target_1
        or target_3 <= target_2
    ):
        return {
            "Status": "TARGETS_REJECTED",
            "Reason": "Calculated targets must increase above Entry Price.",
        }

    return {
        "Status": "TARGETS_VALIDATED",
        "Entry Price": float(entry_price),
        "Stop Loss Price": float(stop_loss_price),
        "Risk Distance (1R)": float(risk_distance),
        "Target 1 (1R)": round(float(target_1), 2),
        "Target 2 (2R)": round(float(target_2), 2),
        "Target 3 (3R)": round(float(target_3), 2),
    }
