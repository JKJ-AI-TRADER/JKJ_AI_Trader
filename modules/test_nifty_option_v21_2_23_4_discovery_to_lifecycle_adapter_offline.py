"""Offline integrity tests for V21.2.23.4 discovery-to-lifecycle adapter."""

import unittest

from modules.nifty_option_v21_2_23_4_discovery_to_lifecycle_adapter import (
    adapt_discovery_to_lifecycle,
)


SYMBOL = "TESTCE"


def complete_history():
    prices = [100.0, 101.0, 103.0, 106.0]
    history = []

    for index, price in enumerate(prices, start=1):
        history.append([{
            "Trading Symbol": SYMBOL,
            "Option Type": "CE",
            "Strike": 23000,
            "Expiry": "2026-11-03",
            "9:15 Price": 100.0,
            "Latest Price": price,
            "NIFTY Spot": 22697.45,
            "NIFTY Session Movement %": 0.10,
            "Observation Number": index,
            "Observation Timestamp": (
                f"2026-11-03T09:15:{(index - 1) * 15:02d}"
            ),
            "Live Order": False,
            "Paper Trade": False,
        }])

    return history


def complete_early_entry():
    return {
        "Status": "EARLY_ENTRY_OBSERVATION_COMPLETE",
        "Candidates Observed": 1,
        "Observation Count": 4,
        "Observation History": complete_history(),
        "Expected Observation Cycles": 4,
        "Completed Observation Cycles": 4,
        "Expected Candidate Observations": 4,
        "Valid Candidate Observations": 4,
        "Candidate Coverage": {SYMBOL: 4},
        "Observation Integrity": "COMPLETE",
        "Observation Integrity Issues": [],
        "Early Entry Candidates": [{
            "Trading Symbol": SYMBOL,
            "Option Type": "CE",
            "Total Observation Movement %": 6.0,
            "NIFTY Session Movement %": 0.10,
        }],
        "Live Order": False,
        "Paper Trade": False,
    }


def complete_confirmation():
    return {
        "Status": "UNDERLYING_CONFIRMATION_GATE_COMPLETE",
        "Observation Integrity": "COMPLETE",
        "Confirmed Candidates": [{
            "Trading Symbol": SYMBOL,
            "Option Type": "CE",
        }],
        "Rejected Candidates": [],
        "Confirmed Candidate Count": 1,
        "Rejected Candidate Count": 0,
        "Live Order": False,
        "Paper Trade": False,
    }


class DiscoveryLifecycleAdapterIntegrityTests(unittest.TestCase):

    def test_valid_complete_history_and_confirmation(self):
        result = adapt_discovery_to_lifecycle(
            complete_early_entry(),
            complete_confirmation(),
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_TO_LIFECYCLE_ADAPTER_COMPLETE",
        )
        self.assertEqual(result["Tracked Symbols"], 1)
        self.assertEqual(result["Observation Count"], 4)
        self.assertTrue(result["Confirmation Filter Applied"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_missing_confirmation_is_rejected(self):
        result = adapt_discovery_to_lifecycle(
            complete_early_entry(),
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )

    def test_incomplete_confirmation_is_rejected(self):
        confirmation = complete_confirmation()
        confirmation["Observation Integrity"] = "INCOMPLETE"

        result = adapt_discovery_to_lifecycle(
            complete_early_entry(),
            confirmation,
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )

    def test_confirmation_count_mismatch_is_rejected(self):
        confirmation = complete_confirmation()
        confirmation["Confirmed Candidate Count"] = 2

        result = adapt_discovery_to_lifecycle(
            complete_early_entry(),
            confirmation,
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )

    def test_observation_cycle_count_mismatch_is_rejected(self):
        early = complete_early_entry()
        early["Completed Observation Cycles"] = 3

        result = adapt_discovery_to_lifecycle(
            early,
            complete_confirmation(),
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )

    def test_missing_observation_cycle_is_rejected(self):
        early = complete_early_entry()
        early["Observation History"].pop()

        result = adapt_discovery_to_lifecycle(
            early,
            complete_confirmation(),
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )

    def test_candidate_coverage_mismatch_is_rejected(self):
        early = complete_early_entry()
        early["Candidate Coverage"][SYMBOL] = 3

        result = adapt_discovery_to_lifecycle(
            early,
            complete_confirmation(),
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )

    def test_invalid_price_is_rejected(self):
        for invalid_price in (0, -1, float("nan"), float("inf"), True):
            with self.subTest(price=invalid_price):
                early = complete_early_entry()
                early["Observation History"][1][0]["Latest Price"] = (
                    invalid_price
                )

                result = adapt_discovery_to_lifecycle(
                    early,
                    complete_confirmation(),
                )

                self.assertEqual(
                    result["Status"],
                    "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
                )

    def test_invalid_timestamp_is_rejected(self):
        early = complete_early_entry()
        early["Observation History"][1][0][
            "Observation Timestamp"
        ] = "NOT_A_TIMESTAMP"

        result = adapt_discovery_to_lifecycle(
            early,
            complete_confirmation(),
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )

    def test_unobserved_confirmed_symbol_is_rejected(self):
        confirmation = complete_confirmation()
        confirmation["Confirmed Candidates"][0][
            "Trading Symbol"
        ] = "NOT_IN_HISTORY"

        result = adapt_discovery_to_lifecycle(
            complete_early_entry(),
            confirmation,
        )

        self.assertEqual(
            result["Status"],
            "DISCOVERY_LIFECYCLE_ADAPTER_REJECTED",
        )


if __name__ == "__main__":
    unittest.main()
