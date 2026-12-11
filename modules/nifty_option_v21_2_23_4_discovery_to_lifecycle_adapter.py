"""
JKJ AI Trader
V21.2.23.4 - Discovery → V21.2.19 Lifecycle Adapter

Purpose:
Convert V21.2.23 deep-observation history into the existing
V21.2.19 lifecycle analysis path.

Architecture:
V21.2.23 Discovery
    ↓
V21.2.23.1 Candidate Selection
    ↓
V21.2.23.2 Early Entry Observation
    ↓
V21.2.23.3 Underlying Confirmation
    ↓
V21.2.23.4 This Adapter
    ↓
Existing V21.2.18.5.3 Observation Store
    ↓
Existing V21.2.18.5.4 Movement Analyzer
    ↓
Existing V21.2.19 Candidate Lifecycle

Important:
- This module does NOT assign lifecycle states.
- This module does NOT calculate velocity.
- This module does NOT calculate acceleration.
- This module does NOT qualify candidates.
- This module does NOT generate BUY/SELL.
- This module does NOT place orders.
"""

from __future__ import annotations

from datetime import datetime
import math
from typing import Any, Dict, List

from modules.nifty_option_v21_2_18_5_3_intraday_observation_store import (
    create_intraday_observation_store,
    record_scan_observations,
)

from modules.nifty_option_v21_2_18_5_4_intraday_movement_analyzer import (
    analyze_intraday_store,
)

from modules.nifty_option_v21_2_19_candidate_lifecycle import (
    update_candidate_lifecycle,
)


LIVE_ORDER = False
PAPER_TRADE = False


def _safe_list(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _positive_price(value: Any) -> float | None:
    number = _finite_number(value)
    return number if number is not None and number > 0 else None


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        datetime.fromisoformat(value)
    except (TypeError, ValueError, OverflowError):
        return False
    return True


def _valid_count(value: Any, minimum: int = 0) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value >= minimum
    )


