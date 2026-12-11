import math

from modules.intraday_option_entry_bridge import (
    evaluate_option_entry,
    evaluate_option_trade_cost_scenarios,
)


def evaluate_entry(**overrides):
    values = {
        "opportunity_result": {
            "Status": "READY",
            "Decision": "ENTRY CANDIDATE",
            "Confidence": 85,
        },
        "momentum_result": {
            "Status": "READY",
            "Momentum Score": 82,
            "Momentum Status": "STRONG MOMENTUM",
            "Trade Candidate": True,
            "Exhaustion Penalty": 0,
        },
        "option_type": "CE",
        "entry_price": 100,
        "stop_loss_price": 99,
        "target_price": 110,
        "quantity": 75,
    }
    values.update(overrides)
    return evaluate_option_entry(**values)


def test_nan_slippage_rejected():
    result = evaluate_option_trade_cost_scenarios(
        100, 99, 110, 75, slippage_per_side=math.nan
    )
    assert result["Status"] == "INVALID"


def test_infinite_slippage_rejected():
    result = evaluate_option_trade_cost_scenarios(
        100, 99, 110, 75, slippage_per_side=math.inf
    )
    assert result["Status"] == "INVALID"


def test_nan_minimum_profit_rejected():
    result = evaluate_entry(minimum_net_profit=math.nan)
    assert result["Status"] == "INVALID"
    assert result["Decision"] == "NO TRADE"


def test_infinite_minimum_profit_rejected():
    result = evaluate_entry(minimum_net_profit=math.inf)
    assert result["Status"] == "INVALID"
    assert result["Decision"] == "NO TRADE"


def test_both_cost_scenarios_returned():
    result = evaluate_entry()
    assert result["Decision"] == "ENTRY CANDIDATE"
    assert result["Cost Scenarios"]["Status"] == "READY"
    assert result["Cost Scenarios"]["Target Scenario"]["Net P&L"] > 0
    assert result["Cost Scenarios"]["Stop Loss Scenario"]["Net P&L"] < 0


def test_minimum_net_profit_gate():
    result = evaluate_entry(minimum_net_profit=1000)
    assert result["Decision"] == "NO TRADE"
    assert any(
        "minimum" in reason.lower() or "profit" in reason.lower()
        for reason in result["Reasons"]
    )


def test_slippage_reduces_target_profit():
    base = evaluate_entry()
    slipped = evaluate_entry(slippage_per_side=0.20)
    base_net = base["Cost Scenarios"]["Target Scenario"]["Net P&L"]
    slipped_net = slipped["Cost Scenarios"]["Target Scenario"]["Net P&L"]
    assert slipped_net < base_net
