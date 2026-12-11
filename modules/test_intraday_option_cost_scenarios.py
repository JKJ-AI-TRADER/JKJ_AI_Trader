"""
JKJ AI Trader — Option Cost Scenario Tests V2

No broker connection.
No live orders.
No paper trades.
"""

from modules.intraday_option_entry_bridge import (
    evaluate_option_trade_cost_scenarios,
)


def test_target_and_stop_loss_are_calculated_separately():
    result = evaluate_option_trade_cost_scenarios(
        entry_price=100,
        stop_loss_price=95,
        target_price=110,
        quantity=75,
        slippage_per_side=0,
    )

    assert result["Status"] == "READY"
    assert result["Target Scenario"]["Net P&L"] > 0
    assert result["Stop Loss Scenario"]["Net P&L"] < 0


def test_slippage_reduces_target_profit():
    without_slippage = evaluate_option_trade_cost_scenarios(
        entry_price=100,
        stop_loss_price=95,
        target_price=110,
        quantity=75,
        slippage_per_side=0,
    )

    with_slippage = evaluate_option_trade_cost_scenarios(
        entry_price=100,
        stop_loss_price=95,
        target_price=110,
        quantity=75,
        slippage_per_side=0.10,
    )

    assert with_slippage["Target Scenario"]["Net P&L"] < (
        without_slippage["Target Scenario"]["Net P&L"]
    )


def test_invalid_slippage_is_rejected():
    result = evaluate_option_trade_cost_scenarios(
        entry_price=100,
        stop_loss_price=95,
        target_price=110,
        quantity=75,
        slippage_per_side=-0.10,
    )

    assert result["Status"] == "INVALID"


if __name__ == "__main__":
    test_target_and_stop_loss_are_calculated_separately()
    test_slippage_reduces_target_profit()
    test_invalid_slippage_is_rejected()

    print("ALL OPTION COST SCENARIO TESTS PASSED")
