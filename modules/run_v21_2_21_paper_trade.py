"""Explicitly confirmed entry point for V21.2.21 paper trading.

This starts the existing market-data and decision pipeline only after
the user supplies a symbol, quantity, and explicit confirmation.
Live orders remain disabled.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from modules import nifty_option_v21_2_21_automated_engine as engine

# Preserve the callable alias used by the offline runner tests.
run_v21_2_21_automated_engine = engine.run_v21_2_21_automated_engine


def main():
    print("=" * 70)
    print("JKJ AI TRADER — EXPLICIT PAPER-TRADE RUNNER")
    print("Wisdom Before Wealth")
    print("=" * 70)
    print("Live orders: DISABLED")
    print("Paper trading: requires explicit confirmation")
    print("This will run the existing market-data pipeline.")
    print()

    symbol = input(
        "Enter the exact option trading symbol to qualify: "
    ).strip()
    if not symbol:
        print("CANCELLED: a trading symbol is required.")
        return

    quantity_text = input(
        "Enter paper-trade quantity (positive integer): "
    ).strip()
    try:
        quantity = int(quantity_text)
    except ValueError:
        print("CANCELLED: quantity must be a whole number.")
        return

    if quantity <= 0:
        print("CANCELLED: quantity must be positive.")
        return

    timestamp = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y%m%d-%H%M%S-%f")
    trade_id = f"JKJ-PAPER-{timestamp}"

    print()
    print("Requested symbol:", symbol)
    print("Requested quantity:", quantity)
    print("Trade ID:", trade_id)
    print("Live orders: DISABLED")
    print()
    print("The system will still reject the trade if its")
    print("market evidence, decision, risk, or qualification fails.")
    confirmation = input(
        'To continue, type exactly "OPEN PAPER TRADE": '
    ).strip()

    if confirmation != "OPEN PAPER TRADE":
        print("CANCELLED: no market pipeline started.")
        return

    # Fail closed unless both module-level safety defaults are intact.
    if engine.LIVE_ORDER is not False:
        print("BLOCKED: LIVE_ORDER safety flag is not False.")
        return

    if engine.PAPER_TRADE is not False:
        print("BLOCKED: PAPER_TRADE was already enabled unexpectedly.")
        return

    # Session-only activation: exact user confirmation has been received.
    engine.PAPER_TRADE = True
    try:
        result = run_v21_2_21_automated_engine(
            paper_trade_enabled=True,
            paper_trade_symbol=symbol,
            paper_trade_quantity=quantity,
            paper_trade_id=trade_id,
        )
    finally:
        # Always restore the permanent safe default, including on exceptions.
        engine.PAPER_TRADE = False

    if not isinstance(result, dict):
        print("NOT OPENED/NOT CONFIRMED: engine returned an invalid result.")
        print("No trade can be confirmed by this runner.")
        return

    print()
    print("=" * 70)
    print("PAPER-TRADE RUN RESULT")
    print("=" * 70)
    print("Engine status:", result.get("Status"))
    print("Trade opened:", result.get("Paper Trade", False))
    print("Paper execution:", result.get("Paper Execution Performed", False))
    print("Live order:", result.get("Live Order", False))
    print("Live execution:", result.get("Live Order Execution Performed", False))
    print("BUY/SELL executed:", result.get("BUY/SELL Executed", False))

    handoff = result.get("Paper Handoff Result")
    if isinstance(handoff, dict):
        print("Handoff status:", handoff.get("Status"))
        downstream = handoff.get("V17.8.7 Handoff")
        if isinstance(downstream, dict):
            trade = downstream.get("Trade")
            if isinstance(trade, dict):
                print("V11 trade status:", trade.get("Status"))
                print("Opened trade ID:", trade.get("Trade ID"))

    downstream = (
        handoff.get("V17.8.7 Handoff")
        if isinstance(handoff, dict)
        else None
    )
    trade = downstream.get("Trade") if isinstance(downstream, dict) else None

    trade_record_matches = (
        isinstance(trade, dict)
        and trade.get("Status") == "OPEN"
        and trade.get("Trade ID") == trade_id
        and trade.get("Symbol") == symbol
        and trade.get("Original Quantity") == quantity
        and not isinstance(trade.get("Original Quantity"), bool)
    )

    opened = (
        result.get("Status") == "PAPER_HANDOFF_OPENED"
        and result.get("Paper Trade") is True
        and result.get("Paper Trade Opened") is True
        and result.get("Paper Execution Performed") is True
        and result.get("Live Order") is False
        and result.get("Live Order Execution Performed") is False
        and result.get("BUY/SELL Executed") is False
        and isinstance(handoff, dict)
        and handoff.get("Status")
        == "V21_2_V14_5_PAPER_HANDOFF_COMPLETE"
        and trade_record_matches
    )

    if opened:
        print("CONFIRMED: V11 trade record matches the requested paper trade.")
    else:
        print(
            "NOT OPENED/NOT CONFIRMED: V11 record or safety flags did not "
            "match. Inspect the result; do not force entry."
        )


if __name__ == "__main__":
    main()
