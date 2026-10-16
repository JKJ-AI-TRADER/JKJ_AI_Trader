import unittest
from unittest.mock import patch

from modules.jkj_daily_zerodha_auth import handoff_to_morning_runner


class DailyAuthHandoffTests(unittest.TestCase):

    def test_reused_session_passes_same_kite_to_runner(self):
        kite = object()
        with patch(
            "modules.jkj_v21_2_18_morning_runner.run_morning_runner",
            return_value={"Status": "TEST_COMPLETE"},
        ) as runner:
            result = handoff_to_morning_runner({
                "Status": "SESSION_REUSED",
                "Kite": kite,
            })

        runner.assert_called_once_with(kite=kite)
        self.assertEqual(result["Status"], "TEST_COMPLETE")

    def test_fresh_session_passes_same_kite_to_runner(self):
        kite = object()
        with patch(
            "modules.jkj_v21_2_18_morning_runner.run_morning_runner",
            return_value={"Status": "TEST_COMPLETE"},
        ) as runner:
            handoff_to_morning_runner({
                "Status": "AUTHENTICATED_AND_SAVED",
                "Kite": kite,
            })

        runner.assert_called_once_with(kite=kite)

    def test_failed_authentication_skips_runner(self):
        with patch(
            "modules.jkj_v21_2_18_morning_runner.run_morning_runner"
        ) as runner:
            result = handoff_to_morning_runner({
                "Status": "FAILED",
                "Reason": "Test failure",
            })

        runner.assert_not_called()
        self.assertEqual(result["Status"], "SKIPPED")

    def test_missing_kite_skips_runner(self):
        with patch(
            "modules.jkj_v21_2_18_morning_runner.run_morning_runner"
        ) as runner:
            result = handoff_to_morning_runner({
                "Status": "SESSION_REUSED",
                "Kite": None,
            })

        runner.assert_not_called()
        self.assertEqual(result["Status"], "SKIPPED")


if __name__ == "__main__":
    unittest.main()
