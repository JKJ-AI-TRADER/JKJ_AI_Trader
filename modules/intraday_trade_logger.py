"""
JKJ AI Trader
Intraday Trade Logger V1

Purpose:
    Record every paper-trading event so that JKJ can later produce
    accurate daily, monthly and overall report cards.

This module does NOT:
    - place orders
    - make BUY/SELL decisions
    - calculate trading signals
    - modify main.py

It only records and summarizes trade information.

Wisdom Before Wealth.
"""

from datetime import datetime
import math


def _coerce_whole_quantity(value):
    """Accept only finite, whole-number quantities; reject booleans."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(numeric) or not numeric.is_integer():
        return None
    return int(numeric)


# ---------------------------------------------------------
# 1. Create a trade record
# ---------------------------------------------------------

def create_trade_record(
    trade_id,
    symbol,
    instrument_type,
    expiry=None,
    strike=None,
    option_type=None,
    underlying=None,
    entry_time=None,
    entry_price=None,
    quantity=0,
    stop_loss=None,
    target=None,
    momentum_score=None,
    entry_status=None,
    entry_reason=None,
    instrument_token=None,
    lot_size=None,
):
    """
    Create a new trade record.

    The record represents the opening of a paper trade.
    """

    if not trade_id:
        return {
            "Status": "ERROR",
            "Reason": "Trade ID is required",
        }

    if not symbol:
        return {
            "Status": "ERROR",
            "Reason": "Symbol is required",
        }

    quantity = _coerce_whole_quantity(quantity)
    if quantity is None:
        return {
            "Status": "ERROR",
            "Reason": "Quantity must be a finite whole number",
        }

    if quantity <= 0:
        return {
            "Status": "ERROR",
            "Reason": "Quantity must be greater than zero",
        }

    normalized_type = (
        instrument_type.strip().upper()
        if isinstance(instrument_type, str)
        else ""
    )

    if normalized_type in {"OPTION", "OPTIONS"}:
        lot_size = _coerce_whole_quantity(lot_size)
        if lot_size is None or lot_size <= 0:
            return {
                "Status": "ERROR",
                "Reason": "Option lot size must be a positive whole number",
            }
        if quantity % lot_size != 0:
            return {
                "Status": "ERROR",
                "Reason": "Option quantity must be a multiple of lot size",
            }

    if isinstance(entry_price, bool):
        return {
            "Status": "ERROR",
            "Reason": "Entry price cannot be Boolean",
        }

    try:
        entry_price = float(entry_price)
    except (TypeError, ValueError, OverflowError):
        return {
            "Status": "ERROR",
            "Reason": "Entry price must be numeric",
        }

    if not math.isfinite(entry_price):
        return {
            "Status": "ERROR",
            "Reason": "Entry price must be finite",
        }

    if entry_price <= 0:
        return {
            "Status": "ERROR",
            "Reason": "Entry price must be greater than zero",
        }

    if instrument_token is not None:
        if (
            isinstance(instrument_token, bool)
            or not isinstance(instrument_token, int)
            or instrument_token <= 0
        ):
            return {
                "Status": "ERROR",
                "Reason": "Instrument token must be a positive integer",
            }

    if entry_time is None:
        entry_time = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    record = {
        "Trade ID": trade_id,
        "Status": "OPEN",

        "Symbol": symbol,
        "Instrument Type": (
            "OPTION" if normalized_type in {"OPTION", "OPTIONS"}
            else instrument_type
        ),

        "Expiry": expiry,
        "Strike": strike,
        "Option Type": option_type,
        "Underlying": underlying,

        "Entry Time": entry_time,
        "Entry Price": round(entry_price, 4),
        "Original Quantity": quantity,
        "Current Quantity": quantity,

        "Stop Loss": stop_loss,
        "Target": target,

        "Momentum Score": momentum_score,
        "Entry Status": entry_status,
        "Entry Reason": entry_reason,

        "Peak Price": round(entry_price, 4),
        "Peak Profit %": 0.0,

        "Gross P&L": 0.0,
        "Trading Costs": 0.0,
        "Slippage": 0.0,
        "Net P&L": 0.0,

        "Exit Time": None,
        "Exit Reason": None,

        "Exit Events": [],
        "Notes": [],
    }

    if instrument_token is not None:
        record["Instrument Token"] = instrument_token

    if normalized_type in {"OPTION", "OPTIONS"}:
        record["Lot Size"] = lot_size

    return record


# ---------------------------------------------------------
# 2. Update peak price
# ---------------------------------------------------------

def update_peak_price(trade, current_price):
    """
    Update the highest price reached by the position.
    """

    if not isinstance(trade, dict):
        return trade

    if isinstance(current_price, bool):
        return trade

    try:
        current_price = float(current_price)
    except (TypeError, ValueError, OverflowError):
        return trade

    if not math.isfinite(current_price) or current_price <= 0:
        return trade

    peak_price = trade.get("Peak Price", trade.get("Entry Price", 0))

    if current_price > peak_price:
        trade["Peak Price"] = round(current_price, 4)

        entry_price = trade.get("Entry Price", 0)

        if entry_price > 0:
            peak_profit = (
                (current_price - entry_price)
                / entry_price
            ) * 100

            trade["Peak Profit %"] = round(
                peak_profit,
                2
            )

    return trade


# ---------------------------------------------------------
# 3. Record a BUY event
# ---------------------------------------------------------

def record_buy_event(
    trade, price, quantity, timestamp=None, reason="ENTRY",
):
    """Record a validated BUY event without partial mutation."""
    if not isinstance(trade, dict):
        return {"Status": "ERROR", "Reason": "Invalid trade record"}

    if isinstance(price, bool):
        return {"Status": "ERROR", "Reason": "Invalid price"}

    try:
        price = float(price)
    except (TypeError, ValueError, OverflowError):
        return {"Status": "ERROR", "Reason": "Invalid price"}

    quantity = _coerce_whole_quantity(quantity)

    if not math.isfinite(price) or price <= 0:
        return {"Status": "ERROR", "Reason": "Price must be finite and positive"}
    if quantity is None or quantity <= 0:
        return {"Status": "ERROR", "Reason": "Quantity must be a positive whole number"}

    events = trade.get("Exit Events", [])
    if not isinstance(events, list):
        return {"Status": "ERROR", "Reason": "Invalid event storage"}

    if timestamp is None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    event = {
        "Action": "BUY",
        "Time": timestamp,
        "Price": round(price, 4),
        "Quantity": quantity,
        "Reason": reason,
    }

    if "Exit Events" not in trade:
        trade["Exit Events"] = events
    events.append(event)

    return {"Status": "RECORDED", "Event": event}

# ---------------------------------------------------------
# 4. Record a SELL / slice
# ---------------------------------------------------------

def record_sell_event(
    trade,
    price,
    quantity,
    gross_pnl,
    costs=0.0,
    slippage=0.0,
    timestamp=None,
    reason="EXIT",
):
    """
    Record a SELL event or partial exit.

    This function updates the remaining quantity and cumulative
    P&L of the trade.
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

    if not isinstance(trade.get("Exit Events"), list):
        return {
            "Status": "ERROR",
            "Reason": "Invalid exit-event history",
        }

    quantity = _coerce_whole_quantity(quantity)
    if quantity is None:
        return {
            "Status": "ERROR",
            "Reason": "Sell quantity must be a finite whole number",
        }

    raw_financial_values = (
        price,
        gross_pnl,
        costs,
        slippage,
        trade.get("Entry Price"),
    )
    if any(isinstance(value, bool) for value in raw_financial_values):
        return {
            "Status": "ERROR",
            "Reason": "Financial values cannot be Boolean",
        }

    try:
        price = float(price)
        gross_pnl = float(gross_pnl)
        costs = float(costs)
        slippage = float(slippage)
        entry_price = float(trade.get("Entry Price"))
    except (TypeError, ValueError, OverflowError):
        return {
            "Status": "ERROR",
            "Reason": "Invalid numeric input",
        }

    if not all(math.isfinite(value) for value in (
        price, gross_pnl, costs, slippage, entry_price
    )):
        return {
            "Status": "ERROR",
            "Reason": "Financial values must be finite",
        }

    if price <= 0 or entry_price <= 0:
        return {
            "Status": "ERROR",
            "Reason": "Entry and sell prices must be greater than zero",
        }

    if quantity <= 0:
        return {
            "Status": "ERROR",
            "Reason": "Sell quantity must be greater than zero",
        }

    if costs < 0 or slippage < 0:
        return {
            "Status": "ERROR",
            "Reason": "Costs and slippage cannot be negative",
        }

    expected_gross_pnl = round(
        (price - entry_price) * quantity,
        2,
    )
    if round(gross_pnl, 2) != expected_gross_pnl:
        return {
            "Status": "ERROR",
            "Reason": "Gross P&L does not match entry price, sell price and quantity",
        }

    current_quantity = trade.get("Current Quantity", 0)
    if (
        isinstance(current_quantity, bool)
        or not isinstance(current_quantity, int)
        or current_quantity <= 0
    ):
        return {
            "Status": "ERROR",
            "Reason": "Current position quantity is invalid",
        }

    if quantity > current_quantity:
        return {
            "Status": "ERROR",
            "Reason": "Sell quantity exceeds current position",
        }

    normalized_type = str(
        trade.get("Instrument Type", "")
    ).strip().upper()

    if normalized_type in {"OPTION", "OPTIONS"}:
        lot_size = _coerce_whole_quantity(trade.get("Lot Size"))
        original_quantity = _coerce_whole_quantity(
            trade.get("Original Quantity")
        )

        if lot_size is None or lot_size <= 0:
            return {
                "Status": "ERROR",
                "Reason": "Option trade has missing or invalid stored lot size",
            }

        if original_quantity is None or original_quantity % lot_size != 0:
            return {
                "Status": "ERROR",
                "Reason": "Original option quantity is not a whole lot multiple",
            }

        if current_quantity % lot_size != 0:
            return {
                "Status": "ERROR",
                "Reason": "Current option quantity is not a whole lot multiple",
            }

        if quantity % lot_size != 0:
            return {
                "Status": "ERROR",
                "Reason": "Option sell quantity must be a multiple of lot size",
            }

    if timestamp is None:
        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    net_pnl = gross_pnl - costs - slippage
    if not math.isfinite(net_pnl):
        return {"Status": "ERROR", "Message": "Net P&L is not finite."}

    # Validate all cumulative totals before changing the trade.
    increments = {
        "Gross P&L": gross_pnl,
        "Trading Costs": costs,
        "Slippage": slippage,
        "Net P&L": net_pnl,
    }
    updated_totals = {}

    for field, increment in increments.items():
        existing = trade.get(field, 0.0)
        if isinstance(existing, bool):
            return {"Status": "ERROR", "Message": f"Invalid cumulative field: {field}."}
        try:
            existing = float(existing)
            total = round(existing + increment, 2)
        except (TypeError, ValueError, OverflowError):
            return {"Status": "ERROR", "Message": f"Invalid cumulative field: {field}."}
        if not math.isfinite(existing) or not math.isfinite(total):
            return {"Status": "ERROR", "Message": f"Non-finite cumulative field: {field}."}
        updated_totals[field] = total

    event = {
        "Action": "SELL",
        "Time": timestamp,
        "Price": round(price, 4),
        "Quantity": quantity,
        "Gross P&L": round(gross_pnl, 2),
        "Costs": round(costs, 2),
        "Slippage": round(slippage, 2),
        "Net P&L": round(net_pnl, 2),
        "Reason": reason,
    }

    # Mutate only after all cumulative financial values are validated.
    trade["Exit Events"].append(event)
    trade["Current Quantity"] = current_quantity - quantity
    trade["Gross P&L"] = updated_totals["Gross P&L"]
    trade["Trading Costs"] = updated_totals["Trading Costs"]
    trade["Slippage"] = updated_totals["Slippage"]
    trade["Net P&L"] = updated_totals["Net P&L"]

    # Position completely closed
    if trade["Current Quantity"] == 0:
        trade["Status"] = "CLOSED"
        trade["Exit Time"] = timestamp
        trade["Exit Reason"] = reason

    return {
        "Status": "RECORDED",
        "Event": event,
        "Remaining Quantity": trade["Current Quantity"],
        "Trade Status": trade["Status"],
    }


