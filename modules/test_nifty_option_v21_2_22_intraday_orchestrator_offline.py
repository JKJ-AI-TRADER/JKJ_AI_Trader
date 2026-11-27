"""Offline safety tests for the V21.2.22-A intraday orchestrator."""

import unittest
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from modules.nifty_option_v21_2_22_intraday_orchestrator import (
    run_v21_2_22_a,
)


IST = ZoneInfo("Asia/Kolkata")
MARKET_TIME = datetime(2026, 10, 29, 10, 0, tzinfo=IST)


class TestIntradayOrchestratorMarketBoundary(unittest.TestCase):
    def run_with_market_result(self, market_result):
        output = StringIO()

        with (
            patch(
                "modules.nifty_option_v21_2_22_intraday_orchestrator.get_kite_session",
                return_value={"Kite": object()},
            ),
            patch(
                "modules.nifty_option_v21_2_22_intraday_orchestrator.get_market_session_state",
                return_value=market_result,
            ),
            redirect_stdout(output),
        ):
            result = run_v21_2_22_a(current_time=MARKET_TIME)

        return result

    def assert_not_controller_ready(self, result):
        self.assertNotEqual(
            result.get("Status"),
            "V21_2_22_A_CONTROLLER_READY",
            msg=f"Unsafe controller-ready result: {result!r}",
        )
        self.assertIs(result.get("Live Order"), False)
        self.assertIs(result.get("Paper Trade"), False)

    def test_rejected_market_result_cannot_activate_controller(self):
        result = self.run_with_market_result({
            "Status": "REJECTED",
            "Session State": "MARKET_SESSION",
            "Reason": "Invalid input",
        })
        self.assert_not_controller_ready(result)

    def test_missing_session_state_cannot_activate_controller(self):
        result = self.run_with_market_result({
            "Status": "EVALUATED",
        })
        self.assert_not_controller_ready(result)

    def test_unknown_session_state_cannot_activate_controller(self):
        result = self.run_with_market_result({
            "Status": "EVALUATED",
            "Session State": "UNEXPECTED_STATE",
        })
        self.assert_not_controller_ready(result)

    def test_valid_active_market_session_is_controller_ready(self):
        result = self.run_with_market_result({
            "Status": "EVALUATED",
            "Session State": "MARKET_SESSION",
        })
        self.assertEqual(
            result.get("Status"),
            "V21_2_22_A_CONTROLLER_READY",
        )
        self.assertIs(result.get("Live Order"), False)
        self.assertIs(result.get("Paper Trade"), False)


if __name__ == "__main__":
    unittest.main()
