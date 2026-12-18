"""FINNIFTY and SENSEX V21.2.15 bridge integration tests."""

import unittest
from unittest.mock import patch

from modules import nifty_option_v21_2_15_momentum_bridge as bridge
from modules.test_nifty_option_v21_2_15_multi_index_bridge import build_session


class TestAdditionalIndexMomentumBridge(unittest.TestCase):

    def test_finnifty_and_sensex_confirm(self):
        cases = (
            ("FINNIFTY", "NFO", 25000),
            ("SENSEX", "BFO", 82000),
        )

        for underlying, exchange, strike in cases:
            with self.subTest(underlying=underlying):
                session = build_session()
                old_key, observations = next(
                    iter(session["Observations By Contract"].items())
                )

                symbol = f"{underlying}26DEC{strike}CE"
                new_key = (
                    symbol, underlying, old_key[2], strike, "CE"
                )

                for observation in observations:
                    observation["Trading Symbol"] = symbol
                    observation["Underlying"] = underlying
                    observation["Exchange"] = exchange
                    observation["Strike"] = strike

                session["Observations By Contract"] = {
                    new_key: observations
                }

                with patch.object(
                    bridge,
                    "evaluate_movement_quality",
                    return_value={"Status": "EVALUATED"},
                ):
                    result = bridge.evaluate_unified_observation_momentum(
                        session
                    )

                candidate = result["Results"][0]

                self.assertEqual(candidate["Status"], "CONFIRMED")
                self.assertEqual(candidate["Underlying"], underlying)
                self.assertEqual(candidate["Exchange"], exchange)
                self.assertEqual(candidate["Movement Intervals"], 3)
                self.assertFalse(candidate["Live Order"])
                self.assertFalse(candidate["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
