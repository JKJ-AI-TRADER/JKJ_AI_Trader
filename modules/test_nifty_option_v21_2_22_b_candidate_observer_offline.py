"""Offline tests for the V21.2.22-B candidate observer market-session guard."""

import contextlib
import io
import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from modules import nifty_option_v21_2_22_b_candidate_observer as observer


IST = ZoneInfo("Asia/Kolkata")
TEST_TIME = datetime(2026, 10, 29, 10, 0, tzinfo=IST)


class CandidateObserverMarketSessionTests(unittest.TestCase):
    def run_observer_with_initial_market_result(self, market_result):
        output = io.StringIO()

        with (
            patch.object(
                observer,
                "get_kite_session",
                return_value={"Kite": object()},
            ),
            patch.object(
                observer,
                "get_market_session_state",
                return_value=market_result,
            ),
            patch.object(observer, "run_persistent_observer") as persistent,
            contextlib.redirect_stdout(output),
        ):
            result = observer.run_v21_2_22_b(
                current_time=TEST_TIME,
                max_cycles=1,
            )

        persistent.assert_not_called()
        self.assertFalse(result.get("Live Order", True))
        self.assertFalse(result.get("Paper Trade", True))
        self.assertFalse(result.get("Execution Performed", True))
        return result

    def test_invalid_cycle_market_result_stops_before_observation(self):
        market_results = [
            {
                "Status": "EVALUATED",
                "Session State": "MARKET_SESSION",
            },
            {
                "Status": "REJECTED",
                "Session State": "MARKET_SESSION",
            },
        ]
        output = io.StringIO()

        with (
            patch.object(
                observer,
                "get_kite_session",
                return_value={"Kite": object()},
            ),
            patch.object(
                observer,
                "get_market_session_state",
                side_effect=market_results,
            ),
            patch.object(observer, "_now_ist", return_value=TEST_TIME),
            patch.object(observer, "run_persistent_observer") as persistent,
            contextlib.redirect_stdout(output),
        ):
            result = observer.run_v21_2_22_b(
                current_time=TEST_TIME,
                max_cycles=1,
            )

        persistent.assert_not_called()
        self.assertEqual(
            result["Status"],
            "V21_2_22_B_CANDIDATE_OBSERVATION_COMPLETE",
        )
        self.assertEqual(result["Cycles Completed"], 0)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        self.assertFalse(result["Execution Performed"])

    def test_rejected_market_status_stops_observation(self):
        result = self.run_observer_with_initial_market_result({
            "Status": "REJECTED",
            "Session State": "MARKET_SESSION",
        })
        self.assertEqual(result["Status"], "CANDIDATE_OBSERVER_NOT_ACTIVE")

    def test_missing_market_status_stops_observation(self):
        result = self.run_observer_with_initial_market_result({
            "Session State": "MARKET_SESSION",
        })
        self.assertEqual(result["Status"], "CANDIDATE_OBSERVER_NOT_ACTIVE")

    def test_missing_session_state_stops_observation(self):
        result = self.run_observer_with_initial_market_result({
            "Status": "EVALUATED",
        })
        self.assertEqual(result["Status"], "CANDIDATE_OBSERVER_NOT_ACTIVE")

    def test_unknown_session_state_stops_observation(self):
        result = self.run_observer_with_initial_market_result({
            "Status": "EVALUATED",
            "Session State": "UNKNOWN",
        })
        self.assertEqual(result["Status"], "CANDIDATE_OBSERVER_NOT_ACTIVE")

    def test_non_dictionary_market_result_stops_safely(self):
        result = self.run_observer_with_initial_market_result(None)
        self.assertEqual(result["Status"], "MARKET_SESSION_CHECK_FAILED")


if __name__ == "__main__":
    unittest.main()
