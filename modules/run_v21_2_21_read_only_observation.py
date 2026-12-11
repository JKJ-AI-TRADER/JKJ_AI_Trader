"""
JKJ AI Trader — V21.2.21 Read-Only Market Observation Runner

Responsibilities:
    - Run market observation, qualification, evidence, decision and risk.
    - Maintain observation stores across cycles.
    - Never prepare or create paper trades.
    - Never register Trade IDs.
    - Never monitor or mutate paper positions.
    - Never place live orders.
"""

from datetime import datetime, time
from zoneinfo import ZoneInfo
import time as sleep_time

from modules.nifty_option_v21_2_21_automated_engine import (
    LIVE_ORDER,
    PAPER_TRADE,
    run_v21_2_21_automated_engine,
)

from modules.nifty_option_v21_2_18_5_3_intraday_observation_store import (
    create_intraday_observation_store,
)

from modules.nifty_option_v21_2_24_progressive_candidate_watch import (
    create_progressive_watch_store,
)


IST = ZoneInfo("Asia/Kolkata")

MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)

SCAN_INTERVAL_SECONDS = 15
MAX_OBSERVATIONS = 4
STRIKES_EACH_SIDE = 10

REQUIRED_FALSE_FIELDS = (
    "Live Order",
    "Paper Trade Requested",
    "Paper Trade",
    "Execution Performed",
    "Paper Execution Performed",
    "Live Order Execution Performed",
    "BUY/SELL Executed",
    "Buyability Scan Enabled",
)


def validate_engine_result(result):
    """Fail closed if the engine reports any execution-related activity."""

    if not isinstance(result, dict):
        return "ENGINE_RESULT_INVALID"

    status = result.get("Status")
    if not isinstance(status, str) or not status.strip():
        return "ENGINE_STATUS_INVALID"

    if (
        "PAPER_HANDOFF" in status
        and status != "PAPER_HANDOFF_NOT_REQUESTED"
    ):
        return "READ_ONLY_UNEXPECTED_PAPER_HANDOFF_STATUS"

    if result.get("Paper Handoff Result") is not None:
        return "READ_ONLY_PAPER_HANDOFF_RESULT_NOT_EMPTY"

    if result.get("Paper Trade Opened") is True:
        return "READ_ONLY_PAPER_TRADE_OPENED"

    for field in ("Live Order", "Paper Trade"):
        if field not in result:
            return f"READ_ONLY_RESULT_FIELD_MISSING: {field}"
        if result[field] is not False:
            return f"READ_ONLY_SAFETY_VIOLATION: {field}"

    for field in REQUIRED_FALSE_FIELDS:
        if field in result and result[field] is not False:
            return f"READ_ONLY_SAFETY_VIOLATION: {field}"

    if status == "V21_2_21_AUTOMATED_ENGINE_COMPLETE":
        for field in REQUIRED_FALSE_FIELDS:
            if field not in result:
                return f"READ_ONLY_RESULT_FIELD_MISSING: {field}"

    return None


