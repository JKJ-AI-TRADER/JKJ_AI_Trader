"""Offline tests for the JKJ V21.2.18 morning runner."""

import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from modules import jkj_v21_2_18_morning_runner as runner


IST = ZoneInfo("Asia/Kolkata")


class MorningRunnerTests(unittest.TestCase):
    def test_timing_boundaries(self):
        cases = [
            ("08:59:59", "WAIT_FOR_PREMARKET", False),
            ("09:00:00", "PREPARE_THEN_WAIT", False),
            ("09:09:59", "PREPARE_THEN_WAIT", False),
            ("09:10:00", "WAIT_FOR_PREFERRED_START", False),
            ("09:14:29", "WAIT_FOR_PREFERRED_START", False),
            ("09:14:30", "RUN_ONCE", False),
            ("09:15:00", "RUN_ONCE", False),
            ("09:16:00", "RUN_ONCE", False),
            ("09:16:01", "LATE_START_NO_BASELINE", False),
            ("09:16:01", "LATE_START_WITH_BASELINE", True),
        ]
        for clock, expected, baseline in cases:
            with self.subTest(clock=clock, baseline=baseline):
                now = datetime.fromisoformat(
                    f"2026-10-09T{clock}+05:30"
                )
                self.assertEqual(
                    runner.get_runner_action(now, baseline),
                    expected,
                )

    def test_wait_targets_use_capture_window_start(self):
        source = Path("modules/jkj_v21_2_18_morning_runner.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("hour=9, minute=15, second=0, microsecond=0"), 2)
        self.assertNotIn("hour=9, minute=14, second=30, microsecond=0", source)

    def test_market_closed_never_calls_orchestrator(self):
        closed_time = datetime(
            2026, 10, 9, 15, 30, tzinfo=IST
        )
        with (
            patch.object(runner, "datetime") as mock_datetime,
            patch.object(
                runner, "validate_stored_baseline",
                return_value=(True, "Mock valid baseline"),
            ),
            patch.object(
                runner, "get_runner_action",
                return_value="LATE_START_WITH_BASELINE",
            ),
            patch.object(
                runner, "run_v21_2_18_daily_orchestrator"
            ) as mock_orchestrator,
        ):
            mock_datetime.now.return_value = closed_time
            result = runner.run_morning_runner()

        self.assertEqual(result["Status"], "MARKET_CLOSED")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        mock_orchestrator.assert_not_called()

    def test_missing_baseline_skips_observation(self):
        late_time = datetime(2026, 10, 9, 10, 0, tzinfo=IST)
        with (
            patch.object(runner, "datetime") as mock_datetime,
            patch.object(
                runner, "validate_stored_baseline",
                return_value=(False, "Baseline file does not exist."),
            ),
            patch.object(
                runner, "get_runner_action",
                return_value="LATE_START_NO_BASELINE",
            ),
            patch.object(
                runner, "run_v21_2_18_daily_orchestrator"
            ) as mock_orchestrator,
        ):
            mock_datetime.now.return_value = late_time
            result = runner.run_morning_runner()

        self.assertEqual(
            result["Status"], "BASELINE_MISSED_LATE_START"
        )
        self.assertTrue(result["Dependent_Observation_Skipped"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        mock_orchestrator.assert_not_called()

    def test_orchestrator_outcome_is_preserved(self):
        market_time = datetime(2026, 10, 9, 10, 0, tzinfo=IST)
        with (
            patch.object(runner, "datetime") as mock_datetime,
            patch.object(
                runner, "validate_stored_baseline",
                return_value=(True, "Mock valid baseline"),
            ) as mock_baseline,
            patch.object(
                runner, "get_runner_action",
                return_value="LATE_START_WITH_BASELINE",
            ),
            patch.object(
                runner, "run_v21_2_18_daily_orchestrator",
                return_value={
                    "Status": "BASELINE_REQUIRED",
                    "Live Order": False,
                    "Paper Trade": False,
                },
            ) as mock_orchestrator,
            patch.object(
                runner, "run_equity_intraday_cycle",
                return_value={
                    "Status": "EQUITY_OBSERVATION_COMPLETE",
                    "Qualified Candidates": [],
                    "Live Order": False,
                    "Paper Trade": False,
                },
            ) as mock_equity,
            patch.object(
                runner, "run_early_momentum_paper_runner",
                return_value={
                    "Status": "OBSERVATION_COMPLETE",
                    "Paper Trade": False,
                    "Live Order": False,
                },
            ) as mock_early,
        ):
            mock_datetime.now.return_value = market_time
            result = runner.run_morning_runner()

        self.assertEqual(result["Status"], "BASELINE_CONFIRMED")
        self.assertEqual(
            result["Orchestrator_Status"], "BASELINE_REQUIRED"
        )
        self.assertEqual(
            result["Orchestrator_Result"]["Status"], "BASELINE_REQUIRED"
        )
        self.assertEqual(
            result["Early_Momentum_Paper_Runner_Result"]["Status"],
            "OBSERVATION_COMPLETE",
        )
        self.assertEqual(mock_baseline.call_count, 2)
        mock_orchestrator.assert_called_once()
        mock_equity.assert_called_once_with(kite=None)
        mock_early.assert_called_once_with(kite=None)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


    def test_orchestrator_exception_returns_safe_failure(self):
        market_time = datetime(2026, 10, 9, 10, 0, tzinfo=IST)
        with (
            patch.object(runner, "datetime") as mock_datetime,
            patch.object(
                runner, "validate_stored_baseline",
                return_value=(True, "Mock valid baseline"),
            ),
            patch.object(
                runner, "get_runner_action",
                return_value="LATE_START_WITH_BASELINE",
            ),
            patch.object(
                runner, "run_v21_2_18_daily_orchestrator",
                side_effect=RuntimeError("simulated offline failure"),
            ) as mock_orchestrator,
        ):
            mock_datetime.now.return_value = market_time
            result = runner.run_morning_runner()

        self.assertEqual(result["Status"], "ORCHESTRATOR_FAILED")
        self.assertIn("simulated offline failure", result["Reason"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        mock_orchestrator.assert_called_once()

    def test_capture_stage_orchestrator_exception_returns_safe_failure(self):
        market_time = datetime(2026, 10, 9, 9, 15, tzinfo=IST)
        with (
            patch.object(runner, "datetime") as mock_datetime,
            patch.object(
                runner, "validate_stored_baseline",
                return_value=(False, "Baseline not yet saved"),
            ),
            patch.object(
                runner, "get_runner_action",
                return_value="RUN_ONCE",
            ),
            patch.object(
                runner, "run_v21_2_18_daily_orchestrator",
                side_effect=RuntimeError("simulated capture failure"),
            ) as mock_orchestrator,
        ):
            mock_datetime.now.return_value = market_time
            result = runner.run_morning_runner()

        self.assertEqual(result["Status"], "ORCHESTRATOR_FAILED")
        self.assertIn("simulated capture failure", result["Reason"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        mock_orchestrator.assert_called_once()


    def test_prepared_instruments_are_forwarded_to_capture_orchestrator(self):
        prep_time = datetime(2026, 10, 23, 9, 5, tzinfo=IST)
        capture_time = datetime(2026, 10, 23, 9, 15, tzinfo=IST)
        instrument_data = [
            {"instrument_token": 123, "tradingsymbol": "NIFTY_TEST"}
        ]

        with (
            patch.object(runner, "datetime") as mock_datetime,
            patch.object(
                runner,
                "validate_stored_baseline",
                side_effect=[
                    (False, "No baseline yet"),
                    (True, "Baseline valid"),
                ],
            ),
            patch.object(
                runner, "get_runner_action",
                return_value="PREPARE_THEN_WAIT",
            ),
            patch.object(
                runner,
                "evaluate_pre_market_controller",
                return_value={
                    "Status": "PRE_MARKET_READY",
                    "NFO Instrument Data": instrument_data,
                },
            ) as mock_preparation,
            patch.object(runner, "_wait_until"),
            patch.object(
                runner,
                "run_v21_2_18_daily_orchestrator",
                return_value={
                    "Status": "BASELINE_CAPTURE_COMPLETE",
                    "Baseline Capture Result": {
                        "Status": "BASELINE_CAPTURE_COMPLETE",
                    },
                    "Live Order": False,
                    "Paper Trade": False,
                },
            ) as mock_orchestrator,
            patch.object(
                runner, "run_equity_intraday_cycle",
                return_value={
                    "Status": "NO_QUALIFIED_CANDIDATES",
                    "Qualified Candidates": [],
                    "Live Order": False,
                    "Paper Trade": False,
                },
            ) as mock_equity,
            patch.object(
                runner, "run_early_momentum_paper_runner",
                return_value={
                    "Status": "OBSERVATION_COMPLETE",
                    "Paper Trade": False,
                    "Live Order": False,
                },
            ) as mock_early,
        ):
            mock_datetime.now.side_effect = [
                prep_time, prep_time, prep_time,
                prep_time, capture_time, capture_time,
            ]

            result = runner.run_morning_runner()

        mock_preparation.assert_called_once()
        mock_orchestrator.assert_called_once_with(
            window_seconds=60,
            interval_seconds=15,
            kite=None,
            instruments=instrument_data,
        )
        mock_equity.assert_called_once_with(kite=None)
        mock_early.assert_called_once_with(kite=None)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
