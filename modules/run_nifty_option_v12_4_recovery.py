"""
JKJ AI Trader — V12.4 Recovered Paper-Position Runner

Uses an existing validated Zerodha session and processes
only OPEN positions recovered from the V11 paper journal.

No entry logic, live orders, or new positions.
"""

import sys

from modules.intraday_zerodha_session_manager import get_kite_session
from modules.nifty_option_v12_4_recovery_manager import (
    recover_and_monitor_open_positions,
)
from modules.paper_trade_journal import recover_open_trades
from modules.intraday_option_paper_monitor_bridge import (
    monitor_real_market_paper_position,
)
from modules.intraday_paper_trading import process_paper_exit


def _load_nfo_instruments(kite):
    return kite.instruments("NFO")


def _fetch_position_quote(kite, trading_symbol):
    key = f"NFO:{trading_symbol}"
    return kite.quote([key])


def main():
    print("=" * 65)
    print("JKJ AI Trader — V12.4 Recovered Paper-Position Runner")
    print("=" * 65)

    session = get_kite_session()
    if not isinstance(session, dict):
        print("STOP: Kite session manager returned an invalid result.")
        return 1

    if session.get("Status") not in {
        "SESSION_REUSED",
        "AUTHENTICATED_AND_VERIFIED",
    }:
        print("STOP: Kite session is not validated.")
        print("Session status:", session.get("Status"))
        print("Reason:", session.get("Reason", "No reason supplied."))
        return 1

    kite = session.get("Kite")
    if kite is None:
        print("STOP: Validated session did not provide a Kite client.")
        return 1

    print("Kite session:", session["Status"])
    print("Recovering existing OPEN paper positions...")

    result = recover_and_monitor_open_positions(
        kite=kite,
        recover_open_trades=recover_open_trades,
        load_nfo_instruments=_load_nfo_instruments,
        fetch_quotes=_fetch_position_quote,
        monitor_position=monitor_real_market_paper_position,
        process_exit=process_paper_exit,
    )

    print("V12.4 result:", result)

    if not isinstance(result, dict):
        print("STOP: Recovery manager returned an invalid result.")
        return 1

    if result.get("Status") in {"COMPLETED", "NO_OPEN_POSITIONS"}:
        print("V12.4 recovery run finished.")
        return 0

    print("STOP: Recovery did not complete safely. No retry initiated.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
