import unittest
import io
from contextlib import redirect_stdout
from unittest.mock import Mock

from modules.run_v21_2_21_read_only_observation import (
    run_observation_cycle,
    validate_engine_result,
)


class TestReadOnlyObservationRunner(unittest.TestCase):

    def test_engine_receives_explicit_false_execution_flags(self):
        engine = Mock(return_value={
            "Status": "NO_QUALIFIED_CANDIDATES",
            "Live Order": False,
            "Paper Trade": False,
        })

        result = run_observation_cycle(engine_callable=engine)

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATES")

        kwargs = engine.call_args.kwargs

        self.assertIs(kwargs["paper_trade_enabled"], False)
        self.assertIs(kwargs["buyability_scan_enabled"], False)
        self.assertIsNone(kwargs["paper_trade_symbol"])
        self.assertIsNone(kwargs["paper_trade_quantity"])
        self.assertIsNone(kwargs["paper_trade_id"])

    def test_qualified_candidates_do_not_enable_paper_trade(self):
        engine = Mock(return_value={
            "Status": "V21_2_21_AUTOMATED_ENGINE_COMPLETE",
            "Authorized Candidate Count": 3,
            "Live Order": False,
            "Paper Trade Requested": False,
            "Paper Trade": False,
            "Execution Performed": False,
            "Paper Execution Performed": False,
            "Live Order Execution Performed": False,
            "BUY/SELL Executed": False,
            "Buyability Scan Enabled": False,
            "Paper Handoff Result": None,
        })

        result = run_observation_cycle(engine_callable=engine)

        self.assertEqual(
            result["Authorized Candidate Count"],
            3,
        )
        self.assertIs(
            engine.call_args.kwargs["paper_trade_enabled"],
            False,
        )

    def test_rejects_engine_result_reporting_paper_trade(self):
        result = validate_engine_result({
            "Status": "V21_2_21_AUTOMATED_ENGINE_COMPLETE",
            "Live Order": False,
            "Paper Trade Requested": False,
            "Paper Trade": True,
        })

        self.assertEqual(
            result,
            "READ_ONLY_SAFETY_VIOLATION: Paper Trade",
        )

    def test_rejects_engine_result_reporting_live_order(self):
        result = validate_engine_result({
            "Status": "ENGINE_COMPLETE",
            "Live Order": True,
        })

        self.assertEqual(
            result,
            "READ_ONLY_SAFETY_VIOLATION: Live Order",
        )

    def test_rejects_incomplete_success_result(self):
        result = validate_engine_result({
            "Status": "V21_2_21_AUTOMATED_ENGINE_COMPLETE",
            "Live Order": False,
            "Paper Trade Requested": False,
        })

        self.assertEqual(
            result,
            "READ_ONLY_RESULT_FIELD_MISSING: Paper Trade",
        )

    def test_rejects_non_dictionary_result(self):
        self.assertEqual(
            validate_engine_result(None),
            "ENGINE_RESULT_INVALID",
        )

    def test_rejects_unexpected_paper_handoff_status(self):
        result = validate_engine_result({
            "Status": "PAPER_HANDOFF_OPENED",
            "Live Order": False,
            "Paper Trade": False,
        })

        self.assertEqual(
            result,
            "READ_ONLY_UNEXPECTED_PAPER_HANDOFF_STATUS",
        )

    def test_allows_paper_handoff_not_requested(self):
        result = validate_engine_result({
            "Status": "PAPER_HANDOFF_NOT_REQUESTED",
            "Paper Trade Opened": False,
            "Paper Handoff Result": None,
            "Live Order": False,
            "Paper Trade": False,
            "Execution Performed": False,
            "Paper Execution Performed": False,
            "Live Order Execution Performed": False,
            "BUY/SELL Executed": False,
        })

        self.assertIsNone(result)

    def test_allows_safe_early_engine_result(self):
        result = validate_engine_result({
            "Status": "NO_QUALIFIED_CANDIDATES",
            "Live Order": False,
            "Paper Trade": False,
        })

        self.assertIsNone(result)


    def test_displays_b2_adapter_rejection_reason_without_changing_result(self):
        engine_result = {
            "Status": "B2_MOMENTUM_ADAPTER_REJECTED",
            "Live Order": False,
            "Paper Trade": False,
            "Unified_Observation": {
                "Status": "REJECTED",
                "Reason": "OBSERVATION_TIMESTAMP_NOT_INCREASING",
            },
        }
        engine = Mock(return_value=engine_result)
        output = io.StringIO()

        with redirect_stdout(output):
            result = run_observation_cycle(engine_callable=engine)

        self.assertEqual(result, engine_result)
        self.assertEqual(
            result["Unified_Observation"]["Reason"],
            "OBSERVATION_TIMESTAMP_NOT_INCREASING",
        )
        self.assertIn(
            "B2 Momentum Adapter Status: REJECTED",
            output.getvalue(),
        )
        self.assertIn(
            "B2 Momentum Adapter Reason: OBSERVATION_TIMESTAMP_NOT_INCREASING",
            output.getvalue(),
        )

if __name__ == "__main__":
    unittest.main()
