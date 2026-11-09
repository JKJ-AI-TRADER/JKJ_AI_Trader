"""
JKJ AI Trader
Intraday Option Opportunity Decision V8

Purpose:
Combine momentum and candidate-enrichment information into a
strictly validated pre-entry opportunity decision.

This module does NOT:
- place orders
- connect to Zerodha
- modify main.py
- modify the existing Momentum Engine
- replace the Entry Gate
"""

import math


SUPPORTED_UNDERLYINGS = {
    "NIFTY",
    "BANKNIFTY",
    "SENSEX",
}

MOMENTUM_STATUSES = {
    "STRONG MOMENTUM",
    "DEVELOPING",
    "NO TRADE",
}

ALIGNMENT_STATUSES = {
    "SUPPORTIVE",
    "AGAINST",
    "MIXED",
}

LIQUIDITY_STATUSES = {
    "EXCELLENT",
    "GOOD",
    "ACCEPTABLE",
    "POOR",
    "PENDING",
}

ECONOMIC_STATUSES = {
    "VIABLE",
    "NOT VIABLE",
    "PENDING",
}

UNDERLYING_MOMENTUM_STATUSES = {
    "HEALTHY",
    "OVEREXTENDED",
    "WEAK",
    "MIXED",
}


def _invalid(reason):
    return {
        "Status": "INVALID",
        "Decision": "NO TRADE",
        "Reasons": [reason],
    }


