import unittest

from modules.nifty_option_capital_policy import DEFAULT_CAPITAL_ALLOCATION
from modules.nifty_option_v21_2_26_candidate_market_quality import (
    evaluate_candidate_market_quality,
)


def make_candidate(price):
    return {
        "Trading Symbol": "NIFTY26DEC25000CE",
        "Current Price": price,
        "Volume": 10000,
        "Open Interest": 5000,
        "Lot Size": 25,
        "Ranking Score": 85.0,
    }


class CandidateMarketQualityAllocationTests(unittest.TestCase):

    def test_shared_default_allocation_is_35000(self):
        self.assertEqual(DEFAULT_CAPITAL_ALLOCATION, 35000.0)

    def test_27300_whole_lot_is_affordable(self):
        result = evaluate_candidate_market_quality(
            make_candidate(1092.0)
        )

        self.assertEqual(result["Status"], "MARKET_QUALITY_EVALUATED")
        self.assertEqual(result["Lot Cost"], 27300.0)
        self.assertEqual(result["Capital Allocation"], 35000.0)
        self.assertTrue(result["Capital Feasible"])
        self.assertEqual(result["Market Quality"], "PRACTICALLY_SUPPORTED")

    def test_lot_above_35000_is_rejected(self):
        result = evaluate_candidate_market_quality(
            make_candidate(1401.0)
        )

        self.assertEqual(result["Lot Cost"], 35025.0)
        self.assertFalse(result["Capital Feasible"])
        self.assertEqual(result["Market Quality"], "CAPITAL_INFEASIBLE")

    def test_safety_flags_remain_disabled(self):
        result = evaluate_candidate_market_quality(
            make_candidate(1092.0)
        )

        self.assertIs(result["Live Order"], False)
        self.assertIs(result["Paper Trade"], False)
        self.assertIs(result["Trade Authorization"], False)
        self.assertIs(result["Decision Permission"], False)

    def test_ranking_score_is_preserved(self):
        result = evaluate_candidate_market_quality(
            make_candidate(1092.0)
        )
        self.assertEqual(result["Ranking Score"], 85.0)


    def test_fractional_lot_size_is_rejected(self):
        candidate = make_candidate(1000.0)
        candidate["Lot Size"] = 25.5

        result = evaluate_candidate_market_quality(candidate)

        self.assertEqual(result["Market Quality"], "INVALID_LOT_SIZE")
        self.assertEqual(result["Lot Size"], 0)
        self.assertFalse(result["Capital Feasible"])

    def test_non_finite_lot_sizes_are_handled_safely(self):
        for lot_size in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(lot_size=lot_size):
                candidate = make_candidate(1000.0)
                candidate["Lot Size"] = lot_size

                result = evaluate_candidate_market_quality(candidate)

                self.assertEqual(
                    result["Market Quality"], "INVALID_LOT_SIZE"
                )
                self.assertEqual(result["Lot Size"], 0)
                self.assertFalse(result["Capital Feasible"])

    def test_non_finite_capital_uses_shared_default(self):
        for capital in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(capital=capital):
                result = evaluate_candidate_market_quality(
                    make_candidate(1000.0),
                    capital_allocation=capital,
                )

                self.assertEqual(
                    result["Capital Allocation"],
                    DEFAULT_CAPITAL_ALLOCATION,
                )
                self.assertTrue(result["Capital Feasible"])


if __name__ == "__main__":
    unittest.main()