# ---------------------------------------------------------
# 5. Add a note
# ---------------------------------------------------------

def add_trade_note(trade, note):
    """
    Add a learning / observation note to a trade.
    """

    if not isinstance(trade, dict):
        return {
            "Status": "ERROR",
            "Reason": "Invalid trade record",
        }

    if not note:
        return {
            "Status": "ERROR",
            "Reason": "Note cannot be empty",
        }

    trade.setdefault("Notes", []).append(
        {
            "Time": datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "Note": str(note),
        }
    )

    return {
        "Status": "RECORDED",
        "Note": note,
    }


# ---------------------------------------------------------
# 6. Close trade
# ---------------------------------------------------------

def close_trade(
    trade,
    exit_reason,
    timestamp=None,
):
    """
    Close a trade after all quantity has already been sold.
    """

    if not isinstance(trade, dict):
        return {
            "Status": "ERROR",
            "Reason": "Invalid trade record",
        }

    if trade.get("Current Quantity", 0) != 0:
        return {
            "Status": "ERROR",
            "Reason": "Position still has open quantity",
        }

    if timestamp is None:
        timestamp = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    trade["Status"] = "CLOSED"
    trade["Exit Time"] = timestamp
    trade["Exit Reason"] = exit_reason

    return {
        "Status": "CLOSED",
        "Trade ID": trade.get("Trade ID"),
        "Net P&L": trade.get("Net P&L", 0.0),
    }


