"""Offline tests for the JKJ V21.2.18 morning controller."""

import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from modules import jkj_v21_2_18_morning_runner as runner

IST = ZoneInfo("Asia/Kolkata")


class MorningControllerOfflineTests(unittest.TestCase):

    def test_preparation_must_stop_at_capture_window(self):
        now = datetime(2026, 10, 16, 9, 14, 30, tzinfo=IST)

        self.assertEqual(
            runner.get_runner_action(now),
            "RUN_ONCE",
        )

    def test_preparation_is_not_started_before_0900(self):
        now = datetime(2026, 10, 16, 8, 59, tzinfo=IST)

        self.assertEqual(
            runner.get_runner_action(now),
            "WAIT_FOR_PREMARKET",
        )

    def test_preparation_window_has_defined_cutoff(self):
        before_cutoff = datetime(
            2026, 10, 16, 9, 9, 59, tzinfo=IST
        )
        at_cutoff = datetime(
            2026, 10, 16, 9, 10, 0, tzinfo=IST
        )

        self.assertEqual(
            runner.get_runner_action(before_cutoff),
            "PREPARE_THEN_WAIT",
        )
        self.assertEqual(
            runner.get_runner_action(at_cutoff),
            "WAIT_FOR_PREFERRED_START",
        )

    def test_naive_datetime_is_rejected(self):
        with self.assertRaises(ValueError):
            runner.get_runner_action(
                datetime(2026, 10, 16, 9, 5)
            )

    def test_missing_baseline_after_window_skips_observation(self):
        late_time = datetime(
            2026, 10, 16, 9, 17, tzinfo=IST
        )

        with (
            patch.object(runner, "datetime") as mock_datetime,
            patch.object(
                runner,
                "validate_stored_baseline",
                return_value=(False, "Baseline file does not exist."),
            ),
            patch.object(
                runner,
                "get_runner_action",
                return_value="LATE_START_NO_BASELINE",
            ),
            patch.object(
                runner,
                "run_v21_2_18_daily_orchestrator",
            ) as mock_orchestrator,
        ):
            mock_datetime.now.return_value = late_time
            result = runner.run_morning_runner()

        self.assertEqual(
            result["Status"],
            "BASELINE_MISSED_LATE_START",
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        mock_orchestrator.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
