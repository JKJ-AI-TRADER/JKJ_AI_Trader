"""
JKJ AI Trader
Intraday Option Entry Bridge V8

Purpose:
Connect the Option Opportunity Decision with the existing
Cost Engine, Risk Engine and Entry Gate.

This module does NOT:
- place orders
- connect to Zerodha
- modify main.py
- modify the existing Momentum Engine
- replace the Entry Gate
"""

import math

from modules.intraday_cost_engine import (
    calculate_intraday_cost
)

from modules.intraday_risk_engine import (
    analyse_intraday_risk
)

from modules.intraday_entry_gate import (
    evaluate_intraday_entry
)


def evaluate_option_entry(
    opportunity_result,
    momentum_result,
    option_type,
    entry_price,
    stop_loss_price,
    target_price,
    quantity,
    peak_price=None,
    slippage_per_side=0.0,
    minimum_net_profit=0.0,
):
    """
    Evaluate an option candidate through:

        Opportunity
            ↓
        Cost
            ↓
        Risk
            ↓
        Entry Gate

    Returns a final pre-entry assessment.

    No broker order is placed.
    """

    # ---------------------------------------------------------
    # VALIDATION
    # ---------------------------------------------------------

    if not isinstance(opportunity_result, dict):
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Opportunity result must be a dictionary."
            ],
        }

    if not isinstance(momentum_result, dict):
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Momentum result must be a dictionary."
            ],
        }

    if opportunity_result.get("Status") != "READY":
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Reasons": [
                "Opportunity decision is not ready."
            ],
        }

    if momentum_result.get("Status") != "READY":
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Reasons": [
                "Momentum result is not ready."
            ],
        }

    if opportunity_result.get(
        "Decision"
    ) not in (
        "ENTRY CANDIDATE",
        "STRONG ENTRY CANDIDATE",
    ):
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Reasons": [
                "Option opportunity has not reached "
                "entry-candidate status."
            ],
        }

    if option_type not in (
        "CE",
        "PE",
    ):
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Option type must be CE or PE."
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
            (int, float)
        ):
            return {
                "Status": "INVALID",
                "Decision": "NO TRADE",
                "Reasons": [
                    f"{field} must be numeric."
                ],
            }

        try:
            is_finite = math.isfinite(float(value))
        except (OverflowError, TypeError, ValueError):
            is_finite = False

        if not is_finite:
            return {
                "Status": "INVALID",
                "Decision": "NO TRADE",
                "Reasons": [
                    f"{field} must be a finite number."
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

    # ---------------------------------------------------------
    # OPPORTUNITY INFORMATION
    # ---------------------------------------------------------

    opportunity_decision = opportunity_result[
        "Decision"
    ]

    momentum_score = momentum_result.get(
        "Momentum Score",
        0
    )

    exhaustion_score = momentum_result.get("Exhaustion Penalty",0)
    

    # ---------------------------------------------------------
    # RISK / REWARD
    # ---------------------------------------------------------

    risk_amount = (
        entry_price
        - stop_loss_price
    )

    reward_amount = (
        target_price
        - entry_price
    )

    if risk_amount <= 0:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": [
                "Risk amount must be greater than zero."
            ],
        }

    risk_reward_ratio = (
        reward_amount
        / risk_amount
    )

    # ---------------------------------------------------------
    # COST SCENARIOS V2
    # ---------------------------------------------------------

    try:
        minimum_net_profit = float(minimum_net_profit)
    except (TypeError, ValueError):
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": ["Minimum net profit must be numeric."],
        }

    if not math.isfinite(minimum_net_profit):
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": ["Minimum net profit must be finite."],
        }

    if minimum_net_profit < 0:
        return {
            "Status": "INVALID",
            "Decision": "NO TRADE",
            "Reasons": ["Minimum net profit cannot be negative."],
        }

    cost_scenarios = evaluate_option_trade_cost_scenarios(
        entry_price=entry_price,
        stop_loss_price=stop_loss_price,
        target_price=target_price,
        quantity=quantity,
        slippage_per_side=slippage_per_side,
    )

    if cost_scenarios.get("Status") != "READY":
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Reasons": ["Cost scenario calculation failed."],
            "Cost Scenarios": cost_scenarios,
        }

    cost_result = cost_scenarios["Target Scenario"]

    try:
        target_net_pnl = float(cost_result["Net P&L"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Reasons": ["Target net P&L is missing or invalid."],
            "Cost Scenarios": cost_scenarios,
        }

    if not math.isfinite(target_net_pnl):
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Reasons": ["Target net P&L must be finite."],
            "Cost Scenarios": cost_scenarios,
        }

    if target_net_pnl <= minimum_net_profit:
        return {
            "Status": "READY",
            "Decision": "NO TRADE",
            "Reasons": [
                "Expected target net profit does not exceed "
                "the configured minimum after costs and slippage."
            ],
            "Cost Result": cost_result,
            "Cost Scenarios": cost_scenarios,
            "Minimum Net Profit": minimum_net_profit,
        }

    # ---------------------------------------------------------
    # RISK ENGINE
    # ---------------------------------------------------------

    risk_result = analyse_intraday_risk(
        entry_price=entry_price,
        stop_loss=stop_loss_price,
        target_price=target_price,
        setup_score=momentum_score,
        trading_allowed=True,
    )

    # ---------------------------------------------------------
    # ENTRY GATE
    # ---------------------------------------------------------

    entry_gate_result = evaluate_intraday_entry(
        momentum_result=momentum_result,
        cost_result=cost_result,
        risk_reward_ratio=risk_reward_ratio,
        current_price=entry_price,
        peak_price=peak_price,
    )

    # ---------------------------------------------------------
    # FINAL DECISION
    # ---------------------------------------------------------

    risk_allowed = risk_result.get("Trade Allowed") is True
    entry_allowed = entry_gate_result.get("Entry Allowed") is True

    # Risk approval is mandatory; momentum and cost approval cannot override it.
    final_reasons = [
        "Option opportunity evaluated through cost, risk and entry-gate controls."
    ]

    if not risk_allowed:
        risk_diagnostics = []
        for key in ("Reasons", "Warnings"):
            items = risk_result.get(key, [])
            if isinstance(items, list):
                risk_diagnostics.extend(str(item) for item in items)

        if not risk_diagnostics:
            risk_diagnostics = [
                str(risk_result.get(
                    "Risk Status",
                    "Risk engine did not approve the candidate."
                ))
            ]

        final_reasons.extend(
            f"Risk engine: {reason}"
            for reason in risk_diagnostics
        )

    if not risk_allowed or not entry_allowed:
        final_decision = "NO TRADE"
    else:
        final_decision = opportunity_decision

    return {
        "Status": "READY",
        "Decision": final_decision,
        "Option Type": option_type,
        "Entry Price": entry_price,
        "Stop Loss": stop_loss_price,
        "Target Price": target_price,
        "Quantity": quantity,
        "Risk Amount": round(
            risk_amount,
            4
        ),
        "Reward Amount": round(
            reward_amount,
            4
        ),
        "Risk Reward Ratio": round(
            risk_reward_ratio,
            4
        ),
        "Momentum Score": momentum_score,
        "Exhaustion Score": exhaustion_score,
        "Opportunity Decision": opportunity_decision,
        "Cost Result": cost_result,
        "Cost Scenarios": cost_scenarios,
        "Minimum Net Profit": round(minimum_net_profit, 2),
        "Slippage Per Side": slippage_per_side,
        "Risk Result": risk_result,
        "Entry Gate Result": entry_gate_result,
        "Reasons": final_reasons,
    }

