"""
JKJ AI Trader
Intraday Equity Entry Bridge V1

Purpose:
Connect an equity intraday candidate with the existing
Cost Engine, Risk Engine and Entry Gate.

This module does NOT:
- place live orders
- connect to Zerodha
- modify main.py
- replace existing decision engines

Approved paper trades are handed to the existing
intraday paper-trading engine only through an explicit
paper-trade handoff function.

Wisdom Before Wealth.
"""

from modules.intraday_cost_engine import calculate_intraday_cost
from modules.intraday_risk_engine import analyse_intraday_risk
from modules.intraday_entry_gate import evaluate_intraday_entry
from modules.intraday_paper_trading import open_paper_trade


def evaluate_equity_entry(
    momentum_result,
    entry_price,
    stop_loss_price,
    target_price,
    quantity,
    peak_price=None,
):
    """
    Evaluate an equity intraday candidate through:

        Momentum
            ↓
        Cost
            ↓
        Risk
            ↓
        Entry Gate

    No broker order is placed.
    No paper trade is opened.
    """

    if not isinstance(momentum_result, dict):
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Momentum result must be a dictionary."
            ],
        }

    numeric_values = {
        "Entry Price": entry_price,
        "Stop Loss": stop_loss_price,
        "Target Price": target_price,
        "Quantity": quantity,
    }

    for field, value in numeric_values.items():
        if isinstance(value, bool) or not isinstance(
            value,
            (int, float),
        ):
            return {
                "Status": "INVALID",
                "Decision": "NO TRADE",
                "Reasons": [
                    f"{field} must be numeric."
                ],
            }

    if entry_price <= 0:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Entry price must be greater than zero."
            ],
        }

    if stop_loss_price >= entry_price:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Stop loss must be below entry price."
            ],
        }

    if target_price <= entry_price:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Target price must be above entry price."
            ],
        }

    if quantity <= 0:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Quantity must be greater than zero."
            ],
        }

    if int(quantity) != quantity:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Equity quantity must be a whole number of shares."
            ],
        }

    risk_amount = entry_price - stop_loss_price
    reward_amount = target_price - entry_price

    if risk_amount <= 0:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Risk amount must be greater than zero."
            ],
        }

    risk_reward_ratio = reward_amount / risk_amount

    momentum_score = momentum_result.get("Momentum Score")

    if isinstance(momentum_score, bool) or not isinstance(
        momentum_score,
        (int, float),
    ):
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Momentum result must contain a numeric Momentum Score."
            ],
        }

    cost_result = calculate_intraday_cost(
        instrument_type="equity_intraday",
        buy_price=entry_price,
        sell_price=target_price,
        quantity=int(quantity),
        exchange="NSE",
    )

    risk_result = analyse_intraday_risk(
        entry_price=entry_price,
        stop_loss=stop_loss_price,
        target_price=target_price,
        setup_score=momentum_score,
        trading_allowed=True,
    )

    entry_result = evaluate_intraday_entry(
        momentum_result=momentum_result,
        cost_result=cost_result,
        risk_reward_ratio=risk_reward_ratio,
        current_price=entry_price,
        peak_price=peak_price,
    )

    entry_allowed = entry_result.get("Entry Allowed") is True
    risk_allowed = risk_result.get("Trade Allowed") is True

    if entry_allowed and risk_allowed:
        decision = "ENTRY READY"
    else:
        decision = "NO TRADE"

    return {
        "Status": "EVALUATED",
        "Decision": decision,
        "Entry Price": entry_price,
        "Stop Loss": stop_loss_price,
        "Target Price": target_price,
        "Quantity": int(quantity),
        "Risk Reward Ratio": risk_reward_ratio,
        "Momentum Result": momentum_result,
        "Cost Result": cost_result,
        "Risk Result": risk_result,
        "Entry Gate Result": entry_result,
        "Entry Allowed": entry_allowed and risk_allowed,
    }


# ---------------------------------------------------------
# 2. Open an approved equity paper trade
# ---------------------------------------------------------

def open_approved_equity_paper_trade(
    trading_symbol,
    entry_result,
    trade_id=None,
):
    """
    Open an equity paper trade only after the equity entry
    evaluation has explicitly allowed the entry.

    This function:
    - does NOT place live orders
    - does NOT connect to Zerodha
    - uses the existing paper-trading engine
    - requires Entry Allowed == True
    """

    if not isinstance(trading_symbol, str) or not trading_symbol.strip():
        return {
            "Status": "INVALID",
            "Reason": "Trading symbol must be a non-empty string.",
        }

    if not isinstance(entry_result, dict):
        return {
            "Status": "INVALID",
            "Reason": "Entry result must be a dictionary.",
        }

    if entry_result.get("Entry Allowed") is not True:
        return {
            "Status": "BLOCKED",
            "Reason": "Equity entry was not approved for paper trading.",
        }

    entry_price = entry_result.get("Entry Price")
    stop_loss_price = entry_result.get("Stop Loss")
    target_price = entry_result.get("Target Price")
    quantity = entry_result.get("Quantity")

    if trade_id is None:
        trade_id = f"EQ-{trading_symbol.strip()}"

    if not isinstance(trade_id, str) or not trade_id.strip():
        return {
            "Status": "INVALID",
            "Reason": "Trade ID must be a non-empty string.",
        }

    if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
        return {
            "Status": "INVALID",
            "Reason": "Equity quantity must be numeric.",
        }

    if int(quantity) != quantity:
        return {
            "Status": "INVALID",
            "Reason": "Equity quantity must be a whole number of shares.",
        }

    allocation = float(entry_price) * int(quantity)

    if allocation > 25000:
        return {
            "Status": "BLOCKED",
            "Reason": "Paper-trade allocation exceeds the ₹25,000 limit.",
            "Entry Price": entry_price,
            "Quantity": int(quantity),
            "Capital Allocation": allocation,
            "Maximum Allocation": 25000,
        }

    trade = open_paper_trade(
        trade_id=trade_id,
        symbol=trading_symbol.strip(),
        instrument_type="EQUITY",
        entry_price=entry_price,
        quantity=quantity,
        stop_loss=stop_loss_price,
        target=target_price,
        momentum_score=entry_result.get("Momentum Result", {}).get(
            "Momentum Score"
        ),
        entry_status=entry_result.get("Decision"),
        entry_reason="Approved by JKJ Equity Entry Bridge",
    )

    if not isinstance(trade, dict) or trade.get("Status") != "OPEN":
        return {
            "Status": "ERROR",
            "Reason": (
                trade.get(
                    "Reason",
                    "Paper-trade engine did not return an OPEN trade.",
                )
                if isinstance(trade, dict)
                else "Paper-trade engine returned an invalid result."
            ),
            "Trade": trade,
        }

    return {
        "Status": "PAPER_TRADE_OPENED",
        "Stage": "EQUITY_PAPER_ENGINE",
        "Trade": trade,
        "Entry Result": entry_result,
    }
