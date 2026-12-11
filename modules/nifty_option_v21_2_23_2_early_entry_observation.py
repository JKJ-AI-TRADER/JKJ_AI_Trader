"""
JKJ AI Trader
V21.2.23.2 Early Entry Observation

Purpose:
- Deep-observe the small set of candidates selected by V21.2.23.1.
- Examine whether a developing option move is becoming
  an early-entry candidate.
- Evaluate movement, persistence, acceleration and NIFTY direction.
- Report premium separately for risk review.

Safety:
- NO LIVE ORDERS
- NO PAPER TRADES
- NO BUY / SELL
- NO POSITION SIZING
- NO STOP / TARGET
"""

from datetime import datetime
import math
from zoneinfo import ZoneInfo
from typing import Any, Dict, List
from modules.nifty_option_v21_2_18_baseline_store import load_today_baseline
import time


LIVE_ORDER = False
PAPER_TRADE = False

DEFAULT_OBSERVATIONS = 4
DEFAULT_INTERVAL_SECONDS = 15

# This is deliberately a REVIEW threshold, not a BUY threshold.
DEFAULT_REVIEW_PREMIUM = 100.0


def _now_ist() -> datetime:
    return datetime.now(ZoneInfo("Asia/Kolkata"))


def _is_valid_positive_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return False

    return math.isfinite(number) and number > 0


def _get_nifty_spot(kite) -> float:
    data = kite.ltp(["NSE:NIFTY 50"])

    if not isinstance(data, dict):
        raise RuntimeError("Invalid NIFTY spot response.")

    quote = data.get("NSE:NIFTY 50")

    if not isinstance(quote, dict):
        raise RuntimeError("NIFTY spot quote is missing or invalid.")

    price = quote.get("last_price")

    if not _is_valid_positive_number(price):
        raise RuntimeError("NIFTY spot price is invalid.")

    return float(price)


def _quote_candidates(kite, candidates: List[Dict[str, Any]]):
    symbols = [
        f"NFO:{item['Trading Symbol']}"
        for item in candidates
        if item.get("Trading Symbol")
    ]

    if not symbols:
        return {}

    response = kite.quote(symbols)

    if not isinstance(response, dict):
        raise RuntimeError("Invalid option quote response.")

    return response


def _movement(previous: float, current: float):
    if (
        not _is_valid_positive_number(previous)
        or not _is_valid_positive_number(current)
    ):
        return None

    movement = ((float(current) - float(previous)) / float(previous)) * 100.0

    return movement if math.isfinite(movement) else None


