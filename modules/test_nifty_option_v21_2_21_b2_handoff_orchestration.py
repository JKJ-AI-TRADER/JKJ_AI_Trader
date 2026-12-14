import contextlib
import io
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from modules import nifty_option_v21_2_21_automated_engine as engine


class B2HandoffOrchestrationTests(unittest.TestCase):

    def test_combined_b2_selection_reaches_v12_6_adapter(self):
        normal = {
            "Trading Symbol": "NIFTY_NORMAL",
            "Category": "NORMAL",
        }
        progressive = {
            "Trading Symbol": "NIFTY_PROGRESSIVE",
            "Progressive Re-Evaluation": True,
        }

        lifecycle = {
            "NIFTY_NORMAL": {},
            "NIFTY_PROGRESSIVE": {},
        }

        observer = {
            "Status": "PERSISTENT_OBSERVER_COMPLETE",
            "Candidate Lifecycle": lifecycle,
            "Observation Store": {},
        }

        qualification = {
            "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
            "Qualified Candidates": [normal],
        }

        refresh = {
            "Status": "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE",
            "Candidates": [normal],
        }

        selection = {
            "Status": "CANDIDATE_SELECTION_COMPLETE",
            "Selected Candidates": [normal],
            "Selected Count": 1,
        }

        selected_qualification = {
            "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
            "Qualified Candidates": [normal, progressive],
        }

        evidence = {
            "Status": "DETAILED_EVIDENCE_COMPLETE",
            "Observations": {},
        }

        adapter_result = {
            "Status": "TEST_STOP_AFTER_ADAPTER",
        }

        with ExitStack() as stack:

            def mock(name, **kwargs):
                return stack.enter_context(
                    patch.object(engine, name, **kwargs)
                )

            mock("get_kite_session",
                 return_value={"Kite": object()})

            mock("get_market_session_state",
                 return_value={
                     "Status": "EVALUATED",
                     "Session State": "MARKET_SESSION",
                 })

            mock("run_persistent_observer",
                 return_value=observer)

            mock("create_progressive_watch_store",
                 return_value={})

            mock("preserve_progressive_candidates",
                 return_value={"Preserved Count": 1})

            mock("find_candidates_for_reevaluation",
                 return_value=[progressive])

            mock("evaluate_opportunity_timing",
                 return_value={
                     "Opportunity Timing": "DEVELOPING"
                 })

            mock("build_progressive_re_evaluation_selection",
                 return_value={
                     "Selected Candidates": [progressive],
                     "Selected Count": 1,
                 })

            mock("build_progressive_re_evaluation_report",
                 return_value={})

            mock("qualify_candidates",
                 return_value=qualification)

            mock("refresh_developing_candidates_v2",
                 return_value=refresh)

            mock("filter_nifty_entry_candidates",
                 return_value={
                     "Status": "NIFTY_ENTRY_FILTER_COMPLETE",
                     "Filtered Refresh Result": {
                         "Candidates": [normal]
                     },
                     "Original Candidate Count": 1,
                     "NIFTY Candidate Count": 1,
                     "Excluded Other-Index Count": 0,
                     "Rejected Candidate Count": 0,
                 })

            mock("select_candidates",
                 return_value=selection)

            mock("build_b1_selection_audit",
                 return_value={})

            mock("print_b1_selection_audit")

            mock("build_selected_qualification_result",
                 return_value=selected_qualification)

            evidence_collector = mock(
                "collect_detailed_evidence",
                return_value=evidence,
            )

            mock("evaluate_b2_market_quality",
                 return_value={
                     "Status": "B2_MARKET_QUALITY_COMPLETE",
                     "Candidate Count": 0,
                     "Candidates": [],
                 })

            mock("analyze_completed_b2_result",
                 return_value={"Results": {}})

            mock("build_discovery_diagnostic",
                 return_value={
                     "Status": "DIAGNOSTIC_COMPLETE",
                     "Candidate Count": 0,
                 })

            mock("analyze_discovery_bottleneck",
                 return_value={})

            adapter = mock(
                "build_unified_observation_from_detailed_evidence",
                return_value=adapter_result,
            )

            with contextlib.redirect_stdout(io.StringIO()):
                result = engine.run_v21_2_21_automated_engine(
                    paper_trade_enabled=False,
                )

        self.assertEqual(
            result["Status"],
            "B2_MOMENTUM_ADAPTER_REJECTED",
        )

        evidence_collector.assert_called_once()

        evidence_selection = (
            evidence_collector.call_args.kwargs["selection_result"]
        )

        expected_symbols = {
            "NIFTY_NORMAL",
            "NIFTY_PROGRESSIVE",
        }

        actual_symbols = {
            item["Trading Symbol"]
            for item in evidence_selection["Selected Candidates"]
        }

        self.assertEqual(actual_symbols, expected_symbols)

        adapter.assert_called_once()
        adapter_args = adapter.call_args.args

        self.assertIs(adapter_args[0], evidence)
        self.assertIs(adapter_args[1], evidence_selection)
        self.assertIs(adapter_args[2], selected_qualification)

        self.assertFalse(result.get("Live Order", True))
        self.assertFalse(result.get("Paper Trade", True))
        self.assertFalse(engine.LIVE_ORDER)
        self.assertFalse(engine.PAPER_TRADE)


if __name__ == "__main__":
    unittest.main()
