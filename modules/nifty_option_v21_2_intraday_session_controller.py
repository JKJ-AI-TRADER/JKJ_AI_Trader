"""
JKJ AI Trader
V21.2 — Controlled Intraday Session Controller

Purpose:
    Orchestrate repeated V21.2.21 discovery cycles during the
    intraday session without changing the existing observation,
    qualification, evidence, decision, risk, or paper-handoff
    safety boundaries.

Design:
    - Controlled discovery cycles (default: 5 minutes)
    - One OPEN paper position maximum
    - New-entry cutoff enforced separately from position monitoring
    - Existing paper-trade journal is the source of truth
    - Existing V21.2.21 engine remains responsible for opportunity analysis
    - Existing paper handoff remains the final execution boundary
    - Observation-only by default
    - Live orders remain disabled

Wisdom Before Wealth.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import Any, Dict, List, Optional

from modules.paper_trade_journal import recover_open_trades


DEFAULT_CYCLE_SECONDS = 300
DEFAULT_NEW_ENTRY_CUTOFF = time(14, 30)


@dataclass(frozen=True)
class IntradaySessionConfig:
    """Immutable session-controller safety configuration."""

    cycle_seconds: int = DEFAULT_CYCLE_SECONDS
    new_entry_cutoff: time = DEFAULT_NEW_ENTRY_CUTOFF
    max_open_paper_positions: int = 1

    # Controller starts in observation-only mode.
    paper_trading_enabled: bool = False

    # Live broker orders are never enabled by this controller.
    live_orders_enabled: bool = False


def _time_value(value: Any) -> Optional[time]:
    """Return a valid time value or None."""
    if isinstance(value, time):
        return value

    if isinstance(value, datetime):
        return value.time()

    return None


def is_before_new_entry_cutoff(
    current_time: Any,
    cutoff: time = DEFAULT_NEW_ENTRY_CUTOFF,
) -> bool:
    """Return True only while new entries are permitted."""
    current = _time_value(current_time)

    if current is None:
        return False

    return current < cutoff


def recover_open_paper_positions() -> Dict[str, Any]:
    """
    Read the existing paper-trade journal.

    No new state store is created here.
    """
    try:
        trades = recover_open_trades()
    except Exception as exc:
        return {
            "Status": "OPEN_POSITION_STATE_UNAVAILABLE",
            "Open Positions": [],
            "Open Position Count": None,
            "Error Type": type(exc).__name__,
            "Error": str(exc),
        }

    if not isinstance(trades, list):
        return {
            "Status": "OPEN_POSITION_STATE_INVALID",
            "Open Positions": [],
            "Open Position Count": None,
        }

    valid_open_trades: List[Dict[str, Any]] = [
        trade
        for trade in trades
        if isinstance(trade, dict)
        and trade.get("Status") == "OPEN"
    ]

    return {
        "Status": "OPEN_POSITION_STATE_AVAILABLE",
        "Open Positions": valid_open_trades,
        "Open Position Count": len(valid_open_trades),
    }


def evaluate_entry_permission(
    current_time: Any,
    config: IntradaySessionConfig = IntradaySessionConfig(),
    open_position_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Evaluate controller-level permission for a NEW paper entry.

    This function does not generate a signal and does not execute a trade.
    """
    if not isinstance(config, IntradaySessionConfig):
        return {
            "Status": "ENTRY_BLOCKED_CONFIG_INVALID",
            "Entry Permitted": False,
        }

    if config.live_orders_enabled is not False:
        return {
            "Status": "ENTRY_BLOCKED_LIVE_ORDER_CONTROLLER_FLAG",
            "Entry Permitted": False,
        }

    if config.max_open_paper_positions != 1:
        return {
            "Status": "ENTRY_BLOCKED_POSITION_LIMIT_INVALID",
            "Entry Permitted": False,
        }

    if not isinstance(config.paper_trading_enabled, bool):
        return {
            "Status": "ENTRY_BLOCKED_PAPER_FLAG_INVALID",
            "Entry Permitted": False,
        }

    current = _time_value(current_time)
    if current is None:
        return {
            "Status": "ENTRY_BLOCKED_TIME_INVALID",
            "Entry Permitted": False,
        }

    if not is_before_new_entry_cutoff(
        current,
        config.new_entry_cutoff,
    ):
        return {
            "Status": "NEW_ENTRY_CUTOFF_REACHED",
            "Entry Permitted": False,
            "Current Time": current.isoformat(),
            "New Entry Cutoff": config.new_entry_cutoff.isoformat(),
        }

    if not isinstance(open_position_result, dict):
        return {
            "Status": "ENTRY_BLOCKED_OPEN_POSITION_STATE_MISSING",
            "Entry Permitted": False,
        }

    if open_position_result.get("Status") != "OPEN_POSITION_STATE_AVAILABLE":
        return {
            "Status": "ENTRY_BLOCKED_OPEN_POSITION_STATE_UNAVAILABLE",
            "Entry Permitted": False,
            "Open Position State": open_position_result,
        }

    count = open_position_result.get("Open Position Count")

    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return {
            "Status": "ENTRY_BLOCKED_OPEN_POSITION_COUNT_INVALID",
            "Entry Permitted": False,
        }

    if count >= config.max_open_paper_positions:
        return {
            "Status": "OPEN_PAPER_POSITION_EXISTS",
            "Entry Permitted": False,
            "Open Position Count": count,
        }

    if config.paper_trading_enabled is not True:
        return {
            "Status": "ENTRY_ANALYSIS_ONLY",
            "Entry Permitted": False,
            "Open Position Count": count,
            "Reason": "Controller remains observation-only.",
        }

    return {
        "Status": "ENTRY_CONTROLLER_PERMISSION_GRANTED",
        "Entry Permitted": True,
        "Open Position Count": count,
        "Current Time": current.isoformat(),
        "New Entry Cutoff": config.new_entry_cutoff.isoformat(),
    }