def observe_selected_candidates(
    kite,
    selection_result: Dict[str, Any],
    observation_count: int = DEFAULT_OBSERVATIONS,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    review_premium: float = DEFAULT_REVIEW_PREMIUM,
) -> Dict[str, Any]:

    def integrity_result(
        status: str,
        reason: str,
        initial_nifty=None,
        history=None,
        completed_cycles=0,
        valid_observations=0,
        coverage=None,
        issues=None,
        early_candidates=None,
    ):
        history = history if history is not None else []
        issues = issues if issues is not None else []
        coverage = coverage if coverage is not None else {}
        early_candidates = (
            early_candidates if early_candidates is not None else []
        )

        return {
            "Status": status,
            "Reason": reason,
            "Initial NIFTY Spot": initial_nifty,
            "Candidates Observed": len(candidates) if isinstance(
                candidates, list
            ) else 0,
            "Observation Count": len(history),
            "Observation History": history,
            "Expected Observation Cycles": observation_count,
            "Completed Observation Cycles": completed_cycles,
            "Expected Candidate Observations": (
                len(candidates) * observation_count
                if isinstance(candidates, list) else 0
            ),
            "Valid Candidate Observations": valid_observations,
            "Candidate Coverage": coverage,
            "Observation Integrity": (
                "COMPLETE" if status == "EARLY_ENTRY_OBSERVATION_COMPLETE"
                else "INCOMPLETE"
            ),
            "Observation Integrity Issues": issues,
            "Early Entry Candidates": early_candidates,
            "Review Premium": review_premium,
            "Live Order": False,
            "Paper Trade": False,
        }

    if (
        not isinstance(selection_result, dict)
        or selection_result.get("Status")
        != "DISCOVERY_CANDIDATE_SELECTION_COMPLETE"
    ):
        return {
            "Status": "EARLY_ENTRY_OBSERVATION_REJECTED",
            "Reason": "Invalid V21.2.23.1 selection result.",
            "Live Order": False,
            "Paper Trade": False,
        }

    candidates = selection_result.get("Selected Candidates")

    if (
        isinstance(observation_count, bool)
        or not isinstance(observation_count, int)
        or observation_count < 2
        or isinstance(interval_seconds, bool)
        or not isinstance(interval_seconds, (int, float))
        or not _is_valid_positive_number(review_premium)
    ):
        return {
            "Status": "EARLY_ENTRY_OBSERVATION_REJECTED",
            "Reason": "Invalid observation settings.",
            "Live Order": False,
            "Paper Trade": False,
        }

    try:
        interval_seconds = float(interval_seconds)
        review_premium = float(review_premium)
    except (TypeError, ValueError, OverflowError):
        return {
            "Status": "EARLY_ENTRY_OBSERVATION_REJECTED",
            "Reason": "Invalid observation settings.",
            "Live Order": False,
            "Paper Trade": False,
        }

    if not math.isfinite(interval_seconds) or interval_seconds < 0:
        return {
            "Status": "EARLY_ENTRY_OBSERVATION_REJECTED",
            "Reason": "Invalid observation interval.",
            "Live Order": False,
            "Paper Trade": False,
        }

    if not isinstance(candidates, list) or not candidates:
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_INCOMPLETE",
            "Selected candidate list is empty or invalid.",
            issues=["Selected candidate list is empty or invalid."],
        )

    symbols = [
        item.get("Trading Symbol") if isinstance(item, dict) else None
        for item in candidates
    ]

    if (
        any(
            not isinstance(symbol, str)
            or not symbol.strip()
            or symbol != symbol.strip()
            for symbol in symbols
        )
        or len(set(symbols)) != len(symbols)
    ):
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_REJECTED",
            "Selected candidates contain invalid or duplicate symbols.",
            issues=["Invalid or duplicate candidate symbols."],
        )

    invalid_identity = [
        candidate["Trading Symbol"]
        for candidate in candidates
        if (
            candidate.get("Underlying") != "NIFTY"
            or candidate.get("Exchange") != "NFO"
            or isinstance(candidate.get("Instrument Token"), bool)
            or not isinstance(candidate.get("Instrument Token"), int)
            or candidate.get("Instrument Token") <= 0
        )
    ]

    if invalid_identity:
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_REJECTED",
            "Selected candidates contain invalid broker contract identity.",
            issues=[
                "Invalid NIFTY/NFO contract identity for: "
                + ", ".join(invalid_identity)
            ],
        )

    print()
    print("=" * 70)
    print("V21.2.23.2 EARLY ENTRY OBSERVATION")
    print("=" * 70)
    print(f"Candidates: {len(candidates)}")
    print(f"Observations: {observation_count}")
    print(f"Interval: {interval_seconds} seconds")
    print(f"Premium Review Level: Rs {review_premium:.2f}")
    print("Premium level is REVIEW ONLY — NOT a BUY threshold.")
    print("Live Order: False")
    print("Paper Trade: False")

    # Genuine 09:15 option baseline.
    # IMPORTANT:
    # Never substitute the first V21.2.23.2 observation as the 09:15 baseline.
    try:
        baseline_payload = load_today_baseline()
    except Exception as exc:
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_INCOMPLETE",
            "Genuine 09:15 option baseline could not be loaded.",
            issues=[
                f"09:15 baseline load failed: "
                f"{type(exc).__name__}: {exc}"
            ],
            coverage={symbol: 0 for symbol in symbols},
        )

    if not isinstance(baseline_payload, dict):
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_INCOMPLETE",
            "Genuine 09:15 option baseline is unavailable.",
            issues=["Baseline payload is invalid."],
            coverage={symbol: 0 for symbol in symbols},
        )

    baseline_records = baseline_payload.get("Baseline")

    if not isinstance(baseline_records, list):
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_INCOMPLETE",
            "Genuine 09:15 option baseline records are unavailable.",
            issues=["Baseline records are missing or invalid."],
            coverage={symbol: 0 for symbol in symbols},
        )

    baseline_by_symbol: Dict[str, float] = {}

    for record in baseline_records:
        if not isinstance(record, dict):
            continue

        symbol = record.get("Trading Symbol")
        baseline_price = record.get("9:15 Price")

        if (
            isinstance(symbol, str)
            and symbol.strip()
            and _is_valid_positive_number(baseline_price)
        ):
            baseline_by_symbol[symbol] = float(baseline_price)

    missing_baselines = [
        symbol
        for symbol in symbols
        if symbol not in baseline_by_symbol
    ]

    if missing_baselines:
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_INCOMPLETE",
            "One or more selected candidates have no genuine 09:15 baseline.",
            issues=[
                "Missing genuine 09:15 baseline for: "
                + ", ".join(missing_baselines)
            ],
            coverage={symbol: 0 for symbol in symbols},
        )

    print(
        f"Genuine 09:15 option baselines loaded: "
        f"{len(baseline_by_symbol)}/{len(symbols)} selected candidates"
    )

    issues = []
    observation_history: List[List[Dict[str, Any]]] = []
    previous_prices: Dict[str, float] = {}
    previous_movements: Dict[str, float] = {}
    coverage = {symbol: 0 for symbol in symbols}

    expected_observations = len(candidates) * observation_count
    valid_observations = 0
    completed_cycles = 0

    try:
        initial_nifty = _get_nifty_spot(kite)
    except Exception as exc:
        issues.append(
            f"Initial NIFTY reading failed: {type(exc).__name__}: {exc}"
        )
        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_INCOMPLETE",
            "Initial NIFTY baseline is unavailable.",
            issues=issues,
            coverage=coverage,
        )

    print(f"Initial NIFTY Spot: {initial_nifty:.2f}")

    for cycle in range(1, observation_count + 1):
        cycle_issue_start = len(issues)
        cycle_results = []

        try:
            nifty_spot = _get_nifty_spot(kite)
            nifty_move = _movement(initial_nifty, nifty_spot)

            if nifty_move is None or not math.isfinite(nifty_move):
                raise RuntimeError("NIFTY session movement is invalid.")

            nifty_valid = True
        except Exception as exc:
            nifty_spot = None
            nifty_move = None
            nifty_valid = False
            issues.append(
                f"Cycle {cycle}: NIFTY reading failed: "
                f"{type(exc).__name__}: {exc}"
            )

        try:
            quotes = _quote_candidates(kite, candidates)
            quotes_valid = isinstance(quotes, dict)
        except Exception as exc:
            quotes = {}
            quotes_valid = False
            issues.append(
                f"Cycle {cycle}: option quote request failed: "
                f"{type(exc).__name__}: {exc}"
            )

        if not quotes_valid:
            issues.append(
                f"Cycle {cycle}: option quote response is invalid."
            )

        if nifty_valid and quotes_valid:
            for candidate in candidates:
                symbol = candidate["Trading Symbol"]
                key = f"NFO:{symbol}"
                quote = quotes.get(key)

                if not isinstance(quote, dict):
                    issues.append(
                        f"Cycle {cycle}: missing quote for {symbol}."
                    )
                    continue

                price_value = quote.get("last_price")

                if not _is_valid_positive_number(price_value):
                    issues.append(
                        f"Cycle {cycle}: invalid price for {symbol}."
                    )
                    continue

                price = float(price_value)
                previous = previous_prices.get(symbol)

                move = None
                acceleration = None

                if previous is not None:
                    move = _movement(previous, price)

                    if move is None or not math.isfinite(move):
                        issues.append(
                            f"Cycle {cycle}: invalid movement for {symbol}."
                        )
                        continue

                    old_move = previous_movements.get(symbol)

                    if old_move is not None:
                        acceleration = move - old_move

                        if not math.isfinite(acceleration):
                            issues.append(
                                f"Cycle {cycle}: invalid acceleration "
                                f"for {symbol}."
                            )
                            continue

                volume = quote.get("volume")
                oi = quote.get("oi")

                cycle_results.append({
                    "Trading Symbol": symbol,
                    "Underlying": candidate["Underlying"],
                    "Exchange": candidate["Exchange"],
                    "Instrument Token": candidate["Instrument Token"],
                    "Option Type": candidate.get("Option Type"),
                    "Expiry": candidate.get("Expiry"),
                    "Strike": candidate.get("Strike"),
                    "Latest Price": price,
                    "9:15 Price": baseline_by_symbol[symbol],
                    "Movement Since 9:15 %": _movement(
                        baseline_by_symbol[symbol],
                        price,
                    ),
                    "Movement %": move,
                    "Acceleration": acceleration,
                    "NIFTY Spot": nifty_spot,
                    "NIFTY Session Movement %": nifty_move,
                    "Volume": volume,
                    "Open Interest": oi,
                    "Premium Review": (
                        "WITHIN_REVIEW_LEVEL"
                        if price <= review_premium
                        else "ABOVE_REVIEW_LEVEL"
                    ),
                    "Observation Number": cycle,
                    "Observation Timestamp": _now_ist().isoformat(),
                    "Live Order": False,
                    "Paper Trade": False,
                })

                previous_prices[symbol] = price
                coverage[symbol] += 1
                valid_observations += 1

                if move is not None:
                    previous_movements[symbol] = move

        cycle_complete = (
            nifty_valid
            and quotes_valid
            and len(cycle_results) == len(candidates)
            and len(issues) == cycle_issue_start
        )

        if cycle_complete:
            completed_cycles += 1

        observation_history.append(cycle_results)

        print()
        print(
            f"Observation {cycle}/{observation_count}: "
            f"{len(cycle_results)}/{len(candidates)}"
        )

        if nifty_valid:
            print(
                f"NIFTY: {nifty_spot:.2f} "
                f"({nifty_move:+.2f}% from observation start)"
            )
        else:
            print("NIFTY: INVALID — cycle incomplete")

        ranked = sorted(
            cycle_results,
            key=lambda item: (
                -(item.get("Acceleration") or -999.0),
                -(item.get("Movement %") or -999.0),
            ),
        )

        for item in ranked[:5]:
            move = item.get("Movement %")
            accel = item.get("Acceleration")

            print(
                f"  {item['Trading Symbol']} | "
                f"Price={item['Latest Price']:.2f} | "
                f"Move={move:.2f}%"
                if move is not None
                else
                f"  {item['Trading Symbol']} | "
                f"Price={item['Latest Price']:.2f} | Move=N/A",
                end="",
            )

            print(
                f" | Acc={accel:.2f}"
                if accel is not None
                else " | Acc=N/A"
            )

        if cycle < observation_count:
            time.sleep(interval_seconds)

    integrity_complete = (
        completed_cycles == observation_count
        and valid_observations == expected_observations
        and all(
            coverage[symbol] == observation_count
            for symbol in symbols
        )
        and not issues
    )

    if not integrity_complete:
        print()
        print("=" * 70)
        print("V21.2.23.2 OBSERVATION INCOMPLETE")
        print("=" * 70)
        print(f"Completed cycles: {completed_cycles}/{observation_count}")
        print(
            f"Valid candidate observations: "
            f"{valid_observations}/{expected_observations}"
        )
        print("Early Entry Candidates: 0")
        print("Incomplete evidence cannot proceed to entry qualification.")

        return integrity_result(
            "EARLY_ENTRY_OBSERVATION_INCOMPLETE",
            "One or more expected observations were missing or invalid.",
            initial_nifty=initial_nifty,
            history=observation_history,
            completed_cycles=completed_cycles,
            valid_observations=valid_observations,
            coverage=coverage,
            issues=issues,
        )

    print()
    print("=" * 70)
    print("V21.2.23.2 CANDIDATE OBSERVATION EVIDENCE")
    print("=" * 70)

    for cycle_index, cycle in enumerate(observation_history, start=1):
        print(f"Observation {cycle_index}:")
        for record in cycle:
            print(
                f"  {record.get('Trading Symbol')} | "
                f"Price={record.get('Latest Price')} | "
                f"09:15={record.get('9:15 Price')} | "
                f"SessionMove={record.get('Movement Since 9:15 %')} | "
                f"Movement={record.get('Movement %')} | "
                f"Acceleration={record.get('Acceleration')} | "
                f"Underlying={record.get('NIFTY Session Movement %')}"
            )

    final = observation_history[-1]
    early_candidates = []

    for item in final:
        symbol = item["Trading Symbol"]
        price = item["Latest Price"]
        movement = item.get("Movement %")
        acceleration = item.get("Acceleration")

        first_price = observation_history[0][
            next(
                index for index, record in enumerate(observation_history[0])
                if record["Trading Symbol"] == symbol
            )
        ]["Latest Price"]

        total_move = _movement(first_price, price)

        positive_total_move = total_move is not None and total_move > 0
        positive_latest_move = movement is not None and movement > 0
        positive_acceleration = (
            acceleration is not None and acceleration > 0
        )

        underlying_move = item["NIFTY Session Movement %"]

        if (
            positive_total_move
            and positive_latest_move
            and positive_acceleration
        ):
            status = "EARLY_ENTRY_CANDIDATE"
        elif (
            positive_total_move
            or positive_latest_move
            or positive_acceleration
        ):
            status = "DEVELOPING_BUT_NOT_ENTRY_READY"
        else:
            status = "NOT_DEVELOPING"

        record = {
            **item,
            "Total Observation Movement %": total_move,
            "Early Entry Status": status,
            "Underlying Movement": underlying_move,
            "Entry Evaluation": "OBSERVATION_ONLY",
            "Live Order": False,
            "Paper Trade": False,
        }

        if status == "EARLY_ENTRY_CANDIDATE":
            early_candidates.append(record)

    early_candidates.sort(
        key=lambda item: (
            -(item.get("Acceleration") or 0.0),
            -(item.get("Total Observation Movement %") or 0.0),
        )
    )

    print()
    print("=" * 70)
    print("V21.2.23.2 EARLY ENTRY OBSERVATION RESULT")
    print("=" * 70)
    print(f"Early Entry Candidates: {len(early_candidates)}")

    for rank, item in enumerate(early_candidates[:10], start=1):
        print(
            f"{rank:02d}. {item['Trading Symbol']} | "
            f"Price={item['Latest Price']:.2f} | "
            f"Move={item['Total Observation Movement %']:.2f}% | "
            f"Last Move={item['Movement %']:.2f}% | "
            f"Acceleration={item['Acceleration']:.2f} | "
            f"NIFTY={item['NIFTY Session Movement %']:+.2f}%"
        )

    print()
    print("IMPORTANT:")
    print("Early Entry Candidate != BUY")
    print("No order was generated.")
    print("No paper trade was generated.")
    print("No position sizing was performed.")
    print("No stop or target was generated.")

    return integrity_result(
        "EARLY_ENTRY_OBSERVATION_COMPLETE",
        "All expected observation cycles and candidate quotes are valid.",
        initial_nifty=initial_nifty,
        history=observation_history,
        completed_cycles=completed_cycles,
        valid_observations=valid_observations,
        coverage=coverage,
        issues=issues,
        early_candidates=early_candidates,
    )
