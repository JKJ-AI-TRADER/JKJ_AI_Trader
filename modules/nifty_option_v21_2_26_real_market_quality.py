"""
JKJ AI Trader
V21.2.26 - Real Market Quality Adapter

Observation-only enrichment of existing candidate records using
the authenticated Zerodha/Kite session.

Safety:
    LIVE_ORDER = False
    PAPER_TRADE = False

This module:
    - reads existing candidate symbols
    - obtains current Zerodha quotes
    - obtains lot size from the existing instrument mapping
    - evaluates capital feasibility
    - preserves the existing momentum Ranking Score
    - does NOT select candidates
    - does NOT authorize trades
    - does NOT place orders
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


def _valid_lot_size(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    if not math.isfinite(number) or number <= 0 or not number.is_integer():
        return 0
    return int(number)


def _positive(value: Any) -> float:
    value = _number(value)
    return value if value > 0 else 0.0


def _finite_number(value: Any):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _market_quality(
    price: float,
    volume: float,
    open_interest: float,
    lot_size: int,
    capital_allocation: float,
) -> str:

    if price <= 0:
        return "INVALID_PRICE"

    if lot_size <= 0:
        return "INVALID_LOT_SIZE"

    if volume <= 0:
        return "NO_VOLUME"

    if open_interest < 0:
        return "INVALID_OPEN_INTEREST"

    lot_cost = price * lot_size

    if lot_cost > capital_allocation:
        return "CAPITAL_INFEASIBLE"

    if volume > 0 and open_interest > 0:
        return "PRACTICALLY_SUPPORTED"

    return "VOLUME_SUPPORTED"


def evaluate_real_quote(
    candidate: Dict[str, Any],
    quote: Dict[str, Any],
    lot_size: int,
    capital_allocation: float = DEFAULT_CAPITAL_ALLOCATION,
) -> Dict[str, Any]:

    if not isinstance(candidate, dict):
        return {
            "Status": "INVALID_CANDIDATE",
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    if not isinstance(quote, dict):
        return {
            "Status": "INVALID_QUOTE",
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    symbol = candidate.get("Trading Symbol")

    if not isinstance(symbol, str) or not symbol.strip():
        return {
            "Status": "INVALID_CANDIDATE_IDENTITY",
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    price = _positive(
        quote.get("Current Price", quote.get("last_price"))
    )

    volume = _positive(
        quote.get("Volume", quote.get("volume"))
    )

    raw_open_interest = quote.get(
        "Open Interest",
        quote.get("oi"),
    )
    open_interest_value = _finite_number(raw_open_interest)
    open_interest = (
        open_interest_value
        if open_interest_value is not None
        else -1.0
    )

    lot_size = _valid_lot_size(lot_size)

    capital = _number(capital_allocation)

    if capital <= 0:
        capital = DEFAULT_CAPITAL_ALLOCATION

    lot_cost = price * lot_size if price > 0 and lot_size > 0 else 0.0

    capital_feasible = (
        lot_cost > 0 and lot_cost <= capital
    )

    if price < 25:
        price_band = "LOW_PREMIUM"
    else:
        price_band = "NORMAL_PREMIUM"

    quality = _market_quality(
        price,
        volume,
        open_interest,
        lot_size,
        capital,
    )

    return {
        "Status": "REAL_MARKET_QUALITY_EVALUATED",

        "Trading Symbol": symbol,
        "Underlying": candidate.get("Underlying"),
        "Exchange": candidate.get("Exchange"),
        "Instrument Token": candidate.get("Instrument Token"),
        "Expiry": candidate.get("Expiry"),
        "Strike": candidate.get("Strike"),
        "Option Type": candidate.get("Option Type"),

        "Current Price": price,
        "Volume": volume,
        "Open Interest": open_interest,
        "Lot Size": lot_size,

        "Lot Cost": lot_cost,
        "Capital Allocation": capital,
        "Capital Feasible": capital_feasible,

        "Price Band": price_band,
        "Market Quality": quality,

        # Existing momentum evidence preserved.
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

        # Safety.
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }



def evaluate_b2_market_quality(
    detailed_evidence: Dict[str, Any],
    capital_allocation: float = DEFAULT_CAPITAL_ALLOCATION,
) -> Dict[str, Any]:
    """
    Evaluate market quality directly from completed V21.2.22-B.2
    detailed evidence.

    Observation-only:
        - does not select candidates
        - does not reject candidates
        - does not authorize trades
        - does not place paper/live orders
    """

    if not isinstance(detailed_evidence, dict):
        return {
            "Status": "INVALID_B2_EVIDENCE",
            "Candidates": [],
            "Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
            "Decision Permission": False,
        }

    observations = detailed_evidence.get("Observations", {})

    if not isinstance(observations, dict):
        return {
            "Status": "INVALID_B2_OBSERVATIONS",
            "Candidates": [],
            "Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
            "Decision Permission": False,
        }

    evaluated = []

    for symbol, records in observations.items():

        if not isinstance(records, list) or not records:
            continue

        latest = records[-1]

        if not isinstance(latest, dict):
            continue

        result = evaluate_real_quote(
            candidate=latest,
            quote=latest,
            lot_size=latest.get(
                "Lot Size",
                latest.get("lot_size", 0),
            ),
            capital_allocation=capital_allocation,
        )

        result["B.2 Observation Count"] = len(records)
        result["B.2 Latest Timestamp"] = latest.get("Timestamp")
        result["B.2 Previous Close"] = latest.get("Previous Close")
        result["B.2 Last Trade Time"] = latest.get(
            "Last Trade Time"
        )

        evaluated.append(result)

    result = {
        "Status": (
            "B2_MARKET_QUALITY_COMPLETE"
            if evaluated
            else "B2_MARKET_QUALITY_INCOMPLETE"
        ),
        "Candidates": evaluated,
        "Candidate Count": len(evaluated),
        "Capital Allocation": capital_allocation,
        "Live Order": False,
        "Paper Trade": False,
        "Trade Authorization": False,
        "Decision Permission": False,
    }

    if not evaluated:
        result["Reason"] = "No usable B.2 observations were evaluated."

    return result

def evaluate_candidate_quotes(
    kite: Any,
    candidates: List[Dict[str, Any]],
    instrument_map: Dict[str, Dict[str, Any]],
    capital_allocation: float = DEFAULT_CAPITAL_ALLOCATION,
) -> Dict[str, Any]:

    if not isinstance(candidates, list):
        return {
            "Status": "INVALID_CANDIDATES",
            "Candidates": [],
            "Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    if not isinstance(instrument_map, dict):
        return {
            "Status": "INVALID_INSTRUMENT_MAP",
            "Candidates": [],
            "Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    symbols = []

    for candidate in candidates:
        symbol = candidate.get("Trading Symbol")

        if isinstance(symbol, str) and symbol.strip():
            symbols.append(symbol)

    symbols = list(dict.fromkeys(symbols))

    if not symbols:
        return {
            "Status": "NO_VALID_SYMBOLS",
            "Candidates": [],
            "Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    # Zerodha requires exchange-qualified quote keys for option contracts.
    # Build requests from each candidate's actual exchange.
    quote_requests = []

    for candidate in candidates:
        symbol = candidate.get("Trading Symbol")
        exchange = candidate.get("Exchange")

        if (
            isinstance(symbol, str)
            and symbol.strip()
            and isinstance(exchange, str)
            and exchange.strip()
        ):
            quote_requests.append(
                f"{exchange.strip()}:{symbol.strip()}"
            )
        elif isinstance(symbol, str) and symbol.strip():
            quote_requests.append(symbol.strip())

    quote_requests = list(dict.fromkeys(quote_requests))

    try:
        quotes = kite.quote(quote_requests)
    except Exception as exc:
        return {
            "Status": "QUOTE_ERROR",
            "Error": repr(exc),
            "Candidates": [],
            "Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
            "Trade Authorization": False,
        }

    # Normalize Zerodha quote keys so both:
    #   NFO:SYMBOL
    # and:
    #   SYMBOL
    # resolve to the same quote record.
    normalized_quotes = {}

    for quote_key, quote_value in quotes.items():
        if not isinstance(quote_value, dict):
            continue

        normalized_quotes[quote_key] = quote_value

        if isinstance(quote_key, str) and ":" in quote_key:
            plain_symbol = quote_key.split(":", 1)[1]
            normalized_quotes.setdefault(
                plain_symbol,
                quote_value,
            )

    evaluated = []

    for candidate in candidates:

        symbol = candidate.get("Trading Symbol")

        if not isinstance(symbol, str):
            continue

        # Zerodha quote responses use exchange-prefixed keys
        # such as "NFO:NIFTY26D0125150PE", while candidate
        # records may carry only the Trading Symbol.
        quote = normalized_quotes.get(symbol)

        if not isinstance(quote, dict):
            exchange = candidate.get("Exchange")
            if isinstance(exchange, str) and exchange.strip():
                quote = normalized_quotes.get(
                    f"{exchange.strip()}:{symbol}"
                )

        if not isinstance(quote, dict):
            evaluated.append({
                "Status": "QUOTE_NOT_FOUND",
                "Trading Symbol": symbol,
                "Trade Authorization": False,
                "Decision Permission": False,
                "Paper Trade": False,
                "Live Order": False,
            })
            continue

        instrument = instrument_map.get(symbol, {})

        lot_size = instrument.get(
            "Lot Size",
            instrument.get("lot_size", 0),
        )

        evaluated.append(
            evaluate_real_quote(
                candidate=candidate,
                quote=quote,
                lot_size=lot_size,
                capital_allocation=capital_allocation,
            )
        )

    return {
        "Status": "REAL_MARKET_QUALITY_COMPLETE",
        "Candidates": evaluated,
        "Candidate Count": len(evaluated),
        "Capital Allocation": capital_allocation,

        # Explicit safety.
        "Live Order": False,
        "Paper Trade": False,
        "Trade Authorization": False,
        "Decision Permission": False,
    }


def print_real_market_quality_report(
    result: Dict[str, Any],
) -> None:

    print()
    print("=" * 125)
    print("V21.2.26 REAL MARKET QUALITY")
    print("=" * 125)

    print("Status:", result.get("Status"))
    print("Candidate Count:", result.get("Candidate Count", 0))
    print(
        "Safety:",
        "LIVE_ORDER=False | PAPER_TRADE=False | "
        "TRADE_AUTHORIZATION=False",
    )

    for item in result.get("Candidates", []):

        print()
        print(
            f"{item.get('Trading Symbol')} | "
            f"Price={item.get('Current Price', 0):.2f} | "
            f"Volume={item.get('Volume', 0):.0f} | "
            f"OI={item.get('Open Interest', 0):.0f} | "
            f"Lot={item.get('Lot Size', 0)} | "
            f"LotCost={item.get('Lot Cost', 0):.2f} | "
            f"Band={item.get('Price Band')} | "
            f"Quality={item.get('Market Quality')}"
        )

        print(
            f"  Momentum: "
            f"Move={item.get('Recent Movement %', 0):.2f}% | "
            f"Velocity={item.get('Velocity %/sec', 0):.6f} | "
            f"Acceleration={item.get('Acceleration %/sec2', 0):.6f} | "
            f"RankingScore={item.get('Ranking Score', 0):.4f}"
        )

        print(
            f"  Capital Feasible={item.get('Capital Feasible')} | "
            f"Trade Authorization={item.get('Trade Authorization')}"
        )