def _reject(reason: str) -> Dict[str, Any]:
    return {
        "Status": "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        "Reason": reason,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def _validate_observation_integrity(
    result: Dict[str, Any],
) -> tuple[bool, str, set[str]]:
    if not isinstance(result, dict):
        return False, "Invalid V21.2.23.2 result.", set()

    if result.get("Status") != "EARLY_ENTRY_OBSERVATION_COMPLETE":
        return False, "Early-entry observation did not complete.", set()

    if result.get("Observation Integrity") != "COMPLETE":
        return False, "Observation integrity is not COMPLETE.", set()

    issues = result.get("Observation Integrity Issues")
    if not isinstance(issues, list) or issues:
        return False, "Observation integrity issues are missing or present.", set()

    history = result.get("Observation History")
    coverage = result.get("Candidate Coverage")

    if not isinstance(history, list) or not isinstance(coverage, dict):
        return False, "Observation history or candidate coverage is invalid.", set()

    expected_cycles = result.get("Expected Observation Cycles")
    completed_cycles = result.get("Completed Observation Cycles")
    observation_count = result.get("Observation Count")
    expected_observations = result.get("Expected Candidate Observations")
    valid_observations = result.get("Valid Candidate Observations")

    if not _valid_count(expected_cycles, 2):
        return False, "Expected observation cycle count is invalid.", set()
    if completed_cycles != expected_cycles or not _valid_count(completed_cycles, 2):
        return False, "Completed observation cycle count does not match expectation.", set()
    if (
        len(history) != expected_cycles
        or not _valid_count(observation_count, 2)
        or observation_count != expected_cycles
    ):
        return False, "Observation history length/count does not match expectation.", set()
    if not _valid_count(expected_observations, 1):
        return False, "Expected candidate observation count is invalid.", set()
    if valid_observations != expected_observations:
        return False, "Valid candidate observation count does not match expectation.", set()

    symbols = set(coverage)
    if not symbols or any(
        not isinstance(symbol, str) or not symbol or symbol.strip() != symbol
        for symbol in symbols
    ):
        return False, "Candidate coverage contains invalid symbols.", set()

    if expected_observations != expected_cycles * len(symbols):
        return False, "Expected observations do not match cycle and candidate counts.", set()

    for symbol, count in coverage.items():
        if not _valid_count(count, 1) or count != expected_cycles:
            return False, f"Candidate coverage mismatch for {symbol}.", set()

    actual_count = 0
    timestamps_by_symbol = {symbol: [] for symbol in symbols}

    for cycle_number, cycle in enumerate(history, start=1):
        if not isinstance(cycle, list) or len(cycle) != len(symbols):
            return False, f"Observation cycle {cycle_number} is incomplete.", set()

        cycle_symbols = set()

        for observation in cycle:
            if not isinstance(observation, dict):
                return False, f"Invalid record in observation cycle {cycle_number}.", set()

            symbol = observation.get("Trading Symbol")
            if not isinstance(symbol, str) or symbol not in symbols:
                return False, f"Unexpected symbol in observation cycle {cycle_number}.", set()
            if symbol in cycle_symbols:
                return False, f"Duplicate symbol {symbol} in observation cycle {cycle_number}.", set()
            cycle_symbols.add(symbol)

            if observation.get("Observation Number") != cycle_number:
                return False, f"Observation number mismatch for {symbol}.", set()
            if _positive_price(observation.get("Latest Price")) is None:
                return False, f"Invalid latest price for {symbol}.", set()
            if _positive_price(observation.get("NIFTY Spot")) is None:
                return False, f"Invalid NIFTY spot for {symbol}.", set()
            if _finite_number(observation.get("NIFTY Session Movement %")) is None:
                return False, f"Invalid NIFTY movement for {symbol}.", set()

            timestamp = observation.get("Observation Timestamp")
            if not _valid_timestamp(timestamp):
                return False, f"Invalid observation timestamp for {symbol}.", set()

            timestamps_by_symbol[symbol].append(
                datetime.fromisoformat(timestamp)
            )
            actual_count += 1

        if cycle_symbols != symbols:
            return False, f"Candidate coverage incomplete in cycle {cycle_number}.", set()

    if actual_count != expected_observations or actual_count != valid_observations:
        return False, "Actual observation count does not match integrity metadata.", set()

    for symbol, timestamps in timestamps_by_symbol.items():
        awareness = {timestamp.utcoffset() is not None for timestamp in timestamps}
        if len(awareness) > 1:
            return False, f"Mixed timezone-aware and naive timestamps for {symbol}.", set()

        try:
            if any(
                current <= previous
                for previous, current in zip(timestamps, timestamps[1:])
            ):
                return False, f"Observation timestamps are not strictly increasing for {symbol}.", set()
        except (TypeError, ValueError, OverflowError):
            return False, f"Invalid timestamp sequence for {symbol}.", set()

    early_candidates = result.get("Early Entry Candidates")
    if not isinstance(early_candidates, list):
        return False, "Early-entry candidate list is invalid.", set()

    early_symbols = []
    for candidate in early_candidates:
        if not isinstance(candidate, dict):
            return False, "Invalid early-entry candidate record.", set()
        symbol = candidate.get("Trading Symbol")
        if not isinstance(symbol, str) or symbol not in symbols:
            return False, "Early-entry candidate is not present in observation history.", set()
        early_symbols.append(symbol)

    if len(early_symbols) != len(set(early_symbols)):
        return False, "Duplicate early-entry candidate symbols.", set()

    return True, "", symbols


def _validate_confirmation(
    confirmation: Any,
    observed_symbols: set[str],
    early_entry_result: Dict[str, Any],
) -> tuple[bool, str, set[str]]:
    if not isinstance(confirmation, dict):
        return False, "V21.2.23.3 confirmation result is required.", set()

    if confirmation.get("Status") != "UNDERLYING_CONFIRMATION_GATE_COMPLETE":
        return False, "V21.2.23.3 confirmation gate was not complete.", set()

    if confirmation.get("Observation Integrity") != "COMPLETE":
        return False, "V21.2.23.3 observation integrity is not COMPLETE.", set()

    if confirmation.get("Live Order") is not False or confirmation.get("Paper Trade") is not False:
        return False, "Confirmation safety flags are invalid.", set()

    confirmed = confirmation.get("Confirmed Candidates")
    rejected = confirmation.get("Rejected Candidates")

    if not isinstance(confirmed, list) or not isinstance(rejected, list):
        return False, "Confirmation candidate lists are invalid.", set()

    confirmed_count = confirmation.get("Confirmed Candidate Count")
    rejected_count = confirmation.get("Rejected Candidate Count")

    if not _valid_count(confirmed_count) or confirmed_count != len(confirmed):
        return False, "Confirmed candidate count mismatch.", set()
    if not _valid_count(rejected_count) or rejected_count != len(rejected):
        return False, "Rejected candidate count mismatch.", set()

    early_candidates = early_entry_result.get("Early Entry Candidates", [])
    early_symbols = {
        candidate["Trading Symbol"] for candidate in early_candidates
    }

    def extract_symbols(candidates: list) -> set[str] | None:
        extracted = set()
        for candidate in candidates:
            if not isinstance(candidate, dict):
                return None
            symbol = candidate.get("Trading Symbol")
            if not isinstance(symbol, str) or not symbol or symbol.strip() != symbol:
                return None
            if symbol in extracted:
                return None
            extracted.add(symbol)
        return extracted

    confirmed_symbols = extract_symbols(confirmed)
    rejected_symbols = extract_symbols(rejected)

    if confirmed_symbols is None or rejected_symbols is None:
        return False, "Confirmation contains invalid or duplicate symbols.", set()

    for candidate in confirmed:
        if candidate.get("Underlying Confirmation") != "CONFIRMED":
            return False, "Confirmed candidate lacks CONFIRMED underlying evidence.", set()
        if candidate.get("Entry Evaluation") != "PENDING_EVIDENCE":
            return False, "Confirmed candidate is not pending downstream evidence.", set()

    if confirmed_symbols & rejected_symbols:
        return False, "A candidate is both confirmed and rejected.", set()
    if confirmed_symbols | rejected_symbols != early_symbols:
        return False, "Confirmed/rejected candidates do not reconcile to early-entry candidates.", set()
    if not confirmed_symbols.issubset(observed_symbols):
        return False, "A confirmed symbol is absent from observation history.", set()

    return True, "", confirmed_symbols


