"""Offline safety tests for the V21.2 intraday session controller."""

import unittest
from datetime import datetime, time
from unittest.mock import patch

from modules.nifty_option_v21_2_intraday_session_controller import (
    IntradaySessionConfig,
    build_session_cycle_state,
    evaluate_entry_permission,
    is_before_new_entry_cutoff,
    recover_open_paper_positions,
)


class TestIntradaySessionController(unittest.TestCase):

    def test_cutoff_boundary_is_fail_closed(self):
        self.assertTrue(
            is_before_new_entry_cutoff(datetime(2026, 11, 5, 14, 29, 59))
        )
        self.assertFalse(
            is_before_new_entry_cutoff(datetime(2026, 11, 5, 14, 30, 0))
        )
        self.assertFalse(
            is_before_new_entry_cutoff(datetime(2026, 11, 5, 14, 31, 0))
        )

    def test_entry_blocked_when_open_position_exists(self):
        config = IntradaySessionConfig(paper_trading_enabled=True)

        result = evaluate_entry_permission(
            current_time=datetime(2026, 11, 5, 10, 0, 0),
            config=config,
            open_position_result={
                "Status": "OPEN_POSITION_STATE_AVAILABLE",
                "Open Positions": [{"Trade ID": "JKJ-PAPER-TEST"}],
                "Open Position Count": 1,
            },
        )

        self.assertEqual(result["Status"], "OPEN_PAPER_POSITION_EXISTS")
        self.assertFalse(result["Entry Permitted"])

    def test_observation_only_mode_never_grants_entry(self):
        config = IntradaySessionConfig(paper_trading_enabled=False)

        result = evaluate_entry_permission(
            current_time=datetime(2026, 11, 5, 10, 0, 0),
            config=config,
            open_position_result={
                "Status": "OPEN_POSITION_STATE_AVAILABLE",
                "Open Positions": [],
                "Open Position Count": 0,
            },
        )

        self.assertEqual(result["Status"], "ENTRY_ANALYSIS_ONLY")
        self.assertFalse(result["Entry Permitted"])

    def test_live_order_controller_flag_is_always_blocked(self):
        config = IntradaySessionConfig(live_orders_enabled=True)

        result = evaluate_entry_permission(
            current_time=datetime(2026, 11, 5, 10, 0, 0),
            config=config,
            open_position_result={
                "Status": "OPEN_POSITION_STATE_AVAILABLE",
                "Open Positions": [],
                "Open Position Count": 0,
            },
        )

        self.assertEqual(
            result["Status"],
            "ENTRY_BLOCKED_LIVE_ORDER_CONTROLLER_FLAG",
        )
        self.assertFalse(result["Entry Permitted"])

    def test_invalid_open_position_state_fails_closed(self):
        config = IntradaySessionConfig(paper_trading_enabled=True)

        result = evaluate_entry_permission(
            current_time=datetime(2026, 11, 5, 10, 0, 0),
            config=config,
            open_position_result={
                "Status": "OPEN_POSITION_STATE_UNAVAILABLE",
                "Open Positions": [],
                "Open Position Count": None,
            },
        )

        self.assertEqual(
            result["Status"],
            "ENTRY_BLOCKED_OPEN_POSITION_STATE_UNAVAILABLE",
        )
        self.assertFalse(result["Entry Permitted"])

    def test_recovery_filters_only_open_trades(self):
        with patch(
            "modules.nifty_option_v21_2_intraday_session_controller.recover_open_trades",
            return_value=[
                {"Trade ID": "OPEN-1", "Status": "OPEN"},
                {"Trade ID": "CLOSED-1", "Status": "CLOSED"},
                {"Trade ID": "OPEN-2", "Status": "OPEN"},
                "invalid",
            ],
        ):
            result = recover_open_paper_positions()

        self.assertEqual(result["Status"], "OPEN_POSITION_STATE_AVAILABLE")
        self.assertEqual(result["Open Position Count"], 2)
        self.assertEqual(
            [trade["Trade ID"] for trade in result["Open Positions"]],
            ["OPEN-1", "OPEN-2"],
        )

    def test_recovery_failure_fails_closed(self):
        with patch(
            "modules.nifty_option_v21_2_intraday_session_controller.recover_open_trades",
            side_effect=RuntimeError("journal unavailable"),
        ):
            result = recover_open_paper_positions()

        self.assertEqual(
            result["Status"],
            "OPEN_POSITION_STATE_UNAVAILABLE",
        )
        self.assertIsNone(result["Open Position Count"])

    def test_cycle_state_is_observation_only(self):
        with patch(
            "modules.nifty_option_v21_2_intraday_session_controller.recover_open_paper_positions",
            return_value={
                "Status": "OPEN_POSITION_STATE_AVAILABLE",
                "Open Positions": [],
                "Open Position Count": 0,
            },
        ):
            result = build_session_cycle_state(
                current_time=datetime(2026, 11, 5, 10, 0, 0),
            )

        self.assertEqual(result["Status"], "SESSION_CYCLE_STATE_READY")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        self.assertEqual(result["Entry Permission"]["Status"], "ENTRY_ANALYSIS_ONLY")

    def test_session_controller_invokes_engine_observation_only(self):
        from modules.nifty_option_v21_2_intraday_session_controller import (
            run_intraday_session_controller,
        )

        fake_engine_result = {
            "Status": "ENGINE_OBSERVATION_COMPLETE",
            "Live Order": False,
            "Paper Trade": False,
        }

        with patch(
            "modules.nifty_option_v21_2_intraday_session_controller.recover_open_paper_positions",
            return_value={
                "Status": "OPEN_POSITION_STATE_AVAILABLE",
                "Open Positions": [],
                "Open Position Count": 0,
            },
        ), patch(
            "modules.nifty_option_v21_2_21_automated_engine.run_v21_2_21_automated_engine",
            return_value=fake_engine_result,
        ) as mock_engine:
            result = run_intraday_session_controller(
                current_time=datetime(2026, 11, 5, 10, 0, 0),
            )

        self.assertEqual(
            result["Status"],
            "INTRADAY_SESSION_CYCLE_COMPLETE",
        )
        self.assertTrue(result["Discovery Invoked"])
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

        mock_engine.assert_called_once_with(
            current_time=datetime(2026, 11, 5, 10, 0, 0),
            paper_trade_enabled=False,
        )

    def test_session_controller_invalid_engine_result_fails_closed(self):
        from modules.nifty_option_v21_2_intraday_session_controller import (
            run_intraday_session_controller,
        )

        with patch(
            "modules.nifty_option_v21_2_intraday_session_controller.recover_open_paper_positions",
            return_value={
                "Status": "OPEN_POSITION_STATE_AVAILABLE",
                "Open Positions": [],
                "Open Position Count": 0,
            },
        ), patch(
            "modules.nifty_option_v21_2_21_automated_engine.run_v21_2_21_automated_engine",
            return_value=None,
        ):
            result = run_intraday_session_controller(
                current_time=datetime(2026, 11, 5, 10, 0, 0),
            )

        self.assertEqual(
            result["Status"],
            "INTRADAY_SESSION_ENGINE_RESULT_INVALID",
        )
        self.assertTrue(result["Discovery Invoked"])
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
