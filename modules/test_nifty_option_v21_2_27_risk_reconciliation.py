import unittest
from unittest.mock import patch

from modules import nifty_option_v21_2_21_automated_engine as engine


class NoAccessKite:
    def __init__(self):
        self.instrument_calls = 0
        self.quote_calls = 0

    def instruments(self, exchange):
        self.instrument_calls += 1
        raise AssertionError("Unexpected instrument access")

    def quote(self, instruments):
        self.quote_calls += 1
        raise AssertionError("Unexpected quote access")


class RiskReconciliationSafetyTests(unittest.TestCase):

    def setUp(self):
        self.authorized = {
            "Qualified Candidates": [
                {"Trading Symbol": "NIFTY_TEST_1"},
                {"Trading Symbol": "NIFTY_TEST_2"},
            ]
        }

    def run_reconciliation_failure(self, rejected_candidates):
        candidate_list = {
            "Status": "AUTOMATIC_CANDIDATE_LIST_COMPLETE",
            "Candidates Considered": 2,
            "Candidates": [{
                "Selection Rank": 2,
                "Candidate": {"Trading Symbol": "NIFTY_TEST_2"},
                "Risk Contract": {"Trading Symbol": "NIFTY_TEST_2"},
            }],
            "Rejected Candidates": rejected_candidates,
        }

        kite = NoAccessKite()

        with patch.object(engine, "PAPER_TRADE", True), \
             patch.object(engine, "LIVE_ORDER", False), \
             patch.object(
                 engine,
                 "list_automatic_paper_candidates",
                 return_value=candidate_list,
             ), \
             patch.object(engine, "register_trade_id") as register:

            result = engine._prepare_automatic_paper_trade(
                self.authorized,
                {},
                kite,
                paper_trade_enabled=True,
            )

        self.assertEqual(
            result["Status"],
            "AUTOMATIC_PAPER_RISK_RECONCILIATION_FAILED",
        )
        self.assertEqual(kite.instrument_calls, 0)
        self.assertEqual(kite.quote_calls, 0)
        register.assert_not_called()
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])

    def test_missing_risk_match_blocks_preparation(self):
        self.run_reconciliation_failure([
            {
                "Selection Rank": 1,
                "Trading Symbol": "NIFTY_TEST_1",
                "Reason": "No exact full-identity risk result",
            }
        ])

    def test_duplicate_risk_matches_block_preparation(self):
        self.run_reconciliation_failure([
            {
                "Selection Rank": 1,
                "Trading Symbol": "NIFTY_TEST_1",
                "Reason": "Ambiguous duplicate risk results for contract",
            }
        ])

    def test_invalid_risk_record_blocks_preparation(self):
        self.run_reconciliation_failure([
            {
                "Selection Rank": 1,
                "Trading Symbol": "NIFTY_TEST_1",
                "Reason": "Risk result incomplete or entry/stop/target relationship invalid",
            }
        ])

    def test_missing_reconciliation_metadata_blocks_preparation(self):
        candidate_list = {
            "Status": "AUTOMATIC_CANDIDATE_LIST_COMPLETE",
            "Candidates": [{
                "Selection Rank": 1,
                "Candidate": {"Trading Symbol": "NIFTY_TEST_1"},
                "Risk Contract": {"Trading Symbol": "NIFTY_TEST_1"},
            }],
        }

        kite = NoAccessKite()

        with patch.object(engine, "PAPER_TRADE", True), \
             patch.object(engine, "LIVE_ORDER", False), \
             patch.object(
                 engine,
                 "list_automatic_paper_candidates",
                 return_value=candidate_list,
             ), \
             patch.object(engine, "register_trade_id") as register:

            result = engine._prepare_automatic_paper_trade(
                {"Qualified Candidates": [
                    {"Trading Symbol": "NIFTY_TEST_1"}
                ]},
                {},
                kite,
                paper_trade_enabled=True,
            )

        self.assertEqual(
            result["Status"],
            "AUTOMATIC_PAPER_RISK_RECONCILIATION_FAILED",
        )
        self.assertEqual(kite.instrument_calls, 0)
        self.assertEqual(kite.quote_calls, 0)
        register.assert_not_called()


    def test_complete_reconciliation_passes_to_contract_validation(self):
        class ControlledKite:
            def __init__(self):
                self.instrument_calls = 0
                self.quote_calls = 0

            def instruments(self, exchange):
                self.instrument_calls += 1
                return []

            def quote(self, instruments):
                self.quote_calls += 1
                raise AssertionError("Quote access must not occur")

        candidate_list = {
            "Status": "AUTOMATIC_CANDIDATE_LIST_COMPLETE",
            "Candidates Considered": 2,
            "Rejected Candidates": [],
            "Candidates": [
                {
                    "Selection Rank": 1,
                    "Candidate": {"Trading Symbol": "NIFTY_TEST_1"},
                    "Risk Contract": {
                        "Trading Symbol": "NIFTY_TEST_1",
                        "Instrument Token": 101,
                    },
                },
                {
                    "Selection Rank": 2,
                    "Candidate": {"Trading Symbol": "NIFTY_TEST_2"},
                    "Risk Contract": {
                        "Trading Symbol": "NIFTY_TEST_2",
                        "Instrument Token": 102,
                    },
                },
            ],
        }

        kite = ControlledKite()

        with patch.object(engine, "PAPER_TRADE", True), \
             patch.object(engine, "LIVE_ORDER", False), \
             patch.object(
                 engine,
                 "list_automatic_paper_candidates",
                 return_value=candidate_list,
             ), \
             patch.object(engine, "register_trade_id") as register:

            result = engine._prepare_automatic_paper_trade(
                self.authorized,
                {},
                kite,
                paper_trade_enabled=True,
            )

        # Reconciliation passed: the engine reached the next validation stage.
        self.assertEqual(
            result["Status"],
            "AUTOMATIC_PAPER_CURRENT_CONTRACT_NOT_UNIQUE",
        )
        self.assertEqual(kite.instrument_calls, 1)
        self.assertEqual(kite.quote_calls, 0)
        register.assert_not_called()
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])


if __name__ == "__main__":
    unittest.main()
