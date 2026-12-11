"""
JKJ AI Trader V21.2.27
Net Profit and Risk Qualification Gate.

Observation/qualification only. Does not place or register trades.
NFO options cost estimates use the existing NSE options cost model.
BFO is deliberately unsupported.
"""

import math

from modules.intraday_option_entry_bridge import (
    evaluate_option_trade_cost_scenarios,
)

from modules.nifty_option_capital_policy import DEFAULT_CAPITAL_ALLOCATION
DEFAULT_MAX_NET_LOSS = 1000.0
DEFAULT_MINIMUM_NET_PROFIT = 0.0
DEFAULT_MINIMUM_RISK_REWARD = 1.5
DEFAULT_SLIPPAGE_PER_SIDE = 0.0


def _finite_positive(value):
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value)) and float(value) > 0
    except (TypeError, ValueError, OverflowError):
        return False


def _finite_nonnegative(value):
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value)) and float(value) >= 0
    except (TypeError, ValueError, OverflowError):
        return False


def evaluate_net_profit_risk_gate(
    entry_price,
    stop_loss_price,
    target_price,
    lot_size,
    exchange="NFO",
    capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
    max_net_loss=DEFAULT_MAX_NET_LOSS,
    minimum_net_profit=DEFAULT_MINIMUM_NET_PROFIT,
    minimum_risk_reward=DEFAULT_MINIMUM_RISK_REWARD,
    slippage_per_side=DEFAULT_SLIPPAGE_PER_SIDE,
    max_quantity=None,
):
    """Return the largest whole-lot quantity passing every qualification."""

    def reject(reason):
        return {
            "Status": "GATE_REJECTED",
            "Reason": reason,
            "Quantity": 0,
            "Whole Lots": 0,
            "Trade Executed": False,
            "Paper Trade Created": False,
            "Live Order": False,
        }

    if exchange != "NFO":
        return reject("Unsupported exchange cost model; only NFO is supported")

    if not all(_finite_positive(v) for v in (
        entry_price, stop_loss_price, target_price,
        lot_size, capital_allocation, max_net_loss,
    )):
        return reject("Prices, lot size, allocation and loss limit must be positive and finite")

    if isinstance(lot_size, bool) or not float(lot_size).is_integer():
        return reject("Lot size must be a positive whole number")

    if not _finite_nonnegative(minimum_net_profit):
        return reject("Minimum net profit must be finite and nonnegative")

    if not _finite_positive(minimum_risk_reward):
        return reject("Minimum risk/reward must be positive and finite")

    if not _finite_nonnegative(slippage_per_side):
        return reject("Slippage must be finite and nonnegative")

    entry = float(entry_price)
    stop = float(stop_loss_price)
    target = float(target_price)
    lot = int(lot_size)
    allocation = float(capital_allocation)
    loss_limit = float(max_net_loss)

    if not stop < entry < target:
        return reject("Expected stop loss < entry price < target price")

    risk = entry - stop
    reward = target - entry
    risk_reward = reward / risk

    if risk_reward < float(minimum_risk_reward):
        return reject("Risk/reward ratio is below the configured minimum")

    if max_quantity is not None:
        if (
            isinstance(max_quantity, bool)
            or not _finite_positive(max_quantity)
            or not float(max_quantity).is_integer()
        ):
            return reject("Maximum quantity must be a positive whole number")
        quantity_limit = int(max_quantity)
    else:
        quantity_limit = int(allocation // (entry * lot)) * lot

    quantity_limit = (quantity_limit // lot) * lot
    if quantity_limit < lot:
        return reject("Capital allocation cannot afford one whole lot")

    rejected_quantities = []

    for quantity in range(quantity_limit, 0, -lot):
        scenarios = evaluate_option_trade_cost_scenarios(
            entry_price=entry,
            stop_loss_price=stop,
            target_price=target,
            quantity=quantity,
            slippage_per_side=slippage_per_side,
        )

        if scenarios.get("Status") != "READY":
            return reject("Existing cost-scenario calculator did not return READY")

        target_result = scenarios["Target Scenario"]
        stop_result = scenarios["Stop Loss Scenario"]

        try:
            target_net = float(target_result["Net P&L"])
            stop_net = float(stop_result["Net P&L"])
            buy_turnover = float(target_result["Buy Turnover"])
            target_costs = float(target_result["Total Costs"])
            stop_costs = float(stop_result["Total Costs"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return reject("Cost calculator returned incomplete numeric results")

        if not all(math.isfinite(v) for v in (
            target_net, stop_net, buy_turnover,
            target_costs, stop_costs,
        )):
            return reject("Cost calculator returned non-finite results")

        net_stop_loss = max(0.0, -stop_net)
        conservative_allocation = buy_turnover + max(
            target_costs, stop_costs
        )

        failures = []
        if net_stop_loss > loss_limit:
            failures.append("NET_STOP_LOSS_LIMIT_EXCEEDED")
        if target_net <= float(minimum_net_profit):
            failures.append("NET_TARGET_PROFIT_INSUFFICIENT")
        if conservative_allocation > allocation:
            failures.append("COST_INCLUSIVE_ALLOCATION_EXCEEDED")

        if not failures:
            return {
                "Status": "GATE_PASSED",
                "Reason": "Largest tested whole-lot quantity passed all checks",
                "Exchange": exchange,
                "Quantity": quantity,
                "Whole Lots": quantity // lot,
                "Lot Size": lot,
                "Fresh Entry Price": entry,
                "Stop Price": stop,
                "Target 1": target,
                "Risk Reward Ratio": round(risk_reward, 4),
                "Capital Allocation": allocation,
                "Conservative Allocation Used": round(conservative_allocation, 2),
                "Maximum Net Loss": loss_limit,
                "Estimated Net Stop Loss": round(net_stop_loss, 2),
                "Minimum Net Profit": float(minimum_net_profit),
                "Estimated Net Target Profit": round(target_net, 2),
                "Slippage Per Side": float(slippage_per_side),
                "Target Scenario": target_result,
                "Stop Loss Scenario": stop_result,
                "Rejected Larger Quantities": rejected_quantities,
                "Trade Executed": False,
                "Paper Trade Created": False,
                "Live Order": False,
            }

        rejected_quantities.append({
            "Quantity": quantity,
            "Reasons": failures,
            "Estimated Net Stop Loss": round(net_stop_loss, 2),
            "Estimated Net Target Profit": round(target_net, 2),
            "Conservative Allocation Used": round(conservative_allocation, 2),
        })

    return {
        **reject("No whole-lot quantity passed every qualification"),
        "Rejected Quantities": rejected_quantities,
    }
