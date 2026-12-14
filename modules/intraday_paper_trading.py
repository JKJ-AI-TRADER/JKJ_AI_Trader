"""
JKJ AI Trader
Intraday Paper Trading Engine V1

Purpose:
    Simulate the lifecycle of an intraday trade without placing
    any real broker orders.

Flow:
    PAPER BUY
        ↓
    OPEN POSITION
        ↓
    UPDATE PRICE / PEAK
        ↓
    EXIT SIGNAL
        ↓
    POSITION & SLICING
        ↓
    PAPER SELL
        ↓
    REMAINING POSITION
        ↓
    CLOSED POSITION

This module does NOT:
    - place live orders
    - connect to Zerodha
    - modify main.py
    - generate trading signals

Wisdom Before Wealth.
"""

import math
from copy import deepcopy

from modules.intraday_trade_logger import (
    create_trade_record,
    update_peak_price,
    record_sell_event,
)

from modules.paper_trade_id_registry import DuplicateTradeIDError

from modules.paper_trade_journal import (
    PaperTradeJournalError,
    open_trade_with_journal,
    save_trade_snapshot,
)

from modules.intraday_position_slicing import (
    calculate_slice_plan,
)


def _coerce_finite_price(value):
    """Return a finite numeric price or None; reject booleans."""
    if isinstance(value, bool):
        return None
    try:
        price = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return price if math.isfinite(price) else None


# ---------------------------------------------------------
# 1. Open a paper trade
# ---------------------------------------------------------

def open_paper_trade(
    trade_id,
    symbol,
    instrument_type,
    entry_price,
    quantity,
    stop_loss=None,
    target=None,
    momentum_score=None,
    entry_status=None,
    entry_reason=None,
    expiry=None,
    strike=None,
    option_type=None,
    underlying=None,
    entry_time=None,
    instrument_token=None,
    lot_size=None,
):
    """
    Open a new paper-trading position.
    """

    trade = create_trade_record(
        trade_id=trade_id,
        symbol=symbol,
        instrument_type=instrument_type,
        expiry=expiry,
        strike=strike,
        option_type=option_type,
        underlying=underlying,
        entry_time=entry_time,
        entry_price=entry_price,
        quantity=quantity,
        stop_loss=stop_loss,
        target=target,
        momentum_score=momentum_score,
        entry_status=entry_status,
        entry_reason=entry_reason,
        instrument_token=instrument_token,
        lot_size=lot_size,
    )

    # Preserve existing validation: invalid records do not reserve IDs.
    if not isinstance(trade, dict) or trade.get("Status") != "OPEN":
        return trade

    try:
        open_trade_with_journal(trade)
    except DuplicateTradeIDError:
        return {
            "Status": "ERROR",
            "Reason": "Duplicate Trade ID rejected",
            "Trade ID": trade_id,
        }
    except PaperTradeJournalError:
        return {
            "Status": "ERROR",
            "Reason": "Trade ID registry unavailable; trade opening blocked",
            "Trade ID": trade_id,
        }

    return trade


# ---------------------------------------------------------
# 2. Update the paper position with current price
# ---------------------------------------------------------

def update_paper_price(
    trade,
    current_price,
):
    """
    Update the current market price and peak price.

    No BUY/SELL decision is made here.
    """

    if not isinstance(trade, dict):
        return {
            "Status": "ERROR",
            "Reason": "Invalid trade record",
        }

    if trade.get("Status") != "OPEN":
        return {
            "Status": "ERROR",
            "Reason": "Trade is not open",
        }

    current_price = _coerce_finite_price(current_price)
    if current_price is None:
        return {
            "Status": "ERROR",
            "Reason": "Current price must be a finite non-Boolean number",
        }

    if current_price <= 0:
        return {
            "Status": "ERROR",
            "Reason": "Current price must be greater than zero",
        }

    # Preserve the complete in-memory state if persistence fails.
    state_before = deepcopy(trade)

    update_peak_price(
        trade,
        current_price,
    )

    trade["Current Price"] = round(
        current_price,
        4,
    )

    try:
        save_trade_snapshot(trade)
    except PaperTradeJournalError:
        trade.clear()
        trade.update(state_before)
        return {
            "Status": "ERROR",
            "Reason": "Trade journal update failed; in-memory state restored",
        }

    entry_price = trade.get("Entry Price", 0)

    if entry_price > 0:
        current_profit_percentage = (
            (current_price - entry_price)
            / entry_price
        ) * 100
    else:
        current_profit_percentage = 0.0

    return {
        "Status": "UPDATED",
        "Current Price": round(current_price, 4),
        "Peak Price": trade.get("Peak Price"),
        "Current Profit %": round(
            current_profit_percentage,
            2,
        ),
        "Peak Profit %": trade.get("Peak Profit %", 0.0),
        "Current Quantity": trade.get(
            "Current Quantity",
            0,
        ),
    }


