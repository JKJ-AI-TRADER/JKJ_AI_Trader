"""
JKJ AI Trader
V21.2.26 - Candidate Market Quality

Purpose:
    Add practical market-quality evidence to preliminary observational
    candidates without changing the existing momentum Ranking Score.

Safety:
    - Observation only
    - No BUY/SELL decisions
    - No live orders
    - No paper trades
    - No position sizing
    - No trade authorization

Important:
    A low-premium option is NOT rejected merely because its premium is low.
    Market quality is evaluated using price, volume, open interest and
    whole-lot capital feasibility.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List


LIVE_ORDER = False
PAPER_TRADE = False

from modules.nifty_option_capital_policy import DEFAULT_CAPITAL_ALLOCATION


def _number(value: Any) -> float:
    try:
        if value is None or isinstance(value, bool):
            return 0.0
        number = float(value)
        return number if math.isfinite(number) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0


def _positive(value: Any) -> float:
    number = _number(value)
    return number if number > 0 else 0.0


def _quality_label(
    current_price: float,
    volume: float,
    open_interest: float,
    lot_size: int,
    capital_allocation: float,
) -> str:
    """
    Observation-only practical quality classification.

    This deliberately does not use a hard premium floor.
    """

    if current_price <= 0:
        return "INVALID_PRICE"

    if lot_size <= 0:
        return "INVALID_LOT_SIZE"

    if volume <= 0:
        return "NO_VOLUME"

    if open_interest < 0:
        return "INVALID_OPEN_INTEREST"

    lot_cost = current_price * lot_size

    if lot_cost > capital_allocation:
        return "CAPITAL_INFEASIBLE"

    if volume > 0 and open_interest > 0:
        return "PRACTICALLY_SUPPORTED"

    if volume > 0:
        return "VOLUME_SUPPORTED"

    return "WATCH"


def evaluate_candidate_market_quality(
    candidate: Dict[str, Any],
    capital_allocation: float = DEFAULT_CAPITAL_ALLOCATION,
) -> Dict[str, Any]:
    """
    Evaluate practical market quality for one already-ranked candidate.

    Expected optional market fields:
        Current Price
        Volume
        Open Interest
        Lot Size

    The candidate's existing Ranking Score is preserved unchanged.

    No trade authorization is produced.
    """

    if not isinstance(candidate, dict):
        return {
            "Status": "INVALID_CANDIDATE",
            "Market Quality": "INVALID",
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    symbol = candidate.get("Trading Symbol")

    if not isinstance(symbol, str) or not symbol.strip():
        return {
            "Status": "INVALID_CANDIDATE_IDENTITY",
            "Market Quality": "INVALID",
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    price = _positive(candidate.get("Current Price"))
    volume = _positive(candidate.get("Volume"))
    open_interest = _number(candidate.get("Open Interest"))

    raw_lot_size = candidate.get("Lot Size")
    try:
        if isinstance(raw_lot_size, bool):
            raise ValueError("Boolean is not a valid lot size")

        numeric_lot_size = float(raw_lot_size)

        if (
            not math.isfinite(numeric_lot_size)
            or numeric_lot_size <= 0
            or not numeric_lot_size.is_integer()
        ):
            lot_size = 0
        else:
            lot_size = int(numeric_lot_size)
    except (TypeError, ValueError, OverflowError):
        lot_size = 0

    capital = _number(capital_allocation)

    if capital <= 0:
        capital = DEFAULT_CAPITAL_ALLOCATION

    lot_cost = (
        price * lot_size
        if price > 0 and lot_size > 0
        else 0.0
    )

    capital_feasible = (
        lot_cost > 0
        and lot_cost <= capital
    )

    quality = _quality_label(
        price,
        volume,
        open_interest,
        lot_size,
        capital,
    )

    # ---------------------------------------------------------
    # Low-premium handling
    # ---------------------------------------------------------
    #
    # No hard rejection based on price.
    #
    # This is intentionally informational so that a ₹0.65 option
    # can remain eligible if its market evidence is strong.
    #
    if price < 25.0:
        price_band = "LOW_PREMIUM"
    else:
        price_band = "NORMAL_PREMIUM"

    return {
        "Status": "MARKET_QUALITY_EVALUATED",
        "Trading Symbol": symbol,
        "Current Price": price,
        "Volume": volume,
        "Open Interest": open_interest,
        "Lot Size": lot_size,
        "Lot Cost": lot_cost,
        "Capital Allocation": capital,
        "Capital Feasible": capital_feasible,
        "Price Band": price_band,
        "Market Quality": quality,

        # Preserve existing momentum evidence.
        "Ranking Score": _number(
            candidate.get("Ranking Score")
        ),
        "Recent Movement %": _number(
            candidate.get("Recent Movement %")
        ),
        "Velocity %/sec": _number(
            candidate.get("Velocity %/sec")
        ),
        "Acceleration %/sec2": _number(
            candidate.get("Acceleration %/sec2")
        ),

        # Explicit safety.
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }


def evaluate_candidate_market_quality_batch(
    candidates: List[Dict[str, Any]],
    capital_allocation: float = DEFAULT_CAPITAL_ALLOCATION,
) -> Dict[str, Any]:
    """
    Evaluate a preliminary candidate pool.

    No ranking is changed here. Results are returned for a later
    selection layer.
    """

    if not isinstance(candidates, list):
        return {
            "Status": "INVALID_CANDIDATE_LIST",
            "Candidates": [],
            "Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    evaluated = []

    for candidate in candidates:
        result = evaluate_candidate_market_quality(
            candidate,
            capital_allocation=capital_allocation,
        )

        if result.get("Status") == "MARKET_QUALITY_EVALUATED":
            evaluated.append(result)

    return {
        "Status": "MARKET_QUALITY_BATCH_COMPLETE",
        "Candidates": evaluated,
        "Candidate Count": len(evaluated),
        "Capital Allocation": capital_allocation,
        "Live Order": False,
        "Paper Trade": False,
        "Trade Authorization": False,
        "Decision Permission": False,
    }


def print_market_quality_report(
    result: Dict[str, Any],
) -> None:
    print()
    print("=" * 120)
    print("V21.2.26 CANDIDATE MARKET QUALITY")
    print("=" * 120)

    print("Status:", result.get("Status"))
    print("Candidates:", result.get("Candidate Count", 0))
    print("Capital Allocation:", result.get("Capital Allocation"))
    print(
        "Safety:",
        "LIVE_ORDER=False | PAPER_TRADE=False | "
        "TRADE_AUTHORIZATION=False",
    )

    candidates = result.get("Candidates", [])

    if not candidates:
        print("No market-quality candidates.")
        return

    print()
    print(
        "RANK | SYMBOL"
        " | PRICE"
        " | LOT"
        " | LOT COST"
        " | VOLUME"
        " | OI"
        " | PRICE BAND"
        " | QUALITY"
    )
    print("-" * 120)

    for rank, item in enumerate(candidates, start=1):
        print(
            f"{rank:>4} | "
            f"{item['Trading Symbol']:<22} | "
            f"{item['Current Price']:>8.2f} | "
            f"{item['Lot Size']:>4} | "
            f"{item['Lot Cost']:>10.2f} | "
            f"{item['Volume']:>10.0f} | "
            f"{item['Open Interest']:>10.0f} | "
            f"{item['Price Band']:<14} | "
            f"{item['Market Quality']}"
        )
