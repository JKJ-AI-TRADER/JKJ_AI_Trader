import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from modules.jkj_v21_2_21_early_momentum_paper_runner import (
    run_early_momentum_paper_runner,
)


class TestEarlyMomentumPaperRunner(unittest.TestCase):

    def test_requires_kite(self):
        r = run_early_momentum_paper_runner(kite=None)

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_BLOCKED",
        )
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.time_module.sleep"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_observation_only_does_not_request_paper_execution(
        self,
        mock_engine,
        mock_session,
        mock_sleep,
    ):
        mock_session.return_value = {
            "Status": "EVALUATED",
            "Session State": "MARKET_SESSION",
        }

        mock_engine.return_value = {
            "Status": "NO_QUALIFIED_CANDIDATES",
            "Paper Handoff Result": {
                "Status": "PAPER_HANDOFF_NOT_REQUESTED"
            },
            "Paper Trade": False,
            "Live Order": False,
        }

        result = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=1,
        )

        self.assertEqual(
            result["Status"],
            "EARLY_PAPER_RUNNER_MAX_CYCLES_REACHED",
        )
        self.assertFalse(result["Paper Trade"])
        self.assertFalse(result["Live Order"])

        mock_engine.assert_called_once()
        kwargs = mock_engine.call_args.kwargs

        self.assertIs(kwargs["paper_trade_enabled"], False)
        self.assertIsNone(kwargs["paper_trade_symbol"])
        self.assertIsNone(kwargs["paper_trade_quantity"])
        self.assertIsNone(kwargs["paper_trade_id"])
        mock_sleep.assert_called_once_with(15)

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_engine_error_fails_closed(
        self,
        mock_engine,
        mock_session,
    ):
        mock_session.return_value = {
            "Status": "EVALUATED",
            "Session State": "MARKET_SESSION",
        }

        mock_engine.side_effect = RuntimeError(
            "synthetic engine failure"
        )

        r = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=1,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_ENGINE_ERROR",
        )
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.time_module.sleep"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_pre_market_does_not_invoke_engine(
        self,
        mock_engine,
        mock_session,
        mock_sleep,
    ):
        mock_session.return_value = {
            "Status": "EVALUATED",
            "Session State": "PRE_MARKET",
        }

        r = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=1,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_MAX_CYCLES_REACHED",
        )
        mock_engine.assert_not_called()
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_invalid_session_evaluation_fails_closed(
        self,
        mock_engine,
        mock_session,
    ):
        mock_session.return_value = {
            "Status": "REJECTED"
        }

        r = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=1,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_SESSION_NOT_READY",
        )
        mock_engine.assert_not_called()
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_market_closed_stops_runner(
        self,
        mock_engine,
        mock_session,
    ):
        mock_session.return_value = {
            "Status": "EVALUATED",
            "Session State": "MARKET_CLOSED",
        }

        r = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=1,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_MARKET_CLOSED",
        )
        mock_engine.assert_not_called()
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    def test_invalid_equity_refresh_interval_fails_closed(self):
        r = run_early_momentum_paper_runner(
            kite=object(),
            equity_refresh_interval_seconds=0,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_INVALID_EQUITY_REFRESH_INTERVAL",
        )
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_equity_intraday_cycle"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_equity_does_not_run_immediately(
        self,
        mock_engine,
        mock_session,
        mock_equity,
    ):
        mock_session.return_value = {
            "Status": "EVALUATED",
            "Session State": "MARKET_SESSION",
        }

        mock_engine.return_value = {
            "Status": "NO_QUALIFIED_CANDIDATES",
            "Paper Trade": False,
            "Live Order": False,
        }

        r = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=1,
            equity_refresh_interval_seconds=1,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_MAX_CYCLES_REACHED",
        )
        mock_equity.assert_not_called()
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.datetime"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_equity_intraday_cycle"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_equity_runs_after_refresh_interval(
        self,
        mock_engine,
        mock_session,
        mock_equity,
        mock_datetime,
    ):
        base = datetime(2026, 11, 17, 10, 0, 0)

        # Initial timer:
        #   datetime.now() -> base
        #
        # Cycle 1:
        #   datetime.now() -> base
        #
        # Cycle 2:
        #   datetime.now() -> base + 2 seconds
        #
        # Therefore the 1-second Equity refresh interval is exceeded
        # only on cycle 2.
        mock_datetime.now.side_effect = [
            base,
            base,
            base + timedelta(seconds=2),
            base + timedelta(seconds=2),
        ]

        mock_session.return_value = {
            "Status": "EVALUATED",
            "Session State": "MARKET_SESSION",
        }

        mock_engine.return_value = {
            "Status": "NO_QUALIFIED_CANDIDATES",
            "Paper Trade": False,
            "Live Order": False,
        }

        mock_equity.return_value = {
            "Status": "NO_QUALIFIED_CANDIDATES",
            "Qualified Count": 0,
            "Live Order": False,
            "Paper Trade": False,
        }

        r = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=2,
            equity_refresh_interval_seconds=1,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_MAX_CYCLES_REACHED",
        )
        self.assertEqual(mock_equity.call_count, 1)
        self.assertEqual(mock_engine.call_count, 2)
        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])

    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.datetime"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.time_module.sleep"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_equity_intraday_cycle"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.get_market_session_state"
    )
    @patch(
        "modules.jkj_v21_2_21_early_momentum_paper_runner.run_v21_2_21_automated_engine"
    )
    def test_equity_failure_does_not_stop_options(
        self,
        mock_engine,
        mock_session,
        mock_equity,
        mock_sleep,
        mock_datetime,
    ):
        base = datetime(2026, 11, 17, 10, 0, 0)

        # Initial timer -> base
        # Cycle 1 -> base
        # Cycle 2 -> base + 2 seconds
        # Therefore the 1-second Equity refresh interval is
        # reached on cycle 2.
        mock_datetime.now.side_effect = [
            base,
            base,
            base + timedelta(seconds=2),
            base + timedelta(seconds=2),
        ]

        mock_session.return_value = {
            "Status": "EVALUATED",
            "Session State": "MARKET_SESSION",
        }

        mock_equity.side_effect = RuntimeError(
            "synthetic equity failure"
        )

        mock_engine.return_value = {
            "Status": "NO_QUALIFIED_CANDIDATES",
            "Paper Trade": False,
            "Live Order": False,
        }

        r = run_early_momentum_paper_runner(
            kite=object(),
            max_cycles=2,
            equity_refresh_interval_seconds=1,
        )

        self.assertEqual(
            r["Status"],
            "EARLY_PAPER_RUNNER_MAX_CYCLES_REACHED",
        )

        # The Equity exception must be contained.
        self.assertEqual(mock_equity.call_count, 1)

        # Options monitoring must continue for both qualification cycles.
        self.assertEqual(mock_engine.call_count, 2)

        self.assertFalse(r["Paper Trade"])
        self.assertFalse(r["Live Order"])


if __name__ == "__main__":
    unittest.main()