def build_session_cycle_state(
    current_time: Any,
    config: IntradaySessionConfig = IntradaySessionConfig(),
) -> Dict[str, Any]:
    """
    Build a side-effect-free controller cycle state.

    No broker access and no trade execution occur here.
    """
    position_state = recover_open_paper_positions()

    permission = evaluate_entry_permission(
        current_time=current_time,
        config=config,
        open_position_result=position_state,
    )

    return {
        "Status": "SESSION_CYCLE_STATE_READY",
        "Current Time": (
            current_time.isoformat()
            if isinstance(current_time, datetime)
            else None
        ),
        "New Entry Cutoff": config.new_entry_cutoff.isoformat(),
        "Cycle Seconds": config.cycle_seconds,
        "Position State": position_state,
        "Entry Permission": permission,
        "Live Order": False,
        "Paper Trade": False,
    }


def run_intraday_session_controller(
    current_time: Optional[datetime] = None,
    config: IntradaySessionConfig = IntradaySessionConfig(),
) -> Dict[str, Any]:
    """
    Run one controlled discovery cycle.

    V21.2.21 is invoked in observation/evidence/decision/risk-only mode.
    Paper trading remains disabled at the controller level.
    """
    if current_time is None:
        current_time = datetime.now()

    cycle_state = build_session_cycle_state(
        current_time=current_time,
        config=config,
    )

    entry_permission = cycle_state["Entry Permission"]

    if entry_permission.get("Status") not in {
        "ENTRY_ANALYSIS_ONLY",
        "ENTRY_CONTROLLER_PERMISSION_GRANTED",
        "OPEN_PAPER_POSITION_EXISTS",
    }:
        return {
            "Status": "INTRADAY_SESSION_CYCLE_BLOCKED",
            "Cycle State": cycle_state,
            "Discovery Invoked": False,
            "Paper Trade Opened": False,
            "Live Order": False,
            "Paper Trade": False,
        }

    from modules.nifty_option_v21_2_21_automated_engine import (
        run_v21_2_21_automated_engine,
    )

    engine_result = run_v21_2_21_automated_engine(
        current_time=current_time,
        paper_trade_enabled=False,
    )

    if not isinstance(engine_result, dict):
        return {
            "Status": "INTRADAY_SESSION_ENGINE_RESULT_INVALID",
            "Cycle State": cycle_state,
            "Discovery Invoked": True,
            "Engine Result": engine_result,
            "Paper Trade Opened": False,
            "Live Order": False,
            "Paper Trade": False,
        }

    return {
        "Status": "INTRADAY_SESSION_CYCLE_COMPLETE",
        "Cycle State": cycle_state,
        "Discovery Invoked": True,
        "Engine Result": engine_result,
        "Paper Trade Opened": engine_result.get("Paper Trade") is True,
        "Live Order": engine_result.get("Live Order") is True,
        "Paper Trade": engine_result.get("Paper Trade") is True,
    }


if __name__ == "__main__":
    result = run_intraday_session_controller()
    print("JKJ V21.2 INTRADAY SESSION CONTROLLER")
    print(f"Status: {result['Status']}")
    print(f"Discovery Invoked: {result['Discovery Invoked']}")
    print(f"Paper Trade Opened: {result['Paper Trade Opened']}")
    print(f"Live Order: {result['Live Order']}")
    print(f"Paper Trade: {result['Paper Trade']}")
