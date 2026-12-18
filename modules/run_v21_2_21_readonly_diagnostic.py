"""JKJ V21.2.21 read-only diagnostic."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from modules.intraday_zerodha_session_manager import (
    read_session_token,
    _build_kite_from_token_result,
)
from modules import nifty_option_v21_2_21_automated_engine as engine
from modules.jkj_research_json_io import write_json_new

IST = ZoneInfo("Asia/Kolkata")
INTERVAL_SECONDS = 15
MAX_OBSERVATIONS = 4
STRIKES_EACH_SIDE = 10


def main():
    started_at = datetime.now(IST)

    print("JKJ V21.2.21 READ-ONLY DIAGNOSTIC")
    print("Live Order: False | Paper Trade: False")

    token = read_session_token()
    if not token:
        print("STOPPED: No saved session token.")
        return

    validation = _build_kite_from_token_result(token)
    if (
        not isinstance(validation, dict)
        or validation.get("Status") != "VALID"
        or validation.get("Kite") is None
    ):
        print("STOPPED: Existing session did not validate.")
        return

    session_result = {
        "Status": "SESSION_REUSED",
        "Kite": validation["Kite"],
    }

    observation_store = {}
    lifecycle_store = {}
    recovery_journey_store = {}
    progressive_watch_store = {}

    original_get_kite_session = engine.get_kite_session

    try:
        engine.get_kite_session = lambda: session_result

        result = engine.run_v21_2_21_automated_engine(
            interval_seconds=INTERVAL_SECONDS,
            max_observations=MAX_OBSERVATIONS,
            strikes_each_side=STRIKES_EACH_SIDE,
            current_time=datetime.now(IST),
            paper_trade_enabled=False,
            buyability_scan_enabled=True,
            observation_store=observation_store,
            lifecycle_store=lifecycle_store,
            recovery_journey_store=recovery_journey_store,
            progressive_watch_store=progressive_watch_store,
        )
    except Exception as exc:
        result = {
            "Status": "ENGINE_EXCEPTION",
            "Error Type": type(exc).__name__,
            "Error": str(exc),
            "Execution Performed": False,
        }
    finally:
        engine.get_kite_session = original_get_kite_session

    completed_at = datetime.now(IST)

    payload = {
        "Diagnostic": "JKJ_V21_2_21_READONLY",
        "Captured At": started_at,
        "Completed At": completed_at,
        "Duration Seconds": (completed_at - started_at).total_seconds(),
        "Session Validation": "EXISTING_TOKEN_VALIDATED",
        "Run Settings": {
            "Interval Seconds": INTERVAL_SECONDS,
            "Maximum Observations": MAX_OBSERVATIONS,
            "Strikes Each Side": STRIKES_EACH_SIDE,
        },
        "Safety": {
            "Live Order": False,
            "Paper Trade": False,
            "Execution Requested": False,
        },
        "Engine Result": result,
        "Stores": {
            "Observation Store": observation_store,
            "Lifecycle Store": lifecycle_store,
            "Recovery Journey Store": recovery_journey_store,
            "Progressive Watch Store": progressive_watch_store,
        },
    }
    if not isinstance(result, dict):
        print("STOPPED: Engine result is not a dictionary.")
        return

    # Require explicit top-level confirmation that both modes are disabled.
    if result.get("Live Order") is not False:
        print("STOPPED: Live Order safety flag is not explicitly False.")
        return

    if result.get("Paper Trade") is not False:
        print("STOPPED: Paper Trade safety flag is not explicitly False.")
        return

    execution_flags = (
        "Execution Performed",
        "Execution_Performed",
        "Paper Execution Performed",
        "Live Order Execution Performed",
        "BUY/SELL Executed",
        "Paper Trade Opened",
        "Trade Executed",
        "Paper Trade Created",
    )

    present_execution_flags = [
        key for key in execution_flags if key in result
    ]

    if not present_execution_flags:
        print("STOPPED: No explicit execution status was returned.")
        return

    unsafe_execution_flags = [
        key for key in present_execution_flags
        if result.get(key) is not False
    ]
    if unsafe_execution_flags:
        print(
            "STOPPED: Execution status is not explicitly False:",
            unsafe_execution_flags,
        )
        return

    output_dir = Path("diagnostics")
    output_dir.mkdir(parents=True, exist_ok=True)

    filename = (
        "jkj_v21_2_21_readonly_diagnostic_"
        + started_at.strftime("%Y%m%d_%H%M%S")
        + ".json"
    )

    try:
        saved = write_json_new(output_dir / filename, payload)
    except Exception as exc:
        print("SAVE FAILED:", type(exc).__name__, str(exc))
        return

    print("DIAGNOSTIC SAVED:", saved)
    print("ENGINE STATUS:", result.get("Status"))
    print("LIVE ORDER: False")
    print("PAPER TRADE: False")


if __name__ == "__main__":
    main()
