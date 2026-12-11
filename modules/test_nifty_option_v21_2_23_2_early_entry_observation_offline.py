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
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "Instrument Token": 123456,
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
        ), patch(
            "modules.nifty_option_v21_2_23_2_early_entry_observation.load_today_baseline",
            return_value={
                "Baseline": [
                    {
                        "Trading Symbol": "TESTCE",
                        "9:15 Price": 100,
                    }
                ]
            },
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
        history = result.get("Observation History", [])
        self.assertEqual(len(history), 4)

        for cycle in history:
            self.assertEqual(len(cycle), 1)
            observation = cycle[0]
            self.assertEqual(observation.get("Underlying"), "NIFTY")
            self.assertEqual(observation.get("Exchange"), "NFO")
            self.assertEqual(observation.get("Instrument Token"), 123456)

        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_invalid_contract_identity_is_rejected_before_market_data(self):
        invalid_cases = [
            ("missing underlying", "Underlying", None),
            ("wrong underlying", "Underlying", "BANKNIFTY"),
            ("wrong exchange", "Exchange", "BFO"),
            ("missing exchange", "Exchange", None),
            ("missing token", "Instrument Token", None),
            ("boolean token", "Instrument Token", True),
            ("zero token", "Instrument Token", 0),
            ("negative token", "Instrument Token", -1),
            ("float token", "Instrument Token", 123456.0),
            ("string token", "Instrument Token", "123456"),
        ]

        for label, field, value in invalid_cases:
            with self.subTest(case=label):
                selection = make_selection()
                candidate = selection["Selected Candidates"][0]

                if value is None:
                    candidate.pop(field, None)
                else:
                    candidate[field] = value

                result = observe_selected_candidates(
                    None,
                    selection,
                    observation_count=4,
                    interval_seconds=0,
                    review_premium=200,
                )

                self.assertIn(
                    "invalid broker contract identity",
                    str(result).lower(),
                )
                self.assertFalse(result["Live Order"])
                self.assertFalse(result["Paper Trade"])

    def test_progressive_move_with_temporary_pullback_remains_developing(self):
        kite = FakeKite(
            [22000, 22000, 22000, 22000, 22000],
            [
                make_quote(100),
                make_quote(105),
                make_quote(104),
                make_quote(108),
            ],
        )

        result = self.run_observation(kite)

        self.assertEqual(
            result.get("Observation Integrity"),
            "COMPLETE",
        )

        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

        candidates = result.get("Early Entry Candidates", [])

        self.assertEqual(
            len(candidates),
            1,
        )

        self.assertEqual(
            candidates[0].get("Early Entry Status"),
            "EARLY_ENTRY_CANDIDATE",
        )

        observation_history = result.get("Observation History", [])

        self.assertEqual(
            len(observation_history),
            4,
        )

        final = observation_history[-1][0]

        self.assertGreater(
            final.get("Movement %", 0),
            0,
        )

        self.assertGreater(
            final.get("Acceleration", 0),
            0,
        )

        self.assertGreater(
            final.get("Latest Price", 0),
            observation_history[0][0].get("Latest Price", 0),
        )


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


    def test_invalid_observation_settings_are_rejected(self):
        invalid_settings = [
            {"observation_count": True},
            {"observation_count": 1},
            {"interval_seconds": True},
            {"interval_seconds": -1},
            {"interval_seconds": float("nan")},
            {"interval_seconds": float("inf")},
            {"review_premium": True},
            {"review_premium": 0},
            {"review_premium": float("nan")},
            {"review_premium": float("inf")},
        ]

        for settings in invalid_settings:
            with self.subTest(settings=settings):
                result = observe_selected_candidates(
                    None,
                    make_selection(),
                    **settings,
                )

                self.assertEqual(
                    result.get("Status"),
                    "EARLY_ENTRY_OBSERVATION_REJECTED",
                )
                self.assertFalse(result["Live Order"])
                self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