# ---------------------------------------------------------
# 7. Summarize one trade
# ---------------------------------------------------------

def summarize_trade(trade):
    """
    Return a clean summary of one completed or open trade.
    """

    if not isinstance(trade, dict):
        return {
            "Status": "ERROR",
            "Reason": "Invalid trade record",
        }

    return {
        "Trade ID": trade.get("Trade ID"),
        "Symbol": trade.get("Symbol"),
        "Instrument Type": trade.get("Instrument Type"),
        "Status": trade.get("Status"),

        "Entry Time": trade.get("Entry Time"),
        "Entry Price": trade.get("Entry Price"),
        "Original Quantity": trade.get("Original Quantity"),
        "Current Quantity": trade.get("Current Quantity"),

        "Peak Price": trade.get("Peak Price"),
        "Peak Profit %": trade.get("Peak Profit %"),

        "Gross P&L": trade.get("Gross P&L"),
        "Trading Costs": trade.get("Trading Costs"),
        "Slippage": trade.get("Slippage"),
        "Net P&L": trade.get("Net P&L"),

        "Exit Time": trade.get("Exit Time"),
        "Exit Reason": trade.get("Exit Reason"),

        "Number of Exit Events": len(
            trade.get("Exit Events", [])
        ),
    }


# ---------------------------------------------------------
# 8. Daily report summary
# ---------------------------------------------------------

