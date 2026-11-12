"""
JKJ AI Trader
Equity Zerodha Quote Adapter

Purpose:
Normalize a fresh Zerodha NSE equity quote for the
JKJ intraday equity pipeline.

This module does NOT:
- place orders
- make BUY/SELL decisions
- calculate momentum
- modify the option pipeline
"""

from math import isfinite


def adapt_zerodha_equity_quote(
    quote_response,
    trading_symbol,
):
    """
    Convert a Zerodha NSE equity quote into normalized
    liquidity and market-data evidence.

    Parameters
    ----------
    quote_response : dict
        Raw response returned by kite.quote().

    trading_symbol : str
        NSE equity trading symbol, e.g. RELIANCE.

    Returns
    -------
    dict
        Normalized quote evidence.
    """

    if not isinstance(quote_response, dict):
        return {
            "Status": "INVALID_QUOTE_RESPONSE",
            "Reason": "Quote response must be a dictionary.",
        }

    if not isinstance(trading_symbol, str):
        return {
            "Status": "INVALID_TRADING_SYMBOL",
            "Reason": "Trading symbol must be a string.",
        }

    trading_symbol = trading_symbol.strip().upper()

    if not trading_symbol:
        return {
            "Status": "INVALID_TRADING_SYMBOL",
            "Reason": "Trading symbol cannot be empty.",
        }

    quote_key = f"NSE:{trading_symbol}"
    raw_data = quote_response.get(quote_key)

    if not isinstance(raw_data, dict):
        return {
            "Status": "QUOTE_NOT_FOUND",
            "Trading Symbol": trading_symbol,
            "Quote Key": quote_key,
            "Reason": "Requested NSE quote was not found.",
        }

    current_price = raw_data.get("last_price")
    volume = raw_data.get("volume")
    timestamp = raw_data.get("timestamp")

    depth = raw_data.get("depth")

    if not isinstance(depth, dict):
        return {
            "Status": "DEPTH_UNAVAILABLE",
            "Trading Symbol": trading_symbol,
            "Current Price": current_price,
            "Volume": volume,
            "Timestamp": timestamp,
            "Reason": "Zerodha quote did not contain market depth.",
        }

    buy_depth = depth.get("buy")
    sell_depth = depth.get("sell")

    if not isinstance(buy_depth, list) or not buy_depth:
        return {
            "Status": "BID_UNAVAILABLE",
            "Trading Symbol": trading_symbol,
            "Current Price": current_price,
            "Volume": volume,
            "Timestamp": timestamp,
            "Reason": "Zerodha quote did not contain buy depth.",
        }

    if not isinstance(sell_depth, list) or not sell_depth:
        return {
            "Status": "ASK_UNAVAILABLE",
            "Trading Symbol": trading_symbol,
            "Current Price": current_price,
            "Volume": volume,
            "Timestamp": timestamp,
            "Reason": "Zerodha quote did not contain sell depth.",
        }

    best_bid = buy_depth[0].get("price")
    best_ask = sell_depth[0].get("price")

    try:
        current_price = float(current_price)
        best_bid = float(best_bid)
        best_ask = float(best_ask)
    except (TypeError, ValueError):
        return {
            "Status": "INVALID_PRICE_DATA",
            "Trading Symbol": trading_symbol,
            "Reason": "Current price, best bid, or best ask is invalid.",
        }

    if (
        not isfinite(current_price)
        or current_price <= 0
        or not isfinite(best_bid)
        or best_bid <= 0
        or not isfinite(best_ask)
        or best_ask <= 0
    ):
        return {
            "Status": "INVALID_PRICE_DATA",
            "Trading Symbol": trading_symbol,
            "Reason": "Current price, best bid, or best ask is not positive and finite.",
        }

    if best_ask < best_bid:
        return {
            "Status": "INVALID_DEPTH_DATA",
            "Trading Symbol": trading_symbol,
            "Current Price": current_price,
            "Best Bid": best_bid,
            "Best Ask": best_ask,
            "Reason": "Best ask is below best bid.",
        }

    spread = best_ask - best_bid
    mid_price = (best_bid + best_ask) / 2.0

    if mid_price <= 0:
        return {
            "Status": "INVALID_DEPTH_DATA",
            "Trading Symbol": trading_symbol,
            "Reason": "Bid/ask midpoint is not positive.",
        }

    spread_percentage = (spread / mid_price) * 100.0

    return {
        "Status": "QUOTE_READY",
        "Trading Symbol": trading_symbol,
        "Current Price": current_price,
        "Best Bid": best_bid,
        "Best Ask": best_ask,
        "Spread": spread,
        "Mid Price": mid_price,
        "Spread Percentage": spread_percentage,
        "Volume": volume,
        "Timestamp": timestamp,
        "Buy Quantity": raw_data.get("buy_quantity"),
        "Sell Quantity": raw_data.get("sell_quantity"),
    }