# ---------------------------------------------------------
# 3. Process an exit signal
# ---------------------------------------------------------

def process_paper_exit(
    trade,
    current_price,
    exit_signal,
    momentum_status="STRONG",
    volume_status="STRONG",
    underlying_status="SUPPORTIVE",
    structure_status="STRONG",
    gross_pnl=None,
    costs=0.0,
    slippage=0.0,
    timestamp=None,
):
    """
    Process and persist one complete paper-exit operation.

    Price updates, HOLD/NO ACTION decisions, and SELL mutations
    are persisted as one snapshot transaction. Failed operations
    restore the complete in-memory trade state.
    """

    if not isinstance(trade, dict):
        return {
            "Status": "ERROR",
            "Reason": "Invalid trade record",
        }

    if trade.get("Status") != "OPEN":
        return {
            "Status": "ERROR",
            "Reason": "Trade is not open",
        }

    current_price = _coerce_finite_price(current_price)
    if current_price is None:
        return {
            "Status": "ERROR",
            "Reason": "Current price must be a finite non-Boolean number",
        }

    if current_price <= 0:
        return {
            "Status": "ERROR",
            "Reason": "Current price must be greater than zero",
        }

    state_before = deepcopy(trade)

    def restore_state():
        trade.clear()
        trade.update(state_before)

    def persist_state():
        try:
            save_trade_snapshot(trade)
            return True
        except PaperTradeJournalError:
            restore_state()
            return False

    # Update price and peak in memory without an intermediate commit.
    update_peak_price(trade, current_price)
    trade["Current Price"] = round(current_price, 4)

    current_quantity = trade.get("Current Quantity", 0)

    if (
        isinstance(current_quantity, bool)
        or not isinstance(current_quantity, int)
        or current_quantity <= 0
    ):
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": "No valid open quantity remaining",
        }

    instrument_type = str(trade.get("Instrument Type", "")).upper()
    lot_size = trade.get("Lot Size")

    if instrument_type in {"OPTION", "OPTIONS"}:
        if isinstance(lot_size, bool) or not isinstance(lot_size, int) or lot_size <= 0:
            restore_state()
            return {"Status": "ERROR", "Reason": "Option trade has a missing or invalid stored lot size"}

        original_quantity = trade.get("Original Quantity")
        if (
            isinstance(original_quantity, bool)
            or not isinstance(original_quantity, int)
            or original_quantity <= 0
            or original_quantity % lot_size != 0
            or current_quantity % lot_size != 0
        ):
            restore_state()
            return {"Status": "ERROR", "Reason": "Option position quantities are not valid whole-lot multiples"}

    try:
        slicing_result = calculate_slice_plan(
            total_quantity=trade.get(
                "Original Quantity",
                current_quantity,
            ),
            current_quantity=current_quantity,
            entry_price=trade.get("Entry Price", 0),
            current_price=current_price,
            peak_price=trade.get("Peak Price", current_price),
            exit_signal=exit_signal,
            momentum_status=momentum_status,
            volume_status=volume_status,
            underlying_status=underlying_status,
            structure_status=structure_status,
            instrument_type=instrument_type or "EQUITY",
            lot_size=lot_size,
        )
    except Exception:
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": "Exit slicing calculation failed; trade state restored",
        }

    if not isinstance(slicing_result, dict):
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": "Invalid exit slicing result; trade state restored",
        }

    position_status = slicing_result.get("Position Status")

    if position_status == "NO ACTION":
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": slicing_result.get(
                "Reason",
                "Exit slicing rejected the trade inputs",
            ),
            "Slicing Result": slicing_result,
        }

    if position_status not in {"HOLD", "PARTIAL EXIT", "FULL EXIT"}:
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": "Unrecognized exit slicing decision; trade state restored",
        }

    exit_quantity = slicing_result.get("Exit Quantity")

    if isinstance(exit_quantity, bool) or not isinstance(exit_quantity, int):
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": "Invalid exit quantity; trade state restored",
        }

    if position_status == "HOLD":
        if exit_quantity != 0:
            restore_state()
            return {
                "Status": "ERROR",
                "Reason": "HOLD decision contains a non-zero exit quantity",
            }

        if not persist_state():
            return {
                "Status": "ERROR",
                "Reason": "Journal persistence failed; trade state restored",
            }

        return {
            "Status": "HOLD",
            "Reason": slicing_result.get("Reason", "Position retained"),
            "Slicing Result": slicing_result,
        }

    if exit_quantity <= 0 or exit_quantity > current_quantity:
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": "Exit quantity is outside the valid open position",
        }

    if instrument_type == "OPTION" and exit_quantity % lot_size != 0:
        restore_state()
        return {
            "Status": "ERROR",
            "Reason": "Option SELL quantity must be a whole-lot multiple",
        }

    if gross_pnl is None:
        gross_pnl = (
            current_price - trade.get("Entry Price", 0)
        ) * exit_quantity

    sell_result = record_sell_event(
        trade=trade,
        price=current_price,
        quantity=exit_quantity,
        gross_pnl=gross_pnl,
        costs=costs,
        slippage=slippage,
        timestamp=timestamp,
        reason=exit_signal,
    )

    if sell_result.get("Status") != "RECORDED":
        restore_state()
        return {
            "Status": sell_result.get("Status", "ERROR"),
            "Exit Quantity": exit_quantity,
            "Remaining Quantity": trade.get("Current Quantity"),
            "Trade Status": trade.get("Status"),
            "Slicing Result": slicing_result,
            "Sell Result": sell_result,
        }

    if not persist_state():
        return {
            "Status": "ERROR",
            "Reason": "Journal persistence failed; complete exit operation rolled back",
            "Exit Quantity": exit_quantity,
            "Slicing Result": slicing_result,
            "Sell Result": sell_result,
        }

    return {
        "Status": sell_result.get("Status", "ERROR"),
        "Exit Quantity": exit_quantity,
        "Remaining Quantity": sell_result.get(
            "Remaining Quantity",
            trade.get("Current Quantity"),
        ),
        "Trade Status": sell_result.get(
            "Trade Status",
            trade.get("Status"),
        ),
        "Slicing Result": slicing_result,
        "Sell Result": sell_result,
    }


# ---------------------------------------------------------
# 4. Get current paper position
# ---------------------------------------------------------

def get_paper_position(trade):
    """
    Return the current state of the paper position.
    """

    if not isinstance(trade, dict):
        return {
            "Status": "ERROR",
            "Reason": "Invalid trade record",
        }

    return {
        "Trade ID": trade.get("Trade ID"),
        "Symbol": trade.get("Symbol"),
        "Status": trade.get("Status"),

        "Entry Price": trade.get("Entry Price"),
        "Current Price": trade.get("Current Price"),

        "Original Quantity": trade.get(
            "Original Quantity"
        ),
        "Current Quantity": trade.get(
            "Current Quantity"
        ),

        "Peak Price": trade.get("Peak Price"),
        "Peak Profit %": trade.get(
            "Peak Profit %",
            0.0,
        ),

        "Gross P&L": trade.get(
            "Gross P&L",
            0.0,
        ),
        "Trading Costs": trade.get(
            "Trading Costs",
            0.0,
        ),
        "Slippage": trade.get(
            "Slippage",
            0.0,
        ),
        "Net P&L": trade.get(
            "Net P&L",
            0.0,
        ),
    }