"""
JKJ AI Trader — V21.2.21 Automatic Paper Session Runner

Session rules:
    - Wait for 09:15 market open.
    - Scan continuously during the session.
    - Maximum ONE open paper trade at a time.
    - After a paper trade is closed, resume scanning for the next trade.
    - New entries are allowed only until 14:30 IST.
    - Existing positions remain subject to the existing risk/exit logic.
    - Stop the session at 15:30 IST.
    - Live orders remain disabled.
    - Existing V21.2.21 qualification/evidence/decision/risk logic
      is not duplicated or weakened here.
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

from modules.paper_trade_journal import (
    PaperTradeJournalError,
    get_trade_snapshot,
    recover_open_trades,
)

from modules.intraday_zerodha_session_manager import get_kite_session

from modules.intraday_option_position_observation_bridge import (
    PositionObservationHistory,
)

from modules.intraday_option_paper_position_monitor_adapter import (
    monitor_existing_paper_position,
)


MARKET_OPEN = time(9, 15)
NEW_ENTRY_CUTOFF = time(14, 30)
MARKET_CLOSE = time(15, 30)

IST = ZoneInfo("Asia/Kolkata")

SCAN_INTERVAL_SECONDS = 15
MAX_OBSERVATIONS = 4
STRIKES_EACH_SIDE = 10


def current_time() -> time:
    return datetime.now(IST).time()


def wait_for_market_open() -> bool:
    """Wait until 09:15 IST. Return False if interrupted."""
    while True:
        now = current_time()

        if now >= MARKET_OPEN:
            return True

        remaining = (
            datetime.combine(datetime.now(IST).date(), MARKET_OPEN, tzinfo=IST)
            - datetime.combine(datetime.now(IST).date(), now, tzinfo=IST)
        ).total_seconds()

        wait_seconds = max(1, min(remaining, 30))

        print(
            f"Waiting for market open — current time "
            f"{datetime.now(IST).strftime('%H:%M:%S')} IST"
        )

        try:
            sleep_time.sleep(wait_seconds)
        except KeyboardInterrupt:
            print()
            print("Manual stop requested while waiting for market open.")
            return False


def is_market_open() -> bool:
    return MARKET_OPEN <= current_time() <= MARKET_CLOSE


def new_entries_allowed() -> bool:
    return MARKET_OPEN <= current_time() < NEW_ENTRY_CUTOFF


def extract_handoff_status(result):
    if not isinstance(result, dict):
        return None

    handoff = result.get("Paper Handoff Result")

    if not isinstance(handoff, dict):
        return None

    return handoff.get("Status")


def extract_trade_state(result):
    if not isinstance(result, dict):
        return None

    return result.get("Paper Trade")


def recover_active_trade_id():
    """Recover exactly one authoritative OPEN paper trade, if present."""
    try:
        open_trades = recover_open_trades()
    except PaperTradeJournalError as exc:
        print()
        print("SAFETY STOP — paper journal recovery failed:", repr(exc))
        return None, False

    if len(open_trades) > 1:
        print()
        print(
            "SAFETY STOP — multiple OPEN paper trades found in the journal."
        )
        print("Maximum simultaneous trades is 1.")
        return None, False

    if len(open_trades) == 1:
        trade = open_trades[0]
        trade_id = trade.get("Trade ID")

        if not isinstance(trade_id, str) or not trade_id.strip():
            print()
            print(
                "SAFETY STOP — recovered OPEN trade has no valid Trade ID."
            )
            return None, False

        print()
        print("RECOVERED OPEN PAPER TRADE")
        print("Trade ID:", trade_id)
        print("Symbol:", trade.get("Symbol"))
        print("Current Quantity:", trade.get("Current Quantity"))
        print("Status:", trade.get("Status"))

        return trade_id, True

    return None, True


def check_active_trade(trade_id):
    """Return OPEN, CLOSED, or ERROR from the authoritative journal."""
    try:
        trade = get_trade_snapshot(trade_id)
    except PaperTradeJournalError as exc:
        print()
        print(
            "SAFETY STOP — could not read active paper trade journal:",
            repr(exc),
        )
        return "ERROR", None

    if trade is None:
        print()
        print(
            "SAFETY STOP — active Trade ID is missing from the journal:",
            trade_id,
        )
        return "ERROR", None

    status = trade.get("Status")
    quantity = trade.get("Current Quantity")

    if status == "OPEN" and isinstance(quantity, int) and quantity > 0:
        return "OPEN", trade

    if status == "CLOSED" and quantity == 0:
        return "CLOSED", trade

    print()
    print("SAFETY STOP — inconsistent paper trade state.")
    print("Trade ID:", trade_id)
    print("Status:", status)
    print("Current Quantity:", quantity)

    return "ERROR", trade


def run_automatic_paper_session() -> None:
    # Persist observation/lifecycle/recovery state across engine cycles.
    # Candidates can therefore develop progressively throughout the
    # trading session instead of resetting after every 4-observation cycle.
    observation_store = create_intraday_observation_store()
    lifecycle_store = {}
    recovery_journey_store = {}
    progressive_watch_store = create_progressive_watch_store()

    print()
    print("=" * 75)
    print("JKJ AI TRADER — V21.2.21 AUTOMATIC PAPER SESSION")
    print("=" * 75)
    print("Market Open:", "09:15 IST")
    print("New Entry Cutoff:", "14:30 IST")
    print("Market Close:", "15:30 IST")
    print("Scan Interval:", SCAN_INTERVAL_SECONDS, "seconds")
    print("Maximum Simultaneous Paper Trades:", 1)
    print("Live Order:", LIVE_ORDER)
    print("Module Paper Trade:", PAPER_TRADE)
    print("Automatic Paper Trade: ENABLED")
    print()

    # Absolute live-order safety boundary.
    if LIVE_ORDER is not False:
        print("SAFETY STOP — LIVE_ORDER is not False.")
        return

    # The module-level PAPER_TRADE flag must remain disabled.
    # The existing engine is responsible for its controlled paper-trade
    # handoff when paper_trade_enabled=True is supplied.
    if PAPER_TRADE is not False:
        print(
            "SAFETY STOP — engine module-level PAPER_TRADE "
            "is not False."
        )
        return

    if not wait_for_market_open():
        return

    cycle = 0
    active_trade_id = None
    open_trade = False
    completed_trades = 0

    # Reuse one verified Kite session and maintain independent
    # position-observation history for this runner session.
    kite = None
    position_observation_history = PositionObservationHistory()
    instrument_cache = {}

    # Recover the authoritative persistent paper-trade state.
    # If one OPEN trade exists, this session resumes monitoring it.
    active_trade_id, recovery_ok = recover_active_trade_id()

    if not recovery_ok:
        print()
        print("Session cannot safely continue.")
        return

    open_trade = active_trade_id is not None

    if open_trade:
        print()
        print("Existing OPEN paper trade will be monitored.")
    else:
        print()
        print("No existing OPEN paper trade found.")
        print("Automatic entry scanning is available.")

    print()
    print("=" * 75)
    print("MARKET SESSION STARTED")
    print("=" * 75)

    while is_market_open():

        now = current_time()

        # ---------------------------------------------------------
        # NEW ENTRY CUTOFF
        # ---------------------------------------------------------
        if now >= NEW_ENTRY_CUTOFF and not open_trade:
            print()
            print("=" * 75)
            print("14:30 NEW-ENTRY CUTOFF REACHED")
            print("=" * 75)
            print("No further paper entries will be opened today.")
            print("Session monitoring will continue until 15:30.")

            try:
                sleep_time.sleep(SCAN_INTERVAL_SECONDS)
            except KeyboardInterrupt:
                print()
                print("Manual stop requested.")
                break

            continue

        # ---------------------------------------------------------
        # If a trade is already open, do not request another
        # automatic candidate.
        #
        # The existing V21.2.21 paper-trade lifecycle remains the
        # authority for the actual trade state.
        # ---------------------------------------------------------
        if open_trade:
            print()
            print(
                f"OPEN PAPER TRADE — monitoring "
                f"({datetime.now(IST).strftime('%H:%M:%S')} IST)"
            )

            # Always start with the authoritative journal snapshot.
            trade_status, trade = check_active_trade(active_trade_id)

            if trade_status == "CLOSED":
                print("Paper trade is already CLOSED in the journal.")
                print("Trade ID:", active_trade_id)
                print("Exit Time:", trade.get("Exit Time"))
                print("Exit Reason:", trade.get("Exit Reason"))

                active_trade_id = None
                open_trade = False
                continue

            if trade_status != "OPEN":
                print("AUTOMATIC SESSION STOPPED FOR SAFETY.")
                print("Could not verify the OPEN trade.")
                break

            # Authenticate only when an OPEN position actually needs
            # monitoring. Cache the verified session for this runner.
            if kite is None:
                try:
                    session_result = get_kite_session()
                except Exception as exc:
                    print("SAFETY STOP — Zerodha session error:", repr(exc))
                    break

                if (
                    not isinstance(session_result, dict)
                    or session_result.get("Status") not in {
                        "SESSION_REUSED",
                        "AUTHENTICATED_AND_VERIFIED",
                    }
                    or session_result.get("Kite") is None
                ):
                    print("SAFETY STOP — Zerodha session was not verified.")
                    print(
                        "Session result:",
                        session_result.get("Status")
                        if isinstance(session_result, dict)
                        else "INVALID RESULT",
                    )
                    break

                kite = session_result["Kite"]
                print("Verified Zerodha session established for monitoring.")

            monitor_time = datetime.now(IST)

            monitor_result = monitor_existing_paper_position(
                kite=kite,
                paper_trade=trade,
                current_time=monitor_time,
                observation_history=position_observation_history,
                instrument_cache=instrument_cache,
            )

            if not isinstance(monitor_result, dict):
                print("SAFETY STOP — monitor returned an invalid result.")
                break

            monitor_status = monitor_result.get("Status")
            print("Monitor Status:", monitor_status)

            # These conditions are temporary. Keep the trade OPEN and
            # retry on the next cycle without allowing a new entry.
            retryable_statuses = {
                "INSUFFICIENT_HISTORY",
                "MONITOR_BLOCKED_STALE_QUOTE",
                "MONITOR_BLOCKED_MARKET_DATA",
            }

            if monitor_status in retryable_statuses:
                print("Monitoring will retry. Existing position remains OPEN.")
                try:
                    sleep_time.sleep(SCAN_INTERVAL_SECONDS)
                except KeyboardInterrupt:
                    print()
                    print("Manual stop requested.")
                    break
                continue

            if monitor_status != "PAPER_POSITION_MONITORED":
                print("SAFETY STOP — position monitoring did not complete.")
                print("Reason:", monitor_result.get("Reason"))
                print("No new paper trade will be opened.")
                break

            exit_result = monitor_result.get("Exit Result")

            if (
                not isinstance(exit_result, dict)
                or exit_result.get("Status") not in {"HOLD", "RECORDED"}
            ):
                print("SAFETY STOP — exit result is not verified.")
                break

            print("V10 Decision:", monitor_result.get("Decision"))
            print("Exit Processing:", exit_result.get("Status"))
            print("Observed Price:", monitor_result.get("Current Price"))

            # Re-read the journal after every successful monitoring cycle.
            # The journal, not the monitor response, is authoritative.
            trade_status, updated_trade = check_active_trade(active_trade_id)

            if trade_status == "OPEN":
                print("Journal confirms position remains OPEN.")
                print("Trade ID:", active_trade_id)
                print("Remaining Quantity:", updated_trade.get("Current Quantity"))

                try:
                    sleep_time.sleep(SCAN_INTERVAL_SECONDS)
                except KeyboardInterrupt:
                    print()
                    print("Manual stop requested.")
                    break

                continue

            if trade_status == "CLOSED":
                print()
                print("=" * 75)
                print("PAPER TRADE CLOSED — JOURNAL VERIFIED")
                print("=" * 75)
                print("Trade ID:", active_trade_id)
                print("Exit Time:", updated_trade.get("Exit Time"))
                print("Exit Reason:", updated_trade.get("Exit Reason"))
                print("Final Quantity:", updated_trade.get("Current Quantity"))
                print("Trade sequence completed:", completed_trades)
                print()

                active_trade_id = None
                open_trade = False
                continue

            print("SAFETY STOP — post-monitor journal verification failed.")
            print("No additional paper trade will be opened.")
            break

        cycle += 1

        print()
        print("-" * 75)
        print(
            f"AUTOMATIC ENTRY CYCLE {cycle} — "
            f"{datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S')} IST"
        )
        print("-" * 75)

        if not new_entries_allowed():
            print("New entries are closed for today. Monitoring continues until market close.")
            time.sleep(SCAN_INTERVAL_SECONDS)
            continue

        try:
            result = run_v21_2_21_automated_engine(
                interval_seconds=SCAN_INTERVAL_SECONDS,
                max_observations=MAX_OBSERVATIONS,
                strikes_each_side=STRIKES_EACH_SIDE,
                paper_trade_enabled=True,
                paper_trade_symbol=None,
                paper_trade_quantity=None,
                paper_trade_id=None,
                buyability_scan_enabled=False,
                observation_store=observation_store,
                lifecycle_store=lifecycle_store,
                recovery_journey_store=recovery_journey_store,
                progressive_watch_store=progressive_watch_store,
            )

        except KeyboardInterrupt:
            print()
            print("Manual stop requested.")
            break

        except Exception as exc:
            print()
            print("AUTOMATIC CYCLE ERROR:", repr(exc))
            print("No new trade will be assumed from this cycle.")
            print("Waiting before the next cycle...")

            try:
                sleep_time.sleep(SCAN_INTERVAL_SECONDS)
            except KeyboardInterrupt:
                print()
                print("Manual stop requested.")
                break

            continue

        handoff_status = extract_handoff_status(result)
        trade_state = extract_trade_state(result)

        print()
        print(
            "Cycle Status:",
            result.get("Status") if isinstance(result, dict) else None,
        )
        print("Paper Trade State:", trade_state)
        print("Paper Handoff:", handoff_status)

        if handoff_status == "PAPER_HANDOFF_OPENED":
            handoff = (
                result.get("Paper Handoff Result")
                if isinstance(result, dict)
                else None
            )

            trade_id = (
                handoff.get("Trade ID")
                if isinstance(handoff, dict)
                else None
            )

            if not isinstance(trade_id, str) or not trade_id.strip():
                print()
                print(
                    "SAFETY STOP — paper handoff opened without "
                    "a valid Trade ID."
                )
                break

            # Verify the persistent journal before considering
            # the position active.
            trade_status, trade = check_active_trade(trade_id)

            if trade_status != "OPEN":
                print()
                print(
                    "SAFETY STOP — paper handoff did not produce "
                    "a verifiable OPEN journal state."
                )
                break

            active_trade_id = trade_id
            open_trade = True
            completed_trades += 1

            print()
            print("=" * 75)
            print("PAPER TRADE OPENED")
            print("=" * 75)
            print("Trade sequence:", completed_trades)
            print("Trade ID:", active_trade_id)
            print("Symbol:", trade.get("Symbol"))
            print("Quantity:", trade.get("Current Quantity"))
            print("Status:", trade.get("Status"))
            print("Maximum simultaneous trades: 1")
            print("Persistent journal confirms the position is OPEN.")
            print()

            continue

        print()
        print("No paper trade opened in this cycle.")
        print("Returning to automatic scanning.")

        try:
            sleep_time.sleep(SCAN_INTERVAL_SECONDS)
        except KeyboardInterrupt:
            print()
            print("Manual stop requested.")
            break

    print()
    print("=" * 75)
    print("JKJ V21.2.21 AUTOMATIC PAPER SESSION ENDED")
    print("=" * 75)
    print("Completed Paper Trades:", completed_trades)
    print("Live Order:", LIVE_ORDER)
    print("New Entry Cutoff:", "14:30 IST")
    print("=" * 75)


if __name__ == "__main__":
    run_automatic_paper_session()
