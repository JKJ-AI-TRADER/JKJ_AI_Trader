import unittest
from unittest.mock import patch

from modules import nifty_option_v21_2_21_automated_engine as engine


SYMBOL = "NIFTY10NOV26CE24000"

CANDIDATE = {"Trading Symbol": SYMBOL}

RISK = {
    "Status": "RISK_STOP_TARGETS_COMPLETE",
    "Trading Symbol": SYMBOL,
    "Underlying": "NIFTY",
    "Instrument Token": 123456,
    "Expiry": "2026-11-10",
    "Strike": 24000,
    "Option Type": "CE",
    "Stop Price": 90.0,
    "Target 1": 120.0,
}

INSTRUMENT = {
    "name": "NIFTY",
    "tradingsymbol": SYMBOL,
    "instrument_token": 123456,
    "expiry": "2026-11-10",
    "strike": 24000.0,
    "instrument_type": "CE",
    "lot_size": 65,
}


class FakeKite:
    def instruments(self, exchange):
        return [INSTRUMENT]

    def quote(self, instruments):
        return {"mock": {"last_price": 100.0}}


class GateRejectionTests(unittest.TestCase):

    def test_rejected_gate_never_registers_trade_id(self):
        candidate_list = {
            "Status": "AUTOMATIC_CANDIDATE_LIST_COMPLETE",
            "Candidates Considered": 1,
            "Rejected Candidates": [],
            "Candidates": [{
                "Candidate": CANDIDATE,
                "Risk Contract": RISK,
            }],
        }

        quote = {
            "Status": "FRESH_ENTRY_QUOTE_VALIDATED",
            "Sizing Result": {"Status": "SIZING_COMPLETE"},
            "Quantity": 130,
            "Fresh Entry Price": 100.0,
            "Risk Contract": RISK,
        }

        rejected_gate = {
            "Status": "GATE_REJECTED",
            "Quantity": 0,
            "Trade Executed": False,
            "Paper Trade Created": False,
            "Live Order": False,
        }

        with patch.object(engine, "PAPER_TRADE", True), \
             patch.object(engine, "LIVE_ORDER", False), \
             patch.object(engine, "list_automatic_paper_candidates",
                          return_value=candidate_list), \
             patch.object(engine, "validate_zerodha_contract",
                          return_value={
                              "Status": "CONTRACT_VALIDATED",
                              "Order Placement Permitted": False,
                          }), \
             patch.object(engine, "validate_fresh_entry_quote",
                          return_value=quote), \
             patch.object(engine, "evaluate_net_profit_risk_gate",
                          return_value=rejected_gate), \
             patch.object(engine, "register_trade_id") as register:

            result = engine._prepare_automatic_paper_trade(
                {"Qualified Candidates": [{"Trading Symbol": SYMBOL}]},
                {},
                FakeKite(),
                paper_trade_enabled=True,
            )

        self.assertEqual(
            result["Status"],
            "AUTOMATIC_PAPER_NET_PROFIT_RISK_GATE_REJECTED",
        )
        register.assert_not_called()
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])


if __name__ == "__main__":
    unittest.main()