def run_observation_cycle(
    engine_callable=None,
    current_time=None,
    observation_store=None,
    lifecycle_store=None,
    recovery_journey_store=None,
    progressive_watch_store=None,
):
    """Run one explicitly read-only V21.2.21 engine cycle."""

    if LIVE_ORDER is not False:
        return {"Status": "READ_ONLY_BLOCKED_LIVE_ORDER_FLAG"}

    if PAPER_TRADE is not False:
        return {"Status": "READ_ONLY_BLOCKED_MODULE_PAPER_TRADE_FLAG"}

    if engine_callable is None:
        engine_callable = run_v21_2_21_automated_engine

    if observation_store is None:
        observation_store = create_intraday_observation_store()

    if lifecycle_store is None:
        lifecycle_store = {}

    if recovery_journey_store is None:
        recovery_journey_store = {}

    if progressive_watch_store is None:
        progressive_watch_store = create_progressive_watch_store()

    if current_time is None:
        current_time = datetime.now(IST)

    result = engine_callable(
        interval_seconds=SCAN_INTERVAL_SECONDS,
        max_observations=MAX_OBSERVATIONS,
        strikes_each_side=STRIKES_EACH_SIDE,
        current_time=current_time,
        paper_trade_enabled=False,
        paper_trade_symbol=None,
        paper_trade_quantity=None,
        paper_trade_id=None,
        buyability_scan_enabled=False,
        observation_store=observation_store,
        lifecycle_store=lifecycle_store,
        recovery_journey_store=recovery_journey_store,
        progressive_watch_store=progressive_watch_store,
    )

    violation = validate_engine_result(result)

    if violation:
        return {
            "Status": "READ_ONLY_RUNNER_SAFETY_STOP",
            "Reason": violation,
            "Live Order": False,
            "Paper Trade": False,
            "Execution Performed": False,
        }

    print()
    print("-" * 75)
    print("V21.2.21 READ-ONLY OBSERVATION RESULT")
    print("-" * 75)
    print("Engine Status:", result.get("Status"))
    print("Authorized Candidates:", result.get("Authorized Candidate Count", 0))
    print("Live Order:", result.get("Live Order", False))
    print("Paper Trade Requested:", result.get("Paper Trade Requested", False))
    print("Paper Trade:", result.get("Paper Trade", False))
    print("Execution Performed:", result.get("Execution Performed", False))
    print("BUY/SELL Executed:", result.get("BUY/SELL Executed", False))

    # Diagnostic only: expose the nested B2 adapter result without
    # changing the engine result or any qualification/execution decision.
    unified_observation = result.get("Unified_Observation")
    if isinstance(unified_observation, dict):
        adapter_status = unified_observation.get("Status")
        adapter_reason = unified_observation.get("Reason")

        if adapter_status is not None:
            print("B2 Momentum Adapter Status:", adapter_status)

        if adapter_reason is not None:
            print("B2 Momentum Adapter Reason:", adapter_reason)

    print("-" * 75)

    return result


def run_read_only_observation_session():
    """Run repeated read-only observation cycles during market hours."""

    print()
    print("=" * 75)
    print("JKJ AI TRADER — V21.2.21 READ-ONLY OBSERVATION SESSION")
    print("=" * 75)
    print("Mode: OBSERVATION ONLY")
    print("Market Open: 09:15 IST")
    print("Market Close: 15:30 IST")
    print("Scan Interval:", SCAN_INTERVAL_SECONDS, "seconds")
    print("Live Order:", LIVE_ORDER)
    print("Module Paper Trade:", PAPER_TRADE)
    print("Paper Trade Requested: False")
    print("Buyability Scan: False")
    print("=" * 75)

    if LIVE_ORDER is not False:
        print("SAFETY STOP — LIVE_ORDER is not False.")
        return

    if PAPER_TRADE is not False:
        print("SAFETY STOP — module PAPER_TRADE is not False.")
        return

    # Persistent in-memory observation stores for this session.
    observation_store = create_intraday_observation_store()
    lifecycle_store = {}
    recovery_journey_store = {}
    progressive_watch_store = create_progressive_watch_store()

    print()
    print("Observation stores initialized.")

    try:
        while datetime.now(IST).time() < MARKET_OPEN:
            now = datetime.now(IST)

            if now.time() >= MARKET_CLOSE:
                print("Market is already closed.")
                return

            print(
                "Waiting for market open —",
                now.strftime("%H:%M:%S IST"),
            )
            sleep_time.sleep(30)

        cycle = 0

        while datetime.now(IST).time() < MARKET_CLOSE:
            cycle += 1
            now = datetime.now(IST)

            print()
            print("=" * 75)
            print(
                f"READ-ONLY OBSERVATION CYCLE {cycle} — "
                f"{now.strftime('%Y-%m-%d %H:%M:%S IST')}"
            )
            print("=" * 75)

            result = run_observation_cycle(
                current_time=now,
                observation_store=observation_store,
                lifecycle_store=lifecycle_store,
                recovery_journey_store=recovery_journey_store,
                progressive_watch_store=progressive_watch_store,
            )

            if result.get("Status") == "READ_ONLY_RUNNER_SAFETY_STOP":
                print("SAFETY STOP:", result.get("Reason"))
                break

            sleep_time.sleep(SCAN_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print()
        print("Manual stop requested.")

    except Exception as exc:
        print()
        print("OBSERVATION SESSION ERROR:", repr(exc))
        print("Session stopped safely.")

    print()
    print("=" * 75)
    print("V21.2.21 READ-ONLY OBSERVATION SESSION ENDED")
    print("Live Order: False")
    print("Paper Trade: False")
    print("Execution Performed: False")
    print("=" * 75)


if __name__ == "__main__":
    run_read_only_observation_session()
