"""Offline integrity tests for V21.2.23.3 underlying confirmation."""

import unittest

from modules.nifty_option_v21_2_23_3_underlying_confirmation import (
    evaluate_underlying_confirmation,
    evaluate_underlying_confirmation_gate,
)


def complete_observation(candidates=None):
    return {
        "Status": "EARLY_ENTRY_OBSERVATION_COMPLETE",
        "Observation Integrity": "COMPLETE",
        "Expected Observation Cycles": 4,
        "Completed Observation Cycles": 4,
        "Expected Candidate Observations": 8,
        "Valid Candidate Observations": 8,
        "Early Entry Candidates": candidates or [],
    }


class UnderlyingConfirmationIntegrityTests(unittest.TestCase):

    def test_valid_ce_and_pe_confirmation(self):
        result = complete_observation([
            {
                "Trading Symbol": "TESTCE",
                "Option Type": "CE",
                "Total Observation Movement %": 3.0,
                "NIFTY Session Movement %": 0.10,
            },
            {
                "Trading Symbol": "TESTPE",
                "Option Type": "PE",
                "Total Observation Movement %": 3.0,
                "NIFTY Session Movement %": -0.10,
            },
        ])

        gate = evaluate_underlying_confirmation_gate(result)

        self.assertEqual(
            gate["Status"],
            "UNDERLYING_CONFIRMATION_GATE_COMPLETE",
        )
        self.assertEqual(gate["Confirmed Candidate Count"], 2)
        self.assertFalse(gate["Live Order"])
        self.assertFalse(gate["Paper Trade"])

    def test_incomplete_integrity_is_rejected(self):
        result = complete_observation()
        result["Observation Integrity"] = "INCOMPLETE"

        gate = evaluate_underlying_confirmation_gate(result)

        self.assertEqual(
            gate["Status"],
            "UNDERLYING_CONFIRMATION_GATE_REJECTED",
        )
        self.assertEqual(gate["Confirmed Candidates"], [])

    def test_missing_integrity_metadata_is_rejected(self):
        result = complete_observation()
        del result["Observation Integrity"]

        gate = evaluate_underlying_confirmation_gate(result)

        self.assertEqual(
            gate["Status"],
            "UNDERLYING_CONFIRMATION_GATE_REJECTED",
        )

    def test_cycle_count_mismatch_is_rejected(self):
        result = complete_observation()
        result["Completed Observation Cycles"] = 3

        gate = evaluate_underlying_confirmation_gate(result)

        self.assertEqual(
            gate["Status"],
            "UNDERLYING_CONFIRMATION_GATE_REJECTED",
        )

    def test_candidate_observation_count_mismatch_is_rejected(self):
        result = complete_observation()
        result["Valid Candidate Observations"] = 7

        gate = evaluate_underlying_confirmation_gate(result)

        self.assertEqual(
            gate["Status"],
            "UNDERLYING_CONFIRMATION_GATE_REJECTED",
        )

    def test_invalid_candidate_list_is_rejected(self):
        result = complete_observation()
        result["Early Entry Candidates"] = "NOT_A_LIST"

        gate = evaluate_underlying_confirmation_gate(result)

        self.assertEqual(
            gate["Status"],
            "UNDERLYING_CONFIRMATION_GATE_REJECTED",
        )

    def test_non_finite_and_invalid_movements_are_rejected(self):
        invalid_values = (
            float("nan"),
            float("inf"),
            float("-inf"),
            "not-a-number",
            True,
        )

        for value in invalid_values:
            with self.subTest(value=value):
                result = evaluate_underlying_confirmation({
                    "Trading Symbol": "TESTCE",
                    "Option Type": "CE",
                    "Total Observation Movement %": value,
                    "NIFTY Session Movement %": 0.10,
                })

                self.assertNotEqual(
                    result.get("Confirmation"),
                    "CONFIRMED",
                )
                self.assertFalse(result["Live Order"])
                self.assertFalse(result["Paper Trade"])

    def test_missing_movement_is_insufficient_data(self):
        result = evaluate_underlying_confirmation({
            "Trading Symbol": "TESTCE",
            "Option Type": "CE",
            "Total Observation Movement %": None,
            "NIFTY Session Movement %": 0.10,
        })

        self.assertEqual(
            result["Confirmation"],
            "INSUFFICIENT_DATA",
        )


    def test_ce_rejected_when_nifty_falls(self):
        result = evaluate_underlying_confirmation({
            "Trading Symbol": "TESTCE",
            "Option Type": "CE",
            "Total Observation Movement %": 1.0,
            "NIFTY Session Movement %": -0.10,
        })
        self.assertEqual(result["Confirmation"], "NOT_CONFIRMED")
        self.assertEqual(
            result["Entry Evaluation"],
            "REJECTED_UNDERLYING_CONFLICT",
        )

    def test_pe_rejected_when_nifty_rises(self):
        result = evaluate_underlying_confirmation({
            "Trading Symbol": "TESTPE",
            "Option Type": "PE",
            "Total Observation Movement %": 1.0,
            "NIFTY Session Movement %": 0.10,
        })
        self.assertEqual(result["Confirmation"], "NOT_CONFIRMED")
        self.assertEqual(
            result["Entry Evaluation"],
            "REJECTED_UNDERLYING_CONFLICT",
        )

    def test_exact_nifty_threshold_is_accepted(self):
        from modules import nifty_option_v21_2_23_3_underlying_confirmation as module

        for option_type, nifty_move in (
            ("CE", module.MIN_NIFTY_MOVE_PCT),
            ("PE", -module.MIN_NIFTY_MOVE_PCT),
        ):
            with self.subTest(option_type=option_type):
                result = evaluate_underlying_confirmation({
                    "Trading Symbol": "TEST" + option_type,
                    "Option Type": option_type,
                    "Total Observation Movement %": 1.0,
                    "NIFTY Session Movement %": nifty_move,
                })
                self.assertEqual(result["Confirmation"], "CONFIRMED")

    def test_zero_and_negative_option_movement_are_rejected(self):
        for movement in (0.0, -0.01):
            with self.subTest(movement=movement):
                result = evaluate_underlying_confirmation({
                    "Trading Symbol": "TESTCE",
                    "Option Type": "CE",
                    "Total Observation Movement %": movement,
                    "NIFTY Session Movement %": 0.10,
                })
                self.assertEqual(
                    result["Confirmation"],
                    "OPTION_MOVEMENT_NOT_POSITIVE",
                )
                self.assertEqual(result["Entry Evaluation"], "REJECTED")

    def test_confirmation_remains_pending_evidence(self):
        result = evaluate_underlying_confirmation({
            "Trading Symbol": "TESTCE",
            "Option Type": "CE",
            "Total Observation Movement %": 1.0,
            "NIFTY Session Movement %": 0.10,
        })
        self.assertEqual(result["Confirmation"], "CONFIRMED")
        self.assertEqual(result["Entry Evaluation"], "PENDING_EVIDENCE")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
