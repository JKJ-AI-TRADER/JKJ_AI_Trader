import math
import unittest

from modules.nifty_option_v21_2_26_real_market_quality import (
    DEFAULT_CAPITAL_ALLOCATION,
    evaluate_b2_market_quality,
    evaluate_real_quote,
)


def make_candidate():
    return {
        "Trading Symbol": "NIFTY26DEC25000CE",
        "Underlying": "NIFTY",
        "Exchange": "NFO",
        "Instrument Token": 123456,
        "Expiry": "2026-12-31",
        "Strike": 25000,
        "Option Type": "CE",
        "Ranking Score": 75.0,
    }


def make_quote(**overrides):
    quote = {
        "Current Price": 100.0,
        "Volume": 10000,
        "Open Interest": 5000,
    }
    quote.update(overrides)
    return quote


class RealMarketQualityOfflineTests(unittest.TestCase):

    def evaluate(self, quote=None, lot_size=25, candidate=None):
        return evaluate_real_quote(
            candidate=make_candidate() if candidate is None else candidate,
            quote=make_quote() if quote is None else quote,
            lot_size=lot_size,
            capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
        )

    def test_valid_quote_is_practically_supported(self):
        result = self.evaluate()
        self.assertEqual(result["Status"], "REAL_MARKET_QUALITY_EVALUATED")
        self.assertEqual(result["Market Quality"], "PRACTICALLY_SUPPORTED")
        self.assertTrue(result["Capital Feasible"])
        self.assertEqual(result["Lot Cost"], 2500.0)

    def test_zero_open_interest_with_volume_is_eligible(self):
        result = self.evaluate(make_quote(**{"Open Interest": 0}))
        self.assertEqual(result["Market Quality"], "VOLUME_SUPPORTED")

    def test_nan_price_is_rejected(self):
        result = self.evaluate(make_quote(**{"Current Price": math.nan}))
        self.assertEqual(result["Market Quality"], "INVALID_PRICE")

    def test_infinite_volume_is_rejected(self):
        result = self.evaluate(make_quote(Volume=math.inf))
        self.assertEqual(result["Market Quality"], "NO_VOLUME")

    def test_nan_open_interest_is_rejected(self):
        result = self.evaluate(make_quote(**{"Open Interest": math.nan}))
        self.assertEqual(result["Market Quality"], "INVALID_OPEN_INTEREST")

    def test_negative_open_interest_is_rejected(self):
        result = self.evaluate(make_quote(**{"Open Interest": -1}))
        self.assertEqual(result["Market Quality"], "INVALID_OPEN_INTEREST")

    def test_invalid_lot_sizes_are_rejected(self):
        for lot_size in (0, -25, 25.5, True, "invalid", math.inf):
            with self.subTest(lot_size=lot_size):
                result = self.evaluate(lot_size=lot_size)
                self.assertEqual(result["Market Quality"], "INVALID_LOT_SIZE")

    def test_malformed_candidate_and_quote_are_rejected(self):
        self.assertEqual(
            self.evaluate(candidate=None)["Status"],
            "REAL_MARKET_QUALITY_EVALUATED",
        )
        invalid_candidate = evaluate_real_quote(
            candidate=None,
            quote=make_quote(),
            lot_size=25,
        )
        invalid_quote = evaluate_real_quote(
            candidate=make_candidate(),
            quote=None,
            lot_size=25,
        )
        self.assertEqual(invalid_candidate["Status"], "INVALID_CANDIDATE")
        self.assertEqual(invalid_quote["Status"], "INVALID_QUOTE")

    def test_capital_infeasible_lot_is_rejected(self):
        result = self.evaluate(
            make_quote(**{"Current Price": 2000.0}),
            lot_size=25,
        )
        self.assertEqual(result["Market Quality"], "CAPITAL_INFEASIBLE")
        self.assertFalse(result["Capital Feasible"])

    def test_empty_observations_are_incomplete(self):
        result = evaluate_b2_market_quality({"Observations": {}})
        self.assertEqual(result["Status"], "B2_MARKET_QUALITY_INCOMPLETE")
        self.assertEqual(result["Candidate Count"], 0)

    def test_malformed_observations_do_not_report_completion(self):
        result = evaluate_b2_market_quality({
            "Observations": {
                "NIFTY26DEC25000CE": [None],
            }
        })
        self.assertEqual(result["Status"], "B2_MARKET_QUALITY_INCOMPLETE")
        self.assertEqual(result["Candidate Count"], 0)

    def test_valid_b2_observation_completes(self):
        record = make_candidate()
        record.update(make_quote())
        record["Lot Size"] = 25
        record["Timestamp"] = "2026-12-08T10:00:00+05:30"

        result = evaluate_b2_market_quality({
            "Status": "DETAILED_EVIDENCE_COMPLETE",
            "Observations": {
                record["Trading Symbol"]: [record],
            },
        })

        self.assertEqual(result["Status"], "B2_MARKET_QUALITY_COMPLETE")
        self.assertEqual(result["Candidate Count"], 1)
        self.assertEqual(
            result["Candidates"][0]["Market Quality"],
            "PRACTICALLY_SUPPORTED",
        )

    def test_safety_permissions_remain_disabled(self):
        result = self.evaluate()
        self.assertIs(result["Live Order"], False)
        self.assertIs(result["Paper Trade"], False)
        self.assertIs(result["Trade Authorization"], False)
        self.assertIs(result["Decision Permission"], False)


if __name__ == "__main__":
    unittest.main()
