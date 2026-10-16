"""Offline tests for pre-market controller session forwarding."""

import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from modules import nifty_option_v21_2_pre_market_controller as controller

IST = ZoneInfo("Asia/Kolkata")


class PreMarketControllerOfflineTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 16, 9, 5, tzinfo=IST)
        self.session_state = patch.object(
            controller,
            "get_market_session_state",
            return_value={
                "Status": "EVALUATED",
                "Session State": "PRE_MARKET",
                "Current Time": self.now.isoformat(),
            },
        )
        self.session_state.start()
        self.addCleanup(self.session_state.stop)

    def test_injected_kite_is_forwarded_to_candidate_preparation(self):
        kite = object()
        candidates = {
            "Status": "CANDIDATES_READY",
            "Session Status": "SESSION_REUSED",
            "NFO Instruments": 2,
            "NIFTY Spot": 23000.0,
            "Expiry": "2026-10-29",
            "CE Candidates": [{"tradingsymbol": "TESTCE"}],
            "PE Candidates": [{"tradingsymbol": "TESTPE"}],
            "Contract Identity": "VALIDATED",
            "Observation Universe": "READY",
            "Live Order": False,
            "Paper Trade": False,
        }

        with patch.object(
            controller,
            "prepare_nifty_candidates",
            return_value=candidates,
        ) as prepare:
            result = controller.evaluate_pre_market_controller(
                current_time=self.now,
                contracts_per_side=1,
                kite=kite,
            )

        prepare.assert_called_once_with(
            contracts_per_side=1,
            kite=kite,
        )
        self.assertEqual(result["Status"], "PRE_MARKET_READY")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_no_kite_keeps_legacy_call_shape(self):
        candidates = {
            "Status": "CANDIDATES_READY",
            "Session Status": "SESSION_REUSED",
            "NFO Instruments": 2,
            "NIFTY Spot": 23000.0,
            "Expiry": "2026-10-29",
            "CE Candidates": [{"tradingsymbol": "TESTCE"}],
            "PE Candidates": [{"tradingsymbol": "TESTPE"}],
            "Contract Identity": "VALIDATED",
            "Observation Universe": "READY",
        }

        with patch.object(
            controller,
            "prepare_nifty_candidates",
            return_value=candidates,
        ) as prepare:
            result = controller.evaluate_pre_market_controller(
                current_time=self.now,
                contracts_per_side=2,
            )

        prepare.assert_called_once_with(
            contracts_per_side=2,
            kite=None,
        )
        self.assertEqual(result["Status"], "PRE_MARKET_READY")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
