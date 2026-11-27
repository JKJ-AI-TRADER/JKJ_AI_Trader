
"""Offline safety tests for the V21.2 observation cycle."""

import math
import unittest
from unittest.mock import patch

from modules.nifty_option_v21_2_observation_cycle import (
    capture_candidate_observation,
    capture_observation_cycle,
)


class FakeKite:
    def __init__(self, nifty_spot):
        self.nifty_spot = nifty_spot
        self.quote_called = False

    def quote(self, instruments):
        self.quote_called = True
        return {
            "NSE:NIFTY 50": {
                "last_price": self.nifty_spot,
            }
        }


class TestObservationCycleSpotSafety(unittest.TestCase):
    def setUp(self):
        self.contract = {
            "tradingsymbol": "NIFTY26O1322350CE",
            "instrument_token": 123456,
            "expiry": "2026-10-13",
            "strike": 22350,
            "instrument_type": "CE",
        }

    def test_rejects_invalid_nifty_spot_before_adapter_or_recording(self):
        invalid_values = (
            True,
            False,
            math.nan,
            math.inf,
            -math.inf,
            0,
            -1,
            "22350",
            None,
        )

        for value in invalid_values:
            with self.subTest(value=repr(value)):
                kite = FakeKite(value)

                with (
                    patch(
                        "modules.nifty_option_v21_2_observation_cycle.adapt_zerodha_option_quote"
                    ) as adapter,
                    patch(
                        "modules.nifty_option_v21_2_observation_cycle.create_option_observation_record"
                    ) as recorder,
                ):
                    result = capture_candidate_observation(
                        kite,
                        self.contract,
                    )

                self.assertEqual(result["Status"], "REJECTED")
                self.assertEqual(
                    result["Reason"],
                    "Invalid NIFTY spot price.",
                )
                adapter.assert_not_called()
                recorder.assert_not_called()

    def test_rejects_missing_nifty_quote(self):
        class MissingNiftyKite:
            def quote(self, instruments):
                return {}

        result = capture_candidate_observation(
            MissingNiftyKite(),
            self.contract,
        )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(result["Reason"], "NIFTY quote missing.")

class TestObservationCycleFailureSafety(unittest.TestCase):
    def setUp(self):
        self.contracts = [
            {
                "tradingsymbol": "NIFTY26O1322350CE",
                "instrument_token": 123456,
                "expiry": "2026-10-13",
                "strike": 22350,
                "instrument_type": "CE",
            },
            {
                "tradingsymbol": "NIFTY26O1322350PE",
                "instrument_token": 123457,
                "expiry": "2026-10-13",
                "strike": 22350,
                "instrument_type": "PE",
            },
        ]

    def test_first_candidate_failure_rejects_cycle(self):
        with patch(
            "modules.nifty_option_v21_2_observation_cycle.capture_candidate_observation",
            return_value={
                "Status": "REJECTED",
                "Reason": "Simulated offline failure.",
            },
        ):
            result = capture_observation_cycle(
                object(),
                self.contracts,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertNotEqual(
            result["Status"],
            "OBSERVATION_CYCLE_COMPLETE",
        )
        self.assertEqual(result["Completed Observations"], 0)

    def test_later_candidate_failure_reports_partial_count(self):
        recorded_observation = {
            "Status": "RECORDED",
            "Trading Symbol": self.contracts[0]["tradingsymbol"],
        }
        rejected_observation = {
            "Status": "REJECTED",
            "Reason": "Simulated offline failure.",
        }

        with patch(
            "modules.nifty_option_v21_2_observation_cycle.capture_candidate_observation",
            side_effect=[
                recorded_observation,
                rejected_observation,
            ],
        ) as capture:
            result = capture_observation_cycle(
                object(),
                self.contracts,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(result["Completed Observations"], 1)
        self.assertEqual(capture.call_count, 2)

if __name__ == "__main__":
    unittest.main(verbosity=2)