def _extract_observations(
    early_entry_result: Dict[str, Any],
) -> List[Dict[str, Any]]:
    history = early_entry_result.get("Observation History", [])
    return [
        observation
        for cycle in history
        for observation in cycle
    ]


def _confirmed_symbols(
    confirmation_result: Dict[str, Any],
) -> set[str]:
    return {
        candidate["Trading Symbol"]
        for candidate in confirmation_result["Confirmed Candidates"]
    }


def _build_scan_result(
    observations: List[Dict[str, Any]],
    allowed_symbols: set[str] | None = None,
) -> Dict[str, Any]:
    """
    Convert V21.2.23 observations into the existing
    observation-store scan-result contract.

    Existing fields are preserved.

    No lifecycle state is added.
    """

    results: List[Dict[str, Any]] = []

    for observation in observations:

        symbol = observation.get("Trading Symbol")

        if not symbol:
            continue

        if (
            allowed_symbols is not None
            and symbol not in allowed_symbols
        ):
            continue

        item = dict(observation)

        # The existing movement analyzer requires the latest
        # market price. V21.2.23 already supplies Latest Price.
        if item.get("Latest Price") is None:
            continue

        results.append(item)

    return {
        "Results": results,
    }


def adapt_discovery_to_lifecycle(
    early_entry_result: Dict[str, Any],
    confirmation_result: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """
    Fail-closed adapter from complete V21.2.23 evidence
    through the existing observation store and lifecycle engine.
    """

    valid, reason, observed_symbols = _validate_observation_integrity(
        early_entry_result
    )
    if not valid:
        return _reject(reason)

    valid, reason, allowed_symbols = _validate_confirmation(
        confirmation_result,
        observed_symbols,
        early_entry_result,
    )
    if not valid:
        return _reject(reason)

    if not allowed_symbols:
        return _reject("No candidates were confirmed for lifecycle observation.")

    observation_history = early_entry_result["Observation History"]
    observation_cycles = [
        [
            observation
            for observation in cycle
            if observation["Trading Symbol"] in allowed_symbols
        ]
        for cycle in observation_history
    ]

    store = create_intraday_observation_store()
    store_results = []

    for cycle in observation_cycles:
        scan_result = _build_scan_result(cycle, allowed_symbols)

        if not scan_result.get("Results"):
            return _reject("A confirmed observation cycle became empty.")

        original_timestamps = {
            item["Trading Symbol"]: item["Observation Timestamp"]
            for item in scan_result["Results"]
        }

        store_result = record_scan_observations(store, scan_result)

        for symbol, timestamp in original_timestamps.items():
            if symbol not in store or not store[symbol]:
                return _reject(f"Observation store failed to record {symbol}.")
            store[symbol][-1]["Observation Timestamp"] = timestamp

        store_results.append(store_result)

    if not store or any(
        len(store.get(symbol, [])) != len(observation_cycles)
        for symbol in allowed_symbols
    ):
        return _reject("Stored confirmed observation history is incomplete.")

    analysis = analyze_intraday_store(store)

    lifecycle_store: Dict[str, Dict[str, Any]] = {}
    lifecycle_store = update_candidate_lifecycle(
        lifecycle_store,
        analysis,
    )

    return {
        "Status": "DISCOVERY_TO_LIFECYCLE_ADAPTER_COMPLETE",
        "Observation Count": sum(len(items) for items in store.values()),
        "Observation Cycle Count": len(observation_cycles),
        "Tracked Symbols": len(store),
        "Analysis": analysis,
        "Observation Store": store,
        "Lifecycle Store": lifecycle_store,
        "Confirmation Filter Applied": True,
        "Confirmed Symbol Count": len(allowed_symbols),
        "Store Results": store_results,
        "Source": (
            "V21.2.23.2/23.3 → Existing "
            "V21.2.18.5.3/5.4 → V21.2.19"
        ),
        "Lifecycle State Assigned By":
            "Existing V21.2.19 Lifecycle Engine",
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def _synthetic_test() -> None:
    """
    Deterministic adapter test.

    Uses synthetic observations only.
    No Zerodha connection.
    No orders.
    """

    symbol = "TESTCE"

    early_entry_result = {
        "Status": "EARLY_ENTRY_OBSERVATION_COMPLETE",
        "Observation History": [
            [{
                "Trading Symbol": symbol,
                "Option Type": "CE",
                "Strike": 23000,
                "Expiry": "2026-10-06",
                "9:15 Price": 100.0,
                "Latest Price": price,
                "NIFTY Spot": 22697.45,
                "NIFTY Session Movement %": 0.10,
                "Observation Number": index,
                "Observation Timestamp": timestamp,
                "Live Order": False,
                "Paper Trade": False,
            }]
            for index, (price, timestamp) in enumerate([
                (100.0, "2026-10-06T09:15:00"),
                (101.0, "2026-10-06T09:15:15"),
                (103.0, "2026-10-06T09:15:30"),
                (106.0, "2026-10-06T09:15:45"),
            ], start=1)
        ],
        "Observation Count": 4,
        "Expected Observation Cycles": 4,
        "Completed Observation Cycles": 4,
        "Expected Candidate Observations": 4,
        "Valid Candidate Observations": 4,
        "Candidate Coverage": {symbol: 4},
        "Observation Integrity": "COMPLETE",
        "Observation Integrity Issues": [],
        "Early Entry Candidates": [{
            "Trading Symbol": symbol,
            "Option Type": "CE",
            "Total Observation Movement %": 6.0,
            "NIFTY Session Movement %": 0.10,
        }],
        "Live Order": False,
        "Paper Trade": False,
    }

    confirmation_result = {
        "Status": "UNDERLYING_CONFIRMATION_GATE_COMPLETE",
        "Observation Integrity": "COMPLETE",
        "Confirmed Candidates": [{
            "Trading Symbol": symbol,
            "Option Type": "CE",
            "Underlying Confirmation": "CONFIRMED",
            "Entry Evaluation": "PENDING_EVIDENCE",
        }],
        "Rejected Candidates": [],
        "Confirmed Candidate Count": 1,
        "Rejected Candidate Count": 0,
        "Live Order": False,
        "Paper Trade": False,
    }

    result = adapt_discovery_to_lifecycle(
        early_entry_result,
        confirmation_result,
    )

    assert (
        result["Status"]
        == "DISCOVERY_TO_LIFECYCLE_ADAPTER_COMPLETE"
    )

    assert result["Tracked Symbols"] == 1
    assert result["Observation Count"] == 4

    assert symbol in result["Analysis"]
    assert symbol in result["Lifecycle Store"]

    assert result["Live Order"] is False
    assert result["Paper Trade"] is False

    lifecycle = result["Lifecycle Store"][symbol]

    assert lifecycle.get("Trading Symbol") == symbol
    assert lifecycle.get("Latest", {}).get("Observation Count") == 4

    # The adapter must never manufacture a lifecycle state.
    # It must come from the existing lifecycle engine.
    assert lifecycle.get("State") in {
        "NEW",
        "WATCHING",
        "PERSISTING",
        "STRENGTHENING",
        "MOMENTUM_SHIFT_UP",
        "MOMENTUM_SHIFT_DOWN",
        "WEAKENING",
        "PEAK",
        "RETREAT",
        "DROPPED",
    }

    print()
    print("=" * 70)
    print(
        "V21.2.23.4 DISCOVERY → LIFECYCLE ADAPTER TEST"
    )
    print("=" * 70)
    print("Status:", result["Status"])
    print("Tracked Symbols:", result["Tracked Symbols"])
    print("Observation Count:", result["Observation Count"])
    print(
        "Lifecycle State:",
        lifecycle.get("State"),
    )
    print(
        "State Assigned By:",
        result["Lifecycle State Assigned By"],
    )
    print("Live Order:", result["Live Order"])
    print("Paper Trade:", result["Paper Trade"])
    print()
    print(
        "V21.2.23.4 DISCOVERY → LIFECYCLE "
        "ADAPTER TEST: PASS"
    )


if __name__ == "__main__":
    _synthetic_test()
