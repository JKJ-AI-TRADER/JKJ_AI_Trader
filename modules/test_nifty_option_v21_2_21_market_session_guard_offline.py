"""Offline regression tests for the V21.2.21 market-session guard."""

import contextlib
import io
import unittest
from unittest.mock import patch

from modules import nifty_option_v21_2_21_automated_engine as engine


class MarketSessionGuardOfflineTests(unittest.TestCase):
    def run_engine_with_market_result(self, market_result):
        output = io.StringIO()

        with (
            patch.object(
                engine,
                "get_kite_session",
                return_value={"Kite": object()},
            ),
            patch.object(
                engine,
                "get_market_session_state",
                return_value=market_result,
            ),
            patch.object(engine, "run_persistent_observer") as observer,
            contextlib.redirect_stdout(output),
        ):
            result = engine.run_v21_2_21_automated_engine(
                paper_trade_enabled=False,
            )

        observer.assert_not_called()
        self.assertFalse(result.get("Live Order", True))
        self.assertFalse(result.get("Paper Trade", True))
        return result

    def test_rejected_market_status_stops_before_observer(self):
        result = self.run_engine_with_market_result({
            "Status": "REJECTED",
            "Session State": "MARKET_SESSION",
        })
        self.assertEqual(result["Status"], "MARKET_SESSION_NOT_READY")

    def test_missing_market_status_stops_before_observer(self):
        result = self.run_engine_with_market_result({
            "Session State": "MARKET_SESSION",
        })
        self.assertEqual(result["Status"], "MARKET_SESSION_NOT_READY")

    def test_missing_session_state_stops_before_observer(self):
        result = self.run_engine_with_market_result({
            "Status": "EVALUATED",
        })
        self.assertEqual(result["Status"], "MARKET_SESSION_NOT_READY")

    def test_unknown_session_state_stops_before_observer(self):
        result = self.run_engine_with_market_result({
            "Status": "EVALUATED",
            "Session State": "UNRECOGNIZED_STATE",
        })
        self.assertEqual(result["Status"], "MARKET_SESSION_NOT_READY")

    def test_non_dictionary_result_stops_before_observer(self):
        result = self.run_engine_with_market_result(None)
        self.assertEqual(result["Status"], "MARKET_SESSION_RESULT_INVALID")


if __name__ == "__main__":
    unittest.main()
