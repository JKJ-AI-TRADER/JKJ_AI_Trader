"""
JKJ AI Trader
V21.2.22-B.2 Developing Momentum Enrichment

Read-only diagnostic layer.

Safety:
    - No BUY/SELL decisions
    - No entry authorization
    - No paper trades
    - No live orders
    - Does not modify V12.6 / C / D / D.1
"""

from __future__ import annotations

from typing import Any, Dict, List

from modules.nifty_option_developing_momentum_classifier import (
    classify_developing_momentum,
)


def _extract_prices(observations: List[Dict[str, Any]]) -> List[float]:
    prices: List[float] = []

    for observation in observations:
        value = observation.get("Current Price")

        try:
            price = float(value)
        except (TypeError, ValueError):
            continue

        if price > 0:
            prices.append(price)

    return prices


def _price_directions(prices: List[float]) -> List[str]:
    directions: List[str] = []

    for previous, current in zip(prices, prices[1:]):
        if current > previous:
            directions.append("UP")
        elif current < previous:
            directions.append("DOWN")
        else:
            directions.append("FLAT")

    return directions


def _net_movement_percent(prices: List[float]) -> float:
    if len(prices) < 2:
        return 0.0

    first = prices[0]

    if first <= 0:
        return 0.0

    return ((prices[-1] - first) / first) * 100.0


def _consecutive_latest_up(directions: List[str]) -> int:
    count = 0

    for direction in reversed(directions):
        if direction != "UP":
            break
        count += 1

    return count


def analyze_b2_observation_history(
    trading_symbol: str,
    observations: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Analyze a B.2 observation history.

    This is enrichment only. It does not authorize trading.
    """

    prices = _extract_prices(observations)
    directions = _price_directions(prices)
    net_change_pct = _net_movement_percent(prices)

    classification = classify_developing_momentum(
        directions,
        net_change_pct,
    )

    return {
        "Trading Symbol": trading_symbol,
        "Observation Count": len(observations),
        "Valid Price Count": len(prices),
        "Prices": prices,
        "Directions": directions,
        "Net Movement %": round(net_change_pct, 4),
        "Latest Direction": directions[-1] if directions else None,
        "Consecutive Latest UP": _consecutive_latest_up(directions),
        "Developing Momentum Classification": classification,

        # Explicitly informational only.
        "V12.6 Persistence": (
            classification == "CONFIRMED_UP"
            if classification != "NO_DATA"
            else False
        ),

        "Entry Authorization": "NOT EVALUATED",
        "Paper Trade": False,
        "Live Order": False,
    }


def analyze_b2_developing_momentum(
    observations_by_symbol: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Any]:
    """
    Analyze all B.2 candidate observation histories.

    No candidate is authorized for entry.
    """

    results: Dict[str, Any] = {}

    for trading_symbol, observations in observations_by_symbol.items():
        results[trading_symbol] = analyze_b2_observation_history(
            trading_symbol,
            observations,
        )

    return {
        "Status": "B2_DEVELOPING_MOMENTUM_ANALYZED",
        "Candidate Count": len(results),
        "Results": results,
        "Entry Authorization": "NOT EVALUATED",
        "Paper Trade": False,
        "Live Order": False,
    }


def analyze_completed_b2_result(
    b2_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Adapt the completed B.2 detailed-evidence result into the
    developing-momentum enrichment layer.

    Expected B.2 structure:

        {
            "Observations": {
                "TRADING_SYMBOL": [
                    {...},
                    {...},
                ]
            }
        }
    """

    observations_by_symbol = b2_result.get("Observations", {})

    if not isinstance(observations_by_symbol, dict):
        return {
            "Status": "B2_DEVELOPING_MOMENTUM_NO_OBSERVATIONS",
            "Candidate Count": 0,
            "Results": {},
            "Entry Authorization": "NOT EVALUATED",
            "Paper Trade": False,
            "Live Order": False,
        }

    return analyze_b2_developing_momentum(
        observations_by_symbol,
    )


if __name__ == "__main__":
    print("=== JKJ V21.2.22-B.2 DEVELOPING MOMENTUM ===")
    print("Mode: READ-ONLY DIAGNOSTIC")
    print("Entry Authorization: NOT EVALUATED")
    print("Paper Trade: False")
    print("Live Order: False")
