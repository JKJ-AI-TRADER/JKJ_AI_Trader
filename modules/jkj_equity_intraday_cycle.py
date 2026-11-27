"""
JKJ Equity Intraday Cycle

Purpose:
    Run one controlled intraday Equity qualification cycle.

Safety:
    - No live orders
    - No paper-trade handoff
    - Does not modify the existing NIFTY/options workflow
    - Uses a separate refresh cycle rather than the 15-second NIFTY loop
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from modules.stock_universe import STOCK_UNIVERSE
from modules.stock_scanner import scan_stocks
from modules.intraday_data_provider import get_intraday_history
from modules.jkj_equity_intraday_runner import process_equity_candidates


IST = ZoneInfo("Asia/Kolkata")


def run_equity_intraday_cycle(kite=None):
    """
    Run one Equity scanner -> history -> qualification cycle.

    Returns a structured result for observation/reporting only.
    """

    timestamp = datetime.now(IST).isoformat()

    print()
    print("=" * 72)
    print("JKJ EQUITY INTRADAY CYCLE")
    print("=" * 72)
    print(f"Time: {timestamp}")
    print(f"Stocks in universe: {len(STOCK_UNIVERSE)}")
    print("Live Order: False")
    print("Paper Trade: False")
    print()

    # ------------------------------------------------------------
    # 1. Scan the Equity universe
    # ------------------------------------------------------------
    print("[1/3] Running Equity stock scanner...")

    scan_results = scan_stocks(STOCK_UNIVERSE)

    eligible_candidates = [
        result
        for result in scan_results
        if result.get("Final Action") in {
            "BUY NOW",
            "WATCH FOR BUY",
        }
    ]

    print(f"Scanner results: {len(scan_results)}")
    print(f"Eligible for intraday qualification: "
          f"{len(eligible_candidates)}")

    if not eligible_candidates:
        print("No BUY NOW / WATCH FOR BUY candidates.")
        return {
            "Status": "NO_SCANNER_CANDIDATES",
            "Timestamp": timestamp,
            "Scanner Results": len(scan_results),
            "Eligible Candidates": 0,
            "Qualified Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    # ------------------------------------------------------------
    # 2. Fetch intraday history for eligible stocks
    # ------------------------------------------------------------
    print()
    print("[2/3] Fetching 5-minute intraday history...")

    history_by_symbol = {}

    for candidate in eligible_candidates:
        symbol = candidate.get("Symbol")

        if not symbol:
            continue

        try:
            history = get_intraday_history(symbol, interval="5m")

            if history is not None and not history.empty:
                history_by_symbol[symbol] = history
                print(f"  {symbol}: history ready ({len(history)} rows)")
            else:
                print(f"  {symbol}: no usable history")

        except Exception as exc:
            print(f"  {symbol}: history error -> {exc}")

    print(
        f"Usable intraday histories: "
        f"{len(history_by_symbol)}"
    )

    if not history_by_symbol:
        print("No usable intraday history.")
        return {
            "Status": "NO_INTRADAY_HISTORY",
            "Timestamp": timestamp,
            "Scanner Results": len(scan_results),
            "Eligible Candidates": len(eligible_candidates),
            "History Available": 0,
            "Qualified Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    # ------------------------------------------------------------
    # 3. Run existing Equity qualification logic
    # ------------------------------------------------------------
    print()
    print("[3/3] Running Equity intraday qualification...")

    result = process_equity_candidates(
        candidates=eligible_candidates,
        history_by_symbol=history_by_symbol,
        quote_evidence_by_symbol=None,
    )

    qualified_candidates = result.get(
        "Qualified Candidates",
        []
    )

    print()
    print("-" * 72)
    print("EQUITY CYCLE RESULT")
    print("-" * 72)

    print(f"Status: {result.get('Status', 'UNKNOWN')}")
    print(f"Qualified candidates: {len(qualified_candidates)}")

    if qualified_candidates:
        for candidate in qualified_candidates:
            print(
                f"  {candidate.get('Symbol', 'UNKNOWN')} | "
                f"Action: {candidate.get('Final Action', 'UNKNOWN')}"
            )
    else:
        print("No Equity candidates qualified.")

    print("-" * 72)
    print("Live Order: False")
    print("Paper Trade: False")
    print("=" * 72)

    return {
        "Status": result.get("Status", "UNKNOWN"),
        "Timestamp": timestamp,
        "Scanner Results": len(scan_results),
        "Eligible Candidates": len(eligible_candidates),
        "History Available": len(history_by_symbol),
        "Qualified Candidates": qualified_candidates,
        "Live Order": False,
        "Paper Trade": False,
    }