# ---------------------------------------------------------
# OPTION COST SCENARIO EVALUATION V2
# ---------------------------------------------------------

def evaluate_option_trade_cost_scenarios(
    entry_price,
    stop_loss_price,
    target_price,
    quantity,
    slippage_per_side=0.0,
):
    """
    Evaluate target and stop-loss outcomes independently.

    Slippage is expressed in rupees per option unit per side.
    Both entry and exit prices are adjusted conservatively.

    No orders are placed.
    """

    try:
        entry_price = float(entry_price)
        stop_loss_price = float(stop_loss_price)
        target_price = float(target_price)
        quantity_value = float(quantity)
        slippage_per_side = float(slippage_per_side)

    except (TypeError, ValueError):
        return {
            "Status": "INVALID",
            "Reasons": ["Scenario inputs must be numeric."],
        }

    if not all(math.isfinite(value) for value in (
        entry_price,
        stop_loss_price,
        target_price,
        quantity_value,
        slippage_per_side,
    )):
        return {
            "Status": "INVALID",
            "Reasons": ["All scenario inputs must be finite numbers."],
        }

    if (
        entry_price <= 0
        or stop_loss_price <= 0
        or target_price <= 0
        or quantity_value <= 0
        or not quantity_value.is_integer()
        or slippage_per_side < 0
    ):
        return {
            "Status": "INVALID",
            "Reasons": ["Invalid price, quantity or slippage input."],
        }

    if not stop_loss_price < entry_price < target_price:
        return {
            "Status": "INVALID",
            "Reasons": [
                "Expected stop loss < entry price < target price."
            ],
        }

    quantity = int(quantity_value)

    adjusted_entry = entry_price + slippage_per_side

    adjusted_target_exit = target_price - slippage_per_side
    adjusted_stop_exit = stop_loss_price - slippage_per_side

    if adjusted_target_exit <= 0 or adjusted_stop_exit <= 0:
        return {
            "Status": "INVALID",
            "Reasons": ["Slippage makes an adjusted exit price invalid."],
        }

    target_result = calculate_intraday_cost(
        instrument_type="options",
        buy_price=adjusted_entry,
        sell_price=adjusted_target_exit,
        quantity=quantity,
        exchange="NSE",
    )

    stop_result = calculate_intraday_cost(
        instrument_type="options",
        buy_price=adjusted_entry,
        sell_price=adjusted_stop_exit,
        quantity=quantity,
        exchange="NSE",
    )

    if target_result.get("Status") in ("INVALID", "UNSUPPORTED"):
        return {
            "Status": "ERROR",
            "Reasons": ["Target scenario cost calculation failed."],
            "Target Scenario": target_result,
        }

    if stop_result.get("Status") in ("INVALID", "UNSUPPORTED"):
        return {
            "Status": "ERROR",
            "Reasons": ["Stop-loss scenario cost calculation failed."],
            "Stop Loss Scenario": stop_result,
        }

    return {
        "Status": "READY",
        "Slippage Per Side": slippage_per_side,
        "Adjusted Entry Price": round(adjusted_entry, 4),
        "Adjusted Target Exit": round(adjusted_target_exit, 4),
        "Adjusted Stop Exit": round(adjusted_stop_exit, 4),
        "Target Scenario": target_result,
        "Stop Loss Scenario": stop_result,
        "Reasons": [
            "Target and stop-loss costs calculated independently."
        ],
    }