def _is_finite_number(value):
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
    ):
        return False

    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def _decide_option_opportunity(
    momentum_result,
    enrichment_result,
):
    """
    Decide whether an option deserves further entry evaluation.

    Decision levels:
        NO TRADE
        WATCH
        ENTRY CANDIDATE
        STRONG ENTRY CANDIDATE

    The final execution decision remains with the Entry Gate.
    """

    # ---------------------------------------------------------
    # INPUT STRUCTURE
    # ---------------------------------------------------------

    if not isinstance(momentum_result, dict):
        return _invalid(
            "Momentum result must be a dictionary."
        )

    if not isinstance(enrichment_result, dict):
        return _invalid(
            "Enrichment result must be a dictionary."
        )

    # ---------------------------------------------------------
    # ENRICHMENT STATUS
    # ---------------------------------------------------------

    if "Status" not in enrichment_result:
        return _invalid(
            "Enrichment Status is missing."
        )

    enrichment_status = enrichment_result["Status"]

    if not isinstance(enrichment_status, str):
        return _invalid(
            "Enrichment Status must be a string."
        )

    if enrichment_status == "INVALID":
        return _invalid(
            "Candidate enrichment returned INVALID status."
        )

    if enrichment_status != "READY":
        return _invalid(
            "Enrichment Status is unsupported."
        )

    # ---------------------------------------------------------
    # MULTI-INDEX IDENTITY
    # ---------------------------------------------------------

    momentum_underlying = momentum_result.get("Underlying")
    enrichment_underlying = enrichment_result.get("Underlying")

    if (
        not isinstance(momentum_underlying, str)
        or not momentum_underlying.strip()
    ):
        return _invalid(
            "Momentum underlying identity is missing or invalid."
        )

    if (
        not isinstance(enrichment_underlying, str)
        or not enrichment_underlying.strip()
    ):
        return _invalid(
            "Enrichment underlying identity is missing or invalid."
        )

    momentum_underlying = momentum_underlying.strip().upper()
    enrichment_underlying = enrichment_underlying.strip().upper()

    if momentum_underlying not in SUPPORTED_UNDERLYINGS:
        return _invalid(
            "Unsupported momentum underlying identity."
        )

    if enrichment_underlying not in SUPPORTED_UNDERLYINGS:
        return _invalid(
            "Unsupported enrichment underlying identity."
        )

    if momentum_underlying != enrichment_underlying:
        return _invalid(
            "Momentum and enrichment underlying identities do not match."
        )

    # ---------------------------------------------------------
    # REQUIRED MOMENTUM FIELDS
    # ---------------------------------------------------------

    required_momentum_fields = (
        "Momentum Score",
        "Momentum Status",
        "Trade Candidate",
        "Exhaustion Score",
    )

    for field in required_momentum_fields:
        if field not in momentum_result:
            return _invalid(
                f"Required momentum field is missing: {field}."
            )

    momentum_score = momentum_result["Momentum Score"]
    momentum_status = momentum_result["Momentum Status"]
    trade_candidate = momentum_result["Trade Candidate"]
    exhaustion_score = momentum_result["Exhaustion Score"]

    if not _is_finite_number(momentum_score):
        return _invalid(
            "Momentum Score must be a finite numeric value."
        )

    if not 0 <= momentum_score <= 100:
        return _invalid(
            "Momentum Score must be between 0 and 100."
        )

    if not _is_finite_number(exhaustion_score):
        return _invalid(
            "Exhaustion Score must be a finite numeric value."
        )

    if not -15 <= exhaustion_score <= 0:
        return _invalid(
            "Exhaustion Score must be between -15 and 0."
        )

    if not isinstance(trade_candidate, bool):
        return _invalid(
            "Trade Candidate must be a Boolean."
        )

    if (
        not isinstance(momentum_status, str)
        or momentum_status not in MOMENTUM_STATUSES
    ):
        return _invalid(
            "Momentum Status is missing or unsupported."
        )

    # ---------------------------------------------------------
    # MOMENTUM CONSISTENCY
    # ---------------------------------------------------------

    if trade_candidate and (
        momentum_status != "STRONG MOMENTUM"
        or momentum_score < 80
    ):
        return _invalid(
            "Trade Candidate contradicts momentum status or score."
        )

    if momentum_status == "STRONG MOMENTUM" and (
        not trade_candidate
        or momentum_score < 80
    ):
        return _invalid(
            "Strong momentum status contradicts candidate qualification."
        )

    if momentum_status == "DEVELOPING" and (
        trade_candidate
        or not 65 <= momentum_score < 80
    ):
        return _invalid(
            "Developing momentum status contradicts score or candidate flag."
        )

    if momentum_status == "NO TRADE" and trade_candidate:
        return _invalid(
            "NO TRADE momentum status cannot have a true candidate flag."
        )

    # ---------------------------------------------------------
    # REQUIRED ENRICHMENT FIELDS
    # ---------------------------------------------------------

    required_enrichment_fields = (
        "Option Alignment",
        "Liquidity Status",
        "Economic Status",
        "Underlying Momentum",
    )

    for field in required_enrichment_fields:
        if field not in enrichment_result:
            return _invalid(
                f"Required enrichment field is missing: {field}."
            )

    alignment = enrichment_result["Option Alignment"]
    liquidity_status = enrichment_result["Liquidity Status"]
    economic_status = enrichment_result["Economic Status"]
    underlying_momentum = enrichment_result["Underlying Momentum"]

    if not isinstance(alignment, str) or alignment not in ALIGNMENT_STATUSES:
        return _invalid(
            "Option Alignment is missing or unsupported."
        )

    if not isinstance(liquidity_status, str) or liquidity_status not in LIQUIDITY_STATUSES:
        return _invalid(
            "Liquidity Status is missing or unsupported."
        )

    if not isinstance(economic_status, str) or economic_status not in ECONOMIC_STATUSES:
        return _invalid(
            "Economic Status is missing or unsupported."
        )

    if not isinstance(underlying_momentum, str) or underlying_momentum not in UNDERLYING_MOMENTUM_STATUSES:
        return _invalid(
            "Underlying Momentum is missing or unsupported."
        )

    # ---------------------------------------------------------
    # HARD SAFETY CHECKS
    # ---------------------------------------------------------

    if not trade_candidate:
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Confidence": 90,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Momentum score is below the entry-candidate "
                "threshold."
            ],
        }

    if momentum_score < 80:
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Confidence": 90,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Momentum score is below 80."
            ],
        }

    if exhaustion_score <= -13:
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Confidence": 100,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Severe exhaustion blocks a fresh option entry."
            ],
        }

    if alignment == "AGAINST":
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Confidence": 90,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Option momentum is moving against the "
                "underlying direction."
            ],
        }

    if liquidity_status == "POOR":
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Confidence": 100,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Poor liquidity is not acceptable for entry."
            ],
        }

    if economic_status == "NOT VIABLE":
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Confidence": 100,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Trade economics are not viable."
            ],
        }

    # ---------------------------------------------------------
    # INFORMATION PENDING
    # ---------------------------------------------------------

    pending_items = []

    if liquidity_status == "PENDING":
        pending_items.append(
            "Live spread/liquidity confirmation is required."
        )

    if economic_status == "PENDING":
        pending_items.append(
            "Profit potential and risk/reward confirmation "
            "are required."
        )

    if len(pending_items) > 0:
        return {
            "Status": "READY",
            "Decision": "WATCH",
            "Confidence": 70,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": pending_items,
        }

    # ---------------------------------------------------------
    # CAUTION CONDITIONS
    # ---------------------------------------------------------

    caution_reasons = []

    if exhaustion_score <= -10:
        caution_reasons.append(
            "Strong exhaustion warning is present."
        )

    if alignment == "MIXED":
        caution_reasons.append(
            "Underlying direction is not fully aligned."
        )

    if underlying_momentum == "WEAK":
        caution_reasons.append(
            "Underlying momentum is weak."
        )

    if liquidity_status == "ACCEPTABLE":
        caution_reasons.append(
            "Liquidity is acceptable but not ideal."
        )

    # ---------------------------------------------------------
    # STRONG CANDIDATE
    # ---------------------------------------------------------

    if (
        momentum_score >= 85
        and alignment == "SUPPORTIVE"
        and economic_status == "VIABLE"
        and liquidity_status in (
            "EXCELLENT",
            "GOOD",
        )
        and exhaustion_score > -10
        and underlying_momentum == "HEALTHY"
    ):

        return {
            "Status": "READY",
            "Decision": "STRONG ENTRY CANDIDATE",
            "Confidence": 90,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Strong momentum, supportive underlying, "
                "healthy underlying momentum and viable "
                "trade economics are confirmed."
            ],
        }

    # ---------------------------------------------------------
    # NORMAL ENTRY CANDIDATE
    # ---------------------------------------------------------

    if (
        momentum_score >= 80
        and alignment == "SUPPORTIVE"
        and economic_status == "VIABLE"
        and liquidity_status in (
            "EXCELLENT",
            "GOOD",
            "ACCEPTABLE",
        )
    ):

        if len(caution_reasons) > 0:
            return {
                "Status": "READY",
                "Decision": "ENTRY CANDIDATE",
                "Confidence": 80,
                "Momentum Score": momentum_score,
                "Exhaustion Score": exhaustion_score,
                "Reasons": caution_reasons,
            }

        return {
            "Status": "READY",
            "Decision": "ENTRY CANDIDATE",
            "Confidence": 85,
            "Momentum Score": momentum_score,
            "Exhaustion Score": exhaustion_score,
            "Reasons": [
                "Momentum, underlying alignment, liquidity "
                "and economics support further entry evaluation."
            ],
        }

    # ---------------------------------------------------------
    # DEFAULT
    # ---------------------------------------------------------

    return {
        "Status": "READY",
        "Decision": "WATCH",
        "Confidence": 65,
        "Momentum Score": momentum_score,
        "Exhaustion Score": exhaustion_score,
        "Reasons": [
            "Momentum exists, but all confirmation conditions "
            "for an entry candidate are not yet satisfied."
        ],
    }


# ---------------------------------------------------------
# MULTI-INDEX IDENTITY WRAPPER
# ---------------------------------------------------------

def decide_option_opportunity(
    momentum_result,
    enrichment_result,
):
    """
    Preserve validated underlying identity in every valid decision.

    This is a pre-entry decision only. The Entry Gate remains
    responsible for final execution qualification.
    """

    result = _decide_option_opportunity(
        momentum_result,
        enrichment_result,
    )

    if result.get("Status") != "INVALID":
        if isinstance(enrichment_result, dict):
            underlying = enrichment_result.get("Underlying")
            if isinstance(underlying, str):
                result["Underlying"] = underlying.strip().upper()

    return result
