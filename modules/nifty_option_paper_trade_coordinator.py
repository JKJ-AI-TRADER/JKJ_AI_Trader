"""
JKJ AI Trader
V15.3 Paper Trade Coordinator

Purpose:
    Connect the V15.1 qualification layer and V15.2 entry
    bridge to the existing V11 paper-trading engine.

Flow:

    V14.5 Exit Qualification
            ↓
    V15.1 Paper Trade Qualification
            ↓
    V15.2 Entry Bridge
            ↓
    V11 open_paper_trade()
            ↓
       OPEN PAPER TRADE

This module does NOT:
    - place real orders
    - connect to Zerodha
    - generate trading signals
    - modify V11
    - modify V12/V13/V14
    - modify main.py

Wisdom Before Wealth.
"""

from modules.nifty_option_paper_trade_qualification import (
    evaluate_paper_trade_qualification,
)

from modules.nifty_option_paper_trade_entry_bridge import (
    prepare_paper_trade_entry,
)

from modules.intraday_paper_trading import (
    open_paper_trade,
)


# ---------------------------------------------------------
# 1. Create paper trade
# ---------------------------------------------------------

def create_qualified_paper_trade(
    exit_qualification,
    quantity,
    trade_id,
    entry_time=None,
    lot_size=None,
):
    """
    Create a V11 paper trade only when the complete
    V14.5 setup is permitted by V15.1 and successfully
    prepared by V15.2.
    """

    # -----------------------------------------------------
    # V15.1 — qualification
    # -----------------------------------------------------

    qualification = evaluate_paper_trade_qualification(
        exit_qualification
    )

    if qualification.get("Status") != "QUALIFIED":
        return {
            "Status": "REJECTED",
            "Stage": "V15.1",
            "Reason": qualification.get(
                "Reason",
                "Paper trade qualification failed",
            ),
        }

    if (
        qualification.get("Paper Trade Permission")
        != "PERMITTED"
    ):
        return {
            "Status": "NOT_PERMITTED",
            "Stage": "V15.1",
            "Reason": qualification.get(
                "Qualification Reason",
                "Paper trade permission not granted",
            ),
            "Paper Trade Qualification": qualification,
        }

    # -----------------------------------------------------
    # Validate verified option lot size
    # -----------------------------------------------------

    qualified_lot_size = qualification.get("Lot Size")
    if (
        isinstance(qualified_lot_size, bool)
        or not isinstance(qualified_lot_size, int)
        or qualified_lot_size <= 0
    ):
        return {
            "Status": "REJECTED",
            "Stage": "V15.1",
            "Reason": "Qualified Lot Size must be a positive integer",
            "Paper Trade Qualification": qualification,
        }

    if lot_size is None:
        lot_size = qualified_lot_size

    if (
        isinstance(lot_size, bool)
        or not isinstance(lot_size, int)
        or lot_size <= 0
        or lot_size != qualified_lot_size
    ):
        return {
            "Status": "REJECTED",
            "Stage": "V15.1",
            "Reason": "Verified Lot Size mismatch",
            "Paper Trade Qualification": qualification,
        }

    if (
        isinstance(quantity, bool)
        or not isinstance(quantity, int)
        or quantity <= 0
        or quantity % lot_size != 0
    ):
        return {
            "Status": "REJECTED",
            "Stage": "V15.1",
            "Reason": "Quantity must be a positive multiple of Lot Size",
            "Paper Trade Qualification": qualification,
        }

    # -----------------------------------------------------
    # V15.2 — entry preparation
    # -----------------------------------------------------

    entry_request = prepare_paper_trade_entry(
        paper_trade_qualification=qualification,
        quantity=quantity,
        trade_id=trade_id,
        entry_time=entry_time,
    )

    if entry_request.get("Status") == "PREPARED" and (
        entry_request.get("Lot Size") != lot_size
        or isinstance(entry_request.get("Lot Size"), bool)
    ):
        return {
            "Status": "REJECTED",
            "Stage": "V15.2",
            "Reason": "V15.2 did not preserve the verified Lot Size",
            "Entry Request": entry_request,
        }

    if entry_request.get("Status") != "PREPARED":
        return {
            "Status": "REJECTED",
            "Stage": "V15.2",
            "Reason": entry_request.get(
                "Reason",
                "Paper trade entry preparation failed",
            ),
            "Paper Trade Qualification": qualification,
        }

    # -----------------------------------------------------
    # V11 — create paper position
    # -----------------------------------------------------

    trade = open_paper_trade(
        trade_id=entry_request["Trade ID"],
        symbol=entry_request["Symbol"],
        instrument_type=entry_request["Instrument Type"],
        entry_price=entry_request["Entry Price"],
        quantity=entry_request["Quantity"],
        stop_loss=entry_request["Stop Loss"],
        target=entry_request["Target"],
        entry_status=entry_request["Entry Status"],
        entry_reason=entry_request["Entry Reason"],
        expiry=entry_request["Expiry"],
        strike=entry_request["Strike"],
        option_type=entry_request["Option Type"],
        underlying=entry_request["Underlying"],
        entry_time=entry_request["Entry Time"],
        lot_size=entry_request["Lot Size"],
        **(
            {"instrument_token": entry_request["Instrument Token"]}
            if "Instrument Token" in entry_request
            else {}
        ),
    )

    # -----------------------------------------------------
    # Validate V11 result
    # -----------------------------------------------------

    if not isinstance(trade, dict):
        return {
            "Status": "ERROR",
            "Stage": "V11",
            "Reason": "V11 did not return a valid trade record",
        }

    if trade.get("Status") != "OPEN":
        return {
            "Status": "ERROR",
            "Stage": "V11",
            "Reason": "V11 paper trade was not opened",
            "Trade": trade,
        }

    # Verify instrument identity when the entry request supplies a token.
    if "Instrument Token" in entry_request:
        if trade.get("Instrument Token") != entry_request["Instrument Token"]:
            return {
                "Status": "ERROR",
                "Stage": "V11",
                "Reason": "V11 returned a mismatched Instrument Token",
                "Trade": trade,
            }

    # Verify the returned record matches the requested trade.
    expected_fields = {
        "Trade ID": entry_request["Trade ID"],
        "Symbol": entry_request["Symbol"],
        "Original Quantity": entry_request["Quantity"],
        "Current Quantity": entry_request["Quantity"],
        "Lot Size": entry_request["Lot Size"],
    }

    for field, expected_value in expected_fields.items():
        actual_value = trade.get(field)

        # Reject booleans and non-integer quantities.
        if field in ("Original Quantity", "Current Quantity"):
            if (
                isinstance(actual_value, bool)
                or not isinstance(actual_value, int)
            ):
                return {
                    "Status": "ERROR",
                    "Stage": "V11",
                    "Reason": (
                        f"V11 returned an invalid {field}"
                    ),
                    "Trade": trade,
                }

        if actual_value != expected_value:
            return {
                "Status": "ERROR",
                "Stage": "V11",
                "Reason": (
                    f"V11 returned a mismatched {field}"
                ),
                "Trade": trade,
            }

    return {
        "Status": "PAPER_TRADE_OPENED",
        "Stage": "V11",
        "Trade": trade,
        "Paper Trade Qualification": qualification,
        "Entry Request": entry_request,
    }
