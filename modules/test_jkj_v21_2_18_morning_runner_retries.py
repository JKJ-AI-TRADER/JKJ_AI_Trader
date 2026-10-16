import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from modules import jkj_v21_2_18_morning_runner as runner

IST = ZoneInfo("Asia/Kolkata")


class MorningRunnerRetryTests(unittest.TestCase):

    def setUp(self):
        self.start = datetime(2026, 10, 16, 9, 0, tzinfo=IST)
        self.kite = object()

    def _common_patches(self, clock):
        patches = [
            patch.object(runner, "datetime"),
            patch.object(runner, "validate_stored_baseline",
                         return_value=(False, "No baseline")),
            patch.object(runner, "get_runner_action",
                         return_value="PREPARE_THEN_WAIT"),
            patch.object(runner, "_wait_until"),
            patch.object(runner.time_module, "sleep"),
        ]
        mocks = [p.start() for p in patches]
        self.addCleanup(patch.stopall)
        mocks[0].now.side_effect = clock
        return mocks

    def test_retries_then_recovers_with_same_kite(self):
        mocks = self._common_patches([self.start] * 20)
        controller = patch.object(
            runner, "evaluate_pre_market_controller",
            side_effect=[
                {"Status": "NOT_READY", "Reason": "Temporary failure"},
                {"Status": "PRE_MARKET_READY"},
            ],
        ).start()
        self.addCleanup(patch.stopall)

        result = runner.run_morning_runner(kite=self.kite)

        self.assertEqual(controller.call_count, 2)
        self.assertTrue(all(
            call.kwargs["kite"] is self.kite
            for call in controller.call_args_list
        ))
        mocks[4].assert_called_once_with(30)
        self.assertNotEqual(result["Status"], "PREMARKET_NOT_READY")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_three_failed_attempts_stop_safely(self):
        mocks = self._common_patches([self.start] * 20)
        controller = patch.object(
            runner, "evaluate_pre_market_controller",
            return_value={"Status": "NOT_READY", "Reason": "Not ready"},
        ).start()
        self.addCleanup(patch.stopall)

        result = runner.run_morning_runner(kite=self.kite)

        self.assertEqual(controller.call_count, 3)
        self.assertEqual(result["Status"], "PREMARKET_NOT_READY")
        self.assertEqual(mocks[4].call_count, 2)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_attempt_finishing_at_cutoff_stops_safely(self):
        cutoff = datetime(2026, 10, 16, 9, 10, tzinfo=IST)
        mocks = self._common_patches([self.start, self.start, cutoff])
        controller = patch.object(
            runner, "evaluate_pre_market_controller",
            return_value={"Status": "NOT_READY", "Reason": "Slow attempt"},
        ).start()
        self.addCleanup(patch.stopall)

        result = runner.run_morning_runner(kite=self.kite)

        controller.assert_called_once()
        self.assertEqual(result["Status"], "PREMARKET_NOT_READY")
        mocks[3].assert_not_called()
        mocks[4].assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
