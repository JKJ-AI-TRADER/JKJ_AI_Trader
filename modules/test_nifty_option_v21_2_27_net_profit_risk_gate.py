import unittest
from unittest.mock import patch

from modules.nifty_option_v21_2_27_net_profit_risk_gate import (
    DEFAULT_CAPITAL_ALLOCATION,
    DEFAULT_MAX_NET_LOSS,
    evaluate_net_profit_risk_gate,
)


def fake_scenarios(entry_price, stop_loss_price, target_price,
                   quantity, slippage_per_side=0.0):
    return {
        "Status": "READY",
        "Target Scenario": {
            "Net P&L": 40.0 * quantity,
            "Buy Turnover": entry_price * quantity,
            "Total Costs": 100.0,
        },
        "Stop Loss Scenario": {
            "Net P&L": -30.0 * quantity,
            "Buy Turnover": entry_price * quantity,
            "Total Costs": 100.0,
        },
    }


class TestV21227NetProfitRiskGate(unittest.TestCase):

    @patch(
        "modules.nifty_option_v21_2_27_net_profit_risk_gate."
        "evaluate_option_trade_cost_scenarios",
        side_effect=fake_scenarios,
    )
    def test_valid_whole_lot_quantity_passes(self, mock_cost):
        result = evaluate_net_profit_risk_gate(
            entry_price=100,
            stop_loss_price=95,
            target_price=110,
            lot_size=25,
            capital_allocation=10000, max_net_loss=2000,
            max_quantity=50,
        )
        self.assertEqual(result["Status"], "GATE_PASSED")
        self.assertEqual(result["Quantity"], 50)
        self.assertEqual(result["Whole Lots"], 2)
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])

    @patch(
        "modules.nifty_option_v21_2_27_net_profit_risk_gate."
        "evaluate_option_trade_cost_scenarios",
        side_effect=fake_scenarios,
    )
    def test_quantity_reduced_to_respect_loss_limit(self, mock_cost):
        result = evaluate_net_profit_risk_gate(
            entry_price=100,
            stop_loss_price=95,
            target_price=110,
            lot_size=25,
            capital_allocation=10000,
            max_net_loss=1000,
            max_quantity=50,
        )
        self.assertEqual(result["Status"], "GATE_PASSED")
        self.assertEqual(result["Quantity"], 25)
        self.assertEqual(result["Estimated Net Stop Loss"], 750.0)
        self.assertEqual(len(result["Rejected Larger Quantities"]), 1)

    def test_bfo_exchange_is_rejected(self):
        result = evaluate_net_profit_risk_gate(
            100, 95, 110, 25, exchange="BFO"
        )
        self.assertEqual(result["Status"], "GATE_REJECTED")
        self.assertIn("only NFO", result["Reason"])

    def test_invalid_risk_reward_is_rejected(self):
        result = evaluate_net_profit_risk_gate(
            100, 95, 106, 25
        )
        self.assertEqual(result["Status"], "GATE_REJECTED")
        self.assertIn("risk/reward", result["Reason"].lower())

    @patch(
        "modules.nifty_option_v21_2_27_net_profit_risk_gate."
        "evaluate_option_trade_cost_scenarios",
        side_effect=fake_scenarios,
    )
    def test_cost_inclusive_allocation_is_enforced(self, mock_cost):
        result = evaluate_net_profit_risk_gate(
            entry_price=100,
            stop_loss_price=95,
            target_price=110,
            lot_size=25,
            capital_allocation=5000,
            max_quantity=50,
        )
        self.assertEqual(result["Status"], "GATE_PASSED")
        self.assertEqual(result["Quantity"], 25)
        self.assertLessEqual(
            result["Conservative Allocation Used"], 5000
        )

    @patch(
        "modules.nifty_option_v21_2_27_net_profit_risk_gate."
        "evaluate_option_trade_cost_scenarios",
    )
    def test_nonpositive_net_target_is_rejected(self, mock_cost):
        mock_cost.return_value = {
            "Status": "READY",
            "Target Scenario": {
                "Net P&L": -10.0,
                "Buy Turnover": 2500.0,
                "Total Costs": 100.0,
            },
            "Stop Loss Scenario": {
                "Net P&L": -500.0,
                "Buy Turnover": 2500.0,
                "Total Costs": 100.0,
            },
        }
        result = evaluate_net_profit_risk_gate(
            100, 95, 110, 25,
            capital_allocation=10000,
            max_quantity=25,
        )
        self.assertEqual(result["Status"], "GATE_REJECTED")
        self.assertIn(
            "NET_TARGET_PROFIT_INSUFFICIENT",
            result["Rejected Quantities"][0]["Reasons"],
        )


    def test_shared_allocation_and_loss_limit_policy(self):
        self.assertEqual(DEFAULT_CAPITAL_ALLOCATION, 35000.0)
        self.assertEqual(DEFAULT_MAX_NET_LOSS, 1000.0)

    @patch(
        "modules.nifty_option_v21_2_27_net_profit_risk_gate."
        "evaluate_option_trade_cost_scenarios",
        side_effect=fake_scenarios,
    )
    def test_default_allocation_sizing_uses_whole_lot_units(self, mock_cost):
        result = evaluate_net_profit_risk_gate(
            entry_price=100,
            stop_loss_price=95,
            target_price=110,
            lot_size=25,
            capital_allocation=25000,
            max_net_loss=1000,
        )
        self.assertEqual(result["Status"], "GATE_PASSED")
        self.assertEqual(result["Quantity"], 25)
        self.assertEqual(result["Whole Lots"], 1)
        self.assertLessEqual(result["Estimated Net Stop Loss"], 1000)
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])


if __name__ == "__main__":
    unittest.main()
