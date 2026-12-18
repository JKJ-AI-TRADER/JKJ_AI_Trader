import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone

from modules.jkj_multi_index_config import expected_exchange
from modules.nifty_option_multi_index_movement_analyzer import (
    analyze_multi_index_option_movement,
)


class MultiIndexMovementAnalyzerTests(unittest.TestCase):

    def observation(self, underlying="NIFTY", offset=0):
        capture = datetime.now(timezone.utc) + timedelta(seconds=offset)
        trade = capture - timedelta(seconds=2)

        return {
            "Status": "RECORDED",
            "Trading Symbol": f"{underlying}26DEC25000CE",
            "Underlying": underlying,
            "Exchange": expected_exchange(underlying),
            "Instrument Token": 123456,
            "Expiry": "2026-12-31",
            "Strike": 25000,
            "Option Type": "CE",
            "Current Price": 100.0 + offset,
            "Underlying Spot Price": 25000.0 + (offset * 10),
            "Volume": 1000 + (offset * 100),
            "Open Interest": 5000 + (offset * 100),
            "Timestamp": capture.isoformat(),
            "Last Trade Time": trade.isoformat(),
        }

    def analyze(self, underlying="NIFTY"):
        previous = self.observation(underlying, 0)
        current = self.observation(underlying, 5)
        return analyze_multi_index_option_movement(previous, current)

    def test_all_supported_indices(self):
        for underlying in ("NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"):
            with self.subTest(underlying=underlying):
                result = self.analyze(underlying)
                self.assertEqual(result["Status"], "ANALYZED")
                self.assertEqual(result["Underlying"], underlying)

    def test_nifty_aliases_only_for_nifty(self):
        nifty = self.analyze("NIFTY")
        banknifty = self.analyze("BANKNIFTY")
        self.assertIn("NIFTY Spot Change", nifty)
        self.assertNotIn("NIFTY Spot Change", banknifty)

    def test_contract_identity_mismatch_rejected(self):
        previous = self.observation()
        current = self.observation(offset=5)
        current["Instrument Token"] = 999999
        result = analyze_multi_index_option_movement(previous, current)
        self.assertEqual(result["Status"], "REJECTED")

    def test_stale_quote_rejected(self):
        previous = self.observation()
        current = self.observation(offset=5)
        current["Last Trade Time"] = (
            datetime.fromisoformat(current["Timestamp"])
            - timedelta(seconds=31)
        ).isoformat()
        result = analyze_multi_index_option_movement(previous, current)
        self.assertEqual(result["Status"], "REJECTED")
        self.assertIn("stale", result["Reason"])

    def test_future_trade_timestamp_rejected(self):
        previous = self.observation()
        current = self.observation(offset=5)
        current["Last Trade Time"] = (
            datetime.fromisoformat(current["Timestamp"])
            + timedelta(seconds=1)
        ).isoformat()
        result = analyze_multi_index_option_movement(previous, current)
        self.assertEqual(result["Status"], "REJECTED")

    def test_naive_timestamp_rejected(self):
        previous = self.observation()
        current = self.observation(offset=5)
        current["Timestamp"] = "2026-12-16T10:00:00"
        result = analyze_multi_index_option_movement(previous, current)
        self.assertEqual(result["Status"], "REJECTED")

    def test_non_finite_price_rejected(self):
        previous = self.observation()
        current = self.observation(offset=5)
        current["Current Price"] = float("nan")
        result = analyze_multi_index_option_movement(previous, current)
        self.assertEqual(result["Status"], "REJECTED")

    def test_negative_volume_rejected(self):
        previous = self.observation()
        current = self.observation(offset=5)
        current["Volume"] = -1
        result = analyze_multi_index_option_movement(previous, current)
        self.assertEqual(result["Status"], "REJECTED")

    def test_non_chronological_observations_rejected(self):
        previous = self.observation(offset=5)
        current = self.observation(offset=0)
        result = analyze_multi_index_option_movement(previous, current)
        self.assertEqual(result["Status"], "REJECTED")


if __name__ == "__main__":
    unittest.main()
