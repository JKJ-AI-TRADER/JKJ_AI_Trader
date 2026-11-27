"""Offline integrity tests for V21.2.23.2 early-entry observation."""

import math
import unittest
from unittest.mock import patch

from modules.nifty_option_v21_2_23_2_early_entry_observation import (
    observe_selected_candidates,
)


class FakeKite:
    """Deterministic mock; never connects to Zerodha."""

    def __init__(self, nifty_values, quote_cycles):
        self.nifty_values = list(nifty_values)
        self.quote_cycles = list(quote_cycles)
        self.nifty_index = 0
        self.quote_index = 0

    def ltp(self, instruments):
        value = self.nifty_values[self.nifty_index]
        self.nifty_index += 1
        return {"NSE:NIFTY 50": {"last_price": value}}

    def quote(self, instruments):
        result = self.quote_cycles[self.quote_index]
        self.quote_index += 1
        return result


def make_selection():
    return {
        "Status": "DISCOVERY_CANDIDATE_SELECTION_COMPLETE",
        "Selected Candidates": [
            {
                "Trading Symbol": "TESTCE",
                "Option Type": "CE",
                "Expiry": "TEST",
                "Strike": 22000,
            }
        ],
    }


def make_quote(price):
    return {
        "NFO:TESTCE": {
            "last_price": price,
            "volume": 1000,
            "oi": 5000,
        }
    }


class EarlyEntryObservationIntegrityTests(unittest.TestCase):

    def run_observation(self, kite):
        with patch(
            "modules.nifty_option_v21_2_23_2_early_entry_observation.time.sleep"
        ):
            return observe_selected_candidates(
                kite,
                make_selection(),
                observation_count=4,
                interval_seconds=0,
                review_premium=200,
            )

    def test_complete_four_cycle_observation(self):
        kite = FakeKite(
            [22000, 22000, 22000, 22000, 22000],
            [
                make_quote(100),
                make_quote(101),
                make_quote(103),
                make_quote(106),
            ],
        )

        result = self.run_observation(kite)

        self.assertEqual(
            result.get("Observation Integrity"),
            "COMPLETE",
        )
        self.assertEqual(result.get("Expected Observation Cycles"), 4)
        self.assertEqual(result.get("Completed Observation Cycles"), 4)
        self.assertEqual(result.get("Expected Candidate Observations"), 4)
        self.assertEqual(result.get("Valid Candidate Observations"), 4)
        self.assertEqual(len(result.get("Observation History", [])), 4)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_missing_candidate_quote_makes_run_incomplete(self):
        kite = FakeKite(
            [22000, 22000, 22000, 22000, 22000],
            [
                make_quote(100),
                {},
                make_quote(103),
                make_quote(106),
            ],
        )

        result = self.run_observation(kite)

        self.assertEqual(
            result.get("Observation Integrity"),
            "INCOMPLETE",
        )
        self.assertEqual(result.get("Expected Candidate Observations"), 4)
        self.assertLess(result.get("Valid Candidate Observations", 0), 4)
        self.assertEqual(result.get("Early Entry Candidates"), [])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_invalid_option_prices_make_run_incomplete(self):
        for invalid_price in (0, -1, float("nan"), float("inf"), float("-inf")):
            with self.subTest(price=invalid_price):
                kite = FakeKite(
                    [22000, 22000, 22000, 22000, 22000],
                    [
                        make_quote(100),
                        make_quote(101),
                        make_quote(invalid_price),
                        make_quote(106),
                    ],
                )

                result = self.run_observation(kite)

                self.assertEqual(
                    result.get("Observation Integrity"),
                    "INCOMPLETE",
                )
                self.assertEqual(result.get("Early Entry Candidates"), [])
                self.assertFalse(result["Live Order"])
                self.assertFalse(result["Paper Trade"])

    def test_invalid_nifty_reading_makes_run_incomplete(self):
        kite = FakeKite(
            [22000, 22000, float("nan"), 22000, 22000],
            [
                make_quote(100),
                make_quote(101),
                make_quote(103),
                make_quote(106),
            ],
        )

        result = self.run_observation(kite)

        self.assertEqual(
            result.get("Observation Integrity"),
            "INCOMPLETE",
        )
        self.assertEqual(result.get("Early Entry Candidates"), [])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
