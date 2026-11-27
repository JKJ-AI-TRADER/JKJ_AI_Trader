import unittest
from unittest.mock import patch

import modules.jkj_v21_2_18_morning_runner as runner
from datetime import datetime, timezone
from zoneinfo import ZoneInfo



class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        base = datetime(
            2026, 11, 6, 9, 15, 30,
            tzinfo=ZoneInfo("Asia/Kolkata"),
        )
        if tz is not None:
            base = base.astimezone(tz)
        return cls(
            base.year,
            base.month,
            base.day,
            base.hour,
            base.minute,
            base.second,
            base.microsecond,
            tzinfo=base.tzinfo,
        )


class TestEarlyMomentumHandoff(unittest.TestCase):

    @patch.object(runner, "run_early_momentum_paper_runner")
    @patch.object(runner, "run_v21_2_18_daily_orchestrator")
    @patch.object(runner, "validate_stored_baseline")
    @patch.object(runner, "get_runner_action", return_value="RUN_ONCE")
    def test_baseline_confirmed_starts_runner(
        self,
        mock_action,
        mock_validate,
        mock_orchestrator,
        mock_early,
    ):
        mock_validate.return_value = (True, "Baseline valid")
        mock_orchestrator.return_value = {
            "Status": "BASELINE_CAPTURE_COMPLETE",
            "Baseline Capture Result": {
                "Status": "BASELINE_CAPTURE_COMPLETE"
            },
            "Baseline Save Result": {
                "Status": "BASELINE_SAVED"
            },
        }
        mock_early.return_value = {
            "Status": "EARLY_PAPER_RUNNER_MAX_CYCLES_REACHED",
            "Paper Trade": False,
            "Live Order": False,
        }

        with patch.object(runner, "datetime", FixedDatetime):
            result = runner.run_morning_runner(kite=object())

        mock_early.assert_called_once()
        self.assertIn("Early_Momentum_Paper_Runner_Result", result)
        self.assertFalse(
            result["Early_Momentum_Paper_Runner_Result"]["Live Order"]
        )

    @patch.object(runner, "run_early_momentum_paper_runner")
    @patch.object(runner, "run_v21_2_18_daily_orchestrator")
    @patch.object(runner, "validate_stored_baseline")
    @patch.object(runner, "get_runner_action", return_value="RUN_ONCE")
    def test_unconfirmed_baseline_does_not_start_runner(
        self,
        mock_action,
        mock_validate,
        mock_orchestrator,
        mock_early,
    ):
        mock_validate.return_value = (False, "Baseline not confirmed")
        mock_orchestrator.return_value = {
            "Status": "BASELINE_CAPTURE_COMPLETE"
        }

        with patch.object(runner, "datetime", FixedDatetime):
            result = runner.run_morning_runner(kite=object())

        mock_early.assert_not_called()
        self.assertNotIn(
            "Early_Momentum_Paper_Runner_Result",
            result,
        )


if __name__ == "__main__":
    unittest.main()
