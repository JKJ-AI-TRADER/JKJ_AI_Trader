from datetime import datetime
import time as time_module
import traceback
from typing import Any, Dict
from zoneinfo import ZoneInfo

from modules.nifty_option_v21_2_21_automated_engine import run_v21_2_21_automated_engine
from modules.nifty_option_v21_2_market_session import get_market_session_state
from modules.jkj_equity_intraday_cycle import run_equity_intraday_cycle

IST = ZoneInfo("Asia/Kolkata")
DEFAULT_INTERVAL_SECONDS = 15
DEFAULT_MAX_OBSERVATIONS = 4
DEFAULT_MAX_CYCLES = 400
DEFAULT_EQUITY_REFRESH_INTERVAL_SECONDS = 15 * 60

CONTINUE_STATUSES = {
    "NO_QUALIFIED_CANDIDATES",
    "NO_DEVELOPING_CANDIDATES",
    "NO_D1_AUTHORIZED_CANDIDATES",
}


def run_early_momentum_paper_runner(
    kite=None,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    max_observations: int = DEFAULT_MAX_OBSERVATIONS,
    max_cycles: int = DEFAULT_MAX_CYCLES,
    equity_refresh_interval_seconds: int = DEFAULT_EQUITY_REFRESH_INTERVAL_SECONDS,
) -> Dict[str, Any]:
    if kite is None:
        return {
            "Status": "EARLY_PAPER_RUNNER_BLOCKED",
            "Reason": "Authenticated Kite session is required.",
            "Paper Trade": False,
            "Live Order": False,
        }

    if not isinstance(interval_seconds, int) or isinstance(interval_seconds, bool) or interval_seconds < 1:
        return {
            "Status": "EARLY_PAPER_RUNNER_INVALID_INTERVAL",
            "Reason": "interval_seconds must be a positive integer.",
            "Paper Trade": False,
            "Live Order": False,
        }

    if not isinstance(max_observations, int) or isinstance(max_observations, bool) or max_observations < 1:
        return {
            "Status": "EARLY_PAPER_RUNNER_INVALID_OBSERVATIONS",
            "Reason": "max_observations must be a positive integer.",
            "Paper Trade": False,
            "Live Order": False,
        }

    if not isinstance(max_cycles, int) or isinstance(max_cycles, bool) or max_cycles < 1:
        return {
            "Status": "EARLY_PAPER_RUNNER_INVALID_MAX_CYCLES",
            "Reason": "max_cycles must be a positive integer.",
            "Paper Trade": False,
            "Live Order": False,
        }

    if (
        not isinstance(equity_refresh_interval_seconds, int)
        or isinstance(equity_refresh_interval_seconds, bool)
        or equity_refresh_interval_seconds < 1
    ):
        return {
            "Status": "EARLY_PAPER_RUNNER_INVALID_EQUITY_REFRESH_INTERVAL",
            "Reason": "equity_refresh_interval_seconds must be a positive integer.",
            "Paper Trade": False,
            "Live Order": False,
        }

    print("=" * 75)
    print("JKJ V21.2.21 EARLY MOMENTUM OBSERVATION RUNNER")
    print("=" * 75)
    print("Mode: OBSERVATION ONLY - PAPER EXECUTION DISABLED")
    print("Manual Symbol: DISABLED")
    print("Manual Quantity: DISABLED")
    print("Manual Confirmation: DISABLED")
    print("Live Order: False")
    print(f"Observation Cycle: {max_observations} observations at {interval_seconds}s")
    print(f"Maximum Qualification Cycles: {max_cycles}")
    print(
        f"Equity Refresh Interval: {equity_refresh_interval_seconds}s"
    )

    last_result = None

    # The morning runner already performs the initial Equity cycle.
    # Start the refresh timer here so the persistent runner does not
    # duplicate that initial scan immediately.
    equity_last_run_at = datetime.now(IST)

    # Day-level observation continuity context.
    # These stores persist for the duration of this runner session.
    observation_store = {}
    lifecycle_store = {}
    recovery_journey_store = {}

    for cycle in range(1, max_cycles + 1):
        now = datetime.now(IST)
        market_session = get_market_session_state(current_time=now)

        if not isinstance(market_session, dict):
            return {
                "Status": "EARLY_PAPER_RUNNER_SESSION_RESULT_INVALID",
                "Reason": "Market-session result is invalid.",
                "Cycles Completed": cycle - 1,
                "Paper Trade": False,
                "Live Order": False,
            }

        session_status = market_session.get("Status")
        session_state = market_session.get("Session State")

        if session_status != "EVALUATED":
            print(f"Early paper runner: invalid market-session status: {session_status}")
            return {
                "Status": "EARLY_PAPER_RUNNER_SESSION_NOT_READY",
                "Reason": f"Market-session evaluation was not successful: {session_status}",
                "Cycles Completed": cycle - 1,
                "Last Engine Result": last_result,
                "Paper Trade": False,
                "Live Order": False,
            }

        if session_state == "MARKET_CLOSED":
            print("Early paper runner: MARKET_CLOSED")
            return {
                "Status": "EARLY_PAPER_RUNNER_MARKET_CLOSED",
                "Cycles Completed": cycle - 1,
                "Last Engine Result": last_result,
                "Paper Trade": False,
                "Live Order": False,
            }

        if session_state != "MARKET_SESSION":
            print(f"Cycle {cycle}: market session not ready: {session_state}")
            time_module.sleep(interval_seconds)
            continue

        elapsed_since_equity = (
            now - equity_last_run_at
        ).total_seconds()

        if elapsed_since_equity >= equity_refresh_interval_seconds:
            print("=" * 75)
            print("JKJ EQUITY INTRADAY REFRESH")
            print("IST:", now.isoformat(timespec="seconds"))
            print(
                "Refresh Interval:",
                f"{equity_refresh_interval_seconds}s",
            )
            print("Live Order: False")
            print("Paper Trade: False")

            try:
                equity_refresh_result = run_equity_intraday_cycle(kite=kite)
                print(
                    "Equity Refresh Status:",
                    equity_refresh_result.get("Status"),
                )
                print(
                    "Equity Qualified:",
                    equity_refresh_result.get("Qualified Count", 0),
                )
            except Exception as exc:
                print(
                    "Equity refresh failed; continuing Options monitoring:",
                    f"{type(exc).__name__}: {exc}",
                )

            # Advance the timer even if the Equity cycle fails so that
            # a temporary error cannot cause rapid repeated retries.
            equity_last_run_at = datetime.now(IST)

        print(f"EARLY PAPER QUALIFICATION CYCLE {cycle}/{max_cycles}")
        print("IST:", now.isoformat(timespec="seconds"))

        try:
            result = run_v21_2_21_automated_engine(
                interval_seconds=interval_seconds,
                max_observations=max_observations,
                current_time=now,
                paper_trade_enabled=False,
                buyability_scan_enabled=True,
                paper_trade_symbol=None,
                paper_trade_quantity=None,
                paper_trade_id=None,
                observation_store=observation_store,
                lifecycle_store=lifecycle_store,
                recovery_journey_store=recovery_journey_store,
            )
        except Exception as exc:
            print("Qualification cycle failed:", f"{type(exc).__name__}: {exc}")
            traceback.print_exc()
            return {
                "Status": "EARLY_PAPER_RUNNER_ENGINE_ERROR",
                "Reason": f"{type(exc).__name__}: {exc}",
                "Cycle": cycle,
                "Paper Trade": False,
                "Live Order": False,
            }

        last_result = result
        status = result.get("Status")
        paper_trade = result.get("Paper Trade") is True
        handoff = result.get("Paper Handoff Result") or {}
        handoff_status = handoff.get("Status") if isinstance(handoff, dict) else None

        print("Early cycle status:", status)
        print("Paper Trade:", paper_trade)
        print("Paper Handoff:", handoff_status or "NONE")
        print("Live Order:", result.get("Live Order", False))

        unified_observation = result.get("Unified_Observation")
        if isinstance(unified_observation, dict):
            adapter_status = unified_observation.get("Status")
            adapter_reason = unified_observation.get("Reason")

            if adapter_status is not None:
                print("B2 Momentum Adapter Status:", adapter_status)

            if adapter_reason is not None:
                print("B2 Momentum Adapter Reason:", adapter_reason)

        if paper_trade or handoff_status == "PAPER_HANDOFF_OPENED":
            print("AUTOMATIC PAPER TRADE OPENED")
            return {
                "Status": "EARLY_PAPER_TRADE_OPENED",
                "Cycle": cycle,
                "Engine Status": status,
                "Engine Result": result,
                "Paper Trade": True,
                "Live Order": False,
            }

        if status in CONTINUE_STATUSES:
            print("No qualifying candidate yet; continuing observation.")
            time_module.sleep(interval_seconds)
            continue

        print("Unexpected engine status; stopping fail-closed:", status)
        return {
            "Status": "EARLY_PAPER_RUNNER_STOPPED",
            "Reason": f"Unexpected engine status: {status}",
            "Cycle": cycle,
            "Engine Result": result,
            "Paper Trade": False,
            "Live Order": False,
        }

    return {
        "Status": "EARLY_PAPER_RUNNER_MAX_CYCLES_REACHED",
        "Reason": "Maximum qualification-cycle safety limit reached.",
        "Cycles Completed": max_cycles,
        "Last Engine Result": last_result,
        "Paper Trade": False,
        "Live Order": False,
    }
