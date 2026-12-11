from dataclasses import dataclass
from typing import List


@dataclass
class DiagnosticResult:
    symbol: str
    prices: List[float]
    directions: List[str]
    net_change_pct: float
    up_intervals: int
    down_intervals: int
    latest_direction: str
    consecutive_latest_up: int
    development_classification: str
    v12_6_persistent: bool
    d_direction_persistence_reject: bool


def direction(previous: float, current: float) -> str:
    if current > previous:
        return "UP"
    if current < previous:
        return "DOWN"
    return "FLAT"


def consecutive_latest_up(directions: List[str]) -> int:
    count = 0
    for value in reversed(directions):
        if value == "UP":
            count += 1
        else:
            break
    return count


def classify_development(directions: List[str], net_change_pct: float) -> str:
    if not directions:
        return "NO_DATA"

    if all(d == "UP" for d in directions):
        return "CONFIRMED_UP"

    latest = directions[-1]

    if latest == "DOWN":
        if "UP" in directions:
            return "FAILED_REVERSAL"
        return "DECLINING"

    if latest == "UP":
        latest_up = consecutive_latest_up(directions)

        # Clean reversal/development:
        # an earlier DOWN regime followed by at least two latest UP intervals.
        if latest_up >= 2:
            first_up_index = len(directions) - latest_up
            before_up = directions[:first_up_index]

            if before_up and all(d == "DOWN" for d in before_up):
                if net_change_pct > 0:
                    return "DEVELOPING_REVERSAL_UP"

            # UP -> DOWN -> UP -> UP is recovery but not a clean reversal.
            if "DOWN" in before_up:
                return "UNSTABLE"

        if "DOWN" in directions:
            return "UNSTABLE"

    return "MIXED"


def analyze(symbol: str, prices: List[float]) -> DiagnosticResult:
    if len(prices) < 2:
        raise ValueError(f"{symbol}: at least 2 prices are required")

    directions = [
        direction(prices[i - 1], prices[i])
        for i in range(1, len(prices))
    ]

    net_change_pct = ((prices[-1] - prices[0]) / prices[0]) * 100.0

    up_intervals = sum(d == "UP" for d in directions)
    down_intervals = sum(d == "DOWN" for d in directions)

    latest = directions[-1]
    latest_up = consecutive_latest_up(directions)

    v12_6_persistent = (
        len(directions) >= 3
        and all(d == directions[0] for d in directions)
        and directions[0] != "FLAT"
    )

    # This reproduces only the D direction/persistence portion.
    # It is NOT a complete reconstruction of the production D gate,
    # which also depends on C reconciliation and V12.6 confirmation evidence.
    d_direction_persistence_reject = not (
        latest == "UP" and v12_6_persistent
    )

    classification = classify_development(
        directions,
        net_change_pct,
    )

    return DiagnosticResult(
        symbol=symbol,
        prices=prices,
        directions=directions,
        net_change_pct=net_change_pct,
        up_intervals=up_intervals,
        down_intervals=down_intervals,
        latest_direction=latest,
        consecutive_latest_up=latest_up,
        development_classification=classification,
        v12_6_persistent=v12_6_persistent,
        d_direction_persistence_reject=d_direction_persistence_reject,
    )


def print_result(result: DiagnosticResult) -> None:
    print()
    print("=" * 72)
    print(f"SYMBOL: {result.symbol}")
    print("=" * 72)
    print(f"Prices:                 {result.prices}")
    print(f"Directions:             {result.directions}")
    print(f"Net movement:           {result.net_change_pct:+.2f}%")
    print(f"UP intervals:           {result.up_intervals}")
    print(f"DOWN intervals:         {result.down_intervals}")
    print(f"Latest direction:       {result.latest_direction}")
    print(f"Latest consecutive UP:  {result.consecutive_latest_up}")
    print(
        f"Development class:     "
        f"{result.development_classification}"
    )
    print(
        f"V12.6 persistent:       "
        f"{result.v12_6_persistent}"
    )
    print(
        f"D direction/persistence reject: "
        f"{result.d_direction_persistence_reject}"
    )


def main() -> None:
    fixtures = {
        # Real B.2 sequences from the 2026-11-30 diagnostic logs.
        "NIFTY26D0125450PE": [20.85, 20.30, 21.55, 23.75],
        "NIFTY26D0125500PE": [27.90, 27.70, 28.95, 31.85],
        "NIFTY26D0125550PE": [37.10, 36.55, 38.15, 41.80],

        # Later failed/rejected sequences.
        "NIFTY26D0125550PE_failed": [30.15, 29.80, 30.00, 29.00],
        "NIFTY26D0125300PE_failed": [7.10, 7.05, 7.10, 6.90],
        "NIFTY26D0125450PE_declining": [16.85, 16.55, 16.50, 16.05],
    }

    print()
    print("JKJ V21.2.22-B DEVELOPING MOMENTUM DIAGNOSTIC")
    print("READ-ONLY — NO ENTRY / PAPER TRADE / LIVE ORDER CHANGES")
    print()

    for symbol, prices in fixtures.items():
        result = analyze(symbol, prices)
        print_result(result)

    print()
    print("=" * 72)
    print("DIAGNOSTIC COMPLETE")
    print("=" * 72)
    print(
        "This diagnostic does not modify V12.6, C, D, D.1, "
        "or entry authorization."
    )


if __name__ == "__main__":
    main()