def create_daily_summary(trades):
    """
    Create a basic daily summary from a list of trade records.

    This is the foundation for the future JKJ Daily Report Card.
    """

    if not isinstance(trades, list):
        return {
            "Status": "ERROR",
            "Reason": "Trades must be provided as a list",
        }

    completed_trades = [
        trade
        for trade in trades
        if isinstance(trade, dict)
        and trade.get("Status") == "CLOSED"
    ]

    winning_trades = [
        trade
        for trade in completed_trades
        if trade.get("Net P&L", 0) > 0
    ]

    losing_trades = [
        trade
        for trade in completed_trades
        if trade.get("Net P&L", 0) < 0
    ]

    gross_profit = sum(
        max(trade.get("Gross P&L", 0), 0)
        for trade in completed_trades
    )

    gross_loss = sum(
        min(trade.get("Gross P&L", 0), 0)
        for trade in completed_trades
    )

    total_costs = sum(
        trade.get("Trading Costs", 0)
        for trade in completed_trades
    )

    total_slippage = sum(
        trade.get("Slippage", 0)
        for trade in completed_trades
    )

    net_pnl = sum(
        trade.get("Net P&L", 0)
        for trade in completed_trades
    )

    total_trades = len(completed_trades)

    if total_trades > 0:
        win_rate = (
            len(winning_trades)
            / total_trades
        ) * 100
    else:
        win_rate = 0.0

    return {
        "Status": "OK",

        "Total Trades": total_trades,
        "Winning Trades": len(winning_trades),
        "Losing Trades": len(losing_trades),

        "Win Rate %": round(win_rate, 2),

        "Gross Profit": round(gross_profit, 2),
        "Gross Loss": round(gross_loss, 2),

        "Trading Costs": round(total_costs, 2),
        "Slippage": round(total_slippage, 2),

        "Net P&L": round(net_pnl, 2),

        "Average Trade": round(
            net_pnl / total_trades,
            2
        ) if total_trades else 0.0,
    }
