"""Real generic BANKNIFTY integration tests for V21.2.15."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from modules import nifty_option_v21_2_15_momentum_bridge as bridge


def build_session(stale_index=None, changed_token_index=None):
    base = datetime.now(timezone.utc)
    symbol = "BANKNIFTY26DEC25000CE"
    identity = (symbol, "BANKNIFTY", "2026-12-31", 25000, "CE")

    observations = []

    for index in range(4):
        capture = base + timedelta(seconds=index)
        trade = capture - timedelta(seconds=2)

        if index == stale_index:
            trade = capture - timedelta(seconds=40)

        token = 123456
        if index == changed_token_index:
            token = 999999

        observations.append({
            "Status": "RECORDED",
            "Trading Symbol": symbol,
            "Underlying": "BANKNIFTY",
            "Exchange": "NFO",
            "Instrument Token": token,
            "Expiry": "2026-12-31",
            "Strike": 25000,
            "Option Type": "CE",
            "Current Price": 100.0 + index,
            "Underlying Spot Price": 25000.0 + (index * 10),
            "Volume": 1000 + (index * 100),
            "Open Interest": 5000 + (index * 100),
            "Timestamp": capture.isoformat(),
            "Last Trade Time": trade.isoformat(),
        })

    session = {
        "Status": "UNIFIED_OBSERVATION_COMPLETE",
        "Observation Count": 4,
        "Observations By Contract": {identity: observations},
    }
    return session


class TestMultiIndexMomentumBridge(unittest.TestCase):

    def run_session(self, session):
        with patch.object(
            bridge,
            "evaluate_movement_quality",
            return_value={"Status": "EVALUATED"},
        ):
            return bridge.evaluate_unified_observation_momentum(session)

    def test_valid_banknifty_history_confirms(self):
        result = self.run_session(build_session())
        candidate = result["Results"][0]

        self.assertEqual(result["Status"], "UNIFIED_MOMENTUM_COMPLETE")
        self.assertEqual(candidate["Movement Intervals"], 3)
        self.assertEqual(
            candidate["Momentum Sequence"]["Persistence Status"],
            "PERSISTENT",
        )
        self.assertEqual(candidate["Status"], "CONFIRMED")
        self.assertFalse(candidate["Live Order"])
        self.assertFalse(candidate["Paper Trade"])

    def test_stale_quote_breaks_sequence(self):
        result = self.run_session(build_session(stale_index=1))
        candidate = result["Results"][0]

        self.assertEqual(candidate["Status"], "NOT_EVALUATED")
        self.assertEqual(candidate["Momentum Sequence"]["Status"], "REJECTED")
        first_interval = candidate["Interval Diagnostics"][0]
        self.assertEqual(first_interval["Movement Result"]["Status"], "REJECTED")
        self.assertTrue(first_interval["Movement Result"]["Reason"])
        self.assertIn(
            "invalid movement interval",
            candidate["Reason"],
        )
        self.assertFalse(candidate["Live Order"])
        self.assertFalse(candidate["Paper Trade"])

    def test_changed_token_rejects_contract_history(self):
        result = self.run_session(build_session(changed_token_index=1))
        candidate = result["Results"][0]

        self.assertEqual(candidate["Status"], "NOT_EVALUATED")
        self.assertIn("identity", candidate["Reason"].lower())
        self.assertFalse(candidate["Live Order"])
        self.assertFalse(candidate["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
