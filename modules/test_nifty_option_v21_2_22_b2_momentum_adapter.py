"""Offline tests for the V21.2.22 B.2 momentum adapter."""

import copy
import unittest

from modules.nifty_option_v21_2_22_b2_momentum_adapter import (
    build_unified_observation_from_detailed_evidence,
)

from modules.nifty_option_v21_2_15_momentum_bridge import (
    evaluate_unified_observation_momentum,
)


class B2MomentumAdapterTests(unittest.TestCase):

    def setUp(self):
        self.symbol = "NIFTY_TEST_CE"

        self.selection = {
            "Status": "CANDIDATE_SELECTION_COMPLETE",
            "Selected Candidates": [{
                "Trading Symbol": self.symbol,
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "Instrument Token": 123456,
                "Expiry": "2026-11-03",
                "Strike": 25000.0,
                "Option Type": "CE",
            }],
            "Selection Applied": True,
            "Live Order": False,
            "Paper Trade": False,
        }

        self.qualification = {
            "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
            "Qualified Candidates": [{
                "Trading Symbol": self.symbol,
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "Instrument Token": 123456,
                "Expiry": "2026-11-03",
                "Strike": 25000.0,
                "Option Type": "CE",
            }],
            "Accepted Selected Candidate Count": 1,
            "Rejected Selected Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
        }

        history = []

        for index in range(4):
            history.append({
                "Status": "RECORDED",
                "Trading Symbol": self.symbol,
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "Expiry": "2026-11-03",
                "Strike": 25000.0,
                "Option Type": "CE",
                "Instrument Token": 123456,
                "Current Price": 100.0 + (index * 5),
                "Underlying Spot Price": 25000.0 + (index * 10),
                "Volume": 1000 + (index * 100),
                "Open Interest": 5000 + (index * 200),
                "Timestamp": (
                    f"2026-11-02T09:{15 + index:02d}:00+05:30"
                ),
            })

        self.history = history

        self.evidence = {
            "Status": "DETAILED_EVIDENCE_COMPLETE",
            "Observation Count": 4,
            "Candidate Count": 1,
            "Observations": {
                self.symbol: history,
            },
            "Rejected Observations": [],
            "Rejected Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    def build(self):
        return build_unified_observation_from_detailed_evidence(
            self.evidence,
            self.selection,
            self.qualification,
        )

    def test_successful_four_observation_conversion(self):
        result = self.build()

        self.assertEqual(
            result["Status"],
            "UNIFIED_OBSERVATION_COMPLETE",
        )
        self.assertEqual(result["Observation Count"], 4)
        self.assertEqual(result["Movement Intervals"], 3)
        self.assertEqual(result["Contract Count"], 1)

        identity = (
            self.symbol,
            "NIFTY",
            "2026-11-03",
            25000.0,
            "CE",
        )

        converted = result["Observations By Contract"][identity]

        self.assertEqual(len(converted), 4)
        self.assertEqual(converted[0]["Last Price"], 100.0)
        self.assertEqual(converted[-1]["Last Price"], 115.0)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        self.assertFalse(result["New Market Observations"])

    def test_original_b2_records_are_not_modified(self):
        original = copy.deepcopy(self.evidence["Observations"])

        result = self.build()

        self.assertEqual(
            self.evidence["Observations"],
            original,
        )
        self.assertEqual(
            result["Status"],
            "UNIFIED_OBSERVATION_COMPLETE",
        )
        self.assertNotIn(
            "Last Price",
            self.evidence["Observations"][self.symbol][0],
        )

    def test_rejects_b1_live_order_flag(self):
        self.selection["Live Order"] = True
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_b1_paper_trade_flag(self):
        self.selection["Paper Trade"] = True
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_missing_selection_applied_flag(self):
        self.selection["Selection Applied"] = False
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_boolean_accepted_count(self):
        self.qualification["Accepted Selected Candidate Count"] = True
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_boolean_rejected_count(self):
        self.qualification["Rejected Selected Candidate Count"] = False
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_mismatched_b2_candidate_count(self):
        self.evidence["Candidate Count"] = 2
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_mismatched_qualified_symbols(self):
        self.qualification["Qualified Candidates"] = [
            {"Trading Symbol": "OTHER_SYMBOL"}
        ]
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_incomplete_history(self):
        self.evidence["Observations"][self.symbol].pop()
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_out_of_order_timestamps(self):
        history = self.evidence["Observations"][self.symbol]
        history[2]["Timestamp"] = history[1]["Timestamp"]
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_missing_observation_exchange(self):
        del self.evidence["Observations"][self.symbol][0]["Exchange"]
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_token_change_between_observations(self):
        self.evidence["Observations"][self.symbol][2][
            "Instrument Token"
        ] = 999999
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_b1_identity_mismatch(self):
        self.selection["Selected Candidates"][0][
            "Instrument Token"
        ] = 999999
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_qualification_identity_mismatch(self):
        self.qualification["Qualified Candidates"][0][
            "Exchange"
        ] = "BFO"
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_timezone_naive_timestamp(self):
        self.evidence["Observations"][self.symbol][0][
            "Timestamp"
        ] = "2026-11-02T09:15:00"
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_invalid_spot_price(self):
        self.evidence["Observations"][self.symbol][0][
            "Underlying Spot Price"
        ] = float("nan")
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_boolean_volume(self):
        self.evidence["Observations"][self.symbol][0]["Volume"] = True
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_negative_open_interest(self):
        self.evidence["Observations"][self.symbol][0][
            "Open Interest"
        ] = -1
        self.assertEqual(self.build()["Status"], "REJECTED")

    def test_rejects_b2_rejected_entries(self):
        self.evidence["Rejected Candidates"] = [
            {"Trading Symbol": "OTHER_SYMBOL"}
        ]
        self.assertEqual(self.build()["Status"], "REJECTED")


    def test_adapter_output_is_accepted_by_momentum_bridge(self):
        unified_observation = self.build()

        self.assertEqual(
            unified_observation["Status"],
            "UNIFIED_OBSERVATION_COMPLETE",
        )

        momentum_result = evaluate_unified_observation_momentum(
            unified_observation
        )

        self.assertEqual(
            momentum_result["Status"],
            "UNIFIED_MOMENTUM_COMPLETE",
        )
        self.assertEqual(momentum_result["Observation Count"], 4)
        self.assertEqual(momentum_result["Movement Intervals"], 3)
        self.assertEqual(momentum_result["Contract Count"], 1)
        self.assertEqual(len(momentum_result["Results"]), 1)

        contract_result = momentum_result["Results"][0]
        self.assertEqual(
            contract_result["Trading Symbol"],
            self.symbol,
        )
        self.assertFalse(momentum_result["New Market Observations"])
        self.assertFalse(momentum_result["Live Order"])
        self.assertFalse(momentum_result["Paper Trade"])
        self.assertFalse(contract_result["Live Order"])
        self.assertFalse(contract_result["Paper Trade"])


    def test_reversal_sequence_preserved_through_momentum_bridge(self):
        prices = [100.0, 105.0, 110.0, 107.0]

        for observation, price in zip(self.history, prices):
            observation["Current Price"] = price

        unified = self.build()

        self.assertEqual(unified["Status"], "UNIFIED_OBSERVATION_COMPLETE")
        self.assertEqual(unified["Observation Count"], 4)
        self.assertEqual(unified["Movement Intervals"], 3)

        identity = (
            self.symbol,
            "NIFTY",
            "2026-11-03",
            25000.0,
            "CE",
        )

        converted = unified["Observations By Contract"][identity]
        self.assertEqual(
            [item["Last Price"] for item in converted],
            prices,
        )

        result = evaluate_unified_observation_momentum(unified)

        self.assertEqual(result["Status"], "UNIFIED_MOMENTUM_COMPLETE")
        self.assertEqual(result["Observation Count"], 4)
        self.assertEqual(result["Movement Intervals"], 3)
        self.assertEqual(result["Contract Count"], 1)
        self.assertEqual(len(result["Results"]), 1)

        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        self.assertFalse(result["New Market Observations"])


if __name__ == "__main__":
    unittest.main()
