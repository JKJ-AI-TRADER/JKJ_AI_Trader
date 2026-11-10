"""
JKJ AI Trader
Intraday Option Momentum Scanner V6

Purpose:
Evaluate multiple option histories using the existing
Intraday Momentum Engine and rank valid opportunities.

Supports:
- NIFTY
- BANKNIFTY
- SENSEX

This module does NOT:
- place orders
- connect to Zerodha
- make BUY/SELL decisions
- modify main.py
- modify the existing Momentum Engine
"""

import math

from modules.intraday_momentum_engine import (
    analyse_intraday_momentum
)

SUPPORTED_UNDERLYINGS = (
    "NIFTY",
    "BANKNIFTY",
    "SENSEX",
)


def _reject(trading_symbol, reason, underlying=None):
    result = {
        "Trading Symbol": trading_symbol,
        "Reasons": [reason],
    }

    if underlying is not None:
        result["Underlying"] = underlying

    return result



def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def scan_option_momentum(
    option_histories,
    option_context=None,
):
    """
    Scan and rank option histories with explicit index identity.

    Candidates with missing or unsupported identity, invalid
    engine output, or invalid momentum scores are rejected
    individually. Other valid candidates continue to be scanned.
    """

    # ---------------------------------------------------------
    # INPUT VALIDATION
    # ---------------------------------------------------------

    if not isinstance(option_histories, dict):
        return {
            "Status": "INVALID",
            "Scanned Count": 0,
            "Result Count": 0,
            "Rejected Count": 0,
            "Ranked Opportunities": [],
            "Rejected Candidates": [],
            "Reasons": [
                "Option histories must be a dictionary."
            ],
        }

    if not option_histories:
        return {
            "Status": "INVALID",
            "Scanned Count": 0,
            "Result Count": 0,
            "Rejected Count": 0,
            "Ranked Opportunities": [],
            "Rejected Candidates": [],
            "Reasons": [
                "At least one option history is required."
            ],
        }

    if option_context is not None and not isinstance(
        option_context,
        dict
    ):
        return {
            "Status": "INVALID",
            "Scanned Count": len(option_histories),
            "Result Count": 0,
            "Rejected Count": 0,
            "Ranked Opportunities": [],
            "Rejected Candidates": [],
            "Reasons": [
                "Option context must be a dictionary."
            ],
        }

    # ---------------------------------------------------------
    # SCAN AND IDENTITY VALIDATION
    # ---------------------------------------------------------

    results = []
    rejected = []

    for trading_symbol, history in option_histories.items():

        if (
            not isinstance(trading_symbol, str)
            or not trading_symbol.strip()
        ):
            rejected.append(
                _reject(
                    trading_symbol,
                    "Trading symbol is missing or invalid."
                )
            )
            continue

        context = {}

        if option_context is not None:
            context = option_context.get(
                trading_symbol,
                {}
            )

        if not isinstance(context, dict):
            rejected.append(
                _reject(
                    trading_symbol,
                    "Option context must be a dictionary."
                )
            )
            continue

        underlying = context.get("Underlying")

        if (
            not isinstance(underlying, str)
            or not underlying.strip()
        ):
            rejected.append(
                _reject(
                    trading_symbol,
                    "Explicit underlying identity is required."
                )
            )
            continue

        underlying = underlying.strip().upper()

        if underlying not in SUPPORTED_UNDERLYINGS:
            rejected.append(
                _reject(
                    trading_symbol,
                    f"Unsupported underlying: {underlying}.",
                    underlying
                )
            )
            continue

        # -----------------------------------------------------
        # MOMENTUM ENGINE
        # -----------------------------------------------------

        try:
            momentum_result = analyse_intraday_momentum(
                history
            )
        except Exception as exc:
            rejected.append(
                _reject(
                    trading_symbol,
                    f"Momentum analysis failed: {type(exc).__name__}.",
                    underlying
                )
            )
            continue

        if not isinstance(momentum_result, dict):
            rejected.append(
                _reject(
                    trading_symbol,
                    "Momentum engine returned an invalid result.",
                    underlying
                )
            )
            continue

        momentum_score = momentum_result.get(
            "Momentum Score"
        )

        if not _is_finite_number(momentum_score):
            rejected.append(
                _reject(
                    trading_symbol,
                    "Momentum score is missing or not a finite number.",
                    underlying
                )
            )
            continue

        momentum_status = momentum_result.get(
            "Momentum Status"
        )
        trade_candidate = momentum_result.get(
            "Trade Candidate"
        )
        exhaustion_score = momentum_result.get(
            "Exhaustion Penalty"
        )
        reasons = momentum_result.get("Reasons")
        warnings = momentum_result.get("Warnings")

        if not isinstance(momentum_status, str) or not momentum_status.strip():
            rejection_reason = "Momentum status is missing or invalid."
        elif not isinstance(trade_candidate, bool):
            rejection_reason = "Trade Candidate must be a Boolean."
        elif not _is_finite_number(exhaustion_score):
            rejection_reason = "Exhaustion penalty must be a finite number."
        elif not -15 <= exhaustion_score <= 0:
            rejection_reason = (
                "Exhaustion penalty must be between -15 and 0."
            )
        elif not isinstance(reasons, list):
            rejection_reason = "Momentum Reasons must be a list."
        elif not isinstance(warnings, list):
            rejection_reason = "Momentum Warnings must be a list."
        else:
            rejection_reason = None

        if rejection_reason is not None:
            rejected.append(
                _reject(
                    trading_symbol,
                    rejection_reason,
                    underlying
                )
            )
            continue

        result = {
            "Trading Symbol": trading_symbol,
            "Underlying": underlying,
            "Expiry": context.get("Expiry"),
            "Strike": context.get("Strike"),
            "Option Type": context.get("Option Type"),
            "Momentum Score": momentum_score,
            "Momentum Status": momentum_status,
            "Trade Candidate": trade_candidate,
            "Exhaustion Score": exhaustion_score,
            "Reasons": reasons,
            "Warnings": warnings,
        }

        results.append(result)

    # ---------------------------------------------------------
    # RANK
    # ---------------------------------------------------------

    results.sort(
        key=lambda item: item["Momentum Score"],
        reverse=True
    )

    for rank, result in enumerate(
        results,
        start=1
    ):
        result["Rank"] = rank

    # ---------------------------------------------------------
    # STATUS
    # ---------------------------------------------------------

    if results:
        status = "READY"
    elif rejected:
        status = "NO VALID CANDIDATES"
    else:
        status = "NO RESULTS"

    return {
        "Status": status,
        "Scanned Count": len(option_histories),
        "Result Count": len(results),
        "Rejected Count": len(rejected),
        "Ranked Opportunities": results,
        "Rejected Candidates": rejected,
        "Reasons": [
            "Valid options scanned and ranked using the existing "
            "Intraday Momentum Engine.",
            "Candidates without supported explicit index identity "
            "or valid momentum scores were rejected."
        ],
    }
